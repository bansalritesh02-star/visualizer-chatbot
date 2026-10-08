# Agentic Scripts

Two-step workflow for setting up and launching a Visualizer chatbot session:

1. [`chatbot_setup.py`](chatbot_setup.py) — one-time (per design) installation of the chatbot package into a `uv` venv.
2. [`vis_launch.py`](vis_launch.py) — launches (or kills) the Visualizer chatbot session using the venv set up in step 1.

Run both scripts from the design testcase directory (the directory containing your design binary / wave database), using Python 3.11.

---

## Step 1: `chatbot_setup.py`

Initializes (or tears down) the `chat_package` installation used by the chatbot backend. State is persisted to `.chatbot/config.json` in the current working directory.

### Usage

```bash
./chatbot_setup.py <command> [options]
```

### Commands

#### `init [design_path] [visualizer_chat_app_path]`

Installs the `chat_package` wheel into a `uv`-managed virtual environment for a design.

- `design_path` (optional, positional): Path to the design testcase directory. Defaults to the current directory (prompted if omitted).
- `visualizer_chat_app_path` (optional, positional): currently unused/commented out in the script; reserved for future use.

What it does:
1. Resolves `design_path` to an absolute path (prompts if not given, default = `pwd`).
2. Prompts for the folder containing the `chat_package` wheel, defaulting to the previously saved value in `.chatbot/config.json`, or `/home/rbansal/visualizer-chatbot-dist` if none saved yet. The `.whl` file is auto-detected inside that folder (prompts you to pick one if the folder has more than one `.whl`).
3. Checks whether `chat_package` is already installed in `design_path/.venv` via `uv pip show`; if so, skips setup.
4. Otherwise:
   - Runs `uv init` in `design_path` if no `pyproject.toml` exists there yet.
   - Runs `uv venv --clear` in `design_path` to (re)create `.venv` (overwrites any existing venv).
   - Runs `uv pip install <wheel_path>` into that venv.
5. Saves `wheel_path`, `package_name`, `venv_path` (`design_path/.venv`), and `design_path` to `.chatbot/config.json` in the current directory.

#### `clean [design_path]`

Removes the installed chatbot package and its config.

- `design_path` (optional, positional): Path to the design testcase directory. Defaults to `pwd` if omitted (prompted otherwise).

What it does:
1. Resolves `design_path` to an absolute path.
2. Deletes `design_path/.venv` (the `uv` venv created by `init`).
3. Deletes the `.chatbot/` config directory in the current working directory.

#### `verify [design_path]`

Checks whether `chat_package` is installed.

- `design_path` (optional, positional): Path to the design testcase directory. Defaults to `pwd` if omitted (prompted otherwise).

What it does:
1. Resolves `design_path` to an absolute path.
2. Runs `uv pip show --python <design_path>/.venv/bin/python chat_package`.
3. Prints install info and returns `0` if installed; prints a not-installed message and returns `1` otherwise.

#### `help`

Prints the top-level help message and exits. Also shown when no command is given.

---

## Step 2: `vis_launch.py`

Launches `qsim`/`vsim` with the Visualizer chatbot plugin attached, or kills any running chatbot-related processes. Reads the venv location from the `.chatbot/config.json` produced by `chatbot_setup.py init`, so it must be run from the same directory (or a design directory that has already been set up).

### Usage

```bash
./vis_launch.py <command> [options]
```

### Commands

#### `start [-fresh]`

Launches the simulator with the Visualizer chatbot plugin.

- `-fresh` (optional flag): Ignore cached design binary / wave database / simulator / frontend choices stored in `.chatbot/config.json` and prompt for all of them again.

What it does:
1. Loads `agent_python` and `chatbot_backend` (the `start-bundle` executable) from the venv path recorded by `chatbot_setup.py` in `.chatbot/config.json`. Fails if the config, venv, or executables are missing (run `chatbot_setup.py init` first).
2. Requires `MTI_HOME` to be set in the environment; derives `VISUALIZER_PATH` as its parent directory. Fails if `MTI_HOME` is unset.
3. Detects "q1atk mode" by checking for a `.q1atk` directory in the current working directory (created by `q1atk init`).
4. Resolves launch parameters, either from the saved config or by prompting (always prompts if `-fresh` is passed, or if a given value isn't cached):
   - **Design binary**: globs `*.bin` in the current directory and lets you pick by number or type a custom path (default `design.bin`).
   - **Wave database**: globs `**/*qwave.db` recursively and lets you pick by number or type a custom path (default `qwave.db`).
   - **Simulator**: `qsim` or `vsim` (default `qsim`).
   - **Frontend**: `vite-app` or `assistant-ui-app` (default `vite-app`).
5. Saves the resolved `design_bin`, `qwave_db`, `simulator`, and `frontend` back to `.chatbot/config.json` for next time.
6. Builds the child process environment:
   - Prepends `$VISUALIZER_PATH/modeltech/linux_x86_64` to `PATH` so the simulator binary resolves.
   - `VIS_GRPC_PORT=50051`
   - `VISUALIZER_CHATBOT_BACKEND=<chatbot_backend>`
   - `VIS_START_MCP_SERVER=1`
   - `VIS_SKIP_SERVER_MCP_TOOLS=1` if q1atk mode else `0`
   - `CHAT_FRONTEND=<frontend>`
   - `VIS_AGENT_PYTHON=<agent_python>`
   - `AGENT_MERGE_WORKSPACE_RESOURCES=1` if q1atk mode else `0`
7. Launches:
   ```
   <simulator> <design_bin> <qwave_db> +external_client+$VISUALIZER_PATH/devapps/visualizer/linux_x86_64/vxcWebEngineChatBot.so -do "view visualizer_chat_window"
   ```
   from the current directory, and returns its exit code.

#### `kill`

Stops any running chatbot session processes and frees associated ports.

What it does:
1. Sends `SIGTERM` to `hdlclient` and `hdlserver` processes owned by the current user.
2. Kills processes matching `uv run start-sse`, `npm run dev`, and `uv run python mcp_server.py`.
3. Frees ports `8765`, `8080`, and `5173` by finding and killing any process listening on them (`ss` + `kill -9`).
