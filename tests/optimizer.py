# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Cross-check emitted operations, including cases where folding is impossible."""
import operator
import random
import tempfile
from pathlib import Path

from production import HIGH, LOW, run_program


def operands(work):
    body = ["fn main()", "def x = 0", "def y = 0"]
    expected = []
    comparisons = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
                   ">": operator.gt, "<=": operator.le, ">=": operator.ge}
    for a in (LOW, LOW+1, -32769, -17, -1, 0, 1, 127, 128, 32769, HIGH):
        body.append(f"x = {a}")
        for b in (0, 1, 2, 3, 8, 127, 128, 255, 256, 4095, 4096,
                  1 << 30, (1 << 31)-1, 1 << 31, 1 << 32):
            body.append(f"y = {b}")
            results = {"+": a+b, "-": a-b, "*": a*b}
            if b:
                q = (abs(a) // b) * (-1 if a < 0 else 1)
                results.update({"/": q, "%": a-q*b})
            for op, value in results.items():
                if LOW <= value <= HIGH:
                    body += [f"print(x {op} {b})", f"print(x {op} y)"]
                    expected += [str(value)] * 2
            for op, compare in comparisons.items():
                body += [f"print(x {op} y)", f"if x {op} {b}", "print(true)",
                         "else", "print(false)", "end"]
                expected += [str(compare(a, b)).lower()] * 2
    run_program(work, "operands", "\n".join([*body, "end"]), expected)
    print(len(expected), "immediate, local and branch results checked")


def calls(work):
    definitions, body, expected = [], ["fn main()"], []
    for count in range(1, 21):
        args = ",".join(f"a{i}:int" for i in range(count))
        expr = "+".join(f"a{i}*{i+1}" for i in range(count))
        definitions += [f"fn f{count}({args}) -> int", f"return {expr}", "end"]
        values = ",".join(f"f1({i})" for i in range(count))
        body.append(f"print(f{count}({values}))")
        expected.append(str(sum(i*(i+1) for i in range(count))))
    run_program(work, "calls", "\n".join([*definitions, *body, "end"]), expected)
    print("Nested calls with 1 to 20 arguments checked")


def folding(work):
    # A folded expression should emit as little code as the final literal.
    nested = "42"
    for _ in range(100):
        nested = f"(({nested}+3)*2/2-3)"
    for name, expr in [("simple", "42"), ("nested", nested)]:
        run_program(work, name, f"fn main()\n print({expr})\nend", ["42"])
    simple = (work / "simple").read_bytes()
    if simple != (work / "nested").read_bytes():
        raise AssertionError("nested arithmetic or its stack reservation did not fold")
    if b"cannot open file" in simple:
        raise AssertionError("unused runtime file helper was emitted")
    for i, expr in enumerate(["(1/0)*0", f"({HIGH}+1)%1", "x+1", "x*2",
                              "x - y", "x+y*2+3", "x/0", "x%0"]):
        source = f"""fn main()
fixed x = {HIGH}
fixed y = -1
print({expr})
end"""
        run_program(work, f"overflow{i}", source, [],
                    "integer overflow or division by zero\n")
    print("Constant folding and runtime overflow checked")


def nested_expressions(work):
    rng = random.Random(42001)
    variables = {"x": -39, "y": 17, "z": 0}
    ops = {"+": operator.add, "-": operator.sub, "*": operator.mul}

    def tree(depth):
        if not depth or rng.randrange(5) == 0:
            if rng.randrange(2):
                key = rng.choice(list(variables))
                return key, variables[key]
            n = rng.randrange(-128, 129)
            return str(n), n
        lhs, a = tree(depth-1)
        rhs, b = tree(depth-1)
        op = rng.choice(list(ops))
        value = ops[op](a, b)
        if not LOW <= value <= HIGH:
            return lhs, a
        return f"({lhs} {op} {rhs})", value

    lines = ["fn main()", *[f"fixed {k} = {v}" for k, v in variables.items()]]
    expected = []
    for _ in range(500):
        expression, value = tree(6)
        lines.append(f"print({expression})")
        expected.append(str(value))
    run_program(work, "expressions", "\n".join([*lines, "end"]), expected)
    print("500 nested expressions checked")


def updates(work):
    lines = ["fn main()"] + [f"def n{i} = {i}" for i in range(20)]
    expected = []
    for i in (0, 15, 16, 19):
        for v in (0, 1, 127, 128, 2147483647, 2147483648):
            lines.extend([f"n{i} = n{i}+{v}", f"print(n{i})",
                          f"n{i} = n{i}-{v}", f"print(n{i})"])
            expected.extend([str(i+v), str(i)])
    run_program(work, "updates", "\n".join([*lines, "end"]), expected)
    for i, (start, op) in enumerate([(HIGH, "+"), (LOW, "-")]):
        run_program(work, f"update_trap{i}",
                    f"fn main()\n def x = {start}\n x = x{op}1\nend", [],
                    "integer overflow or division by zero\n")
    print("Local updates at frame and immediate boundaries checked")


def leaf_calls(work):
    source = """fn twice(x:int) -> int
    return x*2
end
fn squared(x:int) -> int
    return x*x
end
fn difference(x:int,y:int) -> int
    return x-y
end
fn reversed(x:int,y:int) -> int
    return y-x
end
fn mark(x:int) -> int
    print(x)
    return x
end
fn main()
    print(difference(twice(mark(5)),squared(mark(3))))
    print(reversed(mark(7),mark(6)))
    print(squared(mark(4)))
end"""
    run_program(work, "leaf", source, ["5", "3", "1", "7", "6", "-1", "4", "16"])
    run_program(work, "leaf_trap", source.replace("mark(5)", f"mark({HIGH})"),
                [str(HIGH)], "integer overflow or division by zero\n")
    print("Scalar calls, argument evaluation and traps checked")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        operands(work)
        calls(work)
        folding(work)
        nested_expressions(work)
        updates(work)
        leaf_calls(work)
