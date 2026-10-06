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

## Using the `.whl`

Once built (see above), `dist/chat_package-0.1.0-py3-none-any.whl` is a
self-contained package — the frontends and skills are already baked in, so
no `npm`/monorepo checkout is needed to run it elsewhere.

1. Install it (ideally in a fresh virtualenv):
   ```bash
   pip install dist/chat_package-0.1.0-py3-none-any.whl
   ```

2. This registers three CLI entry points:

   - **`start-sse`** — backend API only, on `http://0.0.0.0:8765`:
     ```bash
     start-sse
     ```

   - **`start-bundle`** — backend + both bundled frontends in one process:
     ```bash
     start-bundle --sessions_work_dir /path/to/workdir [--port 8765] [--log-level warning] [--merge-workspace-resources]
     ```
     - `--sessions_work_dir` (required) — existing directory used as the agent's workspace cwd.
     - `--port` — defaults to `8765`.
     - `--merge-workspace-resources` — merge the workspace's MCP servers/skills with the bundled ones instead of using the bundled ones exclusively.

     Then open `http://localhost:8765/` (default UI) or `http://localhost:8765/v2` (assistant-ui UI).

   - **`start`** — legacy websocket-only demo entry point (`chat_package.main:run`).

3. To use it as a library instead of via the CLI, import from the installed package, e.g.:
   ```python
   from chat_package.bundle import main as start_bundle_app
   ```

## Tests

See [TESTING.md](TESTING.md) for how to run pytest smoke tests in the `smoke_tests/` directory, including the hang-fix tests for large MCP / ACP JSON lines.
