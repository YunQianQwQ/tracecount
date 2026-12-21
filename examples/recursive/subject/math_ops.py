"""A recursive function for demonstrating function-entry counts."""


def factorial(value: int) -> int:
    if value <= 1:
        return 1
    return value * factorial(value - 1)
