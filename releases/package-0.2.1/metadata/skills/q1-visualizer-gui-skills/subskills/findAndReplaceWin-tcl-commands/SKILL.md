---
name: findAndReplaceWin-tcl-commands
description: >-
  Find and Replace window Tcl commands for Questa/Siemens Visualizer (findAndReplaceWin).
  Use when the user asks about text search: find/replace in files, column filtering,
  case sensitivity, regex patterns, whole word matching, file extensions, or copy results.
---

# Find and Replace Window Tcl Commands

## When to use

Apply this skill for **text search and replace across files**. Commands enable searching design files, filtering by column, applying regex patterns, and managing result lists.

## Execution path

1. **Open the Find and Replace window** via `view find` or menu.
2. **Get window handle** (global handler or window-specific handle).
3. **Configure search** via:
   ```tcl
   $fw case off
   $fw regex on
   $fw wholeword on
   $fw fileextension "*.v *.sv *.vhdl"
   ```
4. **Execute search and replace**:
   ```tcl
   $fw find "pattern"
   $fw replace "replacement"
   ```
5. **Manage results**:
   ```tcl
   $fw copy
   $fw columnfilter <column> <filter_type>
   $fw expand -all
   ```

## Standard workflow

```
- [ ] Configure search options: case, regex, wholeword
- [ ] Set file extensions: fileextension "*.v *.sv"
- [ ] Execute find: find "search_pattern"
- [ ] Review results
- [ ] Apply column filters if needed: columnfilter 1 <type>
- [ ] Optionally replace: replace "replacement"
- [ ] Copy results to clipboard: copy
- [ ] Collapse/expand results: collapse -all | expand -all
```

## Command syntax

Find window commands use window handle. Structure:

```tcl
$fw <subcommand> [switches] [args...]
```

Examples:
```tcl
$fw case on
$fw regex off
$fw wholeword on
$fw fileextension "*.v *.sv"
$fw find "my_pattern"
$fw replace "new_value"
$fw copy
$fw columnfilter 1 contains
$fw expand -all
$fw collapse -selected
$fw togglereplace
$fw clear
$fw setselection 0 1 2
```

## Quick command map

| Goal | Command |
|------|---------|
| Enable case-sensitive search | `$fw case on` |
| Disable case-sensitive search | `$fw case off` |
| Enable regex patterns | `$fw regex on` |
| Disable regex | `$fw regex off` |
| Match whole words only | `$fw wholeword on` |
| Allow partial words | `$fw wholeword off` |
| Set file extensions filter | `$fw fileextension "*.v *.sv"` |
| Find pattern | `$fw find <pattern>` |
| Replace pattern | `$fw replace <replacement>` |
| Toggle replace UI | `$fw togglereplace` |
| Filter by column | `$fw columnfilter <col> <type>` |
| Expand results | `$fw expand -all\|-selected` |
| Collapse results | `$fw collapse -all\|-selected` |
| Copy results to clipboard | `$fw copy` |
| Clear results | `$fw clear` |
| Set selection | `$fw setselection <idx1> <idx2> ...` |

## Command Detail

### case
- **Parameters**: `on` | `off`
- **Description**: Enable/disable case-sensitive search.
- **Returns**: Nothing
- **Example**: `$fw case off` — search is case-insensitive

### regex
- **Parameters**: `on` | `off`
- **Description**: Enable/disable regex pattern matching. When on, find/replace patterns use regex syntax.
- **Returns**: Nothing
- **Example**: `$fw regex on` — use regex patterns

### wholeword
- **Parameters**: `on` | `off`
- **Description**: When on, match only whole words (surrounded by word boundaries).
- **Returns**: Nothing
- **Example**: `$fw wholeword on` — match "data" but not "data_valid"

### fileextension
- **Parameters**: `<extension_list>`
- **Description**: Filter search to files matching given extensions. Space-separated list.
- **Returns**: Nothing
- **Example**: `$fw fileextension "*.v *.sv *.vhdl"` — search only Verilog/VHDL files

### find
- **Parameters**: `<pattern>`
- **Description**: Execute search for all occurrences of the pattern. Results displayed in results tree.
- **Returns**: Nothing (results shown in window)
- **Example**: `$fw find "always @(posedge clk)"` — find all clocked always blocks

### replace
- **Parameters**: `<replacement_string>`
- **Description**: Replace currently selected result (or all results) with replacement string. Context-dependent.
- **Returns**: Nothing
- **Example**: `$fw replace "always_ff @(posedge clk)"` — replace pattern with new syntax

### togglereplace
- **Description**: Toggle the replace UI panel on/off (show/hide replace controls).
- **Returns**: Nothing
- **Example**: `$fw togglereplace` — show replace controls

### columnfilter
- **Parameters**: `<column_index> <filter_type>`
- **Filter types**: `contains`, `equals`, `startswith`, `endswith`, `regex`
- **Description**: Apply filter to a specific result column.
- **Returns**: Nothing
- **Example**: `$fw columnfilter 1 contains "module"` — filter filename column to "module"

### expand
- **Parameters**: `-all` | `-selected`
- **Description**: Expand result tree nodes (show child results).
- **Returns**: Nothing
- **Example**: `$fw expand -all` — expand all file/match groups

### collapse
- **Parameters**: `-all` | `-selected`
- **Description**: Collapse result tree nodes (hide child results).
- **Returns**: Nothing
- **Example**: `$fw collapse -all` — collapse all file/match groups

### copy
- **Description**: Copy selected results or all results to system clipboard.
- **Returns**: Nothing
- **Example**: `$fw copy` — copy results to clipboard

### clear
- **Description**: Clear all results from the results tree.
- **Returns**: Nothing
- **Example**: `$fw clear` — reset results

### setselection
- **Parameters**: `<index1> [index2 ...]` | (empty to clear)
- **Description**: Select one or more results by index.
- **Returns**: Nothing
- **Example**: `$fw setselection 0 1 2` — select first three results

## Regex Patterns

When regex is enabled, patterns use standard regex syntax:

```tcl
$fw regex on

# Match all modules
$fw find {module \w+}

# Match always blocks with clock
$fw find {always\s*@\s*\(\s*posedge\s+clk\s*\)}

# Match assignment operators
$fw find {<=|=}

# Match numbers
$fw find {\d+}

# Replacement with capture groups
$fw replace {always_ff @(posedge \1)}
```

## Column Filtering

Results are typically organized in columns: file, line, match. Filter by column:

```tcl
# Filter filename column (0) to contain "rtl"
$fw columnfilter 0 contains "rtl"

# Filter line number column (1) to equal 100
$fw columnfilter 1 equals "100"

# Filter match column (2) with regex
$fw columnfilter 2 regex "assign.*="
```

## Batch Operations

```tcl
# Search all Verilog files for specific pattern
$fw fileextension "*.v *.sv"
$fw case off
$fw regex on
$fw find "always.*posedge"

# Filter results
$fw columnfilter 0 contains "rtl"
$fw columnfilter 2 regex "clk.*="

# Copy filtered results
$fw expand -all
$fw copy
```

## Complete Example: Workflow

```tcl
# Open find/replace window
view find

# Get handle (or use global if available)
set fw [window info -name "Find and Replace"]

# Configure for case-insensitive regex search
$fw case off
$fw regex on
$fw wholeword off

# Set file extensions
$fw fileextension "*.v *.sv"

# Find all always blocks with posedge clock
$fw find {always\s+@\s*\(\s*posedge\s+clk\s*\)}

# Filter to RTL directory only
$fw columnfilter 0 contains "rtl"

# Show all matches
$fw expand -all

# Copy results for report
$fw copy

# Now do a replace
$fw togglereplace
$fw replace {always_ff @(posedge clk)}

# Select first result and apply
$fw setselection 0
```

## Constraints & Notes

- Find/replace is typically read-only in the visualizer context; actual file modification may require external tools.
- Results tree state (expanded/collapsed) persists; `clear` resets it.
- Regex engine is implementation-dependent (PCRE or std::regex); test patterns first.
- Very large searches (>100k matches) may slow the UI; apply column filters to reduce results.
- File extensions are case-insensitive on most systems.

## Integration with MCP Tools

Find and replace integrates with broader design navigation:

- **`_get_files`**: List design files to search.
- **`_get_source_content`**: Fetch file content for display.

## Full Reference

For advanced regex patterns, filter combinations, and integration examples, read [findAndReplaceWin_tcl_commands.md](findAndReplaceWin_tcl_commands.md).
