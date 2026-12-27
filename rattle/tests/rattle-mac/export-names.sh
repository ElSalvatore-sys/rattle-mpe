#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# export-names.sh WORK: a program may export a function under a name of its own, but not under one that the Mac
# runtime calls in libSystem, which would take the runtime's calls.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 1 ] || { echo "usage: $0 WORK" >&2; exit 2; }
mkdir -p "$1"
work=$(cd "$1" && pwd -P)
build() { "$here/../../tools/rattle-mac/build.sh" "$here/export-names-$1.crates" -o "$work/$1" --store "$work/store" > "$work/$1.log" 2>&1; }
failed=0
if build own; then
  "$work/own"
  got=$?
  if [ $got = 3 ]; then echo 'PASS: a name of its own'; else echo "FAIL: a name of its own: exit $got"; failed=1; fi
else
  cat "$work/own.log" >&2; echo 'FAIL: a name of its own: build'; failed=1
fi
said='the program defines `getrlimit`, a function of libSystem that the Mac runtime calls'
if ! build runtime && grep -qF "$said" "$work/runtime.log"; then
  echo 'PASS: a name that the runtime calls is refused'
else
  cat "$work/runtime.log" >&2; echo 'FAIL: a name that the runtime calls was not refused'; failed=1
fi
said='the program defines `pthread_attr_destroy`, a function of libSystem that the Mac runtime calls'
if ! build halves && grep -qF "$said" "$work/halves.log"; then
  echo 'PASS: a name that the C files call is refused'
else
  cat "$work/halves.log" >&2; echo 'FAIL: a name that the C files call was not refused'; failed=1
fi
exit $failed
