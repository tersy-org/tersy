# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Checking time only. Inputs built before the timer starts."""
from random import Random
from statistics import median
from time import perf_counter_ns

from proof import prove
from test_shapes import APPEND, KEYS, chain, items, make_tree


def measure(label, program):
    samples = []
    for _ in range(11):
        start = perf_counter_ns()
        prove(program)
        samples.append((perf_counter_ns() - start) / 1e6)
    print(label, round(median(samples), 3), "ms")


if __name__ == "__main__":
    measure("while append", chain(0) + [("loop", APPEND)])
    for n in (500, 1000, 2000):
        p = [("new", "0")]
        for i in range(1, n):
            p.extend([("new", str(i)), ("set", (str(i-1), "next"), str(i))])
        measure(f"chain {n}", p)
    for n in (16, 64, 128):
        measure(f"index {n}", items(n) + [("take", "x", ("items", "*"))])
        p, _, _ = make_tree(Random(42), n)
        measure(f"search {n}", p + [("new", "src"), ("new", "branch"),
                ("set", ("src", "left"), "branch"), ("search", "dst", "0", KEYS),
                ("take", ("dst", "extra"), ("src", "left"))])
        measure(f"mirror {n}", p + [("recursive", [("swap", KEYS)], "0", KEYS)])
