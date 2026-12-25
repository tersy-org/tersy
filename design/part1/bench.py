# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Median wall time. Setup and invariant checks outside timed regions."""
from statistics import median
from time import perf_counter_ns
from model import Heap, empty


def measure(label, count, operation):
    samples = []
    for _ in range(7):
        start = perf_counter_ns()
        operation(count)
        samples.append((perf_counter_ns() - start) / count)
    print(label, round(median(samples)), "ns/op")


def aliases(count):
    m = Heap()
    holder = m.new("holder")
    owners = [m.cell(holder, i) for i in range(1000)]
    for i, owner in enumerate(owners):
        m.new("value")
        m.write(owner, m.local("value"))
        for j in range(count):
            m.write(m.local((i, j)), owner)
    start = perf_counter_ns()
    for owner in owners:
        m.drop(owner)
    elapsed = perf_counter_ns() - start
    m.finish()
    return round(elapsed / len(owners))


def run():
    m = Heap()
    m.new("a")
    a, b = m.local("a"), m.local("b")

    def reads(n):
        for _ in range(n):
            m.read(a)

    def moves(n):
        for _ in range(n // 2):
            m.write(b, a, take=True)
            m.write(a, b, take=True)

    def looks(n):
        for _ in range(n // 2):
            m.write(b, a)
            m.write(b, empty)

    measure("read", 50000, reads)
    measure("look/clear", 50000, looks)
    measure("move", 50000, moves)
    m.finish()
    for count in (0, 10, 100):
        print("drop with", count, "looks", median(aliases(count) for _ in range(7)), "ns")




def static_cost(n):
    from proof import prove
    import tracemalloc

    program = [("new", "0")]
    for i in range(1, n):
        program.extend([("new", str(i)), ("set", (str(i-1), "next"), str(i))])
    samples = []
    for _ in range(7):
        start = perf_counter_ns()
        prove(program)
        samples.append(perf_counter_ns() - start)
    tracemalloc.start()
    prove(program)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    print(n, "nodes", round(median(samples)/1e6, 2), "ms", round(peak/1024), "KiB")


if __name__ == "__main__":
    run()
    for length in (500, 1000, 2000):
        static_cost(length)
