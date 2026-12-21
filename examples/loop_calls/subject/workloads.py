"""An outer loop repeatedly calls a helper that also contains a loop."""


def digit_sum(number: int) -> int:
    total = 0
    while number > 0:
        total += number % 10
        number //= 10
    return total


def total_digit_sum(values: list[int]) -> int:
    total = 0
    for value in values:
        total += digit_sum(value)
    return total
