# Delta Window (Event Order) Tcl Command Reference

## Overview

The Delta window provides an event-order view of signal transitions. It shows when signals change, in what order, and their values at each transition. This is particularly useful for analyzing causal relationships between signal changes.

**Window type**: `deltaWinCmd`  
**Global handler**: `gTclDelta`  
**Module**: `deltaWinCmd.cxx`

## Architecture

The delta window maintains:
- A list of signals (added via `add`)
- Per-signal radix configuration
- Save/load state (layouts)
- Global configuration options

## Signal Management

### Adding Signals

```tcl
# Add a single signal with hex radix
gTclDelta add -radix hexadecimal clk

# Add multiple signals at once
gTclDelta add -radix binary reset data_valid

# Add with recursive expansion
gTclDelta add -recursive -depth 2 -radix hex dut.*

# Default radix (inherited from global configure)
gTclDelta add clk reset
```

**Radix parameter** applies to all signals in the `add` command:

```tcl
gTclDelta add -radix octal sig1 sig2    # both octal
gTclDelta add -radix ascii msg_char     # ASCII interpretation
```

**Recursive** expansion:
```tcl
# Add all signals under dut matching pattern, up to depth 2
gTclDelta add -recursive -depth 2 dut.clk dut.reset dut.data.*
```

### Listing Signals

```tcl
# Get all signals in delta view
set signal_list [gTclDelta list]

# Output: list of {index signal_name} pairs
# {0 clk} {1 reset} {2 data[31:0]}

# Iterate over signals
foreach sig_pair $signal_list {
    set idx [lindex $sig_pair 0]
    set name [lindex $sig_pair 1]
    puts "Index $idx: $name"
}
```

### Deleting Signals

```tcl
# Delete signals by index
gTclDelta delete signals {0 2}

# Delete all signals
gTclDelta delete signals all

# Delete a range (if supported)
gTclDelta delete signals {0 1 2 3}
```

Deletion by name is not supported; always use indices from `list`.

## Layout Persistence

### Save Layout

```tcl
# Save current configuration to file
gTclDelta save my_delta_layout.do

# Save with timestamp
set ts [clock seconds]
gTclDelta save delta_snapshot_$ts.do
```

**Save file contents** (plain Tcl):
```tcl
# my_delta_layout.do
gTclDelta add -radix hexadecimal clk reset
gTclDelta add -radix binary data[15:0]
gTclDelta add -radix ascii char
```

### Load Layout

```tcl
# Load previously saved layout
gTclDelta load my_delta_layout.do

# Load with error handling
if {[catch {gTclDelta load my_delta_layout.do} err]} {
    puts "Failed to load layout: $err"
}
```

Loading clears current signals and applies the saved configuration.

## Configuration

### Set Global Radix

```tcl
# Set default radix for new signals
gTclDelta configure -radix binary

# Affects all subsequent adds
gTclDelta add clk reset    # both use binary radix now
```

### Query Configuration

```tcl
# Get current global radix
set current_radix [gTclDelta cget -radix]
puts "Current radix: $current_radix"
```

Configuration is global; individual signal radix overrides it.

## Window Control

### Activate

```tcl
# Bring delta window to front
gTclDelta activate

# Useful after batch operations
gTclDelta add -radix hex sig1 sig2 sig3
gTclDelta activate
```

## Advanced: Signal Comparison

The `compare` command highlights differences between two signals:

```tcl
# Compare two signals
gTclDelta compare bus_expected bus_actual

# Output: Comparison info (structure depends on implementation)
```

Use this to align and highlight divergences in simulation traces.

## Complete Example: Workflow

```tcl
# Open delta window
view delta

# Use global handler
gTclDelta add -radix hexadecimal clk reset

# Add data bus in binary
gTclDelta add -radix binary data[31:0]

# Add control signal in ASCII
gTclDelta add -radix ascii cmd

# List current signals
set sigs [gTclDelta list]
foreach s $sigs {
    puts "Signal: [lindex $s 1]"
}

# Save this configuration
gTclDelta save default_delta_layout.do

# Later, clear and reload
gTclDelta delete signals all
gTclDelta load default_delta_layout.do

# Activate window
gTclDelta activate

# Compare two related signals
gTclDelta compare /top/data_in /top/data_out
```

## Error Handling

Most delta commands silently succeed or ignore errors:

- Invalid signal names → silently ignored or error in `add`.
- Invalid indices in `delete` → ignored.
- Non-existent file in `load` → Tcl error.
- Radix not recognized → defaults to hexadecimal.

Wrap critical operations in `catch`:

```tcl
if {[catch {gTclDelta load $layout_file} err]} {
    puts "Error loading layout: $err"
    # Fallback to default
    gTclDelta add -radix hex clk reset
}
```

## Integration with Waveform Windows

Delta signals are derived from the active waveform database. Ensure a waveform is loaded before adding signals:

```tcl
# Verify waveform loaded
set waveforms [_get_loaded_waveforms]
if {[llength $waveforms] == 0} {
    puts "No waveform loaded"
    return
}

# Now add delta signals
gTclDelta add -radix hex clk reset
```

## Performance Considerations

- Adding >50 signals to delta view may slow down event ordering calculations.
- Save/load operations are fast (I/O-bound).
- Recursive expansion with large `-depth` can be slow; prefer explicit signal lists.

## Related Skills

- **wavewin-tcl-commands**: For main waveform window operations.
- **Visualizer Tcl commands (base)**: For window chrome and general Visualizer control.
