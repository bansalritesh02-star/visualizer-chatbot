#!/usr/bin/env python3.11
"""Invoke the Visualizer using configuration from .chatbot/config.json.

Requires:
  - MTI_HOME to be set in the environment
  - VISAGENT_HOME to be set (points to the chat_package install directory)
  - .chatbot/config.json to exist (created by chatbot_init.py)
"""

import json
import os
import subprocess
import sys

CONFIG_DIR = ".chatbot"
CONFIG_FILE = "config.json"

RED = "\033[91m"
GREEN = "\033[92m"
RESET = "\033[0m"


def config_path():
    return os.path.join(os.getcwd(), CONFIG_DIR, CONFIG_FILE)


def load_config():
    with open(config_path()) as f:
        return json.load(f)


def resolve_toolkit_paths(visagent_home):
    agent_python = os.path.join(visagent_home, ".venv", "bin", "python3")
    chatbot_backend = os.path.join(visagent_home, "bin", "start-bundle")

    if not os.path.exists(agent_python):
        print(f"{RED}Error: Python executable not found at {agent_python}{RESET}", file=sys.stderr)
        return None, None
    if not os.path.exists(chatbot_backend):
        print(f"{RED}Error: start-bundle not found at {chatbot_backend}{RESET}", file=sys.stderr)
        return None, None

    return agent_python, chatbot_backend


def main():
    mti_home = os.environ.get("MTI_HOME")
    if not mti_home:
        print(f"{RED}Error: MTI_HOME is not set.{RESET}", file=sys.stderr)
        print("Please export MTI_HOME before running this script.", file=sys.stderr)
        return 1

    visagent_home = os.environ.get("VISAGENT_HOME")
    if not visagent_home:
        print(f"{RED}Error: VISAGENT_HOME is not set.{RESET}", file=sys.stderr)
        print("Please export VISAGENT_HOME before running this script.", file=sys.stderr)
        return 1

    if not os.path.exists(config_path()):
        print(f"{RED}Error: {config_path()} not found.{RESET}", file=sys.stderr)
        print("Please run chatbot_init.py first to configure the session.", file=sys.stderr)
        return 1

    config = load_config()
    design_bin = config.get("design_bin")
    qwave_db = config.get("qwave_db")
    simulator = config.get("simulator")
    frontend = config.get("frontend", "vite-app")
    design_path = config.get("design_path", os.getcwd())

    if not design_bin or not qwave_db or not simulator:
        print(f"{RED}Error: Incomplete configuration in {config_path()}.{RESET}", file=sys.stderr)
        print("Please re-run chatbot_init.py --config to fix.", file=sys.stderr)
        return 1

    agent_python, chatbot_backend = resolve_toolkit_paths(visagent_home)
    if not agent_python or not chatbot_backend:
        return 1

    mti_home = mti_home.rstrip("/")
    visualizer_path = os.path.dirname(mti_home)

    q1atk_mode = os.path.isdir(os.path.join(design_path, ".q1atk"))
    q1atk_flag = "1" if q1atk_mode else "0"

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
    cmd = [simulator, design_bin, qwave_db, "+native_ai_support", f"+external_client+{plugin}", "-do", "view visualizer_chat_window"]

    print(f"{GREEN}Launching Visualizer...{RESET}")
    print("Command:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=design_path, env=env)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
