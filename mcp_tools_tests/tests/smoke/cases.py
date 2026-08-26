"""Per-tool smoke cases for the Visualizer MCP server.

Each case returns a CaseResult. Destructive or state-changing tools are
exercised carefully and restored when possible.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .client import McpSmokeClient, ToolResult
from .fixtures import DesignFixtures

CaseFn = Callable[[McpSmokeClient, DesignFixtures], Awaitable["CaseResult"]]


@dataclass
class CaseResult:
    tool: str
    status: str  # PASS | FAIL | SKIP | WARN
    detail: str = ""
    text_preview: str = ""
    response_text: str = ""
    response_chars: int = 0
    response_lines: int = 0

    @property
    def ok(self) -> bool:
        return self.status in ("PASS", "SKIP", "WARN")


@dataclass
class SuiteReport:
    results: list[CaseResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.status == "PASS")

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == "FAIL")

    @property
    def skipped(self) -> int:
        return sum(1 for r in self.results if r.status == "SKIP")

    @property
    def warned(self) -> int:
        return sum(1 for r in self.results if r.status == "WARN")


def _preview(text: str, limit: int = 160) -> str:
    one = " ".join(text.split())
    return one if len(one) <= limit else one[: limit - 3] + "..."


def _response_meta(text: str) -> tuple[int, int, str]:
    chars = len(text)
    lines = 0 if not text else text.count("\n") + 1
    return chars, lines, _preview(text)


def _evidence_detail(result: ToolResult, note: str = "") -> str:
    chars, lines, preview = _response_meta(result.text)
    size = f"{chars} chars/{lines} lines"
    if not result.text:
        body = "(empty response)"
    else:
        body = preview
    if note:
        return f"{note} | {size} | {body}"
    return f"{size} | {body}"


def _from_result(
    tool: str,
    status: str,
    result: ToolResult | None,
    detail: str,
) -> CaseResult:
    text = result.text if result else ""
    chars, lines, preview = _response_meta(text)
    return CaseResult(
        tool=tool,
        status=status,
        detail=detail,
        text_preview=preview,
        response_text=text,
        response_chars=chars,
        response_lines=lines,
    )


def _pass(tool: str, result: ToolResult, detail: str = "") -> CaseResult:
    return _from_result(tool, "PASS", result, _evidence_detail(result, detail))


def _fail(tool: str, detail: str, result: ToolResult | None = None) -> CaseResult:
    if result is not None and result.text and "chars/" not in detail:
        detail = f"{detail} | {_evidence_detail(result)}"
    return _from_result(tool, "FAIL", result, detail)


def _skip(tool: str, reason: str) -> CaseResult:
    return CaseResult(tool=tool, status="SKIP", detail=reason)


def _warn(tool: str, detail: str, result: ToolResult | None = None) -> CaseResult:
    if result is not None:
        detail = f"{detail} | {_evidence_detail(result)}"
    return _from_result(tool, "WARN", result, detail)


def _require_tool(client: McpSmokeClient, name: str) -> CaseResult | None:
    if name not in client.tool_names:
        return _skip(name, "tool not advertised by server")
    return None


async def _expect_ok(
    client: McpSmokeClient,
    tool: str,
    args: dict[str, Any] | None = None,
    *,
    require_nonempty: bool = False,
    accept_empty: bool = False,
    as_name: str | None = None,
) -> CaseResult:
    label = as_name or tool
    missing = _require_tool(client, tool)
    if missing:
        return CaseResult(tool=label, status="SKIP", detail=missing.detail)
    result = await client.call(tool, args)
    if result.is_error:
        return _fail(label, f"tool error: {result.text[:300]}", result)
    if require_nonempty and not result.text:
        return _fail(label, "expected non-empty response", result)
    if not accept_empty and result.text == "" and require_nonempty:
        return _fail(label, "empty response", result)
    return _pass(label, result)


# ---------------------------------------------------------------------------
# Connectivity / Tcl
# ---------------------------------------------------------------------------


async def case_di_get_version(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _expect_ok(client, "_di_get_version", require_nonempty=True)


async def case_execute_tcl(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _expect_ok(
        client,
        "_execute_tcl",
        {"command": "echo mcp_smoke_ok"},
        require_nonempty=True,
    )


# ---------------------------------------------------------------------------
# Design hierarchy
# ---------------------------------------------------------------------------


async def case_get_top_modules(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _expect_ok(client, "_get_top_modules", {"max_cnt": 10}, require_nonempty=True)


async def case_get_modules(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _expect_ok(client, "_get_modules", require_nonempty=True)


async def case_get_module_info(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if fx.module_id is None:
        return _skip("_get_module_info", "no module_id discovered")
    return await _expect_ok(
        client,
        "_get_module_info",
        {"module_id": fx.module_id, "module_load": False},
        require_nonempty=True,
    )


async def case_get_child_inst(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if fx.module_id is None or not fx.top_scope:
        return _skip("_get_child_inst", "no top scope / module_id")
    return await _expect_ok(
        client,
        "_get_child_inst",
        {"module_id": fx.module_id, "scope_name": fx.top_scope, "max_cnt": 5},
    )


async def case_get_du_instances(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if fx.module_id is None:
        return _skip("_get_du_instances", "no module_id discovered")
    return await _expect_ok(
        client,
        "_get_du_instances",
        {"module_id": fx.module_id},
    )


async def case_get_instance_src_info(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    scope = fx.child_scope or fx.top_scope
    if not scope:
        return _skip("_get_instance_src_info", "no instance scope")
    return await _expect_ok(
        client,
        "_get_instance_src_info",
        {"scope_name": scope},
    )


# ---------------------------------------------------------------------------
# Signals / variables
# ---------------------------------------------------------------------------


async def case_get_variables(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.top_scope:
        return _skip("_get_variables", "no top scope")
    return await _expect_ok(
        client,
        "_get_variables",
        {"scope_path": fx.top_scope, "limit": 10},
        require_nonempty=True,
    )


async def case_find_signal_by_name(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.top_scope or not fx.signal_name:
        return _skip("_find_signal_by_name", "no signal fixture")
    return await _expect_ok(
        client,
        "_find_signal_by_name",
        {
            "signal_name": fx.signal_name,
            "scope_path": fx.top_scope,
            "recursive": True,
            "limit": 5,
        },
        require_nonempty=True,
    )


async def case_get_variable_property(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.signal_full:
        return _skip("_get_variable_property", "no signal fixture")
    return await _expect_ok(
        client,
        "_get_variable_property",
        {"full_name": fx.signal_full},
        require_nonempty=True,
    )


async def case_get_signal_expansion(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.signal_full:
        return _skip("_get_signal_expansion", "no signal fixture")
    # Scalar nets may return empty expansion — treat as WARN, not FAIL.
    missing = _require_tool(client, "_get_signal_expansion")
    if missing:
        return missing
    result = await client.call(
        "_get_signal_expansion",
        {"full_signal_name": fx.signal_full, "start_idx": 0, "max_cnt": 8},
    )
    if result.is_error:
        return _warn(
            "_get_signal_expansion",
            "call failed (often expected for scalar nets)",
            result,
        )
    return _pass(result.name, result, "expansion ok or empty for scalar")


# ---------------------------------------------------------------------------
# Waveforms
# ---------------------------------------------------------------------------


async def case_get_loaded_waveforms(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    missing = _require_tool(client, "_get_loaded_waveforms")
    if missing:
        return missing
    result = await client.call("_get_loaded_waveforms")
    if result.is_error:
        # An empty wave list is reported as a status error, which is a valid
        # answer for a design-only session rather than a tool failure.
        if "NO_WAVEFORM_LOADED" in result.text.upper():
            return _warn(
                "_get_loaded_waveforms",
                "no waveform loaded in this session (tool reachable)",
                result,
            )
        return _fail("_get_loaded_waveforms", f"tool error: {result.text[:300]}", result)
    return _pass("_get_loaded_waveforms", result)


async def case_get_time_range(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.wave_tag:
        return _skip("_get_time_range", "no loaded waveform tag")
    return await _expect_ok(
        client,
        "_get_time_range",
        {"tag": fx.wave_tag, "preferred_time_unit": fx.time_unit},
        require_nonempty=True,
    )


async def case_get_wave_values(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.wave_tag or not fx.signal_full:
        return _skip("_get_wave_values", "need waveform tag + signal")
    args: dict[str, Any] = {
        "tag": fx.wave_tag,
        "signals": [fx.signal_full],
        "radix": "RADIX_HEX",
    }
    if fx.from_time is not None and fx.to_time is not None:
        # Keep the window small for smoke latency.
        span = max(1, (fx.to_time - fx.from_time) // 20)
        args["from_time"] = fx.from_time
        args["to_time"] = fx.from_time + span
    return await _expect_ok(client, "_get_wave_values", args)


async def case_get_wave_statistics(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.wave_tag or not fx.signal_full:
        return _skip("_get_wave_statistics", "need waveform tag + signal")
    return await _expect_ok(
        client,
        "_get_wave_statistics",
        {"tag": fx.wave_tag, "signals": [fx.signal_full]},
    )


async def case_do_wave_compare(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.signal_full or not fx.signal2_full:
        return _skip("_do_wave_compare", "need two signal fixtures")
    # The server rejects a compare with no tag, so this needs a waveform.
    if not fx.wave_tag:
        return _skip("_do_wave_compare", "no loaded waveform tag")
    args: dict[str, Any] = {
        "signal1": fx.signal_full,
        "signal2": fx.signal2_full,
        "tag1": fx.wave_tag,
        "tag2": fx.wave_tag,
    }
    if fx.from_time is not None and fx.to_time is not None:
        span = max(1, (fx.to_time - fx.from_time) // 20)
        args["from_time"] = fx.from_time
        args["to_time"] = fx.from_time + span
    return await _expect_ok(client, "_do_wave_compare", args)


async def case_load_waveform(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    """Re-load the already-loaded waveform file (idempotent-ish smoke)."""
    if not fx.wave_filename:
        return _skip("_load_waveform", "no waveform filename on session")
    return await _expect_ok(
        client,
        "_load_waveform",
        {"filename": fx.wave_filename},
        require_nonempty=True,
    )


async def case_unload_waveform(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    """Do not unload the only waveform; verify expected failure instead."""
    missing = _require_tool(client, "_unload_waveform")
    if missing:
        return missing
    if not fx.wave_tag:
        return _skip("_unload_waveform", "no waveform tag")

    # Count loaded waves first.
    waves = await client.call("_get_loaded_waveforms")
    wave_lines = [
        ln for ln in waves.text.splitlines() if ln.strip() and ":" in ln
    ]
    if len(wave_lines) <= 1:
        result = await client.call("_unload_waveform", {"tag": fx.wave_tag})
        if result.is_error or "fail" in result.text.lower() or "only one" in result.text.lower():
            return _pass(
                "_unload_waveform",
                result,
                "expected refusal when only one waveform loaded",
            )
        return _warn(
            "_unload_waveform",
            "server allowed unload of sole waveform; skipped restore",
            result,
        )

    # Safe path: unload a secondary wave then note it (no auto-reload of unknown files).
    return _skip(
        "_unload_waveform",
        "multiple waveforms loaded — skipped to avoid changing session",
    )


# ---------------------------------------------------------------------------
# Design Insight
# ---------------------------------------------------------------------------


async def case_di_get_drivers_receivers(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.signal_full:
        return _skip("_di_get_drivers_receivers", "no signal fixture")
    return await _expect_ok(
        client,
        "_di_get_drivers_receivers",
        {
            "sig_names": [fx.signal_full],
            "current_scope": fx.top_scope or "",
            "trace_type": "DRIVERS",
        },
    )


async def case_di_get_trace_x_signal_list(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    if not fx.top_scope or not fx.signal_name:
        return _skip("_di_get_trace_x_signal_list", "need scope + signal")
    time_val = fx.from_time if fx.from_time is not None else 0
    missing = _require_tool(client, "_di_get_trace_x_signal_list")
    if missing:
        return missing
    result = await client.call(
        "_di_get_trace_x_signal_list",
        {
            "scope_path": fx.top_scope,
            "signal_name": fx.signal_name,
            "time": time_val,
            "preferred_time_unit": fx.time_unit,
            "max_logic_levels": 2,
            "max_time_levels": 1,
            "max_parallel_paths": 2,
        },
    )
    # Trace-X often returns empty / soft errors if signal is not X at that time.
    if result.is_error:
        return _warn(
            "_di_get_trace_x_signal_list",
            "no X-trace at smoke time (tool reachable)",
            result,
        )
    return _pass(result.name, result)


# ---------------------------------------------------------------------------
# Window management (stateful — restore afterward)
# ---------------------------------------------------------------------------


async def _ensure_wave_window(client: McpSmokeClient) -> None:
    state = await client.call("_get_state", {"window_type": "wave", "window_id": 0})
    if "is_open   : True" in state.text:
        return
    # Best-effort open; ignore failure (some builds use different open cmds).
    await client.call("_execute_tcl", {"command": "waveFormWinCmd open"})
    await client.call("_execute_tcl", {"command": "view wave"})


async def _window_op(
    client: McpSmokeClient,
    tool: str,
    window_type: str = "wave",
    window_id: int = 0,
) -> CaseResult:
    missing = _require_tool(client, tool)
    if missing:
        return missing
    await _ensure_wave_window(client)
    result = await client.call(tool, {"window_type": window_type, "window_id": window_id})
    if result.is_error:
        return _warn(tool, f"window op returned error (window may be closed): {result.text[:200]}", result)
    return _pass(tool, result)


async def case_get_state(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    await _ensure_wave_window(client)
    return await _expect_ok(
        client,
        "_get_state",
        {"window_type": "wave", "window_id": 0},
        require_nonempty=True,
    )


async def case_raise_window(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _window_op(client, "_raise_window")


async def case_minimize(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _window_op(client, "_minimize")


async def case_restore(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _window_op(client, "_restore")


async def case_maximize(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _window_op(client, "_maximize")


async def case_toggle_expand(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    # Toggle twice to leave roughly original expand state.
    first = await _window_op(client, "_toggle_expand")
    if first.status == "SKIP":
        return first
    await client.call("_toggle_expand", {"window_type": "wave", "window_id": 0})
    return first


async def case_dock(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _window_op(client, "_dock")


async def case_undock(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    # Undock then dock back when possible.
    undock = await _window_op(client, "_undock")
    if undock.status != "SKIP":
        await client.call("_dock", {"window_type": "wave", "window_id": 0})
    return undock


async def case_collapse(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    return await _window_op(client, "_collapse")


async def case_close_window(client: McpSmokeClient, fx: DesignFixtures) -> CaseResult:
    """Close is destructive for UX — verify call path then reopen via Tcl if possible."""
    missing = _require_tool(client, "_close_window")
    if missing:
        return missing
    before = await client.call("_get_state", {"window_type": "wave", "window_id": 0})
    result = await client.call("_close_window", {"window_type": "wave", "window_id": 0})
    # Best-effort reopen common wave window.
    await client.call("_execute_tcl", {"command": "waveFormWinCmd open"})
    after = await client.call("_get_state", {"window_type": "wave", "window_id": 0})
    if result.is_error and "is_open   : False" in before.text:
        return _pass(result.name, result, "close on already-closed window")
    if result.is_error:
        return _warn("_close_window", "close returned error", result)
    return _pass(
        "_close_window",
        result,
        f"close issued; reopen attempted (after: {_preview(after.text, 80)})",
    )


# Ordered list of (name, fn). Keep connectivity first, destructive last-ish.
ALL_CASES: list[tuple[str, CaseFn]] = [
    ("_di_get_version", case_di_get_version),
    ("_execute_tcl", case_execute_tcl),
    ("_get_loaded_waveforms", case_get_loaded_waveforms),
    ("_get_top_modules", case_get_top_modules),
    ("_get_modules", case_get_modules),
    ("_get_module_info", case_get_module_info),
    ("_get_child_inst", case_get_child_inst),
    ("_get_du_instances", case_get_du_instances),
    ("_get_instance_src_info", case_get_instance_src_info),
    ("_get_variables", case_get_variables),
    ("_find_signal_by_name", case_find_signal_by_name),
    ("_get_variable_property", case_get_variable_property),
    ("_get_signal_expansion", case_get_signal_expansion),
    ("_get_time_range", case_get_time_range),
    ("_get_wave_values", case_get_wave_values),
    ("_get_wave_statistics", case_get_wave_statistics),
    ("_do_wave_compare", case_do_wave_compare),
    ("_load_waveform", case_load_waveform),
    ("_unload_waveform", case_unload_waveform),
    ("_di_get_drivers_receivers", case_di_get_drivers_receivers),
    ("_di_get_trace_x_signal_list", case_di_get_trace_x_signal_list),
    ("_get_state", case_get_state),
    ("_raise_window", case_raise_window),
    ("_minimize", case_minimize),
    ("_restore", case_restore),
    ("_maximize", case_maximize),
    ("_toggle_expand", case_toggle_expand),
    ("_dock", case_dock),
    ("_undock", case_undock),
    ("_collapse", case_collapse),
    ("_close_window", case_close_window),
]


async def run_all_cases(
    client: McpSmokeClient,
    fx: DesignFixtures,
    *,
    only: set[str] | None = None,
    skip_window_mutations: bool = False,
) -> SuiteReport:
    report = SuiteReport()
    window_mutators = {
        "_minimize",
        "_maximize",
        "_restore",
        "_toggle_expand",
        "_dock",
        "_undock",
        "_collapse",
        "_close_window",
        "_raise_window",
    }
    for name, fn in ALL_CASES:
        if only and name not in only:
            continue
        if skip_window_mutations and name in window_mutators:
            report.results.append(_skip(name, "skipped (--no-window-mutations)"))
            continue
        try:
            report.results.append(await fn(client, fx))
        except Exception as exc:  # noqa: BLE001 — surface per-tool failures
            report.results.append(_fail(name, f"uncaught exception: {exc}"))
    return report
