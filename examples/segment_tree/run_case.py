"""Run the segment-tree subject against one input file."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
SUBJECT = HERE / "subject" / "workloads.py"


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: run_case.py CASE.in")
    case_path = Path(sys.argv[1]).expanduser().resolve()
    if not case_path.is_file():
        raise SystemExit(f"case file does not exist: {case_path}")

    previous_stdin = sys.stdin
    try:
        with case_path.open("r", encoding="utf-8") as case_input:
            sys.stdin = case_input
            runpy.run_path(str(SUBJECT), run_name="__main__")
    finally:
        sys.stdin = previous_stdin


if __name__ == "__main__":
    main()
