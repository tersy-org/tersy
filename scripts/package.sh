#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
set -eu
cd "$(dirname "$0")/.."
mkdir -p dist
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for target in linux-amd64 darwin-arm64; do
    folder="tersy-$target"
    mkdir "$work/$folder"
    if [ "$target" = linux-amd64 ]; then
        install -m 755 compiler/tersy.sh "$work/$folder/tersy"
        install -m 755 artifact/linux-amd64 "$work/$folder/stage3"
    else
        install -m 755 artifact/darwin-arm64 "$work/$folder/tersy"
    fi
    tar -czf "dist/$folder.tar.gz" -C "$work" "$folder"
done
mkdir "$work/tersy-windows-amd64"
cp artifact/windows-amd64.exe "$work/tersy-windows-amd64/tersy.exe"
out="$PWD/dist"
(cd "$work" && zip -q "$out/tersy-windows-amd64.zip" tersy-windows-amd64/tersy.exe)
cd dist
sha256sum *.tar.gz *.zip > SHA256SUMS
