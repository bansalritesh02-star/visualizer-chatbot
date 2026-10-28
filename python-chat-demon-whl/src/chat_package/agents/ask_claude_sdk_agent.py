"""Claude Agent SDK route with native progressive skill loading.

Uses ClaudeSDKClient (similar role to CopilotClient) so skills are discovered
from the filesystem and loaded on demand via the Skill tool, instead of being
concatenated into every request's system prompt.
"""

from __future__ import annotations

import asyncio
import os
import shutil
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
    ThinkingBlock,
    ToolPermissionContext,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from claude_agent_sdk.types import StreamEvent

from .. import permission_bridge as pb
from .. import config
from .. import custom_agents
from ..tool_events import extract_tool_output, tool_call_event, tool_result_event

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

MODEL = os.getenv("CLAUDE_SDK_MODEL", os.getenv("CLAUDE_MODEL", config.DEFAULT_CLAUDE_MODEL))

# Thin local plugin wrapper so Claude Agent SDK can discover those skills
# under the required <plugin>/skills/<name>/SKILL.md layout.
_PLUGIN_DIR_NAME = ".claude_skills_plugin"

SYSTEM_PROMPT = (
    "You are Claude, an AI assistant made by Anthropic, acting as the Visualizer assistant. "
    "You have access to MCP tools that let you interact with the Questa/ModelSim Visualizer "
    "waveform viewer. Use those tools to help users inspect signals, waveforms, design "
    "hierarchy, and run Tcl commands in the Visualizer. "
    "Use Skills when you need detailed Tcl command reference or window-specific workflows."
)

# Per-session cancel events for interrupt support.
_cancel_events: dict[str, asyncio.Event] = {}


def _ensure_skills_plugin(
    plugin_root: Path | None = None,
    skills_dirs: list[Path] | Path | None = None,
) -> Path:
    """Create a plugin exposing all configured Claude skill trees."""
    if skills_dirs is None:
        targets = config.get_claude_skills_dirs()
    elif isinstance(skills_dirs, Path):
        targets = [skills_dirs]
    else:
        targets = skills_dirs
    targets = [path.resolve() for path in targets if path.is_dir()]
    if not targets:
        raise FileNotFoundError("No Claude skill directories were found")

    if plugin_root is None:
        plugin_root = config.get_plugin_root(_PLUGIN_DIR_NAME)
    plugin_root.mkdir(parents=True, exist_ok=True)
    skills_link = plugin_root / "skills"
    if skills_link.is_symlink() or skills_link.exists():
        if skills_link.is_symlink() or skills_link.is_file():
            skills_link.unlink()
        else:
            shutil.rmtree(skills_link)

    if len(targets) == 1:
        skills_link.symlink_to(targets[0], target_is_directory=True)
    else:
        skills_link.mkdir()
        for source in targets:
            for package in sorted(source.iterdir()):
                if not package.is_dir() or not (package / "SKILL.md").is_file():
                    continue
                destination = skills_link / package.name
                if destination.is_symlink():
                    destination.unlink()
                destination.symlink_to(package.resolve(), target_is_directory=True)

    manifest_dir = plugin_root / ".claude-plugin"
    manifest_dir.mkdir(exist_ok=True)
    manifest = manifest_dir / "plugin.json"
    if not manifest.exists():
        manifest.write_text(
            '{\n  "name": "visualizer-skills",\n  "description": '
            '"Questa Visualizer Tcl command skills"\n}\n',
            encoding="utf-8",
        )
    return plugin_root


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
        value = os.environ.get(key)
        if value is not None:
            env[key] = value
    return env


def _make_can_use_tool(session_id: str):
    """Build a can_use_tool callback that asks the connected front-end for
    approval via the shared permission_bridge instead of auto-approving.
    """

    async def _can_use_tool(
        tool_name: str, tool_input: dict, context: ToolPermissionContext
    ) -> PermissionResultAllow | PermissionResultDeny:
        # Visualizer MCP tools (mcp__questa_visualizer_service__*) are scoped
        # to the running Visualizer app, not arbitrary shell/file access, so
        # they're exempt from the interactive prompt - see
        # permission_bridge.EXEMPT_MCP_SERVERS. Deliberately no server_name
        # override here: only tools whose name matches the mcp__<server>__
        # convention should be exempted, not every tool.
        if pb.is_exempt_tool(tool_name):
            return PermissionResultAllow()

        if tool_name == "AskUserQuestion":
            questions = tool_input.get("questions")
            if not isinstance(questions, list):
                questions = []
            decision = await pb.request_permission(
                session_id,
                {
                    "kind": "ask_user_question",
                    "tool_name": tool_name,
                    "tool_input": tool_input,
                    "questions": questions,
                    "intention": "Claude needs your input to continue",
                },
            )
            if not pb.is_approved(decision):
                return PermissionResultDeny(
                    message=decision.get("feedback")
                    or "User dismissed the question."
                )
            answers = decision.get("answers")
            if not isinstance(answers, dict):
                answers = {}
            return PermissionResultAllow(
                updated_input={
                    "questions": questions,
                    "answers": answers,
                }
            )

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
            return PermissionResultAllow(updated_input=tool_input)
        return PermissionResultDeny(message=decision.get("feedback") or "User denied the request.")

    return _can_use_tool


async def create_claude_sdk_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> ClaudeSDKClient:
    """Create a ClaudeSDKClient session with MCP + progressive skills."""
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_claude_custom_agent()
    )
    skills_dirs = config.get_claude_skills_dirs()
    plugin_root = _ensure_skills_plugin(skills_dirs=skills_dirs)
    workspace = Path(config.get_workspace_cwd())
    extra_dirs: list[str | Path] = []
    for skills_dir in skills_dirs:
        if not skills_dir.is_dir():
            continue
        try:
            skills_dir.resolve().relative_to(workspace.resolve())
        except ValueError:
            extra_dirs.append(skills_dir.resolve())
    print(
        f"[claude-sdk] cwd={workspace}; skills plugin={plugin_root}; sources="
        f"{', '.join(str(path) for path in skills_dirs)}; MCP="
        f"{', '.join(str(path) for path in config.get_claude_mcp_config_files())}; "
        f"custom_agent={selected_agent.slug if selected_agent else 'none'}",
        flush=True,
    )

    model = selected_agent.model if selected_agent and selected_agent.model else MODEL
    system_prompt = custom_agents.build_claude_system_prompt(
        SYSTEM_PROMPT, selected_agent
    )
    mcp_servers = custom_agents.merge_agent_mcp_servers(
        config.load_claude_mcp_servers(), selected_agent
    )
    options = ClaudeAgentOptions(
        model=model,
        system_prompt=system_prompt,
        cwd=str(workspace),
        add_dirs=extra_dirs,
        # Avoid pulling unrelated user/project Claude Code settings; skills come
        # from the explicit local plugin below.
        setting_sources=[],
        skills="all",
        plugins=[{"type": "local", "path": str(plugin_root)}],
        mcp_servers=mcp_servers,
        strict_mcp_config=True,
        # Skill tool is auto-added when skills is set; Read lets the model pull
        # linked reference files from a skill on demand. Deliberately NOT put
        # in allowed_tools: a bare (no-parens) allowed_tools entry auto-approves
        # the whole tool, shadowing can_use_tool below.
        can_use_tool=_make_can_use_tool(session_id),
        include_partial_messages=True,
        # Newer models omit thinking text unless display is summarized; without
        # this the UI never receives a Reasoning block even when the model thinks.
        thinking={"type": "adaptive", "display": "summarized"},
        env=_sdk_env(),
        tools=(
            selected_agent.tools
            if selected_agent is not None and selected_agent.tools is not None
            else None
        ),
    )

    client = ClaudeSDKClient(options=options)
    await client.connect()
    return client


def _extract_stream_content(event: dict) -> tuple[str, str] | None:
    """Pull assistant text or thinking deltas from a raw Anthropic stream event.

    Matches Claude CLI persistent: text_delta -> text, thinking_delta -> reasoning.
    """
    if not isinstance(event, dict) or event.get("type") != "content_block_delta":
        return None
    delta = event.get("delta") or {}
    if not isinstance(delta, dict):
        return None
    delta_type = delta.get("type")
    if delta_type == "text_delta":
        text = delta.get("text") or ""
        return ("text", text) if text else None
    if delta_type == "thinking_delta":
        thinking = delta.get("thinking") or ""
        return ("reasoning", thinking) if thinking else None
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


# session_id -> {"queue", "task"} for a turn that was suspended (see
# permission_bridge's "_stream_end" sentinel) while a permission decision was
# pending. Resumed via invoke_claude_sdk_resume_stream.
_suspended_claude_sdk_streams: dict[str, dict] = {}


def _cleanup_suspended_claude_sdk_stream(session_id: str) -> None:
    """Clean up any stale suspended stream state for a session."""
    state = _suspended_claude_sdk_streams.pop(session_id, None)
    if state is None:
        return
    queue = state.get("queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)


async def _invoke_model_stream(client: ClaudeSDKClient, prompt: str, session_id: str):
    _cleanup_suspended_claude_sdk_stream(session_id)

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
        saw_reasoning_delta = False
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
                    extracted = _extract_stream_content(message.event)
                    if extracted:
                        kind, content = extracted
                        if kind == "text":
                            saw_text_delta = True
                        else:
                            saw_reasoning_delta = True
                        await queue.put({"type": kind, "content": content})
                    continue

                if isinstance(message, AssistantMessage):
                    for block in message.content:
                        if isinstance(block, ToolUseBlock):
                            await queue.put(
                                tool_call_event(
                                    tool_call_id=str(block.id),
                                    name=str(block.name),
                                    title=_tool_display(block),
                                    arguments=block.input,
                                )
                            )
                        elif isinstance(block, ThinkingBlock) and not saw_reasoning_delta and block.thinking:
                            # Fallback when partial stream events are unavailable.
                            await queue.put({"type": "reasoning", "content": block.thinking})
                        elif isinstance(block, TextBlock) and not saw_text_delta and block.text:
                            # Fallback when partial stream events are unavailable.
                            await queue.put({"type": "text", "content": block.text})
                    continue

                if isinstance(message, UserMessage) and isinstance(message.content, list):
                    for block in message.content:
                        if isinstance(block, ToolResultBlock):
                            output = extract_tool_output(
                                block.content,
                                getattr(message, "tool_use_result", None),
                            )
                            await queue.put(
                                tool_result_event(
                                    tool_call_id=str(block.tool_use_id),
                                    output=output,
                                    error=output if block.is_error else None,
                                )
                            )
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
    suspended = False
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            if item.get("type") == "_stream_end":
                suspended = True
                _suspended_claude_sdk_streams[session_id] = {
                    "queue": queue,
                    "task": task,
                }
                print(
                    f"[claude-sdk] stream suspended for permission approval "
                    f"(session {session_id})",
                    flush=True,
                )
                return
            yield item
    finally:
        if not suspended:
            pb.unregister_stream_queue(session_id, queue)
            _cancel_events.pop(session_id, None)
            if not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass


async def _resume_model_stream(session_id: str):
    """Resume yielding events after a permission decision for the given session."""
    state = _suspended_claude_sdk_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")

    queue: asyncio.Queue = state["queue"]
    task: asyncio.Task = state["task"]
    suspended = False
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            if item.get("type") == "_stream_end":
                suspended = True
                _suspended_claude_sdk_streams[session_id] = state
                return
            yield item
    finally:
        if not suspended:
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


async def invoke_claude_sdk_resume_stream(session_id: str):
    async for token in _resume_model_stream(session_id):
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
