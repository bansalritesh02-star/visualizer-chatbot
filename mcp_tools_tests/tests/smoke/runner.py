#!/usr/bin/env python3
"""CLI runner: smoke-test every Visualizer MCP tool against the active design.

Prerequisites
-------------
1. Start Visualizer with a design (and preferably a waveform) loaded.
2. Start the Visualizer MCP SSE server (default http://localhost:8080/sse).
3. From this directory, install deps once, then run the suite:

   uv sync
   uv run mcp-smoke

Examples
--------
  uv run mcp-smoke
  uv run mcp-smoke -v
  uv run mcp-smoke --url http://localhost:8080/sse
  uv run mcp-smoke --no-window-mutations
  uv run mcp-smoke --only _get_top_modules,_get_wave_values
  uv run mcp-smoke --json-out smoke_report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from textwrap import indent

# Allow `python -m tests.smoke.runner` from repo root without install.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tests.smoke.cases import ALL_CASES, run_all_cases  # noqa: E402
from tests.smoke.client import McpSmokeClient  # noqa: E402
from tests.smoke.fixtures import discover_fixtures  # noqa: E402

DEFAULT_URL = "http://localhost:8080/sse"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Smoke-test Visualizer MCP tools against the active design.",
    )
    p.add_argument(
        "--url",
        default=DEFAULT_URL,
        help=f"MCP SSE URL (default: {DEFAULT_URL})",
    )
    p.add_argument(
        "--only",
        default="",
        help="Comma-separated tool names to run (default: all)",
    )
    p.add_argument(
        "--no-window-mutations",
        action="store_true",
        help="Skip minimize/maximize/dock/close/etc. window-changing tests",
    )
    p.add_argument(
        "--json-out",
        default="",
        help="Optional path to write a JSON report (includes full response text)",
    )
    p.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print full tool responses under each result (not just a one-line preview)",
    )
    p.add_argument(
        "--preview-chars",
        type=int,
        default=120,
        help="Max chars of response preview on the status line (default: 120)",
    )
    p.add_argument(
        "--list",
        action="store_true",
        help="List case tool names and exit",
    )
    return p.parse_args(argv)


def _print_fixtures(fx) -> None:
    print("Discovered fixtures")
    print(f"  waveform : {fx.wave_tag or '(none)'}  {fx.wave_filename}")
    print(f"  top      : {fx.top_scope or '(none)'}  module_id={fx.module_id}")
    print(f"  child    : {fx.child_scope or '(none)'}")
    print(f"  signal   : {fx.signal_full or '(none)'}")
    print(f"  signal2  : {fx.signal2_full or '(none)'}")
    print(f"  time     : {fx.from_time} .. {fx.to_time}  ({fx.time_unit})")
    for note in fx.notes:
        print(f"  note     : {note}")
    print()


def _shorten(text: str, limit: int) -> str:
    one = " ".join(text.split())
    if len(one) <= limit:
        return one
    return one[: max(0, limit - 3)] + "..."


def _print_result(r, *, verbose: bool, preview_chars: int, width: int) -> None:
    mark = r.status
    size = ""
    if r.status != "SKIP":
        size = f"{r.response_chars}c/{r.response_lines}L"
    preview = _shorten(r.text_preview or r.detail, preview_chars)
    if r.status == "SKIP":
        line = f"[{mark}] {r.tool:<{width}}  {r.detail}"
    else:
        line = f"[{mark}] {r.tool:<{width}}  {size:<12}  {preview}"
    print(line)

    if verbose and r.response_text:
        print(indent(r.response_text.rstrip(), "       "))
        print()
    elif r.status == "FAIL" and r.text_preview and not verbose:
        print(f"       fail detail: {r.detail}")


async def _async_main(args: argparse.Namespace) -> int:
    if args.list:
        for name, _ in ALL_CASES:
            print(name)
        return 0

    only = {x.strip() for x in args.only.split(",") if x.strip()} or None

    print(f"Connecting to MCP: {args.url}")
    try:
        async with McpSmokeClient.connect(args.url) as client:
            print(f"Server tools advertised: {len(client.tool_names)}")
            covered = {name for name, _ in ALL_CASES}
            missing_cases = sorted(client.tool_names - covered - {"mcp_auth"})
            if missing_cases:
                print(f"WARNING: no smoke case for: {', '.join(missing_cases)}")

            fx = await discover_fixtures(client)
            _print_fixtures(fx)

            if not fx.has_design:
                print("ERROR: no active design discovered. Load a design in Visualizer first.")
                return 2
            if not fx.has_waveform:
                print("WARNING: no waveform loaded — wave-related cases will SKIP.")

            report = await run_all_cases(
                client,
                fx,
                only=only,
                skip_window_mutations=args.no_window_mutations,
            )
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: failed to connect/run against MCP server: {exc}")
        print("Make sure Visualizer MCP SSE is running and reachable.")
        return 2

    width = max((len(r.tool) for r in report.results), default=20)
    print("Results  (size = response chars / lines; preview = tool return snippet)")
    print("-" * (width + 60))
    for r in report.results:
        _print_result(
            r,
            verbose=args.verbose,
            preview_chars=args.preview_chars,
            width=width,
        )

    print("-" * (width + 60))
    print(
        f"Summary: {report.passed} passed, {report.failed} failed, "
        f"{report.warned} warned, {report.skipped} skipped "
        f"(total {len(report.results)})"
    )
    empty_passes = [
        r for r in report.results
        if r.status == "PASS" and r.response_chars == 0
    ]
    if empty_passes:
        print(
            f"NOTE: {len(empty_passes)} PASS result(s) had empty tool text: "
            + ", ".join(r.tool for r in empty_passes)
        )

    if args.json_out:
        payload = {
            "url": args.url,
            "fixtures": {
                "wave_tag": fx.wave_tag,
                "wave_filename": fx.wave_filename,
                "top_scope": fx.top_scope,
                "module_id": fx.module_id,
                "signal_full": fx.signal_full,
                "from_time": fx.from_time,
                "to_time": fx.to_time,
                "time_unit": fx.time_unit,
            },
            "results": [
                {
                    "tool": r.tool,
                    "status": r.status,
                    "detail": r.detail,
                    "preview": r.text_preview,
                    "response_chars": r.response_chars,
                    "response_lines": r.response_lines,
                    "response_text": r.response_text,
                }
                for r in report.results
            ],
            "summary": {
                "passed": report.passed,
                "failed": report.failed,
                "warned": report.warned,
                "skipped": report.skipped,
                "total": len(report.results),
            },
        }
        out = Path(args.json_out)
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote JSON report: {out}")

    return 1 if report.failed else 0


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    raise SystemExit(asyncio.run(_async_main(args)))


if __name__ == "__main__":
    main()
