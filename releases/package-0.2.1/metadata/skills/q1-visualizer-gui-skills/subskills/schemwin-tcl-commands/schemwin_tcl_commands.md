# Skill: Schematic Window TCL Commands (schemWinCls)

## Overview

This skill documents the TCL commands available on the Schematic Window object in the HDL visualizer tool (`schemWinCls::mWindowCmd`). These commands are invoked as sub-commands of a schematic window handle:

```tcl
<schematic_window_path> <command> [args...]
```

For example:
```tcl
.schematic find /tb/dut/clk
.schematic zoomin
```

Call `<win> help` to print the full command list at runtime.

---

## Command Reference

### Selection & Navigation

#### `addseleventorder`
Add currently selected items to the Event Order window.

```tcl
<win> addseleventorder
```

---

#### `addseltowave`
Add currently selected items to the Wave (waveform) window.

```tcl
<win> addseltowave
```

---

#### `addsellist`
Add currently selected items to the List (compare list) window.

```tcl
<win> addsellist
```

---

#### `select`
Select a specific target object in the Schematic window.

```tcl
<win> select <target>
```

Delegates to `schemViewActiveCls::mSelectCmd`.

---

#### `selectall`
Select all items in the Schematic window.

```tcl
<win> selectall
```

Internally calls the underlying NL widget's `select_all` command.

---

#### `selection`
Get currently selected info, or process a pick for a specified object.

```tcl
# Query current selection — returns selected item(s)
<win> selection

# Process a pick on a named object (single-click behaviour)
<win> selection <object_name>
```

When called with no argument, returns the selection result string from the NL widget. When called with an argument, it processes the pick on that object.

---

#### `doubleclick`
Simulate a double-click on the currently selected item. Queries the current selection then calls `mProcessPick` with click-count 2.

```tcl
<win> doubleclick
```

---

#### `unhighlightall`
Remove all highlights and deselect everything in the Schematic window.

```tcl
<win> unhighlightall
```

---

### Find & Search

#### `find`
Find and highlight a specific object in the Schematic window.

```tcl
<win> find <object_path>
```

Delegates to `schemViewActiveCls::mFindCmd`.

---

#### `find_multiple`
Find and highlight multiple objects in the Schematic window.

```tcl
<win> find_multiple <object1> [object2 ...]
```

Returns TCL_OK on success, TCL_ERROR on failure. Delegates to `schemViewActiveCls::mFindMultipleCmd`.

---

#### `search`
Search for a named object in the Schematic window.

```tcl
<win> search <name>
```

Passes the search command through to the NL widget. Returns a message string on match.

---

### View Controls

#### `zoomin`
Zoom in on the schematic canvas.

```tcl
<win> zoomin
```

---

#### `zoomout`
Zoom out on the schematic canvas.

```tcl
<win> zoomout
```

---

#### `zoomfull`
Fit the entire schematic to the current viewport.

```tcl
<win> zoomfull
```

---

#### `zoomhighlight`
Zoom and center the view on highlighted items.

```tcl
<win> zoomhighlight
```

Internally calls `mZoomAndCenter()` on the NL widget.

---

#### `showmagnifier`
Open the magnifier view centered on the currently selected items.

```tcl
<win> showmagnifier
```

---

#### `showpanview`
Open the pan/overview view.

```tcl
<win> showpanview
```

---

#### `viewsource`
Navigate and highlight the selected item in the source code window.

```tcl
<win> viewsource
```

---

### Display Modes

#### `greymode`
Toggle grey (greyed-out) display mode for non-highlighted items.

```tcl
<win> greymode on|off
```

Delegates to `schemViewActiveCls::mGreyModeCmd`.

---

#### `showvalues`
Toggle display of simulation values on schematic signals.

```tcl
<win> showvalues on|off
```

Delegates to `schemViewActiveCls::mShowValuesCmd`.

---

#### `valuetooltip`
Toggle value tooltip display when hovering over signals.

```tcl
<win> valuetooltip on|off
```

Delegates to `schemViewActiveCls::mValueToolTipCmd`.

---

#### `sourcesync`
Toggle automatic source-code sync on single click of an item.

```tcl
<win> sourcesync on|off
```

Delegates to `schemViewActiveCls::mSourceSyncCmd`.

---

#### `trace`
Toggle trace mode (signal tracing) in the Schematic window.

```tcl
<win> trace on|off
```

Delegates to `schemViewActiveCls::mTraceCmd`.

---

#### `togglefold`
Toggle fold/unfold of a named object, or the currently selected object.

```tcl
# Toggle fold on currently selected object
<win> togglefold

# Toggle fold on a named object
<win> togglefold <name>

# Show help
<win> togglefold help
<win> togglefold -help
```

---

#### `comparemode`
Toggle compare/diff mode in the Schematic window.

```tcl
<win> comparemode [on|off]
```

**Note:** Only available when the comparison LFK license feature is active (`gCheckComparisonLfk()` returns true). Returns TCL_ERROR silently otherwise.

---

### Lock / Sync

#### `lockdut`
Lock (or unlock) the Schematic window to track the DUT (Design Under Test) selection.

```tcl
<win> lockdut on
<win> lockdut off

# Show help
<win> lockdut help
<win> lockdut -help
```

When `on`, the schematic window follows the active DUT selection. When `off`, it becomes independent.

---

### Save / Export

#### `save`
Save the current schematic view to a file in SVG format.

```tcl
<win> save <svgfilename>
```

Passes the save command through to the NL widget's `mDoCommand2`.

---

### Cone Window

#### `invokecone`
Open (or bring to front) the Logic Cone window associated with this schematic.

```tcl
set result [<win> invokecone]
# Returns "1" if cone window opened successfully, "0" otherwise
```

---

### Minimap / Magnifier (In-Place)

These commands are only available when the in-place minimap feature is enabled (controlled by the `mIsInPlaceMinimapEnabled()` flag). They return `TCL_ERROR` if called without that feature.

#### `toggle_mm_visibility`
Toggle the visibility of the in-place minimap/magnifier panel.

```tcl
<win> toggle_mm_visibility
```

---

#### `toggle_mm_mode`
Toggle between minimap mode and magnifier mode.

```tcl
<win> toggle_mm_mode
```

---

#### `toggle_mm_orientation`
Toggle the splitter orientation between vertical and horizontal.

```tcl
<win> toggle_mm_orientation
```

---

#### `minimapstatus`
Query the current state of the minimap/magnifier panel.

```tcl
<win> minimapstatus visibility    ;# Returns: "open" or "closed"
<win> minimapstatus orientation   ;# Returns: "vertical" or "horizontal"
<win> minimapstatus mode          ;# Returns: "minimap" or "magnifier"

# Help
<win> minimapstatus help
<win> minimapstatus -help
```

Returns `"disabled"` if the in-place minimap feature is not enabled.

---

### Properties & Printing (Regression Mode Only)

These commands are intended for automated regression testing. They are no-ops (return `TCL_OK` silently) when not in regression mode.

#### `getproperty`
Get a named property of the currently loaded schematic item.

```tcl
<win> getproperty <property_name>
```

Requires exactly one argument. Returns `TCL_ERROR` if argument count is wrong. Only functional in regression mode (`ARG_REGRESSION`).

---

#### `printschematic`
Print the schematic to a file or output.

```tcl
<win> printschematic [args...]
```

Passes all arguments to the NL widget's `print` command. Only functional in regression mode (`ARG_REGRESSION`).

---

### Base Window Commands (Delegated)

These commands are handled by the parent `basicWindow` class and work the same across all window types:

| Command | Description |
|---|---|
| `cget` | Get a window configuration option value |
| `configure` | Set or query window configuration options |
| `GetToolbars` | Return the list of toolbar names for this window |
| `InvokeMenu` | Programmatically invoke a menu item by name |
| `InvokeToolbar` | Programmatically invoke a toolbar action by name |

---

### Unimplemented Commands

These commands are accepted but return `"not implemented"`:

| Command | Notes |
|---|---|
| `clear` | Reserved, no-op |
| `clearselection` | Reserved, no-op |

---

### Help

#### `help`
Print the full command usage summary to the TCL result.

```tcl
<win> help
```

Equivalent to calling the window with no arguments or an unrecognized command — the help text is always appended to the error result in those cases too.

---

## Error Handling

- All commands return `TCL_OK` on success and `TCL_ERROR` on failure.
- When an unknown command is given, the full help text is appended to the interpreter result alongside the error.
- Calling `<win>` with fewer than 2 arguments triggers the help text automatically.

---

## Window Types

`schemWinCls` serves multiple window type variants. The `mWindowCmd` function is shared across all of them; some commands may behave differently depending on window type:

| Window Type Constant | Description |
|---|---|
| `VerilogSchematicWindow` | Standard Verilog/SV schematic (main schematic view) |
| `BlkDiagSchematicWindow` | Block Diagram schematic |
| `PathBrowserSchematicWindow` | Path Browser schematic |
| `UVMSchematicWindow` | UVM-specific schematic |
| `UVMConeWindow` | UVM cone view |
| `ClassSchematicWindow` | Class schematic view |
| `PowerAwareSupplyNetworkWindow` | Power-aware supply network view |

Commands that reference DUT sync (`lockdut`) or hierarchy (`go-up`) may be disabled for UVM and Class schematic types.

---

## Source Reference

- **File:** `src/hdlclient/windows/schemWin.cxx`
- **Function:** `schemWinCls::mWindowCmd` (line 742)
- **Help strings:** `schemWinCls::mGetCommandsHelp` (line 700)
