# Contexts List Window Tcl Command Reference

## Overview

The Contexts List window displays and manages multiple execution contexts in multi-context simulations. Commands enable saving/loading context lists, adding/removing contexts, and exporting context data for analysis.

**Window type**: `contextsListWin`  
**Module**: `contextsListWin.cxx`

## When to Use

This window is essential for:
- **Multi-threaded simulations**: Navigate between different threads
- **Multi-process simulations**: Manage parallel execution streams
- **Context switching**: Focus on specific execution contexts
- **Context persistence**: Save and load context configurations

## Complete Command Reference

All 7 contexts window commands:

```
help                    save                    load                    dump
add_context             removeSelectedContexts  removeAllContexts
```

## Command Detail

### help
Display usage information for all commands.

```tcl
$cw help
# Output:
# Usage:
#     win help                              | Provide usage information.
#     win save   <filename>                 | Save all contexts in the given file.
#     win load   <filename>                 | Load all contexts from the given file.
#     win dump                              | Print all contexts in transcript.
#     win add_context <design_scope> <time> | Add context with the given design scope and time.
#     win removeSelectedContexts            | Remove selected contexts in the window.
#     win removeAllContexts                 | Remove all contexts in the window.
```

**Returns**: Help text displayed in transcript

### save
Save all contexts to a CSV file for later reuse or analysis.

```tcl
$cw save "/tmp/contexts_snapshot.csv"
$cw save "my_contexts.csv"
```

The CSV file format preserves all context data:
- Context ID
- Design scope path
- Simulation time
- Context state
- Other metadata

**Parameters**: File path (absolute or relative)  
**Returns**: Nothing  
**Side effects**: Creates/overwrites CSV file

### load
Load previously saved contexts from a CSV file.

```tcl
$cw load "/tmp/contexts_snapshot.csv"
$cw load "baseline_contexts.csv"
```

Loading replaces the current context list with the saved data.

**Parameters**: File path to CSV file  
**Returns**: Nothing  
**Side effects**: Clears current contexts and loads saved ones  
**Prerequisites**: File must exist and be valid CSV format

### dump
Print all current contexts to the transcript window.

```tcl
$cw dump
# Output: All contexts displayed in transcript with details
```

Useful for debugging and logging context state at a point in time.

**Parameters**: None  
**Returns**: Nothing  
**Side effects**: Prints to Visualizer transcript

### add_context
Add a new context manually with specified scope and time.

```tcl
# Add context at top-level scope, time 0
$cw add_context "/top" 0ns

# Add context in a specific module at specific time
$cw add_context "/top/dut" 1000ns

# Add context at deeper scope
$cw add_context "/top/dut/controller" 5000ns
```

Useful for creating synthetic contexts or bookmarking important points.

**Parameters**: 
- `<design_scope>` — Path to scope (e.g., `/top`, `/top/dut/sub`)
- `<time>` — Simulation time (e.g., `0ns`, `1us`, `100ms`)

**Returns**: Nothing  
**Side effects**: Adds new context to the window

### removeSelectedContexts
Remove all currently selected contexts from the window.

```tcl
# (Assuming some contexts are selected in the UI)
$cw removeSelectedContexts
```

Only removes contexts that are highlighted/selected in the window.

**Parameters**: None  
**Returns**: Nothing  
**Prerequisites**: One or more contexts must be selected in the window

### removeAllContexts
Remove all contexts from the window, clearing the entire list.

```tcl
$cw removeAllContexts
```

Caution: This clears all contexts. Consider saving first if needed.

**Parameters**: None  
**Returns**: Nothing  
**Side effects**: Removes all contexts; window becomes empty

## Complete Workflow Example

```tcl
# Open contexts window (if not already open)
view contexts

# Get window handle
set cw [window info -name "Contexts List"]

# Step 1: Dump current contexts to see what we have
$cw dump

# Step 2: Add some bookmarks for interesting timepoints
$cw add_context "/top" 0ns           # Initial state
$cw add_context "/top/dut" 1000ns    # Start of main test
$cw add_context "/top/dut" 5000ns    # Interesting transition
$cw add_context "/top/dut" 10000ns   # End of test

# Step 3: Save these contexts for later
$cw save "/tmp/test_contexts_baseline.csv"

# Step 4: Run simulation and collect more contexts
# (simulation runs and auto-populates contexts)

# Step 5: Dump final contexts
$cw dump

# Step 6: Remove some contexts if needed
$cw removeSelectedContexts

# Step 7: Load baseline contexts to compare
$cw load "/tmp/test_contexts_baseline.csv"

# Step 8: Examine differences in transcript
$cw dump
```

## Context Scope Paths

Context scopes are specified as absolute paths:

```tcl
# Top-level scope
$cw add_context "/top" 0ns

# Module instance
$cw add_context "/top/cpu" 1000ns

# Nested instance
$cw add_context "/top/cpu/alu" 1000ns

# Testbench scope
$cw add_context "/testbench/monitor" 5000ns
```

Paths must match the simulation hierarchy; invalid paths are silently ignored or cause an error.

## Time Specifications

Time can be specified in various units:

```tcl
# Time units
$cw add_context "/top" 0ns        # Nanoseconds
$cw add_context "/top" 1000ns     # 1 microsecond = 1000 ns
$cw add_context "/top" 1us        # 1 microsecond
$cw add_context "/top" 1ms        # 1 millisecond
$cw add_context "/top" 1s         # 1 second
```

## CSV File Format

The contexts CSV file uses a standard format:

```csv
Scope,Time,ContextID,State
/top,0ns,0,initial
/top/dut,1000ns,1,active
/top/dut,5000ns,2,running
/top/dut,10000ns,3,complete
```

Fields may vary based on implementation; the file is human-readable and can be edited manually.

## Error Handling

Most commands silently succeed or fail:

- Invalid scope path → ignored or no effect
- Non-existent file in `load` → error (file not found)
- Invalid CSV format in `load` → error during parsing
- Empty context list for `removeSelectedContexts` → no-op

Wrap in `catch` for error handling:

```tcl
if {[catch {$cw load $filename} err]} {
    puts "Failed to load contexts: $err"
}
```

## Performance Considerations

1. **Large context lists**: Saving/loading many contexts may be slow
2. **Frequent saves**: Consider caching save operations
3. **Dump overhead**: `dump` outputs to transcript; may slow UI for very large lists

## Integration with Multi-Context Features

Contexts integrate with:

- **Wave window**: Context-specific signal filtering
- **Source window**: Context-specific value annotation
- **Variables window**: Context-specific variable values
- **Design hierarchy**: Context-aware scope navigation

## Related Skills

- **wavewin-tcl-commands**: For context-specific signal viewing
- **srcWin-tcl-commands**: For context-specific source inspection
- **Visualizer Tcl commands (base)**: For general window operations
