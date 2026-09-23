Purpose: Start or reuse a Q1DB debugger GUI with access to a debug session context via `{debug-registry-address}`

# RULES: 
**DO NOT USE the MCP server siemens.eda.debug.q1db_mcp**: do not try to connect it to this debug flow. It is out of scope.

# Check and get debug service access to trace and wave data
If `{debug-log-book}` at `{debug-flow-work-dir}`/debug-log.md is not accessible return with an error: '❌ ERROR: telling the user that no debug session log is available as input.'
- Read `{debug-log-book}` to understand the debug session information

Read the debug session information, you *MUST* find the following information:
  - `{debug-registry-address}` If this data is not accessible, return with an error: '❌ ERROR: telling that the debug session has not debug service enabled.'
  - `{debug-session-id}` If this data is not accessible, return with an error: '❌ ERROR: telling that debug session ID cannot be found.'

# Check connect of Debugger to Debug service registry
- Check if the VS-code setting file at .vscode/settings.json exists in the workspace
  - If .vscode/settings.json does not exist, create it and add:
    - key: 'Q1DB.serviceRegistry.grpcServerAddress'
    - value: `{debug-registry-address}`
  - ELSE If .vscode/settings.json does exists:
    - Compare `{debug-registry-address}` to the .vscode/settings.json key 'Q1DB.serviceRegistry.grpcServerAddress'"
      - If it has a different value, ask the user if you shall replace the value in settings.json with `{debug-registry-address}`
        - If the user confirms, update settings.json and ask the user if you shall open the interactive debugger **DO NOT start, configure or connect any MCP server**
          - If the user confirms execute Ctrl+Shift+P command "Q1DB: Create new debug session" (command ID = siemens.eda.debug.session.start)
        - If the user does not confirm, return with and error: '❌ ERROR: telling the user that the debugger GUI must be connected to `{debug-registry-address}` to open the correct wave view.'

# Open the Q1DB Debugger GUI in VS-Code

- Disconnect any previous debugger GUI by running VS-Code Ctrl+Shift+P command 'Q1DB: Disconnect existing debug session' (command ID = siemens.eda.debug.session.disconnect)
- Continue also if an error is returned that is was not connected
- Open the Q1DB debugger using the Ctrl+Shift+P command "Q1DB: Create new debug session" (command ID = siemens.eda.debug.session.start) and select session number `{debug-session-id}`
  - Only if a Q1DB GUI session is already open for `{debug-session-id}`, use "Q1DB: Connect to existing debug session" (command ID = siemens.eda.debug.session.connect) instead. On a fresh debug flow no session exists yet, and `session.connect` reports success while doing nothing.

# Return information

- Return a summary with errors