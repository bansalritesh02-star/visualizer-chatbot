# Find and Replace Window Tcl Command Reference

## Overview

The Find and Replace window enables searching across design source files with configurable matching criteria, result filtering, and optional replacement operations.

**Window type**: `findAndReplaceWin`  
**Module**: `findAndReplaceWin.cxx`

## Search Options

All search options are toggles that apply to subsequent find operations.

### Case Sensitivity

```tcl
# Case-sensitive search (default)
$fw case on

# Case-insensitive search
$fw case off
```

When `off`, "module", "MODULE", and "Module" all match.

### Regex Patterns

```tcl
# Use standard regex (default: glob patterns)
$fw regex on

# Revert to simple glob patterns
$fw regex off
```

Regex patterns enable complex matching. Examples:

- `always\s+@\s*\(\s*posedge` — match various spacing in always @(posedge
- `\bdata\b` — word boundaries for "data"
- `(clk|clock)` — alternative patterns
- `\d{8}` — 8 consecutive digits

### Whole Word Matching

```tcl
# Match whole words only (whitespace/punctuation boundaries)
$fw wholeword on

# Allow partial word matches
$fw wholeword off
```

Example: With `wholeword on`, "data" does not match "data_valid".

### File Extensions Filter

```tcl
# Search only in Verilog/SystemVerilog files
$fw fileextension "*.v *.sv"

# Multi-extension filter
$fw fileextension "*.v *.sv *.verilog *.vhdl *.vhd"

# Clear filter (search all files)
$fw fileextension "*"
```

Space-separated extension list. Wildcards are literal (`*`).

## Find and Replace

### Find

```tcl
# Simple text search
$fw find "module"

# Regex search
$fw regex on
$fw find {always\s+@\s*\(\s*posedge\s+clk\s*\)}

# Search with all filters
$fw case off
$fw regex on
$fw wholeword off
$fw fileextension "*.v *.sv"
$fw find "pattern"
```

The find command executes the search and populates the results tree in the window. Results are organized by file, then by match.

### Replace

```tcl
# Replace in current selection
$fw replace "new_value"

# Replace with capture groups (regex mode)
$fw regex on
$fw find {always\s+@\s*\(\s*posedge\s+(\w+)\s*\)}
$fw replace {always_ff @(posedge \1)}
```

Replacement is context-dependent:
- On selected result: replace that occurrence
- On file node: replace all in file
- On root: replace all in all files

### Toggle Replace UI

```tcl
# Show replace controls
$fw togglereplace

# Toggle again to hide
$fw togglereplace
```

The replace panel is hidden by default; toggle to expose the replace field.

## Result Management

### Column Filtering

Results are displayed in a tree with columns: File, Line, Match Text, etc.

```tcl
# Filter by filename (column 0)
$fw columnfilter 0 contains "rtl"
$fw columnfilter 0 startswith "/home"
$fw columnfilter 0 endswith ".v"

# Filter by line number (column 1)
$fw columnfilter 1 equals "100"
$fw columnfilter 1 contains "50"

# Filter by match text (column 2, if present)
$fw columnfilter 2 regex "assign.*="
$fw columnfilter 2 contains "clk"
```

**Filter types**: `contains`, `equals`, `startswith`, `endswith`, `regex`

### Expand and Collapse

```tcl
# Expand all result groups
$fw expand -all

# Expand only selected result
$fw expand -selected

# Collapse all
$fw collapse -all

# Collapse selected
$fw collapse -selected
```

Expanding shows all matches within a file; collapsing hides them.

### Copy Results

```tcl
# Copy all results to clipboard
$fw copy

# Results are formatted as: filename:line: match_text
# Example output:
# rtl/top.v:10: module top (
# rtl/top.v:15:   wire clk;
# rtl/sub.v:20: module sub (
```

### Clear Results

```tcl
# Clear all results from the window
$fw clear
```

This resets the results tree without changing search settings.

### Set Selection

```tcl
# Select result at index 0
$fw setselection 0

# Select multiple results
$fw setselection 0 1 2

# Clear selection
$fw setselection
```

Selection indices refer to top-level results (files or matches, depending on tree layout).

## Complete Example: Find and Filter Workflow

```tcl
# Open window
view find

# Get handle
set fw [window info -name "Find and Replace"]

# Step 1: Configure search options
$fw case off        # case-insensitive
$fw regex on        # use regex
$fw wholeword off   # allow partials

# Step 2: Set file extensions
$fw fileextension "*.v *.sv"

# Step 3: Execute find
$fw find {always\s+@\s*\(\s*posedge}

# Step 4: Filter results
$fw columnfilter 0 contains "rtl"    # only RTL files
$fw columnfilter 1 contains "1"      # lines with 1xx numbers

# Step 5: Expand to review
$fw expand -all

# Step 6: Copy for report
$fw copy

# Step 7: Set up replace
$fw togglereplace

# Step 8: Replace pattern
$fw replace {always_ff @(posedge clk)}

# Step 9: Select first result and apply (if supported)
$fw setselection 0
```

## Advanced Patterns

### Verilog Module Search

```tcl
# Find all module declarations
$fw regex on
$fw find {^\s*module\s+(\w+)\s*\(}

# Find all always blocks
$fw find {^\s*always.*@}

# Find all assign statements
$fw find {^\s*assign\s+}

# Find ports in modules
$fw find {^\s*(?:input|output|inout)\s+}
```

### Parameter and Variable Search

```tcl
# Find all parameter declarations
$fw find {parameter\s+(?:logic|wire|int)\s+(\w+)}

# Find variable declarations
$fw find {(?:logic|wire|bit|reg)\s+(?:\[.*\])?\s+(\w+)}

# Find instantiations
$fw find {(\w+)\s+\w+\s*\(}
```

### Signal Connection Search

```tcl
# Find all assignments to a specific signal
$fw case off
$fw wholeword on
$fw find "data_in"

# Find connections with filters
$fw columnfilter 0 contains "rtl"
$fw columnfilter 2 contains "assign"
```

## Performance Tips

1. **Narrow the scope**: Use `fileextension` to limit file count.
2. **Simplify regex**: Complex patterns are slower; test before large searches.
3. **Filter early**: Apply `columnfilter` to reduce visible results.
4. **Collapse results**: Large expanded trees slow the UI.
5. **Clear old results**: Use `clear` before new searches to avoid memory bloat.

## Regex Engine Notes

The exact regex flavor depends on implementation. Common support:

- Character classes: `[a-z]`, `\d`, `\w`, `\s`
- Quantifiers: `*`, `+`, `?`, `{n,m}`
- Anchors: `^`, `$`, `\b`
- Alternation: `|`
- Grouping & capture: `(...)`
- Backreferences: `\1`, `\2` (in replace)

Test patterns carefully; not all flavors support all features.

## Related Skills

- **srcWin-tcl-commands**: For source code editor navigation.
- **Visualizer Tcl commands (base)**: For window chrome and file access.
