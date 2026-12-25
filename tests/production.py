# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Deterministic Linux execution tests. Run with python3 -B tests/production.py."""
import math
import random
import subprocess
import tempfile
from pathlib import Path

COMPILER = Path(__file__).resolve().parents[1] / "bootstrap/linux-amd64"
LOW, HIGH = -(2**63), 2**63 - 1


def run_program(work, name, source, expected, error=""):
    src, exe = work / (name + ".ty"), work / name
    src.write_text(source)
    subprocess.run([COMPILER, "build", src, exe], check=True, timeout=60)
    result = subprocess.run([exe], capture_output=True, text=True, timeout=30)
    if result.returncode != int(bool(error)) or result.stderr != error:
        raise AssertionError((name, result.returncode, result.stderr))
    lines = result.stdout.splitlines()
    if lines != expected:
        i = next((i for i, pair in enumerate(zip(lines, expected))
                  if pair[0] != pair[1]), min(len(lines), len(expected)))
        raise AssertionError((name, i, lines[i:i+3], expected[i:i+3]))


def arithmetic(work):
    rng = random.Random(7831)
    edges = [LOW, LOW+1, -3037000500, -2, -1, 0, 1, 2, 3037000499, HIGH-1, HIGH]
    cases = [(a, b) for a in edges for b in edges]
    cases.extend((rng.randint(LOW, HIGH), rng.randint(-9999, 9999)) for _ in range(160))
    constants, body, expected = [], [], []
    for a, b in cases:
        results = {"+": a+b, "-": a-b, "*": a*b}
        if b and (a, b) != (LOW, -1):
            # Python // rounds down. Tersy truncates toward zero.
            q = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                q = -q
            results.update({"/": q, "%": a-q*b})
        for op, value in results.items():
            if LOW <= value <= HIGH:
                expr = f"({a}) {op} ({b})"
                key = f"answer{len(constants)}"
                constants.append(f"fixed {key} = {expr}")
                body.extend([f"print({expr})", f"print({key})"])
                expected.extend([str(value)] * 2)
        n = abs(a) % (HIGH+1)
        body += [f"print(try sqrt({n}))", f'print(try parse_int(to_str({a})))']
        expected += [str(math.isqrt(n)), str(a)]
    run_program(work, "arithmetic", "\n".join(
        ["use math: sqrt", *constants, "fn main()", *body, "end"]), expected)
    print(len(expected), "arithmetic, conversion and square root results checked")


def containers(work):
    rng = random.Random(314159)
    items, table = [], {}
    body = ["fn main()", "fixed xs = List[int]()", "fixed m = Map[str,int]()"]
    expected = []
    for i in range(1200):
        k, v = rng.randrange(32), rng.randrange(-8, 9)
        key = f'to_str({k})'
        action = rng.randrange(6)
        if action == 0:
            body.append(f"xs.add({v})")
            items.append(v)
        elif action == 1:
            body.append(f"xs.remove({v})")
            if v in items:
                items.remove(v)
        elif action == 2 and items:
            j = rng.randrange(len(items))
            body.append(f"xs[{j}] = {v}")
            items[j] = v
        elif action == 3:
            body.append(f"m.remove({key})")
            table.pop(k, None)
        elif action == 4:
            body += [f'print(m.has("{k}"))', f"print(xs.has({v}))"]
            expected += [str(k in table).lower(), str(v in items).lower()]
        else:
            body.append(f"m[{key}] = {v}")
            table[k] = v
        if i % 50 == 49:
            for name, values in [("xs", items), ("m", table.values())]:
                body.extend([f"print({name}.len())", f"for x in {name}.copy()",
                             "print(x)", "end"])
                expected += [str(len(values)), *map(str, values)]
            for key, value in table.items():
                body.append(f'print(m["{key}"])')
                expected.append(str(value))
    run_program(work, "containers", "\n".join([*body, "end"]), expected)
    print(len(expected), "list and map results checked")


def traps(work):
    for i, expr in enumerate([f"{HIGH}+1", f"{LOW}-1", f"-({LOW})",
                              f"{LOW} / -1", f"{LOW} % -1", "12/0", "9%0",
                              "3037000500*3037000500", f"abs({LOW})"]):
        run_program(work, f"trap{i}", f"use math: abs\nfn main()\n print({expr})\nend",
                    [], "integer overflow or division by zero\n")
    for i, expr in enumerate(["xs[-1]", "xs[2]", 'm["missing"]']):
        run_program(work, f"bounds{i}", f"""fn main()
fixed xs = [1,2]
fixed m = Map[str,int]()
print({expr})
end""", [], "index out of bounds or missing key\n")
    print("Runtime traps checked")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        arithmetic(work)
        containers(work)
        traps(work)
