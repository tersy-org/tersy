# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Optional stress test of the actual compiler. No heap model is imported."""
import random
import subprocess
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

compiler = Path(__file__).resolve().parents[1] / "bootstrap/linux-amd64"


def program(seed):
    r = random.Random(seed)
    n = r.randrange(3, 32)
    edges = {}
    slots = [(0, "left"), (0, "right")]
    lines = ["type Tree", "left: Tree?", "right: Tree?", "extra: Tree?", "end",
             "fn main()", "fixed n0 = Tree()"]
    for i in range(1, n):
        p, key = slots.pop(r.randrange(len(slots)))
        edges[i] = p, key
        slots.extend([(i, "left"), (i, "right")])
        lines.extend([f"fixed n{i} = Tree()", f"n{p}.{key} = n{i}"])
    src = r.randrange(1, n)
    dst = r.randrange(n)
    if r.randrange(2):
        dst = src
        for _ in range(r.randrange(4)):
            children = [k for k, (p, _) in edges.items() if p == dst]
            if children:
                dst = r.choice(children)
    # Independent reference check by walking down from the chosen branch.
    sub = [src]
    for node in sub:
        sub.extend(k for k, (p, _) in edges.items() if p == node)
    parent, key = edges[src]
    lines += [f"fixed alias = n{dst}", f"alias.extra = take(n{parent}.{key})",
              f"print(alias.extra == n{src})", "end"]
    return "\n".join(lines) + "\n", dst not in sub


def run():
    times = []
    accepted = 0
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "tree.ty"
        exe = Path(d) / "tree"
        for seed in range(300):
            text, safe = program(seed)
            path.write_text(text)
            start = perf_counter()
            check = subprocess.run([compiler, "check", path], capture_output=True, timeout=5)
            times.append(perf_counter() - start)
            if (safe and check.returncode) or (not safe and
                    (not check.returncode or b"loop-free" not in check.stderr)):
                raise AssertionError((seed, text, check.stderr))
            if safe:
                accepted += 1
                subprocess.run([compiler, "build", path, exe], check=True, timeout=5)
                if subprocess.check_output([exe], timeout=5) != b"true\n":
                    raise AssertionError(seed)
                exe.unlink()
    print(accepted, "accepted and ran,", len(times)-accepted, "rejected,",
          round(median(times)*1000, 2), "ms median check including process startup")


if __name__ == "__main__":
    run()
