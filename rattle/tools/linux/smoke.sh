#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# smoke.sh WORK: what a new user does, with the installed package's commands on the PATH and as an ordinary user.
# Writes WORK/times.tsv (step, exit status, seconds, peak KiB). Needs GNU time.
set -uo pipefail
mkdir -p "$1" && cd "$1" || exit 2
[ "$(id -u)" != 0 ] || { echo "smoke.sh: run it as an ordinary user" >&2; exit 2; }
fails=0
printf 'step\tstatus\tseconds\tpeak_kib\n' > times.tsv
# t STEP WANTED-STATUS COMMAND...
t() {
  local step=$1 wanted=$2 status
  shift 2
  command time -f '%e %M' -o time.txt "$@" > "$step.log" 2>&1
  status=$?
  printf '%s\t%s\t%s\n' "$step" "$status" "$(tail -1 time.txt | tr ' ' '\t')" | tee -a times.tsv
  if [ "$status" != "$wanted" ]; then echo "FAILED: $step ended with $status, not $wanted"; tail -30 "$step.log"; fails=$((fails + 1)); fi
}
has() { grep -q "$2" "$1.log" || { echo "FAILED: $1.log lacks: $2"; tail -30 "$1.log"; fails=$((fails + 1)); }; }

printf '%s\n' 'fn main() -> u8 {' '    println!("Hello, world!");' '    0' '}' > hello.rt
t help 0 rattle --help
t hello-build 0 rattle-linux hello.rt -o hello
t hello-run 0 ./hello
has hello-run 'Hello, world!'

mkdir -p mylib/src mylib/proofs app/src app/proofs
m=$(dirname "$(readlink -f "$(command -v rattle)")")/../rattle/tools/linux/example
cp "$m/mylib/src/lib.rt" mylib/src/ && cp "$m/mylib/proofs/Lib.antt" mylib/proofs/
cp "$m/app/src/main.rt" app/src/ && cp "$m/app/proofs/Lib.antt" app/proofs/
printf '%s\n' 'mylib mylib std' 'app app std mylib' > app.crates
t unproved-build 0 rattle-linux app.crates -o next-unproved
t unproved-run 42 ./next-unproved
t proved-build 0 rattle-linux app.crates --prove -o next
t proved-run 42 ./next
has proved-build "core: proved already, by the package's build"
has proved-build "std: proved already, by the package's build"
has proved-build 'the verdict holds'
sed -i 's/next(41)/next(42)/' app/src/main.rt
t wrong-contract 1 rattle-linux app.crates --prove -o wrong
has wrong-contract 'the theorem step of app failed'
has wrong-contract 'next-requires'
[ ! -e wrong ] || { echo "FAILED: a refused program was written"; fails=$((fails + 1)); }
printf 'flags\t: fpu sse2 avx\n' > old-cpu
t no-avx2 2 env RATTLE_CPUINFO="$PWD/old-cpu" rattle --help
has no-avx2 'lacks avx2'

cat times.tsv
du -sh "${XDG_CACHE_HOME:-$HOME/.cache}/rattle-prove" 2> /dev/null
[ "$fails" = 0 ] || { echo "$fails check(s) failed"; exit 1; }
echo "smoke.sh: all checks passed"
