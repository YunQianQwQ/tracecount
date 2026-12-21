"""Collect statement-line and Python function-entry counts with sys.settrace."""

from __future__ import annotations

import ast
import linecache
import sys
from collections import Counter
from pathlib import Path
from types import FrameType
from typing import Any


StatementKey = tuple[str, int]
FunctionKey = tuple[str, int, str]


class ExecutionCounts:
    """Count executed statement lines and function entries beneath a source root.

    Statement counts are line-granular: multiple statements written on one
    physical line are reported together. Function counts include Python-level
    functions and methods, but not built-ins implemented in C.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        self.statement_counts: Counter[StatementKey] = Counter()
        self.function_counts: Counter[FunctionKey] = Counter()
        self._statement_lines: dict[str, frozenset[int]] = {}
        self._previous_trace: Any = None
        self._active = False

    def __enter__(self) -> ExecutionCounts:
        if self._active:
            raise RuntimeError("ExecutionCounts is already active")
        self._previous_trace = sys.gettrace()
        if self._previous_trace is not None:
            raise RuntimeError(
                "Another tracing or coverage tool is already active; "
                "run TraceCount separately"
            )
        self._active = True
        sys.settrace(self._trace)
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        sys.settrace(self._previous_trace)
        self._active = False

    def _relative_path(self, filename: str) -> str | None:
        if filename.startswith("<") and filename.endswith(">"):
            return None
        try:
            path = Path(filename).resolve()
            relative = path.relative_to(self.root)
        except (OSError, ValueError):
            return None
        return relative.as_posix()

    def _get_statement_lines(self, filename: str, relative_path: str) -> frozenset[int]:
        cached = self._statement_lines.get(relative_path)
        if cached is not None:
            return cached

        source = "".join(linecache.getlines(filename))
        try:
            tree = ast.parse(source, filename=filename)
        except (SyntaxError, ValueError):
            statement_lines = frozenset()
        else:
            statement_lines = frozenset(
                node.lineno
                for node in ast.walk(tree)
                if isinstance(node, ast.stmt) and hasattr(node, "lineno")
            )
        self._statement_lines[relative_path] = statement_lines
        return statement_lines

    def _trace(self, frame: FrameType, event: str, arg: Any) -> Any:
        filename = frame.f_code.co_filename
        relative_path = self._relative_path(filename)
        if relative_path is None:
            return self._trace

        if event == "line":
            statement_lines = self._get_statement_lines(filename, relative_path)
            if frame.f_lineno in statement_lines:
                self.statement_counts[(relative_path, frame.f_lineno)] += 1
        elif event == "call" and frame.f_code.co_name != "<module>":
            code = frame.f_code
            qualified_name = getattr(code, "co_qualname", code.co_name)
            self.function_counts[(relative_path, code.co_firstlineno, qualified_name)] += 1

        return self._trace

    def source_line(self, relative_path: str, line_number: int) -> str:
        absolute_path = self.root / Path(relative_path)
        return linecache.getline(str(absolute_path), line_number).rstrip("\r\n")

    def render_text(self) -> str:
        output = ["Statement-line executions:"]
        if not self.statement_counts:
            output.append("  (none; check that --root includes the code under test)")
        else:
            ordered_statements = sorted(
                self.statement_counts.items(),
                key=lambda item: (-item[1], item[0][0], item[0][1]),
            )
            for (relative_path, line_number), count in ordered_statements:
                source = self.source_line(relative_path, line_number).strip()
                output.append(
                    f"  {count:>7}  {relative_path}:{line_number}  {source}"
                )

        output.append("Function calls (Python-level entries):")
        if not self.function_counts:
            output.append("  (none; check that --root includes the code under test)")
        else:
            ordered_functions = sorted(
                self.function_counts.items(),
                key=lambda item: (-item[1], item[0][0], item[0][1], item[0][2]),
            )
            for (relative_path, first_line, name), count in ordered_functions:
                output.append(
                    f"  {count:>7}  {relative_path}:{first_line}  {name}"
                )
        return "\n".join(output)
