"""Two- and three-level loops with explicit body-visit counters."""


def count_pairs(size: int) -> int:
    visits = 0
    for left in range(size):
        if left % 2 == 0:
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


def count_with_while(size: int) -> int:
    counter = 0
    index = 0
    while index < size:
        counter += 1
        index += 1
    return counter


def count_rectangle(rows: int, cols: int) -> int:
    visits = 0
    for row in range(rows):
        for col in range(cols):
            visits += 1
    return visits

def test_two_input(n: int, m: int) -> int:
    visits = 0
    for i in range(n):
        for j in range(m):
            for k in range(i * j):
                visits = visits + 1
    return visits
