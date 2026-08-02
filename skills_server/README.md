# Visualizer ChatBot

## Getting started

# Visualizer ChatBot

Visualizer ChatBot consists of a React and TypeScript frontend powered by Vite and a Python FastAPI chat service. The frontend connects to the backend on port `8765`.

## Prerequisites

- Node.js 20 or later
- npm
- Python 3.11 or later
- `uv`

## Run the application

From the repository root, start the backend in one terminal:

```bash
cd python-chat-demon
uv sync
uv run start-sse
```

The backend listens on `http://localhost:8765`.

In a second terminal, start the frontend:

```bash
cd vite-app
npm install
npm run dev
```

Open `http://localhost:5173` in a browser.

## Backend connection

- Streaming requests are sent directly to `http://localhost:8765/chat/{session_id}`.
- WebSocket chat requests use `/chat/{session_id}` at the Vite origin and are proxied to `ws://127.0.0.1:8765`.
- The Vite development server is configured to run on port `5173`; it fails instead of selecting another port when that port is unavailable.

## Frontend commands

Run these commands from the `vite-app` directory:

```bash
npm run dev      # Start the Vite development server
npm run build    # Type-check and create a production build in dist/
npm run lint     # Run ESLint
npm run preview  # Serve the production build locally
```

`node_modules/`, `.vite/`, and `dist/` are generated files and are excluded by the repository's `.gitignore`.
