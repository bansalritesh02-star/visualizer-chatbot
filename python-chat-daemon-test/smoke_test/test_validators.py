"""Tests for session and streaming validation."""

import copy
import unittest

from src.validators import has_stream_data, validate_sessions, validate_streaming


class StreamingValidatorTests(unittest.TestCase):
    def test_nonempty_text_reasoning_and_tool_data(self):
        for event in (
            {"type": "text", "content": "hello"},
            {"type": "reasoning", "content": "thinking"},
            {"type": "tool_call", "name": "lookup"},
            {"type": "tool_result", "content": {"value": 0}},
            {"type": "tool_result", "result": False},
        ):
            with self.subTest(event=event):
                self.assertTrue(has_stream_data([event]))

    def test_empty_metadata_and_error_events_do_not_count(self):
        for events in (
            [], [{"type": "text", "content": " \n"}],
            [{"type": "reasoning", "content": None}],
            [{"type": "tool_result", "content": {"value": []}}],
            [{"type": "tool_call", "id": "call-id"}],
            [{"type": "done", "content": "finished"}],
            [{"type": "error", "content": "failed"}],
        ):
            with self.subTest(events=events):
                self.assertFalse(has_stream_data(events))

    def test_every_nested_question_requires_saved_evidence(self):
        steps = [{"session": "s", "steps": [
            {"query": "one", "save_as": "q1"},
            {"session": "child", "steps": [{"query": "two", "save_as": "q2"}]},
        ]}]
        results = {"s": {"q1": {"stream_data": True}, "child": {"q2": {"stream_data": True}}}}
        self.assertEqual(validate_streaming(steps, results), "passed")
        for value in (False, None, "true", 1):
            results["s"]["child"]["q2"]["stream_data"] = value
            with self.assertRaisesRegex(ValueError, "results.s.child.q2"):
                validate_streaming(steps, results)

    def test_no_questions_and_missing_results_fail(self):
        with self.assertRaisesRegex(ValueError, "No questions"):
            validate_streaming([], {})
        with self.assertRaisesRegex(ValueError, "no non-empty"):
            validate_streaming([{"query": "hi", "save_as": "q"}], {})


class SessionValidatorTests(unittest.TestCase):
    def setUp(self):
        self.steps = [
            {"session": "parent", "provider": "github_copilot", "steps": [
                {"active_sessions": True, "save_as": "before"},
                {"session": "child", "provider": "github_copilot", "steps": [
                    {"active_sessions": True, "save_as": "both"},
                ]},
                {"active_sessions": True, "save_as": "after"},
            ]},
            {"active_sessions": True, "save_as": "closed"},
        ]
        self.parent = {"github_copilot": "parent-id"}
        self.child = {"github_copilot": "child-id"}
        self.results = {
            "parent": {
                "before": [self.parent],
                "child": {"both": [self.child, self.parent]},
                "after": [self.parent],
            },
            "closed": [],
        }

    def test_valid_nested_snapshots_ignore_order(self):
        original = copy.deepcopy(self.results)
        self.assertEqual(validate_sessions(self.steps, self.results), {
            "status": "passed", "snapshots_checked": 4, "unverified_sessions": [],
        })
        self.assertEqual(self.results, original)

    def test_missing_parent_or_child_and_leaked_child(self):
        for path, value in (
            (("parent", "child", "both"), [self.parent]),
            (("parent", "after"), [self.parent, self.child]),
            (("closed",), [self.parent]),
        ):
            with self.subTest(path=path):
                result = copy.deepcopy(self.results)
                scope = result
                for key in path[:-1]:
                    scope = scope[key]
                scope[path[-1]] = value
                with self.assertRaisesRegex(ValueError, "active sessions"):
                    validate_sessions(self.steps, result)

    def test_parent_identity_changes_despite_correct_count(self):
        self.results["parent"]["after"] = [self.child]
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            validate_sessions(self.steps, self.results)

    def test_wrong_provider_and_duplicate_ids(self):
        for snapshot in (
            [{"claude_sdk_agent": "parent-id"}],
            [self.parent, self.parent],
            [{"github_copilot": ""}],
        ):
            with self.subTest(snapshot=snapshot):
                self.results["parent"]["before"] = snapshot
                with self.assertRaises(ValueError):
                    validate_sessions(self.steps, self.results)

    def test_siblings_cannot_reuse_ids(self):
        steps = [
            {"session": name, "provider": "github_copilot", "steps": [
                {"active_sessions": True, "save_as": "active"},
            ]} for name in ("a", "b")
        ]
        with self.assertRaisesRegex(ValueError, "inconsistent|reused"):
            validate_sessions(steps, {
                "a": {"active": [self.parent]}, "b": {"active": [self.parent]},
            })
        validate_sessions(steps, {
            "a": {"active": [self.parent]}, "b": {"active": [self.child]},
        })

    def test_three_levels_without_single_session_snapshot(self):
        steps = [{"session": "outer", "provider": "github_copilot", "steps": [
            {"session": "middle", "provider": "github_copilot", "steps": [
                {"session": "inner", "provider": "github_copilot", "steps": [
                    {"active_sessions": True, "save_as": "all"},
                ]},
            ]},
        ]}]
        validate_sessions(steps, {"outer": {"middle": {"inner": {
            "all": [self.parent, self.child, {"github_copilot": "inner-id"}],
        }}}})

    def test_missing_snapshot_and_no_snapshots_fail_explicitly(self):
        del self.results["closed"]
        with self.assertRaisesRegex(ValueError, "missing or invalid"):
            validate_sessions(self.steps, self.results)
        with self.assertRaisesRegex(ValueError, "No session snapshots"):
            validate_sessions([], {})

    def test_unsampled_sessions_are_reported(self):
        verdict = validate_sessions([
            {"session": "unsampled", "provider": "github_copilot", "steps": []},
            {"active_sessions": True, "save_as": "closed"},
        ], {"unsampled": {}, "closed": []})
        self.assertEqual(verdict["unverified_sessions"], ["results.unsampled"])


if __name__ == "__main__":
    unittest.main()
