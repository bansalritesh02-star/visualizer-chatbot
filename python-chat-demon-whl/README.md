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

Both bundled SPAs are built and served at the same time, at different paths:

```bash
cd ../vite-app && npm run build
cd ../assistant-ui-app && npm run build
cd ../python-chat-demon
uv run start-bundle
```

- `http://localhost:8765/` — default UI (`vite-app`)
- `http://localhost:8765/v2` — assistant-ui UI (`assistant-ui-app`)

Both frontend and backend run in a single process.

## Building the Wheel

Steps to produce the `chat_package` wheel (and sdist) in `dist/`.

**Prerequisites:** `uv` and `npm` installed.

1. Install Python dependencies:
   ```bash
   uv sync
   ```

2. Run the build script from this directory (`python-chat-demon-whl/`):
   ```bash
   python build.py
   ```

   This runs, in order:
   - `build_frontend.py` — builds `vite-app` and `assistant-ui-app`, copies their `dist/` output into `src/chat_package/static/`
   - `build_skills.py` — copies the shared `skills/` tree into `src/chat_package/skills/`
   - `uv build` — produces the wheel/sdist in `dist/`

3. Find the built artifacts in `dist/`:
   ```bash
   ls dist/
   ```

**Running steps individually:**
```bash
python build_frontend.py   # build + bundle frontends only
python build_skills.py     # copy skills only
uv build                   # build wheel/sdist only
```

## Tests

See [TESTING.md](TESTING.md) for how to run pytest smoke tests in the `smoke_tests/` directory, including the hang-fix tests for large MCP / ACP JSON lines.
