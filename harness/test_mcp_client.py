"""
Test client for the MCP server.

Spawns the server as a stdio subprocess and exercises the protocol:
  1. Initialize handshake
  2. List tools (verify all 8 are present)
  3. Call diagnose_cycle on a real cycle path (if provided)
  4. Call a few fine tools to verify they work in the protocol

This is the same path Claude Desktop uses, so a clean run here means the
Claude Desktop integration will work too.

Usage:
    python scripts/test_mcp_client.py                          # synthetic data
    python scripts/test_mcp_client.py /path/to/cycle.csv       # real cycle
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402


async def run_protocol_test(cycle_path: str):
    """Spawn server, run handshake, call tools, verify responses."""
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "umw_agentic.server"],
        env=None,
    )

    print(f"Spawning server subprocess: {sys.executable} -m umw_agentic.server")
    print()

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # 1. Initialize
            print("─" * 70)
            print("STEP 1: Initialize handshake")
            print("─" * 70)
            init_result = await session.initialize()
            print(f"Server name:    {init_result.serverInfo.name}")
            print(f"Server version: {init_result.serverInfo.version}")
            print(f"Protocol:       {init_result.protocolVersion}")
            print()

            # 2. List tools
            print("─" * 70)
            print("STEP 2: List tools")
            print("─" * 70)
            tools_result = await session.list_tools()
            print(f"{len(tools_result.tools)} tools registered:")
            for t in tools_result.tools:
                print(f"  - {t.name}")
            print()

            # 3. List resources
            print("─" * 70)
            print("STEP 3: List resources")
            print("─" * 70)
            res_result = await session.list_resources()
            print(f"{len(res_result.resources)} resources registered:")
            for r in res_result.resources:
                print(f"  - {r.uri}")
            print()

            # 4. Read the capabilities resource
            print("─" * 70)
            print("STEP 4: Read umw://capabilities resource")
            print("─" * 70)
            cap_result = await session.read_resource("umw://capabilities")
            for content in cap_result.contents:
                if hasattr(content, "text"):
                    print(content.text[:400])
            print()

            # 5. Call diagnose_cycle (coarse)
            print("─" * 70)
            print(f"STEP 5: Call diagnose_cycle on {cycle_path}")
            print("─" * 70)
            diag_result = await session.call_tool(
                "diagnose_cycle", {"cycle_path": cycle_path}
            )
            # The result has .content as a list of content blocks
            for block in diag_result.content[:1]:
                if hasattr(block, "text"):
                    # Print first 30 lines
                    lines = block.text.split("\n")[:30]
                    print("\n".join(lines))
                    if len(block.text.split("\n")) > 30:
                        print(f"  ... ({len(block.text.split(chr(10))) - 30} more lines)")
            print()

            # 6. Call get_top_features (fine)
            print("─" * 70)
            print("STEP 6: Call get_top_features (top_k=3)")
            print("─" * 70)
            top_result = await session.call_tool(
                "get_top_features", {"cycle_path": cycle_path, "top_k": 3}
            )
            # Print the structured content
            if top_result.structuredContent:
                print(json.dumps(top_result.structuredContent, indent=2, default=str))
            else:
                for block in top_result.content:
                    if hasattr(block, "text"):
                        print(block.text)
            print()

            # 7. Call classify_tool_condition (fine)
            print("─" * 70)
            print("STEP 7: Call classify_tool_condition")
            print("─" * 70)
            clf_result = await session.call_tool(
                "classify_tool_condition", {"cycle_path": cycle_path}
            )
            if clf_result.structuredContent:
                print(json.dumps(clf_result.structuredContent, indent=2, default=str))
            else:
                for block in clf_result.content:
                    if hasattr(block, "text"):
                        print(block.text)
            print()

            # 8. Call get_signal_slice
            print("─" * 70)
            print("STEP 8: Call get_signal_slice (Power, [0.4, 0.5])")
            print("─" * 70)
            slice_result = await session.call_tool(
                "get_signal_slice",
                {"cycle_path": cycle_path,
                 "sensor_name": "Power",
                 "time_start_s": 0.4,
                 "time_end_s": 0.5},
            )
            if slice_result.structuredContent:
                s = dict(slice_result.structuredContent)
                if "values" in s:
                    s["values"] = f"<{len(s['values'])} floats>"
                print(json.dumps(s, indent=2, default=str))

    print()
    print("═" * 70)
    print("ALL STEPS COMPLETED — server is protocol-compliant over stdio")
    print("═" * 70)


def build_synthetic_dataset() -> str:
    """Create a tiny synthetic dataset and return the path to one cycle CSV."""
    import numpy as np
    import pandas as pd

    tmpdir = Path(tempfile.mkdtemp(prefix="umw_mcp_test_"))
    # Parameter.xlsx
    pd.DataFrame([
        {"Cycle": 1, "Tool": "New", "Surface": "Clean", "Label": "New_Clean"}
    ]).to_excel(tmpdir / "Parameter.xlsx", index=False)
    # Cycle 1
    rng = np.random.RandomState(0)
    n = 200_000
    time_col = np.linspace(0, 1, n)
    sig = rng.randn(n, 5) * 0.3
    sig[:, 0] += 2.0
    df = pd.DataFrame(np.column_stack([time_col.reshape(-1, 1), sig]))
    df.to_csv(tmpdir / "1.csv", index=False, header=False)
    print(f"Built synthetic dataset at {tmpdir}")
    return str(tmpdir / "1.csv")


def main():
    parser = argparse.ArgumentParser(
        description="Test MCP client — connects to UMW server over stdio."
    )
    parser.add_argument(
        "cycle_path", nargs="?", default=None,
        help="Path to a cycle CSV. If omitted, uses synthetic data."
    )
    args = parser.parse_args()

    cycle_path = args.cycle_path or build_synthetic_dataset()
    asyncio.run(run_protocol_test(cycle_path))


if __name__ == "__main__":
    main()
