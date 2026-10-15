# Vercel AI SDK Data Stream Protocol v1 — Gap Analysis

This document compares the full set of message types defined by the
[Vercel AI SDK Data Stream Protocol v1](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol)
against the types currently emitted by the backend (`_data_stream_protocol` in
`python-chat-demon-whl/src/chat_package/backend.py`).

---

## Types the backend sends today

### Standard Vercel types

| Wire type              | Internal source       | Payload                                          |
| ---------------------- | --------------------- | ------------------------------------------------ |
| `start`                | *(stream open)*       | `messageId`                                      |
| `text-start`           | first `text` event    | `id`                                             |
| `text-delta`           | `text`                | `id`, `delta`                                    |
| `text-end`             | type switch / end     | `id`                                             |
| `reasoning-start`      | first `reasoning`     | `id`                                             |
| `reasoning-delta`      | `reasoning`           | `id`, `delta`                                    |
| `reasoning-end`        | type switch / end     | `id`                                             |
| `tool-input-available` | `tool_call`           | `toolCallId`, `toolName`, `title`, `input`, `status` |
| `tool-output-available`| `tool_result`         | `toolCallId`, `output`, `error`, `status`        |
| `error`                | `error`               | `errorText`                                      |
| `finish`               | *(stream close)*      | *(none)*                                         |

### Custom (non-standard) types

| Wire type                 | Internal source        | Payload                              | Notes           |
| ------------------------- | ---------------------- | ------------------------------------ | --------------- |
| `data-tool_progress`      | `tool_progress`        | `toolCallId`, `content`              | `transient: true` |
| `data-permission_request` | `permission_request`   | request payload                      | `transient: true` |
| `data-interrupted`        | `interrupted`          | `content`                            | `transient: true` |

---

## Types defined in the protocol but NOT sent by the backend

### 1. Tool input streaming

| Missing type           | Purpose                                              |
| ---------------------- | ---------------------------------------------------- |
| `tool-input-start`     | Begin streaming tool arguments incrementally         |
| `tool-input-delta`     | Send chunks of tool arguments as they are generated  |

**Current behavior:** The backend sends `tool-input-available` with the full
argument payload in one shot. Tool arguments cannot be displayed incrementally
as the model generates them.

**Impact:** For tools with large inputs (e.g. code generation), the UI shows
nothing until the full input is ready.

### 2. Native tool approval flow

| Missing type              | Purpose                                           |
| ------------------------- | ------------------------------------------------- |
| `tool-approval-request`   | Standard way to ask the user to approve a tool call |
| `tool-approval-response`  | Record the user's approval/denial decision in-stream |
| `tool-output-denied`      | Signal that a tool execution was denied            |

**Current behavior:** The backend uses a custom `data-permission_request` type
and an out-of-band POST `/permission/{session_id}` endpoint. The frontend has
custom logic to render this as a synthetic `ask_user` tool-call.

**Impact:** The frontend cannot use assistant-ui's built-in approval UI
components. The approval round-trip requires bespoke stream-suspend/resume
logic instead of the standard protocol flow.

### 3. Source / citation references

| Missing type       | Purpose                                             |
| ------------------ | --------------------------------------------------- |
| `source-url`       | Attach URL references (citations) to messages       |
| `source-document`  | Attach document references to messages               |

**Current behavior:** No source or citation data is emitted.

**Impact:** If the Copilot SDK provides source references in the future,
they will be silently dropped. The UI has no way to show where information
came from.

### 4. File content

| Missing type | Purpose                                                    |
| ------------ | ---------------------------------------------------------- |
| `file`       | Stream inline file content with a media type (images, etc.) |

**Current behavior:** No file streaming support.

**Impact:** Generated images, charts, or downloadable files cannot be sent
inline in the message stream. Any file-based output would need a separate
mechanism.

### 5. Reasoning file references

| Missing type      | Purpose                                             |
| ----------------- | --------------------------------------------------- |
| `reasoning-file`  | Reference files generated during reasoning          |

**Current behavior:** Only `reasoning-delta` text is streamed.

**Impact:** If the model generates artifacts during its reasoning phase
(e.g. scratch files, intermediate outputs), they cannot be surfaced.

### 6. Step management

| Missing type    | Purpose                                                  |
| --------------- | -------------------------------------------------------- |
| `start-step`    | Mark the beginning of an agentic loop iteration          |
| `finish-step`   | Mark step completion; carries token usage, finish reason |
| `reset-step`    | Remove content parts added since the last step start     |

**Current behavior:** The entire response is treated as a single flat stream.

**Impact:**
- The frontend cannot distinguish between iterations of the agent loop.
- Per-step token usage and finish reasons are unavailable.
- There is no way to roll back a partial step on retry.

### 7. Stream abort

| Missing type | Purpose                                  |
| ------------ | ---------------------------------------- |
| `abort`      | Standard signal that the stream was aborted |

**Current behavior:** The backend sends a custom `data-interrupted` type.

**Impact:** Minor — functionally equivalent, but the frontend must handle
a non-standard type instead of the protocol-native `abort`.

### 8. Custom provider content

| Missing type | Purpose                                                 |
| ------------ | ------------------------------------------------------- |
| `custom`     | Provider-specific content parts (`{provider}.{type}`)   |

**Current behavior:** Not used.

**Impact:** No way to send provider-specific structured content (e.g.
Copilot-specific UI hints or metadata) through the standard mechanism.

---

## Summary

```
Backend sends:       10 types  (7 standard + 3 custom)
Protocol defines:   ~25 types
Missing:            ~15 types
```

### Priority ranking

| Priority | Gap                          | Reason                                                  |
| -------- | ---------------------------- | ------------------------------------------------------- |
| P1       | Step management              | Needed for multi-step agentic loop visibility and token tracking |
| P1       | Source / citation references  | Required if the SDK provides references; enables trust UX |
| P2       | Native tool approval flow    | Eliminates custom permission logic; enables built-in UI  |
| P2       | File content                 | Needed for image/chart/file output in messages           |
| P2       | Tool input streaming         | Better UX for tools with large arguments                 |
| P3       | `abort` (replace `data-interrupted`) | Standard compliance; minor functional impact      |
| P3       | Reasoning file references    | Low urgency until reasoning produces file artifacts      |
| P3       | Custom provider content      | Low urgency until provider-specific UI is needed         |
