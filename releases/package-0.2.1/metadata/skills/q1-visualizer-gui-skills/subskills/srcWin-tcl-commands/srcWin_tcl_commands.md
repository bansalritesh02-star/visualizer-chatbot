# Source Window Tcl Command Reference

## Overview

The Source window displays design source files with full support for Verilog, VHDL, SystemVerilog, and other languages. Commands enable file navigation, text selection, code folding, tagging, and Value Annotation (VA) for runtime inspection.

**Window type**: `srcWin`  
**Module**: `srcWin.cxx`

## Architecture

The source window is the primary code viewer and supports:

- **Multi-file navigation**: Open multiple files, jump between them
- **Syntax highlighting**: Language-aware highlighting (Verilog, VHDL, etc.)
- **Code folding**: Collapse/expand procedural blocks and structures
- **Text selection**: Select and query character ranges
- **Tagging**: Mark breakpoints and other annotations on lines
- **Value Annotation**: Display runtime signal values inline
- **File comparison**: Side-by-side diff view (if supported)

## Complete Command Reference

All 28 source window commands:

```
activate          compare           dumpvpt           dump_all
fold              get               getblockinfo      getlanguage
getfile           getselinfo        getselendchar     getsellinenum
getselstartchar   gettext           goto              hide
inactive          islocked          isvaenabled       list
lock              select            setdefault        setfile
setlanguage       show              tag               toggleva
top
```

## File Operations

### setfile
Opens a source file for viewing.

```tcl
$sw setfile "/path/to/file.v"
$sw setfile "relative/path/design.vhdl"
```

**Parameters**: File path (absolute or relative)  
**Returns**: Nothing  
**Side effects**: Loads file, resets view position to top

### getfile
Query the currently open file.

```tcl
set current_file [$sw getfile]
# Returns: "/path/to/current/file.v"
```

**Returns**: Full file path  

### list
List all open source windows in the session.

```tcl
set src_windows [$sw list]
# Returns: list of window handles
foreach w $src_windows {
    puts "Window: [$w getfile]"
}
```

**Returns**: List of source window handles

## Navigation

### goto
Jump to a specific line in the current file.

```tcl
$sw goto 100           # Jump to line 100
$sw goto 1             # Jump to beginning
```

Line numbers are 1-indexed. The view centers on the target line.

**Parameters**: Line number (integer)  
**Returns**: Nothing  
**Side effects**: Scrolls view to line, clears current selection

### top
Jump to the beginning of the file (line 1).

```tcl
$sw top
```

**Parameters**: None  
**Returns**: Nothing

### activate
Bring the source window to focus.

```tcl
$sw activate
```

Useful after batch operations to show results.

## Text Selection and Content Querying

### select
Select a range of text by position.

```tcl
# Select from (line 10, char 5) to (line 10, char 25)
$sw select 10 5 10 25

# Select multiple lines
$sw select 100 0 105 80   # from line 100 start to line 105, char 80

# Select by other window's selection
set line [$sw getsellinenum]
set start [$sw getselstartchar]
set end [$sw getselendchar]
$sw select $line $start $line $end
```

**Parameters**: `<line1> <char1> <line2> <char2>`  
Positions are 1-indexed (line 1, char 1 is the first character).

### gettext
Get the full text of a line.

```tcl
set line_10 [$sw gettext 10]
set line_42 [$sw gettext 42]
```

**Parameters**: Line number  
**Returns**: Text string (including newline if applicable)

### get
Get a single character at a specific position.

```tcl
set char [$sw get 10 5]
# Returns: single character at line 10, char position 5
```

**Parameters**: `<line> <char>`  
**Returns**: Single character string

### Selection Info

Query the current selection:

```tcl
# Get structured selection info
set sel_info [$sw getselinfo]

# Get individual properties
set line [$sw getsellinenum]
set start_char [$sw getselstartchar]
set end_char [$sw getselendchar]
```

**getselinfo** — Returns: Structured info (format implementation-dependent)  
**getsellinenum** — Returns: Integer line number of selection  
**getselstartchar** — Returns: Integer char position (start)  
**getselendchar** — Returns: Integer char position (end)

## Code Block Operations

### Code Folding

Collapse and expand code blocks (procedures, modules, conditions, loops).

```tcl
# Enable code folding mode
$sw fold on

# Disable code folding
$sw fold off

# Toggle fold at a specific line
$sw fold 100      # Toggle fold state for block at line 100
```

**Parameters**: `on` | `off` | `<line_number>`  
**Returns**: Nothing

### getblockinfo
Query information about a code block.

```tcl
set block [$sw getblockinfo 50]
# Returns: Block structure info (start line, end line, depth, state, etc.)
```

Useful for understanding code structure before folding.

**Parameters**: Line number (any line in the block)  
**Returns**: Block info (structure depends on language and parser)

## Tagging and Marking

### tag
Add or remove tags (breakpoints, markers) on specific lines.

```tcl
# Set a breakpoint
$sw tag -line 50 -type breakpoint

# Add a marker
$sw tag -line 100 -type mark

# Clear all tags on a line
$sw tag -line 50 -type clear

# Multiple tags on same line (if supported)
$sw tag -line 50 -type breakpoint
$sw tag -line 50 -type mark
```

**Parameters**: 
- `-line <line_num>` — Required, 1-indexed
- `-type <tag_type>` — breakpoint, mark, clear, etc.

**Common tag types**:
- `breakpoint` — Debugger breakpoint
- `mark` — User marker for reference
- `clear` — Clear all tags

**Returns**: Nothing

**Note**: Breakpoints only function in debug mode; tags are persistent across commands.

## Value Annotation (VA)

Value Annotation displays runtime signal values inline in the source code during simulation. This is particularly useful for:
- Verifying signal assignments
- Debugging sequential logic
- Understanding value flow through logic

### toggleva
Enable or disable Value Annotation.

```tcl
# Enable VA
$sw toggleva on

# Disable VA
$sw toggleva off

# Toggle current state
$sw toggleva
```

**Parameters**: `on` | `off` | (empty to toggle)  
**Returns**: Nothing  
**Prerequisites**: Active simulation with signals loaded

### isvaenabled / getvastate
Query whether Value Annotation is enabled.

```tcl
set va_enabled [$sw isvaenabled]
if {$va_enabled} {
    puts "Value Annotation is active"
}

# Alternative (same result)
set state [$sw getvastate]
```

**Returns**: `1` (enabled) or `0` (disabled)

## File Comparison

### compare
Open a comparison view between two source files.

```tcl
$sw compare "old_design.v" "new_design.v"
$sw compare "/path/to/v1.vhdl" "/path/to/v2.vhdl"
```

**Parameters**: Two file paths  
**Returns**: Comparison result (usually empty on success)  
**Note**: Read-only view; files are not modified

Highlights differences between files side-by-side.

## File State

### lock / islocked
Lock or query the locked state of the current file.

```tcl
# Lock file (prevent accidental modifications in some contexts)
$sw lock

# Check if locked
set locked [$sw islocked]
if {$locked} {
    puts "File is locked"
}
```

**Returns**: Nothing (lock); `1` or `0` (islocked)

### setdefault
Mark this source window as the default for future operations.

```tcl
$sw setdefault
```

When multiple source windows are open, the default is used for operations that don't specify a window.

## Language Configuration

### setlanguage
Set the language mode for syntax highlighting and parsing.

```tcl
$sw setlanguage verilog
$sw setlanguage vhdl
$sw setlanguage automatic   # Auto-detect from file extension
```

**Parameters**: `verilog` | `vhdl` | `automatic` | other languages  
**Returns**: Nothing  
**Effect**: Changes syntax highlighting and parsing behavior

### getlanguage
Query the current language mode.

```tcl
set lang [$sw getlanguage]
# Returns: "verilog" or "vhdl" or other
```

**Returns**: Language string

## Window Control

### show / hide
Show or hide the source window (dock/undock-like behavior).

```tcl
$sw show    # Make window visible
$sw hide    # Hide window
```

**Returns**: Nothing

### inactive
Mark window as inactive (implementation-specific).

```tcl
$sw inactive
```

## Debugging / Export

### dumpvpt / dump_all
Export state or coverage information for offline analysis.

```tcl
$sw dumpvpt "/tmp/debug.txt"       # Dump debug info
$sw dump_all "/tmp/full_state.txt" # Dump complete state
```

**Parameters**: Output file path  
**Returns**: Nothing  
**Side effects**: Creates/overwrites file

Useful for post-simulation analysis and debugging workflows.

## Complete Workflow Example

```tcl
# Open source window (usually auto-open)
view source

# Get handle
set sw [window info -name "source"]

# Load a design file
$sw setfile "rtl/cpu_alu.v"

# Jump to the ALU operation handler (line 200)
$sw goto 200

# Enable Value Annotation to see runtime values
$sw toggleva on

# Select the line with the operation decode
$sw select 200 0 200 80

# Get the selected line text
set line_text [$sw gettext 200]
puts "ALU decode: $line_text"

# Set breakpoints for debugging
$sw tag -line 200 -type breakpoint
$sw tag -line 220 -type breakpoint

# Enable code folding to collapse irrelevant sections
$sw fold on

# Compare with a previous version
$sw compare "rtl/cpu_alu_v1.v" "rtl/cpu_alu_v2.v"

# Mark the file as default for further operations
$sw setdefault

# Later, dump debug info for analysis
$sw dumpvpt "/tmp/alu_debug.txt"
```

## Performance Tips

1. **Large files**: Use `goto` to jump instead of scrolling; much faster.
2. **Selection**: Select specific ranges instead of entire lines when querying.
3. **VA performance**: Disable VA (`toggleva off`) if simulation slows significantly.
4. **Code folding**: Enable folding only when navigating large blocks.
5. **Multiple windows**: Use `list` sparingly; query handles once and cache.

## Integration with Waveform and Other Tools

Source window coordinates with:

- **Wave window**: Jump to signals in wave from source
- **Assertion tree**: Navigate to assertion source definition
- **Design search**: Open search results in source
- **Coverage**: Highlight covered/uncovered lines

## Error Handling

Most source commands silently succeed or return empty on error:

- Non-existent line → silently ignored or error (depends on command)
- Invalid file path → file not found error or silent
- Out-of-range selection → clamped or ignored

Wrap in `catch` for robust error handling:

```tcl
if {[catch {$sw goto $line} err]} {
    puts "Error navigating to $line: $err"
}
```

## Related Skills

- **searchWin-tcl-commands**: For navigating to source from design search
- **findAndReplaceWin-tcl-commands**: For text search across source files
- **assertionTreeWin-tcl-commands**: For jumping to assertion definitions
- **Visualizer Tcl commands (base)**: For window management and file operations
