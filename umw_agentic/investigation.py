"""
Investigation tools — Pattern C callbacks.

These are plain functions that operate on a completed WeldingDiagnostic. The
LLM Orchestrator (commit 3) will expose them as tools the language model can
call when initial verdicts are ambiguous. The deterministic orchestrator can
also call them directly for in-process clients.

Each function takes a WeldingDiagnostic and returns a structured result.
Functions raise InvestigationError on caller mistakes (asking for a sensor
that doesn't exist, an agent that didn't run, etc.) rather than returning
silent error states — the LLM tool-use loop catches these and retries.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .core import WeldingDiagnostic
from .features import CHANNEL_NAMES, USE_CHANNELS


class InvestigationError(Exception):
    """Raised when an investigation tool is called with invalid arguments."""


# ============================================================
# TOOL 1: per-class probabilities
# ============================================================

def fetch_per_class_probabilities(diagnostic: WeldingDiagnostic,
                                    agent_name: str) -> dict[str, float]:
    """
    Return the full softmax distribution from a classifier, not just the top class.

    Useful when a verdict's confidence is moderate and the LLM wants to know
    "was Worn barely beating New, or was it a confident call?"
    """
    if agent_name not in diagnostic.agent_outputs:
        raise InvestigationError(
            f"Unknown agent '{agent_name}'. Available: "
            f"{list(diagnostic.agent_outputs.keys())}"
        )
    out = diagnostic.agent_outputs[agent_name]
    probs = out.raw.get("per_class_probabilities")
    if probs is None:
        raise InvestigationError(
            f"Agent '{agent_name}' did not produce per-class probabilities. "
            f"Only classifier agents do."
        )
    return dict(probs)


# ============================================================
# TOOL 2: signal slice
# ============================================================

def fetch_raw_signal_slice(signal: np.ndarray,
                            sensor_name: str,
                            time_start_s: float = 0.0,
                            time_end_s: float | None = None,
                            sampling_rate: int = 200_000) -> dict[str, Any]:
    """
    Return a slice of one sensor channel as a downsampled list (for transmission).

    Useful when the LLM wants to see what one sensor looked like during a
    specific time window of the weld cycle.

    Returns:
      {
        "sensor": str,
        "time_start_s": float,
        "time_end_s": float,
        "n_samples_returned": int,
        "values": list of floats (downsampled to ~500 points max),
        "stats": {min, max, mean, std}
      }
    """
    if sensor_name not in CHANNEL_NAMES:
        raise InvestigationError(
            f"Unknown sensor '{sensor_name}'. Available: {CHANNEL_NAMES}"
        )

    if signal is None or signal.ndim != 2:
        raise InvestigationError("Signal not available or malformed.")

    ch_idx = CHANNEL_NAMES.index(sensor_name)
    if ch_idx >= signal.shape[0]:
        raise InvestigationError(
            f"Sensor '{sensor_name}' is index {ch_idx} but signal has only "
            f"{signal.shape[0]} channels."
        )

    start_sample = int(time_start_s * sampling_rate)
    if time_end_s is None:
        end_sample = signal.shape[1]
    else:
        end_sample = min(int(time_end_s * sampling_rate), signal.shape[1])

    if start_sample >= end_sample:
        raise InvestigationError(
            f"Invalid time range: [{time_start_s}, {time_end_s}]"
        )

    slice_data = signal[ch_idx, start_sample:end_sample]

    # Downsample to ~500 points for transmission to LLM (keeps payload small)
    target_points = 500
    if len(slice_data) > target_points:
        stride = len(slice_data) // target_points
        slice_data_ds = slice_data[::stride][:target_points]
    else:
        slice_data_ds = slice_data

    return {
        "sensor": sensor_name,
        "time_start_s": time_start_s,
        "time_end_s": end_sample / sampling_rate,
        "n_samples_in_range": end_sample - start_sample,
        "n_samples_returned": len(slice_data_ds),
        "values": [float(v) for v in slice_data_ds],
        "stats": {
            "min": float(slice_data.min()),
            "max": float(slice_data.max()),
            "mean": float(slice_data.mean()),
            "std": float(slice_data.std()),
        },
    }


# ============================================================
# TOOL 3: feature importance for a specific prediction
# ============================================================

def get_top_features_for_prediction(diagnostic: WeldingDiagnostic,
                                      agent_name: str,
                                      top_k: int = 5) -> list[dict[str, Any]]:
    """
    Return the top-k features (by magnitude in the standardized feature space)
    that drove a classifier's prediction.

    This is a lightweight approximation of feature importance — not a SHAP
    decomposition. Useful for the LLM to say "the call was driven by the
    high-frequency Microphone band" rather than just reporting the verdict.
    """
    if agent_name not in diagnostic.agent_outputs:
        raise InvestigationError(f"Unknown agent '{agent_name}'.")

    sa_out = diagnostic.agent_outputs.get("sensor_analyst")
    if sa_out is None or sa_out.prediction is None:
        raise InvestigationError(
            "Sensor Analyst output unavailable; cannot identify driving features."
        )

    features = sa_out.prediction
    names = sa_out.raw.get("feature_names")
    if names is None or len(names) != len(features):
        raise InvestigationError("Feature names mismatch with feature vector.")

    # Rank by absolute z-score (proxy for "this feature stood out in this cycle")
    z_abs = np.abs((features - np.mean(features)) / (np.std(features) + 1e-9))
    top_idx = np.argsort(z_abs)[::-1][:top_k]

    return [
        {
            "feature_name": names[i],
            "value": float(features[i]),
            "z_score": float(z_abs[i] * np.sign(features[i] - np.mean(features))),
        }
        for i in top_idx
    ]


# ============================================================
# TOOL 4: sensor-level summary
# ============================================================

def summarize_per_sensor_contribution(diagnostic: WeldingDiagnostic) -> dict[str, dict[str, float]]:
    """
    Aggregate the magnitudes in the feature vector by source sensor.

    Useful when the LLM wants to say which physical sensor carried the most
    information for this cycle. Returns mean absolute z-score per sensor.
    """
    sa_out = diagnostic.agent_outputs.get("sensor_analyst")
    if sa_out is None or sa_out.prediction is None:
        raise InvestigationError("Sensor Analyst output unavailable.")

    features = np.asarray(sa_out.prediction)
    names = sa_out.raw.get("feature_names", [])
    if len(names) != len(features):
        raise InvestigationError("Feature names mismatch.")

    z_abs = np.abs((features - np.mean(features)) / (np.std(features) + 1e-9))

    per_sensor: dict[str, list[float]] = {}
    for name, z in zip(names, z_abs):
        sensor = name.split("_")[0]
        per_sensor.setdefault(sensor, []).append(float(z))

    return {
        sensor: {
            "mean_z": float(np.mean(zs)),
            "max_z": float(np.max(zs)),
            "n_features": len(zs),
        }
        for sensor, zs in per_sensor.items()
    }


# ============================================================
# TOOL 5: calibration metadata (LODO numbers)
# ============================================================

def get_calibration_metadata(diagnostic: WeldingDiagnostic,
                              agent_name: str) -> dict[str, Any]:
    """
    Return the LODO calibration metadata attached to a classifier's output.

    This is the "honest accuracy" view of the model: how often it gets
    predictions right on cycles from a domain it wasn't trained on. The
    deployment model itself was trained on all data, so its inference-time
    confidence is inflated for any cycle in the training set. The numbers
    returned here are the operationally meaningful expected accuracy.

    Args:
        diagnostic: A WeldingDiagnostic produced by the orchestrator.
        agent_name: Either "tool_condition_classifier" or
                    "surface_condition_classifier".

    Returns:
        Dict with keys:
          protocol:                       "LODO (leave-one-domain-out)" or similar
          average_accuracy:               mean accuracy across folds
          predicted_class_lodo_accuracy:  honest accuracy for the class this
                                          specific cycle was predicted as
          n_folds:                        how many domains held out

    Raises InvestigationError if the agent has no calibration attached
    (e.g. model trained with --skip-lodo or with the old training script).
    """
    if agent_name not in diagnostic.agent_outputs:
        raise InvestigationError(
            f"Unknown agent '{agent_name}'. Available: "
            f"{list(diagnostic.agent_outputs.keys())}"
        )
    out = diagnostic.agent_outputs[agent_name]
    calibration = out.raw.get("calibration")
    if calibration is None:
        raise InvestigationError(
            f"Agent '{agent_name}' has no calibration metadata. "
            "Re-run scripts/train_models.py without --skip-lodo to produce it."
        )
    return calibration
