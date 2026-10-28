"""Cursor Python SDK route with one local agent per GUI session.

Mirrors the Copilot / Claude / Codex SDK agents: a long-lived async agent,
streamed text and tool activity, and follow-ups on the same conversation.
The SDK has no programmatic permission callback, so tool calls are reported
to the UI as they run. Visualizer MCP servers are passed inline from
``<workspace>/.cursor/mcp.json``.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import WebSocket

from .. import config
from .. import custom_agents
from .. import permission_bridge as pb
from .ask_cursor_cli_persistent import (
    cursor_sdk_mcp_servers,
    ensure_cursor_plugin,
    prepare_cursor_prompt,
    resolve_cursor_model,
)
from ..stream_utils import send_text_stream_over_websocket
from ..tool_events import extract_tool_output, tool_call_event, tool_result_event

_PROMPT_TIMEOUT_SECONDS = 1800.0

# One bridge per event loop. Agents share it; the last close shuts it down.
_bridge_lock = asyncio.Lock()
_bridge_cm: Any = None
_bridge_client: Any = None
_bridge_users = 0

# session_id -> {"agent", "queue", "task", "done"} while a permission decision
# is pending. The current SDK has no pre-tool callback, so this is only used
# if a turn explicitly suspends through permission_bridge.
_suspended_cursor_sdk_streams: dict[str, dict[str, Any]] = {}


def _sdk():
    from cursor_sdk import (
        AgentOptions,
        AsyncClient,
        CursorAgentError,
        LocalAgentOptions,
        SendOptions,
    )

    return AgentOptions, AsyncClient, CursorAgentError, LocalAgentOptions, SendOptions


async def _acquire_bridge():
    """Start the shared async SDK bridge, or reuse the one already running."""
    global _bridge_cm, _bridge_client, _bridge_users
    async with _bridge_lock:
        if _bridge_client is None:
            _, AsyncClient, _, _, _ = _sdk()
            workspace = config.get_workspace_cwd()
            launched = AsyncClient.launch_bridge(workspace=workspace)
            if asyncio.iscoroutine(launched):
                launched = await launched
            _bridge_cm = launched
            entered = await launched.__aenter__()
            _bridge_client = entered if entered is not None else launched
            print(f"[cursor-sdk] bridge started workspace={workspace}", flush=True)
        _bridge_users += 1
        return _bridge_client


async def _release_bridge() -> None:
    global _bridge_cm, _bridge_client, _bridge_users
    async with _bridge_lock:
        _bridge_users = max(0, _bridge_users - 1)
        if _bridge_users > 0 or _bridge_cm is None:
            return
        bridge = _bridge_cm
        _bridge_cm = None
        _bridge_client = None
        with suppress(Exception):
            await bridge.__aexit__(None, None, None)
        print("[cursor-sdk] bridge closed", flush=True)


def _setting_sources() -> list[str]:
    raw = os.environ.get("CURSOR_SDK_SETTING_SOURCES", "").strip()
    if not raw:
        return []
    if raw.lower() == "all":
        return ["all"]
    return [part.strip() for part in raw.split(",") if part.strip()]


def _run_failure_text(result: Any, run: Any) -> str:
    for value in (
        getattr(result, "error_message", None),
        getattr(result, "result", None),
        getattr(run, "id", None),
    ):
        if isinstance(value, str) and value.strip():
            return value
    return "Cursor SDK run failed"


def _message_type(message: Any) -> str:
    if isinstance(message, dict):
        return str(message.get("type") or "")
    return str(getattr(message, "type", "") or "")


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _cleanup_suspended_cursor_sdk_stream(session_id: str) -> None:
    state = _suspended_cursor_sdk_streams.pop(session_id, None)
    if state is None:
        return
    queue = state.get("queue")
    if queue is not None:
        pb.unregister_stream_queue(session_id, queue)
    agent: PersistentCursorSdkAgent | None = state.get("agent")
    if agent is not None and agent._prompt_lock.locked():
        agent._prompt_lock.release()


class PersistentCursorSdkAgent:
    """Owns one async Cursor agent and its bridge reference."""

    def __init__(
        self,
        agent: Any,
        *,
        gui_session_id: str,
        custom_agent: custom_agents.CustomAgentProfile | None = None,
        agent_cm: Any = None,
    ) -> None:
        self.agent = agent
        self.gui_session_id = gui_session_id
        self.custom_agent = custom_agent
        self._agent_cm = agent_cm if agent_cm is not None else agent
        self._closed = False
        self._bridge_held = True
        self._prompt_lock = asyncio.Lock()
        self._cancel_event = asyncio.Event()
        self._active_run: Any = None
        self._turn_count = 0
        self._seen_tool_ids: set[str] = set()

    @property
    def running(self) -> bool:
        return not self._closed

    @property
    def agent_id(self) -> str | None:
        return _field(self.agent, "agent_id") or _field(self.agent, "id")

    def _prepare_prompt(self, prompt: str) -> str:
        self._turn_count += 1
        return prepare_cursor_prompt(
            prompt,
            turn_index=self._turn_count,
            custom_agent=self.custom_agent,
        )

    async def stream_prompt(self, prompt: str):
        if self._closed:
            raise RuntimeError("Cursor SDK session is closed")
        _cleanup_suspended_cursor_sdk_stream(self.gui_session_id)
        await self._prompt_lock.acquire()
        self._cancel_event.clear()
        self._seen_tool_ids.clear()
        queue: asyncio.Queue = asyncio.Queue()
        pb.register_stream_queue(self.gui_session_id, queue)
        loop = asyncio.get_running_loop()
        done: asyncio.Future = loop.create_future()
        task = asyncio.create_task(self._produce(prompt, queue, done))
        suspended = False
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if isinstance(item, dict) and item.get("type") == "_stream_end":
                    suspended = True
                    _suspended_cursor_sdk_streams[self.gui_session_id] = {
                        "agent": self,
                        "queue": queue,
                        "task": task,
                        "done": done,
                    }
                    print(
                        "[cursor-sdk] stream suspended for permission approval "
                        f"(session {self.gui_session_id})",
                        flush=True,
                    )
                    return
                yield item
            if not done.done():
                await done
        finally:
            if not suspended:
                pb.unregister_stream_queue(self.gui_session_id, queue)
                if not task.done():
                    await self.cancel()
                    task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await task
                if self._prompt_lock.locked():
                    self._prompt_lock.release()

    async def _produce(
        self, prompt: str, queue: asyncio.Queue, done: asyncio.Future
    ) -> None:
        _, _, CursorAgentError, _, SendOptions = _sdk()
        saw_text = False
        saw_reasoning = False
        saw_error = False

        async def on_delta(update: Any) -> None:
            nonlocal saw_text, saw_reasoning
            kind = _message_type(update)
            text = _field(update, "text") or _field(update, "delta") or ""
            if not isinstance(text, str) or not text:
                return
            if kind == "text-delta":
                saw_text = True
                await queue.put({"type": "text", "content": text})
            elif kind == "thinking-delta":
                saw_reasoning = True
                await queue.put({"type": "reasoning", "content": text})

        try:
            prepared = self._prepare_prompt(prompt)
            try:
                async with asyncio.timeout(_PROMPT_TIMEOUT_SECONDS):
                    run = await self.agent.send(
                        prepared, SendOptions(on_delta=on_delta)
                    )
                    self._active_run = run
                    print(
                        f"[cursor-sdk] run={getattr(run, 'id', '?')} "
                        f"agent={self.agent_id or '?'}",
                        flush=True,
                    )
                    async for message in run.messages():
                        if self._cancel_event.is_set():
                            await self._cancel_run(run)
                            await queue.put({"type": "interrupted", "content": ""})
                            return
                        for event in self._map_message(
                            message,
                            saw_text=saw_text,
                            saw_reasoning=saw_reasoning,
                        ):
                            if event.get("type") == "error":
                                saw_error = True
                            await queue.put(event)
                    result = await run.wait()
                    status = getattr(result, "status", None)
                    if status == "error" and not saw_error:
                        await queue.put(
                            {
                                "type": "error",
                                "content": _run_failure_text(result, run),
                            }
                        )
                    elif status == "cancelled" and not self._cancel_event.is_set():
                        await queue.put({"type": "interrupted", "content": ""})
                    elif status not in {None, "finished", "cancelled"}:
                        await queue.put(
                            {
                                "type": "error",
                                "content": _run_failure_text(result, run)
                                or f"Cursor SDK run ended with status {status}",
                            }
                        )
            except TimeoutError:
                await queue.put(
                    {
                        "type": "error",
                        "content": "Cursor SDK timed out waiting for the turn to finish",
                    }
                )
            except CursorAgentError as exc:
                retryable = getattr(exc, "is_retryable", None)
                await queue.put(
                    {
                        "type": "error",
                        "content": (
                            f"{exc}"
                            if retryable is None
                            else f"{exc} (retryable={retryable})"
                        ),
                    }
                )
        except Exception as exc:
            await queue.put({"type": "error", "content": str(exc)})
        finally:
            self._active_run = None
            await queue.put(None)
            if not done.done():
                done.set_result(None)

    def _map_message(
        self, message: Any, *, saw_text: bool, saw_reasoning: bool
    ) -> list[dict[str, Any]]:
        kind = _message_type(message)
        if kind == "assistant" and not saw_text:
            content = _field(_field(message, "message"), "content") or []
            events: list[dict[str, Any]] = []
            for block in content:
                if _message_type(block) == "text":
                    text = _field(block, "text") or ""
                    if isinstance(text, str) and text:
                        events.append({"type": "text", "content": text})
            return events
        if kind == "thinking" and not saw_reasoning:
            text = _field(message, "text") or ""
            if isinstance(text, str) and text:
                return [{"type": "reasoning", "content": text}]
            return []
        if kind == "tool_call":
            return self._map_tool_message(message)
        if kind == "error":
            text = _field(message, "message") or _field(message, "text") or "Cursor SDK error"
            return [{"type": "error", "content": str(text)}]
        return []

    def _map_tool_message(self, message: Any) -> list[dict[str, Any]]:
        call_id = str(_field(message, "call_id") or _field(message, "tool_call_id") or "")
        name = str(_field(message, "name") or "tool")
        if not call_id:
            call_id = f"cursor_sdk_{name}_{len(self._seen_tool_ids)}"
        status = str(_field(message, "status") or "")
        arguments = _field(message, "args")
        if arguments is None:
            arguments = _field(message, "arguments") or {}
        title = name
        if isinstance(arguments, dict):
            path = arguments.get("path") or arguments.get("target_file")
            command = arguments.get("command")
            if isinstance(command, str) and command:
                title = f"{name} ({command})"
            elif isinstance(path, str) and path:
                title = f"{name} ({path})"
        started = tool_call_event(
            tool_call_id=call_id,
            name=name,
            title=title,
            arguments=arguments,
        )
        if status in {"completed", "error", "failed"}:
            result = _field(message, "result")
            failure = result if status in {"error", "failed"} else None
            if isinstance(result, dict) and result.get("error") not in (None, "", False):
                failure = result.get("error")
            events: list[dict[str, Any]] = []
            if call_id not in self._seen_tool_ids:
                events.append(started)
            self._seen_tool_ids.add(call_id)
            events.append(
                tool_result_event(
                    tool_call_id=call_id,
                    output=extract_tool_output(result),
                    error=failure,
                )
            )
            return events
        if call_id in self._seen_tool_ids:
            return []
        self._seen_tool_ids.add(call_id)
        return [started]

    async def _cancel_run(self, run: Any) -> None:
        status = getattr(run, "status", None)
        if status not in {None, "running"}:
            return
        supports = getattr(run, "supports", None)
        if callable(supports) and not supports("cancel"):
            return
        with suppress(Exception):
            await run.cancel()

    async def cancel(self) -> None:
        self._cancel_event.set()
        run = self._active_run
        if run is not None:
            print(
                f"[cursor-sdk] interrupt requested for session {self.gui_session_id!r}",
                flush=True,
            )
            await self._cancel_run(run)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self.cancel()
        exit_agent = getattr(self._agent_cm, "__aexit__", None)
        if callable(exit_agent):
            with suppress(Exception):
                await exit_agent(None, None, None)
        else:
            closer = getattr(self.agent, "close", None) or getattr(self.agent, "aclose", None)
            if callable(closer):
                with suppress(Exception):
                    await closer()
        if self._bridge_held:
            self._bridge_held = False
            await _release_bridge()


async def _resume_cursor_sdk_stream(session_id: str):
    state = _suspended_cursor_sdk_streams.pop(session_id, None)
    if state is None:
        raise RuntimeError(f"No suspended stream found for session {session_id}")
    queue: asyncio.Queue = state["queue"]
    task: asyncio.Task = state["task"]
    done: asyncio.Future = state["done"]
    agent: PersistentCursorSdkAgent = state["agent"]
    suspended = False
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            if isinstance(item, dict) and item.get("type") == "_stream_end":
                suspended = True
                _suspended_cursor_sdk_streams[session_id] = state
                return
            yield item
        if not done.done():
            await done
    finally:
        if not suspended:
            pb.unregister_stream_queue(session_id, queue)
            if not task.done():
                await agent.cancel()
                task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await task
            if agent._prompt_lock.locked():
                agent._prompt_lock.release()


def _local_options(LocalAgentOptions: Any, plugin_root: Path | None) -> Any:
    workspace = config.get_workspace_cwd()
    kwargs: dict[str, Any] = {"cwd": workspace}
    if plugin_root is not None:
        kwargs["dirs"] = [str(plugin_root)]
    sources = _setting_sources()
    if sources:
        kwargs["setting_sources"] = sources
    if _env_flag_auto_review():
        kwargs["auto_review"] = True
    return LocalAgentOptions(**kwargs)


def _env_flag_auto_review() -> bool:
    raw = os.environ.get("CURSOR_SDK_AUTO_REVIEW", "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _cursor_api_key() -> str:
    """Read CURSOR_API_KEY from the process env, the package .env, or the design .env.

    The SDK rejects Agent.create when this is empty. load_dotenv does not
    override a key that is already set.
    """
    load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
    load_dotenv(dotenv_path=Path(config.get_workspace_cwd()) / ".env")
    return os.environ.get("CURSOR_API_KEY", "").strip()


async def create_cursor_sdk_agent(
    session_id: str = "default",
    custom_agent: custom_agents.CustomAgentProfile | None = None,
) -> PersistentCursorSdkAgent:
    selected_agent = (
        custom_agent
        if custom_agent is not None
        else custom_agents.resolve_cursor_custom_agent()
    )
    AgentOptions, _, _, LocalAgentOptions, _ = _sdk()
    model = resolve_cursor_model(
        selected_agent, ("CURSOR_SDK_MODEL", "CURSOR_MODEL")
    )
    workspace = Path(config.get_workspace_cwd())
    plugin_root = ensure_cursor_plugin(selected_agent)
    mcp_servers = cursor_sdk_mcp_servers(selected_agent)
    skills_dirs = [path for path in config.get_cursor_skills_dirs() if path.is_dir()]
    api_key = _cursor_api_key()
    print(
        f"[cursor-sdk] cwd={workspace}; model={model}; plugin={plugin_root or '(none)'}; "
        f"skills={sum(config.count_skill_packages(path) for path in skills_dirs)} from "
        f"{', '.join(str(path) for path in skills_dirs) or '(none)'}; MCP="
        f"{', '.join(str(path) for path in config.get_cursor_mcp_config_files())}; "
        f"custom_agent={selected_agent.slug if selected_agent else 'none'}; "
        f"api_key={'set' if api_key else 'missing'}",
        flush=True,
    )
    if not api_key:
        raise RuntimeError(
            "Cursor SDK agent requires CURSOR_API_KEY. Set it in the environment "
            "or in the design directory .env, then start the server again."
        )

    options = AgentOptions(
        model=model,
        api_key=api_key or None,
        name=f"visualizer-{session_id}",
        local=_local_options(LocalAgentOptions, plugin_root),
        mcp_servers=mcp_servers or None,
        tools=(
            list(selected_agent.tools)
            if selected_agent is not None and selected_agent.tools is not None
            else None
        ),
    )

    client = await _acquire_bridge()
    agent_cm = None
    entered = False
    try:
        created = client.agents.create(options)
        if asyncio.iscoroutine(created):
            created = await created
        agent_cm = created
        enter = getattr(created, "__aenter__", None)
        agent = created
        if callable(enter):
            entered_agent = await enter()
            entered = True
            if entered_agent is not None:
                agent = entered_agent
        return PersistentCursorSdkAgent(
            agent,
            gui_session_id=session_id,
            custom_agent=selected_agent,
            agent_cm=agent_cm,
        )
    except BaseException:
        if entered and agent_cm is not None:
            exit_agent = getattr(agent_cm, "__aexit__", None)
            if callable(exit_agent):
                with suppress(Exception):
                    await exit_agent(None, None, None)
        await _release_bridge()
        raise


async def invoke_cursor_sdk_model_stream(agent: PersistentCursorSdkAgent, prompt: str, session_id: str):
    del session_id
    async for event in agent.stream_prompt(prompt):
        yield event


async def invoke_cursor_sdk_resume_stream(session_id: str):
    async for event in _resume_cursor_sdk_stream(session_id):
        yield event


async def invoke_cursor_sdk_model_websocket(
    websocket: WebSocket,
    agent: PersistentCursorSdkAgent,
    prompt: str,
    session_id: str,
) -> None:
    del session_id
    await send_text_stream_over_websocket(websocket, agent.stream_prompt(prompt))


async def cancel_cursor_sdk_stream(agent: PersistentCursorSdkAgent) -> None:
    await agent.cancel()


def resolve_cursor_sdk_permission(
    session_id: str,
    request_id: str,
    action: str,
    feedback: str | None = None,
    answers: dict[str, Any] | None = None,
) -> bool:
    return pb.resolve_permission(
        session_id, request_id, action, feedback, answers=answers
    )
