#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# check.sh WORK: Rattle libraries used from C, C++, Swift and by dlopen. LIBRARIES names a folder with first and second
# as library.sh --dynamic made them, to use instead of new ones.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mac=$(cd "$here/../../../../tools/rattle-mac" && pwd)
mkdir -p "$1"
work=$(cd "$1" && pwd)
libraries=${LIBRARIES:-$work/libraries}
failed=0
if [[ ! -d $libraries ]]; then
  mkdir -p "$libraries"
  for name in first second; do
    "$mac/library.sh" --dynamic $name "$here/../several/$name/src/lib.rt" "$libraries/$name"
  done
fi
one=$libraries/first two=$libraries/second
message='was called before its runtime was started: call rattle_library_init()'

# expect NAME STATUS TEXT COMMAND...: the exit status, and a text that the output has to contain.
expect() {
  local name=$1 status=$2 text=$3 got=0 output
  shift 3
  output=$({ perl -e 'alarm 30; exec @ARGV or die $!' "$@"; } 2>&1) || got=$?
  if [[ $got != "$status" || $output != *"$text"* ]]; then
    echo "languages/$name: exit $got, not $status, or no '$text' in: $output" >&2
    failed=1
  else
    echo "languages/$name passed"
  fi
}

link_one=(-I"$one" "$one/libfirst.dylib" -Wl,-rpath,"$one")
link_two=(-DSECOND -I"$two" "$two/libsecond.dylib" -Wl,-rpath,"$two")
for language in c cpp; do
  if [[ $language = c ]]; then compile=(clang -std=c11); else compile=(clang++ -std=c++17 -x c++); fi
  "${compile[@]}" -arch arm64 -Wall -Werror -I"$here" "$here/use.c" -x none "${link_one[@]}" -o "$work/$language-one"
  "${compile[@]}" -arch arm64 -Wall -Werror -I"$here" "$here/use.c" -x none "${link_one[@]}" "${link_two[@]}" \
    -o "$work/$language-two"
  for count in one two; do
    for how in all own mixed threads; do
      expect "$language-$count-$how" 0 ok "$work/$language-$count" $how
    done
    expect "$language-$count-none" 132 "$message" "$work/$language-$count" none
  done
  expect "$language-two-other" 132 "libsecond.dylib $message" "$work/$language-two" other
done
# One library, as a static archive.
clang -arch arm64 -Wall -Werror -I"$here" -I"$one" "$here/use.c" "$one/librattle_build_objects.a" -o "$work/c-archive"
for how in all own mixed threads; do expect "c-archive-$how" 0 ok "$work/c-archive" $how; done
expect c-archive-none 132 "$message" "$work/c-archive" none

if command -v swiftc >/dev/null; then
  swift=(swiftc -target arm64-apple-macosx13.0 -module-cache-path "$work/modules")
  "${swift[@]}" -import-objc-header "$here/exports.h" -I"$one" -L"$one" -lfirst "$here/use.swift" \
    -Xlinker -rpath -Xlinker "$one" -o "$work/swift-one"
  "${swift[@]}" -D SECOND -Xcc -DSECOND -import-objc-header "$here/exports.h" -I"$one" -I"$two" -L"$one" -L"$two" \
    -lfirst -lsecond "$here/use.swift" -Xlinker -rpath -Xlinker "$one" -Xlinker -rpath -Xlinker "$two" \
    -o "$work/swift-two"
  for count in one two; do
    for how in all own; do expect "swift-$count-$how" 0 ok "$work/swift-$count" $how; done
    expect "swift-$count-none" 132 "$message" "$work/swift-$count" none
  done
  expect swift-two-other 132 "libsecond.dylib $message" "$work/swift-two" other
else
  echo "languages/swift skipped: there is no swiftc"
fi

python=${PYTHON:-python3}
if command -v "$python" >/dev/null; then
  # Python ends by the signal of the trap itself, which the shell gives as 128 and 4.
  for how in all own; do
    expect "dlopen-one-$how" 0 ok "$python" -I "$here/use.py" $how "$one/libfirst.dylib"
    expect "dlopen-two-$how" 0 ok "$python" -I "$here/use.py" $how "$one/libfirst.dylib" "$two/libsecond.dylib"
  done
  expect dlopen-one-none 132 "$message" "$python" -I "$here/use.py" none "$one/libfirst.dylib"
  expect dlopen-two-other 132 "libsecond.dylib $message" "$python" -I "$here/use.py" other \
    "$one/libfirst.dylib" "$two/libsecond.dylib"
else
  echo "languages/dlopen skipped: there is no $python"
fi
exit $failed
