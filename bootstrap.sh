#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
export LC_ALL=C
cd "$(dirname "$0")"
if [ "$(uname -sm)" != "Linux x86_64" ]; then
    echo 'bootstrap requires Linux x86-64' >&2
    exit 1
fi
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != "--all" ]; }; then
    echo 'usage: ./bootstrap.sh [--all]' >&2
    exit 2
fi
out=$(mktemp -d "${TMPDIR:-/tmp}/tersy.XXXXXXXX")
echo "Building in $out"
cat compiler/*.ty > "$out/compiler.ty"
# Include the runtime as ordinary escaped Tersy source literals.
pack() {
    printf '\nfn %s() -> str\n    return "' "$1"
    shift
    awk '{for(i=1;i<=length;i++) {c=substr($0,i,1); if(index("\\\"{}",c)) printf "\\"; printf "%s",c} printf "\\n"}' "$@"
    printf '"\nend\n'
}
pack coreLibrary runtime/standard.ty runtime/files.ty >> "$out/compiler.ty"
pack objectLibrary runtime/heap.ty runtime/arguments.ty >> "$out/compiler.ty"
cp compiler/tersy.sh "$out/tersy"
chmod 700 "$out/tersy"
if [ "${TERSY_FROM_SOURCE:-0}" = 1 ] || [ ! -x bootstrap/linux-amd64 ]; then
    cxx=${CXX:-c++}
    if ! command -v "$cxx" >/dev/null 2>&1; then
        echo 'A C++17 compiler is required. Install g++ or set CXX.' >&2
        exit 1
    fi
    "$cxx" -std=c++17 -Wall -Wextra bootstrap/stage0.cpp -o "$out/translate"
    "$out/translate" runtime/standard.ty runtime/files.ty "$out/compiler.ty" > "$out/stage0.cpp"
    "$cxx" -std=c++17 -Werror=return-type -Ibootstrap "$out/stage0.cpp" -o "$out/stage0"
    "$out/stage0" bootstrap "$out/compiler.ty" "$out/stage1"
else
    sha256sum -c bootstrap/SHA256SUMS
    ./bootstrap/linux-amd64 bootstrap "$out/compiler.ty" "$out/stage1"
fi
cd "$out"
./stage1 bootstrap compiler.ty stage2
./stage2 bootstrap compiler.ty stage3
cmp stage1 stage2
cmp stage2 stage3
sha256sum stage1 stage2 stage3
if [ "${1:-}" = --all ]; then
    ./stage3 bootstrap --target windows-amd64 compiler.ty tersy.windows-amd64.exe
    ./stage3 bootstrap --target darwin-arm64 compiler.ty tersy.darwin-arm64
    sha256sum tersy.windows-amd64.exe tersy.darwin-arm64
fi
