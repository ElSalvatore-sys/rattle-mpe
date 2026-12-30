#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# no-own-c.sh WORK: no program and no library links C of the runtime's. A program that would need shim.c or threads.c,
# and a library that would, stop their build and say why, and a library's archive has the Rattle object alone.
# STORE, RATTLE_BIN and RATTLE_STORE are as for the two builds.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mac=$here/../../tools/rattle-mac
[ $# = 1 ] || { echo "usage: no-own-c.sh WORK" >&2; exit 2; }
mkdir -p "$1" && work=$(cd "$1" && pwd)
failed=0
said() { # NAME STATUS LOG
  if [ "$2" != 0 ] && grep -q "C of Rattle's own" "$3"; then echo "PASS: $1 stops"
  else echo "FAIL: $1: status $2"; tail -5 "$3"; failed=1; fi
}
opts=(); [ -z "${STORE:-}" ] || opts+=(--store "$STORE")
"$mac/build.sh" "$here/no-own-c.crates" -o "$work/program" --work "$work/program.build" --jobs "${JOBS:-2}" \
  ${opts[@]+"${opts[@]}"} > "$work/program.log" 2>&1
said "a program" $? "$work/program.log"
rm -rf "$work/asked" "$work/library"
"$mac/library.sh" asked "$here/no-own-c/lib.rt" "$work/asked" > "$work/asked.log" 2>&1
said "a library" $? "$work/asked.log"
if "$mac/library.sh" kit "$here/../../tools/cargo/tests/boundary/rattle/kit/src/lib.rt" "$work/library" > "$work/library.log" 2>&1 &&
   [ "$(ar t "$work/library/librattle_build_objects.a" | grep -v SYMDEF | sort | tr '\n' ' ')" = "panic.o rattle.o start.o " ]; then
  echo "PASS: a library's archive has the Rattle object, start.o and panic.o"
else
  echo "FAIL: a library's members"; tail -5 "$work/library.log"; failed=1
fi
exit $failed
