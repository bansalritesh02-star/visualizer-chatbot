# Skill: Variables Window TCL Commands (varWin)

## Overview

This skill documents the TCL commands available on the Variables Window object in the HDL visualizer tool (`varWin::sVarWinCmdDef`). These commands are invoked as sub-commands of a variables window handle:

```tcl
<var_window_path> <command> [args...]
```

For example:
```tcl
.variables addwave all
.variables filter -settext clk
.variables get all
```

Call `<win> help` at runtime for a command list (provided by the VCM framework).

**Note:** `varWin` uses the VCM (`vcm::Command`) framework for command parsing, unlike the older `Tcl_GetIndexFromObj` pattern used in other windows. This means argument validation and help text are handled by the framework automatically.

---

## Command Reference

### Wave Window Integration

#### `addwave all`
Add all items in the Variables window to the Wave (waveform) window.

```tcl
<win> addwave all
```

Triggers `mAddAllToWaveFormActionPtr()->trigger()`.

---

#### `addwave selected`
Add only the currently selected items to the Wave window.

```tcl
<win> addwave selected
```

Triggers `mAddSelectedToWaveFormActionPtr()->trigger()`.

---

#### `addasmsnet`
Add MSNets containing the selected items to the active wave viewer.

```tcl
<win> addasmsnet
```

**Note:** Only registered when `ARG_LOAD_MS_WAVE` is enabled. Not present in standard builds.

---

### Selection

#### `clearselection`
Clear (deselect) all selected items in the Variables window.

```tcl
<win> clearselection
```

Calls `dVarTree->mUnselectAll()`.

---

#### `selection`
Select all items in the Variables window.

```tcl
<win> selection
```

Calls `dVarTree->mSelectAll()`.

**Note:** This selects ALL top-level signals — there is no sub-command for selecting by index. See source comment for known limitation.

---

### Filter

#### `filter`
Filter items shown in the Variables window. Options are mutually exclusive for text/clear, but filter behavior flags are independent.

```tcl
<win> filter -settext <filtertext>
<win> filter -clear
<win> filter -immediateresponse on|off
<win> filter -impliedglobs on|off
```

| Option | Description |
|---|---|
| `-settext <filtertext>` | Set the filter combo box text and apply the filter |
| `-clear` | Clear the filter combo box text |
| `-immediateresponse on\|off` | Toggle immediate-response filtering as you type (persists as preference) |
| `-impliedglobs on\|off` | Toggle implied glob matching for the filter pattern (persists as preference) |

`-settext` and `-clear` are mutually exclusive.

Boolean values accept: `on`/`off`, `1`/`0`, `true`/`false`, `yes`/`no`.

---

### Item Retrieval

#### `get all`
Return all top-level items in the Variables window as a TCL list.

```tcl
set items [<win> get all]
```

Each element is a sub-list: `{name type value}` (columns 0, 2, 1 from the tree widget).

---

#### `get selection`
Return only the currently selected top-level items as a TCL list.

```tcl
set selected [<win> get selection]
```

Same format as `get all`: each element is `{name type value}`.

---

### Show in Other Windows

#### `show drivers`
Show the selected items in the Drivers window.

```tcl
<win> show drivers
```

Calls `dVarTree->mHandleLoadDrv()`.

---

#### `show logiccone`
Show the selected items in the Logic Cone window.

```tcl
<win> show logiccone
```

Calls `dVarTree->mAddSelectedToLogicCone()`.

---

#### `show receivers`
Show the selected items in the Receivers window.

```tcl
<win> show receivers
```

Calls `dVarTree->mHandleLoadRec()`.

---

#### `show schematic`
Show the selected items in the Schematic window.

```tcl
<win> show schematic
```

Calls `dVarTree->mAddSelectedToSchematic()`.

---

#### `show timecone`
Show the selected items in the Time Cone window.

```tcl
<win> show timecone
```

Calls `dVarTree->mAddSelectedToTimeCone()`.

---

### Variable Type Visibility

#### `setshowtype on <type> [type ...]`
Enable display of the specified variable type(s) in the Variables window.

```tcl
<win> setshowtype on <type> [type ...]
```

Use `setshowtype list` to see available type names.

---

#### `setshowtype off <type> [type ...]`
Disable display of the specified variable type(s) in the Variables window.

```tcl
<win> setshowtype off <type> [type ...]
```

---

#### `setshowtype list`
List all available variable type names that can be used with `setshowtype on/off`.

```tcl
<win> setshowtype list
```

Returns a comma-separated string of type labels from `varTypeGuiLabels`.

---

### Value Annotation

#### `valueannotation on`
Enable value annotation (display of current simulation values) in the Variables window.

```tcl
<win> valueannotation on
```

Sets `mToggleValueAnnotateActionPtr()->setChecked(true)`.

---

#### `valueannotation off`
Disable value annotation in the Variables window.

```tcl
<win> valueannotation off
```

Sets `mToggleValueAnnotateActionPtr()->setChecked(false)`.

---

### Source Navigation

#### `viewdecl`
Open the source declaration for the currently selected variable in the Source window.

```tcl
<win> viewdecl
```

Calls `mGetVarTree()->mViewSelDecl()`.

---

### Window Action

#### `action`
Invoke a named action registered on this window, or list/alias actions.

```tcl
<win> action <actionname>
<win> action list
<win> action alias <action> <aliasname>
```

Delegates to `basicWindow::mWindowAction`. Arguments are passed through without VCM parsing.

---

### Base Window Commands (Delegated)

These commands are handled by the parent `basicWindow` class and work the same across all window types. They bypass VCM parsing and route directly to `basicWindow::mWindowCmd`.

| Command | Description |
|---|---|
| `cget` | Get a window configuration option value |
| `configure` | Set or query window configuration options |
| `GetToolbars` | Return the list of toolbar names for this window |
| `InvokeMenu` | Programmatically invoke a menu item by name |
| `InvokeToolbar` | Programmatically invoke a toolbar action by name |
| `InvokeAction` | Programmatically invoke an action by name |

---

## Error Handling

- All commands return `TCL_OK` on success and `TCL_ERROR` on failure.
- Argument validation and help text are provided automatically by the VCM framework.
- Boolean option values (`on|off`) also accept `1`/`0`, `true`/`false`, `yes`/`no`.

---

## Source Reference

- **File:** `src/hdlclient/windows/varWin.cxx`
- **Command registration:** `varWin::sVarWinCmdDef` (line 964)
- **Command implementations:** `varWin::mWindowCmd*` functions (lines 775–955)
