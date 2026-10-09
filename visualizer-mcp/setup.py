#!/usr/bin/env python3.11
import subprocess
import sys
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildPy(build_py):
    def run(self):
        super().run()
        subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve().parent / "generate_protos.py"),
                str(Path(self.build_lib).resolve() / "visualizer_mcp"),
            ],
            check=True,
        )


setup(cmdclass={"build_py": BuildPy})