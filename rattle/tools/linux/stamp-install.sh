#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# stamp-install.sh VERSION TAG SHA256 [INSTALL_SH]: writes a release into install.sh's block of releases, and makes it
# the latest. The releases that are there stay. Prints the new script; INSTALL_SH (default: beside this) is read.
set -euo pipefail
[ $# = 3 ] || [ $# = 4 ] || { echo "usage: $0 VERSION TAG SHA256 [INSTALL_SH]" >&2; exit 2; }
[[ $1 =~ ^[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$ ]] || { echo "not a version: $1" >&2; exit 2; }
[[ $2 =~ ^[A-Za-z0-9._-]+$ ]] || { echo "not a tag: $2" >&2; exit 2; }
[[ $3 =~ ^[0-9a-f]{64}$ ]] || { echo "not a sha256: $3" >&2; exit 2; }
script=${4:-$(dirname "$0")/install.sh}
line="    $1) tag=$2 sha256=$3 ;;"
awk -v version="$1" -v line="$line" '
  /^# BEGIN releases/ { inside = 1 }
  /^# END releases/ { inside = 0 }
  inside && /^LATEST=/ { print "LATEST=" version; next }
  inside && /^  case \$1 in$/ { print; print line; next }
  inside && $1 == version ")" { next }
  { print }' "$script"
