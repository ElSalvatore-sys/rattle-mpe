#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# own-words.sh WORK: builds a program that prints and one that starts threads, with the baseline and with O3, with
# RATTLE_BIN, and has own_words.py look for an SVC among the words that are mapped to run, but the recipes. Which bytes
# are recipes, recipes/main.rt reads from the compiler's own objects of each program that has a list of them.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$here/../../tools/rattle-mac/build.sh
[ $# = 1 ] || { echo "usage: own-words.sh WORK" >&2; exit 2; }
rattle=${RATTLE_BIN:-$(command -v rattle)}
mkdir -p "$1"
work=$(cd "$(mktemp -d "$1/own-words.XXXXXXXX")" && pwd)
# Threads without C: `std` needs its feature, which build.sh has no option for.
cat > "$work/rattle-linux-calls" <<END
#!/bin/bash
case \$1 in
  interface | codegen-interface | object | mir | bodies | build) exec "$rattle" "\$@" --feature std/linux-calls ;;
  *) exec "$rattle" "\$@" ;;
esac
END
chmod +x "$work/rattle-linux-calls"
for way in baseline o3; do
  option=
  [ "$way" = baseline ] || option=--native-o3
  RATTLE_BIN=$rattle "$BASH" "$build" "$here/plain-hello.crates" -o "$work/hello-$way" --work "$work/hello-$way.build" --store "$work/store" $option
  RATTLE_BIN=$work/rattle-linux-calls "$BASH" "$build" "$here/spawns.crates" -o "$work/spawns-$way" --work "$work/spawns-$way.build" --store "$work/store-lc" $option
done
RATTLE_BIN=$rattle "$BASH" "$build" "$here/recipes/recipes.crates" -o "$work/recipes" --work "$work/recipes.build" --store "$work/store"
programs=()
for name in hello-baseline hello-o3 spawns-baseline spawns-o3; do
  if [ -f "$work/$name.build/link.objects" ]; then
    programs+=("$work/$name=$work/$name.build/link.objects")
  else
    programs+=("$work/$name")
  fi
done
python3 -I "$here/own_words.py" --recipes "$work/recipes" --wrong "${programs[@]}"
