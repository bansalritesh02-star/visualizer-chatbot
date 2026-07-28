---
name: visualizer-tcl-commands-user
description: User-facing Tcl command reference for the Visualizer GUI (questa/ModelSim waveform viewer), excluding internal Atd:: and vis:: namespace commands. Use this agent when the user asks about Visualizer Tcl commands for scripting, automation, or GUI interaction. Covers VCM framework, user commands, base utilities, time math, menus/toolbars, FSM, preferences, and namespace commands (test::, vcm::, pref::, Visualizer::, vwm::, theme::, vxcapi::, qa::, Report::).
---

# Visualizer Tcl Command Reference (User Commands)

## VCM Framework Overview

The Visualizer Command Manager (VCM) wraps Tcl commands with structured argument/option parsing, help text, usage strings, and mode constraints.

**Key concepts:**
- `vcm::Command` — represents a command tree: top-level command → subcommands → options/arguments
- `vcm::Argument` — models options (`-delete`) and positional args (`<themeName>`) with type, default, visibility
- `CommandDefFn` — `std::function<void(vcm::Command&)>` callback defining command structure

**ArgType enum:** `NoValue`, `Int`, `Bool`, `String`, `List`

**CmdFlag enum:**
- `eShow=0x0001` — visible in help
- `eHide=0x0002` — hidden from help
- `eRequired=0x0004` — argument is required
- `eOptional=0x0008` — argument is optional
- `eHelpOnly=0x0010` — command appears only in help, not completions
- `ePassThru=0x0020` — pass arguments through unparsed

**Mode enum:**
- `eAllModes=0x0000` — works in all modes
- `eLivesim=0x0001` — live simulation only (vsim running)
- `ePostsim=0x0002` — post-simulation only (reading wave file)

**OptOrder:** `eDeclarationOrder`, `eAlphabeticOrder`

**Mutex groups** — mutually exclusive option sets. Specifying more than one in the group is an error.

**vcm::Command API:**
```
mAddSubCommand(name, fn, desc, flags)
mAddOption(name, [usageTag], desc, [type], [flags])
mAddArgument(name, usageTag, desc, [flags])         # positional
mAddListArgument(name, usageTag, desc, [flags])     # variadic list
mAddMutex(optionNameList)
mSetDescription(str)
mAddDetails(str)
mSetModes(modes)
mSetFlags(flags)
mSetOptOrder(order)
mSetCustomUsageStr(str)
mGetOption(name)
mGetArgument(name)
mGetSubCommand(name)
mGetSubCommands(includeHidden)
```

**vcm::Argument API:**
```
mGetName()          mType()
mWasSpecified()     mValue<T>()
mIsOptional()       mIsRequired()
mIsOption()         mIsListArg()
mIsVisible()
```

**VCM utility functions:**
```tcl
vcm::commands [-all]          # list all registered VCM commands
vcm::exists <cmdName>         # check if command exists in VCM
vcm::subcommands <cmdName>    # list subcommands of a command
vcm::rename <oldName> <newName>   # rename a VCM command
vcm::test                     # VCM self-test
```

---

## User Commands (Global Namespace)

These are the primary user-facing commands registered via `sCreateUserCommands`.

---

### `theme`
Manage Visualizer color themes.

**Subcommands:**
```
theme dialog                         # open theme dialog
theme list [-builtin] [-user] [-f <file>] [-o]   # list available themes
theme save [-f] <name>               # save current theme as <name>; -f overwrites
theme set <name>                     # apply named theme
theme file <name>                    # (hidden) get theme file path
```

---

### `layout`
Manage window layout presets.

**Subcommands:**
```
layout current              # return current layout name
layout delete <name>        # delete a saved layout
layout dialog               # open layout manager dialog
layout exists <name>        # return 1 if layout exists, 0 otherwise
layout load <name>          # load a saved layout
layout names                # list all saved layout names
layout save <name>          # save current layout as <name>
layout reset                # reset to default layout
layout restore <name>       # restore a layout (alias for load)
```

---

### `left`
Search left (previous) for signal transitions in the active wave window.

```
left [-falling] [-rising]
```
- `-falling` — search for falling edge only
- `-rising` — search for rising edge only
- Neither flag — search for any transition

---

### `right`
Search right (next) for signal transitions in the active wave window.

```
right [-falling] [-rising]
```
- `-falling` — search for next falling edge
- `-rising` — search for next rising edge
- Neither flag — search for any transition

---

### `delete`
Delete items from Visualizer windows.

**Subcommands:**
```
delete wave [-window <winName>] <items...>        # delete signals from wave window
delete list [-window <winName>] <items...>        # delete items from list window
delete eventorder [-window <winName>] <items...>  # delete items from eventorder window
```

---

### `session`
Save and restore Visualizer sessions.

**Subcommands:**
```
session save [-f] <file>    # save session to file; -f forces overwrite
session load <file>         # load session from file
```

---

### `q1check`
Check Questa One feature availability.

```
q1check <feature> [<feature2> ...]
```
Returns whether the listed features are licensed/available.

---

### `deal`
Manage Visualizer "deals" (feature configurations/presets).

**Subcommands:**
```
deal invoke <name>              # invoke a deal by name
deal list [-w] [-meta]          # list available deals; -w for wide output, -meta for metadata
deal alias <name> <alias> [-meta]   # create alias for a deal
```

---

### `actions`
Create and manage user-defined GUI actions (buttons/menu items with Tcl callbacks).

**Subcommands:**
```
actions list [-window <win>]
    # List all user actions; filter by window (e.g., wave)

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
    # Get action info (name, description, shortcut); -tcllist for list output

actions remove [-window <win>] [-id <id>]
    # Remove a user action

actions clear [-window <win>]
    # Clear all user actions for the window

actions export <file>
    # Export actions to a Tcl file
```

---

### `menus`
Manage custom menus in Visualizer windows.

**Subcommands:**
```
menus add [-window <win>] [-name <menuName>] [-parent <menuPath>]
          [-action <actionId>] [-separator] [-section <sectionName>] [-disable]
    # Add item/separator/section to a menu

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

### `toolbars`
Manage custom toolbars in Visualizer windows.

**Subcommands:**
```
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

### `transcribe`
Display a command in the Transcript window and execute it.

```
transcribe <command>
```

---

### `view`
Open or configure a Visualizer window.

```
view [-dock|-undock] [-dockarea <top|bottom|left|right|center>]
     [-new] [-title <title>] [-x <x>] [-y <y>] [-height <h>] [-width <w>]
     <window-type>
```
- `-dock` / `-undock` — mutually exclusive; dock or undock the window
- `-dockarea` — specify docking area: `top`, `bottom`, `left`, `right`, `center`
- `-new` — open a new instance
- `-title` — set window title
- `-x`, `-y`, `-height`, `-width` — window geometry

**Common window types:** `wave`, `list`, `source`, `transcript`, `objects`, `locals`, `memory`, `coverage`, `assertions`, `dataflow`, `schematic`, `fsm`

---

### `noview`
Hide or close Visualizer windows.

```
noview [-delete] <window-name-or-type> [<window-name-or-type> ...]
```
- `-delete` — delete the window instead of just hiding it

---

### `drivers`
Query signal drivers.

```
drivers [-source] [-type] [-active] <object_name> [<object_name> ...]
```
- `-source` — show source information
- `-type` — show driver type
- `-active` — show only active drivers

---

### `readers`
Query signal readers.

```
readers [-source] [-type] [-active] <object_name> [<object_name> ...]
```
Same option structure as `drivers`.

---

### `license`
Query licensing information.

```
license <subcommand> [args]
```

---

### `step`
Step the simulation. **Live simulation only.**

```
step [-current] [-over] [-out] [<steps-integer>]
```
- `-current` — step current delta
- `-over` — step over subprogram calls
- `-out` — step out of current subprogram
- `<steps-integer>` — number of steps (optional, default 1)

---

### `run`
Run the simulation. **Live simulation only.**

```
run [-all|-continue|-next|-init|-final] | [<time-real>[<time-units>]]
```
- `-all` — run to end
- `-continue` — continue from stopped point
- `-next` — run to next event
- `-init` — run initialization
- `-final` — run finalization
- `<time-real>[<time-units>]` — run for specified time (e.g., `100 ns`, `1 us`)
- All five options are mutually exclusive.

---

## Base/Utility Commands (`gInstallVisualizerBaseCmds`)

---

### Help & Info
```tcl
help [<command>]               # show help for command or list all commands
version                        # show Visualizer version
qtversion                      # show Qt version
tclversion                     # show Tcl version
visversion                     # show detailed Visualizer version info
openURL <url>                  # open URL in browser
```

---

### Mode/Product Queries
```tcl
QuestaOne                      # returns 1 if running as Questa One
MCOEM10                        # returns 1 if OEM10 mode
MCOEM25                        # returns 1 if OEM25 mode
Q1Name                         # returns product name for Questa One
MCOEM10Name                    # returns OEM10 product name
MCOEM25Name                    # returns OEM25 product name
HdlClientMode                  # return current HDL client mode string
```

---

### Preferences (`pref::` namespace)
```tcl
pref::setGlobalPrefix <prefix>        # set global preference prefix
pref::getvalue <key>                  # get preference value
pref::delete <key>                    # delete a preference
pref::dump [<file>]                   # dump all preferences (to file or stdout)
pref::write <key> <value>             # write a preference
pref::section <section>               # set current preference section
pref::dialog                          # open preferences dialog
pref::version                         # get preference file version
pref::reset                           # reset preferences to defaults
vislog_dir [<dir>]                    # get/set log directory
```

---

### Design Queries
```tcl
IsDesignFile <file>            # returns 1 if file is a design file
DesignFileType <file>          # returns design file type string
DesignFiles                    # list all loaded design files
diagnostics                    # show diagnostic information
memUse                         # show memory usage
visfprof [args]                # visualizer function profiler
visperf [args]                 # visualizer performance stats
```

---

### Window Management
```tcl
vwm [subcommand] [args]        # Visualizer Window Manager
vwm::restoreDockAreas          # restore dock areas to saved state
vcm [args]                     # VCM command interface
rehash                         # rehash command table
registerClientUserCmd <name> <proc>   # register external client command
setTitle <title>               # set main window title
vstate                         # get/set visualizer state
qfileinfo <file>               # get file info
noraise                        # prevent window raise on activity
```

---

### External Client Interface
```tcl
vxc [args]                     # external client command interface
vxcapi::test [args]            # test VXC API
LoadExternalClientLibrary <lib>  # load external client library
vxcCmdOn                       # enable VXC command logging
vxcCmdOff                      # disable VXC command logging
```

---

### Keyboard Shortcuts
```tcl
KeyBoardShortcuts [args]       # manage keyboard shortcuts
AvailableShortcuts             # list available shortcut slots
UpdateIconSize <size>          # update toolbar icon size
CurrentSelection               # get current selection
```

---

### Tracing & Debug
```tcl
tracedr [args]                 # trace driver changes
tracecone [args]               # trace cone of influence
getrtlfilepath <sigPath>       # get RTL file path for signal
visdebug [args]                # visualizer debug commands
visstats [args]                # visualizer statistics
set_exec_trace_dbg [0|1]       # enable/disable execution trace debug
notifier [args]                # notifier system
qa::emitReadyForInput          # emit "ready for input" signal (for QA automation)
viskill                        # kill visualizer process
```

---

### FSM Commands
```tcl
highlight_state <state>                   # highlight an FSM state
highlight_state_boundary <state>          # highlight state boundary
highlight_transition <transition>         # highlight FSM transition
load_fsm <file>                           # load FSM description file
clear_all_states                          # clear all state highlights
clear_all_state_boundaries                # clear all state boundary highlights
clear_all_transitions                     # clear all transition highlights
double_click_state <state>                # simulate double-click on state
double_click_transition <transition>      # simulate double-click on transition
zoom_state <state>                        # zoom to FSM state
zoom_transition <transition>              # zoom to FSM transition
fsm [args]                                # FSM window command
```

---

### `Visualizer::` Namespace
```tcl
Visualizer::command <cmd> [args]            # execute Visualizer internal command
Visualizer::DisableRPCCompression           # disable RPC compression
Visualizer::qsimCommand <cmd> [args]        # send command to Questa SIM
Visualizer::vsimCommand <cmd> [args]        # send command to vsim
Visualizer::unloadDesign                    # unload current design
Visualizer::mktemp [<prefix>]               # create a temp file
Visualizer::InServerCall                    # returns 1 if in server call
Visualizer::CancelServerCalls               # cancel pending server calls
Visualizer::GetAvailableCodecs              # list available media codecs
Visualizer::tok2column <token>              # convert token to column
Visualizer::column2tok <column>             # convert column to token
Visualizer::vwait <varName>                 # wait for Tcl variable (like vwait)
```

---

### Menu & Toolbar (Legacy API)
```tcl
add_menu <name> [args]                    # add menu
add_menucb <name> <callback>              # add menu with callback
add_menuitem <name> <cmd>                 # add menu item
disable_menu <name>                       # disable menu
disable_menuitem <name>                   # disable menu item
enable_menu <name>                        # enable menu
enable_menuitem <name>                    # enable menu item
change_menu_cmd <name> <cmd>              # change menu item command
add_separator                             # add menu separator
add_submenu <parent> <name>               # add submenu
add_tclscript <name> <file>               # add Tcl script as menu item
add_toolbar <name> [args]                 # add toolbar
add_toolbar_widget <name> <widget>        # add widget to toolbar
remove_toolbar <name>                     # remove toolbar
```

---

### Time Math Commands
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

Time values are strings like `"100 ns"`, `"1 us"`, `"500 ps"`. Units: `fs`, `ps`, `ns`, `us`, `ms`, `sec`.

---

### Theme Commands
```tcl
theme::set <name>              # apply theme by name
theme::get                     # get current theme name
```

---

### Report Commands
```tcl
Report::GetVisualizeLogFileDirectory          # get log file directory
Report::sTclReportGetDbFileDirectory          # get DB file directory
Report::sTclReportGetBinFileDirectory         # get binary file directory
```

---

### PA / Domain Commands
```tcl
show_in_domain_window [args]   # show signal in power-aware domain window
dump_pa_cockpit [args]         # dump PA cockpit state
```

---

### Source Browser
```tcl
vxcapi::source <file> [args]   # open source file in browser
objinfo <object>               # get object info
```

---

### Utility Commands
```tcl
vlib <library>                 # create/manage HDL library
vdel [-lib <lib>] [args]       # delete library/design units
vmap [<logical> <physical>]    # map logical library to physical
```

---

### Other Base Commands
```tcl
vxcapi::ignore_qt_message <pattern>       # suppress Qt messages matching pattern
vismsg::test [args]                       # test message system
QVCVirtual::VirtualSignalsDeleted [args]  # notify virtual signal deletion
force <signal> <value> [args]             # force signal to value
noforce <signal> [args]                   # remove force on signal
copilot_prompt <text>                     # send copilot prompt
DumpFuseWindow [args]                     # dump fuse window state
```

---

## Wave & Waveform Commands

```tcl
wave [subcommand] [args]             # main wave window command
wavefile [subcommand] [args]         # wave file management
WaveActivateNextPane                 # activate next wave pane
WaveRestoreCursors [args]            # restore cursor positions
```

---

## Simulation Control Commands

```tcl
vis_server [args]                     # visualizer server process control
coldrestart                           # cold restart simulation
compare [args]                        # compare signals/values
randomize [args]                      # randomize signals
```

---

## Cursor Commands
```tcl
getactivecursortime                   # get active cursor time
getprimarycursortime                  # get primary cursor time
getsecondarycursortime                # get secondary cursor time
validTimeSpec <spec>                  # validate time specification string
```

---

## Miscellaneous Commands
```tcl
watch [args]                          # watch/monitor signals
gouphierarchy [path]                  # go up hierarchy
timeunit [args]                       # get/set time unit display
vpt [args]                            # virtual pin tool
visconfig [args]                      # visualizer config
vccserver [args]                      # VCC server control
vccConfigure [args]                   # configure VCC
vccsend [args]                        # send VCC command
readWave_file <file>                   # read wave file
get_upf_path <hierPath> [...]          # get UPF path for hierarchy
stdproperty [args]                    # standard property query
msg [args]                            # message command
eventorder [args]                     # event ordering window
timetag [args]                        # time tag management
mti_QwaveRead_Init                    # initialize wave read
QuestaKernel::vsim_is_ok              # check if vsim process is healthy
gui_vci_src_browser_buttons [args]    # source browser button control
mti_cdbg_win32_break [args]           # Windows debug break (C debug)
```

---

## `test::` Namespace Commands (Testing/QA)

Primarily for automated testing and internal QA.

### VCM-based test commands

#### `test::signal-query`
Query wave signal data.

**Subcommands:**
```
test::signal-query wave <pixels> <start> <end> <signals-list>
    # query wave pixel data for signals between start/end time

test::signal-query value <time> <signals-list>
    # query signal values at given time
```

#### `test::GuiFeatures`
Query GUI feature availability for testing.

### Raw Tcl test commands
```tcl
test::ExitRestartContinue [args]       # test exit/restart/continue flow
test::ViewSource <file> [line]         # open source file in viewer
test::AnalogSig <args>                 # test analog signal display
test::HangServer                       # deliberately hang server (stress test)
test::NewSrcMethods [args]             # test new source methods
test::DumpHistory [file]               # dump command history
test::dumpManageCursorsDlg [args]      # dump cursor management dialog state
test::dumpWaveNoteView [args]          # dump wave note view state
test::wave_perf [args]                 # wave window performance test
test::CommStats                        # dump communication statistics
test::coldrestart                      # test cold restart
test::RestoreSessionNoReset [args]     # restore session without reset
test::vxc [args]                       # test VXC interface
test::vic [args]                       # test VIC interface
test::filetype <file>                  # detect MIME type of file
test::showInVSE [args]                 # show item in VSE window
```

---

## `vcm::` Namespace Commands (VCM Meta)

```tcl
vcm::commands [-all]
    # List all VCM-registered command names; -all includes hidden commands

vcm::exists <cmdName>
    # Returns 1 if cmdName is registered in VCM, 0 otherwise

vcm::subcommands <cmdName>
    # Returns list of subcommand names for <cmdName>

vcm::rename <oldName> <newName>
    # Rename a VCM command from <oldName> to <newName>

vcm::test [args]
    # Run VCM internal tests
```

---

## Profiler Commands

```tcl
profile [on|off|clear|report] [args]   # Tcl profiler control
capstats [args]                         # capture statistics
fprofile [args]                         # function profiler
```

---

## Usage Patterns & Tips

### Getting help on any VCM command
```tcl
<command> -help         # show help and usage
<command> -h            # short form
```

### Checking if a command exists
```tcl
vcm::exists theme       # returns 1 if "theme" is in VCM
```

### Listing all user commands
```tcl
vcm::commands           # lists all registered commands (user-visible)
vcm::commands -all      # includes hidden/internal commands
```

### Checking command subcommands
```tcl
vcm::subcommands layout     # returns: current delete dialog exists load names save reset restore
vcm::subcommands theme      # returns: dialog list save set file
```

### Time value format
Time values use the format `<real-number>[<units>]` where units are: `fs`, `ps`, `ns`, `us`, `ms`, `s`/`sec`  
Examples: `100 ns`, `1.5 us`, `500`, `10ns`

### Wave window operations
```tcl
wave add /tb/clk               # add signal to active wave window
wave zoom full                  # zoom to full view
wave cursor add                 # add cursor
left                            # jump to previous transition
right                           # jump to next transition
left -rising                    # jump to previous rising edge
right -falling                  # jump to next falling edge
```

### Window management
```tcl
view wave                       # open wave window
view wave -new                  # open additional wave window
view wave -dock -dockarea bottom  # dock wave at bottom
noview wave                     # hide wave window
noview wave -delete             # close wave window
```

### Layout management
```tcl
layout save myLayout            # save current layout
layout names                    # list saved layouts
layout load myLayout            # restore a layout
layout exists myLayout          # check if layout exists
```

### Theme management
```tcl
theme list                      # list all themes
theme list -builtin             # list built-in themes only
theme set dark                  # apply dark theme
theme save -f myTheme           # save/overwrite current as myTheme
```

### Session management
```tcl
session save mysession.do       # save session to file
session load mysession.do       # restore session from file
session save -f mysession.do    # force overwrite existing file
```

### Custom actions and menus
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

---

## Source Files

- Command registration: `src/hdlclient/fmwork/guiCmds.cxx`
- VCM framework: `src/hdlclient/core/vcm.h`, `src/hdlclient/core/vcm.cxx`
- Key initialization functions:
  - `gInitializeGuiCmds` (line ~11001) — master initializer
  - `sCreateUserCommands` (line ~10808) — user-visible global commands
  - `sCreateTestCommands` (line ~10912) — `test::` commands
  - `sCreateInternalCommands` (line ~10947) — `vcm::` meta commands
  - `gInstallVisualizerBaseCmds` (line ~10226) — base utility commands
