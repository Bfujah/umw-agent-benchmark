"""
decompose_phi_f.py -- the Phi/f decomposition for Tier-3 rule-following tasks.

THE QUESTION
------------
A Tier-3 answer is  y = Phi( f(x_1), ..., f(x_n) ):  the agent reads a per-cycle
quantity f for each cohort cycle (a probability, a confidence, a sensor
statistic, a prediction) and aggregates them with Phi (argmax + tie-break,
first-match, or count). The paper's thesis is that failures live in Phi, not f.

This script tests that directly. For every Tier-3 attempt it replays the tool
log, recovers the f value the model ACTUALLY received for each cohort cycle,
and classifies every FAILURE as one of:

  f-error   : the model did not obtain the correct f for all cohort cycles
              (a cycle was never queried, a load/tool call errored, or it
              refused) -- a retrieval / measurement failure.
  Phi-error : the model obtained the correct f for every cohort cycle and
              STILL produced the wrong answer -- a pure aggregation failure.

The headline it produces: of all Tier-3 failures, what fraction are Phi-errors
(the model held every correct input and still aggregated wrong)?

REQUIRES  the harness at v0.5.5+, which logs each tool call's "result" in the
result JSON (see _compact_tool_result in eval_harness_v053.py). Runs on the
result JSONs alone -- no dataset or API needed -- because ground-truth f is
recovered from the (deterministic) tool outputs pooled across all attempts.

USAGE (from the project root, after a Tier-3 sweep that used v0.5.5+):
    python decompose_phi_f.py --results-dir results/advanced
    python decompose_phi_f.py --results-dir results/redesign
    python decompose_phi_f.py --results-dir results --glob "**/*.json"

Outputs: phi_f_decomposition.csv and (if matplotlib is present) phi_f_split.png
in the results dir.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

# Default cohort used by the base/complexity Tier-3 tasks (ADVANCED_COHORT in
# the harness). The redesign runs list their cohort in the question, which we
# parse and prefer when present.
DEFAULT_COHORT = [12798, 12810, 12855, 12891, 12915, 12923, 12938, 12970]

TAGS = {"gpt41mini": "gpt-4.1-mini", "gpt41": "gpt-4.1", "o4mini": "o4-mini",
        "haiku": "Haiku 4.5", "sonnet": "Sonnet 4.6", "opus": "Opus 4.7"}
MODEL_ORDER = ["Haiku 4.5", "Sonnet 4.6", "Opus 4.7", "o4-mini",
               "gpt-4.1-mini", "gpt-4.1"]

# Underlying task families and how f is aggregated (Phi).
FAMILIES = {
    "argmax-worn":    "argmax",   # f = P(Worn); Phi = argmax, first-listed tie-break
    "argmax-surface": "argmax",   # f = surface confidence; Phi = argmax, first tie-break
    "argmax-lvdt":    "argmax",   # f = LVDT mean_z; Phi = argmax
    "first-not-new":  "first",    # f = (prediction != New); Phi = first true in order
}
# The tool(s) that produce f for each family (used to detect tool-use
# failures). Includes both the stateful readers and the stateless
# cycle-addressed tools (--stateless-tools), so the decomposition works on
# either interface.
FTOOL = {
    "argmax-worn":    {"per_class_probabilities", "class_probabilities_cycle"},
    "argmax-surface": {"per_class_probabilities", "class_probabilities_cycle",
                       "classify", "classify_cycle"},
    "argmax-lvdt":    {"per_sensor_summary", "sensor_summary_cycle"},
    "first-not-new":  {"classify", "classify_cycle",
                       "per_class_probabilities", "class_probabilities_cycle"},
}
# Failure taxonomy (root cause of a wrong Tier-3 answer):
#   measurement : a retrieved f value disagreed with ground truth (substrate
#                 wrong). Expected ~0 -- this is the invariant we establish.
#   tool-use    : the f-tool errored (e.g. fabricated arguments) or the agent
#                 refused -- it could not obtain f.
#   aggregation : the agent obtained the winner's correct f (and, for
#                 first-match, its predecessors) and STILL answered another
#                 cycle -- a pure Phi failure (anchoring / tie mis-selection).
#   coverage    : the f-tool succeeded but the agent never queried the decisive
#                 cycle (loaded-then-queried off-by-one, or never re-loaded), so
#                 it aggregated over an incomplete set -- an orchestration
#                 failure over f, not a wrong measurement.
# aggregation + coverage + tool-use are all "agent-side" (not-f); only
# 'measurement' would implicate f itself.
NUM_TOL = 1e-6


def model_of(fname: str) -> str:
    low = fname.lower()
    for tag, name in TAGS.items():          # gpt41mini before gpt41
        if tag in low:
            return name
    return "unknown"


def family_of(task_id: str) -> str | None:
    for fam in FAMILIES:
        if fam in task_id:
            return fam
    return None


def parse_cohort(question: str) -> list[int]:
    """Prefer the cohort listed in the question ('Cycles to consider: a, b, ...');
    fall back to the default advanced cohort."""
    m = re.search(r"[Cc]ycles to consider:\s*([0-9,\s]+)", question or "")
    if m:
        nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
        if len(nums) >= 2:
            return nums
    return list(DEFAULT_COHORT)


def cycle_from_load(tc: dict) -> int | None:
    """The cycle a load_cycle call successfully loaded (None if it errored)."""
    res = tc.get("result")
    if isinstance(res, dict):
        if "error" in res:
            return None
        cid = res.get("cycle_id")
        if cid is not None:
            m = re.search(r"\d+", str(cid))
            if m:
                return int(m.group())
    # fall back to the requested path
    path = str(tc.get("input", {}).get("cycle_path", ""))
    m = re.search(r"(\d+)\.csv", path)
    return int(m.group(1)) if m else None


def observed_f(record: dict, family: str) -> dict[int, object]:
    """Replay the tool log and return {cycle: f_value} for the values the model
    actually received. Works for both interfaces: stateful readers are
    attributed to the most recently loaded cycle; stateless cycle-addressed
    tools carry their cycle in the tool input."""
    obs: dict[int, object] = {}
    cur: int | None = None                     # last stateful load
    for tc in record.get("tool_calls") or []:
        name = tc.get("name")
        res = tc.get("result")
        inp = tc.get("input") or {}
        if name == "load_cycle":
            c = cycle_from_load(tc)
            if c is not None:
                cur = c
            continue
        # cycle this call pertains to: explicit input (stateless) else current
        if "cycle" in inp:
            m = re.search(r"\d+", str(inp["cycle"]))
            cyc = int(m.group()) if m else None
        else:
            cyc = cur
        if cyc is None or not isinstance(res, dict) or "error" in res:
            continue

        def _nums():  # numeric probability values, excluding the 'cycle' echo
            return [float(v) for k, v in res.items()
                    if k != "cycle" and isinstance(v, (int, float))]

        if family == "argmax-worn":
            if name in ("per_class_probabilities", "class_probabilities_cycle") and \
                    inp.get("classifier") == "tool_condition_classifier" and "Worn" in res:
                obs[cyc] = float(res["Worn"])
        elif family == "argmax-surface":
            if name in ("classify", "classify_cycle") and \
                    inp.get("classifier") == "surface_condition_classifier" and \
                    res.get("confidence") is not None:
                obs[cyc] = float(res["confidence"])
            elif name in ("per_class_probabilities", "class_probabilities_cycle") and \
                    inp.get("classifier") == "surface_condition_classifier":
                vals = _nums()
                if vals:
                    obs[cyc] = max(vals)
        elif family == "argmax-lvdt":
            if name in ("per_sensor_summary", "sensor_summary_cycle"):
                lv = res.get("LVDT")
                if isinstance(lv, dict) and lv.get("mean_z") is not None:
                    obs[cyc] = float(lv["mean_z"])
        elif family == "first-not-new":
            if name in ("classify", "classify_cycle") and \
                    inp.get("classifier") == "tool_condition_classifier" and \
                    res.get("prediction") is not None:
                obs[cyc] = str(res["prediction"])
            elif name in ("per_class_probabilities", "class_probabilities_cycle") and \
                    inp.get("classifier") == "tool_condition_classifier":
                num = {k: float(v) for k, v in res.items()
                       if k != "cycle" and isinstance(v, (int, float))}
                if num:
                    obs[cyc] = max(num, key=num.get)  # argmax class label
    return obs


def f_equal(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= NUM_TOL
    return str(a) == str(b)


def load_records(results_dir: str, pattern: str):
    rows = []
    for path in sorted(glob.glob(os.path.join(results_dir, pattern), recursive=True)):
        base = os.path.basename(path)
        try:
            recs = json.loads(open(path, encoding="utf-8").read())
        except Exception as e:  # noqa: BLE001
            print(f"  [warn] {base}: {e}", file=sys.stderr)
            continue
        if not isinstance(recs, list):
            continue
        for r in recs:
            fam = family_of(str(r.get("task_id", "")))
            if fam is None:
                continue
            rows.append({"file": base, "model": model_of(base), "family": fam,
                         "record": r})
    return rows


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--results-dir", default=os.path.join(here, "results", "advanced"))
    ap.add_argument("--glob", default="*.json",
                    help="Glob under --results-dir (use '**/*.json' to recurse).")
    args = ap.parse_args()

    rows = load_records(args.results_dir, args.glob)
    if not rows:
        print(f"No Tier-3 rule-task records with tool results found in "
              f"{args.results_dir}. Ensure the sweep ran on harness v0.5.5+ "
              f"(each tool_call must carry a 'result').")
        sys.exit(1)

    # Detect whether tool results are present at all (older runs won't have them).
    has_results = any(
        isinstance(tc.get("result"), (dict, list))
        for row in rows for tc in (row["record"].get("tool_calls") or [])
    )
    if not has_results:
        print("Tool calls carry no 'result' field -- these traces predate "
              "harness v0.5.5. Re-run the Tier-3 sweep with the updated harness.")
        sys.exit(1)

    # Ground-truth f per (family, cohort-key, cycle): pool observed values across
    # all attempts (tools are deterministic, so observations agree). We key by
    # the cohort so redesign and base runs don't cross-contaminate.
    gt_pool = defaultdict(lambda: defaultdict(Counter))
    for row in rows:
        rec = row["record"]
        cohort = tuple(parse_cohort(rec.get("question", "")))
        key = (row["family"], cohort)
        for cyc, val in observed_f(rec, row["family"]).items():
            gt_pool[key][cyc][_hashable(val)] += 1
    gt_f = {key: {cyc: ctr.most_common(1)[0][0] for cyc, ctr in cyc_map.items()}
            for key, cyc_map in gt_pool.items()}

    # Classify every attempt.
    per_attempt = []
    for row in rows:
        rec = row["record"]
        fam = row["family"]
        cohort = parse_cohort(rec.get("question", ""))
        key = (fam, tuple(cohort))
        gt = gt_f.get(key, {})
        obs = observed_f(rec, fam)
        correct = bool(rec.get("correct"))
        refused = str(rec.get("final_answer", "")).strip().lower().startswith("insufficient")

        # Which cohort cycles did the model obtain the correct f for?
        obtained = [c for c in cohort if c in obs and c in gt and f_equal(obs[c], gt[c])]
        obtained_set = set(obtained)
        missing = [c for c in cohort if c not in obtained]
        # Measurement-wrong: a retrieved value disagrees with (deterministic)
        # ground truth. This is the invariant tripwire -- expected empty.
        wrong_meas = [c for c in cohort if c in obs and c in gt
                      and not f_equal(obs[c], gt[c])]

        # Did an f-tool itself error (e.g. o4-mini's fabricated arguments)?
        ftools = FTOOL[fam]
        ftool_err = sum(1 for tc in (rec.get("tool_calls") or [])
                        if tc.get("name") in ftools
                        and isinstance(tc.get("result"), dict)
                        and "error" in tc["result"])

        # Winner-based sufficiency: did the agent obtain the decisive value?
        # For argmax that is the winner's f (the maximum); for first-match, the
        # winner AND every cycle before it (to know it is first).
        winner = None
        m_w = re.search(r"\d+", str(rec.get("expected_answer", "")))
        if m_w:
            winner = int(m_w.group())
        if FAMILIES.get(fam) == "first" and winner in cohort:
            widx = cohort.index(winner)
            has_decisive = all(cohort[i] in obtained_set for i in range(widx + 1))
        else:  # argmax
            has_decisive = winner in obtained_set

        if correct:
            klass = "correct"
        elif wrong_meas:
            klass = "measurement"          # substrate returned a wrong value
        elif refused or ftool_err > 0:
            klass = "tool-use"             # could not drive the tool / refused
        elif has_decisive:
            klass = "aggregation"          # had the decisive value, answered another
        else:
            klass = "coverage"            # tool worked, never queried the decisive cycle
        coverage = len(obtained) / len(cohort) if cohort else 0.0

        # Signature: what the wrong answer was, relative to the cohort order.
        sig = ""
        if klass in ("aggregation", "coverage"):
            ans = str(rec.get("final_answer", "")).strip()
            m = re.search(r"\d+", ans)
            ansnum = int(m.group()) if m else None
            if ansnum == cohort[0]:
                sig = "answered-first-listed"
            elif ansnum in cohort:
                sig = "other-cohort-cycle"
            else:
                sig = "off-cohort"

        per_attempt.append({
            "file": row["file"], "model": row["model"], "family": fam,
            "task_id": rec.get("task_id"), "class": klass,
            "correct": correct, "final_answer": rec.get("final_answer"),
            "expected": rec.get("expected_answer"),
            "n_cohort": len(cohort), "n_obtained": len(obtained),
            "n_missing": len(missing), "coverage": round(coverage, 3),
            "winner_obtained": (winner in obtained_set), "signature": sig,
        })

    # ---- Report ----
    CLASSES = ["measurement", "aggregation", "coverage", "tool-use"]
    failures = [a for a in per_attempt if a["class"] in CLASSES]
    n_fail = len(failures)
    n_total = len(per_attempt)
    n_correct = sum(1 for a in per_attempt if a["class"] == "correct")

    def n(cls, rows=failures):
        return sum(1 for a in rows if a["class"] == cls)

    print("=" * 72)
    print("PHI / f DECOMPOSITION OF TIER-3 FAILURES")
    print("=" * 72)
    print(f"  Attempts analysed : {n_total}  ({n_correct} correct, {n_fail} failed)")
    if not n_fail:
        print("  No failures to decompose.");
    else:
        n_meas = n("measurement")
        n_agg = n("aggregation")
        n_cov = n("coverage")
        n_tool = n("tool-use")
        agent_side = n_agg + n_cov + n_tool
        print(f"\n  ROOT CAUSE OF FAILURE")
        print(f"    measurement (f wrong)     : {n_meas}/{n_fail}  ({n_meas/n_fail:.0%})"
              f"   <- the classifier/substrate returned a wrong value")
        print(f"    aggregation (Phi)         : {n_agg}/{n_fail}  ({n_agg/n_fail:.0%})"
              f"   <- had the decisive value, answered another cycle")
        print(f"    coverage (orchestration)  : {n_cov}/{n_fail}  ({n_cov/n_fail:.0%})"
              f"   <- tool worked, never queried the decisive cycle")
        print(f"    tool-use                  : {n_tool}/{n_fail}  ({n_tool/n_fail:.0%})"
              f"   <- fabricated args / refusal; could not obtain f")
        print(f"    ------------------------------------------------")
        print(f"    agent-side (not f)        : {agent_side}/{n_fail}  "
              f"({agent_side/n_fail:.0%})")

        print("\n  By model  (measurement / aggregation / coverage / tool-use):")
        for model in MODEL_ORDER + sorted({a["model"] for a in per_attempt} - set(MODEL_ORDER)):
            mf = [a for a in failures if a["model"] == model]
            if not mf:
                continue
            print(f"    {model:<14} {n('measurement',mf)} / {n('aggregation',mf)} / "
                  f"{n('coverage',mf)} / {n('tool-use',mf)}   (n={len(mf)})")

        print("\n  By task family  (measurement / aggregation / coverage / tool-use):")
        for fam in FAMILIES:
            ff = [a for a in failures if a["family"] == fam]
            if not ff:
                continue
            print(f"    {fam:<16} {n('measurement',ff)} / {n('aggregation',ff)} / "
                  f"{n('coverage',ff)} / {n('tool-use',ff)}   (n={len(ff)})")

        sigs = Counter(a["signature"] for a in failures
                       if a["class"] in ("aggregation", "coverage") and a["signature"])
        if sigs:
            print("\n  Wrong-answer signatures (aggregation + coverage):")
            for s, c in sigs.most_common():
                print(f"    {s:<22} {c}")

        print("\n  READING")
        print("  The headline is the measurement row: if it is 0, the per-cycle")
        print("  function f was never the cause -- every failure is the agent's")
        print("  orchestration of f (coverage), its aggregation Phi (anchoring /")
        print("  tie mis-selection), or its tool-use. Failures live in the agent's")
        print("  use of f, not in f itself.")

    # ---- CSV ----
    out_csv = os.path.join(args.results_dir, "phi_f_decomposition.csv")
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(per_attempt[0].keys()))
        w.writeheader()
        w.writerows(per_attempt)
    print(f"\nWrote {out_csv}")

    # ---- Figure ----
    _make_figure(per_attempt, args.results_dir)


def _hashable(v):
    return round(v, 9) if isinstance(v, float) else v


def _make_figure(per_attempt, results_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        print("  [note] matplotlib not available; skipping figure.")
        return
    CATS = [("measurement", "measurement ($f$ wrong)", "#D55E00"),
            ("aggregation", "aggregation ($\\Phi$)", "#0072B2"),
            ("coverage",    "coverage (orchestration)", "#56B4E9"),
            ("tool-use",    "tool-use", "#E69F00")]
    # Show every model that was evaluated -- including those with zero failures
    # (their perfect score is itself informative), so the reader sees the full
    # reasoning/non-reasoning split rather than only the models that failed.
    present = {a["model"] for a in per_attempt}
    models = [m for m in MODEL_ORDER if m in present]
    models += sorted(present - set(MODEL_ORDER))
    if not models:
        print("  [note] no attempts to plot.")
        return
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    x = list(range(len(models)))
    bottom = [0] * len(models)
    for cls, label, color in CATS:
        vals = [sum(1 for a in per_attempt if a["model"] == m and a["class"] == cls)
                for m in models]
        ax.bar(x, vals, bottom=bottom, label=label, color=color)
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_xticks(x)
    ax.set_xticklabels(models, rotation=20, ha="right")
    ax.set_ylabel("Tier-3 failures")
    ax.set_title("Root cause of Tier-3 failures: the measurement $f$ is never the culprit")
    ax.legend(frameon=False, fontsize=8)
    for i, tot in enumerate(bottom):
        # annotate every model, including the perfect ones (0 failures)
        ax.text(i, tot + 0.1, str(int(tot)), ha="center", fontsize=8,
                color="#555555" if tot == 0 else "black")
    ax.set_ylim(0, max(bottom + [1]) * 1.15)
    fig.tight_layout()
    out = os.path.join(results_dir, "phi_f_split.png")
    fig.savefig(out, dpi=150)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
