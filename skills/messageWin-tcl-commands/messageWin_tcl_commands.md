# Message Window Tcl Command Reference

## Overview

The Message window displays all simulator and tool messages, including errors, warnings, coverage reports, assertion pass/fail notifications, and UVM messages. Commands allow filtering, sorting, and navigating through messages.

**Window type**: `messageWin`  
**Global handler**: `gTclMsg`  
**Module**: `messageWin.cxx`

## Message Flow

Messages accumulate as the simulation progresses. The message window:
- Displays all messages from the current simulation session
- Allows filtering by multiple criteria (severity, category, scope, time)
- Sorts by any column (time, severity, file, etc.)
- Persists across simulation phases

## Filtering Mechanisms

### Severity Filtering

Severity levels form a hierarchy:

```
Info < Debug < Note < Warning < Error
```

```tcl
# Show errors and higher (just errors)
gTclMsg severity on error

# Show warnings and higher (warnings, errors)
gTclMsg severity on warning

# Show everything
gTclMsg severity on info

# Clear filter
gTclMsg severity off
```

All messages at or above the specified level are displayed.

### Category Filtering

Categories are independent (not hierarchical):

```tcl
# Show coverage messages
gTclMsg category on coverage

# Show assertion messages
gTclMsg category on assertion

# Show formal verification messages
gTclMsg category on formal

# Multiple categories (if supported, or apply separately)
gTclMsg category on coverage
gTclMsg category on assertion    # may override or add

# Clear category filter
gTclMsg category off
```

Category filtering is independent of severity filtering; both apply.

### Scope and File Filtering

Filter messages originating from specific scopes or files:

```tcl
# Show messages from DUT scope only
gTclMsg scope /top/dut

# Show messages from design.v file only
gTclMsg file design.v

# Show messages from a testbench file
gTclMsg file testbench.sv
```

Scope paths must be exact; wildcards not supported. Filenames match against the source file path.

### Time-based Filtering

Filter messages within a time range:

```tcl
# Show messages from 1000ns onward
gTclMsg time 1000ns

# Time zero (start of simulation)
gTclMsg time 0ns

# Convert to time spec
gTclMsg time 5us
gTclMsg time 100ms
```

### Message ID Filtering

Filter by specific message ID (if supported):

```tcl
# Show messages with ID ASRT001
gTclMsg msgid "ASRT001"

# Show messages matching pattern
gTclMsg msgid "*_FAIL"
```

## UVM Verbosity

Control visibility of UVM messages by verbosity level:

```tcl
# Show UVM messages at debug level and below (verbose)
gTclMsg uvmverbosity debug

# Show UVM messages at info level and below
gTclMsg uvmverbosity info

# Show only critical UVM messages
gTclMsg uvmverbosity error

# Show all UVM messages
gTclMsg uvmverbosity full
```

UVM verbosity is only meaningful in UVM-based testbenches.

## Column Management

### Hide/Show Columns

```tcl
# Hide the time column to focus on content
gTclMsg hide time

# Hide file location to reduce width
gTclMsg hide file
gTclMsg hide line

# Show previously hidden columns
gTclMsg show time
gTclMsg show file

# Hide everything except message text
gTclMsg hide time
gTclMsg hide severity
gTclMsg hide category
gTclMsg hide scope
gTclMsg hide file
gTclMsg hide line
```

Available columns: `time`, `severity`, `category`, `scope`, `file`, `line`, `message`, `id`

### Sort By Column

```tcl
# Sort by time (earliest first)
gTclMsg sort time asc

# Sort by time (latest first)
gTclMsg sort time desc

# Sort by severity (most severe first)
gTclMsg sort severity desc

# Sort by file name
gTclMsg sort file asc

# Sort by message text (alphabetical)
gTclMsg sort message asc
```

## Querying Messages

### Get Message Properties

```tcl
# Get severity of message at index 0
set sev [$mw get 0 severity]

# Get full text
set text [$mw get 0 text]

# Get time
set time [$mw get 0 time]

# Get file and line
set file [$mw get 0 file]
set line [$mw get 0 line]

# Get scope
set scope [$mw get 0 scope]

# Get category
set cat [$mw get 0 category]

# Get message ID
set id [$mw get 0 id]
```

Properties depend on implementation; some may be empty or unavailable.

### Iterate Over Messages

```tcl
# Count/examine messages (mechanism depends on implementation)
# This is a pseudo-code pattern; actual iteration depends on available commands

# If a count command is available:
set count [gTclMsg count]
for {set i 0} {$i < $count} {incr i} {
    set text [$mw get $i text]
    puts "Message $i: $text"
}
```

## Complete Example: Debug Workflow

```tcl
# Open message window (usually auto-open during simulation)

# Step 1: Filter to errors only
gTclMsg severity on error
gTclMsg category on assertion

# Step 2: Filter to a specific scope
gTclMsg scope /top/dut

# Step 3: Sort by time (latest first) to see end-of-test failures
gTclMsg sort time desc

# Step 4: Hide columns to see message text clearly
gTclMsg hide file
gTclMsg hide line
gTclMsg show severity
gTclMsg show time
gTclMsg show message

# Step 5: Examine first failure
set sev [$mw get 0 severity]
set time [$mw get 0 time]
set text [$mw get 0 text]
puts "Error at $time: $text"

# Step 6: Filter to a specific time window
gTclMsg time 1000ns       # messages after 1000ns

# Step 7: Coverage report filter
gTclMsg severity off      # clear severity filter
gTclMsg category on coverage
gTclMsg time 0ns          # show all coverage

# Step 8: Reset to show all
gTclMsg severity off
gTclMsg category off
gTclMsg scope ""
gTclMsg file ""
gTclMsg time 0ns
```

## Advanced Patterns

### Find Assertion Failures

```tcl
gTclMsg severity on error
gTclMsg category on assertion

# First error message:
set msg [$mw get 0 text]
puts "First assertion failure: $msg"
```

### Review Coverage Metrics

```tcl
gTclMsg category on coverage
gTclMsg severity off      # clear severity to show all

# Examine all coverage messages
set count [gTclMsg count]
for {set i 0} {$i < $count} {incr i} {
    set time [$mw get $i time]
    set text [$mw get $i text]
    puts "Coverage at $time: $text"
}
```

### Scope-specific Debugging

```tcl
# Isolate messages from a specific module instance
gTclMsg scope /top/dut/controller

# Show errors in that scope
gTclMsg severity on error

# View related messages
set text [$mw get 0 text]
puts "Error in controller: $text"
```

### Post-Simulation Analysis

```tcl
# After simulation completes
# Show all errors and warnings
gTclMsg severity on warning

# Sort by file to group related messages
gTclMsg sort file asc

# Hide time to focus on problem locations
gTclMsg hide time

# Export to file manually or via script
```

## Error Handling

Most message commands silently succeed:

- Invalid scope path → filtered (no messages).
- Non-existent file → filtered (no messages).
- Invalid column name → ignored.
- Invalid time spec → defaults to start time.

Wrap in `catch` if needed:

```tcl
if {[catch {gTclMsg scope /nonexistent} err]} {
    puts "Scope error: $err"
}
```

## Performance Considerations

1. **Large message sets**: Hide unnecessary columns to reduce UI redraw.
2. **Time filtering**: Apply time bounds to reduce visible messages.
3. **Category filtering**: Narrow to specific categories for faster rendering.
4. **Sorting**: Sorting a large message set may be slow; sort conservatively.

## Integration with Simulation

Message window tracks simulation state:

- **Before simulation**: Message window may be empty or show compile errors.
- **During simulation**: Messages accumulate in real-time.
- **After simulation**: All messages remain; can be filtered and sorted.
- **New simulation**: Messages from previous run may persist; restart/reload the tool to clear.

## Related Skills

- **Visualizer Tcl commands (base)**: For general window control.
- **wavewin-tcl-commands**: For analyzing signals mentioned in error messages.
- **Assertion tree**: For detailed assertion failure analysis.
