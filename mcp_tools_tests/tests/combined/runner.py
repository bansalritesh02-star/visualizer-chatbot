#!/usr/bin/env python3
"""CLI runner: run the smoke suite and then the heavy suite in a single command.

Each suite is executed by its own runner, so the per-suite output, JSON reports
and exit codes are identical to invoking `mcp-smoke` / `mcp-heavy` separately.

Prerequisites are the same as the individual suites (Visualizer + design + MCP SSE).

  uv sync
  uv run mcp-all
  uv run mcp-all -v
  uv run mcp-all --json-out report.json
  uv run python -m tests.combined
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from argparse import Namespace
from pathlib import Path

# Allow `python -m tests.combined.runner` from repo root without install.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from tests.heavy import runner as heavy_runner  # noqa: E402
from tests.smoke import runner as smoke_runner  # noqa: E402

DEFAULT_URL = smoke_runner.DEFAULT_URL

# Exit codes are ordered by severity, so the worst suite result wins overall.
EXIT_OK = 0
EXIT_FAILED_CASES = 1
EXIT_UNUSABLE = 2


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Run the Visualizer MCP smoke suite and heavy suite back to back.",
        epilog=(
            "Case filtering (--only) is intentionally not offered here; "
            "use mcp-smoke / mcp-heavy for that."
        ),
    )
    p.add_argument("--url", default=DEFAULT_URL, help=f"MCP SSE URL (default: {DEFAULT_URL})")
    p.add_argument(
        "--no-window-mutations",
        action="store_true",
        help="Skip window-changing cases in both suites",
    )
    p.add_argument(
        "--json-out",
        default="",
        help="Write per-suite JSON reports, suffixed '.smoke.json' / '.heavy.json'",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="Print full tool responses")
    p.add_argument("--preview-chars", type=int, default=120, help="Status-line preview length")
    p.add_argument(
        "--max-signals",
        type=int,
        default=24,
        help="Heavy only: max signals to harvest for batch cases",
    )
    p.add_argument(
        "--max-children",
        type=int,
        default=40,
        help="Heavy only: max child scopes to harvest",
    )
    p.add_argument(
        "--stop-on-fail",
        action="store_true",
        help="Do not run the heavy suite if the smoke suite reported failures",
    )
    p.add_argument(
        "--heavy-first",
        action="store_true",
        help="Run the heavy suite before the smoke suite",
    )
    p.add_argument("--list", action="store_true", help="List case names for both suites and exit")
    return p.parse_args(argv)


def _suite_json_path(base: str, suite: str) -> str:
    """Turn `report.json` into `report.smoke.json` so suites never overwrite each other."""
    if not base:
        return ""
    p = Path(base)
    return str(p.with_name(f"{p.stem}.{suite}{p.suffix or '.json'}"))


def _smoke_namespace(args: argparse.Namespace) -> Namespace:
    return Namespace(
        url=args.url,
        only="",
        no_window_mutations=args.no_window_mutations,
        json_out=_suite_json_path(args.json_out, "smoke"),
        verbose=args.verbose,
        preview_chars=args.preview_chars,
        list=False,
    )


def _heavy_namespace(args: argparse.Namespace) -> Namespace:
    return Namespace(
        url=args.url,
        only="",
        no_window_mutations=args.no_window_mutations,
        json_out=_suite_json_path(args.json_out, "heavy"),
        verbose=args.verbose,
        preview_chars=args.preview_chars,
        max_signals=args.max_signals,
        max_children=args.max_children,
        list=False,
    )


def _print_banner(title: str) -> None:
    print()
    print("=" * 95)
    print(f"== {title}")
    print("=" * 95)


def _verdict(code: int) -> str:
    if code == EXIT_OK:
        return "OK"
    if code == EXIT_FAILED_CASES:
        return "FAILED CASES"
    return "UNUSABLE (no connection / no design)"


def _list_cases() -> int:
    print("smoke cases:")
    for name, _ in smoke_runner.ALL_CASES:
        print(f"  {name}")
    print("heavy cases:")
    for name, _ in heavy_runner.ALL_CASES:
        print(f"  {name}")
    return EXIT_OK


async def _async_main(args: argparse.Namespace) -> int:
    if args.list:
        return _list_cases()

    order = ["heavy", "smoke"] if args.heavy_first else ["smoke", "heavy"]
    suites = {
        "smoke": (smoke_runner._async_main, _smoke_namespace(args), "SMOKE SUITE"),
        "heavy": (heavy_runner._async_main, _heavy_namespace(args), "HEAVY SUITE"),
    }

    codes: dict[str, int] = {}
    elapsed: dict[str, float] = {}
    skipped: list[str] = []

    for idx, suite in enumerate(order):
        run, namespace, title = suites[suite]

        previous = order[idx - 1] if idx else ""
        if previous:
            # A code of 2 means the server/design was unusable, so the next
            # suite would only repeat the same error.
            if codes.get(previous) == EXIT_UNUSABLE:
                skipped.append(suite)
                print(f"\nSkipping {suite} suite: {previous} suite could not run.")
                continue
            if args.stop_on_fail and codes.get(previous) == EXIT_FAILED_CASES:
                skipped.append(suite)
                print(f"\nSkipping {suite} suite: {previous} suite failed (--stop-on-fail).")
                continue

        _print_banner(title)
        started = time.perf_counter()
        codes[suite] = await run(namespace)
        elapsed[suite] = time.perf_counter() - started

    _print_banner("COMBINED SUMMARY")
    for suite in order:
        if suite in skipped:
            print(f"  {suite:<6} : SKIPPED")
        else:
            code = codes[suite]
            print(f"  {suite:<6} : exit {code} ({_verdict(code)})  in {elapsed[suite]:.1f}s")

    overall = max(codes.values(), default=EXIT_UNUSABLE)
    print(f"  overall: exit {overall} ({_verdict(overall)})")
    return overall


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    raise SystemExit(asyncio.run(_async_main(args)))


if __name__ == "__main__":
    main()
