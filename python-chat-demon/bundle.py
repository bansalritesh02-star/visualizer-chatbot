"""
Bundle FastAPI server with both backend API and frontend in a single process.
This module combines main_sse.py and frontend.py to run everything together.
"""

import uvicorn
from main_sse import app
from frontend import setup_frontend

# Setup frontend routes and static file serving
setup_frontend(app)


def start_sse_bundle():
    """Start the SSE server with bundled frontend (single process)."""
    print("Starting FastAPI server with bundled frontend on http://0.0.0.0:8765")
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="warning")


if __name__ == "__main__":
    start_sse_bundle()
