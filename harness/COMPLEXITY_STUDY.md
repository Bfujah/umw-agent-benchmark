# Tier-1 Complexity Study — Setup and Run Instructions

## What we're measuring

Does prompt complexity (noise) degrade classification performance on tasks
where all six models achieve baseline ceiling (Tier 1)? Three complexity
levels (LOW/MEDIUM/HIGH), three hand-written instances per level, three
underlying Tier-1 tasks, six models, three replicates.

Total: 486 task attempts (27 variants × 6 models × 3 replicates).

## What ships in this workstream

- **eval_harness_v052.py** — harness with `--task-set complexity-tier1` flag
- **complexity_variants_tool_12855.md** — 9 variants for T1-tool-12855 (correct: New)
- **complexity_variants_surface_12810.md** — 9 variants for T1-surface-12810 (correct: Polished)
- **complexity_variants_tool_12938.md** — 9 variants for T1-tool-12938 (correct: Worn)

The three .md files are the reviewable source of truth. The harness loads
and parses them at runtime. To iterate on wording, edit the .md file — no
Python changes needed.

## Setup

Copy all four files into the harness scripts directory:

```powershell
copy eval_harness_v052.py <DATA_ROOT>\umw_agentic\scripts\
copy complexity_variants_tool_12855.md <DATA_ROOT>\umw_agentic\scripts\
copy complexity_variants_surface_12810.md <DATA_ROOT>\umw_agentic\scripts\
copy complexity_variants_tool_12938.md <DATA_ROOT>\umw_agentic\scripts\
```

The three .md files must live in the SAME DIRECTORY as the harness .py
file. The harness looks for them via `Path(__file__).parent`.

Environment:

```powershell
conda activate umw
cd <DATA_ROOT>\umw_agentic
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:OPENAI_API_KEY = "sk-..."
```

## Step 1: Sanity check on Haiku (~$0.15, ~10 min)

Run all 27 variants on Haiku once. This confirms:
- The parser loads all three .md files without error
- Task IDs are generated correctly (should see 27 tasks)
- All variants produce valid answers (correct or incorrect, but not errors)
- Baseline expectation: Haiku at ceiling → likely 27/27 or 26/27

```powershell
python scripts\eval_harness_v052.py `
  --dataset "<DATA_ROOT>\UMW_Code\Dataset" `
  --task-set complexity-tier1 `
  --model claude-haiku-4-5 `
  --save-json haiku_complexity_sanity.json `
  --save-trace haiku_complexity_sanity.md
```

**What to check in the output:**
1. First line should say "running 27 tasks on claude-haiku-4-5"
2. Task IDs like `T1-tool-12855-LOW-A`, `T1-tool-12855-MED-B`, ..., `T1-tool-12938-HIGH-C`
3. Score should be near-perfect (27/27, or possibly 26/27 if one HIGH prompt confuses it)

**If Haiku scores below 24/27:** something is wrong with a specific
variant. Send me the failing task IDs and I'll inspect. Don't proceed to
the full sweep until this passes.

**If any task errors out** (crash, not incorrect answer): the parser has a
bug. Send me the traceback.

## Step 2: The 18-run full sweep (~$10, 2-3 hours)

Six models × three replicates each. **Run these sequentially** — the API
key rate limits will handle it fine.

**Haiku (3 replicates, ~$1):**

```powershell
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-haiku-4-5 --save-json haiku_complexity_r1.json --save-trace haiku_complexity_r1.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-haiku-4-5 --save-json haiku_complexity_r2.json --save-trace haiku_complexity_r2.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-haiku-4-5 --save-json haiku_complexity_r3.json --save-trace haiku_complexity_r3.md
```

**Sonnet (3 replicates, ~$1.60):**

```powershell
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-sonnet-4-6 --save-json sonnet_complexity_r1.json --save-trace sonnet_complexity_r1.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-sonnet-4-6 --save-json sonnet_complexity_r2.json --save-trace sonnet_complexity_r2.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-sonnet-4-6 --save-json sonnet_complexity_r3.json --save-trace sonnet_complexity_r3.md
```

**Opus (3 replicates, ~$6.50):**

Opus is by far the most expensive slice of this study. If you want to
economize, consider running only 1 replicate for Opus first, and only
proceed to r2/r3 if you see interesting variance at r1.

```powershell
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-opus-4-7 --save-json opus_complexity_r1.json --save-trace opus_complexity_r1.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-opus-4-7 --save-json opus_complexity_r2.json --save-trace opus_complexity_r2.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model claude-opus-4-7 --save-json opus_complexity_r3.json --save-trace opus_complexity_r3.md
```

**gpt-4.1 (3 replicates, ~$0.25):**

```powershell
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model gpt-4.1 --save-json gpt41_complexity_r1.json --save-trace gpt41_complexity_r1.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model gpt-4.1 --save-json gpt41_complexity_r2.json --save-trace gpt41_complexity_r2.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model gpt-4.1 --save-json gpt41_complexity_r3.json --save-trace gpt41_complexity_r3.md
```

**gpt-4.1-mini (3 replicates, ~$0.10):**

```powershell
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model gpt-4.1-mini --save-json gpt41mini_complexity_r1.json --save-trace gpt41mini_complexity_r1.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model gpt-4.1-mini --save-json gpt41mini_complexity_r2.json --save-trace gpt41mini_complexity_r2.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model gpt-4.1-mini --save-json gpt41mini_complexity_r3.json --save-trace gpt41mini_complexity_r3.md
```

**o4-mini (3 replicates, ~$0.80):**

```powershell
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model o4-mini --save-json o4mini_complexity_r1.json --save-trace o4mini_complexity_r1.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model o4-mini --save-json o4mini_complexity_r2.json --save-trace o4mini_complexity_r2.md
python scripts\eval_harness_v052.py --dataset "<DATA_ROOT>\UMW_Code\Dataset" --task-set complexity-tier1 --model o4-mini --save-json o4mini_complexity_r3.json --save-trace o4mini_complexity_r3.md
```

## Data structure after runs

Each JSON contains 27 TaskResult objects. Task IDs follow the pattern
`T1-<stem>-<LEVEL>-<INSTANCE>`. For analysis, group results:

```python
# For a given model, aggregate across replicates and instances:
# correctness rate per (task_stem, level) cell
# 9 data points per cell (3 instances × 3 replicates)
```

The natural analysis pivot: rows = complexity level (LOW/MED/HIGH),
columns = model, values = correctness rate. One matrix per underlying
task (tool-12855, surface-12810, tool-12938).

## Interpretation framework

**Expected outcome for reasoning-capable models (Haiku, Sonnet, Opus, o4-mini):**
- LOW: 9/9 correct per cell (at ceiling)
- MED: 8-9/9 (slight noise-sensitivity acceptable)
- HIGH: 7-9/9 (some degradation possible, magnitude is the interesting number)

**Expected outcome for non-reasoning models (gpt-4.1, gpt-4.1-mini):**
- LOW: 9/9 (baseline was already at ceiling)
- MED: ??/9 (this is where a divergent degradation curve would first appear)
- HIGH: ??/9

**The headline finding will be one of:**

- **Flat curves for all models** → complexity in this range doesn't matter.
  Would suggest we need to push HIGH further (500+ words) or add adversarial
  distractors. Update variants and re-run.

- **Convergent degradation** (all models drop similarly at HIGH) → complexity
  affects everyone. Absolute effect sizes matter more than model comparison.

- **Divergent degradation** (some models fall off faster) → the interesting
  paper result. Which models degrade first, and by how much? Look at whether
  it correlates with the T3 rule-following results.

- **Cross-task differences** (some tasks degrade more than others) → surface
  vs. tool robustness comparison. Could suggest the surface classifier's
  0.57 baseline accuracy makes it more sensitive to prompt noise.

## Diagnostic questions once results are in

For each model's results, check:

1. **Does correctness rate change from LOW → MED → HIGH?** (main effect)
2. **Do instances within a level agree with each other?** (within-cell variance)
3. **Are wrong answers systematic?** E.g., does gpt-4.1 default to a specific
   label under HIGH-A but a different one under HIGH-C?
4. **Does the tool classifier appear in the trace of surface-12810 HIGH runs?**
   (this would mean the model got distracted by the adjacent-classifier mention)
5. **Do latency and tool-call counts increase with complexity?** (a subtle
   signal: even if correctness holds, does the model work harder?)

## Cost summary

- Sanity check on Haiku: ~$0.15
- Full sweep: ~$10 (Opus dominates at ~$6.50)
- Total: ~$10-11
- Wall clock: 2-3 hours if run sequentially

## After the runs

Send back the 18 summary outputs (one per (model, replicate)). I'll build
the analysis matrix, generate the degradation-curve plot, and interpret.
