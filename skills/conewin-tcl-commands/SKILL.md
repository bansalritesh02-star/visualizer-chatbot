---
name: conewin-tcl-commands
description: >-
  Logic Cone window Tcl commands for Questa/Siemens Visualizer (coneWinCls).
  Use when the user asks about cone window operations: find, extendlogiclevel,
  autotrace, showvalues, addseltowave, zoom, viewsource, showschematic,
  shownetboundaries, or any sub-command on a cone window handle.
---

# Logic Cone Window Tcl Commands

## When to use

Apply this skill for **deeper Logic Cone window operations**. Commands are **sub-commands on the cone window handle**, similar to schematic.

## Execution path (project2-sse MCP)

1. **Open the cone window** via `_execute_tcl`:
   ```tcl
   ::basicWindow::schematic0 invokecone
   ```
   Or from schematic after selecting a signal. Typical handle: `::basicWindow::cone0` (confirm at runtime).

2. **Run cone sub-commands** via `_execute_tcl`:
   ```tcl
   ::basicWindow::cone0 find /tb/dut/clk
   ::basicWindow::cone0 extendlogiclevel 5
   ::basicWindow::cone0 showvalues on
   ```

3. **Window chrome** uses MCP tools with `window_type` for the cone window (`_dock`, `_undock`, `_close_window`, `_get_state`).

4. **Cross-window:** `viewsource`, `showschematic`, `addseltowave`, `addalltowave`.

## Standard workflow

```
- [ ] Select signal/instance in schematic or wave
- [ ] Open cone: schematic invokecone (or existing cone0 handle)
- [ ] Configure cone: extendlogiclevel, autotrace, showvalues
- [ ] Find/zoom/trace as needed
- [ ] Add signals to wave or jump to source/schematic
```

## Command syntax

```tcl
<cone_window_path> <command> [args...]
```

Examples:
```tcl
::basicWindow::cone0 extendlogiclevel 5
::basicWindow::cone0 find Specification_Architecture_Structure.clk
::basicWindow::cone0 zoomfull
::basicWindow::cone0 showvalues on
::basicWindow::cone0 addseltowave
::basicWindow::cone0 viewsource
::basicWindow::cone0 save /tmp/cone.svg
```

Runtime help: `<win> help` or `<win> -help`

## Quick command map

| Goal | Command |
|------|---------|
| Set logic depth | `<win> extendlogiclevel <n>` |
| Auto trace | `<win> autotrace on\|off` |
| Find object | `<win> find <path>` |
| Select object | `<win> select <target>` |
| Get selection | `<win> selection` |
| Add selection to wave | `<win> addseltowave` |
| Add all to wave | `<win> addalltowave` |
| Show signal values | `<win> showvalues on\|off` |
| Net boundaries | `<win> shownetboundaries on\|off` |
| Trace mode | `<win> trace on\|off` |
| Grey mode | `<win> greymode on\|off` |
| Zoom fit | `<win> zoomfull` |
| Zoom to highlight | `<win> zoomhighlight` |
| Jump to source | `<win> viewsource` |
| Open schematic | `<win> showschematic` |
| Export view | `<win> save <filename>` |
| Minimap controls | `<win> toggle_mm_visibility/mode/orientation` |
| Clear highlights | `<win> unhighlightall` |

## Constraints

- `comparemode` requires comparison license.
- `getproperty` / `printschematic` — regression mode only.
- `clear` / `clearselection` — not implemented.
- Minimap commands require in-place minimap enabled.

## Full reference

For complete syntax, arguments, and edge cases, read [conewin_tcl_commands.md](conewin_tcl_commands.md).
