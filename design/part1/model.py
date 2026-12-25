# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Part 1 only. One writer. Readers use read() or snapshot()."""
from threading import RLock
from dataclasses import dataclass, field

empty = object()


class Invalid(Exception):
    """Invalid input to the heap experiment."""


@dataclass(eq=False)
class Cell:
    parent: object
    key: object
    kind: str
    required: bool = False
    raw: object = empty


@dataclass
class Node:
    owner: Cell
    fresh: bool
    cells: dict = field(default_factory=dict)


class Heap:
    def __init__(self):
        self.live = {}
        self.locals = {}
        self.free = []
        self.created = self.destroyed = 0
        self.lock = RLock()

    def table(self, parent):
        return self.locals if parent is empty else self.live[parent].cells

    def cell(self, parent, key, kind="field", required=False):
        table = self.table(parent)
        if key not in table:
            table[key] = Cell(parent, key, kind, required)
        c = table[key]
        assert (kind, required) == (c.kind, c.required)
        return c

    def local(self, key):
        return self.cell(empty, key, "local")

    def valid(self, c):
        return (c is not empty and (c.parent is empty or c.parent in self.live)
                and self.table(c.parent).get(c.key) is c)

    def read(self, c):
        with self.lock:
            if self.valid(c) and c.raw in self.live:
                return c.raw
            return empty

    def snapshot(self, handle):
        # Return only immutable data. No node escapes the guard.
        with self.lock:
            if handle in self.live:
                return tuple(self.live[handle].cells)
            return empty

    def method_access(self, handle):
        value = self.snapshot(handle)
        if value is empty:
            raise ReferenceError("method receiver was destroyed")
        return value

    def owns(self, c):
        return c.raw in self.live and self.live[c.raw].owner is c

    def allocate(self, c):
        self.created += 1
        # Unbounded serial, even if the storage index is recycled.
        index = self.free.pop() if self.free else len(self.live)
        h = (index, self.created)
        self.live[h] = Node(c, c.parent is empty)
        c.raw = h
        return h

    def new(self, name):
        with self.lock:
            c = self.local(name)
            self.clear(c)
            return self.allocate(c)

    def clear(self, c):
        todo = [c.raw] if self.owns(c) else []
        c.raw = empty
        while todo:
            h = todo.pop()
            node = self.live.pop(h)
            self.free.append(h[0])
            self.destroyed += 1
            todo.extend(x.raw for x in node.cells.values() if self.owns(x))

    def drop(self, c):
        with self.lock:
            assert self.valid(c)
            if c.required:
                raise Invalid("required")
            self.clear(c)
            if c.kind != "field":
                del self.table(c.parent)[c.key]

    def write(self, dst, src=empty, *, take=False):
        with self.lock:
            assert self.valid(dst) and (src is empty or self.valid(src))
            h = self.read(src)
            if take:
                if h is empty or not self.owns(src):
                    raise Invalid("take requires an owner")
                if src.required or src is dst:
                    raise Invalid("required or same location")
            elif h is not empty and dst.raw == h and not (self.live[h].fresh and self.owns(src) and dst.parent is not empty):
                return
            fresh = h is not empty and self.live[h].fresh and self.owns(src)
            if dst.required and not fresh:
                raise Invalid("required destination needs a fresh value")
            move = take or (fresh and dst.parent is not empty)
            if move:
                # Rescue the child before releasing the old destination.
                self.live[h].owner = dst
                self.live[h].fresh = False
                if take:
                    src.raw = empty
                    if src.kind in ("list", "map"):
                        del self.table(src.parent)[src.key]
            if move and dst.raw == h:
                # The destination already looked at the object we just moved.
                return
            self.clear(dst)
            dst.raw = h

    def copy(self, src, name):
        with self.lock:
            root = self.read(src)
            out = self.local(name)
            assert root is not empty and out.raw is empty
            clones = {root: self.allocate(out)}
            queue = [root]
            for h in queue:
                for c in self.live[h].cells.values():
                    d = self.cell(clones[h], c.key, c.kind, c.required)
                    if self.owns(c):
                        clones[c.raw] = self.allocate(d)
                        queue.append(c.raw)
            for h in queue:
                for c in self.live[h].cells.values():
                    target = self.read(c)
                    self.live[clones[h]].cells[c.key].raw = clones.get(target, target)
            return clones[root]

    def iterate(self, h):
        # Snapshot stable locations, recheck each just before use.
        for c in tuple(self.live[h].cells.values()):
            if self.read(c) is not empty:
                yield c

    def check(self):
        # Test oracle only. Walk ownership from locals and check every look.
        seen = set()
        todo = [(empty, self.locals)]
        while todo:
            parent, table = todo.pop()
            for key, c in table.items():
                assert (c.parent, c.key) == (parent, key)
                h = self.read(c)
                assert h == (c.raw if c.raw in self.live else empty)
                assert not c.required or self.owns(c)
                if self.owns(c):
                    assert h not in seen
                    seen.add(h)
                    todo.append((h, self.live[h].cells))
        assert seen == self.live.keys()
        assert len(seen) == self.created - self.destroyed
        assert len({h[0] for h in seen} | set(self.free)) == len(seen) + len(self.free)

    def finish(self):
        self.check()
        for c in list(self.locals.values()):
            self.drop(c)
        self.check()
        assert not self.live and self.created == self.destroyed
