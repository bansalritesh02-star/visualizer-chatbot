---
name: schemwin-tcl-commands
description: >-
  Schematic window Tcl commands for Questa/Siemens Visualizer (schemWinCls).
  Use when the user asks about schematic window operations: find, select, zoom,
  showvalues, addseltowave, trace, lockdut, save SVG, invokecone, greymode,
  viewsource, or any sub-command on a schematic window handle.
---

# Schematic Window Tcl Commands

## When to use

Apply this skill for **deeper schematic-window operations** beyond generic Visualizer Tcl (`view schematic`, dock/undock). Commands documented here are **sub-commands on the schematic window handle**, not top-level Tcl.

## Execution path (project2-sse MCP)

1. **Open or resolve the schematic handle** via `_execute_tcl`:
   ```tcl
   view schematic
   ```
   Typical return: `::basicWindow::schematic0`

2. **Run schematic sub-commands** via `_execute_tcl`:
   ```tcl
   ::basicWindow::schematic0 <command> [args...]
   ```

3. **Window chrome** (dock, undock, close, collapse, state) uses dedicated MCP tools (`_dock`, `_undock`, `_close_window`, `_get_state`, etc.) with `window_type: "schematic"`.

4. **Design context** (scope, hierarchy, signals) uses other MCP tools (`_get_child_inst`, `_find_signal_by_name`, etc.) when paths are needed for `find` / `select`.

> **Current scope:** Always use `_execute_tcl` with command `env` — it returns the current scope name directly.
> **Do NOT** try `env currscope`, `environment currscope`, or `env list scope` — these all fail.

## Standard workflow

```
- [ ] Ensure design/waveform is loaded in Visualizer
- [ ] Open schematic: view schematic → capture handle
- [ ] Get current scope: _execute_tcl "env"  (just "env" — not "env currscope" or "environment currscope")
- [ ] Optionally change scope: cd <hierarchical_path>
- [ ] Run schemWinCls sub-command(s) on the handle
- [ ] Verify result from Tcl output; use _get_state if window state matters
```

## Command syntax

```tcl
<schematic_window_path> <command> [args...]
```

Examples:
```tcl
::basicWindow::schematic0 find Specification_Architecture_Structure.targetSocket0_main
::basicWindow::schematic0 zoomhighlight
::basicWindow::schematic0 showvalues on
::basicWindow::schematic0 addseltowave
::basicWindow::schematic0 save /tmp/schematic.svg
```

Runtime help: `<win> help`

## Quick command map

| Goal | Command |
|------|---------|
| **Get current scope** | `_execute_tcl "env"` (bare `env`, no args) |
| Find/highlight object | `<win> find <path>` |
| Find multiple | `<win> find_multiple <obj1> <obj2> ...` |
| Select object | `<win> select <target>` |
| Get selection | `<win> selection` |
| Add selection to wave | `<win> addseltowave` |
| Zoom to highlight | `<win> zoomhighlight` |
| Fit view | `<win> zoomfull` |
| Show signal values | `<win> showvalues on\|off` |
| Trace signals | `<win> trace on\|off` |
| Jump to source | `<win> viewsource` |
| Lock to DUT | `<win> lockdut on\|off` |
| Export SVG | `<win> save <file.svg>` |
| Logic cone | `<win> invokecone` |
| Clear highlights | `<win> unhighlightall` |

## Constraints

- `comparemode` requires comparison license; may fail silently.
- `getproperty` / `printschematic` only work in regression mode.
- `clear` / `clearselection` are unimplemented (no-op).
- Minimap commands (`toggle_mm_*`, `minimapstatus`) require in-place minimap enabled.
- `lockdut` / hierarchy commands may be disabled for UVM/Class schematic types.

## Full reference

For complete syntax, arguments, and edge cases, read [schemwin_tcl_commands.md](schemwin_tcl_commands.md).
