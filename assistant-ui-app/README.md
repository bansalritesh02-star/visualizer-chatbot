# assistant-ui-app

Parallel Visualizer chat frontend built with [assistant-ui](https://github.com/assistant-ui/assistant-ui).
It talks to the same `python-chat-demon` SSE backend as `vite-app`, and is meant to be tried side-by-side.

## Features (parity with vite-app)

- SSE streaming via `POST /api/chat` (UI message stream protocol)
- Markdown, reasoning blocks, tool cards + progress
- Permission prompts (`approve_once` / `approve_all` / `deny`) with `/permission` + `/resume`
- Stop / interrupt, agent picker, health indicator, clear chat
- Voice input (Web Speech API)
- Visualizer embedding: theme sync, `Write_Query`, `visualizer-send-message`, Qt copy workaround

## Dev

Requires the chat daemon on `:8765`.

```bash
# Terminal A — backend
cd python-chat-demon && uv run start-sse

# Terminal B — existing UI (optional)
cd vite-app && npm run dev          # :5173

# Terminal C — this UI
cd assistant-ui-app && npm install && npm run dev   # :5174
```

Open http://localhost:5174

## Build / bundled

```bash
cd assistant-ui-app
npm run build
cd ../python-chat-demon
CHAT_FRONTEND=assistant-ui-app uv run start-bundle
```

Then open http://localhost:8765 — the daemon serves `assistant-ui-app/dist`.

To switch back to the original UI:

```bash
cd vite-app && npm run build
cd ../python-chat-demon
# default, or explicitly:
CHAT_FRONTEND=vite-app uv run start-bundle
```
