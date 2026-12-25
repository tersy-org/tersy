# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
"""Static experiment over small programs. No Heap or execution data.
Local names are strings. (local, key) names a field or stable entry.
"""
from copy import copy


class Reject(Exception):
    pass


class State:
    def __init__(self):
        self.values = {}
        self.owner = {}
        self.fresh = set()
        self.required = set()
        self.moved = set()
        self.checked = set()
        self.serial = 0
        self.parents = set()  # May own children. Absence proves a leaf.
        self.hidden = set()   # First edge of a compressed append chain.
        self.lists = set()

    def fork(self):
        # Keys and values are immutable. Only the fact tables need copying.
        other = State()
        for name, value in vars(self).items():
            setattr(other, name, copy(value))
        return other

    def place(self, expr):
        if isinstance(expr, str):
            return expr
        base, key = expr
        if key == "*":
            raise Reject("unknown index")
        h = self.get(base)
        if (h, key) in self.hidden:
            raise Reject("unknown interior of append chain")
        if h in self.lists:
            if type(key) is not int or not 0 <= key <= entries(self, h):
                raise Reject("expected a list index")
        return (h, key)

    def get(self, loc, strict=False):
        if loc in self.moved:
            raise Reject("local was taken")
        if loc not in self.values:
            raise Reject("empty or unknown")
        h = self.values[loc]
        if strict and self.owner[h] != loc and loc not in self.checked:
            raise Reject("check nullable look")
        return h

    def erase(self, loc):
        todo = [loc]
        while todo:
            p = todo.pop()
            self.checked.discard(p)
            h = self.values.pop(p, 0)
            if h and self.owner.get(h) == p:
                del self.owner[h]
                self.fresh.discard(h)
                todo.extend(k for k, v in self.values.items()
                            if v == h or isinstance(k, tuple) and k[0] == h)

    def step(self, op, dest, source=""):
        dst = self.place(dest)
        if op in ("check", "pass", "use"):
            self.get(dst, op == "pass")
            if op == "check":
                self.checked.add(dst)
            return
        if op == "drop":
            if dst in self.required or dst in self.moved:
                raise Reject("required or moved")
            if isinstance(dst, tuple) and dst[0] in self.lists:
                raise Reject("use indexed removal")
            self.erase(dst)
            return
        if op == "copy":
            if self.hidden:
                raise Reject("copy needs exact field identities")
            if not isinstance(dst, str) or dst in self.values:
                raise Reject("copy into a new local")
            root = self.get(self.place(source), True)
            self.step("new", dst)
            clones = {root: self.values[dst]}
            queue = [root]
            edges = []
            for parent in queue:
                for key, child in self.values.items():
                    if isinstance(key, tuple) and key[0] == parent:
                        new_key = (clones[parent], key[1])
                        if self.owner[child] == key:
                            self.serial += 1
                            clones[child] = self.serial
                            self.owner[self.serial] = new_key
                            self.parents.add(new_key[0])
                            queue.append(child)
                        if key in self.required:
                            self.required.add(new_key)
                        edges.append((new_key, child))
            self.lists.update({new for old, new in clones.items() if old in self.lists})
            for key, child in edges:
                self.values[key] = clones.get(child, child)
            return
        if op == "new":
            if not isinstance(dst, str):
                raise Reject("use a fresh local")
            self.erase(dst)
            self.serial += 1
            self.values[dst] = self.serial
            self.owner[self.serial] = dst
            self.fresh.add(self.serial)
            self.moved.discard(dst)
            return
        if op not in ("set", "take", "required"):
            raise Reject("unknown effect")
        src = self.place(source)
        h = self.get(src)
        fresh = h in self.fresh and self.owner[h] == src
        if isinstance(dst, tuple) and dst[0] in self.lists:
            if op == "required" or not (fresh or op == "take"):
                raise Reject("cannot track shifting look entries")
        if op == "required":
            if isinstance(dst, str) or dst in self.values:
                raise Reject("expected new required field")
            self.required.add(dst)
        if dst in self.required and not fresh:
            raise Reject("required destination")
        if op == "take":
            if src == dst or self.owner[h] != src or src in self.required:
                raise Reject("invalid take")
        elif self.values.get(dst) == h and not (fresh and isinstance(dst, tuple)):
            return
        if op == "take" or fresh and isinstance(dst, tuple):
            # Each parent is a symbolic allocation, never a runtime address.
            cursor = dst
            while isinstance(cursor, tuple) and (cursor[0] == h or h in self.parents):
                if cursor[0] == h:
                    raise Reject("ownership loop")
                cursor = self.owner[cursor[0]]
            if isinstance(dst, tuple):
                self.parents.add(dst[0])
            self.owner[h] = dst
            self.fresh.discard(h)
            if op == "take":
                del self.values[src]
                self.checked.discard(src)
                if isinstance(src, str):
                    self.moved.add(src)
            if self.values.get(dst) == h:
                return
        self.erase(dst)
        if h in self.owner:
            self.values[dst] = h
        self.moved.discard(dst)


def append_loop(s, body):
    # Recognize a whole body, including the cursor update. No extra effects.
    match body:
        case [("new", str(tmp)), ("set", (str(tail), key), src), ("set", cur, last)]:
            if src != tmp or cur != tail or last not in (tmp, (tail, key)):
                return False
        case _:
            return False
    if tmp in s.values or tmp == tail:
        return False
    edge = s.place((tail, key))
    if (s.owner[edge[0]] == tail or edge in s.values or edge in s.required
            or edge[0] in s.lists):
        return False
    # Zero iterations retain s. For any positive count, only the last new
    # node is named. Contract the private interior and forbid observing it.
    result = s.fork()
    for stmt in body:
        result.step(*stmt)
    result.hidden.add(edge)
    return result


def entries(s, h):
    if h not in s.lists:
        raise Reject("unknown list layout")
    slots = [p for p in s.values if isinstance(p, tuple) and p[0] == h]
    if any(type(k) is not int or not 0 <= k < len(slots) or
           s.owner[s.values[p, k]] != (p, k) for p, k in slots):
        raise Reject("list needs dense owned slots")
    return len(slots)


def remove_index(s, dst, base, index):
    h = s.get(base)
    size = entries(s, h)
    if not size or not (index == "*" or type(index) is int and 0 <= index < size):
        raise Reject("no known slot")
    if isinstance(dst, tuple) and s.get(dst[0]) == h:
        raise Reject("destination shifts during removal")
    if size > 256 and index == "*":
        raise Reject("path limit")
    variants = []
    for i in range(size) if index == "*" else [index]:
        t = s.fork()
        t.step("take", dst, (base, i))
        if h in t.owner:
            for j in range(i+1, size):
                old, new = (h, j), (h, j-1)
                v = t.values.pop(old)
                t.values[new] = v
                t.owner[v] = new
                t.checked.discard(old)
        variants.append(t)
    return variants


def tree(s, start, keys):
    # Follow the fields the traversal actually uses, never arbitrary looks.
    todo = [s.get(s.place(start))]
    for node in todo:
        if node in s.lists:
            raise Reject("expected tree")
        for key in keys:
            edge = (node, key)
            if edge in s.hidden or key == "*":
                raise Reject("unknown child")
            if edge in s.values:
                child = s.values[edge]
                if s.owner[child] != edge:
                    raise Reject("search follows a look")
                todo.append(child)
    return todo


def traverse(s, start, keys, body):
    # Recursive postorder: each named child once, then local operations.
    # Limit writes to this node's child fields. No captured effects.
    nodes = tree(s, start, keys)
    for node in reversed(nodes):
        for op, key in body:
            if op == "visit" and key == "value":
                continue
            if op == "drop" and key in keys:
                if (node, key) in s.required:
                    raise Reject("required child")
                s.erase((node, key))
            elif op == "swap" and len(keys) == 2 and tuple(key) == tuple(keys):
                # Lowered guarded moves via private locals. The two owned
                # children are disjoint, and both stay under the same parent.
                a, b = [(node, k) for k in keys]
                if a in s.required or b in s.required:
                    raise Reject("required child")
                left, right = s.values.pop(a, 0), s.values.pop(b, 0)
                for child, loc in ((left, b), (right, a)):
                    if child:
                        s.values[loc] = child
                        s.owner[child] = loc
            else:
                raise Reject("unproved recursive effect")


def prove(program, states=(), worker=False):
    """Explore both arms. Calls contain substituted bodies. Fail closed."""
    paths = list(states) or [State()]
    for op, *args in program:
        if worker and op not in ("check", "use", "pass", "call", "if", "loop"):
            raise Reject("worker effect")
        if op == "list":
            for s in paths:
                s.step("new", args[0])
                s.lists.add(s.serial)
        elif op == "take" and isinstance(args[1], tuple):
            dst, (base, index) = args
            results = []
            for s in paths:
                if s.get(base) in s.lists:
                    results.extend(remove_index(s, dst, base, index))
                    if len(results) > 256:
                        raise Reject("path limit")
                else:
                    s.step(op, *args)
                    results.append(s)
            paths = results
        elif op in ("search", "recursive"):
            target, start, keys = args
            if len(set(keys)) != len(keys):
                raise Reject("duplicate traversal edge")
            if op == "recursive":
                for s in paths:
                    traverse(s, start, keys, target)
            else:
                results = []
                for s in paths:
                    if not isinstance(target, str) or target in s.values:
                        raise Reject("search needs a new binding")
                    for node in tree(s, start, keys):
                        if len(results) >= 256:
                            raise Reject("path limit")
                        t = s.fork()
                        t.values[target] = node
                        t.moved.discard(target)
                        results.append(t)
                paths = results
        elif op == "if":
            paths = [result for arm in args
                     for result in prove(arm, [s.fork() for s in paths], worker)]
        elif op == "loop":
            extra = []
            for s in paths:
                result = False if worker else append_loop(s, args[0])
                if result:
                    extra.append(result)
                    continue
                ends = prove(args[0], [s.fork()], worker)
                if any(vars(t) != vars(s) for t in ends):
                    raise Reject("loop facts changed")
            paths.extend(extra)
        elif op == "call":
            paths = prove(args[0], paths, worker)
        elif op == "parallel":
            for body in args:
                prove(body, [s.fork() for s in paths], True)
        else:
            for s in paths:
                s.step(op, *args)
        if len(paths) > 256:
            raise Reject("path limit")
    return paths
