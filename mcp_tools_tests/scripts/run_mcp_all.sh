#!/usr/bin/env bash
# Run the Visualizer MCP smoke suite and heavy suite back to back.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required (https://docs.astral.sh/uv/)" >&2
  exit 2
fi

uv sync --quiet
exec uv run mcp-all "$@"
