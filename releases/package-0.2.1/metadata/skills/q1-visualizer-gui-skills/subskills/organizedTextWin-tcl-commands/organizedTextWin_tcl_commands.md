# Organized Text Window Tcl Command Reference

## Overview

The Organized Text window displays hierarchically structured CSV data in tree format, with support for column filtering, sorting, row selection, and data export.

**Window type**: `organizedTextWin`  
**Module**: `organizedTextWin.cxx`

## Complete Command Reference

All 15 organized text commands:

```
cget                  configure             GetToolbars           InvokeAction
InvokeMenu           InvokeToolbar         clearfilters          columncount
columnindex          columnnames           data                  filename
filter               get                   rowcount              selection
```

## Window Information

### filename
Get the CSV file name currently displayed in this window.

```tcl
set csv_file [$ow filename]
# Returns: "/path/to/coverage_report.csv" or similar
```

**Parameters**: None  
**Returns**: Full file path to CSV file

### rowcount
Get the total number of rows in the displayed data.

```tcl
set total_rows [$ow rowcount]
```

Useful for understanding data size and iterating through results.

**Parameters**: None  
**Returns**: Integer row count

### columncount
Get the total number of columns in the data.

```tcl
set num_cols [$ow columncount]
```

**Parameters**: None  
**Returns**: Integer column count

## Column Management

### columnnames
Get list of column names (all or visible).

```tcl
# Get all column names
set all_cols [$ow columnnames -all]
# Returns: {Name Coverage Type Status ...}

# Get only visible columns
set visible [$ow columnnames -view]
# Returns: {Name Coverage Status}  (Type hidden)
```

**Parameters**: `-all` (all columns) | `-view` (visible only)  
**Returns**: List of column names

### columnindex
Get the logical index of a named column.

```tcl
set name_idx [$ow columnindex "Name"]
set cov_idx [$ow columnindex "Coverage"]
```

Useful for using with `data` command which requires column index.

**Parameters**: Column name  
**Returns**: Integer column index (0-based)

## Data Access

### data
Get cell value using row number and column index (faster).

```tcl
# Get cell at row 10, column 0
set cell_value [$ow data 10 0]

# Get multiple cells
for {set row 0} {$row < 5} {incr row} {
    set val [$ow data $row 0]
    puts "Row $row Col 0: $val"
}
```

Fast access for large datasets; use index instead of column name.

**Parameters**: `<row-number> <column-index>`  
**Returns**: Cell value string

**Rows are 0-indexed**: Row 0 is the first data row (after header if present)

### get
Get cell value using row number and column name (slower but clearer).

```tcl
# Get cell at row 10, column "Name"
set name [$ow get 10 "Name"]
set status [$ow get 10 "Status"]

# Iterate with column names
set cols [$ow columnnames -view]
for {set row 0} {$row < 10} {incr row} {
    foreach col $cols {
        set val [$ow get $row $col]
        puts "$row:$col = $val"
    }
}
```

Slower than `data` because column name lookup required each call.

**Parameters**: `<row-number> <column-name>`  
**Returns**: Cell value string

## Selection and Filtering

### selection
Get list of currently selected row numbers.

```tcl
set selected [$ow selection]
# Returns: {0 5 10 15}  - indices of selected rows

# Process selected rows
foreach row_num $selected {
    set value [$ow get $row_num "Name"]
    puts "Selected: $value"
}
```

**Parameters**: None  
**Returns**: List of row indices (0-based)

### filter
Apply filter string to the data (as if typed in filter toolbar).

```tcl
# Filter to show only rows matching pattern
$ow filter "coverage"          # Show rows containing "coverage"
$ow filter "Status=PASS"       # Show rows with Status=PASS
$ow filter "coverage > 50"     # Numeric comparison if supported
$ow filter ""                  # Clear filter (show all)
```

Filter behavior depends on the CSV content and window configuration.

**Parameters**: Filter string  
**Returns**: Nothing  
**Side effects**: Updates visible rows

### clearfilters
Clear all active filters, showing all rows.

```tcl
$ow clearfilters
```

Equivalent to `filter ""`.

**Parameters**: None  
**Returns**: Nothing  
**Side effects**: Shows all rows

## Configuration

### cget / configure
Query or set window configuration.

```tcl
set current_config [$ow cget -option]
$ow configure -option value
```

Standard window configuration commands.

## Toolbar and Menu

### GetToolbars / InvokeMenu / InvokeToolbar / InvokeAction
Standard window management commands (system-level).

```tcl
set toolbars [$ow GetToolbars]
$ow InvokeMenu "File->Export"
$ow InvokeToolbar "Filter"
$ow InvokeAction "sort_ascending"
```

## Complete Workflow Example

```tcl
# Open organized text window (typically displays CSV reports)
# Example: Coverage report, test results, or data export

# Get handle
set ow [window info -name "Organized Text"]

# Step 1: Get file information
set csv_file [$ow filename]
puts "Viewing: $csv_file"

# Step 2: Understand structure
set cols [$ow columnnames -all]
set rows [$ow rowcount]
puts "Rows: $rows, Columns: [llength $cols]"
puts "Columns: $cols"

# Step 3: Find column indices for fast access
set name_idx [$ow columnindex "Name"]
set cov_idx [$ow columnindex "Coverage"]
set status_idx [$ow columnindex "Status"]

# Step 4: Iterate through first 10 rows using fast access
puts "\n=== First 10 rows ==="
for {set row 0} {$row < 10 && $row < $rows} {incr row} {
    set name [$ow data $row $name_idx]
    set cov [$ow data $row $cov_idx]
    set status [$ow data $row $status_idx]
    puts "$row: $name | Coverage: $cov | Status: $status"
}

# Step 5: Filter to show only failed tests
$ow filter "Status=FAIL"
set visible_after_filter [$ow rowcount]
puts "Visible rows after FAIL filter: $visible_after_filter"

# Step 6: Get selection info
set selected [$ow selection]
puts "Selected rows: $selected"

# Step 7: Show all columns
set all_cols [$ow columnnames -view]
puts "Visible columns: $all_cols"

# Step 8: Clear filter and export data
$ow clearfilters

# Step 9: Analyze coverage data
set total_cov 0
for {set row 0} {$row < $rows} {incr row} {
    set cov_val [$ow get $row "Coverage"]
    # Extract numeric value (if format is "50%" or "50")
    scan $cov_val "%d" cov_num
    set total_cov [expr {$total_cov + $cov_num}]
}
set avg_cov [expr {$total_cov / double($rows)}]
puts "Average Coverage: $avg_cov%"
```

## CSV File Format Example

Typical organized text window displays CSV like:

```csv
Name,Coverage,Status,Module,Lines
Module1,85%,PASS,top,1250
Module2,92%,PASS,top.cpu,450
Module3,45%,FAIL,top.memory,800
Module4,100%,PASS,top.io,120
```

The window displays this hierarchically with:
- First column (Name) as row label
- Other columns as data cells
- Optional grouping/hierarchy based on content
- Filter toolbar for pattern matching

## Performance Tips

1. **Large CSV files**: Use `data` (with column index) instead of `get` for speed
2. **Row iteration**: Cache row/column counts to avoid repeated calls
3. **Filtering**: Clear filters when done to restore full view
4. **Selection**: Get selection list once and cache for multiple uses

## Integration with Other Tools

Organized text window is used for:

- **Coverage reports**: Functional/line/statement coverage data
- **Test results**: Pass/fail status for test suites
- **Lint reports**: Code violations and warnings
- **Simulation statistics**: Metrics and performance data

## Related Skills

- **findAndReplaceWin-tcl-commands**: For text search within windows
- **Visualizer Tcl commands (base)**: For window management and data export
