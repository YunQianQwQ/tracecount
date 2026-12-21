"""Abstract-domain interface and the built-in numeric interval domain.

The interface keeps transfer, join, widening, narrowing, and assumption
operations in one place. A relational domain can implement the same protocol
without changing the CFG traversal.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from typing import Protocol, TypeVar

from .static_interval import Interval


Environment = TypeVar("Environment")


class AbstractNumericDomain(Protocol[Environment]):
    def from_intervals(self, values: Mapping[str, Interval]) -> Environment: ...

    def copy(self, environment: Environment) -> Environment: ...

    def evaluate(self, expression: ast.AST, environment: Environment) -> Interval: ...

    def bounds(self, environment: Environment, name: str) -> Interval: ...

    def set_interval(self, environment: Environment, name: str, value: Interval) -> Environment: ...

    def assign(self, environment: Environment, target: ast.AST, value: Interval) -> Environment: ...

    def join(self, left: Environment, right: Environment) -> Environment: ...

    def widen(self, previous: Environment, following: Environment) -> Environment: ...

    def narrow(self, widened: Environment, candidate: Environment) -> Environment: ...

    def assume(self, environment: Environment, condition: ast.AST, truth: bool) -> Environment | None: ...


class IntervalDomain:
    """Non-relational closed integer intervals for Python integer variables."""

    def from_intervals(self, values: Mapping[str, Interval]) -> dict[str, Interval]:
        return dict(values)

    def copy(self, environment: Mapping[str, Interval]) -> dict[str, Interval]:
        return dict(environment)

    def evaluate(self, expression: ast.AST, environment: Mapping[str, Interval]) -> Interval:
        return evaluate_interval(expression, environment)

    def bounds(self, environment: Mapping[str, Interval], name: str) -> Interval:
        return environment.get(name, Interval.unknown())

    def set_interval(self, environment: Mapping[str, Interval], name: str, value: Interval) -> dict[str, Interval]:
        result = dict(environment)
        result[name] = value
        return result

    def join(self, left: Mapping[str, Interval], right: Mapping[str, Interval]) -> dict[str, Interval]:
        result: dict[str, Interval] = {}
        for name in left.keys() | right.keys():
            result[name] = left.get(name, Interval.unknown()).join(right.get(name, Interval.unknown()))
        return result

    def widen(self, previous: Mapping[str, Interval], following: Mapping[str, Interval]) -> dict[str, Interval]:
        result: dict[str, Interval] = {}
        for name in previous.keys() | following.keys():
            old = previous.get(name, Interval.unknown())
            new = following.get(name, Interval.unknown())
            result[name] = old.widen(new)
        return result

    def narrow(self, widened: Mapping[str, Interval], candidate: Mapping[str, Interval]) -> dict[str, Interval]:
        result: dict[str, Interval] = {}
        for name in widened.keys() | candidate.keys():
            old = widened.get(name, Interval.unknown())
            new = candidate.get(name, Interval.unknown())
            result[name] = old.narrow(new)
        return result

    def assume(self, environment: Mapping[str, Interval], condition: ast.AST, truth: bool) -> dict[str, Interval] | None:
        result = dict(environment)
        if isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
            return self.assume(result, condition.operand, not truth)
        if isinstance(condition, ast.BoolOp):
            if (isinstance(condition.op, ast.And) and truth) or (isinstance(condition.op, ast.Or) and not truth):
                for value in condition.values:
                    result = self.assume(result, value, truth)
                    if result is None:
                        return None
                return result
            return result
        if isinstance(condition, ast.Name):
            value = result.get(condition.id, Interval.unknown())
            if truth:
                if value.is_exact and value.lower == 0:
                    return None
                if value.lower == 0 and value.upper is not None and value.upper > 0:
                    result[condition.id] = Interval(1, value.upper)
                elif value.upper == 0 and value.lower is not None and value.lower < 0:
                    result[condition.id] = Interval(value.lower, -1)
                return result
            refined = value.intersect(Interval.exact(0))
            if refined is None:
                return None
            result[condition.id] = refined
            return result
        if isinstance(condition, ast.Constant) and isinstance(condition.value, bool):
            return result if condition.value is truth else None
        if not isinstance(condition, ast.Compare) or len(condition.ops) != 1 or len(condition.comparators) != 1:
            return result

        left_node, right_node = condition.left, condition.comparators[0]
        operation = condition.ops[0]
        if not truth:
            operation = _negate_compare(operation)
        if operation is None:
            return result
        left = evaluate_interval(left_node, result)
        right = evaluate_interval(right_node, result)
        if isinstance(operation, ast.Eq):
            common = left.intersect(right)
            if common is None:
                return None
            _store_if_name(result, left_node, common)
            _store_if_name(result, right_node, common)
        elif isinstance(operation, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
            # Normalize to x <= y or x < y, retaining constraints on both names.
            strict = isinstance(operation, (ast.Lt, ast.Gt))
            if isinstance(operation, (ast.Gt, ast.GtE)):
                left_node, right_node = right_node, left_node
                left, right = right, left
            left_upper = right.upper - (1 if strict else 0) if right.upper is not None else None
            right_lower = left.lower + (1 if strict else 0) if left.lower is not None else None
            if isinstance(left_node, ast.Name) and left_upper is not None:
                current = result.get(left_node.id, Interval.unknown())
                refined = current.intersect(Interval(None, left_upper))
                if refined is None:
                    return None
                result[left_node.id] = refined
            if isinstance(right_node, ast.Name) and right_lower is not None:
                current = result.get(right_node.id, Interval.unknown())
                refined = current.intersect(Interval(right_lower, None))
                if refined is None:
                    return None
                result[right_node.id] = refined
        else:
            known = left.compare(_compare_symbol(operation), right)
            if known is False:
                return None
        return result

    def assign(self, environment: Mapping[str, Interval], target: ast.AST, value: Interval) -> dict[str, Interval]:
        result = dict(environment)
        if isinstance(target, ast.Name):
            result[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                if isinstance(element, ast.Name):
                    result[element.id] = Interval.unknown()
        return result


def evaluate_interval(expression: ast.AST, environment: Mapping[str, Interval]) -> Interval:
    if isinstance(expression, ast.Constant) and isinstance(expression.value, bool):
        return Interval.exact(int(expression.value))
    if isinstance(expression, ast.Constant) and isinstance(expression.value, int):
        return Interval.exact(expression.value)
    if isinstance(expression, ast.Name):
        return environment.get(expression.id, Interval.unknown())
    if isinstance(expression, ast.UnaryOp):
        value = evaluate_interval(expression.operand, environment)
        if isinstance(expression.op, ast.USub):
            return Interval(-value.upper if value.upper is not None else None, -value.lower if value.lower is not None else None)
        if isinstance(expression.op, ast.UAdd):
            return value
        if isinstance(expression.op, ast.Not):
            truth = value.truth()
            return Interval.exact(int(not truth)) if truth is not None else Interval(0, 1)
    if isinstance(expression, ast.BinOp):
        left = evaluate_interval(expression.left, environment)
        right = evaluate_interval(expression.right, environment)
        if isinstance(expression.op, ast.Add):
            return left.add(right)
        if isinstance(expression.op, ast.Sub):
            return left.subtract(right)
        if isinstance(expression.op, ast.Mult):
            return left.multiply(right)
        if isinstance(expression.op, ast.FloorDiv):
            return left.floor_divide(right)
        if isinstance(expression.op, ast.Mod):
            return left.modulo(right)
    if isinstance(expression, ast.Compare) and len(expression.ops) == 1 and len(expression.comparators) == 1:
        left = evaluate_interval(expression.left, environment)
        right = evaluate_interval(expression.comparators[0], environment)
        known = left.compare(_compare_symbol(expression.ops[0]), right)
        if known is not None:
            return Interval.exact(int(known))
        return Interval(0, 1)
    return Interval.unknown()


def _store_if_name(environment: dict[str, Interval], node: ast.AST, value: Interval) -> None:
    if isinstance(node, ast.Name):
        current = environment.get(node.id, Interval.unknown())
        refined = current.intersect(value)
        if refined is not None:
            environment[node.id] = refined


def _negate_compare(operation: ast.cmpop) -> ast.cmpop | None:
    return {
        ast.Lt: ast.GtE,
        ast.LtE: ast.Gt,
        ast.Gt: ast.LtE,
        ast.GtE: ast.Lt,
        ast.Eq: ast.NotEq,
        ast.NotEq: ast.Eq,
    }.get(type(operation))


def _compare_symbol(operation: ast.cmpop) -> str:
    return {
        ast.Lt: "<",
        ast.LtE: "<=",
        ast.Gt: ">",
        ast.GtE: ">=",
        ast.Eq: "==",
        ast.NotEq: "!=",
    }.get(type(operation), "?")
