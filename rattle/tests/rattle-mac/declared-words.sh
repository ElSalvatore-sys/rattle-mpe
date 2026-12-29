#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
#
# declared-words.sh OUT RATTLE: after declared-refused.sh OUT, builds each program that it ran again without proofs, with
# the compiler RATTLE, and has declared-words.py compare the adapters' words of the two files.
set -u
out=$(cd "${1:?usage: declared-words.sh OUT RATTLE}" && pwd) || exit 2
rattle=${2:?usage: declared-words.sh OUT RATTLE}
here=$(cd "$(dirname "$0")" && pwd)
failed=0
mkdir -p "$out/ordinary" || exit 2
for name in group eight bool-argument bool-result long words slice slices writes array refs kinds; do
  [ "$name" = kinds ] && [ ! -e "$out/$name" ] && continue
  # `getppid` returns nothing in the program `words`, and `getegid` in `writes`. So does `bzero`, the one function of
  # `zeroed` and `zero-array`, which aren't in the list.
  skip=
  [ "$name" != words ] || skip=getppid
  [ "$name" != writes ] || skip=getegid
  [ "$name" != refs ] || skip=getppid
  echo "main $out/$name.rt std" > "$out/ordinary/$name.crates"
  if RATTLE_BIN=$rattle bash "$here/../../tools/rattle-mac/build.sh" "$out/ordinary/$name.crates" -o "$out/ordinary/$name" \
      --work "$out/ordinary/$name.build" --store "$out/ordinary/store" > "$out/ordinary/$name.log" 2>&1 &&
    python3 -I "$here/declared-words.py" "$out/ordinary/$name" "$out/$name" $skip; then
    echo "ok words $name"
  else
    echo "FAILED words $name: see $out/ordinary/$name.log"
    failed=1
  fi
done
exit $failed
