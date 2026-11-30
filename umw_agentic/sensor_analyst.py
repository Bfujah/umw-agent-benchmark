"""
Sensor Analyst agent.

Wraps the DWT feature extraction (features.py) as an Agent. Reads a raw signal
from the context, extracts the 624-dim feature vector, and returns it as the
agent's prediction. Downstream agents (classifiers) read this output via the
context's `prior_outputs` field.

This is the "first link in the chain" agent — it normally runs before any
classifier. The orchestrator schedules it first when constructing the context.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .core import Agent, AgentOutput
from .features import (
    extract_all_features, feature_names, N_FEATURES, load_signal,
)


class SensorAnalyst(Agent):
    """
    Extracts a 624-dim DWT feature vector from a multi-channel sensor signal.

    Inputs (in context):
      - signal:   (5, n_samples) array, OR
      - cycle_id + data_dir: load from disk

    Output:
      - prediction: (624,) numpy array of features
      - raw['feature_names']: parallel list of human-readable names
      - confidence: 1.0 if extraction succeeded, 0.0 on failure
    """

    name = "sensor_analyst"
    is_built = True

    async def predict(self, context: dict[str, Any]) -> AgentOutput:
        signal = context.get("signal")

        # Lazy-load from disk if signal isn't in context
        if signal is None and context.get("cycle_id") and context.get("data_dir"):
            signal = load_signal(context["data_dir"], context["cycle_id"])

        if signal is None:
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["missing_signal"],
                explanation="No signal provided and could not load from disk.",
            )

        if signal.ndim != 2 or signal.shape[0] < 4:
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["malformed_signal"],
                explanation=f"Expected (5, n_samples) signal; got shape {signal.shape}.",
            )

        try:
            features = extract_all_features(signal)
        except Exception as e:
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["extraction_failed"],
                explanation=f"DWT extraction raised: {e}",
            )

        if features.shape != (N_FEATURES,):
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["wrong_shape"],
                explanation=f"Expected ({N_FEATURES},) feature vector; got {features.shape}.",
            )

        n_samples = signal.shape[1]
        return AgentOutput(
            agent=self.name,
            prediction=features,
            confidence=1.0,
            flags=[],
            explanation=(
                f"Extracted {N_FEATURES} DWT features from {signal.shape[0]} channels "
                f"({n_samples:,} samples). Feature range "
                f"[{features.min():.2f}, {features.max():.2f}]."
            ),
            raw={
                "feature_names": feature_names(),
                "n_samples": n_samples,
                "n_channels": signal.shape[0],
            },
        )
