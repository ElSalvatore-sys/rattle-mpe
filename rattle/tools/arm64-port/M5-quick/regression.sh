#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
compiler=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
cd "$(dirname "$0")"
export ANTT=${ANTT:-"$PWD/../../../build/cargo-mac/release/antt"}
./check.sh "$compiler"
# check.sh ran check-code.py, which names the functions that may be left to the baseline generator.
python3 -B compare-std.py "$compiler" --require-quick
python3 -B compare-std.py "$compiler" --require-quick --atomic --prove-atomics
