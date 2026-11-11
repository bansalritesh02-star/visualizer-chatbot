#!/usr/bin/env python3.11
"""One-time initialization for the Visualizer chatbot session.

Prompts for design binary, wave database, simulator, and frontend choices,
then writes them to .chatbot/config.json.  Re-running without --config prints
a "already configured" message and exits.  With --config the saved values are
shown as defaults so the user can press Enter to keep each one.
"""

import argparse
import glob
import json
import os
import readline  # noqa: F401  # enables backspace/arrow-key line editing for input()
import sys

CONFIG_DIR = ".chatbot"
CONFIG_FILE = "config.json"

CYAN = "\033[96m"
YELLOW = "\033[93m"
GREEN = "\033[92m"
RESET = "\033[0m"

_RL_IGNORE_START = "\001"
_RL_IGNORE_END = "\002"


def _rl(code):
    return f"{_RL_IGNORE_START}{code}{_RL_IGNORE_END}"


def config_path():
    return os.path.join(os.getcwd(), CONFIG_DIR, CONFIG_FILE)


def load_config():
    path = config_path()
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def save_config(data):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print(f"{GREEN}Configuration saved to {path}{RESET}")


def prompt_with_default(question, default=None):
    suffix = f" [{default}]" if default else ""
    prompt = f"{_rl(CYAN)}{question}{suffix}: {_rl(RESET)}"
    answer = input(prompt).strip()
    return answer or default


def pick_from_candidates(label, candidates, default=None, prompt_label=None):
    if not candidates:
        return prompt_with_default(label, default)

    print(f"{CYAN}Found candidate {label.lower()}s:{RESET}")
    default_idx = None
    for i, c in enumerate(candidates, start=1):
        marker = ""
        if default and c == default:
            marker = f"  {GREEN}(current){RESET}"
            default_idx = str(i)
        print(f"  {YELLOW}{i}.{RESET} {c}{marker}")

    fallback = default_idx or "1"
    answer = prompt_with_default(prompt_label or f"{label} (number or path)", fallback)
    if answer.isdigit() and 1 <= int(answer) <= len(candidates):
        return candidates[int(answer) - 1]
    return answer


def pick_design_bin(design_path, default=None):
    candidates = sorted(glob.glob(os.path.join(design_path, "*.bin")))
    candidates = [os.path.basename(c) for c in candidates]
    return pick_from_candidates("Design binary", candidates, default=default)


def pick_qwave_db(design_path, default=None):
    candidates = sorted(glob.glob(os.path.join(design_path, "**", "*qwave.db"), recursive=True))
    candidates = [os.path.relpath(c, design_path) for c in candidates]
    return pick_from_candidates("Wave database", candidates, default=default)


def run_init(reconfigure=False):
    config = load_config()

    if not reconfigure and config:
        print(f"{GREEN}Configuration already exists at {config_path()}{RESET}")
        print("Use --config to reconfigure.")
        return 0

    design_path = os.getcwd()

    if reconfigure:
        print(f"{CYAN}Reconfiguring — press Enter to keep current value.{RESET}\n")

    design_bin = pick_design_bin(design_path, default=config.get("design_bin"))
    qwave_db = pick_qwave_db(design_path, default=config.get("qwave_db"))
    simulator = prompt_with_default(
        "Launch with qsim or vsim",
        default=config.get("simulator", "qsim"),
    )
    frontend = pick_from_candidates(
        "Frontend",
        ["vite-app", "assistant-ui-app"],
        default=config.get("frontend", "vite-app"),
        prompt_label="Frontend",
    )

    save_config({
        "design_bin": design_bin,
        "qwave_db": qwave_db,
        "simulator": simulator,
        "frontend": frontend,
        "design_path": design_path,
    })
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Initialize Visualizer chatbot configuration (.chatbot/config.json)."
    )
    parser.add_argument(
        "--config",
        action="store_true",
        help="Reconfigure: show saved values as defaults and allow changes.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    try:
        args = parse_args(argv)
        return run_init(reconfigure=args.config)
    except KeyboardInterrupt:
        print(f"{RESET}\nAborted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
