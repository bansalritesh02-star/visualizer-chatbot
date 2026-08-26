#!/usr/bin/env python3
"""CLI runner: heavier Visualizer MCP tool exercise against the active design.

Prerequisites are the same as smoke (Visualizer + design + MCP SSE).

  uv sync
  uv run mcp-heavy
  uv run mcp-heavy -v
  uv run python -m tests.heavy
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from textwrap import indent

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tests.heavy.cases import ALL_CASES, run_all_cases  # noqa: E402
from tests.heavy.fixtures import discover_heavy_fixtures  # noqa: E402
from tests.smoke.client import McpSmokeClient  # noqa: E402

DEFAULT_URL = "http://localhost:8080/sse"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Heavier MCP tool exercise against the active Visualizer design.",
    )
    p.add_argument("--url", default=DEFAULT_URL, help=f"MCP SSE URL (default: {DEFAULT_URL})")
    p.add_argument("--only", default="", help="Comma-separated case names to run")
    p.add_argument(
        "--no-window-mutations",
        action="store_true",
        help="Skip window lifecycle mutation case",
    )
    p.add_argument("--json-out", default="", help="Write JSON report with full responses")
    p.add_argument("-v", "--verbose", action="store_true", help="Print full tool responses")
    p.add_argument("--preview-chars", type=int, default=120, help="Status-line preview length")
    p.add_argument("--max-signals", type=int, default=24, help="Max signals to harvest for batch cases")
    p.add_argument("--max-children", type=int, default=40, help="Max child scopes to harvest")
    p.add_argument("--list", action="store_true", help="List heavy case names and exit")
    return p.parse_args(argv)


def _print_fixtures(fx) -> None:
    b = fx.base
    print("Discovered fixtures (heavy)")
    print(f"  waveform : {b.wave_tag or '(none)'}  {b.wave_filename}")
    print(f"  top      : {b.top_scope or '(none)'}  module_id={b.module_id}")
    print(f"  signals  : {len(fx.signals)} harvested")
    if fx.signals:
        print(f"             e.g. {fx.signals[0]}")
    print(f"  scopes   : {len(fx.deep_scopes)} deep scopes")
    print(f"  time     : {b.from_time} .. {b.to_time}  ({b.time_unit})")
    for note in fx.notes:
        print(f"  note     : {note}")
    print()


def _shorten(text: str, limit: int) -> str:
    one = " ".join(text.split())
    return one if len(one) <= limit else one[: max(0, limit - 3)] + "..."


def _print_result(r, *, verbose: bool, preview_chars: int, width: int) -> None:
    if r.status == "SKIP":
        print(f"[{r.status}] {r.tool:<{width}}  {r.detail}")
        return
    size = f"{r.response_chars}c/{r.response_lines}L"
    preview = _shorten(r.text_preview or r.detail, preview_chars)
    print(f"[{r.status}] {r.tool:<{width}}  {size:<14}  {preview}")
    if verbose and r.response_text:
        print(indent(r.response_text.rstrip(), "       "))
        print()
    elif r.status == "FAIL":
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
            fx = await discover_heavy_fixtures(
                client,
                max_signals=args.max_signals,
                max_children=args.max_children,
            )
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
        return 2

    width = max((len(r.tool) for r in report.results), default=28)
    print("Results  (heavy suite — larger batches / deeper walks)")
    print("-" * (width + 60))
    for r in report.results:
        _print_result(r, verbose=args.verbose, preview_chars=args.preview_chars, width=width)
    print("-" * (width + 60))
    print(
        f"Summary: {report.passed} passed, {report.failed} failed, "
        f"{report.warned} warned, {report.skipped} skipped "
        f"(total {len(report.results)})"
    )

    if args.json_out:
        payload = {
            "suite": "heavy",
            "url": args.url,
            "fixtures": {
                "wave_tag": fx.base.wave_tag,
                "top_scope": fx.base.top_scope,
                "signal_count": len(fx.signals),
                "deep_scope_count": len(fx.deep_scopes),
                "signals": fx.signals,
                "from_time": fx.base.from_time,
                "to_time": fx.base.to_time,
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
