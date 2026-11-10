"""
Bundle FastAPI server with both backend API and frontend in a single process.
This module combines main_sse.py and frontend.py to run everything together.
"""

import argparse
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from .agents.agent_base import agent_log_lifespan
from .backend import setup_backend
from . import config
from .frontend import setup_frontend

def existing_directory(value):
    path = Path(value).expanduser()
    if not path.is_dir():
        raise argparse.ArgumentTypeError(
            f"sessions work directory does not exist or is not a directory: {value}"
        )
    return path


def valid_port(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def main(
    sessions_work_dir=None,
    port=8765,
    log_level="warning",
    merge_workspace_resources=False,
):
    """Start the SSE server with bundled frontend (FrontEnd + Backend)."""
    if sessions_work_dir is None:
        raise ValueError("sessions_work_dir is required (pass --sessions_work_dir)")
    if merge_workspace_resources:
        os.environ[config.MERGE_WORKSPACE_RESOURCES_ENV] = "1"
    workspace = config.apply_workspace_cwd(sessions_work_dir)
    print(f"Agent workspace cwd: {workspace}", flush=True)
    if config.merge_workspace_resources():
        print(
            "Merging workspace and bundled skills "
            f"({config.MERGE_WORKSPACE_RESOURCES_ENV}=1); MCP stays workspace-only",
            flush=True,
        )

    app = FastAPI(lifespan=agent_log_lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:5174",
            "http://localhost:5174",
        ],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept"],
    )

    setup_backend(app)
    setup_frontend(app)

    print(f"Starting FastAPI server with bundled frontend on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level=log_level)


def start_sse_bundle():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sessions_work_dir", type=existing_directory, required=True)
    parser.add_argument("--port", type=valid_port, default=8765)
    parser.add_argument(
        "--log-level",
        choices=["critical", "error", "warning", "info", "debug", "trace"],
        default="warning",
    )
    parser.add_argument(
        "--merge-workspace-resources",
        action="store_true",
        help=(
            "Bundle provider-specific workspace skills with the chatbot skill tree. "
            "MCP is not merged: Copilot uses .vscode/mcp.json, Claude uses .mcp.json, "
            "and Codex uses .codex/config.toml when that file exists, otherwise the "
            "bundled Visualizer mcp.json. "
            f"Also set by {config.MERGE_WORKSPACE_RESOURCES_ENV}=1."
        ),
    )
    args = parser.parse_args()
    return main(
        args.sessions_work_dir,
        args.port,
        args.log_level,
        merge_workspace_resources=args.merge_workspace_resources,
    )


if __name__ == "__main__":
    start_sse_bundle()
