---
name: q1-visualizer-gui-skills
description: >-
  Questa/Siemens Visualizer GUI automation via project2-sse MCP and Tcl. Use when
  the user wants to drive the live Visualizer UI: open or dock windows (wave,
  schematic, source, variables, cones, assertions, messages, search), add signals
  to the wave window, zoom or cursor-navigate waveforms, highlight nets in
  schematic, change design scope, filter messages, or run any Visualizer Tcl
  command. Read this skill first to pick the correct subskill; each subskill
  folder documents window-specific Tcl and MCP patterns. Triggers: visualizer GUI,
  wave window, add signal to wave, open schematic, dock window, zoom waveform,
  wave add, view schematic, view wave, highlight net, logic cone, time cone, env
  scope, visualizer tcl, _execute_tcl.
copyright: Unpublished work. Copyright 2026 Siemens
license: Subject to the terms of the Siemens Universal Customer Agreement (www.sw.siemens.com/en-US/sw-terms/base/uca/) and applicable product-specific terms (www.sw.siemens.com/en-US/sw-terms/supplements/).
---

# Questa Visualizer — GUI operations (subskill router)

Automate the **live Visualizer GUI** through the **project2-sse** MCP server. Most actions are Tcl strings sent with **`_execute_tcl`**. Window chrome (dock, undock, raise, minimize, close, layout state) uses dedicated MCP tools with a **`window_type`** argument instead of Tcl.

**GENERAL RULES**

1. **Read the matching subskill** under `subskills/<name>/SKILL.md` before running Tcl. Do not guess command syntax.
2. **Wave-specific intents:** read **`wave-operation-guide`** first — it maps user goals to MCP vs `wave …` Tcl.
3. **Cross-cutting Tcl** (`view`, `env`, `vwm::`, `vcm::`, layouts, themes): use **`visualizer-tcl-commands-user`** and its reference doc when no window subskill covers the command.
4. **Two command styles** (do not mix them up):
   - **Top-level prefix** — especially **`wave <subcommand>`** (no window handle).
   - **Handle subcommands** — open with `view <type>`, capture the returned handle (e.g. `::basicWindow::schematic0`), then `<handle> <subcommand> …`.
5. **Design scope:** query with bare **`env`** via `_execute_tcl`. Do **not** use `env currscope`, `environment currscope`, or `env list scope` (they fail). Change scope with `cd <hierarchical_path>` or patterns in the user reference skill.
6. **Confirm prerequisites:** use `_get_loaded_waveforms` before wave edits; confirm handles after `view schematic` / `view variables` / etc.
7. **GOLD vs FAULT masking debug** (signal shows no diff but upstream driver does): use **`fault-masking-rootcause`** — it combines MCP analytics with verified wave/schematic Tcl sequences.

## MCP execution model

| Kind of action | Mechanism | Examples |
| --- | --- | --- |
| Run Visualizer Tcl | `_execute_tcl` | `view wave`, `wave add clk`, `::basicWindow::schematic0 find …`, `env` |
| Window chrome | MCP tools + `window_type` | `_dock`, `_undock`, `_raise_window`, `_close_window`, `_get_state`, `_minimize`, `_maximize`, `_toggle_expand` |
| Waveform data (no GUI Tcl) | MCP query tools | `_get_wave_values`, `_get_wave_statistics`, `_get_time_range`, `_load_waveform`, `_do_wave_compare` |
| Hierarchy / DI (supporting GUI) | MCP + Tcl | `_find_signal_by_name`, `_get_child_inst`, `_di_get_drivers_receivers` |

### `window_type` quick map

| User says | Typical `view` Tcl | `window_type` for chrome MCP |
| --- | --- | --- |
| Wave | `view wave` | `wave` |
| Schematic | `view schematic` | `schematic` |
| Source | `view source` | (often auto-open; see srcWin skill) |
| Variables / Objects | `view variables` | `variables` |
| DUT / Structure tree | `view structure` / design window | `structure` or `design` (verify with `_get_state`) |
| Logic cone | `invokecone` from schematic, or cone handle | cone window type per conewin skill |
| Time cone | `view timecone` | per timeconewin skill |
| Assertions | `view assertion` | `assertion` |
| Transcript | `view transcript` | — |
| Search | `view search` | — |
| Messages | message window | per messageWin skill |

## Standard workflow (any GUI task)

```
- [ ] Confirm debug session / Visualizer is running and MCP is connected
- [ ] Classify intent → pick subskill(s) from table below
- [ ] Read subskill SKILL.md (and linked *_tcl_commands.md if needed)
- [ ] Open target window: view <type> → capture handle if handle-based
- [ ] Set scope if paths matter: _execute_tcl "env" ; optional cd <path>
- [ ] Run content Tcl via _execute_tcl; use MCP chrome tools for dock/raise/close
- [ ] Verify: Tcl return, wave find/get, or _get_state / _get_wave_values
```

## Example intents → first commands

### Add signals to the wave window

1. Read **`subskills/wave-operation-guide/SKILL.md`** (decision table).
2. Read **`subskills/wavewin-tcl-commands/SKILL.md`** for syntax edge cases.
3. Execute:

```tcl
view wave
wave activate
wave add -radix hexadecimal /top/dut/clk /top/dut/reset
wave zoomfull
```

Batch add: `wave update off` → multiple `wave add` → `wave update on` → `wave refresh`.

### Open schematic and highlight a net

1. Read **`subskills/schemwin-tcl-commands/SKILL.md`**.
2. Execute:

```tcl
view schematic
env
cd /top/dut
::basicWindow::schematic0 find /top/dut/clk
::basicWindow::schematic0 zoomhighlight
::basicWindow::schematic0 showvalues on
```

Optional: `::basicWindow::schematic0 addseltowave` to push selection into the wave window.

### Cross-window debug flow (wave + schematic + source)

Typical sequence:

1. **Scope:** `env` → `cd` as needed.
2. **Wave:** `view wave` → `wave add …` → `wave positioncursor` / `right` / `left`.
3. **Schematic:** `view schematic` → `find` → `zoomhighlight` → `viewsource`.
4. **Source:** `view source` → srcWin `setfile` / `goto` (see srcWin skill).
5. **Chrome:** `_dock` / `_raise_window` with the correct `window_type`.

## Subskills catalog

**Routing rule:** Identify which row(s) apply. **Read each matching `subskills/.../SKILL.md` in full** before executing Tcl. If intent spans multiple windows, read all relevant subskills. If ambiguous, ask the user which window they care about.

| Subskill folder | When to use | Entry |
| --- | --- | --- |
| `wave-operation-guide` | Any wave intent: add/remove signals, zoom, cursor, marker, export, compare, filter, next/prev edge — **start here for wave** | [Read](subskills/wave-operation-guide/SKILL.md) |
| `wavewin-tcl-commands` | Deep `wave …` syntax, batch add, tags, save layout, full command reference | [Read](subskills/wavewin-tcl-commands/SKILL.md) |
| `visualizer-tcl-commands-user` | Global Tcl: `view`/`noview`, `vwm::`, `vcm::`, `pref::`, themes, layouts, `Atd::Environment`, session scripting | [Read](subskills/visualizer-tcl-commands-user/SKILL.md) |
| `schemwin-tcl-commands` | Schematic find/select/zoom, show values, trace, lock DUT, SVG export, `invokecone`, add selection to wave | [Read](subskills/schemwin-tcl-commands/SKILL.md) |
| `conewin-tcl-commands` | Logic cone: extend level, autotrace, show values, add to wave, jump to schematic/source | [Read](subskills/conewin-tcl-commands/SKILL.md) |
| `timeconewin-tcl-commands` | Time cone (extends cone commands); flop-level and temporal cone analysis | [Read](subskills/timeconewin-tcl-commands/SKILL.md) |
| `varwin-tcl-commands` | Variables window: filter, addwave, open cone/schematic/drivers from vars | [Read](subskills/varwin-tcl-commands/SKILL.md) |
| `dutwin-tcl-commands` | DUT/structure tree: search, expand, selection, add all to wave | [Read](subskills/dutwin-tcl-commands/SKILL.md) |
| `srcWin-tcl-commands` | Source editor: files, goto line, selection, breakpoints/tags, value annotation | [Read](subskills/srcWin-tcl-commands/SKILL.md) |
| `searchWin-tcl-commands` | Design search: find modules/signals/statements, navigate to source | [Read](subskills/searchWin-tcl-commands/SKILL.md) |
| `assertionTreeWin-tcl-commands` | Assertion tree browse, filter, collapse/expand, go to source | [Read](subskills/assertionTreeWin-tcl-commands/SKILL.md) |
| `messageWin-tcl-commands` | Message viewer: severity/category/time filters, columns | [Read](subskills/messageWin-tcl-commands/SKILL.md) |
| `transcriptWin-tcl-commands` | Transcript / interactive Tcl history in GUI | [Read](subskills/transcriptWin-tcl-commands/SKILL.md) |
| `deltaWinCmd-tcl-commands` | Delta (event order) window layouts and comparisons | [Read](subskills/deltaWinCmd-tcl-commands/SKILL.md) |
| `drvRecWinAdv-tcl-commands` | Driver records advanced / fan-in viewing | [Read](subskills/drvRecWinAdv-tcl-commands/SKILL.md) |
| `contextsListWin-tcl-commands` | Multi-context simulation list management | [Read](subskills/contextsListWin-tcl-commands/SKILL.md) |
| `findAndReplaceWin-tcl-commands` | Find/replace across design files from GUI | [Read](subskills/findAndReplaceWin-tcl-commands/SKILL.md) |
| `organizedTextWin-tcl-commands` | Organized text / hierarchical reports in tree form | [Read](subskills/organizedTextWin-tcl-commands/SKILL.md) |
| `fault-masking-rootcause` | GOLD vs FAULT: find masking net, wave + schematic visualization gotchas | [Read](subskills/fault-masking-rootcause/SKILL.md) |

Each window subskill may include a **long reference** alongside `SKILL.md` (e.g. `wave_window_tcl_commands.md`, `schemwin_tcl_commands.md`). Use the SKILL for workflows; open the reference when you need every switch and edge case.

## Related skills (outside this package)

- **`q1-debug-qwavedb`** — canonical waveform/hierarchy **queries** and session lifecycle without full GUI Tcl catalogs.
- **`q1-debug-agent`** — structured debug flows; **`vis-handoff`** for generating Visualizer `.do` startup from debug logs.

Use **q1-debug-qwavedb** for “what is the value at time T?” and **this package** for “change what is on screen in Visualizer.”

## DO NOT

- Invent Tcl syntax when a subskill exists — read it first.
- Use `env currscope` or similar broken variants for scope.
- Use MCP chrome tools for wave **content** (signals, zoom, cursor) — use `wave …` via `_execute_tcl` (see wave-operation-guide).
- Assume schematic `find` worked without correct scope loaded (see fault-masking-rootcause and schemwin constraints).
