"""
MCP server for the UMW agentic framework.

Wraps the commit-1 engines and investigation tools as MCP tools, so any
MCP-compatible client (Claude Desktop, the MCP Inspector, an LLM API call
with MCP support, or a custom Python client) can invoke them through the
standardized protocol.

Tool granularity:

  COARSE (one tool that does everything):
    - diagnose_cycle: run the full pipeline on one cycle path, return narrative.

  FINE (one tool per capability, composable by smart clients):
    - extract_features: run only Sensor Analyst
    - classify_tool_condition: run only the Tool Condition Classifier
    - classify_surface_condition: run only the Surface Condition Classifier
    - get_per_class_probabilities: investigation tool from commit 1
    - get_top_features: investigation tool from commit 1
    - get_per_sensor_summary: investigation tool from commit 1
    - get_signal_slice: investigation tool from commit 1

Transport: stdio (for Claude Desktop / local subprocess use). Streamable-HTTP
is supported by FastMCP if you call run(transport="streamable-http") instead;
not the default for v0.

Run:
    python -m umw_agentic.server                  # stdio (default)
    python -m umw_agentic.server --transport http # streamable-http on port 8000

Claude Desktop config snippet (paste into claude_desktop_config.json):
    {
      "mcpServers": {
        "umw-agentic": {
          "command": "python",
          "args": ["-m", "umw_agentic.server"]
        }
      }
    }
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .core import WeldingDiagnostic
from .features import CHANNEL_NAMES, load_signal
from .investigation import (
    InvestigationError,
    fetch_per_class_probabilities,
    fetch_raw_signal_slice,
    get_calibration_metadata,
    get_top_features_for_prediction,
    summarize_per_sensor_contribution,
)
from .orchestrator import DeterministicOrchestrator
from .reports import format_text_report


# ============================================================
# LOGGING
# ============================================================
# IMPORTANT: stdio servers must NEVER write to stdout (that's the protocol
# channel). All logs go to stderr or to a log file. We configure logging to
# stderr only — FastMCP handles this correctly by default, but we double-check.

logger = logging.getLogger("umw_agentic.server")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)


# ============================================================
# SERVER + SHARED STATE
# ============================================================

mcp = FastMCP("umw-agentic")

# Single orchestrator instance shared across all tool invocations.
# FastMCP runs tool handlers concurrently; the orchestrator and the
# trained models inside it are thread-safe for inference (sklearn models
# are read-only at predict time).
_orchestrator = DeterministicOrchestrator()

# Per-cycle diagnostic cache. Investigation tools take a cycle_path and look
# up the cached diagnostic rather than re-running the pipeline. This keeps
# Pattern C investigation cheap when the LLM calls multiple tools after one
# diagnose_cycle.
_diagnostic_cache: dict[str, tuple[WeldingDiagnostic, Any]] = {}


def _resolve_signal(cycle_path: str):
    """Load a cycle signal from disk. Returns (signal_array_or_None, cycle_id)."""
    p = Path(cycle_path)
    sig = load_signal(p.parent, p.stem)
    return sig, p.stem


async def _get_or_run_diagnostic(cycle_path: str) -> WeldingDiagnostic:
    """
    Return a cached WeldingDiagnostic for this cycle path, running the pipeline
    once if needed. The signal is also cached so investigation tools can slice it.
    """
    if cycle_path in _diagnostic_cache:
        diag, _ = _diagnostic_cache[cycle_path]
        return diag

    signal, cycle_id = _resolve_signal(cycle_path)
    if signal is None:
        raise FileNotFoundError(
            f"Cycle file not found or could not be loaded: {cycle_path}"
        )

    diag = await _orchestrator.diagnose(signal=signal, cycle_id=cycle_id)
    _diagnostic_cache[cycle_path] = (diag, signal)
    return diag


# ============================================================
# COARSE TOOL — diagnose_cycle
# ============================================================

@mcp.tool()
async def diagnose_cycle(cycle_path: str) -> str:
    """
    Run the full UMW diagnostic on one welding cycle file.

    Returns a human-readable diagnostic report covering:
      - Sensor feature extraction status
      - Tool condition prediction (New / Worn / Damaged) with confidence
      - Surface condition prediction (Clean / Polished / Contaminated)
      - Status of unbuilt downstream agents (Quality, Degradation, Maintenance)
      - Recommendation: whether the cycle should be reviewed

    Use this as the entry point when an operator asks a general question
    like "diagnose cycle 12798" or "what's wrong with this weld?". For
    follow-up questions about a specific aspect of the diagnostic, use the
    fine-grained tools (get_per_class_probabilities, get_top_features, etc.)
    which reuse the cached result from this call.

    Args:
        cycle_path: Absolute or relative path to the cycle CSV file, e.g.
                    "C:/path/to/Dataset/12798.csv".

    Returns:
        A multi-line text report. Returns an error message starting with
        "ERROR:" if the cycle could not be loaded.
    """
    logger.info("diagnose_cycle: %s", cycle_path)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
    except FileNotFoundError as e:
        return f"ERROR: {e}"
    except Exception as e:
        logger.exception("diagnose_cycle failed")
        return f"ERROR: {type(e).__name__}: {e}"
    return format_text_report(diag)


# ============================================================
# FINE TOOLS — individual engines
# ============================================================

@mcp.tool()
async def extract_features(cycle_path: str) -> dict[str, Any]:
    """
    Run only the Sensor Analyst on a cycle, returning a summary of the
    extracted 624-dimensional DWT feature vector.

    Use this when an operator wants to confirm that feature extraction
    succeeded, or wants to compare two cycles' raw signal characteristics
    before invoking the classifiers.

    Args:
        cycle_path: Path to the cycle CSV.

    Returns:
        Dict with keys:
          status:        "ok" or "error"
          n_features:    integer (624 if successful)
          feature_min:   minimum feature value
          feature_max:   maximum feature value
          feature_mean:  mean feature value
          n_samples:     original sample count of the input signal
          n_channels:    number of sensor channels read
          explanation:   one-line summary
    """
    logger.info("extract_features: %s", cycle_path)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}

    sa = diag.agent_outputs.get("sensor_analyst")
    if sa is None or not sa.is_implemented:
        return {
            "status": "error",
            "explanation": sa.explanation if sa else "Sensor Analyst did not run.",
        }

    feats = sa.prediction
    return {
        "status": "ok",
        "n_features": int(feats.shape[0]),
        "feature_min": float(feats.min()),
        "feature_max": float(feats.max()),
        "feature_mean": float(feats.mean()),
        "n_samples": int(sa.raw.get("n_samples", 0)),
        "n_channels": int(sa.raw.get("n_channels", 0)),
        "explanation": sa.explanation,
    }


@mcp.tool()
async def classify_tool_condition(cycle_path: str) -> dict[str, Any]:
    """
    Predict the welding tool condition (New / Worn / Damaged) for one cycle.

    Use this when an operator asks specifically about tool wear and does
    not need the surface diagnostic. The framework caches the underlying
    feature extraction so calling this after diagnose_cycle on the same path
    is fast.

    Args:
        cycle_path: Path to the cycle CSV.

    Returns:
        Dict with keys:
          status:               "ok" / "not_trained" / "error"
          prediction:           predicted class label (e.g. "Worn") or null
          confidence:           0..1 confidence score
          flags:                list of any flags raised
          explanation:          one-sentence summary
          per_class_probabilities: dict mapping each class to its probability
    """
    logger.info("classify_tool_condition: %s", cycle_path)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}

    out = diag.agent_outputs.get("tool_condition_classifier")
    if out is None:
        return {"status": "error", "explanation": "Tool classifier did not run."}

    if not out.is_implemented:
        return {
            "status": "not_trained" if "not_trained" in out.flags else "error",
            "prediction": None,
            "confidence": 0.0,
            "flags": list(out.flags),
            "explanation": out.explanation,
            "per_class_probabilities": {},
        }

    return {
        "status": "ok",
        "prediction": out.prediction,
        "confidence": round(out.confidence, 4),
        "flags": list(out.flags),
        "explanation": out.explanation,
        "per_class_probabilities": out.raw.get("per_class_probabilities", {}),
    }


@mcp.tool()
async def classify_surface_condition(cycle_path: str) -> dict[str, Any]:
    """
    Predict the workpiece surface condition (Clean / Polished / Contaminated).

    Use this when an operator asks specifically about contamination or
    workpiece surface quality. Same caching behavior as classify_tool_condition.

    Args:
        cycle_path: Path to the cycle CSV.

    Returns:
        Same shape as classify_tool_condition's return value.
    """
    logger.info("classify_surface_condition: %s", cycle_path)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}

    out = diag.agent_outputs.get("surface_condition_classifier")
    if out is None:
        return {"status": "error", "explanation": "Surface classifier did not run."}

    if not out.is_implemented:
        return {
            "status": "not_trained" if "not_trained" in out.flags else "error",
            "prediction": None,
            "confidence": 0.0,
            "flags": list(out.flags),
            "explanation": out.explanation,
            "per_class_probabilities": {},
        }

    return {
        "status": "ok",
        "prediction": out.prediction,
        "confidence": round(out.confidence, 4),
        "flags": list(out.flags),
        "explanation": out.explanation,
        "per_class_probabilities": out.raw.get("per_class_probabilities", {}),
    }


# ============================================================
# FINE TOOLS — investigation (Pattern C)
# ============================================================

@mcp.tool()
async def get_per_class_probabilities(
    cycle_path: str,
    agent_name: str,
) -> dict[str, Any]:
    """
    Return the full softmax distribution from a classifier on a cycle.

    Use this when a verdict's confidence is moderate and you need to know
    whether the second-place class was close behind. For example, if Tool
    was called "Worn" at 62%, this tool reveals whether the runner-up was
    New at 28% (legitimate ambiguity) or 5% (decisive call).

    Args:
        cycle_path: Path to the cycle CSV.
        agent_name: Either "tool_condition_classifier" or
                    "surface_condition_classifier".

    Returns:
        Dict with keys:
          status:        "ok" or "error"
          agent:         the agent_name echoed back
          probabilities: dict mapping each class label to its probability
          explanation:   error message if status is "error"
    """
    logger.info("get_per_class_probabilities: %s, agent=%s", cycle_path, agent_name)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
        probs = fetch_per_class_probabilities(diag, agent_name)
        return {"status": "ok", "agent": agent_name, "probabilities": probs}
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}
    except InvestigationError as e:
        return {"status": "error", "explanation": str(e)}


@mcp.tool()
async def get_top_features(
    cycle_path: str,
    top_k: int = 5,
) -> dict[str, Any]:
    """
    Return the top-k most distinctive features in a cycle (by z-score across
    the cycle's 624-dim feature vector).

    Use this when an operator asks "why was this cycle flagged?" or "what
    made this cycle different?". The feature names follow the pattern
    {sensor}_L{level}_{statistic} (e.g. Microphone_L0_var, LVDT_L8_entropy)
    where higher levels correspond to lower frequencies in the DWT decomposition.

    Args:
        cycle_path: Path to the cycle CSV.
        top_k: Number of features to return (default 5, max 20).

    Returns:
        Dict with keys:
          status:        "ok" or "error"
          top_features:  list of {feature_name, value, z_score}, sorted by |z|
          explanation:   error message if status is "error"
    """
    logger.info("get_top_features: %s, top_k=%d", cycle_path, top_k)
    top_k = max(1, min(top_k, 20))
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
        top = get_top_features_for_prediction(diag, "sensor_analyst", top_k=top_k)
        return {"status": "ok", "top_features": top}
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}
    except InvestigationError as e:
        return {"status": "error", "explanation": str(e)}


@mcp.tool()
async def get_per_sensor_summary(cycle_path: str) -> dict[str, Any]:
    """
    Summarize feature-vector magnitudes per source sensor for a cycle.

    Use this to answer "which sensor carried the most information for this
    cycle?". Returns mean and max absolute z-score for each of the four
    sensors (Power, LVDT, AE, Microphone).

    Args:
        cycle_path: Path to the cycle CSV.

    Returns:
        Dict with keys:
          status:      "ok" or "error"
          per_sensor:  dict mapping each sensor name to {mean_z, max_z, n_features}
          explanation: error message if status is "error"
    """
    logger.info("get_per_sensor_summary: %s", cycle_path)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
        summary = summarize_per_sensor_contribution(diag)
        return {"status": "ok", "per_sensor": summary}
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}
    except InvestigationError as e:
        return {"status": "error", "explanation": str(e)}


@mcp.tool()
async def get_signal_slice(
    cycle_path: str,
    sensor_name: str,
    time_start_s: float = 0.0,
    time_end_s: float | None = None,
) -> dict[str, Any]:
    """
    Return a downsampled time-series slice of one sensor channel from a cycle.

    Use this when an operator wants to inspect the raw signal during a
    specific window of the weld cycle. The returned values are downsampled
    to at most 500 points for efficient transmission.

    Args:
        cycle_path:    Path to the cycle CSV.
        sensor_name:   One of "Power", "LVDT", "AE", "Microphone".
        time_start_s:  Start time in seconds (default 0.0).
        time_end_s:    End time in seconds (default: end of the signal).

    Returns:
        Dict with keys:
          status:       "ok" or "error"
          sensor:       echoed sensor name
          time_start_s, time_end_s
          n_samples_in_range:    full-resolution sample count in the range
          n_samples_returned:    downsampled point count (<= 500)
          values:                list of downsampled signal values
          stats:                 {min, max, mean, std} computed at full resolution
          explanation:           error message if status is "error"
    """
    logger.info("get_signal_slice: %s, sensor=%s, range=[%s, %s]",
                cycle_path, sensor_name, time_start_s, time_end_s)
    try:
        # Need the signal — load it (cached path) and fetch the slice
        diag = await _get_or_run_diagnostic(cycle_path)
        _, signal = _diagnostic_cache[cycle_path]
        result = fetch_raw_signal_slice(
            signal, sensor_name=sensor_name,
            time_start_s=time_start_s, time_end_s=time_end_s,
        )
        result["status"] = "ok"
        return result
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}
    except InvestigationError as e:
        return {"status": "error", "explanation": str(e)}


@mcp.tool()
async def get_calibration(
    cycle_path: str,
    agent_name: str,
) -> dict[str, Any]:
    """
    Return the LODO calibration metadata for a classifier on a given cycle.

    Use this to get an HONEST expected accuracy number when reporting a
    prediction. The classifier's inference-time confidence (returned by
    classify_tool_condition or classify_surface_condition) is inflated to ~1.00
    for any cycle in the training set, because the all-data model converges
    fully on training data. The LODO numbers returned by this tool are the
    cross-domain generalization accuracy measured by holding one domain out
    at a time during training.

    Use these whenever you want to report or reason about uncertainty.

    Args:
        cycle_path: Path to the cycle CSV (used to retrieve the cached diagnostic).
        agent_name: Either "tool_condition_classifier" or
                    "surface_condition_classifier".

    Returns:
        Dict with keys:
          status:                          "ok" or "error"
          protocol:                        e.g. "LODO (leave-one-domain-out)"
          average_accuracy:                mean accuracy across LODO folds
          predicted_class_lodo_accuracy:   honest accuracy for the class this
                                           cycle was specifically predicted as
          n_folds:                         number of held-out domains used
          explanation:                     error message if status is "error"
    """
    logger.info("get_calibration: %s, agent=%s", cycle_path, agent_name)
    try:
        diag = await _get_or_run_diagnostic(cycle_path)
        cal = get_calibration_metadata(diag, agent_name)
        cal_out = dict(cal)
        cal_out["status"] = "ok"
        return cal_out
    except FileNotFoundError as e:
        return {"status": "error", "explanation": str(e)}
    except InvestigationError as e:
        return {"status": "error", "explanation": str(e)}


# ============================================================
# RESOURCE — available sensors and classes
# ============================================================

@mcp.resource("umw://capabilities")
def list_capabilities() -> str:
    """
    Static description of the framework's current capabilities, sensors, and
    class labels. Clients can read this resource to discover what the
    framework supports without having to invoke a tool.
    """
    from .classifiers import SURFACE_CLASSES, TOOL_CLASSES

    impl = [a.name for a in _orchestrator.agents if a.is_built]
    stub = [a.name for a in _orchestrator.agents if not a.is_built]

    lines = [
        "# UMW Agentic Framework — Capabilities",
        "",
        "## Sensors",
        ", ".join(CHANNEL_NAMES[:4]) + " (Reference channel is loaded but not used)",
        "",
        "## Tool condition classes",
        ", ".join(TOOL_CLASSES),
        "",
        "## Surface condition classes",
        ", ".join(SURFACE_CLASSES),
        "",
        "## Implemented agents",
        ", ".join(impl) if impl else "(none yet)",
        "",
        "## Not yet implemented (stubs)",
        ", ".join(stub) if stub else "(none)",
    ]
    return "\n".join(lines)


# ============================================================
# ENTRY POINT
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="UMW Agentic MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="Transport. Default stdio (for Claude Desktop and local clients).",
    )
    args = parser.parse_args()

    logger.info("Starting UMW Agentic MCP server (transport=%s)", args.transport)
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
