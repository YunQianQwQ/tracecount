"""A tiny loop-and-helper example for dynamic counting."""


def is_even(value: int) -> bool:
    return value % 2 == 0


def count_even(values: list[int]) -> int:
    count = 0
    for value in values:
        if is_even(value):
            count += 1
    return count
