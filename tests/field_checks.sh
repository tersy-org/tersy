#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
compiler=$1
dir=$2
"$compiler" build tests/field_checks.ty "$dir/fields"
"$dir/fields" > "$dir/result"
printf 'true\n7\n8\ntrue\ntrue\nfalse\ntrue\n1\n13\n' | cmp - "$dir/result"

# The winning fight has exactly one counterattack. The killing blow
# clears the owning field and the look stops the second counterattack.
"$compiler" build examples/dungeon.ty "$dir/dungeon"
"$dir/dungeon" > "$dir/result"
cat > "$dir/win" <<'OUT'
Armory (3 HP) > get
Packed the sword.
Armory (3 HP) > east
Crypt (3 HP) > hit
The skeleton claws you!
Crypt (2 HP) > hit
The skeleton falls apart.
Crypt (2 HP) > get
Packed the brass key.
Crypt (2 HP) > east
Gate (2 HP) > open
The key turns. Daylight! You escaped.
OUT
cmp "$dir/win" "$dir/result"
"$dir/dungeon" east hit hit hit > "$dir/result"
grep -Fx 'You died.' "$dir/result" >/dev/null

rejectField() {
    cat > "$dir/field-error.ty" <<'TY'
type Item
    n:int
end
type Room
    loot:Item?
end
type Chest
    loot:List[Item]
end
type Node
    next:Node?
    kids:List[Node]?
end
fn clear(r:Room?)
    if r != empty
        r.loot = empty
    end
end
fn main()
    fixed rooms = [Room(Item(1)),Room()]
    def r = rooms[0]
    fixed alias = r
TY
    printf '%b\nend\n' "$2" >> "$dir/field-error.ty"
    if "$compiler" check "$dir/field-error.ty" 2>"$dir/error"; then
        cat "$dir/field-error.ty" >&2
        exit 1
    fi
    grep -F "$1" "$dir/error" >/dev/null || { cat "$dir/error" >&2; exit 1; }
}
for mutation in 'r.loot = empty' 'alias.loot = empty' 'clear(alias)' 'r = rooms[1]' 'fixed moved = take(r.loot)' 'rooms.remove(r)'; do
    rejectField 'expected object' "if r.loot != empty\n $mutation\n print(r.loot.n)\nend"
done
rejectField 'expected object' 'if true or r.loot != empty\n print(r.loot.n)\nend'
rejectField 'cannot prove field' 'if r.loot != empty\n clear(alias)\n fixed i = take(r.loot)\nend'
rejectField 'field could be a look' 'fixed item = Item(2)\nfixed look = item\nr.loot = look\nif r.loot != empty\n fixed stolen = take(r.loot)\nend'
rejectField 'required field' 'fixed c = Chest([Item(2)])\nfixed x = take(c.loot)'
rejectField 'could select a look' 'fixed item = Item(2)\nfixed c = Chest([item,item])\nfixed x = take(c.loot[0])'
rejectField 'loop-free' 'fixed a = Node()\nfixed nodes = [Node(a)]\nfixed n = nodes[0]\nif n.next != empty\n a.next = take(n.next)\nend'
rejectField 'loop-free' 'fixed a = Node()\nfixed n = Node(empty,[a])\nif n.kids != empty\n a.next = take(n.kids[0])\nend'
rejectField 'expected object' 'fixed a = Item(1)\nfixed b = a\nfixed h = Room(b)\nif take(a) != empty and h.loot != empty\n print(h.loot.n)\nend'
