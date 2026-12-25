# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Measure Linux build time, output size and execution time. No timing thresholds."""
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter

root = Path(__file__).resolve().parents[1]
compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "bootstrap/linux-amd64"


def measure(src, args, expected):
    exe = work / "program"
    builds, runs = [], []
    for _ in range(3):
        start = perf_counter()
        subprocess.run([compiler, "build", src, exe], check=True, timeout=60)
        builds.append(perf_counter() - start)
        start = perf_counter()
        output = subprocess.check_output([exe, *args], timeout=60)
        runs.append(perf_counter() - start)
        if output != expected:
            raise AssertionError((src, output, expected))
        size = exe.stat().st_size
        exe.unlink()
    print(f"{src.name:16} {median(builds):8.4f} {size:10} {median(runs):8.4f}", flush=True)


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    print("workload          build(s)      bytes   run(s)")
    straight = work / "straight.ty"
    straight.write_text("fn main()\n def i = 0\n" + " i = i+1\n" * 99996 + " print(i)\nend\n")
    measure(straight, [], b"99996\n")
    loops = work / "loops.ty"
    loops.write_text("""fn main()
    def total = 0
    def i = 0
    while i < 50000000
        total = total+(i*3+1)
        i = i+1
    end
    print(total)
end
""")
    measure(loops, [], b"3749999975000000\n")
    helpers = work / "helpers.ty"
    helpers.write_text("""fn step(x:int) -> int
    return x*3
end
fn add(x:int,y:int) -> int
    return x+y
end
""" + loops.read_text().replace("total+(i*3+1)", "add(total,step(i)+1)"))
    measure(helpers, [], b"3749999975000000\n")
    measure(root / "tests/million.ty", ["1000000"], b"9888890\n")
    measure(root / "tests/memory.ty", [], b"3000000\n2999999\n")
