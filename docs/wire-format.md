# GitHub Copilot SDK Agent — Event Streaming Wire Format

This document traces how events from the GitHub Copilot SDK agent are streamed to the
frontend, covering every transformation layer from SDK callback to rendered UI state.

---

## Architecture Overview

```
┌──────────────────┐     sync callback      ┌────────────────┐
│  Copilot SDK     │ ───────────────────────▶│ asyncio.Queue  │
│  SessionEvents   │   (thread-safe put)     │   (bridge)     │
└──────────────────┘                         └───────┬────────┘
                                                     │ async get()
                                                     ▼
                                          ┌─────────────────────┐
                                          │ _invoke_model_stream │
                                          │  (async generator)   │
                                          │  internal event dicts│
                                          └──────────┬──────────┘
                                                     │ yield
                                                     ▼
                                          ┌─────────────────────┐
                                          │ _data_stream_protocol│
                                          │  Vercel AI SDK v1    │
                                          │  lifecycle wrapping  │
                                          └──────────┬──────────┘
                                                     │ yield
                                                     ▼
                                          ┌─────────────────────┐
                                          │  sse_token_stream    │
                                          │  data: {json}\n\n   │
                                          └──────────┬──────────┘
                                                     │ HTTP StreamingResponse
                                                     ▼
                                          ┌─────────────────────┐
                                          │  consumeSseResponse  │
                                          │  parseSsePayload     │
                                          │  → StreamEvent       │
                                          └──────────┬──────────┘
                                                     │ onEvent()
                                                     ▼
                                          ┌─────────────────────┐
                                          │ applyStreamEvent     │
                                          │ ToMessages           │
                                          │  → assistant-ui      │
                                          │    ContentParts      │
                                          └─────────────────────┘
```

---

## Stage 1 — SDK Callbacks → Internal Event Dicts

**File:** `python-chat-demon-whl/src/chat_package/ask_githubcopilot_sdk_agent.py`
(lines 320–511)

The Copilot SDK session fires synchronous `SessionEventType` callbacks. A `handler`
function registered via `session.on()` converts each callback into a plain Python dict
and pushes it into an `asyncio.Queue` using `loop.call_soon_threadsafe`.

### Event mapping

| SDK `SessionEventType`            | Internal dict `type` | Key fields                                |
| --------------------------------- | -------------------- | ----------------------------------------- |
| `ASSISTANT_MESSAGE_DELTA`         | `text`               | `content` (string delta)                  |
| `ASSISTANT_MESSAGE`               | `text`               | `content` (full string, non-streaming)    |
| `ASSISTANT_REASONING_DELTA`       | `reasoning`          | `content` (string delta)                  |
| `ASSISTANT_REASONING`             | `reasoning`          | `content` (full string, non-streaming)    |
| `TOOL_EXECUTION_START`            | `tool_call`          | `tool_call_id`, `name`, `title`, `input`  |
| `TOOL_EXECUTION_PARTIAL_RESULT`   | `tool_result`        | `tool_call_id`, `output`, status=running  |
| `TOOL_EXECUTION_PROGRESS`         | `tool_progress`      | `tool_call_id`, `content`                 |
| `TOOL_EXECUTION_COMPLETE`         | `tool_result`        | `tool_call_id`, `output`, `error`         |
| `SESSION_ERROR`                   | *(sets error flag)*  | signals `idle_event`                      |
| `SESSION_IDLE`                    | *(no dict)*          | signals `idle_event` → stream ends        |

Helper constructors `tool_call_event()` and `tool_result_event()` from `tool_events.py`
standardize the dict shape and apply `json_safe()` for serialization safety.

---

## Stage 2 — asyncio.Queue Bridge

The SDK callback thread and the async web layer are bridged by an `asyncio.Queue`:

```python
# In the synchronous handler (SDK thread):
loop.call_soon_threadsafe(queue.put_nowait, event_dict)

# In the async generator (web thread):
while not idle_event.is_set():
    event = await queue.get()
    if event is _stream_end:
        # permission suspension (see below)
        break
    yield event
```

The async generator in `_invoke_model_stream()` drains the queue and yields dicts until
`SESSION_IDLE` fires. If a `_stream_end` sentinel arrives (pushed by `permission_bridge`),
the generator saves its state and returns, ending the HTTP response.

---

## Stage 3 — Vercel AI SDK Data Stream Protocol v1 Wrapping

**File:** `python-chat-demon-whl/src/chat_package/backend.py` (lines 43–165)

`_data_stream_protocol()` wraps the raw event stream with lifecycle boundaries and
renames internal types to the Vercel AI SDK Data Stream Protocol v1 wire types.

### Type mapping

| Internal `type`      | Wire `type`              | Wire payload fields                                      |
| -------------------- | ------------------------ | -------------------------------------------------------- |
| *(stream start)*     | `start`                 | `messageId`                                              |
| `text`               | `text-delta`             | `id` (part id), `delta`                                  |
| `reasoning`          | `reasoning-delta`        | `id` (part id), `delta`                                  |
| `tool_call`          | `tool-input-available`   | `toolCallId`, `toolName`, `title`, `input`, `status`     |
| `tool_result`        | `tool-output-available`  | `toolCallId`, `output`, `error`, `status`                |
| `tool_progress`      | `data-tool_progress`     | `data: {toolCallId, content}`, `transient: true`         |
| `permission_request` | `data-permission_request`| `data: {request_id, ...}`, `transient: true`             |
| `error`              | `error`                  | `errorText`                                              |
| `interrupted`        | `data-interrupted`       | `data: {content}`, `transient: true`                     |
| *(stream end)*       | `finish`                 | *(none)*                                                 |

### Lifecycle sub-protocol

Text and reasoning parts are wrapped with open/close boundaries:

- First `text` event opens a text part: `{type: "text-start", id: part_id}`
- Subsequent deltas: `{type: "text-delta", id: part_id, delta: "..."}`
- On switch to reasoning (or stream end): `{type: "text-end", id: part_id}`
- Same pattern for `reasoning-start` / `reasoning-delta` / `reasoning-end`

---

## Stage 4 — SSE Frame Serialization

**File:** `python-chat-demon-whl/src/chat_package/backend.py` (lines 360–391)

`sse_token_stream()` serializes each protocol dict as a standard SSE frame:

```
data: {"type":"text-delta","id":"tp_a1b2c3","delta":"Hello world"}\n\n
```

- Polls for client disconnect every 0.25 seconds via `asyncio.wait_for`
- Terminates the stream with `data: [DONE]\n\n`
- Delivered via FastAPI `StreamingResponse` with headers:
  - `Content-Type: text/event-stream`
  - `Cache-Control: no-cache`
  - `x-vercel-ai-ui-message-stream: v1`

---

## Stage 5 — Frontend SSE Parsing

**File:** `assistant-ui-app/src/runtime/sseProtocol.ts`

### Frame splitting

`consumeSseResponse()` reads from the `ReadableStream`, accumulates text, and splits on
`\n\n` boundaries. Each frame's `data:` lines are extracted and concatenated, then passed
to `parseSsePayload()`.

### Type mapping (wire → StreamEvent)

| Wire `type`              | `StreamEvent` type   | Key fields                                           |
| ------------------------ | -------------------- | ---------------------------------------------------- |
| `text-delta`             | `text`               | `content` (from `delta`)                             |
| `reasoning-delta`        | `reasoning`          | `content` (from `delta`)                             |
| `tool-input-available`   | `tool_call_start`    | `toolCallId`, `toolName`, `title`, `input`, `status` |
| `tool-output-available`  | `tool_call_result`   | `toolCallId`, `output`, `error`, `status`            |
| `data-tool_progress`     | `tool_progress`      | `toolCallId`, `content`                              |
| `data-permission_request`| `permission_request` | `payload` (as `PermissionRequestPayload`)            |
| `data-interrupted`       | `interrupted`        | `content`                                            |
| `error`                  | `error`              | `content` (from `errorText`)                         |
| `finish`                 | `done`               | *(none)*                                             |
| `[DONE]`                 | `null`               | stream reading stops                                 |

### Tool status normalization

`parseToolStatus()` normalizes backend status strings:

| Backend value               | Normalized status |
| --------------------------- | ----------------- |
| `in_progress` / `started`   | `running`         |
| `success` / `done`          | `completed`       |
| `pending`                   | `pending`         |
| `running`                   | `running`         |
| `completed`                 | `completed`       |
| `error` / `failed`          | `error` / `failed`|

---

## Stage 6 — Message State Reduction

**File:** `assistant-ui-app/src/runtime/messageHelpers.ts` (lines 161–272)

`applyStreamEventToMessages()` is a pure reducer: it takes the current message array and
a `StreamEvent`, returning a new message array. Events are batched via
`requestAnimationFrame` in `VisualizerChatProvider.tsx` (lines 81–89) for render
efficiency.

### Event → UI state

| `StreamEvent` type   | UI effect                                                                |
| -------------------- | ------------------------------------------------------------------------ |
| `text`               | Append/merge into the last text `ContentPart`                            |
| `reasoning`          | Append/merge into a reasoning `ContentPart`                              |
| `tool_call_start`    | Upsert a `tool-call` part with `artifact.progressStatus`; skip `ask_user`|
| `tool_call_result`   | Update matching tool-call's `result`, `isError`, `artifact.progressStatus`|
| `tool_progress`      | Update matching tool-call's `artifact.progress` text                     |
| `permission_request` | Inject a synthetic `ask_user` tool-call (toolCallId = request_id)        |
| `done`               | Flip all running tool statuses → `completed`; message → `complete`       |
| `interrupted`        | Mark running tools → `failed`; message → `incomplete/cancelled`          |
| `error`              | Append error text part; message → `incomplete/error`                     |

---

## Permission Request Round-Trip

The permission flow is a stream-suspend/resume pattern over unidirectional SSE:

```
 Frontend                          Backend                        Copilot SDK
    │                                 │                                │
    │◀── SSE: permission_request ─────│◀── _stream_end sentinel ───────│
    │    (stream ends)                │    (generator suspends)        │
    │                                 │                                │
    │── POST /permission/{sid} ──────▶│                                │
    │   {request_id, action}          │── resolve permission future ──▶│
    │                                 │                                │
    │── POST /resume/{sid} ──────────▶│                                │
    │◀── new SSE stream ──────────────│◀── queue continues ────────────│
    │    (same queue, resumed)        │                                │
```

1. Backend pushes `data-permission_request` SSE frame, then the `_stream_end` sentinel
   causes the async generator to save state and return — the HTTP response ends.
2. Frontend receives the `permission_request` event and renders it as an interactive
   `ask_user` tool-call UI. Message stays in `status: running`.
3. User clicks approve/deny. `onAddToolResult` fires in `VisualizerChatProvider`.
4. Frontend POSTs to `/permission/{session_id}` with `{request_id, action, feedback}`.
5. Backend resolves the `permission_bridge` future; the SDK continues execution.
6. Frontend POSTs to `/resume/{session_id}`, opening a **new** SSE connection.
   `_resume_model_stream()` restores the suspended generator state and continues
   draining the same `asyncio.Queue`.
7. On `done`, if no pending `ask_user` tool-calls remain, message transitions to
   `status: complete`.

### Auto-approved tools

Tools from the `questa-visualizer-service` MCP server are **exempt** from the
permission prompt. They are auto-approved in `_make_permission_handler()` and never
trigger stream suspension.

---

## HTTP Endpoints

| Method | Path                       | Purpose                                    |
| ------ | -------------------------- | ------------------------------------------ |
| POST   | `/api/chat`                | Start a new chat turn; returns SSE stream  |
| POST   | `/chat/{session_id}`       | Continue existing session                  |
| POST   | `/interrupt/{session_id}`  | Cancel in-flight generation                |
| POST   | `/permission/{session_id}` | Submit user's permission decision          |
| POST   | `/resume/{session_id}`     | Resume SSE stream after permission         |
| GET    | `/health`                  | Health check                               |

---

## Example: Full Lifecycle of a Tool-Using Response

```
Backend sends:
  data: {"type":"start","messageId":"msg_a1b2c3d4e5f6"}

  data: {"type":"reasoning-start","id":"rp_001"}
  data: {"type":"reasoning-delta","id":"rp_001","delta":"Let me check the waveform..."}
  data: {"type":"reasoning-end","id":"rp_001"}

  data: {"type":"text-start","id":"tp_001"}
  data: {"type":"text-delta","id":"tp_001","delta":"I'll look at the signals."}
  data: {"type":"text-end","id":"tp_001"}

  data: {"type":"tool-input-available","toolCallId":"tc_001","toolName":"get_wave_signals","title":"Fetching signals","input":{"pattern":"*clk*"},"status":"running"}
  data: {"type":"data-tool_progress","data":{"toolCallId":"tc_001","content":"Querying 42 signals..."},"transient":true}
  data: {"type":"tool-output-available","toolCallId":"tc_001","output":{"signals":["clk","clk_div2"]},"status":"success"}

  data: {"type":"text-start","id":"tp_002"}
  data: {"type":"text-delta","id":"tp_002","delta":"Found 2 clock signals."}
  data: {"type":"text-end","id":"tp_002"}

  data: {"type":"finish"}
  data: [DONE]
```

Frontend reduces this sequence into a single assistant message with content parts:
`[reasoning, text, tool-call (completed), text]`.
