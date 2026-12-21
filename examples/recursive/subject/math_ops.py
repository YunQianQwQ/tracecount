"""Recursive functions for demonstrating function-entry counts."""


def factorial(value: int) -> int:
    if value <= 1:
        return 1
    return value * factorial(value - 1)


def fibonacci(value: int) -> int:
    if value <= 1:
        return value
    return fibonacci(value - 1) + fibonacci(value - 2)

def test(value: int) -> int:
    visit = 1
    for i in range(value * value):
        if i % value == 0:
            visit = visit + 1
    return visit