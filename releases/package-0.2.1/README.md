# Visualizer Chatbot — Package 0.2.1

Self-contained release package for installing and running the Visualizer Chatbot agent alongside Questa/QuestaSim.

## Prerequisites

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) package manager
- `MTI_HOME` environment variable pointing to your Questa installation
- A design directory containing a `.bin` design binary and a `qwave.db` wave database

## Contents

| File | Purpose |
|---|---|
| `install.py` | Installs the `chat_package` wheel into a uv-managed virtual environment |
| `chatbot_init.py` | Interactive setup wizard — writes session config to `.chatbot/config.json` |
| `invoke_vis.py` | Launches the Visualizer with the chatbot agent attached |
| `patch_mcp.py` | Merges MCP server entries into IDE config files (VS Code, Cursor, Codex) |
| `patch_skills_agents.py` | Copies skills and agent definitions into coding-agent folders |
| `mcp.json` | MCP server template for the `questa_visualizer_service` |
| `chat_package-0.2.1-py3-none-any.whl` | Python wheel with the chatbot backend |

## Quick Start

### 1. Install

Run the installer from the directory where you want the virtual environment created:

```bash
cd /path/to/your/install/dir
python3.11 /path/to/package-0.2.1/install.py
```

This creates a `.venv/` and `bin/` directory in your current working directory.

### 2. Set environment variables

Add these to your shell profile:

```csh
setenv VISAGENT_HOME /path/to/your/install/dir
set path = ($VISAGENT_HOME/bin $path)
```

### 3. Initialize a session

Navigate to your design directory and run the init wizard:

```bash
cd /path/to/design
chatbot_init.py
```

You will be prompted to select:
- Design binary (`.bin` file)
- Wave database (`qwave.db`)
- Simulator (`qsim` or `vsim`)
- Frontend (`vite-app` or `assistant-ui-app`)

Configuration is saved to `.chatbot/config.json` in the design directory. Re-run with `--config` to change settings.

### 4. Patch MCP configs (optional)

To register the Visualizer MCP server with your IDE:

```bash
patch_mcp.py /path/to/design
```

This merges the `questa_visualizer_service` entry into existing `.mcp.json`, `.vscode/mcp.json`, and `.cursor/mcp.json` files. If none exist, it creates defaults.

### 5. Patch skills and agents (optional)

After patching MCP configs, copy the bundled skills and agent definitions into your coding-agent folders:

```bash
cd /path/to/design
patch_skills_agents.py
```

This copies skills from `$VISAGENT_HOME/metadata/skills/` into existing `.github/skills/`, `.claude/skills/`, `.cursor/skills/`, etc. directories, and updates any agent files matching `q1-debug-agent` with the latest agent definition from `$VISAGENT_HOME/metadata/agents/`.

### 6. Launch

```bash
cd /path/to/design
invoke_vis.py
```

## Install Commands

```bash
# Install or update
python3.11 install.py

# Full reinstall (removes .venv and bin, then installs fresh)
python3.11 install.py -reinstall

# Clean (removes .venv and bin only)
python3.11 install.py -clean
```
