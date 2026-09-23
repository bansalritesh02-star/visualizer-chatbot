Open the VS-Code Q1DB interactive debugger and connect it to the active debug session.

> ⚠️ **SCOPE:** This subskill opens the **VS-Code Q1DB GUI** only.

**PREREQUISITES:**

- `{debug-flow-work-dir}` must be known.
- Read `{debug-log-book}` to obtain `{debug-registry-address}` and `{debug-session-id}`.
- If either is missing, return with:
  `❌ ERROR: Debug session services are not running. Execute the DESIGN & TRACE ANALYSIS step first to start debug services.`

## Steps

**1. Open the Q1DB interactive debugger**
Read [debug-gui-access](../steps/debug-gui-access.md) and follow all instructions to connect the VS-Code Q1DB debugger to the active debug session.

**2. Report result**
- On success: confirm to the user that the VS-Code interactive debugger is now open and connected to debug session `{debug-session-id}`.
- On failure: report the error and suggest re-running DESIGN & TRACE ANALYSIS to restart debug services.

## Guardrails

- DO NOT use any `siemens.eda.debug.*` MCP server directly — follow the instructions in `debug-gui-access.md` which uses VS-Code commands.
- DO NOT call `mcp_debugagent_debug_flow_generate_vis_handoff_setup` — that is for Visualizer handoff, not this step.