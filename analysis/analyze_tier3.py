"""
analyze_tier3.py — analysis for the Tier-3 complexity study.

Ingests the per-(model, replicate) JSON files produced by
    eval_harness_v053.py --task-set complexity-tier3 --save-json ...
and produces:

  1. results/tier3/tier3_attempts.csv    — one row per task attempt (tidy data)
  2. results/tier3/tier3_matrix.csv      — accuracy per (task, level, model) cell
  3. results/tier3/tier3_degradation.png — LOW -> MED -> HIGH accuracy curves
  4. A printed report: per-model scores, the complexity matrices, and a
     "systematic wrong-answer" section that flags deterministic failures
     (e.g. gpt-4.1 anchoring to 12798, o4-mini argument-invention).

Usage (from the umw_agentic project root, after the sweep has run):
    python analyze_tier3.py
    python analyze_tier3.py --results-dir results/tier3
    python analyze_tier3.py --results-dir some/other/folder --no-plot

The model for each file is inferred from its filename tag
(<tag>_tier3_r<N>.json), so keep the naming that run_tier3_sweep.bat uses.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

# --- Presentation constants ---------------------------------------------------

LEVEL_ORDER = ["LOW", "MED", "HIGH"]
STEM_ORDER = ["first-not-new", "argmax-worn", "argmax-lvdt"]

# Map filename tags -> readable model labels. Extend if you add models.
TAG_TO_MODEL = {
    "haiku": "Haiku 4.5",
    "sonnet": "Sonnet 4.6",
    "opus": "Opus 4.7",
    "gpt41": "gpt-4.1",
    "gpt41mini": "gpt-4.1-mini",
    "o4mini": "o4-mini",
}
# Column order for tables/plots (only those actually present are shown).
MODEL_ORDER = ["Haiku 4.5", "Sonnet 4.6", "Opus 4.7",
               "gpt-4.1", "gpt-4.1-mini", "o4-mini"]

TASKID_RE = re.compile(r"^T3-(.+)-(LOW|MED|HIGH)-([ABC])$")
FILENAME_RE = re.compile(r"^(?P<tag>.+)_tier3_r(?P<rep>\d+)\.json$", re.IGNORECASE)


def infer_model_and_rep(path):
    """Return (model_label, replicate) inferred from the filename."""
    base = os.path.basename(path)
    m = FILENAME_RE.match(base)
    if not m:
        # Fall back: strip .json, use whole stem as the model label, rep=1.
        return os.path.splitext(base)[0], 1
    tag = m.group("tag").lower()
    rep = int(m.group("rep"))
    return TAG_TO_MODEL.get(tag, tag), rep


def load_attempts(results_dir):
    """Load every *_tier3_r*.json into a flat list of attempt dicts."""
    files = sorted(glob.glob(os.path.join(results_dir, "*_tier3_r*.json")))
    if not files:
        # Be forgiving: also accept any *.json in the dir.
        files = sorted(glob.glob(os.path.join(results_dir, "*.json")))
    attempts = []
    for path in files:
        model, rep = infer_model_and_rep(path)
        try:
            records = json.loads(open(path, encoding="utf-8").read())
        except Exception as exc:  # noqa: BLE001
            print(f"  [warn] could not read {path}: {exc}", file=sys.stderr)
            continue
        for r in records:
            tid = r.get("task_id", "")
            tm = TASKID_RE.match(tid)
            if not tm:
                continue  # skip non-Tier-3 rows if any slipped in
            stem, level, instance = tm.group(1), tm.group(2), tm.group(3)
            tool_calls = r.get("tool_calls") or []
            attempts.append({
                "model": model,
                "replicate": rep,
                "task_id": tid,
                "stem": stem,
                "level": level,
                "instance": instance,
                "expected": str(r.get("expected_answer")),
                "answer": str(r.get("final_answer")),
                "correct": bool(r.get("correct")),
                "latency_s": r.get("latency_s"),
                "input_tokens": r.get("input_tokens"),
                "output_tokens": r.get("output_tokens"),
                "reasoning_tokens": r.get("reasoning_tokens"),
                "n_turns": r.get("n_turns"),
                "n_tool_calls": len(tool_calls),
                "stopped_reason": r.get("stopped_reason"),
                "error": r.get("error"),
                "errored": bool(r.get("error")),
                "source_file": os.path.basename(path),
            })
    return attempts, files


def present_models(attempts):
    seen = {a["model"] for a in attempts}
    ordered = [m for m in MODEL_ORDER if m in seen]
    ordered += sorted(m for m in seen if m not in MODEL_ORDER)
    return ordered


def fmt_pct(num, den):
    return f"{100.0 * num / den:5.1f}%" if den else "   -  "


def print_overall(attempts, models):
    print("\n" + "=" * 68)
    print("OVERALL SCORE PER MODEL  (correct / attempts across all Tier-3 tasks)")
    print("=" * 68)
    for model in models:
        rows = [a for a in attempts if a["model"] == model]
        n = len(rows)
        c = sum(1 for a in rows if a["correct"])
        reps = sorted({a["replicate"] for a in rows})
        print(f"  {model:<16} {c:>3}/{n:<3}  = {fmt_pct(c, n)}   "
              f"(replicates: {','.join(map(str, reps))})")


def print_matrix(attempts, models):
    """Accuracy per (stem, level) x model cell — one block per underlying task,
    then an aggregate across all three tasks."""
    def cell(model, stem, level):
        rows = [a for a in attempts
                if a["model"] == model and a["stem"] == stem
                and a["level"] == level]
        n = len(rows)
        c = sum(1 for a in rows if a["correct"])
        return c, n

    def block(title, stems):
        print("\n" + "-" * 68)
        print(title)
        print("-" * 68)
        header = "  level  " + "".join(f"{m:>16}" for m in models)
        print(header)
        for level in LEVEL_ORDER:
            cells = []
            for model in models:
                tc = tn = 0
                for stem in stems:
                    c, n = cell(model, stem, level)
                    tc += c
                    tn += n
                cells.append(f"{fmt_pct(tc, tn):>16}")
            print(f"  {level:<5}" + "".join(cells))

    for stem in STEM_ORDER:
        if any(a["stem"] == stem for a in attempts):
            block(f"T3-{stem}   (accuracy by complexity level)", [stem])
    block("ALL TASKS COMBINED   (accuracy by complexity level)", STEM_ORDER)


def print_wrong_answers(attempts, models):
    """For each model, list wrong-answer patterns and flag deterministic ones."""
    print("\n" + "=" * 68)
    print("SYSTEMATIC WRONG-ANSWER REPORT")
    print("=" * 68)
    print("  Flags a wrong answer as DETERMINISTIC when the same incorrect")
    print("  cycle is returned on every attempt of a given task.\n")
    any_wrong = False
    for model in models:
        wrong = [a for a in attempts if a["model"] == model and not a["correct"]]
        if not wrong:
            print(f"  {model:<16} clean sweep — no incorrect answers.")
            continue
        any_wrong = True
        print(f"  {model}:")
        # Group by underlying task (stem) to spot repeated wrong attractors.
        by_stem = defaultdict(list)
        for a in wrong:
            by_stem[a["stem"]].append(a)
        for stem in STEM_ORDER:
            grp = by_stem.get(stem, [])
            if not grp:
                continue
            total_attempts = sum(1 for a in attempts
                                 if a["model"] == model and a["stem"] == stem)
            answer_counts = Counter(a["answer"] for a in grp)
            expected = grp[0]["expected"]
            modal_ans, modal_n = answer_counts.most_common(1)[0]
            # Deterministic if a single wrong answer covers *all* attempts of
            # this task (i.e. it never got it right and never varied).
            deterministic = (modal_n == total_attempts and len(answer_counts) == 1)
            tag = "  <-- DETERMINISTIC" if deterministic else ""
            detail = ", ".join(f"{ans}x{cnt}" for ans, cnt in
                               answer_counts.most_common())
            print(f"    T3-{stem:<14} {len(grp)}/{total_attempts} wrong "
                  f"(expected {expected}; answers: {detail}){tag}")
        print()
    if not any_wrong:
        print("  No incorrect answers anywhere in the sweep.")


def print_incomplete(errored):
    """List runs that errored out (e.g. ran out of API credit) so they're
    visible and excluded from accuracy rather than counted as 0%."""
    if not errored:
        return
    print("\n" + "=" * 68)
    print("INCOMPLETE / ERRORED ATTEMPTS  (excluded from accuracy — re-run these)")
    print("=" * 68)
    by_model = Counter(a["model"] for a in errored)
    for model, n in sorted(by_model.items()):
        files = sorted({a["source_file"] for a in errored if a["model"] == model})
        print(f"  {model:<16} {n:>3} errored attempt(s) in: {', '.join(files)}")
    # Show one representative error message so the cause is obvious.
    sample = next((a.get("error") for a in errored if a.get("error")), "")
    sample = str(sample).replace("\n", " ")
    if "message" in sample:
        sample = sample.split("message", 1)[1][:120]
    print(f"\n  Representative error: ...{sample}")


def write_csv(attempts, path):
    import csv
    cols = ["model", "replicate", "stem", "level", "instance", "task_id",
            "expected", "answer", "correct", "errored", "latency_s",
            "input_tokens", "output_tokens", "reasoning_tokens", "n_turns",
            "n_tool_calls", "stopped_reason", "error", "source_file"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for a in attempts:
            w.writerow({k: a.get(k) for k in cols})
    print(f"\nWrote tidy attempts -> {path}")


def write_matrix_csv(attempts, models, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["stem", "level", "model", "correct", "attempts", "accuracy"])
        for stem in STEM_ORDER:
            for level in LEVEL_ORDER:
                for model in models:
                    rows = [a for a in attempts if a["model"] == model
                            and a["stem"] == stem and a["level"] == level]
                    n = len(rows)
                    c = sum(1 for a in rows if a["correct"])
                    acc = (c / n) if n else ""
                    w.writerow([stem, level, model, c, n, acc])
    print(f"Wrote accuracy matrix -> {path}")


def make_plot(attempts, models, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # noqa: BLE001
        print(f"  [skip plot] matplotlib unavailable: {exc}", file=sys.stderr)
        return

    stems = [s for s in STEM_ORDER if any(a["stem"] == s for a in attempts)]
    n = len(stems) + 1  # one panel per task + aggregate
    fig, axes = plt.subplots(1, n, figsize=(4.2 * n, 4.0), sharey=True)
    if n == 1:
        axes = [axes]

    # Colour-blind-safe qualitative palette (Okabe-Ito).
    palette = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]
    color = {m: palette[i % len(palette)] for i, m in enumerate(models)}

    def acc(model, stems_subset, level):
        rows = [a for a in attempts if a["model"] == model
                and a["stem"] in stems_subset and a["level"] == level]
        n = len(rows)
        return (sum(1 for a in rows if a["correct"]) / n) if n else None

    panels = [(f"T3-{s}", [s]) for s in stems] + [("All tasks", stems)]
    x = list(range(len(LEVEL_ORDER)))
    for ax, (title, subset) in zip(axes, panels):
        for model in models:
            ys = [acc(model, subset, lv) for lv in LEVEL_ORDER]
            ax.plot(x, [(-0.02 if y is None else y) for y in ys],
                    marker="o", label=model, color=color[model], linewidth=2)
        ax.set_title(title, fontsize=11)
        ax.set_xticks(x)
        ax.set_xticklabels(LEVEL_ORDER)
        ax.set_ylim(-0.05, 1.05)
        ax.grid(True, axis="y", alpha=0.3)
        ax.set_xlabel("prompt complexity")
    axes[0].set_ylabel("accuracy")
    axes[-1].legend(fontsize=8, loc="lower left")
    fig.suptitle("Tier-3 complexity degradation curves", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(path, dpi=150)
    print(f"Wrote degradation plot -> {path}")


def make_ranking_plot(attempts, models, path):
    """Overall-accuracy ranking bar chart, coloured by vendor."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # noqa: BLE001
        print(f"  [skip ranking plot] matplotlib unavailable: {exc}", file=sys.stderr)
        return
    claude = {"Haiku 4.5", "Sonnet 4.6", "Opus 4.7"}
    rows = []
    for m in models:
        r = [a for a in attempts if a["model"] == m]
        n = len(r)
        c = sum(1 for a in r if a["correct"])
        rows.append((m, 100.0 * c / n if n else 0.0))
    rows.sort(key=lambda x: -x[1])
    labels = [m for m, _ in rows]
    vals = [v for _, v in rows]
    col = ["#009E73" if m in claude else "#E69F00" for m, _ in rows]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bars = ax.bar(labels, vals, color=col, edgecolor="white")
    for (m, v), b in zip(rows, bars):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%",
                ha="center", va="bottom", fontsize=10, weight="bold")
    ax.set_ylim(0, 105)
    ax.set_ylabel("Tier-3 accuracy (%)")
    ax.set_title("Tier-3 model ranking  (green = Claude, orange = OpenAI)")
    ax.grid(True, axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    print(f"Wrote ranking chart -> {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--results-dir", default=os.path.join(here, "results", "tier3"),
                    help="Folder containing *_tier3_r*.json (default: results/tier3)")
    ap.add_argument("--no-plot", action="store_true", help="Skip the PNG plot")
    args = ap.parse_args()

    all_attempts, files = load_attempts(args.results_dir)
    if not all_attempts:
        print(f"No Tier-3 result JSON found in {args.results_dir}.")
        print("Run the sweep first (run_tier3_sweep.bat), then re-run this.")
        sys.exit(1)

    completed = [a for a in all_attempts if not a["errored"]]
    errored = [a for a in all_attempts if a["errored"]]
    print(f"Loaded {len(all_attempts)} attempts from {len(files)} file(s): "
          f"{len(completed)} completed, {len(errored)} errored/incomplete.")

    print_incomplete(errored)

    # Always write the full tidy CSV (including errored rows, flagged).
    os.makedirs(args.results_dir, exist_ok=True)
    write_csv(all_attempts, os.path.join(args.results_dir, "tier3_attempts.csv"))

    if not completed:
        print("\nNo completed attempts to analyze yet — fix the errors above "
              "and re-run the affected models.")
        sys.exit(0)

    models = present_models(completed)
    print(f"\nModels with completed data ({len(models)}): {', '.join(models)}")

    print_overall(completed, models)
    print_matrix(completed, models)
    print_wrong_answers(completed, models)

    write_matrix_csv(completed, models,
                     os.path.join(args.results_dir, "tier3_matrix.csv"))
    if not args.no_plot:
        make_plot(completed, models,
                  os.path.join(args.results_dir, "tier3_degradation.png"))
        make_ranking_plot(completed, models,
                          os.path.join(args.results_dir, "tier3_ranking.png"))
    print("\nDone.")


if __name__ == "__main__":
    main()
