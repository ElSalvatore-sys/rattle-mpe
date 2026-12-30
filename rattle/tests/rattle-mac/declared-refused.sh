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
# The compiler that --rattle names, which `declared-words.sh` builds with too.
rattle=${RATTLE:-}
for ((i = 0; i < ${#options[@]}; i++)); do
  [ "${options[i]}" != --rattle ] || rattle=${options[i+1]}
done
check runtime-name 'a function of libSystem that std already uses' 'safe fn getpid() -> u32;' 'println!("{}", getpid() > 0);'
# The four calls with our barriers around them: a program's own declaration would go to the stub without the barrier.
check stub-call 'a function of libSystem that std already uses' 'safe fn mmap(a: usize, s: usize, p: i32, f: i32, d: i32, o: i64) -> usize;' 'println!("{}", mmap(0, 4096, 3, 0x1002, -1, 0) > 0);'
check stub-link-name 'a function of libSystem that std already uses' '#[link_name = "pthread_create"] safe fn other() -> i32;' 'println!("{}", other());'
check signature 'has a signature that isn'"'"'t covered yet' 'safe fn getgid() -> u128;' 'println!("{}", getgid() < 100);'
# The verdict itself refuses a program that names `extern "C" fn` pointers at all, so this message doesn't name the
# function, and `codegen::check_only_called` is never reached with one.
# References to integers and `bool`s, to arrays of them and slices of integers are covered (below). C could write a
# value that isn't one into a `bool` or a `char`, so there is no `&mut` of them, and a slice is of integers.
unfit='has a signature that isn'"'"'t covered yet'
check mut-bool "$unfit" 'safe fn getgid(a: &mut bool) -> u32;' 'let mut b = true; println!("{}", getgid(&mut b) < 100);'
check mut-bool-array "$unfit" 'safe fn getgid(a: &mut [bool; 2]) -> u32;' 'let mut b = [true, false]; println!("{}", getgid(&mut b) < 100);'
check mut-bool-slice "$unfit" 'safe fn getgid(a: &mut [bool]) -> u32;' 'let mut b = [true]; println!("{}", getgid(&mut b) < 100);'
check bool-slice "$unfit" 'safe fn getgid(a: &[bool]) -> u32;' 'println!("{}", getgid(&[true]) < 100);'
check mut-char "$unfit" 'safe fn getgid(a: &mut char) -> u32;' "let mut b = 'a'; println!(\"{}\", getgid(&mut b) < 100);"
check mut-char-slice "$unfit" 'safe fn getgid(a: &mut [char]) -> u32;' "let mut b = ['a']; println!(\"{}\", getgid(&mut b) < 100);"
check ref-u128 "$unfit" 'safe fn getgid(a: &u128) -> u32;' 'println!("{}", getgid(&1) < 100);'
check slice-i128 "$unfit" 'safe fn getgid(a: &[i128]) -> u32;' 'println!("{}", getgid(&[1]) < 100);'
check mut-mut "$unfit" 'safe fn getgid(a: &mut &mut u32) -> u32;' 'let mut b = 1u32; println!("{}", getgid(&mut &mut b) < 100);'
check ref-ninth "$unfit" 'safe fn getgid(a: u8, b: u8, c: u8, d: u8, e: u8, f: u8, g: u8, h: u8, s: &u8) -> u32;' 'println!("{}", getgid(1, 2, 3, 4, 5, 6, 7, 8, &9) < 100);'
check slice-ninth 'has a signature that isn'"'"'t covered yet' 'safe fn getgid(a: u8, b: u8, c: u8, d: u8, e: u8, f: u8, g: u8, s: &[u8]) -> u32;' 'println!("{}", getgid(1, 2, 3, 4, 5, 6, 7, &[8]) < 100);'
check pointer 'a pointer to a C function has no contract' 'safe fn getgid() -> u32;' 'let _f: extern "C" fn() -> u32 = getgid; println!("{}", getgid() < 100);'
check missing 'no_such_function_xyz' 'safe fn no_such_function_xyz() -> u32;' 'println!("{}", no_such_function_xyz() < 100);'

# refused NAME WANTED OPTION...: the program that calls getgid is refused with these options.
refused() {
  local name=$1 wanted=$2
  shift 2
  printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    safe fn getgid() -> u32;\n}\n\nfn main() {\n    println!("{}", getgid() < 100);\n}\n' > "$out/$name.rt"
  if "$prove" "${options[@]}" "$@" --target aarch64-macos --axiom main --output "$out/$name" "main=$out/$name.rt,std" > "$out/$name.log" 2>&1; then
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

refused o3 'has no -O3 yet' -O3

# rattle-prove has no option for another object or entry, so the compiler's own verdict is run again with each, as
# rattle-prove ran it.
line=
if "$prove" "${options[@]}" --verbose --target aarch64-macos --axiom main --output "$out/other" "main=$out/o3.rt,std" > "$out/other.log" 2>&1; then
  line=$(sed -n 's/^rattle-prove:   \(\/.* verdict .*--executable.*\)$/\1/p' "$out/other.log" | tail -1)
fi
read -ra verdict <<< "$line"
: > "$out/empty.o"
# again NAME OPTION...
again() {
  local name=$1
  shift
  if [ -n "$line" ] && ! "${verdict[@]}" "$@" > "$out/$name.log" 2>&1 &&
    grep -qF 'with no other object or entry' "$out/$name.log" && ! grep -qF 'covered by the theorem: yes' "$out/$name.log"; then
    echo "ok $name"
  else
    echo "FAILED $name: see $out/$name.log and $out/other.log"
    failed=1
  fi
}
again other-object --native-object "$out/empty.o"
again other-entry --entry main

# Built and run, but not covered: the theorem is for one thread.
printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    safe fn getgid() -> u32;\n}\n\nfn main() {\n    let t = std::thread::spawn(|| getgid());\n    let _ = t.join();\n    println!("{}", getgid());\n}\n' > "$out/thread.rt"
if "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/thread" "main=$out/thread.rt,std" > "$out/thread.log" 2>&1 &&
  grep -qF 'covered by the theorem: no: ' "$out/thread.log" &&
  ! grep -qF 'covered by the theorem: yes' "$out/thread.log" && [ "$("$out/thread")" = "$(id -g)" ]; then
  echo "ok thread"
else
  echo "FAILED thread: see $out/thread.log"
  failed=1
fi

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
# This checks the call with libSystem's own function, which reads none of the eight. `order` below checks their order.
runs eight getgid 'safe fn getgid(a: u8, b: u16, c: u32, d: u64, e: i8, f: i16, g: i32, h: i64) -> u32;' \
  'println!("{}", getgid(1, 2, 3, 4, 5, 6, 7, 8));' "$(id -g)"
runs bool-argument abs 'safe fn abs(value: bool) -> i32;' 'println!("{} {}", abs(true), abs(false));' '1 0'
runs bool-result isascii 'safe fn isascii(c: i32) -> bool;' 'println!("{} {}", isascii(65), isascii(200));' 'true false'
# The order of eight different arguments. No function of libSystem takes eight integers and answers from them, so
# the C function is the test's own (`eight-order.c`), which dyld puts in the place of libSystem's `getegid` when the
# program is run (`DYLD_INSERT_LIBRARIES`). The build is as above: it links libSystem alone.
here=$(cd "$(dirname "$0")" && pwd)
printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    safe fn getegid(a: u8, b: u16, c: u32, d: u64, e: i8, f: i16, g: i32, h: i64) -> i64;\n}\n\nfn main() {\n    println!("{}", getegid(1, 2, 3, 4, -5, -6, -7, -8));\n}\n' > "$out/order.rt"
# The answer is the arguments as digits of base 100, each in its place.
wanted=$((1 + 2*100 + 3*10000 + 4*1000000 - 5*100000000 - 6*10000000000 - 7*1000000000000 - 8*100000000000000))
if cc -dynamiclib -O2 -o "$out/eight-order.dylib" "$here/eight-order.c" &&
  "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/order" "main=$out/order.rt,std" > "$out/order.log" 2>&1 &&
  grep -qF 'covered by the theorem: yes (mac_declared_program_follows)' "$out/order.log" &&
  got=$(DYLD_INSERT_LIBRARIES="$out/eight-order.dylib" "$out/order") && [ "$got" = "$wanted" ]; then
  echo "ok order"
else
  echo "FAILED order: see $out/order.log (got '$got', wanted '$wanted')"
  failed=1
fi
# `usize`, `isize` and no answer. `labs` is libSystem's own; the other two are the test's (`words-size.c`).
runs long labs 'safe fn labs(x: isize) -> isize;' 'println!("{} {}", labs(-5000000000), labs(7));' '5000000000 7'
printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    safe fn getegid(x: usize) -> usize;\n    #[total]\n    safe fn getppid(x: isize);\n}\n\nfn main() {\n    getppid(-1);\n    println!("{}", getegid(5000000000));\n}\n' > "$out/words.rt"
if cc -dynamiclib -O2 -o "$out/words-size.dylib" "$here/words-size.c" &&
  "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/words" "main=$out/words.rt,std" > "$out/words.log" 2>&1 &&
  grep -qF 'covered by the theorem: yes (mac_declared_program_follows)' "$out/words.log" &&
  got=$(DYLD_INSERT_LIBRARIES="$out/words-size.dylib" "$out/words") && [ "$got" = 15000000000 ]; then
  echo "ok words"
else
  echo "FAILED words: see $out/words.log (got '$got', wanted 15000000000)"
  failed=1
fi
# `&[u8]`: C gets the address and then the length. `strnlen` is libSystem's own and reads no further than the length:
# the bytes before the first zero are 3, and the length 2 stops it sooner. The two of `slices.c` check that each slice's
# two words are its own, with an integer between them.
runs slice strnlen 'safe fn strnlen(s: &[u8]) -> usize;' 'println!("{} {}", strnlen(b"abc\0de"), strnlen(&b"abc"[..2]));' '3 2'
printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    safe fn getegid(a: &[u8], between: u8, b: &[u8]) -> u64;\n}\n\nfn main() {\n    println!("{}", getegid(&[1, 2, 3], 7, &[4, 5]));\n}\n' > "$out/slices.rt"
if cc -dynamiclib -O2 -o "$out/slices.dylib" "$here/slices.c" &&
  "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/slices" "main=$out/slices.rt,std" > "$out/slices.log" 2>&1 &&
  grep -qF 'covered by the theorem: yes (mac_declared_program_follows)' "$out/slices.log" &&
  got=$(DYLD_INSERT_LIBRARIES="$out/slices.dylib" "$out/slices") && [ "$got" = 10203070405 ]; then
  echo "ok slices"
else
  echo "FAILED slices: see $out/slices.log (got '$got', wanted 10203070405)"
  failed=1
fi
# `&mut [u8]`: C writes the bytes, and the program reads them afterwards. `bzero` is libSystem's own. The two of
# `writes.c` are given parts of arrays, whose other bytes must stay; `copy` reads one slice while it writes another.
runs zeroed bzero 'safe fn bzero(s: &mut [u8]);' 'let mut a = [7u8, 8, 9]; bzero(&mut a[1..]); println!("{} {} {}", a[0], a[1], a[2]);' '7 0 0'
printf '#![dialect(Rust)]\n\nunsafe extern "C" {\n    #[total]\n    safe fn getegid(s: &mut [u8]);\n    #[total]\n    safe fn getppid(to: &mut [u8], from: &[u8]) -> usize;\n}\n\nfn main() {\n    let mut a = [1u8, 2, 3, 4, 5];\n    getegid(&mut a[1..4]);\n    let mut b = [9u8; 5];\n    let n = getppid(&mut b[1..], &a[..3]);\n    println!("{}{}{}{}{} {} {}{}{}{}{}", a[0], a[1], a[2], a[3], a[4], n, b[0], b[1], b[2], b[3], b[4]);\n}\n' > "$out/writes.rt"
if cc -dynamiclib -O2 -o "$out/writes.dylib" "$here/writes.c" &&
  "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/writes" "main=$out/writes.rt,std" > "$out/writes.log" 2>&1 &&
  grep -qF 'covered by the theorem: yes (mac_declared_program_follows)' "$out/writes.log" &&
  got=$(DYLD_INSERT_LIBRARIES="$out/writes.dylib" "$out/writes") && [ "$got" = '14325 3 91439' ]; then
  echo "ok writes"
else
  echo "FAILED writes: see $out/writes.log (got '$got', wanted '14325 3 91439')"
  failed=1
fi
# References to arrays: one word. `strnlen` and `bzero` are libSystem's own.
runs array strnlen 'safe fn strnlen(s: &[u8; 4], n: usize) -> usize;' 'println!("{}", strnlen(b"ab\0d", 4));' '2'
runs zero-array bzero 'safe fn bzero(s: &mut [u32; 2], n: usize);' 'let mut a = [7u32, 9]; bzero(&mut a, 8); println!("{} {}", a[0], a[1]);' '0 0'
# References to wider integers, to a `bool`, arrays and slices of them: the functions of `refs.c`.
cat > "$out/refs.rt" <<'PROGRAM'
#![dialect(Rust)]

unsafe extern "C" {
    #[total]
    safe fn getegid(a: &[u8; 4], b: &u32, c: &i16, d: &bool) -> u64;
    #[total]
    safe fn getppid(x: &mut u32, a: &mut [u16; 3], y: &mut [u8; 2]);
    #[total]
    safe fn getpgrp(to: &mut [u32], from: &[u32]) -> usize;
    #[total]
    safe fn getsid(s: &mut [i64], t: &[i16]) -> usize;
}

fn main() {
    println!("{}", getegid(&[1, 2, 3, 4], &16909060, &-5, &true));
    let mut x = 5u32;
    let mut a = [100u16, 2000, 30000];
    let mut y = [7u8, 8];
    getppid(&mut x, &mut a, &mut y);
    println!("{} {} {} {} {} {}", x, a[0], a[1], a[2], y[0], y[1]);
    let mut to = [9u32; 4];
    let n = getpgrp(&mut to[1..], &[70000, 80000]);
    println!("{} {} {} {} {}", n, to[0], to[1], to[2], to[3]);
    let mut s = [1i64, -5000000000, 7];
    let m = getsid(&mut s[1..], &[1000, -3]);
    println!("{} {} {} {}", m, s[0], s[1], s[2]);
}
PROGRAM
wanted=$'123490600051\n1000005 30000 2000 100 8 7\n2 9 70000 80000 9\n202 1 -4999999003 1004'
if cc -dynamiclib -O2 -o "$out/refs.dylib" "$here/refs.c" &&
  "$prove" "${options[@]}" --target aarch64-macos --axiom main --output "$out/refs" "main=$out/refs.rt,std" > "$out/refs.log" 2>&1 &&
  grep -qF 'covered by the theorem: yes (mac_declared_program_follows)' "$out/refs.log" &&
  got=$(DYLD_INSERT_LIBRARIES="$out/refs.dylib" "$out/refs") && [ "$got" = "$wanted" ]; then
  echo "ok refs"
else
  echo "FAILED refs: see $out/refs.log (got '$got', wanted '$wanted')"
  failed=1
fi
# The adapters in these executables, word for word against what the theorem says.
bash "$here/declared-words.sh" "$out" "$rattle" || failed=1
exit $failed
