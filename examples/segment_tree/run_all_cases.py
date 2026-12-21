"""Run all segment-tree inputs in one TraceCount session."""

from __future__ import annotations

import io
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path


HERE = Path(__file__).resolve().parent
SUBJECT = HERE / "subject" / "workloads.py"
CASE_DIR = HERE / "cases"


def main() -> None:
    cases = sorted(CASE_DIR.glob("*_n50.in"))
    if not cases:
        raise SystemExit("no cases found; run generate_cases.py first")

    for case_path in cases:
        previous_stdin = sys.stdin
        try:
            with case_path.open("r", encoding="utf-8") as case_input:
                sys.stdin = case_input
                # Keep query answers out of the trace report while still running
                # the real subject code under TraceCount.
                with redirect_stdout(io.StringIO()):
                    runpy.run_path(str(SUBJECT), run_name="__main__")
        finally:
            sys.stdin = previous_stdin
        print(f"ran {case_path.name}")


if __name__ == "__main__":
    main()
