Collect information about debug session (session ID, work directory and server address) and call the appropriate MCP server tool to tear down the debug session and clean up resources.

## Steps

**1. Collect debug session information**
Check for available error debug log books `{debug-log-book}` in `{debug-flow-work-dir}`.
If none is found, return with:
`❌ ERROR: no debug log book found, unable to identify session context for tear down.`

Read the full `{debug-log-book}` to understand the following information:

- `{debug-flow-id}`
- `{debug-flow-work-dir}`
- `{debug-server-address}`

If you cannot find any of this information in the log book, ask the user to provide it. If the user cannot provide it, return with:
`❌ ERROR: debug session context is incomplete, unable to proceed with tear down.`

**2. Confirm with user the tear down action**
Inform the user that you are about to tear down debug flow `{debug-flow-id}` and work directory `{debug-flow-work-dir}`.

- this will remove the waveform information, the waveform can be rebuild by the agent at any later time using the debug log in the same work directory
- this will not allow the user to open the interactive debug session anymore for that debug session ID, but a new debug session can be started with a new session ID and work directory if needed

Ask for confirmation to proceed with the tear down.

**3. Run tear down tool**
Run `debug_flow_tear_down()` from `debugagent (questa-debugagent-mcp-server)` with `debug_flow_id={debug-flow-id}`, `{debug-flow-work-dir}`, `{debug-server-address}`, and `confirm=true`. Set `confirm=true` only after the user confirms the action in the previous step.
If the tool call returns an error, report it to the user with:
`❌ ERROR: failed to tear down debug session. Details: {response.std_error}
If the tool call is successful, report success to the user with:
`✅ Debug session torn down successfully. Resources have been cleaned up.`

**4. Remove debug session information from log books**
Update the `{debug-log-book}` in `{debug-flow-work-dir}`, adding the tear down action and its result, also update any `{error-id}`-debug.md log books if needed to reflect the tear down action.

- remove any information about a debug server address, session ID, or work directory from the log books to avoid confusion in case a new debug session is started later with a new session ID and work directory.

## Guardrails

- NEVER tear down without explicit user confirmation after clearly communicating the consequences of the tear down action.
- NEVER pass `confirm=true` until the user has explicitly confirmed the tear down action.