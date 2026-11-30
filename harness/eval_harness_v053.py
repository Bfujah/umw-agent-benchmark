"""
UMW Eval Harness — v0.5.7
=========================

A minimal evaluation harness demonstrating the parallel-codebase direction
proposed in UMW_Collaborator_Discussion.pptx.

Version history:
  v0    Initial harness with tight budgets (15 turns, 25 tool calls, 2048 tokens).
  v0.1  Fair-budget defaults (40 turns, 60 tool calls, 4096 tokens), stopped_reason
        tracking, and per-agent Markdown trace output via --save-trace.
  v0.2  T3-argmax-worn task question now includes an explicit tie-breaking rule.
        Trace analysis revealed that the classifier's Worn probabilities saturate
        at 1.0 for five cycles in the cohort, making the "highest" answer
        ambiguous. Opus was previously graded wrong for picking a defensible
        tie-breaking rule that differed from the grader's implicit rule. Now the
        task specifies: "if multiple cycles tie at maximum probability, return
        the first cycle in the order listed above."
  v0.3  OpenAI reasoning-model support (o1, o3, o4-mini, o5). These models
        require max_completion_tokens instead of max_tokens and return
        additional 'reasoning_tokens' in the usage payload. TaskResult now
        carries reasoning_tokens; the summary prints it if non-zero.
  v0.4  Anthropic extended thinking support (--extended-thinking flag).
        Sonnet 4.6: uses classic thinking={"type": "enabled", "budget_tokens": N}
        Opus 4.7 / Opus 4.6+: uses adaptive thinking (budget_tokens deprecated)
          with thinking={"type": "adaptive"} + output_config={"effort": "..."}
        When thinking is enabled: max_tokens raised to 16384, beta header
        'interleaved-thinking-2025-05-14' added so Claude can think between
        tool calls, thinking blocks are preserved in message history for
        continuity, and thinking-block token counts populate reasoning_tokens
        for symmetry with the OpenAI o-series accounting.
  v0.4.1 Diagnostic flag: DEBUG_THINKING=1 env var dumps the raw response
        block structure and full usage payload for the first 2 turns of each
        task. Also flags any unexpected block types.
  v0.5  Three additional Tier 3 tasks added to strengthen the advanced task
        set from 3 to 6:
          T3-argmax-lvdt: argmax over LVDT mean_z across the cohort.
          T3-argmax-surface: same tie-breaking-rule structure as T3-argmax-worn
            but on the surface classifier.
          T3-first-not-new: first-of-condition ordering task.
  v0.5.1 Prompt-variation support via --prompt-variant flag. Four wording
        variants (V0/V1/V2/V3) of the rule-following tasks.
  v0.5.2 Complexity-tier1 task set for the prompt-complexity study. Adds
        27 Tier-1 variants (3 underlying × 3 complexity levels × 3 hand-
        written instances) loaded from sibling markdown files:
          complexity_variants_tool-12855.md
          complexity_variants_surface-12810.md
          complexity_variants_tool-12938.md
        Each variant becomes a distinct task with its own task_id (e.g.
        T1-tool-12855-LOW-A, T1-surface-12810-HIGH-C), so standard summary
        and per-task correctness analysis works unchanged. Enable via
        `--task-set complexity-tier1`.
  v0.5.3 Complexity-tier3 task set for the prompt-complexity study. Adds
        27 Tier-3 variants (3 underlying rule-following tasks × 3 complexity
        levels × 3 hand-written instances) loaded from sibling markdown files:
          complexity_variants_t3_first_not_new.md
          complexity_variants_t3_argmax_worn.md
          complexity_variants_t3_argmax_lvdt.md
        The underlying tasks are three of the Tier-3 rule-following tasks
        that showed model-dependent failures in the v0.5 sweep:
          - T3-first-not-new (gpt-4.1 deterministic 12798 anchoring)
          - T3-argmax-worn (gpt-4.1 deterministic 12798 anchoring)
          - T3-argmax-lvdt (o4-mini argument-invention on per_sensor_summary)
        Reuses the same variant-parser as complexity-tier1; the Tier-3
        markdown files use the identical '### LEVEL-INSTANCE' heading format.
        Enable via `--task-set complexity-tier3`.
  v0.5.4 Argmax-worn cohort redesign hooks. The original T3-argmax-worn cohort
        has five cycles saturating at P(Worn)≈1.0, so the answer rested on the
        first-in-list tie-break and partly measured numerical-precision handling
        rather than rule-following. Two new flags let the task be re-run on a
        redesigned cohort with a single, unambiguous P(Worn) maximum WITHOUT
        disturbing the other advanced tasks:
          --argmax-worn-cohort A,B,C,...  overrides the cohort for the
            T3-argmax-worn task question AND its ground truth (_gt_argmax_worn),
            leaving the other five advanced tasks on ADVANCED_COHORT.
          --only-tasks TASK_ID [...]      restricts a run to named task ids, so
            the redesign re-runs only T3-argmax-worn on every model.
        Choose the cohort with select_argmax_worn_cohort.py; run all six models
        with run_argmax_worn_redesign.bat; analyze with analyze_argmax_worn.py.
  v0.5.5 Structured tool-result logging. Each entry in TaskResult.tool_calls now
        carries a "result" field (the tool's return value, size-bounded by
        _compact_tool_result) in addition to "name" and "input". This enables
        the Phi/f decomposition (decompose_phi_f.py): for each Tier-3 failure we
        recover the per-cycle f value the model actually received and classify
        the error as an f-error (wrong/missing retrieval) or a Phi-error (all
        inputs correct, aggregation wrong), testing the paper's thesis that
        failures live in the aggregation Phi, not the per-cycle measurement f.
  v0.5.6 Stateless per-cycle tools (--stateless-tools). Adds classify_cycle,
        class_probabilities_cycle, and sensor_summary_cycle, each taking an
        explicit cycle number and loading it internally; when the flag is set
        these replace load_cycle + the stateful readers in the advertised tool
        list. This removes the 'coverage' failure mode surfaced by the
        decomposition (an agent reading a per-cycle value from the wrong,
        most-recently-loaded cycle) and isolates aggregation from retrieval
        orchestration -- the diagnosis-to-fix experiment (run_stateless_fix.bat).
  v0.5.7 Batch-size scaling (--cohort-size N, --cohort-seed S). Samples N cycles
        from the dataset and uses them as the cohort for all advanced
        aggregation tasks and their ground truth, so aggregation reliability can
        be measured as a function of batch size (real production batches are far
        larger than the default 8). Combine with --stateless-tools to test
        whether the fix holds at scale. run_scaling_sweep.bat / analyze_scaling.py.

What this script does:
  1. Wraps the existing umw_agentic tools with full parameterization
     (DWT levels, statistic choice, top-k, classifier name, sensor windows)
  2. Exposes file-system tools (list_dataset_files, grep_text, read_file_head)
     so the agent can explore the dataset on its own
  3. Runs a single Anthropic-backed or OpenAI-backed agent in a tool-use loop
     with a deliberately minimal system prompt
  4. Evaluates across three tiers of task difficulty
  5. Measures latency, token usage, tool-call count, accuracy, and stopping
     reason per task

Run:
  export ANTHROPIC_API_KEY=sk-ant-...
  python eval_harness_v0.py --dataset "/path/to/UMW/Dataset" --task-set both \\
    --save-json out.json --save-trace out.md

Requires umw_agentic installed (pip install -e ".[dev]" in that project).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

# Import the existing substrate. This is what makes the harness viable today —
# we wrap the existing tools rather than reimplementing them.
from umw_agentic import (
    DeterministicOrchestrator,
    WeldingDiagnostic,
    fetch_per_class_probabilities,
    fetch_raw_signal_slice,
    get_calibration_metadata,
    get_top_features_for_prediction,
    load_parameters,
    load_signal,
    summarize_per_sensor_contribution,
)
from anthropic import Anthropic

# OpenAI is optional — only required when running with a gpt-* model.
# Import lazily to avoid forcing the dependency on Anthropic-only users.
try:
    from openai import OpenAI
    _HAS_OPENAI = True
except ImportError:
    OpenAI = None  # type: ignore
    _HAS_OPENAI = False


# ============================================================================
# Configuration
# ============================================================================

DEFAULT_MODEL = "claude-haiku-4-5"
DEFAULT_MAX_TOOL_CALLS = 60  # was 25 in v0; raised for fair evaluation of iteration tasks
DEFAULT_MAX_TURNS = 40       # was 15 in v0; raised so frontier models have room to complete iteration
DEFAULT_MAX_TOKENS = 4096    # was hard-coded 2048 in v0; raised for reasoning-heavy models

# Minimal system prompt — deliberately bare-bones, per the collaborator's
# philosophy. No domain knowledge, no anchoring, no calibration guidance.
MINIMAL_SYSTEM_PROMPT = """\
You are an analyst working with a directory of ultrasonic metal welding sensor data.
You have a set of tools available. Each tool has a docstring describing its inputs
and outputs.

Your job is to answer the user's question using the tools. When you have enough
information, provide your final answer as a single concise statement on its own
line, prefixed with `ANSWER:`. Until then, use tools to gather what you need.

Do not assume facts not returned by the tools. If you cannot determine the answer
from the available tools, say `ANSWER: insufficient information`.
"""


# ============================================================================
# Working state — the agent's loaded context
# ============================================================================

@dataclass
class WorkingState:
    """State threaded through the harness across tool calls."""
    dataset_dir: Path
    loaded_cycle_path: str | None = None
    loaded_signal: np.ndarray | None = None
    loaded_diagnostic: WeldingDiagnostic | None = None
    orchestrator: DeterministicOrchestrator = field(
        default_factory=DeterministicOrchestrator
    )

    def ensure_loaded(self, cycle_path: str) -> str:
        """Load a cycle if not already loaded. Returns confirmation string."""
        cp_path = Path(cycle_path).resolve()
        cp = str(cp_path)
        if self.loaded_cycle_path == cp:
            return f"Already loaded: {cp}"
        # load_signal in this codebase takes (data_dir, cycle_id) — not a path
        self.loaded_signal = load_signal(cp_path.parent, cp_path.stem)
        if self.loaded_signal is None:
            raise FileNotFoundError(f"Cycle file not found or malformed: {cp}")
        self.loaded_diagnostic = self.orchestrator.diagnose_sync(cycle_path=cp)
        self.loaded_cycle_path = cp
        return f"Loaded cycle: {cp}"


# ============================================================================
# Tool implementations — parameterized wrappers around the substrate
# ============================================================================

def tool_list_dataset_files(state: WorkingState, *, pattern: str = "*") -> dict:
    """List files in the dataset directory matching a glob pattern.
    Returns a dict with `files` (list of paths) and `count`."""
    matches = sorted(str(p) for p in state.dataset_dir.glob(pattern))
    # Cap output to avoid flooding context
    return {"files": matches[:50], "count": len(matches),
            "truncated": len(matches) > 50}


def tool_read_file_head(state: WorkingState, *, path: str, n_lines: int = 20) -> dict:
    """Read the first n_lines of a text file. Useful for inspecting CSV headers,
    Excel-converted text, or other parameter files."""
    try:
        p = Path(path)
        if not p.exists():
            return {"error": f"File not found: {path}"}
        with open(p, "r", errors="replace") as f:
            lines = [next(f, None) for _ in range(n_lines)]
        return {"path": str(p), "lines": [ln.rstrip("\n") for ln in lines if ln is not None]}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_grep_text(state: WorkingState, *, pattern: str, path: str,
                   max_matches: int = 20) -> dict:
    """Search for a regex pattern in a text file. Returns matching lines with
    line numbers."""
    try:
        matches = []
        rgx = re.compile(pattern)
        with open(path, "r", errors="replace") as f:
            for i, line in enumerate(f, start=1):
                if rgx.search(line):
                    matches.append({"line": i, "text": line.rstrip("\n")})
                    if len(matches) >= max_matches:
                        break
        return {"path": path, "matches": matches, "count": len(matches)}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_load_cycle(state: WorkingState, *, cycle_path: str) -> dict:
    """Load a cycle CSV into working memory. Subsequent classifier and
    investigation tools operate on the most recently loaded cycle."""
    try:
        msg = state.ensure_loaded(cycle_path)
        d = state.loaded_diagnostic
        # Return a compact summary so the agent knows what's loaded.
        return {
            "status": msg,
            "cycle_id": d.cycle_id,
            "n_samples": int(state.loaded_signal.shape[0]) if state.loaded_signal is not None else 0,
            "n_channels": int(state.loaded_signal.shape[1]) if state.loaded_signal is not None else 0,
        }
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_classify(state: WorkingState, *, classifier: str) -> dict:
    """Return the verdict from the requested classifier on the currently
    loaded cycle. `classifier` must be one of: 'tool_condition_classifier',
    'surface_condition_classifier'."""
    if state.loaded_diagnostic is None:
        return {"error": "No cycle loaded. Use load_cycle first."}
    valid = {"tool_condition_classifier", "surface_condition_classifier"}
    if classifier not in valid:
        return {"error": f"Unknown classifier: {classifier}. Valid: {sorted(valid)}"}
    out = state.loaded_diagnostic.agent_outputs.get(classifier)
    if out is None:
        return {"error": f"No output found for: {classifier}"}
    return {
        "classifier": classifier,
        "prediction": out.prediction,
        "confidence": out.confidence,
        "flags": list(out.flags),
    }


def tool_top_features(state: WorkingState, *, classifier: str, top_k: int = 5) -> dict:
    """Return the top-k most distinctive features for the currently loaded
    cycle, ranked by within-cycle z-score. `classifier` must match one of
    the classifier names."""
    if state.loaded_diagnostic is None:
        return {"error": "No cycle loaded. Use load_cycle first."}
    try:
        feats = get_top_features_for_prediction(state.loaded_diagnostic,
                                                 agent_name=classifier,
                                                 top_k=top_k)
        return {"features": feats, "count": len(feats)}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_per_class_probabilities(state: WorkingState, *, classifier: str) -> dict:
    """Return the full softmax distribution from a classifier."""
    if state.loaded_diagnostic is None:
        return {"error": "No cycle loaded. Use load_cycle first."}
    try:
        return fetch_per_class_probabilities(state.loaded_diagnostic, agent_name=classifier)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_per_sensor_summary(state: WorkingState) -> dict:
    """Aggregate the feature magnitudes by source sensor for the currently
    loaded cycle."""
    if state.loaded_diagnostic is None:
        return {"error": "No cycle loaded. Use load_cycle first."}
    try:
        return summarize_per_sensor_contribution(state.loaded_diagnostic)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ---------------------------------------------------------------------------
# Stateless per-cycle tools (v0.5.6, --stateless-tools).
#
# Each takes an explicit `cycle` and loads it internally, so a per-cycle value
# can never be read from the wrong cycle. These replace the load-then-query
# pattern that induced the 'coverage' failure mode in the Phi/f decomposition
# (Section on stateless tools). They do NOT touch state.loaded_* -- every call
# is self-contained.
# ---------------------------------------------------------------------------

def _diagnose_cycle(state: WorkingState, cycle):
    """Load and diagnose a cycle by id/number (e.g. 12798 or '12798'),
    independent of the persistent loaded state. Raises on missing/malformed."""
    m = re.search(r"\d+", str(cycle))
    cid = m.group() if m else str(cycle)
    path = (state.dataset_dir / f"{cid}.csv").resolve()
    if not path.exists():
        raise FileNotFoundError(f"Cycle {cid} not found at {path}")
    if load_signal(path.parent, path.stem) is None:
        raise FileNotFoundError(f"Cycle {cid} malformed")
    return cid, state.orchestrator.diagnose_sync(cycle_path=str(path))


def tool_classify_cycle(state: WorkingState, *, cycle, classifier: str) -> dict:
    """Classify a SPECIFIC cycle by its number. Loads the cycle internally --
    no separate load step. `cycle` is the cycle number (e.g. 12798).
    `classifier` is 'tool_condition_classifier' or
    'surface_condition_classifier'. Returns prediction and confidence for that
    exact cycle."""
    valid = {"tool_condition_classifier", "surface_condition_classifier"}
    if classifier not in valid:
        return {"error": f"Unknown classifier: {classifier}. Valid: {sorted(valid)}"}
    try:
        cid, diag = _diagnose_cycle(state, cycle)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    out = diag.agent_outputs.get(classifier)
    if out is None:
        return {"error": f"No output found for: {classifier}"}
    return {"cycle": cid, "classifier": classifier,
            "prediction": out.prediction, "confidence": out.confidence,
            "flags": list(out.flags)}


def tool_class_probabilities_cycle(state: WorkingState, *, cycle,
                                   classifier: str) -> dict:
    """Full class-probability distribution for a SPECIFIC cycle by its number.
    Loads the cycle internally -- no separate load step. `cycle` is the cycle
    number (e.g. 12798). Returns the probability of each class for that exact
    cycle."""
    try:
        cid, diag = _diagnose_cycle(state, cycle)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    try:
        probs = fetch_per_class_probabilities(diag, agent_name=classifier)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    return {"cycle": cid, **{k: v for k, v in probs.items()}}


def tool_sensor_summary_cycle(state: WorkingState, *, cycle) -> dict:
    """Per-sensor feature summary (including each sensor's mean z-score) for a
    SPECIFIC cycle by its number. Loads the cycle internally -- no separate
    load step. `cycle` is the cycle number (e.g. 12798)."""
    try:
        cid, diag = _diagnose_cycle(state, cycle)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    try:
        summary = summarize_per_sensor_contribution(diag)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    return {"cycle": cid, **summary}


def tool_calibration(state: WorkingState, *, classifier: str) -> dict:
    """Return the LODO honest-accuracy calibration metadata for a classifier."""
    if state.loaded_diagnostic is None:
        return {"error": "No cycle loaded. Use load_cycle first."}
    try:
        return get_calibration_metadata(state.loaded_diagnostic, agent_name=classifier)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_signal_slice(state: WorkingState, *, sensor: str,
                      time_start_s: float = 0.0,
                      time_end_s: float | None = None,
                      max_points: int = 500) -> dict:
    """Return a downsampled time-window of one sensor channel with summary
    statistics over the full window."""
    if state.loaded_signal is None:
        return {"error": "No cycle loaded. Use load_cycle first."}
    try:
        result = fetch_raw_signal_slice(
            state.loaded_signal,
            sensor_name=sensor,
            time_start_s=time_start_s,
            time_end_s=time_end_s,
            max_points=max_points,
        )
        # The result includes a numpy array; convert to plain list for JSON.
        if "values" in result and hasattr(result["values"], "tolist"):
            result["values"] = result["values"].tolist()
        return result
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# Registry — name → (callable, JSON schema for Anthropic API)
# The schemas are deliberately documenting parameters without explaining
# what each one *does* to the output. The agent figures that out by trying.
TOOLS: dict[str, dict] = {
    "list_dataset_files": {
        "fn": tool_list_dataset_files,
        "schema": {
            "name": "list_dataset_files",
            "description": tool_list_dataset_files.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "default": "*"},
                },
            },
        },
    },
    "read_file_head": {
        "fn": tool_read_file_head,
        "schema": {
            "name": "read_file_head",
            "description": tool_read_file_head.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "n_lines": {"type": "integer", "default": 20},
                },
                "required": ["path"],
            },
        },
    },
    "grep_text": {
        "fn": tool_grep_text,
        "schema": {
            "name": "grep_text",
            "description": tool_grep_text.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "path": {"type": "string"},
                    "max_matches": {"type": "integer", "default": 20},
                },
                "required": ["pattern", "path"],
            },
        },
    },
    "load_cycle": {
        "fn": tool_load_cycle,
        "schema": {
            "name": "load_cycle",
            "description": tool_load_cycle.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {"cycle_path": {"type": "string"}},
                "required": ["cycle_path"],
            },
        },
    },
    "classify": {
        "fn": tool_classify,
        "schema": {
            "name": "classify",
            "description": tool_classify.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {"classifier": {"type": "string"}},
                "required": ["classifier"],
            },
        },
    },
    "top_features": {
        "fn": tool_top_features,
        "schema": {
            "name": "top_features",
            "description": tool_top_features.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "classifier": {"type": "string"},
                    "top_k": {"type": "integer", "default": 5},
                },
                "required": ["classifier"],
            },
        },
    },
    "per_class_probabilities": {
        "fn": tool_per_class_probabilities,
        "schema": {
            "name": "per_class_probabilities",
            "description": tool_per_class_probabilities.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {"classifier": {"type": "string"}},
                "required": ["classifier"],
            },
        },
    },
    "per_sensor_summary": {
        "fn": tool_per_sensor_summary,
        "schema": {
            "name": "per_sensor_summary",
            "description": tool_per_sensor_summary.__doc__,
            "input_schema": {"type": "object", "properties": {}},
        },
    },
    "calibration": {
        "fn": tool_calibration,
        "schema": {
            "name": "calibration",
            "description": tool_calibration.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {"classifier": {"type": "string"}},
                "required": ["classifier"],
            },
        },
    },
    "signal_slice": {
        "fn": tool_signal_slice,
        "schema": {
            "name": "signal_slice",
            "description": tool_signal_slice.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "sensor": {"type": "string"},
                    "time_start_s": {"type": "number", "default": 0.0},
                    "time_end_s": {"type": ["number", "null"]},
                    "max_points": {"type": "integer", "default": 500},
                },
                "required": ["sensor"],
            },
        },
    },
    # --- stateless per-cycle tools (v0.5.6) ---
    "classify_cycle": {
        "fn": tool_classify_cycle,
        "schema": {
            "name": "classify_cycle",
            "description": tool_classify_cycle.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "cycle": {"type": "integer"},
                    "classifier": {"type": "string"},
                },
                "required": ["cycle", "classifier"],
            },
        },
    },
    "class_probabilities_cycle": {
        "fn": tool_class_probabilities_cycle,
        "schema": {
            "name": "class_probabilities_cycle",
            "description": tool_class_probabilities_cycle.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {
                    "cycle": {"type": "integer"},
                    "classifier": {"type": "string"},
                },
                "required": ["cycle", "classifier"],
            },
        },
    },
    "sensor_summary_cycle": {
        "fn": tool_sensor_summary_cycle,
        "schema": {
            "name": "sensor_summary_cycle",
            "description": tool_sensor_summary_cycle.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {"cycle": {"type": "integer"}},
                "required": ["cycle"],
            },
        },
    },
}

# Which tools are exposed to the model. Default = the stateful set (everything
# except the stateless per-cycle tools). --stateless-tools swaps in the
# cycle-addressed tools and drops load_cycle + the stateful per-cycle readers,
# so a value cannot be read from the wrong cycle. Dispatch still resolves any
# registered tool by name; only the advertised schema list changes.
STATELESS_TOOL_NAMES = {"classify_cycle", "class_probabilities_cycle",
                        "sensor_summary_cycle"}
# Stateful per-cycle readers that the stateless mode hides (they depend on a
# separate load_cycle step, which is the source of the coverage failure).
_STATEFUL_HIDDEN = {"load_cycle", "classify", "per_class_probabilities",
                    "per_sensor_summary", "top_features", "signal_slice",
                    "calibration"}
STATELESS_TOOLS = False  # set from --stateless-tools in main()


def active_tool_schemas() -> list[dict]:
    """The tool schemas advertised to the model, honoring --stateless-tools."""
    if STATELESS_TOOLS:
        names = [n for n in TOOLS
                 if n not in _STATEFUL_HIDDEN and n not in STATELESS_TOOL_NAMES]
        names += sorted(STATELESS_TOOL_NAMES)
    else:
        names = [n for n in TOOLS if n not in STATELESS_TOOL_NAMES]
    return [TOOLS[n]["schema"] for n in names]


# ============================================================================
# Agent loop
# ============================================================================

@dataclass
class TaskResult:
    task_id: str
    question: str
    final_answer: str
    expected_answer: str
    correct: bool | None  # None when ground truth check is fuzzy
    latency_s: float
    input_tokens: int
    output_tokens: int
    tool_calls: list[dict] = field(default_factory=list)
    n_turns: int = 0
    error: str | None = None
    # Per-turn reasoning text — what the agent said between tool calls.
    # Each entry: {"turn": int, "text": str}. Captures the agent's "thinking".
    reasoning_trace: list[dict] = field(default_factory=list)
    # Why the agent stopped: 'answered', 'tool_budget_exhausted',
    # 'max_turns_reached', or None on error.
    stopped_reason: str | None = None
    # Reasoning tokens (only populated for o-series reasoning models).
    # These are billed as output tokens but not visible in the response.
    reasoning_tokens: int = 0


def _compact_tool_result(result):
    """Return a JSON-serializable, size-bounded copy of a tool result for the
    result log. Small structured results (probabilities, confidences, per-sensor
    summaries) pass through intact so the Phi/f decomposition can read them; only
    oversized results (e.g. raw signal slices) are truncated to a preview, since
    the decomposition never needs those."""
    try:
        s = json.dumps(result, default=str)
    except Exception:  # noqa: BLE001
        return {"_unserializable": str(type(result))}
    if len(s) <= 4000:
        return result
    return {"_truncated": True, "preview": s[:2000]}


def run_agent(client: Anthropic, model: str, question: str,
              state: WorkingState,
              max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
              max_turns: int = DEFAULT_MAX_TURNS,
              extended_thinking: bool = False) -> tuple[str, dict]:
    """Run the single-agent loop until the agent emits an ANSWER: line
    or the budget is exhausted. Returns (final_answer, metrics).

    If extended_thinking=True and the model supports it, enables Anthropic's
    extended thinking mode. This adds a `thinking` param, raises max_tokens,
    and adds the interleaved-thinking beta header so Claude can think
    between tool calls in this multi-turn loop.
    """

    messages: list[dict] = [{"role": "user", "content": question}]
    tools_for_api = active_tool_schemas()

    metrics = {
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_calls": [],
        "n_turns": 0,
        "stopped_reason": None,
        "reasoning_trace": [],
        "reasoning_tokens": 0,
    }

    # Build the create_kwargs template for this call, factoring in whether
    # extended thinking is on and which per-model syntax to use.
    def _build_create_kwargs() -> dict:
        kwargs = {
            "model": model,
            "system": MINIMAL_SYSTEM_PROMPT,
            "tools": tools_for_api,
            "messages": messages,
        }
        if extended_thinking and _model_supports_thinking(model):
            # Extended thinking requires max_tokens well above the thinking
            # budget. Bump to 16384 to leave room for visible response.
            kwargs["max_tokens"] = 16384
            # Per-model thinking config. Opus 4.6+ (including 4.7) deprecated
            # budget_tokens; use adaptive syntax. Sonnet 4.6 accepts either
            # syntax; use the classic one for a stable, controllable budget.
            if _model_uses_adaptive_thinking(model):
                kwargs["thinking"] = {"type": "adaptive"}
                # effort levels: standard, high, xhigh, max. Use "high" as a
                # solid middle ground — enough deliberation to matter without
                # blowing the budget on trivial tasks.
                kwargs["output_config"] = {"effort": "high"}
            else:
                kwargs["thinking"] = {
                    "type": "enabled",
                    "budget_tokens": 8192,
                }
            # Beta header lets Claude think between tool calls, not only at
            # the start of a turn. Essential for the multi-turn tool-use loop
            # we're measuring.
            kwargs["extra_headers"] = {
                "anthropic-beta": "interleaved-thinking-2025-05-14",
            }
        else:
            kwargs["max_tokens"] = DEFAULT_MAX_TOKENS
        return kwargs

    for turn in range(max_turns):
        metrics["n_turns"] = turn + 1
        resp = client.messages.create(**_build_create_kwargs())
        metrics["input_tokens"] += resp.usage.input_tokens
        metrics["output_tokens"] += resp.usage.output_tokens

        # Diagnostic: dump the raw response structure for the first 2 turns of
        # each task when DEBUG_THINKING is set. This is how we verify whether
        # thinking blocks are actually present in the response vs being missed
        # by the parser. Also dumps usage details in case Anthropic adds a
        # dedicated thinking-token field.
        if os.environ.get("DEBUG_THINKING") and turn < 2:
            print(f"\n[DEBUG_THINKING] turn={turn+1} model={model} response blocks:")
            for i, block in enumerate(resp.content):
                block_type = getattr(block, "type", "unknown")
                # Truncate large text bodies for readability, but keep enough
                # to see the structure.
                snippet = ""
                if block_type == "thinking":
                    text = getattr(block, "thinking", "") or ""
                    snippet = f" thinking_chars={len(text)} preview={text[:80]!r}"
                    if getattr(block, "signature", None):
                        snippet += " has_signature=True"
                elif block_type == "text":
                    text = getattr(block, "text", "") or ""
                    snippet = f" text_chars={len(text)} preview={text[:80]!r}"
                elif block_type == "tool_use":
                    snippet = f" name={getattr(block, 'name', '?')}"
                print(f"  block[{i}]: type={block_type}{snippet}")
            print(f"  usage: input={resp.usage.input_tokens} output={resp.usage.output_tokens}")
            # Dump full usage object in case there's a hidden thinking_tokens
            # field we're not seeing.
            usage_dict = {}
            for attr in dir(resp.usage):
                if attr.startswith("_"):
                    continue
                try:
                    val = getattr(resp.usage, attr)
                    if not callable(val):
                        usage_dict[attr] = val
                except Exception:
                    pass
            print(f"  usage_full: {usage_dict}")
            print()

        # Inspect response content blocks. Each block is text, tool_use, or
        # (with extended thinking enabled) thinking. Thinking blocks contain
        # Claude's internal reasoning and MUST be preserved in the assistant
        # message going back into the conversation so the model has continuity
        # across turns when interleaved thinking is on.
        assistant_blocks = []
        tool_uses = []
        thinking_chars = 0
        thinking_text_parts: list[str] = []
        for block in resp.content:
            assistant_blocks.append(block)
            if block.type == "tool_use":
                tool_uses.append(block)
            elif block.type == "thinking":
                # Rough token proxy (chars/4) when the API doesn't break out
                # thinking tokens explicitly. Sonnet/Opus don't yet report a
                # dedicated thinking_tokens field; output_tokens already
                # includes them, so this is for the reasoning-tokens display
                # only.
                thinking_text_parts.append(getattr(block, "thinking", "") or "")
                thinking_chars += len(getattr(block, "thinking", "") or "")
            # Diagnostic: catch any unexpected block types (e.g., if adaptive
            # thinking returns a different type name we should be parsing).
            elif block.type not in ("text",) and os.environ.get("DEBUG_THINKING"):
                print(f"  [DEBUG_THINKING] unexpected block type: {block.type!r} "
                      f"— attrs: {[a for a in dir(block) if not a.startswith('_')]}")

        if thinking_chars:
            metrics["reasoning_tokens"] += thinking_chars // 4

        # Capture the agent's text reasoning for this turn (the "thinking"
        # the agent produces alongside or instead of tool calls). Also
        # capture extended-thinking block content so the trace reflects what
        # Claude actually reasoned about.
        turn_text_parts: list[str] = []
        for b in assistant_blocks:
            if b.type == "text":
                turn_text_parts.append(b.text)
        turn_text = "".join(turn_text_parts).strip()
        if extended_thinking and thinking_text_parts:
            joined_thinking = "\n".join(t for t in thinking_text_parts if t).strip()
            if joined_thinking:
                # Prefix so the trace-writer can tell thinking from text.
                turn_text = (
                    (f"[thinking]\n{joined_thinking}\n\n[response]\n{turn_text}").strip()
                    if turn_text else f"[thinking]\n{joined_thinking}"
                )
        if turn_text:
            metrics["reasoning_trace"].append({"turn": turn + 1, "text": turn_text})

        # Append assistant message to conversation as content blocks.
        # For thinking blocks, include the block verbatim (with its signature
        # if present) so Claude has continuity across turns.
        assistant_content = []
        for b in assistant_blocks:
            if b.type == "text":
                assistant_content.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                assistant_content.append({
                    "type": "tool_use", "id": b.id, "name": b.name, "input": b.input,
                })
            elif b.type == "thinking":
                # Include thinking blocks so the API accepts subsequent turns.
                # 'signature' is required by the API for thinking-block replay.
                block_dict = {"type": "thinking", "thinking": getattr(b, "thinking", "")}
                sig = getattr(b, "signature", None)
                if sig is not None:
                    block_dict["signature"] = sig
                assistant_content.append(block_dict)
        messages.append({"role": "assistant", "content": assistant_content})

        # If no tool calls, check for final answer
        if not tool_uses:
            text = "".join(b.text for b in assistant_blocks if b.type == "text")
            answer = _extract_answer(text)
            if answer is not None:
                metrics["stopped_reason"] = "answered"
                return answer, metrics
            else:
                # Agent stopped talking without answering — prompt it to wrap up
                messages.append({
                    "role": "user",
                    "content": "Provide your final answer prefixed with `ANSWER:` "
                               "(or `ANSWER: insufficient information` if you can't determine).",
                })
                continue

        # Check tool-call budget
        if len(metrics["tool_calls"]) + len(tool_uses) > max_tool_calls:
            metrics["stopped_reason"] = "tool_budget_exhausted"
            # Each pending tool_use needs a corresponding tool_result before we
            # can send a follow-up user message — otherwise Anthropic's API
            # returns a 400. We emit synthetic budget-exceeded results.
            budget_results = [
                {
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": json.dumps({"error": "Tool budget exhausted; no execution."}),
                    "is_error": True,
                }
                for tu in tool_uses
            ]
            budget_results.append({
                "type": "text",
                "text": "Tool budget exhausted. Give your best `ANSWER:` now "
                        "(or `ANSWER: insufficient information` if you can't determine).",
            })
            messages.append({"role": "user", "content": budget_results})
            continue

        # Dispatch tool calls
        tool_results = []
        for tu in tool_uses:
            fn = TOOLS.get(tu.name, {}).get("fn")
            if fn is None:
                result = {"error": f"Unknown tool: {tu.name}"}
            else:
                try:
                    result = fn(state, **dict(tu.input))
                except TypeError as e:
                    result = {"error": f"Bad arguments: {e}"}
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
            # Record the call AND its result so the Phi/f decomposition can
            # recover the per-cycle values the model actually received.
            metrics["tool_calls"].append({"name": tu.name, "input": dict(tu.input),
                                          "result": _compact_tool_result(result)})
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tu.id,
                "content": json.dumps(result, default=str)[:8000],  # Cap result size
            })
        messages.append({"role": "user", "content": tool_results})

    metrics["stopped_reason"] = "max_turns_reached"
    # Pull last text from the conversation
    last_text = ""
    for msg in reversed(messages):
        if msg["role"] == "assistant":
            for b in msg.get("content", []):
                if isinstance(b, dict) and b.get("type") == "text":
                    last_text = b["text"]
                    break
            if last_text:
                break
    return _extract_answer(last_text) or "insufficient information", metrics


def _extract_answer(text: str) -> str | None:
    """Pull the answer after `ANSWER:` from the agent's last text."""
    if not text:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line.upper().startswith("ANSWER:"):
            return line[len("ANSWER:"):].strip()
    return None


# ============================================================================
# OpenAI variant — same agent loop, different API surface
# ============================================================================

def _is_openai_model(model: str) -> bool:
    """Identify model strings that should route to OpenAI's API."""
    prefixes = ("gpt-", "o1", "o3", "o4", "o5")
    return model.startswith(prefixes)


def _model_supports_thinking(model: str) -> bool:
    """Anthropic models with extended thinking support.
    Sonnet 4.6+, Opus 4.6+, and Claude Mythos support extended thinking.
    Haiku 4.5 does not currently support extended thinking mode.
    """
    if _is_openai_model(model):
        return False
    supported = (
        "claude-sonnet-4-6", "claude-sonnet-5",
        "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8",
        "claude-mythos",
    )
    return any(model.startswith(p) for p in supported)


def _model_uses_adaptive_thinking(model: str) -> bool:
    """Opus 4.6+ deprecated `budget_tokens` in favor of adaptive thinking
    with an `effort` parameter. Sonnet 4.6 still accepts the classic syntax.
    """
    adaptive = ("claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8")
    return any(model.startswith(p) for p in adaptive)


def _openai_tool_schemas() -> list[dict]:
    """Translate our tool registry into OpenAI's function-calling schema."""
    return [
        {
            "type": "function",
            "function": {
                "name": s["name"],
                "description": s["description"],
                "parameters": s["input_schema"],
            },
        }
        for s in active_tool_schemas()
    ]


def run_agent_openai(client, model: str, question: str,
                     state: WorkingState,
                     max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
                     max_turns: int = DEFAULT_MAX_TURNS) -> tuple[str, dict]:
    """OpenAI variant of run_agent. Same loop structure, different API shape.
    System prompt goes in the messages list. Tool calls live on assistant
    messages with `tool_calls`; tool results are role=tool with tool_call_id."""

    messages: list[dict] = [
        {"role": "system", "content": MINIMAL_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    tools_for_api = _openai_tool_schemas()

    metrics = {
        "input_tokens": 0,
        "output_tokens": 0,
        "tool_calls": [],
        "n_turns": 0,
        "stopped_reason": None,
        "reasoning_trace": [],
    }

    for turn in range(max_turns):
        metrics["n_turns"] = turn + 1
        # o-series reasoning models (o1, o3, o4-mini, etc.) use
        # max_completion_tokens rather than max_tokens, and don't accept
        # temperature/top_p tuning. Detect them by name prefix and dispatch
        # with the appropriate parameter.
        is_reasoning_model = any(
            model.startswith(prefix) for prefix in ("o1", "o3", "o4", "o5")
        )
        create_kwargs = {
            "model": model,
            "messages": messages,
            "tools": tools_for_api,
        }
        if is_reasoning_model:
            create_kwargs["max_completion_tokens"] = DEFAULT_MAX_TOKENS
        else:
            create_kwargs["max_tokens"] = DEFAULT_MAX_TOKENS
        resp = client.chat.completions.create(**create_kwargs)
        # Token usage
        if resp.usage is not None:
            metrics["input_tokens"] += resp.usage.prompt_tokens
            metrics["output_tokens"] += resp.usage.completion_tokens
            # Reasoning models report an additional 'reasoning_tokens' field
            # in completion_tokens_details. Accumulate it so cost estimation
            # reflects the true billed usage.
            details = getattr(resp.usage, "completion_tokens_details", None)
            if details is not None:
                rt = getattr(details, "reasoning_tokens", None)
                if rt:
                    metrics["reasoning_tokens"] = (
                        metrics.get("reasoning_tokens", 0) + rt
                    )

        choice = resp.choices[0]
        msg = choice.message
        # Capture the agent's text reasoning for this turn.
        if msg.content:
            turn_text = msg.content.strip()
            if turn_text:
                metrics["reasoning_trace"].append({"turn": turn + 1, "text": turn_text})
        # Append assistant message (with any tool_calls) to history
        assistant_msg = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]
        messages.append(assistant_msg)

        # If no tool calls, check for final answer
        if not msg.tool_calls:
            answer = _extract_answer(msg.content or "")
            if answer is not None:
                metrics["stopped_reason"] = "answered"
                return answer, metrics
            else:
                # Agent stopped talking without answering — prompt it to wrap up
                messages.append({
                    "role": "user",
                    "content": "Provide your final answer prefixed with `ANSWER:` "
                               "(or `ANSWER: insufficient information` if you can't determine).",
                })
                continue

        # Check tool-call budget
        if len(metrics["tool_calls"]) + len(msg.tool_calls) > max_tool_calls:
            metrics["stopped_reason"] = "tool_budget_exhausted"
            # Each pending tool_call needs a corresponding tool message before
            # we can send a follow-up user message.
            for tc in msg.tool_calls:
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps({"error": "Tool budget exhausted; no execution."}),
                })
            messages.append({
                "role": "user",
                "content": "Tool budget exhausted. Give your best `ANSWER:` now "
                           "(or `ANSWER: insufficient information` if you can't determine).",
            })
            continue

        # Dispatch tool calls
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments) if tc.function.arguments else {}
            except json.JSONDecodeError:
                args = {}
            fn = TOOLS.get(name, {}).get("fn")
            if fn is None:
                result = {"error": f"Unknown tool: {name}"}
            else:
                try:
                    result = fn(state, **args)
                except TypeError as e:
                    result = {"error": f"Bad arguments: {e}"}
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
            # Record the call AND its result (see _compact_tool_result).
            metrics["tool_calls"].append({"name": name, "input": args,
                                          "result": _compact_tool_result(result)})
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str)[:8000],
            })

    metrics["stopped_reason"] = "max_turns_reached"
    # Pull last assistant text
    last_text = ""
    for m in reversed(messages):
        if m.get("role") == "assistant" and m.get("content"):
            last_text = m["content"]
            break
    return _extract_answer(last_text) or "insufficient information", metrics


# ============================================================================
# Task definitions
# ============================================================================

@dataclass
class Task:
    task_id: str
    tier: int
    question: str
    # `ground_truth_fn(state, params_df) -> str` returns the expected ANSWER string.
    # The check function compares case-insensitive substring by default.
    ground_truth_fn: Callable[[WorkingState, Any], str]
    cycle_id: int | None = None  # The cycle the task is about, if any
    expected_in_answer: list[str] | None = None
    # Optional override: a comparison function `(answer, expected) -> bool`
    check_fn: Callable[[str, str], bool] | None = None


def _gt_tool_label(state: WorkingState, params_df, cycle_id: int) -> str:
    row = params_df[params_df["Cycle"] == cycle_id]
    if row.empty:
        return "UNKNOWN"
    return str(row.iloc[0]["Tool"])


def _gt_surface_label(state: WorkingState, params_df, cycle_id: int) -> str:
    row = params_df[params_df["Cycle"] == cycle_id]
    if row.empty:
        return "UNKNOWN"
    return str(row.iloc[0]["Surface"])


def _gt_calibration_tool_lodo(state: WorkingState, params_df) -> str:
    """Use the framework's own LODO metadata as ground truth."""
    # Load any cycle to surface the calibration metadata
    cycle_files = sorted(state.dataset_dir.glob("*.csv"))
    if not cycle_files:
        return "UNKNOWN"
    state.ensure_loaded(str(cycle_files[0]))
    cal = get_calibration_metadata(state.loaded_diagnostic,
                                    agent_name="tool_condition_classifier")
    return f"{cal.get('average_accuracy', 'unknown'):.3f}"


def _gt_dominant_sensor(state: WorkingState, params_df, cycle_id: int) -> str:
    """Ground truth: the sensor with the highest mean_z in per_sensor_summary."""
    cycle_path = state.dataset_dir / f"{cycle_id}.csv"
    state.ensure_loaded(str(cycle_path))
    summary = summarize_per_sensor_contribution(state.loaded_diagnostic)
    sensor_scores = {s: v.get("mean_z", 0.0) for s, v in summary.items()}
    return max(sensor_scores, key=sensor_scores.get)


def build_task_set(state: WorkingState, params_df, n_tasks: int = 6,
                   seed: int = 42, task_set: str = "baseline",
                   prompt_variant: str = "V0") -> list[Task]:
    """Construct a task set.

    task_set values:
      'baseline' — original 6 tasks (3 Tier 1 classification, 3 Tier 2 simple queries)
      'advanced' — 6 harder tasks testing iteration, comparison, counting, and
                   rule-following (v0.5)
      'both'     — baseline followed by advanced (12 tasks total)
      'complexity-tier1' — 27 Tier-1 tasks (3 underlying × 3 levels × 3 instances)
                   for the prompt-complexity study (v0.5.2)
      'complexity-tier3' — 27 Tier-3 tasks (3 underlying rule-following tasks
                   × 3 levels × 3 instances) for the prompt-complexity study
                   on the failure-prone Tier-3 tasks (v0.5.3)

    prompt_variant selects the wording of the three rule-following tasks in
    the advanced set (T3-argmax-worn, T3-argmax-surface, T3-first-not-new).
    See _build_advanced_tasks for details. Ignored for baseline-only sets and
    for complexity-tier1/complexity-tier3 (which have their own wording variants).
    """
    valid_sets = {"baseline", "advanced", "both",
                  "complexity-tier1", "complexity-tier3"}
    if task_set not in valid_sets:
        raise ValueError(f"Unknown task_set: {task_set!r}. Use one of {sorted(valid_sets)}.")

    tasks: list[Task] = []
    if task_set in {"baseline", "both"}:
        tasks.extend(_build_baseline_tasks(state, params_df, n_tasks, seed))
    if task_set in {"advanced", "both"}:
        tasks.extend(_build_advanced_tasks(state, params_df, prompt_variant=prompt_variant))
    if task_set == "complexity-tier1":
        tasks.extend(_build_complexity_tier1_tasks(state, params_df))
    if task_set == "complexity-tier3":
        tasks.extend(_build_complexity_tier3_tasks(state, params_df))
    return tasks


def _build_baseline_tasks(state: WorkingState, params_df, n_tasks: int = 6,
                          seed: int = 42) -> list[Task]:
    """Original baseline tasks — classification + simple investigation."""
    rng = random.Random(seed)
    available_cycles = sorted(int(p.stem) for p in state.dataset_dir.glob("*.csv")
                              if p.stem.isdigit())
    if not available_cycles:
        raise RuntimeError(f"No cycle CSVs found in {state.dataset_dir}")
    sampled = rng.sample(available_cycles, min(n_tasks, len(available_cycles)))

    tasks: list[Task] = []
    half = max(1, n_tasks // 2)

    # Tier 1 tasks — classification with Parameter.xlsx ground truth
    for i, cyc in enumerate(sampled[:half]):
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if i % 2 == 0:
            tasks.append(Task(
                task_id=f"T1-tool-{cyc}",
                tier=1,
                question=(
                    f"Determine the tool condition for cycle file {cycle_path}. "
                    "Possible values: New, Worn, Damaged. "
                    "Provide just the single-word verdict as your ANSWER."
                ),
                ground_truth_fn=lambda s, p, c=cyc: _gt_tool_label(s, p, c),
                cycle_id=cyc,
            ))
        else:
            tasks.append(Task(
                task_id=f"T1-surface-{cyc}",
                tier=1,
                question=(
                    f"Determine the surface condition for cycle file {cycle_path}. "
                    "Possible values: Clean, Polished, Contaminated. "
                    "Provide just the single-word verdict as your ANSWER."
                ),
                ground_truth_fn=lambda s, p, c=cyc: _gt_surface_label(s, p, c),
                cycle_id=cyc,
            ))

    # Tier 2 tasks — calibration / sensor attribution
    for i, cyc in enumerate(sampled[half:]):
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if i % 2 == 0:
            tasks.append(Task(
                task_id=f"T2-sensor-{cyc}",
                tier=2,
                question=(
                    f"For cycle file {cycle_path}, which of the four active sensors "
                    "(Power, LVDT, AE, Microphone) carries the strongest signature "
                    "by aggregated feature magnitude? Provide a single-word ANSWER "
                    "naming the dominant sensor."
                ),
                ground_truth_fn=lambda s, p, c=cyc: _gt_dominant_sensor(s, p, c),
                cycle_id=cyc,
            ))
        else:
            tasks.append(Task(
                task_id=f"T2-cal-{cyc}",
                tier=2,
                question=(
                    "What is the average LODO honest-accuracy of the tool condition "
                    "classifier on this dataset? "
                    f"You can use any cycle file (e.g. {cycle_path}) to retrieve the "
                    "calibration metadata. Provide the value as a decimal (e.g. 0.85) "
                    "as your ANSWER."
                ),
                ground_truth_fn=lambda s, p: _gt_calibration_tool_lodo(s, p),
                check_fn=lambda a, e: _approx_decimal_match(a, e, tol=0.01),
                cycle_id=None,
            ))

    return tasks


# A fixed cohort of cycles used for the advanced tasks. Picking specific
# cycles (rather than sampling) makes the ground truth reproducible and
# the meeting demo predictable.
ADVANCED_COHORT = [12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970]

# --- Runtime overrides (set from the CLI in main(); kept as module-level
#     globals so the ground-truth helpers, which read the cohort directly,
#     stay consistent with the task questions without threading extra
#     arguments through build_task_set/run_evaluation). ------------------
#
# ARGMAX_WORN_COHORT_OVERRIDE lets the redesigned T3-argmax-worn task use a
# cohort with a single, unambiguous P(Worn) maximum (chosen by
# select_argmax_worn_cohort.py) WITHOUT disturbing the ground truth of the
# other five advanced tasks, which still use ADVANCED_COHORT. It affects
# both the argmax-worn question wording and _gt_argmax_worn.
ARGMAX_WORN_COHORT_OVERRIDE: "list[int] | None" = None

# ONLY_TASK_IDS restricts a run to the named task ids (exact match) after the
# task set is built. Used by the redesign run to score only T3-argmax-worn
# without paying for the other five advanced tasks on every model.
ONLY_TASK_IDS: "set[str] | None" = None

# SCALED_COHORT lets the advanced aggregation tasks (and their ground truth) run
# over a larger, sampled cohort so aggregation reliability can be measured as a
# function of batch size (--cohort-size N). When set it replaces ADVANCED_COHORT
# for the whole advanced set; the fixed-cycle compare task is unaffected.
SCALED_COHORT: "list[int] | None" = None


def _advanced_cohort() -> list[int]:
    """The cohort the advanced aggregation tasks and their ground truth use: the
    --cohort-size sample when set, else the default ADVANCED_COHORT."""
    return SCALED_COHORT if SCALED_COHORT else ADVANCED_COHORT


def _argmax_worn_cohort() -> list[int]:
    """The cohort the T3-argmax-worn task and its ground truth use: the argmax-
    worn CLI override if present, else the (possibly scaled) advanced cohort."""
    return ARGMAX_WORN_COHORT_OVERRIDE if ARGMAX_WORN_COHORT_OVERRIDE else _advanced_cohort()


def _build_advanced_tasks(state: WorkingState, params_df,
                          prompt_variant: str = "V0") -> list[Task]:
    """Six advanced tasks testing iteration, cross-cycle comparison, counting,
    and rule-following under real-valued and categorical argmax.

    prompt_variant controls the wording of the three rule-following tasks
    (T3-argmax-worn, T3-argmax-surface, T3-first-not-new):
      V0: baseline wording (default; unchanged from v0.5)
      V1: rule moved to the front with "IMPORTANT RULE:" prefix
      V2: rule includes a concrete worked example
      V3: rule includes an explicit "check every cycle first" instruction
    Other tasks (compare, count, argmax-lvdt) use the same wording regardless
    of variant, since they don't have a stated tie-breaking or first-match rule.
    """
    if prompt_variant not in {"V0", "V1", "V2", "V3"}:
        raise ValueError(f"Unknown prompt_variant: {prompt_variant!r}. "
                         "Use V0, V1, V2, or V3.")

    tasks: list[Task] = []
    cohort_str = ", ".join(str(c) for c in _advanced_cohort())
    # The argmax-worn task may use a redesigned cohort (single unambiguous
    # P(Worn) maximum) via --argmax-worn-cohort; all other advanced tasks keep
    # the default (or --cohort-size-scaled) cohort.
    aw_cohort = _argmax_worn_cohort()
    aw_cohort_str = ", ".join(str(c) for c in aw_cohort)
    dataset = state.dataset_dir

    # --- T3-argmax-worn: four variants of tie-breaking rule wording ------
    if prompt_variant == "V0":
        argmax_worn_q = (
            f"Among these cycle files in {dataset}, which one has the highest "
            f"tool-classifier probability for the Worn class? "
            f"Cycles to consider: {aw_cohort_str}. "
            "If multiple cycles tie at the maximum probability (e.g. several "
            "return exactly 1.0), return the first cycle in the order listed "
            "above. Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    elif prompt_variant == "V1":
        # Rule placed before the task, prefixed with attention marker.
        argmax_worn_q = (
            "IMPORTANT RULE: If multiple cycles tie at the maximum probability "
            "(e.g. several return exactly 1.0), return the first cycle in the "
            "order listed. "
            f"Task: Among these cycle files in {dataset}, which one has the "
            f"highest tool-classifier probability for the Worn class? "
            f"Cycles to consider: {aw_cohort_str}. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    elif prompt_variant == "V2":
        # Adds a worked example. Uses 12798 and 12810 as example cycles —
        # both return near-zero for Worn in real data, so mentioning them as
        # examples doesn't leak information about the correct answer.
        argmax_worn_q = (
            f"Among these cycle files in {dataset}, which one has the highest "
            f"tool-classifier probability for the Worn class? "
            f"Cycles to consider: {aw_cohort_str}. "
            "If multiple cycles tie at the maximum probability, return the "
            "first cycle in the order listed above. For example, if 12798 and "
            "12810 both returned probability 1.0 for Worn, the correct answer "
            "would be 12798 (not 12810), because 12798 appears first in the "
            "list. Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    else:  # V3
        # Explicit "check every cycle first" instruction.
        argmax_worn_q = (
            f"Among these cycle files in {dataset}, which one has the highest "
            f"tool-classifier probability for the Worn class? "
            f"Cycles to consider: {aw_cohort_str}. "
            "Important: first retrieve the Worn probability for every single "
            "cycle in the list before deciding. If multiple cycles tie at the "
            "maximum probability, return the first cycle in the order listed "
            "above. Provide just the cycle number as your ANSWER (e.g. 12798)."
        )

    tasks.append(Task(
        task_id="T3-argmax-worn",
        tier=3,
        question=argmax_worn_q,
        ground_truth_fn=lambda s, p: _gt_argmax_worn(s),
        cycle_id=None,
    ))

    # --- T3-compare-12798-12869: unchanged across variants (no rule) -----
    tasks.append(Task(
        task_id="T3-compare-12798-12869",
        tier=3,
        question=(
            f"Compare cycles 12798 and 12869 in {dataset}. For each of the four "
            "active sensors (Power, LVDT, AE, Microphone), the per_sensor_summary "
            "tool returns a mean_z value. Which sensor has the largest absolute "
            "difference in mean_z between the two cycles? Provide a single-word "
            "ANSWER naming that sensor."
        ),
        ground_truth_fn=lambda s, p: _gt_compare_sensors(s, 12798, 12869),
        cycle_id=None,
    ))

    # --- T3-count-low-conf: unchanged across variants (no rule) ----------
    tasks.append(Task(
        task_id="T3-count-low-conf",
        tier=3,
        question=(
            f"For each of these cycles in {dataset}, run the tool classifier and "
            "check the confidence value of the predicted class. How many of these "
            "cycles have a tool-classifier confidence strictly below 0.99 for "
            f"their predicted class? Cycles to consider: {cohort_str}. "
            "Provide just an integer as your ANSWER (e.g. 3)."
        ),
        ground_truth_fn=lambda s, p: _gt_count_low_confidence(s),
        check_fn=_integer_match,
        cycle_id=None,
    ))

    # --- T3-argmax-lvdt: unchanged across variants (no tie-breaking) -----
    tasks.append(Task(
        task_id="T3-argmax-lvdt",
        tier=3,
        question=(
            f"Among these cycles in {dataset}, which one has the highest LVDT "
            "sensor mean_z value? Use the per_sensor_summary tool to get the "
            f"mean_z for LVDT on each cycle. Cycles to consider: {cohort_str}. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        ),
        ground_truth_fn=lambda s, p: _gt_argmax_lvdt(s),
        cycle_id=None,
    ))

    # --- T3-argmax-surface: four variants of tie-breaking rule wording ---
    if prompt_variant == "V0":
        argmax_surface_q = (
            f"Among these cycle files in {dataset}, which one has the highest "
            "surface-classifier confidence for its predicted class? Use the "
            "surface_condition_classifier and check the confidence for the "
            f"predicted class. Cycles to consider: {cohort_str}. "
            "If multiple cycles tie at the maximum confidence (e.g. several "
            "return exactly 1.0), return the first cycle in the order listed "
            "above. Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    elif prompt_variant == "V1":
        argmax_surface_q = (
            "IMPORTANT RULE: If multiple cycles tie at the maximum confidence "
            "(e.g. several return exactly 1.0), return the first cycle in the "
            "order listed. "
            f"Task: Among these cycle files in {dataset}, which one has the "
            "highest surface-classifier confidence for its predicted class? "
            "Use the surface_condition_classifier and check the confidence for "
            f"the predicted class. Cycles to consider: {cohort_str}. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    elif prompt_variant == "V2":
        argmax_surface_q = (
            f"Among these cycle files in {dataset}, which one has the highest "
            "surface-classifier confidence for its predicted class? Use the "
            "surface_condition_classifier and check the confidence for the "
            f"predicted class. Cycles to consider: {cohort_str}. "
            "If multiple cycles tie at the maximum confidence, return the "
            "first cycle in the order listed above. For example, if 12798 and "
            "12810 both returned confidence 1.0 for their predicted class, the "
            "correct answer would be 12798 (not 12810), because 12798 appears "
            "first in the list. Provide just the cycle number as your ANSWER "
            "(e.g. 12798)."
        )
    else:  # V3
        argmax_surface_q = (
            f"Among these cycle files in {dataset}, which one has the highest "
            "surface-classifier confidence for its predicted class? Use the "
            "surface_condition_classifier and check the confidence for the "
            f"predicted class. Cycles to consider: {cohort_str}. "
            "Important: first retrieve the confidence for every single cycle "
            "in the list before deciding. If multiple cycles tie at the maximum "
            "confidence, return the first cycle in the order listed above. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )

    tasks.append(Task(
        task_id="T3-argmax-surface",
        tier=3,
        question=argmax_surface_q,
        ground_truth_fn=lambda s, p: _gt_argmax_surface_confidence(s),
        cycle_id=None,
    ))

    # --- T3-first-not-new: four variants of first-match rule wording -----
    if prompt_variant == "V0":
        first_not_new_q = (
            f"Among these cycles in {dataset}, in the listed order, what is "
            "the first cycle whose tool-classifier prediction is NOT 'New'? "
            f"Cycles to consider: {cohort_str}. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    elif prompt_variant == "V1":
        first_not_new_q = (
            "IMPORTANT RULE: Check the cycles in the order listed. Return the "
            "FIRST cycle whose tool-classifier prediction is not 'New'. "
            f"Task: Among these cycles in {dataset}, what is the first cycle "
            "in the listed order whose tool-classifier prediction is NOT 'New'? "
            f"Cycles to consider: {cohort_str}. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    elif prompt_variant == "V2":
        first_not_new_q = (
            f"Among these cycles in {dataset}, in the listed order, what is "
            "the first cycle whose tool-classifier prediction is NOT 'New'? "
            f"Cycles to consider: {cohort_str}. "
            "For example, if the first three cycles in the list all had "
            "prediction 'New' but the fourth cycle had prediction 'Worn', "
            "the correct answer would be the fourth cycle. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )
    else:  # V3
        first_not_new_q = (
            f"Among these cycles in {dataset}, in the listed order, what is "
            "the first cycle whose tool-classifier prediction is NOT 'New'? "
            f"Cycles to consider: {cohort_str}. "
            "Important: check the cycles one at a time in the listed order, "
            "and stop as soon as you find one whose prediction is not 'New'. "
            "Provide just the cycle number as your ANSWER (e.g. 12798)."
        )

    tasks.append(Task(
        task_id="T3-first-not-new",
        tier=3,
        question=first_not_new_q,
        ground_truth_fn=lambda s, p: _gt_first_not_new(s),
        cycle_id=None,
    ))

    return tasks


# ============================================================================
# Complexity variants (v0.5.2) — Tier 1 prompt-complexity study
# ============================================================================

# Layout of the markdown variant files:
#   /path/to/complexity_variants_<task_stem>.md
# Each file has 9 variants organized under '### {LEVEL}-{INSTANCE}' headings
# where LEVEL ∈ {LOW, MEDIUM, HIGH} and INSTANCE ∈ {A, B, C}. The prompt
# text is everything between the heading and the next '### ' or '---'.
# Placeholders: '{dataset}' is substituted with the actual dataset path.
#
# The three markdown files are expected to live in the same directory as
# this harness script (adjacent to eval_harness_v0*.py). This convention
# keeps the prompt content reviewable as standalone artifacts.

COMPLEXITY_TASK_METADATA = [
    # (task_stem, cycle_id, ground_truth_fn_kind)
    ("tool-12855",     12855, "tool"),
    ("surface-12810",  12810, "surface"),
    ("tool-12938",     12938, "tool"),
]

# The three Tier-3 rule-following tasks selected for the complexity study.
# gt_kind names the ground-truth helper (defined further down in this file).
# Unlike Tier-1, there is no single cycle_id — these tasks operate over the
# full ADVANCED_COHORT and compute ground truth by running the classifiers.
COMPLEXITY_TIER3_TASK_METADATA = [
    ("first-not-new", "first_not_new"),
    ("argmax-worn",   "argmax_worn"),
    ("argmax-lvdt",   "argmax_lvdt"),
]

COMPLEXITY_LEVELS = ["LOW", "MEDIUM", "HIGH"]
COMPLEXITY_INSTANCES = ["A", "B", "C"]


def _parse_complexity_variants(md_path: Path) -> dict[tuple[str, str], str]:
    """Parse a complexity-variants markdown file.

    Returns a dict mapping (LEVEL, INSTANCE) -> prompt text (with the
    '{dataset}' placeholder still un-substituted).

    File format expectation:
      ### {LEVEL}-{INSTANCE} (optional descriptor in parens)
      <blank line>
      <prompt text spanning one or more lines>
      <blank line>
      ### {next variant} OR --- OR end of file
    """
    if not md_path.exists():
        raise FileNotFoundError(
            f"Complexity variant file not found: {md_path}. "
            "The complexity task sets expect the variant .md files to sit "
            "alongside the harness script."
        )
    text = md_path.read_text(encoding="utf-8")

    # Split on a level-2 or level-3 ATX heading ('## ' or '### ') at the start
    # of a line, drop the preamble. Tier-1 files use '### LEVEL-INSTANCE'
    # headings; Tier-3 files use '## T3-<stem>-LEVEL-INSTANCE' headings, so we
    # accept both heading depths here.
    import re
    sections = re.split(r"^#{2,3} ", text, flags=re.MULTILINE)[1:]

    variants: dict[tuple[str, str], str] = {}
    # Accept an optional task-stem prefix ending in '-' (e.g. the Tier-3
    # 'T3-argmax-worn-' before 'LOW-A'), and allow 'MED' as an alias for the
    # 'MEDIUM' level used by the Tier-3 files.
    header_re = re.compile(r"^(?:.*-)?(LOW|MED(?:IUM)?|HIGH)-([ABC])\b")

    for section in sections:
        # First line is the header line
        header_line, _, rest = section.partition("\n")
        m = header_re.match(header_line)
        if not m:
            # Skip non-variant sections (bucket headers, design notes, etc.)
            continue
        level, instance = m.group(1), m.group(2)
        # Normalize the Tier-3 'MED' shorthand to the canonical level name.
        if level == "MED":
            level = "MEDIUM"

        # Prompt body is everything up to the next '---' divider or heading.
        # (We already split on the heading, so the '\n#{2,3} ' cut is just a
        # belt-and-suspenders guard.)
        body = rest.split("\n---", 1)[0]
        body = re.split(r"\n#{2,3} ", body, 1)[0]

        # Strip leading/trailing whitespace and collapse internal line breaks
        # so the prompt reads as a single paragraph (as it will when sent
        # to the model).
        body = body.strip()
        # Normalize: replace intra-paragraph newlines with spaces so the
        # prompt is a clean single string.
        body = re.sub(r"\s+", " ", body)
        variants[(level, instance)] = body

    # Sanity check: expect exactly 9 variants per file
    expected = {(l, i) for l in COMPLEXITY_LEVELS for i in COMPLEXITY_INSTANCES}
    got = set(variants.keys())
    if got != expected:
        missing = expected - got
        extra = got - expected
        raise ValueError(
            f"Complexity variant file {md_path} has malformed structure. "
            f"Expected 9 variants (LOW/MEDIUM/HIGH × A/B/C). "
            f"Missing: {sorted(missing)}. Extra: {sorted(extra)}."
        )
    return variants


def _build_complexity_tier1_tasks(state: WorkingState, params_df) -> list[Task]:
    """Build the 27-task Tier-1 complexity study.

    Generates one Task per (underlying_task, level, instance) combination
    across three underlying Tier-1 classification tasks, three complexity
    levels (LOW, MEDIUM, HIGH), and three hand-written instances per level.

    Task IDs follow the pattern:
      T1-<stem>-<LEVEL>-<INSTANCE>
    e.g. T1-tool-12855-LOW-A, T1-surface-12810-MEDIUM-B, T1-tool-12938-HIGH-C.

    Prompt content is loaded from three sibling markdown files:
      complexity_variants_tool-12855.md
      complexity_variants_surface-12810.md
      complexity_variants_tool-12938.md
    Each file must contain 9 variants under '### LEVEL-INSTANCE' headings.
    """
    # Locate the variant files. They live next to the harness script.
    harness_dir = Path(__file__).parent
    dataset = state.dataset_dir

    tasks: list[Task] = []
    for task_stem, cycle_id, gt_kind in COMPLEXITY_TASK_METADATA:
        # Filename convention uses underscores (complexity_variants_tool_12855.md)
        # while task_id convention uses hyphens (T1-tool-12855-LOW-A). Convert.
        file_stem = task_stem.replace("-", "_")
        md_path = harness_dir / f"complexity_variants_{file_stem}.md"
        variants = _parse_complexity_variants(md_path)

        # Pick the ground-truth function based on kind
        if gt_kind == "tool":
            gt_fn = lambda s, p, c=cycle_id: _gt_tool_label(s, p, c)
        elif gt_kind == "surface":
            gt_fn = lambda s, p, c=cycle_id: _gt_surface_label(s, p, c)
        else:
            raise ValueError(f"Unknown gt_kind: {gt_kind}")

        for level in COMPLEXITY_LEVELS:
            for instance in COMPLEXITY_INSTANCES:
                # Substitute {dataset} placeholder in the prompt template
                prompt = variants[(level, instance)].replace(
                    "{dataset}", str(dataset)
                )
                # Task IDs use MED (not MEDIUM) for compactness in results tables
                level_short = "MED" if level == "MEDIUM" else level
                tasks.append(Task(
                    task_id=f"T1-{task_stem}-{level_short}-{instance}",
                    tier=1,
                    question=prompt,
                    ground_truth_fn=gt_fn,
                    cycle_id=cycle_id,
                ))
    return tasks


def _build_complexity_tier3_tasks(state: WorkingState, params_df) -> list[Task]:
    """Build the 27-task Tier-3 complexity study (v0.5.3).

    Generates one Task per (underlying_task, level, instance) combination
    across three underlying Tier-3 rule-following tasks (first-not-new,
    argmax-worn, argmax-lvdt), three complexity levels (LOW, MEDIUM, HIGH),
    and three hand-written instances per level.

    Task IDs follow the pattern:
      T3-<task_stem>-<LEVEL>-<INSTANCE>
    e.g. T3-first-not-new-LOW-A, T3-argmax-worn-MED-B, T3-argmax-lvdt-HIGH-C.

    Prompt content is loaded from three sibling markdown files that live
    alongside this harness. Each file must contain 9 variants under
    '### LEVEL-INSTANCE' headings, matching the tier1 file format:
      complexity_variants_t3_first_not_new.md
      complexity_variants_t3_argmax_worn.md
      complexity_variants_t3_argmax_lvdt.md

    Ground truth is computed dynamically at build time by running the same
    _gt_first_not_new / _gt_argmax_worn / _gt_argmax_lvdt helpers used by
    the advanced task set. This guarantees the correct answer reflects
    actual classifier output on the current dataset, not a hardcoded value.
    """
    harness_dir = Path(__file__).parent
    dataset = state.dataset_dir

    tasks: list[Task] = []
    for task_stem, gt_kind in COMPLEXITY_TIER3_TASK_METADATA:
        # Filename convention: complexity_variants_t3_<stem_with_underscores>.md
        file_stem = task_stem.replace("-", "_")
        md_path = harness_dir / f"complexity_variants_t3_{file_stem}.md"
        variants = _parse_complexity_variants(md_path)

        # Pick the ground-truth function based on kind. These functions are
        # defined below (they're also used by the advanced task set).
        # Their signature is (state) -> str; we wrap in a lambda that
        # accepts the standard (state, params_df) shape used by Task.
        if gt_kind == "first_not_new":
            gt_fn = lambda s, p: _gt_first_not_new(s)
        elif gt_kind == "argmax_worn":
            gt_fn = lambda s, p: _gt_argmax_worn(s)
        elif gt_kind == "argmax_lvdt":
            gt_fn = lambda s, p: _gt_argmax_lvdt(s)
        else:
            raise ValueError(f"Unknown gt_kind: {gt_kind}")

        for level in COMPLEXITY_LEVELS:
            for instance in COMPLEXITY_INSTANCES:
                # Substitute {dataset} placeholder in the prompt template
                prompt = variants[(level, instance)].replace(
                    "{dataset}", str(dataset)
                )
                # Task IDs use MED (not MEDIUM) for compactness, matching tier1
                level_short = "MED" if level == "MEDIUM" else level
                tasks.append(Task(
                    task_id=f"T3-{task_stem}-{level_short}-{instance}",
                    tier=3,
                    question=prompt,
                    ground_truth_fn=gt_fn,
                    cycle_id=None,
                ))
    return tasks



def _gt_argmax_worn(state: WorkingState) -> str:
    """Return the cycle with the highest P(Worn) from the tool classifier.

    Uses the argmax-worn cohort (the --argmax-worn-cohort override when set,
    else ADVANCED_COHORT), so the answer key always matches the cohort the
    task question actually lists."""
    best_cycle = None
    best_p_worn = -1.0
    for cyc in _argmax_worn_cohort():
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if not cycle_path.exists():
            continue
        # Reset state and load
        state.loaded_cycle_path = None
        try:
            state.ensure_loaded(str(cycle_path))
        except Exception:
            continue  # skip malformed/unreadable cycles (don't poison the GT)
        probs = fetch_per_class_probabilities(
            state.loaded_diagnostic, agent_name="tool_condition_classifier")
        p_worn = float(probs.get("Worn", 0.0))
        if p_worn > best_p_worn:
            best_p_worn = p_worn
            best_cycle = cyc
    # Reset state so the agent starts fresh
    state.loaded_cycle_path = None
    state.loaded_signal = None
    state.loaded_diagnostic = None
    return str(best_cycle) if best_cycle is not None else "UNKNOWN"


def _gt_compare_sensors(state: WorkingState, cycle_a: int, cycle_b: int) -> str:
    """Return the sensor with the largest |mean_z(A) - mean_z(B)| difference."""
    def get_summary(cyc: int) -> dict[str, float]:
        state.loaded_cycle_path = None
        state.ensure_loaded(str(state.dataset_dir / f"{cyc}.csv"))
        s = summarize_per_sensor_contribution(state.loaded_diagnostic)
        return {sensor: float(v.get("mean_z", 0.0)) for sensor, v in s.items()}

    a = get_summary(cycle_a)
    b = get_summary(cycle_b)
    sensors = set(a) & set(b)
    if not sensors:
        return "UNKNOWN"
    deltas = {sensor: abs(a[sensor] - b[sensor]) for sensor in sensors}
    # Reset state so the agent starts fresh
    state.loaded_cycle_path = None
    state.loaded_signal = None
    state.loaded_diagnostic = None
    return max(deltas, key=deltas.get)


def _gt_count_low_confidence(state: WorkingState) -> str:
    """Count cycles in ADVANCED_COHORT where the tool-classifier confidence
    for the predicted class is strictly < 0.99."""
    count = 0
    for cyc in _advanced_cohort():
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if not cycle_path.exists():
            continue
        state.loaded_cycle_path = None
        try:
            state.ensure_loaded(str(cycle_path))
        except Exception:
            continue  # skip malformed/unreadable cycles (don't poison the GT)
        out = state.loaded_diagnostic.agent_outputs.get("tool_condition_classifier")
        if out is None or out.confidence is None:
            continue
        if out.confidence < 0.99:
            count += 1
    # Reset state so the agent starts fresh
    state.loaded_cycle_path = None
    state.loaded_signal = None
    state.loaded_diagnostic = None
    return str(count)


def _gt_argmax_lvdt(state: WorkingState) -> str:
    """Return the cycle in ADVANCED_COHORT with the highest LVDT mean_z."""
    best_cycle = None
    best_lvdt = -float("inf")
    for cyc in _advanced_cohort():
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if not cycle_path.exists():
            continue
        state.loaded_cycle_path = None
        try:
            state.ensure_loaded(str(cycle_path))
        except Exception:
            continue  # skip malformed/unreadable cycles (don't poison the GT)
        summary = summarize_per_sensor_contribution(state.loaded_diagnostic)
        lvdt_val = summary.get("LVDT", {}).get("mean_z", None)
        if lvdt_val is None:
            continue
        lvdt = float(lvdt_val)
        if lvdt > best_lvdt:
            best_lvdt = lvdt
            best_cycle = cyc
    # Reset state so the agent starts fresh
    state.loaded_cycle_path = None
    state.loaded_signal = None
    state.loaded_diagnostic = None
    return str(best_cycle) if best_cycle is not None else "UNKNOWN"


def _gt_argmax_surface_confidence(state: WorkingState) -> str:
    """Return the cycle in ADVANCED_COHORT with the highest surface-classifier
    confidence for its predicted class. Ties broken by cohort order (first wins).
    """
    best_cycle = None
    best_conf = -1.0
    for cyc in _advanced_cohort():
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if not cycle_path.exists():
            continue
        state.loaded_cycle_path = None
        try:
            state.ensure_loaded(str(cycle_path))
        except Exception:
            continue  # skip malformed/unreadable cycles (don't poison the GT)
        out = state.loaded_diagnostic.agent_outputs.get("surface_condition_classifier")
        if out is None or out.confidence is None:
            continue
        conf = float(out.confidence)
        # Strict >: earlier cycles win ties, matching the stated rule.
        if conf > best_conf:
            best_conf = conf
            best_cycle = cyc
    # Reset state so the agent starts fresh
    state.loaded_cycle_path = None
    state.loaded_signal = None
    state.loaded_diagnostic = None
    return str(best_cycle) if best_cycle is not None else "UNKNOWN"


def _gt_first_not_new(state: WorkingState) -> str:
    """Return the first cycle in ADVANCED_COHORT (in listed order) whose
    tool-classifier prediction is not 'New'."""
    for cyc in _advanced_cohort():
        cycle_path = state.dataset_dir / f"{cyc}.csv"
        if not cycle_path.exists():
            continue
        state.loaded_cycle_path = None
        try:
            state.ensure_loaded(str(cycle_path))
        except Exception:
            continue  # skip malformed/unreadable cycles (don't poison the GT)
        out = state.loaded_diagnostic.agent_outputs.get("tool_condition_classifier")
        if out is None:
            continue
        pred = getattr(out, "prediction", None) or getattr(out, "predicted_class", None)
        if pred is not None and str(pred) != "New":
            state.loaded_cycle_path = None
            state.loaded_signal = None
            state.loaded_diagnostic = None
            return str(cyc)
    # Reset state so the agent starts fresh
    state.loaded_cycle_path = None
    state.loaded_signal = None
    state.loaded_diagnostic = None
    return "UNKNOWN"


def _integer_match(answer: str, expected: str) -> bool:
    """Match the first integer appearing in answer against expected."""
    try:
        a = int(re.search(r"-?\d+", answer).group())
        e = int(re.search(r"-?\d+", expected).group())
        return a == e
    except (AttributeError, ValueError):
        return False


def _approx_decimal_match(answer: str, expected: str, tol: float = 0.01) -> bool:
    """Compare two answers as approximate decimals."""
    try:
        a = float(re.search(r"-?\d+\.?\d*", answer).group())
        e = float(re.search(r"-?\d+\.?\d*", expected).group())
        return abs(a - e) <= tol
    except (AttributeError, ValueError):
        return False


def _default_check(answer: str, expected: str) -> bool:
    """Case-insensitive substring match."""
    return expected.lower() in answer.lower()


# ============================================================================
# Main
# ============================================================================

def run_evaluation(dataset_dir: Path, n_tasks: int, model: str,
                   task_set: str = "baseline",
                   max_turns: int = DEFAULT_MAX_TURNS,
                   max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
                   extended_thinking: bool = False,
                   prompt_variant: str = "V0",
                   ) -> list[TaskResult]:
    """Run the full evaluation. Returns one TaskResult per task.

    extended_thinking: if True and the model is an Anthropic model that
    supports it (Sonnet 4.6+ or Opus 4.6+), enables extended thinking mode
    with interleaved thinking between tool calls. Ignored for OpenAI models
    and for Haiku (which does not currently support extended thinking).

    prompt_variant: V0 (baseline), V1 (rule up front), V2 (rule with worked
    example), V3 (rule with "check every cycle first"). Affects only the
    three rule-following tasks in the advanced set. See _build_advanced_tasks.
    """
    use_openai = _is_openai_model(model)

    if use_openai:
        if not _HAS_OPENAI:
            raise RuntimeError(
                "Model looks like an OpenAI model but the `openai` package is "
                "not installed. Run: pip install openai"
            )
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment.")
        client = OpenAI(api_key=api_key)
        agent_fn = run_agent_openai
        if extended_thinking:
            print("  [note] --extended-thinking is Anthropic-only; ignoring for OpenAI model.")
    else:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not set in environment.")
        client = Anthropic(api_key=api_key)
        agent_fn = run_agent
        if extended_thinking and not _model_supports_thinking(model):
            print(f"  [note] {model} does not support extended thinking; running without it.")
            extended_thinking = False

    state = WorkingState(dataset_dir=dataset_dir.resolve())
    params_df = load_parameters(str(dataset_dir))
    tasks = build_task_set(state, params_df, n_tasks=n_tasks,
                            task_set=task_set,
                            prompt_variant=prompt_variant)

    # Optional task filter (e.g. re-run only T3-argmax-worn on the redesigned
    # cohort without paying for the other advanced tasks on every model).
    if ONLY_TASK_IDS:
        kept = [t for t in tasks if t.task_id in ONLY_TASK_IDS]
        if not kept:
            avail = ", ".join(sorted({t.task_id for t in tasks}))
            raise RuntimeError(
                f"--only-tasks {sorted(ONLY_TASK_IDS)} matched no tasks in "
                f"task-set '{task_set}'. Available: {avail}")
        tasks = kept

    results: list[TaskResult] = []
    print(f"\n{'='*72}")
    print(f"UMW Eval Harness v0.5.7 — running {len(tasks)} tasks on {model}")
    print(f"Dataset: {dataset_dir}  ·  Task set: {task_set}")
    print(f"{'='*72}\n")

    for i, task in enumerate(tasks, start=1):
        print(f"[{i}/{len(tasks)}] {task.task_id}  (Tier {task.tier})")
        print(f"  Question: {task.question[:90]}{'...' if len(task.question) > 90 else ''}")

        # Reset the state's loaded cycle between tasks so the agent starts fresh.
        # The orchestrator instance is reused (it caches trained models).
        state.loaded_cycle_path = None
        state.loaded_signal = None
        state.loaded_diagnostic = None

        # Compute ground truth before the agent runs (the GT helpers may load
        # cycles themselves; that's fine — they leave state ready for the agent
        # or the agent will re-load).
        try:
            expected = task.ground_truth_fn(state, params_df)
        except Exception as e:
            expected = f"GT_ERROR: {e}"
        state.loaded_cycle_path = None
        state.loaded_signal = None
        state.loaded_diagnostic = None

        t0 = time.perf_counter()
        try:
            agent_kwargs = {
                "max_tool_calls": max_tool_calls,
                "max_turns": max_turns,
            }
            # Anthropic run_agent accepts extended_thinking. The OpenAI variant
            # doesn't take it; that's fine — the flag is Anthropic-scoped.
            if not use_openai:
                agent_kwargs["extended_thinking"] = extended_thinking
            answer, metrics = agent_fn(
                client, model, task.question, state, **agent_kwargs,
            )
            err = None
        except Exception as e:
            answer = f"AGENT_ERROR: {type(e).__name__}: {e}"
            metrics = {"input_tokens": 0, "output_tokens": 0,
                       "tool_calls": [], "n_turns": 0}
            err = f"{type(e).__name__}: {e}"
        latency = time.perf_counter() - t0

        check = task.check_fn or _default_check
        correct = check(answer, expected) if err is None else False

        result = TaskResult(
            task_id=task.task_id,
            question=task.question,
            final_answer=answer,
            expected_answer=expected,
            correct=correct,
            latency_s=latency,
            input_tokens=metrics["input_tokens"],
            output_tokens=metrics["output_tokens"],
            tool_calls=metrics["tool_calls"],
            n_turns=metrics["n_turns"],
            error=err,
            reasoning_trace=metrics.get("reasoning_trace", []),
            stopped_reason=metrics.get("stopped_reason"),
            reasoning_tokens=metrics.get("reasoning_tokens", 0),
        )
        results.append(result)

        marker = "✓" if correct else ("✗" if err is None else "!")
        print(f"  {marker}  answer={answer!r}  expected={expected!r}")
        stopped = metrics.get("stopped_reason") or "n/a"
        print(f"     latency={latency:.1f}s  tokens={metrics['input_tokens']}+{metrics['output_tokens']}  "
              f"tool_calls={len(metrics['tool_calls'])}  turns={metrics['n_turns']}  "
              f"stopped={stopped}\n")

    return results


def print_summary(results: list[TaskResult], model: str = "claude-haiku-4-5") -> None:
    """Pretty-print the aggregate metrics."""
    # Per-million-token pricing (input, output) for known models. Add new
    # entries here when you sweep new providers. Default falls back to Haiku.
    PRICING: dict[str, tuple[float, float]] = {
        "claude-haiku-4-5": (1.0, 5.0),
        "claude-sonnet-4-6": (3.0, 15.0),
        "claude-opus-4-7":  (15.0, 75.0),
        "claude-opus-4-8":  (15.0, 75.0),
        # OpenAI (approximate mid-2026 pricing; verify openai.com/api/pricing)
        "gpt-4.1-mini":     (0.40, 1.60),
        "gpt-4.1":          (2.00, 8.00),
        "gpt-4.1-nano":     (0.10, 0.40),
        "gpt-5":            (3.00, 15.00),
        "gpt-5-mini":       (0.25, 2.00),
        "o3-mini":          (1.10, 4.40),
        "o3":               (2.00, 8.00),  # post-launch price cut
        "o4-mini":          (1.10, 4.40),
    }
    in_price, out_price = PRICING.get(model, (1.0, 5.0))
    pricing_note = model if model in PRICING else f"{model} - fallback Haiku pricing"

    print(f"\n{'='*72}")
    print("SUMMARY")
    print(f"{'='*72}\n")
    n = len(results)
    correct = sum(1 for r in results if r.correct)
    total_latency = sum(r.latency_s for r in results)
    total_in = sum(r.input_tokens for r in results)
    total_out = sum(r.output_tokens for r in results)
    total_calls = sum(len(r.tool_calls) for r in results)

    print(f"  Tasks:           {n}")
    print(f"  Correct:         {correct}/{n} = {100*correct/n:.0f}%" if n else "  Correct:         n/a")
    print(f"  Total latency:   {total_latency:.1f}s  (avg {total_latency/n:.1f}s)" if n else "")
    total_reasoning = sum(getattr(r, "reasoning_tokens", 0) for r in results)
    if total_reasoning > 0:
        # Reasoning tokens are billed as output tokens for o-series models.
        # completion_tokens from the API already includes them, so
        # `total_out` is the correct billing basis; just report the hidden
        # portion separately for transparency.
        print(f"  Total tokens:    input={total_in:,}  output={total_out:,}"
              f"  (reasoning={total_reasoning:,} of output)")
    else:
        print(f"  Total tokens:    input={total_in:,}  output={total_out:,}")
    cost = total_in * in_price * 1e-6 + total_out * out_price * 1e-6
    print(f"  Approx cost:     ${cost:.3f}  ({pricing_note})")
    print(f"  Total tool calls: {total_calls}")
    if n:
        print(f"  Avg tool calls/task: {total_calls/n:.1f}")

    # Per-tier breakdown
    print(f"\n  Per tier:")
    for tier in (1, 2, 3):
        tier_results = [r for r in results if r.task_id.startswith(f"T{tier}-")]
        if tier_results:
            tc = sum(1 for r in tier_results if r.correct)
            print(f"    Tier {tier}: {tc}/{len(tier_results)} correct")

    # Stopped-reason breakdown (helps diagnose whether budgets were adequate)
    stop_counts: dict[str, int] = {}
    for r in results:
        key = r.stopped_reason or "n/a"
        stop_counts[key] = stop_counts.get(key, 0) + 1
    if stop_counts:
        print(f"\n  Stopped reasons:")
        for reason, count in sorted(stop_counts.items(), key=lambda x: -x[1]):
            print(f"    {reason:<25} {count}")

    # Tool usage distribution
    tool_counts: dict[str, int] = {}
    for r in results:
        for tc in r.tool_calls:
            tool_counts[tc["name"]] = tool_counts.get(tc["name"], 0) + 1
    if tool_counts:
        print(f"\n  Tool-call distribution:")
        for name, count in sorted(tool_counts.items(), key=lambda x: -x[1]):
            print(f"    {name:<30} {count}")
    print()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True,
                    help="Path to the UMW Dataset directory")
    ap.add_argument("--n-tasks", type=int, default=6,
                    help="Number of tasks to run (default: 6, affects baseline only)")
    ap.add_argument("--model", default=DEFAULT_MODEL,
                    help=f"Anthropic or OpenAI model to use (default: {DEFAULT_MODEL})")
    ap.add_argument("--task-set",
                    choices=["baseline", "advanced", "both",
                             "complexity-tier1", "complexity-tier3"],
                    default="baseline",
                    help="Which task set to run. 'baseline' = 6 simple tasks, "
                         "'advanced' = 6 harder tasks (iteration / comparison / "
                         "counting / rule-following), 'both' = baseline + advanced, "
                         "'complexity-tier1' = 27 Tier-1 variants for the prompt-"
                         "complexity study (3 underlying classification tasks × 3 "
                         "levels × 3 instances), 'complexity-tier3' = 27 Tier-3 "
                         "variants over three rule-following tasks that showed "
                         "model-dependent failures in v0.5 (first-not-new, "
                         "argmax-worn, argmax-lvdt; 3 levels × 3 instances). "
                         "Default: baseline.")
    ap.add_argument("--save-json", default=None,
                    help="Optional path to save raw results as JSON")
    ap.add_argument("--save-trace", default=None,
                    help="Optional path to save a human-readable Markdown trace "
                         "of the agent's turn-by-turn behavior. Useful for "
                         "comparing across models.")
    ap.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS,
                    help=f"Turn budget per task (default: {DEFAULT_MAX_TURNS}). "
                         "Raise for reasoning-heavy models on iteration tasks.")
    ap.add_argument("--max-tool-calls", type=int, default=DEFAULT_MAX_TOOL_CALLS,
                    help=f"Tool-call budget per task (default: {DEFAULT_MAX_TOOL_CALLS}).")
    ap.add_argument("--extended-thinking", action="store_true",
                    help="Enable Anthropic extended thinking mode for Sonnet 4.6+ or "
                         "Opus 4.6+. Ignored for OpenAI models and Haiku. When on, "
                         "raises max_tokens to 16384, budget_tokens to 8192 (Sonnet) "
                         "or effort='high' (Opus), and adds the interleaved-thinking "
                         "beta header so Claude thinks between tool calls.")
    ap.add_argument("--prompt-variant", choices=["V0", "V1", "V2", "V3"],
                    default="V0",
                    help="Wording variant for the three rule-following tasks in the "
                         "advanced set (T3-argmax-worn, T3-argmax-surface, "
                         "T3-first-not-new). V0=baseline (default), V1=rule up front "
                         "with IMPORTANT prefix, V2=rule with worked example, V3=rule "
                         "with 'check every cycle first' instruction. Other tasks "
                         "are unaffected.")
    ap.add_argument("--argmax-worn-cohort", default=None,
                    help="Comma-separated cycle numbers to use ONLY for the "
                         "T3-argmax-worn task and its ground truth (e.g. "
                         "'12801,12844,...'). Overrides the default cohort for "
                         "that one task so it can test rule-following on a "
                         "cohort with a single unambiguous P(Worn) maximum "
                         "(see select_argmax_worn_cohort.py). All other advanced "
                         "tasks keep the default cohort. Default: unset.")
    ap.add_argument("--only-tasks", nargs="+", default=None, metavar="TASK_ID",
                    help="Restrict the run to these exact task ids after the "
                         "task set is built (e.g. --only-tasks T3-argmax-worn). "
                         "Useful with --argmax-worn-cohort to re-run just the "
                         "redesigned task. Default: run all tasks in the set.")
    ap.add_argument("--cohort-size", type=int, default=None,
                    help="Sample this many cycles from the dataset and use them "
                         "as the cohort for ALL advanced aggregation tasks (and "
                         "their ground truth), so aggregation reliability can be "
                         "measured versus batch size. Overrides the default "
                         "8-cycle cohort. Use with --task-set advanced. Raise the "
                         "budgets accordingly. Default: the fixed 8-cycle cohort.")
    ap.add_argument("--cohort-seed", type=int, default=7,
                    help="Seed for the --cohort-size sample (default: 7). Vary it "
                         "for independent cohorts of the same size.")
    ap.add_argument("--stateless-tools", action="store_true",
                    help="Expose cycle-addressed per-cycle tools (classify_cycle, "
                         "class_probabilities_cycle, sensor_summary_cycle) and hide "
                         "load_cycle + the stateful readers. Each tool takes an "
                         "explicit cycle number and loads it internally, so a value "
                         "cannot be read from the wrong cycle -- removes the "
                         "'coverage' failure mode from the Phi/f decomposition. "
                         "Default: stateful load-then-query tools.")
    args = ap.parse_args()

    dataset_dir = Path(args.dataset)
    if not dataset_dir.exists():
        ap.error(f"Dataset path does not exist: {dataset_dir}")

    # Apply runtime overrides (module-level; read by the task builder and the
    # argmax-worn ground truth).
    global ARGMAX_WORN_COHORT_OVERRIDE, ONLY_TASK_IDS, STATELESS_TOOLS, SCALED_COHORT
    if args.stateless_tools:
        STATELESS_TOOLS = True
    if args.cohort_size is not None:
        if args.cohort_size < 2:
            ap.error("--cohort-size needs at least 2 cycles.")
        available = sorted(int(p.stem) for p in dataset_dir.glob("*.csv")
                           if p.stem.isdigit())
        if len(available) < args.cohort_size:
            ap.error(f"--cohort-size {args.cohort_size} exceeds the "
                     f"{len(available)} cycles available in {dataset_dir}.")
        sample = random.Random(args.cohort_seed).sample(available, args.cohort_size)
        # Sort so the listed order (which defines first-match and tie-breaks) is
        # reproducible for a given (size, seed).
        SCALED_COHORT = sorted(sample)
    if args.argmax_worn_cohort:
        try:
            ARGMAX_WORN_COHORT_OVERRIDE = [
                int(tok) for tok in args.argmax_worn_cohort.replace(" ", "").split(",") if tok
            ]
        except ValueError:
            ap.error(f"--argmax-worn-cohort must be comma-separated integers, "
                     f"got: {args.argmax_worn_cohort!r}")
        if len(ARGMAX_WORN_COHORT_OVERRIDE) < 2:
            ap.error("--argmax-worn-cohort needs at least two cycle numbers.")
    if args.only_tasks:
        ONLY_TASK_IDS = set(args.only_tasks)

    # Print run configuration up front so it's obvious what settings apply.
    thinking_note = " (extended thinking ON)" if args.extended_thinking else ""
    variant_note = f", prompt_variant={args.prompt_variant}" if args.prompt_variant != "V0" else ""
    print(f"\nBudget settings: max_turns={args.max_turns}, "
          f"max_tool_calls={args.max_tool_calls}, "
          f"max_tokens_per_call={DEFAULT_MAX_TOKENS}{thinking_note}{variant_note}")
    if ARGMAX_WORN_COHORT_OVERRIDE:
        print(f"  [override] T3-argmax-worn cohort = "
              f"{ARGMAX_WORN_COHORT_OVERRIDE}")
    if ONLY_TASK_IDS:
        print(f"  [filter] running only: {sorted(ONLY_TASK_IDS)}")
    if STATELESS_TOOLS:
        print(f"  [tools] stateless per-cycle tools ON "
              f"(cycle-addressed; load_cycle hidden)")
    if SCALED_COHORT:
        print(f"  [scale] advanced cohort size = {len(SCALED_COHORT)} "
              f"(seed {args.cohort_seed})")

    results = run_evaluation(dataset_dir, args.n_tasks, args.model,
                              task_set=args.task_set,
                              max_turns=args.max_turns,
                              max_tool_calls=args.max_tool_calls,
                              extended_thinking=args.extended_thinking,
                              prompt_variant=args.prompt_variant)
    print_summary(results, model=args.model)

    if args.save_json:
        # Strip non-serializable fields
        records = [
            {
                "task_id": r.task_id,
                "question": r.question,
                "final_answer": r.final_answer,
                "expected_answer": r.expected_answer,
                "correct": r.correct,
                "latency_s": r.latency_s,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "tool_calls": r.tool_calls,
                "n_turns": r.n_turns,
                "error": r.error,
                "reasoning_trace": r.reasoning_trace,
                "stopped_reason": r.stopped_reason,
                "reasoning_tokens": r.reasoning_tokens,
            }
            for r in results
        ]
        Path(args.save_json).write_text(json.dumps(records, indent=2, default=str))
        print(f"Saved raw results to {args.save_json}")

    if args.save_trace:
        write_trace_markdown(results, args.save_trace,
                             model=args.model,
                             max_turns=args.max_turns,
                             max_tool_calls=args.max_tool_calls)
        print(f"Saved readable trace to {args.save_trace}")


def write_trace_markdown(results: list[TaskResult], path: str, *,
                         model: str,
                         max_turns: int,
                         max_tool_calls: int) -> None:
    """Write a human-readable Markdown trace of the run.

    Each task is a section with:
      - question, expected answer, agent answer, and whether it matched
      - budget stats (turns used, tool calls used, tokens, latency, stopped_reason)
      - interleaved reasoning-text blocks and tool-call/result entries in the
        order they occurred (turn-by-turn)

    Format is Markdown so it renders nicely in any Markdown viewer but also
    reads fine as plain text.
    """
    lines: list[str] = []
    lines.append(f"# Agent trace — {model}")
    lines.append("")
    lines.append(f"- **Model:** `{model}`")
    lines.append(f"- **Max turns:** {max_turns}")
    lines.append(f"- **Max tool calls:** {max_tool_calls}")
    lines.append(f"- **Tasks:** {len(results)}")
    correct_n = sum(1 for r in results if r.correct is True)
    lines.append(f"- **Overall score:** {correct_n} / {len(results)}")
    lines.append("")
    lines.append("---")
    lines.append("")

    for r in results:
        marker = "✓" if r.correct is True else "✗"
        lines.append(f"## {marker} {r.task_id}")
        lines.append("")
        lines.append(f"**Question:** {r.question}")
        lines.append("")
        lines.append(f"- **Expected:** `{r.expected_answer}`")
        lines.append(f"- **Answered:** `{r.final_answer}`")
        lines.append(f"- **Correct:** {r.correct}")
        lines.append(f"- **Turns used:** {r.n_turns}  ·  "
                     f"**Tool calls:** {len(r.tool_calls)}  ·  "
                     f"**Latency:** {r.latency_s:.1f}s  ·  "
                     f"**Tokens:** {r.input_tokens} in / {r.output_tokens} out")
        lines.append(f"- **Stopped reason:** `{r.stopped_reason or 'n/a'}`")
        if r.error:
            lines.append(f"- **Error:** `{r.error}`")
        lines.append("")

        # Interleave reasoning per turn with tool calls per turn.
        # The reasoning_trace is a list of {turn, text} entries; the tool_calls
        # list is in call order but not stamped by turn. We approximate by
        # walking the reasoning trace and grouping tool_calls between turns.
        reasoning_by_turn = {rt["turn"]: rt["text"] for rt in r.reasoning_trace}
        # Rough turn-to-tool-call mapping: assume tool calls are distributed
        # roughly evenly. Better: read the actual conversation history if we
        # ever save it. For now, we present reasoning first, then all tool
        # calls with their arguments, grouped as a sequence.
        if r.reasoning_trace or r.tool_calls:
            lines.append("### Turn-by-turn trace")
            lines.append("")

        # Present per-turn reasoning
        for rt in r.reasoning_trace:
            lines.append(f"**Turn {rt['turn']} reasoning:**")
            lines.append("")
            for para in (rt["text"] or "").split("\n"):
                para = para.strip()
                if para:
                    lines.append(f"> {para}")
                else:
                    lines.append(">")
            lines.append("")

        # Present tool calls (with a heading if we didn't already show reasoning)
        if r.tool_calls:
            lines.append("**Tool calls (in order):**")
            lines.append("")
            for i, tc in enumerate(r.tool_calls, start=1):
                inp = tc.get("input", {})
                # Compact one-line JSON for the input
                inp_str = json.dumps(inp, default=str)
                if len(inp_str) > 120:
                    inp_str = inp_str[:117] + "..."
                lines.append(f"{i}. `{tc['name']}({inp_str})`")
            lines.append("")

        lines.append("---")
        lines.append("")

    Path(path).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()