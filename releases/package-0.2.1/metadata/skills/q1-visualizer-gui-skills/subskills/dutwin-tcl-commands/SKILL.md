---
name: dutwin-tcl-commands
description: >-
  Design/DUT window Tcl commands for Questa/Siemens Visualizer (dutWin).
  Use when the user asks about DUT/design window operations: currscope,
  search, filter, expand/collapse tree, selection, addalltowave, get/get2,
  or any sub-command on a DUT window handle.
---

# Design/DUT Window Tcl Commands

## When to use

Apply this skill for **deeper Design/DUT window operations** beyond generic Visualizer Tcl. Commands documented here are **sub-commands on the DUT window handle**, not top-level `wave` commands.

## Execution path (project2-sse MCP)

1. **Open or resolve the DUT/design handle** via `_execute_tcl`:
   ```tcl
   view design
   ```
   Typical return: `::basicWindow::design0` (confirm at runtime)

2. **Run DUT sub-commands** via `_execute_tcl`:
   ```tcl
   ::basicWindow::design0 currscope /tb/dut
   ::basicWindow::design0 search -contains clk
   ::basicWindow::design0 addalltowave ports
   ```

3. **Window chrome** (dock, undock, close, collapse, state) uses dedicated MCP tools with `window_type: "structure"` or `"design"` — verify with `_get_state` if needed.

4. **Hierarchy context** also available via MCP: `_get_child_inst`, `_get_top_modules`, `_get_variables`, `_execute_tcl environment`, `gouphierarchy`.

## Standard workflow

```
- [ ] Ensure design/waveform is loaded in Visualizer
- [ ] Open design window: view design → capture handle
- [ ] Navigate scope: currscope <path> or search/filter tree
- [ ] Run dutWin sub-command(s) on the handle
- [ ] Optionally add signals: addalltowave [all|inputs|outputs|ports]
```

## Command syntax

```tcl
<dut_window_path> <command> [args...]
```

Examples:
```tcl
::basicWindow::design0 currscope Specification_Architecture_Structure
::basicWindow::design0 search -contains targetSocket
::basicWindow::design0 expandall
::basicWindow::design0 selection set 5
::basicWindow::design0 get2 3
::basicWindow::design0 addalltowave ports
::basicWindow::design0 filter -instance on targetSocket
```

Runtime help: `<win> help`

## Quick command map

| Goal | Command |
|------|---------|
| Get/set scope | `<win> currscope` / `<win> currscope <path>` |
| Search tree | `<win> search [-contains\|-beginswith\|...] <pattern>` |
| GUI search box | `<win> searchGUI setText/enterCR/forward/backward` |
| Filter tree | `<win> filter [options] [pattern]` |
| Reset filter | `<win> filterreset` |
| Expand/collapse item | `<win> expand <idx>` / `<win> collapse <idx>` |
| Expand/collapse all | `<win> expandall` / `<win> collapseall` |
| Toggle expand | `<win> expandtoggle <idx>` |
| Get item text | `<win> get <index>` |
| Get instance path | `<win> get2 <index>` |
| Tree row count | `<win> index end` |
| Get/set selection | `<win> selection` / `<win> selection set <idx>` |
| Add scope signals to wave | `<win> addalltowave [all\|inputs\|outputs\|ports]` |
| Dump tree | `<win> dump <filename>` |
| Coverage perspective | `<win> set_coverage_perspective -local\|-recursive` |

## Constraints

- `search` does **not** support regex (use `filter -regEx on` for regex filtering).
- `dump_coverage` and `ishidden` are not yet functional (MVC pending).
- Setting `currscope` returns error if scope not found in design.

## Full reference

For complete syntax, arguments, and edge cases, read [dutwin_tcl_commands.md](dutwin_tcl_commands.md).
