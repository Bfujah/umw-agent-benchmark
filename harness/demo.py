"""
End-to-end demo: load one welding cycle, run the full diagnostic, print results.

Usage:
    python scripts/demo.py                                    # synthetic data
    python scripts/demo.py /path/to/Dataset/1.csv             # real cycle from disk
    python scripts/demo.py /path/to/Dataset/1.csv --json      # JSON output
    python scripts/demo.py /path/to/Dataset/1.csv --investigate

The --investigate flag runs a few of the Pattern C investigation tools after
the main diagnostic, demonstrating what the LLM Orchestrator (commit 3) will
have available.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

# Make the package importable when running from the repo root
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from umw_agentic import (  # noqa: E402
    DeterministicOrchestrator,
    InvestigationError,
    fetch_per_class_probabilities,
    fetch_raw_signal_slice,
    format_json_report,
    format_text_report,
    get_top_features_for_prediction,
    load_signal,
    summarize_per_sensor_contribution,
)


def run_investigation_demo(diagnostic, signal):
    """Show off the Pattern C tools available to the LLM Orchestrator."""
    print()
    print("─" * 75)
    print("INVESTIGATION TOOLS (Pattern C — what the LLM Orchestrator can call)")
    print("─" * 75)

    # 1. Top features overall
    try:
        top_features = get_top_features_for_prediction(
            diagnostic, "sensor_analyst", top_k=5
        )
        print()
        print("Top 5 most-distinctive features in this cycle:")
        for f in top_features:
            print(f"  {f['feature_name']:32s}  value={f['value']:+8.3f}  "
                  f"z={f['z_score']:+5.2f}")
    except InvestigationError as e:
        print(f"\n  (top features unavailable: {e})")

    # 2. Per-sensor contribution
    try:
        per_sensor = summarize_per_sensor_contribution(diagnostic)
        print()
        print("Per-sensor magnitude summary:")
        for sensor, stats in sorted(per_sensor.items(),
                                     key=lambda kv: -kv[1]["mean_z"]):
            print(f"  {sensor:14s}  mean|z|={stats['mean_z']:.3f}  "
                  f"max|z|={stats['max_z']:.3f}  ({stats['n_features']} features)")
    except InvestigationError as e:
        print(f"\n  (per-sensor summary unavailable: {e})")

    # 3. Per-class probabilities for implemented classifiers
    print()
    print("Per-class probability distributions:")
    for agent_name in ["tool_condition_classifier", "surface_condition_classifier"]:
        try:
            probs = fetch_per_class_probabilities(diagnostic, agent_name)
            label = agent_name.replace("_", " ").title()
            print(f"  {label}:")
            for cls, p in sorted(probs.items(), key=lambda kv: -kv[1]):
                bar = "█" * int(p * 40)
                print(f"    {cls:14s}  {p:6.1%}  {bar}")
        except InvestigationError:
            print(f"  {agent_name}: not available (model not trained)")

    # 4. Signal slice of one sensor in the middle of the weld
    try:
        if signal is not None:
            n_samples = signal.shape[1]
            total_s = n_samples / 200_000
            mid = total_s / 2
            slice_info = fetch_raw_signal_slice(
                signal, sensor_name="Power",
                time_start_s=mid - 0.05, time_end_s=mid + 0.05,
            )
            print()
            print(f"Power-sensor slice [{slice_info['time_start_s']:.3f}s, "
                  f"{slice_info['time_end_s']:.3f}s]:")
            s = slice_info["stats"]
            print(f"  range [{s['min']:.3f}, {s['max']:.3f}]  "
                  f"mean {s['mean']:.3f}  std {s['std']:.3f}")
            print(f"  ({slice_info['n_samples_in_range']:,} samples in range, "
                  f"{slice_info['n_samples_returned']} returned)")
    except InvestigationError as e:
        print(f"\n  (signal slice unavailable: {e})")


def main():
    parser = argparse.ArgumentParser(description="UMW Agentic Framework demo")
    parser.add_argument(
        "cycle_path", nargs="?", default=None,
        help="Path to a cycle CSV (e.g. Dataset/1.csv). If omitted, uses synthetic data."
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output JSON instead of human-readable text."
    )
    parser.add_argument(
        "--investigate", action="store_true",
        help="Also run a few investigation tools after the main diagnostic."
    )
    parser.add_argument(
        "--model-dir", default=None,
        help="Override the classifier model directory."
    )
    args = parser.parse_args()

    # Resolve the signal
    signal = None
    cycle_id = "synthetic"
    if args.cycle_path:
        cycle_path = Path(args.cycle_path)
        signal = load_signal(cycle_path.parent, cycle_path.stem)
        if signal is None:
            print(f"ERROR: could not load signal from {cycle_path}", file=sys.stderr)
            sys.exit(1)
        cycle_id = cycle_path.stem
    else:
        print("(No cycle path given — using synthetic random data for demo.)")
        rng = np.random.RandomState(42)
        signal = rng.randn(5, 200_000).astype(np.float32)
        cycle_id = "synthetic_demo"

    # Run the diagnostic
    orch = DeterministicOrchestrator(model_dir=args.model_dir)
    diag = orch.diagnose_sync(signal=signal, cycle_id=cycle_id)

    # Report
    if args.json:
        print(format_json_report(diag))
    else:
        print(format_text_report(diag))

    if args.investigate:
        run_investigation_demo(diag, signal)


if __name__ == "__main__":
    main()
