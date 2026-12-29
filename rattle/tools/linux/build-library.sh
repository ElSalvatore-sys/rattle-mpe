#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# build-library.sh RATTLE OUT: builds the standard library with the compiler RATTLE, as bazel/rules.bzl's
# rattle_library ships it, so that `rattle build --unproved` needn't compile it. It proves nothing.
# Writes OUT/NAME.{rti,rtc,rtb,rtg,rto,rts} and OUT/crates (`NAME DEPENDENCY...`, dependencies first).
set -euo pipefail
[ $# = 2 ] || { echo "usage: $0 RATTLE OUT" >&2; exit 2; }
rattle=$(realpath "$1")
[ ! -e "$2" ] || { echo "error: $2 is there already" >&2; exit 2; }
mkdir -p "$2"; out=$(realpath "$2")
cd "$(dirname "$0")/../.."
export LC_ALL=C
all=core,os,access,heap,global,alloc,std

# step CRATE STEP WORD...
step() { "$rattle" "$2" --library-crates "$all" --crate-name "$1" "${@:3}"; }

declare -A direct below
for crate in core os access global alloc heap std; do
  deps=$(sed -En 's|^ *(deps = \[)?"//library/([a-z_]+)".*|\2|p' "library/$crate/BUILD.bazel")
  [ "$crate" = core ] || deps="core $deps"
  # shellcheck disable=SC2086
  direct[$crate]=$(echo $deps)
  # every crate below, dependencies first
  list=
  for dep in ${direct[$crate]}; do
    for it in ${below[$dep]} $dep; do [[ " $list " == *" $it "* ]] || list+="$it "; done
  done
  below[$crate]=$list
  echo "$crate ${direct[$crate]}" | sed 's/ *$//' >> "$out/crates"

  interfaces=()
  for dep in ${direct[$crate]}; do
    interfaces+=(--interface "$out/$dep.rti" --codegen-interface "$out/$dep.rtc")
  done
  bodies=()
  for dep in ${below[$crate]}; do bodies+=("$out/$dep.rtb"); done
  root=library/$crate/src/lib.rt
  echo "$(date -u +%T) $crate"
  step "$crate" interface "${interfaces[@]}" --output "$out/$crate.rti" --codegen-output "$out/$crate.rtc" "$root"
  step "$crate" bodies "${interfaces[@]}" --export-output "$out/$crate.rtg" --output "$out/$crate.rtb" "$root"
  step "$crate" object -O3 --threads "$(nproc)" --output "$out/$crate.rto" "$out/$crate.rtb" "${bodies[@]}"
  cp "$out/$crate.rto" "$out/$crate.rts"
done
