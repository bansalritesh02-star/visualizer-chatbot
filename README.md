# Visualizer Chatbot

A chatbot integration for the Visualizer (QSIM) debug environment, combining a
Vite/React frontend, a Python chat daemon, and MCP-based skills for driving
the visualizer through natural language.

## Project Structure

| Directory            | Description                                              |
| -------------------- | -------------------------------------------------------- |
| `vite-app/`          | React + Vite frontend chat UI (default)                  |
| `assistant-ui-app/`  | Parallel assistant-ui frontend (dev on `:5174`)          |
| `python-chat-demon/` | Python chat daemon (SSE server) that talks to the LLM    |
| `agentic_scripts/`   | Helper scripts for launching/killing the dev environment |
| `skills/`            | Tcl-command skill definitions for Visualizer windows     |
| `skills_server/`     | MCP execution/reporting skill docs                       |

## Wheel package CI publishing

The GitLab pipeline builds and publishes the wheel and source distribution from
`python-chat-demon-whl/` to the GitLab PyPI Package Registry when the version
in `python-chat-demon-whl/pyproject.toml` changes on a push to the default
branch. A change to the manifest without a version change skips publishing.
The job uses GitLab's predefined `CI_JOB_TOKEN`; no personal access token
needs to be configured.

For a manual release, create a pipeline for the default branch using GitLab's
**Run pipeline** action. The existing `build_wheel` job builds the package;
then play `manual_publish_python_package` to upload its artifacts without
checking whether the version changed. The registry may reject the upload if
that version is already published.

## Prerequisites

- Set `MTI_HOME` in your environment — it is required by the Visualizer/QSIM tooling.
- `npm` (for the Vite app) and `uv` (for the Python chat daemon).

## Setup

Run the setup script to symlink your `.env` file and install dependencies:

```bash
./setup.sh
```

This will:
1. Symlink `~/.env` into the repo root/python-chat-demon  as `.env`.
2. Symlink `~/.fuse_pat.json`into the repo root/python-chat-demon as `.fuse_pat.json`
3. Run `npm install` inside `vite-app/`.

# This will not be needed on regular basis, only when we need to update python builds due to dependencies changes
        4. Run `uv sync` inside `python-chat-demon/`.

## Running Automated Script. Launches Visualizer + MCP server also.

Before running, make sure `MTI_HOME` is set in your environment to match your
setup. Then start all services (Visualizer/QSIM, MCP server, chat daemon,
Vite app) in separate terminal tabs:

```bash
./agentic_scripts/open_terminals.sh
```

## Stopping

Kill all running processes and free the used ports (`8765`, `8080`, `5173`):

```bash
./agentic_scripts/open_terminals.sh -k
```

## Other Options

```bash
./agentic_scripts/open_terminals.sh --help
```


### Bundled Run.

For manual control or production deployment, you can run the backend and frontend as a single process.

**Existing UI (`vite-app`, default):**
```bash
cd vite-app && npm run build
cd ../python-chat-demon && uv run start-bundle
```

**assistant-ui UI:**
```bash
cd assistant-ui-app && npm run build
cd ../python-chat-demon && CHAT_FRONTEND=assistant-ui-app uv run start-bundle
```

The application will be available at `http://localhost:8765` with both frontend and backend running in a single process.

For more details, see the [bundled setup instructions](python-chat-demon/README.md#bundled-frontend--backend-single-process).

## Parallel assistant-ui frontend

An alternate UI lives in `assistant-ui-app/` (assistant-ui Thread primitives). It shares the same
`python-chat-demon` backend and can run beside `vite-app`:

```bash
# Terminal A
cd python-chat-demon && uv run start-sse

# Terminal B — existing UI
cd vite-app && npm run dev          # http://localhost:5173

# Terminal C — assistant-ui UI
cd assistant-ui-app && npm run dev  # http://localhost:5174
```

See [assistant-ui-app/README.md](assistant-ui-app/README.md) for feature notes.
