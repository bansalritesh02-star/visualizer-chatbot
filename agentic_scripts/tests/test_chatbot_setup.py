import contextlib
import io
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import call, patch

from agentic_scripts import chatbot_setup
from agentic_scripts import patch_mcp
from agentic_scripts.patch_mcp import update_mcp_configs


class InitWheelTests(unittest.TestCase):
    def test_init_installs_both_wheels_and_saves_config(self):
        for installed in (False, True):
            with self.subTest(installed=installed), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                design = root / "design"
                design.mkdir()
                config_file = root / ".chatbot" / "config.json"
                chat_wheel = str(root / "chat_package-0.1.0-py3-none-any.whl")
                mcp_wheel = str(root / "visualizer_mcp-0.1.0-py3-none-any.whl")
                config = {"wheel_dir": "/saved/chat", "visualizer_mcp_wheel_dir": "/saved/mcp"}
                args = chatbot_setup.parse_args(["init", str(design)])
                events = []
                with (
                    patch.object(chatbot_setup, "load_config", return_value=config),
                    patch.object(chatbot_setup, "config_path", return_value=str(config_file)),
                    patch.object(chatbot_setup, "prompt_wheel_path", side_effect=[chat_wheel, mcp_wheel]) as prompt,
                    patch.object(chatbot_setup, "is_uv_package_installed", return_value=installed),
                    patch.object(chatbot_setup, "run_cmd", side_effect=lambda *args, **kwargs: events.append("install")) as run,
                    patch.object(chatbot_setup, "update_mcp_configs", side_effect=lambda path: events.append("update")) as update,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(chatbot_setup.cmd_init(args), 0)
                update.assert_called_once_with(str(design))
                self.assertEqual(events, ["install"] * run.call_count + ["update"])
                self.assertEqual(prompt.call_args_list, [
                    call("/saved/chat"), call("/saved/mcp", "visualizer_mcp"),
                ])
                install = run.call_args_list[-1]
                self.assertEqual(install, call([
                    "uv", "pip", "install", "--python", str(design / ".venv" / "bin" / "python"),
                    "--reinstall-package", "chat_package", "--reinstall-package", "visualizer_mcp",
                    chat_wheel, mcp_wheel,
                ], cwd=str(design)))
                self.assertEqual(run.call_count, 1 if installed else 3)
                saved = json.loads(config_file.read_text())
                self.assertEqual(saved["wheel_path"], chat_wheel)
                self.assertEqual(saved["package_name"], "chat_package")
                self.assertEqual(saved["venv_path"], str(design / ".venv"))
                self.assertEqual(saved["design_path"], str(design))
                self.assertEqual(saved["visualizer_mcp_wheel_path"], mcp_wheel)
                self.assertEqual(saved["visualizer_mcp_wheel_dir"], str(root))
                self.assertEqual(saved["visualizer_mcp_package_name"], "visualizer_mcp")
                log = (config_file.parent / "init.log").read_text(encoding="utf-8")
                self.assertIn("Starting initialization", log)
                self.assertIn(chat_wheel, log)
                self.assertIn(mcp_wheel, log)
                self.assertIn("Installed chat_package and visualizer_mcp", log)
                self.assertIn("Updating design MCP configs", log)
                self.assertIn("Saved config to", log)
                self.assertIn("Initialization completed with exit code 0", log)

    def test_failed_install_does_not_update_mcp_configs(self):
        with tempfile.TemporaryDirectory() as design_path:
            args = chatbot_setup.parse_args(["init", design_path])
            with (
                patch.object(chatbot_setup, "load_config", return_value={}),
                patch.object(chatbot_setup, "config_path", return_value=str(Path(design_path) / ".chatbot" / "config.json")),
                patch.object(chatbot_setup, "prompt_wheel_path", side_effect=["/chat.whl", "/mcp.whl"]),
                patch.object(chatbot_setup, "is_uv_package_installed", return_value=True),
                patch.object(chatbot_setup, "run_cmd", side_effect=chatbot_setup.subprocess.CalledProcessError(1, "uv")),
                patch.object(chatbot_setup, "update_mcp_configs") as update,
                patch.object(chatbot_setup, "save_config") as save,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(chatbot_setup.subprocess.CalledProcessError):
                    chatbot_setup.cmd_init(args)
                update.assert_not_called()
                save.assert_not_called()
            log = (Path(design_path) / ".chatbot" / "init.log").read_text(encoding="utf-8")
            self.assertIn("Initialization failed", log)
            self.assertIn("CalledProcessError", log)
            self.assertNotIn("Initialization completed", log)

    def test_init_log_appends_commands_and_mcp_actions(self):
        with tempfile.TemporaryDirectory() as design_path:
            root = Path(design_path)
            config_file = root / ".chatbot" / "config.json"
            (root / "mcp.json").write_text("{}", encoding="utf-8")
            args = chatbot_setup.parse_args(["init", design_path])
            with (
                patch.object(chatbot_setup, "config_path", return_value=str(config_file)),
                patch.object(chatbot_setup, "prompt_wheel_path", side_effect=["/chat.whl", "/mcp.whl"] * 2),
                patch.object(chatbot_setup, "is_uv_package_installed", return_value=True),
                patch.object(chatbot_setup.subprocess, "run", return_value=chatbot_setup.subprocess.CompletedProcess([], 0)),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(chatbot_setup.cmd_init(args), 0)
                self.assertEqual(chatbot_setup.cmd_init(args), 0)
            log = (config_file.parent / "init.log").read_text(encoding="utf-8")
            self.assertEqual(log.count("Starting initialization"), 2)
            self.assertEqual(log.count("Initialization completed with exit code 0"), 2)
            self.assertIn("Running: uv pip install", log)
            self.assertIn("Command completed with exit code 0", log)
            self.assertIn(f"Updated MCP config: {root / 'mcp.json'}", log)
            self.assertIn(f"MCP config already up to date: {root / 'mcp.json'}", log)

    def test_wheel_picker_filters_by_package(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            chat_wheel = root / "chat_package-0.1.0-py3-none-any.whl"
            mcp_wheel = root / "visualizer_mcp-0.1.0-py3-none-any.whl"
            chat_wheel.touch()
            mcp_wheel.touch()
            with patch.object(chatbot_setup, "prompt_path", return_value=directory):
                self.assertEqual(chatbot_setup.prompt_wheel_path(directory), str(chat_wheel))
                self.assertEqual(chatbot_setup.prompt_wheel_path(directory, "visualizer_mcp"), str(mcp_wheel))


class PatchMcpTests(unittest.TestCase):
    def test_custom_template_merges_recursively_without_changing_template(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / "template" / "mcp.json"
            template.parent.mkdir()
            entries = {"custom": {"command": "custom-mcp", "args": []}}
            template.write_text(json.dumps(entries), encoding="utf-8")
            target = root / ".vscode" / "mcp.json"
            target.parent.mkdir()
            target.write_text('{"servers": {"existing": {"command": "existing"}}}', encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(patch_mcp.main([directory, "--template", str(template)]), 0)
            servers = json.loads(target.read_text())["servers"]
            self.assertEqual(servers["custom"], entries["custom"])
            self.assertEqual(servers["existing"], {"command": "existing"})
            self.assertEqual(json.loads(template.read_text()), entries)
            self.assertIn("Updated 1 MCP configuration file(s).", output.getvalue())

    def test_missing_design_returns_error(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(patch_mcp.main([str(Path(directory) / "missing")]), 1)


class UpdateMcpConfigsTests(unittest.TestCase):
    def test_template_entries_are_loaded_on_each_call_and_template_is_unchanged(self):
        with tempfile.TemporaryDirectory() as design_path:
            root = Path(design_path)
            template = root / "template" / "mcp.json"
            template.parent.mkdir()
            entries = {"custom-server": {"command": "custom-command"}}
            template.write_text(json.dumps(entries), encoding="utf-8")
            target = root / "mcp.json"
            target.write_text('{"existing": {"command": "existing-command"}}', encoding="utf-8")
            with (
                patch("agentic_scripts.patch_mcp.MCP_TEMPLATE_PATH", str(template)),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(update_mcp_configs(design_path), [str(target)])
                entries["custom-server"]["command"] = "updated-command"
                template.write_text(json.dumps(entries), encoding="utf-8")
                self.assertEqual(update_mcp_configs(design_path), [str(target)])
            config = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(config["custom-server"], entries["custom-server"])
            self.assertEqual(config["existing"], {"command": "existing-command"})
            self.assertFalse((root / ".vscode" / "mcp.json").exists())
            self.assertFalse((root / ".mcp.json").exists())
            self.assertFalse((root / ".cursor" / "mcp.json").exists())
            self.assertFalse((root / ".codex" / "config.toml").exists())
            self.assertEqual(json.loads(template.read_text(encoding="utf-8")), entries)

    def test_codex_update_preserves_existing_settings_and_omits_json_type(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            design = root / "design"
            design.mkdir()
            template = root / "template.json"
            entries = {
                "visualizer": {
                    "type": "stdio",
                    "command": "visualizer-mcp",
                    "args": ["--transport", "stdio"],
                    "env": {"LICENSE": "server"},
                }
            }
            template.write_text(json.dumps(entries), encoding="utf-8")
            codex_config = design / ".codex" / "config.toml"
            codex_config.parent.mkdir()
            codex_config.write_text(
                '[mcp_servers.existing]\ncommand = "keep-me"\n\n[ui]\ntheme = "dark"\n',
                encoding="utf-8",
            )
            with (
                patch("agentic_scripts.patch_mcp.MCP_TEMPLATE_PATH", str(template)),
                contextlib.redirect_stdout(io.StringIO()) as output,
            ):
                updated = update_mcp_configs(str(design))
                self.assertEqual(update_mcp_configs(str(design)), [])

            config = tomllib.loads(codex_config.read_text(encoding="utf-8"))
            self.assertEqual(config["mcp_servers"]["existing"]["command"], "keep-me")
            self.assertEqual(
                config["mcp_servers"]["visualizer"],
                {"command": "visualizer-mcp", "args": ["--transport", "stdio"], "env": {"LICENSE": "server"}},
            )
            self.assertEqual(config["ui"]["theme"], "dark")
            self.assertIn(str(codex_config), updated)
            self.assertFalse((design / ".vscode" / "mcp.json").exists())
            self.assertFalse((design / ".mcp.json").exists())
            self.assertFalse((design / ".cursor" / "mcp.json").exists())
            self.assertIn("Codex config already up to date:", output.getvalue())
            self.assertIn("Not creating default MCP configs; existing config(s) found:", output.getvalue())

    def test_recursive_update_preserves_existing_entries(self):
        with tempfile.TemporaryDirectory() as design_path:
            root = Path(design_path)
            template_entries = json.loads(Path(patch_mcp.MCP_TEMPLATE_PATH).read_text(encoding="utf-8"))
            original_server = {"command": "existing-server", "args": []}
            configurations = {
                "mcp.json": {"existing": original_server},
                ".mcp.json": {"existing": original_server},
                ",mcp.json": {"existing": original_server},
                ".vscode/mcp.json": {"servers": {"existing": original_server}, "inputs": []},
                ".cursor/mcp.json": {"mcpServers": {"existing": original_server}},
                "nested/mcp.json": {"mcpServers": {"existing": original_server}},
                "replace/mcp.json": {"questa_visualizer_service": {"type": "sse"}},
            }
            for relative_path, config in configurations.items():
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(config), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                updated = update_mcp_configs(design_path)
            self.assertEqual(
                set(updated),
                {str(root / name) for name in configurations},
            )
            for relative_path in configurations:
                config = json.loads((root / relative_path).read_text(encoding="utf-8"))
                servers = config.get("mcpServers", config.get("servers", config))
                entry = servers["questa_visualizer_service"]
                self.assertEqual(entry["type"], "stdio")
                self.assertEqual(entry, template_entries["questa_visualizer_service"])
                if relative_path != "replace/mcp.json":
                    self.assertEqual(servers["existing"], original_server)
                if relative_path == ".vscode/mcp.json":
                    self.assertEqual(config["inputs"], [])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(update_mcp_configs(design_path), [])

    def test_existing_nested_config_prevents_creation_of_missing_configs(self):
        with tempfile.TemporaryDirectory() as design_path:
            root = Path(design_path)
            template_entries = json.loads(Path(patch_mcp.MCP_TEMPLATE_PATH).read_text(encoding="utf-8"))
            nested = root / "nested" / "mcp.json"
            nested.parent.mkdir()
            nested.write_text(json.dumps(template_entries), encoding="utf-8")

            with contextlib.redirect_stdout(io.StringIO()) as output:
                updated = update_mcp_configs(design_path)

            self.assertEqual(updated, [])
            self.assertIn("MCP config already up to date:", output.getvalue())
            self.assertIn("Not creating default MCP configs; existing config(s) found:", output.getvalue())
            self.assertFalse((root / ".vscode" / "mcp.json").exists())
            self.assertFalse((root / ".mcp.json").exists())
            self.assertFalse((root / ".cursor" / "mcp.json").exists())
            self.assertFalse((root / ".codex" / "config.toml").exists())
            self.assertEqual(json.loads(nested.read_text(encoding="utf-8")), template_entries)

    def test_invalid_configs_are_unchanged_and_do_not_block_valid_configs(self):
        with tempfile.TemporaryDirectory() as design_path:
            root = Path(design_path)
            invalid_contents = ["{bad json", "[]", '{"servers": []}']
            for index, contents in enumerate(invalid_contents):
                directory = root / str(index)
                directory.mkdir()
                (directory / "mcp.json").write_text(contents, encoding="utf-8")
            valid = root / "mcp.json"
            valid.write_text("{}", encoding="utf-8")
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(
                    update_mcp_configs(design_path),
                    [str(valid)],
                )
            for index, contents in enumerate(invalid_contents):
                self.assertEqual((root / str(index) / "mcp.json").read_text(), contents)

    def test_empty_folder_and_missing_folder(self):
        with tempfile.TemporaryDirectory() as design_path:
            codex_config = Path(design_path) / ".codex" / "config.toml"
            cursor_config = Path(design_path) / ".cursor" / "mcp.json"
            self.assertEqual(
                update_mcp_configs(design_path),
                [
                    str(Path(design_path) / ".vscode" / "mcp.json"),
                    str(Path(design_path) / ".mcp.json"),
                    str(cursor_config),
                    str(codex_config),
                ],
            )
            cursor_servers = json.loads(cursor_config.read_text(encoding="utf-8"))["mcpServers"]
            self.assertIn("questa_visualizer_service", cursor_servers)
            self.assertEqual(cursor_servers["questa_visualizer_service"]["type"], "stdio")
            self.assertIn("questa_visualizer_service", tomllib.loads(codex_config.read_text())["mcp_servers"])
            with self.assertRaises(NotADirectoryError):
                update_mcp_configs(str(Path(design_path) / "missing"))

    def test_symlinked_configs_are_not_updated(self):
        with tempfile.TemporaryDirectory() as design_path:
            root = Path(design_path)
            target = root / "external.json"
            target.write_text("{}", encoding="utf-8")
            (root / "mcp.json").symlink_to(target)
            self.assertEqual(update_mcp_configs(design_path), [])
            self.assertFalse((root / ".vscode" / "mcp.json").exists())
            self.assertFalse((root / ".mcp.json").exists())
            self.assertFalse((root / ".cursor" / "mcp.json").exists())
            self.assertFalse((root / ".codex" / "config.toml").exists())
            self.assertEqual(target.read_text(), "{}")