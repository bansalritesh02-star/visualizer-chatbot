# assistant-ui-app — High-Level Architecture

**Audience:** architects / tech leads reviewing the parallel Visualizer chat UI  
**Status:** evaluation path alongside production `vite-app`  
**Scope:** React SPA (`assistant-ui-app`) + shared `python-chat-demon` backend + Visualizer Qt WebEngine embed  

---

## 1. Purpose

`assistant-ui-app` is a **second chat frontend** for the Visualizer agentic chatbot. It reuses the existing Python chat daemon and MCP/agent stack, but replaces the bespoke Bootstrap UI (`vite-app`) with [**assistant-ui**](https://github.com/assistant-ui/assistant-ui) Thread/Composer primitives and an external-store runtime.

Goals:

- Evaluate modern chat UX patterns (message parts, tool UI slots, runtime model) without replacing production yet.
- Preserve **feature parity** with `vite-app` for streaming, tools, permissions, agent selection, and Visualizer embedding.
- Allow runtime selection of which SPA is served via `CHAT_FRONTEND`.

Non-goals (current phase):

- Replacing `vite-app` as the default production UI.
- Multi-thread persistence / Assistant Cloud.
- File attachments (neither frontend supports them today).

---

## 2. System context

```mermaid
flowchart TB
  subgraph embed [Visualizer process]
    QtWE[Qt WebEngine view]
    CppChat[WebEngineChatBot C++ client]
  end

  subgraph chatDaemon [python-chat-demon :8765]
    FE[frontend.py static SPA]
    API[backend.py FastAPI routes]
    Agents[ask_* agent providers]
  end

  subgraph mcp [Visualizer tools]
    MCP[MCP SSE :8080]
    Vis[Visualizer gRPC]
  end

  CppChat -->|"starts bundle.py + CHAT_FRONTEND"| chatDaemon
  QtWE -->|"http://127.0.0.1:8765/"| FE
  QtWE -->|"SSE /api/chat, /permission, /resume, /interrupt"| API
  API --> Agents
  Agents --> MCP --> Vis
```

| Layer | Role |
|---|---|
| **Visualizer C++** | Owns WebEngine window; launches `bundle.py`; forwards theme / inject messages; passes `CHAT_FRONTEND` into the Python process env |
| **python-chat-demon** | FastAPI: agent orchestration, SSE protocol, permissions, static `dist/` serving |
| **assistant-ui-app** | Browser SPA: chat UX, stream consumption, permission UI, Visualizer hooks |
| **Agents + MCP** | Unchanged from vite-app path (Claude / Copilot / Fuse / … → MCP → Visualizer) |

---

## 3. Deployment / selection model

Both SPAs share one daemon. Selection is **which `dist/` is mounted**, not which backend.

| Mode | How |
|---|---|
| **Default (production today)** | `CHAT_FRONTEND` unset or `vite-app` → serves `vite-app/dist` |
| **Evaluation** | `CHAT_FRONTEND=assistant-ui-app` → serves `assistant-ui-app/dist` |
| **Dev (parallel)** | Daemon `start-sse` + `vite-app` on `:5173` and/or `assistant-ui-app` on `:5174` |

```text
CHAT_FRONTEND=assistant-ui-app
        │
        ▼
frontend.py ──► ../assistant-ui-app/dist/{index.html,assets/*}
```

Visualizer sets `CHAT_FRONTEND` on the chatbot child process (`vxcWebEngineChatbot.cxx`). Bundled serve path is `frontend.py`.

---

## 4. Frontend architecture

### 4.1 Layering

```mermaid
flowchart TB
  subgraph ui [UI layer]
    Header[ChatHeader / AgentSelection / Health]
    Thread[assistant-ui Thread + Composer]
    Tools[ToolFallback / Markdown / Reasoning]
    Perm[PermissionPrompt]
    Activity[WorkingStatus indicator]
  end

  subgraph runtime [Runtime layer]
    Provider[VisualizerChatProvider]
    ExtStore[useExternalStoreRuntime]
    Msgs[ThreadMessageLike store]
  end

  subgraph transport [Transport layer]
    SSE[sseProtocol.ts]
    APICalls["/api/chat · /resume · /permission · /interrupt · /health"]
  end

  subgraph host [Host integration]
    Theme[Visualizer theme CSS vars]
    Events["Write_Query / visualizer-send-message"]
    Poly[chrome87 polyfills + Qt CSS guards]
  end

  Header --> Provider
  Thread --> ExtStore
  Tools --> ExtStore
  Perm --> Provider
  Activity --> Provider
  Provider --> ExtStore
  ExtStore --> Msgs
  Provider --> SSE
  SSE --> APICalls
  Theme --> Header
  Events --> Provider
  Poly --> Thread
```

### 4.2 Why External Store (not bare DataStream)

The daemon’s permission flow **ends the first SSE** and continues on a second connection:

1. `POST /api/chat` → stream until `data-permission_request` / `_stream_end`
2. UI `POST /permission/{session}`
3. UI `POST /resume/{session}` → continue same assistant turn

`useDataStreamRuntime` assumes one HTTP stream per turn. **`useExternalStoreRuntime`** lets us own message state and merge both streams into one assistant message — matching `vite-app` behavior.

### 4.3 Key modules

| Module | Responsibility |
|---|---|
| `VisualizerChatProvider` | Session id, agent (`lm_type`), `isRunning`, permission queue, send / resume / cancel; wraps `AssistantRuntimeProvider` |
| `sseProtocol.ts` | Parse UI-message-stream SSE frames into app `StreamEvent`s |
| `messageHelpers.ts` | Map events → assistant-ui `ThreadMessageLike` parts (text, reasoning, tool-call) |
| `thread.tsx` | Thread / Composer / activity strip using assistant-ui primitives |
| `tool-fallback.tsx` | Collapsible tool cards + progress |
| `PermissionPrompt.tsx` | Approve once / allow all / deny |
| `App.tsx` | Theme, Qt copy fix, Visualizer CustomEvents |
| `polyfills/chrome87.ts` | `Object.hasOwn`, `.at`, etc. for Qt WebEngine Chromium ~87 |
| `chat-layout.css` | **Plain CSS** layout (not Tailwind `@layer`) so Chrome 87 does not drop flex/gap rules |

### 4.4 Message model

Wire protocol (daemon → UI) is Vercel AI SDK **UI message stream** (`x-vercel-ai-ui-message-stream: v1`), including custom data parts:

| Wire type | UI effect |
|---|---|
| `text-delta` / `reasoning-delta` | Append text / reasoning parts |
| `tool-input-available` / `tool-output-available` | Tool-call parts |
| `data-tool_progress` | Progress on tool artifact |
| `data-permission_request` | Permission queue (out-of-band UI) |
| `data-interrupted` / `error` / `finish` | Stop / error / complete |

---

## 5. Backend contracts (shared with vite-app)

```text
POST /api/chat              body: { messages, threadId|session_id, lm_type }
POST /permission/{session}  body: { request_id, action, feedback? }
POST /resume/{session}      body: { lm_type }     → continuation SSE
POST /interrupt/{session}   body: { lm_type }
GET  /health
```

- `/api/chat` extracts the latest user text and reuses the same agent cache / `_data_stream_protocol` as `/chat/{session_id}`.
- Agents (`ask_claude_sdk_agent`, Copilot SDK/CLI, …) and MCP tooling are **unchanged**.

---

## 6. Visualizer / Qt WebEngine integration

```mermaid
sequenceDiagram
  participant Vis as Visualizer C++
  participant WE as QWebEngineView
  participant FE as assistant-ui-app
  participant API as python-chat-demon

  Vis->>API: start bundle.py (CHAT_FRONTEND=…)
  Vis->>WE: load http://127.0.0.1:8765/?visualizerTheme=…
  WE->>FE: load SPA from dist/
  Vis-->>FE: visualizer-theme-change / Write_Query / visualizer-send-message
  FE->>API: POST /api/chat (SSE)
  API-->>FE: text / tools / permission_request
  FE->>API: POST /permission + POST /resume
```

Host concerns handled in the SPA:

- Theme palette → CSS variables  
- Prompt injection via CustomEvents  
- Qt clipboard (`execCommand('copy')`)  
- Chrome 87 polyfills + reduced motion/animation under Qt (avoids layout re-entrancy pressure)  

Host concerns handled in C++ (debug WebEngine):

- Defer `setUrl` / `runJavaScript` off `loadFinished` via `QTimer::singleShot(0)` to avoid Chromium debug FATAL on lifecycle re-entrancy  

---

## 7. Comparison to vite-app (architect view)

| Dimension | vite-app | assistant-ui-app |
|---|---|---|
| UI model | Custom React components | assistant-ui Thread + External Store |
| Bundle | Smaller, fewer deps | Heavier (~assistant-ui + markdown) |
| Qt maturity | Production soak | Evaluation; extra polyfills/CSS |
| Extensibility | Manual for each UX feature | Stronger framework leverage |
| Backend | Same daemon | Same daemon |
| Selection | Default | `CHAT_FRONTEND=assistant-ui-app` |

**Recommendation framing:** keep `vite-app` as the production default; use `assistant-ui-app` to validate whether the runtime/UI model justifies the Qt embed cost before any cutover.

---

## 8. Runtime quality attributes

| Attribute | Approach |
|---|---|
| **Parity** | Same agents, permissions, interrupt, Visualizer hooks |
| **Isolation** | Parallel SPA; no change to agent/MCP core |
| **Switchability** | Env var only; rebuild SPA + restart daemon |
| **Embed safety** | Chrome 87 target, polyfills, plain CSS, deferred WebEngine JS |
| **Observability** | `/health` indicator; chatbot log `/tmp/visualizer_chatbot.log` |

---

## 9. Risks and open decisions

1. **Qt WebEngine compatibility** — older Chromium; ongoing risk of missing APIs / CSS / debug asserts.  
2. **Bundle size** — larger JS payload than vite-app for the embedded view.  
3. **Framework coupling** — assistant-ui version upgrades may require adapter adjustments (especially tool/status parts).  
4. **Cutover criteria** — define acceptance (Qt soak, parity checklist, perf) before making assistant-ui the default `CHAT_FRONTEND`.

---

## 10. How to run (for demos)

```bash
# Build evaluation UI
cd assistant-ui-app && npm run build

# Bundled (Visualizer or CLI)
cd python-chat-demon
CHAT_FRONTEND=assistant-ui-app uv run start-bundle
# → http://127.0.0.1:8765
```

Or set `CHAT_FRONTEND=assistant-ui-app` in the environment before launching Visualizer (with `VIS_START_MCP_SERVER` / `VISUALIZER_CHATBOT_BACKEND` as today).

---

## 11. One-slide summary

> **assistant-ui-app** is an opt-in React SPA that speaks the same SSE/permission protocol as **vite-app**, but uses assistant-ui’s external-store runtime for a more standard chat message model. The Python agent/MCP plane is shared. Selection is `CHAT_FRONTEND`. It is an evaluation frontend optimized for modern chat UX, with extra hardening for Qt WebEngine; **vite-app remains the production default**.
