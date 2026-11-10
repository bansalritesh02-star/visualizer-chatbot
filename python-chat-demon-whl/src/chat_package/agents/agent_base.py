"""Unified session state and streaming base class for all agent backends.

``AgentSession`` holds the per-session bookkeeping that every agent needs.
``StreamingAgentBase`` provides the queue-based streaming lifecycle
(stream_prompt / resume_stream / suspend on permission) so that each
concrete agent only has to implement ``_run_turn()``.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import time
from abc import ABC, abstractmethod
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from .. import config
from .. import permission_bridge as pb
from ..tool_events import tool_call_event, tool_result_event

logger = logging.getLogger(__name__)


def clear_agent_log_root() -> None:
    log_root = Path(config.get_workspace_cwd()) / "agent-logs"
    try:
        if log_root.exists():
            shutil.rmtree(log_root)
    except OSError:
        logger.exception("Failed to clear agent log root")


@asynccontextmanager
async def agent_log_lifespan(_app: Any):
    clear_agent_log_root()
    yield


@dataclass
class AgentSession:
    """Pure session state shared by every agent type."""

    gui_session_id: str
    lm_type: str
    custom_agent: Any | None = None
    created_at: float = field(default_factory=time.monotonic)
    _closed: bool = field(default=False, repr=False)
    _prompt_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def running(self) -> bool:
        return not self._closed

    def mark_closed(self) -> bool:
        if self._closed:
            return False
        self._closed = True
        return True


class StreamingAgentBase(ABC):
    """Abstract base for every agent that streams events to the frontend.

    Concrete subclasses must implement ``_run_turn``, ``cancel``, and
    ``close``.  Everything else — queue creation, permission-bridge
    registration, suspend/resume, drain loop — is handled here.
    """

    _suspended: ClassVar[dict[str, dict]] = {}
    console_stream_logging: ClassVar[bool] = False

    def __init__(self, session: AgentSession) -> None:
        self.session = session
        self._event_queue: asyncio.Queue | None = None
        self._stream_log_section: str | None = None
        agent_name = self._safe_log_component(session.lm_type)
        session_id = self._safe_log_component(session.gui_session_id)
        self._log_prefix = f"[{session.lm_type}]"
        log_root = Path(config.get_workspace_cwd()) / "agent-logs"
        self._log_dir = log_root / f"{agent_name}-{session_id}"
        self._conversation_log_path = self._log_dir / "conversation.log"

    @staticmethod
    def _safe_log_component(value: str) -> str:
        component = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._-")
        return component[:100] or "unknown"

    def _write_file_log(self, path: Path, content: str) -> None:
        if not content:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as log_file:
                log_file.write(content)
        except OSError:
            logger.exception("Failed to write agent log to %s", path.name)

    def _write_conversation_log(self, content: str) -> None:
        self._write_file_log(self._conversation_log_path, content)

    def _write_init_log(self, content: str) -> None:
        if not content:
            return
        self._write_file_log(
            self._log_dir / "init.log",
            f"{self._log_prefix} {content}",
        )

    # -- Delegated properties --------------------------------------------------

    @property
    def gui_session_id(self) -> str:
        return self.session.gui_session_id

    @property
    def running(self) -> bool:
        return self.session.running

    @property
    def custom_agent(self) -> Any | None:
        return self.session.custom_agent

    def _log_prompt(self, prompt: str) -> None:
        self._stream_log_section = None
        self._write_conversation_log(
            f"\n[{self.session.lm_type}] [User]: {prompt}\n"
        )
        if self.console_stream_logging:
            print(
                f"\n\033[33m[{self.session.lm_type}] [User]:\033[0m {prompt}",
                flush=True,
            )

    def _end_log_line(self) -> None:
        if self._stream_log_section is None:
            return
        self._write_conversation_log("\n")
        if self.console_stream_logging:
            print(flush=True)
        self._stream_log_section = None

    def _log_text(self, content: str) -> None:
        if not content:
            return
        if self._stream_log_section == "reasoning":
            self._end_log_line()
        if self._stream_log_section != "assistant":
            self._write_conversation_log(f"[{self.session.lm_type}] [Assistant]: ")
            self._stream_log_section = "assistant"
            if self.console_stream_logging:
                print(
                    f"\033[33m[{self.session.lm_type}] [Assistant]:\033[0m ",
                    end="",
                    flush=True,
                )
        self._write_conversation_log(content)
        if self.console_stream_logging:
            print(content, end="", flush=True)

    def _log_reasoning(self, content: str) -> None:
        if not content:
            return
        if self._stream_log_section == "assistant":
            self._end_log_line()
        if self._stream_log_section != "reasoning":
            self._write_conversation_log(f"[{self.session.lm_type}] [Reasoning]: ")
            self._stream_log_section = "reasoning"
            if self.console_stream_logging:
                print(
                    f"\033[33m[{self.session.lm_type}] [Reasoning]:\033[0m ",
                    end="",
                    flush=True,
                )
        self._write_conversation_log(content)
        if self.console_stream_logging:
            print(content, end="", flush=True)

    # -- Emit helpers ----------------------------------------------------------

    def emit_text(self, content: str) -> None:
        self._log_text(content)
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "text", "content": content})

    def emit_reasoning(self, content: str) -> None:
        self._log_reasoning(content)
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "reasoning", "content": content})

    def emit_tool_call(
        self,
        *,
        tool_call_id: str,
        name: str,
        title: str | None = None,
        arguments: Any | None = None,
        status: str = "running",
    ) -> None:
        self._end_log_line()
        self._write_conversation_log(
            f"[{self.session.lm_type}] [Tool call]: {title or name}\n"
        )
        if self.console_stream_logging:
            print(
                f"\033[33m[{self.session.lm_type}] [Tool call]:\033[0m {title or name}",
                flush=True,
            )
        if self._event_queue is not None:
            self._event_queue.put_nowait(
                tool_call_event(
                    tool_call_id=tool_call_id,
                    name=name,
                    title=title,
                    arguments=arguments,
                    status=status,
                )
            )

    def emit_tool_result(
        self,
        *,
        tool_call_id: str,
        output: Any | None = None,
        error: Any | None = None,
        status: str | None = None,
    ) -> None:
        if status != "running":
            self._end_log_line()
            label = "Tool error" if error else "Tool result"
            detail = str(error) if error else "(received)"
            self._write_conversation_log(
                f"[{self.session.lm_type}] [{label}]: {detail}\n"
            )
            if self.console_stream_logging:
                if error:
                    print(
                        f"\033[31m[{self.session.lm_type}] [Tool error]:\033[0m {error}",
                        flush=True,
                    )
                else:
                    print(
                        f"\033[33m[{self.session.lm_type}] [Tool result]:\033[0m (received)",
                        flush=True,
                    )
        if self._event_queue is not None:
            self._event_queue.put_nowait(
                tool_result_event(
                    tool_call_id=tool_call_id,
                    output=output,
                    error=error,
                    status=status,
                )
            )

    def emit_tool_progress(self, *, tool_call_id: str, content: str) -> None:
        if self._event_queue is not None:
            self._event_queue.put_nowait(
                {
                    "type": "tool_progress",
                    "tool_call_id": tool_call_id,
                    "content": content,
                }
            )

    def emit_error(self, content: str) -> None:
        self._end_log_line()
        self._write_conversation_log(f"[{self.session.lm_type}] [Error]: {content}\n")
        if self.console_stream_logging:
            print(
                f"\033[31m[{self.session.lm_type}] [Error]:\033[0m {content}",
                flush=True,
            )
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "error", "content": content})

    def emit_interrupted(self, content: str = "") -> None:
        self._end_log_line()
        self._write_conversation_log(
            f"[{self.session.lm_type}] [Interrupted]\n"
        )
        if self.console_stream_logging:
            print(f"\033[33m[{self.session.lm_type}] [Interrupted]\033[0m", flush=True)
        if self._event_queue is not None:
            self._event_queue.put_nowait({"type": "interrupted", "content": content})

    def _dispatch_event(self, event: dict[str, Any]) -> None:
        etype = event.get("type", "")
        content = event.get("content", "")
        if etype == "text":
            self.emit_text(content)
        elif etype == "reasoning":
            self.emit_reasoning(content)
        elif etype == "interrupted":
            self.emit_interrupted(content)
        elif etype == "error":
            self.emit_error(content)
        elif etype == "tool_call":
            self.emit_tool_call(
                tool_call_id=event.get("tool_call_id", ""),
                name=event.get("name", "tool"),
                title=event.get("title"),
                arguments=event.get("arguments"),
                status=event.get("status", "running"),
            )
        elif etype == "tool_result":
            self.emit_tool_result(
                tool_call_id=event.get("tool_call_id", ""),
                output=event.get("output"),
                error=event.get("error"),
                status=event.get("status"),
            )
        elif etype == "tool_progress":
            self.emit_tool_progress(
                tool_call_id=event.get("tool_call_id", ""),
                content=content,
            )
        else:
            if self._event_queue is not None:
                self._event_queue.put_nowait(event)

    @staticmethod
    async def request_permission_for_session(
        session_id: str,
        payload: dict[str, Any],
        *,
        timeout: float = 600.0,
    ) -> dict[str, Any]:
        """Request user approval through the shared permission bridge."""
        return await pb.request_permission(session_id, payload, timeout=timeout)

    @staticmethod
    def is_permission_approved(decision: dict[str, Any]) -> bool:
        return pb.is_approved(decision)

    @staticmethod
    def is_exempt_tool(tool_name: str, server_name: str | None = None) -> bool:
        return pb.is_exempt_tool(tool_name, server_name=server_name)

    @staticmethod
    def resolve_permission_for_session(
        session_id: str,
        request_id: str,
        action: str,
        feedback: str | None = None,
        answers: dict[str, Any] | None = None,
    ) -> bool:
        return pb.resolve_permission(
            session_id, request_id, action, feedback, answers=answers
        )

    @staticmethod
    def reset_permission_bypass(session_id: str) -> None:
        pb.reset_bypass(session_id)

    @staticmethod
    def register_permission_websocket(session_id: str, websocket: Any) -> None:
        pb.register_websocket(session_id, websocket)

    @staticmethod
    def unregister_permission_websocket(session_id: str) -> None:
        pb.unregister_websocket(session_id)

    @staticmethod
    def set_permission_bypass(session_id: str, enabled: bool) -> None:
        if enabled:
            pb._session_bypass_all[session_id] = True
        else:
            pb.reset_bypass(session_id)

    @staticmethod
    def register_permission_stream_queue(
        session_id: str, queue: asyncio.Queue
    ) -> None:
        pb.register_stream_queue(session_id, queue)

    @staticmethod
    def unregister_permission_stream_queue(
        session_id: str, queue: asyncio.Queue
    ) -> None:
        pb.unregister_stream_queue(session_id, queue)

    # -- Abstract methods (subclasses implement) -------------------------------

    @abstractmethod
    async def _run_turn(self, prompt: str, done: asyncio.Future) -> None:
        """Drive the provider, call emit_* methods, resolve *done* when finished."""
        ...

    @abstractmethod
    async def cancel(self) -> None:
        """Cancel the in-flight turn (best effort)."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Tear down the agent and release resources."""
        ...

    # -- Drain loop ------------------------------------------------------------

    @staticmethod
    async def _drain(
        queue: asyncio.Queue,
        done: asyncio.Future,
    ):
        """Yield events from *queue* until *done* is resolved and the queue is empty."""
        while not done.done() or not queue.empty():
            if not queue.empty():
                yield queue.get_nowait()
                continue
            queue_task = asyncio.create_task(queue.get())
            finished, _pending = await asyncio.wait(
                (done, queue_task),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if queue_task in finished:
                yield queue_task.result()
            else:
                queue_task.cancel()
                with suppress(asyncio.CancelledError):
                    await queue_task

    # -- Stream lifecycle ------------------------------------------------------

    async def stream_prompt(self, prompt: str):
        """Create queue, register with permission bridge, run turn, drain events.

        Handles ``_stream_end`` suspension for the permission flow.
        """
        await self.session._prompt_lock.acquire()
        self._log_prompt(prompt)
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._event_queue = queue
        self.register_permission_stream_queue(self.gui_session_id, queue)

        done: asyncio.Future = asyncio.get_running_loop().create_future()

        async def _safe_run() -> None:
            try:
                await self._run_turn(prompt, done)
            finally:
                if not done.done():
                    done.set_result(None)

        turn_task = asyncio.create_task(_safe_run())

        suspended = False
        try:
            async for event in self._drain(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    self.__class__._suspended[self.gui_session_id] = {
                        "agent": self,
                        "queue": queue,
                        "done": done,
                        "turn_task": turn_task,
                    }
                    return
                yield event
        finally:
            self._end_log_line()
            if not suspended:
                if not turn_task.done():
                    await self.cancel()
                    turn_task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await turn_task
                self.unregister_permission_stream_queue(self.gui_session_id, queue)
                if self._event_queue is queue:
                    self._event_queue = None
                self.session._prompt_lock.release()

    @classmethod
    async def resume_stream(cls, session_id: str):
        """Resume a stream that was suspended for permission approval."""
        state = cls._suspended.pop(session_id, None)
        if state is None:
            raise RuntimeError(f"No suspended stream for session {session_id}")

        agent: StreamingAgentBase = state["agent"]
        queue: asyncio.Queue = state["queue"]
        done: asyncio.Future = state["done"]
        turn_task: asyncio.Task = state["turn_task"]

        suspended = False
        try:
            async for event in cls._drain(queue, done):
                if event.get("type") == "_stream_end":
                    suspended = True
                    cls._suspended[session_id] = state
                    return
                yield event
        finally:
            if not suspended:
                if not turn_task.done():
                    await agent.cancel()
                    turn_task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await turn_task
                cls.unregister_permission_stream_queue(session_id, queue)
                if agent._event_queue is queue:
                    agent._event_queue = None
                agent.session._prompt_lock.release()

    @classmethod
    def cleanup_suspended_stream(cls, session_id: str) -> None:
        """Remove stale suspended state for a session (e.g. before a new prompt)."""
        state = cls._suspended.pop(session_id, None)
        if state is None:
            return
        turn_task: asyncio.Task | None = state.get("turn_task")
        if turn_task is not None and not turn_task.done():
            turn_task.cancel()
        agent: StreamingAgentBase | None = state.get("agent")
        queue = state.get("queue")
        if agent is not None and queue is not None:
            cls.unregister_permission_stream_queue(session_id, queue)
            if agent._event_queue is queue:
                agent._event_queue = None
            if agent.session._prompt_lock.locked():
                agent.session._prompt_lock.release()
