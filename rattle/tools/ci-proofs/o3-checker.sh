#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# o3-checker.sh CHECKOUT SEED OUT: the daily checker built with -O3, by the accepted checker itself.
#
# It runs build.sh of CHECKOUT, the daily checker's commit, and then compiles the compiler once more, with that stage 2 and
# its -O3, as bootstrap.sh's stage 4 does. OUT gets rattle, antt and antt-core; rattle-stage2 is the rattle before, for the
# comparison (o3-twin.py), and stage2 is its sha256.
# No theorem covers what -O3 writes: such a checker is for daily runs, never for a tick or a release.
set -euo pipefail
[ $# = 3 ] || { echo "usage: $0 CHECKOUT SEED OUT" >&2; exit 2; }
checkout=$(realpath "$1"); seed=$(realpath "$2"); mkdir -p "$3"; out=$(realpath "$3")
"$checkout/rattle/tools/ci-proofs/build.sh" "$seed" "$out"
sha256sum "$out/rattle" | cut -d ' ' -f 1 > "$out/stage2"
cp "$out/rattle" "$out/rattle-stage2"
# With $STAGE2_SHA256, stage 2 has to be that program: the long step after this has no use otherwise.
[ -z "${STAGE2_SHA256:-}" ] || [ "$(cat "$out/stage2")" = "$STAGE2_SHA256" ] || { echo "::error::stage 2 isn't the accepted checker" >&2; exit 1; }

cd "$checkout/rattle"
source bootstrap/steps.sh
# build.sh's `compile`: at most as many object steps at once as there are processors.
compile() {
  local crate job jobs=() layouts
  for crate in $(crates "$3"); do
    [ ${#jobs[@]} -lt "$(processors)" ] || { wait "${jobs[0]}"; jobs=("${jobs[@]:1}"); }
    source_step "$1" "$2" "$crate" "${4:-object}" &
    jobs+=($!)
    layouts=$2/$(name "$crate")
    source_step "$1" "$2" "$crate" interface --codegen-output "$layouts.rtc"
    require_plain_files "$layouts.rtc"
    mv --no-target-directory "$layouts.rtc" "$layouts.codegen-interface"
  done
  for job in "${jobs[@]}"; do wait "$job"; done
}
export RATTLE_TARGET=x86_64-linux
mkdir -p build/stage3
date -u +"%T stage 3, by stage 2, with -O3"
optimize build/stage2/rattle build/stage3 -O3 --profile compiler/cli/rattle/profile.txt
link build/stage2/rattle build/stage3 rattle --image "$image"
install build/stage3/rattle "$out/rattle"
"$out/rattle" --help > /dev/null
date -u +"%T done"
(cd "$out" && sha256sum rattle antt antt-core)
