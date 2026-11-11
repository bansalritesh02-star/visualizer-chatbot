---
name: transcriptWin-tcl-commands
description: >-
  Transcript window Tcl commands for Questa/Siemens Visualizer (transcriptWin).
  Use when the user asks about interactive Tcl command execution, command history,
  or direct Tcl evaluation within the Visualizer.
---

# Transcript Window Tcl Commands

## When to use

Apply this skill for **interactive Tcl execution** and **command history**. The Transcript window provides a REPL (read-eval-print loop) for direct Tcl command entry and feedback.

## Execution path

1. **Open the Transcript window** via `view transcript` or menu.
2. **Get window handle** (global or window-specific).
3. **Execute Tcl commands** directly in the window.
4. **View output** and feedback from commands.
5. **Manage history** and previous commands.

## Standard workflow

```
- [ ] Open transcript window
- [ ] Execute Tcl commands directly
- [ ] View command output and feedback
- [ ] Review command history
- [ ] Debug interactive workflows
```

## Primary Usage: Interactive Tcl REPL

The Transcript window is primarily an interactive command-line interface. Type commands directly:

```tcl
# In the Transcript window, type:
set my_var 42
puts "The value is: $my_var"

# Execute Visualizer commands
wave add -radix hex clk reset
view assertion
assertion expand -all

# Run scripts
source "my_script.tcl"

# Use command history (up/down arrows)
```

## Command syntax

Programmatic control of transcript (less common):

```tcl
$tw tag configure <tagname> -foreground <color>
$tw cget -option
$tw configure -option <value>
```

## Quick command map

| Goal | Command |
|------|---------|
| Configure tag color | `$tw tag configure <tag> -foreground <color>` |
| Query config | `$tw cget <option>` |
| Set config | `$tw configure <option> <value>` |
| Get toolbars | `$tw GetToolbars` |
| Invoke menu | `$tw InvokeMenu <path>` |

## Complete Example

```tcl
# Customize appearance
set tw [window info -name "Transcript"]
$tw tag configure command -foreground blue
$tw tag configure error -foreground red
$tw tag configure result -foreground green

# Then type commands directly in the window:
# > wave add clk reset
# > view schematic
# > schematic find "cpu_inst"
```

## Window characteristics

- **Window type**: `transcriptWin`
- **Module**: `transcriptWin.cxx`
- **Primary use**: Interactive Tcl REPL and command execution (7 commands)
- **Interactive focus**: Direct command entry with history, not programmatic command stream

For complete details, best practices, and workflow patterns, see [transcriptWin_tcl_commands.md](transcriptWin_tcl_commands.md).
