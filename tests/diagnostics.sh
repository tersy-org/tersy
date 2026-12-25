#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# Invoked from the isolated tree. Check diagnostics as well as status.
set -eu
compiler=$1
dir=$2
reject() {
    expected=$1
    if "$compiler" check "$dir/bad.ty" 2>"$dir/error"; then
        echo "accepted invalid program expecting $expected" >&2
        exit 1
    fi
    grep -F "$expected" "$dir/error" >/dev/null || {
        cat "$dir/error" >&2
        exit 1
    }
    if "$compiler" build "$dir/bad.ty" "$dir/bad" 2>"$dir/error"; then
        exit 1
    fi
    test ! -f "$dir/bad"
}
for expr in 'empty' '[1]' 'args()' 'Map[int,str]()' 'print(1)'; do
    printf 'fn main()\n print(%s)\nend\n' "$expr" >"$dir/bad.ty"
    reject 'cannot format'
done
printf 'fn main()\n fixed true = 0\nend\n' >"$dir/bad.ty"
reject 'reserved word'
printf 'fn main()\n fixed a = try args()\nend\n' >"$dir/bad.ty"
reject 'cannot fail'
printf 'fn main(a:int)\nend\n' >"$dir/bad.ty"
reject 'main takes no parameters'
printf 'fn main() -> int\n return 0\nend\n' >"$dir/bad.ty"
reject 'main cannot return'
printf 'fn main()\n print(1 # missing parenthesis' >"$dir/bad.ty"
reject 'unclosed parenthesis'
printf 'use math: missing\nfn main()\nend\n' >"$dir/bad.ty"
reject 'unknown library member'
printf 'use math as m\nuse strings as m\nfn main()\nend\n' >"$dir/bad.ty"
reject 'duplicate import'
for invalid in '\300\200' '\355\240\200' '\364\220\200\200' '\342\202'; do
    printf 'fn main()\nend\n# %b' "$invalid" >"$dir/bad.ty"
    reject 'bad.ty:3: invalid UTF-8'
done
cat >"$dir/bad.ty" <<'TY'
type Node
    x:int
end
fn has(n:Node)
    n.x = 2
end
fn main()
    fixed n = Node(1)
    parallel
        n.has()
    end
end
TY
reject 'shared state'
printf 'pub fn value() -> int\n return 17\nend\n' >"$dir/library.ty"
printf 'use "./library.ty": value\nfn main()\n print(value())\nend\n' >"$dir/import.ty"
"$compiler" build "$dir/import.ty" "$dir/program"
test "$("$dir/program")" = 17
if "$compiler" build "$dir/import.ty" "$dir/program" 2>"$dir/error"; then exit 1; fi
test "$("$dir/program")" = 17
if "$dir/program" >/dev/full 2>"$dir/error"; then exit 1; fi
grep -qx 'cannot write stdout' "$dir/error"

# File expressions must report the source location instead of trapping
# inside the compiler. Exercise both signs and the division boundary.
for expr in '9223372036854775807+1' '-9223372036854775808 + -1' \
    '-9223372036854775808-1' '9223372036854775807 - -1' \
    '3037000500*3037000500' '-3037000500*3037000500' \
    '3037000500 * -3037000500' '-3037000500 * -3037000500' \
    '-9223372036854775808 / -1' '-9223372036854775808 % -1' \
    '-(-9223372036854775808)'; do
    printf 'fixed n = %s\nfn main()\nend\n' "$expr" >"$dir/bad.ty"
    reject 'bad.ty:1: integer overflow in constant'
done
printf 'fn main()\n def? x = 1\n x = empty\nend\n' >"$dir/bad.ty"
reject 'invalid dynamic value'
