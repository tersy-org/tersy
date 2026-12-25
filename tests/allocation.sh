#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
cd "$(dirname "$0")/.."
compiler=bootstrap/linux-amd64
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
"$compiler" build tests/large_text.ty "$dir/large"
: >"$dir/input.ty"
"$dir/large" "$dir/input.ty" "$dir/output" >/dev/null
cmp "$dir/input.ty" "$dir/output"
# Exercise partial chunks, embedded zeros and a join larger than the input.
awk 'BEGIN{s="x"; for(i=0;i<20;i++) s=s s; for(i=0;i<24;i++) printf "%s",s}' >"$dir/input.ty"
printf '\000end' >>"$dir/input.ty"
"$dir/large" "$dir/input.ty" "$dir/output" >"$dir/sizes"
printf '25165828\n50331656\n' | cmp - "$dir/sizes"
cat "$dir/input.ty" "$dir/input.ty" | cmp - "$dir/output"
(ulimit -v 32768; "$compiler" check tests/ownership.ty)
for program in large compiler; do
    if [ "$program" = large ]; then
        set -- "$dir/large" "$dir/input.ty" "$dir/output"
    else
        set -- "$compiler" check "$dir/input.ty"
    fi
    if (ulimit -v 32768; "$@") 2>"$dir/error"; then exit 1; fi
    grep -F 'out of memory' "$dir/error" >/dev/null
done
# Exercise both the scanner and the output image with a single big literal.
awk 'BEGIN{s="x"; for(i=0;i<20;i++) s=s s
    printf "fn main()\n print(len(\""
    for(i=0;i<12;i++) printf "%s",s
    print "{2}\"))\nend"}' >"$dir/literal.ty"
"$compiler" build "$dir/literal.ty" "$dir/literal"
test "$("$dir/literal")" = 12582913
for expr in 'textSize(9223372036854775807,1)' 'allocateText(4611686018427387904)'; do
    printf 'fn main()\n unsafe\n print(%s)\n end\nend\n' "$expr" >"$dir/overflow.ty"
    rm -f "$dir/overflow"
    "$compiler" bootstrap "$dir/overflow.ty" "$dir/overflow"
    if "$dir/overflow" 2>"$dir/error"; then exit 1; fi
    grep -F 'size overflow' "$dir/error" >/dev/null
done
awk 'BEGIN{
    print "type Large"
    for(i=0;i<250;i++) print " f" i ":int"
    print "end"
    printf "fn last("
    for(i=0;i<40;i++) printf "%sa%d:int",i?",":"",i
    print ") -> int\n return a39\nend\nfn main()"
    printf " fixed x = Large("
    for(i=0;i<250;i++) printf "%s%d",i?",":"",i
    printf ")\n print(x.f249)\n print(last("
    for(i=0;i<40;i++) printf "%s%d",i?",":"",i
    print "))\nend"}' >"$dir/wide.ty"
"$compiler" build "$dir/wide.ty" "$dir/wide"
"$dir/wide" >"$dir/values"
printf '249\n39\n' | cmp - "$dir/values"
