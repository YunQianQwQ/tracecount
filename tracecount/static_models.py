"""Control-flow graph data structures used by static analysis."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CFGNode:
    node_id: int
    line: int | None
    label: str
    kind: str = "statement"
    statement: ast.stmt | None = field(default=None, compare=False, repr=False)


@dataclass
class ControlFlowGraph:
    function: str
    nodes: list[CFGNode]
    edges: list[tuple[int, int, str]]

    @property
    def back_edges(self) -> int:
        return sum(1 for _source, _target, label in self.edges if label in {"back", "true-back", "false-back"})

    def to_dot(self) -> str:
        lines = ["digraph CFG {", "  rankdir=TB;"]
        for node in self.nodes:
            label = node.label.replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'  n{node.node_id} [label="{label}"];')
        for source, target, label in self.edges:
            lines.append(f'  n{source} -> n{target} [label="{label}"];')
        lines.append("}")
        return "\n".join(lines) + "\n"
