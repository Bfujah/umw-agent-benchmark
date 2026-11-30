"""
Stub agents for capabilities not yet built.

Each stub conforms to the Agent interface but returns a not_implemented
AgentOutput. The orchestrator treats these as first-class agents in every
other way — interface, routing, error handling — so when real engines replace
them later, no caller code changes.

The discipline being enforced here: every agent in the framework either has
a real engine or returns a well-formatted not_implemented response. No
half-built agents. No silent failures.
"""

from __future__ import annotations

from typing import Any

from .core import Agent, AgentOutput, make_stub_output


class QualityPredictor(Agent):
    """
    Predicts joint strength from sensor signatures.

    Status: NOT BUILT.
    Planned implementation: replicate Meng & Shao (2022),
    "Physics-informed ensemble learning for online joint strength prediction
    in ultrasonic metal welding," Mech. Syst. Signal Process. 181:109473.

    Blocker: paper PDF not yet in hand; whether the dataset includes destructive
    T-peel test results is also unconfirmed.
    """

    name = "quality_predictor"
    is_built = False

    async def predict(self, context: dict[str, Any]) -> AgentOutput:
        return make_stub_output(
            self.name,
            reason=(
                "Quality Predictor not yet implemented. Requires replication of "
                "Meng & Shao (2022) PIEL and destructive-test ground truth."
            ),
        )


class DegradationTracker(Agent):
    """
    Tracks the spatiotemporal progression of tool wear across production cycles.

    Status: NOT BUILT.
    Planned implementation: extend Chen, Yang, Shao (2021) on multi-task
    learning for tool surface progression. Requires longitudinal sensor data
    spanning many cycles per tool.
    """

    name = "degradation_tracker"
    is_built = False

    async def predict(self, context: dict[str, Any]) -> AgentOutput:
        return make_stub_output(
            self.name,
            reason=(
                "Degradation Tracker not yet implemented. Requires longitudinal "
                "data and the Chen/Yang/Shao 2021 spatiotemporal model."
            ),
        )


class MaintenancePlanner(Agent):
    """
    Recommends tool replacement timing based on predicted remaining useful life.

    Status: NOT BUILT.
    Open research direction noted in Nazir & Shao (2021), Section 5. Depends on
    the Degradation Tracker output as upstream input.
    """

    name = "maintenance_planner"
    is_built = False

    async def predict(self, context: dict[str, Any]) -> AgentOutput:
        return make_stub_output(
            self.name,
            reason=(
                "Maintenance Planner not yet implemented. Requires RUL model "
                "and Degradation Tracker upstream."
            ),
        )
