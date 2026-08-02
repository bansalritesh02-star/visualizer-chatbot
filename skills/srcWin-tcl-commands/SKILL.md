---
name: srcWin-tcl-commands
description: >-
  Source window Tcl commands for Questa/Siemens Visualizer (srcWin).
  Use when the user asks about source code viewing, file navigation, code folding,
  text selection, breakpoint/tag management, or value annotation (VA) in the source editor.
---

# Source Window Tcl Commands

## When to use

Apply this skill for **source code viewing and navigation**. Commands enable opening files, jumping to specific lines, selecting text, folding code blocks, tagging lines, toggling value annotation, and querying source content.

## Execution path

1. **Open the Source window** via `view source` or menu (usually auto-open).
2. **Get window handle** (global or window-specific).
3. **Navigate files and content**:
   ```tcl
   $sw setfile "design.v"
   $sw goto 42
   $sw select 42 5 42 15
   ```
4. **Query and manipulate**:
   ```tcl
   $sw gettext 42
   $sw getselinfo
   $sw tag -line 10 -type breakpoint
   ```
5. **Control view state**:
   ```tcl
   $sw fold
   $sw toggleva on
   ```

## Standard workflow

```
- [ ] Open source window: view source
- [ ] Load file: $sw setfile "filename.v"
- [ ] Navigate: $sw goto <line_number>
- [ ] Select text: $sw select <line> <char> <line> <char>
- [ ] Query content: $sw gettext <line> | $sw get <line> <char>
- [ ] Tag lines: $sw tag -line <N> -type breakpoint
- [ ] Enable annotations: $sw toggleva on
- [ ] View state: $sw getfile | $sw getlanguage
```

## Command syntax

Source window commands use the window handle. Structure:

```tcl
$sw <subcommand> [switches] [args...]
```

Examples:
```tcl
$sw activate
$sw setfile "rtl/top.v"
$sw goto 100
$sw select 100 0 100 20
$sw gettext 100
$sw get 100 5
$sw getselinfo
$sw tag -line 50 -type breakpoint
$sw tag -line 50 -type clear
$sw fold on
$sw fold off
$sw toggleva on
$sw toggleva off
$sw getvastate
$sw islocked
$sw compare "file1.v" "file2.v"
$sw setlanguage verilog
$sw getlanguage
```

## Quick command map

| Goal | Command |
|------|---------|
| Open/set file | `$sw setfile <filename>` |
| Get current file | `$sw getfile` |
| Jump to line | `$sw goto <line>` |
| Jump to top | `$sw top` |
| Activate window | `$sw activate` |
| Select text | `$sw select <line1> <char1> <line2> <char2>` |
| Get selection info | `$sw getselinfo` |
| Get text at line | `$sw gettext <line>` |
| Get character | `$sw get <line> <char>` |
| Get selection start char | `$sw getselstartchar` |
| Get selection end char | `$sw getselendchar` |
| Get selection line | `$sw getsellinenum` |
| Tag line | `$sw tag -line <N> -type <type>` |
| Fold/unfold | `$sw fold on\|off` |
| Code folding info | `$sw getblockinfo <line>` |
| Toggle Value Annotation | `$sw toggleva on\|off` |
| Get VA state | `$sw toggleva` or `$sw getvastate` |
| Compare files | `$sw compare <file1> <file2>` |
| Lock file | `$sw lock` |
| Check if locked | `$sw islocked` |
| Set language | `$sw setlanguage verilog\|vhdl` |
| Get language | `$sw getlanguage` |
| Hide/Show window | `$sw hide\|$sw show` |
| List windows | `$sw list` |

## Command Detail

### File Operations

#### setfile
- **Parameters**: `<filename>`
- **Description**: Open and display the specified source file.
- **Returns**: Nothing
- **Example**: `$sw setfile "/home/design/rtl/top.v"`

#### getfile
- **Description**: Get the currently open file path.
- **Returns**: File path string
- **Example**: `set current_file [$sw getfile]`

#### list
- **Description**: List all open source windows.
- **Returns**: List of window handles
- **Example**: `set windows [$sw list]`

### Navigation

#### goto
- **Parameters**: `<line_number>`
- **Description**: Jump to and center view on the specified line (1-indexed).
- **Returns**: Nothing
- **Example**: `$sw goto 42` — jump to line 42

#### top
- **Description**: Jump to the top of the file.
- **Returns**: Nothing
- **Example**: `$sw top`

#### activate
- **Description**: Bring source window to focus.
- **Returns**: Nothing
- **Example**: `$sw activate`

### Text Selection and Querying

#### select
- **Parameters**: `<line1> <char1> <line2> <char2>`
- **Description**: Select text range from (line1, char1) to (line2, char2). Line/char are 1-indexed.
- **Returns**: Nothing
- **Example**: `$sw select 10 5 10 25` — select chars 5-25 on line 10

#### getselinfo
- **Description**: Get information about current selection.
- **Returns**: Selection details (implementation-specific)
- **Example**: `set sel_info [$sw getselinfo]`

#### getselstartchar
- **Description**: Get starting character position of selection.
- **Returns**: Integer char position
- **Example**: `set start_char [$sw getselstartchar]`

#### getselendchar
- **Description**: Get ending character position of selection.
- **Returns**: Integer char position
- **Example**: `set end_char [$sw getselendchar]`

#### getsellinenum
- **Description**: Get line number of selection.
- **Returns**: Integer line number
- **Example**: `set sel_line [$sw getsellinenum]`

#### gettext
- **Parameters**: `<line>`
- **Description**: Get full text content of the specified line.
- **Returns**: Text string
- **Example**: `set line_text [$sw gettext 42]`

#### get
- **Parameters**: `<line> <char>`
- **Description**: Get character at specified position.
- **Returns**: Single character
- **Example**: `set char [$sw get 10 5]` — get char at line 10, position 5

### Tagging and Marking

#### tag
- **Parameters**: `-line <line_num>` `-type <tag_type>` `[other options]`
- **Tag types**: `breakpoint`, `clear`, `mark`, etc.
- **Description**: Add or remove tags (breakpoints, markers) on a line.
- **Returns**: Nothing
- **Example**: 
  - `$sw tag -line 50 -type breakpoint` — set breakpoint
  - `$sw tag -line 50 -type clear` — remove all tags
  - `$sw tag -line 50 -type mark` — add marker

### Code Folding

#### fold
- **Parameters**: `on` | `off` | `<line>`
- **Description**: Enable/disable code folding, or fold/unfold block at line.
- **Returns**: Nothing
- **Example**: 
  - `$sw fold on` — enable folding mode
  - `$sw fold off` — disable folding mode
  - `$sw fold 100` — toggle fold at line 100

#### getblockinfo
- **Parameters**: `<line>`
- **Description**: Get information about code block (foldable region) at line.
- **Returns**: Block info (start/end lines, fold state, etc.)
- **Example**: `set block_info [$sw getblockinfo 50]`

### Value Annotation (VA)

#### toggleva
- **Parameters**: `on` | `off` | (toggle)
- **Description**: Enable/disable Value Annotation (shows variable values from simulation).
- **Returns**: Nothing
- **Example**: 
  - `$sw toggleva on` — enable VA
  - `$sw toggleva off` — disable VA
  - `$sw toggleva` — toggle current state

#### isvaenabled / getvastate
- **Description**: Check if Value Annotation is enabled.
- **Returns**: `0` (disabled) or `1` (enabled)
- **Example**: `set va_state [$sw isvaenabled]`

### File Management

#### compare
- **Parameters**: `<file1> <file2>`
- **Description**: Compare two source files and highlight differences.
- **Returns**: Comparison result
- **Example**: `$sw compare "old_design.v" "new_design.v"`

#### lock / islocked
- **Description**: Lock file from editing or query lock state.
- **Returns**: Lock state
- **Example**: `$sw lock` — lock current file; `set locked [$sw islocked]`

#### setdefault
- **Description**: Set this window as the default source window.
- **Returns**: Nothing
- **Example**: `$sw setdefault`

### Language Configuration

#### setlanguage
- **Parameters**: `verilog` | `vhdl` | `automatic`
- **Description**: Set language for syntax highlighting and parsing.
- **Returns**: Nothing
- **Example**: `$sw setlanguage vhdl`

#### getlanguage
- **Description**: Get current language setting.
- **Returns**: Language string
- **Example**: `set lang [$sw getlanguage]`

### Window Control

#### show / hide
- **Description**: Show or hide the source window.
- **Returns**: Nothing
- **Example**: `$sw show` — make window visible; `$sw hide` — hide window

### Debugging/Analysis

#### dumpvpt / dump_all
- **Parameters**: `<filename>` (for dumpvpt)
- **Description**: Dump state/coverage information to file for analysis.
- **Returns**: Nothing
- **Example**: `$sw dumpvpt "/tmp/debug.txt"` — export debug info

## Complete Example: Workflow

```tcl
# Open source window
view source

# Get handle
set sw [window info -name "source"]

# Step 1: Load file
$sw setfile "rtl/controller.v"

# Step 2: Jump to interesting location
$sw goto 150

# Step 3: Enable value annotation to see simulation values
$sw toggleva on

# Step 4: Select a line of code
$sw select 150 0 150 50

# Step 5: Get selected text
set sel_info [$sw getselinfo]
puts "Selected: $sel_info"

# Step 6: Set breakpoint for debugging
$sw tag -line 150 -type breakpoint

# Step 7: Get full line content
set line_content [$sw gettext 150]
puts "Line 150: $line_content"

# Step 8: Compare with previous version
$sw compare "rtl/controller_v1.v" "rtl/controller_v2.v"

# Step 9: Enable code folding
$sw fold on

# Step 10: Get block info for folding
set block_info [$sw getblockinfo 100]
```

## Constraints & Notes

- Line and character positions are 1-indexed (line 1 is the first line).
- Value Annotation requires an active simulation with loaded signals.
- File paths must be absolute or relative to the Visualizer working directory.
- Folding is language-dependent; not all languages support it equally.
- Comparison is read-only; no actual file modification occurs.
- Very large files (>100k lines) may have slow navigation; use goto for jumps.

## Integration with MCP Tools

Source window integrates with:

- **`_get_source_content`**: Fetch file content via MCP
- **`_goto_source`**: Navigate to specific source location
- **Design search**: Jump to search results in source

## Full Reference

For complete details on command behavior, edge cases, and VA integration, read [srcWin_tcl_commands.md](srcWin_tcl_commands.md).
