# VS Code Runner Skill

This agent is intended to be launched from VS Code.

Operator guidance:
- The workspace MCP registration in `.vscode/mcp.json` should point at the local Python interpreter and `mcp_qdc.py` for QDC-first flows.
- For debug work in Copilot chat, prefer direct `vis_qdc` tools after `bootstrap_qdc_session` instead of going back through `runner.py`.
- The launch configuration still points at `agent_config.yaml` for runner-based flows and fallback execution.
- Keep the instruction file focused on the MCP function catalog, required arguments, and call ordering.
- Keep each skill file narrow and task-specific so the combined prompt stays readable.
- Keep startup sequence consistent: bootstrap session first, then hierarchy/signal queries, then tracing and waveform tools.
