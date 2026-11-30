"""
Interactive demo for the LLM Orchestrator.

Runs a deterministic diagnostic on one cycle, then asks the LLM to synthesize
a calibrated narrative. After the initial report, drops into a REPL where you
can ask follow-up questions about the same cycle.

Requires ANTHROPIC_API_KEY in the environment.

Usage:
    set ANTHROPIC_API_KEY=sk-ant-...
    python scripts/llm_demo.py /path/to/cycle.csv
    python scripts/llm_demo.py /path/to/cycle.csv --question "Why was this flagged?"
    python scripts/llm_demo.py /path/to/cycle.csv --model claude-sonnet-4-6
    python scripts/llm_demo.py /path/to/cycle.csv --once   # no follow-up REPL

The follow-up REPL accepts plain English. Type 'exit' or Ctrl-C to leave.

Example session:
    > python scripts/llm_demo.py Dataset/12900.csv
    [LLM produces an initial diagnostic narrative...]
    > Which sensor drove the tool prediction?
    [LLM calls get_top_features and get_per_sensor_summary, then answers...]
    > How honest is that 100% confidence?
    [LLM calls get_calibration and explains the LODO numbers...]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from umw_agentic import (  # noqa: E402
    AnthropicProvider,
    LLMOrchestrator,
)


WIDTH = 78


def hr(char: str = "─") -> str:
    return char * WIDTH


async def run(cycle_path: str, model: str, initial_question: str | None,
              once: bool, max_tool_calls: int):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY not set in the environment.",
              file=sys.stderr)
        print("Get a key from https://console.anthropic.com/", file=sys.stderr)
        sys.exit(2)

    provider = AnthropicProvider(model=model)
    orch = LLMOrchestrator(provider=provider, max_tool_calls=max_tool_calls)

    print(hr("═"))
    print(f"UMW LLM ORCHESTRATOR DEMO")
    print(f"  Cycle:    {cycle_path}")
    print(f"  Provider: {provider.name}  ·  Model: {provider.model}")
    if initial_question:
        print(f"  Question: {initial_question}")
    print(hr("═"))
    print()

    # Initial diagnostic
    print("Running deterministic engines + LLM synthesis...", file=sys.stderr)
    try:
        report = await orch.diagnose(cycle_path, user_question=initial_question)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    print()
    print(hr())
    print("DIAGNOSTIC NARRATIVE")
    print(hr())
    print(report.narrative)
    print()
    print(hr())
    print(f"Status: {report.conversation.total_tool_calls} investigation tool "
          f"call(s) made by the LLM during this turn.")
    print(hr())

    if once:
        return

    # Follow-up REPL
    print()
    print("Follow-up questions (type 'exit' or Ctrl-C to leave):")
    print()

    while True:
        try:
            question = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not question:
            continue
        if question.lower() in {"exit", "quit", "q"}:
            return

        tools_before = report.conversation.total_tool_calls
        try:
            report = await orch.ask(report.conversation, question)
        except Exception as e:
            print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        tools_used_this_turn = report.conversation.total_tool_calls - tools_before

        print()
        print(report.narrative)
        print()
        print(f"  ({tools_used_this_turn} tool call(s) this turn, "
              f"{report.conversation.total_tool_calls} total)")
        print()


def main():
    parser = argparse.ArgumentParser(
        description="Interactive demo for the LLM Orchestrator."
    )
    parser.add_argument("cycle_path",
                        help="Path to a cycle CSV (e.g. Dataset/12798.csv)")
    parser.add_argument("--question", "-q", default=None,
                        help="Optional initial question. Without this, the LLM "
                             "produces a general diagnostic summary.")
    parser.add_argument("--model", default="claude-haiku-4-5",
                        help="Anthropic model (default: claude-haiku-4-5). "
                             "Use claude-sonnet-4-6 for stronger reasoning.")
    parser.add_argument("--once", action="store_true",
                        help="Skip the follow-up REPL; print one report and exit.")
    parser.add_argument("--max-tool-calls", type=int, default=10,
                        help="Max investigation-tool calls per turn (default 10).")
    args = parser.parse_args()

    asyncio.run(run(
        cycle_path=args.cycle_path,
        model=args.model,
        initial_question=args.question,
        once=args.once,
        max_tool_calls=args.max_tool_calls,
    ))


if __name__ == "__main__":
    main()
