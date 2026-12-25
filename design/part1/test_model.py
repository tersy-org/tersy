# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
import unittest
from concurrent.futures import ThreadPoolExecutor
from random import Random
from threading import Barrier

from model import Heap, Invalid, empty


def place(m, dst):
    h = m.new("temp")
    m.write(dst, m.local("temp"))
    m.drop(m.local("temp"))
    return h


class Ownership(unittest.TestCase):
    def test_expire(self):
        m = Heap()
        toy = m.cell(m.new("mom"), "toy")
        old = place(m, toy)
        for i in range(100):
            m.write(m.local(i), toy)
        m.write(toy, empty)
        self.assertIs(m.read(m.local(0)), empty)
        replacement = place(m, toy)
        self.assertEqual(old[0], replacement[0])
        for i in range(100):
            self.assertIs(m.read(m.local(i)), empty)
        m.finish()

    def test_splice(self):
        for move in (False, True):
            m = Heap()
            link = m.cell(m.new("head"), "next")
            b = m.new("b")
            c = m.new("c")
            m.write(link, m.local("b"))
            child = m.cell(b, "next")
            m.write(child, m.local("c"))
            for key in ("b", "c"):
                m.drop(m.local(key))
            n = m.local("n")
            m.write(n, link)
            m.write(link, child, take=move)
            self.assertIs(m.read(n), empty)
            self.assertEqual(m.read(link), c if move else empty)
            m.drop(n)
            m.finish()

    def test_sequences(self):
        for mode in ("single", "double", "queue"):
            for seed in range(24):
                r = Random(seed)
                m = Heap()
                q = m.new("q")
                first, tail = m.cell(q, "first"), m.cell(q, "tail")
                ids = []
                for _ in range(120):
                    if not ids or r.random() < .56:
                        end = m.cell(ids[-1], "next") if ids else first
                        new = place(m, end)
                        if mode == "double" and ids:
                            m.write(m.cell(new, "prev"), tail)
                        ids.append(new)
                        m.write(tail, end)
                    else:
                        i = 0 if mode == "queue" else r.randrange(len(ids))
                        link = first if not i else m.cell(ids[i-1], "next")
                        victim = ids.pop(i)
                        m.write(m.local("cursor"), link)
                        if i < len(ids):
                            m.write(link, m.cell(victim, "next"), take=True)
                            if mode == "double":
                                prev = first if i == 1 else m.cell(ids[i-2], "next") if i else empty
                                m.write(m.cell(ids[i], "prev"), prev)
                        else:
                            m.drop(link)
                            if ids:
                                m.write(tail, first if i == 1 else m.cell(ids[i-2], "next"))
                        self.assertIs(m.read(m.local("cursor")), empty)
                    self.assertEqual(m.read(tail), ids[-1] if ids else empty)
                    current = m.read(first)
                    for i, expected in enumerate(ids):
                        self.assertEqual(current, expected)
                        if mode == "double":
                            self.assertEqual(m.read(m.cell(current, "prev")), ids[i-1] if i else empty)
                        current = m.read(m.cell(current, "next"))
                    self.assertIs(current, empty)
                    self.assertEqual(len(m.live), len(ids)+1)
                    m.check()
                m.finish()

    def test_copy_required_loops(self):
        for seed in range(100):
            r = Random(seed)
            m = Heap()
            root = m.new("root")
            outside = m.cell(m.new("world"), "outside")
            ext = place(m, outside)
            owner = m.cell(root, "child", required=True)
            child = place(m, owner)
            m.write(m.cell(child, "back"), owner)  # self look
            m.write(m.local("alias"), m.local("root"))
            m.write(m.cell(child, "parent"), m.local("alias"))
            for i in range(r.randrange(1, 25)):
                m.write(m.cell(child, i), r.choice([outside, owner, m.local("alias")]))
            for src in (owner, outside, empty):
                with self.assertRaises(Invalid):
                    if src is owner:
                        m.write(m.local("out"), src, take=True)
                    else:
                        m.write(owner, src)
                self.assertEqual(m.read(owner), child)
            clone = m.copy(m.local("root"), "clone")
            cc = m.read(m.cell(clone, "child", required=True))
            self.assertNotEqual(cc, child)
            mapping = {root: clone, child: cc, ext: ext}
            for k, c in m.live[child].cells.items():
                self.assertEqual(m.read(m.cell(cc, k)), mapping[m.read(c)])
            place(m, owner)
            m.drop(m.local("root"))
            m.drop(outside)
            for c in m.live[cc].cells.values():
                self.assertIn(m.read(c), (clone, cc, empty))
            m.finish()

    def test_moves(self):
        m = Heap()
        a = m.new("a")
        b = place(m, m.cell(a, "b"))
        x = m.local("x")
        m.write(x, m.cell(a, "b"), take=True)
        self.assertIs(m.read(m.cell(a, "b")), empty)
        m.write(m.cell(a, "look"), x)
        with self.assertRaises(Invalid):
            m.write(m.local("bad"), m.cell(a, "look"), take=True)
        m.write(m.cell(a, "b"), x)  # move into an existing look
        m.write(m.cell(a, "b"), x, take=True)
        self.assertEqual(m.read(m.cell(a, "b")), b)
        self.assertEqual(m.read(m.cell(a, "look")), b)
        m.finish()

    def test_iteration(self):
        for kind in ("list", "map"):
            for seed in range(30):
                m = Heap()
                r = Random(seed)
                h = m.new("container")
                cells = [m.cell(h, i, kind) for i in range(32)]
                for c in cells:
                    place(m, c)
                pending = set(cells)
                for c in m.iterate(h):
                    pending.remove(c)
                    m.write(m.local("it"), c)
                    if r.randrange(2):
                        m.drop(c)
                        self.assertIs(m.read(m.local("it")), empty)
                    else:
                        m.write(m.local("taken"), c, take=True)
                        self.assertFalse(m.valid(c))
                        self.assertIs(m.read(c), empty)
                        m.drop(m.local("taken"))
                        self.assertIs(m.read(m.local("it")), empty)
                    other = r.choice(cells)
                    if other in pending:
                        m.drop(other)
                        pending.remove(other)
                        place(m, m.cell(h, other.key, kind))
                    m.check()
                self.assertFalse(pending)
                m.finish()
    def test_cascade(self):
        r = Random(42)
        for size in [r.randrange(2, 500) for _ in range(30)] + [20000]:
            m = Heap()
            leaf = m.new(0)
            for i in range(1, size):
                parent = m.new(i)
                m.write(m.cell(parent, "child"), m.local(i-1))
                m.drop(m.local(i-1))
            self.assertIn(leaf, m.live)
            m.check()
            m.drop(m.local(size-1))
            self.assertFalse(m.live)
            m.finish()

    def test_callback(self):
        m = Heap()
        owner = m.cell(m.new("holder"), "receiver")
        receiver = place(m, owner)
        m.cell(receiver, "before")

        def method(handle, callback):
            self.assertEqual(m.snapshot(handle), ("before",))
            callback()
            with self.assertRaisesRegex(ReferenceError, "receiver was destroyed"):
                m.method_access(handle)

        method(receiver, lambda: m.drop(owner))
        m.finish()

    def test_readers(self):
        m = Heap()
        owner = m.cell(m.new("holder"), "obj")
        x = m.local("x")
        gate = Barrier(5, timeout=10)

        def reader(seed):
            r = Random(seed)
            for i in range(100):
                gate.wait()
                old = m.read(x)
                self.assertEqual(m.snapshot(old), (i,))
                gate.wait()
                for _ in range(r.randrange(1, 40)):
                    self.assertIn(m.snapshot(old), ((i,), empty))
                gate.wait()
                self.assertIs(m.snapshot(old), empty)
                self.assertIs(m.read(x), empty)
                gate.wait()

        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(reader, i) for i in range(4)]
            for i in range(100):
                m.cell(place(m, owner), i)
                m.write(x, owner)
                gate.wait()
                gate.wait()
                m.drop(owner)
                place(m, owner)
                gate.wait()
                gate.wait()
                m.check()
            for job in jobs:
                job.result()
        m.finish()


if __name__ == "__main__":
    unittest.main()
