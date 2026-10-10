import unittest
from unittest.mock import call, patch

from visualizer_mcp import mcp_server


class GrpcPortTests(unittest.TestCase):
    def test_environment_default_and_cli_override(self):
        cases = [
            (None, [], 50051),
            ("51000", [], 51000),
            (None, ["--port", "52000"], 52000),
            ("51000", ["--port", "52000"], 52000),
            ("invalid", ["--port", "52000"], 52000),
        ]
        for value, flags, expected in cases:
            with self.subTest(value=value, flags=flags):
                environment = {} if value is None else {"VIS_GRPC_PORT": value}
                with (
                    patch.dict(mcp_server.os.environ, environment, clear=True),
                    patch.object(mcp_server.sys, "argv", ["visualizer-mcp", *flags]),
                    patch.object(mcp_server.grpc, "insecure_channel") as channel,
                    patch.object(mcp_server.grpc, "channel_ready_future"),
                    patch.object(mcp_server, "_probe_service", return_value=True),
                    patch.object(mcp_server, "FastMCP"),
                    patch.object(mcp_server.logging, "basicConfig"),
                    patch.object(mcp_server, "_conn"),
                    patch.object(mcp_server, "mcp"),
                    patch.object(mcp_server, "_register_tools"),
                ):
                    mcp_server.main()
                    self.assertEqual(channel.call_args_list, [
                        call(f"localhost:{expected}"),
                        call(f"localhost:{expected + 1}"),
                    ])

    def test_invalid_environment_port_fails_before_connecting(self):
        with (
            patch.dict(mcp_server.os.environ, {"VIS_GRPC_PORT": "invalid"}, clear=True),
            patch.object(mcp_server.sys, "argv", ["visualizer-mcp"]),
            patch.object(mcp_server.sys, "stderr"),
            patch.object(mcp_server.grpc, "insecure_channel") as channel,
        ):
            with self.assertRaises(SystemExit) as error:
                mcp_server.main()
            self.assertEqual(error.exception.code, 2)
            channel.assert_not_called()


class SkipServerMcpToolsTests(unittest.TestCase):
    def test_environment_and_cli_control_registration(self):
        cases = [
            (None, [], False),
            ("", [], False),
            ("0", [], False),
            ("false", [], False),
            ("no", [], False),
            ("off", [], False),
            ("1", [], True),
            ("true", [], False),
            ("yes", [], False),
            ("on", [], False),
            (" 1 ", [], False),
            (None, ["--skip-server-mcp-tools"], True),
            ("0", ["--skip-server-mcp-tools"], True),
            ("0", ["--skip_server_mcp_tools"], True),
        ]
        for value, flags, expected in cases:
            with self.subTest(value=value, flags=flags):
                environment = {} if value is None else {"VIS_SKIP_SERVER_MCP_TOOLS": value}
                with (
                    patch.dict(mcp_server.os.environ, environment, clear=True),
                    patch.object(mcp_server.sys, "argv", ["visualizer-mcp", *flags]),
                    patch.object(mcp_server.grpc, "insecure_channel"),
                    patch.object(mcp_server.grpc, "channel_ready_future"),
                    patch.object(mcp_server, "_probe_service", return_value=True),
                    patch.object(mcp_server, "FastMCP"),
                    patch.object(mcp_server.logging, "basicConfig"),
                    patch.object(mcp_server, "_conn"),
                    patch.object(mcp_server, "mcp"),
                    patch.object(mcp_server, "_register_tools") as register,
                ):
                    mcp_server.main()
                    register.assert_called_once()
                    self.assertEqual(register.call_args.kwargs["skip_server_mcp_tools"], expected)