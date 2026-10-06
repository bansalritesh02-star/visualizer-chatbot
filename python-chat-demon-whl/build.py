#!/usr/bin/env python3.11
"""Convenience wrapper: prepares bundled assets, then builds the wheel.

Runs, in order:
    1. build_frontend.py  - builds vite-app/assistant-ui-app and copies dist/
    2. build_skills.py    - copies the shared skills/ tree into the package
    3. uv build           - produces the wheel/sdist in dist/

Usage:
    python build.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    steps = [
        [sys.executable, str(ROOT / "build_frontend.py")],
        [sys.executable, str(ROOT / "build_skills.py")],
        ["uv", "build"],
    ]
    for cmd in steps:
        print(f"==> {' '.join(cmd)}", flush=True)
        subprocess.run(cmd, check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
