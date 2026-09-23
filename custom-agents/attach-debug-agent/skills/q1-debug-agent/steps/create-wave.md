Purpose: Create or update a wave view with signals, signal markers that are relevant for an issue documented in `{error-debug-log-book}`

# RULES: 
**DO NOT USE the MCP server siemens.eda.debug.q1db_mcp**: do not try to connect it to this debug flow. It is out of scope.

# Check and get debug service access to trace and wave data
If `{debug-log-book}` at `{debug-flow-work-dir}`/debug-log.md is not accessible return with an error: '❌ ERROR: telling the user that no debug session log is available as input.'
- Read `{debug-log-book}` to understand the debug session information
- Ensure you understand the `{timescale-time_unit}` and `{timescale-time_precision}` from the log file
  - Wave data will have signal value changes on the granularity of `{timescale-time_precision}`, the debug MCP APIs timestamps are in `{timescale-time_precision}`
  - Example: `{timescale-time_precision}` is 1ns, then asking for signal value at time 500 will return the value at time 500ns.

Read the debug session information, you *MUST* find the following information:
  - `{debug-registry-address}` If this data is not accessible, return with an error: '❌ ERROR: telling that the debug session has not debug service enabled.'
  - `{debug-session-id}` If this data is not accessible, return with an error: '❌ ERROR: telling that debug session ID cannot be found.'
  - `{debug-flow-id}` for local Debug Agent GUI tools. If absent, stop and initialize the session.
  - `{logical-session-id}` for privileged canonical Gateway queries. If absent, stop and reacquire the session.

# Add relevant signals and signal markers to the wave
Read `{error-debug-log-book}` to understand the potential issue, relevant signals and trace information
- Add all relevant signals to the wave using the tool debug_flow_add_to_wave
  - To identify design/TB instances or signals, use `q1qdc_hierarchy(logical_session_id={logical-session-id}, ...)` and `q1qdc_find_signal_pattern(logical_session_id={logical-session-id}, ...)` through Gateway.
- Identify interesting phases of the test case overall and highlight them with color and lable using the tool debug_flow_add_time_marker
- Identify interesting time regions for signals specifically and highlight them with color and annotation text using the tool debug_flow_wave_highlight_signal
  - **YOU MUST** add signals to the wave before you can highlight them
  - To identify interesting time ranges, use `q1qdc_signal_values` with `{logical-session-id}`.

## Update the error log book
You must update the `{error-debug-log-book}` with wave form updates you did, use a tabular form to inform the user about wave form actions you took with reasoning

# GUARDRAILS for log book entries
- Whenever you mention a signal, **YOU MUST** write the full signal hierarchy name in the log book
- Whenever you mention timepoints, **YOU MUST** write the timestamp and if you have it available the timescale as ns, us, ms or similar time entities to the log book



