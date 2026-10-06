#!/usr/bin/env python3.11
"""Script to run Visualizer chatbot session."""
import argparse
import glob
import json
import os
import subprocess
import sys

HDL_PROCESSES = ("hdlclient", "hdlserver")
CHAT_PROCESS_PATTERNS = ("uv run start-sse", "npm run dev", "uv run python mcp_server.py")
CHAT_PORTS = (8765, 8080, 5173)

CONFIG_PATH = os.path.join(os.getcwd(), ".chatbot", "config.json")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Launch or kill the Visualizer chatbot session.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("start", help="Launch qsim with the Visualizer chatbot plugin.")
    subparsers.add_parser("kill", help="Kill running hdlclient/hdlserver/chat processes and close ports.")
    return parser.parse_args(argv)


def prompt_with_default(question, default):
    """Ask the user a question, returning their answer or the given default."""
    suffix = f" [{default}]" if default else ""
    answer = input(f"{question}{suffix}: ").strip()
    return answer or default


def pick_design_bin(design_path):
    candidates = sorted(glob.glob(os.path.join(design_path, "*.bin")))
    if candidates:
        print(f"Found candidate design binaries: {', '.join(os.path.basename(c) for c in candidates)}")
    default = os.path.basename(candidates[0]) if candidates else "design.bin"
    return prompt_with_default("Design binary", default)


def pick_qwave_db(design_path):
    candidates = sorted(glob.glob(os.path.join(design_path, "**", "*qwave.db"), recursive=True))
    if candidates:
        print(f"Found candidate wave databases: {', '.join(os.path.relpath(c, design_path) for c in candidates)}")
    default = os.path.relpath(candidates[0], design_path) if candidates else "qwave.db"
    return prompt_with_default("Wave database", default)


def load_toolkit_paths():
    """Return (agent_python, chatbot_backend) derived from chatbot_setup.py's saved venv_path."""
    if not os.path.exists(CONFIG_PATH):
        print(f"Config not found at {CONFIG_PATH}.", file=sys.stderr)
        print("Run 'chatbot_setup.py init' first to set up the venv.", file=sys.stderr)
        return None, None
    with open(CONFIG_PATH) as f:
        config = json.load(f)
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


def cmd_start(argv=None):
    design_path = os.getcwd()

    agent_python, chatbot_backend = load_toolkit_paths()
    if not agent_python or not chatbot_backend:
        return 1

    mti_home = os.environ.get("MTI_HOME")
    if not mti_home:
        print("MTI_HOME is not set. Please export MTI_HOME before running this script.", file=sys.stderr)
        return 1
    visualizer_path = os.path.dirname(mti_home)

    # q1atk init creates a .q1atk dir in the project root; its presence selects q1atk mode.
    q1atk_mode = os.path.isdir(os.path.join(design_path, ".q1atk"))
    q1atk_flag = "1" if q1atk_mode else "0"

    design_bin = pick_design_bin(design_path)
    qwave_db = pick_qwave_db(design_path)

    env = os.environ.copy()
    env["PATH"] = os.path.join(visualizer_path, "modeltech", "linux_x86_64") + os.pathsep + env.get("PATH", "")
    env["VIS_GRPC_PORT"] = "50051"
    env["VISUALIZER_CHATBOT_BACKEND"] = chatbot_backend
    env["VIS_START_MCP_SERVER"] = "1"
    env["VIS_SKIP_SERVER_MCP_TOOLS"] = q1atk_flag
    env["CHAT_FRONTEND"] = "vite-app"
    env["VIS_AGENT_PYTHON"] = agent_python
    env["AGENT_MERGE_WORKSPACE_RESOURCES"] = q1atk_flag

    plugin = os.path.join(visualizer_path, "devapps", "visualizer", "linux_x86_64", "vxcWebEngineChatBot.so")
    cmd = ["qsim", design_bin, qwave_db, f"+external_client+{plugin}"]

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
    args = parse_args(argv)
    if args.command == "start":
        return cmd_start()
    if args.command == "kill":
        return cmd_kill()
    return 1


if __name__ == "__main__":
    sys.exit(main())

