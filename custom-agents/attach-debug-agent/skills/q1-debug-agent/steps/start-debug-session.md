Purpose: Start or reuse a debug session context (provided by debug-session-context-stdio server tools) for access to data from `{debug-trace-file}` and `{debug-design-file}`

# RULES: 
**DO NOT USE the MCP server siemens.eda.debug.q1db_mcp**: do not try to connect it to this debug flow. It is out of scope.

# Check and get debug service access to trace and wave data
If `{debug-log-book}` at `{debug-flow-work-dir}`/debug-log.md is not accessible return with an error: '❌ ERROR: telling the user that no debug session log is available as input.'
- Read `{debug-log-book}` to understand the debug session information

If `{debug-trace-file}` and `{debug-design-file}` are not provided return with an error: '❌ ERROR: telling the user that trace or design data is missing and must be provided to the debug flow.'
If `{debug-flow-work-dir}` is not provided return with an error: '❌ ERROR: telling the user that no debug session dir was provided.'
If `{failing-run-directory}` is not provided return with an error: '❌' ERROR: telling the user to a clear specify the directory where the failing run was executed.

# STEP - Get debugger (MCP) interface for the debug-flow-id
This step is important to start or get debug session context tools for access to design and trace data via MCP tools.

- Use the MCP tool `get_debug_session` to get a debug session with design and wave access for the debug flow in work directory `{debug-flow-work-dir}` and `{debug-flow-id}`. The verification run directory is `{failing-run-directory}`, the wave file is `{debug-trace-file}` and the design file is `{debug-design-file}`.
- Read the response:
  - If `{response.error}` is true, return with an error: '❌' ERROR: telling that you cannot get a debug session, present `{response.std_error}` and `{response.std_out}` to the user

# Return information
Return the following information:
  - durable Q1QDC session identity `{response.result[0].logical_session_id}` -> `{logical-session-id}`; canonical `q1qdc_*` tools require it
  - Registry address `{response.result[0].registry_address}` -> `{debug-registry-address}`
  - Debug server address `{response.result[0].debug_server_address}`  -> `{debug-server-address}`
  - design_service_address and instance_tag of the `questa` adapter that is connected to `{debug-trace-file}` and `{debug-design-file}`
  - backend session ID connected to the provided trace/design data `{response.result[0].session_id}` -> `{debug-session-id}`; do not pass it to canonical `q1qdc_*` tools

Record `{debug-flow-id}`, `{logical-session-id}`, and `{debug-session-id}` as separate values in `{debug-log-book}`.
