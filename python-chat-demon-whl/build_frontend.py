#!/usr/bin/env python3.11
"""Build the bundled SPA frontends (vite-app, assistant-ui-app) from the
monorepo and copy their production ``dist/`` output into
``src/chat_package/static/<name>/dist`` so it gets packaged inside the
chat_package wheel.

Run this before ``uv build`` / ``python -m build`` whenever the frontend
sources have changed:

    python build_frontend.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
STATIC_DIR = SCRIPT_DIR / "src" / "chat_package" / "static"

FRONTENDS = ("vite-app", "assistant-ui-app")


def build_frontend(name: str) -> None:
    src_dir = REPO_ROOT / name
    if not src_dir.is_dir():
        print(f"Warning: {src_dir} not found, skipping {name}", file=sys.stderr)
        return

    print(f"==> Building {name}")
    if not (src_dir / "node_modules").is_dir():
        subprocess.run(["npm", "ci"], cwd=src_dir, check=True)
    subprocess.run(["npm", "run", "build"], cwd=src_dir, check=True)

    dist_src = src_dir / "dist"
    if not dist_src.is_dir():
        raise RuntimeError(f"build did not produce {dist_src}")

    dist_dest = STATIC_DIR / name / "dist"
    print(f"==> Copying {dist_src} -> {dist_dest}")
    if dist_dest.exists():
        shutil.rmtree(dist_dest)
    dist_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(dist_src, dist_dest)


def main() -> None:
    for name in FRONTENDS:
        build_frontend(name)
    print("Frontend build complete. Run 'uv build' to produce the wheel.")


if __name__ == "__main__":
    main()
