# Persistent Copilot CLI (ACP) backend

This note documents the **github copilot cli persistent** provider: a Visualizer chatbot backend that drives GitHub Copilot CLI as a **long-lived process** for the whole GUI session.

It is an alternative to:

- **github copilot** — Copilot SDK (`ask_githubcopilot.py`)
- **github copilot cli** — one `copilot -p` process per message (`ask_githubcopilot_cli.py`)

The existing one-shot CLI implementation was **not** modified. This is a separate provider.

ACP support in Copilot CLI is currently **public preview** and can change.

---

## Why this exists

The one-shot CLI path (`copilot --prompt …`) was built to make a packaging point: the GUI can talk to whatever `copilot` the user already has. That path is correct as a demonstration, but it is a poor chatbot:

- A new process is spawned on **every** message.
- MCP (Visualizer) reconnects on every message.
- Typical turn time was ~12 seconds, mostly cold start.
- Between messages there is no Copilot process at all.
- Interactive GUI permission prompts are not possible; the wrapper uses `--allow-all-tools`.

The SDK path already solves those problems, but it uses the SDK-bundled runtime (`~/.cache/github-copilot-sdk/cli/<version>/copilot`), not the user's CLI install.

The persistent CLI path answers: *can we keep using the user's Copilot CLI binary, but keep one process alive for the whole session, like the SDK does?*

Yes — via Copilot CLI's **Agent Client Protocol (ACP)** server, not by driving the interactive TUI.

---

## Strategy

### What we did *not* do

1. **Did not** keep spawning `copilot -p` and hope `--session-id` was enough. Disk resume works, but process/MCP startup cost remains.
2. **Did not** attach to the interactive TTY UI (`copilot` with no flags). That UI is for humans; parsing ANSI, pickers, and permission prompts from a GUI would be fragile.
3. **Did not** replace the SDK or change `ask_githubcopilot_cli.py`.

### What we did

Treat Copilot CLI as an **ACP agent** over stdio JSON-RPC:

```
Visualizer GUI
    SSE /chat/{session_id}
        python-chat-demon backend
            PersistentCopilotCliAgent
                stdin/stdout NDJSON (ACP)
                    copilot --acp --stdio   (one child, whole session)
                        Visualizer MCP (SSE)
                        GitHub Copilot models
```

ACP is GitHub's supported way for IDEs and custom frontends to talk to Copilot CLI without a terminal. Copilot documents it as `copilot --acp` (stdio by default, or `--port` for TCP). We use **stdio** because:

- The backend owns the child process.
- Lifecycle is tied to the parent: closing stdin shuts the server down.
- No extra listening port.

TCP mode would be a longer-lived daemon independent of the GUI process. That is a different product shape; we did not use it.

### Protocol, not a library

There is an official Python ACP SDK (`agent-client-protocol`). We implemented a **small NDJSON JSON-RPC client** in `ask_githubcopilot_cli_persistent.py` instead of adding that dependency, because:

- Visualizer already runs this backend under a separate venv (`VIS_AGENT_PYTHON`).
- Adding a package would complicate the "use the user's CLI" comparison.
- The subset we need is small: `initialize`, `session/new`, `session/prompt`, `session/cancel`, `session/close`, `session/update`, `session/request_permission`.

The tradeoff is we own protocol framing and schema quirks (see MCP `headers` below).

---

## How it was achieved

### 1. GUI wiring (unchanged pattern)

`backend.py` already keys agents by `(lm_type, session_id)` and keeps them for the life of the FastAPI process.

| Dropdown label | Module | Process model |
|---|---|---|
| `github copilot` | `ask_githubcopilot.py` | SDK starts a pinned CLI child at `client.start()`, reuses it |
| `github copilot cli` | `ask_githubcopilot_cli.py` | New `copilot -p` per message |
| `github copilot cli persistent` | `ask_githubcopilot_cli_persistent.py` | One `copilot --acp --stdio` at agent create |

First chat with the persistent provider calls `create_gh_cli_persistent_agent()`, which **starts the child immediately** (not on first token). Later messages reuse that object. Interrupt calls `session/cancel` on the same process.

Frontend: `vite-app/src/components/AgentSelection.tsx` adds the third option. Rebuild `vite-app` so the bundled `dist/` includes it.

### 2. Process start

`PersistentCopilotCliAgent.start()` runs:

```text
copilot --acp --stdio --model <COPILOT_CLI_MODEL or claude-sonnet-4.6> --no-auto-update
        [--add-dir <repo root>]   # if ../skills exists
```

Working directory is `python-chat-demon/`. Environment is the parent env (same GitHub login as the user's CLI). Binary comes from `COPILOT_CLI_PATH` or `PATH` (`/home/asingh/.local/bin/copilot` on this machine).

Two asyncio tasks then run for the life of the agent:

- `_read_loop` — parse stdout NDJSON
- `_stderr_loop` — log stderr (ACP reserves stdout for protocol)

### 3. Handshake (once per GUI session)

**`initialize`**

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize",
  "params": {
    "protocolVersion": 1,
    "clientCapabilities": {},
    "clientInfo": { "name": "visualizer-chatbot", "version": "0.1.0" }
  }
}
```

We require `protocolVersion == 1`. Copilot 1.0.81/1.0.82 advertises `loadSession`, HTTP/SSE MCP, image prompts, `session/close`, `session/list`.

**`session/new`**

```json
{
  "method": "session/new",
  "params": {
    "cwd": "<python-chat-demon absolute path>",
    "mcpServers": [
      {
        "name": "questa-visualizer-service",
        "type": "sse",
        "url": "http://localhost:8080/sse/",
        "headers": []
      }
    ]
  }
}
```

`mcpServers` is converted from shared `mcp.json`. Copilot CLI 1.0.81 **rejects** SSE servers unless `headers` is present (even `[]`). `streamable-http` is remapped to ACP `http`.

The result includes `sessionId` (ACP's id, distinct from the GUI `session_id`). All later RPCs use that id.

MCP is connected **once** here, not per prompt. That is the main reason later turns are ~1.3s instead of ~12s.

### 4. Each chat message

`stream_prompt()`:

1. Registers the SSE token queue with `permission_bridge` (so GUI approve/deny can arrive mid-turn).
2. Sends **`session/prompt`** with `prompt: [{ "type": "text", "text": "…" }]`.
3. Yields GUI events as `session/update` notifications arrive:
   - `agent_message_chunk` → `{type: "text", content: …}`
   - `agent_thought_chunk` → `{type: "reasoning", content: …}`
   - `tool_call` → `{type: "tool_call", content: <title>}`
4. Completes when the `session/prompt` **response** arrives (`stopReason: end_turn` or `cancelled`).
5. Unregisters the permission queue.

A `_prompt_lock` serializes turns on the same ACP session (ACP is one-turn-at-a-time per session).

The reader loop **must not block** on permissions: `session/request_permission` is handled on a background task so stdout keeps flowing.

### 5. Permissions

Unlike one-shot CLI (`--allow-all-tools`), ACP can ask the client.

When Copilot sends `session/request_permission`:

- Tools whose title starts with `questa-visualizer-service-` are auto-approved (same policy as SDK: Visualizer MCP is in-app, not arbitrary shell).
- Other tools go through `permission_bridge.request_permission()` → GUI `permission_request` event → POST `/permission/{session_id}`.
- The GUI actions (`approve_once` / `approve_all` / `deny`) map to ACP option kinds (`allow_once`, `allow_always`, `reject_once`, `reject_always`).
- If no matching option exists, we return `{outcome: cancelled}` (fail closed, not silent allow).

On interrupt, pending permission tasks are cancelled and ACP is told `{outcome: cancelled}`, as the protocol requires.

**Caveat seen in live probes:** some tool calls (shell `pwd`, some writes) completed **without** `session/request_permission`. Copilot's default permission mode over ACP is not identical to the SDK's `on_permission_request` on every tool. Do not assume every filesystem/shell action will hit the GUI.

### 6. Cancel vs kill

| Action | Persistent CLI | One-shot CLI | SDK |
|---|---|---|---|
| Interrupt current answer | `session/cancel` notification; **same PID stays up** | `terminate()` the `-p` process | `session.abort()`; client process stays |
| Next message | Same ACP session | New process + `--session-id` resume | Same SDK session |
| Backend shutdown | `session/close`, close stdin, terminate; plus `app.router.on_shutdown` | Nothing to keep | `client.stop()` |

Verified: cancel a long prompt, then send `Reply exactly STILL-ALIVE` — same PID, process still running.

### 7. Shutdown

`backend.py` appends `close_persistent_cli_agents` to `app.router.on_shutdown`. Starlette 1.3.1 (FastAPI 0.140.13, used by Visualizer's `VIS_AGENT_PYTHON`) **does not** have `app.add_event_handler`; that call crashed `bundle.py` on startup and was replaced.

Even without the hook, stdio ACP exits when the parent closes the pipe.

### 8. Skills

If `visualizer-chatbot/skills/` exists, `--add-dir` points at the repo root so Copilot can load `.github/skills` under trusted dirs. Copilot also honors `COPILOT_SKILLS_DIRS`. This is coarser than the SDK's `skill_directories=[…]` constructor argument.

---

## Sequence (one GUI session, two messages)

```
GUI                         backend                         copilot --acp
 |-- POST /chat  first -------> create agent
 |                               |-- spawn -----------------> (pid P)
 |                               |-- initialize ----------->
 |                               |<-- capabilities ----------
 |                               |-- session/new + MCP ----->
 |                               |<-- sessionId -------------
 |                               |-- session/prompt 1 ------>
 |                               |<-- session/update* -------  (stream to SSE)
 |                               |<-- prompt result ---------
 |<-- SSE tokens ----------------
 |
 |-- POST /chat  second -------> reuse agent (no spawn)
 |                               |-- session/prompt 2 ------>  same pid P
 |                               |<-- session/update* -------
 |<-- SSE tokens ----------------
 |
 |  (idle: pid P still alive)
 |
 |-- Visualizer quit ----------> shutdown hook / stdin close
                                 |-- session/close --------->
                                 |-- terminate ------------->
```

---

## Files

| Path | Role |
|---|---|
| `python-chat-demon/ask_githubcopilot_cli_persistent.py` | ACP client + process lifecycle |
| `python-chat-demon/test_githubcopilot_cli_persistent.py` | MCP conversion / permission option mapping (no live Copilot) |
| `python-chat-demon/backend.py` | `lm_type` branches, interrupt, shutdown |
| `python-chat-demon/config.py` | Documents the `lm_type` string |
| `vite-app/src/components/AgentSelection.tsx` | Dropdown option |
| `python-chat-demon/ask_githubcopilot_cli.py` | Unchanged one-shot CLI |
| `python-chat-demon/ask_githubcopilot.py` | Unchanged SDK |

---

## How to run

1. Copilot CLI on PATH (or `COPILOT_CLI_PATH`), user signed in (`copilot login`).
2. Visualizer MCP up (`http://localhost:8080/sse/` as in `mcp.json`).
3. Rebuild frontend if needed: `cd vite-app && npm run build`.
4. Restart Visualizer so `bundle.py` reloads Python (edits are not hot-reloaded).
5. Pick **github copilot cli persistent**.

Optional env:

- `COPILOT_CLI_PATH` — explicit binary
- `COPILOT_CLI_MODEL` — default `claude-sonnet-4.6`

Confirm persistence after two messages:

```bash
pgrep -af "copilot --acp"
```

Expect **one** process, same PID while idle.

---

## Measurements (this machine, Copilot CLI 1.0.81)

| Path | Process between messages | Typical later-turn latency | Visualizer MCP |
|---|---|---|---|
| SDK | 1 (SDK-pinned 1.0.73 under `~/.cache/github-copilot-sdk/…`) | Fast after first start | Session constructor, stays connected |
| CLI one-shot | 0 | ~12 s (startup + MCP each time) | Reconnect every prompt |
| CLI persistent (ACP) | 1 (`~/.local/bin/copilot --acp --stdio`) | ~1.3 s on short turns after handshake | Connected in `session/new`, reused |

Handshake + first prompt pay process start once. Memory across turns was verified (`ORANGE` remembered on turn 2). Visualizer `_get_time_range` worked on turn 3 of the same PID.

SDK and user CLI versions **differed** (1.0.73 vs 1.0.81). That is the packaging story: SDK pins a matching runtime; persistent CLI uses whatever the user installed.

---

## Pros / cons vs Copilot SDK

### Persistent CLI advantages

- **Uses the user's Copilot CLI.** No SDK wheel, no `python -m copilot download-runtime`, no extra cached binary. The "compatible install on the machine" argument is satisfied.
- **Same process model as the SDK for chat** (one child, many turns) without depending on `github-copilot-sdk`.
- **No extra Python Copilot package** in the Visualizer venv (beyond what you already ship).
- **ACP is the documented IDE/GUI integration** for CLI (`--acp`), not undocumented TTY scraping.
- **Permissions can round-trip to the GUI** (when Copilot actually emits `session/request_permission`), unlike `--allow-all-tools` on the one-shot path.
- **Cancel does not destroy the session.** Same as SDK `abort()`.

### Persistent CLI disadvantages

- **You still ship and maintain a protocol adapter.** JSON-RPC framing, request ids, reader vs permission deadlock, MCP schema quirks (`headers` required), stop reasons, cancel/permission coupling. The SDK already did this against a **pinned** CLI.
- **Version skew is back.** ACP is preview. Flags and schemas can change. The wrapper was written against 1.0.81/1.0.82. The SDK exists specifically so GitHub can ship a matching runtime with the Python package.
- **Users must have Copilot CLI installed and logged in.** VS Code Copilot and `gh` Copilot are not this binary. Empty `~/.copilot/mcp-config.json` previously broke MCP for the one-shot path; ACP `session/new` MCP is independent of that file, but other CLI global config can still surprise you.
- **Permission model is not as precise as the SDK.** SDK `on_permission_request` is required and typed (`kind`, `serverName`, `toolName`). ACP titles like `questa-visualizer-service-_get_time_range` are string-matched. Some tools ran without a permission RPC in probes.
- **Fewer first-class session options on `session/new`.** Model, tool filters, and reasoning effort are largely **server start flags**, not per-session constructor args. GitHub documents that `session/new` only reliably sets cwd and MCP. `session/set_config_option` has known gaps (e.g. `allow_all`). SDK `create_session(model=…, mcp_servers=…, skill_directories=…, streaming=True)` is cleaner.
- **Event surface is ACP, not Copilot SDK events.** We map a subset (`agent_message_chunk`, thoughts, `tool_call`). SDK events (`ASSISTANT_MESSAGE_DELTA`, `TOOL_EXECUTION_START` with `mcp_tool_name` + Tcl `command`, `SESSION_IDLE`) are richer for the Visualizer Tcl display.
- **Preview / stability.** Shipping a native GUI on `--acp` means tracking Copilot CLI releases. The SDK is the product GitHub positioned for embedding.
- **Process still lives in the user's trust domain.** Same as SDK locally: the agent can run tools with the user's credentials. Persistent CLI does not add sandboxing.

### SDK advantages (why it remains the better default for a shipped GUI)

- Pinned, matching runtime; install-time download, not "hope PATH is 1.0.81+".
- Typed Python API, streaming, abort, MCP, skills, permissions designed for embedding.
- Same agent engine as CLI, without re-implementing ACP.
- Visualizer already has this working (`ask_githubcopilot.py` + `permission_bridge`).

### SDK disadvantages (the original packaging concern)

- Python SDK does not embed the full CLI in the wheel; it downloads a pinned runtime (`python -m copilot download-runtime` or first use). Air-gapped / proxy installs need that step in the Visualizer installer.
- Redistributing GitHub's runtime is a licensing/ops question; downloading at install is the intended path.
- The binary in cache may not be the same version as the user's `~/.local/bin/copilot` (observed 1.0.73 vs 1.0.81). That is usually **good** (compatibility), unless the org insists on one site-wide CLI.

---

## Positioning among the three Copilot backends

| Need | Use |
|---|---|
| Ship a GUI and control the runtime version | **SDK** |
| Prove "we only call the CLI the user already has", accept ~12s/turn | **CLI one-shot** |
| Same user CLI, but one process per session (closer to SDK UX) | **CLI persistent (ACP)** |

Persistent ACP is the strongest *CLI-based* chatbot of the two CLI variants. It is still a custom protocol client on a preview surface. For a product Visualizer chatbot, the SDK remains the lower-risk embed. Persistent CLI is the right experiment if the requirement is strictly "no Copilot SDK package; only `copilot` on PATH."

---

## Known pitfalls (from bringing this up)

1. Workspace `.mcp.json` is **not** enough for one-shot CLI without folder trust; persistent path uses ACP `mcpServers` instead.
2. One-shot `--additional-mcp-config` was blocked by an **empty** `~/.copilot/mcp-config.json` (`mcpServers: Required`). Persistent `session/new` MCP did not hit that file in probes, but leaving the user config valid is still wise: `{"mcpServers": {}}`.
3. `app.add_event_handler("shutdown", …)` **does not exist** on FastAPI 0.140 / Starlette 1.3 (Visualizer venv). Use `app.router.on_shutdown.append(...)`.
4. Visualizer launches `bundle.py` with `VIS_AGENT_PYTHON`, not `python-chat-demon/.venv`. New files must import with **that** interpreter.
5. Changing Python backends requires **restarting Visualizer**; `bundle.py` does not reload modules.
6. Frontend option needs `npm run build` for the bundled `dist/`.
