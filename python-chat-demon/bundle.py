"""
Bundle FastAPI server with both backend API and frontend in a single process.
This module combines main_sse.py and frontend.py to run everything together.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from backend import setup_backend
from frontend import setup_frontend

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept"],
)

# Step 1: Setup backend routes
setup_backend(app)

# Step 2: Setup frontend routes and static file serving
setup_frontend(app)

def start_sse_bundle():
    """Start the SSE server with bundled frontend (FrontEnd + Backend)."""
    print("Starting FastAPI server with bundled frontend on http://0.0.0.0:8765")
    uvicorn.run(app, host="0.0.0.0", port=8765, log_level="warning")

if __name__ == "__main__":
    start_sse_bundle()
