#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# The launcher handles temporary file lifetime for run. Compilation is native.
set -eu
compiler="$(dirname "$0")/stage3"
if [ "${1:-}" != run ]; then
    exec "$compiler" "$@"
fi
if [ "$#" -lt 2 ]; then
    echo 'usage: tersy run source.ty [args...]' >&2
    exit 2
fi
dir=$(mktemp -d "${TMPDIR:-/tmp}/tersy-run.XXXXXXXX")
trap 'rm -f "$dir/program"; rmdir "$dir"' EXIT
"$compiler" build "$2" "$dir/program"
shift 2
"$dir/program" "$@"
