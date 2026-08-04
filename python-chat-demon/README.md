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

First, build the Vite frontend:
```bash
cd ../vite-app
npm run build
```

Then start the bundled server:
```bash
cd ../python-chat-demon
uv run start-sse-bundle
```

The application will be available at `http://localhost:8765` with both frontend and backend running in a single process.