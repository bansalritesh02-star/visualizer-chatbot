Connect to or initialize a debug session through `debugagent (questa-debugagent-mcp-server)`. Protocol queries subsequently use privileged canonical `q1qdc_*` tools through Gateway.

This subskill is for a debug-agent session backed by explicit trace/design files. If the user only provides a host/port for an already-running `hdlserver`/HDL Office process, stop and route to [ATTACH RUNNING HDL SERVER]. Do not require `debug-log.md`, `debug-flow-work-dir`, `verification_run_dir`, `wave_file`, or `design_file` for that attach path.

**DO NOT USE the MCP server `siemens.eda.debug.*`** — only use `debugagent (questa-debugagent-mcp-server)`.

**⚙️ LOW FREEDOM — run exactly this sequence.** Do NOT reorder steps, substitute tools, or skip preconditions. If a precondition is missing, stop and report rather than working around it.

## Steps

**1. Pre-checks**
If `{debug-flow-work-dir}` is not provided, return with:
`❌ ERROR: debug flow work directory is not available.`

If `{debug-trace-file}` or `{debug-design-file}` are not provided, return with:
`❌ ERROR: trace or design data is missing and must be provided to the debug flow.`

If `{failing-run-directory}` is not provided, return with:
`❌ ERROR: please specify the directory where the failing run was executed.`

Read `{debug-flow-work-dir}/debug-log.md` as `{debug-log-book}` to understand the debug session information.
If this file is not accessible, return with:
`❌ ERROR: no debug session log is available as input.`

**2. Initialize session**
Call `get_debug_session` (**YOU MUST USE ABSOLUTE PATHS** for all file inputs) with the following parameters):

- `debug_flow_work_dir` = `{debug-flow-work-dir}`
- `debug_flow_id` = `{debug-flow-id}` (if known)
- `verification_run_dir` = `{failing-run-directory}`
- `wave_file` = `{debug-trace-file}`
- `design_file` = `{debug-design-file}`

**⚠️ LARGE-DATABASE NOTE:** Initializing a session over a large trace/design
(100 GB-class qwave databases) can take many minutes while the backend loads the
data. This is a one-time bootstrap per session — do NOT re-initialize repeatedly.
If the call is slow or times out, do not assume failure on the first attempt; the
load may still be in progress. Tell the user the database is large and may still be
loading. Retry `get_debug_session` once; after it returns `{logical-session-id}`, verify
liveness with [SESSION HEALTH] via `q1qdc_health` before declaring the session dead.

**⚠️ CRITICAL ERROR CHECK - STOP IF ERROR DETECTED:**

Check the response structure: `result[0].error`

If `result[0].error` is `true`, **STOP ALL WORK IMMEDIATELY** and report:
```
❌ ERROR: cannot start debug session
Error details: {result[0].std_error}

Debug session initialization failed. Please check:

- Wave file exists and is accessible
- Design file exists and is accessible  
- MCP server is running correctly
- File paths are absolute and correct

```

**Example error response:**
```json
{
  "result": [
    {
      "error": true,
      "std_output": "",
      "std_error": "<error message from MCP tool call>"
    },
    {...}
  ]
}
```

**DO NOT CONTINUE** with any subsequent steps if error is detected.

**3. Return information**
Return the following information:

- `{debug-flow-id}` ← the flow ID passed to `get_debug_session`; local Debug Agent workflows require it
- `{logical-session-id}` ← the returned session setup's `logical_session_id`; canonical Gateway queries require it
- `{debug-session-id}` ← the returned session setup's backend `session_id`; GUI connection workflows use it
- `{debug-registry-address}` ← `{response.result[0].registry_address}`
- `{debug-server-address}` ← `{response.result[0].debug_server_address}`
- `design_service_address` and `instance_tag` of the `questa` adapter connected to `{debug-trace-file}` and `{debug-design-file}`

Keep all three IDs distinct. Never pass `{debug-flow-id}` or backend `{debug-session-id}` to canonical `q1qdc_*` tools.
If anything looks off (slow load, partial data), point the user to the [SESSION HEALTH]
subskill to confirm the backend is alive before deeper investigation.