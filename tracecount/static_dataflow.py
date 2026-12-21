"""Numeric interval dataflow over CFGs with counter instrumentation."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from itertools import product

from .static_cfg import ControlFlowGraph, call_name
from .static_domains import AbstractNumericDomain, IntervalDomain
from .static_interval import Interval
from .static_models import CFGNode


@dataclass
class CounterState:
    counter: Interval
    environment: object
    terminal: str | None = None
    return_value: Interval | None = None

    def copy(self, domain: AbstractNumericDomain) -> CounterState:
        return CounterState(self.counter, domain.copy(self.environment), self.terminal, self.return_value)


@dataclass(frozen=True)
class FunctionSummary:
    counter: Interval
    return_value: Interval


@dataclass
class CounterAnalysisResult:
    total: Interval
    notes: list[str] = field(default_factory=list)


class CFGCounterDataflow:
    """Interpret a synthetic ``counter += 1`` at every executable CFG node."""

    def __init__(
        self,
        graph: ControlFlowGraph,
        function: ast.FunctionDef,
        functions: dict[str, ast.FunctionDef] | None = None,
        graph_builder=None,
        inputs: dict[str, Interval] | None = None,
        max_loop_steps: int = 10000,
        domain: AbstractNumericDomain | None = None,
    ) -> None:
        self.graph = graph
        self.function = function
        self.functions = functions or {function.name: function}
        self.graph_builder = graph_builder
        self.inputs = inputs or {}
        self.max_loop_steps = max_loop_steps
        self.domain = domain or IntervalDomain()
        self.nodes = {node.node_id: node for node in graph.nodes}
        self.outgoing: dict[int, list[tuple[int, str]]] = {}
        for source, target, label in graph.edges:
            self.outgoing.setdefault(source, []).append((target, label))
        self.notes: list[str] = []
        self._summary_cache: dict[tuple[str, tuple[Interval, ...]], FunctionSummary] = {}
        self._active_calls: set[tuple[str, tuple[Interval, ...]]] = set()
        self._depth = 0
        self._depth_limit = 500

    def analyze(self) -> CounterAnalysisResult:
        summary = self._analyze_function(self.function.name, self.inputs)
        return CounterAnalysisResult(summary.counter, sorted(set(self.notes)))

    def _analyze_function(self, name: str, inputs: dict[str, Interval]) -> FunctionSummary:
        function = self.functions[name]
        parameters = [*function.args.posonlyargs, *function.args.args]
        values = tuple(inputs.get(parameter.arg, Interval.unknown()) for parameter in parameters)
        key = (name, values)
        if key in self._summary_cache:
            return self._summary_cache[key]
        if key in self._active_calls or self._depth >= self._depth_limit:
            self.notes.append(f"{name}: recursive interval summary reached the depth limit")
            return FunctionSummary(Interval(0, None), Interval.unknown())

        self._active_calls.add(key)
        self._depth += 1
        environment = self.domain.from_intervals({parameter.arg: value for parameter, value in zip(parameters, values)})
        graph = self.graph if name == self.function.name and function is self.function else self.graph_builder.build(function)
        node_map = {node.node_id: node for node in graph.nodes}
        outgoing: dict[int, list[tuple[int, str]]] = {}
        for source, target, label in graph.edges:
            outgoing.setdefault(source, []).append((target, label))
        old_nodes, old_outgoing = self.nodes, self.outgoing
        self.nodes, self.outgoing = node_map, outgoing
        try:
            initial = CounterState(Interval.exact(0), environment)
            paths = self._walk(0, initial, None, frozenset())
            if not paths:
                result = FunctionSummary(Interval.exact(0), Interval.unknown())
            else:
                total = paths[0].counter
                returns = [path.return_value for path in paths if path.return_value is not None]
                for path in paths[1:]:
                    total = total.join(path.counter)
                return_value = returns[0] if returns else Interval.exact(0)
                for value in returns[1:]:
                    return_value = return_value.join(value)
                result = FunctionSummary(total, return_value)
            self._summary_cache[key] = result
            return result
        finally:
            self.nodes, self.outgoing = old_nodes, old_outgoing
            self._depth -= 1
            self._active_calls.discard(key)

    def _walk(
        self,
        node_id: int,
        state: CounterState,
        stop_at: int | None,
        active: frozenset[int],
    ) -> list[CounterState]:
        if node_id == stop_at:
            return [state]
        if node_id in active:
            self.notes.append(f"CFG cycle at node {node_id} did not converge")
            return [CounterState(state.counter.add(Interval(0, None)), state.environment)]
        node = self.nodes[node_id]
        if node.kind == "exit":
            return [state]
        if node.kind == "entry":
            edges = self.outgoing.get(node_id, [])
            return self._walk(edges[0][0], state, stop_at, active) if edges else [state]
        if isinstance(node.statement, ast.Break):
            return [CounterState(state.counter.add(Interval.exact(1)), state.environment, "break")]
        if isinstance(node.statement, ast.Continue):
            return [CounterState(state.counter.add(Interval.exact(1)), state.environment, "continue")]
        if node.kind in {"for", "while"}:
            return self._visit_loop(node, state, stop_at, active)

        next_state = state.copy(self.domain)
        next_state.counter = next_state.counter.add(Interval.exact(1))
        if node.kind == "branch":
            return self._visit_branch(node, next_state, stop_at, active)
        self._transfer(node.statement, next_state)
        if isinstance(node.statement, ast.Return):
            expression = node.statement.value
            next_state.return_value = self._eval_expression(expression, next_state) if expression else Interval.exact(0)
            next_state.terminal = "return"
            return [next_state]
        edges = self.outgoing.get(node_id, [])
        if not edges:
            return [next_state]
        if len(edges) > 1:
            paths: list[CounterState] = []
            for target, _label in edges:
                paths.extend(self._walk(target, next_state.copy(self.domain), stop_at, active | {node_id}))
            return self._merge_paths(paths)
        target, label = edges[0]
        if label in {"break-unresolved", "continue-unresolved"}:
            kind = "break" if label.startswith("break") else "continue"
            return [CounterState(next_state.counter, next_state.environment, kind)]
        return self._walk(target, next_state, stop_at, active | {node_id})

    def _visit_branch(
        self,
        node: CFGNode,
        state: CounterState,
        stop_at: int | None,
        active: frozenset[int],
    ) -> list[CounterState]:
        statement = node.statement
        if not isinstance(statement, ast.If):
            return [CounterState(state.counter.add(Interval(0, None)), state.environment)]
        condition = self._eval_expression(statement.test, state)
        truth = condition.truth()
        result: list[CounterState] = []
        for target, label in self.outgoing.get(node.node_id, []):
            branch_truth = label.startswith("true")
            if truth is not None and truth != branch_truth:
                continue
            environment = self.domain.assume(state.environment, statement.test, branch_truth)
            if environment is None:
                continue
            branch_state = CounterState(state.counter, environment)
            result.extend(self._walk(target, branch_state, stop_at, active | {node.node_id}))
        return self._merge_paths(result)

    def _visit_loop(
        self,
        node: CFGNode,
        state: CounterState,
        stop_at: int | None,
        active: frozenset[int],
    ) -> list[CounterState]:
        statement = node.statement
        edges = self.outgoing.get(node.node_id, [])
        body_edges = [edge for edge in edges if edge[1] == "iterate"]
        exit_edges = [edge for edge in edges if edge[1] != "iterate"]
        if len(body_edges) != 1 or len(exit_edges) != 1:
            self.notes.append(f"line {node.line}: CFG loop does not have one body and one exit")
            return [CounterState(state.counter.add(Interval(0, None)), state.environment)]

        if isinstance(statement, ast.For):
            iterations, loop_value = self._for_range(statement.iter, state.environment)
            body_environment = self.domain.copy(state.environment)
            body_environment = self._assign_loop_target(statement.target, loop_value, body_environment)
        elif isinstance(statement, ast.While):
            iterations, loop_value, body_environment = self._while_summary(statement, state.environment)
        else:
            iterations, loop_value, body_environment = Interval(0, None), Interval.unknown(), self.domain.copy(state.environment)

        # A loop header executes once for each body iteration and once more to exit.
        header_visits = Interval(
            iterations.lower + 1 if iterations.lower is not None else 1,
            iterations.upper + 1 if iterations.upper is not None else None,
        )
        body_paths = self._walk(
            body_edges[0][0],
            CounterState(Interval.exact(0), body_environment),
            node.node_id,
            active | {node.node_id},
        )
        regular_paths = [path for path in body_paths if path.terminal in {None, "continue"}]
        break_paths = [path for path in body_paths if path.terminal == "break"]
        return_paths = [path for path in body_paths if path.terminal == "return"]
        if regular_paths:
            per_iteration = regular_paths[0].counter
            for path in regular_paths[1:]:
                per_iteration = per_iteration.join(path.counter)
        elif break_paths:
            per_iteration = break_paths[0].counter
        else:
            per_iteration = Interval(0, None)

        early_exit = bool(break_paths)
        if early_exit:
            body_visits = Interval(
                0,
                iterations.upper * per_iteration.upper
                if iterations.upper is not None and per_iteration.upper is not None
                else None,
            )
            header_visits = Interval(1, header_visits.upper)
        else:
            body_visits = per_iteration.multiply(iterations)
        loop_cost = header_visits.add(body_visits)

        after_environment = self.domain.copy(state.environment)
        if isinstance(statement, ast.For):
            after_environment = self._assign_loop_target(statement.target, loop_value, after_environment)
        elif isinstance(statement, ast.While):
            after_environment = self.domain.join(after_environment, body_environment)

        continuation = exit_edges[0][0]
        post_paths = self._walk(
            continuation,
            CounterState(state.counter.add(loop_cost), after_environment),
            stop_at,
            active | {node.node_id},
        )
        if return_paths:
            max_body = per_iteration.upper
            max_iter = iterations.upper
            upper = None if max_body is None or max_iter is None else state.counter.upper + (max_iter + 1) * (max_body + 1)
            lower = state.counter.lower
            for returned in return_paths:
                post_paths.append(CounterState(Interval(lower, upper), returned.environment, "return", returned.return_value))
        return self._merge_paths(post_paths)

    def _transfer(self, statement: ast.stmt | None, state: CounterState) -> None:
        if isinstance(statement, ast.Assign):
            value = self._eval_expression(statement.value, state)
            for target in statement.targets:
                state.environment = self.domain.assign(state.environment, target, value)
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            value = self._eval_expression(statement.value, state)
            state.environment = self.domain.assign(state.environment, statement.target, value)
        elif isinstance(statement, ast.AugAssign):
            old = self.domain.evaluate(statement.target, state.environment)
            right = self._eval_expression(statement.value, state)
            if isinstance(statement.op, ast.Add):
                value = old.add(right)
            elif isinstance(statement.op, ast.Sub):
                value = old.subtract(right)
            elif isinstance(statement.op, ast.Mult):
                value = old.multiply(right)
            elif isinstance(statement.op, ast.FloorDiv):
                value = old.floor_divide(right)
            elif isinstance(statement.op, ast.Mod):
                value = old.modulo(right)
            else:
                value = Interval.unknown()
            state.environment = self.domain.assign(state.environment, statement.target, value)
        elif isinstance(statement, ast.Expr):
            self._eval_expression(statement.value, state)

    def _eval_expression(self, expression: ast.AST | None, state: CounterState) -> Interval:
        if expression is None:
            return Interval.exact(0)
        if isinstance(expression, ast.Call):
            name = call_name(expression)
            argument_values = [self._eval_expression(argument, state) for argument in expression.args]
            for keyword in expression.keywords:
                self._eval_expression(keyword.value, state)
            if name in self.functions and self.graph_builder is not None:
                callee = self.functions[name]
                parameters = [*callee.args.posonlyargs, *callee.args.args]
                call_inputs = {
                    parameter.arg: argument_values[index] if index < len(argument_values) else Interval.unknown()
                    for index, parameter in enumerate(parameters)
                }
                summary = self._analyze_function(name, call_inputs)
                state.counter = state.counter.add(summary.counter)
                return summary.return_value
            if name == "len" and expression.args and isinstance(expression.args[0], (ast.List, ast.Tuple, ast.Set)):
                return Interval.exact(len(expression.args[0].elts))
            if name == "range":
                return Interval.unknown()
            return Interval.unknown()
        if isinstance(expression, ast.BoolOp):
            values = [self._eval_expression(value, state) for value in expression.values]
            known = [value.truth() for value in values]
            if isinstance(expression.op, ast.And) and False in known:
                return Interval.exact(0)
            if isinstance(expression.op, ast.Or) and True in known:
                return Interval.exact(1)
            return Interval(0, 1) if any(value is None for value in known) else Interval.exact(int(all(known) if isinstance(expression.op, ast.And) else any(known)))
        if isinstance(expression, ast.BinOp):
            left = self._eval_expression(expression.left, state)
            right = self._eval_expression(expression.right, state)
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
            return Interval.unknown()
        if isinstance(expression, ast.UnaryOp):
            value = self._eval_expression(expression.operand, state)
            if isinstance(expression.op, ast.Not):
                truth = value.truth()
                return Interval.exact(int(not truth)) if truth is not None else Interval(0, 1)
            if isinstance(expression.op, ast.USub):
                return Interval(-value.upper if value.upper is not None else None, -value.lower if value.lower is not None else None)
            return value
        if isinstance(expression, ast.Compare) and len(expression.ops) == 1 and len(expression.comparators) == 1:
            left = self._eval_expression(expression.left, state)
            right = self._eval_expression(expression.comparators[0], state)
            known = left.compare(_compare_symbol(expression.ops[0]), right)
            return Interval.exact(int(known)) if known is not None else Interval(0, 1)
        return self.domain.evaluate(expression, state.environment)

    def _for_range(self, iterable: ast.AST, environment: object) -> tuple[Interval, Interval]:
        if isinstance(iterable, ast.Call) and call_name(iterable) == "range":
            args = [self.domain.evaluate(argument, environment) for argument in iterable.args]
            if not 1 <= len(args) <= 3 or any(value.lower is None or value.upper is None for value in args):
                return Interval(0, None), Interval.unknown()
            if len(args) == 1:
                starts, stops, steps = [0], _endpoints(args[0]), [1]
            elif len(args) == 2:
                starts, stops, steps = _endpoints(args[0]), _endpoints(args[1]), [1]
            else:
                if not args[2].is_exact:
                    return Interval(0, None), Interval.unknown()
                starts, stops, steps = _endpoints(args[0]), _endpoints(args[1]), _endpoints(args[2])
            counts: list[int] = []
            values: list[int] = []
            for start, stop, step in product(starts, stops, steps):
                if step == 0:
                    continue
                count = len(range(start, stop, step))
                counts.append(count)
                if count:
                    values.extend((start, start + (count - 1) * step))
            if not counts:
                return Interval(0, None), Interval.unknown()
            return Interval(min(counts), max(counts)), Interval(min(values), max(values)) if values else Interval.unknown()
        if isinstance(iterable, (ast.List, ast.Tuple, ast.Set)):
            values = [self.domain.evaluate(item, environment) for item in iterable.elts]
            if not values:
                return Interval.exact(0), Interval.unknown()
            joined = values[0]
            for value in values[1:]:
                joined = joined.join(value)
            return Interval.exact(len(values)), joined
        if isinstance(iterable, ast.Name):
            size = self.domain.bounds(environment, iterable.id)
            if size.lower is not None and size.upper is not None:
                return Interval(max(0, size.lower), max(0, size.upper)), Interval.unknown()
        return Interval(0, None), Interval.unknown()

    def _while_summary(
        self, statement: ast.While, environment: object
    ) -> tuple[Interval, Interval, object]:
        invariant = self._while_invariant(statement, environment)
        guarded = self.domain.assume(invariant, statement.test, True) or self.domain.copy(invariant)
        variable = self._guard_variable(statement.test)
        if variable is None:
            self.notes.append(f"line {statement.lineno}: while-loop guard is not a simple comparison")
            return Interval(0, None), Interval.unknown(), guarded
        induction = self._find_induction(statement, variable)
        if induction is None:
            self.notes.append(f"line {statement.lineno}: while-loop has no supported numeric induction for {variable}")
            return Interval(0, None), Interval.unknown(), guarded
        _variable, update = induction
        starts = _sample_points(self.domain.bounds(environment, variable))
        bound_node, comparison = self._guard_for(statement.test, variable)
        if bound_node is None:
            self.notes.append(f"line {statement.lineno}: while-loop guard is not a simple comparison")
            return Interval(0, None), self.domain.bounds(guarded, variable), guarded
        bounds = _sample_points(self.domain.evaluate(bound_node, environment))
        if not starts or not bounds:
            self.notes.append(f"line {statement.lineno}: while-loop input range is unbounded")
            return Interval(0, None), self.domain.bounds(guarded, variable), guarded
        counts: list[int] = []
        body_values: list[int] = []
        for start, bound in product(starts, bounds):
            value = start
            count = 0
            while _compare_values(value, comparison, bound):
                if count >= self.max_loop_steps:
                    self.notes.append(f"line {statement.lineno}: while-loop exceeded the numeric iteration limit")
                    return Interval(0, None), self.domain.bounds(guarded, variable), guarded
                body_values.append(value)
                updated = _apply_update(value, update)
                if updated == value:
                    self.notes.append(f"line {statement.lineno}: while-loop induction made no progress")
                    return Interval(0, None), self.domain.bounds(guarded, variable), guarded
                value = updated
                count += 1
            counts.append(count)
        if not counts:
            return Interval.exact(0), Interval.unknown(), guarded
        loop_value = Interval(min(body_values), max(body_values)) if body_values else Interval.unknown()
        guarded = self.domain.set_interval(guarded, variable, loop_value)
        return Interval(min(counts), max(counts)), loop_value, guarded

    def _while_invariant(self, statement: ast.While, environment: object) -> object:
        """Compute a small interval fixed point using widening and narrowing."""
        entry = self.domain.copy(environment)
        head = self.domain.copy(entry)
        for iteration in range(8):
            post = self._abstract_block(statement.body, head)
            joined = self.domain.join(entry, post)
            following = joined if iteration < 1 else self.domain.widen(head, joined)
            if following == head:
                break
            head = following
        guard = self.domain.assume(head, statement.test, True)
        if guard is None:
            return head
        post = self._abstract_block(statement.body, guard)
        candidate = self.domain.join(entry, post)
        narrowed = self.domain.narrow(head, candidate)
        return self.domain.assume(narrowed, statement.test, True) or narrowed

    def _abstract_block(self, statements: list[ast.stmt], environment: object) -> object:
        current = self.domain.copy(environment)
        for statement in statements:
            if isinstance(statement, ast.Assign):
                value = self.domain.evaluate(statement.value, current)
                for target in statement.targets:
                    current = self.domain.assign(current, target, value)
            elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
                current = self.domain.assign(current, statement.target, self.domain.evaluate(statement.value, current))
            elif isinstance(statement, ast.AugAssign):
                old = self.domain.evaluate(statement.target, current)
                amount = self.domain.evaluate(statement.value, current)
                if isinstance(statement.op, ast.Add):
                    value = old.add(amount)
                elif isinstance(statement.op, ast.Sub):
                    value = old.subtract(amount)
                elif isinstance(statement.op, ast.Mult):
                    value = old.multiply(amount)
                elif isinstance(statement.op, ast.FloorDiv):
                    value = old.floor_divide(amount)
                else:
                    value = Interval.unknown()
                current = self.domain.assign(current, statement.target, value)
            elif isinstance(statement, ast.If):
                true_env = self.domain.assume(current, statement.test, True)
                false_env = self.domain.assume(current, statement.test, False)
                branches = []
                if true_env is not None:
                    branches.append(self._abstract_block(statement.body, true_env))
                if false_env is not None:
                    branches.append(self._abstract_block(statement.orelse, false_env))
                if branches:
                    merged = branches[0]
                    for branch in branches[1:]:
                        merged = self.domain.join(merged, branch)
                    current = merged
            elif isinstance(statement, (ast.For, ast.While)):
                for child in ast.walk(statement):
                    if isinstance(child, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
                        for name in _target_names(child):
                            current = self.domain.set_interval(current, name, Interval.unknown())
        return current

    @staticmethod
    def _guard_variable(condition: ast.AST) -> str | None:
        if not isinstance(condition, ast.Compare) or len(condition.ops) != 1 or len(condition.comparators) != 1:
            return None
        if isinstance(condition.left, ast.Name):
            return condition.left.id
        if isinstance(condition.comparators[0], ast.Name):
            return condition.comparators[0].id
        return None

    @staticmethod
    def _find_induction(statement: ast.While, variable: str) -> tuple[str, tuple[str, int] | None] | None:
        # Only accept an update on every iteration. An update hidden under an
        # if/return/break branch is not a valid ranking step for this summary.
        for child in statement.body:
            if isinstance(child, ast.AugAssign) and isinstance(child.target, ast.Name) and child.target.id == variable:
                if isinstance(child.op, ast.Add) and isinstance(child.value, ast.Constant) and isinstance(child.value.value, int):
                    return child.target.id, ("add", child.value.value)
                if isinstance(child.op, ast.Sub) and isinstance(child.value, ast.Constant) and isinstance(child.value.value, int):
                    return child.target.id, ("add", -child.value.value)
                if isinstance(child.op, ast.FloorDiv) and isinstance(child.value, ast.Constant) and isinstance(child.value.value, int) and child.value.value > 1:
                    return child.target.id, ("floordiv", child.value.value)
                if isinstance(child.op, ast.Mult) and isinstance(child.value, ast.Constant) and isinstance(child.value.value, int):
                    return child.target.id, ("mul", child.value.value)
            if isinstance(child, ast.Assign) and len(child.targets) == 1 and isinstance(child.targets[0], ast.Name) and child.targets[0].id == variable:
                target = child.targets[0].id
                value = child.value
                if isinstance(value, ast.BinOp) and isinstance(value.left, ast.Name) and value.left.id == target and isinstance(value.right, ast.Constant) and isinstance(value.right.value, int):
                    if isinstance(value.op, ast.Add):
                        return target, ("add", value.right.value)
                    if isinstance(value.op, ast.Sub):
                        return target, ("add", -value.right.value)
                    if isinstance(value.op, ast.FloorDiv) and value.right.value > 1:
                        return target, ("floordiv", value.right.value)
        return None

    @staticmethod
    def _guard_for(condition: ast.AST, variable: str) -> tuple[ast.AST | None, str]:
        if not isinstance(condition, ast.Compare) or len(condition.ops) != 1 or len(condition.comparators) != 1:
            return None, "?"
        left, right, operation = condition.left, condition.comparators[0], condition.ops[0]
        if isinstance(left, ast.Name) and left.id == variable:
            return right, _compare_symbol(operation)
        if isinstance(right, ast.Name) and right.id == variable:
            return left, _reverse_compare(_compare_symbol(operation))
        return None, "?"

    def _assign_loop_target(self, target: ast.AST, value: Interval, environment: object) -> object:
        if isinstance(target, ast.Name):
            return self.domain.assign(environment, target, value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for child in target.elts:
                if isinstance(child, ast.Name):
                    environment = self.domain.assign(environment, child, Interval.unknown())
        return environment

    def _merge_paths(self, paths: list[CounterState]) -> list[CounterState]:
        if not paths:
            return []
        groups: dict[tuple[str | None, str], CounterState] = {}
        for path in paths:
            return_key = str(path.return_value) if path.return_value is not None else ""
            key = path.terminal, return_key
            current = groups.get(key)
            if current is None:
                groups[key] = path
            else:
                current.counter = current.counter.join(path.counter)
                current.environment = self.domain.join(current.environment, path.environment)
                if current.return_value is not None and path.return_value is not None:
                    current.return_value = current.return_value.join(path.return_value)
        return list(groups.values())


def _sample_points(interval: Interval) -> list[int]:
    if interval.lower is None or interval.upper is None:
        return []
    if interval.upper - interval.lower <= 200:
        return list(range(interval.lower, interval.upper + 1))
    return sorted({interval.lower, interval.upper})


def _endpoints(interval: Interval) -> list[int]:
    if interval.lower is None or interval.upper is None:
        return []
    return sorted({interval.lower, interval.upper})


def _apply_update(value: int, update: tuple[str, int] | None) -> int:
    if update is None:
        return value
    operation, amount = update
    if operation == "add":
        return value + amount
    if operation == "floordiv":
        return value // amount
    if operation == "mul":
        return value * amount
    return value


def _compare_values(left: int, operation: str, right: int) -> bool:
    return {
        "<": left < right,
        "<=": left <= right,
        ">": left > right,
        ">=": left >= right,
        "==": left == right,
        "!=": left != right,
    }.get(operation, False)


def _compare_symbol(operation: ast.cmpop) -> str:
    return {
        ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=",
    }.get(type(operation), "?")


def _reverse_compare(operation: str) -> str:
    return {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}.get(operation, "?")


def _target_names(statement: ast.stmt) -> set[str]:
    result: set[str] = set()
    targets: list[ast.AST] = []
    if isinstance(statement, ast.Assign):
        targets = statement.targets
    elif isinstance(statement, (ast.AugAssign, ast.AnnAssign)):
        targets = [statement.target]
    for target in targets:
        for node in ast.walk(target):
            if isinstance(node, ast.Name):
                result.add(node.id)
    return result
