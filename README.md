# Visualizer Chatbot

A chatbot integration for the Visualizer (QSIM) debug environment, combining a
Vite/React frontend, a Python chat daemon, and MCP-based skills for driving
the visualizer through natural language.

## Project Structure

| Directory           | Description                                            |
|----------------------|--------------------------------------------------------|
| `vite-app/`          | React + Vite frontend chat UI                          |
| `python-chat-demon/` | Python chat daemon (SSE server) that talks to the LLM   |
| `agentic_scripts/`   | Helper scripts for launching/killing the dev environment|
| `skills/`            | Tcl-command skill definitions for Visualizer windows    |
| `skills_server/`     | MCP execution/reporting skill docs                      |

## Prerequisites

- Set `MTI_HOME` in your environment — it is required by the Visualizer/QSIM tooling.
- `npm` (for the Vite app) and `uv` (for the Python chat daemon).

## Setup

Run the setup script to symlink your `.env` file and install dependencies:

```bash
./setup.sh
```

This will:
1. Symlink `~/.env` into the repo root as `.env`.
2. Run `npm install` inside `vite-app/`.
3. Run `uv sync` inside `python-chat-demon/`.

## Running

Before running, edit the path variables (`VISUALIZER_PATH`, etc.) at the top of
`agentic_scripts/open_terminals.sh` to match your environment. Then start all
services (Visualizer/QSIM, MCP server, chat daemon, Vite app) in separate
terminal tabs:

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
