"""Build the small structured control-flow graphs used in reports."""

from __future__ import annotations

import ast
from collections.abc import Sequence

from .static_models import CFGNode, ControlFlowGraph


def call_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def walk_calls(node: ast.AST) -> list[ast.Call]:
    calls: list[ast.Call] = []

    def visit(current: ast.AST, is_root: bool = False) -> None:
        if not is_root and isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return
        if isinstance(current, ast.Call):
            calls.append(current)
        for child in ast.iter_child_nodes(current):
            visit(child)

    visit(node, is_root=True)
    return calls


class CFGBuilder:
    def build(self, function: ast.FunctionDef) -> ControlFlowGraph:
        nodes = [CFGNode(0, None, "entry", "entry"), CFGNode(1, None, "exit", "exit")]
        edges: list[tuple[int, int, str]] = []

        def add_node(statement: ast.stmt) -> int:
            node_id = len(nodes)
            if isinstance(statement, ast.For):
                text = f"for {ast.unparse(statement.target)} in {ast.unparse(statement.iter)}"
            elif isinstance(statement, ast.While):
                text = f"while {ast.unparse(statement.test)}"
            elif isinstance(statement, ast.If):
                text = f"if {ast.unparse(statement.test)}"
            else:
                text = ast.unparse(statement)
            text = text.replace("\n", " ")
            if len(text) > 70:
                text = text[:67] + "..."
            if isinstance(statement, ast.If):
                kind = "branch"
            elif isinstance(statement, ast.For):
                kind = "for"
            elif isinstance(statement, ast.While):
                kind = "while"
            elif isinstance(statement, ast.Return):
                kind = "return"
            else:
                kind = "statement"
            nodes.append(CFGNode(node_id, statement.lineno, f"L{statement.lineno}: {text}", kind, statement))
            return node_id

        def build_sequence(statements: Sequence[ast.stmt], continuation: int, fallthrough: str) -> int:
            next_node = continuation
            for statement in reversed(statements):
                edge_kind = fallthrough if next_node == continuation else "next"
                if isinstance(statement, ast.If):
                    node = add_node(statement)
                    then_entry = build_sequence(statement.body, next_node, edge_kind) if statement.body else next_node
                    else_entry = build_sequence(statement.orelse, next_node, edge_kind) if statement.orelse else next_node
                    true_label = "true-back" if then_entry == next_node and edge_kind == "back" else "true"
                    false_label = "false-back" if else_entry == next_node and edge_kind == "back" else "false"
                    edges.append((node, then_entry, true_label))
                    edges.append((node, else_entry, false_label))
                    next_node = node
                elif isinstance(statement, (ast.For, ast.While)):
                    node = add_node(statement)
                    body_entry = build_sequence(statement.body, node, "back") if statement.body else node
                    loop_else_entry = build_sequence(statement.orelse, next_node, edge_kind) if statement.orelse else next_node
                    edges.append((node, body_entry, "iterate"))
                    edges.append((node, loop_else_entry, edge_kind))
                    next_node = node
                elif isinstance(statement, ast.Return):
                    node = add_node(statement)
                    edges.append((node, 1, "return"))
                    next_node = node
                else:
                    node = add_node(statement)
                    if isinstance(statement, ast.Break):
                        edges.append((node, next_node, "break-unresolved"))
                    elif isinstance(statement, ast.Continue):
                        edges.append((node, next_node, "continue-unresolved"))
                    else:
                        edges.append((node, next_node, edge_kind))
                    next_node = node
            return next_node

        body = function.body
        if body and _is_docstring(body[0]):
            body = body[1:]
        body_entry = build_sequence(body, 1, "next")
        edges.append((0, body_entry, "start"))
        return ControlFlowGraph(function.name, nodes, edges)


def _is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )
