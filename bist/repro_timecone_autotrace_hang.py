#!/usr/bin/env python3
"""Reproduce the `<timecone_win> autotrace on` hang through the Visualizer MCP server.

This is the path the bug was originally hit on: every command goes through the
MCP server's `_execute_tcl` tool. Each call is given its own timeout, so instead
of hanging forever the script reports which command stopped responding and
whether the server was still usable afterwards.

The companion `repro_timecone_autotrace_hang.do` runs the same sequence directly
inside Visualizer. Run both to tell the two layers apart:

    .do hangs too      -> the hang is in Visualizer, MCP is just the messenger
    .do fine, .py hangs -> the hang is in the MCP server / gRPC transport

Usage:
    uv run --with mcp tests/repro_timecone_autotrace_hang.py
    uv run --with mcp tests/repro_timecone_autotrace_hang.py --url http://localhost:8080/sse
    uv run --with mcp tests/repro_timecone_autotrace_hang.py --timeout 60

Exit codes:
    0  autotrace returned, bug did not reproduce
    1  autotrace hung, bug reproduced
    2  setup failed before the interesting command
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from mcp import ClientSession
from mcp.client.sse import sse_client

DEFAULT_URL = "http://localhost:8080/sse"

TOP = "Specification_Architecture_Structure"
X_SIGNAL = f"{TOP}/dp_Switch1Resp_to_initiatorSocket0_I_Head"
X_BUS = f"{TOP}/dp_Switch1Resp_to_initiatorSocket0_I_Data"
X_SOURCE = f"{TOP}/Switch1Resp_main/uDtpTxNoPipe_initiatorSocket0_I/Tx1_Head"

# Simulation time units are ps for this design; the X only exists in the first
# 2 ps, so the cursor has to sit inside that window for the cone to have an X
# to trace.
CURSOR_TIME = 1
ZOOM_END = 10
CONE_DEPTH = 5

# Commands that set the scene. All of these are expected to return promptly.
SETUP: list[tuple[str, str]] = [
    ("open wave window", "view wave"),
    (
        "add signals",
        f"wave clear; wave add {TOP}/Clk {TOP}/RstN {X_SIGNAL}",
    ),
    (
        "add bus + traced source",
        f"wave add -radix Hexadecimal {X_BUS} {X_SOURCE}",
    ),
    ("zoom to the X region", f"wave zoomrange 0 {ZOOM_END}"),
    ("cursor onto the X", f"wave positioncursor primary {CURSOR_TIME}"),
    ("confirm value is X", f"wave get [wave find {X_SIGNAL.split('/')[-1]}] both"),
    (
        "select the X row",
        f"wave clearselection; set i [wave find {X_SIGNAL.split('/')[-1]}];"
        " wave selection set $i $i; return $i",
    ),
    ("open time cone", "view timecone"),
]

# Time cone sub-commands that return normally, run one per call so a hang can be
# attributed to a single command rather than a chained script.
CONE_OK: list[tuple[str, str]] = [
    ("cone: showvalues", "::basicWindow::timecone0 showvalues on"),
    ("cone: extendlogiclevel", f"::basicWindow::timecone0 extendlogiclevel {CONE_DEPTH}"),
    ("cone: zoomfull", "::basicWindow::timecone0 zoomfull"),
]

# The command under investigation.
HANG_LABEL = "cone: autotrace on"
HANG_CMD = "::basicWindow::timecone0 autotrace on"


class Timeout(Exception):
    """A single Tcl command did not come back in time."""


async def tcl(session: ClientSession, command: str, timeout: float) -> str:
    """Run one Tcl command, raising Timeout instead of blocking forever."""
    try:
        result = await asyncio.wait_for(
            session.call_tool("_execute_tcl", {"command": command}),
            timeout=timeout,
        )
    except asyncio.TimeoutError as exc:
        raise Timeout(command) from exc
    return "".join(
        block.text for block in result.content if getattr(block, "type", "") == "text"
    ).strip()


async def run(url: str, timeout: float) -> int:
    async with sse_client(url) as (read, write):
        async with ClientSession(read, write) as session:
            await asyncio.wait_for(session.initialize(), timeout=timeout)

            for label, command in SETUP + CONE_OK:
                try:
                    output = await tcl(session, command, timeout)
                except Timeout:
                    print(f"FAIL  {label}: timed out after {timeout}s")
                    print("      This is setup, not the command under test.")
                    return 2
                print(f"ok    {label}: {output}")

            print(f"\n--- now calling: {HANG_CMD}\n")
            try:
                output = await tcl(session, HANG_CMD, timeout)
            except Timeout:
                print(f"HANG  {HANG_LABEL}: no response after {timeout}s")
                print("      Reproduced.")
                await report_wedged(session, timeout)
                return 1

            print(f"ok    {HANG_LABEL}: {output}")
            print("\nautotrace returned - the bug did NOT reproduce this run.")
            return 0


async def report_wedged(session: ClientSession, timeout: float) -> None:
    """After the hang, check whether the whole interpreter is stuck or just that call."""
    probe_timeout = min(timeout, 15.0)
    print(f"\n--- probing with 'echo alive' ({probe_timeout}s) to see if the "
          "interpreter is wedged\n")
    try:
        await tcl(session, "echo alive", probe_timeout)
    except Timeout:
        print("      'echo alive' also hung: the Tcl interpreter is wedged and "
              "Visualizer must be restarted.")
    except Exception as exc:  # transport already torn down
        print(f"      probe failed to send: {exc!r}")
    else:
        print("      'echo alive' answered: only autotrace was stuck, the "
              "interpreter recovered.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL, help="MCP SSE endpoint")
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="seconds to wait for a single Tcl command before calling it hung",
    )
    args = parser.parse_args()

    try:
        return asyncio.run(run(args.url, args.timeout))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"could not talk to the MCP server at {args.url}: {exc!r}")
        print("Is Visualizer up, and is the MCP server running?")
        return 2


if __name__ == "__main__":
    sys.exit(main())
