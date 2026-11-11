# Assertion Tree Window Tcl Command Reference

## Overview

The Assertion Tree window displays assertions (SVA, PSL, OVL) in a hierarchical tree. Commands allow scripting of tree navigation, filtering, display modes, and interaction with the wave window.

**Window type**: `assertionTreeWin`  
**Global handler**: None (window-specific handle)  
**Module**: `assertionTreeWin.cxx`

## Display Modes

The assertion tree supports two display hierarchies:

1. **Module hierarchy** (`displaymode -module`): Shows assertions organized by module definition (where they are declared).
2. **Scope hierarchy** (`displaymode -scope`): Shows assertions organized by simulation scope (where they are instantiated).

Each mode can optionally filter to a specific module or scope by appending a name.

## Filtering

The `filter` command constrains the visible assertions by name pattern:

```tcl
# Show only assertions matching pattern
$aw filter on "cover_*"
$aw filter on "*_fail"
$aw filter on "my_module.*"

# Clear filter (show all)
$aw filter off
```

Patterns use glob-style matching (no regex unless noted).

## Type Filtering

The `type` command shows only assertions of a specific kind:

```tcl
# Show cover assertions
$aw type covers

# Show assertions that have failed
$aw type fails

# Show assertions that have passed
$aw type passes

# Show all assertion types
$aw type all
```

Type filtering is independent of name filter; both apply.

## Tree Navigation

### Expand and Collapse

```tcl
# Expand all nodes in the tree
$aw expand -all

# Collapse all nodes in the tree
$aw collapse -all

# Expand only selected nodes
$aw expand -selected

# Collapse only selected nodes
$aw collapse -selected
```

Expanding/collapsing is a UI operation; it does not change the underlying data.

### Go To and Select

```tcl
# Navigate to row N (0-indexed) and auto-select
$aw goto 5

# Select multiple rows by index
$aw setselection 0 1 2 5

# Clear selection
$aw setselection

# Query selected rows (if supported)
set info [$aw gethighlightinfo]
```

The `goto` command centers the view on the target row.

## Incremental Mode

Incremental mode enables real-time assertion tracking during simulation. When on, the assertion tree updates dynamically as the simulation runs.

```tcl
# Enable incremental mode
$aw setincrmode true

# Disable incremental mode
$aw setincrmode false

# Check if incremental mode is active
set mode [$aw isincrmode]
if {$mode} {
    puts "Incremental mode enabled"
}
```

**Prerequisites**: Active simulation session.

## DUT Locking

Lock the assertion tree to show assertions only for a specific DUT scope:

```tcl
# Lock to a specific DUT instance
$aw lockdut /top/dut

# Lock to a deeper scope
$aw lockdut /top/dut/sub_block

# Unlock (show all scopes)
$aw lockdut ""
```

Locking restricts the tree to the given scope and its descendants.

## Recursive Search

Enable recursive search to include assertions from child scopes:

```tcl
# Enable recursive
$aw recursive true

# Disable recursive
$aw recursive false
```

This is useful when searching within a locked scope.

## Wave Integration

### Add Selected to Wave

Copy selected assertions to the active waveform window:

```tcl
# Select some assertions
$aw setselection 0 1 2

# Add them to the wave
$aw addseltowave
```

This is equivalent to selecting assertions and clicking the "Add to Wave" button in the UI.

### Highlight in Wave

Highlight selected assertions in the wave window (focuses the waveform on those signals):

```tcl
$aw highlightselinwave
```

This is equivalent to right-click → Highlight in Wave.

## Source Code Navigation

### View Declaration

Jump to the source file where the selected assertion is declared:

```tcl
$aw viewdecl
```

This opens the source editor (or brings it to focus) and navigates to the assertion's declaration line.

## Complete Example: Workflow

```tcl
# Open assertion window
view assertion

# Get handle
set aw [window info -name "Assertion Tree"]

# Set display to module view
$aw displaymode -module

# Show only cover assertions
$aw type covers

# Expand all to see structure
$aw expand -all

# Filter to assertions matching pattern
$aw filter on "cover_data_*"

# Jump to first result
$aw goto 0

# Get info about selected
set info [$aw gethighlightinfo]
puts "Selected: $info"

# Enable incremental mode for live tracking
$aw setincrmode true

# Add selected assertions to wave
$aw addseltowave

# Highlight them in the wave
$aw highlightselinwave

# View the source declaration
$aw viewdecl
```

## Error Handling

Most assertion commands silently succeed or no-op if preconditions are not met:

- Invalid row indices in `goto` or `setselection` → ignored or error (Tcl exception).
- Invalid scope path in `lockdut` → silently has no effect.
- `addseltowave` with no wave window open → ignored.
- `isincrmode` in a non-simulation context → returns 0.

Always wrap in `catch` if error behavior matters:

```tcl
if {[catch {$aw goto $row} result]} {
    puts "Error: $result"
}
```

## Integration with MCP Tools

The assertion tree window integrates with MCP tools for broader automation:

- **`_get_windows`**: Retrieve all open windows, including assertion window handle.
- **`window list`**: List assertions (if supported by MCP).
- **`_get_wave_values`**: Query waveform data for selected assertions.

## Performance Notes

- Large assertion trees (>10k assertions) may slow down expand/collapse operations.
- Filtering is immediate; filter off before large batch operations to reduce lag.
- Incremental mode updates synchronously during simulation; disable if simulation performance is critical.

## Related Skills

- **wavewin-tcl-commands**: For wave window operations (e.g., after `addseltowave`).
- **schemWin-tcl-commands**: For schematic scope navigation.
- **Visualizer Tcl commands (base)**: For window chrome (dock/undock/close).
