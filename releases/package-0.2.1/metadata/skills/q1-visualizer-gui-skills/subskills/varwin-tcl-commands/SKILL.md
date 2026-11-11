---
name: varwin-tcl-commands
description: >-
  Variables window Tcl commands for Questa/Siemens Visualizer (varWin).
  Use when the user asks about variables window operations: get all/selection,
  filter, addwave, show logiccone/timecone/schematic/drivers, valueannotation,
  setshowtype, viewdecl, or any sub-command on a variables window handle.
---

# Variables Window Tcl Commands

## When to use

Apply this skill for **deeper Variables window operations** beyond generic Visualizer Tcl (`view variables`, dock/undock). Commands are **sub-commands on the variables window handle**. Uses the VCM (`vcm::Command`) framework for parsing.

## Execution path (project2-sse MCP)

1. **Open or resolve the variables handle** via `_execute_tcl`:
   ```tcl
   view variables
   ```
   Typical return: `::basicWindow::variables0` (confirm at runtime)

2. **Run variables sub-commands** via `_execute_tcl`:
   ```tcl
   ::basicWindow::variables0 get all
   ::basicWindow::variables0 filter -settext clk
   ::basicWindow::variables0 addwave selected
   ```

3. **Window chrome** uses MCP tools with `window_type: "variables"`.

4. **Design context** via MCP: `_get_variables`, `_find_signal_by_name`, `_execute_tcl environment`.

## Standard workflow

```
- [ ] Ensure design/waveform loaded; set scope (environment / cd / dut currscope)
- [ ] Open variables: view variables → capture handle
- [ ] Filter or setshowtype as needed
- [ ] get all/selection; addwave or show logiccone/timecone/schematic
```

## Command syntax

```tcl
<var_window_path> <command> [args...]
```

Examples:
```tcl
::basicWindow::variables0 get all
::basicWindow::variables0 filter -settext clk
::basicWindow::variables0 addwave selected
::basicWindow::variables0 show logiccone
::basicWindow::variables0 valueannotation on
::basicWindow::variables0 viewdecl
::basicWindow::variables0 setshowtype list
```

Runtime help: `<win> help`

## Quick command map

| Goal | Command |
|------|---------|
| List all variables | `<win> get all` |
| List selected | `<win> get selection` |
| Filter by text | `<win> filter -settext <pattern>` |
| Clear filter | `<win> filter -clear` |
| Add all to wave | `<win> addwave all` |
| Add selected to wave | `<win> addwave selected` |
| Show in logic cone | `<win> show logiccone` |
| Show in time cone | `<win> show timecone` |
| Show in schematic | `<win> show schematic` |
| Show drivers/receivers | `<win> show drivers` / `show receivers` |
| Toggle value display | `<win> valueannotation on\|off` |
| Show/hide var types | `<win> setshowtype on\|off <type>` |
| List var types | `<win> setshowtype list` |
| Jump to declaration | `<win> viewdecl` |
| Select all | `<win> selection` |
| Clear selection | `<win> clearselection` |

## Constraints

- `selection` selects **all** top-level signals (no per-index select via Tcl).
- `addasmsnet` only when `ARG_LOAD_MS_WAVE` enabled.
- Boolean options accept: `on/off`, `1/0`, `true/false`, `yes/no`.

## Full reference

For complete syntax, arguments, and edge cases, read [varwin_tcl_commands.md](varwin_tcl_commands.md).
