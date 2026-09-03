# Demo Scripts

This directory contains demo and example scripts that are not part of the automated test suite.

## Files

- `test_githubcopilot.py` - Demo script for Copilot SDK weather assistant example (requires MCP server setup)
- `test_permission_approval.py` - Demo/example script for permission handling (incomplete test implementation)

These scripts may require additional setup (MCP servers, environment variables, etc.) and are not run as part of the standard `pytest` smoke test suite.

## Running Demo Scripts

These are standalone Python scripts, not pytest tests. To run them:

```bash
# Requires the necessary dependencies and environment setup
uv run python demo/test_githubcopilot.py
```

Note: These scripts are provided as reference implementations and examples. They may not be fully functional without the appropriate external services and configurations.
