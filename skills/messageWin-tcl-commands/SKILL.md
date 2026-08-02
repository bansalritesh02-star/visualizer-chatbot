---
name: messageWin-tcl-commands
description: >-
  Message Window Tcl commands for Questa/Siemens Visualizer (messageWin).
  Use when the user asks about message viewing: filter by severity, category, time,
  scope, file, UVM verbosity, or configure message columns.
---

# Message Window Tcl Commands

## When to use

Apply this skill for **message and log filtering** operations. Commands enable viewing and filtering simulator output, warnings, errors, and UVM messages.

## Execution path

1. **Open the Message window** via `view messages` or menu (usually auto-opened during simulation).
2. **Get window handle** (global handler `gTclMsg` or window-specific).
3. **Configure message view** via:
   ```tcl
   gTclMsg severity on error
   gTclMsg category on coverage
   gTclMsg uvmverbosity high
   ```
4. **Filter and manage** messages:
   ```tcl
   gTclMsg scope /top/dut
   gTclMsg file design.v
   gTclMsg get <index> <property>
   ```

## Standard workflow

```
- [ ] Open message window (usually auto-open)
- [ ] Configure column visibility: various column commands
- [ ] Set severity filter: severity on <level>
- [ ] Set category filter: category on <type>
- [ ] Set time filter: time
- [ ] Set scope filter: scope <path>
- [ ] View filtered messages: get <index> <property>
```

## Command syntax

Message commands use the global `gTclMsg` handler. Structure:

```tcl
gTclMsg <subcommand> [switches] [args...]
```

Examples:
```tcl
gTclMsg severity on error
gTclMsg category on coverage
gTclMsg uvmverbosity high
gTclMsg scope /top/dut
gTclMsg file design.v
gTclMsg time 1000ns
gTclMsg get 0 severity
```

## Quick command map

| Goal | Command |
|------|---------|
| Filter by severity | `gTclMsg severity on <level>` |
| Filter by category | `gTclMsg category on <type>` |
| Filter by UVM verbosity | `gTclMsg uvmverbosity <level>` |
| Filter by time | `gTclMsg time <time_spec>` |
| Filter by scope | `gTclMsg scope <path>` |
| Filter by file | `gTclMsg file <filename>` |
| Filter by message ID | `gTclMsg msgid <id>` |
| Get message property | `gTclMsg get <idx> <property>` |
| Show all messages | `gTclMsg clear` |
| Hide column | `gTclMsg hide <column>` |
| Show column | `gTclMsg show <column>` |
| Sort by column | `gTclMsg sort <column>` |

## Command Detail

### severity
- **Parameters**: `on <level>` | `off`
- **Levels**: `error`, `warning`, `info`, `debug`, `note`, `all`
- **Description**: Filter messages by severity level. `on` shows specified level and higher; `off` clears filter.
- **Returns**: Nothing
- **Example**: `gTclMsg severity on error` — show errors and warnings

### category
- **Parameters**: `on <type>` | `off`
- **Types**: `coverage`, `assertion`, `debug`, `flow`, `lint`, `formal`, `all`
- **Description**: Filter messages by category/type.
- **Returns**: Nothing
- **Example**: `gTclMsg category on coverage` — show coverage messages

### uvmverbosity
- **Parameters**: `<level>`
- **Levels**: `low`, `medium`, `high`, `full`, `debug`
- **Description**: Set UVM message verbosity level.
- **Returns**: Nothing
- **Example**: `gTclMsg uvmverbosity high` — show high-verbosity UVM messages

### time
- **Parameters**: `<time_specification>`
- **Description**: Filter messages by time range.
- **Returns**: Nothing
- **Example**: `gTclMsg time 1000ns` — show messages from 1000ns onward

### scope
- **Parameters**: `<scope_path>` | `""` (clear)
- **Description**: Filter messages to a specific scope.
- **Returns**: Nothing
- **Example**: `gTclMsg scope /top/dut` — show messages from /top/dut

### file
- **Parameters**: `<filename>`
- **Description**: Filter messages from a specific source file.
- **Returns**: Nothing
- **Example**: `gTclMsg file design.v` — show messages from design.v

### msgid
- **Parameters**: `<message_id>`
- **Description**: Filter messages by message ID.
- **Returns**: Nothing
- **Example**: `gTclMsg msgid "ASRT001"` — show specific message ID

### get
- **Parameters**: `<message_index> <property>`
- **Properties**: `severity`, `category`, `time`, `scope`, `file`, `line`, `text`, `id`
- **Description**: Get a property of a specific message.
- **Returns**: Property value
- **Example**: `set sev [gTclMsg get 0 severity]` — get severity of first message

### hide
- **Parameters**: `<column_name>`
- **Columns**: `time`, `severity`, `category`, `scope`, `file`, `line`, `message`
- **Description**: Hide a column from the message window.
- **Returns**: Nothing
- **Example**: `gTclMsg hide time` — hide time column

### show
- **Parameters**: `<column_name>`
- **Description**: Show a previously hidden column.
- **Returns**: Nothing
- **Example**: `gTclMsg show time` — show time column

### sort
- **Parameters**: `<column_name> [asc|desc]`
- **Description**: Sort messages by column.
- **Returns**: Nothing
- **Example**: `gTclMsg sort time asc` — sort by time ascending

## Severity Levels

Severity levels in increasing order of severity:

1. **info** — informational messages
2. **debug** — debug/verbose messages
3. **note** — noteworthy information
4. **warning** — potential issues (non-fatal)
5. **error** — fatal errors
6. **all** — all messages

`severity on <level>` shows that level and all more severe levels.

## Message Categories

Message categories available:

- **coverage** — coverage-related messages
- **assertion** — assertion pass/fail messages
- **debug** — debug output
- **flow** — simulation flow messages
- **lint** — lint/style warnings
- **formal** — formal verification messages
- **all** — all categories

## Complete Example: Workflow

```tcl
# Open message window (usually auto-open)
# or: view messages

# Get global handler
set mw gTclMsg

# Step 1: Configure columns
$mw show time
$mw show severity
$mw show category
$mw hide file              # hide file to reduce clutter

# Step 2: Set filters
$mw severity on error      # show errors and up
$mw category on assertion  # show assertion messages
$mw uvmverbosity high      # show high-verbosity UVM

# Step 3: Filter by scope
$mw scope /top/dut

# Step 4: Sort by time
$mw sort time asc

# Step 5: Examine messages
set count 0
# Note: count mechanism depends on implementation
puts "Messages loaded in window"

# Step 6: Get first error message
set sev [$mw get 0 severity]
set text [$mw get 0 text]
puts "First message: $sev - $text"

# Step 7: Filter by time range
$mw time 1000ns

# Step 8: Show all messages again
$mw severity off
$mw category off
```

## Constraints & Notes

- Message filtering is additive; all active filters must match for a message to display.
- Time filter applies to simulation time; `0ns` is the start.
- Scope filter requires exact path (e.g., `/top/dut`); no wildcards.
- Very large message lists (>100k messages) may slow the UI; apply filters to reduce.
- Message window persists across simulations; old messages remain until cleared.
- UVM verbosity is only relevant for UVM-based simulations.

## Integration with MCP Tools

Message window integrates with simulation control:

- **`_execute_tcl`**: Run message filtering commands.
- **`_get_simulation_state`**: Check if simulation is running.
- **`_stop_simulation`**: Stop before viewing final messages.

## Full Reference

For advanced filtering, column management, and integration patterns, read [messageWin_tcl_commands.md](messageWin_tcl_commands.md).
