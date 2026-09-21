## Installation

```bash
uv sync
```

## Running

### API Server Only
```bash
uv run start-sse
```

### Bundled Frontend + Backend (Single Process)

Pick which SPA to serve with `CHAT_FRONTEND` (`vite-app` by default, or `assistant-ui-app`).

**Existing UI (default):**
```bash
cd ../vite-app
npm run build
cd ../python-chat-demon
uv run start-bundle
# same as: CHAT_FRONTEND=vite-app uv run start-bundle
```

**assistant-ui UI:**
```bash
cd ../assistant-ui-app
npm run build
cd ../python-chat-demon
CHAT_FRONTEND=assistant-ui-app uv run start-bundle
```

The application will be available at `http://localhost:8765` with both frontend and backend running in a single process.

## Tests

See [TESTING.md](TESTING.md) for how to run pytest smoke tests in the `smoke_tests/` directory, including the hang-fix tests for large MCP / ACP JSON lines.