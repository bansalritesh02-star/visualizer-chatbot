#!/bin/sh

set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python_path="${PYTHON:-python3.11}"

if ! "$python_path" -c 'import grpc_tools' >/dev/null 2>&1; then
    echo "Error: $python_path cannot import grpc_tools. Install grpcio-tools==1.71.0 or set PYTHON." >&2
    exit 1
fi

exec "$python_path" "$script_dir/generate_protos.py" "${1:-$script_dir/src}"
