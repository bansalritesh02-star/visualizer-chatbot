Purpose: Create or update the debug recipe for a specific `{error-id}` with general debug log  `{error-debug-log-book}` and error specific log `{error-id}`-debug.md

# RULES: 
You must understand the `{error-id}` of the issue that must be debugged

# Check and get debug service access to trace and wave data
If `{debug-log-book}` at `{debug-flow-work-dir}`/debug-log.md is not accessible return with an error: '❌ ERROR: telling the user that no debug session log is available as input.'
- Read `{debug-log-book}` to understand the debug session information

If `{error-id}`-debug.md at `{debug-flow-work-dir}`/`{error-id}`-debug.md not accessible return with an error: '❌ ERROR: telling the user that no error debug log for error ID `{error-id}` is available as input.'
- Read `{error-id}`-debug.md to understand the debug session information

# Debug recipe creation
- Create a list of interesting signals or design/testbench instances to start debug with
    **Analysis source code to identify relevant signal, design/testbench instances and scope**
    You can access source code (implementation) information for given TB/DUT instance through the `questa-debugagent-mcp-server` MCP tools
    **BEFORE** accessing `debug_flow_get_files` and `debug_flow_get_file_content`, query the instance through privileged Gateway tool `q1qdc_hierarchy` with `{logical-session-id}`.
    **AFTER** that, use local Debug Agent tools `debug_flow_get_files` and `debug_flow_get_file_content` for source access.
    - Add you queries for source code and the information you derived from it in "Source code analysis" section of `{error-id}`-debug.md
- Create the timestamp on where to start debug
    - Ensure you understand the `{timescale-time_unit}` and `{timescale-time_precision}` from the log file
    - Wave data will have signal value changes on the granularity of `{timescale-time_precision}`, the debug MCP APIs timestamps are in `{timescale-time_precision}`
    - Example: `{timescale-time_precision}` is 1ns, then asking for signal value at time 500 will return the value at time 500ns.
- Create a set of fan-in signal queries, signal change-value queries or fan-out signal queries that help to understand the root cause of the error
- Create a set of waveform marker definitions that will help the user to understand the chain of debug operations and fan-in/fan-out/value-change reasoning

# Update the debug log for the failure
- Write the result into `{error-id}`-debug.md
    - Additionally explain in max. 3 sentences the chain of though on the debug flow
    - Add open question on input information that would be useful to refine the error debug recipe
