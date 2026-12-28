#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
#
# declared-refused.sh OUT [OPTION...]: the declared C functions that a proved build for aarch64-macos refuses,
# one program per refusal. OPTIONs go to rattle-prove (such as --rattle and --cache). OUT gets the programs.
# The last program is built and run.

out=$1
shift
[ -n "$out" ] || { echo "usage: declared-refused.sh OUT [OPTION...]" >&2; exit 2; }
mkdir -p "$out" || exit 2
prove=$(cd "$(dirname "$0")/../.." && pwd)/tools/prove/rattle-prove
failed=0

# case NAME WANTED DECLARATION BODY
check() {
  local name=$1 wanted=$2
  printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    %s\n}\n\nfn main() {\n    %s\n}\n' "$3" "$4" > "$out/$name.rt"
  if "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/$name" "main=$out/$name.rt,std" > "$out/$name.log" 2>&1; then
    echo "FAILED $name: it was built"
    failed=1
  elif grep -qF -- 'covered by the theorem: yes' "$out/$name.log"; then
    echo "FAILED $name: a yes in $out/$name.log"
    failed=1
  elif grep -qF -- "$wanted" "$out/$name.log"; then
    echo "ok $name"
  else
    echo "FAILED $name: no '$wanted' in $out/$name.log"
    failed=1
  fi
}

options=("$@")
check runtime-name 'a function of libSystem that std already uses' 'safe fn getpid() -> u32;' 'println!("{}", getpid() > 0);'
check signature 'has a signature that isn'"'"'t covered yet' 'safe fn getgid() -> usize;' 'println!("{}", getgid() < 100);'
# The verdict itself refuses a program that names `extern "C" fn` pointers at all, so this message doesn't name the
# function, and `codegen::check_only_called` is never reached with one.
check pointer 'a pointer to a C function has no contract' 'safe fn getgid() -> u32;' 'let _f: extern "C" fn() -> u32 = getgid; println!("{}", getgid() < 100);'
check missing 'no_such_function_xyz' 'safe fn no_such_function_xyz() -> u32;' 'println!("{}", no_such_function_xyz() < 100);'

# Not refusals: programs that are built, run, and said to be covered.
# runs NAME SYMBOL DECLARATION BODY EXPECTED
runs() {
  local name=$1
  printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    %s\n}\n\nfn main() {\n    %s\n}\n' "$3" "$4" > "$out/$name.rt"
  if "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/$name" "main=$out/$name.rt,std" > "$out/$name.log" 2>&1 &&
    grep -qF 'covered by the theorem: yes (mac_declared_program_follows)' "$out/$name.log" &&
    grep -qF "declared C functions: \`$2\`" "$out/$name.log" && [ "$("$out/$name")" = "$5" ]; then
    echo "ok $name"
  else
    echo "FAILED $name: see $out/$name.log"
    failed=1
  fi
}

runs group getgid 'safe fn getgid() -> u32;' 'println!("{}", getgid());' "$(id -g)"
# No function of libSystem takes eight integers and reads nothing, so this checks the call and not the order of the
# arguments, which `routine-words.py` checks against an ordinary build's words.
runs eight getgid 'safe fn getgid(a: u8, b: u16, c: u32, d: u64, e: i8, f: i16, g: i32, h: i64) -> u32;' \
  'println!("{}", getgid(1, 2, 3, 4, 5, 6, 7, 8));' "$(id -g)"
runs bool-argument abs 'safe fn abs(value: bool) -> i32;' 'println!("{} {}", abs(true), abs(false));' '1 0'
runs bool-result isascii 'safe fn isascii(c: i32) -> bool;' 'println!("{} {}", isascii(65), isascii(200));' 'true false'
exit $failed
