"""Tests for the YAML/JSON test engine."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import yaml
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from src import compilot_semantic_judge, testing_engine, validators


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cache = {}
        self.closed = AsyncMock()
        results_directory = tempfile.TemporaryDirectory()
        self.addCleanup(results_directory.cleanup)
        self.results_dir = Path(results_directory.name) / "results"
        self.results_dir.mkdir()

        async def get_agent(provider, session_id):
            agent = SimpleNamespace(running=True)
            self.cache[(provider, session_id)] = agent
            return agent

        self.patches = [
            patch.object(
                compilot_semantic_judge,
                "compare_files",
                new_callable=AsyncMock,
                return_value="Verdict: equivalent\nSummary: Equivalent\nDifferences: none",
            ),
            patch.object(
                compilot_semantic_judge,
                "compare_summaries",
                new_callable=AsyncMock,
                return_value="Verdict: equivalent\nSummary: Same conversation\nDifferences: none",
            ),
            patch.object(testing_engine, "RESULTS_DIR", self.results_dir),
            # Each result file is its own reference unless a test overrides REF_DIR.
            patch.object(testing_engine, "REF_DIR", self.results_dir),
            patch.object(testing_engine, "agents", self.cache),
            patch.object(testing_engine, "get_agent", side_effect=get_agent),
            patch.object(testing_engine, "_close_cached_agent", self.closed),
        ]
        for mocked in self.patches:
            mocked.start()
            self.addCleanup(mocked.stop)

    def test_test_status_messages_use_green_only_for_color_terminals(self):
        class TTYStream(io.StringIO):
            def isatty(self):
                return True

        stream = TTYStream()
        with patch.object(testing_engine.sys, "stderr", stream), patch.dict(
            "os.environ", {"TERM": "xterm"}, clear=True,
        ):
            testing_engine._print_test_status("Running test: top.yaml")
        self.assertEqual(stream.getvalue(), "\033[32mRunning test: top.yaml\033[0m\n")

        stream = TTYStream()
        with patch.object(testing_engine.sys, "stderr", stream), patch.dict(
            "os.environ", {"TERM": "xterm", "NO_COLOR": "1"}, clear=True,
        ):
            testing_engine._print_test_status("Running test: top.yaml")
        self.assertEqual(stream.getvalue(), "Running test: top.yaml\n")

    async def run_commands(self, commands):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.json"
            path.write_text(json.dumps(commands))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                results = await testing_engine.run_test_file(path)
            self.assertEqual([json.loads(line) for line in output.getvalue().splitlines()], results)
            return results

    async def test_command_line_test_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.json"
            path.write_text(json.dumps(["ACTIVE_SESSIONS"]))
            completed = subprocess.run(
                [sys.executable, "-m", "src.testing_engine", "--test", str(path)],
                capture_output=True,
                text=True,
                check=True,
                cwd=Path(testing_engine.__file__).resolve().parent.parent,
            )
        self.assertEqual(
            json.loads(completed.stdout),
            {"step": 1, "command": "ACTIVE_SESSIONS", "result": []},
        )

    async def test_command_line_requires_test_option(self):
        for arguments in ([], ["--test"]):
            with self.subTest(arguments=arguments):
                completed = subprocess.run(
                    [sys.executable, "-m", "src.testing_engine", *arguments],
                    capture_output=True,
                    text=True,
                    cwd=Path(testing_engine.__file__).resolve().parent.parent,
                )
                self.assertEqual(completed.returncode, 2)
                self.assertIn("--test", completed.stderr)
                self.assertEqual(completed.stdout, "")

    async def test_hash_comments_in_file_and_command_strings(self):
        source = '''# Before the array
[
  # Full-line comment
  "# A comment string",
  "sessions = ACTIVE_SESSIONS", # Trailing comment
  "ACTIVE_SESSIONS # Inline command comment"
] # After the array'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.json"
            path.write_text(source)
            with contextlib.redirect_stdout(io.StringIO()):
                results = await testing_engine.run_test_file(path)
        self.assertEqual([record["step"] for record in results], [2, 3])
        self.assertEqual([record["result"] for record in results], [[], []])
        self.assertEqual(await self.run_commands(["# Only a comment"]), [])

    def test_json_comment_stripping_preserves_strings_and_error_locations(self):
        commands = [
            "POST_QUERY(s, 'Keep #hash')",
            'quotes " # still a string',
            "backslashes \\\\ # still a string",
            "escaped quote \\\" # still a string",
        ]
        source = json.dumps(commands) + " # trailing comment without newline"
        self.assertEqual(json.loads(testing_engine._strip_json_comments(source)), commands)
        crlf_source = '[\r\n# comment\r\n"ACTIVE_SESSIONS"\r\n]'
        stripped = testing_engine._strip_json_comments(crlf_source)
        self.assertEqual(len(stripped), len(crlf_source))
        self.assertEqual(stripped.count("\r\n"), 3)
        self.assertEqual(json.loads(stripped), ["ACTIVE_SESSIONS"])
        with self.assertRaises(json.JSONDecodeError):
            json.loads(testing_engine._strip_json_comments('["ACTIVE_SESSIONS", # no trailing commas\n]'))
        with self.assertRaises(json.JSONDecodeError) as error:
            json.loads(testing_engine._strip_json_comments('[# comment\n invalid]'))
        self.assertEqual(error.exception.lineno, 2)

    async def test_lifecycle_and_events(self):
        first = await testing_engine.create_session()
        second = await testing_engine.create_session("claude_sdk_agent")
        self.assertNotEqual(first, second)
        self.assertEqual(len(testing_engine.active_sessions()), 2)
        events = [
            {"type": "reasoning", "content": "Thinking"},
            {"type": "tool_call", "name": "lookup", "id": "call1"},
            {"type": "tool_result", "id": "call1", "content": {"value": 4}},
            {"type": "text", "content": "Four"},
            {"type": "error", "content": "provider warning"},
        ]

        async def stream(*args):
            for event in events:
                yield event

        with patch.object(testing_engine, "_provider_event_stream", side_effect=stream) as provider:
            self.assertEqual(await testing_engine.post_query(first, "Question"), events)
            provider.assert_called_once_with(
                self.cache[("github_copilot", first)], "Question", "github_copilot", first
            )
        await testing_engine.destroy_session(first)
        self.assertEqual(testing_engine.active_sessions(), [{"session_id": second, "lm_type": "claude_sdk_agent"}])
        self.closed.assert_awaited_once()
        with self.assertRaises(KeyError):
            await testing_engine.post_query(first, "Question")
        with self.assertRaises(KeyError):
            await testing_engine.destroy_session(first)
        await testing_engine.destroy_session(second)
        self.assertEqual(testing_engine.active_sessions(), [])

    async def test_streamed_text_is_joined_without_losing_event_boundaries(self):
        session = await testing_engine.create_session()
        chunks = [
            {"type": "text", "content": "Hello"},
            {"type": "text", "content": "!"},
            {"type": "tool_call", "name": "lookup"},
            {"type": "text", "content": "The answer"},
            {"type": "text", "content": " is 4."},
            {"type": "text", "content": "Other message", "id": "other"},
            {"type": "reasoning", "content": "Thinking"},
            {"type": "error", "content": "Warning"},
        ]

        async def stream(*args):
            for chunk in chunks:
                yield chunk

        with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
            reply = await testing_engine.post_query(session, "Hello")
        expected = [
            {"type": "text", "content": "Hello!"},
            {"type": "tool_call", "name": "lookup"},
            {"type": "text", "content": "The answer is 4."},
            *chunks[5:],
        ]
        self.assertEqual(reply, expected)
        self.assertEqual(chunks[0]["content"], "Hello")
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "TEST_results.json"
            testing_engine.dump_reply(reply, destination)
            self.assertEqual(json.loads(destination.read_text()), [
                {"type": "POST_QUERY", "result": expected}
            ])
        await testing_engine.destroy_session(session)

    async def test_invalid_provider_query_and_dead_session(self):
        with self.assertRaises(ValueError):
            await testing_engine.create_session("invalid")
        session = await testing_engine.create_session()
        with self.assertRaises(ValueError):
            await testing_engine.post_query(session, "  ")
        self.cache[("github_copilot", session)].running = False
        self.assertEqual(testing_engine.active_sessions(), [])
        with self.assertRaises(RuntimeError):
            await testing_engine.post_query(session, "Question")
        await testing_engine.destroy_session(session)

    async def test_example_file(self):
        await self.check_example_file("TEST.yaml", nested=False)

    async def test_nested_example_file(self):
        await self.check_example_file("TEST2.yaml", nested=True)

    async def test_validators_are_opt_in_including_for_includes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text("- sessions\n")
            (root / "top.yaml").write_text("- include: child.yaml\n")
            with patch.object(validators.SessionsValidator, "check") as session_validator:
                with patch.object(
                    validators.TextLlmValidator, "check", new_callable=AsyncMock,
                ) as llm:
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = await testing_engine.run_test_file(root / "top.yaml")
                    session_validator.assert_not_called()
                    llm.assert_not_awaited()
            self.assertNotIn("validators", result)
            self.assertEqual(result["includes"][0]["validators"], {})
            self.assertNotIn("llm_compare", result["includes"][0])
            self.assertNotIn("llm_compare", testing_engine._suite_summary(result)["table"][0])
            self.assertFalse(testing_engine._has_failed_includes(result))

    async def test_validators_run_concurrently_and_collect_failure_in_declaration_order(self):
        barrier = threading.Barrier(3, timeout=5)
        completed = []

        def sessions(*args, **kwargs):
            barrier.wait()
            completed.append("sessions")
            raise ValueError("session validation failed")

        def streaming(*args):
            barrier.wait()
            completed.append("streaming")
            return "passed"

        async def compare(*args, **kwargs):
            await testing_engine.asyncio.to_thread(barrier.wait)
            completed.append("llm")
            return {
                "status": "match",
                "ref_file": "REF/CASE_results.yaml",
            }

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CASE.yaml"
            path.write_text("- validators: [validate-sessions, validate-streaming, validate-text-llm]\n")
            with patch.object(validators.SessionsValidator, "check", side_effect=sessions):
                with patch.object(validators.StreamingValidator, "check", side_effect=streaming):
                    with patch.object(
                        validators.TextLlmValidator, "check", new_callable=AsyncMock,
                        side_effect=compare,
                    ):
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = await testing_engine.run_test_file(path)
            self.assertCountEqual(completed, ["sessions", "streaming", "llm"])
            self.assertEqual(list(result["validators"]), [
                "validate-sessions", "validate-streaming", "validate-text-llm",
            ])
            self.assertEqual(result["validators"]["validate-sessions"], "failed")
            self.assertEqual(result["validators"]["validate-streaming"], "passed")
            self.assertEqual(result["validators"]["validate-text-llm"]["status"], "match")
            self.assertTrue(testing_engine._has_failed_includes(result))
            self.assertEqual(
                yaml.safe_load((self.results_dir / "CASE_results.yaml").read_text()), result,
            )

    async def test_streaming_validator_uses_saved_data_after_run_and_is_opt_in(self):
        for events, expected in (
            ([], "failed"),
            ([{"type": "text", "content": "  "}], "failed"),
            ([{"type": "reasoning", "content": "Thinking"}], "passed"),
            ([{"type": "tool_call", "name": "lookup"}], "passed"),
            ([{"type": "tool_result", "content": {"value": 4}}], "passed"),
            ([{"type": "text", "content": "Hello"}], "passed"),
        ):
            with self.subTest(events=events), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "child.yaml").write_text(
                    "- use: github_copilot\n  session: s\n  run:\n    - ask: Hello\n"
                )
                (root / "top.yaml").write_text(
                    "- validators: [validate-streaming]\n"
                    "- include: child.yaml\n- include: child.yaml\n"
                )

                async def stream(*args):
                    for event in events:
                        yield event

                checker = validators.StreamingValidator.check

                def validate(validator, context):
                    self.assertEqual(self.cache, {})
                    self.assertNotIn("summary", context.results)
                    return checker(validator, context)

                with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                    with patch.object(
                        validators.StreamingValidator, "check", autospec=True, side_effect=validate,
                    ) as check:
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = await testing_engine.run_test_file(root / "top.yaml")
                        check.assert_called_once()
                self.assertEqual(result["validators"]["validate-streaming"], expected)
                self.assertEqual(testing_engine._has_failed_includes(result), expected == "failed")
                saved = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
                self.assertEqual(saved, result)
                for item in saved["includes"]:
                    self.assertEqual(
                        item["session_results"]["s"]["query1"]["stream_data"],
                        expected == "passed",
                    )
                with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                    with contextlib.redirect_stdout(io.StringIO()):
                        unvalidated = await testing_engine.run_test_file(root / "child.yaml")
                self.assertNotIn("stream_data", unvalidated["s"]["query1"])
                self.assertNotIn("validators", unvalidated)

    async def test_streaming_failure_fails_suite_summary_and_continues(self):
        async def stream(agent, query, provider, session_id):
            if query == "data":
                yield {"type": "reasoning", "content": "Thinking"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, query in (("empty", "empty"), ("good", "data")):
                (root / f"{name}.yaml").write_text(
                    "- validators: [validate-streaming]\n"
                    f"- use: github_copilot\n  session: s\n  run:\n    - ask: {query}\n"
                )
            (root / "top.yaml").write_text("- include: empty.yaml\n- include: good.yaml\n")
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(root / "top.yaml")
            self.assertEqual(testing_engine._suite_summary(result)["passed"], 1)
            self.assertEqual(testing_engine._suite_summary(result)["failed"], 1)
            self.assertEqual(
                [row["validators"] for row in testing_engine._suite_summary(result)["table"]],
                [{"validate-streaming": "failed"}, {"validate-streaming": "passed"}],
            )
            self.assertTrue(testing_engine._has_failed_includes(result))
            self.assertEqual(result["summary"], {
                "totals": {"total": 2, "passed": 1, "failed": 1},
                "tests": [
                    {"empty.yaml": {"overall": "failed", "validate-streaming": "failed"}},
                    {"good.yaml": {"overall": "passed", "validate-streaming": "passed"}},
                ],
            })
            saved_text = (self.results_dir / "top_results.yaml").read_text()
            self.assertIn(
                "summary:\n  totals: {total: 2, passed: 1, failed: 1}\n  tests:\n"
                "  - empty.yaml: {overall: failed, validate-streaming: failed}\n"
                "  - good.yaml: {overall: passed, validate-streaming: passed}\n",
                saved_text,
            )

    def test_summary_lines_compact_verdicts(self):
        self.assertEqual(testing_engine._summary_lines({
            "total": 3, "passed": 1, "failed": 1, "running": 1,
            "table": [
                {"test": "a.yaml", "overall": "passed",
                 "validators": {"validate-text": "match", "validate-sessions": "passed"}},
                {"test": "a.yaml", "overall": "failed",
                 "validators": {"validate-text-llm": "not_run", "validate-summary": "mismatch"}},
                {"test": "b.yaml", "overall": "running", "validators": {"validate-text": "pending"}},
            ],
        }), {
            "totals": {"total": 3, "passed": 1, "failed": 1, "running": 1},
            "tests": [
                {"a.yaml": {
                    "overall": "failed", "validate-text-llm": "failed", "validate-summary": "failed",
                }},
                {"b.yaml": {"overall": "running", "validate-text": "pending"}},
                {"a.yaml": {
                    "overall": "passed", "validate-text": "passed", "validate-sessions": "passed",
                }},
            ],
        })

    async def test_session_validation_runs_after_close_using_saved_results(self):
        checker = validators.SessionsValidator.check
        observed = []

        def validate(validator, context):
            self.assertEqual(self.cache, {})
            self.closed.assert_awaited_once()
            saved = yaml.safe_load((self.results_dir / "CASE_results.yaml").read_text())
            self.assertEqual(context.results, saved)
            observed.append(saved)
            return checker(validator, context)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CASE.yaml"
            path.write_text(
                "- validators: [validate-sessions]\n"
                "- use: github_copilot\n  session: parent\n  run:\n    - sessions\n"
                "- sessions\n"
            )
            with patch.object(
                validators.SessionsValidator, "check", autospec=True, side_effect=validate,
            ):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(path)
            self.assertEqual(len(observed), 1)
            self.assertEqual(result["validators"]["validate-sessions"], "passed")

    async def test_failed_session_validator_does_not_stop_other_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bad.yaml").write_text("- validators: [validate-sessions]\n")
            (root / "good.yaml").write_text("- sessions\n- validators: [validate-sessions]\n")
            (root / "top.yaml").write_text("- include: bad.yaml\n- include: good.yaml\n")
            with contextlib.redirect_stdout(io.StringIO()):
                result = await testing_engine.run_test_file(root / "top.yaml")
            self.assertEqual(testing_engine._suite_summary(result)["failed"], 1)
            self.assertEqual(testing_engine._suite_summary(result)["passed"], 1)
            bad = yaml.safe_load((self.results_dir / "bad_results.yaml").read_text())
            self.assertEqual(bad["validators"]["validate-sessions"], "failed")
            self.assertTrue(testing_engine._has_failed_includes(result))

    async def test_both_validators_run_only_after_test_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CASE.yaml"
            path.write_text(
                "- validators: [validate-sessions, validate-text-llm]\n"
                "- use: github_copilot\n  session: parent\n  run:\n    - sessions\n- sessions\n"
            )

            async def compare(reference, actual):
                self.assertEqual(self.cache, {})
                self.assertIn("parent", yaml.safe_load(actual.read_text()))
                return "Verdict: equivalent\nSummary: Same\nDifferences: none"

            with patch.object(compilot_semantic_judge, "compare_files", side_effect=compare) as llm:
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(path)
                llm.assert_awaited_once()
            self.assertEqual(result["validators"]["validate-text-llm"]["status"], "match")
            self.assertEqual(result["validators"]["validate-sessions"], "passed")

    async def test_fragment_session_validator_inherits_parent_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text("- sessions\n- validators: [validate-sessions]\n")
            (root / "top.yaml").write_text(
                "- use: github_copilot\n  session: outer\n  run:\n    - include: child.yaml\n"
                "    - sessions\n- sessions\n- validators: [validate-sessions]\n"
            )
            with contextlib.redirect_stdout(io.StringIO()):
                result = await testing_engine.run_test_file(root / "top.yaml")
            self.assertFalse(testing_engine._has_failed_includes(result))
            child = yaml.safe_load((self.results_dir / "child_results.yaml").read_text())
            self.assertEqual(child["validators"]["validate-sessions"], "passed")

    def test_invalid_validator_declarations_fail_preflight(self):
        for source in (
            "- validators: unknown",
            "- validators: [unknown]",
            "- validators: [validate-sessions, validate-sessions]",
            "- validators: []\n- validators: [validate-sessions]",
            "- use: github_copilot\n  session: s\n  run:\n    - validators: [validate-sessions]",
            "- sessions: validators",
        ):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    testing_engine._yaml_steps(yaml.safe_load(source))

    async def test_repeated_includes_keep_each_runs_session_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text(
                "- use: github_copilot\n  session: child\n  run:\n    - sessions\n- sessions\n"
            )
            (root / "top.yaml").write_text(
                "- validators: [validate-sessions]\n"
                "- include: child.yaml\n- include: child.yaml\n"
            )
            with contextlib.redirect_stdout(io.StringIO()):
                result = await testing_engine.run_test_file(root / "top.yaml")
            self.assertEqual(result["validators"]["validate-sessions"], "passed")
            first, second = result["includes"]
            self.assertNotEqual(
                first["session_results"]["child"]["sessions"],
                second["session_results"]["child"]["sessions"],
            )
            saved = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
            plan = testing_engine._yaml_steps(yaml.safe_load((root / "top.yaml").read_text()), root / "top.yaml")
            validators.SessionsValidator().check(validators.ValidationContext(
                steps=plan["steps"], results=saved,
                result_path=self.results_dir / "top_results.yaml",
                reference_path=self.results_dir / "top_results.yaml",
            ))
            self.assertEqual(testing_engine._suite_summary(result)["total"], 2)

    async def test_standalone_failed_validator_sets_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CASE.yaml"
            path.write_text("- validators: [validate-sessions]\n")
            completed = subprocess.run(
                [sys.executable, "-c",
                 "from pathlib import Path; from src import testing_engine; "
                 f"testing_engine.RESULTS_DIR = Path({str(self.results_dir)!r}); testing_engine.run()",
                 "--test", str(path)],
                capture_output=True, text=True,
                cwd=Path(testing_engine.__file__).resolve().parent.parent,
            )
            self.assertEqual(completed.returncode, 1)
            self.assertNotIn("Traceback", completed.stderr)
            self.assertEqual(
                yaml.safe_load(completed.stdout)["validators"]["validate-sessions"],
                "failed",
            )
            self.assertIn("No session snapshots", completed.stderr)

    async def test_top_yaml_suite_writes_separate_results_and_summary(self):
        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Answer"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = Path(testing_engine.__file__).resolve().parent.parent
            suite_dir = root / "tests" / "sessions_test"
            suite_dir.mkdir(parents=True)
            (suite_dir / "top.yaml").write_text(
                (project / "tests" / "sessions_test" / "top.yaml").read_text()
            )
            for number in range(1, 11):
                filename = f"TEST{number}.yaml"
                (suite_dir / filename).write_text(
                    (project / "tests" / "sessions_test" / filename).read_text()
                )
            with patch.object(testing_engine, "PROJECT_DIR", root):
                with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = await testing_engine.run_test_file(suite_dir / "top.yaml")
            self.assertEqual(len(result["includes"]), 10)
            self.assertEqual(
                {key: value for key, value in testing_engine._suite_summary(result).items() if key != "table"},
                {"total": 10, "passed": 10, "failed": 0, "running": 0},
            )
            self.assertEqual(len(testing_engine._suite_summary(result)["table"]), 10)
            self.assertEqual(
                yaml.safe_load(
                    (self.results_dir / "sessions_test" / "top_results.yaml").read_text()
                ),
                result,
            )
            for item in result["includes"]:
                self.assertEqual(item["status"], "passed")
                self.assertFalse(Path(item["test"]).is_absolute())
                self.assertTrue(item["test"].startswith("tests/sessions_test/TEST"))
                self.assertTrue(Path(item["results_file"]).is_file())
                self.assertEqual(
                    Path(item["results_file"]).parent,
                    self.results_dir / "sessions_test",
                )
            self.assertEqual(self.cache, {})

    async def test_conversation_summary_suite_records_summaries(self):
        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Summary" if query == testing_engine.SUMMARIZE_PROMPT else "Answer"}

        project = Path(testing_engine.__file__).resolve().parent.parent
        expected_labels = {
            "TEST1": [("basics", "conversation_summary")],
            "TEST2": [("planner", "early_summary"), ("planner", "final_summary")],
            "TEST3": [("outer", "outer_summary")],
            "TEST4": [("animals", "conversation_summary"), ("numbers", "conversation_summary")],
            "TEST5": [("recipe", "midpoint_summary"), ("recipe", "final_summary")],
        }
        with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
            # Use the results directory as REF so each file is compared with itself.
            with patch.object(testing_engine, "REF_DIR", self.results_dir):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(
                        project / "tests" / "conversation_summary" / "top.yaml"
                    )
        self.assertEqual(
            {key: value for key, value in testing_engine._suite_summary(result).items() if key != "table"},
            {"total": 5, "passed": 5, "failed": 0, "running": 0},
        )
        for row in testing_engine._suite_summary(result)["table"]:
            self.assertEqual(row["validators"], {"validate-summary": "match"})
        for item in result["includes"]:
            child = yaml.safe_load(Path(item["results_file"]).read_text())
            for session, label in expected_labels[Path(item["test"]).stem]:
                self.assertEqual(child[session][label], {"summary": "Summary"})
        test3 = yaml.safe_load(
            (self.results_dir / "conversation_summary" / "TEST3_results.yaml").read_text()
        )
        self.assertEqual(test3["outer"]["inner"]["inner_summary"], {"summary": "Summary"})
        self.assertEqual(
            test3["validators"]["validate-summary"]["compared"],
            ["outer.inner.inner_summary", "outer.outer_summary"],
        )
        self.assertEqual(self.cache, {})

    async def test_summary_validator_compares_only_summaries_with_reference(self):
        judge = compilot_semantic_judge.compare_summaries

        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Summary text" if query == testing_engine.SUMMARIZE_PROMPT else "Answer"}

        source = (
            "- validators: [validate-summary]\n"
            "- use: github_copilot\n  session: s\n  run:\n"
            "    - ask: Remember blue. -> q1\n    - summarize\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "TEST.yaml"
            path.write_text(source)
            ref_dir = root / "REF"
            ref_dir.mkdir()

            async def run(reference=None):
                if reference is not None:
                    (ref_dir / "TEST_results.yaml").write_text(yaml.safe_dump(reference))
                with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                    with patch.object(testing_engine, "REF_DIR", ref_dir):
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = await testing_engine.run_test_file(path)
                return result["validators"]["validate-summary"]

            verdict = await run()
            self.assertEqual(verdict["status"], "not_run")
            judge.assert_not_awaited()

            reference = {"s": {
                "q1": {"ask": "Remember blue.", "reply": "Totally different reply"},
                "conversation_summary": {"summary": "Reference summary"},
            }}
            verdict = await run(reference)
            self.assertEqual(verdict["status"], "match")
            self.assertEqual(verdict["compared"], ["s.conversation_summary"])
            judge.assert_awaited_once_with({
                "s.conversation_summary": {"reference": "Reference summary", "actual": "Summary text"},
            })

            judge.return_value = (
                "Verdict: not equivalent\nSummary: Facts differ\nDifferences:\n- s.conversation_summary: color"
            )
            verdict = await run(reference)
            self.assertEqual(verdict["status"], "mismatch")
            self.assertEqual(verdict["differences"], ["s.conversation_summary: color"])

            judge.reset_mock()
            verdict = await run({"s": {"other_summary": {"summary": "x"}}})
            self.assertEqual(verdict["status"], "mismatch")
            self.assertEqual(verdict["differences"], [
                "s.other_summary: missing from results",
                "s.conversation_summary: not in reference",
            ])
            judge.assert_not_awaited()

            judge.side_effect = RuntimeError("judge down")
            verdict = await run(reference)
            self.assertEqual(verdict["status"], "error")
            self.assertIn("judge down", verdict["error"])

    async def test_summary_validator_without_summaries_fails(self):
        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Answer"}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yaml"
            path.write_text(
                "- validators: [validate-summary]\n"
                "- use: github_copilot\n  session: s\n  run:\n    - ask: hi\n"
            )
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(path)
        self.assertEqual(result["validators"]["validate-summary"]["status"], "error")
        self.assertTrue(testing_engine._has_failed_includes(result))

    async def test_include_folder_runs_its_top_yaml(self):
        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Answer"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite = root / "sessions_test"
            suite.mkdir()
            (root / "top.yaml").write_text("- include_folder: sessions_test\n")
            (suite / "top.yaml").write_text("- include: case.yaml\n")
            (suite / "case.yaml").write_text(
                "- use: github_copilot\n  session: s\n  run:\n    - ask: Hello\n"
            )
            logs = io.StringIO()
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(logs):
                    result = await testing_engine.run_test_file(root / "top.yaml")

        self.assertEqual(testing_engine._suite_summary(result)["passed"], 1)
        self.assertEqual(result["includes"][0]["test"], "sessions_test/top.yaml")
        self.assertEqual(result["includes"][0]["status"], "passed")
        included_result = yaml.safe_load(
            (self.results_dir / "sessions_test/top_results.yaml").read_text()
        )
        self.assertEqual(testing_engine._suite_summary(included_result)["passed"], 1)
        self.assertTrue((self.results_dir / "sessions_test/case_results.yaml").is_file())
        for message in (
            "Running test: top.yaml",
            "Running test: sessions_test/top.yaml",
            "Running test: sessions_test/case.yaml",
            "Validating test: sessions_test/case.yaml",
            "Test completed: sessions_test/case.yaml (passed)",
            "Validating test: sessions_test/top.yaml",
            "Test completed: sessions_test/top.yaml (passed)",
            "Validating test: top.yaml",
            "Test completed: top.yaml (passed)",
        ):
            self.assertIn(message, logs.getvalue())

    async def test_summary_written_only_when_each_suite_finishes(self):
        observed = []

        async def stream(*args):
            top = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
            nested = yaml.safe_load((self.results_dir / "nested_results.yaml").read_text())
            self.assertNotIn("summary", top)
            self.assertNotIn("summary", nested)
            self.assertEqual(top["includes"][-1]["status"], "running")
            self.assertEqual(nested["includes"][-1]["status"], "running")
            observed.append(top)
            yield {"type": "text", "content": "Hello"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text(
                "- use: github_copilot\n  session: s\n  run:\n    - ask: Hello\n"
            )
            (root / "nested.yaml").write_text("- include: child.yaml\n- include: child.yaml\n")
            (root / "top.yaml").write_text("- include: nested.yaml\n")
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(root / "top.yaml")
            self.assertEqual(len(observed), 2)
            self.assertEqual(testing_engine._suite_summary(result)["passed"], 1)
            self.assertEqual(list(result)[-1], "summary")
            nested = yaml.safe_load((self.results_dir / "nested_results.yaml").read_text())
            self.assertEqual(testing_engine._suite_summary(nested)["passed"], 2)
            self.assertEqual(list(nested)[-1], "summary")

    async def test_reference_comparison_in_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            (root / "tests" / "CASE.yaml").write_text(
                "- sessions\n- validators: [validate-text, validate-text-llm]\n"
            )
            top = root / "top.yaml"
            top.write_text("- include: tests/CASE.yaml\n- include: tests/CASE.yaml\n")
            reference = root / "REF" / "tests" / "CASE_results.yaml"
            reference.parent.mkdir(parents=True)
            for mode in ("match", "mismatch", "missing", "error"):
                with self.subTest(mode=mode):
                    if mode == "missing":
                        reference.unlink()
                    else:
                        reference.write_text({
                            "match": "{global_sessions_1: []}\n",
                            "mismatch": "global_sessions_1: [{github_copilot: cli-different}]\n",
                            "error": "[invalid",
                        }[mode])
                    with patch.object(testing_engine, "REF_DIR", root / "REF"):
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = await testing_engine.run_test_file(top)
                            self.assertEqual(len(result["includes"]), 2)
                    result = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
                    summary = result["includes"][0]
                    text = summary["validators"]["validate-text"]
                    self.assertEqual(text["status"], mode)
                    self.assertEqual(text["ref_file"], str(reference))
                    verdict = summary["validators"]["validate-text-llm"]
                    self.assertNotIn("text_compare", verdict)
                    self.assertEqual(verdict["status"],
                                     "not_run" if mode in {"missing", "error"} else "match")
                    self.assertEqual(verdict["ref_file"], str(reference))
                    self.assertEqual(
                        testing_engine._suite_summary(result)["table"][0]["overall"],
                        "passed" if mode == "match" else "failed",
                    )
                    for key in ("llm_compare", "text_compare", "ref_file"):
                        self.assertNotIn(key, summary)
                    self.assertEqual(summary["status"], "passed")
                    self.assertNotIn("error", summary)
                    self.assertEqual(len(result["includes"]), 2)

    async def test_reference_failures_complete_suite_before_cli_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text("- sessions\n- validators: [validate-text, validate-text-llm]\n")
            top = root / "top.yaml"
            top.write_text("- include: child.yaml\n- include: child.yaml\n")
            completed = subprocess.run(
                [sys.executable, "-c",
                 "from pathlib import Path; from src import testing_engine; "
                 f"testing_engine.RESULTS_DIR = Path({str(self.results_dir)!r}); "
                 f"testing_engine.REF_DIR = Path({str(root / 'REF')!r}); testing_engine.run()",
                 "--test", str(top)],
                capture_output=True, text=True,
                cwd=Path(testing_engine.__file__).resolve().parent.parent,
            )
            self.assertEqual(completed.returncode, 1)
            self.assertNotIn("Traceback", completed.stderr)
            summary = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
            self.assertEqual(len(summary["includes"]), 2)
            self.assertTrue(all(item["status"] == "passed" for item in summary["includes"]))
            for item in summary["includes"]:
                self.assertEqual(item["validators"]["validate-text"]["status"], "missing")
                self.assertEqual(item["validators"]["validate-text-llm"]["status"], "not_run")

    def test_execution_and_reference_status_are_independent(self):
        for comparison in ("mismatch", "not_run", "error"):
            self.assertTrue(testing_engine._has_failed_includes({
                "includes": [{"status": "passed", "validators": {
                    "validate-text-llm": {"status": comparison},
                }}]
            }))
        for text_status in ("mismatch", "missing", "error", "not_run"):
            self.assertTrue(testing_engine._has_failed_includes({
                "includes": [{"status": "passed", "validators": {
                    "validate-text": {"status": text_status}, "validate-text-llm": {"status": "match"},
                }}]
            }))
        self.assertFalse(testing_engine._has_failed_includes({
            "includes": [{"status": "passed", "validators": {
                "validate-text": {"status": "match"}, "validate-text-llm": {"status": "match"},
            }}]
        }))
        self.assertTrue(testing_engine._has_failed_includes({
            "session": {"includes": [{
                "status": "passed", "validators": {"validate-text-llm": {"status": "match"}},
                "subtests_ref_failed": True
            }]}
        }))

    async def test_copilot_comparison_errors_continue_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text("- sessions\n- validators: [validate-text-llm]\n")
            top = root / "top.yaml"
            top.write_text("- include: child.yaml\n- include: child.yaml\n")
            for copilot_status in ("match", "mismatch", "error"):
                with self.subTest(copilot=copilot_status):
                    with patch.object(
                        compilot_semantic_judge, "compare_files", new_callable=AsyncMock
                    ) as copilot:
                        if copilot_status == "error":
                            copilot.side_effect = TimeoutError("Copilot request timed out")
                        else:
                            verdict = "equivalent" if copilot_status == "match" else "not equivalent"
                            copilot.return_value = (
                                f"Verdict: {verdict}\n"
                                "Summary: Comparison explanation\n"
                                "Differences: none" if copilot_status == "match"
                                else f"Verdict: {verdict}\n"
                                "Summary: Different answers\n"
                                "Differences: Different answers"
                            )
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = await testing_engine.run_test_file(top)
                        self.assertEqual(copilot.call_count, 2)
                    self.assertEqual(len(result["includes"]), 2)
                    for item in result["includes"]:
                        self.assertEqual(item["status"], "passed")
                        verdict = item["validators"]["validate-text-llm"]
                        self.assertNotIn("text_compare", verdict)
                        self.assertEqual(verdict["status"], copilot_status)
                        self.assertEqual(verdict["model"], "github_copilot")
                        for key in ("llm_compare", "text_compare", "ref_file"):
                            self.assertNotIn(key, item)
                    self.assertEqual(testing_engine._has_failed_includes(result), copilot_status != "match")
                    self.assertEqual(testing_engine._suite_summary(result)["passed"], 2 if copilot_status == "match" else 0)
                    self.assertEqual(testing_engine._suite_summary(result)["failed"], 0 if copilot_status == "match" else 2)
                    self.assertEqual(testing_engine._suite_summary(result)["running"], 0)
                    for row in testing_engine._suite_summary(result)["table"]:
                        self.assertEqual(row["execution"], "passed")
                        self.assertEqual(row["validators"], {"validate-text-llm": copilot_status})
                        self.assertNotIn("text_compare", row)
                        self.assertNotIn("llm_compare", row)
                        self.assertEqual(row["overall"], "passed" if copilot_status == "match" else "failed")
                    self.assertEqual(yaml.safe_load((self.results_dir / "top_results.yaml").read_text()), result)

    def test_suite_summary_mixed_statuses_and_nested_scopes(self):
        entries = [
            {"test": "equivalent.yaml", "status": "passed",
             "validators": {"validate-text-llm": {"status": "match"}}},
            {"test": "different.yaml", "status": "passed",
             "validators": {"validate-text": {"status": "match"}, "validate-text-llm": {"status": "mismatch"}}},
            {"test": "timeout.yaml", "status": "passed",
             "validators": {"validate-text-llm": {"status": "error"}}},
            {"test": "missing.yaml", "status": "passed",
             "validators": {"validate-text-llm": {"status": "not_run"}}},
            {"test": "broken.yaml", "status": "failed"},
            {"test": "nested.yaml", "status": "passed",
             "validators": {"validate-text-llm": {"status": "match"}}, "subtests_ref_failed": True},
            {"test": "active.yaml", "status": "running"},
        ]
        summary = testing_engine._suite_summary({
            "includes": entries[:3], "session": {"includes": entries[3:]},
            "summary": {"table": [{"test": "stale.yaml"}]},
        })
        self.assertEqual(
            {key: value for key, value in summary.items() if key != "table"},
            {"total": 7, "passed": 1, "failed": 5, "running": 1},
        )
        self.assertEqual([row["test"] for row in summary["table"]], [item["test"] for item in entries])
        self.assertEqual(
            [row["overall"] for row in summary["table"]],
            ["passed", "failed", "failed", "failed", "failed", "failed", "running"],
        )

    def test_summary_lists_every_validator_and_fails_on_any_unsuccessful_verdict(self):
        for failed_validator in ("validate-sessions", "validate-text-llm", "future-validator"):
            for status in ("failed", "mismatch", "error", "not_run", "skipped", None):
                with self.subTest(validator=failed_validator, status=status):
                    validators = {
                        "validate-sessions": {"status": "passed"},
                        "validate-text-llm": {"status": "match"},
                        "future-validator": {"status": "passed"},
                    }
                    validators[failed_validator] = {} if status is None else {"status": status}
                    result = {"includes": [{
                        "test": "CASE.yaml", "status": "passed", "validators": validators,
                    }]}
                    self.assertTrue(testing_engine._has_failed_includes(result))
                    summary = testing_engine._suite_summary(result)
                    self.assertEqual(summary["failed"], 1)
                    row = summary["table"][0]
                    self.assertEqual(row["execution"], "passed")
                    self.assertEqual(row["overall"], "failed")
                    self.assertEqual(row["validators"], {
                        name: verdict.get("status", "not_run")
                        for name, verdict in validators.items()
                    })

        result = {"includes": [{
            "test": "CASE.yaml", "status": "passed", "validators": {
                "validate-sessions": {"status": "passed"}, "validate-text-llm": {"status": "match"},
            },
        }]}
        self.assertFalse(testing_engine._has_failed_includes(result))
        self.assertEqual(testing_engine._suite_summary(result)["passed"], 1)

    async def test_suite_failed_validator_lists_all_verdicts_and_sets_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text(
                "- validators: [validate-sessions, validate-text-llm]\n"
            )
            top = root / "top.yaml"
            top.write_text("- include: child.yaml\n")
            completed = subprocess.run(
                [sys.executable, "-c",
                 "from pathlib import Path; from src import testing_engine; "
                 f"testing_engine.RESULTS_DIR = Path({str(self.results_dir)!r}); "
                 f"testing_engine.REF_DIR = Path({str(root / 'REF')!r}); testing_engine.run()",
                 "--test", str(top)],
                capture_output=True, text=True,
                cwd=Path(testing_engine.__file__).resolve().parent.parent,
            )
            self.assertEqual(completed.returncode, 1)
            self.assertNotIn("Traceback", completed.stderr)
            saved = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
            self.assertEqual(testing_engine._suite_summary(saved)["failed"], 1)
            self.assertEqual(testing_engine._suite_summary(saved)["passed"], 0)
            self.assertEqual(testing_engine._suite_summary(saved)["table"][0]["validators"], {
                "validate-sessions": "failed", "validate-text-llm": "not_run",
            })
            self.assertEqual(testing_engine._suite_summary(saved)["table"][0]["overall"], "failed")

    async def test_execution_failure_lists_all_unrun_validators(self):
        async def stream(*args):
            yield {"type": "error", "content": "provider failed"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.yaml").write_text(
                "- validators: [validate-sessions, validate-text-llm]\n"
                "- use: github_copilot\n  session: s\n  run:\n    - ask: Hello\n"
            )
            top = root / "top.yaml"
            top.write_text("- include: child.yaml\n")
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with self.assertRaisesRegex(RuntimeError, "provider failed"):
                    await testing_engine.run_test_file(top)
            saved = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
            self.assertEqual(testing_engine._suite_summary(saved)["table"][0]["validators"], {
                "validate-sessions": "failed", "validate-text-llm": "not_run",
            })
            self.assertEqual(testing_engine._suite_summary(saved)["table"][0]["overall"], "failed")
            child = yaml.safe_load((self.results_dir / "child_results.yaml").read_text())
            self.assertEqual(set(child["validators"]), {"validate-sessions", "validate-text-llm"})

    def test_summary_output_label_is_reserved(self):
        for document in (
            [{"sessions": "summary"}],
            [{"use": "github_copilot", "session": "summary", "run": []}],
            [{"use": "github_copilot", "session": "s", "run": [{"ask": "Hello -> summary"}]}],
        ):
            with self.subTest(document=document):
                with self.assertRaisesRegex(ValueError, "unique"):
                    testing_engine._yaml_steps(document)

    def test_reference_comparison_ignores_session_ids_only(self):
        reference_dir = self.results_dir.parent / "REF"
        reference_dir.mkdir()
        actual = self.results_dir / "CASE_results.yaml"
        reference = reference_dir / actual.name
        actual.write_text("sessions: [{github_copilot: cli-actual}]\n")
        reference.write_text("sessions: [{github_copilot: cli-reference}]\n")

        def compare(path):
            return validators.TextValidator().check(validators.ValidationContext(
                steps=[], results=None, result_path=path, reference_path=reference,
                providers=testing_engine.KNOWN_LM_TYPES,
            ))["status"]

        self.assertEqual(compare(actual), "match")
        self.assertIn("cli-actual", actual.read_text())
        for content in (
            "sessions: [{claude_sdk_agent: cli-reference}]\n",
            "sessions: []\n",
            "sessions: [{github_copilot: cli-reference}, {github_copilot: cli-other}]\n",
            "sessions: [{github_copilot: cli-reference}]\nreply: changed\n",
        ):
            reference.write_text(content)
            self.assertEqual(compare(actual), "mismatch")
        actual.write_text("reply: cli-actual\n")
        reference.write_text("reply: cli-reference\n")
        self.assertEqual(compare(actual), "mismatch")
        actual.write_text("nested: {session_id: cli-actual}\n")
        reference.write_text("nested: {session_id: cli-reference}\n")
        self.assertEqual(compare(actual), "match")

    async def test_include_fragment_reuses_session_and_resumes_output_scope(self):
        queried = []

        async def stream(agent, query, provider, session_id):
            queried.append(session_id)
            yield {"type": "text", "content": query}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "parts").mkdir()
            (root / "parts" / "inner.yaml").write_text("- ask: Inside -> inside\n- sessions\n")
            (root / "fragment.yaml").write_text("- include: parts/inner.yaml\n- ask: Fragment -> fragment\n")
            (root / "top.yaml").write_text(yaml.safe_dump([{
                "use": "github_copilot", "session": "outer", "run": [
                    {"ask": "Before -> before"},
                    {"include": "fragment.yaml"},
                    {"ask": "After -> after"},
                    "sessions",
                ],
            }, "sessions"]))
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(root / "top.yaml")
            self.assertEqual(len(set(queried)), 1)
            self.assertEqual(result["outer"]["after"], {"ask": "After", "reply": "After"})
            self.assertEqual(testing_engine._suite_summary(result)["total"], 1)
            self.assertEqual(testing_engine._suite_summary(result)["passed"], 1)
            self.assertEqual(result["global_sessions_1"], [])
            inner = yaml.safe_load((self.results_dir / "parts" / "inner_results.yaml").read_text())
            self.assertEqual(inner["inside"], {"ask": "Inside", "reply": "Inside"})
            self.assertEqual(len(inner["sessions"]), 1)
            fragment = yaml.safe_load((self.results_dir / "fragment_results.yaml").read_text())
            self.assertEqual(fragment["fragment"], {"ask": "Fragment", "reply": "Fragment"})
            self.assertEqual(fragment["includes"][0]["status"], "passed")
            self.assertEqual(testing_engine._suite_summary(fragment)["total"], 1)
            self.assertEqual(self.cache, {})

    async def test_include_preflight_and_failure_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            top = root / "top.yaml"
            child = root / "child.yaml"
            for reference, error in (("missing.yaml", OSError), ("top.yaml", ValueError)):
                top.write_text(f"- include: {reference}\n")
                with self.assertRaises(error):
                    await testing_engine.run_test_file(top)
                self.assertEqual(self.cache, {})
            top.write_text("- include: child.yaml\n")
            child.write_text("- include: top.yaml\n")
            with self.assertRaisesRegex(ValueError, "cycle"):
                await testing_engine.run_test_file(top)
            child.write_text("- use: github_copilot\n  session: s\n  run:\n    - ask: Hello\n")

            async def stream(*args):
                yield {"type": "error", "content": "failed query"}

            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with self.assertRaisesRegex(RuntimeError, "failed query"):
                    await testing_engine.run_test_file(top)
            result = yaml.safe_load((self.results_dir / "top_results.yaml").read_text())
            self.assertEqual(result["includes"][0]["status"], "failed")
            self.assertIn("failed query", result["includes"][0]["error"])
            self.assertEqual(testing_engine._suite_summary(result)["failed"], 1)
            self.assertEqual(testing_engine._suite_summary(result)["table"][0], {
                "test": "child.yaml", "execution": "failed",
                "validators": {}, "overall": "failed",
            })
            self.assertEqual(self.cache, {})

    async def test_numbered_yaml_variations(self):
        created = []

        async def get_agent(provider, session_id):
            created.append(session_id)
            agent = SimpleNamespace(running=True)
            self.cache[(provider, session_id)] = agent
            return agent

        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Answer: "}
            yield {"type": "text", "content": query}

        def check_steps(steps, result, active):
            for step in steps:
                if "session" in step:
                    session_id = created.pop(0)
                    check_steps(step["steps"], result[step["session"]], [
                        *active, {"github_copilot": session_id},
                    ])
                elif "query" in step:
                    self.assertEqual(result[step["save_as"]], {
                        "ask": step["query"], "reply": "Answer: " + step["query"],
                        "stream_data": True,
                    })
                else:
                    self.assertCountEqual(result[step["save_as"]], active)

        def query_labels(steps):
            for step in steps:
                if "session" in step:
                    yield from query_labels(step["steps"])
                elif "query" in step:
                    yield step["save_as"]

        for number in range(1, 11):
            filename = f"TEST{number}.yaml"
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / filename
                source = (
                    Path(testing_engine.__file__).resolve().parent.parent
                    / "tests" / "sessions_test" / filename
                ).read_text()
                path.write_text(source)
                steps = testing_engine._yaml_steps(yaml.safe_load(source))
                labels = list(query_labels(steps["steps"]))
                self.assertEqual(labels, [f"query{i}" for i in range(1, len(labels) + 1)])
                with patch.object(testing_engine, "get_agent", side_effect=get_agent):
                    with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                        with contextlib.redirect_stdout(io.StringIO()):
                            result = await testing_engine.run_test_file(path)
                self.assertEqual(yaml.safe_load((self.results_dir / f"TEST{number}_results.yaml").read_text()), result)
                check_steps(steps["steps"], result, [])
                self.assertEqual(created, [])
                self.assertEqual(self.cache, {})

    async def check_example_file(self, filename, *, nested):
        async def stream(agent, query, provider, session_id):
            yield {"type": "text", "content": "Hi! "}
            yield {"type": "text", "content": "\U0001f44b"}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / filename
            path.write_text(
                (
                    Path(testing_engine.__file__).resolve().parent.parent
                    / "tests" / "sessions_test" / filename
                ).read_text()
            )
            destination = self.results_dir / f"{path.stem}_results.yaml"
            for _ in range(2):
                output = io.StringIO()
                with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                    with contextlib.redirect_stdout(output):
                        result = await testing_engine.run_test_file(path)
                self.assertEqual(yaml.safe_load(output.getvalue()), result)
                self.assertEqual(yaml.safe_load(destination.read_text()), result)
                self.assertIn("\U0001f44b", destination.read_text())
                self.assertEqual(list(result), [
                    "session1", "global_sessions_1", "session2", "global_sessions_2", "validators"
                ])
                self.assertEqual(result["validators"]["validate-sessions"], "passed")
                self.assertEqual(result["session1"]["query1"], {
                    "ask": "Reply with a short greeting.", "reply": "Hi! \U0001f44b",
                    "stream_data": True,
                })
                self.assertEqual(result["session1"]["query2"], {
                    "ask": "What did I ask you previously?", "reply": "Hi! \U0001f44b",
                    "stream_data": True,
                })
                self.assertEqual(result["session2"]["query5" if nested else "query3"], {
                    "ask": "What is 2 + 2?", "reply": "Hi! \U0001f44b",
                    "stream_data": True,
                })
                self.assertEqual(len(result["session1"]["sessions"]), 1)
                self.assertTrue(result["session1"]["sessions"][0]["github_copilot"].startswith("cli-"))
                self.assertEqual(result["global_sessions_1"], [])
                self.assertEqual(result["global_sessions_2"], [])
                if nested:
                    outer = result["session1"]
                    self.assertEqual(len(outer["nested_session"]["both_sessions"]), 2)
                    self.assertEqual(outer["resumed_sessions"], outer["sessions"])
                    self.assertEqual(outer["query4"], {
                        "ask": "What did I ask you previously?", "reply": "Hi! \U0001f44b",
                        "stream_data": True,
                    })
        self.assertEqual(self.cache, {})
        self.assertEqual(self.closed.await_count, 6 if nested else 4)

    async def test_yaml_nested_sessions_resume_outer_and_close_in_order(self):
        calls = []
        queried_agents = []
        closed = []

        async def stream(agent, query, provider, session_id):
            calls.append((session_id, query))
            queried_agents.append(agent)
            yield {"type": "text", "content": query}

        async def close(agent):
            closed.append(agent)

        document = [{
            "use": "github_copilot", "session": "outer", "run": [
                {"ask": "first -> before"},
                {"use": "github_copilot", "session": "inner", "run": [
                    {"ask": "second -> nested"}, "sessions -> both",
                ]},
                {"ask": "third -> after"},
                "sessions -> remaining",
            ],
        }, "sessions"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yaml"
            path.write_text(yaml.safe_dump(document))
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with patch.object(testing_engine, "_close_cached_agent", side_effect=close):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = await testing_engine.run_test_file(path)
            self.assertEqual(yaml.safe_load((self.results_dir / "TEST_results.yaml").read_text()), result)
        self.assertEqual(calls[0][0], calls[2][0])
        self.assertNotEqual(calls[0][0], calls[1][0])
        self.assertEqual(len(result["outer"]["inner"]["both"]), 2)
        self.assertEqual(result["outer"]["remaining"], [{"github_copilot": calls[0][0]}])
        self.assertEqual(result["outer"]["after"], {"ask": "third", "reply": "third"})
        self.assertEqual(result["global_sessions_1"], [])
        self.assertEqual(len(closed), 2)
        self.assertIs(closed[0], queried_agents[1])
        self.assertIs(closed[1], queried_agents[0])
        self.assertEqual(self.cache, {})

    async def test_yaml_summarize_records_session_summary(self):
        calls = []

        async def stream(agent, query, provider, session_id):
            calls.append((session_id, query))
            if query == testing_engine.SUMMARIZE_PROMPT:
                yield {"type": "text", "content": "You asked me to "}
                yield {"type": "text", "content": "remember blue. "}
            else:
                yield {"type": "text", "content": "ok"}

        source = (
            "- use: github_copilot\n  session: s\n  run:\n"
            "    - ask: Remember blue. -> q1\n"
            "    - summarize\n"
            "    - summarize -> later\n"
            "    - summarize: third\n      id: 9\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yaml"
            path.write_text(source)
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with contextlib.redirect_stdout(io.StringIO()):
                    result = await testing_engine.run_test_file(path)
            self.assertEqual(yaml.safe_load((self.results_dir / "TEST_results.yaml").read_text()), result)
        expected = {"summary": "You asked me to remember blue."}
        self.assertEqual(result["s"]["conversation_summary"], expected)
        self.assertEqual(result["s"]["later"], expected)
        self.assertEqual(result["s"]["third"], expected)
        self.assertEqual({session_id for session_id, _ in calls}, {calls[0][0]})
        self.assertEqual([query for _, query in calls[1:]], [testing_engine.SUMMARIZE_PROMPT] * 3)

    async def test_yaml_summarize_validation_and_errors(self):
        invalid = [
            "- summarize",
            "- use: github_copilot\n  session: s\n  run:\n    - summarize\n    - summarize",
            "- use: github_copilot\n  session: s\n  run:\n    - summarize: ''",
            "- use: github_copilot\n  session: s\n  run:\n    - summarize: true\n      ask: hi",
            "- use: github_copilot\n  session: s\n  run:\n    - summarize -> summary",
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yaml"
            for source in invalid:
                with self.subTest(source=source):
                    path.write_text(source)
                    with self.assertRaises(ValueError):
                        await testing_engine.run_test_file(path)
                    self.assertEqual(self.cache, {})
            path.write_text("- use: github_copilot\n  session: s\n  run:\n    - summarize\n")
            for events, message in (
                ([{"type": "error", "content": "auth failed"}], "auth failed"),
                ([{"type": "text", "content": "  "}], "no text"),
            ):
                async def stream(*args, events=events):
                    for event in events:
                        yield event

                with self.subTest(message=message):
                    with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                        with self.assertRaisesRegex(RuntimeError, message):
                            await testing_engine.run_test_file(path)
                    self.assertEqual(self.cache, {})

    async def test_yaml_nested_failure_closes_both_sessions(self):
        document = [{
            "use": "github_copilot", "session": "outer", "run": [{
                "use": "github_copilot", "session": "inner", "run": [{"ask": "hello"}],
            }],
        }]
        async def stream(*args):
            raise RuntimeError("nested failure")
            yield

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yaml"
            path.write_text(yaml.safe_dump(document))
            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                with self.assertRaisesRegex(RuntimeError, "nested failure"):
                    await testing_engine.run_test_file(path)
        self.assertEqual(self.cache, {})
        self.assertEqual(self.closed.await_count, 2)

    async def test_yaml_validation_ids_comments_and_provider_errors(self):
        invalid = [
            "- ask: hello", "- use: invalid\n  session: s\n  run: []",
            "- use: github_copilot\n  session: s\n  run:\n    - ask: hi -> same\n    - sessions -> same",
            "- sessions\n- use: github_copilot\n  session: global_sessions_1\n  run: []",
            "- sessions: true\n  id: bad",
            "- sessions: true\n  id: 1\n- sessions: true\n  id: 1",
            "- sessions: true\n  typo: true",
            "- use: github_copilot\n  session: s\n  run:\n"
            "    - ask: hello -> inner\n"
            "    - use: github_copilot\n      session: inner\n      run: []",
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yml"
            for source in invalid:
                with self.subTest(source=source):
                    path.write_text(source)
                    with self.assertRaises(ValueError):
                        await testing_engine.run_test_file(path)
                    self.assertEqual(self.cache, {})
            path.write_text(
                "# comment\n- use: github_copilot\n  session: s\n  id: 10\n"
                "  run:\n    - ask: 'Explain #define -> reply'\n      id: 20\n"
            )

            async def stream(*args):
                yield {"type": "error", "content": "authentication failed"}

            with patch.object(testing_engine, "_provider_event_stream", side_effect=stream) as provider:
                with self.assertRaisesRegex(RuntimeError, "authentication failed"):
                    await testing_engine.run_test_file(path)
                self.assertEqual(provider.call_args.args[1], "Explain #define")
            self.assertEqual(self.cache, {})

    async def test_yaml_cli_and_empty_test(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.yaml"
            path.write_text("- sessions\n- sessions\n")
            completed = subprocess.run(
                [sys.executable, "-c",
                 "from pathlib import Path; from src import testing_engine; "
                 f"testing_engine.RESULTS_DIR = Path({str(self.results_dir)!r}); testing_engine.run()",
                 "--test", str(path)],
                capture_output=True, text=True, check=True,
                cwd=Path(testing_engine.__file__).resolve().parent.parent,
            )
            self.assertTrue((self.results_dir / "TEST_results.yaml").exists())
            self.assertFalse(path.with_name("TEST_results.yaml").exists())
            self.assertEqual(yaml.safe_load(completed.stdout), {
                "global_sessions_1": [], "global_sessions_2": []
            })
            path.write_text("[]")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(await testing_engine.run_test_file(path), {})
            self.assertEqual(yaml.safe_load((self.results_dir / "TEST_results.yaml").read_text()), {})

    async def test_grouped_validation_before_creating_sessions(self):
        invalid_steps = [
            [{"query": "hello"}],
            [{"session": "s", "steps": [{"query": ""}]}],
            [{"session": "s", "provider": "invalid", "steps": []}],
            [{"active_sessions": False}],
            [{"active_sessions": True, "dump": "yes"}],
            [{"active_sessions": True, "save_as": 5}],
            [{"active_sessions": True, "typo": True}],
            [{"session": "s", "steps": []}, {"session": "s", "steps": []}],
            [{"session": "s", "steps": {}}],
            [{"active_sessions": True, "id": ""}],
            [{"active_sessions": True, "id": "1"}],
            [{"active_sessions": True, "id": True}],
            [{"active_sessions": True, "id": 0}],
            [{"active_sessions": True, "id": -1}],
            [{"active_sessions": True, "id": 1.5}],
            [{"active_sessions": True, "id": 1}, {"active_sessions": True, "id": 1}],
            [{"session": "s", "id": 1, "steps": [{"active_sessions": True, "id": 1}]}],
            [{"active_sessions": True, "id": 2}, {"active_sessions": True}],
        ]
        for steps in invalid_steps:
            with self.subTest(steps=steps):
                with self.assertRaises(ValueError):
                    await self.run_commands({"steps": steps})
                self.assertEqual(self.cache, {})

    async def test_grouped_failure_closes_nested_sessions_and_preserves_existing(self):
        existing = await testing_engine.create_session()
        async def broken_stream(*args):
            raise RuntimeError("stream failed")
            yield

        with patch.object(testing_engine, "_provider_event_stream", side_effect=broken_stream):
            with self.assertRaisesRegex(RuntimeError, r"steps\[1\].*stream failed"):
                await self.run_commands({"steps": [
                    {"session": "outer", "steps": [
                        {"session": "inner", "steps": [{"query": "hello"}]}
                    ]}
                ]})
        self.assertEqual(testing_engine.active_sessions(), [
            {"session_id": existing, "lm_type": "github_copilot"}
        ])
        self.assertEqual(self.closed.await_count, 2)

    async def test_grouped_dump_reset_and_results(self):
        document = {"steps": [
            {"id": 10, "session": "s", "steps": [
                {"id": 20, "active_sessions": True, "dump": True}
            ]},
            {"active_sessions": True, "dump": True},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.json"
            destination = self.results_dir / "TEST_results.json"
            path.write_text(json.dumps(document))
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()):
                    records = await testing_engine.run_test_file(path)
                self.assertEqual(json.loads(destination.read_text()), [
                    {"id": 20, "type": "ACTIVE_SESSIONS", "result": records[1]["result"]},
                    {"id": 3, "type": "ACTIVE_SESSIONS", "result": []},
                ])
                self.assertEqual([record["id"] for record in records], [
                    10, 20, 10, 3
                ])
        self.assertEqual(self.cache, {})

    async def test_dump_commands_reset_then_append_each_run(self):
        events = [{"type": "text", "content": "Hello"}, {"type": "tool_call", "name": "lookup"}]

        async def stream(*args):
            for event in events:
                yield event

        commands = [
            "s = CREATE_SESSION",
            "sessions = ACTIVE_SESSIONS",
            "reply = POST_QUERY(s, 'hello')",
            "DUMP_ACTIVE_SESSIONS(sessions)",
            "DUMP_REPLY(reply)",
            "DESTROY_SESSION(s)",
            "empty = ACTIVE_SESSIONS",
            "DUMP_ACTIVE_SESSIONS(empty)",
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.json"
            destination = self.results_dir / "TEST_results.json"
            path.write_text(json.dumps(commands))
            destination.write_text("old results replaced on first dump")
            for _ in range(2):
                with patch.object(testing_engine, "_provider_event_stream", side_effect=stream):
                    with contextlib.redirect_stdout(io.StringIO()):
                        results = await testing_engine.run_test_file(path)
                self.assertEqual(json.loads(destination.read_text()), [
                    {"type": "ACTIVE_SESSIONS", "result": results[1]["result"]},
                    {"type": "POST_QUERY", "result": events},
                    {"type": "ACTIVE_SESSIONS", "result": []},
                ])
                self.assertEqual(results[3]["result"], str(destination))
                self.assertEqual(self.cache, {})

    async def test_dump_is_opt_in_and_persists_after_later_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.json"
            destination = self.results_dir / "TEST_results.json"
            destination.write_text("unchanged")
            path.write_text(json.dumps(["ACTIVE_SESSIONS"]))
            with contextlib.redirect_stdout(io.StringIO()):
                await testing_engine.run_test_file(path)
            self.assertEqual(destination.read_text(), "unchanged")
            path.write_text(json.dumps([
                "s = CREATE_SESSION", "sessions = ACTIVE_SESSIONS",
                "DUMP_ACTIVE_SESSIONS(sessions)", "UNKNOWN",
            ]))
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "step 4"):
                    await testing_engine.run_test_file(path)
            self.assertEqual(len(json.loads(destination.read_text())), 1)
            self.assertEqual(self.cache, {})

    def test_dump_python_api_and_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "results.json"
            testing_engine.dump_reply([], destination, append=False)
            testing_engine.dump_active_sessions([], destination)
            self.assertEqual(len(json.loads(destination.read_text())), 2)
            testing_engine.dump_reply([], destination, step_id=42)
            self.assertEqual(json.loads(destination.read_text())[-1], {
                "id": 42, "type": "POST_QUERY", "result": []
            })
            with self.assertRaises(ValueError):
                testing_engine.dump_reply("invalid", destination)
            with self.assertRaises(TypeError):
                testing_engine.dump_reply([{"value": object()}], destination)
            self.assertEqual(len(json.loads(destination.read_text())), 3)
            destination.write_text("{}")
            with self.assertRaises(ValueError):
                testing_engine.dump_reply([], destination)
            with self.assertRaises(OSError):
                testing_engine.dump_reply([], Path(directory), append=False)

    def test_default_dump_output_creates_results_directory(self):
        self.results_dir.rmdir()
        destination = testing_engine.dump_reply([], append=False)
        self.assertEqual(Path(destination), self.results_dir / "TEST_results.json")
        testing_engine.dump_active_sessions([])
        self.assertEqual(len(json.loads(Path(destination).read_text())), 2)

    async def test_results_mirror_input_directories_and_avoid_filename_collisions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ("tests", "tests/subtests"):
                destination = root / folder / "CASE.yaml"
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text("- sessions\n")
            (root / "top.yaml").write_text(
                "- include: tests/CASE.yaml\n- include: tests/subtests/CASE.yaml\n"
            )
            with patch.object(testing_engine, "PROJECT_DIR", root):
                with contextlib.redirect_stdout(io.StringIO()):
                    suite = await testing_engine.run_test_file(root / "top.yaml")
                    await testing_engine.run_test_file(root / "tests" / "subtests" / "CASE.yaml")
                json_input = root / "tests" / "subtests" / "DUMP.json"
                json_input.write_text(json.dumps([
                    "s = ACTIVE_SESSIONS", "DUMP_ACTIVE_SESSIONS(s)"
                ]))
                with contextlib.redirect_stdout(io.StringIO()):
                    await testing_engine.run_test_file(json_input)
            expected = [
                self.results_dir / "CASE_results.yaml",
                self.results_dir / "subtests" / "CASE_results.yaml",
            ]
            self.assertEqual([Path(item["results_file"]) for item in suite["includes"]], expected)
            for output in expected:
                self.assertEqual(yaml.safe_load(output.read_text()), {"global_sessions_1": []})
            self.assertTrue((self.results_dir / "top_results.yaml").is_file())
            self.assertTrue((self.results_dir / "subtests" / "DUMP_results.json").is_file())
            self.assertFalse((self.results_dir / "tests").exists())

    async def test_cleanup_on_failure_preserves_existing_sessions(self):
        existing = await testing_engine.create_session()
        with self.assertRaisesRegex(RuntimeError, "step 2"):
            await self.run_commands(["s = CREATE_SESSION", "POST_QUERY(missing, 'hello')"])
        self.assertEqual(testing_engine.active_sessions(), [{"session_id": existing, "lm_type": "github_copilot"}])
        self.closed.assert_awaited_once()

    async def test_rejects_arbitrary_code_and_invalid_commands(self):
        for command in (
            "__import__('os').getcwd()",
            "s = CREATE_SESSION; ACTIVE_SESSIONS",
            "s = CREATE_SESSION(unknown='value')",
            "s = CREATE_SESSION(**{})",
            "ACTIVE_SESSIONS = CREATE_SESSION",
            "s = CREATE_SESSION(lm_type='a', lm_type='b')",
        ):
            with self.subTest(command=command):
                with self.assertRaises(RuntimeError):
                    await self.run_commands([command])
                self.assertEqual(self.cache, {})
        with self.assertRaises(ValueError):
            await self.run_commands({"commands": []})

    async def test_keywords_and_automatic_cleanup(self):
        results = await self.run_commands(["s = CREATE_SESSION(lm_type='claude_sdk_agent')", "ACTIVE_SESSIONS"])
        self.assertEqual(results[1]["result"][0]["lm_type"], "claude_sdk_agent")
        self.assertEqual(self.cache, {})
        self.closed.assert_awaited_once()

    async def test_creation_and_stream_failures_are_reported(self):
        with patch.object(testing_engine, "get_agent", side_effect=RuntimeError("authentication failed")):
            with self.assertRaisesRegex(RuntimeError, "authentication failed"):
                await self.run_commands(["s = CREATE_SESSION"])
        self.assertEqual(self.cache, {})

        async def broken_stream(*args):
            yield {"type": "text", "content": "partial"}
            raise RuntimeError("stream failed")

        with patch.object(testing_engine, "_provider_event_stream", side_effect=broken_stream):
            with self.assertRaisesRegex(RuntimeError, "step 2.*stream failed"):
                await self.run_commands(["s = CREATE_SESSION", "POST_QUERY(s, 'hello')"])
        self.assertEqual(self.cache, {})


if __name__ == "__main__":
    unittest.main()
