"""
Deterministic orchestrator.

Runs the registered agents in dependency order against a single cycle's data
and assembles a WeldingDiagnostic. Designed to be the workhorse for in-process
clients (notebooks, batch scripts, tests). The LLM Orchestrator from commit 3
will call this same orchestrator as its foundation.

Dependency order is fixed for v0:
    Sensor Analyst → Classifiers (parallel) → Stubs (parallel)

If a stub has a real implementation later, it slots into the same position
without changing the orchestrator code.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import numpy as np

from .classifiers import SurfaceConditionClassifier, ToolConditionClassifier
from .core import Agent, AgentOutput, WeldingDiagnostic
from .features import load_signal
from .sensor_analyst import SensorAnalyst
from .stubs import DegradationTracker, MaintenancePlanner, QualityPredictor


class DeterministicOrchestrator:
    """
    Default orchestrator. Composes the seven agents and runs them in order.

    Usage:
        orch = DeterministicOrchestrator()
        diag = await orch.diagnose("path/to/cycle.csv")
        # or, sync convenience:
        diag = orch.diagnose_sync("path/to/cycle.csv")
    """

    def __init__(self,
                 model_dir: str | Path | None = None,
                 agents: list[Agent] | None = None):
        """
        Args:
            model_dir: where the classifier .pkl files live. Defaults to
                       umw_agentic/models/.
            agents:    optional explicit agent list (overrides the default
                       seven-agent roster). Used for tests.
        """
        if agents is not None:
            self.agents = agents
        else:
            self.agents = [
                SensorAnalyst(),
                ToolConditionClassifier(model_dir=model_dir),
                SurfaceConditionClassifier(model_dir=model_dir),
                QualityPredictor(),
                DegradationTracker(),
                MaintenancePlanner(),
            ]

        self.sensor_analyst = self._find_agent("sensor_analyst")

    def _find_agent(self, name: str) -> Agent | None:
        return next((a for a in self.agents if a.name == name), None)

    # ------------------------------------------------------------------
    # PRIMARY ENTRY POINT
    # ------------------------------------------------------------------

    async def diagnose(self,
                       cycle_path: str | Path | None = None,
                       signal: np.ndarray | None = None,
                       cycle_id: str = "unknown") -> WeldingDiagnostic:
        """
        Run the full diagnostic pipeline against one cycle.

        Either `cycle_path` (load signal from disk) or `signal` (in-memory
        array) must be provided.
        """
        # Resolve the signal
        if signal is None and cycle_path is not None:
            cycle_path = Path(cycle_path)
            # Use parent dir + stem to call load_signal with the v4 contract
            signal = load_signal(cycle_path.parent, cycle_path.stem)
            if cycle_id == "unknown":
                cycle_id = cycle_path.stem

        if signal is None:
            return WeldingDiagnostic(
                cycle_id=cycle_id,
                agent_outputs={},
                narrative=(
                    "Diagnostic could not run: no signal provided and could "
                    "not be loaded from disk."
                ),
            )

        # Build context
        context: dict[str, Any] = {
            "cycle_id": cycle_id,
            "signal": signal,
            "features": None,
            "prior_outputs": {},
        }

        # Stage 1: Sensor Analyst runs first; its output is needed by classifiers
        agent_outputs: dict[str, AgentOutput] = {}

        if self.sensor_analyst is not None:
            sa_output = await self.sensor_analyst.predict(context)
            agent_outputs[self.sensor_analyst.name] = sa_output
            context["prior_outputs"][self.sensor_analyst.name] = sa_output

        # Stage 2: Classifiers can run in parallel; they each read SensorAnalyst's output
        # Stage 3: Stubs run after classifiers (cheap, ordered for reporting consistency)
        downstream = [a for a in self.agents if a.name != "sensor_analyst"]

        # Run everything else concurrently
        results = await asyncio.gather(*[a.predict(context) for a in downstream])
        for agent, output in zip(downstream, results):
            agent_outputs[agent.name] = output
            context["prior_outputs"][agent.name] = output

        # Stage 4: Assemble the diagnostic with a templated narrative
        narrative = self._build_templated_narrative(cycle_id, agent_outputs)

        return WeldingDiagnostic(
            cycle_id=cycle_id,
            agent_outputs=agent_outputs,
            narrative=narrative,
        )

    def diagnose_sync(self, *args, **kwargs) -> WeldingDiagnostic:
        """Sync wrapper around diagnose() for in-process callers."""
        return asyncio.run(self.diagnose(*args, **kwargs))

    # ------------------------------------------------------------------
    # NARRATIVE BUILDING (deterministic, no LLM)
    # ------------------------------------------------------------------

    @staticmethod
    def _build_templated_narrative(cycle_id: str,
                                    outputs: dict[str, AgentOutput]) -> str:
        """
        Build a plain-text summary deterministically (no LLM).

        Commit 3's LLM Orchestrator will replace this with model-generated
        prose, but the deterministic version is enough for in-process clients
        and for testing.
        """
        lines = [f"Cycle {cycle_id} diagnostic:"]

        tool = outputs.get("tool_condition_classifier")
        if tool is not None and tool.is_implemented:
            lines.append(
                f"  Tool condition: {tool.prediction} "
                f"(confidence {tool.confidence:.2f})"
            )
            for flag in tool.flags:
                lines.append(f"    flag: {flag}")
        elif tool is not None and "not_trained" in tool.flags:
            lines.append("  Tool condition: unavailable (run train_models.py first)")
        elif tool is not None:
            lines.append("  Tool condition: unavailable")

        surface = outputs.get("surface_condition_classifier")
        if surface is not None and surface.is_implemented:
            lines.append(
                f"  Surface condition: {surface.prediction} "
                f"(confidence {surface.confidence:.2f})"
            )
            for flag in surface.flags:
                lines.append(f"    flag: {flag}")
        elif surface is not None and "not_trained" in surface.flags:
            lines.append("  Surface condition: unavailable (run train_models.py first)")
        elif surface is not None:
            lines.append("  Surface condition: unavailable")

        # Separate stubs (permanent) from untrained engines (temporary)
        untrained = [
            n for n, o in outputs.items()
            if not o.is_implemented and "not_trained" in o.flags
        ]
        stubs = [
            n for n, o in outputs.items()
            if not o.is_implemented and "not_implemented" in o.flags
        ]
        if untrained:
            lines.append(f"  Untrained models: {', '.join(untrained)}")
        if stubs:
            lines.append(f"  Not yet implemented: {', '.join(stubs)}")

        # Recommendation, scoped to whether anything actually ran
        implemented_count = sum(1 for o in outputs.values() if o.is_implemented)
        flagged_engines = [
            n for n, o in outputs.items()
            if o.is_implemented and o.flags
        ]
        if implemented_count == 0:
            lines.append("")
            lines.append(
                "  Recommendation: no diagnostic checks were able to run. "
                "Train the classifier models and re-run."
            )
        elif flagged_engines:
            lines.append("")
            lines.append(
                "  Recommendation: review flagged outputs before accepting "
                "this cycle."
            )
        else:
            lines.append("")
            lines.append("  No flags raised on the checks that ran.")

        return "\n".join(lines)
