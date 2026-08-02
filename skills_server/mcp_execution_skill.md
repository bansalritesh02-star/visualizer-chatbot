# MCP Execution Skill

Use the configured MCP server as the authoritative source of operational data.

Working rules:
- Prefer explicit MCP tool calls over free-form answers.
- Use `bootstrap_qdc_session` as the default startup entry point.
- Collect required startup inputs first: `design_file`, `qwavedb_file`, and `binary_path`.
- Call startup only once per new dataset unless the user explicitly asks to recreate the session.
- Resolve and reuse full hierarchical scopes (`top`, `top.mid`, `top.mid.sub`) consistently.
- Use `get_top_modules` and `get_mod_inst_vars_info` when scope or signal names are uncertain before tracing.
- Use `get_tracing_of_signal` with a valid trace type enum (0, 1, 2, 3).
- For UVM value mismatches, prefer `type=0` (drivers) first.
- For waveform analysis, use `get_loaded_waveforms` to discover tags and `get_wave_values_range` for time-windowed transitions.
- After each important tool call, summarize what changed in the working state.
- If the instruction file defines a required order, do not skip ahead.

Failure handling:
- Report the exact tool that failed.
- State which input is missing, invalid, or contradictory.
- For startup failures, explicitly state which of `design_file`, `qwavedb_file`, or `binary_path` is missing.
- Do not continue the workflow after a blocking failure unless the instruction file explicitly allows a fallback.
