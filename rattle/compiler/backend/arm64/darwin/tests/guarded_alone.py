#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""guarded_alone.py [--also NAME] [--adds NAME] [--apart NAME]: asks this Mac's dlsym whether one of the guarded functions shares its address with
another function that the proofs ask about. That none does is assumed of macOS (`GuardedAlone`).

The names are read from the specs, so that what is asked here is what is assumed: `guarded_texts` and `spoken_texts` in
specs/Spoken.antt, and the runtime's table of functions, which is proved to be that of macOS (NamedRows.antt). Three more
names of the assumption are places of the model's own inside functions, which libSystem doesn't export, so no Mac can be
asked about them. One of them is guarded, `mapping_place`, in `_kernelrpc_mach_vm_map_trap`: what can be shown of it is
that no listed function begins among that function's instructions, up to its `ret`. `--also NAME` adds a name, to see the test fail: `--also __mprotect`.

For a program with threads more is assumed (`ExitAlone`): no other of these names has `exit`'s address, since the
protected places are libSystem's functions of all these names but `exit`, which the start jumps to through a register.
`--apart NAME` asks it of another function, to see that fail: `--also __mprotect --apart mprotect`.

It also reads the instructions of `OSAtomicAdd32` up to its `ret`. That macOS asks the kernel for nothing at the first of them
is assumed (`IsNowhere.shows_nothing`, specs/MacAssumed.antt); here none of them is an `SVC`, and none before the `ret` is a
branch. `--adds NAME` reads another function's instead, to see that fail: `--adds 'write$NOCANCEL'`."""
import ctypes, os, re, sys

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
LIST = f"{BACKEND}/arm64/darwin/specs/Spoken.antt"
ROWS = f"{BACKEND}/runtime/specs/NamedRows.antt"


TRAP = "_kernelrpc_mach_vm_map_trap"
RET = 0xD65F03C0
ADDS = "OSAtomicAdd32"


def between(system, mark):
    part = re.search(rf"-- {mark} BEGIN\n(.*?)-- {mark} END", system, re.S)
    return re.findall(r'"([^"]+)"', re.sub(r"--[^\n]*", "", part[1])) if part else []


def names(system, rows):
    """The guarded C names and all that are asked about, from the two texts."""
    guarded, listed = between(system, "GUARDED NAMES"), between(system, "SPOKEN NAMES")
    table = re.findall(r'^  \("\w+", "(\w+)", \w+\),$', rows, re.M)
    if TRAP not in guarded or not set(guarded) <= set(listed) | set(table) or len(table) < 60:
        raise ValueError(f"the specs have another form: {len(guarded)} guarded, {len(listed)} listed, {len(table)} rows")
    return guarded, list(dict.fromkeys(listed + table))


def shared(guarded, wanted, address):
    """Each pair of a guarded name and another with the same address. `address` gives none for a name that isn't there."""
    there = {name: address(name) for name in wanted}
    if missing := [name for name in guarded if there.get(name) is None]: raise ValueError(f"libSystem has no {', '.join(missing)}")
    return [(own, name) for own in guarded for name, at in there.items() if name != own and at == there[own]], sorted(n for n, at in there.items() if at is None)


def sharing(own, wanted, address):
    """The names that have the address of `own`, which has to be there."""
    at = address(own)
    if at is None: raise ValueError(f"libSystem has no {own}")
    return [name for name in dict.fromkeys(wanted) if name != own and address(name) == at]


def length_of(word_at):
    """How many bytes a function of a few instructions takes, up to its `ret`."""
    for i in range(16):
        if word_at(4 * i) == RET: return 4 * i + 4
    raise ValueError(f"no `ret` in the first 16 instructions of {TRAP}")


def asks_kernel(word): return word & 0xFFE0001F == 0xD4000001  # SVC


def leaves(word):
    """Whether the word is a branch: B, BL, B.cond, CBZ, CBNZ, TBZ, TBNZ, or one to a register."""
    return (word & 0x7C000000 == 0x14000000 or word & 0xFF000000 == 0x54000000 or word & 0x7C000000 == 0x34000000
            or word & 0xFE000000 == 0xD6000000)


def quiet_length(word_at, name):
    """How many bytes a function takes up to its `ret`, if it goes there in a straight line and asks the kernel for nothing."""
    for i in range(16):
        word = word_at(4 * i)
        if word == RET: return 4 * i + 4
        if asks_kernel(word): raise ValueError(f"{name} asks the kernel: SVC at its byte {4 * i}")
        if leaves(word): raise ValueError(f"{name} branches at its byte {4 * i} ({word:#010x})")
    raise ValueError(f"no `ret` in the first 16 instructions of {name}")


def main(also, adds=ADDS, apart="exit"):
    if sys.platform != "darwin": sys.exit("only a Mac can be asked")
    # The names of one library and what it takes along, as our linker's two-level namespace looks them up.
    system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    def address(name):
        try: return ctypes.cast(getattr(system, name), ctypes.c_void_p).value
        except AttributeError: return None
    with open(LIST) as a, open(ROWS) as b: guarded, wanted = names(a.read(), b.read())
    wanted += also
    pairs, missing = shared(guarded, wanted, address)
    if apart not in wanted: sys.exit(f"{apart} is none of the names that are asked about")
    pairs += [(apart, name) for name in sharing(apart, wanted, address)]
    start = address(TRAP)
    end = start + length_of(lambda at: ctypes.c_uint32.from_address(start + at).value)
    inside = [name for name in wanted if start < (address(name) or 0) < end]
    print(f"macOS {os.uname().release} (Darwin): {len(wanted) - len(missing)} of {len(wanted)} names found" + (f"; not found: {', '.join(missing)}" if missing else ""))
    for own, name in pairs: print(f"SHARED: {name} has the address of {own}")
    for name in inside: print(f"INSIDE: {name} begins inside {TRAP}")
    if pairs or inside: sys.exit(1)
    first = address(adds)
    if first is None: sys.exit(f"libSystem has no {adds}")
    try: quiet = quiet_length(lambda at: ctypes.c_uint32.from_address(first + at).value, adds)
    except ValueError as error: sys.exit(str(error))
    print(f"no SVC and no branch in the {quiet} bytes of {adds} up to its `ret`")
    print(f"no other of the names has the address of {apart}")
    print(f"none of the {len(guarded)} guarded functions shares its address, and no name begins in the {end - start} bytes of {TRAP}")


if __name__ == "__main__":
    # No `match`: macOS's own python3 is 3.9.
    words, also, others = sys.argv[1:], [], {}
    if len(words) % 2: sys.exit(__doc__)
    for option, value in zip(words[::2], words[1::2]):
        if option == "--also": also.append(value)
        elif option in ("--adds", "--apart"): others[option[2:]] = value
        else: sys.exit(__doc__)
    main(also, **others)
