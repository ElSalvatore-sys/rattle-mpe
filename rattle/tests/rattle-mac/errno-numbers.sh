#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# errno-numbers.sh WORK: calls that fail, most with a number that Linux numbers differently from macOS. A std program,
# built by the baseline and by -O3, has to see macOS's numbers, the same as a C program's errno, and the ErrorKinds in
# errno-numbers/expected.txt. RATTLE_BIN is the compiler. Not covered: a pipe that doesn't block, as std can't ask one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 1 ] && [ "${1#-}" = "$1" ] || { echo "usage: $0 WORK" >&2; exit 2; }
build=$here/../../tools/rattle-mac/build.sh source=$here/errno-numbers
mkdir -p "$1"
work=$(cd "$(mktemp -d "$1/errno.XXXXXXXX")" && pwd)
export RATTLE_STORE=${RATTLE_STORE:-$work/store}
for optimise in 0 3; do
  cc -arch arm64 -O$optimise -o "$work/c$optimise" "$source/errno.c"
  options=()
  [ $optimise = 0 ] || options=(--native-o3)
  "$BASH" "$build" "$source/errno.crates" -o "$work/r$optimise" ${options[@]+"${options[@]}"}
  for program in c$optimise r$optimise; do
    mkdir "$work/$program.run"
    (cd "$work/$program.run" && "../$program" > "../$program.txt")
  done
  diff <(cut -d' ' -f1,2 "$source/expected.txt") "$work/c$optimise.txt" ||
    { echo "errno-numbers: FAIL: C -O$optimise sees other numbers than expected"; exit 1; }
  diff "$source/expected.txt" "$work/r$optimise.txt" ||
    { echo "errno-numbers: FAIL: the program at -O$optimise sees another number or kind"; exit 1; }
  echo "errno-numbers: -O$optimise passed"
done
