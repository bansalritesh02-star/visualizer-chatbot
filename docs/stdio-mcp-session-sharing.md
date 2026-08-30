# STDIO MCP Session Sharing

## Core model

An STDIO MCP server is a child process with private stdin/stdout pipes. A
client that starts the process normally owns those pipes and its lifecycle.
The MCP configuration describes how to launch the server; it does not, by
itself, make the process shareable between agent chats.

```text
Agent chat -> MCP client/host -> STDIO child process -> MCP tools
```

Multiple chats can share one STDIO server only when their host deliberately
keeps one process alive and multiplexes MCP requests through its transport.
MCP request IDs allow the host to match concurrent responses to callers.

## Observed VS Code behavior

The local `stdio-process-probe` experiment showed different behavior in the
two VS Code integrations:

| Integration                 | Observed process ownership                                    |
| --------------------------- | ------------------------------------------------------------- |
| VS Code GitHub Copilot Chat | One STDIO probe process was reused by two chat sessions.      |
| Claude Code in VS Code      | Each Claude Code session started its own STDIO probe process. |

The Copilot result points to host-level pooling in VS Code's MCP integration.
It is not a property of STDIO itself. The Claude Code result indicates that
each Claude agent session owns its own MCP transport and child process.

Behavior can change across product versions, server configuration scope, and
host implementation. Verify it rather than relying on an assumption.

## How to verify

Use [mcp_stdio_probe.py](../mcp_tools_tests/experiments/mcp_stdio_probe.py), which
exposes `process_info` and writes a startup line containing a PID and unique
instance ID to `mcp_stdio_probe.log`.

1. Configure the probe as an STDIO MCP server.
2. Open two separate agent chat sessions.
3. Ask each session to call `process_info`.
4. Compare returned `pid` / `instance_id` and the startup lines in the log.

The same values mean process reuse. Different values mean separate STDIO
server instances.

## Implications for the Visualizer MCP server

Use STDIO when each agent chat should get an isolated local tool process.

For a stateful shared Visualizer, prefer one long-lived MCP service exposed by
SSE or Streamable HTTP. Each chat may still make its own network connection,
but all connections reach the same server process and therefore the same
Visualizer state:

```text
Agent chat A --\
                -> shared HTTP/SSE MCP service -> Visualizer
Agent chat B --/
```

If multiple chats can issue mutating Tcl or UI commands, serialize those
operations at the MCP service with a lock. Sharing the Visualizer state does
not make concurrent state changes safe.

## Python backend note

In `python-chat-demon`, GitHub Copilot SDK and Claude Agent SDK receive MCP
configuration when a per-`(lm_type, session_id)` agent is created. Whether
their SDK internals pool STDIO servers is separate from VS Code's behavior and
must be tested with the same probe. The explicit raw MCP clients used by the
Claude Agent and FuSe routes already share one process-level MCP session.