Select or initialize the debug flow work directory for this debug session.

**`questa_less` is a session-scoped flag passed to the MCP server EXACTLY ONCE, here, in the
`initialize_new_debug_flow` call below.** It is persisted server-side in `session-state.yaml`
inside the debug flow work directory and resolved automatically by every later MCP tool call
for this `{debug-flow-id}`. Never pass a `questa_less` argument to any other MCP tool.

## Steps

**1. Resolve work directory**
If the user provided a `{debug-flow-work-dir}`, use it directly — do not initialize a new one.

- If `{debug-flow-work-dir}`/debug-log.md exists, read it to understand the existing debug context (including the previously recorded `{questa-data-available}` value) and summarize the current state to the user.

If no `{debug-flow-work-dir}` was provided, a new debug flow must be initialized. Before calling `initialize_new_debug_flow`, determine `{questa-data-available}`:

1. If `{failing-run-directory}` is not yet known, ask the user for it now (it is required to initialize a flow).
2. Perform a quick artifact **presence check only** (file existence, not full log parsing) in `{failing-run-directory}` for a trace file (e.g. `qwave.db`) and a design file (e.g. `<design>.bin`).
3. If **both** are found: set `{questa-data-available}` = true.
4. If **either or both** are missing: set `{questa-data-available}` = false. Present the user with this capability-impact summary and ask for confirmation before proceeding:
   ```
   ⚠️ No QuestaSim data found. Continuing in questa-less mode means:
   • No design hierarchy or signal browsing (requires design.bin)
   • No waveform trace analysis (requires qwave.db)
   • No ASCII waveform in support ticket
   • Source files must be provided manually (design/testbench source analysis is still possible)
   • Visualizer handoff has no signal type information (no radix)
   Proceed without QuestaSim data? [yes/no]
   ```
   If the user declines: stop and advise them to locate the missing Questa artifacts before retrying.

- Ask the user for the parent directory `{debug-flow-parent-work-dir}` where the new debug flow work directory will be created.
- Call the MCP tool `initialize_new_debug_flow` with `{debug-flow-parent-work-dir}` and `questa_less` = NOT `{questa-data-available}`.
  - If `{response.error}` is true: report `❌ ERROR: initialization failed` with `{response.std_error}` and stop.
  - On success: set `{debug-flow-id}` = `{response.debug_flow_id}` and `{debug-flow-work-dir}` = `{response.debug_flow_work_dir}`, and confirm `{response.questa_less}` matches what was requested. Session IDs are not available until `get_debug_session` succeeds.

**2. Record setup in debug log**
Create or update `{debug-flow-work-dir}`/debug-log.md. Add a section "Debug Flow Setup" containing:

- `{debug-flow-work-dir}`
- `{debug-flow-id}` (if initialized)
- `{questa-data-available}` (true/false) and, if false, a note that the user confirmed questa-less mode
- Whether an existing session was resumed or a new one was started.

## Guardrails

- questa_less is provided to the MCP server exactly once, in the initialize_new_debug_flow call in this step — never pass it to get_debug_session, debug_flow_generate_vis_handoff_setup, or any other MCP tool; it is resolved automatically thereafter from session-state.yaml
- The artifact presence check here is a lightweight file-existence check only — the detailed, log-based run data collection (tool version, command lines, timescale, etc.) still happens in TEST CHARACTERIZATION and must not be duplicated here
- Always record {questa-data-available} in the "Debug Flow Setup" section before proceeding to TEST CHARACTERIZATION