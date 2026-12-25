#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# Exercise the self-hosted toolchain with only shell utilities on PATH.
set -eu
cd "$(dirname "$0")/.."
[ -x bootstrap/linux-amd64 ] || ./setup.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/src" "$work/tools" "$work/tmp"
for name in awk cat chmod cmp cp dirname grep mkfifo sh timeout mktemp rm rmdir sha256sum uname; do
    ln -s "$(command -v "$name")" "$work/tools/$name"
done
cp -R bootstrap bootstrap.sh compiler runtime tersy examples tests "$work/src/"
export PATH="$work/tools" TMPDIR="$work/tmp" LC_ALL=C
unset TERSY_FROM_SOURCE
cd "$work/src"
./bootstrap.sh
set -- "$TMPDIR"/tersy.*
out=$1
cmp bootstrap/linux-amd64 "$out/stage3"
"$out/stage3" bootstrap "$out/compiler.ty" "$out/stage4"
cmp "$out/stage3" "$out/stage4"
# Rebuild from changed source to distinguish recompilation from copying.
awk '{sub(/unknown function\./,"edited diagnostic."); print}' "$out/compiler.ty" > "$out/edited.ty"
"$out/stage3" bootstrap "$out/edited.ty" "$out/edited"
printf 'fn main()\n missing()\nend\n' > bad.ty
if "$out/edited" check bad.ty 2>log; then exit 1; fi
grep -q 'edited diagnostic' log
check() {
    expected=$1
    shift
    actual=$("$out/tersy" run "$@")
    if [ "$actual" != "$expected" ]; then
        printf 'Unexpected output for %s\n%s\n' "$1" "$actual" >&2
        exit 1
    fi
}
check '7
11
6
日本語 🌍
-9223372036854775808
-2
42' tests/values.ty
check 'true
true
3037000499
-9223372036854775808
9223372036854775807
17
18' tests/integers.ty
check '9
7
ok7' tests/aliases.ty "$out/alias-output"
check '484
1
6
123456
7
0
8
0
129
375
247
123
v-1
fallback
okv1' tests/optimized.ty
sh tests/field_checks.sh "$out/stage3" "$(mktemp -d)"
sh tests/diagnostics.sh "$out/stage3" "$out"
sh tests/ownership.sh "$out/stage3" "$out"
sh tests/ownership_boundaries.sh "$out/stage3" "$out"
check '0
210
0
3
true
true' tests/mixed.ty
sh tests/stage_b.sh "$out/stage3" "$out"
check 'true
3' tests/splice.ty
check '19
b2
flow ok
false
true
false
true
true
3' tests/control.ty
check 'true
false
true
false
true
true
true
4
5' tests/paths.ty
check 'true
false
[x42]!
true
0
[x42]!
1
1
5
5
x42
x42
0
x42!
bad 9
[x42]again42' tests/strings.ty
check 'value-42
true
false
10' tests/text_lifetime.ty
check '3000000
2999999' tests/memory.ty
"$out/stage3" build examples/parallel.ty "$out/parallel"
timeout 10 sh tests/overlap.sh "$out/parallel" "$out"
check '999
999
999' examples/hello.ty
check '3
true
true
true
7
true
true
11
12
true
26' tests/ownership.ty
check '20
10
19
19
0
0' tests/growth.ty 20
check '36
6
4
36' tests/tree.ty
check 'above 100' examples/main.ty
check 'Ana
Bo
Bo
Ana
1
true' examples/users.ty
check 'square of 12 = 144' examples/number.ty examples/number.txt
check 'sum: 24
square of 12: 144
square of 12: 144
done' examples/parallel.ty examples/number.txt examples/number.txt
check '42 hello
true
0
true
0
empty
0
7
9' tests/managed.ty
check 'hello
42' tests/generics.ty
check 'joined
first
17' tests/tasks.ty
for body in 'print(load(0))' 'print(true+1)' 'xs.add(false)' 'xs[0] = "bad"' 'parallel\n xs.add(1)\n end' 'parallel\n change(xs)\n end' 'parallel\n fixed a = 1\n fixed b = a\n end'; do
    printf 'fn change(v:List[int])\n v.add(2)\nend\nfn main()\n fixed xs = [1]\n %b\nend\n' "$body" >bad.ty
    if ./tersy build bad.ty "$out/bad" 2>log; then exit 1; fi
    grep -q 'Try' log
    test ! -f "$out/bad"
done
printf 'fn main()\n fixed xs = [try parse_int("bad")]\nend\n' >bad.ty
if ./tersy run bad.ty 2>log; then exit 1; fi
grep -qx 'invalid integer' log
for os in windows-amd64 darwin-arm64; do
    "$out/stage3" bootstrap --target "$os" "$out/compiler.ty" "$out/$os"
    "$out/stage4" bootstrap --target "$os" "$out/compiler.ty" "$out/$os.again"
    cmp "$out/$os" "$out/$os.again"
    for src in examples/*.ty tests/*.ty; do
        name="$os-${src##*/}"
        ./tersy build --target "$os" "$src" "$out/$name"
        "$out/stage3" build --target "$os" "$src" "$out/$name.again"
        cmp "$out/$name" "$out/$name.again"
    done
done
echo 'Bootstrap and native program tests passed'
