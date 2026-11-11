---
name: timeconewin-tcl-commands
description: >-
  Time Cone window Tcl commands for Questa/Siemens Visualizer (timeconeWinCls).
  Inherits all coneWinCls commands. Use when the user asks about time cone window
  operations: extendlogiclevel, autotrace, find, addseltowave, zoom, viewsource,
  flop level, or any sub-command on a time cone window handle.
---

# Time Cone Window Tcl Commands

## When to use

Apply this skill for **Time Cone window operations**. `timeconeWinCls` **inherits the full command set from Logic Cone** (`coneWinCls`) — no separate `mWindowCmd`. All cone commands work identically on the time cone handle.

For full command syntax, see [conewin_tcl_commands.md](../conewin-tcl-commands/conewin_tcl_commands.md).

## Execution path (project2-sse MCP)

1. **Open the time cone window** via `_execute_tcl`:
   ```tcl
   view timecone
   ```
   Typical handle: `::basicWindow::timecone0` (confirm at runtime). May also open from wave/schematic context menus.

2. **Run sub-commands** (same as Logic Cone):
   ```tcl
   ::basicWindow::timecone0 extendlogiclevel 10
   ::basicWindow::timecone0 find /tb/dut/clk
   ::basicWindow::timecone0 addseltowave
   ::basicWindow::timecone0 zoomfull
   ```

3. **Window chrome** via MCP tools with appropriate `window_type` (`_dock`, `_undock`, `_close_window`, `_get_state`).

4. **Logic Cone skill** (`conewin-tcl-commands`) documents every inherited command in detail.

## Time Cone specifics

| Topic | Detail |
|-------|--------|
| **License** | Requires `qdbgadvanced`; blocked in MCOEM mode |
| **Extend levels** | Presets: `{1, 5, 10, 15, 20}` |
| **Extra toolbars** | Options, View, Wave (time), Cone Launcher (flop/extend/max comb spinboxes) |
| **Window type** | `VerilogTimeConeWindow` |

## Standard workflow

```
- [ ] Select signal/time in wave or schematic
- [ ] Open time cone: view timecone
- [ ] Set extendlogiclevel (e.g. 10)
- [ ] Enable autotrace/showvalues as needed
- [ ] addseltowave or viewsource for cross-window debug
```

## Command syntax

```tcl
<timecone_window_path> <command> [args...]
```

Examples:
```tcl
::basicWindow::timecone0 extendlogiclevel 10
::basicWindow::timecone0 autotrace on
::basicWindow::timecone0 showvalues on
::basicWindow::timecone0 shownetboundaries on
::basicWindow::timecone0 addalltowave
::basicWindow::timecone0 viewsource
```

Runtime help: `<win> help`

## Quick command map

Same as Logic Cone — see [conewin skill](../conewin-tcl-commands/SKILL.md). Most used for time cone:

| Goal | Command |
|------|---------|
| Set flop/extend depth | `<win> extendlogiclevel <n>` |
| Auto trace | `<win> autotrace on\|off` |
| Find signal | `<win> find <path>` |
| Add to wave | `<win> addseltowave` / `addalltowave` |
| Show values | `<win> showvalues on\|off` |
| Zoom fit | `<win> zoomfull` |
| Jump to source | `<win> viewsource` |

## Full reference

- Time Cone specifics: [timeconewin_tcl_commands.md](timeconewin_tcl_commands.md)
- All inherited commands: [conewin_tcl_commands.md](../conewin-tcl-commands/conewin_tcl_commands.md)
