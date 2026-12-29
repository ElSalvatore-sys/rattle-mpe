#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
wrappers=
for mode in direct proved; do
  args=()
  if [ "$mode" = proved ]; then args+=(--prove); fi
  /opt/homebrew/bin/bash ../../../tools/rattle-mac/build.sh app.crates -o "$work/$mode" "${args[@]}"
  mkdir "$work/$mode.run"
  (cd "$work/$mode.run"
   status=0
   RATTLE_SHIM_LOG=2 perl -e 'alarm 60; exec @ARGV' "$work/$mode" > "$work/$mode.out" 2> "$work/$mode.log" || status=$?
   # process::exit(293) exposes the low byte of the requested code.
   if [ "$status" -ne 37 ]; then
     cat "$work/$mode.log" >&2
     echo "$mode exited with $status, expected 37" >&2
     exit 1
   fi)
  # It reads the direct program's object, so it needn't wait for the library's proof. The rest runs also if it fails.
  if [ "$mode" = direct ]; then
    if python3 -B ../../../tools/arm64-port/M7-darwin/native.py "$work/direct.build/parity.linked.o" --prove; then wrappers=ok; fi
  fi
done
printf 'file ok\nprocess ok\nthread ok\nsocket ok\n' > "$work/expected"
failed=0
miss() { echo "darwin/check.sh: $*" >&2; failed=1; }
diff "$work/expected" "$work/direct.out" >&2 || miss "the direct program didn't print the expected lines (above: < expected, > printed)"
diff "$work/direct.out" "$work/proved.out" >&2 || miss "the direct and the proved program print differently (above: < direct, > proved)"
# Both programs call macOS's functions by name: the file of each imports them from libSystem, and no call goes through
# the runtime's shim, which would log it under RATTLE_SHIM_LOG=2. The runtime imports write for itself too, so that
# name alone doesn't show how the program's own write goes; its lines in the log would.
for mode in direct proved; do
  if grep '^rattle-shim: ' "$work/$mode.log" >&2; then
    miss "$mode: the calls above went through the runtime's shim, not by name"
  fi
  if ! dyld_info -imports "$work/$mode" > "$work/$mode.imports"; then
    miss "$mode: dyld_info couldn't list the imports"
    continue
  fi
  for name in _write ___openat _unlinkat _getpid _pipe _socket _bind _accept _connect; do
    awk -v name="$name" '$2 == name && /\(from libSystem\)/ { found = 1 } END { exit !found }' "$work/$mode.imports" ||
      miss "$mode: the program doesn't import $name from libSystem"
  done
  if grep -q '_rattle_linux_call' "$work/$mode.imports"; then miss "$mode: the program imports the shim's rattle_linux_call"; fi
done
[ "$failed" = 0 ] || exit 1
echo "Darwin direct and proved programs agree"
if [ "$wrappers" != ok ]; then
  echo "M7-darwin/native.py failed. What it found is above, before the proof." >&2
  exit 1
fi
