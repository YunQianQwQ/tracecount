"""Two- and three-level loops with explicit body-visit counters."""


def count_pairs(size: int) -> int:
    visits = 0
    for left in range(size):
        for right in range(size):
            visits += 1
    return visits


def count_triples(size: int) -> int:
    visits = 0
    for first in range(size):
        for second in range(size):
            for third in range(size):
                visits += 1
    return visits
