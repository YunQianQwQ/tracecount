"""Run two- and three-level nested-loop workloads."""

from subject.workloads import count_pairs, count_triples


print("pair body visits at size 3 =", count_pairs(3))
print("triple body visits at size 3 =", count_triples(3))
