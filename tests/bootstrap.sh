#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# A changed diagnostic must survive a complete build without any Tersy binary.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/bootstrap"
cp bootstrap/stage0.cpp bootstrap/host.hpp "$work/bootstrap/"
cp -R compiler runtime setup.sh bootstrap.sh tersy "$work/"
cd "$work"
sed -i 's/unknown function\./stage zero test./g' compiler/*.ty
./setup.sh
sha256sum -c bootstrap/SHA256SUMS
printf 'fn main()\n    missing()\nend\n' > bad.ty
if ./tersy check bad.ty 2>log; then exit 1; fi
grep -q 'stage zero test' log
printf 'fn main()\n    print(6*7)\nend\n' > good.ty
test "$(./tersy run good.ty)" = 42

# A broken translator input must not replace the working compiler.
printf '\nfn invalid(\n' >> compiler/main.ty
if ./setup.sh >log 2>&1; then exit 1; fi
grep -q 'compiler.ty:' log
sha256sum -c bootstrap/SHA256SUMS
echo 'Clean source bootstrap and failed rebuild checks passed'
