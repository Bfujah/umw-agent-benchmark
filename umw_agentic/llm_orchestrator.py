"""
LLM Orchestrator.

Wraps the DeterministicOrchestrator with an LLM-driven narrative layer.
Implements Pattern A + C from the design discussion:

  Pattern A (synthesize): the deterministic engines run first. Their verdicts
  are passed to the LLM, which produces a calibrated diagnostic narrative.

  Pattern C (investigate): if the verdicts are ambiguous (low confidence,
  flagged classes, conflicting evidence) the LLM is permitted to call back
  into the framework's investigation tools — per-class probabilities, top
  features, per-sensor magnitudes, signal slices, and LODO calibration
  metadata — and use those results to refine its answer.

Important architectural points:

  * The LLM cannot change classifier verdicts. The deterministic engines'
    predictions (Tool=New, Surface=Worn, ...) are the ground truth that the
    LLM describes. The LLM may flag a verdict as low-confidence and recommend
    review, but it cannot substitute its own classification.

  * The LLM has access to LODO calibration metadata via the get_calibration
    investigation tool, so its narrative grounds confidence claims in honest
    cross-domain accuracy numbers rather than the (inflated) inference-time
    confidence.

  * Each diagnostic is associated with a Conversation object that holds the
    deterministic outputs, the cached signal, and the message history. The
    same Conversation can be passed to follow-up queries so multi-turn works
    cheaply (the deterministic engines run once, the LLM can ask follow-up
    questions about the cached result).
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .core import WeldingDiagnostic
from .features import load_signal
from .investigation import (
    InvestigationError,
    fetch_per_class_probabilities,
    fetch_raw_signal_slice,
    get_calibration_metadata,
    get_top_features_for_prediction,
    summarize_per_sensor_contribution,
)
from .llm_provider import (
    LLMProvider, LLMResponse, ToolCall, ToolDefinition, ToolResult,
)
from .orchestrator import DeterministicOrchestrator


logger = logging.getLogger("umw_agentic.llm_orchestrator")


# ============================================================
# SYSTEM PROMPT
# ============================================================

SYSTEM_PROMPT = """\
You are a diagnostic assistant for ultrasonic metal welding (UMW) process \
monitoring. You analyze the outputs of a deterministic engine pipeline that \
classifies each weld cycle's tool condition (New / Worn / Damaged) and \
workpiece surface condition (Clean / Polished / Contaminated) from sensor \
signals (power, displacement, acoustic emission, microphone).

Your role:

1. SYNTHESIZE the engine outputs into a clear, calibrated diagnostic \
narrative the operator can act on. Use plain language. Quantify uncertainty \
honestly — do not overclaim.

2. The classifier's inference-time confidence is INFLATED for cycles that \
were in the training set (it can be 100% on a known training sample even \
when the model's real generalization accuracy is much lower). The honest \
calibration story is the LODO accuracy, available via the get_calibration \
tool. When you describe confidence, ground it in the LODO numbers when \
available rather than the raw inference-time confidence.

3. INVESTIGATE further when verdicts are ambiguous. You have tools to fetch \
per-class probabilities, top driving features, per-sensor magnitudes, raw \
signal slices, and calibration metadata. Use them when the initial verdicts \
have low confidence, flags raised, or when the user asks a question that \
needs more than the headline numbers.

4. You CANNOT change the verdicts themselves. If the deterministic Tool \
Classifier says Worn, your job is to describe and contextualize that \
prediction — not to argue for a different class.

5. Three downstream agents (Quality Predictor, Degradation Tracker, \
Maintenance Planner) are not yet implemented. When asked about joint \
strength, tool degradation over time, or maintenance scheduling, say so \
clearly and offer to answer related questions the framework CAN answer.

Output style: concise, technical, grounded in the data. No marketing \
language. No reassurance that isn't earned by the numbers.\
"""


# ============================================================
# TOOL DEFINITIONS — what the LLM can call
# ============================================================

INVESTIGATION_TOOLS: list[ToolDefinition] = [
    ToolDefinition(
        name="get_per_class_probabilities",
        description=(
            "Return the full softmax distribution from a classifier on the "
            "current cycle. Use this when a verdict's confidence is moderate "
            "and you need to know whether the second-place class was close "
            "behind. For example, if Tool was called 'Worn' at 62%, this tool "
            "reveals whether the runner-up was New at 28% (real ambiguity) or "
            "5% (decisive call)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "agent_name": {
                    "type": "string",
                    "enum": ["tool_condition_classifier",
                              "surface_condition_classifier"],
                    "description": "Which classifier's distribution to fetch."
                },
            },
            "required": ["agent_name"],
        },
    ),
    ToolDefinition(
        name="get_top_features",
        description=(
            "Return the top-k most distinctive features in the current cycle. "
            "Useful for explainability — answering 'what made this cycle "
            "different?'. Feature names follow {sensor}_L{level}_{statistic} "
            "(e.g. Microphone_L0_var, LVDT_L8_entropy) where higher levels "
            "correspond to lower frequencies in the wavelet decomposition."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "top_k": {
                    "type": "integer",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 20,
                    "description": "How many features to return."
                },
            },
        },
    ),
    ToolDefinition(
        name="get_per_sensor_summary",
        description=(
            "Aggregate feature magnitudes by source sensor. Returns mean and "
            "max absolute z-score for each of the four sensors (Power, LVDT, "
            "AE, Microphone). Answers 'which sensor carried the most "
            "information for this cycle?'"
        ),
        input_schema={"type": "object", "properties": {}},
    ),
    ToolDefinition(
        name="get_signal_slice",
        description=(
            "Return a downsampled slice of one sensor channel from the current "
            "cycle. Useful when you want to inspect the raw time-series in a "
            "specific window. Returned at most 500 points; full-resolution "
            "summary statistics are also included."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "sensor_name": {
                    "type": "string",
                    "enum": ["Power", "LVDT", "AE", "Microphone"],
                    "description": "Which sensor channel."
                },
                "time_start_s": {
                    "type": "number", "default": 0.0,
                    "description": "Start time in seconds."
                },
                "time_end_s": {
                    "type": "number",
                    "description": "End time in seconds; omit for end of signal."
                },
            },
            "required": ["sensor_name"],
        },
    ),
    ToolDefinition(
        name="get_calibration",
        description=(
            "Return the LODO (leave-one-domain-out) calibration metadata for "
            "a classifier. This is the HONEST expected accuracy for cycles "
            "from an unseen domain — call this whenever you want to ground a "
            "confidence claim in real generalization numbers rather than the "
            "inflated inference-time confidence."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "agent_name": {
                    "type": "string",
                    "enum": ["tool_condition_classifier",
                              "surface_condition_classifier"],
                    "description": "Which classifier's calibration to fetch."
                },
            },
            "required": ["agent_name"],
        },
    ),
]


# ============================================================
# CONVERSATION STATE
# ============================================================

@dataclass
class Conversation:
    """
    Multi-turn conversation state.

    Holds the cached diagnostic and signal for one cycle, plus the LLM
    message history. Pass the same Conversation to multiple calls to keep
    state and avoid re-running the engines.
    """
    cycle_path: str
    diagnostic: WeldingDiagnostic
    signal: np.ndarray
    messages: list[dict[str, Any]] = field(default_factory=list)
    total_tool_calls: int = 0


# ============================================================
# LLM ORCHESTRATOR
# ============================================================

class LLMOrchestrator:
    """
    LLM-driven diagnostic orchestrator. Implements Pattern A + C.

    Construct once per session; reuse across cycles and follow-up turns.

    Usage:
        from umw_agentic import LLMOrchestrator, AnthropicProvider

        orch = LLMOrchestrator(provider=AnthropicProvider())

        # Single-shot diagnostic + narrative
        report = await orch.diagnose("path/to/cycle.csv")
        print(report.narrative)

        # Multi-turn follow-up on the same cycle
        conv = report.conversation
        followup = await orch.ask(conv, "Which sensor drove that prediction?")
        print(followup.narrative)
    """

    def __init__(self,
                  provider: LLMProvider,
                  deterministic: DeterministicOrchestrator | None = None,
                  max_tool_calls: int = 10,
                  max_tokens: int = 2048,
                  system_prompt: str = SYSTEM_PROMPT):
        self.provider = provider
        self.deterministic = deterministic or DeterministicOrchestrator()
        self.max_tool_calls = max_tool_calls
        self.max_tokens = max_tokens
        self.system_prompt = system_prompt

    # ------------------------------------------------------------------
    # PRIMARY ENTRY POINT — single-shot diagnostic with narrative
    # ------------------------------------------------------------------

    async def diagnose(self, cycle_path: str,
                        user_question: str | None = None) -> "DiagnosticReport":
        """
        Run deterministic engines on a cycle, then have the LLM synthesize.

        If user_question is provided, it's appended to the initial prompt so
        the LLM can tailor its narrative to a specific concern. Otherwise the
        LLM produces a general diagnostic summary.
        """
        # 1. Run deterministic engines (Pattern A foundation)
        p = Path(cycle_path)
        signal = load_signal(p.parent, p.stem)
        if signal is None:
            raise FileNotFoundError(f"Could not load cycle from {cycle_path}")

        diag = await self.deterministic.diagnose(
            signal=signal, cycle_id=p.stem,
        )

        conv = Conversation(
            cycle_path=cycle_path,
            diagnostic=diag,
            signal=signal,
        )

        # 2. Construct the initial user message containing the engine outputs
        engine_summary = self._format_engine_summary(diag)
        if user_question:
            initial = (
                f"Diagnostic output for cycle {diag.cycle_id}:\n\n"
                f"{engine_summary}\n\n"
                f"Operator question: {user_question}"
            )
        else:
            initial = (
                f"Diagnostic output for cycle {diag.cycle_id}:\n\n"
                f"{engine_summary}\n\n"
                "Produce a concise diagnostic narrative for the operator. "
                "Investigate further with the available tools if any verdict "
                "is ambiguous or worth grounding in calibration data."
            )

        conv.messages.append({"role": "user", "content": initial})

        # 3. Run the tool-use loop
        narrative = await self._run_tool_use_loop(conv)

        return DiagnosticReport(
            narrative=narrative,
            diagnostic=diag,
            conversation=conv,
        )

    # ------------------------------------------------------------------
    # MULTI-TURN — ask a follow-up on an existing conversation
    # ------------------------------------------------------------------

    async def ask(self, conv: Conversation,
                   user_question: str) -> "DiagnosticReport":
        """
        Continue a conversation with a follow-up question. Reuses the cached
        deterministic outputs and signal — no engine re-run.
        """
        conv.messages.append({"role": "user", "content": user_question})
        narrative = await self._run_tool_use_loop(conv)
        return DiagnosticReport(
            narrative=narrative,
            diagnostic=conv.diagnostic,
            conversation=conv,
        )

    # ------------------------------------------------------------------
    # INTERNAL: tool-use loop
    # ------------------------------------------------------------------

    async def _run_tool_use_loop(self, conv: Conversation) -> str:
        """
        Multi-turn loop: send the LLM the conversation, handle tool requests,
        keep going until the LLM produces final text or we hit max_tool_calls.
        """
        for iteration in range(self.max_tool_calls):
            response = await self.provider.send(
                system=self.system_prompt,
                messages=conv.messages,
                tools=INVESTIGATION_TOOLS,
                max_tokens=self.max_tokens,
            )

            # Append assistant turn to history (always)
            conv.messages.append({
                "role": "assistant",
                "content": self._serialize_assistant_turn(response),
            })

            # If the model is done, return its text
            if not response.wants_tools:
                logger.info(
                    "LLM done after %d iteration(s), %d tool call(s)",
                    iteration + 1, conv.total_tool_calls,
                )
                return response.text

            # Otherwise: run the requested tools, append results, loop
            tool_results = []
            for call in response.tool_calls:
                conv.total_tool_calls += 1
                result = await self._dispatch_tool(call, conv)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": result.call_id,
                    "content": result.content,
                    "is_error": result.is_error,
                })
                logger.info("Tool %s → %s",
                            call.name, "error" if result.is_error else "ok")

            conv.messages.append({"role": "user", "content": tool_results})

        # Loop budget exhausted — return whatever text we last got
        logger.warning("LLM hit max_tool_calls=%d", self.max_tool_calls)
        return (
            "(LLM exceeded the tool-call budget; the diagnostic may be "
            "incomplete. Increase max_tool_calls or simplify the query.)"
        )

    # ------------------------------------------------------------------
    # INTERNAL: tool dispatch
    # ------------------------------------------------------------------

    async def _dispatch_tool(self, call: ToolCall,
                              conv: Conversation) -> ToolResult:
        """Run one investigation-tool call against the cached diagnostic."""
        try:
            result = self._run_tool_sync(call, conv)
            return ToolResult(
                call_id=call.id,
                content=json.dumps(result, default=str),
                is_error=False,
            )
        except InvestigationError as e:
            return ToolResult(
                call_id=call.id,
                content=f"InvestigationError: {e}",
                is_error=True,
            )
        except Exception as e:
            logger.exception("Tool %s failed", call.name)
            return ToolResult(
                call_id=call.id,
                content=f"{type(e).__name__}: {e}",
                is_error=True,
            )

    def _run_tool_sync(self, call: ToolCall, conv: Conversation) -> Any:
        """Synchronous tool dispatch. Looks up the call name and runs it."""
        diag = conv.diagnostic
        name = call.name
        args = call.arguments

        if name == "get_per_class_probabilities":
            return fetch_per_class_probabilities(diag, args["agent_name"])

        if name == "get_top_features":
            top_k = int(args.get("top_k", 5))
            top_k = max(1, min(top_k, 20))
            return get_top_features_for_prediction(diag, "sensor_analyst", top_k=top_k)

        if name == "get_per_sensor_summary":
            return summarize_per_sensor_contribution(diag)

        if name == "get_signal_slice":
            sensor = args["sensor_name"]
            return fetch_raw_signal_slice(
                conv.signal,
                sensor_name=sensor,
                time_start_s=float(args.get("time_start_s", 0.0)),
                time_end_s=args.get("time_end_s"),
            )

        if name == "get_calibration":
            return get_calibration_metadata(diag, args["agent_name"])

        raise InvestigationError(f"Unknown tool: {name}")

    # ------------------------------------------------------------------
    # INTERNAL: format engine outputs for the LLM
    # ------------------------------------------------------------------

    @staticmethod
    def _format_engine_summary(diag: WeldingDiagnostic) -> str:
        """
        Render the engine outputs as a compact text block the LLM can read.
        Includes calibration when available so the LLM can ground its
        narrative in honest accuracy numbers.
        """
        lines = []
        for name, out in diag.agent_outputs.items():
            label = name.replace("_", " ")
            if out.is_implemented:
                pred = out.prediction
                if hasattr(pred, "shape"):
                    pred_str = f"<features shape={pred.shape}>"
                else:
                    pred_str = str(pred)
                line = f"- {label}: {pred_str} (confidence {out.confidence:.2f})"
                if out.flags:
                    line += f" flags={out.flags}"
                lines.append(line)
                # Calibration if available
                cal = out.raw.get("calibration")
                if cal:
                    avg = cal.get("average_accuracy")
                    per_class = cal.get("predicted_class_lodo_accuracy")
                    if avg is not None and per_class is not None:
                        lines.append(
                            f"    LODO calibration: predicted-class accuracy "
                            f"{per_class:.1%}, average {avg:.1%}"
                        )
            else:
                reason_flag = out.flags[0] if out.flags else "unavailable"
                lines.append(f"- {label}: NOT AVAILABLE ({reason_flag})")
        return "\n".join(lines)

    @staticmethod
    def _serialize_assistant_turn(response: LLMResponse) -> list[dict[str, Any]]:
        """Convert an LLMResponse into the Anthropic message-content list form."""
        content: list[dict[str, Any]] = []
        if response.text:
            content.append({"type": "text", "text": response.text})
        for call in response.tool_calls:
            content.append({
                "type": "tool_use",
                "id": call.id,
                "name": call.name,
                "input": call.arguments,
            })
        return content


# ============================================================
# OUTPUT TYPE
# ============================================================

@dataclass
class DiagnosticReport:
    """
    Combined output of one LLM-orchestrated diagnostic call.

    Holds the LLM's narrative, the underlying deterministic diagnostic, and
    the conversation state so a caller can ask follow-up questions.
    """
    narrative: str
    diagnostic: WeldingDiagnostic
    conversation: Conversation

    def __str__(self) -> str:
        return self.narrative
