"""Discover live design / waveform fixtures for the smoke suite."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .client import McpSmokeClient


@dataclass
class DesignFixtures:
    """Values harvested from the active Visualizer session."""

    wave_tag: str = ""
    wave_filename: str = ""
    top_scope: str = ""
    module_id: int | None = None
    child_scope: str = ""
    signal_name: str = ""
    signal_full: str = ""
    signal2_full: str = ""
    from_time: int | None = None
    to_time: int | None = None
    time_unit: str = "TIME_UNIT_NS"
    notes: list[str] = field(default_factory=list)

    @property
    def has_waveform(self) -> bool:
        return bool(self.wave_tag)

    @property
    def has_design(self) -> bool:
        return bool(self.top_scope)


_WAVE_LINE = re.compile(r"^(?P<tag>\S+):\s+(?P<path>.+)$")
_TOP_LINE = re.compile(
    r"name='(?P<name>[^']+)'\s+id=(?P<id>\d+)\s+kind=(?P<kind>\S+)"
)
_CHILD_LINE = re.compile(r"^(?P<name>\S+)\s+\(module_id=(?P<id>\d+)\)")
_VAR_LINE = re.compile(r"^(?P<name>\S+)\s+type=\S+\s+dir=\S+\s+\((?P<full>[^)]+)\)")
_FIND_LINE = re.compile(r"^(?P<name>\S+)\s+type=\S+\s+dir=\S+\s+\((?P<full>[^)]+)\)")
_TIME_FROM = re.compile(r"from\s*:\s*(?P<v>[-+]?\d+(?:\.\d+)?)")
_TIME_TO = re.compile(r"to\s*:\s*(?P<v>[-+]?\d+(?:\.\d+)?)")
_TIME_UNIT = re.compile(r"unit\s*:\s*(?P<v>\S+)")


async def discover_fixtures(client: McpSmokeClient) -> DesignFixtures:
    fx = DesignFixtures()

    waves = await client.call("_get_loaded_waveforms")
    if waves.ok and waves.text:
        for line in waves.text.splitlines():
            m = _WAVE_LINE.match(line.strip())
            if m:
                fx.wave_tag = m.group("tag")
                fx.wave_filename = m.group("path").strip()
                break
        if not fx.wave_tag:
            fx.notes.append(f"Could not parse waveforms: {waves.text[:200]}")
    else:
        fx.notes.append("No loaded waveforms (or _get_loaded_waveforms failed)")

    tops = await client.call("_get_top_modules", {"max_cnt": 20})
    if tops.ok and tops.text:
        # Prefer a real design module over packages/cells when possible.
        preferred = None
        fallback = None
        for line in tops.text.splitlines():
            m = _TOP_LINE.search(line)
            if not m:
                continue
            kind = m.group("kind")
            entry = (m.group("name"), int(m.group("id")), kind)
            if kind == "MOD_MODULE" and preferred is None:
                preferred = entry
            if fallback is None and kind not in ("MOD_PACKAGE",):
                fallback = entry
            if preferred is None and fallback is None:
                fallback = entry
        chosen = preferred or fallback
        if chosen:
            fx.top_scope, fx.module_id, _ = chosen
    else:
        fx.notes.append("No top modules discovered")

    if fx.top_scope and fx.module_id is not None:
        children = await client.call(
            "_get_child_inst",
            {"module_id": fx.module_id, "scope_name": fx.top_scope, "max_cnt": 5},
        )
        if children.ok and children.text:
            for line in children.text.splitlines():
                m = _CHILD_LINE.match(line.strip())
                if m:
                    fx.child_scope = f"{fx.top_scope}.{m.group('name')}"
                    break

        def _qualify(name: str, full: str) -> str:
            # get_variables often returns a bare leaf in parentheses; qualify it.
            if "." in full or "/" in full:
                return full
            return f"{fx.top_scope}.{name}"

        vars_res = await client.call(
            "_get_variables",
            {"scope_path": fx.top_scope, "limit": 20},
        )
        if vars_res.ok and vars_res.text:
            names: list[tuple[str, str]] = []
            for line in vars_res.text.splitlines():
                m = _VAR_LINE.match(line.strip())
                if m:
                    names.append((m.group("name"), _qualify(m.group("name"), m.group("full"))))
            if names:
                fx.signal_name, fx.signal_full = names[0]
                if len(names) > 1:
                    fx.signal2_full = names[1][1]
                else:
                    fx.signal2_full = fx.signal_full

        if not fx.signal_full:
            find = await client.call(
                "_find_signal_by_name",
                {
                    "signal_name": "*",
                    "scope_path": fx.top_scope,
                    "recursive": False,
                    "limit": 5,
                },
            )
            if find.ok and find.text:
                for line in find.text.splitlines():
                    m = _FIND_LINE.match(line.strip())
                    if m:
                        fx.signal_name = m.group("name")
                        fx.signal_full = _qualify(m.group("name"), m.group("full"))
                        fx.signal2_full = fx.signal_full
                        break

    if fx.wave_tag:
        tr = await client.call(
            "_get_time_range",
            {"tag": fx.wave_tag, "preferred_time_unit": fx.time_unit},
        )
        if tr.ok and tr.text:
            mf = _TIME_FROM.search(tr.text)
            mt = _TIME_TO.search(tr.text)
            mu = _TIME_UNIT.search(tr.text)
            if mf:
                fx.from_time = int(float(mf.group("v")))
            if mt:
                fx.to_time = int(float(mt.group("v")))
            if mu:
                fx.time_unit = mu.group("v")

    return fx
