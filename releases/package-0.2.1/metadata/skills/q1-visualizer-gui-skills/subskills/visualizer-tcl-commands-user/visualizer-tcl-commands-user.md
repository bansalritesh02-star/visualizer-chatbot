---
name: visualizer-tcl-commands-user
description: Comprehensive Tcl command reference for Visualizer GUI, covering VCM framework, window management (vwm::), command introspection (vcm::), design scope operations, and complete utility command set.
---

# Visualizer Tcl Command Reference

## Table of Contents

1. [VCM Framework Overview](#vcm-framework-overview)
2. [Design Scope & Environment](#design-scope--environment)
3. [User-Visible Commands (Global)](#user-visible-commands-global)
4. [Visualizer Window Manager (vwm::)](#visualizer-window-manager-vwm)
5. [Visualizer Command Manager (vcm::)](#visualizer-command-manager-vcm)
6. [Preferences System (pref::)](#preferences-system-pref)
7. [Base/Utility Commands](#baseutility-commands)
8. [Window Management Commands](#window-management-commands)
9. [Wave & Waveform Commands](#wave--waveform-commands)
10. [Simulation Control (step, run)](#simulation-control-step-run)
11. [Theme & Layout Management](#theme--layout-management)
12. [Actions, Menus, Toolbars](#actions-menus-toolbars)
13. [FSM & Schematic Commands](#fsm--schematic-commands)
14. [Tracing & Debug Commands](#tracing--debug-commands)
15. [Session Management](#session-management)
16. [Time Math Commands](#time-math-commands)
17. [External Client Interface (vxc::, vxcapi::)](#external-client-interface-vxc-vxcapi)
18. [Internal Commands (Atd::)](#internal-commands-atd)
19. [Utility & Other Commands](#utility--other-commands)
20. [Additional Preference & Query Commands](#additional-preference--query-commands-prefbasecxx)
21. [Find & Search Commands](#find--search-commands-qvc_findcxx)
22. [Project Management Commands](#project-management-commands-commandstcl---project-namespace)
23. [Session Write/Report Commands](#session-writereport-commands-commandstcl---write-namespace)
24. [Transcript & Environment Commands](#transcript--environment-commands-ginitializebaseguicmds)
25. [GUI Manager Commands](#gui-manager-commands-hguimgr-minittclcommands)

---

## VCM Framework Overview

The Visualizer Command Manager (VCM) is a structured command framework wrapping Tcl commands with:
- Argument/option parsing with validation
- Help text and usage strings
- Mode constraints (live simulation vs. post-sim)
- Visibility flags (show/hide from help)

**Key VCM Types:**
- `ArgType`: `NoValue`, `Int`, `Bool`, `String`, `List`
- `CmdFlag`: `eShow`, `eHide`, `eRequired`, `eOptional`, `eHelpOnly`, `ePassThru`
- `Mode`: `eAllModes`, `eLivesim`, `ePostsim`

**Using VCM Commands:**
```tcl
<command> -help                # show help
<command> -h                   # short form
```

---

## Design Scope & Environment

### **Atd::Environment** — Manage Design Scope/Hierarchy

**Query and set the current design environment/scope. Critical for changing hierarchy scope and understanding current context.**

> ⚠️ **Use the `env` alias, not `Atd::Environment`, when calling via `_execute_tcl`.**
> `Atd::Environment` may fail in MCP tool context. The short alias `env` (bare, no args) reliably returns the current scope.
> **Do NOT** use `env currscope`, `environment currscope`, or `env list scope` — these all fail.

```tcl
env                        # Get current scope (preferred, works via _execute_tcl)
Atd::Environment [<hierarchyPath>]  # Full form (use in scripts/console)
```

**Usage:**
```tcl
# Get current environment (design scope/hierarchy) — use bare "env"
env
    # Returns: current scope path (e.g., "tb_module")

# Get current environment (design scope/hierarchy)
Atd::Environment
    # Returns: current scope path (e.g., "tb_module")

# Set environment to a new scope
Atd::Environment /tb/dut/cpu_core
    # Changes active scope to this hierarchy path

# Set environment to top-level
Atd::Environment /
```

**Why Important:** Design scope determines:
- Which signals are accessible in wave operations
- Which instances are visible in source browser
- Memory window context
- Local/driver/reader context in debugging

**Related Commands:**
- `Atd::NormalizeHierPath <path>` — normalize hierarchy path format
- `Atd::DelimitHierPath <path>` — add delimiters (if needed) to path
- `get_upf_path <hierPath> [...]` — get UPF path for hierarchy

---

## User-Visible Commands (Global)

These are the primary user-facing commands in the global namespace.

### **theme** — Color Theme Management

Manage Visualizer color themes and appearance.

**Subcommands:**
```tcl
theme dialog                              # Open theme dialog
theme list [-builtin] [-user] [-f <file>] [-o]    # List themes
theme save [-f] <name>                    # Save current theme
theme set <name>                          # Apply named theme
theme file <name>                         # (hidden) Get theme file path
```

**Examples:**
```tcl
theme list                      # List all available themes
theme set dark                  # Apply dark theme
theme save -f myTheme           # Save/overwrite current theme as "myTheme"
```

---

### **layout** — Window Layout Presets

Save, load, and manage window layout configurations.

**Subcommands:**
```tcl
layout current                  # Get current layout name
layout delete <name>            # Delete a saved layout
layout dialog                   # Open layout manager dialog
layout exists <name>            # Check if layout exists (returns 1/0)
layout load <name>              # Load a saved layout
layout names                    # List all saved layout names
layout save <name>              # Save current layout as <name>
layout reset                    # Reset to default layout
layout restore <name>           # Restore a layout (alias for load)
```

**Examples:**
```tcl
layout save myLayout            # Save current window arrangement
layout names                    # List saved layouts
layout load myLayout            # Restore a layout
layout exists debug_layout      # Check if layout exists
```

---

### **left** — Search Left for Transitions

Search left (previous) for signal transitions in the active wave window.

```tcl
left [-falling] [-rising]
```

**Options:**
- `-falling` — search for falling edge only
- `-rising` — search for rising edge only
- No flags — search for any transition

---

### **right** — Search Right for Transitions

Search right (next) for signal transitions in the active wave window.

```tcl
right [-falling] [-rising]
```

Same option structure as `left`.

---

### **delete** — Delete Items

Delete items from Visualizer windows.

**Subcommands:**
```tcl
delete wave [-window <winName>] <items...>        # Delete signals from wave
delete list [-window <winName>] <items...>        # Delete from list window
delete eventorder [-window <winName>] <items...>  # Delete from eventorder
```

---

### **view** — Open/Configure Windows

Open or configure a Visualizer window with optional positioning and docking.

```tcl
view [-dock|-undock] [-dockarea <area>] [-new] [-title <title>]
     [-x <x>] [-y <y>] [-height <h>] [-width <w>] <window-type>
```

**Options:**
- `-dock` — dock the window
- `-undock` — undock the window
- `-dockarea <top|bottom|left|right|center>` — specify docking area
- `-new` — open a new instance (if supported)
- `-title <title>` — set window title
- `-x <x>`, `-y <y>` — window position
- `-height <h>`, `-width <w>` — window size

**Common window types:** `wave`, `list`, `source`, `transcript`, `objects`, `locals`, `memory`, `coverage`, `assertions`, `dataflow`, `schematic`, `fsm`

**Examples:**
```tcl
view wave                       # Open wave window
view wave -new                  # Open additional wave window
view wave -dock -dockarea bottom    # Dock at bottom
view fsm                        # Open FSM window
view schematic -dock            # Open and dock schematic
```

---

### **noview** — Hide/Close Windows

Hide or close Visualizer windows.

```tcl
noview [-delete] <window-name-or-type> [<window-name-or-type> ...]
```

**Options:**
- `-delete` — delete the window (not just hide)

---

### **drivers** — Query Signal Drivers

Query the drivers of signals.

```tcl
drivers [-source] [-type] [-active] <object_name> [<object_name> ...]
```

**Options:**
- `-source` — show source information
- `-type` — show driver type
- `-active` — show only active drivers

---

### **readers** — Query Signal Readers

Query the readers of signals. Same option structure as `drivers`.

```tcl
readers [-source] [-type] [-active] <object_name> [<object_name> ...]
```

---

### **session** — Save and Restore Sessions

Save and restore Visualizer sessions (state, windows, etc.).

**Subcommands:**
```tcl
session save [-f] <file>        # Save session to file; -f forces overwrite
session load <file>             # Load session from file
```

---

### **q1check** — Questa One Feature Availability

Check if specific Questa One features are licensed/available.

```tcl
q1check <feature> [<feature2> ...]
```

Returns 1 if feature is available, 0 otherwise.

---

### **deal** — Manage Feature Presets

Manage Visualizer "deals" (feature configurations/presets).

**Subcommands:**
```tcl
deal invoke <name>              # Invoke a deal by name
deal list [-w] [-meta]          # List available deals
deal alias <name> <alias> [-meta]   # Create alias for a deal
```

---

### **actions** — User-Defined GUI Actions

Create and manage user-defined GUI actions (toolbar buttons, menu items with Tcl callbacks).

**Subcommands:**
```tcl
actions list [-window <win>]
    # List all actions; optionally filter by window (e.g., "wave")

actions add [-window <win>] [-name <name>] [-description <desc>] [-id <id>]
            {-code <tclCode> | -variable <varName> <onVal> <offVal>}
            [-shortcut <keySeq>] [-icon <imgPath>] [-fg <color>] [-bg <color>]
            [-disable] [-displaystyle <top|left|none>]
    # Add new user action; -code or -variable required (mutually exclusive)

actions edit [-window <win>] [-id <id>] [-code <tclCode>] [-name <name>]
             [-shortcut <keySeq>] [-description <desc>] [-variable <var> <on> <off>]
             [-icon <path>] [-fg <color>] [-bg <color>] [-displaystyle <style>]
             [-enable|-disable]
    # Edit existing action

actions info [-window <win>] [-id <id>] [-tcllist]
    # Get action info

actions remove [-window <win>] [-id <id>]
    # Remove an action

actions clear [-window <win>]
    # Clear all actions for window

actions export <file>
    # Export actions to Tcl file
```

**Example:**
```tcl
actions add -window wave -id my-action -name "My Action" \
    -code {puts "Hello from action"} -shortcut "Ctrl+M"
```

---

### **menus** — Custom Menu Management

Create and manage custom menus in Visualizer windows.

**Subcommands:**
```tcl
menus add [-window <win>] [-name <menuName>] [-parent <menuPath>]
          [-action <actionId>] [-separator] [-section <sectionName>] [-disable]
    # Add item/separator/section to menu

menus edit [-window <win>] [-path <menuPath>] [-disable|-enable]
    # Enable/disable a menu path

menus remove [-window <win>] [-path <menuPath>]
    # Remove menu item

menus clear [-window <win>]
    # Clear all custom menus for window

menus export <file>
    # Export menus to Tcl file
```

---

### **toolbars** — Custom Toolbar Management

Manage custom toolbars in Visualizer windows.

**Subcommands:**
```tcl
toolbars add [-window <win>] [-name <tbName>] [-parent <tbPath>]
             [-action <actionId>] [-separator] [-label <text>]
    # Add item/separator/label to toolbar

toolbars remove [-window <win>] [-path <tbPath>]
    # Remove toolbar item

toolbars clear [-window <win>]
    # Clear all custom toolbars for window

toolbars export <file>
    # Export toolbars to Tcl file
```

---

### **transcribe** — Display and Execute Command

Display a command in the Transcript window and execute it.

```tcl
transcribe <command>
```

---

### **step** — Step Simulation

Step the simulation. **Live simulation only.**

```tcl
step [-current] [-over] [-out] [<steps-integer>]
```

**Options:**
- `-current` — step current delta
- `-over` — step over subprogram calls
- `-out` — step out of current subprogram
- `<steps-integer>` — number of steps (optional, default 1)

---

### **run** — Run Simulation

Run the simulation. **Live simulation only.**

```tcl
run [-all|-continue|-next|-init|-final] | [<time-real>[<time-units>]]
```

**Options:**
- `-all` — run to end
- `-continue` — continue from stopped point
- `-next` — run to next event
- `-init` — run initialization
- `-final` — run finalization
- `<time-real>[<time-units>]` — run for specified time (e.g., `100 ns`)
- All five options are mutually exclusive

**Examples:**
```tcl
run -all                        # Run to end
run 1 us                        # Run for 1 microsecond
run -next                       # Run to next event
```

---

## Visualizer Window Manager (vwm::)

**Namespace for window lifecycle, docking, and dock area management.**

### **vwm** — Main Window Manager Command

```tcl
vwm [subcommand] [args]
```

**Key operations:**
- Window open/close/dock/undock
- Query window state
- Dock area configuration
- Window lifecycle events

---

### **vwm::restoreDockAreas** — Restore Dock Geometry

Restore dock areas to saved state.

```tcl
vwm::restoreDockAreas
```

Useful for resetting window layout geometry when configuration becomes corrupted.

---

## Visualizer Command Manager (vcm::)

**Namespace for VCM command introspection and management. Essential for understanding available commands and querying command metadata.**

### **vcm::commands** — List VCM Commands

List all VCM-registered command names.

```tcl
vcm::commands [-all]
```

**Options:**
- `-all` — include hidden commands

**Returns:** List of all registered VCM command names

**Example:**
```tcl
vcm::commands               # List user-visible commands
vcm::commands -all          # Include internal commands
```

---

### **vcm::exists** — Check Command Exists

Check if a command is registered in VCM.

```tcl
vcm::exists <cmdName>
```

**Returns:** 1 if exists, 0 otherwise

**Example:**
```tcl
vcm::exists theme           # Returns 1
vcm::exists nonexistent     # Returns 0
```

---

### **vcm::subcommands** — List Subcommands

Get list of subcommands for a VCM command.

```tcl
vcm::subcommands <cmdName>
```

**Returns:** List of subcommand names

**Example:**
```tcl
vcm::subcommands layout     # Returns: current delete dialog exists load names save reset restore
vcm::subcommands theme      # Returns: dialog list save set file
```

---

### **vcm::rename** — Rename VCM Command

Rename a VCM command.

```tcl
vcm::rename <oldName> <newName>
```

**Use case:** Alias a command to a different name for custom scripts

---

### **vcm::test** — VCM Self-Test

Run VCM framework internal tests.

```tcl
vcm::test [args]
```

For diagnostics and debugging.

---

## Preferences System (pref::)

**Namespace for managing user preferences and settings.**

### **pref::setGlobalPrefix** — Set Preference Prefix

Set global prefix for preference keys.

```tcl
pref::setGlobalPrefix <prefix>
```

---

### **pref::getvalue** — Get Preference Value

Get a preference value by key.

```tcl
pref::getvalue <key>
```

**Returns:** Preference value or error if not found

---

### **pref::delete** — Delete Preference

Delete a preference by key.

```tcl
pref::delete <key>
```

---

### **pref::write** — Write Preference

Write/set a preference value.

```tcl
pref::write <key> <value>
```

---

### **pref::dump** — Dump All Preferences

Dump all preferences to file or stdout.

```tcl
pref::dump [<file>]
```

**Without file:** dumps to stdout
**With file:** writes to specified file

---

### **pref::section** — Set Preference Section

Set current preference section context.

```tcl
pref::section <section>
```

---

### **pref::dialog** — Open Preferences Dialog

Open the preferences/settings dialog.

```tcl
pref::dialog
```

---

### **pref::version** — Get Preference File Version

Get preference file version.

```tcl
pref::version
```

---

### **pref::reset** — Reset to Defaults

Reset all preferences to defaults.

```tcl
pref::reset
```

---

### **vislog_dir** — Get/Set Log Directory

Get or set the Visualizer log directory.

```tcl
vislog_dir [<dir>]
```

---

## Base/Utility Commands

This section covers the comprehensive set of base utility commands from `gInstallVisualizerBaseCmds()` and `gInitializeBaseGuiCmds()`.

### Help & Information

```tcl
help [<command>]               # Show help for command or list all commands
version                        # Show Visualizer version string
qtversion                      # Show Qt version
tclversion                     # Show Tcl version
visversion                     # Show detailed Visualizer version info
openURL <url>                  # Open URL in default browser
```

---

### Mode/Product Queries

```tcl
QuestaOne                      # Returns 1 if running as Questa One
MCOEM10                        # Returns 1 if OEM10 mode
MCOEM25                        # Returns 1 if OEM25 mode
Q1Name                         # Returns product name for Questa One
MCOEM10Name                    # Returns OEM10 product name
MCOEM25Name                    # Returns OEM25 product name
HdlClientMode                  # Return current HDL client mode string
```

---

### Design Queries

```tcl
IsDesignFile <file>            # Returns 1 if file is a design file
DesignFileType <file>          # Returns design file type string
DesignFiles                    # List all loaded design files
diagnostics                    # Show diagnostic information
memUse                         # Show memory usage
visfprof [args]                # Visualizer function profiler
visperf [args]                 # Visualizer performance statistics
```

---

### Window & State Management

```tcl
vwm [subcommand] [args]        # Visualizer Window Manager
vwm::restoreDockAreas          # Restore dock areas to saved state
vcm [args]                     # VCM command interface
rehash                         # Rehash command table
registerClientUserCmd <name> <proc>   # Register external client command
setTitle <title>               # Set main window title
vstate                         # Get/set visualizer state
qfileinfo <file>               # Get file info
noraise                        # Prevent window raise on activity
```

---

### External Client Interface

```tcl
vxc [args]                     # External client command interface
vxcapi::test [args]            # Test VXC API
LoadExternalClientLibrary <lib>  # Load external client library
vxcCmdOn                       # Enable VXC command logging
vxcCmdOff                      # Disable VXC command logging
vxcapi::ignore_qt_message <pattern>   # Suppress Qt messages matching pattern
```

---

### Keyboard & UI

```tcl
KeyBoardShortcuts [args]       # Manage keyboard shortcuts
AvailableShortcuts             # List available shortcut slots
UpdateIconSize <size>          # Update toolbar icon size
CurrentSelection               # Get current selection
```

---

### Tracing & Debug (Base)

```tcl
tracedr [args]                 # Trace driver changes
tracecone [args]               # Trace cone of influence
getrtlfilepath <sigPath>       # Get RTL file path for signal
visdebug [args]                # Visualizer debug commands
visstats [args]                # Visualizer statistics
set_exec_trace_dbg [0|1]       # Enable/disable execution trace debug
notifier [args]                # Notifier system
qa::emitReadyForInput          # Emit "ready for input" signal (for QA)
viskill                        # Kill visualizer process (debug)
```

---

### Legacy Menu/Toolbar API

```tcl
add_menu <name> [args]                    # Add menu
add_menucb <name> <callback>              # Add menu with checkbox callback
add_menuitem <name> <cmd>                 # Add menu item
disable_menu <name>                       # Disable menu
disable_menuitem <name>                   # Disable menu item
enable_menu <name>                        # Enable menu
enable_menuitem <name>                    # Enable menu item
change_menu_cmd <name> <cmd>              # Change menu item command
add_separator                             # Add menu separator
add_submenu <parent> <name>               # Add submenu
add_tclscript <name> <file>               # Add Tcl script as menu item
add_toolbar <name> [args]                 # Add toolbar
add_toolbar_widget <name> <widget>        # Add widget to toolbar
remove_toolbar <name>                     # Remove toolbar
```

---

## Wave & Waveform Commands

```tcl
wave [subcommand] [args]             # Main wave window command
wavefile [subcommand] [args]         # Wave file management
WaveActivateNextPane                 # Activate next wave pane
WaveRestoreCursors [args]            # Restore cursor positions
```

---

## Simulation Control (step, run)

See [User-Visible Commands](#user-visible-commands-global) section for `step` and `run` detailed documentation.

**Additional simulation commands:**

```tcl
vis_server [args]                     # Visualizer server process control
coldrestart                           # Cold restart simulation
compare [args]                        # Compare signals/values
randomize [args]                      # Randomize signals
```

---

## Theme & Layout Management

### **theme::set** — Apply Theme (Namespace Version)

```tcl
theme::set <name>
```

Apply a theme by name (namespace version).

---

### **theme::get** — Get Current Theme

```tcl
theme::get
```

Get the name of the currently applied theme.

---

## Actions, Menus, Toolbars

See [User-Visible Commands](#user-visible-commands-global) section for detailed `actions`, `menus`, and `toolbars` documentation.

---

## FSM & Schematic Commands

### FSM State/Transition Highlighting & Navigation

```tcl
highlight_state <state>                   # Highlight an FSM state
highlight_state_boundary <state>          # Highlight state boundary
highlight_transition <transition>         # Highlight FSM transition
clear_all_states                          # Clear all state highlights
clear_all_state_boundaries                # Clear all state boundary highlights
clear_all_transitions                     # Clear all transition highlights
double_click_state <state>                # Simulate double-click on state
double_click_transition <transition>      # Simulate double-click on transition
zoom_state <state>                        # Zoom to FSM state
zoom_transition <transition>              # Zoom to FSM transition
load_fsm <file>                           # Load FSM description file
fsm [args]                                # FSM window command
```

---

## Tracing & Debug Commands

```tcl
tracedr [args]                 # Trace driver changes
tracecone [args]               # Trace cone of influence
getrtlfilepath <sigPath>       # Get RTL file path for signal
visdebug [args]                # Visualizer debug commands
visstats [args]                # Visualizer statistics
set_exec_trace_dbg [0|1]       # Enable/disable execution trace debug
```

---

## Session Management

See [User-Visible Commands](#user-visible-commands-global) section for detailed `session` documentation.

---

## Time Math Commands

Time operations for simulation time calculations.

```tcl
addTime <t1> <t2>              # t1 + t2
subTime <t1> <t2>              # t1 - t2
mulTime <t1> <factor>          # t1 * factor
divTime <t1> <divisor>         # t1 / divisor
intToTime <int> <units>        # integer to time value
eqTime <t1> <t2>               # t1 == t2
neqTime <t1> <t2>              # t1 != t2
ltTime <t1> <t2>               # t1 < t2
gtTime <t1> <t2>               # t1 > t2
lteTime <t1> <t2>              # t1 <= t2
gteTime <t1> <t2>              # t1 >= t2
scaleTime <t> <scale>          # scale a time value
validTime <t>                  # check if time value is valid
```

**Time Value Format:** `<real-number>[<units>]`  
**Units:** `fs`, `ps`, `ns`, `us`, `ms`, `s` or `sec`

**Examples:**
```tcl
addTime "100 ns" "50 ns"       # Returns "150 ns"
mulTime "10 us" 2              # Returns "20 us"
ltTime "1 us" "2 us"           # Returns 1 (true)
```

---

## External Client Interface (vxc::, vxcapi::)

```tcl
vxc [args]                         # External client command interface
vxcapi::test [args]                # Test VXC API
vxcapi::source <file> [args]       # Open source file in browser
vxcapi::ignore_qt_message <pattern>    # Suppress Qt messages
LoadExternalClientLibrary <lib>    # Load external client library
vxcCmdOn                           # Enable VXC command logging
vxcCmdOff                          # Disable VXC command logging
```

---

## Internal Commands (Atd::)

These are internal commands in the `Atd::` namespace. Most are used internally, but some are essential for design scope and debug operations.

### **Atd::Environment** — Design Scope/Hierarchy Management

**See [Design Scope & Environment](#design-scope--environment) section for detailed documentation.**

```tcl
Atd::Environment [<hierarchyPath>]      # Get/set current design scope
```

---

### **Atd::AddWave** — Add Wave Signal (Internal)

```tcl
Atd::AddWave <signal> [args]
```

Internal command for adding signals to wave window.

---

### **Atd::AddList** — Add List Item (Internal)

```tcl
Atd::AddList <item> [args]
```

Internal command for adding items to list window.

---

### **Atd::AddWatch** — Add Watch Item (Internal)

```tcl
Atd::AddWatch <item> [args]
```

Internal command for adding watch items.

---

### **Atd::NormalizeHierPath** — Normalize Hierarchy Path

Normalize a hierarchy path to standard format.

```tcl
Atd::NormalizeHierPath <path>
```

---

### **Atd::DelimitHierPath** — Delimit Hierarchy Path

Add delimiters to a hierarchy path if needed.

```tcl
Atd::DelimitHierPath <path>
```

---

### **Atd::CheckDesignBinChanged** — Check Design Binary Change

Check if design binary has changed.

```tcl
Atd::CheckDesignBinChanged
```

---

### **Atd::GetSigInfo** — Get Signal Information

Get detailed information about a signal.

```tcl
Atd::GetSigInfo <signal>
```

---

### **Atd::GetWaveFile** — Get Wave File Path

Get the current wave file path.

```tcl
Atd::GetWaveFile
```

---

### **Atd::IsVsimStarted** — Check Vsim Status

Check if vsim is running.

```tcl
Atd::IsVsimStarted
```

---

### **Atd::LoadCFiles** — Load C Files

Load C source files (for debugging).

```tcl
Atd::LoadCFiles <file1> [<file2> ...]
```

---

### **Atd::chdir** — Change Directory

Change Visualizer working directory.

```tcl
Atd::chdir <path>
```

---

### **Atd::Radix** — Query/Set Signal Radix

Query or set signal radix (binary, hex, decimal, etc.).

```tcl
Atd::Radix <signal> [<radix>]
```

---

### **Atd::RefreshAssertionWin** — Refresh Assertion Window

Refresh the assertion window display.

```tcl
Atd::RefreshAssertionWin
```

---

### **Atd::FindQuestaSim** — Locate Questa SIM

Find Questa SIM installation.

```tcl
Atd::FindQuestaSim
```

---

### **Atd::GetGDBFilePath** — Get GDB File Path

Get GDB file path (for C debugging).

```tcl
Atd::GetGDBFilePath
```

---

### **Atd::GetVsimPID** — Get Vsim Process ID

Get the PID of the vsim process.

```tcl
Atd::GetVsimPID
```

---

### **Atd::GetNormalizedFilePath** — Normalize File Path

Normalize a file path.

```tcl
Atd::GetNormalizedFilePath <path>
```

---

### **Atd::NotifySimStop** — Notify Simulation Stop

Notify that simulation has stopped (internal use).

```tcl
Atd::NotifySimStop
```

---

### **Atd::EnableUserInteraction** — Enable/Disable Interaction

Enable or disable user interaction.

```tcl
Atd::EnableUserInteraction [0|1]
```

---

### **Atd::InLiveSimRestart** — Check Live Sim Restart State

Check if in live simulation restart.

```tcl
Atd::InLiveSimRestart
```

---

### **Atd::LoadDPICFiles** — Load DPI-C Files

Load DPI-C files.

```tcl
Atd::LoadDPICFiles <file1> [<file2> ...]
```

---

### **Atd::LoadNewWaveFormFile** — Load Wave File

Load a waveform file.

```tcl
Atd::LoadNewWaveFormFile <file>
```

---

### **Atd::LoadSystemCHierarchy** — Load SystemC Hierarchy

Load SystemC hierarchy information.

```tcl
Atd::LoadSystemCHierarchy
```

---

### **Atd::MemoryChanged** — Notify Memory Change

Notify that memory has changed.

```tcl
Atd::MemoryChanged
```

---

### **Atd::PathbrowserAdd** — Add Signal to Path Browser

Add a signal to the path browser.

```tcl
Atd::PathbrowserAdd <signal> [args]
```

---

### **Atd::RadixGetCustomNames** — Get Custom Radix Names

Get custom radix names.

```tcl
Atd::RadixGetCustomNames
```

---

### **Atd::ValueChanged** — Notify Value Change

Notify that a value has changed.

```tcl
Atd::ValueChanged
```

---

### **Atd::UpdateAfterRun** — Update After Simulation Run

Update UI after simulation run.

```tcl
Atd::UpdateAfterRun
```

---

### **Atd::SetSourceVSync** — Set Source V-Sync

Set source vertical sync.

```tcl
Atd::SetSourceVSync
```

---

### **Atd::SynchronizeBreakpoints** — Sync Breakpoints

Synchronize breakpoints.

```tcl
Atd::SynchronizeBreakpoints
```

---

### **Atd::SetSimTime** — Set Simulation Time

Set current simulation time.

```tcl
Atd::SetSimTime <time>
```

---

### **Atd::SetSimState** — Set Simulation State

Set simulation state (running, stopped, etc.).

```tcl
Atd::SetSimState <state>
```

---

### **Atd::SetCurExecLine** — Set Current Execution Line

Set current execution line (for C debugging).

```tcl
Atd::SetCurExecLine <file> <line>
```

---

### **Atd::SetCdebugState** — Set C Debug State

Set C debugger state.

```tcl
Atd::SetCdebugState <state>
```

---

### **Atd::CdbgState** — C Debug State Query

Query C debugger state.

```tcl
Atd::CdbgState
```

---

### **Atd::CdbgGetHardwarePlatform** — Get Hardware Platform

Get C debug hardware platform info.

```tcl
Atd::CdbgGetHardwarePlatform
```

---

### **Atd::ToggleDebugComm2** — Toggle Debug Communication

Toggle debug communication (internal use).

```tcl
Atd::ToggleDebugComm2
```

---

### **Atd::AddAtv** — Add ATV (Internal)

```tcl
Atd::AddAtv <item> [args]
```

---

### **Atd::AtvTimelist** — ATV Timelist (Internal)

```tcl
Atd::AtvTimelist <args>
```

---

### **Atd::AddButton** — Add Button (Internal)

```tcl
Atd::AddButton <args>
```

---

### **Atd::FlushQueue** — Flush Command Queue

Flush the command queue.

```tcl
Atd::FlushQueue
```

---

### **Atd::helpForFind** — Help for Find Command

Get help for the find command.

```tcl
Atd::helpForFind
```

---

## Utility & Other Commands

### Cursor Commands

```tcl
getactivecursortime                   # Get active cursor time
getprimarycursortime                  # Get primary cursor time
getsecondarycursortime                # Get secondary cursor time
validTimeSpec <spec>                  # Validate time specification string
```

---

### Miscellaneous Commands

```tcl
watch [args]                          # Watch/monitor signals
gouphierarchy [path]                  # Go up hierarchy
timeunit [args]                       # Get/set time unit display
vpt [args]                            # Virtual pin tool
visconfig [args]                      # Visualizer config
vccserver [args]                      # VCC server control
vccConfigure [args]                   # Configure VCC
vccsend [args]                        # Send VCC command
readWave_file <file>                   # Read wave file
get_upf_path <hierPath> [...]          # Get UPF path for hierarchy
stdproperty [args]                    # Standard property query
msg [args]                            # Message command
eventorder [args]                     # Event ordering window
timetag [args]                        # Time tag management
mti_QwaveRead_Init                    # Initialize wave read
QuestaKernel::vsim_is_ok              # Check if vsim process is healthy
gui_vci_src_browser_buttons [args]    # Source browser button control
mti_cdbg_win32_break [args]           # Windows debug break (C debug)
```

---

### Library & Map Commands

```tcl
vlib <library>                        # Create/manage HDL library
vdel [-lib <lib>] [args]              # Delete library/design units
vmap [<logical> <physical>]           # Map logical library to physical
```

---

### Power-Aware / Domain Commands

```tcl
show_in_domain_window [args]          # Show signal in power-aware domain window
dump_pa_cockpit [args]                # Dump PA cockpit state
```

---

### Source Browser Commands

```tcl
vxcapi::source <file> [args]          # Open source file in browser
objinfo <object>                      # Get object information
```

---

### Visualizer:: Namespace Commands

```tcl
Visualizer::command <cmd> [args]      # Execute Visualizer internal command
Visualizer::DisableRPCCompression     # Disable RPC compression
Visualizer::qsimCommand <cmd> [args]  # Send command to Questa SIM
Visualizer::vsimCommand <cmd> [args]  # Send command to vsim
Visualizer::unloadDesign              # Unload current design
Visualizer::mktemp [<prefix>]         # Create a temp file
Visualizer::InServerCall              # Returns 1 if in server call
Visualizer::CancelServerCalls         # Cancel pending server calls
Visualizer::GetAvailableCodecs        # List available media codecs
Visualizer::tok2column <token>        # Convert token to column
Visualizer::column2tok <column>       # Convert column to token
Visualizer::vwait <varName>           # Wait for Tcl variable (like vwait)
```

---

### Report:: Namespace Commands

```tcl
Report::GetVisualizeLogFileDirectory   # Get log file directory
Report::sTclReportGetDbFileDirectory   # Get DB file directory
Report::sTclReportGetBinFileDirectory  # Get binary file directory
```

---

### Virtual Signal Commands

```tcl
QVCVirtual::VirtualSignalsDeleted [args]   # Notify virtual signal deletion
```

---

### Force/Noforce Commands

```tcl
force <signal> <value> [args]         # Force signal to value
noforce <signal> [args]               # Remove force on signal
```

---

### Profiler Commands

```tcl
profile [on|off|clear|report] [args]  # Tcl profiler control
capstats [args]                        # Capture statistics
fprofile [args]                        # Function profiler
```

---

### Message & Copilot

```tcl
copilot_prompt <text>                 # Send copilot prompt
DumpFuseWindow [args]                 # Dump fuse window state
vismsg::test [args]                   # Test message system
```

---

## Usage Patterns & Tips

### Getting Help on Any VCM Command

```tcl
<command> -help                 # Show detailed help and usage
<command> -h                    # Short form
```

### Checking Command Availability

```tcl
vcm::exists theme              # Returns 1 if "theme" is registered
help                           # List all available commands
```

### Listing Subcommands

```tcl
vcm::subcommands layout        # Returns: current delete dialog exists load names save reset restore
```

### Wave Window Operations

```tcl
wave add /tb/clk               # Add signal to active wave window
wave zoom full                 # Zoom to full view
wave cursor add                # Add cursor
left                           # Jump to previous transition
right                          # Jump to next transition
left -rising                   # Jump to previous rising edge
right -falling                 # Jump to next falling edge
```

### Window Management Examples

```tcl
view wave                      # Open wave window
view wave -new                 # Open additional wave window
view wave -dock -dockarea bottom    # Dock wave at bottom
noview wave                    # Hide wave window
noview wave -delete            # Close and delete wave window
```

### Layout Examples

```tcl
layout save myLayout           # Save current window arrangement
layout names                   # List saved layouts
layout load myLayout           # Restore a layout
layout exists myLayout         # Check if layout exists
layout reset                   # Reset to default layout
```

### Theme Examples

```tcl
theme list                     # List all available themes
theme list -builtin            # List built-in themes only
theme set dark                 # Apply dark theme
theme save -f myTheme          # Save/overwrite current as myTheme
theme set myTheme              # Apply custom theme
```

### Session Management Examples

```tcl
session save mysession.do      # Save session to file
session load mysession.do      # Restore session from file
session save -f mysession.do   # Force overwrite existing file
```

### Custom Actions Examples

```tcl
# Add a toolbar button to the wave window
actions add -window wave -id my-action -name "My Action" \
    -code {puts "Hello from action"} -shortcut "Ctrl+M"

# Add it to the wave menu
menus add -window wave -name "My Action" -action my-action

# Add it to the wave toolbar
toolbars add -window wave -action my-action

# Export to file for reuse
actions export my_actions.tcl
menus export my_menus.tcl
```

### Design Scope Examples

```tcl
# Get current scope
Atd::Environment

# Change to a specific instance
Atd::Environment /tb/dut/cpu

# Change to top-level
Atd::Environment /

# Normalize a path
Atd::NormalizeHierPath "tb.dut.alu"
```

### Time Math Examples

```tcl
addTime "100 ns" "50 ns"        # Returns "150 ns"
subTime "1 us" "200 ns"         # Returns "800 ns"
mulTime "10 us" 5               # Returns "50 us"
divTime "100 ns" 4              # Returns "25 ns"
scaleTime "100 ns" 1000         # Returns "100 us"
ltTime "1 us" "2 us"            # Returns 1 (true)
validTime "100 ns"              # Returns 1 (valid)
```

### Simulation Control Examples

```tcl
run -all                        # Run to end of simulation
run 1 us                        # Run for 1 microsecond
run -next                       # Run to next event
step                            # Single step
step 10                         # Step 10 times
step -over                      # Step over subprogram calls
step -out                       # Step out of current subprogram
```

### Command Introspection Examples

```tcl
vcm::commands                   # List all user-visible commands
vcm::commands -all              # Include hidden commands
vcm::exists theme               # Check if command exists
vcm::subcommands view           # Get list of view subcommands
vcm::subcommands session        # Get list of session subcommands
```

---

## Additional Preference & Query Commands (prefBase.cxx)

This section covers additional preference-related and design query commands from `prefBase.cxx`.

### **pref::set, pref::change, pref::create** — Set/Modify Preferences

```tcl
pref::set <key> <value>        # Set preference value
pref::change <key> <value>     # Change existing preference
pref::create <key> <value>     # Create new preference
```

These are alternative methods for preference manipulation beyond `pref::write`.

---

### **Design State Queries**

```tcl
DesignLoaded                   # Check if design is loaded (returns 1/0)
IsCoverageMode                 # Check if in coverage mode (returns 1/0)
IsMultiDieMode                 # Check if in multi-die mode (returns 1/0)
Visualizer::IsNewLogicCone     # Check if new logic cone feature available
```

**Usage:**
```tcl
# Check if a design is loaded
if {[DesignLoaded]} {
    # Design is loaded, safe to proceed
}

# Check coverage mode
if {[IsCoverageMode]} {
    # In coverage analysis mode
}
```

---

## Find & Search Commands (QVC_Find.cxx)

This section covers find and search commands from `QVC_Find.cxx`.

### **QVC_Find:: Namespace Commands**

Query and find operations for design connectivity and hierarchy.

```tcl
QVC_Find::FindConnections <object> [args]   # Find signal/port connections
QVC_Find::FindInstances <pattern> [args]    # Find design instances by pattern
QVC_Find::FindBlocks <pattern> [args]       # Find design blocks by pattern
QVC_Find::FindSignals <pattern> [args]      # Find signals by pattern or path
```

**Usage:**
```tcl
# Find all instances matching pattern
QVC_Find::FindInstances "cpu*"

# Find all signals in a specific hierarchy
QVC_Find::FindSignals "/tb/dut/*"

# Find connections to a signal
QVC_Find::FindConnections "/tb/clk"
```

---

## Project Management Commands (commands.tcl - project:: namespace)

This section covers project management commands from the TCL commands.tcl file in tkgui.

### **project::_env** — Get Current Project Environment

**Critical for design scope operations in project context.**

```tcl
project::_env
```

Returns the name of the currently loaded project. Important for design scope context when working with projects.

**Usage:**
```tcl
# Get current project name
set proj_name [project::_env]

# Check if a project is loaded
if {[project::_env] ne ""} {
    # Project is loaded
}
```

---

### **Project Management Commands**

```tcl
project::new <homedir> <name> [defaultlibrary] [initalini] [reference]
    # Create new project

project::delete <mpf>          # Delete a project
project::_open <mpf>           # Open a project file
project::_close                # Close current project
project::filenames             # Get list of project files

project::addfile <filename> [file_type] [folder]
    # Add file to project

project::removefile <filename> # Remove file from project
project::addfolder <foldername> [folderparent]
    # Add folder to project
```

---

### **Project Build & Compile Commands**

```tcl
project::compileall [args]     # Compile all project files
project::compileoutofdate [args]   # Compile only out-of-date files
project::calculateorder        # Calculate compilation order
project::compileorder          # Get compilation order
project::history               # Get project history
```

---

### **Project Simulation Commands**

```tcl
project::currentsim [simName]  # Get/set current simulation
project::simargs [simName]     # Get simulation arguments
project::startsim <simName>    # Start a simulation
```

**Usage:**
```tcl
# Get current simulation
set sim [project::currentsim]

# Get sim arguments
set args [project::simargs $sim]

# Start a specific simulation
project::startsim "mysim"
```

---

## Session Write/Report Commands (commands.tcl - write:: namespace)

This section covers session recording and report generation commands from the TCL commands.tcl file.

### **write:: Namespace — Session & Report Export**

Commands for saving and exporting session state and analysis results.

```tcl
write::transcript [filename]   # Export transcript to file
write::preferences [filename]  # Export preferences to file
write::wave [filename]         # Export waveform data to file
write::source [filename]       # Export source information
write::timing [filename]       # Export timing analysis
write::report [args]           # Generate analysis report
write::newreport [args]        # Generate new-format report
```

---

### **write::_format:: Namespace — Output Formatting**

Control output format for various export operations.

```tcl
write::_format::wave [args]    # Wave format options
write::_format::memory [args]  # Memory data format
write::_format::analysis [args]    # Analysis format
write::_format::breakpoints [filename]     # Breakpoint list format
write::_format::watch [filename]           # Watch window format
write::_format::assertions [filename]      # Assertion format
write::_format::coverdirective [filename]  # Coverage directive format
write::_format::testbrowser [args]         # Test browser format
write::_format::restart [args]             # Restart script format
write::_format::_list [args]               # List format
write::_format::export_column_layout [filename]    # Column layout format
```

**Usage:**
```tcl
# Export wave data with formatting
write::_format::wave -format csv

# Export preferences
write::preferences "mysession_prefs.txt"

# Export transcript
write::transcript "session_transcript.log"

# Generate report
write::report -type coverage -file coverage.txt
```

---

## Advanced Session Recording Commands

```tcl
write::cell_report [args]      # Export cell analysis report
write::tssi [args]             # Export TSSI format data
write::_list [args]            # Export list format data
write::_unknown_ [args]        # Handle unknown write commands
```

---

## Transcript & Environment Commands (gInitializeBaseGuiCmds)

This section covers commands from the `gInitializeBaseGuiCmds()` initialization function, which includes transcript management, environment variables, and UI state commands.

### **Transcript Commands**

Extended transcript and interactive command management.

```tcl
transcribex <command>          # Extended transcribe command
Transcript::prompt             # Get transcript prompt string
Transcript::promptOn           # Enable transcript prompt display
Transcript::promptOff          # Disable transcript prompt display
Transcript::clear              # Clear all transcript content
```

**Usage:**
```tcl
Transcript::clear              # Clear the transcript window
Transcript::promptOff          # Disable the >> prompt in transcript
```

---

### **Environment & Expansion Commands**

Critical for design scope and variable expansion.

```tcl
ExpandEnvVariables <string>    # Expand environment variables in string
ExpandDashFileSwitch <args>    # Expand file switch arguments (QuestaSim)
AskForStdin [<prompt>]         # Request standard input from user
```

**Usage:**
```tcl
# Expand environment variables
ExpandEnvVariables "$VSIM_ROOT/lib"
    # Expands ${HOME}, ${VSIM_ROOT}, etc. to actual paths

# Important for design scope: Can be combined with Atd::Environment
set scope [ExpandEnvVariables $env_scope]
Atd::Environment $scope
```

---

### **File & Project Commands**

File and project lifecycle management.

```tcl
CommandCompleteFile <file>     # Check if command file is complete
DoFilePrepare <file>           # Prepare .do file for execution
DoFileComplete <dofile>        # Mark .do file execution as complete
LogFileName                    # Get current log file name
ExpandDashFileSwitch <switch>  # Expand -f style file arguments
GetPrimaryDesignUnits          # Get primary design units list
```

**Usage:**
```tcl
# Prepare a do file
DoFilePrepare "mysim.do"
# ... execute do file ...
DoFileComplete "mysim.do"
```

---

### **Perspective & Mode Commands**

Perspective and simulator mode queries.

```tcl
get_perspective_name           # Get current perspective name
LiveSimulation                 # Check if in live simulation mode
Misc::RunningAsRegression      # Check if running as regression
EditingEnabled                 # Check if editing is enabled
```

**Usage:**
```tcl
# Check if we're in live simulation
if {[LiveSimulation]} {
    run 100 ns
}
```

---

### **Configuration & State Commands**

UI state and configuration management.

```tcl
CheckCmdLineArg <arg>          # Check if command line argument was used
IconState [<state>]            # Get/set icon state
IconSize [<size>]              # Get/set icon size
updateProgressBar <percent>    # Update progress bar
ObfuscateDataMethod <value>    # Obfuscate data for security
```

**Usage:**
```tcl
# Update progress bar (for long operations)
updateProgressBar 50            # Show 50% progress

# Get current icon size
set size [IconSize]
```

---

### **File Path Commands**

File path and configuration queries.

```tcl
INIFilePathname                # Get INI configuration file path
DefaultINIFilePathname         # Get default INI file path
IsLibrary <path>               # Check if path is a library
AssociateFileType <type>       # Associate file type with tool
ExitOnLoadFailure [0|1]        # Enable/disable exit on load failure
```

**Usage:**
```tcl
# Get configuration file paths
set ini_path [INIFilePathname]
set default_ini [DefaultINIFilePathname]
```

---

### **Event Processing & Source**

Event loop and source code access.

```tcl
process_events                 # Process pending Tcl/GUI events
src <file> [args]              # Open source file viewer
Visualizer::set_log_file <file>  # Set Visualizer log file
Visualizer::SetupBusyCursorTimer # Setup busy cursor timer
```

**Usage:**
```tcl
# Process pending events during long operations
process_events

# Open source file in viewer
src /path/to/file.vhdl
```

---

### **QA & Debug Commands**

Testing and quality assurance commands.

```tcl
visqa::print_classes_tree      # Print class hierarchy tree (QA)
```

---

## GUI Manager Commands (hGuiMgr->mInitTclCommands)

This section covers commands initialized by the GUI Manager in `guiMgr.cxx`.

### **Message & Debug Commands**

```tcl
mti_message <args>             # MTI message system and routing
QObject::debug [<objectId>]    # QObject debug information
clientUndefined [<context>]    # Handle undefined client state
```

These are low-level commands used internally for message passing, RPC communication, and debugging. The GUI Manager also initializes:

```tcl
# RPC Framework (via mti_RPC_Init)
# Handles remote procedure calls between Visualizer and simulation kernel
```

---

## Command Reference by Source

- **User Commands**: `sCreateUserCommands()` in `guiCmds.cxx` (20+ commands)
- **Base Utility Commands**: `gInstallVisualizerBaseCmds()` in `guiCmds.cxx` (100+ commands)
- **Transcript & Environment**: `gInitializeBaseGuiCmds()` in `guiCmds.cxx` (40+ commands)
- **Internal Atd:: Commands**: `sCreateAtdCommands()` in `guiCmds.cxx` (25+ commands)
- **VCM Framework Commands**: `sCreateInternalCommands()` in `guiCmds.cxx` (5 commands)
- **GUI Manager Commands**: `hGuiMgr->mInitTclCommands()` in `guiMgr.cxx` (3+ commands)
- **Preference & Query Commands**: `prefBase.cxx` (7 commands)
- **Find & Search Commands**: `QVC_Find.cxx` (4 commands)
- **Project Management Commands**: `commands.tcl` - `project::` namespace (17+ commands)
- **Session Write/Report Commands**: `commands.tcl` - `write::` namespace (22+ commands)

---

## Command Statistics & Coverage

**Complete coverage of all specified initialization functions PLUS additional TCL command files:**

**C++ Command Initialization Functions:**
- **User Commands** (`sCreateUserCommands`): 20+ commands
- **Base Utility** (`gInstallVisualizerBaseCmds`): 100+ commands
- **Transcript & Environment** (`gInitializeBaseGuiCmds`): 40+ commands
- **Internal Atd::Commands** (`sCreateAtdCommands`): 25+ commands
- **VCM Framework** (`sCreateInternalCommands`): 5 commands
- **GUI Manager** (`hGuiMgr->mInitTclCommands`): 3+ commands
- **Preference & Query** (`prefBase.cxx`): 7 additional commands
- **Find & Search** (`QVC_Find.cxx`): 4 additional commands

**TCL Command Files (commands.tcl):**
- **Project Management** (`project::` namespace): 17+ commands
- **Session Write/Report** (`write::` namespace): 22+ commands

**Total Documented**: 240+ commands across 18 namespaces

**New Additions Include:**
- ✓ project::_env — Critical for design scope in project context
- ✓ QVC_Find:: — Signal and hierarchy search commands
- ✓ write:: — Session export and reporting
- ✓ pref::set, pref::change, pref::create — Alternative preference methods
- ✓ DesignLoaded, IsCoverageMode, IsMultiDieMode — Design state queries



---

## Quick Reference: Most Important Commands

| Purpose | Command | Usage |
|---------|---------|-------|
| **Query current design scope** | `env` (alias) or `Atd::Environment` | `env` ← preferred via _execute_tcl |
| **Change design scope** | `Atd::Environment <path>` | `Atd::Environment /tb/dut` |
| **List all commands** | `vcm::commands` | `vcm::commands` |
| **Check if command exists** | `vcm::exists <name>` | `vcm::exists theme` |
| **Get subcommands** | `vcm::subcommands <cmd>` | `vcm::subcommands layout` |
| **Open wave window** | `view` | `view wave` |
| **Open preferences** | `pref::dialog` | `pref::dialog` |
| **Save session** | `session save` | `session save my.do` |
| **Restore session** | `session load` | `session load my.do` |
| **Run simulation** | `run` | `run 1 us` |
| **Step simulation** | `step` | `step 10` |
| **Save layout** | `layout save` | `layout save myLayout` |
| **Load layout** | `layout load` | `layout load myLayout` |
| **Add action** | `actions add` | `actions add -window wave -id act1 ...` |

---

## Helpful Tips

1. **Always start with `vcm::commands`** to see all available commands in your Visualizer version
2. **Use `-help` flag** on any VCM command to get detailed help: `theme -help`
3. **Design scope matters**: Use bare `env` (via `_execute_tcl`) to query current scope; use `Atd::Environment <path>` to change scope
4. **Test in Transcript**: Before automating complex scripts, test commands in the Transcript window
5. **Combine time math** for flexible simulation stepping: `run [addTime [getactivecursortime] "1 us"]`
6. **Session save/load** is powerful: Save different debug configurations as sessions for quick switching
7. **Window layouts** can be scripted: Save a layout, edit the Tcl, and load programmatically
8. **vwm:: commands** manage window state; use after major layout changes if windows become unresponsive

---

## See Also

- Visualizer user manual for GUI feature details
- VCM framework documentation for command structure details
- Questa/ModelSim documentation for simulation control
- TCL documentation for general scripting
