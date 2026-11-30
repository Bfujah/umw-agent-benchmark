"""
Core abstractions for the UMW agentic framework.

Every agent in the framework conforms to a single interface: it takes a context
dict and returns an AgentOutput. The orchestrator composes agent outputs into a
unified WeldingDiagnostic.

This separation lets us swap real engines for stubs (and vice versa) without
touching the orchestrator or the MCP/LLM layers above.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _utcnow() -> datetime:
    """Timezone-aware UTC timestamp. Replaces deprecated datetime.utcnow()."""
    return datetime.now(timezone.utc)


# ============================================================
# DATA TYPES
# ============================================================

@dataclass
class AgentOutput:
    """
    Standard envelope for an agent's response. Every agent returns one of these.

    Fields:
        agent:        Name of the agent that produced this output.
        prediction:   The agent's primary output. Type varies by agent:
                      - Classifiers: a string label (e.g. "Worn", "Contaminated")
                      - Feature extractors: a numpy array of features
                      - Stubs: None
        confidence:   0..1, the agent's self-assessed confidence in `prediction`.
                      Stubs return 0.0.
        flags:        Routing hints for the orchestrator. Common values:
                      "low_confidence", "not_implemented", "needs_review",
                      "out_of_distribution", "asymmetric_per_class_risk".
        explanation:  One- or two-sentence rationale, in plain language.
        raw:          Internal data for downstream agents to inspect. Not
                      intended for end users. Examples: per-class probabilities,
                      raw feature arrays, intermediate computations.
        timestamp:    When this output was produced.
    """

    agent: str
    prediction: Any
    confidence: float = 0.0
    flags: list[str] = field(default_factory=list)
    explanation: str = ""
    raw: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=_utcnow)

    @property
    def is_implemented(self) -> bool:
        """
        Convenience: distinguishes outputs ready for downstream use from
        placeholders (stubs) or failures (untrained model, missing data, etc).

        Returns False if any of these flags are present:
          - not_implemented (stub agent)
          - not_trained (real agent, model file missing)
          - missing_signal, malformed_signal, missing_features (input problems)
          - extraction_failed, wrong_shape, wrong_feature_shape (compute problems)
        """
        blocking = {
            "not_implemented", "not_trained",
            "missing_signal", "malformed_signal", "missing_features",
            "extraction_failed", "wrong_shape", "wrong_feature_shape",
        }
        return not any(f in blocking for f in self.flags)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable representation. Drops `raw` by default (use raw=True)."""
        return {
            "agent": self.agent,
            "prediction": self.prediction,
            "confidence": round(self.confidence, 4),
            "flags": self.flags,
            "explanation": self.explanation,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class WeldingDiagnostic:
    """
    A complete diagnostic for one welding cycle, composed from multiple agents.

    Built by the orchestrator. The `narrative` field is populated by the LLM
    orchestrator in commit 3; deterministic orchestrator leaves it empty or
    fills it with a templated summary.
    """

    cycle_id: str
    agent_outputs: dict[str, AgentOutput]  # keyed by agent name
    narrative: str = ""
    timestamp: datetime = field(default_factory=_utcnow)

    @property
    def implemented_agents(self) -> list[str]:
        """Names of agents that returned real predictions (not stubs)."""
        return [name for name, out in self.agent_outputs.items() if out.is_implemented]

    @property
    def stub_agents(self) -> list[str]:
        """Names of agents that returned not_implemented placeholders."""
        return [name for name, out in self.agent_outputs.items() if not out.is_implemented]

    def to_dict(self) -> dict[str, Any]:
        """Full JSON-serializable representation."""
        return {
            "cycle_id": self.cycle_id,
            "agent_outputs": {name: out.to_dict() for name, out in self.agent_outputs.items()},
            "narrative": self.narrative,
            "implemented_agents": self.implemented_agents,
            "stub_agents": self.stub_agents,
            "timestamp": self.timestamp.isoformat(),
        }


# ============================================================
# AGENT BASE CLASS
# ============================================================

class Agent(ABC):
    """
    Abstract base class for every agent in the framework.

    Subclasses MUST set `name` (a stable identifier) and implement `predict()`.
    `is_built` defaults to True for real engines and is overridden to False by
    stubs. Async-first because MCP servers (commit 2) are async by nature.
    """

    name: str = "unnamed_agent"
    is_built: bool = True

    @abstractmethod
    async def predict(self, context: dict[str, Any]) -> AgentOutput:
        """
        Run the agent against the supplied context.

        The context dict carries:
          - cycle_id:    string identifier for the cycle being analyzed
          - signal:      raw 5-channel signal array, shape (5, n_samples), or None
          - features:    pre-extracted 624-dim feature vector, or None
          - prior_outputs: dict of agent_name -> AgentOutput from earlier agents
                           (lets downstream agents read upstream results)

        Agents are expected to read whatever subset of the context they need and
        ignore the rest. An agent that needs features but receives a context
        with only signal should either extract features itself or return a
        not_implemented output explaining the missing dependency.
        """
        raise NotImplementedError

    async def explain(self, context: dict[str, Any]) -> str:
        """
        Optional richer explanation, separate from the `explanation` in AgentOutput.

        Default implementation re-runs predict and returns its explanation. Real
        engines may override to compute richer diagnostics (e.g. per-class
        probabilities, top features) without re-running inference.
        """
        out = await self.predict(context)
        return out.explanation

    def __repr__(self) -> str:
        status = "built" if self.is_built else "stub"
        return f"<Agent name={self.name!r} status={status}>"


# ============================================================
# CONVENIENCE HELPERS
# ============================================================

def make_stub_output(agent_name: str, reason: str = "") -> AgentOutput:
    """Build the standard not_implemented response. Used by stub agents."""
    return AgentOutput(
        agent=agent_name,
        prediction=None,
        confidence=0.0,
        flags=["not_implemented"],
        explanation=reason or f"{agent_name} is not yet implemented in this version.",
        raw={},
    )
