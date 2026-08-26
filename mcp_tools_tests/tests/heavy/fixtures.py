"""Richer fixtures for the heavy suite (more signals, deeper scopes)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from tests.smoke.client import McpSmokeClient
from tests.smoke.fixtures import DesignFixtures, discover_fixtures

_CHILD_LINE = re.compile(r"^(?P<name>\S+)\s+\(module_id=(?P<id>\d+)\)")
_VAR_LINE = re.compile(r"^(?P<name>\S+)\s+type=\S+\s+dir=\S+\s+\((?P<full>[^)]+)\)")
_FIND_LINE = re.compile(r"^(?P<name>\S+)\s+type=\S+\s+dir=\S+\s+\((?P<full>[^)]+)\)")


@dataclass
class HeavyFixtures:
    """Smoke fixtures plus expanded signal/scope lists for heavier loads."""

    base: DesignFixtures
    signals: list[str] = field(default_factory=list)
    deep_scopes: list[str] = field(default_factory=list)
    child_module_ids: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def has_design(self) -> bool:
        return self.base.has_design

    @property
    def has_waveform(self) -> bool:
        return self.base.has_waveform


def _qualify(top: str, name: str, full: str) -> str:
    if "." in full or "/" in full:
        return full
    return f"{top}.{name}" if top else full or name


async def discover_heavy_fixtures(
    client: McpSmokeClient,
    *,
    max_signals: int = 24,
    max_children: int = 40,
    max_depth: int = 2,
) -> HeavyFixtures:
    base = await discover_fixtures(client)
    heavy = HeavyFixtures(base=base, notes=list(base.notes))

    if not base.top_scope:
        return heavy

    # Broad variable pull at top.
    vars_res = await client.call(
        "_get_variables",
        {"scope_path": base.top_scope, "limit": max_signals, "traverse_subblock": False},
    )
    if vars_res.ok and vars_res.text:
        for line in vars_res.text.splitlines():
            m = _VAR_LINE.match(line.strip())
            if not m:
                continue
            path = _qualify(base.top_scope, m.group("name"), m.group("full"))
            if path not in heavy.signals:
                heavy.signals.append(path)
            if len(heavy.signals) >= max_signals:
                break

    # Recursive wildcard find to catch deeper nets if top is sparse.
    if len(heavy.signals) < max(8, max_signals // 3):
        find = await client.call(
            "_find_signal_by_name",
            {
                "signal_name": "*",
                "scope_path": base.top_scope,
                "recursive": True,
                "limit": max_signals,
            },
        )
        if find.ok and find.text:
            for line in find.text.splitlines():
                m = _FIND_LINE.match(line.strip())
                if not m:
                    continue
                path = _qualify(base.top_scope, m.group("name"), m.group("full"))
                if path not in heavy.signals:
                    heavy.signals.append(path)
                if len(heavy.signals) >= max_signals:
                    break

    # Ensure smoke fixtures are present.
    for path in (base.signal_full, base.signal2_full):
        if path and path not in heavy.signals:
            heavy.signals.insert(0, path)

    # Walk hierarchy breadth-first a couple levels.
    frontier: list[tuple[str, int | None]] = [(base.top_scope, base.module_id)]
    seen_scopes = {base.top_scope}
    depth = 0
    while frontier and depth < max_depth:
        next_frontier: list[tuple[str, int | None]] = []
        for scope, mid in frontier:
            args: dict = {"max_cnt": max_children, "start_idx": 0}
            if mid is not None:
                args["module_id"] = mid
            args["scope_name"] = scope
            children = await client.call("_get_child_inst", args)
            if not children.ok or not children.text:
                continue
            for line in children.text.splitlines():
                if "more data available" in line.lower():
                    continue
                m = _CHILD_LINE.match(line.strip())
                if not m:
                    continue
                child_name = m.group("name")
                child_id = int(m.group("id"))
                child_scope = f"{scope}.{child_name}"
                if child_scope in seen_scopes:
                    continue
                seen_scopes.add(child_scope)
                heavy.deep_scopes.append(child_scope)
                heavy.child_module_ids.append(child_id)
                next_frontier.append((child_scope, child_id))
                if len(heavy.deep_scopes) >= max_children:
                    break
            if len(heavy.deep_scopes) >= max_children:
                break
        frontier = next_frontier
        depth += 1

    if not heavy.signals:
        heavy.notes.append("heavy: no signals collected")
    if not heavy.deep_scopes:
        heavy.notes.append("heavy: no deep scopes collected")

    return heavy
