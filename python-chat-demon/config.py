# Shared configuration for the python-chat-demon server.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Default model IDs per provider.
DEFAULT_CLAUDE_MODEL: str = "claude-opus-4-8"
DEFAULT_GH_MODEL: str = "claude-sonnet-4.6"

MCP_CONFIG_FILE: Path = Path(__file__).with_name("mcp.json")

# lm_type values accepted by /chat/{session_id}:
#   "dvt llms", "claude agent", "claude sdk agent", "fuse ai", "github copilot"


def load_mcp_servers(include_tools: bool = False) -> dict[str, dict[str, Any]]:
    """Load shared MCP server config from mcp.json next to this module."""
    if not MCP_CONFIG_FILE.exists():
        raise FileNotFoundError(f"Missing MCP config file: {MCP_CONFIG_FILE}")

    data = json.loads(MCP_CONFIG_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("mcp.json must contain a top-level object")

    servers: dict[str, dict[str, Any]] = {}
    for name, value in data.items():
        if not isinstance(name, str) or not isinstance(value, dict):
            raise ValueError("mcp.json must map server names to objects")
        server_config = dict(value)
        if include_tools and "tools" not in server_config:
            server_config["tools"] = ["*"]
        servers[name] = server_config
    return servers


def load_mcp_url(server_name: str = "questa-visualizer-service") -> str:
    """Load the MCP URL for a configured server from mcp.json."""
    servers = load_mcp_servers()
    try:
        server = servers[server_name]
    except KeyError as exc:
        raise KeyError(f"Missing MCP server '{server_name}' in {MCP_CONFIG_FILE}") from exc

    url = server.get("url")
    if not isinstance(url, str) or not url:
        raise ValueError(f"MCP server '{server_name}' must define a non-empty url")
    return url
