---
name: organizedTextWin-tcl-commands
description: >-
  Organized Text window Tcl commands for Questa/Siemens Visualizer (organizedTextWin).
  Use when the user asks about hierarchical text viewing, report generation, or
  structured information display in tree format.
---

# Organized Text Window Tcl Commands

## When to use

Apply this skill for **hierarchical text and report viewing**. This window displays structured information in organized, expandable tree format.

## Execution path

1. **Open the Organized Text window** via menu or context menu.
2. **Get window handle** or use global handler if available.
3. **Load or generate content** to display.
4. **Navigate tree structure** via expand/collapse operations.
5. **Export or save content** as needed.

## Standard workflow

```
- [ ] Open organized text window
- [ ] Load content or report
- [ ] Expand tree to view details
- [ ] Filter or search within content
- [ ] Export results to file
```

## Command syntax

Organized text commands use the window handle:

```tcl
$ow rowcount
$ow columncount
$ow columnnames -all
$ow get <row> <column>
$ow data <row> <index>
$ow filter <pattern>
$ow selection
```

## Quick command map

| Goal | Command |
|------|---------|
| Get filename | `$ow filename` |
| Get row count | `$ow rowcount` |
| Get column count | `$ow columncount` |
| Get column names | `$ow columnnames -all\|-view` |
| Get column index | `$ow columnindex <name>` |
| Get cell (by name) | `$ow get <row> <column>` |
| Get cell (by index) | `$ow data <row> <index>` |
| Apply filter | `$ow filter <pattern>` |
| Clear filters | `$ow clearfilters` |
| Get selection | `$ow selection` |

## Complete Example

```tcl
# CSV/organized text display
set ow [window info -name "Organized Text"]

# Understand structure
set rows [$ow rowcount]
set cols [$ow columnnames -all]
puts "Data: $rows rows, [llength $cols] columns"

# Get data
set name_idx [$ow columnindex "Name"]
set coverage [$ow get 0 "Coverage"]

# Filter and select
$ow filter "Status=PASS"
set selected [$ow selection]

# Clear and reset
$ow clearfilters
```

## Window characteristics

- **Window type**: `organizedTextWin`
- **Module**: `organizedTextWin.cxx`
- **Primary use**: CSV/hierarchical data display and querying (15 commands)

For complete details, data access patterns, and analysis examples, see [organizedTextWin_tcl_commands.md](organizedTextWin_tcl_commands.md).
