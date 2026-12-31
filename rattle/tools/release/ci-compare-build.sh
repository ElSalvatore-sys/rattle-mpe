#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# ci-compare-build.sh WORKFLOW ARTIFACT STORE FRESH: compares FRESH, packed from a build from nothing, with what other runs
# take (ci-cache.py compare). STORE is the cache that this run restored for that, if it did. A run sees only the caches of its
# own branch and of the default branch, and only main saves them, so a run at night finds none. It then takes the artifact
# ARTIFACT of the newest push to main of WORKFLOW that has one. With neither, the summary says that nothing was compared.
set -euo pipefail
[ $# = 4 ] || { echo "usage: $0 WORKFLOW ARTIFACT STORE FRESH" >&2; exit 2; }
say() { echo "$1" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"; }
from=
if [ -d "$3" ]; then
  from="the restored cache"
else
  for run in $(gh run list -R "$GITHUB_REPOSITORY" -w "$1" -e push -b main -L 10 --json databaseId --jq '.[].databaseId'); do
    if gh run download "$run" -R "$GITHUB_REPOSITORY" -n "$2" -D "$3"; then from="the build of run $run, a push to main"; break; fi
    rm -rf "$3"
  done
fi
if [ -z "$from" ]; then
  say "Build cache: **nothing to compare with** (no cache that this branch can see, and no push to main that kept $2)."
  exit 0
fi
say "Build cache: the build from nothing is compared with $from."
python3 -B "$(dirname "$0")/ci-cache.py" compare "$3" "$4"
