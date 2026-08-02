# Shared configuration for the python-chat-demon server.

# URL of the Questa Visualizer MCP SSE endpoint.
MCP_SSE_URL: str = "http://localhost:8080/sse/"

# Default model IDs per provider.
DEFAULT_CLAUDE_MODEL: str = "claude-opus-4-8"
DEFAULT_GH_MODEL: str = "claude-sonnet-4.6"

# lm_type values accepted by /chat/{session_id}:
#   "dvt llms", "claude agent", "claude sdk agent", "fuse ai", "github copilot"
