#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# socket-vectored.sh WORK: a stream socket's write_vectored, in a std program built by the baseline and by -O3: how much
# of a list one call takes, that the peer gets those bytes, and the error for a closed peer. RATTLE_BIN is the compiler.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 1 ] && [ "${1#-}" = "$1" ] || { echo "usage: $0 WORK" >&2; exit 2; }
build=$here/../../tools/rattle-mac/build.sh source=$here/socket-vectored
mkdir -p "$1"
work=$(cd "$(mktemp -d "$1/socket-vectored.XXXXXXXX")" && pwd)
export RATTLE_STORE=${RATTLE_STORE:-$work/store}
for optimise in 0 3; do
  options=()
  [ $optimise = 0 ] || options=(--native-o3)
  "$BASH" "$build" "$source/socket-vectored.crates" -o "$work/r$optimise" ${options[@]+"${options[@]}"}
  "$work/r$optimise" > "$work/r$optimise.txt"
  diff "$source/expected.txt" "$work/r$optimise.txt" ||
    { echo "socket-vectored: FAIL: the program at -O$optimise"; exit 1; }
  echo "socket-vectored: -O$optimise passed"
done
