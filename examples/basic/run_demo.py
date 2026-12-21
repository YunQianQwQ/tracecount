"""Run a small workload while TraceCount observes the subject package."""

from subject.app import count_even


print("even values in [1, 2, 3, 4] =", count_even([1, 2, 3, 4]))
print("even values in [6, 7] =", count_even([6, 7]))
