#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
#
# declared-refused.sh OUT [OPTION...]: the declared C functions that a proved build for aarch64-macos refuses,
# one program per refusal. OPTIONs go to rattle-prove (such as --rattle and --cache). OUT gets the programs.
# A name that libSystem lacks is refused at the link, which these don't reach.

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
# Not a refusal of the function: the build of the adapters isn't here yet.
check covered "macOS calls covered by the theorem: no: this compiler can't write the program yet" 'safe fn getgid() -> u32;' 'println!("{}", getgid() < 100);'
exit $failed
