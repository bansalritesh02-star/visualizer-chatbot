---
name: contextsListWin-tcl-commands
description: >-
  Contexts List window Tcl commands for Questa/Siemens Visualizer (contextsListWin).
  Use when the user asks about context management: save/load context lists, add/remove contexts,
  display context information, or manage multi-context simulations.
---

# Contexts List Window Tcl Commands

## When to use

Apply this skill for **context navigation and management** in multi-context simulations (multi-threaded, multi-process, or multi-core).

## Execution path

1. **Open the Contexts List window** via menu or `view contexts`.
2. **Get window handle**:
   ```tcl
   set cw [window info -name "Contexts List"]
   ```
3. **Manage contexts**:
   ```tcl
   $cw add_context "/top/dut" 1000ns
   $cw save contexts_baseline.csv
   $cw dump
   $cw removeSelectedContexts
   ```

## Standard workflow

```
- [ ] Open contexts window
- [ ] Dump existing contexts: $cw dump
- [ ] Add important context bookmarks: $cw add_context <scope> <time>
- [ ] Save context list: $cw save <filename>
- [ ] Review or modify contexts
- [ ] Load baseline contexts: $cw load <filename>
- [ ] Compare with current state
```

## Command syntax

Context list commands use the window handle:

```tcl
$cw <subcommand> [arguments...]
```

## Quick command map

| Goal | Command |
|------|---------|
| Display help | `$cw help` |
| Add context bookmark | `$cw add_context <scope_path> <time>` |
| Save context list | `$cw save <filename>` |
| Load context list | `$cw load <filename>` |
| Show all contexts | `$cw dump` |
| Remove selected contexts | `$cw removeSelectedContexts` |
| Remove all contexts | `$cw removeAllContexts` |

## Command Detail

### help
Display usage information.

```tcl
$cw help
```

### add_context
Add a new context bookmark at a specific scope and time.

```tcl
$cw add_context "/top" 0ns
$cw add_context "/top/dut" 1000ns
```

**Parameters**: `<scope_path> <time_spec>`

### save
Save all contexts to a CSV file.

```tcl
$cw save "/tmp/contexts.csv"
```

**Parameters**: Output filename

### load
Load contexts from a CSV file.

```tcl
$cw load "/tmp/contexts.csv"
```

**Parameters**: CSV file path

### dump
Print all contexts to the transcript.

```tcl
$cw dump
```

### removeSelectedContexts
Remove selected contexts from the window.

```tcl
$cw removeSelectedContexts
```

### removeAllContexts
Remove all contexts from the window.

```tcl
$cw removeAllContexts
```

## Complete Example

```tcl
view contexts
set cw [window info -name "Contexts List"]

# Add bookmarks
$cw add_context "/top" 0ns
$cw add_context "/top/dut" 1000ns
$cw add_context "/top/dut" 5000ns

# Save baseline
$cw save test_baseline.csv

# View all
$cw dump

# Load for comparison
$cw load test_baseline.csv
```

## Window characteristics

- **Window type**: `contextsListWin`
- **Module**: `contextsListWin.cxx`
- **Primary use**: Multi-context simulation management (7 commands)

For complete details, examples, and integration patterns, see [contextsListWin_tcl_commands.md](contextsListWin_tcl_commands.md).
