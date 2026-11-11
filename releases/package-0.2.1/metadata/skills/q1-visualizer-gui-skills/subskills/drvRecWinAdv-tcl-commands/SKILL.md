---
name: drvRecWinAdv-tcl-commands
description: >-
  Driver Records Advanced window Tcl commands for Questa/Siemens Visualizer (drvRecWinAdv).
  Use when the user asks about driver record viewing, signal fan-in analysis, 
  or advanced signal driver tracing.
---

# Driver Records Advanced Window Tcl Commands

## When to use

Apply this skill for **signal driver analysis and fan-in tracing**. This advanced window shows which signals drive other signals and traces complex driver relationships.

## Execution path

1. **Open the Driver Records window** via menu or context menu in wave window.
2. **Get window handle** or use global handler if available.
3. **Select signals** for driver analysis.
4. **Navigate driver relationships** via tree expansion and selection.
5. **Trace back to source drivers** or forward to dependent signals.

## Standard workflow

```
- [ ] Open driver records window
- [ ] Select signal(s) to analyze
- [ ] Expand driver tree
- [ ] Navigate fan-in relationships
- [ ] Identify primary drivers
- [ ] Jump to source declarations
```

## Command syntax

Driver records commands use the window handle:

```tcl
$drv filter -signal <name>
$drv filter -clear all
$drv filter -scope <path>
$drv help
```

## Quick command map

| Goal | Command |
|------|---------|
| Filter by signal | `$drv filter -signal <name>` |
| Filter by scope | `$drv filter -scope <path>` |
| Filter by module | `$drv filter -module <name>` |
| Filter by file | `$drv filter -file <filename>` |
| Filter by line | `$drv filter -line <number>` |
| Clear all filters | `$drv filter -clear all` |
| Clear specific filter | `$drv filter -clear signal\|scope\|module\|file\|line` |
| Show help | `$drv help` |

## Complete Example

```tcl
# Analysis workflow
set drv [window info -name "Driver Records"]

# Analyze drivers of specific signal
$drv filter -signal "data_out"

# Narrow to scope
$drv filter -scope "/top/dut"

# Focus on specific file
$drv filter -file "processor.v"

# Clear and start over
$drv filter -clear all
```

## Window characteristics

- **Window type**: `drvRecWinAdv`
- **Module**: `drvRecWinAdv.cxx`
- **Primary use**: Signal driver tracing and fan-in analysis (2 commands: filter, help)

For complete details, filter combinations, and integration, see [drvRecWinAdv_tcl_commands.md](drvRecWinAdv_tcl_commands.md).
