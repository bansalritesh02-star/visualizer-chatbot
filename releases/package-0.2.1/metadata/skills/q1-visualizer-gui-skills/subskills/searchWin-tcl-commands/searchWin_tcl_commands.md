# Design Search Window Tcl Command Reference

## Overview

The Design Search window provides a unified interface for searching design elements (variables, modules, statements) across the design hierarchy and simulation scopes.

**Window type**: `searchWin`  
**Module**: `searchWin.cxx`

## Architecture

The search window maintains:
- Current search mode (module or scope)
- Filter settings (type, inferred, recursive)
- Current scope lock (if any)
- Results list

## Search Modes Explained

### Module Mode

In module mode, search queries the **design hierarchy** (module definitions):

```tcl
$sw mode module
$sw select "my_module"
# Returns: all modules named my_module or containing my_module
```

Results include module names, ports, internal signals, parameters.

### Scope Mode

In scope mode, search queries the **simulation hierarchy** (instantiated scopes):

```tcl
$sw mode scope
$sw select "clk"
# Returns: all signals in scopes matching clk
```

Results include scope paths like `/top/dut/sub_block`, instantiated signals.

## Filter Configuration

### Inferred Types

Include or exclude types that are inferred (not explicitly declared):

```tcl
# Show inferred types (e.g., implicit wires in Verilog)
$sw inftype on

# Show only explicitly declared types
$sw inftype off
```

Useful for focusing on explicit declarations or including automatic inference.

### Statement Type Filtering

Filter results to a specific kind of statement:

```tcl
# Common statement types
$sw stmtype statement       # all statements
$sw stmtype process         # processes/always blocks
$sw stmtype module          # module declarations
$sw stmtype generate        # generate blocks
$sw stmtype instantiation   # module instantiations
$sw stmtype interface       # interface declarations
```

### Variable Type Filtering

Filter results to a specific kind of variable:

```tcl
# Verilog/SystemVerilog types
$sw vartype wire            # wire declarations
$sw vartype reg             # reg declarations
$sw vartype logic           # SystemVerilog logic
$sw vartype integer         # integer types
$sw vartype parameter       # parameter declarations
$sw vartype port            # port declarations (input/output/inout)
$sw vartype bit             # bit/bit[] types
```

## Recursive Search

Enable recursive search to include child scopes:

```tcl
# Include all nested scopes in search
$sw searchdescendant on

# Search only current scope
$sw searchdescendant off
```

Very useful with scope locking.

## Executing Searches

### Basic Select

```tcl
# Search for exact name
$sw select "clk"

# Search with pattern (glob-style)
$sw select "clk*"
$sw select "*_valid"
$sw select "*data*"
```

The `select` command populates the results list in the window.

### With Filters Applied

```tcl
# Configure filters first
$sw mode scope
$sw vartype port
$sw inftype off
$sw searchdescendant on

# Then search
$sw select "data*"
# Results: all port-type variables in all scopes matching data*
```

Filters are cumulative.

## Scope Locking

Lock the search to a specific scope to reduce noise:

```tcl
# Lock to a DUT instance
$sw lock /top/dut

# Now all searches are within /top/dut
$sw mode scope
$sw select "*"              # all signals in /top/dut
$sw searchdescendant on     # and its children

# Unlock to search entire hierarchy
$sw lock ""
```

When locked with `searchdescendant on`, search includes all nested scopes.

## Navigating Results

### Get Result Properties

```tcl
# Query result at index 0
set name [$sw get 0 name]
set type [$sw get 0 type]
set line [$sw get 0 line]
set file [$sw get 0 file]
set scope [$sw get 0 scope]

# Iterate over results
for {set i 0} {$i < [llength [results]]} {incr i} {
    set name [$sw get $i name]
    puts "Result $i: $name"
}
```

**Available properties** (implementation-dependent):
- `name` — signal/module name
- `type` — variable type (wire, port, logic, etc.)
- `line` — line number in source file
- `file` — source file path
- `scope` — scope path in hierarchy
- `declared` — declaration line
- `scope_type` — module or scope

### Navigate to Source

```tcl
# Jump to line containing result
set line [$sw get 0 line]
$sw gotoLine $line

# Open source editor and navigate
$sw gotoLine 42
```

The `gotoLine` command brings the source editor to focus and jumps to the specified line.

## Result Management

### Filter Results

Apply secondary filters to results:

```tcl
# Get initial results
$sw select "*"

# Filter by column (filename, line, etc.)
$sw filter 0 contains "rtl"        # filename contains rtl
$sw filter 1 contains "1"          # line numbers contain 1
$sw filter 2 startswith "clk"      # name starts with clk
```

Filter types: `contains`, `equals`, `startswith`, `endswith`, `regex`

### Export Results

```tcl
# Write results to file
$sw writetextfile search_results.txt

# Output format: one result per line
# Example:
# clk (wire, line 10, /top.v)
# reset (port, line 15, /top.v)
# data[31:0] (logic, line 20, /top/dut.v)
```

## Complete Example: Multi-Filter Workflow

```tcl
# Open search window
view search

# Get handle
set sw [window info -name "Design Search"]

# Step 1: Configure search scope
$sw mode scope
$sw lock /top/dut

# Step 2: Enable recursive to include children
$sw searchdescendant on

# Step 3: Filter by type
$sw vartype port
$sw inftype off              # only explicit declarations

# Step 4: Execute search
$sw select "data*"

# Step 5: Apply secondary filter
$sw filter 0 contains "input"

# Step 6: Export results
$sw writetextfile dut_input_ports.txt

# Step 7: Navigate to first result
set first_line [$sw get 0 line]
$sw gotoLine $first_line

# Step 8: Close and unlock for next search
$sw lock ""
```

## Advanced Patterns

### Find All Clocks in a Module

```tcl
$sw mode module
$sw vartype wire              # or port
$sw select "clk*"
```

### Find All Signals in a Scope

```tcl
$sw mode scope
$sw lock /top/dut
$sw searchdescendant on
$sw select "*"
```

### Find Generated Signals

```tcl
$sw mode scope
$sw stmtype generate
$sw select "*"
$sw inftype on               # include inferred
```

### Find Module Instances

```tcl
$sw mode module
$sw stmtype instantiation
$sw select "*"
```

## Error Handling

Most search commands silently succeed or no-op:

- Invalid scope path in `lock` → silently ignored.
- Invalid property name in `get` → returns empty or error.
- Non-existent file in `writetextfile` → file creation error.

Wrap in `catch` if errors matter:

```tcl
if {[catch {$sw gotoLine $line} err]} {
    puts "Navigation failed: $err"
}
```

## Performance Considerations

1. **Narrow searches**: Use patterns instead of `*` when possible.
2. **Apply filters early**: Lock scope before searching large hierarchies.
3. **Disable recursive if not needed**: `searchdescendant off` is faster.
4. **Export large result sets**: Use `writetextfile` instead of scrolling.

## Related Skills

- **srcWin-tcl-commands**: For source editor navigation.
- **Visualizer Tcl commands (base)**: For design hierarchy queries.
