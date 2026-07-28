# Skill: Logic Cone Window TCL Commands (coneWin)

## Overview

This skill documents the TCL commands available on the Logic Cone Window object in the HDL visualizer tool (`coneWinCls::mWindowCmd`). These commands are invoked as sub-commands of a cone window handle:

```tcl
<cone_window_path> <command> [args...]
```

For example:
```tcl
.cone find /tb/dut/clk
.cone extendlogiclevel 5
.cone zoomin
```

Call `<win> help` or `<win> -help` to print the full command list at runtime.

---

## Command Reference

### Wave Window Integration

#### `addalltowave`
Add all visible items in the Logic Cone window to the Wave (waveform) window.

```tcl
<win> addalltowave
```

Calls `mAddAllToWaveForm()`.

---

#### `addseleventorder`
Add the currently selected items to the Event Order window.

```tcl
<win> addseleventorder
```

Calls `mAddToEventOrder()`.

---

#### `addsellist`
Add the currently selected items to the List (compare list) window.

```tcl
<win> addsellist
```

Calls `mAddScopeToCompareList()`.

---

#### `addseltowave`
Add the currently selected items to the Wave window.

```tcl
<win> addseltowave
```

Calls `mAddToSpecificWaveWindow()`.

---

### Find & Search

#### `find`
Find and highlight a specific object in the Logic Cone window.

```tcl
<win> find <object_path>
```

Delegates to `coneViewCls::mFindCmd`.

---

#### `find_multiple`
Find and highlight multiple objects in the Logic Cone window.

```tcl
<win> find_multiple <object1> [object2 ...]
```

Returns `TCL_OK` on success, `TCL_ERROR` on failure. Delegates to `coneViewCls::mFindMultipleCmd`.

---

#### `search`
Search for a named object in the Logic Cone window. Passes the search command through to the NL widget.

```tcl
<win> search <name>
```

Returns a message string on match; `TCL_ERROR` on failure.

---

### Selection

#### `select`
Select a specific target object in the Logic Cone window.

```tcl
<win> select <target>
```

Delegates to `coneViewCls::mSelectCmd`.

---

#### `selectall`
Select all items in the Logic Cone window.

```tcl
<win> selectall [<process_pick>]
```

Sends `select_all` to the NL widget. If an additional argument is provided and the command succeeds, calls `mProcessPick(1, result)` to process the pick on the returned object.

---

#### `selection`
Get the currently selected items, or process a pick on a named object.

```tcl
<win> selection               ;# Query current selection (returns selection string)
<win> selection <object_name> ;# Process a single-click pick on the named object
```

When called with no argument, queries the NL widget's `selection` command. When called with arguments, calls `mProcessPick(1, args)`.

---

#### `doubleclick`
Simulate a double-click on the currently selected item. Queries the current selection then calls `mProcessPick` with click-count 2.

```tcl
<win> doubleclick
```

---

#### `unhighlightall`
Remove all highlights and deselect everything in the Logic Cone window.

```tcl
<win> unhighlightall
```

Calls `coneViewCls::mUnHighlightAndUnSelect()`.

---

### Display Modes

#### `autotrace`
Turn auto trace on or off in the Logic Cone window.

```tcl
<win> autotrace on|off
<win> autotrace help|-help
```

Sets the auto-trace action checked state via `mGetAutoTraceActionPtr()->setChecked()`.

---

#### `extendlogiclevel`
Get or set the extend logic level (flop expansion depth) in the Logic Cone window.

```tcl
<win> extendlogiclevel            ;# Get the current extend logic level (returns integer)
<win> extendlogiclevel <level>    ;# Set the extend logic level
<win> extendlogiclevel help|-help
```

Returns `TCL_ERROR` if more than one argument is given (other than help). The level must be an integer parseable by `Tcl_GetIntFromObj`.

---

#### `greymode`
Turn grey (greyed-out) display mode on or off for non-highlighted items.

```tcl
<win> greymode on|off
```

Delegates to `coneViewCls::mGreyModeCmd`.

---

#### `shownetboundaries`
Turn net boundary diamonds on or off in the Logic Cone window.

```tcl
<win> shownetboundaries on|off
```

Delegates to `coneViewCls::mShowNetBoundaryCmd`.

---

#### `showvalues`
Turn display of simulation values on signals on or off.

```tcl
<win> showvalues on|off
```

Delegates to `coneViewCls::mShowValuesCmd`.

---

#### `sourcesync`
Turn automatic source-code sync on single click on or off.

```tcl
<win> sourcesync on|off
```

Delegates to `coneViewCls::mSourceSyncCmd`.

---

#### `trace`
Turn trace mode on or off in the Logic Cone window.

```tcl
<win> trace on|off
```

Delegates to `coneViewCls::mTraceCmd`.

---

#### `valuetooltip`
Turn value tooltip display when hovering over signals on or off.

```tcl
<win> valuetooltip on|off
```

Delegates to `coneViewCls::mValueToolTipCmd`.

---

### View Controls

#### `zoomin`
Zoom in on the cone canvas.

```tcl
<win> zoomin
```

Calls `dNlWidget->mZoomIn()`.

---

#### `zoomout`
Zoom out on the cone canvas.

```tcl
<win> zoomout
```

Calls `dNlWidget->mZoomOut()`.

---

#### `zoomfull`
Fit the entire cone diagram to the current viewport.

```tcl
<win> zoomfull
```

Calls `dNlWidget->mZoomFit()`.

---

#### `zoomhighlight`
Zoom and center the view on highlighted items.

```tcl
<win> zoomhighlight
```

Calls `dNlWidget->mZoomAndCenter()`.

---

### Source Navigation

#### `viewsource`
Navigate and highlight the selected item in the Source Code window.

```tcl
<win> viewsource
```

Calls `coneViewCls::mHighlightInSource()`.

---

#### `showschematic`
Open (or bring to front) the Schematic window from the Logic Cone window.

```tcl
<win> showschematic
```

Triggers the `VerilogSchematicWindow` view action via `hWindowMgr`.

---

### Save

#### `save`
Save the current Logic Cone view to a file.

```tcl
<win> save <filename>
```

Passes the `save <filename>` command through to the NL widget's `mDoCommand2`. Returns `TCL_ERROR` on failure, with the error message set in the interpreter result.

---

### Minimap / Magnifier (In-Place)

These commands are only available when the in-place minimap feature is enabled (`mIsInPlaceMinimapEnabled()` returns true). All three toggle commands return `TCL_ERROR` silently if the feature is disabled.

#### `toggle_mm_visibility`
Toggle the visibility of the in-place minimap/magnifier panel.

```tcl
<win> toggle_mm_visibility
```

Calls `mToogleMagnifierMinimapVisibility()`.

---

#### `toggle_mm_mode`
Toggle between minimap mode and magnifier mode.

```tcl
<win> toggle_mm_mode
```

Calls `mToogleMagnifierMinimapMode()`.

---

#### `toggle_mm_orientation`
Toggle the splitter orientation between horizontal and vertical.

```tcl
<win> toggle_mm_orientation
```

Calls `mToogleMagnifierMinimapOrientation()`.

---

#### `minimapstatus`
Query the current state of the minimap/magnifier panel. Returns `"disabled"` if the in-place minimap feature is not enabled.

```tcl
<win> minimapstatus visibility    ;# Returns: "open" or "closed"
<win> minimapstatus orientation   ;# Returns: "vertical" or "horizontal"
<win> minimapstatus mode          ;# Returns: "minimap" or "magnifier"
<win> minimapstatus help|-help
```

Returns `"unknown"` for orientation if the splitter is not set, or for mode if the minimap object is not available.

---

### Compare Mode (License-Gated)

#### `comparemode`
Toggle compare/diff mode in the Logic Cone window.

```tcl
<win> comparemode [on|off]
```

**Note:** Only available when the comparison LFK license feature is active (`gCheckComparisonLfk()` returns true). If the license is not present, the command falls through silently. Only shown in the help text when licensed.

---

### Properties & Printing (Regression Mode Only)

These commands are no-ops (return `TCL_OK` silently) when not in regression mode (`ARG_REGRESSION` is false).

#### `getproperty`
Get a named property of the currently selected/loaded cone item.

```tcl
<win> getproperty <property_name>
```

Requires exactly one argument (`<property_name>`). Returns `TCL_ERROR` with a message if the argument count is wrong. Only functional in regression mode. Passes `property <property_name>` to the NL widget's `mDoCommand2`.

---

#### `printschematic`
Print the cone schematic to a file or output.

```tcl
<win> printschematic [args...]
```

Passes `print [args...]` to the NL widget's `mDoCommand2`. Only functional in regression mode.

---

### Unimplemented Commands

These commands are accepted but currently return `TCL_ERROR`:

| Command | Error Message |
|---|---|
| `clear` | `"not implemented"` |
| `clearselection` | `"not implemented"` |

---

### Base Window Commands (Delegated)

These commands are handled by the parent `basicWindow` class and work the same across all window types. They delegate to `basicWindow::mWindowCmd`.

| Command | Description |
|---|---|
| `cget` | Get a window configuration option value |
| `configure` | Set or query window configuration options |
| `GetToolbars` | Return the list of toolbar names for this window |
| `InvokeMenu` | Programmatically invoke a menu item by name |
| `InvokeToolbar` | Programmatically invoke a toolbar action by name |

---

### Help

#### `help` / `-help`
Print the full command usage summary.

```tcl
<win> help
<win> -help
```

Calling the window with fewer than 2 arguments, or with an unrecognized command, also triggers the help text (alongside a `TCL_ERROR`).

---

## Error Handling

- All commands return `TCL_OK` on success and `TCL_ERROR` on failure.
- When an unknown command is given, the full help text is appended to the interpreter result alongside the error.
- Calling `<win>` with fewer than 2 arguments generates the default error listing valid options.
- Minimap toggle commands return `TCL_ERROR` silently when the in-place minimap feature is disabled.

---

## Source Reference

- **File:** `src/hdlclient/windows/coneWin.cxx`
- **Function:** `coneWinCls::mWindowCmd` (line 393)
- **Help strings:** `coneWinCls::mGetCommandsHelp` (line 286), `mGetAutoTraceHelp` (line 1853), `mGetExtendLogicLevelHelp` (line 1859), `mGetMinimapStatusHelp` (line 1866)
- **Minimap status dispatch:** `coneWinCls::mMinimapStatusCmd` (line 1875)
