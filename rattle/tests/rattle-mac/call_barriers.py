# SPDX-License-Identifier: Apache-2.0
"""call_barriers.py PROGRAM: every call that `order` counts as a memory call (is_memory_call) has `DMB ISH` right before and
after it in the built file. Without them HasEvents.is_fenced_before/after is false, and the theorems about threads say nothing
of a run that makes the call. Needs a program with threads that the linker of macOS wrote (it names the stubs)."""

import re
import subprocess
import sys

# The imports that the runtime calls for `mmap`, `munmap` and the mapping call of `map_pages`.
MEMORY_CALLS = {"_mmap": 2, "_munmap": 3, "__kernelrpc_mach_vm_map_trap": 1}

CALL = re.compile(r"\bbl\t\S+ ; symbol stub for: (\S+)")


def main(path):
    text = subprocess.run(["otool", "-tV", path], check=True, capture_output=True, text=True).stdout
    words = [line.split("\t", 1)[1] for line in text.splitlines() if re.match(r"[0-9a-f]{16}\t", line)]
    found = [(at, call.group(1)) for at, word in enumerate(words) if (call := CALL.search(word)) and call.group(1) in MEMORY_CALLS]
    for name, least in MEMORY_CALLS.items():
        count = sum(1 for _, other in found if other == name)
        if count < least:
            sys.exit(f"call_barriers: {count} calls of {name}, expected at least {least}")
    bare = [(at, name) for at, name in found if not (words[at - 1] == words[at + 1] == "dmb\tish")]
    # The start maps the main stack before `main`, so no thread runs beside it, and the theorems' run begins later.
    if bare != [found[0]] or found[0][1] != "_mmap":
        sys.exit("call_barriers: only the start's mmap may lack a barrier; without one: "
                 + ", ".join(f"{name} (call {found.index((at, name))})" for at, name in bare))
    print(f"call_barriers: {len(found) - 1} memory calls between barriers, and the start's mmap")


main(sys.argv[1])
