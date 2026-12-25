#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
compiler=$1
dir=$2
rejectOwnership() {
    diagnostic=$1
    cat > "$dir/rejected.ty" <<'TY'
type Node
    next: Node?
end
type Required
    child: Node
end
fn readNode(n:Node)
    print(n.next == empty)
end
fn identity(n:Node) -> Node
    return n
end
fn main()
TY
    printf '%b\nend\n' "$2" >> "$dir/rejected.ty"
    if "$compiler" check "$dir/rejected.ty" 2>"$dir/error"; then
        cat "$dir/rejected.ty" >&2
        exit 1
    fi
    grep -F "$diagnostic" "$dir/error" >/dev/null || {
        cat "$dir/error" >&2
        exit 1
    }
}
rejectOwnership 'loop-free' 'fixed a = Node()\na.next = a'
rejectOwnership 'loop-free' 'fixed a = Node()\nfixed b = Node(a)\na.next = take(b)'
rejectOwnership 'loop-free' 'fixed a = Node()\nfixed b = Node(a)\nfixed c = Node(b)\na.next = c'
rejectOwnership 'loop-free' 'fixed a = Node()\nfixed b = Node(a)\nif a != empty\n fixed dst = identity(a)\n dst.next = take(b)\nend'
rejectOwnership 'loop-free' 'fixed a = Node()\nfixed b = Node(a)\nif args().len() > 0\n a.next = take(b)\nend'
rejectOwnership 'loop-free' 'fixed a = Node()\nfixed b = Node(a)\nwhile args().len() > 0\n a.next = b\nend'
rejectOwnership 'local was taken' 'def a = Node()\nif args().len() > 0\n fixed b = take(a)\nend\nprint(a == empty)'
rejectOwnership 'local was taken' 'fixed a = Node()\nfixed b = take(a)\na.next = Node()'
rejectOwnership 'cannot take a look' 'fixed a = Node()\nfixed b = a\nfixed c = take(b)'
rejectOwnership 'required field' 'fixed a = Required(Node())\nfixed b = take(a.child)'
rejectOwnership 'could select a look' 'fixed a = Node()\nfixed xs = [a,a]\nfixed b = take(xs[0])'
rejectOwnership 'nullable argument' 'fixed a = Node(Node())\nfixed b = a.next\na.next = empty\nreadNode(b)'
rejectOwnership 'shared state' 'fixed a = Node()\nparallel\n fixed b = take(a)\nend'
rejectOwnership 'loop-free' 'fixed a = Node()\nfixed items = [a]\na.next = take(items[0])'
# Safe but currently beyond the proof.
rejectOwnership 'cannot prove field' 'fixed a = Node(Node())\nif args().len() > 0\n print(1)\nend\nfixed b = take(a.next)'
rejectOwnership 'could select a look' 'fixed a = Node()\nfixed xs = [a,a]\nfixed ys = [Node()]\nfixed b = take(ys[0])'
cat > "$dir/expired.ty" <<'TY'
type Item
    n: int
end
type Holder
    item: Item?
end
fn destroy(it: Item, h: Holder)
    h.item = empty
    print(it.n)
end
fn main()
    fixed holder = Holder(Item(1))
    fixed item = holder.item
    if item != empty
        item.destroy(holder)
    end
end
TY
"$compiler" build "$dir/expired.ty" "$dir/expired"
if "$dir/expired" 2>"$dir/error"; then exit 1; fi
grep -Fx 'object was destroyed before access' "$dir/error" >/dev/null
# A link written in another function can defeat a guarded take. Check both
# declaration orders, including code which follows the call to take.
for order in first last; do
    printf 'type Node\n next: Node?\nend\n' >"$dir/rejected.ty"
    borrow='fn borrow(a:Node,b:Node)
    a.next = b
end'
    transfer='fn transfer(a:Node)
    if a.next != empty
        fixed n = take(a.next)
    end
end'
    if [ "$order" = first ]; then
        printf '%s\n%s\n' "$borrow" "$transfer" >>"$dir/rejected.ty"
    else
        printf '%s\n%s\n' "$transfer" "$borrow" >>"$dir/rejected.ty"
    fi
    if "$compiler" check "$dir/rejected.ty" 2>"$dir/error"; then exit 1; fi
    grep -F 'field could be a look' "$dir/error" >/dev/null
done
for body in 'xs.add(n)\nn.children = xs' 'n.children = xs\nxs.add(n)' 'xs.add(n)\nn.children = take(xs)'; do
    printf 'type Node\n children:List[Node]?\nend\nfn main()\nfixed n = Node()\nfixed xs = List[Node]()\n%b\nend\n' "$body" > "$dir/rejected.ty"
    if "$compiler" check "$dir/rejected.ty" 2>"$dir/error"; then exit 1; fi
    grep -F 'loop-free' "$dir/error" >/dev/null
done

sh tests/field_checks.sh "$compiler" "$dir"
