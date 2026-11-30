"""
Report formatters for WeldingDiagnostic objects.

Two formats:
  - text:  human-readable, suitable for terminal output (demo.py)
  - json:  machine-readable, what the MCP server returns to clients

Neither format includes the raw feature vector (it's huge and clients that
need it can request it explicitly via the investigation tools).
"""

from __future__ import annotations

import json
from typing import Any

from .core import WeldingDiagnostic


# ============================================================
# TEXT REPORT
# ============================================================

def format_text_report(diagnostic: WeldingDiagnostic) -> str:
    """
    Format a WeldingDiagnostic as a human-readable text report.

    Used by demo.py and any caller that wants to print the result.
    Each line is at most ~75 characters wide.
    """
    lines: list[str] = []
    width = 75

    lines.append("═" * width)
    lines.append(f"WELDING CYCLE DIAGNOSTIC  ·  Cycle: {diagnostic.cycle_id}")
    lines.append("═" * width)
    lines.append("")

    # Per-agent results
    for agent_name, output in diagnostic.agent_outputs.items():
        symbol = "✓" if output.is_implemented else "○"
        title = agent_name.replace("_", " ").title()
        lines.append(f"  {symbol} {title}")

        if output.is_implemented:
            if output.prediction is not None:
                pred_str = _format_prediction(output.prediction)
                conf_str = f"(confidence {output.confidence:.2f})"
                lines.append(f"      → {pred_str} {conf_str}")
            if output.flags:
                lines.append(f"      flags: {', '.join(output.flags)}")
        else:
            lines.append(f"      not implemented")

        if output.explanation:
            wrapped = _wrap(output.explanation, prefix="      ", width=width)
            lines.append(wrapped)
        lines.append("")

    # Narrative
    if diagnostic.narrative:
        lines.append("─" * width)
        lines.append("SUMMARY")
        lines.append("─" * width)
        lines.append(diagnostic.narrative)
        lines.append("")

    # Footer
    n_impl = len(diagnostic.implemented_agents)
    n_stub = len(diagnostic.stub_agents)
    lines.append("─" * width)
    lines.append(
        f"Status: {n_impl} agent(s) ran, {n_stub} stub(s) skipped  ·  "
        f"{diagnostic.timestamp.isoformat()}"
    )
    lines.append("═" * width)

    return "\n".join(lines)


def _format_prediction(pred: Any) -> str:
    """Render a prediction value compactly."""
    if pred is None:
        return "—"
    # Avoid dumping huge arrays into the text report
    try:
        import numpy as np
        if isinstance(pred, np.ndarray):
            return f"<array shape={pred.shape} dtype={pred.dtype}>"
    except ImportError:
        pass
    return str(pred)


def _wrap(text: str, prefix: str = "", width: int = 75) -> str:
    """Word-wrap a string with a per-line prefix."""
    import textwrap
    body_width = width - len(prefix)
    wrapped = textwrap.fill(text, width=body_width)
    return "\n".join(prefix + line for line in wrapped.split("\n"))


# ============================================================
# JSON REPORT
# ============================================================

def format_json_report(diagnostic: WeldingDiagnostic, indent: int = 2) -> str:
    """
    Format a WeldingDiagnostic as a JSON string.

    Used by the MCP server (commit 2) when returning diagnostic results to
    clients. The schema mirrors WeldingDiagnostic.to_dict() exactly.
    """
    return json.dumps(diagnostic.to_dict(), indent=indent, default=str)
