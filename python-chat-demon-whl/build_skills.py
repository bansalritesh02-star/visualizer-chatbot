#!/usr/bin/env python3.11
"""Copy the shared monorepo ``skills/`` tree into
``src/chat_package/skills`` so it gets packaged inside the chat_package
wheel.

``visualizer-chatbot/skills`` is the single source of truth; this script
just materializes a fresh copy into the package directory. Run it before
``uv build`` / ``python -m build`` whenever the skills content changes:

    python build_skills.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
SKILLS_SRC = REPO_ROOT / "skills"
SKILLS_DEST = SCRIPT_DIR / "src" / "chat_package" / "skills"


def main() -> None:
    if not SKILLS_SRC.is_dir():
        print(f"Error: {SKILLS_SRC} not found", file=sys.stderr)
        raise SystemExit(1)

    print(f"==> Copying {SKILLS_SRC} -> {SKILLS_DEST}")
    if SKILLS_DEST.exists():
        shutil.rmtree(SKILLS_DEST)
    shutil.copytree(SKILLS_SRC, SKILLS_DEST)

    print("Skills copy complete. Run 'uv build' to produce the wheel.")


if __name__ == "__main__":
    main()
