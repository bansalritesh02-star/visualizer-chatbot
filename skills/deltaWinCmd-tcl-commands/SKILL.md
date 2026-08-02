---
name: deltaWinCmd-tcl-commands
description: >-
  Delta (Event Order) window Tcl commands for Questa/Siemens Visualizer (deltaWinCmd).
  Use when the user asks about event ordering: add signals, compare signals, save/load layouts,
  configure radix, or manage waveform delta views.
---

# Delta Window (Event Order) Tcl Commands

## When to use

Apply this skill for **event order and delta comparison** operations. Commands documented here control the delta window—a specialized waveform view showing signal transition timing and event sequences.

## Execution path

1. **Open the Delta window** via `view delta` or from Visualizer menu.
2. **Get the window handle** (global handler `gTclDelta` or window-specific handle).
3. **Add signals** to the delta view via:
   ```tcl
   gTclDelta add -radix hex /top/clk /top/reset
   gTclDelta add -recursive -radix bin *
   ```
4. **Configure and manage** the view:
   ```tcl
   gTclDelta list
   gTclDelta delete signals {0 1}
   gTclDelta save my_layout.do
   gTclDelta activate
   ```
5. **Window chrome** (dock, undock, close, state) uses dedicated MCP tools.

## Standard workflow

```
- [ ] Open delta window: view delta
- [ ] Add signals: gTclDelta add -radix hex <signals>
- [ ] Configure radix if needed: gTclDelta configure -radix bin
- [ ] List current signals: gTclDelta list
- [ ] Optionally save layout: gTclDelta save my_layout.do
- [ ] Activate window: gTclDelta activate
- [ ] Remove signals: gTclDelta delete signals {indices}
```

## Command syntax

Delta commands use the global `gTclDelta` handler or window-specific handle. Structure:

```tcl
gTclDelta <subcommand> [switches] [args...]
```

Examples:
```tcl
gTclDelta add -radix hexadecimal clk reset
gTclDelta add -recursive -depth 2 /top/dut/*
gTclDelta list
gTclDelta delete signals {0 1 2}
gTclDelta save delta_snapshot.do
gTclDelta activate
gTclDelta configure -radix binary
gTclDelta cget -radix
```

## Quick command map

| Goal | Command |
|------|---------|
| Add signals | `gTclDelta add -radix [radix] <signals>` |
| Add recursively | `gTclDelta add -recursive -depth N <pattern>` |
| List all signals | `gTclDelta list` |
| Remove signals | `gTclDelta delete signals {idx1 idx2 ...}` |
| Clear all signals | `gTclDelta delete signals all` |
| Save layout | `gTclDelta save <filename.do>` |
| Load layout | `gTclDelta load <filename.do>` |
| Activate window | `gTclDelta activate` |
| Set radix | `gTclDelta configure -radix [format]` |
| Get radix | `gTclDelta cget -radix` |
| Compare signals | `gTclDelta compare sig1 sig2` |

## Command detail

### add
- **Parameters**: `-radix [format]` `-recursive` `-depth N` `<signal_list>`
- **Radix formats**: `binary`, `octal`, `decimal`, `hexadecimal`, `unsigned`, `signed`, `twoscomplement`, `ascii`
- **Description**: Add signals to the delta window. Radix can be set per-signal or globally via `configure`.
- **Returns**: Nothing
- **Example**: `gTclDelta add -radix hexadecimal clk reset data[31:0]`

### list
- **Description**: Return list of all signals currently in the delta view with their indices.
- **Returns**: Tcl list of signals: `{0 clk} {1 reset} {2 data[31:0]}`
- **Example**: `set signals [gTclDelta list]`

### delete
- **Parameters**: `signals {idx1 idx2 ...}` | `signals all`
- **Description**: Remove signals from the delta view by index, or clear all signals.
- **Returns**: Nothing
- **Example**: `gTclDelta delete signals {0 2}` — remove signals at indices 0 and 2

### save
- **Parameters**: `<filename>`
- **Description**: Save the current delta layout (signal list, radix, configuration) to a file.
- **Returns**: Nothing
- **Example**: `gTclDelta save delta_snap_0.do`

### load
- **Parameters**: `<filename>`
- **Description**: Load a previously saved delta layout.
- **Returns**: Nothing
- **Example**: `gTclDelta load delta_snap_0.do`

### activate
- **Description**: Bring the delta window to focus and activate it.
- **Returns**: Nothing
- **Example**: `gTclDelta activate`

### configure
- **Parameters**: `-radix [format]` (global radix for all signals)
- **Description**: Set global configuration options for the delta window.
- **Returns**: Nothing
- **Example**: `gTclDelta configure -radix binary`

### cget
- **Parameters**: `-radix`
- **Description**: Query current configuration.
- **Returns**: Current value of the option
- **Example**: `set current_radix [gTclDelta cget -radix]`

### compare
- **Parameters**: `<signal1> <signal2>`
- **Description**: Highlight differences between two signals in the delta view.
- **Returns**: Comparison result (implementation-specific)
- **Example**: `gTclDelta compare /top/bus_a /top/bus_b`

## Radix Formats

The delta window supports 8 radix formats:

1. **binary**: Base-2 representation (0/1)
2. **octal**: Base-8 representation (0-7)
3. **decimal**: Base-10 representation
4. **hexadecimal**: Base-16 representation (0-F)
5. **unsigned**: Unsigned decimal interpretation
6. **signed**: Signed decimal interpretation (two's complement)
7. **twoscomplement**: Explicit two's complement representation
8. **ascii**: ASCII character interpretation (useful for string signals)

Example:
```tcl
gTclDelta add -radix binary   data_bus    # show in binary
gTclDelta add -radix hex      addr_bus    # show in hex
gTclDelta add -radix ascii    char_signal # show as ASCII
```

## Batch Operations

```tcl
# Add multiple signals with different radices
gTclDelta add -radix hex clk reset
gTclDelta add -radix binary data[7:0]
gTclDelta add -radix ascii char

# List, filter, and manipulate
set all_sigs [gTclDelta list]
puts "Total signals in delta: [llength $all_sigs]"

# Save snapshot for later
gTclDelta save checkpoint_1.do

# Clear and reload
gTclDelta delete signals all
gTclDelta load checkpoint_1.do
```

## Global Handler

The delta window uses a global Tcl handler `gTclDelta` for convenience. This allows commands without needing to store a window handle:

```tcl
# Direct use of global handler
gTclDelta add -radix hex clk
gTclDelta list
```

If a window-specific handle is available, use it similarly:

```tcl
set dw [window info -name "Delta"]
$dw add -radix hex clk
$dw list
```

## Constraints & Notes

- Maximum number of signals in delta view is implementation-dependent; typically 100+.
- Radix changes apply to new signals added after the change, unless explicitly specified per-signal.
- Save files are plain Tcl scripts and can be edited; be cautious when modifying.
- Loading a non-existent save file may cause an error; wrap in `catch`.
- Deleting a signal does not clear its waveform data; re-adding shows the same trace.

## Integration with MCP Tools

The delta window integrates with broader Visualizer automation:

- **`_get_windows`**: Retrieve delta window handle.
- **`_get_wave_values`**: Query signal values at specific times.
- **`_load_waveform`**: Load new waveform databases.

## Full Reference

For advanced patterns, edge cases, and integration examples, read [deltaWinCmd_tcl_commands.md](deltaWinCmd_tcl_commands.md).
