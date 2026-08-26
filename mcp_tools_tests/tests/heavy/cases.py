"""Heavier per-tool / multi-call workloads for Visualizer MCP.

Compared to smoke, these cases:
- pull larger pages / recurse deeper
- batch many signals into wave / DI calls
- walk multiple hierarchy levels
- hit several radices / window types
- force module_load and multi-page pagination
"""

from __future__ import annotations

from typing import Any

from tests.smoke.cases import (
    CaseResult,
    SuiteReport,
    _expect_ok,
    _fail,
    _pass,
    _require_tool,
    _skip,
    _warn,
)
from tests.smoke.client import McpSmokeClient

from .fixtures import HeavyFixtures

WINDOW_TYPES = (
    "wave",
    "source",
    "structure",
    "transcript",
    "variables",
    "schematic",
)


async def heavy_tcl_batch(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    missing = _require_tool(client, "_execute_tcl")
    if missing:
        return missing
    from tests.smoke.client import ToolResult

    cmds = [
        "echo mcp_heavy_1",
        "echo mcp_heavy_2",
        "set _mcp_heavy_ts [clock seconds]",
        "echo $_mcp_heavy_ts",
    ]
    chunks: list[str] = []
    for cmd in cmds:
        res = await client.call("_execute_tcl", {"command": cmd})
        if res.is_error:
            return _fail("_execute_tcl[batch]", f"failed on: {cmd}", res)
        chunks.append(res.text)
    text = "\n---\n".join(chunks)
    return _pass("_execute_tcl[batch]", ToolResult("_execute_tcl[batch]", text, False), f"{len(cmds)} cmds")


async def heavy_top_modules_paginated(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    missing = _require_tool(client, "_get_top_modules")
    if missing:
        return missing
    pages = []
    for start in (0, 5, 10):
        res = await client.call("_get_top_modules", {"start_idx": start, "max_cnt": 5})
        if res.is_error:
            return _fail("_get_top_modules[paged]", f"start_idx={start}", res)
        pages.append(res.text)
    from tests.smoke.client import ToolResult

    text = "\n---\n".join(pages)
    return _pass("_get_top_modules[paged]", ToolResult("_get_top_modules[paged]", text, False), "3 pages")


async def heavy_modules_full(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    return await _expect_ok(client, "_get_modules", require_nonempty=True)


async def heavy_module_info_loaded(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if fx.base.module_id is None:
        return _skip("_get_module_info[load]", "no module_id")
    return await _expect_ok(
        client,
        "_get_module_info",
        {"module_id": fx.base.module_id, "module_load": True},
        require_nonempty=True,
        as_name="_get_module_info[load]",
    )


async def heavy_child_inst_paginated(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if fx.base.module_id is None or not fx.base.top_scope:
        return _skip("_get_child_inst[paged]", "no top scope")
    missing = _require_tool(client, "_get_child_inst")
    if missing:
        return missing
    pages = []
    for start, cnt in ((0, 10), (10, 10), (20, 10)):
        res = await client.call(
            "_get_child_inst",
            {
                "module_id": fx.base.module_id,
                "scope_name": fx.base.top_scope,
                "start_idx": start,
                "max_cnt": cnt,
            },
        )
        if res.is_error:
            return _fail("_get_child_inst[paged]", f"start={start}", res)
        pages.append(res.text)
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_child_inst[paged]",
        ToolResult("_get_child_inst[paged]", "\n---\n".join(pages), False),
        "3 pages x10",
    )


async def heavy_deep_hierarchy_walk(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.deep_scopes:
        return _skip("_get_child_inst[deep]", "no deep scopes discovered")
    missing = _require_tool(client, "_get_child_inst")
    if missing:
        return missing
    # Probe up to 8 deep scopes for children + src info.
    chunks: list[str] = []
    probe = list(zip(fx.deep_scopes[:8], fx.child_module_ids[:8]))
    for scope, mid in probe:
        kids = await client.call(
            "_get_child_inst",
            {"module_id": mid, "scope_name": scope, "max_cnt": 8},
        )
        if kids.is_error:
            return _fail("_get_child_inst[deep]", f"scope={scope}", kids)
        src = await client.call("_get_instance_src_info", {"scope_name": scope})
        chunks.append(f"SCOPE {scope}\n{kids.text}\nSRC {src.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_child_inst[deep]",
        ToolResult("_get_child_inst[deep]", "\n====\n".join(chunks), False),
        f"{len(probe)} scopes",
    )


async def heavy_du_instances_batch(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    ids = []
    if fx.base.module_id is not None:
        ids.append(fx.base.module_id)
    ids.extend(fx.child_module_ids[:6])
    ids = list(dict.fromkeys(ids))
    if not ids:
        return _skip("_get_du_instances[batch]", "no module ids")
    missing = _require_tool(client, "_get_du_instances")
    if missing:
        return missing
    parts = []
    for mid in ids:
        res = await client.call("_get_du_instances", {"module_id": mid, "max_cnt": 50})
        if res.is_error:
            return _fail("_get_du_instances[batch]", f"module_id={mid}", res)
        parts.append(f"module_id={mid}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_du_instances[batch]",
        ToolResult("_get_du_instances[batch]", "\n====\n".join(parts), False),
        f"{len(ids)} modules",
    )


async def heavy_variables_multi_scope(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    scopes = [fx.base.top_scope] + fx.deep_scopes[:6]
    scopes = [s for s in scopes if s]
    if not scopes:
        return _skip("_get_variables[multi]", "no scopes")
    missing = _require_tool(client, "_get_variables")
    if missing:
        return missing
    parts = []
    for scope in scopes:
        res = await client.call(
            "_get_variables",
            {"scope_path": scope, "limit": 40, "traverse_subblock": True},
        )
        if res.is_error:
            return _fail("_get_variables[multi]", f"scope={scope}", res)
        parts.append(f"SCOPE {scope}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_variables[multi]",
        ToolResult("_get_variables[multi]", "\n====\n".join(parts), False),
        f"{len(scopes)} scopes",
    )


async def heavy_find_signal_recursive(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.base.top_scope:
        return _skip("_find_signal_by_name[recursive]", "no top scope")
    patterns = ["Clk*", "Rst*", "*Data*", "*Vld*", "*"]
    missing = _require_tool(client, "_find_signal_by_name")
    if missing:
        return missing
    parts = []
    for pat in patterns:
        res = await client.call(
            "_find_signal_by_name",
            {
                "signal_name": pat,
                "scope_path": fx.base.top_scope,
                "recursive": True,
                "limit": 30,
            },
        )
        if res.is_error:
            return _fail("_find_signal_by_name[recursive]", f"pattern={pat}", res)
        parts.append(f"PATTERN {pat}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_find_signal_by_name[recursive]",
        ToolResult("_find_signal_by_name[recursive]", "\n====\n".join(parts), False),
        f"{len(patterns)} patterns",
    )


async def heavy_variable_property_batch(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    signals = fx.signals[:12]
    if not signals:
        return _skip("_get_variable_property[batch]", "no signals")
    missing = _require_tool(client, "_get_variable_property")
    if missing:
        return missing
    parts = []
    for sig in signals:
        res = await client.call("_get_variable_property", {"full_name": sig})
        if res.is_error:
            return _fail("_get_variable_property[batch]", f"sig={sig}", res)
        parts.append(f"SIGNAL {sig}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_variable_property[batch]",
        ToolResult("_get_variable_property[batch]", "\n====\n".join(parts), False),
        f"{len(signals)} signals",
    )


async def heavy_signal_expansion_batch(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    signals = fx.signals[:10]
    if not signals:
        return _skip("_get_signal_expansion[batch]", "no signals")
    missing = _require_tool(client, "_get_signal_expansion")
    if missing:
        return missing
    parts = []
    soft_fail = 0
    for sig in signals:
        res = await client.call(
            "_get_signal_expansion",
            {"full_signal_name": sig, "start_idx": 0, "max_cnt": 32},
        )
        if res.is_error:
            soft_fail += 1
            parts.append(f"SIGNAL {sig}\n(error/empty expansion) {res.text}")
        else:
            parts.append(f"SIGNAL {sig}\n{res.text}")
    from tests.smoke.client import ToolResult

    text = "\n====\n".join(parts)
    note = f"{len(signals)} signals, {soft_fail} soft-empty"
    if soft_fail == len(signals):
        return _warn(
            "_get_signal_expansion[batch]",
            note,
            ToolResult("_get_signal_expansion[batch]", text, False),
        )
    return _pass(
        "_get_signal_expansion[batch]",
        ToolResult("_get_signal_expansion[batch]", text, False),
        note,
    )


async def heavy_wave_values_full_range(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.base.wave_tag or not fx.signals:
        return _skip("_get_wave_values[full]", "need waveform + signals")
    signals = fx.signals[:8]
    return await _expect_ok(
        client,
        "_get_wave_values",
        {
            "tag": fx.base.wave_tag,
            "signals": signals,
            "radix": "RADIX_HEX",
            "from_time": fx.base.from_time,
            "to_time": fx.base.to_time,
            "preferred_time_unit": fx.base.time_unit,
        },
        as_name="_get_wave_values[full]",
    )


async def heavy_wave_values_multi_radix(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.base.wave_tag or not fx.signals:
        return _skip("_get_wave_values[radix]", "need waveform + signals")
    missing = _require_tool(client, "_get_wave_values")
    if missing:
        return missing
    sig = fx.signals[0]
    # Use a mid window to keep payload bounded but still heavier than smoke.
    fr = fx.base.from_time
    to = fx.base.to_time
    if fr is not None and to is not None:
        mid_from = fr
        mid_to = fr + max(1, (to - fr) // 2)
    else:
        mid_from = mid_to = None
    radices = ("RADIX_BIN", "RADIX_HEX", "RADIX_DEC", "RADIX_OCT")
    parts = []
    for radix in radices:
        args: dict[str, Any] = {
            "tag": fx.base.wave_tag,
            "signals": [sig],
            "radix": radix,
            "preferred_time_unit": fx.base.time_unit,
        }
        if mid_from is not None and mid_to is not None:
            args["from_time"] = mid_from
            args["to_time"] = mid_to
        res = await client.call("_get_wave_values", args)
        if res.is_error:
            return _fail("_get_wave_values[radix]", f"radix={radix}", res)
        parts.append(f"RADIX {radix}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_wave_values[radix]",
        ToolResult("_get_wave_values[radix]", "\n====\n".join(parts), False),
        f"{len(radices)} radices",
    )


async def heavy_wave_statistics_batch(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.base.wave_tag or not fx.signals:
        return _skip("_get_wave_statistics[batch]", "need waveform + signals")
    return await _expect_ok(
        client,
        "_get_wave_statistics",
        {
            "tag": fx.base.wave_tag,
            "signals": fx.signals[:16],
            "preferred_time_unit": fx.base.time_unit,
        },
        as_name="_get_wave_statistics[batch]",
    )


async def heavy_wave_compare_matrix(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if len(fx.signals) < 1 or not fx.base.wave_tag:
        return _skip("_do_wave_compare[matrix]", "need signals + waveform")
    missing = _require_tool(client, "_do_wave_compare")
    if missing:
        return missing

    # Self-compare + same-index neighbors; size mismatches are soft (different net widths).
    pairs: list[tuple[str, str]] = []
    sigs = fx.signals[:8]
    pairs.append((sigs[0], sigs[0]))
    for i in range(len(sigs) - 1):
        pairs.append((sigs[i], sigs[i + 1]))
        if len(pairs) >= 7:
            break

    parts = []
    ok_count = 0
    soft_mismatch = 0
    fr, to = fx.base.from_time, fx.base.to_time
    for a, b in pairs:
        args: dict[str, Any] = {
            "signal1": a,
            "signal2": b,
            "tag1": fx.base.wave_tag,
            "tag2": fx.base.wave_tag,
            "preferred_time_unit": fx.base.time_unit,
        }
        if fr is not None and to is not None:
            args["from_time"] = fr
            args["to_time"] = fr + max(1, (to - fr) // 4)
        res = await client.call("_do_wave_compare", args)
        if res.is_error or "STATUS_ERROR" in res.text:
            if "SIZE_MISMATCH" in res.text:
                soft_mismatch += 1
                parts.append(f"COMPARE {a} vs {b}\n(soft) {res.text}")
                continue
            return _fail("_do_wave_compare[matrix]", f"{a} vs {b}", res)
        ok_count += 1
        parts.append(f"COMPARE {a} vs {b}\n{res.text}")

    from tests.smoke.client import ToolResult

    text = "\n====\n".join(parts)
    note = f"{ok_count} ok, {soft_mismatch} size-mismatch"
    if ok_count == 0:
        return _warn(
            "_do_wave_compare[matrix]",
            note,
            ToolResult("_do_wave_compare[matrix]", text, False),
        )
    return _pass(
        "_do_wave_compare[matrix]",
        ToolResult("_do_wave_compare[matrix]", text, False),
        note,
    )


async def heavy_load_waveform_twice(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.base.wave_filename:
        return _skip("_load_waveform[twice]", "no waveform filename")
    missing = _require_tool(client, "_load_waveform")
    if missing:
        return missing
    r1 = await client.call("_load_waveform", {"filename": fx.base.wave_filename})
    if r1.is_error:
        return _fail("_load_waveform[twice]", "first load failed", r1)
    r2 = await client.call("_load_waveform", {"filename": fx.base.wave_filename})
    if r2.is_error:
        return _fail("_load_waveform[twice]", "second load failed", r2)
    listed = await client.call("_get_loaded_waveforms")
    from tests.smoke.client import ToolResult

    text = f"load1:\n{r1.text}\nload2:\n{r2.text}\nlisted:\n{listed.text}"
    return _pass("_load_waveform[twice]", ToolResult("_load_waveform[twice]", text, False), "2 loads")


async def heavy_di_drivers_receivers(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.signals:
        return _skip("_di_get_drivers_receivers[batch]", "no signals")
    missing = _require_tool(client, "_di_get_drivers_receivers")
    if missing:
        return missing
    batch = fx.signals[:10]
    parts = []
    for trace_type in ("DRIVERS", "RECEIVERS", "DRIVERS_ACTIVE", "RECEIVERS_ACTIVE"):
        res = await client.call(
            "_di_get_drivers_receivers",
            {
                "sig_names": batch,
                "current_scope": fx.base.top_scope or "",
                "trace_type": trace_type,
            },
        )
        if res.is_error:
            return _fail("_di_get_drivers_receivers[batch]", f"type={trace_type}", res)
        parts.append(f"TYPE {trace_type}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_di_get_drivers_receivers[batch]",
        ToolResult("_di_get_drivers_receivers[batch]", "\n====\n".join(parts), False),
        f"{len(batch)} sigs x4 modes",
    )


async def heavy_di_trace_x_grid(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    if not fx.base.top_scope or not fx.signals:
        return _skip("_di_get_trace_x_signal_list[grid]", "need scope + signals")
    missing = _require_tool(client, "_di_get_trace_x_signal_list")
    if missing:
        return missing
    # Sample several times across the waveform.
    times: list[int] = []
    fr, to = fx.base.from_time, fx.base.to_time
    if fr is not None and to is not None and to > fr:
        for k in range(5):
            times.append(fr + (k * (to - fr)) // 4)
    else:
        times = [0, 100, 500]
    names = []
    for path in fx.signals[:4]:
        names.append(path.rsplit(".", 1)[-1])
    parts = []
    soft = 0
    for name in names:
        for t in times:
            res = await client.call(
                "_di_get_trace_x_signal_list",
                {
                    "scope_path": fx.base.top_scope,
                    "signal_name": name,
                    "time": t,
                    "preferred_time_unit": fx.base.time_unit,
                    "max_logic_levels": 4,
                    "max_time_levels": 2,
                    "max_parallel_paths": 4,
                },
            )
            if res.is_error:
                soft += 1
                parts.append(f"{name}@{t}: ERROR {res.text}")
            else:
                parts.append(f"{name}@{t}:\n{res.text}")
    from tests.smoke.client import ToolResult

    text = "\n====\n".join(parts)
    note = f"{len(names)} signals x {len(times)} times, soft_errors={soft}"
    if soft == len(names) * len(times):
        return _warn(
            "_di_get_trace_x_signal_list[grid]",
            note,
            ToolResult("_di_get_trace_x_signal_list[grid]", text, False),
        )
    return _pass(
        "_di_get_trace_x_signal_list[grid]",
        ToolResult("_di_get_trace_x_signal_list[grid]", text, False),
        note,
    )


async def heavy_window_state_matrix(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    missing = _require_tool(client, "_get_state")
    if missing:
        return missing
    parts = []
    for wtype in WINDOW_TYPES:
        res = await client.call("_get_state", {"window_type": wtype, "window_id": 0})
        if res.is_error:
            return _fail("_get_state[matrix]", f"type={wtype}", res)
        parts.append(f"WINDOW {wtype}\n{res.text}")
    from tests.smoke.client import ToolResult

    return _pass(
        "_get_state[matrix]",
        ToolResult("_get_state[matrix]", "\n====\n".join(parts), False),
        f"{len(WINDOW_TYPES)} window types",
    )


async def heavy_window_lifecycle(client: McpSmokeClient, fx: HeavyFixtures) -> CaseResult:
    """Open wave, cycle raise/min/max/restore/expand/dock, leave restored."""
    for tool in ("_raise_window", "_minimize", "_restore", "_maximize", "_toggle_expand", "_dock"):
        missing = _require_tool(client, tool)
        if missing:
            return missing

    await client.call("_execute_tcl", {"command": "waveFormWinCmd open"})
    await client.call("_execute_tcl", {"command": "view wave"})

    steps = [
        ("_raise_window", {}),
        ("_minimize", {}),
        ("_restore", {}),
        ("_maximize", {}),
        ("_restore", {}),
        ("_toggle_expand", {}),
        ("_toggle_expand", {}),
        ("_undock", {}),
        ("_dock", {}),
        ("_collapse", {}),
        ("_restore", {}),
    ]
    parts = []
    for tool, extra in steps:
        args = {"window_type": "wave", "window_id": 0, **extra}
        res = await client.call(tool, args)
        # Soft-warn individual step failures but keep going.
        parts.append(f"{tool}: {'ERR ' if res.is_error else ''}{res.text}")
    state = await client.call("_get_state", {"window_type": "wave", "window_id": 0})
    parts.append(f"final_state:\n{state.text}")
    from tests.smoke.client import ToolResult

    text = "\n".join(parts)
    err_count = sum(1 for line in parts if line.split(":", 1)[-1].lstrip().startswith("ERR"))
    if err_count == len(steps):
        return _warn(
            "_window_lifecycle",
            f"all {err_count} steps errored",
            ToolResult("_window_lifecycle", text, False),
        )
    return _pass(
        "_window_lifecycle",
        ToolResult("_window_lifecycle", text, False),
        f"{len(steps)} steps, {err_count} soft-errors",
    )


ALL_CASES = [
    ("_execute_tcl[batch]", heavy_tcl_batch),
    ("_get_top_modules[paged]", heavy_top_modules_paginated),
    ("_get_modules", heavy_modules_full),
    ("_get_module_info[load]", heavy_module_info_loaded),
    ("_get_child_inst[paged]", heavy_child_inst_paginated),
    ("_get_child_inst[deep]", heavy_deep_hierarchy_walk),
    ("_get_du_instances[batch]", heavy_du_instances_batch),
    ("_get_variables[multi]", heavy_variables_multi_scope),
    ("_find_signal_by_name[recursive]", heavy_find_signal_recursive),
    ("_get_variable_property[batch]", heavy_variable_property_batch),
    ("_get_signal_expansion[batch]", heavy_signal_expansion_batch),
    ("_get_wave_values[full]", heavy_wave_values_full_range),
    ("_get_wave_values[radix]", heavy_wave_values_multi_radix),
    ("_get_wave_statistics[batch]", heavy_wave_statistics_batch),
    ("_do_wave_compare[matrix]", heavy_wave_compare_matrix),
    ("_load_waveform[twice]", heavy_load_waveform_twice),
    ("_di_get_drivers_receivers[batch]", heavy_di_drivers_receivers),
    ("_di_get_trace_x_signal_list[grid]", heavy_di_trace_x_grid),
    ("_get_state[matrix]", heavy_window_state_matrix),
    ("_window_lifecycle", heavy_window_lifecycle),
]


async def run_all_cases(
    client: McpSmokeClient,
    fx: HeavyFixtures,
    *,
    only: set[str] | None = None,
    skip_window_mutations: bool = False,
) -> SuiteReport:
    report = SuiteReport()
    windowish = {"_window_lifecycle"}
    for name, fn in ALL_CASES:
        if only and name not in only:
            continue
        if skip_window_mutations and name in windowish:
            report.results.append(_skip(name, "skipped (--no-window-mutations)"))
            continue
        try:
            report.results.append(await fn(client, fx))
        except Exception as exc:  # noqa: BLE001
            report.results.append(_fail(name, f"uncaught exception: {exc}"))
    return report
