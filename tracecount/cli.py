"""Command-line entry point for running a Python test script under TraceCount."""

from __future__ import annotations

import argparse
import runpy
import sys
from pathlib import Path
from typing import Sequence

from .analyzer import ExecutionCounts


def _run_script(script: Path, script_args: Sequence[str]) -> int:
    previous_argv = sys.argv[:]
    previous_path = sys.path[:]
    sys.argv = [str(script), *script_args]
    sys.path.insert(0, str(script.parent))
    try:
        try:
            runpy.run_path(str(script), run_name="__main__")
        except SystemExit as exit_signal:
            code = exit_signal.code
            if code is None:
                return 0
            if isinstance(code, int):
                return code
            print(code, file=sys.stderr)
            return 1
        return 0
    finally:
        sys.argv = previous_argv
        sys.path[:] = previous_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tracecount",
        description=(
            "Run a Python test script and count executed statement lines "
            "and Python function entries."
        ),
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Only count Python code beneath this directory (default: current directory).",
    )
    parser.add_argument("script", type=Path, help="Python test or runner script to execute.")
    parser.add_argument(
        "script_args",
        nargs=argparse.REMAINDER,
        help="Arguments passed to the test script; use -- before options.",
    )
    args = parser.parse_args(argv)

    script = args.script.expanduser().resolve()
    root = args.root.expanduser().resolve()
    if not script.is_file():
        parser.error(f"script does not exist: {script}")
    if not root.is_dir():
        parser.error(f"source root is not a directory: {root}")

    analyzer = ExecutionCounts(root)
    try:
        with analyzer:
            status = _run_script(script, args.script_args)
    finally:
        print(analyzer.render_text())
    return status
