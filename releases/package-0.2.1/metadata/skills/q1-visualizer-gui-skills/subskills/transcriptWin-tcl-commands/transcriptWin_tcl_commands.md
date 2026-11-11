# Transcript Window Tcl Command Reference

## Overview

The Transcript window provides an interactive REPL (Read-Eval-Print Loop) for executing Tcl commands directly within Visualizer, with command history, output display, and error reporting. It also supports tagging/coloring of output.

**Window type**: `transcriptWin`  
**Module**: `transcriptWin.cxx`

## Complete Command Reference

All 7 transcript commands:

```
cget                  configure             GetToolbars           InvokeMenu
InvokeToolbar        InvokeAction          tag
```

## Interactive Execution

The Transcript window is primarily an interactive tool where you:

1. **Type Tcl commands** directly in the input area
2. **Press Enter** to execute
3. **View output** in the text area above
4. **Use arrow keys** to navigate command history
5. **Copy/paste results** as needed

Examples of direct usage:

```tcl
# In the transcript window, type:
set my_var "hello"
puts $my_var
wave add -radix hex clk reset
window list
source /path/to/my_script.tcl
```

## Command Tagging

### tag
Configure transcript text tags (colors, styles).

```tcl
# Configure tag colors
$tw tag configure command -foreground blue
$tw tag configure result -foreground green
$tw tag configure error -foreground red
$tw tag configure warning -foreground orange
```

This allows customizing the appearance of different message types.

**Parameters**: `configure <tagname> -foreground <color>`  
**Tag names**: `command`, `result`, `error`, `warning`, `info`, etc.  
**Colors**: `red`, `blue`, `green`, `black`, `white`, `gray`, etc.  
**Returns**: Nothing

Common tag configurations:

```tcl
# Error messages in red
$tw tag configure error -foreground red

# Warnings in orange  
$tw tag configure warning -foreground orange

# User commands in blue
$tw tag configure command -foreground blue

# Results in green
$tw tag configure result -foreground green

# Information in gray
$tw tag configure info -foreground gray
```

## Window Configuration

### cget / configure
Query or set transcript configuration.

```tcl
set font [$tw cget -font]
$tw configure -font "Courier 12"
```

Standard window configuration options.

## Standard Commands

### GetToolbars / InvokeMenu / InvokeToolbar / InvokeAction
Standard window management commands (system-level).

```tcl
set toolbars [$tw GetToolbars]
$tw InvokeMenu "Edit->Clear"
$tw InvokeToolbar "Clear"
```

## Complete Workflow Example

```tcl
# The transcript window is usually already open when Visualizer starts

# Get handle
set tw [window info -name "Transcript"]

# Step 1: Customize tag colors for better readability
$tw tag configure command -foreground blue
$tw tag configure error -foreground red
$tw tag configure result -foreground darkgreen
$tw tag configure warning -foreground orange

# Step 2: Now execute commands (type directly in window):
# > set my_var 123
# > puts "The value is: $my_var"
# > wave add clk reset

# Step 3: View command history with up/down arrows
# > <up arrow>  # Recalls previous command
# > <down arrow>  # Next command

# Step 4: Run a script
# > source "run_test.tcl"

# Step 5: Execute design-specific commands
# > wave add -radix hex /top/dut/data[31:0]
# > view assertion
# > assertion tree goto 10

# Step 6: Query window state
# > window list
# > window info -name "Wave"

# Step 7: Run Tcl scripts on the fly
# > foreach signal {clk reset data} {
#     wave add $signal
#   }

# Step 8: Clear transcript if needed
# > click Edit menu → Clear  (or via programmatic command if available)
```

## Common Transcript Usage Patterns

### Running Tcl Scripts

```tcl
# Execute an external Tcl script
source "/home/user/visualizer_scripts/setup.tcl"
source "/work/test_suite/run_test.tcl"
```

### Executing Visualizer Commands

```tcl
# Open windows
view wave
view assertion
view schematic

# Add signals
wave add -radix hex clk reset data[31:0]

# Navigate
wave goto 1000ns
assertion goto 5

# Configure tools
set w [window info -name "Wave"]
$w zoomfull
```

### Batch Processing

```tcl
# Run multiple commands in sequence
for {set i 0} {$i < 10} {incr i} {
    wave add signal_$i
}

# Iterate over windows
foreach w [window list] {
    puts "Window: $w"
}
```

### Debugging Tcl Scripts

```tcl
# Test individual commands interactively
set var [window info -name "Wave"]
$var add clk

# Check results
puts $var

# Modify and retry
$var zoomfull
```

## Command History

The transcript window maintains command history:

- **Up arrow**: Recall previous command
- **Down arrow**: Next command in history
- **Ctrl+R**: Search history (if supported)
- **Editing**: Modify recalled command before re-executing

Example:

```tcl
# Type and execute first command
# > wave add clk

# Type different command
# > wave add reset

# Press up arrow twice to get back to first command
# > wave add clk

# Edit it (append):
# > wave add clk data[7:0]

# Execute modified version
```

## Output Formatting

The transcript displays:
- **Commands**: Preceded by `>` prompt
- **Results**: Command output, formatted with tags
- **Errors**: Error messages in red (or configured color)
- **System messages**: Visualizer messages in configured style

Example output:

```
> set my_var 42
42
> puts "Value: $my_var"
Value: 42
> wave add nonexistent_signal
Error: signal not found
> wave list
{clk reset data}
```

## Integration with Visualizer

The transcript is tightly integrated with Visualizer:

- **Global variables**: Access all Visualizer-set variables
- **All windows**: Can command any open window
- **Tcl extensions**: All Visualizer Tcl extensions available
- **Error handling**: Errors display in red; script continues (unless fatal)
- **Performance**: Commands execute immediately; no caching

Example:

```tcl
# Access Visualizer variables
puts $env(QUESTA_HOME)

# Command any open window
set w [window info -name "Wave"]
$w zoomfull

# Use Visualizer-specific commands
view wave
wave add clk
assertion expand -all
```

## Best Practices

1. **Test commands interactively** before putting in scripts
2. **Use source** for complex multi-command workflows
3. **Save useful scripts** for reuse with source command
4. **Check results** immediately after command execution
5. **Use history** to refine commands iteratively
6. **Clear regularly** to keep transcript manageable
7. **Tag commands** appropriately for readability

## Performance Tips

1. **Batch commands**: Use scripts (source) instead of one-by-one typing
2. **History search**: Navigate efficiently with up/down arrows
3. **Clear transcript**: Reduces memory usage for long sessions
4. **Output control**: Minimize verbose output with proper tagging

## Related Skills

- **Visualizer Tcl commands (base)**: For all available Tcl commands
- All window-specific skills: For commands specific to individual windows
- **findAndReplaceWin-tcl-commands**: For text search in transcript
