#!/usr/bin/env python3.11
"""Compile the bundled proto sources into package-local Python bindings."""

import argparse
import ast
from pathlib import Path

import grpc_tools
from grpc_tools import protoc


def generate(output_dir: Path) -> None:
    proto_dir = Path(__file__).resolve().parent / "protos"
    sources = sorted(proto_dir.glob("*.proto"))
    if not sources:
        raise RuntimeError(f"No proto sources found in {proto_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    result = protoc.main(
        [
            "grpc_tools.protoc",
            f"-I{proto_dir}",
            f"-I{Path(grpc_tools.__file__).parent / '_proto'}",
            f"--python_out={output_dir}",
            f"--pyi_out={output_dir}",
            f"--grpc_python_out={output_dir}",
            *(str(source) for source in sources),
        ]
    )
    if result:
        raise RuntimeError(f"Proto compilation failed with exit code {result}")

    module_names = {f"{source.stem}_pb2" for source in sources}
    for generated in output_dir.glob("*_pb2*"):
        if generated.suffix not in {".py", ".pyi"}:
            continue
        text = generated.read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import) and all(
                alias.name in module_names for alias in node.names
            ):
                lines[node.lineno - 1] = lines[node.lineno - 1].replace(
                    "import ", "from . import ", 1
                )
        generated.write_text("".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output_dir",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parent / "src",
    )
    generate(parser.parse_args().output_dir)