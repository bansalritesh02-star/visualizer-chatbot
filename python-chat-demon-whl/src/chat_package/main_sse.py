from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .agents.agent_base import agent_log_lifespan
from .backend import setup_backend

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

# Step 1: Setup backend routes
setup_backend(app)

def start_sse_backend():
    """Start the SSE server with (Only Backend)."""
    print("Starting FastAPI backend server on http://0.0.0.0:8765")
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="warning")


if __name__ == "__main__":
    start_sse_backend()
