#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# routine-words.sh WORK: builds three programs (one with threads, two that call C) with RATTLE_BIN and has routine_words.py
# compare the routines that the macOS lemmas write out word for word with what is in them. call_reads.py then has no
# code that calls C read what the call may have changed, in the same programs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$here/../../tools/rattle-mac/build.sh
[ $# = 1 ] || { echo "usage: routine-words.sh WORK" >&2; exit 2; }
rattle=${RATTLE_BIN:-$(command -v rattle)}
mkdir -p "$1"
work=$(cd "$(mktemp -d "$1/routine-words.XXXXXXXX")" && pwd)
# Threads without C: `std` needs its feature, which build.sh has no option for.
cat > "$work/rattle-linux-calls" <<END
#!/bin/bash
case \$1 in
  interface | codegen-interface | object | mir | bodies) exec "$rattle" "\$@" --feature std/linux-calls ;;
  *) exec "$rattle" "\$@" ;;
esac
END
chmod +x "$work/rattle-linux-calls"
RATTLE_BIN=$work/rattle-linux-calls "$BASH" "$build" "$here/spawns.crates" -o "$work/spawns" --work "$work/spawns.build" --store "$work/store-lc"
RATTLE_BIN=$rattle "$BASH" "$build" "$here/beside-c.crates" -o "$work/beside-c" --work "$work/beside-c.build" --store "$work/store"
RATTLE_BIN=$rattle "$BASH" "$build" "$here/declares.crates" -o "$work/declares" --work "$work/declares.build" --store "$work/store"
"$work/declares"
python3 -I "$here/routine_words.py" "$work/spawns" "$work/beside-c" "$work/declares"
python3 -I "$here/call_barriers.py" "$work/spawns"
python3 -I "$here/call_reads.py" "$work/spawns" "$work/beside-c" "$work/declares" "$work"/*.build/c/*.o
