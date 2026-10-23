"""Tests for the standalone semantic judge."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import HumanMessage, SystemMessage

from src import semantic_judge


class SemanticJudgeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.env_file = Path(directory.name) / ".env"
        self.env_file.write_text(
            "ANTHROPIC_BASE_URL=https://localhost\nANTHROPIC_API_KEY=dummy-test-key\n"
        )
        config = patch.object(semantic_judge, "ENV_FILE", self.env_file)
        config.start()
        self.addCleanup(config.stop)

    def test_default_model_is_model_name(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "result.yaml"
            source.write_text("{}")
            with patch.object(semantic_judge, "init_chat_model") as chat:
                chat.return_value.with_structured_output.return_value.invoke.return_value = (
                    semantic_judge.ComparisonVerdict(equivalent=True, reason="Same", differences=[])
                )
                semantic_judge.compare_files(source, source)
                self.assertEqual(chat.call_args.kwargs["model"], semantic_judge.model_name)
                self.assertEqual(chat.call_args.kwargs["model_provider"], "anthropic")

    def test_endpoint_from_dotenv_and_override_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "result.yaml"
            source.write_text("{}")
            env_file = Path(directory) / ".env"
            env_file.write_text(
                "ANTHROPIC_BASE_URL=https://localhost\nANTHROPIC_API_KEY=dummy-test-key\n"
            )
            verdict = semantic_judge.ComparisonVerdict(
                equivalent=True, reason="Same", differences=[]
            )
            with patch.dict(os.environ, {}, clear=True):
                with patch.object(semantic_judge, "ENV_FILE", env_file):
                    with patch.object(semantic_judge, "init_chat_model") as chat:
                        chat.return_value.with_structured_output.return_value.invoke.return_value = verdict
                        semantic_judge.compare_files(source, source, model="claude-test-model")
                        self.assertEqual(chat.call_args.kwargs["base_url"], "https://localhost")
                        self.assertNotIn("ANTHROPIC_API_KEY", os.environ)
                        self.assertEqual(chat.call_args.kwargs["api_key"], "dummy-test-key")
                        os.environ["ANTHROPIC_BASE_URL"] = "https://environment-must-not-be-used"
                        os.environ["ANTHROPIC_API_KEY"] = "shell-key-must-not-be-used"
                        semantic_judge.compare_files(source, source, model="claude-test-model")
                        self.assertEqual(chat.call_args.kwargs["base_url"], "https://localhost")
                        self.assertEqual(chat.call_args.kwargs["api_key"], "dummy-test-key")
                        semantic_judge.compare_files(
                            source, source, model="claude-test-model", base_url="https://override"
                        )
                        self.assertEqual(chat.call_args.kwargs["base_url"], "https://override")
                        env_file.write_text("ANTHROPIC_API_KEY=dummy-test-key\n")
                        with self.assertRaisesRegex(ValueError, "ANTHROPIC_BASE_URL"):
                            semantic_judge.compare_files(source, source, model="claude-test-model")

    def test_openai_model_uses_openai_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "result.yaml"
            source.write_text("{}")
            self.env_file.write_text(
                "ENDPOINT_URL=https://openai-compatible/v1\nOPENAI_API_KEY=openai-test-key\n"
            )
            with patch.object(semantic_judge, "init_chat_model") as chat:
                chat.return_value.with_structured_output.return_value.invoke.return_value = (
                    semantic_judge.ComparisonVerdict(equivalent=True, reason="Same", differences=[])
                )
                semantic_judge.compare_files(source, source, model="gpt-oss:120b")
                self.assertEqual(chat.call_args.kwargs["model_provider"], "openai")
                self.assertEqual(chat.call_args.kwargs["base_url"], "https://openai-compatible/v1")
                self.assertEqual(chat.call_args.kwargs["api_key"], "openai-test-key")

    def test_comparison_sends_files_and_system_prompt(self):
        verdict = semantic_judge.ComparisonVerdict(
            equivalent=True, reason="Equivalent greetings", differences=[]
        )
        with tempfile.TemporaryDirectory() as directory:
            reference = Path(directory) / "reference.yaml"
            actual = Path(directory) / "actual.yaml"
            reference.write_text("reply: Hello!\n", encoding="utf-8")
            actual.write_text("reply: Hi! \U0001f44b\n", encoding="utf-8")
            with patch.object(semantic_judge, "init_chat_model") as chat:
                judge = chat.return_value.with_structured_output.return_value
                judge.invoke.return_value = verdict
                result = semantic_judge.compare_files(
                    reference, actual, model="claude-test-model", base_url="https://localhost"
                )
                self.assertIs(result, verdict)
                chat.assert_called_once_with(
                    model="claude-test-model", base_url="https://localhost",
                    model_provider="anthropic", api_key="dummy-test-key",
                    temperature=0, timeout=60, max_retries=0,
                )
                chat.return_value.with_structured_output.assert_called_once_with(
                    semantic_judge.ComparisonVerdict, method="json_schema", strict=True
                )
                messages = judge.invoke.call_args.args[0]
                self.assertIsInstance(messages[0], SystemMessage)
                self.assertEqual(messages[0].content, semantic_judge.SYSTEM_PROMPT)
                self.assertIsInstance(messages[1], HumanMessage)
                self.assertEqual(json.loads(messages[1].content), {
                    "reference_file": reference.read_text(encoding="utf-8"),
                    "actual_file": actual.read_text(encoding="utf-8"),
                })

    def test_missing_dotenv_settings_do_not_fall_back_to_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "result.yaml"
            source.write_text("{}")
            with patch.dict(os.environ, {
                "ANTHROPIC_API_KEY": "shell-key", "ANTHROPIC_BASE_URL": "https://localhost"
            }):
                with patch.object(semantic_judge, "init_chat_model") as chat:
                    for contents in ("", "ANTHROPIC_API_KEY=\n", "ANTHROPIC_API_KEY=   \n"):
                        self.env_file.write_text(contents)
                        with self.assertRaisesRegex(ValueError, "ANTHROPIC_API_KEY"):
                            semantic_judge.compare_files(source, source)
                    self.env_file.unlink()
                    with self.assertRaises(FileNotFoundError):
                        semantic_judge.compare_files(source, source)
                    chat.assert_not_called()

    def test_invalid_inputs_fail_before_model_call(self):
        with patch.object(semantic_judge, "init_chat_model") as chat:
            with self.assertRaises(ValueError):
                semantic_judge.compare_files("missing", "missing", model=" ")
            with self.assertRaises(FileNotFoundError):
                semantic_judge.compare_files("missing", "missing", model="claude-test-model")
            chat.assert_not_called()

    def test_invalid_model_output_and_api_errors_propagate(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "result.yaml"
            source.write_text("{}")
            with patch.object(semantic_judge, "init_chat_model") as chat:
                judge = chat.return_value.with_structured_output.return_value
                judge.invoke.return_value = None
                with self.assertRaises(TypeError):
                    semantic_judge.compare_files(source, source, model="claude-test-model")
                judge.invoke.side_effect = TimeoutError("judge timed out")
                with self.assertRaisesRegex(TimeoutError, "timed out"):
                    semantic_judge.compare_files(source, source, model="claude-test-model")


if __name__ == "__main__":
    unittest.main()
