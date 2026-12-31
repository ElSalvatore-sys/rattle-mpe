#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# prove.sh WORK [CASE...]: checks that tools/rattle-mac/build.sh --prove gives the executable that was proved, and
# not selfbuild's unproved one. Prints a PASS or FAIL line per check and exits 1 if any fails. Cases (default: all):
#
#   std  M4.3's example on std (prove-std.crates), built with --prove and without it:
#        1. --prove exits 0, and OUT is the driver's executable, byte for byte (its --output, OUT.build/prove/);
#        2. the verdict wrote it, and no source was compiled again;
#        3. both programs exit 42.
#   changed  two crates without std, one of whose sources becomes another program when the verdict has ended. The
#        driver's program is still the proved one and exits 42. With --objects, which compiles the sources, the
#        driver refuses and leaves no program.
#   o3   one crate without std, built with -O3 and without: both exit with the same status, and the verdict's notes
#        count at least one function from each of O3, Quick and the baseline generator, and say that the passes over
#        MIR rewrote functions and left fewer of them. The program has a function that takes more words than O3 passes in a call.
#        Then tries are made to fail (RATTLE_TEST_ONLY_FAILED_TRIES): the program that is made with fewer optimizations
#        has its verdict and the same exit status, and `--no-fallback`, or no try left, gives no program.
#   io   a proved hello on std (prove-io.crates), built with --prove and without it: both print
#        `Hello, world!`; with RATTLE_SHIM_LOG=2, neither makes a call through the runtime's shim.
#   c    the same crates and a C file that they don't call (prove-c.crates): the driver stops before the link
#        (--no-link), and build.sh links exactly the driver's objects, in its order (link.objects against
#        objects.tsv), and its runtime C half, with the C object; OUT exits 42 and the C constructor's line shows.
#        Every object that the driver lists is what its recorded words (NAME.object.words) compile to when run
#        again here, and std's words name the Mac's std that the driver laid (mac-std/).
#   ffi  tests/ffi/rust/handles with its Rust crate (handles.crates), whose own crate calls Rust: a verdict for
#        aarch64-macos takes no foreign code, so the prover refuses it, build.sh exits 5 and writes no OUT. (If
#        a later prover takes it, OUT must link the driver's objects and exit 42.)
#
# RATTLE_BIN, STORE and JOBS go to build.sh, and RATTLE_PROVE_ARGS to the driver (e.g. "--threads 4 --cache DIR").
# The first --prove with a new rattle proves the library into the driver's cache: about an hour on 4 threads.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$here/../../tools/rattle-mac/build.sh
[ $# -ge 1 ] || { sed -n '5,35p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
work=$1; shift
cases=${*:-changed o3 std io c ffi}
mkdir -p "$work" && work=$(cd "$work" && pwd)
RATTLE_BIN=${RATTLE_BIN:-$(command -v rattle || true)}
[ -x "$RATTLE_BIN" ] || { echo "prove.sh: no rattle (set RATTLE_BIN)" >&2; exit 2; }
export RATTLE_BIN
opts=(--jobs "${JOBS:-2}"); [ -z "${STORE:-}" ] || opts+=(--store "$STORE")
failed=0
check() { # NAME OK? TEXT
  if [ "$2" = 0 ]; then echo "PASS  $1: $3"; else echo "FAIL  $1: $3"; failed=1; fi
}
run() { (cd "$(dirname "$1")" && perl -e 'alarm 60; exec @ARGV' "$1" > /dev/null 2>&1 < /dev/null); echo $?; }
sha() { shasum -a 256 "$1" | cut -c 1-16; }

# again WORDS-FILE OUT: runs `rattle object` with the recorded words, --output OUT in place of the recorded one.
again() {
  local w=() line next_out=0
  while IFS= read -r line; do
    if [ $next_out = 1 ]; then w+=("$2"); next_out=0; continue; fi
    case $line in
      --output) w+=("$line"); next_out=1 ;;
      *) w+=("$line") ;;
    esac
  done < "$1"
  nice -n 10 "$RATTLE_BIN" object "${w[@]}" > "$2.log" 2>&1
}

# answers CRATE FUNCTION GOAL...: a proof that leaves these goals to the solver
answers() {
  local crate=$1 function=$2 goal
  shift 2
  printf '%s\n' 'from RattleGenerated.Prelude use ThisTarget' 'mod proofs ⦃this_target : ThisTarget⦄ where'
  for goal; do echo "from Rattle.$crate.crate.needs use $function-$goal-goal"; done
  for goal; do printf '%s\n' "pub $function-$goal {𝓁} : $function-$goal-goal {𝓁}" "$function-$goal known = grind_qf"; done
}

for c in $cases; do
  case $c in
  changed)
    d=$work/changed driver=${RATTLE_PROVE:-$here/../../tools/prove/rattle-prove}
    rm -rf "$d"; mkdir -p "$d"
    answers low next overflow_add-result returns > "$d/low.Lib.antt"
    answers app main next-requires > "$d/app.Lib.antt"
    echo '#![total] fn main() -> u8 { low::next(41) }' > "$d/app.rt"
    # A compiler whose verdict, once it holds, is followed by another low.rt.
    cat > "$d/rattle" << 'END'
#!/bin/bash
"$RATTLE_BIN" "$@" || exit
[ "$1" != verdict ] || echo '#![total] pub fn next(n: u8) -> u8 { n - 34 }' > "$CHANGED"
END
    chmod +x "$d/rattle"
    for way in mir objects; do
      echo '#![total] pub fn next(n: u8) -> u8 requires { n < 42 } ensures { result ≤ 42 } { n + 1 }' > "$d/low.rt"
      more=(); [ $way = mir ] || more=(--objects "$d/objects.tsv")
      # shellcheck disable=SC2086
      CHANGED=$d/low.rt "$driver" --rattle "$d/rattle" --work "$d/$way" --library-crates core,global ${RATTLE_PROVE_ARGS:-} \
        --proof low/Lib.antt="$d/low.Lib.antt" --proof app/Lib.antt="$d/app.Lib.antt" --output "$d/app-$way" \
        ${more[@]+"${more[@]}"} low="$d/low.rt" app="$d/app.rt",low > "$d/$way.log" 2>&1
      st=$?
      grep -q 'n - 34' "$d/low.rt"
      check "changed/$way-changed" $? "the source changed after the verdict"
      if [ $way = mir ]; then
        check changed/mir "$st" "the driver exits $st ($d/$way.log)"
        s=$(run "$d/app-$way"); [ "$s" = 42 ]; check changed/mir-runs $? "the program is the proved one and exits $s"
        grep -qF 'app: the baseline generator made this program' "$d/mir.log"
        check changed/mir-says-generator $? "the driver says which generator made the program"
        grep -qF "app: the linker that wrote this file isn't covered by a theorem yet (rattle/docs/STATUS.md, 7.5)" "$d/mir.log"
        check changed/mir-says-linker $? "the driver says that no theorem covers what wrote the file"
        (cd "$d" && shasum -a 256 -c "app-$way.sha256" > /dev/null) && grep -q '^# compiler [0-9a-f]\{64\}$' "$d/app-$way.sha256" &&
          grep -q '^# verdict [0-9a-f]\{64\}$' "$d/app-$way.sha256"
        check changed/mir-sha256 $? "$d/app-$way.sha256 fits the program"
      else
        [ "$st" != 0 ] && [ ! -e "$d/app-$way" ] && grep -q 'low: a source changed after the proofs began' "$d/$way.log"
        check changed/objects $? "the driver refuses with exit $st, and there is no program"
      fi
    done
    # A build that compiles the sources again uses the baseline generator. The options of the other two are refused at once.
    for way in "--fuel 3" --no-fallback; do
      tag=${way%% *}
      # shellcheck disable=SC2086
      "$driver" $way --rattle "$d/rattle" --work "$d/refused$tag" --output "$d/app$tag" low="$d/low.rt" app="$d/app.rt",low \
        > "$d/refused$tag.log" 2>&1
      st=$?
      [ "$st" = 2 ] && [ ! -e "$d/app$tag" ] && grep -qF -- "$tag isn't available with a proof for aarch64-macos yet" "$d/refused$tag.log" &&
        ! grep -qF -- ': contracts' "$d/refused$tag.log"
      check "changed/refuses$tag" $? "exit $st, with no proof checked and no program ($d/refused$tag.log)"
    done
    "$build" "$here/prove-std.crates" -o "$d/app-quick" --prove --quick > "$d/refused-quick.log" 2>&1
    st=$?
    [ "$st" != 0 ] && [ ! -e "$d/app-quick" ] && grep -qF -- '--quick cannot be combined with --prove' "$d/refused-quick.log"
    check changed/refuses--quick $? "exit $st, and no program ($d/refused-quick.log)"
    ;;
  o3)
    d=$work/o3 driver=${RATTLE_PROVE:-$here/../../tools/prove/rattle-prove}
    rm -rf "$d"; mkdir -p "$d"
    bash "$here/o3.sh" > "$d/app.rt"
    for way in -O3 --baseline; do
      # shellcheck disable=SC2086
      "$driver" $way --notes --rattle "$RATTLE_BIN" --work "$d/work$way" ${RATTLE_PROVE_ARGS:-} --output "$d/app$way" \
        app="$d/app.rt",core > "$d/$way.log" 2>&1
      check "o3/prove$way" $? "the driver with $way ($d/$way.log)"
    done
    a=$(run "$d/app-O3") b=$(run "$d/app--baseline")
    [ -x "$d/app-O3" ] && [ "$a" = "$b" ]; check o3/same $? "exit $a with -O3, $b without"
    # Each build has a theorem about its program's run, and the line names the one that takes it.
    ending='; calls that order memory: checked; macho_image, the writer with a theorem, wrote the executable'
    yes="macOS calls covered by the theorem: yes (mac_optimized_program_follows)$ending"
    grep -qF "$yes" "$d/-O3.log"
    check o3/covered $? "$(grep -o 'covered by the theorem: .*' "$d/-O3.log")"
    grep -qF "macOS calls covered by the theorem: yes (mac_program_follows)$ending" "$d/--baseline.log"
    check o3/covered-plain $? "$(grep -o 'covered by the theorem: .*' "$d/--baseline.log")"
    grep -qE 'generators: [1-9][0-9]* functions from O3, [1-9][0-9]* from Quick, [1-9][0-9]* from the baseline' "$d/-O3.log"
    check o3/generators $? "$(grep -o 'generators: .*' "$d/-O3.log")"
    # The passes over MIR changed the program: the optimizer rewrote functions, and pruning left fewer of them.
    line=$(grep -o 'passes: the optimizer rewrote .*' "$d/-O3.log")
    read -r rewritten before after < <(echo "$line" | sed -nE 's/.* rewrote ([0-9]+) functions; ([0-9]+) functions before, ([0-9]+) after.*/\1 \2 \3/p')
    [ "${rewritten:-0}" -gt 0 ] && [ "${after:-0}" -gt 0 ] && [ "$after" -lt "${before:-0}" ]
    check o3/passes $? "$line"
    # A build whose first tries fail is made again with fewer optimizations. No small program makes a try fail, so
    # RATTLE_TEST_ONLY_FAILED_TRIES does (compiler/cli/rattle/src/proved.rt). The program still has its verdict and
    # runs as before. With `--no-fallback`, and when no try is left, there is no program.
    for tries in 1 2 3 no-fallback; do
      number=$tries more=
      [ $tries != no-fallback ] || number=1 more=--no-fallback
      # shellcheck disable=SC2086
      RATTLE_TEST_ONLY_FAILED_TRIES=$number "$driver" -O3 $more --notes --rattle "$RATTLE_BIN" --work "$d/work-O3" \
        ${RATTLE_PROVE_ARGS:-} --output "$d/app-failed-$tries" app="$d/app.rt",core > "$d/failed-$tries.log" 2>&1
      st=$?
      log=$d/failed-$tries.log
      case $tries in
        1 | 2)
          [ $st = 0 ] && grep -q 'the verdict holds' "$log" && [ "$(run "$d/app-failed-$tries")" = "$b" ] &&
            grep -qF "$yes" "$log" &&
            grep -q 'a try failed, so atomic operations stay atomic' "$log"
          check o3/failed-$tries $? "the driver with $tries failed tries ($log)"
          ;;
        *)
          [ $st != 0 ] && [ ! -e "$d/app-failed-$tries" ]
          check o3/failed-$tries $? "exit $st, and no program ($log)"
          ;;
      esac
    done
    grep -q 'passes: the optimizer rewrote 0 functions' "$d/failed-2.log"
    check o3/failed-2-passes $? "$(grep -o 'passes: .*' "$d/failed-2.log")"
    grep -qF -- '`--no-fallback` allows no other' "$d/failed-no-fallback.log"
    check o3/failed-says $? "the refusal names --no-fallback ($d/failed-no-fallback.log)"
    # A program that starts a thread has a theorem of its own for each way of building, and the line names it.
    cat > "$d/threads.rt" << 'END'
#![dialect(Rust)]

fn main() {
    let other = std::thread::spawn(|| 40u32);
    let n = other.join().unwrap_or(0);
    std::process::exit(n as i32 + 2);
}
END
    # One that also sleeps: that call has a stand-in.
    cat > "$d/sleeps.rt" << 'END'
#![dialect(Rust)]

fn main() {
    let other = std::thread::spawn(|| 40u32);
    std::thread::sleep(std::time::Duration::from_millis(1));
    let n = other.join().unwrap_or(0);
    std::process::exit(n as i32 + 2);
}
END
    # One that opens a file: `openat` has a stand-in that reads the path, so the yes is for the whole run.
    cat > "$d/opens.rt" << 'END'
#![dialect(Rust)]

fn main() {
    let other = std::thread::spawn(|| 40u32);
    let n = other.join().unwrap_or(0);
    let opened = std::fs::File::open("/dev/null").is_ok();
    std::process::exit(n as i32 + if opened { 2 } else { 0 });
}
END
    # One that sets a file's times by its path: `utimensat` has no stand-in, the theorem follows a thread up to it only, so
    # the yes is in part. Both times are UTIME_OMIT, so nothing is changed, and the answer isn't looked at.
    # followed_names.py fails once `utimensat` is followed: give this test another call then.
    cat > "$d/dates.rt" << 'END'
#![dialect(Rust)]

fn main() {
    let other = std::thread::spawn(|| 40u32);
    let n = other.join().unwrap_or(0);
    let opened = std::fs::File::open("/dev/null").is_ok();
    // Two times as std encodes them, each with UTIME_OMIT (-2) for its nanoseconds.
    let times: [u8; 32] = [
        0, 0, 0, 0, 0, 0, 0, 0, 0xfe, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
        0, 0, 0, 0, 0, 0, 0, 0, 0xfe, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
    ];
    // -2 is AT_FDCWD.
    let _ = std::os::macos::utimensat(0xffff_fffe, b"/dev/null\0", Some(&times), 0);
    std::process::exit(n as i32 + if opened { 2 } else { 0 });
}
END
    # One whose `main` promises its exit status, which a joined thread's result decides: `main`'s `ensures` needs that of the
    # closure, so the build proves it through `join`'s contract. By `threads_shown_ensures` (`MacFollows.antt`) a followed
    # run of the baseline build that ends, ends with that status.
    cat > "$d/joined.rt" << 'END'
#![dialect(Rust)]

fn main() -> u8
    ensures { result ≡ 42 }
{
    let (there, _) = std::thread::join(|| ensures { result ≡ 40 } { 40u8 }, || ());
    there + 2
}
END
    # The default tactic proves what `joined` promises and what `utimensat` asks of `dates`.
    echo 'pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic' > "$d/auto.Lib.antt"
    python3 -I "$here/followed_names.py" > "$d/followed.log" 2>&1
    check o3/followed-names $? "$(cat "$d/followed.log")"
    for case in -O3:mac_optimized_threads_follow --baseline:mac_threads_follow --dev:mac_quick_threads_follow; do
      way=${case%%:*} theorem=${case#*:}
      for name in threads sleeps opens dates joined; do
        proof=(); [ $name != joined ] && [ $name != dates ] || proof=(--proof app/Lib.antt="$d/auto.Lib.antt")
        "$driver" $way --notes --rattle "$RATTLE_BIN" --work "$d/work-$name$way" ${RATTLE_PROVE_ARGS:-} \
          ${proof[@]+"${proof[@]}"} --output "$d/$name$way" app="$d/$name.rt",std > "$d/$name$way.log" 2>&1
        st=$?
        want="covered by the theorem: yes ($theorem)$ending"
        [ $name != dates ] ||
          want="covered by the theorem: in part ($theorem): each thread is followed up to its first call of \`utimensat\`$ending"
        [ $st = 0 ] && [ "$(run "$d/$name$way")" = 42 ] && grep -qF "$want" "$d/$name$way.log"
        check o3/covered-$name$way $? "$(grep -o 'covered by the theorem: .*' "$d/$name$way.log") ($d/$name$way.log)"
      done
    done
    # An executable that macho_image didn't write isn't covered. rattle-prove links no object of the caller's, so the
    # compiler that it is given adds an empty one to the verdict's words.
    echo 'int rattle_test_unused;' | cc -c -x c - -o "$d/empty.o"
    printf '#!/bin/sh\nif [ "$1" = verdict ]; then exec "%s" "$@" --native-object "%s"; fi\nexec "%s" "$@"\n' \
      "$RATTLE_BIN" "$d/empty.o" "$RATTLE_BIN" > "$d/rattle-with-object"
    chmod +x "$d/rattle-with-object"
    "$driver" -O3 --notes --rattle "$d/rattle-with-object" --key-rattle "$(shasum -a 256 "$RATTLE_BIN" | cut -c 1-64)" \
      --work "$d/work-linked" ${RATTLE_PROVE_ARGS:-} --output "$d/app-linked" \
      app="$d/app.rt",core > "$d/linked.log" 2>&1
    st=$?
    [ $st = 0 ] && [ "$(run "$d/app-linked")" = "$b" ] &&
      grep -q 'covered by the theorem: no: link_macho_executable wrote the executable' "$d/linked.log"
    check o3/covered-linked $? "$(grep -o 'covered by the theorem: .*' "$d/linked.log") ($d/linked.log)"
    ;;
  std)
    d=$work/std
    rm -rf "$d"; mkdir -p "$d"
    "$build" "$here/prove-std.crates" -o "$d/app" --prove "${opts[@]}" > "$d/prove.build.log" 2>&1
    st=$?
    check std/prove "$st" "build.sh --prove exit $st ($d/prove.build.log)"
    [ $st = 0 ] || continue
    cmp -s "$d/app" "$d/app.build/prove/app"
    check std/driver-executable $? "OUT is the driver's executable, byte for byte (sha256 $(sha "$d/app"), $(sha "$d/app.build/prove/app"))"
    ! grep -qE '^rattle-prove: [a-z_]+: (object|link)$' "$d/app.build/prove.log" && [ ! -e "$d/app.build/prove/objects.tsv" ]
    check std/from-mir $? "the verdict wrote it, with no compile step after it"
    "$build" "$here/prove-std.crates" -o "$d/app-unproved" "${opts[@]}" > "$d/unproved.build.log" 2>&1
    st=$?
    check std/unproved "$st" "build.sh without --prove exit $st ($d/unproved.build.log)"
    if [ $st = 0 ]; then
      s=$(run "$d/app-unproved"); [ "$s" = 42 ]; check std/unproved-runs $? "the unproved program exits $s"
    fi
    s=$(run "$d/app"); [ "$s" = 42 ]; check std/runs $? "the proved program exits $s"
    ;;
  io)
    d=$work/io
    rm -rf "$d"; mkdir -p "$d"
    "$build" "$here/prove-io.crates" -o "$d/hi" --prove "${opts[@]}" > "$d/prove.build.log" 2>&1
    st=$?
    check io/prove "$st" "build.sh --prove exit $st ($d/prove.build.log)"
    "$build" "$here/prove-io.crates" -o "$d/hi-unproved" "${opts[@]}" > "$d/unproved.build.log" 2>&1
    su=$?
    check io/unproved "$su" "build.sh without --prove exit $su ($d/unproved.build.log)"
    [ $st = 0 ] && [ $su = 0 ] || continue
    cmp -s "$d/hi" "$d/hi.build/prove/hi"
    check io/driver-executable $? "OUT is the driver's executable, byte for byte"
    for p in hi hi-unproved; do
      (cd "$d" && RATTLE_SHIM_LOG=2 perl -e 'alarm 60; exec @ARGV' "$d/$p" > "$d/$p.stdout" 2> "$d/$p.shim" < /dev/null)
      echo $? > "$d/$p.status"
    done
    [ "$(cat "$d/hi.status")" = 0 ] && [ "$(cat "$d/hi.stdout")" = "Hello, world!" ] &&
      [ "$(cat "$d/hi-unproved.status")" = 0 ] && [ "$(cat "$d/hi-unproved.stdout")" = "Hello, world!" ]
    check io/runs $? "both print Hello, world! and exit 0"
    ! grep -q '^rattle-shim: ' "$d/hi.shim" "$d/hi-unproved.shim"
    check io/no-shim $? "neither program makes a call through the shim"
    ;;
  c)
    d=$work/c
    rm -rf "$d"; mkdir -p "$d"
    "$build" "$here/prove-c.crates" -o "$d/app" --prove "${opts[@]}" > "$d/prove.build.log" 2>&1
    st=$?
    check c/prove "$st" "build.sh --prove exit $st ($d/prove.build.log)"
    [ $st = 0 ] || continue
    grep -q 'not linked (--no-link)' "$d/app.build/prove.log"
    check c/no-link $? "the driver stopped before the link"
    list=$d/app.build/prove/objects.tsv
    cmp -s <(awk -F '\t' '$1 == "crate" { print $3 "/" $2 ".rto" }' "$list") "$d/app.build/link.objects"
    check c/objects $? "rattle link took the driver's $(grep -c '^crate' "$list") objects, in its order"
    rt=$(awk -F '\t' '$1 == "runtime" { print $2 }' "$list")
    ! grep -E '/(shim|threads)\.o$' "$d/app.build/cc.cmd" | grep -qv "^$rt/"
    check c/runtime $? "any shim.o or threads.o that cc linked is the driver's ($rt)"
    s=$(cd "$d" && perl -e 'alarm 60; exec @ARGV' "$d/app" 2> "$d/app.stderr" > /dev/null < /dev/null; echo $?)
    [ "$s" = 42 ] && grep -q 'the C object is linked' "$d/app.stderr"
    check c/runs $? "the program exits $s, and its C constructor ran: $(cat "$d/app.stderr")"
    while IFS=$'\t' read -r kind name dir; do
      [ "$kind" = crate ] || continue
      words=$dir/$name.object.words
      [ -f "$words" ] || { check "c/object-$name" 1 "no $words"; continue; }
      again "$words" "$d/again-$name.rto"
      cmp -s "$d/again-$name.rto" "$dir/$name.rto"
      check "c/object-$name" $? "$name.rto ($(sha "$dir/$name.rto")) is what its recorded words compile to"
    done < "$list"
    stdir=$(awk -F '\t' '$1 == "crate" && $2 == "std" { print $3 }' "$list")
    grep -q '/mac-std/' "$stdir/std.object.words"
    check c/laid $? "std's object words name the laid std"
    "$build" "$here/prove-std.crates" -o "$d/app-unproved" "${opts[@]}" > "$d/unproved.build.log" 2>&1
    st=$?
    check c/unproved "$st" "build.sh without --prove exit $st ($d/unproved.build.log)"
    if [ $st = 0 ]; then
      s=$(run "$d/app-unproved"); [ "$s" = 42 ]; check c/unproved-runs $? "the unproved program exits $s"
    fi
    ;;
  ffi)
    d=$work/ffi
    rm -rf "$d"; mkdir -p "$d"
    "$build" "$here/handles.crates" -o "$d/handles" --prove "${opts[@]}" > "$d/prove.build.log" 2>&1
    st=$?
    list=$d/handles.build/prove/objects.tsv
    if [ $st = 5 ]; then
      [ ! -e "$d/handles" ]
      check ffi/refused $? "the prover refused it, build.sh exit 5, no OUT: $(grep -m1 '^error' "$d/handles.build/prove.log")"
    else
      check ffi/prove "$st" "build.sh --prove exit $st ($d/prove.build.log)"
      [ $st = 0 ] || continue
      grep -q -- '--no-link' "$d/handles.build/prove.log" || grep -q 'not linked (--no-link)' "$d/handles.build/prove.log"
      check ffi/no-link $? "the driver stopped before the link"
      cmp -s <(awk -F '\t' '$1 == "crate" { print $3 "/" $2 ".rto" }' "$list") "$d/handles.build/link.objects"
      check ffi/objects $? "rattle link took the driver's objects, in its order"
      s=$(run "$d/handles"); [ "$s" = 42 ]; check ffi/runs $? "the program exits $s"
    fi
    ;;
  *) echo "prove.sh: no case $c" >&2; exit 2 ;;
  esac
done
exit $failed
