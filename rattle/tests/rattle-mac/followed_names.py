#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The line of a build with threads says "in part" where the program calls a name of `NOT_FOLLOWED` (cli/src/steps.rt).
That list must be `mac_objects`' `COVERED` without the names that the theorems' stand-ins follow, which
`CallPlaces.antt` has. This holds the three against each other."""

import pathlib
import re
import sys

compiler = pathlib.Path(__file__).resolve().parents[2] / "compiler"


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
for line in wrong:
    print(line)
print(f"{len(covered)} covered, {len(followed & covered)} followed, {len(not_followed)} not followed")
sys.exit(1 if wrong or len(functions) < 19 else 0)
