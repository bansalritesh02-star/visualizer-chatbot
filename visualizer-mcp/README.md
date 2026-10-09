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

## Generate Bindings Locally

```sh
python3.11 -m pip install 'grpcio-tools==1.71.0'
sh ./gen_proto_to_py.sh
```

The script uses the bundled proto sources and writes bindings to `src/` by
default. An optional first argument selects another output directory.
`PYTHON` overrides the interpreter; otherwise the script uses `python3.11`
from the environment.