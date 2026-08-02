# Reporting

- Before each MCP call, state the intended outcome in one short sentence.
- After each MCP call, summarize the result, the returned identifiers, and the next step.
- If a tool fails, include the blocking tool name, its purpose, and the missing input or error.
- For startup failures, explicitly include which path is missing or invalid (`design_file`, `qwavedb_file`, or `binary_path`).
- For tracing calls, report `current_scope`, `sig_name`, and `type` in the summary so results are reproducible.
- For waveform calls, report the waveform `tag`, queried signal list, and requested time interval.