#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -eu
bin=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
cd "$(dirname "$0")"
root=$(cd ../../.. && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/m5.XXXXXXXX")
echo "Output $work"
runtime=$root/compiler/backend/runtime/darwin
"${ANTT:-$root/build/cargo-mac/release/antt}" check -j 1 --no-cache src
for test in wide vectors scalar-test table counts words calls memory constant compare narrow; do
    for mode in baseline quick; do
        out="$work/$test-$mode"
        set --
        if [ "$mode" = baseline ]; then set -- --baseline; else set -- --notes; fi
        "$bin" build --unproved --threads 3 --target aarch64-macos --crate-name app \
            --output "$out.o" --library-crates core core="$root/library/core/src/lib.rt" \
            app="$PWD/$test.rt,core" "$@" </dev/null 2> "$out.notes" || { cat "$out.notes" >&2; exit 1; }
        cat "$out.notes" >&2
        cc -arch arm64 "$out.o" "$runtime/shim.c" "$runtime/threads.c" -o "$out"
        rc=0
        perl -e 'alarm 30; exec @ARGV or die $!' "$out" > "$out.stdout" 2> "$out.stderr" || rc=$?
        echo "$test $mode exit $rc"
        [ "$rc" = 42 ] || exit 1
    done
    for stream in stdout stderr; do
        cmp "$work/$test-baseline.$stream" "$work/$test-quick.$stream"
    done
done
python3 -B check-code.py "$work"
python3 -B check-frames.py "$work"
python3 -B check-neon.py "$work/vectors-quick.o"
python3 -B check-packed.py
