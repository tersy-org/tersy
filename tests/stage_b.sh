#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
compiler=$1
dir=$2
rejectProgram() {
    diagnostic=$1
    printf 'type Node\n next:Node?\nend\nfn main()\n%b\nend\n' "$2" >"$dir/reject.ty"
    if "$compiler" check "$dir/reject.ty" 2>"$dir/error"; then
        cat "$dir/reject.ty" >&2
        exit 1
    fi
    grep -F "$diagnostic" "$dir/error" >/dev/null || {
        cat "$dir/error" >&2
        exit 1
    }
}
rejectProgram 'outside a loop' 'break'
rejectProgram 'outside a loop' 'continue'
rejectProgram 'parallel boundary' 'while true\n parallel\n  break\n end\nend'
rejectProgram 'type mismatch' 'print(false and 1)'
rejectProgram 'type mismatch' 'print(not 2)'
rejectProgram 'expected a string, list or map' 'print(len(1))'
rejectProgram 'cannot prove ownership' 'while true\n fixed a = Node()\n fixed b = Node(a)\n if len(args()) == 10\n  break\n end\n b.next = take(b)\nend'
rejectProgram 'cannot prove ownership' 'while true\n fixed a = Node()\n fixed b = Node(a)\n if len(args()) == 10\n  continue\n end\n a.next = take(b)\nend'
rejectProgram 'cannot prove ownership' 'fixed a = Node()\nfixed b = Node(a)\nif false\n print(0)\nelse if not false\n a.next = take(b)\nend'
rejectProgram 'local was taken' 'fixed a = Node()\nif false\n print(0)\nelse if len(args()) > 1\n fixed b = take(a)\nend\nprint(a == empty)'
for op in and or; do
    rejectProgram 'local was taken' "fixed a = Node()\nprint(len(args()) == 0 $op take(a) != empty)\nprint(a == empty)"
    rejectProgram 'cannot prove ownership' "fixed a = Node()\nfixed b = Node(a)\nif len(args()) == 0 $op len(args()) > 2\n a.next = take(b)\nend"
done
for decl in 'fixed a = b\nfixed b = a' 'fixed a = [1]' 'fixed a = 1\nfixed a = 2' 'fixed a = 1/0' 'fixed a = args()'; do
    printf '%b\nfn main()\nend\n' "$decl" > "$dir/reject.ty"
    if "$compiler" check "$dir/reject.ty" 2>"$dir/error"; then exit 1; fi
    grep -F 'constant' "$dir/error" >/dev/null
done

# Trusted code must explicitly opt in. Ordinary programs may never opt in.
rejectProgram 'restricted to the runtime and compiler' 'unsafe\n print(load(0))\nend'
printf 'fn main()\n print(load(0))\nend\n' >"$dir/raw.ty"
if "$compiler" bootstrap "$dir/raw.ty" "$dir/raw" 2>"$dir/error"; then exit 1; fi
grep -F 'requires unsafe' "$dir/error" >/dev/null
cat >"$dir/raw.ty" <<'TY'
fn main()
    unsafe
        fixed ptr = region(4096)
        putWord(ptr,42)
        print(word(ptr))
        if fileWrite(1,address("ok")+8,3) != 3
            fail "write failed"
        end
    end
end
TY
"$compiler" bootstrap "$dir/raw.ty" "$dir/raw"
actual=$("$dir/raw")
test "$actual" = '42
ok'
for run in 'print(recurse(0))' 'parallel\n print(recurse(0))\nend'; do
    printf 'fn recurse(i:int) -> int\n return recurse(i+1)\nend\nfn main()\n%b\nend\n' "$run" >"$dir/deep.ty"
    "$compiler" build "$dir/deep.ty" "$dir/deep"
    if (ulimit -s 512; "$dir/deep") 2>"$dir/error"; then exit 1; fi
    grep -Fx 'stack overflow' "$dir/error" >/dev/null
    rm "$dir/deep"
done
"$compiler" build tests/million.ty "$dir/million"
actual=$(ulimit -v 32768; "$dir/million" 1000000)
test "$actual" = '9888890'
