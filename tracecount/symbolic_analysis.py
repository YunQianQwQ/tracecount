"""Symbolic counter formulas for a small, structured Python subset.

This is intentionally a separate interface from numeric interval analysis.
It uses SymPy for sums and closed-form expressions and never executes source.
"""

from __future__ import annotations

import argparse
import ast
from collections.abc import Sequence
from pathlib import Path


class SymbolicExecutionAnalyzer:
    def __init__(self, source_path: str | Path) -> None:
        try:
            import sympy as sp
        except ImportError as error:  # pragma: no cover - depends on optional installation
            raise RuntimeError(
                "symbolic analysis requires SymPy; install it with `python -m pip install -e .[symbolic]`"
            ) from error
        self.sp = sp
        self.source_path = Path(source_path).expanduser().resolve()
        self.tree = ast.parse(self.source_path.read_text(encoding="utf-8"), filename=str(self.source_path))
        self.functions = {
            node.name: node
            for node in ast.walk(self.tree)
            if isinstance(node, ast.FunctionDef)
        }
        self.notes: list[str] = []
        self.upper_bound = False

    def analyze(self, function_name: str, variable_name: str = "n") -> str:
        if function_name not in self.functions:
            available = ", ".join(sorted(self.functions))
            raise ValueError(f"function {function_name!r} not found; available: {available}")
        self.notes = []
        self.upper_bound = False
        function = self.functions[function_name]
        parameters = [*function.args.posonlyargs, *function.args.args]
        if not parameters:
            raise ValueError(f"function {function_name!r} has no positional input parameter")
        sp = self.sp
        symbols = {
            parameter.arg: sp.Symbol(
                variable_name if index == 0 else parameter.arg,
                integer=True,
                nonnegative=True,
            )
            for index, parameter in enumerate(parameters)
        }

        body = _without_docstring(function.body)
        recursive = self._recursive_formula(function, symbols[parameters[0].arg], body)
        if recursive is not None:
            total, note = recursive
            if note:
                self.notes.append(note)
                self.upper_bound = True
        else:
            total, _return_value, supported = self._block(body, symbols)
            if not supported:
                total = None
        if total is not None:
            total = sp.expand(sp.simplify(total))

        lines = [
            f"Symbolic CFG counter analysis for {function_name}({variable_name}, ...)",
            "The source was parsed; it was not executed.",
            "Only the selected function's CFG nodes are counted; helper-function bodies are excluded.",
        ]
        if total is None:
            lines.append("Total counter formula: unknown for the supported symbolic subset")
        else:
            label = "Total counter upper bound" if self.upper_bound else "Total counter formula"
            lines.append(f"{label}: {sp.simplify(total)}")
        if self.notes:
            lines.extend(["", "Analysis notes:"])
            lines.extend(f"  - {note}" for note in sorted(set(self.notes)))
        return "\n".join(lines)

    def _block(self, statements: list[ast.stmt], environment: dict[str, object]):
        sp = self.sp
        total = sp.Integer(0)
        current = dict(environment)
        return_value = None
        for statement in statements:
            if isinstance(statement, ast.If):
                condition = self._condition(statement.test, current)
                then_count, then_return, then_supported = self._block(statement.body, dict(current))
                else_count, else_return, else_supported = self._block(statement.orelse, dict(current))
                if not then_supported or not else_supported or then_return is not None or else_return is not None:
                    self.notes.append(f"line {statement.lineno}: mixed return paths in symbolic if are unsupported")
                    return total, return_value, False
                total += 1 + sp.Piecewise((then_count, condition), (else_count, True))
                for name in current.keys() | then_return_env_names(statement.body, current):
                    # Assignments in conditional branches are represented by a
                    # piecewise value when both sides define the variable.
                    then_value = self._environment_after(statement.body, current, name)
                    else_value = self._environment_after(statement.orelse, current, name)
                    if then_value is not None and else_value is not None:
                        current[name] = sp.Piecewise((then_value, condition), (else_value, True))
                continue
            if isinstance(statement, ast.For):
                spec = self._range_spec(statement.iter, current)
                if spec is None or not isinstance(statement.target, ast.Name):
                    self.notes.append(f"line {statement.lineno}: unsupported symbolic for-loop iterable")
                    return total, return_value, False
                start, stop, step, iterations = spec
                loop_var = sp.Dummy(statement.target.id, integer=True, nonnegative=True)
                body_environment = dict(current)
                body_environment[statement.target.id] = loop_var
                body_count, body_return, body_supported = self._block(statement.body, body_environment)
                if not body_supported or body_return is not None or statement.orelse:
                    self.notes.append(f"line {statement.lineno}: return or loop-else in symbolic loop is unsupported")
                    return total, return_value, False
                if step == 1:
                    body_sum = sp.summation(body_count, (loop_var, start, stop - 1))
                    current[statement.target.id] = stop - 1
                else:
                    body_sum = sp.summation(body_count, (loop_var, stop + 1, start))
                    current[statement.target.id] = stop + 1
                total += iterations + 1 + body_sum
                continue
            if isinstance(statement, ast.While):
                summary = self._while_spec(statement, current)
                if summary is None:
                    self.notes.append(f"line {statement.lineno}: unsupported symbolic while-loop bound")
                    return total, return_value, False
                variable, start, step, iterations = summary
                tick = sp.Dummy("iteration", integer=True, nonnegative=True)
                body_environment = dict(current)
                body_environment[variable] = start + step * tick
                body_count, body_return, body_supported = self._block(statement.body, body_environment)
                if not body_supported or body_return is not None or statement.orelse:
                    self.notes.append(f"line {statement.lineno}: return or loop-else in symbolic while is unsupported")
                    return total, return_value, False
                body_sum = sp.summation(body_count, (tick, 0, iterations - 1))
                total += iterations + 1 + body_sum
                current[variable] = sp.Integer(0) if step == 0 else start + step * iterations
                continue
            if isinstance(statement, ast.Return):
                total += 1
                return_value = self._expression(statement.value, current) if statement.value else sp.Integer(0)
                return total, return_value, True
            if isinstance(statement, (ast.Break, ast.Continue)):
                self.notes.append(f"line {statement.lineno}: break/continue is unsupported in symbolic mode")
                return total, return_value, False
            if isinstance(statement, ast.Assign):
                total += 1
                value = self._expression(statement.value, current)
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        current[target.id] = value
                continue
            if isinstance(statement, ast.AnnAssign):
                total += 1
                if isinstance(statement.target, ast.Name) and statement.value is not None:
                    current[statement.target.id] = self._expression(statement.value, current)
                continue
            if isinstance(statement, ast.AugAssign):
                total += 1
                if isinstance(statement.target, ast.Name):
                    left = current.get(statement.target.id, sp.Symbol(statement.target.id, integer=True))
                    right = self._expression(statement.value, current)
                    current[statement.target.id] = self._binary(statement.op, left, right)
                continue
            total += 1
        return sp.simplify(total), return_value, True

    def _range_spec(self, iterable: ast.AST, environment: dict[str, object]):
        sp = self.sp
        if not isinstance(iterable, ast.Call) or not isinstance(iterable.func, ast.Name) or iterable.func.id != "range":
            return None
        args = [self._expression(argument, environment) for argument in iterable.args]
        if len(args) == 1:
            start, stop, step = sp.Integer(0), args[0], 1
        elif len(args) == 2:
            start, stop, step = args[0], args[1], 1
        elif len(args) == 3 and args[2] in (sp.Integer(1), sp.Integer(-1)):
            start, stop, step = args
            step = int(step)
        else:
            return None
        if step == 1:
            iterations = sp.Max(0, stop - start)
        else:
            iterations = sp.Max(0, start - stop)
        return start, stop, step, iterations

    def _while_spec(self, statement: ast.While, environment: dict[str, object]):
        sp = self.sp
        test = statement.test
        if not isinstance(test, ast.Compare) or len(test.ops) != 1 or len(test.comparators) != 1:
            return None
        variable = test.left.id if isinstance(test.left, ast.Name) else test.comparators[0].id if isinstance(test.comparators[0], ast.Name) else None
        if variable is None:
            return None
        start = environment.get(variable)
        if start is None:
            return None
        update = None
        for child in statement.body:
            if isinstance(child, ast.AugAssign) and isinstance(child.target, ast.Name) and child.target.id == variable and isinstance(child.value, ast.Constant) and isinstance(child.value.value, int):
                if isinstance(child.op, ast.Add):
                    update = ("add", child.value.value)
                elif isinstance(child.op, ast.Sub):
                    update = ("add", -child.value.value)
                elif isinstance(child.op, ast.FloorDiv) and child.value.value > 1:
                    update = ("floordiv", child.value.value)
        if update is None:
            return None
        if isinstance(test.left, ast.Name) and test.left.id == variable:
            bound = self._expression(test.comparators[0], environment)
            operation = test.ops[0]
        else:
            bound = self._expression(test.left, environment)
            operation = _reverse_op(test.ops[0])
        kind, amount = update
        if isinstance(operation, ast.Lt) and kind == "add" and amount == 1:
            iterations = sp.Max(0, bound - start)
        elif isinstance(operation, ast.LtE) and kind == "add" and amount == 1:
            iterations = sp.Max(0, bound - start + 1)
        elif isinstance(operation, ast.Gt) and kind == "add" and amount == -1:
            iterations = sp.Max(0, start - bound)
        elif isinstance(operation, ast.GtE) and kind == "add" and amount == -1:
            iterations = sp.Max(0, start - bound + 1)
        elif isinstance(operation, ast.Gt) and kind == "floordiv" and amount > 1 and bound == 0:
            if any(_references_loop_variable(child, variable) for child in statement.body if isinstance(child, (ast.If, ast.For, ast.While))):
                return None
            iterations = sp.Max(0, start)
            self.upper_bound = True
            self.notes.append(f"line {statement.lineno}: division loop uses the conservative bound of at most n iterations")
            return variable, start, 0, iterations
        else:
            return None
        return variable, start, amount, iterations

    def _recursive_formula(self, function: ast.FunctionDef, variable, body: list[ast.stmt]):
        sp = self.sp
        if len(body) != 2 or not isinstance(body[0], ast.If) or not isinstance(body[1], ast.Return):
            return None
        base_if, recursive_return = body
        if len(base_if.body) != 1 or not isinstance(base_if.body[0], ast.Return) or base_if.orelse:
            return None
        calls = [
            node for node in ast.walk(recursive_return.value)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function.name
        ]
        if not calls:
            return None
        parameter = function.args.args[0].arg if function.args.args else None
        if parameter is None:
            return None
        if not _has_base_test(base_if.test, parameter):
            return None
        decrements: list[int] = []
        for call in calls:
            if len(call.args) != 1 or not isinstance(call.args[0], ast.BinOp):
                return None
            argument = call.args[0]
            if not isinstance(argument.left, ast.Name) or argument.left.id != parameter or not isinstance(argument.op, ast.Sub) or not isinstance(argument.right, ast.Constant) or not isinstance(argument.right.value, int):
                return None
            if argument.right.value < 1:
                return None
            decrements.append(argument.right.value)
        # The supported shape has one base return and one recursive return;
        # both visits execute the if node and exactly one return node.
        local_cost = sp.Integer(2)
        base_limit = 1
        if len(calls) == 1:
            depth = sp.Max(0, sp.ceiling((variable - base_limit) / decrements[0]))
            formula = sp.Piecewise(
                (local_cost, variable <= base_limit),
                (local_cost + depth * local_cost, True),
            )
            return sp.simplify(formula), None
        branching = len(calls)
        minimum_decrement = min(decrements)
        depth = sp.Max(0, sp.ceiling((variable - base_limit) / minimum_decrement))
        upper = local_cost * (branching**depth - 1) / (branching - 1) + local_cost * branching**depth
        formula = sp.Piecewise((local_cost, variable <= base_limit), (upper, True))
        return sp.simplify(formula), f"multiple recursive calls: shown formula is a conservative call-tree upper bound"

    def _condition(self, condition: ast.AST, environment: dict[str, object]):
        sp = self.sp
        if isinstance(condition, ast.Constant) and isinstance(condition.value, bool):
            return sp.true if condition.value else sp.false
        if isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
            return sp.Not(self._condition(condition.operand, environment))
        if isinstance(condition, ast.BoolOp):
            parts = [self._condition(part, environment) for part in condition.values]
            return sp.And(*parts) if isinstance(condition.op, ast.And) else sp.Or(*parts)
        if isinstance(condition, ast.Compare):
            left = self._expression(condition.left, environment)
            pairs = []
            for operation, right_node in zip(condition.ops, condition.comparators):
                right = self._expression(right_node, environment)
                pairs.append(self._comparison(operation, left, right))
                left = right
            return sp.And(*pairs)
        return sp.Ne(self._expression(condition, environment), 0)

    def _expression(self, expression: ast.AST | None, environment: dict[str, object]):
        sp = self.sp
        if expression is None:
            return sp.Integer(0)
        if isinstance(expression, ast.Constant) and isinstance(expression.value, (int, bool)):
            return sp.Integer(int(expression.value))
        if isinstance(expression, ast.Name):
            return environment.get(expression.id, sp.Symbol(expression.id, integer=True, nonnegative=True))
        if isinstance(expression, ast.UnaryOp):
            value = self._expression(expression.operand, environment)
            if isinstance(expression.op, ast.USub):
                return -value
            if isinstance(expression.op, ast.Not):
                return sp.Piecewise((1, sp.Eq(value, 0)), (0, True))
            return value
        if isinstance(expression, ast.BinOp):
            return self._binary(expression.op, self._expression(expression.left, environment), self._expression(expression.right, environment))
        if isinstance(expression, ast.Compare):
            return sp.Piecewise((1, self._condition(expression, environment)), (0, True))
        if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) and expression.func.id == "range":
            return sp.Symbol("range_count", integer=True, nonnegative=True)
        return sp.Symbol("unknown", integer=True, nonnegative=True)

    def _binary(self, operation: ast.AST, left, right):
        sp = self.sp
        if isinstance(operation, ast.Add):
            return left + right
        if isinstance(operation, ast.Sub):
            return left - right
        if isinstance(operation, ast.Mult):
            return left * right
        if isinstance(operation, ast.FloorDiv):
            return sp.floor(left / right)
        if isinstance(operation, ast.Div):
            return left / right
        if isinstance(operation, ast.Mod):
            return sp.Mod(left, right)
        if isinstance(operation, ast.Pow):
            return left**right
        return sp.Symbol("unknown", integer=True, nonnegative=True)

    def _environment_after(self, statements: list[ast.stmt], environment: dict[str, object], name: str):
        current = dict(environment)
        for statement in statements:
            if isinstance(statement, ast.Assign):
                value = self._expression(statement.value, current)
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        current[target.id] = value
            elif isinstance(statement, ast.AugAssign) and isinstance(statement.target, ast.Name):
                current[statement.target.id] = self._binary(
                    statement.op,
                    current.get(statement.target.id, self.sp.Symbol(statement.target.id)),
                    self._expression(statement.value, current),
                )
        return current.get(name)

    def _comparison(self, operation: ast.cmpop, left, right):
        sp = self.sp
        if isinstance(operation, ast.Lt):
            return sp.Lt(left, right)
        if isinstance(operation, ast.LtE):
            return sp.Le(left, right)
        if isinstance(operation, ast.Gt):
            return sp.Gt(left, right)
        if isinstance(operation, ast.GtE):
            return sp.Ge(left, right)
        if isinstance(operation, ast.Eq):
            return sp.Eq(left, right)
        if isinstance(operation, ast.NotEq):
            return sp.Ne(left, right)
        return sp.true


def then_return_env_names(statements: list[ast.stmt], environment: dict[str, object]) -> set[str]:
    names = set(environment)
    for statement in statements:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
        elif isinstance(statement, (ast.AnnAssign, ast.AugAssign)) and isinstance(statement.target, ast.Name):
            names.add(statement.target.id)
    return names


def _without_docstring(statements: list[ast.stmt]) -> list[ast.stmt]:
    if statements and isinstance(statements[0], ast.Expr) and isinstance(statements[0].value, ast.Constant) and isinstance(statements[0].value.value, str):
        return statements[1:]
    return statements


def _references_loop_variable(statement: ast.stmt, name: str) -> bool:
    return any(isinstance(node, ast.Name) and node.id == name for node in ast.walk(statement))


def _has_base_test(condition: ast.AST, parameter: str) -> bool:
    if not isinstance(condition, ast.Compare) or len(condition.ops) != 1 or len(condition.comparators) != 1:
        return False
    if isinstance(condition.left, ast.Name) and condition.left.id == parameter:
        return isinstance(condition.ops[0], ast.LtE) and isinstance(condition.comparators[0], ast.Constant) and condition.comparators[0].value == 1
    if isinstance(condition.comparators[0], ast.Name) and condition.comparators[0].id == parameter:
        return isinstance(condition.ops[0], ast.GtE) and isinstance(condition.left, ast.Constant) and condition.left.value == 1
    return False


def _reverse_op(operation: ast.cmpop) -> ast.cmpop:
    return {
        ast.Lt: ast.Gt,
        ast.LtE: ast.GtE,
        ast.Gt: ast.Lt,
        ast.GtE: ast.LtE,
    }.get(type(operation), operation)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tracecount-symbolic",
        description="Derive a symbolic total-CFG-counter formula for a supported Python subset.",
    )
    parser.add_argument("source", type=Path, help="Python source file to analyze.")
    parser.add_argument("--function", required=True, help="Entry function to analyze.")
    parser.add_argument("--variable", default="n", help="Symbol name for the first parameter (default: n).")
    args = parser.parse_args(argv)
    analyzer = SymbolicExecutionAnalyzer(args.source)
    print(analyzer.analyze(args.function, args.variable))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
