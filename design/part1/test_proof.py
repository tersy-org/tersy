# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
import unittest
from random import Random

from model import Heap, empty
from proof import prove, Reject


def replay(program):
    # Only for straight-line test programs. Check before allocating any objects.
    result, = prove(program)
    m = Heap()

    def loc(expr):
        if isinstance(expr, str):
            return m.local(expr)
        base, key = expr
        return m.cell(m.read(m.local(base)), key)

    ids = {}
    for op, dst, *args in program:
        if op == "new":
            ids[len(ids)+1] = m.new(dst)
        elif op == "drop":
            m.drop(loc(dst))
        elif op in ("take", "set"):
            m.write(loc(dst), loc(args[0]), take=op == "take")
        else:
            assert op == "check" and m.read(loc(dst)) is not empty
        m.check()
    assert set(m.live) == {ids[i] for i in result.owner}
    for key, i in result.values.items():
        cell = m.local(key) if isinstance(key, str) else m.cell(ids[key[0]], key[1])
        assert m.read(cell) == ids[i]
        assert m.owns(cell) == (result.owner[i] == key)
    m.finish()


class Static(unittest.TestCase):
    def test_splice(self):
        p = [("new", x) for x in ("head", "b", "c")]
        p += [("set", ("head", "next"), "b"),
              ("set", ("b", "next"), "c"), ("drop", "b"), ("drop", "c"),
              ("set", "n", ("head", "next")),
              ("take", ("head", "next"), ("n", "next"))]
        state, = prove(p)
        self.assertEqual(state.values[1, "next"], 3)
        self.assertNotIn("n", state.values)
        replay(p + [("drop", "n")])

    def test_flow(self):
        base = [("new", "a"), ("new", "b")]
        partial = base + [("if", [], [("take", "t", "a")])]
        with self.assertRaisesRegex(Reject, "taken"):
            prove(partial + [("use", "a")])
        prove(partial + [("new", "a"), ("pass", "a")])
        alias = base + [("set", "x", "a")]
        with self.assertRaisesRegex(Reject, "nullable"):
            prove(alias + [("pass", "x")])
        prove(alias + [("check", "x"), ("pass", "x")])
        for tail in [
            [("take", "t", "x")],
            [("required", ("b", "child"), "a"), ("take", "t", ("b", "child"))],
            [("check", "x"), ("call", [("drop", "a")]), ("pass", "x")],
            [("loop", [("new", "node"), ("set", ("a", "next"), "node")])],
            [("parallel", [("call", [("take", "t", "a")])])],
            [("unknown_call", "a")],
            [("take", "t", ("a", "*"))],
        ]:
            with self.assertRaises(Reject):
                prove(alias + tail)
        prove(alias + [("parallel", [("loop", [("use", "x")])], [("pass", "a")])])
        replay(alias + [("set", ("b", "item"), "x"), ("set", ("b", "item"), "a")])

    def test_copy(self):
        p = [("new", "root"), ("new", "kid"), ("new", "outside"),
             ("required", ("root", "kid"), "kid"), ("set", "alias", "outside"),
             ("set", ("kid", "look"), "alias"), ("copy", "clone", "root")]
        state, = prove(p)
        self.assertEqual(state.values[5, "look"], 3)
        self.assertIn((4, "kid"), state.required)
        with self.assertRaises(Reject):
            prove(p + [("take", "x", ("clone", "kid"))])
        with self.assertRaises(Reject):
            prove(p + [("set", "k", ("clone", "kid")), ("set", ("k", "loop"), "clone")])

    def test_cycles(self):
        for key in (0, "map-key", "left"):
            base = [("new", "a"), ("new", "b"), ("set", ("a", key), "b"),
                    ("check", "b")]
            for op in ("take", "set"):
                bad = (op, ("b", "back"), "a")
                for stmt in [bad, ("if", [], [bad]), ("call", [bad]), ("loop", [bad])]:
                    with self.assertRaisesRegex(Reject, "ownership loop"):
                        prove(base + [stmt])
            prove(base + [("call", [("take", "x", ("a", key))])])
        with self.assertRaises(Reject):
            prove([("new", "a"), ("take", ("a", "x"), "a")])

    def test_branch_aliases(self):
        for seed in range(100):
            r = Random(seed)
            paths = [r.choice(["child", "outside"]) for _ in range(2)]
            p = [("new", "root"), ("new", "child"), ("new", "outside"),
                 ("set", ("root", 0), "child"),
                 ("if", *[[("set", "dst", name)] for name in paths]),
                 ("call", [("take", ("dst", "subtree"), "root")])]
            if "child" in paths:
                with self.assertRaisesRegex(Reject, "ownership loop"):
                    prove(p)
            else:
                prove(p)

    def test_trees(self):
        for seed in range(100):
            r = Random(seed)
            p = [("new", "root")]
            slots = [("root", "left"), ("root", "right")]
            parents = {}
            for i in range(r.randrange(4, 36)):
                node = str(i)
                parent = slots.pop(r.randrange(len(slots)))
                parents[node] = parent
                p.extend([("new", node), ("set", parent, node), ("check", node)])
                slots.extend([(node, "left"), (node, "right")])
            # Independently decide if the new parent is under the moving node.
            node = r.choice(list(parents))
            dst = r.choice(slots)
            ancestor = dst[0]
            while ancestor != node and ancestor in parents:
                ancestor = parents[ancestor][0]
            move = ("take", dst, parents[node])
            if ancestor == node:
                with self.assertRaisesRegex(Reject, "ownership loop"):
                    prove(p + [move])
                replay(p)
            else:
                replay(p + [move])


if __name__ == "__main__":
    unittest.main()
