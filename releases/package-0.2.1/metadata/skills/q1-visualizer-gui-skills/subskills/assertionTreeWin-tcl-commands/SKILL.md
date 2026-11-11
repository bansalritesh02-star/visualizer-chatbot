---
name: assertionTreeWin-tcl-commands
description: >-
  Assertion Tree window Tcl commands for Questa/Siemens Visualizer (assertionTreeWin).
  Use when the user asks about assertion browsing: collapse/expand tree, filter assertions,
  set display mode (module/scope), navigate to source, manage incremental mode, or lock DUT.
---

# Assertion Tree Window Tcl Commands

## When to use

Apply this skill for **assertion navigation and filtering** operations. Commands documented here are **top-level assertion subcommands** invoked on the assertion tree window handle (e.g., `$aw` or handle from `window info`).

## Execution path

1. **Open the Assertion Tree window** via `_get_windows` or `view assertion`.
2. **Get the window handle** (usually stored in a variable like `aw` or returned by `window info`).
3. **Run assertion sub-commands** via the handle:
   ```tcl
   $aw collapse -all
   $aw expand -selected
   $aw displaymode -module
   $aw filter on *
   ```
4. **Window chrome** (dock, undock, close, state) uses dedicated MCP tools with `window_type: "assertion"`.
5. **Selection and navigation** use commands like `setselection`, `goto`, or `addseltowave` to drive interactive workflows.

## Standard workflow

```
- [ ] Get assertion window handle: set aw [window info -name "Assertion Tree"]
- [ ] Optionally set display mode: $aw displaymode -module
- [ ] Apply filter if needed: $aw filter on <pattern>
- [ ] Navigate or select: $aw goto <row> or $aw setselection <indices>
- [ ] Expand/collapse: $aw expand -all | $aw collapse -selected
- [ ] Optional: add to wave: $aw addseltowave
- [ ] Optional: highlight in wave: $aw highlightselinwave
```

## Command syntax

All commands use the window handle as prefix. Structure:

```tcl
$aw <subcommand> [switches] [args...]
```

Examples:
```tcl
$aw displaymode -module top.dut
$aw displaymode -scope /simulation/dut
$aw filter on "pass*"
$aw expand -all
$aw collapse -selected
$aw goto 5
$aw setselection 0 1 2
$aw type covers
$aw setincrmode true
$aw lockdut /path/to/dut
$aw addseltowave
$aw highlightselinwave
$aw viewdecl
```

## Quick command map

| Goal | Command |
|------|---------|
| Expand all items | `$aw expand -all` |
| Expand selected items | `$aw expand -selected` |
| Collapse all items | `$aw collapse -all` |
| Collapse selected items | `$aw collapse -selected` |
| Set display mode to module | `$aw displaymode -module [name]` |
| Set display mode to scope | `$aw displaymode -scope [name]` |
| Filter assertions | `$aw filter on <pattern>` |
| Clear filter | `$aw filter off` |
| Set assertion type | `$aw type covers\|fails\|passes` |
| Go to row | `$aw goto <row_index>` |
| Set selection | `$aw setselection <idx1> <idx2> ...` |
| Get highlight info | `$aw gethighlightinfo` |
| Add selected to wave | `$aw addseltowave` |
| Highlight selection in wave | `$aw highlightselinwave` |
| View source declaration | `$aw viewdecl` |
| Enable incremental mode | `$aw setincrmode true` |
| Check incremental mode | `$aw isincrmode` |
| Lock DUT scope | `$aw lockdut <path>` |
| Recursive search | `$aw recursive true\|false` |

## Command detail

### collapse
- **Parameters**: `-all` | `-selected`
- **Description**: Collapse all tree items or only selected items.
- **Returns**: Nothing
- **Example**: `$aw collapse -all` — collapses entire assertion tree

### expand
- **Parameters**: `-all` | `-selected`
- **Description**: Expand all tree items or only selected items.
- **Returns**: Nothing
- **Example**: `$aw expand -selected` — expands only selected nodes

### displaymode
- **Parameters**: `-module [name]` | `-scope [name]`
- **Description**: Switch display between module hierarchy and scope hierarchy. Optional name constrains to a specific module or scope.
- **Returns**: Nothing
- **Example**: `$aw displaymode -scope /top/dut` — shows scope view filtered to DUT

### filter
- **Parameters**: `on <pattern>` | `off`
- **Description**: Filter assertions by name pattern. `off` clears the filter.
- **Returns**: Nothing
- **Example**: `$aw filter on "cover_*"` — show only assertions matching cover_*

### type
- **Parameters**: `covers` | `fails` | `passes` | `all`
- **Description**: Filter assertion view by type.
- **Returns**: Nothing
- **Example**: `$aw type covers` — show only cover assertions

### goto
- **Parameters**: `<row_index>`
- **Description**: Navigate to and select the assertion at the given row index.
- **Returns**: Nothing
- **Example**: `$aw goto 42` — jump to row 42

### setselection
- **Parameters**: `<index1> [index2 ...]`
- **Description**: Set the current selection to one or more row indices.
- **Returns**: Nothing
- **Example**: `$aw setselection 0 1 2 5` — select rows 0, 1, 2, and 5

### gethighlightinfo
- **Description**: Get information about highlighted/selected assertion(s).
- **Returns**: Structured info (implementation-specific)
- **Example**: `set info [$aw gethighlightinfo]`

### addseltowave
- **Description**: Add all selected assertions to the active waveform window.
- **Returns**: Nothing (UI action)
- **Example**: `$aw addseltowave` — transfer selected assertions to wave

### highlightselinwave
- **Description**: Highlight the selected assertions in the active waveform window.
- **Returns**: Nothing (UI action)
- **Example**: `$aw highlightselinwave` — focus wave on selected assertions

### viewdecl
- **Description**: Open source editor and navigate to the source declaration of the selected assertion.
- **Returns**: Nothing
- **Example**: `$aw viewdecl` — jump to assertion source code

### setincrmode
- **Parameters**: `true` | `false`
- **Description**: Enable or disable incremental mode (real-time assertion updates during simulation).
- **Returns**: Nothing
- **Example**: `$aw setincrmode true` — enable live assertion tracking

### isincrmode
- **Description**: Check whether incremental mode is enabled.
- **Returns**: `0` (disabled) or `1` (enabled)
- **Example**: `if {[$aw isincrmode]} { puts "Incremental mode active" }`

### lockdut
- **Parameters**: `<path>` | `""` (empty to unlock)
- **Description**: Lock the assertion view to a specific DUT scope. Empty path unlocks.
- **Returns**: Nothing
- **Example**: `$aw lockdut /top/dut` — restrict assertions to DUT scope

### recursive
- **Parameters**: `true` | `false`
- **Description**: Enable or disable recursive search (include child scopes).
- **Returns**: Nothing
- **Example**: `$aw recursive true` — include assertions from child scopes

## Batch operations

```tcl
# Expand and filter in one workflow
$aw displaymode -module
$aw filter on "cover_*"
$aw expand -all
$aw setselection 0 1 2
$aw addseltowave

# Lock to DUT and show only failures
$aw lockdut /top/dut
$aw type fails
```

## Constraints & notes

- Display mode and filter state are persistent across commands within a session.
- Selection is non-persistent across filter changes; re-apply `setselection` after filtering.
- `lockdut` with non-existent path has undefined behavior; validate path first.
- Incremental mode requires active simulation; toggling during run/stop may have side effects.

## Full reference

For complete syntax, all subcommands, edge cases, and advanced patterns, read [assertionTreeWin_tcl_commands.md](assertionTreeWin_tcl_commands.md).
