#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 Alexandru <alexandru@tersy.org>
# Run under timeout. Neither writer sends data until both readers are open.
set -eu
exe=$1
dir=$2
mkfifo "$dir/left" "$dir/right"
"$exe" "$dir/left" "$dir/right" >"$dir/result" &
pid=$!
exec 3>"$dir/left"
exec 4>"$dir/right"
printf '3\n' >&3
printf '4\n' >&4
exec 3>&-
exec 4>&-
wait "$pid"
grep -qx 'sum: 7' "$dir/result"
grep -qx 'square of 3: 9' "$dir/result"
grep -qx 'square of 4: 16' "$dir/result"
grep -qx 'done' "$dir/result"
