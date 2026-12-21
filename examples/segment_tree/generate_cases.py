"""Generate deterministic n=50 cases and brute-force expected answers."""

from __future__ import annotations

import random
from pathlib import Path


N = 50
MOD = 998_244_353
SEED = 20_260_306
CASE_DIR = Path(__file__).resolve().parent / "cases"


def make_interval(rng: random.Random, index: int) -> tuple[int, int]:
    if index % 12 == 0:
        return 1, N
    if index % 12 == 1:
        return 25, 25
    if index % 12 == 2:
        return 1, 25
    if index % 12 == 3:
        return 26, N
    left = rng.randint(1, N)
    right = rng.randint(1, N)
    return min(left, right), max(left, right)


def make_operations(name: str, count: int, rng: random.Random) -> list[tuple[int, ...]]:
    operations: list[tuple[int, ...]] = []
    for i in range(count):
        left, right = make_interval(rng, i)
        if name == "mixed":
            operation = i % 3 + 1
        elif name == "overlap":
            # Repeatedly update overlapping middle ranges, with queries between them.
            operation = (1, 2, 3, 1, 3, 2, 3, 3)[i % 8]
            left, right = ((5, 45), (10, 40), (1, 50), (20, 50),
                           (8, 32), (15, 35), (1, 25), (26, 50))[i % 8]
        else:
            operation = rng.choices((1, 2, 3), weights=(4, 3, 3), k=1)[0]

        if operation == 1:
            operations.append((1, left, right, rng.randint(0, 20)))
        elif operation == 2:
            operations.append((2, left, right, rng.randint(0, 1000)))
        else:
            operations.append((3, left, right))
    return operations


def solve_bruteforce(values: list[int], operations: list[tuple[int, ...]]) -> list[int]:
    data = values[:]
    answers: list[int] = []
    for operation in operations:
        kind, left, right = operation[:3]
        if kind == 1:
            multiplier = operation[3] % MOD
            for index in range(left - 1, right):
                data[index] = data[index] * multiplier % MOD
        elif kind == 2:
            addition = operation[3] % MOD
            for index in range(left - 1, right):
                data[index] = (data[index] + addition) % MOD
        else:
            answers.append(sum(data[left - 1:right]) % MOD)
    return answers


def write_case(name: str, operation_count: int, rng: random.Random) -> None:
    values = [rng.randint(0, 10_000) for _ in range(N)]
    operations = make_operations(name, operation_count, rng)
    input_lines = [f"{N} {operation_count} {MOD}", " ".join(map(str, values))]
    input_lines.extend(" ".join(map(str, operation)) for operation in operations)
    expected = solve_bruteforce(values, operations)

    (CASE_DIR / f"{name}_n50.in").write_text("\n".join(input_lines) + "\n", encoding="utf-8")
    expected_text = "\n".join(map(str, expected))
    if expected_text:
        expected_text += "\n"
    (CASE_DIR / f"{name}_n50.out").write_text(expected_text, encoding="utf-8")


def main() -> None:
    CASE_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    write_case("mixed", 120, rng)
    write_case("overlap", 240, rng)
    write_case("stress", 600, rng)
    print(f"Generated 3 deterministic cases in {CASE_DIR}")


if __name__ == "__main__":
    main()
