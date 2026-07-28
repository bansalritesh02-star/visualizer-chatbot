# Skill: Time Cone Window TCL Commands (timeconeWin)

## Overview

The Time Cone Window (`timeconeWinCls`) is a subclass of `coneWinCls` and has **no `mWindowCmd` override**. Its entire TCL command interface is inherited from the Logic Cone window.

All TCL commands, argument signatures, return values, and error behavior documented in [`conewin_tcl_commands.md`](../conewin-tcl-commands/conewin_tcl_commands.md) apply identically to the Time Cone window.

These commands are invoked as sub-commands of a time cone window handle:

```tcl
<timecone_window_path> <command> [args...]
```

For example:
```tcl
.timecone find /tb/dut/clk
.timecone extendlogiclevel 10
.timecone addseltowave
```

Call `<win> help` or `<win> -help` at runtime to print the full command list.

---

## Differences from Logic Cone Window

### License Requirement

The Time Cone window requires the `qdbgadvanced` license feature at creation time (checked in `timeconeWinCls::mCreateWindow`). The window will not open if the license is unavailable.

Additionally, the Time Cone window is blocked in MCOEM mode (`is_mcoem10_mode()` / `is_mcoem25_mode()`).

### Toolbar Layout

The Time Cone window creates additional toolbars beyond those in the base Logic Cone:

- **Options toolbar** (`coneOptTB`) — mode/options controls
- **View toolbar** (`coneViewTB`) — view controls
- **Wave toolbar** (`coneTimeTB`) — waveform-related controls (hidden if no active waveform file)
- **Cone Launcher toolbar** (`conePointTB`) — flop/extend level spinboxes and drag-drop cone point widget

The Cone Launcher toolbar contains level spinboxes (`haLevelWidget`) for Flop Level, Extend Level, and Max Comb Level (layout differs between `gNewLogicCone` and legacy cone modes).

### Extend Logic Level Defaults

The Time Cone uses `TIME_CONE_EXTEND_LEVELS = {1, 5, 10, 15, 20}` as the allowed extend flop levels (versus the schematic cone's preference-driven range).

### Window ID (`VerilogTimeConeWindow`)

The Time Cone window is registered under the `VerilogTimeConeWindow` type constant, whereas the standard Logic Cone uses the cone-specific type. Commands that are type-sensitive (e.g., `showschematic`) trigger the correct associated window type.

---

## Full Command Reference

See [`conewin_tcl_commands.md`](../conewin-tcl-commands/conewin_tcl_commands.md) for the complete TCL command reference.

Command groups available in the Time Cone window (identical to Logic Cone):

| Group | Commands |
|---|---|
| Wave Window Integration | `addalltowave`, `addseleventorder`, `addsellist`, `addseltowave` |
| Find & Search | `find`, `find_multiple`, `search` |
| Selection | `select`, `selectall`, `selection`, `doubleclick`, `unhighlightall` |
| Display Modes | `autotrace`, `extendlogiclevel`, `greymode`, `shownetboundaries`, `showvalues`, `sourcesync`, `trace`, `valuetooltip` |
| View Controls | `zoomin`, `zoomout`, `zoomfull`, `zoomhighlight` |
| Source Navigation | `viewsource`, `showschematic` |
| Save | `save` |
| Minimap/Magnifier | `toggle_mm_visibility`, `toggle_mm_mode`, `toggle_mm_orientation`, `minimapstatus` |
| Compare Mode (licensed) | `comparemode` |
| Regression Only | `getproperty`, `printschematic` |
| Unimplemented | `clear`, `clearselection` |
| Base Window | `cget`, `configure`, `GetToolbars`, `InvokeMenu`, `InvokeToolbar` |
| Help | `help`, `-help` |

---

## Source Reference

- **File:** `src/hdlclient/windows/timeconeWin.cxx`
- **Class:** `timeconeWinCls` (inherits `coneWinCls`)
- **TCL command dispatch:** inherited from `coneWinCls::mWindowCmd` (line 393 of `coneWin.cxx`)
- **Window creation:** `timeconeWinCls::mCreateWindow` (line 57 of `timeconeWin.cxx`)
