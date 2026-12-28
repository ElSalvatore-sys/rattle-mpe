#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
compiler=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
cd "$(dirname "$0")/../../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
build() {
  "$compiler" build --unproved --threads 2 "$@" --crate-name app --output "$tmp/app.o" \
    --library-crates core core="$PWD/library/core/src/lib.rt" \
    app="$PWD/tools/arm64-port/M5-quick/constant.rt,core" </dev/null
}
# A missing input distinguishes early target validation from a later codegen
# failure. Exercise both spellings of the target order and both retry policies.
expect_failure() {
  local message=$1
  shift
  if "$compiler" "$@" </dev/null >"$tmp/out" 2>"$tmp/error"; then
    echo "unexpected success: $*" >&2
    exit 1
  fi
  test ! -e "$tmp/app.o"
  grep -Fq -- "$message" "$tmp/error" || { cat "$tmp/error" >&2; exit 1; }
}
common=(--crate-name app --output "$tmp/app.o")
# The compiler with the proved encoder has -O3 for this target, so `build` and `object` go on to read their input.
for step in build object; do
  args=("$step")
  input="$tmp/missing"
  if [ "$step" = build ]; then args+=(--unproved); input="app=$tmp/missing"; fi
  for order in 1 2; do
    flags=(-O3 --target aarch64-macos)
    if [ "$order" = 2 ]; then flags=(--target aarch64-macos -O3); fi
    for mode in default whole; do
      options=("${args[@]}" "${flags[@]}")
      if [ "$mode" = whole ]; then
        [ "$step" = build ] || continue
        options+=(--whole-program)
      fi
      for retry in allow refuse; do
        if [ "$retry" = refuse ]; then options+=(--no-fallback); fi
        expect_failure "can't read $tmp/missing" "${options[@]}" "${common[@]}" "$input"
      done
    done
  done
done
for option in --incremental --watch; do
  expect_failure 'takes neither' build --unproved --target aarch64-macos -O3 "$option" "${common[@]}" "app=$tmp/missing"
done
# A verdict on -O3 writes an executable, and only that.
expect_failure 'writes a program with' verdict --target aarch64-macos -O3 "${common[@]}" "$tmp/missing"
# These routes should reach input validation.
expect_failure "$tmp/missing" verdict --mir --logic-hashes "$tmp/missing" --target aarch64-macos -O3 "${common[@]}" "$tmp/missing"
expect_failure "$tmp/missing" object --target aarch64-macos --baseline "${common[@]}" "$tmp/missing"
echo "Checked that O3 reaches its input, and what it still refuses"
# Also use real sources, so that a parse error on a dummy input cannot hide a regression.
for way in "-O3 --whole-program --no-fallback" --baseline; do
  rm -f "$tmp/app.o"
  build --target aarch64-macos $way
  file "$tmp/app.o" | grep 'Mach-O.*arm64'
done
