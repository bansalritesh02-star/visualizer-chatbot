# Visualizer Chatbot

A chatbot integration for the Visualizer (QSIM) debug environment, combining a
Vite/React frontend, a Python chat daemon, and MCP-based skills for driving
the visualizer through natural language.

## Project Structure

| Directory            | Description                                              |
| -------------------- | -------------------------------------------------------- |
| `vite-app/`          | React + Vite frontend chat UI                            |
| `python-chat-demon/` | Python chat daemon (SSE server) that talks to the LLM    |
| `agentic_scripts/`   | Helper scripts for launching/killing the dev environment |
| `skills/`            | Tcl-command skill definitions for Visualizer windows     |
| `skills_server/`     | MCP execution/reporting skill docs                       |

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

For manual control or production deployment, you can run the backend and frontend as a single process:

1. Build the Vite frontend:
   ```bash
   cd vite-app
   npm run build
   ```

2. Start the bundled server:
   ```bash
   cd ../python-chat-demon
   uv run start-sse-bundle
   ```

The application will be available at `http://localhost:8765` with both frontend and backend running in a single process.

For more details, see the [bundled setup instructions](python-chat-demon/README.md#bundled-frontend--backend-single-process).
