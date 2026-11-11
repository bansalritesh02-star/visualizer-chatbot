---
name: searchWin-tcl-commands
description: >-
  Design Search window Tcl commands for Questa/Siemens Visualizer (searchWin).
  Use when the user asks about design element search: find variables, statements, modules,
  configure search mode (module/scope), filter by type, navigate to source, or explore scopes.
---

# Design Search Window Tcl Commands

## When to use

Apply this skill for **design element search** across modules and scopes. Commands enable searching for variables, statements, inferred types, and navigating to source definitions.

## Execution path

1. **Open the Design Search window** via `view search` or menu.
2. **Get window handle** (global or window-specific).
3. **Configure search** via:
   ```tcl
   $sw mode module          # search modules (default) or scope
   $sw inftype on           # include inferred types
   $sw stmtype statement    # statement type filter
   $sw vartype wire         # variable type filter
   ```
4. **Execute search**:
   ```tcl
   $sw searchdescendant on
   $sw select "clk"
   ```
5. **Navigate and query**:
   ```tcl
   $sw gotoLine <line>
   $sw get <index> <property>
   ```

## Standard workflow

```
- [ ] Configure search mode: mode module|scope
- [ ] Set search scope: lock DUT if needed
- [ ] Configure filters: inftype, stmtype, vartype
- [ ] Enable recursive: searchdescendant on
- [ ] Select/search: select "pattern"
- [ ] Navigate: gotoLine <line>
- [ ] Export results: writetextfile <filename>
```

## Command syntax

Search window commands use the window handle. Structure:

```tcl
$sw <subcommand> [switches] [args...]
```

Examples:
```tcl
$sw mode module
$sw mode scope
$sw inftype on
$sw stmtype statement
$sw vartype wire
$sw searchdescendant on
$sw select "clk"
$sw lock /top/dut
$sw get 0 name
$sw gotoLine 10
$sw writetextfile results.txt
```

## Quick command map

| Goal | Command |
|------|---------|
| Search modules (default) | `$sw mode module` |
| Search by scope | `$sw mode scope` |
| Include inferred types | `$sw inftype on` |
| Exclude inferred types | `$sw inftype off` |
| Filter by statement type | `$sw stmtype <type>` |
| Filter by variable type | `$sw vartype <type>` |
| Enable recursive search | `$sw searchdescendant on` |
| Disable recursive | `$sw searchdescendant off` |
| Search/select pattern | `$sw select <pattern>` |
| Lock to scope | `$sw lock <path>` |
| Unlock from scope | `$sw lock ""` |
| Go to line | `$sw gotoLine <line>` |
| Get result property | `$sw get <idx> <property>` |
| Filter results | `$sw filter <column> <type>` |
| Export results | `$sw writetextfile <filename>` |

## Command Detail

### mode
- **Parameters**: `module` | `scope`
- **Description**: Switch between module hierarchy and scope hierarchy search.
- **Returns**: Nothing
- **Example**: `$sw mode scope` — search by simulation scope

### inftype
- **Parameters**: `on` | `off`
- **Description**: Include or exclude inferred types in search results.
- **Returns**: Nothing
- **Example**: `$sw inftype on` — show inferred variable types

### stmtype
- **Parameters**: `<statement_type>` (e.g., `statement`, `process`, `generate`, `module`, etc.)
- **Description**: Filter search results to a specific statement type.
- **Returns**: Nothing
- **Example**: `$sw stmtype process` — show only process statements

### vartype
- **Parameters**: `<variable_type>` (e.g., `wire`, `reg`, `logic`, `integer`, `bit`, `port`, etc.)
- **Description**: Filter search results to a specific variable type.
- **Returns**: Nothing
- **Example**: `$sw vartype port` — show only port declarations

### searchdescendant
- **Parameters**: `on` | `off`
- **Description**: Enable/disable recursive search (include child scopes/modules).
- **Returns**: Nothing
- **Example**: `$sw searchdescendant on` — search all children

### select
- **Parameters**: `<pattern>`
- **Description**: Search for pattern and populate results list. Pattern uses glob-style matching (by default).
- **Returns**: Nothing (results shown in window)
- **Example**: `$sw select "clk*"` — find all signals matching clk*

### lock
- **Parameters**: `<scope_path>` | `""` (empty to unlock)
- **Description**: Restrict search to a specific scope. Empty path unlocks.
- **Returns**: Nothing
- **Example**: `$sw lock /top/dut` — search only within /top/dut

### gotoLine
- **Parameters**: `<line_number>`
- **Description**: Navigate to source code line in the editor.
- **Returns**: Nothing
- **Example**: `$sw gotoLine 42` — jump to line 42 in source

### get
- **Parameters**: `<result_index> <property>`
- **Properties**: `name`, `type`, `line`, `file`, `scope`, etc.
- **Description**: Get a specific property of a search result by index.
- **Returns**: Property value
- **Example**: `set name [$sw get 0 name]` — get name of first result

### filter
- **Parameters**: `<column> <filter_type>`
- **Description**: Filter results by column (similar to find window).
- **Returns**: Nothing
- **Example**: `$sw filter 0 contains "clk"` — show results containing "clk"

### writetextfile
- **Parameters**: `<filename>`
- **Description**: Export search results to a text file.
- **Returns**: Nothing
- **Example**: `$sw writetextfile search_results.txt`

## Search Modes

### Module Mode

```tcl
$sw mode module
$sw select "clk"
# Results: all modules named "clk", or containing "clk"
```

Useful for finding module definitions and instances.

### Scope Mode

```tcl
$sw mode scope
$sw select "clk"
# Results: all signals/scopes in the simulation hierarchy containing "clk"
```

Useful for finding instantiated signals in the simulation.

## Filtering

Filters apply to the current results and can be stacked:

```tcl
# Search with multiple filters
$sw select "*"                    # initial wide search
$sw stmtype statement             # only statements
$sw vartype wire                  # only wires
$sw searchdescendant on           # include children
```

## Scope Locking

Lock the search to a specific scope to reduce result noise:

```tcl
# Lock to DUT scope
$sw lock /top/dut

# Now searches are within /top/dut only
$sw select "data*"

# Unlock (search all)
$sw lock ""
```

## Complete Example: Workflow

```tcl
# Open search window
view search

# Get handle
set sw [window info -name "Design Search"]

# Configure for scope-based search
$sw mode scope

# Include inferred types
$sw inftype on

# Enable recursive search
$sw searchdescendant on

# Lock to DUT
$sw lock /top/dut

# Filter by variable type
$sw vartype port

# Search for data signals
$sw select "data*"

# Export results
$sw writetextfile dut_data_ports.txt

# Navigate to first result
set first_line [$sw get 0 line]
$sw gotoLine $first_line
```

## Constraints & Notes

- Large result sets (>10k items) may slow the UI; apply filters to reduce.
- Pattern matching is case-sensitive by default (depends on implementation).
- Line numbers are 1-indexed (line 1 is the first line).
- Scope paths use forward slashes (e.g., `/top/dut/sub`).
- Search results are session-specific; they expire when the database reloads.

## Integration with MCP Tools

Design search integrates with broader design navigation:

- **`_get_source_content`**: Fetch file content for display.
- **`_goto_source`**: Navigate to source location.
- **`_query_design_hierarchy`**: Query module/scope hierarchy.

## Full Reference

For advanced filter combinations, pattern syntax, and integration examples, read [searchWin_tcl_commands.md](searchWin_tcl_commands.md).
