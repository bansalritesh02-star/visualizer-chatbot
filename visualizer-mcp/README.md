# Visualizer MCP

Python package for the Questa Visualizer window, wave, design, and DI MCP tools.
Requires Python 3.11 or newer and a running Questa Visualizer gRPC server.

## Build

From this directory:

```sh
python3.11 -m pip install build
python3.11 -m build
```

The build compiles every bundled source in `protos/` using `grpcio-tools` and
includes the generated message bindings, gRPC bindings, and `.pyi` type stubs
in the wheel. Build isolation installs the compiler; users of the installed
wheel do not need it. The source distribution includes the proto sources so
it can also build a wheel without the external MTI source tree.

## Install and Run

```sh
python3.11 -m pip install dist/visualizer_mcp-0.1.0-py3-none-any.whl
visualizer-mcp --host localhost --port 50051 --transport stdio
```

Alternatively, run `python3.11 -m visualizer_mcp` with the same arguments.
For HTTP transport, use `--transport sse --mcp-port 8080` (the existing
server implements this option using streamable HTTP).

Set `VIS_SKIP_SERVER_MCP_TOOLS=1` to skip Wave, Design and DI tools.
Set it to `0` (the default) to enable them when their services are available.
Only the exact value `1` enables skipping.
The `--skip-server-mcp-tools` / `--skip_server_mcp_tools` flag always skips
them, regardless of the environment value. Window tools are unaffected.
For an MCP client configuration, pass the variable in the server's `env`:

```json
{
	"mcpServers": {
		"visualizer": {
			"command": "visualizer-mcp",
			"args": ["--transport", "stdio"],
			"env": {"VIS_SKIP_SERVER_MCP_TOOLS": "1"}
		}
	}
}
```

## Generate Bindings Locally

```sh
python3.11 -m pip install 'grpcio-tools==1.83.0'
sh ./gen_proto_to_py.sh
```

The script uses the bundled proto sources and writes bindings to `src/` by
default. An optional first argument selects another output directory.
`PYTHON` overrides the interpreter; otherwise the script uses `python3.11`
from the environment.