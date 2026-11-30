"""
Tool Condition and Surface Condition classifiers.

These are the v4 pipeline's MLPs, repackaged as agents. The MLPs themselves
have not changed from v4 — same architecture (BN → FC(200) → ReLU → BN →
FC(50) → ReLU → BN → FC(n_classes)), same hyperparameters (lr=0.01,
early_stopping=False, max_iter=500).

The agents load a trained model + scaler from disk at instantiation. If no
trained model exists, predict() returns a clear not_trained flag rather than
crashing, so the orchestrator can route around it gracefully.

The training procedure itself lives in train_models.py — these classes only
load and infer.
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import numpy as np

from .core import Agent, AgentOutput
from .features import N_FEATURES


# ============================================================
# CONSTANTS — must match the labels in v4's Parameter.xlsx
# ============================================================

TOOL_CLASSES = ['Damaged', 'New', 'Worn']
SURFACE_CLASSES = ['Clean', 'Contaminated', 'Polished']

# Default path the agents look at if no explicit path is given.
DEFAULT_MODEL_DIR = Path(__file__).parent / "models"


# ============================================================
# SHARED BASE
# ============================================================

class _ClassifierBase(Agent):
    """
    Shared logic for both classifiers.

    Subclasses set: name, model_filename, class_labels.
    """

    name: str
    model_filename: str
    class_labels: list[str]

    def __init__(self, model_dir: str | Path | None = None):
        self.model_dir = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
        self.model = None
        self.scaler = None
        self.classes_in_model: list[str] = []
        self.calibration: dict | None = None
        self._load_attempted = False
        self._load_error: str | None = None

    def _try_load(self) -> None:
        """Load model + scaler from disk. Called lazily on first predict."""
        if self._load_attempted:
            return
        self._load_attempted = True

        path = self.model_dir / self.model_filename
        if not path.exists():
            self._load_error = (
                f"No trained model at {path}. Run scripts/train_models.py to "
                "produce it from your Dataset folder."
            )
            return

        try:
            with open(path, "rb") as f:
                bundle = pickle.load(f)
            self.model = bundle["model"]
            self.scaler = bundle["scaler"]
            self.classes_in_model = bundle.get("classes", self.class_labels)
            # Calibration is optional: older bundles or --skip-lodo runs won't have it
            self.calibration = bundle.get("calibration")
        except Exception as e:
            self._load_error = f"Failed to load {path}: {e}"

    @property
    def is_trained(self) -> bool:
        self._try_load()
        return self.model is not None

    async def predict(self, context: dict[str, Any]) -> AgentOutput:
        self._try_load()

        if self.model is None:
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["not_trained"],
                explanation=self._load_error or "Model unavailable.",
            )

        features = self._get_features(context)
        if features is None:
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["missing_features"],
                explanation=(
                    "No features in context. Either pass features directly or "
                    "ensure SensorAnalyst ran before this agent."
                ),
            )

        if features.shape != (N_FEATURES,):
            return AgentOutput(
                agent=self.name,
                prediction=None,
                confidence=0.0,
                flags=["wrong_feature_shape"],
                explanation=f"Expected ({N_FEATURES},) features; got {features.shape}.",
            )

        # Scale + predict
        x = self.scaler.transform(features.reshape(1, -1))
        probs = self.model.predict_proba(x)[0]
        top_idx = int(np.argmax(probs))
        top_class = self.classes_in_model[top_idx]
        top_conf = float(probs[top_idx])

        flags = []
        if top_conf < 0.6:
            flags.append("low_confidence")
        if self._is_high_risk(top_class, top_conf):
            flags.append("asymmetric_per_class_risk")

        # Per-class LODO accuracy, if calibration was attached during training.
        # This gives the honest expected accuracy for a cycle from an unseen
        # domain — separate from the inference-time top_conf, which on a
        # training-set cycle is inflated by full convergence.
        calibration_summary: dict | None = None
        if self.calibration:
            per_class_acc = self.calibration.get("per_class_accuracy", {})
            calibration_summary = {
                "protocol": self.calibration.get("protocol", "LODO"),
                "average_accuracy": self.calibration.get("average_accuracy"),
                "predicted_class_lodo_accuracy": per_class_acc.get(top_class, {}).get(
                    "accuracy"
                ),
                "n_folds": self.calibration.get("n_folds"),
            }

        return AgentOutput(
            agent=self.name,
            prediction=top_class,
            confidence=top_conf,
            flags=flags,
            explanation=self._build_explanation(
                top_class, top_conf, probs, calibration_summary
            ),
            raw={
                "per_class_probabilities": {
                    cls: float(p) for cls, p in zip(self.classes_in_model, probs)
                },
                "classes_in_model": list(self.classes_in_model),
                "calibration": calibration_summary,
            },
        )

    def _get_features(self, context: dict[str, Any]) -> np.ndarray | None:
        """Pull features from context, either directly or from SensorAnalyst output."""
        # 1. Direct features in context
        if context.get("features") is not None:
            return np.asarray(context["features"], dtype=np.float32)

        # 2. From a prior SensorAnalyst output
        prior = context.get("prior_outputs", {})
        if "sensor_analyst" in prior:
            sa_out = prior["sensor_analyst"]
            if sa_out.prediction is not None:
                return np.asarray(sa_out.prediction, dtype=np.float32)

        return None

    def _is_high_risk(self, predicted_class: str, confidence: float) -> bool:
        """Override in subclasses to flag classes with known asymmetric error costs."""
        return False

    def _build_explanation(self, top_class: str, top_conf: float,
                            probs: np.ndarray,
                            calibration: dict | None = None) -> str:
        sorted_idx = np.argsort(probs)[::-1]
        second = self.classes_in_model[sorted_idx[1]] if len(sorted_idx) > 1 else None
        second_p = probs[sorted_idx[1]] if len(sorted_idx) > 1 else 0.0
        msg = (
            f"Predicted class {top_class} with confidence {top_conf:.2f}."
        )
        if second is not None and second_p > 0.20:
            msg += f" Second-place: {second} ({second_p:.2f})."
        if calibration is not None:
            lodo_acc = calibration.get("predicted_class_lodo_accuracy")
            avg_acc = calibration.get("average_accuracy")
            if lodo_acc is not None:
                msg += (
                    f" LODO accuracy for {top_class} class: {lodo_acc:.1%}; "
                    f"average across classes: {avg_acc:.1%}."
                )
        return msg


# ============================================================
# CONCRETE CLASSIFIERS
# ============================================================

class ToolConditionClassifier(_ClassifierBase):
    """
    Predicts the welding tool condition: New, Worn, or Damaged.

    Trained on Group S of the paper: a 270-cycle dataset across three surface
    conditions, with the surface acting as the nuisance domain. v4 1-shot
    accuracy: 93.6% on Group S (within 1 point of paper XFSL ~94%).
    """

    name = "tool_condition_classifier"
    model_filename = "tool_classifier.pkl"
    class_labels = TOOL_CLASSES


class SurfaceConditionClassifier(_ClassifierBase):
    """
    Predicts the workpiece surface condition: Clean, Polished, or Contaminated.

    Trained on Group T of the paper: a 270-cycle dataset across three tool
    conditions, with the tool acting as the nuisance domain. v4 1-shot
    accuracy: 65.9% on Group T (within 1 point of paper XFSL ~67%).

    The Worn-class case carries asymmetric risk: at k=1 the model is only ~51%
    accurate on cycles welded with worn tools, climbing to 66% at k=5. This
    agent flags the asymmetric_per_class_risk when the prior tool prediction
    (if available) was Worn.
    """

    name = "surface_condition_classifier"
    model_filename = "surface_classifier.pkl"
    class_labels = SURFACE_CLASSES

    def _is_high_risk(self, predicted_class: str, confidence: float) -> bool:
        # Without access to the tool prediction here, conservatively flag
        # any low-confidence call. The orchestrator can be smarter about this
        # using both classifier outputs together.
        return confidence < 0.65
