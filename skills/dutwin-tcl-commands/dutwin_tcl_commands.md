# Skill: Design/DUT Window TCL Commands (dutWin)

## Overview

This skill documents the TCL commands available on the Design/DUT Window object in the HDL visualizer tool (`dutWin::mWindowCmd`). These commands are invoked as sub-commands of a DUT window handle:

```tcl
<dut_window_path> <command> [args...]
```

For example:
```tcl
.design currscope /tb/dut
.design search -contains clk
```

Call `<win> help` to print the full command list at runtime.

---

## Command Reference

### Wave Window Integration

#### `addalltowave`
Add signals from the current scope to the Wave (waveform) window.

```tcl
<win> addalltowave              ;# Add all signals
<win> addalltowave all          ;# Add all signals
<win> addalltowave inputs       ;# Add all input ports only
<win> addalltowave outputs      ;# Add all output ports only
<win> addalltowave ports        ;# Add all ports (inputs + outputs)
```

---

### Tree Navigation

#### `collapse`
Collapse the tree item at the specified visible index. Returns `1` if collapsed, `0` if already collapsed or has no children.

```tcl
<win> collapse <index>
```

---

#### `collapseall`
Collapse all items in the Design tree.

```tcl
<win> collapseall
```

Returns `"1"` on success.

---

#### `expand`
Expand the tree item at the specified visible index. Returns `1` if expanded, `0` if already expanded or has no children.

```tcl
<win> expand <index>
```

---

#### `expandall`
Fully expand all items in the Design tree.

```tcl
<win> expandall
```

Returns `"1"` if expanded, `"0"` if the tree is not available.

---

#### `expandtoggle`
Toggle expand/collapse on the item at the specified visible index. Returns `1` if the item has children, `0` otherwise.

```tcl
<win> expandtoggle <index>
```

---

### Item Retrieval

#### `get`
Return the display text of the tree item(s) at the given index or index range.

```tcl
<win> get <index>           ;# Returns text of single item
<win> get <index1> <index2> ;# Returns text of items in range (inclusive)
```

Items are returned as a TCL list. If `index2 >= total`, it is clamped to the last valid index.

---

#### `get2`
Return the full instance path of the tree item(s) at the given index or index range.

```tcl
<win> get2 <index>            ;# Returns full path of single item
<win> get2 <index1> <index2>  ;# Returns full paths of items in range (inclusive)
```

Uses `ModuleInsGui::mGetFullInstName()` internally. Returns `TCL_ERROR` if the tree is not available.

---

#### `index`
Return the total number of visible items in the tree. Only the `end` keyword is supported.

```tcl
<win> index end
```

Returns the integer count of visible tree rows.

---

### Selection

#### `selection`
Get or set the currently selected item index.

```tcl
<win> selection               ;# Returns current selection index (empty if none)
<win> selection set <index>   ;# Set selection to specified index
```

---

### Scope Control

#### `currscope`
Get or set the current design scope (active instance).

```tcl
<win> currscope               ;# Returns full instance name of current scope
<win> currscope <scope_path>  ;# Set the current scope to the named instance
```

Returns `TCL_ERROR` if the scope name is not found in the design. Calls `hGlobalState->mSetDesignScope()` when setting.

---

### Search

#### `search`
Search the Design tree for items matching a pattern. Returns the index of the first match, or `-1` if not found. Default is case-sensitive exact match.

**Note:** Regex is NOT supported by this command.

```tcl
<win> search <pattern>
<win> search -ignorecase <pattern>
<win> search -beginswith <pattern>
<win> search -endswith <pattern>
<win> search -contains <pattern>
<win> search -- <pattern>        ;# Treat next arg as pattern even if it starts with -
```

Options (may be combined):

| Option | Description |
|---|---|
| `-ignorecase` | Case-insensitive match (default is case-sensitive) |
| `-beginswith` | Match items starting with pattern |
| `-endswith` | Match items ending with pattern |
| `-contains` | Match items containing pattern |
| `--` | End of options; next argument is the pattern |

Default (no flags): exact, case-sensitive match.

---

#### `searchGUI`
Control the search combo box in the DUT window GUI toolbar.

```tcl
<win> searchGUI setText <text>      ;# Set the text in the search combo box
<win> searchGUI enterCR             ;# Simulate pressing Enter/Return to trigger search
<win> searchGUI forward             ;# Navigate to the next search result
<win> searchGUI backward            ;# Navigate to the previous search result
<win> searchGUI setDUMode 1|0       ;# Enable (1) or disable (0) DU (Design Unit) search mode
```

---

### Filter

#### `filter`
Filter the Design tree by type and/or pattern. At least one option or a pattern must be provided.

```tcl
<win> filter [-cells on|off] [-du on|off] [-instance on|off] \
             [-packages on|off] [-regEx on|off] \
             [-rememberSettings on|off] [-show|-hide] \
             [-upf on|off] [<pattern>]
```

| Option | Description |
|---|---|
| `-cells on\|off` | Filter out (hide) cells |
| `-du on\|off` | Filter by design unit |
| `-instance on\|off` | Filter by instance name |
| `-packages on\|off` | Filter out packages |
| `-regEx on\|off` | Use regular expression for the pattern |
| `-rememberSettings on\|off` | Persist filter settings across sessions |
| `-show` | Show items matching the filter |
| `-hide` | Hide items matching the filter |
| `-upf on\|off` | Filter out UPF elements |
| `<pattern>` | Text pattern to filter on (positional, not flag-prefixed) |

Applies the filter immediately after processing all flags by calling `dFilterDlg->mFilter()`.

---

#### `filterreset`
Reset all filter options in the filter dialog to their defaults.

```tcl
<win> filterreset
```

---

### Dump / Debug

#### `dump`
Dump the Design tree contents to a file (appends if file exists).

```tcl
<win> dump <filename>
```

---

#### `dump_coverage`
Dump coverage data to a file.

```tcl
<win> dump_coverage <filename>
<win> dump_coverage -scope <scopename> <filename>
```

**Note:** Currently returns `TCL_ERROR` with the message `"CMD_DUMP_COVERAGE: need MVC implementation"` — not yet functional.

---

#### `dump_coverage_options`
Set how coverage data is dumped.

```tcl
<win> dump_coverage_options -all          ;# Dump all items
<win> dump_coverage_options -visibleonly  ;# Dump only visible items
```

Calls `dDesignTree->mSetDumpCoverageFlags()` with `0` for all, `1` for visible-only.

---

#### `set_coverage_perspective`
Set whether coverage is shown for the local scope only or recursively.

```tcl
<win> set_coverage_perspective -local      ;# Local scope only
<win> set_coverage_perspective -recursive  ;# Recursive (includes sub-scopes)
```

Updates the perspective combo box (`dPerspectiveCbBox`) in the DUT window UI.

---

### Stub / Unimplemented Commands

These commands are accepted but currently return `TCL_ERROR`:

| Command | Status |
|---|---|
| `ishidden` | Returns error: `"CMD_ISHIDDEN: need MVC implementation"` |
| `dump_coverage` | Returns error: `"CMD_DUMP_COVERAGE: need MVC implementation"` |

---

### Base Window Commands (Delegated)

These commands are handled by the parent `basicWindow` class and work the same across all window types:

| Command | Description |
|---|---|
| `action` | Invoke a window action (delegates to `basicWindow::mWindowAction`) |
| `cget` | Get a window configuration option value |
| `configure` | Set or query window configuration options |
| `GetToolbars` | Return the list of toolbar names for this window |
| `InvokeAction` | Programmatically invoke an action by name |
| `InvokeMenu` | Programmatically invoke a menu item by name |
| `InvokeToolbar` | Programmatically invoke a toolbar action by name |

---

### Help

#### `help`
Print the full command usage summary.

```tcl
<win> help
```

Calling the window with fewer than 2 arguments, or with an unrecognized command, also triggers the help text.

---

## Error Handling

- All commands return `TCL_OK` on success and `TCL_ERROR` on failure.
- When an unknown command is given, the full help text is appended to the interpreter result alongside the error.
- Calling `<win>` with fewer than 2 arguments triggers the help text automatically.
- Many commands accept `-help` or `help` as an argument to print command-specific usage.

---

## Source Reference

- **File:** `src/hdlclient/windows/dutWin.cxx`
- **Function:** `dutWin::mWindowCmd` (line 905)
- **Help strings:** `dutWin::mGetCommandsHelp` (line 887), and per-command helpers at lines 810–903
