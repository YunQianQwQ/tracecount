"""Compare subject output on each generated case with the brute-force answer."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
RUN_CASE = HERE / "run_case.py"
CASE_DIR = HERE / "cases"


def main() -> None:
    cases = sorted(CASE_DIR.glob("*_n50.in"))
    if not cases:
        raise SystemExit("no cases found; run generate_cases.py first")

    for case_path in cases:
        result = subprocess.run(
            [sys.executable, str(RUN_CASE), str(case_path)],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        expected = case_path.with_suffix(".out").read_text(encoding="utf-8").strip()
        actual = result.stdout.strip()
        if actual != expected:
            raise SystemExit(f"{case_path.name}: output mismatch")
        print(f"{case_path.name}: OK")


if __name__ == "__main__":
    main()
