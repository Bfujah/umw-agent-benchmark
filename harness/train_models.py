"""
Train UMW classifier models from a Dataset folder, with honest calibration.

This script does TWO training passes per classifier:

  1. ALL-DATA model — trained on every cycle. This is the deployment model
     used by the framework at inference time. Same as v4.

  2. LODO evaluation — three additional models, each trained with one domain
     held out, evaluated on that held-out domain. Reports per-class precision,
     recall, F1, and average accuracy across the three folds. This is the
     paper's protocol (Meng et al. 2023) and matches v4's run_lodo function
     exactly.

The LODO numbers are saved alongside the all-data model in the .pkl bundle's
`calibration` block. They give clients (the agentic framework, the LLM
Orchestrator, downstream tools) an honest expected-accuracy number for cycles
from unseen domains, separate from the inflated training-set confidence the
all-data model produces.

Definitions:
  - "Group S" task: predict Tool condition, with Surface as the nuisance domain.
    LODO folds hold out one surface at a time.
  - "Group T" task: predict Surface condition, with Tool as the nuisance domain.
    LODO folds hold out one tool at a time.

These match the v4 pipeline naming (umw_real_pipeline_v4.py).

Usage:
    python scripts/train_models.py /path/to/Dataset
    python scripts/train_models.py /path/to/Dataset --output /custom/models/dir
    python scripts/train_models.py /path/to/Dataset --cache-features features.npz
    python scripts/train_models.py /path/to/Dataset --skip-lodo  # all-data only
"""

from __future__ import annotations

import argparse
import pickle
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score, f1_score, precision_recall_fscore_support,
)
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

# Make the package importable when running from the repo root
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from umw_agentic.features import (  # noqa: E402
    extract_all_features, load_parameters, load_signal,
)


RANDOM_STATE = 42


# ============================================================
# CORE TRAINING — ALL-DATA MODEL
# ============================================================

def train_all_data_model(X: np.ndarray, y: np.ndarray, label_name: str
                          ) -> tuple[MLPClassifier, StandardScaler, list[str]]:
    """
    Train one MLP classifier on all data, with v4's hyperparameters.

    This is the deployment model. Training accuracy will be ~100% because
    v4 hyperparameters (lr=0.01, max_iter=500, early_stopping=False) allow
    full convergence — this is the paper protocol and is the right thing
    for the inference-time model. Honest generalization numbers come from
    the LODO pass, not this one.
    """
    classes = sorted(np.unique(y).tolist())
    print(f"  Classes: {classes}")
    print(f"  Class balance:", {c: int((y == c).sum()) for c in classes})

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    clf = MLPClassifier(
        hidden_layer_sizes=(200, 50),
        max_iter=500,
        learning_rate_init=0.01,
        early_stopping=False,
        random_state=RANDOM_STATE,
    )
    clf.fit(X_scaled, y)
    train_acc = clf.score(X_scaled, y)
    print(f"  All-data training accuracy: {train_acc:.1%}")

    return clf, scaler, classes


# ============================================================
# LODO EVALUATION — honest calibration numbers
# ============================================================

def run_lodo_evaluation(X: np.ndarray, y: np.ndarray, domains: np.ndarray,
                         task_name: str, cls_names: list[str]
                         ) -> dict[str, Any]:
    """
    Leave-one-domain-out cross-validation.

    For each unique domain in `domains`:
      - Train an MLP on cycles from the OTHER domains
      - Evaluate accuracy + per-class F1 on the held-out domain
    Return a structured calibration dict.

    The MLP architecture and hyperparameters match v4's run_lodo function
    exactly so the numbers here can be compared apples-to-apples with v4's
    `results_lodo_zeroshot.csv`.
    """
    print(f"  LODO evaluation: {task_name}")

    unique_domains = sorted(np.unique(domains).tolist())
    per_domain: dict[str, dict[str, Any]] = {}
    per_class_overall: dict[str, dict[str, Any]] = {c: {"correct": 0, "total": 0}
                                                     for c in cls_names}

    for held_out in unique_domains:
        train_mask = domains != held_out
        test_mask = domains == held_out

        scaler = StandardScaler()
        X_train = scaler.fit_transform(X[train_mask])
        X_test = scaler.transform(X[test_mask])

        clf = MLPClassifier(
            hidden_layer_sizes=(200, 50),
            max_iter=500,
            learning_rate_init=0.01,
            early_stopping=False,
            random_state=RANDOM_STATE,
        )
        clf.fit(X_train, y[train_mask])
        pred = clf.predict(X_test)
        true = y[test_mask]

        acc = float(accuracy_score(true, pred))
        f1_w = float(f1_score(true, pred, average="weighted", zero_division=0))

        prec, rec, f1_per, sup = precision_recall_fscore_support(
            true, pred, labels=cls_names, zero_division=0,
        )
        per_class = {}
        for i, cn in enumerate(cls_names):
            per_class[cn] = {
                "precision": float(prec[i]),
                "recall": float(rec[i]),
                "f1": float(f1_per[i]),
                "support": int(sup[i]),
            }
            class_correct = int(np.sum((pred == cn) & (true == cn)))
            class_total = int(np.sum(true == cn))
            per_class_overall[cn]["correct"] += class_correct
            per_class_overall[cn]["total"] += class_total

        per_domain[held_out] = {
            "accuracy": acc,
            "f1_weighted": f1_w,
            "per_class": per_class,
            "n_test_samples": int(test_mask.sum()),
        }

        print(f"    held-out={held_out:14s}  acc={acc:.1%}  f1={f1_w:.3f}")

    avg_acc = float(np.mean([d["accuracy"] for d in per_domain.values()]))
    avg_f1 = float(np.mean([d["f1_weighted"] for d in per_domain.values()]))

    per_class_summary = {}
    for cn in cls_names:
        total = per_class_overall[cn]["total"]
        correct = per_class_overall[cn]["correct"]
        per_class_summary[cn] = {
            "accuracy": float(correct / total) if total > 0 else 0.0,
            "n_samples": total,
        }

    print(f"  >>> LODO average: acc={avg_acc:.1%}  f1={avg_f1:.3f}")
    print(f"      Per-class accuracy:")
    for cn in cls_names:
        s = per_class_summary[cn]
        print(f"        {cn:14s}  {s['accuracy']:.1%}  ({s['n_samples']} samples)")

    return {
        "protocol": "LODO (leave-one-domain-out)",
        "average_accuracy": avg_acc,
        "average_f1_weighted": avg_f1,
        "per_class_accuracy": per_class_summary,
        "per_domain": per_domain,
        "n_folds": len(unique_domains),
    }


# ============================================================
# I/O
# ============================================================

def save_bundle(path: Path, model: MLPClassifier, scaler: StandardScaler,
                 classes: list[str], metadata: dict,
                 calibration: dict | None = None) -> None:
    bundle = {
        "model": model,
        "scaler": scaler,
        "classes": classes,
        "metadata": metadata,
        "calibration": calibration,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(bundle, f)
    print(f"  Saved: {path}  ({path.stat().st_size / 1024:.1f} KB)")


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Train UMW classifier models with LODO calibration."
    )
    parser.add_argument(
        "data_dir",
        help="Path to the Dataset folder (Parameter.xlsx + cycle CSVs)."
    )
    parser.add_argument(
        "--output", "-o",
        default=str(ROOT / "umw_agentic" / "models"),
        help="Where to save the .pkl files. Defaults to umw_agentic/models/."
    )
    parser.add_argument(
        "--cache-features",
        default=None,
        help="Optional .npz path to cache the 624-dim feature matrix. Speeds up re-runs."
    )
    parser.add_argument(
        "--skip-lodo", action="store_true",
        help="Skip the LODO evaluation pass. Faster but no honest calibration metrics."
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    output_dir = Path(args.output)
    if not data_dir.exists():
        print(f"ERROR: {data_dir} does not exist", file=sys.stderr)
        sys.exit(1)

    print("=" * 70)
    print("UMW classifier training  +  LODO calibration")
    print("=" * 70)
    print(f"Data:   {data_dir}")
    print(f"Output: {output_dir}")
    if args.skip_lodo:
        print("LODO:   SKIPPED (--skip-lodo)")
    print()

    print("[1/5] Loading parameters...")
    params = load_parameters(data_dir)
    print(f"  Loaded {len(params)} samples.")
    print(f"  Tool labels:    {sorted(params['Tool'].unique().tolist())}")
    print(f"  Surface labels: {sorted(params['Surface'].unique().tolist())}")
    print()

    cached = Path(args.cache_features) if args.cache_features else None
    if cached and cached.exists():
        print(f"[2/5] Loading cached features from {cached}...")
        cache = np.load(cached, allow_pickle=True)
        X = cache["X"]
        tool_labels = np.asarray(cache["tool"])
        surface_labels = np.asarray(cache["surface"])
        print(f"  Loaded feature matrix: {X.shape}")
    else:
        print("[2/5] Loading signals + extracting features...")
        t0 = time.time()
        feature_rows, tool_labels_l, surface_labels_l = [], [], []
        n_loaded = n_missing = 0
        for _, row in params.iterrows():
            sig = load_signal(data_dir, row["Cycle"])
            if sig is None:
                n_missing += 1
                continue
            feature_rows.append(extract_all_features(sig))
            tool_labels_l.append(row["Tool"])
            surface_labels_l.append(row["Surface"])
            n_loaded += 1
            if n_loaded % 30 == 0:
                print(f"    {n_loaded}/{len(params)} cycles ({time.time()-t0:.1f}s)")
        X = np.asarray(feature_rows, dtype=np.float32)
        tool_labels = np.asarray(tool_labels_l)
        surface_labels = np.asarray(surface_labels_l)
        print(f"  Loaded: {n_loaded}, missing: {n_missing}")
        print(f"  Feature matrix: {X.shape}, time: {time.time()-t0:.1f}s")

        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(cached, X=X, tool=tool_labels, surface=surface_labels)
            print(f"  Cached features to {cached}")
    print()

    metadata = {
        "n_samples": int(X.shape[0]),
        "n_features": int(X.shape[1]),
        "data_dir": str(data_dir),
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }

    # ----- TOOL CLASSIFIER (Group S protocol) -----
    print("[3/5] Training Tool Condition Classifier (all-data)...")
    tool_model, tool_scaler, tool_classes = train_all_data_model(
        X, tool_labels, "Tool"
    )
    tool_calibration: dict | None = None
    if not args.skip_lodo:
        print()
        print("       LODO calibration (Group S protocol: held-out surface)...")
        tool_calibration = run_lodo_evaluation(
            X, tool_labels, surface_labels,
            task_name="Tool (Group S)", cls_names=tool_classes,
        )
    save_bundle(output_dir / "tool_classifier.pkl",
                tool_model, tool_scaler, tool_classes, metadata, tool_calibration)
    print()

    # ----- SURFACE CLASSIFIER (Group T protocol) -----
    print("[4/5] Training Surface Condition Classifier (all-data)...")
    surf_model, surf_scaler, surf_classes = train_all_data_model(
        X, surface_labels, "Surface"
    )
    surf_calibration: dict | None = None
    if not args.skip_lodo:
        print()
        print("       LODO calibration (Group T protocol: held-out tool)...")
        surf_calibration = run_lodo_evaluation(
            X, surface_labels, tool_labels,
            task_name="Surface (Group T)", cls_names=surf_classes,
        )
    save_bundle(output_dir / "surface_classifier.pkl",
                surf_model, surf_scaler, surf_classes, metadata, surf_calibration)
    print()

    print("[5/5] Summary")
    print("=" * 70)
    if not args.skip_lodo and tool_calibration and surf_calibration:
        print("Tool Classifier (Group S):")
        print(f"  All-data training accuracy:  ~100% (memorized; expected)")
        print(f"  LODO honest accuracy:        {tool_calibration['average_accuracy']:.1%}")
        for cn, info in tool_calibration['per_class_accuracy'].items():
            print(f"    {cn:14s} {info['accuracy']:.1%}")
        print()
        print("Surface Classifier (Group T):")
        print(f"  All-data training accuracy:  ~100% (memorized; expected)")
        print(f"  LODO honest accuracy:        {surf_calibration['average_accuracy']:.1%}")
        for cn, info in surf_calibration['per_class_accuracy'].items():
            print(f"    {cn:14s} {info['accuracy']:.1%}")
    print("=" * 70)
    print("Training complete.")


if __name__ == "__main__":
    main()
