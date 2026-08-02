# Driver Records Advanced Window Tcl Command Reference

## Overview

The Driver Records Advanced window provides detailed analysis of signal driver relationships, showing which signals drive other signals, tracing fan-in paths, and identifying primary drivers.

**Window type**: `drvRecWinAdv`  
**Module**: `drvRecWinAdv.cxx`

## Complete Command Reference

All 2 driver records commands:

```
filter              help
```

## Signal Analysis

### filter
Configure filtering for the driver-receiver analysis.

```tcl
# Clear all filters
$drv filter -clear all

# Clear specific filter type
$drv filter -clear signal
$drv filter -clear scope
$drv filter -clear module
$drv filter -clear file
$drv filter -clear line

# Set filters
$drv filter -signal "clk"           # Show drivers for signal 'clk'
$drv filter -scope "/top/dut"       # Show drivers in this scope
$drv filter -module "counter"       # Show drivers in this module
$drv filter -file "design.v"        # Show drivers from this file
$drv filter -line 100               # Show drivers on/near line 100
```

Filter combinations are cumulative (AND logic):

```tcl
# Show drivers of 'data' signal in /top/dut module from design.v
$drv filter -signal "data"
$drv filter -scope "/top/dut"
$drv filter -file "design.v"
```

**Parameters**: 
- `-clear all|signal|scope|module|file|line` — Clear specific or all filters
- `-signal <name>` — Filter by signal name
- `-scope <path>` — Filter by scope path
- `-module <name>` — Filter by module name
- `-file <filename>` — Filter by source file
- `-line <number>` — Filter by line number

**Returns**: Nothing  
**Side effects**: Updates driver-receiver display

### help
Display command help information.

```tcl
$drv help
```

**Parameters**: None  
**Returns**: Help text

## Complete Workflow Example

```tcl
# Open driver records window (usually via context menu from wave)
# Right-click signal in wave → Driver Records

# Get handle
set drv [window info -name "Driver Records"]

# Step 1: Clear all filters to see all drivers
$drv filter -clear all

# Step 2: Filter to analyze drivers of specific signal
$drv filter -signal "data_out"

# Step 3: Narrow to a specific scope
$drv filter -scope "/top/dut"

# Step 4: View drivers from specific file
$drv filter -file "processor.v"

# Step 5: Focus on specific line range
$drv filter -line 150

# Step 6: Clear line filter but keep others
$drv filter -clear line

# Step 7: Reset all for fresh analysis
$drv filter -clear all
$drv filter -signal "clk"           # Analyze clock drivers
```

## Understanding Driver Relationships

The driver records window shows:

- **Primary drivers**: Direct assigners of signal value
- **Secondary drivers**: Indirect influences (e.g., enables, gates)
- **Driver chains**: Complete path from source to signal
- **Contention**: Multiple drivers on same signal (X state)

Example analysis:

```tcl
# To find what drives 'data_valid' signal:
$drv filter -signal "data_valid"

# Results show:
# Driver 1: always block at line 250 (main logic)
# Driver 2: reset logic at line 280 (sets to 0 on reset)
# Driver 3: initialization at line 50 (sets initial value)
```

## Common Analysis Patterns

### Trace Data Flow

```tcl
# Follow a data signal through the design
$drv filter -clear all
$drv filter -signal "data[7:0]"
$drv filter -scope "/top/dut"
# Review all drivers in DUT scope
```

### Identify Signal Contention

```tcl
# Find signals with multiple drivers (potential contention)
$drv filter -clear all
$drv filter -file "design.v"
# Look for signals with multiple driver entries
```

### Scope-Based Analysis

```tcl
# Analyze all drivers within a specific module
$drv filter -clear all
$drv filter -scope "/top/cpu/alu"
# Shows all signals and their drivers in ALU
```

## Filter Combinations

Useful filter combinations:

```tcl
# Analyze drivers of signal in specific file
$drv filter -signal "result"
$drv filter -file "alu.v"

# Show all drivers around a specific line
$drv filter -line 100
$drv filter -file "control.v"

# Scope and signal combination
$drv filter -scope "/top/testbench"
$drv filter -signal "*_req"      # If pattern matching supported
```

## Performance Tips

1. **Large designs**: Apply multiple filters to reduce result count
2. **Specific searches**: Use file/line filters to narrow scope
3. **Scope locking**: Use scope filter to focus on module of interest

## Integration with Other Tools

Driver records integrates with:

- **Wave window**: Right-click signal → Driver Records
- **Schematic**: Trace drivers through instances
- **Source editor**: Jump to driver definitions

## Related Skills

- **wavewin-tcl-commands**: For signal selection and viewing
- **schemWin-tcl-commands**: For visual driver tracing
- **Visualizer Tcl commands (base)**: For window management
