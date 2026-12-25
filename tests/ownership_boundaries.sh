#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
compiler=$1
dir=$2
source="$dir/boundary.ty"
cat >"$dir/node" <<'TY'
type Node
    n:int
    next:Node?
end
fn change(a:Node, depth:int)
    if depth > 0
        change(a,depth-1)
    else if a.next != empty
        a.next.n = 9
    end
end
TY
reject() {
    if "$compiler" check "$source" 2>"$dir/error"; then
        cat "$source" >&2
        exit 1
    fi
    grep -F "$1" "$dir/error" >/dev/null || { cat "$dir/error" >&2; exit 1; }
}
for call in 'change(copy(root),2)' 'root.copy().change(2)' 'change(Node(2,copy(root)),1)'; do
    cat "$dir/node" >"$source"
    cat >>"$source" <<TY
fn main()
    fixed target = Node(1)
    fixed look = target
    fixed root = Node(0,look)
    parallel
        $call
    end
end
TY
    reject 'shared state'
done
for cond in 'if v != empty' 'if v == empty\n print(0)\nelse' 'while v != empty'; do
    cat "$dir/node" >"$source"
    printf 'fn main()\n fixed a = [Node(1,Node(2))]\n def v = a[0].next\n %b\n v = Node(3)\n end\nend\n' "$cond" >>"$source"
    reject 'immutable binding'
done
for result in 'alias' 'parent.next'; do
    cat "$dir/node" >"$source"
    cat >>"$source" <<TY
fn make() -> Node
    fixed parent = Node(1,Node(2))
    fixed alias = parent
    return $result
end
fn main()
    print(make() == empty)
end
TY
    "$compiler" build "$source" "$dir/expired-return"
    if "$dir/expired-return" >"$dir/result" 2>"$dir/error"; then exit 1; fi
    test ! -s "$dir/result"
    grep -Fx 'object was destroyed before access' "$dir/error" >/dev/null
    rm "$dir/expired-return"
done
