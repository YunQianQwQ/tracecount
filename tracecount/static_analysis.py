"""Command-line interface for static execution-count analysis."""

from __future__ import annotations

import argparse
from pathlib import Path
from collections.abc import Sequence

from .static_analyzer import StaticExecutionAnalyzer
from .static_interval import Interval


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tracecount-static",
        description="Numerically analyze total CFG counter visits for a supported Python subset.",
    )
    parser.add_argument("source", type=Path, help="Python source file to analyze.")
    parser.add_argument("--function", required=True, help="Entry function to analyze.")
    parser.add_argument("--size", type=int, help="Set the first parameter to this exact integer.")
    parser.add_argument(
        "--input",
        action="append",
        default=[],
        metavar="NAME=VALUE|LOW:HIGH",
        help="Set a numeric input to an exact integer or a closed interval; may be repeated.",
    )
    parser.add_argument("--dot", type=Path, help="Write the entry function's CFG as Graphviz DOT.")
    args = parser.parse_args(argv)
    inputs: dict[str, Interval] = {}
    for entry in args.input:
        if "=" not in entry:
            parser.error(f"invalid --input {entry!r}; expected NAME=VALUE or NAME=LOW:HIGH")
        name, raw = entry.split("=", 1)
        if not name.isidentifier():
            parser.error(f"invalid input name {name!r}")
        try:
            if ":" in raw:
                lower_text, upper_text = raw.split(":", 1)
                lower, upper = int(lower_text), int(upper_text)
                if lower > upper:
                    raise ValueError
                inputs[name] = Interval(lower, upper)
            else:
                inputs[name] = Interval.exact(int(raw))
        except ValueError:
            parser.error(f"invalid numeric interval {raw!r}; use an integer or LOW:HIGH")

    analyzer = StaticExecutionAnalyzer(args.source)
    function = analyzer.functions.get(args.function)
    if function is None:
        available = ", ".join(sorted(analyzer.functions))
        parser.error(f"function {args.function!r} not found; available: {available}")
    parameter_names = {argument.arg for argument in [*function.args.posonlyargs, *function.args.args]}
    unknown_inputs = sorted(set(inputs) - parameter_names)
    if unknown_inputs:
        parser.error(f"unknown positional parameter(s): {', '.join(unknown_inputs)}")
    print(analyzer.analyze(args.function, args.size, inputs))
    if args.dot:
        cfg = analyzer.build_cfg(analyzer.functions[args.function])
        args.dot.parent.mkdir(parents=True, exist_ok=True)
        args.dot.write_text(cfg.to_dot(), encoding="utf-8")
        print(f"\nCFG written to {args.dot}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
