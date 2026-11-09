#!/usr/bin/env python3.11
"""Script to run Visualizer chatbot session."""
import argparse
import glob
import json
import os
import readline  # noqa: F401  # enables backspace/arrow-key line editing for input()
import subprocess
import sys

HDL_PROCESSES = ("hdlclient", "hdlserver")
CHAT_PROCESS_PATTERNS = ("uv run start-sse", "npm run dev", "uv run python mcp_server.py")
CHAT_PORTS = (8765, 8080, 5173)

CONFIG_PATH = os.path.join(os.getcwd(), ".chatbot", "config.json")

# ANSI color codes for interactive prompts
CYAN = "\033[96m"
YELLOW = "\033[93m"
RESET = "\033[0m"

# readline needs \001/\002 (RL_PROMPT_START/END_IGNORE) around non-printing escape codes
# in input() prompts, otherwise it miscounts the visible prompt width and corrupts
# cursor-position tracking, which breaks backspace/arrow-key editing.
_RL_IGNORE_START = "\001"
_RL_IGNORE_END = "\002"


def _rl_safe(code):
    """Wrap an ANSI escape code so readline ignores it when sizing the input() prompt."""
    return f"{_RL_IGNORE_START}{code}{_RL_IGNORE_END}"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Launch or kill the Visualizer chatbot session.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    start_parser = subparsers.add_parser("start", help="Launch qsim with the Visualizer chatbot plugin.")
    start_parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore cached design binary/wave database/simulator choices and prompt again.",
    )
    subparsers.add_parser("kill", help="Kill running hdlclient/hdlserver/chat processes and close ports.")
    return parser.parse_args(argv)


def prompt_with_default(question, default):
    """Ask the user a question, returning their answer or the given default."""
    suffix = f" [{default}]" if default else ""
    prompt = f"{_rl_safe(CYAN)}{question}{suffix}: {_rl_safe(RESET)}"
    answer = input(prompt).strip()
    return answer or default


def pick_from_candidates(question, candidates, fallback_default, prompt_label=None):
    """List candidates with numbers, one per line, and let the user pick by number or enter a custom path."""
    if not candidates:
        return prompt_with_default(question, fallback_default)

    print(f"{CYAN}Found candidate {question.lower()}s:{RESET}")
    for i, candidate in enumerate(candidates, start=1):
        print(f"  {YELLOW}{i}.{RESET} {candidate}")
    answer = prompt_with_default(prompt_label or f"{question} (number or path)", "1")
    if answer.isdigit() and 1 <= int(answer) <= len(candidates):
        return candidates[int(answer) - 1]
    return answer


def pick_design_bin(design_path):
    candidates = sorted(glob.glob(os.path.join(design_path, "*.bin")))
    candidates = [os.path.basename(c) for c in candidates]
    return pick_from_candidates("Design binary", candidates, "design.bin")


def pick_qwave_db(design_path):
    candidates = sorted(glob.glob(os.path.join(design_path, "**", "*qwave.db"), recursive=True))
    candidates = [os.path.relpath(c, design_path) for c in candidates]
    return pick_from_candidates("Wave database", candidates, "qwave.db")


def load_config():
    """Return the .chatbot/config.json contents, or {} if absent."""
    if not os.path.exists(CONFIG_PATH):
        return {}
    with open(CONFIG_PATH) as f:
        return json.load(f)


def save_config(updates):
    """Merge `updates` into .chatbot/config.json, preserving existing keys."""
    config = load_config()
    config.update(updates)
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)


def load_toolkit_paths():
    """Return (agent_python, chatbot_backend) derived from chatbot_setup.py's saved venv_path."""
    if not os.path.exists(CONFIG_PATH):
        print(f"Config not found at {CONFIG_PATH}.", file=sys.stderr)
        print("Run 'chatbot_setup.py init' first to set up the venv.", file=sys.stderr)
        return None, None
    config = load_config()
    venv_path = config.get("venv_path")
    if not venv_path:
        print(f"'venv_path' missing from {CONFIG_PATH}.", file=sys.stderr)
        print("Run 'chatbot_setup.py init' first to set up the venv.", file=sys.stderr)
        return None, None

    venv_bin = os.path.join(venv_path, "bin")
    agent_python = os.path.join(venv_bin, "python3")
    chatbot_backend = os.path.join(venv_bin, "start-bundle")

    if not os.path.exists(agent_python):
        print(f"Python executable not found at {agent_python}.", file=sys.stderr)
        return None, None
    if not os.path.exists(chatbot_backend):
        print(f"start-bundle executable not found at {chatbot_backend}.", file=sys.stderr)
        return None, None

    return agent_python, chatbot_backend


def cmd_start(args):
    design_path = os.getcwd()

    agent_python, chatbot_backend = load_toolkit_paths()
    if not agent_python or not chatbot_backend:
        return 1

    mti_home = os.environ.get("MTI_HOME")
    if not mti_home:
        print("MTI_HOME is not set. Please export MTI_HOME before running this script.", file=sys.stderr)
        return 1
    # trim the trailing slashes.
    mti_home = mti_home.rstrip("/")
    visualizer_path = os.path.dirname(mti_home)

    # q1atk init creates a .q1atk dir in the project root; its presence selects q1atk mode.
    q1atk_mode = os.path.isdir(os.path.join(design_path, ".q1atk"))
    q1atk_flag = "1" if q1atk_mode else "0"

    config = load_config()
    if args.fresh:
        design_bin = pick_design_bin(design_path)
        qwave_db = pick_qwave_db(design_path)
        simulator = prompt_with_default("Launch with qsim or vsim", "qsim")
        frontend = pick_from_candidates("Frontend", ["vite-app", "assistant-ui-app"], "vite-app", prompt_label="Frontend")
    else:
        design_bin = config.get("design_bin") or pick_design_bin(design_path)
        qwave_db = config.get("qwave_db") or pick_qwave_db(design_path)
        simulator = config.get("simulator") or prompt_with_default("Launch with qsim or vsim", "qsim")
        frontend = config.get("frontend") or pick_from_candidates("Frontend", ["vite-app", "assistant-ui-app"], "vite-app", prompt_label="Frontend")

    save_config({"design_bin": design_bin, "qwave_db": qwave_db, "simulator": simulator, "frontend": frontend})

    env = os.environ.copy()
    env["PATH"] = os.path.join(visualizer_path, "modeltech", "linux_x86_64") + os.pathsep + env.get("PATH", "")
    env["VIS_GRPC_PORT"] = "50051"
    env["VISUALIZER_CHATBOT_BACKEND"] = chatbot_backend
    env["VIS_START_MCP_SERVER"] = "1"
    env["VIS_SKIP_MCP_SERVER_TOOLS"] = q1atk_flag
    env["CHAT_FRONTEND"] = frontend
    env["VIS_AGENT_PYTHON"] = agent_python
    env["AGENT_MERGE_WORKSPACE_RESOURCES"] = q1atk_flag

    plugin = os.path.join(visualizer_path, "devapps", "visualizer", "linux_x86_64", "vxcWebEngineChatBot.so")
    cmd = [simulator, design_bin, qwave_db,"+native_ai_support",f"+external_client+{plugin}", "-do", "view visualizer_chat_window"]

    print("Running Visualizer")
    print("Launching:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=design_path, env=env)
    return result.returncode


def cmd_kill(argv=None):
    """Kill hdlclient/hdlserver and chat-related processes, then free their ports."""
    for proc in HDL_PROCESSES:
        print(f"Stopping {proc}...")
        subprocess.run(["pkill", "-u", os.environ.get("USER", ""), "-TERM", proc])
    for pattern in CHAT_PROCESS_PATTERNS:
        subprocess.run(["pkill", "-f", pattern])
    for port in CHAT_PORTS:
        subprocess.run(
            f"ss -tlnp 2>/dev/null | grep {port} | grep -oP 'pid=\\K[0-9]+' | xargs -r kill -9",
            shell=True,
        )
    print("✓ All processes killed and ports closed")
    return 0


def main(argv=None):
    try:
        args = parse_args(argv)
        if args.command == "start":
            return cmd_start(args)
        if args.command == "kill":
            return cmd_kill()
        return 1
    except KeyboardInterrupt:
        print(RESET, end="", flush=True)
        print("\nAborted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())

