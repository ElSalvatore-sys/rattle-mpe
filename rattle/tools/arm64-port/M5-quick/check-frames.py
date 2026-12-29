# SPDX-License-Identifier: Apache-2.0
"""Check the Quick ARM64 frames and actual runtime stack checks."""
from pathlib import Path
import os
import re
import signal
import subprocess
import sys

work = Path(sys.argv[1])
assembly = subprocess.check_output(["otool", "-tv", work / "calls-quick.o"], text=True)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def function(name):
    body, = re.findall(rf"^app::{name}:\n((?:[0-9a-f]+[ \t]+[^\n]+\n)+)", assembly, re.M)
    instructions = [" ".join(line.split()[1:]) for line in body.splitlines()]
    require(instructions[0] != "udf #0x1", name + " used fallback")
    return instructions


def checked(name):
    """The frame on the stack that x4 points to is checked against x15 before it is used."""
    ops = function(name)
    move = [i for i, op in enumerate(ops) if re.fullmatch(r"subs x4, x4, #0x[0-9a-f]+", op)]
    require(move and ops[move[0]+1] == "cmp x4, x15" and ops[move[0]+2].startswith("b.ge "),
            name + " missing limit check")
    require(re.search(r"^adds x4, x4, #0x[0-9a-f]+$", "\n".join(ops), re.M), name + " doesn't give its frame back")
    return ops


for name in ("send", "constants"):
    ops = checked(name)
    require(sum(op.startswith("stur ") and "[x4" in op for op in ops) >= 3, name + " missing stack arguments")
    require('bl "app::last"' in ops, name + " missing direct call")
require(any(op.startswith("blr ") for op in checked("apply")), "missing descriptor call")
require('bl "app::recursive"' in function("recursive") and "cmp x4, x15" in function("recursive"),
        "missing recursive call")
require('bl "app::sub"' in checked("reverse"), "missing argument swap call")
checked("across")
function("last")

# The runtime deliberately uses BRK for a stack-limit failure. A fault on
# a guard page would be SIGBUS or SIGSEGV and is a failed test.
for mode in ("quick", "baseline"):
    result = subprocess.run([work / ("calls-" + mode)], timeout=30,
                            env={**os.environ, "RATTLE_STACK_BYTES": "16384"})
    require(result.returncode == -signal.SIGTRAP, f"{mode} stack limit returned {result.returncode}")
print("Quick frames and both 16 KiB stack limits passed")
