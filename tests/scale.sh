#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# Linux only. The optional --large-image test writes just over 2 GiB.
set -eu
cd "$(dirname "$0")/.."
c=bootstrap/linux-amd64
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT

"$c" build tests/churn.ty "$d/churn"
(ulimit -v 65536; timeout 90 "$d/churn" 1000000) > "$d/out"
printf '1000000\n' | cmp - "$d/out"

"$c" build tests/stack_growth.ty "$d/stack"
(ulimit -s 32768; "$d/stack") > "$d/out"
printf '100028\n100028\n' | cmp - "$d/out"
if (ulimit -s 32768; ulimit -v 4096; "$d/stack") 2>"$d/log"; then exit 1; fi
grep -qx 'out of memory' "$d/log"

awk 'BEGIN {
    printf "fn main()\n print("
    for(i=0;i<100000;i++) printf "("
    printf "1"
    for(i=0;i<100000;i++) printf ")"
    print ")\nend"
}' >"$d/nest.ty"
if (ulimit -s 512; "$c" check "$d/nest.ty") 2>"$d/log"; then exit 1; fi
grep -qx 'stack overflow' "$d/log"
(ulimit -s 131072; "$c" build "$d/nest.ty" "$d/nest")
test "$("$d/nest")" = 1

awk 'BEGIN {
    for(i=0;i<170000;i++) printf "fn f%d()\nend\n",i
    print "fn main()\n f169999()\n print(170000)\nend"
}' >"$d/functions.ty"
"$c" build "$d/functions.ty" "$d/functions"
test "$("$d/functions")" = 170000

awk 'BEGIN {
    print "fn identity[T](x:int) -> int\n return x\nend"
    for(i=0;i<1100;i++) printf "type A%d\n n:int\nend\n",i
    print "fn main()\n def n = 0"
    for(i=0;i<1100;i++) printf " n = n+identity[A%d](1)\n",i
    print " print(n)\nend"
}' >"$d/generic.ty"
"$c" build "$d/generic.ty" "$d/generic"
test "$("$d/generic")" = 1100

# A wrapper on a parameter that is replaced by a constant reaches a fixed point.
cat >"$d/finite.ty" <<'TY'
fn bounded[A,B]()
    bounded[List[B],int]()
end
fn main()
    bounded[str,bool]()
end
TY
"$c" check "$d/finite.ty"
cat >"$d/endless.ty" <<'TY'
fn first[T]()
    second[List[T]]()
end
fn second[U]()
    first[U]()
end
fn main()
    first[int]()
end
TY
if timeout 5 "$c" check "$d/endless.ty" 2>"$d/log"; then exit 1; fi
grep -q 'endless generic expansion' "$d/log"

if [ "${1:-}" = --large-image ]; then
    # Space out two functions without generating millions of irrelevant tokens.
    # Exercise the normal emitter, linker, writer and Linux loader.
    TMPDIR="$d" ./bootstrap.sh
    set -- "$d"/tersy.*/compiler.ty
    awk '/^ +save\(f,pc\(\)\)/ {
        print "                if load(42) != 0 and stringAt(load(f+1)) == \"main\""
        print "                    growImage(2147549184)"
        print "                    save(20,2147549184)"
        print "                end"
    } {print}' "$1" >"$d/padded.ty"
    "$c" bootstrap "$d/padded.ty" "$d/padded"
    cat >"$d/image.ty" <<'TY'
fn earlier(x:int) -> int
    return x+1
end
fn main()
    def x = 1
    while x < 4
        x = earlier(x)
    end
    print("crossed")
    print(x/2)
end
TY
    "$d/padded" build "$d/image.ty" "$d/image"
    test "$(wc -c <"$d/image")" -gt 2147483648
    "$d/image" >"$d/out"
    printf 'crossed\n2\n' | cmp - "$d/out"
fi
