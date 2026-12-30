#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# bundle-moved.sh: the library bundle must serve a tree that lies elsewhere than the one it was built in.
#
#   RATTLE_BIN=rattle bundle-moved.sh [BUNDLE.tar.gz]
#
# Without BUNDLE it makes one from this tree, as build-native.sh does. It then copies the tools and the library to a
# second folder and builds a small .crates project there: only the program's own 3 steps may run, none of the library's.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../../.." && pwd -P)
[ -x "${RATTLE_BIN:-}" ] || { echo "bundle-moved: set RATTLE_BIN" >&2; exit 2; }
work=$(mktemp -d "${TMPDIR:-/tmp}/bundle-moved.XXXXXX"); work=$(cd "$work" && pwd -P)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/first/hello/src" "$work/second"
printf 'fn main() -> u8 {\n    println!("hello");\n    0\n}\n' > "$work/first/hello/src/main.rt"
echo "hello hello/src/main.rt std" > "$work/first/app.crates"
cp -R "$work/first/hello" "$work/first/app.crates" "$work/second"
bash=${BUILD_BASH:-${BASH}}

bundle=${1:-}
if [ -z "$bundle" ]; then
  export MACOSX_DEPLOYMENT_TARGET=13.0
  RATTLE_LIB=none "$bash" "$repo/rattle/tools/rattle-mac/build.sh" "$work/first/app.crates" -o "$work/first/app" \
    --store "$work/first/store" > "$work/first.log" 2>&1 || { tail -20 "$work/first.log"; exit 1; }
  rsha=$(shasum -a 256 "$RATTLE_BIN" | cut -d ' ' -f 1)
  mac=$(cd "$work/first/store" && echo mac-*)
  bundle=$work/bundle.tar.gz
  python3 "$repo/rattle/tools/release/pack-lib.py" "$work/first/app.build/last-build.json" "$work/first/store" "$bundle" \
    rattle-lib-aarch64-macos "$rsha" moved moved "$mac"
  [ -z "${BUNDLE_OUT:-}" ] || cp "$bundle" "$BUNDLE_OUT"  # to compare two folders' bundles
fi

git -C "$repo" archive HEAD rattle | tar -x -C "$work/second"
"$bash" "$work/second/rattle/tools/rattle-mac/build.sh" "$work/second/app.crates" -o "$work/second/app" \
  --lib "$bundle" --store "$work/second/store" > "$work/second.log" 2>&1 || { tail -20 "$work/second.log"; exit 1; }
grep -E 'library bundle|; ran [0-9]+ steps' "$work/second.log"
grep -q '; ran 3 steps;' "$work/second.log" ||
  { echo "bundle-moved: FAILED: more than the program's 3 steps ran; the bundle's library wasn't used" >&2; exit 1; }
[ "$("$work/second/app")" = hello ]
echo "bundle-moved: the bundle serves a tree elsewhere (3 steps)"
