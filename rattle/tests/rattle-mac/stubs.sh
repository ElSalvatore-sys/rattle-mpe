#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Links a program without C that refers to more than 33 of macOS's calls, and runs it: our writer of executables gives
# each a stub, and the call of a stub far down the table reaches the right function.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 2 ] || { echo "usage: $0 RATTLE WORK" >&2; exit 2; }
rattle=$1
mkdir -p "$2"
work=$(mktemp -d "$2/stubs.XXXXXXXX")
libs=core,os,access,heap,global,alloc,std

"$rattle" object --baseline --target aarch64-macos --library-crates $libs --crate-name std \
  --output "$work/many_rows.rto" "$here/stubs/many_rows.rt"
"$rattle" link --unproved --target aarch64-macos --library-crates $libs --crate-name std --executable \
  --output "$work/many_rows" "$work/many_rows.rto"
codesign -v "$work/many_rows"
imports=$(xcrun dyld_info -imports "$work/many_rows" | grep -c 'from libSystem')
[ "$imports" -ge 33 ] || { echo "FAIL: $imports imports" >&2; exit 1; }
# `exec` keeps the shell's id.
status=0
bash -c 'echo $(($$ % 256)) > "$1"; exec "$2"' _ "$work/expected" "$work/many_rows" || status=$?
[ "$status" = "$(cat "$work/expected")" ] || { echo "FAIL: exited with $status, expected $(cat "$work/expected")" >&2; exit 1; }
echo "ok: $imports imports"

# The writer with a theorem, macho_image, takes 4096 bytes of thread locals. With more it refuses, and without a proof
# the writer without a theorem writes the program and says why. No test reaches the refusal of a verified build: every
# use of a thread local needs a proof by hand (docs/STATUS.md), and one that nothing uses is dropped.
sed -e 's/8192/4096/g' -e 's/8191/4095/g' "$here/stubs/large_locals.rt" > "$work/small_locals.rt"
cp "$here/stubs/large_locals.rt" "$work/large_locals.rt"
for name in small_locals large_locals; do
  "$rattle" object --baseline --target aarch64-macos --library-crates $libs --crate-name $name \
    --output "$work/$name.rto" "$work/$name.rt"
  "$rattle" link --unproved --target aarch64-macos --library-crates $libs --crate-name $name --executable \
    --output "$work/$name" "$work/$name.rto" 2> "$work/$name.log"
  status=0
  "$work/$name" || status=$?
  [ "$status" = 7 ] || { echo "FAIL: $name exited with $status, expected 7" >&2; exit 1; }
done
grep -q 'note: macho_image, the writer with a theorem, wrote the executable' "$work/small_locals.log" ||
  { echo "FAIL: 4096 bytes of thread locals: macho_image didn't write ($work/small_locals.log)" >&2; exit 1; }
grep -q 'not macho_image.*its thread locals take 8192 bytes, and macho_image covers at most 4096' "$work/large_locals.log" ||
  { echo "FAIL: 8192 bytes of thread locals: not refused by macho_image ($work/large_locals.log)" >&2; exit 1; }
echo "ok: macho_image writes 4096 bytes of thread locals and refuses 8192"

# A program on std, with pointers in its statics, comes out and prints.
printf 'fn main() {\n    let name = 7u32;\n    println!("hello {name} from println");\n}\n' > "$work/pr.rt"
echo 'pr pr.rt std' > "$work/pr.crates"
RATTLE_BIN=$rattle "$here/../../tools/rattle-mac/build.sh" "$work/pr.crates" -o "$work/pr" > "$work/pr.log" 2>&1
[ "$("$work/pr")" = "hello 7 from println" ] || { echo "FAIL: println ($work/pr.log)" >&2; exit 1; }
echo "ok: println"
