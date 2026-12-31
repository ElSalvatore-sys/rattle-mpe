#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The line of a build with threads says "in part" where the program calls a name of `NOT_FOLLOWED` (cli/src/steps.rt).
That list must be `mac_objects`' `COVERED` without the names that the theorems' stand-ins follow, which
`CallPlaces.antt` has. This holds the three against each other.

The build asks only about calls by name (`#[system_call]`). So the Mac's std, as `lay_std.py` lays it for a proof, must
call macOS by no other way: no `extern` block, which the check of the MIR doesn't look at, and no name outside
`COVERED`."""

import pathlib
import re
import sys

rattle = pathlib.Path(__file__).resolve().parents[2]
compiler = rattle / "compiler"
sys.dont_write_bytecode = True
sys.path.insert(0, str(rattle / "tools/rattle-mac"))
import lay_std  # noqa: E402


def listed(path, start, pattern):
    text = (compiler / path).read_text()
    begin = text.index(start)
    return re.findall(pattern, text[begin : text.index("];", begin)].split("= &[", 1)[1])


covered = set(listed("backend/build/mac/src/lib.rt", "const COVERED:", r'b"([^"]+)"'))
not_followed = set(listed("cli/src/steps.rt", "const NOT_FOLLOWED:", r'"([^"]+)"'))
places = (compiler / "backend/arm64/darwin/lemmas/CallPlaces.antt").read_text()
# A call by name. A function written `codes "__" ++ codes "x"` is the one that C declares with `...`.
functions = set("".join(it) for it in re.findall(r'^call_text c_\w+ = codes "([^"]+)"(?: \+\+ codes "([^"]+)")?$', places, re.M))
# One function has a row for each of several names, which share the start of the name.
shared = {"__openat": "openat", "__fcntl": "fcntl_", "setsockopt": "setsockopt_", "getsockopt": "getsockopt_", "__ioctl": "ioctl_",
          "sigprocmask": "sigprocmask_", "fcopyfile": "fcopyfile_data", "kevent": "kevent_change"}
named = {name for name in covered for function in functions
         if name == function or (function in shared and name.startswith(shared[function]))}
# `write`, `read` and the report have stand-ins of their own, and `exit` ends the program.
own = {"write": "write", "read": "read", "report": "write$NOCANCEL"}
wrong = [f"no stand-in for `{name}` in CallPlaces.antt" for name, c in own.items() if f'(codes "{c}")' not in places]
followed = named | set(own) | {"exit"}
wrong += [f"`{name}` is followed, and is in NOT_FOLLOWED" for name in sorted(not_followed & followed)]
wrong += [f"`{name}` isn't followed, and isn't in NOT_FOLLOWED" for name in sorted(covered - followed - not_followed)]
wrong += [f"`{name}` of NOT_FOLLOWED isn't in COVERED" for name in sorted(not_followed - covered)]
# The files of std of a Mac build with a proof: the modules of `std/macos/unproved` are empty in them.
std = lay_std.wanted(str(rattle / "library"), proved=True)
files = [(name, path) for name, path in sorted(std.items()) if name.startswith("std/src/") and name.endswith(".rt")]
for name, path in files:
    text = re.sub(r"//.*", "", pathlib.Path(path).read_text())
    # A block of declarations; `extern "C" fn`, a function of our own with C's convention, isn't one.
    if re.search(r'\bextern\s*(?:"[^"]*"\s*)?\{', text):
        wrong.append(f"{name} of the Mac's std has an `extern` block")
    wrong += [f"{name} of the Mac's std calls `{call}` by name, which isn't in COVERED"
              for call in re.findall(r'#\[system_call\s*=\s*"([^"]+)"\]', text) if call not in covered]
# prove.sh's program `dates` wants "in part" for this name.
if "utimensat" not in not_followed:
    wrong.append("utimensat is followed now: give prove.sh's program `dates` another call, and name it here")
for line in wrong:
    print(line)
print(f"{len(covered)} covered, {len(followed & covered)} followed, {len(not_followed)} not followed")
sys.exit(1 if wrong or len(functions) < 19 or len(files) < 100 else 0)
