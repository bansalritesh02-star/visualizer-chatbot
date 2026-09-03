"""Pytest configuration for smoke_tests.

This module sets up the Python path to allow tests to import modules from the
parent python-chat-demon directory.
"""

import sys
from pathlib import Path

# Add parent directory (python-chat-demon) to sys.path so tests can import
# modules like config, backend, ask_*, jsonl_stream, etc.
parent_dir = Path(__file__).parent.parent
if str(parent_dir) not in sys.path:
    sys.path.insert(0, str(parent_dir))
