# UMW Agent Benchmark (NAMRC 55)

Evaluation harness, task definitions, analysis scripts and anonymized agent trace logs for:

> O. Ajenifujah, Z. Dong, B. Erol, H. Ghassemi-Armaki, A. Ozdemir, J. F. Arinez, J. A. Abell, C. Shao.
> **Orchestration reliability and failure modes of tool-using LLM agents for manufacturing decision support.**
> 55th SME North American Manufacturing Research Conference (NAMRC 55, 2027), Manufacturing Letters (under review).

The benchmark wraps a fixed ultrasonic metal welding (UMW) diagnostic pipeline behind a tool interface. The pipeline consists of tool-condition and surface-condition classifiers plus deterministic sensor-summary routines. The benchmark measures whether LLM agents faithfully retrieve and combine the fixed tool outputs on batch-level decision tasks. Grading is exact match against a reference answer computed by code; no human or model judge is used.

## Repository layout

```
harness/      Evaluation harnesses, from eval_harness_v0.py to eval_harness_v053.py.
              - The paper's runs used harness v0.5.3, and v0.5.5 for the trace audit.
              - eval_harness_v053.py has since grown options added after the paper
                (v0.5.6 stateless tools, v0.5.7 batch-size scaling). They are off by
                default and are not used in the paper.
              - eval_harness_v1.py, v2.py and v3.py are early copies of the v0
                harness, kept for the record.
              Also here:
              - train_models.py: retrains the classifiers given the dataset;
              - the hand-written prompt variants for the Tier-1 and Tier-3
                sensitivity studies (complexity_variants_*.md, COMPLEXITY_STUDY.md);
              - small demos (demo.py, llm_demo.py, test_mcp_client.py).
umw_agentic/  The substrate the harness wraps:
              - agent core;
              - wavelet (DWT) feature extraction;
              - classifier wrappers with leave-one-domain-out calibration metadata;
              - investigation tools;
              - a deterministic orchestrator;
              - an MCP server that exposes the pipeline as standard tools.
analysis/     analyze_tier3.py (Tier-3 prompt-sensitivity study),
              decompose_phi_f.py (trace audit: retrieval versus aggregation errors),
              smoke_test.py.
runs/         Run logs:
              - the six-model base sweep (*_v05_adv_r[1-3]);
              - Tier-1 and Tier-2 baselines (*_full, *_baseline);
              - extended-thinking runs (*_v04_thinking*);
              - the Tier-1 sensitivity sweep (*_complexity_r[1-3]);
              - runs from earlier harness versions, which document the harness
                changes listed in the paper's appendix.
results/      phi_f/  72-attempt trace audit, with per-call tool results (harness v0.5.5).
              tier3/  27-prompt Tier-3 sensitivity sweep.
```

Each run log comes in two forms:
- a machine-readable `.json`. Per task, it records the prompt, final answer, expected answer, correctness, latency, tokens and ordered tool calls. For the v0.5.5 audit runs it also records each call's returned value.
- a human-readable `.md` trace.

## Models evaluated

Six API-hosted models were evaluated in July 2026, using pinned snapshots:
- `claude-haiku-4-5`
- `claude-sonnet-4-6`
- `claude-opus-4-7` (optional extended thinking)
- `o4-mini` (native reasoning)
- `gpt-4.1`
- `gpt-4.1-mini`

Budgets: 40 turns, 60 tool calls and 4,096 output tokens per model call. Sampling parameters are left at each provider's defaults.

## Data availability

The ultrasonic metal welding sensor dataset (per-cycle four-channel signals) was collected at the University of Illinois Urbana-Champaign by Prof. Chenhui Shao's research group. It is **not included** in this repository. It is available from the authors upon reasonable request, with the permission of the research group.

The trained classifier weights are derived from that dataset and are likewise not included; `harness/train_models.py` reproduces them given the dataset.

Absolute local paths in the logs and prompts have been anonymized to `<DATA_ROOT>`. A few tool results were truncated by the harness partway through a path; these appear as `<DATA_ROOT_TRUNCATED>`.

## Running

```
pip install anthropic openai numpy scikit-learn pywavelets
export ANTHROPIC_API_KEY=...   # and/or OPENAI_API_KEY
python harness/eval_harness_v053.py --model <model-id> --task-set advanced
```

API keys are read from the environment and are never stored in this repository.

Replicating the published numbers requires the dataset and trained models. Without them, the harness, task definitions, grading logic and all logged traces can still be inspected, and the analysis scripts run directly on the included logs. For example:

```
python analysis/decompose_phi_f.py --results-dir results/phi_f
python analysis/analyze_tier3.py --results-dir results/tier3
```

## License

MIT (see `LICENSE`).

## Citation

```
@article{ajenifujah2027orchestration,
  title   = {Orchestration reliability and failure modes of tool-using {LLM} agents for manufacturing decision support},
  author  = {Ajenifujah, Olabode and Dong, Zhiqiao and Erol, Baris and Ghassemi-Armaki, Hassan and Ozdemir, Alp and Arinez, Jorge F. and Abell, Jeffrey A. and Shao, Chenhui},
  journal = {Manufacturing Letters},
  note    = {55th SME North American Manufacturing Research Conference (NAMRC 55), under review},
  year    = {2027}
}
```

Volume, pages and DOI will be added once the paper is published.
