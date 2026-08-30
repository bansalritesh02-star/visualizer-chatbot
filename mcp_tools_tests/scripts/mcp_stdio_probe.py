#!/usr/bin/env python3
"""Minimal STDIO MCP server for observing VS Code process reuse."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import uuid
from pathlib import Path

from mcp.server.fastmcp import FastMCP


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--log-file",
        default=str(Path(__file__).with_name("mcp_stdio_probe.log")),
        help="File that records each server process startup and tool invocation.",
    )
    return parser.parse_args()


args = _parse_args()
log_file = Path(args.log_file).resolve()
log_file.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=log_file,
    level=logging.INFO,
    format="%(asctime)s %(message)s",
)

PROCESS_ID = os.getpid()
STARTED_AT = time.strftime("%Y-%m-%dT%H:%M:%S%z")
INSTANCE_ID = uuid.uuid4().hex[:12]
CALL_COUNT = 0


def _record(message: str) -> None:
    logging.info("pid=%s instance=%s %s", PROCESS_ID, INSTANCE_ID, message)
    print(f"[mcp-stdio-probe] {message}", file=sys.stderr, flush=True)


_record(f"started at {STARTED_AT}; log={log_file}")

mcp = FastMCP("stdio-process-probe")


@mcp.tool()
def process_info() -> dict[str, str | int]:
    """Return the server process identity used by this MCP connection."""
    global CALL_COUNT
    CALL_COUNT += 1
    _record(f"process_info call={CALL_COUNT}")
    return {
        "pid": PROCESS_ID,
        "instance_id": INSTANCE_ID,
        "started_at": STARTED_AT,
        "call_count": CALL_COUNT,
    }


@mcp.tool()
def echo_probe(message: str) -> dict[str, str | int]:
    """Echo a message and record which STDIO MCP process handled it."""
    global CALL_COUNT
    CALL_COUNT += 1
    _record(f"echo_probe call={CALL_COUNT} message={message!r}")
    return {
        "message": message,
        "pid": PROCESS_ID,
        "instance_id": INSTANCE_ID,
        "call_count": CALL_COUNT,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")