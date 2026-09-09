"""Claude Agent SDK route with native progressive skill loading.

Uses ClaudeSDKClient (similar role to CopilotClient) so skills are discovered
from the filesystem and loaded on demand via the Skill tool, instead of being
concatenated into every request's system prompt.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import WebSocket

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    TextBlock,
    ToolPermissionContext,
    ToolUseBlock,
)
from claude_agent_sdk.types import StreamEvent

import permission_bridge as pb
from config import DEFAULT_CLAUDE_MODEL, load_mcp_servers, resolve_workspace_cwd

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

MODEL = os.getenv("CLAUDE_SDK_MODEL", os.getenv("CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL))

# Existing Visualizer skills live at ../skills (sibling of this package).
_SKILLS_DIR = (Path(__file__).resolve().parent.parent / "skills").resolve()
# Thin local plugin wrapper so Claude Agent SDK can discover those skills
# under the required <plugin>/skills/<name>/SKILL.md layout.
_PLUGIN_ROOT = (Path(__file__).resolve().parent / ".claude_skills_plugin").resolve()

SYSTEM_PROMPT = (
    "You are Claude, an AI assistant made by Anthropic, acting as the Visualizer assistant. "
    "You have access to MCP tools that let you interact with the Questa/ModelSim Visualizer "
    "waveform viewer. Use those tools to help users inspect signals, waveforms, design "
    "hierarchy, and run Tcl commands in the Visualizer. "
    "Use Skills when you need detailed Tcl command reference or window-specific workflows."
)

# Per-session cancel events for interrupt support.
_cancel_events: dict[str, asyncio.Event] = {}


def _ensure_skills_plugin() -> Path:
    """Create a local plugin root whose skills/ points at the shared skills tree."""
    _PLUGIN_ROOT.mkdir(parents=True, exist_ok=True)
    skills_link = _PLUGIN_ROOT / "skills"
    if skills_link.is_symlink() or skills_link.exists():
        if skills_link.resolve() != _SKILLS_DIR:
            if skills_link.is_symlink() or skills_link.is_file():
                skills_link.unlink()
            else:
                raise RuntimeError(
                    f"Plugin skills path exists and is not the expected symlink: {skills_link}"
                )
            skills_link.symlink_to(_SKILLS_DIR, target_is_directory=True)
    else:
        skills_link.symlink_to(_SKILLS_DIR, target_is_directory=True)

    manifest_dir = _PLUGIN_ROOT / ".claude-plugin"
    manifest_dir.mkdir(exist_ok=True)
    manifest = manifest_dir / "plugin.json"
    if not manifest.exists():
        manifest.write_text(
            '{\n  "name": "visualizer-skills",\n  "description": '
            '"Questa Visualizer Tcl command skills"\n}\n',
            encoding="utf-8",
        )
    return _PLUGIN_ROOT


def cancel_claude_sdk_stream(session_id: str) -> None:
    """Signal the running SDK stream for session_id to stop."""
    event = _cancel_events.get(session_id)
    if event:
        event.set()
        print(f"[claude-sdk] Interrupt requested for session '{session_id}'", flush=True)


def _sdk_env() -> dict[str, str]:
    """Env for the Claude Code subprocess behind ClaudeSDKClient.

    Siemens / proxy gateways often reject Claude Code's experimental request
    fields (notably ``context_management``). Disabling experimental betas stops
    those fields from being sent.
    """
    env: dict[str, str] = {
        # Required for Siemens/proxy gateways that reject context_management.
        "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
    }
    # Forward Anthropic routing / optional cache override from the process env.
    # DISABLE_PROMPT_CACHING is only set if explicitly provided (default: caching on).
    for key in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_MODEL",
        "CLAUDE_SDK_MODEL",
        "DISABLE_PROMPT_CACHING",
    ):
        value = os.getenv(key)
        if value:
            env[key] = value
    return env


def _make_can_use_tool(session_id: str):
    """Build a can_use_tool callback that asks the connected front-end for
    approval via the shared permission_bridge instead of auto-approving.
    """

    async def _can_use_tool(
        tool_name: str, tool_input: dict, context: ToolPermissionContext
    ) -> PermissionResultAllow | PermissionResultDeny:
        # Visualizer MCP tools (mcp__questa-visualizer-service__*) are scoped
        # to the running Visualizer app, not arbitrary shell/file access, so
        # they're exempt from the interactive prompt - see
        # permission_bridge.EXEMPT_MCP_SERVERS. Deliberately no server_name
        # override here: only tools whose name matches the mcp__<server>__
        # convention should be exempted, not every tool.
        if pb.is_exempt_tool(tool_name):
            return PermissionResultAllow()

        payload = {
            "kind": "tool",
            "tool_name": tool_name,
            "tool_input": tool_input,
            "intention": context.title or context.display_name or f"Use tool: {tool_name}",
        }
        if context.description:
            payload["description"] = context.description
        decision = await pb.request_permission(session_id, payload)
        if pb.is_approved(decision):
            return PermissionResultAllow()
        return PermissionResultDeny(message=decision.get("feedback") or "User denied the request.")

    return _can_use_tool


async def create_claude_sdk_agent(session_id: str = "default") -> ClaudeSDKClient:
    """Create a ClaudeSDKClient session with MCP + progressive skills."""
    plugin_root = _ensure_skills_plugin()
    workspace = resolve_workspace_cwd()
    extra_dirs: list[str | Path] = []
    if _SKILLS_DIR.is_dir():
        try:
            _SKILLS_DIR.relative_to(workspace)
        except ValueError:
            extra_dirs.append(_SKILLS_DIR)
    print(
        f"[claude-sdk] cwd={workspace}; skills plugin: {plugin_root} -> {_SKILLS_DIR}",
        flush=True,
    )

    options = ClaudeAgentOptions(
        model=MODEL,
        system_prompt=SYSTEM_PROMPT,
        cwd=str(workspace),
        add_dirs=extra_dirs,
        # Avoid pulling unrelated user/project Claude Code settings; skills come
        # from the explicit local plugin below.
        setting_sources=[],
        skills="all",
        plugins=[{"type": "local", "path": str(plugin_root)}],
        mcp_servers=load_mcp_servers(),
        strict_mcp_config=True,
        # Skill tool is auto-added when skills is set; Read lets the model pull
        # linked reference files from a skill on demand. Deliberately NOT put
        # in allowed_tools: a bare (no-parens) allowed_tools entry auto-approves
        # the whole tool, shadowing can_use_tool below.
        can_use_tool=_make_can_use_tool(session_id),
        include_partial_messages=True,
        env=_sdk_env(),
    )

    client = ClaudeSDKClient(options=options)
    await client.connect()
    return client


def _extract_stream_text(event: dict) -> str | None:
    """Pull text delta content from a raw Anthropic stream event dict."""
    if event.get("type") != "content_block_delta":
        return None
    delta = event.get("delta") or {}
    if delta.get("type") == "text_delta":
        return delta.get("text") or None
    return None


def _tool_display(block: ToolUseBlock) -> str:
    name = block.name
    tool_input = block.input if isinstance(block.input, dict) else {}
    if name in ("execute_tcl", "_execute_tcl") and "command" in tool_input:
        return f"{name} (Tcl: {tool_input['command']})"
    # MCP tools often arrive as mcp__server__tool
    if "execute_tcl" in name and isinstance(tool_input, dict) and "command" in tool_input:
        return f"{name} (Tcl: {tool_input['command']})"
    if name == "Skill" and "skill" in tool_input:
        return f"Skill ({tool_input.get('skill')})"
    return name


async def _invoke_model_stream(client: ClaudeSDKClient, prompt: str, session_id: str):
    cancel_event = asyncio.Event()
    _cancel_events[session_id] = cancel_event

    # Bridge queue: the can_use_tool callback (registered per-session in
    # create_claude_sdk_agent) pushes "permission_request" events into this
    # queue so they interleave correctly with the SDK's own message stream
    # regardless of which asyncio task the SDK invokes the callback from.
    queue: asyncio.Queue = asyncio.Queue()
    pb.register_stream_queue(session_id, queue)

    async def _run() -> None:
        saw_text_delta = False
        try:
            await client.query(prompt, session_id=session_id)

            async for message in client.receive_response():
                if cancel_event.is_set():
                    try:
                        await client.interrupt()
                    except Exception as exc:
                        print(f"[claude-sdk] interrupt() failed: {exc}", flush=True)
                    await queue.put({"type": "interrupted", "content": ""})
                    return

                if isinstance(message, StreamEvent):
                    text = _extract_stream_text(message.event)
                    if text:
                        saw_text_delta = True
                        await queue.put({"type": "text", "content": text})
                    continue

                if isinstance(message, AssistantMessage):
                    for block in message.content:
                        if isinstance(block, ToolUseBlock):
                            await queue.put({"type": "tool_call", "content": _tool_display(block)})
                        elif isinstance(block, TextBlock) and not saw_text_delta and block.text:
                            # Fallback when partial stream events are unavailable.
                            await queue.put({"type": "text", "content": block.text})
                    continue

                if isinstance(message, ResultMessage):
                    if message.is_error:
                        await queue.put({
                            "type": "error",
                            "content": message.result or message.subtype or "SDK error",
                        })
                    return
        except Exception as e:
            await queue.put({"type": "error", "content": str(e)})
        finally:
            await queue.put(None)  # sentinel — signals the generator to stop

    task = asyncio.create_task(_run())
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        pb.unregister_stream_queue(session_id, queue)
        _cancel_events.pop(session_id, None)
        if not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass


async def _invoke_model(client: ClaudeSDKClient, prompt: str, session_id: str) -> str:
    parts: list[str] = []
    async for event in _invoke_model_stream(client, prompt, session_id):
        if event["type"] == "text":
            parts.append(event["content"])
        elif event["type"] == "error":
            raise RuntimeError(event["content"])
    return "".join(parts)



async def invoke_claude_sdk_model_stream(agent, prompt: str, session_id: str):
    async for token in _invoke_model_stream(agent, prompt, session_id):
        yield token


async def invoke_claude_sdk_model_websocket(
    websocket: WebSocket, agent, prompt: str, session_id: str
):
    result = await _invoke_model(agent, prompt, session_id)
    await websocket.send_json({"type": "text", "content": result})


async def main():
    client = await create_claude_sdk_agent()
    session_id = "cli-session"
    print("Claude Agent SDK with progressive skills. Type 'exit' to quit.")
    try:
        while True:
            prompt = input("You: ").strip()
            if not prompt:
                continue
            if prompt.lower() in {"exit", "quit"}:
                break
            print("Assistant: ", end="", flush=True)
            async for event in invoke_claude_sdk_model_stream(client, prompt, session_id):
                if event["type"] == "text":
                    print(event["content"], end="", flush=True)
                elif event["type"] == "tool_call":
                    print(f"\n[calling tool: {event['content']}]", flush=True)
                elif event["type"] == "error":
                    print(f"\n[error: {event['content']}]", flush=True)
            print()
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
