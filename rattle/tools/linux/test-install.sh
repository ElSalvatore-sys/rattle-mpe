#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# test-install.sh ARCHIVE VERSION WORK [URL]: tests install.sh with ARCHIVE in the release's place: a folder, or with
# URL (http://127.0.0.1:PORT) a server on this machine that serves WORK/releases. Installs below WORK only.
# With CHECK=command, `sh -c "$CHECK"` runs after each good install, with the prefix's bin first on the PATH.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
archive=$1 version=$2
mkdir -p "$3"
work=$(cd "$3" && pwd)
url=${4:-$work/releases}
sum() { if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d ' ' -f 1; }
mkdir -p "$work/releases/test" "$work/releases/bad"
cp "$archive" "$work/releases/test/rattle-mpe-$version-x86_64-linux.tar.gz"
good=$(sum "$archive")

# script TAG SHA256: install.sh with this release written in it, and the releases at $url.
script() {
  bash "$here/stamp-install.sh" "$version" "$1" "$2" "$here/install.sh" | sed "s|^RELEASES=.*|RELEASES=$url|" > "$work/install.sh"
}
fails=0
ok() { echo "ok: $1"; }
bad() { echo "FAILED: $1"; fails=$((fails + 1)); }
prefix=$work/prefix
run() { sh "$work/install.sh" --prefix "$prefix" "$@"; }
checked() {
  if [ -z "${CHECK:-}" ]; then return 0; fi
  if (PATH=$prefix/bin:$PATH; export PATH; cd "$work" && sh -ec "$CHECK"); then ok "$1: the check"; else bad "$1: the check"; fi
}

script test "$good"
run --help > /dev/null && ok help || bad help
sh -s -- --prefix "$prefix" < "$work/install.sh" && ok "install, piped" || bad "install, piped"
[ -x "$prefix/bin/rattle" ] && ok "the command is there" || bad "the command is there"
checked install
echo kept > "$prefix/share/rattle-mpe/$version/marker"
run && ok "a second install over the first" || bad "a second install over the first"
[ ! -e "$prefix/share/rattle-mpe/$version/marker" ] && ok "it replaced the folder" || bad "it replaced the folder"
checked "second install"

# A wrong sha256 is refused, and what is installed stays whole.
echo kept > "$prefix/share/rattle-mpe/$version/marker"
script test 0000000000000000000000000000000000000000000000000000000000000000
if run; then bad "a wrong sha256 is refused"; else ok "a wrong sha256 is refused"; fi
[ -e "$prefix/share/rattle-mpe/$version/marker" ] && [ -x "$prefix/bin/rattle" ] && ok "the old version is whole" || bad "the old version is whole"
[ -z "$(ls -A "$prefix/share/rattle-mpe" | grep '^\.new' || true)" ] && ok "no rest of the download" || bad "no rest of the download"
rm "$prefix/share/rattle-mpe/$version/marker"
# So is a release that isn't there.
script gone "$good"
if run; then bad "a missing release is refused"; else ok "a missing release is refused"; fi
# A script that was cut short runs nothing.
script test "$good"
head -c "$(($(wc -c < "$work/install.sh") - 12))" "$work/install.sh" > "$work/cut.sh"
if [ -z "$(sh "$work/cut.sh" --prefix "$work/cut" 2>&1)" ] && [ ! -e "$work/cut" ]; then ok "a cut script does nothing"; else bad "a cut script does nothing"; fi

run --uninstall && ok uninstall || bad uninstall
[ ! -e "$prefix/bin/rattle" ] && [ ! -L "$prefix/bin/rattle" ] && [ ! -e "$prefix/share/rattle-mpe" ] && ok "nothing is left" || bad "nothing is left"

# Another program called rattle stays, unless --force.
mkdir -p "$prefix/bin"
echo other > "$prefix/bin/rattle"
if run; then bad "another rattle is kept"; else ok "another rattle is kept"; fi
[ "$(cat "$prefix/bin/rattle")" = other ] && ok "and is unchanged" || bad "and is unchanged"
run --force && [ -L "$prefix/bin/rattle" ] && ok "--force replaces it" || bad "--force replaces it"
run --uninstall > /dev/null || bad "uninstall after --force"

[ "$fails" = 0 ] || { echo "$fails check(s) failed"; exit 1; }
echo "install.sh: all checks passed"
