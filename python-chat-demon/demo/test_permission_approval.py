"""Tests for the permission/approval implementation in ask_githubcopilot_sdk_agent.py."""

import asyncio
import importlib
import uuid
import pytest
import pytest_asyncio

from copilot.session import PermissionDecisionApproveOnce
from copilot.generated.rpc import PermissionDecisionReject


# ---------------------------------------------------------------------------
# Helpers to get a clean module state for each test
# ---------------------------------------------------------------------------

def _fresh_module():
    """Return ask_githubcopilot_sdk_agent with its module-level dicts reset to empty."""
    import ask_githubcopilot_sdk_agent as mod
    mod._active_stream_queues.clear()
    mod._active_websockets.clear()
    mod._pending_permissions.clear()
    mod._session_bypass_all.clear()
    return mod


# ---------------------------------------------------------------------------
# resolve_gh_permission
# ---------------------------------------------------------------------------

class TestResolveGhPermission:
    def test_returns_false_when_no_pending_request(self):
        mod = _fresh_module()
        result = mod.resolve_gh_permission("session-1", "nonexistent-id", "approve_once")
        assert result is False

    def test_returns_false_when_session_has_no_requests(self):
        mod = _fresh_module()
        result = mod.resolve_gh_permission("session-x", str(uuid.uuid4()), "deny")
        assert result is False

    def test_resolves_pending_future_and_returns_true(self):
        mod = _fresh_module()
        sid = "session-abc"
        rid = str(uuid.uuid4())
        loop = asyncio.new_event_loop()
        future = loop.create_future()
        mod._pending_permissions.setdefault(sid, {})[rid] = future

        result = mod.resolve_gh_permission(sid, rid, "approve_once")
        assert result is True
        assert future.done()
        assert future.result() == {"action": "approve_once", "feedback": None}
        loop.close()

    def test_resolves_with_feedback(self):
        mod = _fresh_module()
        sid = "session-f"
        rid = str(uuid.uuid4())
        loop = asyncio.new_event_loop()
        future = loop.create_future()
        mod._pending_permissions.setdefault(sid, {})[rid] = future

        mod.resolve_gh_permission(sid, rid, "deny", feedback="not safe")
        assert future.result() == {"action": "deny", "feedback": "not safe"}
        loop.close()

    def test_returns_false_for_already_done_future(self):
        mod = _fresh_module()
        sid = "session-done"
        rid = str(uuid.uuid4())
        loop = asyncio.new_event_loop()
        future = loop.create_future()
        future.set_result({"action": "approve_once", "feedback": None})
        mod._pending_permissions.setdefault(sid, {})[rid] = future

        result = mod.resolve_gh_permission(sid, rid, "deny")
        assert result is False
        loop.close()


# ---------------------------------------------------------------------------
# _decision_from_action
# ---------------------------------------------------------------------------

class TestDecisionFromAction:
    def test_approve_once(self):
        mod = _fresh_module()
        result = mod._decision_from_action({"action": "approve_once"}, "s1")
        assert isinstance(result, PermissionDecisionApproveOnce)
        assert not mod._session_bypass_all.get("s1")

    def test_approve_all_sets_bypass_and_returns_approve_once(self):
        mod = _fresh_module()
        result = mod._decision_from_action({"action": "approve_all"}, "s2")
        assert isinstance(result, PermissionDecisionApproveOnce)
        assert mod._session_bypass_all.get("s2") is True

    def test_deny_returns_reject(self):
        mod = _fresh_module()
        result = mod._decision_from_action({"action": "deny"}, "s3")
        assert isinstance(result, PermissionDecisionReject)

    def test_deny_with_feedback(self):
        mod = _fresh_module()
        result = mod._decision_from_action({"action": "deny", "feedback": "blocked"}, "s4")
        assert isinstance(result, PermissionDecisionReject)
        assert result.feedback == "blocked"

    def test_deny_without_feedback_uses_default(self):
        mod = _fresh_module()
        result = mod._decision_from_action({"action": "deny"}, "s5")
        assert isinstance(result, PermissionDecisionReject)
        assert result.feedback  # non-empty default

    def test_none_decision_falls_through_to_reject(self):
        mod = _fresh_module()
        result = mod._decision_from_action(None, "s6")
        assert isinstance(result, PermissionDecisionReject)


# ---------------------------------------------------------------------------
# reset_gh_permission_bypass
# ---------------------------------------------------------------------------

class TestResetGhPermissionBypass:
    def test_clears_bypass_flag(self):
        mod = _fresh_module()
        mod._session_bypass_all["session-byp"] = True
        mod.reset_gh_permission_bypass("session-byp")
        assert "session-byp" not in mod._session_bypass_all

    def test_no_error_if_not_set(self):
        mod = _fresh_module()
        mod.reset_gh_permission_bypass("unknown-session")  # should not raise


# ---------------------------------------------------------------------------
# register / unregister websocket
# ---------------------------------------------------------------------------

class TestWebsocketRegistry:
    def test_register_stores_websocket(self):
        mod = _fresh_module()
        fake_ws = object()
        mod.register_gh_websocket("ws-session", fake_ws)
        assert mod._active_websockets["ws-session"] is fake_ws

    def test_unregister_removes_entry(self):
        mod = _fresh_module()
        fake_ws = object()
        mod.register_gh_websocket("ws-session2", fake_ws)
        mod.unregister_gh_websocket("ws-session2")
        assert "ws-session2" not in mod._active_websockets

    def test_unregister_unknown_session_is_safe(self):
        mod = _fresh_module()
        mod.unregister_gh_websocket("no-such-session")  # should not raise


# ---------------------------------------------------------------------------
# _make_permission_handler (async, uses asyncio)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
class TestMakePermissionHandler:
    async def test_bypass_all_returns_approve_once_immediately(self):
        mod = _fresh_module()
        sid = "bypass-session"
        mod._session_bypass_all[sid] = True
        handler = mod._make_permission_handler(sid)

        result = await handler(None, None)
        assert isinstance(result, PermissionDecisionApproveOnce)

    async def test_no_channel_returns_reject(self):
        """When there is no SSE queue and no websocket, the handler must deny."""
        mod = _fresh_module()
        sid = "no-channel-session"
        handler = mod._make_permission_handler(sid)

        # Provide a minimal fake request that has a to_dict method
        class FakeRequest:
            kind = "shell"
            def to_dict(self):
                return {"kind": "shell", "fullCommandText": "ls"}

        result = await handler(FakeRequest(), None)
        assert isinstance(result, PermissionDecisionReject)

    async def test_sse_channel_approve_once(self):
        """Permission request pushed to SSE queue is resolved via resolve_gh_permission."""
        mod = _fresh_module()
        sid = "sse-approve-session"
        queue = asyncio.Queue()
        mod._active_stream_queues[sid] = queue

        class FakeRequest:
            kind = "shell"
            def to_dict(self):
                return {"kind": "shell", "fullCommandText": "echo hi"}

        handler = mod._make_permission_handler(sid)

        async def _resolve_after_push():
            # Wait until the handler pushes to the queue then resolve it.
            event = await asyncio.wait_for(queue.get(), timeout=5)
            rid = event["content"]["request_id"]
            mod.resolve_gh_permission(sid, rid, "approve_once")

        result, _ = await asyncio.gather(
            handler(FakeRequest(), None),
            _resolve_after_push(),
        )
        assert isinstance(result, PermissionDecisionApproveOnce)
        # Bypass flag must NOT be set for approve_once.
        assert not mod._session_bypass_all.get(sid)

    async def test_sse_channel_approve_all_sets_bypass(self):
        mod = _fresh_module()
        sid = "sse-approve-all-session"
        queue = asyncio.Queue()
        mod._active_stream_queues[sid] = queue

        class FakeRequest:
            kind = "write"
            def to_dict(self):
                return {"kind": "write", "fileName": "out.txt"}

        handler = mod._make_permission_handler(sid)

        async def _resolve_after_push():
            event = await asyncio.wait_for(queue.get(), timeout=5)
            rid = event["content"]["request_id"]
            mod.resolve_gh_permission(sid, rid, "approve_all")

        result, _ = await asyncio.gather(
            handler(FakeRequest(), None),
            _resolve_after_push(),
        )
        assert isinstance(result, PermissionDecisionApproveOnce)
        assert mod._session_bypass_all.get(sid) is True

    async def test_sse_channel_deny(self):
        mod = _fresh_module()
        sid = "sse-deny-session"
        queue = asyncio.Queue()
        mod._active_stream_queues[sid] = queue

        class FakeRequest:
            kind = "mcp"
            def to_dict(self):
                return {"kind": "mcp", "toolName": "dangerous_tool"}

        handler = mod._make_permission_handler(sid)

        async def _resolve_after_push():
            event = await asyncio.wait_for(queue.get(), timeout=5)
            rid = event["content"]["request_id"]
            mod.resolve_gh_permission(sid, rid, "deny", feedback="too risky")

        result, _ = await asyncio.gather(
            handler(FakeRequest(), None),
            _resolve_after_push(),
        )
        assert isinstance(result, PermissionDecisionReject)
        assert result.feedback == "too risky"

    async def test_sse_event_contains_request_id_and_kind(self):
        """The permission_request event pushed to the SSE queue must be well-formed."""
        mod = _fresh_module()
        sid = "sse-shape-session"
        queue = asyncio.Queue()
        mod._active_stream_queues[sid] = queue

        class FakeRequest:
            kind = "url"
            def to_dict(self):
                return {"kind": "url", "url": "https://example.com"}

        handler = mod._make_permission_handler(sid)

        async def _capture_and_approve():
            event = await asyncio.wait_for(queue.get(), timeout=5)
            assert event["type"] == "permission_request"
            content = event["content"]
            assert "request_id" in content
            assert content.get("kind") == "url"
            mod.resolve_gh_permission(sid, content["request_id"], "approve_once")

        await asyncio.gather(handler(FakeRequest(), None), _capture_and_approve())

    async def test_pending_permission_cleaned_up_after_resolution(self):
        """_pending_permissions must be empty for the session once resolved."""
        mod = _fresh_module()
        sid = "cleanup-session"
        queue = asyncio.Queue()
        mod._active_stream_queues[sid] = queue

        class FakeRequest:
            kind = "read"
            def to_dict(self):
                return {"kind": "read", "path": "/etc/passwd"}

        handler = mod._make_permission_handler(sid)

        async def _resolve():
            event = await asyncio.wait_for(queue.get(), timeout=5)
            rid = event["content"]["request_id"]
            mod.resolve_gh_permission(sid, rid, "approve_once")

        await asyncio.gather(handler(FakeRequest(), None), _resolve())
        assert mod._pending_permissions.get(sid, {}) == {}


# ---------------------------------------------------------------------------
# /permission/{session_id} endpoint (FastAPI integration)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
class TestPermissionEndpoint:
    async def _make_app(self):
        from fastapi import FastAPI
        from httpx import AsyncClient, ASGITransport
        from backend import setup_backend

        app = FastAPI()
        setup_backend(app)
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        return client

    async def test_missing_request_id_returns_400(self):
        client = await self._make_app()
        async with client:
            resp = await client.post("/permission/s1", json={"action": "approve_once"})
        assert resp.status_code == 400

    async def test_invalid_action_returns_400(self):
        client = await self._make_app()
        async with client:
            resp = await client.post(
                "/permission/s1",
                json={"request_id": "some-id", "action": "not_valid"},
            )
        assert resp.status_code == 400

    async def test_unknown_request_id_returns_404(self):
        client = await self._make_app()
        async with client:
            resp = await client.post(
                "/permission/no-such-session",
                json={"request_id": str(uuid.uuid4()), "action": "approve_once"},
            )
        assert resp.status_code == 404

    async def test_valid_request_resolves_and_returns_200(self):
        import ask_githubcopilot_sdk_agent as mod
        mod._pending_permissions.clear()

        sid = "ep-session"
        rid = str(uuid.uuid4())
        loop = asyncio.get_event_loop()
        future = loop.create_future()
        mod._pending_permissions.setdefault(sid, {})[rid] = future

        client = await self._make_app()
        async with client:
            resp = await client.post(
                f"/permission/{sid}",
                json={"request_id": rid, "action": "deny", "feedback": "nope"},
            )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "resolved"
        assert body["request_id"] == rid
        assert body["action"] == "deny"
        assert future.result() == {"action": "deny", "feedback": "nope"}
