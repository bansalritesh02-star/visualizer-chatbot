#!/usr/bin/env python3.11
"""Startup script for initializing the Visualizer chatbot session."""

import argparse
import glob
import json
import logging
import os
import readline  # noqa: F401  # enables backspace/arrow-key line editing for input()
import shutil
import subprocess
import sys

WHEEL_DIR = "/home/rbansal/visualizer-chatbot-dist"
PACKAGE_NAME = "chat_package"

CONFIG_DIR_NAME = ".chatbot"
CONFIG_FILE_NAME = "config.json"

logger = logging.getLogger(__name__)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Initialize and launch the Visualizer chatbot session."
    )
    subparsers = parser.add_subparsers(dest="command", required=False)

    init_parser = subparsers.add_parser("init", help="Prompt for paths and install the chatbot package.")
    init_parser.add_argument(
        "design_path",
        nargs="?",
        default=None,
        help="Path to the design testcase directory. Defaults to pwd if omitted.",
    )
    init_parser.add_argument(
        "visualizer_chat_app_path",
        nargs="?",
        default=None,
        help="Path to the visualizer chat app. Prompted for if omitted.",
    )

    clean_parser = subparsers.add_parser("clean", help="Remove chatbot package and cleanup installed stuff.")
    clean_parser.add_argument(
        "design_path",
        nargs="?",
        default=None,
        help="Path to the design testcase directory. Defaults to pwd if omitted.",
    )

    verify_parser = subparsers.add_parser("verify", help="Check whether the chatbot package is installed.")
    verify_parser.add_argument(
        "design_path",
        nargs="?",
        default=None,
        help="Path to the design testcase directory. Defaults to pwd if omitted.",
    )

    subparsers.add_parser("help", help="Show this help message and exit.")

    args = parser.parse_args(argv)
    if args.command is None or args.command == "help":
        parser.print_help()
        sys.exit(0)
    return args


def prompt_path(question, default=None, must_exist=True):
    """Ask the user for a filesystem path, re-prompting until it exists."""
    prompt = f"{question} [{default}]: " if default else f"{question}: "
    while True:
        answer = input(prompt).strip() or default
        answer = os.path.expanduser(answer) if answer else answer
        if not answer:
            print("Path cannot be empty. Please try again.")
        elif must_exist and not os.path.exists(answer):
            print(f"Path does not exist: {answer!r}. Please try again.")
        else:
            # Resolve relative to the cwd at prompt-time, since callers may later
            # run commands with a different `cwd` (e.g. the design directory).
            return os.path.abspath(answer)


def prompt_wheel_path(default_dir):
    """Ask for a folder containing the chat_package wheel and resolve the .whl file inside it."""
    while True:
        wheel_dir = prompt_path("Path to the folder containing the chat_package wheel", default=default_dir)
        candidates = sorted(glob.glob(os.path.join(wheel_dir, "*.whl")))
        if len(candidates) == 1:
            return candidates[0]
        if not candidates:
            print(f"No .whl file found in {wheel_dir!r}. Please try again.")
            default_dir = wheel_dir
            continue
        print(f"Multiple .whl files found in {wheel_dir!r}:")
        for i, candidate in enumerate(candidates, start=1):
            print(f"  {i}. {os.path.basename(candidate)}")
        choice = input("Choose a wheel [1]: ").strip() or "1"
        if choice.isdigit() and 1 <= int(choice) <= len(candidates):
            return candidates[int(choice) - 1]
        print("Invalid choice. Please try again.")
        default_dir = wheel_dir


# def is_package_installed(pip_path, package_name):
#     """Return True if `package_name` is already installed in pip_path's venv."""
#     result = subprocess.run(
#         [pip_path, "show", package_name],
#         stdout=subprocess.DEVNULL,
#         stderr=subprocess.DEVNULL,
#     )
#     return result.returncode == 0


def is_uv_package_installed(design_path, package_name):
    """Return True if `package_name` is already installed in design_path's uv venv."""
    venv_python = os.path.join(design_path, ".venv", "bin", "python")
    if not os.path.exists(venv_python):
        return False
    result = subprocess.run(
        ["uv", "pip", "show", "--python", venv_python, package_name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def run_cmd(cmd, cwd=None, check=True):
    """Print then run a subprocess command."""
    location = f" (in {cwd})" if cwd else ""
    logger.info("Running: %s%s", " ".join(cmd), location)
    print(f"Running: {' '.join(cmd)}{location}")
    result = subprocess.run(cmd, cwd=cwd, check=check)
    logger.info("Command completed with exit code %s", result.returncode)
    return result


def config_path():
    return os.path.join(os.getcwd(), CONFIG_DIR_NAME, CONFIG_FILE_NAME)


def load_config():
    """Return the .chatbot/config.json contents from pwd, or {} if absent."""
    path = config_path()
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def save_config(wheel_path, package_name, venv_path, design_path):
    """Write wheel/package/venv/design settings to .chatbot/config.json in pwd."""
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    config = {
        "wheel_path": wheel_path,
        "wheel_dir": os.path.dirname(wheel_path),
        "package_name": package_name,
        "venv_path": venv_path,
        "design_path": design_path,
    }
    with open(path, "w") as f:
        json.dump(config, f, indent=2)
    logger.info("Saved config to %s", path)
    print(f"Saved config to {path}")

def cmd_init(args):
    log_path = os.path.join(os.path.dirname(config_path()), "init.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    previous_level = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    try:
        logger.info("Starting initialization")
        result = _cmd_init(args)
        logger.info("Initialization completed with exit code %s", result)
        return result
    except Exception:
        logger.exception("Initialization failed")
        raise
    except KeyboardInterrupt:
        logger.warning("Initialization interrupted")
        raise
    finally:
        logger.removeHandler(handler)
        handler.close()
        logger.setLevel(previous_level)


def _cmd_init(args):
    config = load_config()

    if args.design_path is None:
        args.design_path = prompt_path("Path to the design testcase directory", default=os.getcwd())
    args.design_path = os.path.abspath(args.design_path)
    logger.info("Design path: %s", args.design_path)

    #if args.visualizer_chat_app_path is None:
    #    args.visualizer_chat_app_path = prompt_path("Path to the visualizer chat app")

    default_wheel_dir = config.get("wheel_dir") or os.path.dirname(config.get("wheel_path", "")) or WHEEL_DIR
    wheel_path = prompt_wheel_path(default_wheel_dir)
    logger.info("Selected chatbot wheel: %s", wheel_path)

    print(f"Design path: {args.design_path}")
    #print(f"Visualizer chat app path: {args.visualizer_chat_app_path}")

    if is_uv_package_installed(args.design_path, PACKAGE_NAME):
        logger.info("Reusing existing design venv; reinstalling %s", PACKAGE_NAME)
        print(f"{PACKAGE_NAME} already installed in {args.design_path}; updating from the selected wheel.")
    else:
        logger.info("Preparing design project and virtual environment")
        pyproject_path = os.path.join(args.design_path, "pyproject.toml")
        if not os.path.exists(pyproject_path):
            run_cmd(["uv", "init"], cwd=args.design_path)

        venv_dir = os.path.join(args.design_path, ".venv")
        if os.path.exists(venv_dir):
            logger.info("Overwriting existing venv: %s", venv_dir)
            print(f"Existing venv found at {venv_dir}; overwriting it.")
        run_cmd(["uv", "venv", "--clear"], cwd=args.design_path)

    run_cmd(
        ["uv", "pip", "install", "--reinstall-package", PACKAGE_NAME, wheel_path],
        cwd=args.design_path,
    )
    logger.info("Installed %s", PACKAGE_NAME)

    save_config(
        wheel_path, PACKAGE_NAME, os.path.join(args.design_path, ".venv"),
        args.design_path,
    )

    return 0


def cmd_clean(args):
    if args.design_path is None:
        args.design_path = prompt_path("Path to the design testcase directory", default=os.getcwd())
    args.design_path = os.path.abspath(args.design_path)

    # toolkit_path = prompt_path(
    #     "Path to the QuestaOneAgenticToolkit installation",
    #     default=config.get("toolkit_path", DEFAULT_TOOLKIT_PATH),
    # )
    # pip_path = os.path.join(toolkit_path, "bin", ".venv", "bin", "pip")

    venv_dir = os.path.join(args.design_path, ".venv")
    print(f"Cleaning uv venv (removing {venv_dir})...")
    shutil.rmtree(venv_dir, ignore_errors=True)

    chatbot_dir = os.path.dirname(config_path())
    print(f"Removing {chatbot_dir}...")
    shutil.rmtree(chatbot_dir, ignore_errors=True)

    return 0

def cmd_verify(args):
    if args.design_path is None:
        args.design_path = prompt_path("Path to the design testcase directory", default=os.getcwd())
    args.design_path = os.path.abspath(args.design_path)

    venv_python = os.path.join(args.design_path, ".venv", "bin", "python")
    if is_uv_package_installed(args.design_path, PACKAGE_NAME):
        print(f"{PACKAGE_NAME} is installed:")
        subprocess.run(["uv", "pip", "show", "--python", venv_python, PACKAGE_NAME])
        return 0

    print(f"{PACKAGE_NAME} is NOT installed in {args.design_path}.")
    return 1


def main(argv=None):
    args = parse_args(argv)

    if args.command == "init":
        return cmd_init(args)
    if args.command == "clean":
        return cmd_clean(args)
    if args.command == "verify":
        return cmd_verify(args)

    return 1


if __name__ == "__main__":
    sys.exit(main())

