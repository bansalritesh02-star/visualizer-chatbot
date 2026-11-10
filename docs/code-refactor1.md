# Event Stream Refactor: Extracting a Common Base Class

## Problem

The six agent implementations — Copilot SDK, Codex SDK, Claude SDK, ACP, Copilot CLI
Persistent, and Codex CLI Persistent — each independently implement the same
event-streaming machinery for pushing events to the frontend. This results in ~500
lines of near-identical code duplicated across files, making bug fixes risky (must be
applied in 6 places) and new agent onboarding slow.

### Files involved

| Agent              | File                                  | Event queue field    | Suspend registry                     |
|--------------------|---------------------------------------|----------------------|--------------------------------------|
| Copilot SDK        | `ask_githubcopilot_sdk_agent.py`      | `token_queue` (local)| `_suspended_streams`                 |
| Codex SDK          | `ask_codex_sdk_agent.py`              | `self._event_queue`  | `_suspended_codex_sdk_streams`       |
| Claude SDK         | `ask_claude_sdk_agent.py`             | `queue` (local)      | `_suspended_claude_sdk_streams`      |
| ACP                | `acp_agent.py`                        | `self._event_queue`  | `_suspended_acp_streams`             |
| Copilot CLI        | `ask_githubcopilot_cli_persistent.py` | `self._event_queue`  | `_suspended_cli_streams`             |
| Codex CLI          | `ask_codex_cli_persistent.py`         | `self._event_queue`  | `_suspended_codex_streams`           |

---

## What's Duplicated

Every agent repeats the same three concerns:

### 1. Event Queue Management

Creating an `asyncio.Queue`, registering it with `permission_bridge`, and pushing
typed events into it. All four agents emit the same event shapes:

- `{"type": "text", "content": ...}`
- `{"type": "reasoning", "content": ...}`
- `tool_call_event(tool_call_id=..., name=..., title=..., arguments=...)`
- `tool_result_event(tool_call_id=..., output=..., error=...)`
- `{"type": "tool_progress", "tool_call_id": ..., "content": ...}`
- `{"type": "error", "content": ...}`
- `{"type": "interrupted", "content": ""}`

### 2. Stream Drain Loop

The pattern of pulling items from the queue while waiting for a "done" signal. Three
structural variants exist but they are semantically identical:

- **Copilot**: `token_queue.get()` vs `idle_event.wait()`
- **Codex**: `queue.get()` vs `done` future
- **ACP**: `queue.get()` vs `request_task` future
- **Claude**: `queue.get()` vs `None` sentinel

### 3. Stream Suspend/Resume

Every agent handles `_stream_end` the same way: stash the queue + task into a
`_suspended_*` dict, then resume by re-entering the drain loop. Each has its own
`_cleanup_suspended_*` and `_resume_*` function doing the same thing.

---

## Proposed Architecture

Two layers — one for event emission and one for stream lifecycle:

```
┌─────────────────────────────────────┐
│       StreamingAgentBase            │  ← Base class
│  - queue: asyncio.Queue             │
│  - session_id: str                  │
│  - _prompt_lock: asyncio.Lock       │
│                                     │
│  emit_text(content)                 │
│  emit_reasoning(content)            │
│  emit_tool_call(id, name, args)     │
│  emit_tool_result(id, output, err)  │
│  emit_tool_progress(id, content)    │
│  emit_error(content)                │
│  emit_interrupted()                 │
│                                     │
│  stream_prompt(prompt) → AsyncGen   │  ← owns drain + suspend/resume
│  resume_stream() → AsyncGen         │
│  register() / unregister()          │
└──────────────┬──────────────────────┘
               │ inherits
    ┌──────────┼──────────┬──────────────┐
    │          │          │              │
Copilot    Codex     Claude          ACP
(overrides   (overrides  (overrides    (already has
 _run_turn)  _run_turn)  _run_turn)    stream_prompt)
```

### Option A — Mixin for `emit_*` methods only (minimal, safest)

A `StreamEmitterMixin` that provides `emit_text()`, `emit_reasoning()`,
`emit_tool_call()`, etc. Each method does `self._event_queue.put_nowait(...)`.
The agents inherit the mixin and call `self.emit_text(content)` instead of
`queue.put_nowait({"type": "text", ...})`.

**Pros**: Drop-in, no behavioral change, low risk.
**Cons**: Doesn't deduplicate the drain/suspend logic.

### Option B — Base class that also owns drain + suspend/resume (recommended)

A `StreamingAgentBase` that provides:

1. **`emit_*` methods** — same as Option A
2. **`stream_prompt(prompt)`** — the async generator that creates the queue, registers
   with `pb`, runs a subclass-provided `_run_turn(prompt)` coroutine, drains the
   queue, handles `_stream_end` suspend, and does cleanup in `finally`
3. **`resume_stream(session_id)`** — one implementation replaces all 4 `_resume_*`
   functions
4. **Module-level `_suspended_streams`** — one shared dict (keyed by `session_id`)
   replaces the 4 separate dicts

Each agent subclass overrides only **`_run_turn(prompt)`** — the part that actually
talks to the provider SDK and calls `self.emit_text(...)`, `self.emit_tool_call(...)`,
etc.

---

## Rough Sketch of the Base Class

```python
class StreamingAgentBase:
    _suspended: ClassVar[dict[str, dict]] = {}

    def __init__(self, session_id: str):
        self.gui_session_id = session_id
        self._event_queue: asyncio.Queue | None = None
        self._prompt_lock = asyncio.Lock()

    # -- Emit methods (subclasses call these) --

    def emit_text(self, content: str):
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "text", "content": content})

    def emit_reasoning(self, content: str):
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "reasoning", "content": content})

    def emit_tool_call(self, *, tool_call_id, name, title=None, arguments=None, status="running"):
        if self._event_queue is not None:
            self._event_queue.put_nowait(
                tool_call_event(
                    tool_call_id=tool_call_id,
                    name=name,
                    title=title,
                    arguments=arguments,
                    status=status,
                )
            )

    def emit_tool_result(self, *, tool_call_id, output=None, error=None, status=None):
        if self._event_queue is not None:
            self._event_queue.put_nowait(
                tool_result_event(
                    tool_call_id=tool_call_id,
                    output=output,
                    error=error,
                    status=status,
                )
            )

    def emit_tool_progress(self, *, tool_call_id, content):
        if self._event_queue is not None:
            self._event_queue.put_nowait({
                "type": "tool_progress",
                "tool_call_id": tool_call_id,
                "content": content,
            })

    def emit_error(self, content: str):
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "error", "content": content})

    def emit_interrupted(self):
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "interrupted", "content": ""})

    # -- Subclass overrides this --

    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        """Drive the provider, call emit_* methods, set done when finished."""
        raise NotImplementedError

    # -- Stream lifecycle (base handles) --

    async def stream_prompt(self, prompt: str):
        """Queue + drain + suspend/resume — one implementation for all agents."""
        await self._prompt_lock.acquire()
        queue = asyncio.Queue()
        self._event_queue = queue
        pb.register_stream_queue(self.gui_session_id, queue)
        done = asyncio.get_running_loop().create_future()
        turn_task = asyncio.create_task(self._run_turn(prompt, done))
        suspended = False
        try:
            async for event in self._drain(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    self._suspended[self.gui_session_id] = {
                        "agent": self, "queue": queue,
                        "done": done, "turn_task": turn_task,
                    }
                    return
                yield event
        finally:
            if not suspended:
                if not turn_task.done():
                    await self.cancel()
                    turn_task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await turn_task
                pb.unregister_stream_queue(self.gui_session_id, queue)
                if self._event_queue is queue:
                    self._event_queue = None
                self._prompt_lock.release()

    @classmethod
    async def resume_stream(cls, session_id: str):
        """Resume after permission approval — replaces all _resume_* functions."""
        state = cls._suspended.pop(session_id, None)
        if state is None:
            raise RuntimeError(f"No suspended stream for session {session_id}")
        agent = state["agent"]
        queue = state["queue"]
        done = state["done"]
        turn_task = state["turn_task"]
        suspended = False
        try:
            async for event in agent._drain(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    cls._suspended[session_id] = state
                    return
                yield event
        finally:
            if not suspended:
                if not turn_task.done():
                    await agent.cancel()
                    turn_task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await turn_task
                pb.unregister_stream_queue(session_id, queue)
                if agent._event_queue is queue:
                    agent._event_queue = None
                agent._prompt_lock.release()
```

---

## What Stays Agent-Specific

- **Event translation**: Each provider SDK has its own event/notification types.
  Copilot maps `SessionEventType.ASSISTANT_MESSAGE_DELTA` → `emit_text()`. Codex maps
  `AgentMessageDeltaNotification` → `emit_text()`. ACP maps `agent_message_chunk` →
  `emit_text()`. This mapping logic stays in each subclass's `_run_turn` /
  notification handler.

- **Permission handling**: Each provider has its own approval protocol (Copilot's
  `on_permission_request`, Codex's sync approval callback, ACP's
  `session/request_permission`). This stays per-agent.

- **Process lifecycle** (`start`, `close`): Provider-specific, stays in subclasses.
  ACP already has this well-structured.

---

## Migration Path

| Step | Change                                                        | Risk  |
|------|---------------------------------------------------------------|-------|
| 1    | Create `StreamEmitterMixin` with `emit_*` methods (Option A)  | Low   |
| 2    | Have ACP inherit the mixin, replace `put_nowait` calls         | Low   |
| 3    | Have Codex SDK inherit the mixin                               | Low   |
| 4    | Refactor ACP's `stream_prompt` into `StreamingAgentBase`       | Med   |
| 5    | Port Codex SDK's `stream_prompt` to use the base class         | Med   |
| 6    | Port Copilot SDK (needs moving stream logic onto the class)    | High  |
| 7    | Port Claude SDK (also free functions, needs wrapping)          | High  |

The Copilot and Claude SDK agents are the hardest to port because their stream logic
lives in module-level async generator functions rather than on the agent class. Those
would need to be moved onto `PersistentCopilotSdkAgent` / the Claude client wrapper
first.

---

## Why Option B Is Recommended

The drain loop is the biggest source of subtle bugs (race conditions between queue
and done signals, cleanup ordering in `finally` blocks). Having one tested
implementation instead of 4 near-copies is a significant maintainability win. The
suspend/resume pattern is already identical across all agents — the only difference
is what gets stashed alongside the queue (a `Task`, a `Future`, or an `Event`), and
that can be generalized with a single "done signal" abstraction.

---
---

# Session & Lifecycle Refactor: Extracting a Common Session Manager

## Problem

The backend (`backend.py`) manages agent lifecycles through a flat `agents` dict
keyed by `(lm_type, session_id)` tuples. Agent creation, caching, retirement, and
teardown are scattered across:

1. **`backend.py`** — the cache (`agents` dict), `get_agent()` factory with a giant
   if/elif chain, `_close_cached_agent()`, `_retire_other_session_agents()`,
   shutdown handler, interrupt dispatch, resume dispatch
2. **Each agent module** — its own `create_*` factory function, `close()` method,
   `cancel()` method, and `running` property

Every agent duplicates the same lifecycle contract (`_closed` flag, `running`
property, `close()` idempotency guard, `cancel()` for in-flight work) but
implements it differently. The backend cache uses duck-typing (`getattr(agent,
"running", None)`) because there's no shared interface.

---

## Current State: How Each Agent Manages Lifecycle

| Aspect               | Copilot SDK                           | Codex SDK                             | Claude SDK                            | ACP                                    |
|-----------------------|---------------------------------------|---------------------------------------|---------------------------------------|----------------------------------------|
| **Class**             | `PersistentCopilotSdkAgent`           | `PersistentCodexSdkAgent`             | `ClaudeSDKClient` (3rd-party)         | `PersistentAcpAgent`                   |
| **Session ID field**  | constructor arg (not stored as field) | `self.gui_session_id`                 | none (free functions take session_id) | `self.gui_session_id`                  |
| **SDK handle**        | `self.client` + `self.session`        | `self.codex` + `self.thread`          | the `ClaudeSDKClient` itself          | `self.process` (subprocess)            |
| **Provider session**  | Copilot SDK session object            | thread_id in Codex                    | implicit in client connection         | `self.acp_session_id` (protocol-level) |
| **`_closed` flag**    | `self._closed`                        | `self._closed`                        | none (client has own state)           | `self._closed`                         |
| **`running` prop**    | `not self._closed`                    | `not self._closed`                    | none                                  | `process.returncode is None`           |
| **`close()` pattern** | disconnect session → stop client      | cancel turn → codex.close()           | client.disconnect()                   | session/close → stdin.close → terminate|
| **`cancel()` pattern**| `session.abort()`                     | `turn.interrupt()` + set done future  | `client.interrupt()`                  | cancel tasks → session/cancel notify   |
| **Creation function** | `create_gh_agent(session_id)`         | `create_codex_sdk_agent(session_id)`  | `create_claude_sdk_agent(session_id)` | subclass overrides `_build_argv()`     |
| **Custom agent**      | `self.custom_agent`                   | `self.custom_agent`                   | baked into options at creation         | `self.custom_agent`                    |
| **Prompt lock**       | none (uses module-level `_prompt_lock`)| `self._prompt_lock`                  | none (free-function level)            | `self._prompt_lock`                    |
| **WebSocket reg**     | module-level functions                | module-level functions                | module-level functions                | module-level functions                 |

### Observations

1. **Every agent stores `_closed` + `running`** — identical pattern, 4 implementations
2. **Every agent stores `custom_agent`** — used for prompt context and MCP merging
3. **Every agent stores `gui_session_id`** — the backend session key
4. **Close is always idempotent** — `if self._closed: return` at the top
5. **`_prompt_lock`** appears in 2 of 4 agents but would be needed in all for correctness
6. **The backend cache uses duck typing** — `getattr(agent, "running")`, `getattr(agent, "close")`
7. **`backend.py` has ~50-line if/elif blocks** for `get_agent()`, `interrupt()`, `_provider_event_stream()`, and `resume_stream()` that dispatch by string

---

## Proposed Architecture

Two new abstractions:

### 1. `AgentSession` — Data object for session state

A lightweight container holding the information that is common to every agent session.
Not a base class for agents — it's a *field* of the agent, separating session identity
from provider-specific SDK handles.

```python
@dataclass
class AgentSession:
    """Immutable identity + mutable lifecycle state for one GUI session."""
    gui_session_id: str
    lm_type: str
    custom_agent: custom_agents.CustomAgentProfile | None = None
    created_at: float = field(default_factory=time.monotonic)

    # Mutable lifecycle state
    _closed: bool = field(default=False, init=False)
    _prompt_lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)

    @property
    def running(self) -> bool:
        return not self._closed

    def mark_closed(self) -> bool:
        """Returns True if this call transitioned from open → closed."""
        if self._closed:
            return False
        self._closed = True
        return True
```

### 2. `StreamingAgentBase` — ABC that contains `AgentSession`

The single base class for all agents. It *contains* an `AgentSession` (has-a) and
combines the lifecycle contract with the streaming behavior from Part 1. There is no
separate `AbstractAgentSession` layer — `StreamingAgentBase` is the abstract agent
session, and it also owns the event queue machinery.

```python
class StreamingAgentBase(ABC):
    """Base class for all agent types.
    Contains AgentSession (data) + defines lifecycle contract + streaming behavior."""

    _suspended: ClassVar[dict[str, dict]] = {}

    def __init__(self, session: AgentSession):
        self.session = session
        self._event_queue: asyncio.Queue | None = None

    # -- Delegate to AgentSession --

    @property
    def gui_session_id(self) -> str:
        return self.session.gui_session_id

    @property
    def running(self) -> bool:
        return self.session.running

    @property
    def custom_agent(self) -> custom_agents.CustomAgentProfile | None:
        return self.session.custom_agent

    # -- Lifecycle contract (subclasses implement) --

    @abstractmethod
    async def close(self) -> None:
        """Idempotent teardown. Subclasses call session.mark_closed() first."""
        ...

    @abstractmethod
    async def cancel(self) -> None:
        """Cancel in-flight work without closing the session."""
        ...

    @abstractmethod
    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        """Drive the provider, call emit_* methods, set done when finished."""
        ...

    # -- Streaming behavior (base handles) --

    def emit_text(self, content: str): ...
    def emit_reasoning(self, content: str): ...
    def emit_tool_call(self, *, tool_call_id, name, **kw): ...
    def emit_tool_result(self, *, tool_call_id, **kw): ...
    def emit_tool_progress(self, *, tool_call_id, content): ...
    def emit_error(self, content: str): ...
    def emit_interrupted(self): ...

    async def stream_prompt(self, prompt: str):
        """Queue + drain + suspend/resume — one implementation for all agents."""
        ...  # (full implementation in Part 1 sketch above)

    @classmethod
    async def resume_stream(cls, session_id: str):
        """Resume after permission approval — replaces all _resume_* functions."""
        ...
```

### Architecture Diagram

```
┌───────────────────────────────────────────────────────┐
│                 StreamingAgentBase (ABC)               │
│                                                       │
│  ┌─────────────────────────┐                          │
│  │     AgentSession        │  ← contained data object │
│  │  gui_session_id,        │                          │
│  │  lm_type, custom_agent, │                          │
│  │  _closed, _prompt_lock, │                          │
│  │  created_at             │                          │
│  └─────────────────────────┘                          │
│                                                       │
│  Lifecycle contract:                                  │
│    running, close(), cancel()                         │
│                                                       │
│  Streaming behavior:                                  │
│    emit_*, stream_prompt(), resume_stream(),          │
│    drain loop, suspend/resume, queue management       │
│                                                       │
│  Subclass provides:                                   │
│    _run_turn(prompt, done)                            │
└───────────────────┬───────────────────────────────────┘
                    │ inherits
     ┌──────────────┼──────────┬──────────────────────┐
     │              │          │                      │
CopilotSDK     CodexSDK   ClaudeSDK    AbstractSubprocessAgent
Agent           Agent      Agent        (process lifecycle, JSON-RPC,
                                         reader/stderr tasks, running)
                                              │ inherits
                                  ┌───────────┼───────────┐
                                  │           │           │
                               AcpAgent  CopilotCli   CodexCli
                                         Agent        Agent
```

---

## Backend Cache Refactor

The `backend.py` `agents` dict and its dispatch chains become:

### Before (current)

```python
agents: dict[tuple[str, str], Any] = {}

async def get_agent(lm_type, session_id):
    # 50+ lines of if/elif per lm_type
    if lm_type == "codex_sdk_agent":
        from .ask_codex_sdk_agent import create_codex_sdk_agent
        agent = await create_codex_sdk_agent(session_id)
    elif lm_type == "claude_sdk_agent":
        ...
    # same pattern for interrupt, resume, provider_event_stream
```

### After (proposed)

```python
# --- Agent registry ---
# Each module registers itself at import time.
_agent_factories: dict[str, Callable[[str], Awaitable[StreamingAgentBase]]] = {}

def register_agent_type(lm_type: str, factory: Callable):
    _agent_factories[lm_type] = factory

# --- Typed cache ---
_sessions: dict[tuple[str, str], StreamingAgentBase] = {}

async def get_agent(lm_type: str, session_id: str) -> StreamingAgentBase:
    key = (lm_type, session_id)
    agent = _sessions.get(key)
    if agent is not None and agent.running:
        return agent
    async with await _get_session_lock(session_id):
        # ... same re-check + retire logic ...
        factory = _agent_factories.get(lm_type)
        if factory is None:
            raise ValueError(f"Unknown agent type: {lm_type}")
        agent = await factory(session_id)
        _sessions[key] = agent
        return agent
```

This eliminates:
- The 50-line `get_agent()` if/elif chain
- The 50-line `_provider_event_stream()` dispatch
- The 50-line `interrupt()` dispatch
- The 50-line `resume_stream()` dispatch
- `_cached_agent_is_alive()` duck typing
- `_close_cached_agent()` duck typing

Each agent module does `register_agent_type("codex_sdk_agent", create_codex_sdk_agent)`
at the bottom, and the backend works uniformly through the `StreamingAgentBase` interface.

---

## What `AgentSession` Enables for Future Features

Having a first-class session object opens the door to features that are currently
impossible because session state is scattered:

| Feature                  | How `AgentSession` enables it                          |
|--------------------------|--------------------------------------------------------|
| **Session metrics**      | `created_at`, add `prompt_count`, `total_tokens`       |
| **Session list API**     | Iterate `_sessions.values()` → return session metadata |
| **Session timeout**      | Compare `created_at` + `last_active_at` vs threshold   |
| **Multi-session UI**     | Each session is a real object the frontend can query    |
| **Session persistence**  | Serialize `AgentSession` fields to resume across restarts |
| **Audit logging**        | Centralized session events (open/close/error) in one place |

---

## CLI Persistent Agents: Validation

The two CLI persistent agents — `PersistentCopilotCliAgent` (`ask_githubcopilot_cli_persistent.py`)
and `PersistentCodexCliAgent` (`ask_codex_cli_persistent.py`) — were examined to validate
that they fit the proposed paradigm. They are the strongest argument for it.

### Field-level match

| Field / Method        | StreamingAgentBase   | Copilot CLI (line) | Codex CLI (line) | ACP       |
|-----------------------|----------------------|--------------------|------------------|-----------|
| `gui_session_id`      | `AgentSession`       | 141                | 259              | yes       |
| `custom_agent`        | `AgentSession`       | 144                | 262              | yes       |
| `_closed`             | `AgentSession`       | 157                | 277              | yes       |
| `_prompt_lock`        | `AgentSession`       | 151                | 270              | yes       |
| `_event_queue`        | `StreamingAgentBase` | 152                | 271              | yes       |
| `running`             | contract             | 161                | 287              | yes       |
| `close()`             | contract             | 778                | 1239             | yes       |
| `cancel()`            | contract             | 761                | 1209             | yes       |
| `stream_prompt()`     | contract             | 709                | 1152             | yes       |
| `start()`             | subprocess-specific  | 164                | 290              | yes       |
| `process`             | subprocess-specific  | 145                | 263              | yes       |
| suspended stream dict | module-level         | `_suspended_cli_streams` (115) | `_suspended_codex_streams` (70) | yes |

### Key findings

1. **Identical `running` implementation** — both use `process is not None and
   process.returncode is None`, same as `PersistentAcpAgent`.

2. **Identical `close()` skeleton** — idempotency guard (`if self._closed: return`),
   then session-close RPC, then `stdin.close()`, then `terminate()` with kill-on-timeout
   fallback, then task cleanup.

3. **Identical `cancel()` pattern** — cancel permission tasks first, then send the
   cancel/interrupt RPC.

4. **Identical `stream_prompt()` pattern** — cleanup suspended stream → acquire
   `_prompt_lock` → create queue → register with `permission_bridge` → drain events →
   handle `_stream_end` suspension → cleanup in finally block.

5. **Shared subprocess machinery** — all three subprocess agents (`AcpAgent`,
   `CopilotCliAgent`, `CodexCliAgent`) duplicate the JSON-RPC reader loop,
   `_request()`/`_notify()` helpers, `_write_lock`, `_pending` futures dict,
   `_next_request_id`, `_reader_task`, `_stderr_task`, and process lifecycle.

### Conclusion

These agents don't just fit the paradigm — they triple-duplicate ~200 lines of
subprocess + JSON-RPC infrastructure with `PersistentAcpAgent`. An
`AbstractSubprocessAgent` intermediate layer would eliminate this triplication.
The only differences across the three are RPC method names and a few
protocol-specific fields (`acp_session_id` vs `thread_id` + `_active_turn_id`).

---

## What Stays Agent-Specific

- **SDK handle management**: Copilot owns `client` + `session`, Codex owns `codex` +
  `thread`, ACP owns `process` + `acp_session_id`. These stay as subclass fields.

- **Creation logic**: Model resolution, MCP server merging, environment setup,
  approval handler wiring — all provider-specific, stays in each `create_*` function.

- **Close teardown steps**: Copilot disconnects session then stops client, Codex
  closes the Codex client, ACP sends session/close then terminates the subprocess.
  Each subclass implements its own `close()` after calling `session.mark_closed()`.

- **Cancel semantics**: Copilot calls `session.abort()`, Codex calls
  `turn.interrupt()`, ACP sends `session/cancel`. Each subclass implements `cancel()`.

- **RPC method names** (subprocess agents): ACP uses `session/prompt`, Copilot CLI
  uses `session/prompt`, Codex CLI uses `turn/start` + `turn/interrupt`. These are
  parameterized via hook methods on `AbstractSubprocessAgent`.

---

## Migration Path

| Step | Change                                                                         | Risk  |
|------|--------------------------------------------------------------------------------|-------|
| 1    | Create `AgentSession` dataclass + `StreamingAgentBase` ABC (contains `AgentSession`) | None  |
| 2    | Have `PersistentAcpAgent` inherit `StreamingAgentBase`                          | Low   |
| 3    | Have `PersistentCodexSdkAgent` inherit `StreamingAgentBase`                    | Low   |
| 4    | Have `PersistentCopilotSdkAgent` inherit `StreamingAgentBase`                  | Med   |
| 5    | Wrap Claude SDK's `ClaudeSDKClient` in a `StreamingAgentBase` subclass         | Med   |
| 6    | Extract `AbstractSubprocessAgent` from ACP, port Copilot CLI + Codex CLI       | Med   |
| 7    | Add `register_agent_type()` calls in each module                               | Low   |
| 8    | Refactor `backend.py` to use registry + typed interface                        | Med   |

Step 1 is a pure addition with zero risk. Steps 2-5 are independent and can be done
in any order. Step 6 extracts the shared subprocess infrastructure from ACP and ports
the two CLI agents onto it. Step 8 is the payoff — the backend dispatch
simplification.

---

## Combined Architecture Summary

The full refactor (event streaming + session/lifecycle) produces this final shape —
two abstractions, not three. `StreamingAgentBase` contains `AgentSession` and is the
single ABC that all agents inherit from:

```
┌───────────────────────────────────────────────────────┐
│                 StreamingAgentBase (ABC)               │
│                                                       │
│  ┌─────────────────────────┐                          │
│  │     AgentSession        │  ← contained data object │
│  │  session_id, lm_type,   │                          │
│  │  custom_agent, _closed,  │                          │
│  │  _prompt_lock, created_at│                          │
│  └─────────────────────────┘                          │
│                                                       │
│  Lifecycle: running, close(), cancel()                │
│  Streaming: emit_*, stream_prompt(), resume_stream()  │
│  Subclass hook: _run_turn(prompt, done)               │
└───────────────────┬───────────────────────────────────┘
                    │ inherits
     ┌──────────────┼──────────┬──────────────────────┐
     │              │          │                      │
CopilotSDK     CodexSDK   ClaudeSDK    AbstractSubprocessAgent
Agent           Agent      Agent        (process lifecycle, JSON-RPC,
                                         reader/stderr tasks, running)
                                              │ inherits
                                  ┌───────────┼───────────┐
                                  │           │           │
                               AcpAgent  CopilotCli   CodexCli
                                         Agent        Agent
```

Backend becomes:

```
┌──────────────────────────────────────────────┐
│  backend.py                                   │
│                                               │
│  _agent_factories: dict[str, factory]         │  ← populated by register_agent_type()
│  _sessions: dict[(lm_type, session_id),       │
│                   StreamingAgentBase]          │  ← typed, no duck typing
│                                               │
│  get_agent(lm_type, session_id)               │  ← 5 lines, uses registry
│  interrupt(session_id) → agent.cancel()       │  ← 3 lines, uniform
│  close_session(session_id) → agent.close()    │  ← 3 lines, uniform
│  resume(session_id) → agent.resume_stream()   │  ← 3 lines, uniform
└──────────────────────────────────────────────┘
```

Total estimated reduction: **~600 lines** of duplicated lifecycle + dispatch code
across `backend.py` and the six agent modules.
