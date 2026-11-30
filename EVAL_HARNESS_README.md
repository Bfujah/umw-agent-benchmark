# UMW Eval Harness v0 — Quick Reference

A runnable demonstration of the parallel-codebase direction proposed in the collaborator discussion. **Single file, ~850 lines, works against the existing `umw_agentic` substrate today.**

## What this demonstrates

The collaborator's comment proposed a bare-bones single-agent harness with parameterized tools, file-system access, minimal scaffolding, and measurement of latency, tokens, accuracy, and tool-use behavior. This script does exactly that:

- **Single agent in a loop** — Anthropic-backed agent runs until it emits `ANSWER:` or hits a budget cap. No DAG, no if/else scaffolding.
- **Minimal system prompt** — agent is told it has tools and an objective. Nothing else. No domain anchoring, no calibration guidance, no operational discipline.
- **Parameterized tools wrapping the substrate** — 10 tools exposed: `list_dataset_files`, `read_file_head`, `grep_text` for file exploration; `load_cycle`, `classify`, `top_features`, `per_class_probabilities`, `per_sensor_summary`, `calibration`, `signal_slice` for analysis. All wrap existing `umw_agentic` functions; no reimplementation.
- **File-system access** — the agent can list the dataset, peek at files, grep for patterns. The dataset is exposed by path.
- **Tier 1 and Tier 2 task evaluation** — classification tasks with ground truth from `Parameter.xlsx`, plus calibration-grounded tasks with ground truth derived from the framework itself.
- **Real measurements** — per-task latency, input/output tokens, tool-call count and distribution, accuracy against ground truth, total cost estimate.

## What this is NOT

- Not a replacement for `umw_agentic` — the operational framework stays as-is. This is the parallel direction.
- Not a published benchmark — task set is small (6 tasks default), single model, no statistical rigor on the results. Treat it as a v0 demo, not a result.
- Not safe for arbitrary code execution — the Python sandbox proposed in the collaborator's comment is deferred. The agent can grep and read files but cannot execute code.

## Prerequisites

- The `umw_agentic` package installed in the current Python environment (`pip install -e ".[dev]"` in that project's directory).
- Trained models (`python scripts/train_models.py /path/to/Dataset` in the `umw_agentic` project).
- `ANTHROPIC_API_KEY` set in your environment.
- The UMW Dataset directory accessible.

## Run

```bash
# Smallest demo (default: 6 tasks on claude-haiku-4-5)
python eval_harness_v0.py --dataset "/path/to/UMW/Dataset"

# Larger sweep
python eval_harness_v0.py --dataset "/path/to/UMW/Dataset" --n-tasks 12

# Different model
python eval_harness_v0.py --dataset "/path/to/UMW/Dataset" --model claude-sonnet-4-6

# Save raw results for later analysis
python eval_harness_v0.py --dataset "/path/to/UMW/Dataset" --save-json results.json
```

Approximate cost on Haiku 4.5: ~$0.01–0.05 for 6 tasks. Sonnet is roughly 4× more expensive.

## What you'll see

The script prints per-task progress with answer, ground truth, correctness marker, latency, token usage, and tool-call count. At the end it prints a summary showing total accuracy, per-tier accuracy, cost estimate, and the tool-call distribution.

Example summary block:

```
========================================================================
SUMMARY
========================================================================

  Tasks:            6
  Correct:          5/6 = 83%
  Total latency:    47.2s  (avg 7.9s)
  Total tokens:     input=14,238  output=1,562
  Approx cost:      $0.022  (Haiku pricing)
  Total tool calls: 23
  Avg tool calls/task: 3.8

  Per tier:
    Tier 1: 3/3 correct
    Tier 2: 2/3 correct

  Tool-call distribution:
    load_cycle                     6
    classify                       4
    calibration                    3
    per_sensor_summary             3
    list_dataset_files             3
    read_file_head                 2
    top_features                   2
```

## What this enables in the discussion

When you walk into the meeting with this, the conversation shifts from "should we do this?" to "here's what 850 lines of harness gets us — let's discuss what to add next." Concrete starting points for that discussion:

- **Multi-model sweep** — add OpenAI and a local open-source model. Re-run on the same task set. Compare.
- **Task set expansion** — add more Tier 1 tasks for statistical power; add Tier 2 tasks beyond the current two patterns; design Tier 3 tasks if/when destructive-test ground truth is available.
- **Python sandbox** — let the agent execute analysis code. Risky but powerful; needs proper isolation.
- **Tool versatility** — currently `top_features` returns top-k by within-cycle z-score, fixed. Expose the wavelet level, the statistic choice. Let the agent explore.
- **Substrate refactor** — pull the parameterized tools out of `eval_harness_v0.py` into a proper `umw_substrate/` package, with one file per tool, that both this harness and `umw_agentic` import from.

The v0 script is intentionally a single file so it's easy to read, easy to run, easy to modify. The substrate refactor is what makes this sustainable as the harness grows.

## Demo flow for the collaborator meeting

1. Open the script alongside the slide deck — show that the parallel direction is real code, not aspiration.
2. Run it live (with the dataset on the screen-shared machine, API key set).
3. Walk through the summary output — accuracy, cost, tool distribution.
4. Open the `tool_calls` list for one task — show what the agent actually did. This reveals whether the agent's strategy is sensible or weird.
5. Open the file in an editor — show the tool registry. Point out that adding a new tool is ~30 lines.

If the collaborator pushes for changes during the meeting (different tool signatures, different tasks, additional measurements), edit live. The single-file structure makes that easy.

## Known limitations of v0

- **One-shot accuracy**, no statistical bounds. With 6 tasks, the difference between 5/6 and 4/6 is one task; that's noise. Larger task sets give meaningful percentages.
- **Anthropic-only**. The next step is provider abstraction. The slide deck flags this as a multi-week eval-harness build; v0 doesn't get there.
- **Limited file-system surface**. `grep_text` and `read_file_head` work for text files. There's no native PDF reading, no image handling, no `find`. Add as needed.
- **No retry on transient API errors**. If Anthropic's API hiccups mid-task, the task fails. A v1 would retry with exponential backoff.
- **The agent occasionally produces structurally weird answers** ("ANSWER: New (95% confidence)" when asked for a single word). The substring check accepts this, but stricter parsing would catch it.

None of these block the demo. They are the natural shape of the v1 backlog.
