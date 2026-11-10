# Agent Architecture Refactor — Implementation Plan

Reference doc: `docs/code-refactor1.md`

## Goal

Unify the six agent implementations behind a two-layer abstraction:
- `AgentSession` (dataclass) — pure session state
- `StreamingAgentBase` (ABC, contains `AgentSession`) — lifecycle contract + streaming behavior

With an intermediate `AbstractSubprocessAgent` for the three subprocess-based agents.

Estimated reduction: ~600 lines of duplicated code across `backend.py` and six agent modules.
do everything inside the folder python-chat-daemon-whl folder. the source code is inside the src folder inside this folder.
---

## Files to create

- `chat_package/agent_base.py` — `AgentSession` dataclass + `StreamingAgentBase` ABC
- `chat_package/subprocess_agent.py` — `AbstractSubprocessAgent` (JSON-RPC plumbing, process lifecycle)

## Files to modify

- `chat_package/acp_agent.py` — inherit `AbstractSubprocessAgent` (which inherits `StreamingAgentBase`)
- `chat_package/ask_codex_sdk_agent.py` — inherit `StreamingAgentBase`
- `chat_package/ask_githubcopilot_sdk_agent.py` — inherit `StreamingAgentBase`
- `chat_package/ask_claude_sdk_agent.py` — wrap `ClaudeSDKClient` in a `StreamingAgentBase` subclass
- `chat_package/ask_githubcopilot_cli_persistent.py` — inherit `AbstractSubprocessAgent`
- `chat_package/ask_codex_cli_persistent.py` — inherit `AbstractSubprocessAgent`
- `chat_package/backend.py` — replace if/elif dispatch with registry + typed `StreamingAgentBase` interface

---

## Tasks (in order)

### Task 1: Create `AgentSession` dataclass + `StreamingAgentBase` ABC

**File**: `chat_package/agent_base.py` (new)

Create `AgentSession` dataclass with fields:
- `gui_session_id: str`
- `lm_type: str`
- `custom_agent: CustomAgentProfile | None`
- `created_at: float` (default `time.monotonic`)
- `_closed: bool` (mutable, default False)
- `_prompt_lock: asyncio.Lock` (mutable, default factory)
- `running` property → `not self._closed`
- `mark_closed()` method → idempotent transition, returns bool

Create `StreamingAgentBase(ABC)` that:
- Contains `self.session: AgentSession` (has-a)
- Has `self._event_queue: asyncio.Queue | None`
- Delegates `gui_session_id`, `running`, `custom_agent` to `self.session`
- Provides `emit_text()`, `emit_reasoning()`, `emit_tool_call()`, `emit_tool_result()`, `emit_tool_progress()`, `emit_error()`, `emit_interrupted()` — all push to `self._event_queue`
- Provides concrete `stream_prompt(prompt)` — creates queue, registers with `permission_bridge`, runs `_run_turn()`, drains queue, handles `_stream_end` suspend, cleanup in finally
- Provides concrete `resume_stream(session_id)` classmethod — pops from `_suspended`, re-enters drain
- Has class-level `_suspended: ClassVar[dict[str, dict]]` — single shared dict replacing all 6 module-level dicts
- Declares abstract methods: `close()`, `cancel()`, `_run_turn(prompt, done)`
- Uses `_drain(queue, done)` private async generator for the drain loop

See `docs/code-refactor1.md` "Rough Sketch of the Base Class" section for the full implementation sketch.

**Risk**: None — pure addition, no existing code changes.

**Validation**: Unit test that `AgentSession.mark_closed()` is idempotent. Verify `StreamingAgentBase` cannot be instantiated directly.

---

### Task 2: Port `PersistentAcpAgent` to inherit `StreamingAgentBase`

**File**: `chat_package/acp_agent.py`

- Make `PersistentAcpAgent` inherit `StreamingAgentBase`
- In `__init__`: create `AgentSession(gui_session_id=session_id, lm_type="acp_agent")` and pass to `super().__init__(session)`
- Remove duplicated fields: `gui_session_id`, `custom_agent`, `_closed`, `_prompt_lock`, `_event_queue`
- Replace `self._closed` reads with `self.session._closed`, `self.session.mark_closed()` in `close()`
- Replace `self._event_queue.put_nowait({"type": "text", ...})` calls with `self.emit_text(...)`, etc.
- Remove the module-level `_suspended_acp_streams` dict and `_cleanup_suspended_acp_stream()` function
- Implement `_run_turn(prompt, done)` — extract the provider-driving logic from the current `stream_prompt()`
- Keep `close()` and `cancel()` as overrides with ACP-specific teardown
- Keep `_handle_server_request()`, `_build_argv()`, `_build_env()` and other hook methods unchanged
- Keep `running` property override: `process is not None and process.returncode is None` (subprocess agents override the default `not self._closed`)

**Risk**: Low — ACP already has the cleanest structure.

**Validation**: Run existing tests. Manually test ACP agent create → prompt → cancel → close cycle. Verify suspend/resume still works with permission_bridge.

---

### Task 3: Port `PersistentCodexSdkAgent` to inherit `StreamingAgentBase`

**File**: `chat_package/ask_codex_sdk_agent.py`

- Make `PersistentCodexSdkAgent` inherit `StreamingAgentBase`
- In `__init__`: create `AgentSession(gui_session_id=session_id, lm_type="codex_sdk_agent")` and pass to `super().__init__(session)`
- Remove duplicated fields: `gui_session_id`, `custom_agent`, `_closed`, `_prompt_lock`, `_event_queue`
- Replace `put_nowait` calls with `emit_*` methods
- Remove `_suspended_codex_sdk_streams` dict and cleanup function
- Implement `_run_turn(prompt, done)` — extract from current `stream_prompt()`
- Keep Codex-specific fields: `self.codex`, `self.thread`, `self._turn`

**Risk**: Low.

**Validation**: Run existing tests. Test Codex SDK prompt → stream → cancel → close.

---

### Task 4: Port `PersistentCopilotSdkAgent` to inherit `StreamingAgentBase`

**File**: `chat_package/ask_githubcopilot_sdk_agent.py`

- Make `PersistentCopilotSdkAgent` inherit `StreamingAgentBase`
- In `__init__`: create `AgentSession(gui_session_id=session_id, lm_type="github_copilot_sdk_agent")` and pass to `super().__init__(session)`
- The current stream logic lives in module-level async generator functions, not on the class. These need to be moved onto the class as `_run_turn()`.
- Move `token_queue` from a local variable to `self._event_queue` (inherited)
- Remove `_suspended_streams` dict and cleanup function
- Move module-level `_prompt_lock` onto `AgentSession`

**Risk**: Medium — requires moving free-function streaming logic onto the class.

**Validation**: Run existing tests. Test Copilot SDK prompt with tool calls and permission approval flow.

---

### Task 5: Wrap Claude SDK in a `StreamingAgentBase` subclass

**File**: `chat_package/ask_claude_sdk_agent.py`

- Create `ClaudeSdkAgent(StreamingAgentBase)` wrapper class around the 3rd-party `ClaudeSDKClient`
- In `__init__`: create `AgentSession(gui_session_id=session_id, lm_type="claude_sdk_agent")`, pass to `super().__init__(session)`, store `self.client = ClaudeSDKClient(...)`
- `close()` → `self.client.disconnect()`
- `cancel()` → `self.client.interrupt()`
- `running` → delegate to client state + `not self.session._closed`
- `_run_turn()` → extract from current free-function streaming logic
- Remove `_suspended_claude_sdk_streams` dict and cleanup function
- Update `create_claude_sdk_agent()` to return `ClaudeSdkAgent` instance

**Risk**: Medium — same challenge as Copilot: free-function streaming logic needs to move onto the class.

**Validation**: Run existing tests. Test Claude SDK prompt with tool calls and permission flow.

---

### Task 6: Extract `AbstractSubprocessAgent` and port CLI agents

**File**: `chat_package/subprocess_agent.py` (new)

Create `AbstractSubprocessAgent(StreamingAgentBase)` containing the shared subprocess + JSON-RPC infrastructure that is currently triplicated across `acp_agent.py`, `ask_githubcopilot_cli_persistent.py`, and `ask_codex_cli_persistent.py`:

Shared fields to pull up:
- `self.process: asyncio.subprocess.Process | None`
- `self._next_request_id: int`
- `self._pending: dict[int, asyncio.Future]`
- `self._write_lock: asyncio.Lock`
- `self._server_request_tasks: dict[int, asyncio.Task]`
- `self._reader_task: asyncio.Task | None`
- `self._stderr_task: asyncio.Task | None`

Shared methods to pull up:
- `_write_json(data)` — write JSON-RPC message to stdin
- `_request(method, params, timeout)` — send request, await response future
- `_notify(method, params)` — send notification (no response)
- `_read_loop()` — line-delimited JSON reader, dispatch to `_pending` or `_handle_server_request()`
- `_stderr_loop()` — read and log stderr
- `_fail_pending(error)` — reject all pending futures
- `running` property → `process is not None and process.returncode is None`
- `close()` — idempotent: session-close RPC → stdin.close → terminate → kill-on-timeout → task cleanup
- `cancel()` — cancel permission tasks → send cancel RPC

Hook methods for subclasses to override:
- `_build_argv() -> list[str]` — subprocess command
- `_build_env() -> dict` — environment variables
- `_init_sequence()` — initialization RPCs after process spawn
- `_cancel_rpc()` — the specific cancel/interrupt RPC call
- `_close_rpc()` — the specific session-close RPC call
- `_handle_server_request(message)` — protocol-specific server-initiated requests

Then update:
- `acp_agent.py` — `PersistentAcpAgent` inherits `AbstractSubprocessAgent` instead of `StreamingAgentBase` directly. Remove all JSON-RPC plumbing that moved to the parent.
- `ask_githubcopilot_cli_persistent.py` — `PersistentCopilotCliAgent` inherits `AbstractSubprocessAgent`. Remove duplicated JSON-RPC plumbing (~200 lines).
- `ask_codex_cli_persistent.py` — `PersistentCodexCliAgent` inherits `AbstractSubprocessAgent`. Remove duplicated JSON-RPC plumbing (~200 lines).

**Risk**: Medium — three files change simultaneously, but they share nearly identical code.

**Validation**: Test all three subprocess agents: ACP, Copilot CLI, Codex CLI. Verify process spawn, prompt streaming, cancel, close, and permission approval for each.

---

### Task 7: Add agent registry

**Files**: each agent module + `chat_package/backend.py`

Add `register_agent_type()` function in `backend.py`:
```python
_agent_factories: dict[str, Callable[[str], Awaitable[StreamingAgentBase]]] = {}

def register_agent_type(lm_type: str, factory: Callable):
    _agent_factories[lm_type] = factory
```

At the bottom of each agent module, add a registration call:
- `acp_agent.py`: `register_agent_type("acp_agent", create_acp_agent)`
- `ask_codex_sdk_agent.py`: `register_agent_type("codex_sdk_agent", create_codex_sdk_agent)`
- `ask_githubcopilot_sdk_agent.py`: `register_agent_type("github_copilot_sdk_agent", create_gh_agent)`
- `ask_claude_sdk_agent.py`: `register_agent_type("claude_sdk_agent", create_claude_sdk_agent)`
- `ask_githubcopilot_cli_persistent.py`: `register_agent_type("github_copilot_cli_persistent", create_gh_cli_persistent_agent)`
- `ask_codex_cli_persistent.py`: `register_agent_type("codex_cli_persistent", create_codex_cli_persistent_agent)`

Note: The current backend uses lazy imports to avoid loading heavyweight SDKs until needed. The registry must preserve this — use `importlib.import_module()` to lazily resolve factories:
```python
_agent_module_map: dict[str, tuple[str, str]] = {
    "codex_sdk_agent": (".ask_codex_sdk_agent", "create_codex_sdk_agent"),
    "github_copilot_sdk_agent": (".ask_githubcopilot_sdk_agent", "create_gh_agent"),
    ...
}
```

**Risk**: Low.

**Validation**: Verify that importing `backend.py` does NOT eagerly import any SDK module. Test that `get_agent()` resolves the correct factory for each `lm_type`.

---

### Task 8: Refactor `backend.py` dispatch to use registry + typed interface

**File**: `chat_package/backend.py`

Replace these dispatch blocks with uniform calls through `StreamingAgentBase`:

1. **`get_agent()`** (~60-line if/elif) → look up factory in `_agent_factories` (or lazy `_agent_module_map`), call it, cache in `_sessions` dict typed as `dict[tuple[str, str], StreamingAgentBase]`

2. **`_provider_event_stream()`** (~45-line dispatch) → just call `agent.stream_prompt(prompt)` — every agent now returns the same async generator shape

3. **`interrupt()`** (~55-line dispatch) → just call `agent.cancel()`

4. **`resume_stream()`** (~50-line dispatch) → just call `StreamingAgentBase.resume_stream(session_id)`

5. **`_close_cached_agent()`** — remove duck-typing (`getattr(agent, "close")`), just call `agent.close()`

6. **`_cached_agent_is_alive()`** — remove duck-typing (`getattr(agent, "running")`), just check `agent.running`

**Risk**: Medium — this is the payoff step, touches the central dispatch layer.

**Validation**: End-to-end test of every agent type through the backend HTTP endpoints: `/chat/{session_id}`, `/interrupt/{session_id}`, `/resume/{session_id}`. Verify agent caching, retirement of old sessions, and shutdown cleanup all still work.

---

## Ordering constraints

```
Task 1 (create base classes)
  ├── Task 2 (ACP)  ─────────┐
  ├── Task 3 (Codex SDK)      │
  ├── Task 4 (Copilot SDK)    ├── Task 6 (AbstractSubprocessAgent + CLI agents)
  └── Task 5 (Claude SDK)     │       depends on Task 2 (ACP) being done first
                               │
                               └── Task 7 (registry) ── Task 8 (backend refactor)
                                    depends on all agents being ported (Tasks 2-6)
```

- Task 1 must be done first
- Tasks 2-5 are independent of each other (can be parallelized)
- Task 6 depends on Task 2 (ACP must be on StreamingAgentBase before extracting AbstractSubprocessAgent from it)
- Task 7 depends on Tasks 2-6 (all agents must implement StreamingAgentBase before the registry can type them)
- Task 8 depends on Task 7
