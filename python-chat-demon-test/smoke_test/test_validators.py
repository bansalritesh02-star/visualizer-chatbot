"""Tests for session and streaming validation."""

import contextlib
import copy
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

import yaml

from src.validators import (
    JudgeValidator, ReferenceValidator, SessionsValidator, StreamingValidator, SummaryValidator,
    TextLlmValidator, TextValidator, ValidationContext, Validator, has_stream_data,
)


def context(steps=(), results=None, result_path=Path("results.yaml"),
            reference_path=Path("ref.yaml"), **kwargs):
    return ValidationContext(
        steps=list(steps), results=results, result_path=result_path,
        reference_path=reference_path, **kwargs,
    )


def check_sessions(steps, results, **kwargs):
    return SessionsValidator().check(context(steps, results, **kwargs))


def check_streaming(steps, results):
    return StreamingValidator().check(context(steps, results))


def check_text(result_path, reference_path, *, providers):
    return TextValidator().check(context(
        result_path=result_path, reference_path=reference_path, providers=providers,
    ))


async def check_text_llm(result_path, reference_path, *, judge):
    return await TextLlmValidator(judge).check(
        context(result_path=result_path, reference_path=reference_path)
    )


async def check_summary(result_path, reference_path, judge):
    return await SummaryValidator(judge).check(
        context(result_path=result_path, reference_path=reference_path)
    )


class ValidatorBaseTests(unittest.IsolatedAsyncioTestCase):
    def test_registry_and_create(self):
        self.assertEqual(Validator.names(), [
            "validate-sessions", "validate-streaming", "validate-summary",
            "validate-text", "validate-text-llm",
        ])
        self.assertIsInstance(Validator.create("validate-text-llm"), TextLlmValidator)
        with self.assertRaisesRegex(ValueError, "Unknown validator"):
            Validator.create("validate-nothing")
        with self.assertRaisesRegex(TypeError, "Duplicate"):
            type("Clash", (TextValidator,), {"name": "validate-text"})

    async def test_validate_converts_failures_and_placeholders_by_kind(self):
        class Broken(Validator):
            def check(self, context):
                raise ValueError("bad")

        class BrokenReference(ReferenceValidator):
            def check(self, context):
                raise ValueError("bad")

        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(await Broken().validate(context()), "failed")
            self.assertEqual(
                await BrokenReference().validate(context()), {"status": "error", "error": "bad"},
            )
        self.assertIn("bad", stderr.getvalue())
        self.assertEqual((Broken().pending(), Broken().skipped("x")), ("pending", "failed"))
        self.assertEqual(BrokenReference().pending(), {"status": "pending"})
        self.assertEqual(
            BrokenReference().skipped("Test execution failed"),
            {"status": "not_run", "reason": "Test execution failed"},
        )

    async def test_sessions_validate_records_status_only(self):
        verdict = await SessionsValidator().validate(context(
            [{"active_sessions": True, "save_as": "closed"}], {"closed": []},
        ))
        self.assertEqual(verdict, "passed")


class SummaryCollectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_collects_nested_summaries_and_skips_other_entries(self):
        results = {
            "outer": {
                "q1": {"ask": "hi", "reply": "hello"},
                "active": [{"github_copilot": "cli-1"}],
                "outer_summary": {"summary": "Outer"},
                "inner": {"inner_summary": {"summary": "Inner"}},
            },
            "includes": [{"session_results": {"s": {"x": {"summary": "skip"}}}}],
            "summary": {"total": 1},
            "validators": {"validate-summary": {"status": "match"}},
        }
        judge = AsyncMock(return_value="Verdict: equivalent\nSummary: Same\nDifferences: none")
        with tempfile.TemporaryDirectory() as directory:
            actual_path = Path(directory) / "actual.yaml"
            reference_path = Path(directory) / "ref.yaml"
            actual_path.write_text(yaml.safe_dump(results))
            reference_path.write_text(yaml.safe_dump(results))
            verdict = await check_summary(actual_path, reference_path, judge)

            actual_path.write_text("null\n")
            empty = await check_summary(actual_path, reference_path, judge)
        judge.assert_awaited_once_with({
            "outer.inner.inner_summary": {"reference": "Inner", "actual": "Inner"},
            "outer.outer_summary": {"reference": "Outer", "actual": "Outer"},
        })
        self.assertEqual(verdict["compared"], ["outer.inner.inner_summary", "outer.outer_summary"])
        self.assertEqual(empty["status"], "error")


class SummaryValidatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_validate_summary_pairs_reference_and_actual(self):
        with tempfile.TemporaryDirectory() as directory:
            actual_path = Path(directory) / "actual.yaml"
            reference_path = Path(directory) / "ref.yaml"
            actual_path.write_text(yaml.safe_dump({"s": {
                "q1": {"ask": "a", "reply": "b"}, "conversation_summary": {"summary": "Actual"},
            }}))
            judge = AsyncMock(return_value="Verdict: uncertain\nSummary: Unclear\nDifferences: none")
            verdict = await check_summary(actual_path, reference_path, judge)
            self.assertEqual(verdict["status"], "not_run")
            judge.assert_not_awaited()

            reference_path.write_text(yaml.safe_dump({"s": {
                "conversation_summary": {"summary": "Reference"},
            }}))
            verdict = await check_summary(actual_path, reference_path, judge)
        judge.assert_awaited_once_with(
            {"s.conversation_summary": {"reference": "Reference", "actual": "Actual"}}
        )
        self.assertEqual(verdict["status"], "mismatch")
        self.assertEqual(verdict["verdict"], "uncertain")
        self.assertEqual(verdict["compared"], ["s.conversation_summary"])

    async def test_validate_text_llm_needs_valid_reference_then_uses_judge(self):
        with tempfile.TemporaryDirectory() as directory:
            actual_path = Path(directory) / "actual.yaml"
            reference_path = Path(directory) / "ref.yaml"
            actual_path.write_text("reply: Hi\n")
            judge = AsyncMock(return_value="Verdict: equivalent\nSummary: Same\nDifferences: none")
            verdict = await check_text_llm(actual_path, reference_path, judge=judge)
            self.assertEqual(verdict["status"], "not_run")
            self.assertIn("missing", verdict["reason"])

            reference_path.write_text("[invalid")
            verdict = await check_text_llm(actual_path, reference_path, judge=judge)
            self.assertEqual(verdict["status"], "not_run")
            judge.assert_not_awaited()

            reference_path.write_text("reply: Hello\n")
            verdict = await check_text_llm(actual_path, reference_path, judge=judge)
        judge.assert_awaited_once_with(reference_path, actual_path)
        self.assertEqual(verdict["status"], "match")
        self.assertNotIn("text_compare", verdict)
        self.assertEqual(verdict["ref_file"], str(reference_path))

    def test_validate_text_ignores_only_session_ids(self):
        providers = ["github_copilot"]
        with tempfile.TemporaryDirectory() as directory:
            actual_path = Path(directory) / "actual.yaml"
            reference_path = Path(directory) / "ref.yaml"
            actual_path.write_text("s: [{github_copilot: cli-a}]\nreply: Hi\n")
            self.assertEqual(
                check_text(actual_path, reference_path, providers=providers),
                {"status": "missing", "ref_file": str(reference_path)},
            )
            reference_path.write_text("s: [{github_copilot: cli-b}]\nreply: Hi\n")
            self.assertEqual(
                check_text(actual_path, reference_path, providers=providers)["status"], "match",
            )
            reference_path.write_text("s: [{github_copilot: cli-b}]\nreply: Hello\n")
            self.assertEqual(
                check_text(actual_path, reference_path, providers=providers)["status"], "mismatch",
            )
            reference_path.write_text("[invalid")
            verdict = check_text(actual_path, reference_path, providers=providers)
        self.assertEqual(verdict["status"], "error")
        self.assertIn("error", verdict)

    def test_parse_verdict(self):
        self.assertEqual(
            JudgeValidator.parse_verdict("Verdict: equivalent\nSummary: Same\nDifferences:\n- a\n- b"),
            {
                "status": "match", "verdict": "equivalent", "reason": "Same",
                "differences": ["a", "b"],
                "response": "Verdict: equivalent\nSummary: Same\nDifferences:\n- a\n- b",
            },
        )
        self.assertEqual(JudgeValidator.parse_verdict("no verdict")["status"], "error")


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
        self.assertEqual(check_streaming(steps, results), "passed")
        for value in (False, None, "true", 1):
            results["s"]["child"]["q2"]["stream_data"] = value
            with self.assertRaisesRegex(ValueError, "results.s.child.q2"):
                check_streaming(steps, results)

    def test_no_questions_and_missing_results_fail(self):
        with self.assertRaisesRegex(ValueError, "No questions"):
            check_streaming([], {})
        with self.assertRaisesRegex(ValueError, "no non-empty"):
            check_streaming([{"query": "hi", "save_as": "q"}], {})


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
        self.assertEqual(check_sessions(self.steps, self.results), {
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
                    check_sessions(self.steps, result)

    def test_parent_identity_changes_despite_correct_count(self):
        self.results["parent"]["after"] = [self.child]
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            check_sessions(self.steps, self.results)

    def test_wrong_provider_and_duplicate_ids(self):
        for snapshot in (
            [{"claude_sdk_agent": "parent-id"}],
            [self.parent, self.parent],
            [{"github_copilot": ""}],
        ):
            with self.subTest(snapshot=snapshot):
                self.results["parent"]["before"] = snapshot
                with self.assertRaises(ValueError):
                    check_sessions(self.steps, self.results)

    def test_siblings_cannot_reuse_ids(self):
        steps = [
            {"session": name, "provider": "github_copilot", "steps": [
                {"active_sessions": True, "save_as": "active"},
            ]} for name in ("a", "b")
        ]
        with self.assertRaisesRegex(ValueError, "inconsistent|reused"):
            check_sessions(steps, {
                "a": {"active": [self.parent]}, "b": {"active": [self.parent]},
            })
        check_sessions(steps, {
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
        check_sessions(steps, {"outer": {"middle": {"inner": {
            "all": [self.parent, self.child, {"github_copilot": "inner-id"}],
        }}}})

    def test_missing_snapshot_and_no_snapshots_fail_explicitly(self):
        del self.results["closed"]
        with self.assertRaisesRegex(ValueError, "missing or invalid"):
            check_sessions(self.steps, self.results)
        with self.assertRaisesRegex(ValueError, "No session snapshots"):
            check_sessions([], {})

    def test_unsampled_sessions_are_reported(self):
        verdict = check_sessions([
            {"session": "unsampled", "provider": "github_copilot", "steps": []},
            {"active_sessions": True, "save_as": "closed"},
        ], {"unsampled": {}, "closed": []})
        self.assertEqual(verdict["unverified_sessions"], ["results.unsampled"])


if __name__ == "__main__":
    unittest.main()
