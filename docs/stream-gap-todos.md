# Stream Protocol Gap — TODOs

Tracks implementation work derived from [stream-protocol-gap-analysis.md](stream-protocol-gap-analysis.md).

---

## P1 — High priority

- [ ] **Step management (`start-step` / `finish-step` / `reset-step`)**
  - [ ] Backend: emit `start-step` at the beginning of each agentic loop iteration
  - [ ] Backend: emit `finish-step` with token usage and finish reason at the end of each step
  - [ ] Backend: support `reset-step` for partial step rollback on retry
  - [ ] Frontend: parse `start-step`, `finish-step`, `reset-step` in `parseSsePayload`
  - [ ] Frontend: render step boundaries in the message UI (step separators, token counts)

- [ ] **Source / citation references (`source-url` / `source-document`)**
  - [ ] Backend: extract source references from SDK events and emit `source-url` / `source-document`
  - [ ] Frontend: parse source types in `parseSsePayload`
  - [ ] Frontend: render inline citations and a sources list in the message UI

---

## P2 — Medium priority

- [ ] **Native tool approval flow (`tool-approval-request` / `tool-approval-response` / `tool-output-denied`)**
  - [ ] Backend: replace `data-permission_request` with `tool-approval-request`
  - [ ] Backend: emit `tool-approval-response` after user decision
  - [ ] Backend: emit `tool-output-denied` when a tool is denied
  - [ ] Frontend: remove custom permission_request handling from `parseSsePayload`
  - [ ] Frontend: migrate ask_user UI to use assistant-ui's built-in approval components
  - [ ] Frontend: remove stream-suspend/resume logic if no longer needed

- [ ] **File content (`file`)**
  - [ ] Backend: detect file/image output from tool results and emit `file` with media type
  - [ ] Frontend: parse `file` type in `parseSsePayload`
  - [ ] Frontend: render inline images / file download links in the message UI

- [ ] **Tool input streaming (`tool-input-start` / `tool-input-delta`)**
  - [ ] Backend: emit `tool-input-start` when tool argument generation begins
  - [ ] Backend: stream argument chunks as `tool-input-delta`
  - [ ] Backend: keep `tool-input-available` as the final complete-arguments event
  - [ ] Frontend: parse `tool-input-start` and `tool-input-delta` in `parseSsePayload`
  - [ ] Frontend: progressively render tool arguments in the tool-call UI

---

## P3 — Low priority

- [ ] **Replace `data-interrupted` with standard `abort`**
  - [ ] Backend: emit `abort` instead of `data-interrupted`
  - [ ] Frontend: handle `abort` in `parseSsePayload`; remove `data-interrupted` handling
  - [ ] Coordinate: ensure both are supported during migration

- [ ] **Reasoning file references (`reasoning-file`)**
  - [ ] Backend: emit `reasoning-file` when reasoning produces file artifacts
  - [ ] Frontend: parse and render reasoning file references

- [ ] **Custom provider content (`custom`)**
  - [ ] Define a provider namespace (e.g. `copilot.{type}`)
  - [ ] Backend: emit `custom` for provider-specific UI metadata
  - [ ] Frontend: parse and render custom content parts
