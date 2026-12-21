"""Run numeric counter dataflow on a selected function's control-flow graph."""

from __future__ import annotations

import ast
from pathlib import Path

from .static_cfg import CFGBuilder
from .static_dataflow import CFGCounterDataflow
from .static_domains import AbstractNumericDomain
from .static_interval import Interval


class StaticExecutionAnalyzer:
    """Analyze total executable CFG-node visits without executing the source."""

    def __init__(self, source_path: str | Path, domain: AbstractNumericDomain | None = None) -> None:
        self.source_path = Path(source_path).expanduser().resolve()
        self.source = self.source_path.read_text(encoding="utf-8")
        self.tree = ast.parse(self.source, filename=str(self.source_path))
        self.functions = {
            node.name: node
            for node in ast.walk(self.tree)
            if isinstance(node, ast.FunctionDef)
        }
        self._cfg_builder = CFGBuilder()
        self.domain = domain

    def analyze(
        self,
        function_name: str,
        input_size: int | None = None,
        inputs: dict[str, Interval] | None = None,
    ) -> str:
        if function_name not in self.functions:
            available = ", ".join(sorted(self.functions))
            raise ValueError(f"function {function_name!r} not found; available: {available}")

        function = self.functions[function_name]
        numeric_inputs = dict(inputs or {})
        if input_size is not None:
            parameters = [*function.args.posonlyargs, *function.args.args]
            if parameters and parameters[0].arg not in numeric_inputs:
                numeric_inputs[parameters[0].arg] = Interval.exact(input_size)
        cfg = self.build_cfg(function)
        result = CFGCounterDataflow(
            cfg,
            function,
            self.functions,
            self._cfg_builder,
            numeric_inputs,
            domain=self.domain,
        ).analyze()

        shown_inputs = ", ".join(f"{name}={value}" for name, value in sorted(numeric_inputs.items())) or "unknown"
        lines = [
            f"CFG counter analysis for {function_name} ({shown_inputs})",
            "The source was parsed and abstractly interpreted; it was not executed.",
            f"CFG: {len(cfg.nodes)} nodes, {len(cfg.edges)} edges, {cfg.back_edges} loop back-edge(s).",
            "Counter transfer: counter += 1 at every executable CFG node; direct same-file calls include callee CFG visits.",
            f"Total counter interval: {result.total}",
        ]
        if result.notes:
            lines.extend(["", "Dataflow notes:"])
            lines.extend(f"  - {note}" for note in result.notes)
        return "\n".join(lines)

    def build_cfg(self, function: ast.FunctionDef):
        return self._cfg_builder.build(function)
