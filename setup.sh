#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# Install a fresh compiler built from this checkout, starting with C++17.
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
TMPDIR="$work" TERSY_FROM_SOURCE=1 ./bootstrap.sh
cp "$work"/tersy.*/stage3 bootstrap/linux-amd64.new
chmod +x bootstrap/linux-amd64.new
mv bootstrap/linux-amd64.new bootstrap/linux-amd64
sha256sum bootstrap/linux-amd64 > bootstrap/SHA256SUMS
