#!/usr/bin/env python3.11
"""Install the chat_package wheel into a uv venv in the current working directory."""

import argparse
import glob
import os
import shutil
import subprocess
import sys

PACKAGE_NAME = "chat_package"


def run_cmd(cmd, cwd=None, check=True):
    location = f" (in {cwd})" if cwd else ""
    print(f"Running: {' '.join(cmd)}{location}")
    return subprocess.run(cmd, cwd=cwd, check=check)


def is_uv_package_installed(target_dir, package_name):
    venv_python = os.path.join(target_dir, ".venv", "bin", "python")
    if not os.path.exists(venv_python):
        return False
    result = subprocess.run(
        ["uv", "pip", "show", "--python", venv_python, package_name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def find_wheel(script_dir):
    candidates = sorted(glob.glob(os.path.join(script_dir, "*.whl")))
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        print(f"Error: No .whl file found in {script_dir!r}")
        sys.exit(1)
    print(f"Error: Multiple .whl files found in {script_dir!r}; expected exactly one.")
    sys.exit(1)


def symlink_bundled_scripts(target_dir):
    """Symlink standalone scripts (e.g. chatbot_init.py) into target bin/."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    bin_dir = os.path.join(target_dir, "bin")
    os.makedirs(bin_dir, exist_ok=True)

    bundled = ["chatbot_init.py", "invoke_vis.py", "patch_mcp.py", "patch_skills_agents.py"]
    for name in bundled:
        src = os.path.join(script_dir, name)
        dst = os.path.join(bin_dir, name)
        if os.path.exists(src):
            if os.path.islink(dst) or os.path.exists(dst):
                os.unlink(dst)
            os.symlink(src, dst)
            print(f"Symlinked {name} -> {src}")
        else:
            print(f"Warning: {src} not found; skipping.")


def create_bin_symlinks(target_dir):
    venv_bin = os.path.join(target_dir, ".venv", "bin")
    bin_dir = os.path.join(target_dir, "bin")
    os.makedirs(bin_dir, exist_ok=True)

    for entry in os.listdir(bin_dir):
        link = os.path.join(bin_dir, entry)
        if os.path.islink(link):
            os.unlink(link)

    count = 0
    for entry in sorted(os.listdir(venv_bin)):
        src = os.path.join(venv_bin, entry)
        dst = os.path.join(bin_dir, entry)
        if os.path.isfile(src) and os.access(src, os.X_OK):
            os.symlink(src, dst)
            count += 1

    print(f"Created {count} symlinks in {bin_dir}")
    symlink_bundled_scripts(target_dir)


def print_summary(target_dir, wheel_path):
    print()
    print("=" * 60)
    print(f"  {PACKAGE_NAME} installed successfully!")
    print(f"  Wheel:  {wheel_path}")
    print(f"  Venv:   {os.path.join(target_dir, '.venv')}")
    print(f"  Target: {target_dir}")
    print("=" * 60)
    print()
    print("To complete setup, add the following to your shell:")
    print()
    print(f"  setenv VISAGENT_HOME {target_dir}")
    print(f"  set path = ($VISAGENT_HOME/bin $path)")
    print()


def cmd_install(target_dir, wheel_path):
    print(f"Installing from: {wheel_path}")
    print(f"Target directory: {target_dir}")

    if is_uv_package_installed(target_dir, PACKAGE_NAME):
        print(f"{PACKAGE_NAME} already installed; updating from the wheel.")
    else:
        venv_dir = os.path.join(target_dir, ".venv")
        if os.path.exists(venv_dir):
            print(f"Existing venv found at {venv_dir}; overwriting it.")
        run_cmd(["uv", "venv", "--clear"], cwd=target_dir)

    run_cmd(
        ["uv", "pip", "install", "--reinstall-package", PACKAGE_NAME, wheel_path],
        cwd=target_dir,
    )

    create_bin_symlinks(target_dir)
    print_summary(target_dir, wheel_path)


def cmd_reinstall(target_dir, wheel_path):
    print(f"Reinstalling {PACKAGE_NAME} from scratch...")
    print(f"Target directory: {target_dir}")

    venv_dir = os.path.join(target_dir, ".venv")
    if os.path.exists(venv_dir):
        print(f"Removing existing venv: {venv_dir}")
        shutil.rmtree(venv_dir)

    bin_dir = os.path.join(target_dir, "bin")
    if os.path.exists(bin_dir):
        print(f"Removing existing bin: {bin_dir}")
        shutil.rmtree(bin_dir)

    run_cmd(["uv", "venv", "--clear"], cwd=target_dir)
    run_cmd(
        ["uv", "pip", "install", "--reinstall-package", PACKAGE_NAME, wheel_path],
        cwd=target_dir,
    )

    create_bin_symlinks(target_dir)
    print_summary(target_dir, wheel_path)


def cmd_clean(target_dir):
    print(f"Cleaning {PACKAGE_NAME} installation...")
    print(f"Target directory: {target_dir}")

    venv_dir = os.path.join(target_dir, ".venv")
    if os.path.exists(venv_dir):
        print(f"Removing venv: {venv_dir}")
        shutil.rmtree(venv_dir)
    else:
        print("No .venv found.")

    bin_dir = os.path.join(target_dir, "bin")
    if os.path.exists(bin_dir):
        print(f"Removing bin: {bin_dir}")
        shutil.rmtree(bin_dir)
    else:
        print("No bin/ found.")

    print("Clean complete.")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Install the chat_package wheel into a uv venv in the current working directory.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
examples:
  python install.py              Install (or update) chat_package
  python install.py -reinstall   Remove venv and bin, then install fresh
  python install.py -clean       Remove venv and bin only
""",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "-clean", action="store_true",
        help="remove .venv and bin/ from the current directory",
    )
    group.add_argument(
        "-reinstall", action="store_true",
        help="remove .venv and bin/, then install from scratch",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    target_dir = os.getcwd()

    if args.clean:
        cmd_clean(target_dir)
    elif args.reinstall:
        wheel_path = find_wheel(script_dir)
        cmd_reinstall(target_dir, wheel_path)
    else:
        wheel_path = find_wheel(script_dir)
        cmd_install(target_dir, wheel_path)


if __name__ == "__main__":
    main()
