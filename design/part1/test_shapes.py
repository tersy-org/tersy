# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Generate programs, then compare proof decisions with independent examples."""
from random import Random
from unittest import TestCase

from proof import prove, Reject

KEYS = ("left", "right")
APPEND = [("new", "node"), ("set", ("tail", "next"), "node"),
          ("set", "tail", "node")]


def chain(n):
    p = [("new", "head"), ("set", "tail", "head")]
    for i in range(n):
        tmp = str(i)
        p.extend([("new", tmp), ("set", ("tail", "next"), tmp), ("set", "tail", tmp)])
    return p


def items(n):
    p = [("list", "items")]
    for i in range(n):
        p.extend([("new", str(i)), ("set", ("items", i), str(i))])
    return p


def make_tree(r, n):
    children = {str(i): [] for i in range(n)}
    program = [("new", "0")]
    slots = [("0", k) for k in KEYS]
    incoming = {}
    for i in range(1, n):
        name = str(i)
        edge = slots.pop(r.randrange(len(slots)))
        incoming[name] = edge
        program.extend([("new", name), ("set", edge, name)])
        children[edge[0]].append(name)
        slots.extend((name, k) for k in KEYS)
    return program, children, incoming


def descendants(children, name):
    result = {name}
    for child in children[name]:
        result.update(descendants(children, child))
    return result


class Shapes(TestCase):
    def decision(self, p, safe):
        if safe:
            return prove(p)
        with self.assertRaisesRegex(Reject, "ownership loop"):
            prove(p)

    def test_append(self):
        for seed in range(150):
            r = Random(seed)
            n = r.randrange(12)
            p = chain(n) + [("new", "other"), ("loop", APPEND)]
            source = r.choice(["head", "other"])
            # Any number of appends leaves tail below head, outside other.
            self.decision(p + [("take", ("tail", "back"), source)], source == "other")
            paths = prove(p)
            self.assertEqual(len(paths), 2)
            self.assertEqual(paths[1].values["tail"], paths[1].values["node"])
        # A dangerous move visible only after a nonzero iteration.
        with self.assertRaises(Reject):
            prove(chain(0) + [("loop", APPEND), ("take", ("tail", "x"), ("head", "next"))])
        with self.assertRaises(Reject):
            prove(chain(0) + [("loop", APPEND + [("take", ("tail", "x"), "head")])])

    def test_indices(self):
        for seed in range(150):
            r = Random(seed)
            n = r.randrange(2, 12)
            p = items(n) + [("new", "other"), ("take", "x", ("items", "*"))]
            states = prove(p)
            self.assertEqual(len(states), n)
            for i, state in enumerate(states):
                ids = list(range(2, n+2))
                self.assertEqual(state.values["x"], ids.pop(i))
                self.assertEqual([state.values[1, j] for j in range(n-1)], ids)
            target = str(r.randrange(n)) if r.randrange(2) else "other"
            safe = all(target != str(i) for i in range(n))
            self.decision(p + [("take", (target, "child"), "x")], safe)
            # Pull another item after indices have shifted.
            j = r.randrange(n-1)
            safe = all(target != str((list(range(n))[:i] + list(range(n))[i+1:])[j])
                       for i in range(n))
            self.decision(p + [("take", (target, "child"), ("items", j))], safe)

    def test_look_and_direct_move(self):
        with self.assertRaises(Reject):
            prove(items(2) + [("set", ("items", 2), "0"), ("take", "x", ("items", "*"))])
        self.decision(items(4) + [("take", ("3", "x"), ("items", "*"))], False)
        prove(items(4) + [("new", "out"), ("take", ("out", "x"), ("items", "*"))])

    def test_search_and_recursion(self):
        for seed in range(200):
            r = Random(seed)
            p, children, incoming = make_tree(r, r.randrange(3, 18))
            src = r.choice(list(incoming))
            start = r.choice(list(children))
            moved = descendants(children, src)
            found = descendants(children, start)
            # Mirror recursively, then search. Mirroring changes left/right
            # locations without changing the set of descendants.
            parent, key = incoming[src]
            if r.randrange(2):
                p.append(("recursive", [("swap", KEYS)], "0", KEYS))
                key = "right" if key == "left" else "left"
            p += [("recursive", [("visit", "value")], "0", KEYS),
                  ("search", "dst", start, KEYS)]
            self.assertEqual(len(prove(p)), len(found))
            self.decision(p + [("take", ("dst", "extra"), (parent, key))],
                          moved.isdisjoint(found))

    def test_prune(self):
        p, _, _ = make_tree(Random(4), 20)
        state, = prove(p + [("recursive", [("drop", k) for k in KEYS], "0", KEYS)])
        self.assertEqual(state.values, {"0": 1})
        with self.assertRaises(Reject):
            prove(p + [("recursive", [("take", "ancestor")], "0", KEYS)])
        with self.assertRaises(Reject):
            prove([("new", "a"), ("set", "alias", "a"), ("set", ("a", "left"), "alias"),
                   ("search", "found", "a", KEYS)])

    def test_composed_programs(self):
        # A caller picks either of two subtrees, then a search picks any
        # destination there. An unknown index selects an entire tree to move.
        # The independent oracle labels each descendant by its original list
        # position. There is a cycle iff a target belongs to a selectable tree.
        for seed in range(200):
            r = Random(seed)
            n = r.randrange(2, 6)
            p = items(n) + [("new", "outside")]
            roots = [str(i) for i in range(n)] + ["outside"]
            labels = {root: root for root in roots}
            for root in roots:
                cursor = root
                for j in range(r.randrange(1, 5)):
                    node = f"{root}-{j}"
                    labels[node] = root
                    p.extend([("new", node), ("set", (cursor, r.choice(KEYS)), node)])
                    cursor = node
                if r.randrange(2):
                    p.append(("recursive", [("swap", KEYS)], root, KEYS))
            choices = [r.choice(list(labels)) if r.randrange(2) else "outside"
                       for _ in range(2)]
            p.extend([("if", *[[("set", "base", name)] for name in choices]),
                      ("search", "dst", "base", KEYS),
                      ("call", [("take", "chosen", ("items", "*")),
                                ("take", ("dst", "branch"), "chosen")])])
            self.decision(p, all(labels[name] == "outside" for name in choices))

    def test_summary_boundaries(self):
        p = chain(0) + [("loop", APPEND)]
        with self.assertRaises(Reject):
            prove(p + [("set", ("head", "next"), "head")])
        with self.assertRaises(Reject):
            prove(p + [("parallel", [("loop", APPEND)])])
        with self.assertRaises(Reject):
            prove(items(257) + [("take", "x", ("items", "*"))])
        # Copying a list must preserve its indexing and child ownership.
        states = prove(items(4) + [("copy", "clone", "items"),
                                   ("take", "x", ("clone", "*"))])
        self.assertEqual(len(states), 4)
        for s in states:
            self.assertNotIn(s.values["x"], range(2, 6))
