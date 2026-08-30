# VS Code STDIO Process Probe

`mcp_stdio_probe.py` is a minimal local MCP server for checking whether
VS Code reuses a STDIO server process between Copilot Chat sessions. It has two
harmless tools: `process_info` and `echo_probe`. Each process writes its PID and
a unique instance ID to `mcp_stdio_probe.log`.

Add this server to the workspace MCP configuration (for example
`.vscode/mcp.json`), substituting the absolute path to this repository:

```json
{
  "servers": {
    "stdio-process-probe": {
      "type": "stdio",
      "command": "uv",
      "args": [
        "--directory",
        "/home/rbansal/visualizer-chatbot/mcp_tools_tests",
        "run",
        "python",
        "experiments/mcp_stdio_probe.py"
      ]
    }
  }
}
```

Run `uv sync` once in `mcp_tools_tests`. Then reload VS Code, open two separate
Copilot Chat sessions, and ask each chat to call `process_info`. Compare the
returned `pid` and `instance_id`, and inspect `experiments/mcp_stdio_probe.log`:

- One startup line and the same identity in both chats means VS Code shared the
  STDIO server process.
- Two startup lines with different identities means each chat started its own
  server process.

The server intentionally never writes diagnostic output to stdout because stdout
is reserved for MCP JSON-RPC traffic.

## Claude Code in VS Code

Add the probe to the repository-root `.mcp.json` used by Claude Code. Claude
Code uses `mcpServers` rather than the VS Code `servers` configuration key:

```json
{
  "mcpServers": {
    "stdio-process-probe": {
      "command": "uv",
      "args": [
        "--directory",
        "/home/rbansal/visualizer-chatbot/mcp_tools_tests",
        "run",
        "python",
        "experiments/mcp_stdio_probe.py"
      ]
    }
  }
}
```

Reload VS Code after changing `.mcp.json`. Call `process_info` from two Claude
Code sessions and compare their returned identities or the probe log. In this
experiment, Claude Code launched one STDIO process per Claude Code session;
different PIDs and instance IDs confirm that behavior.