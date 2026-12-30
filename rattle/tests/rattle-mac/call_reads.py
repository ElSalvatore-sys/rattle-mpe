# SPDX-License-Identifier: Apache-2.0
"""call_reads.py PROGRAM... [C.o...]: no code of the runtime's may read, after a call of C, a register or the flags that
the call may have changed, unless it has set them again. C keeps x19 to x29 and sp. It may change x0 to x18, the flags and
the vector registers but the low halves of v8 to v15, and `_spawn` beside C once relied on X3 across two calls:
libSystem happened to leave it, so every test passed.

Checked is every function of a program that calls C itself: by `bl` of an import's stub, and `_call_c` and
`_call_c_in_registers`, which call C by `blr`. A `blr` of words of ours that are called as C counts too. Functions that
the C objects define are C's and are skipped. Rattle's code calls C only through those routines, which save for it what
it needs.

A result is in x0, and after `blr`, whose function isn't known, also in x1 and v0 to v3. No way leads past `exit`,
`_exit` or `pthread_exit`. Where an address that `adr` makes is put in x2 or is called right away, code starts there with
all set. Other uses of `adr` are of data, or of the way back from Rattle's code, which follows its call."""
import re, subprocess, sys

FLAGS = "flags"
VOLATILE = {f"x{n}" for n in range(19)} | {f"v{n}" for n in range(32) if not 8 <= n <= 15} | {FLAGS}
RESULTS = {"x0"}
UNKNOWN_RESULTS = {"x0", "x1", "v0", "v1", "v2", "v3"}
REGISTER = re.compile(r"(?<![\w#])([xwqvdsbh])(\d+)\b")
CONDITIONAL = ("csel", "cset", "csetm", "csinc", "csinv", "csneg", "cinc", "cneg", "cinv", "fcsel", "ccmp", "ccmn",
               "fccmp", "adc", "adcs", "sbc", "sbcs", "ngc")
SETS_FLAGS = ("cmp", "cmn", "tst", "ccmp", "ccmn", "fcmp", "fccmp", "adds", "subs", "ands", "adcs", "sbcs", "negs", "bics")


def registers(text):
    return [("x" if kind in "xw" else "v") + number for kind, number in REGISTER.findall(text)]


def effect(mnemonic, operands):
    """What an instruction that isn't a jump reads and sets."""
    text = operands
    names = registers(text)
    if mnemonic.startswith("st") and not mnemonic.startswith(("stxr", "stlxr", "stxp", "stlxp")):
        reads, sets = names, []
    elif mnemonic.startswith(("cmp", "cmn", "tst", "ccm", "fcm", "fccm", "msr", "dmb", "dsb", "isb", "udf", "brk", "svc", "nop")):
        reads, sets = names, []
    elif mnemonic.startswith(("ldp", "ldnp", "ldaxp", "ldxp")):
        reads, sets = names[2:], names[:2]
    elif mnemonic.startswith("cas"):
        reads, sets = names, names[:1]
    elif mnemonic.startswith(("swp", "ldadd", "ldclr", "ldset", "ldeor", "ldsmax", "ldumax", "ldsmin", "ldumin")):
        reads, sets = names[:1] + names[2:], names[1:2]
    else:
        reads, sets = names[1:], names[:1]
        if mnemonic in ("movk", "bfi", "bfm", "bfxil") or re.search(r"\]\[\d", text) or mnemonic.startswith("ins"):
            reads = names
    if mnemonic in CONDITIONAL or "nzcv" in text.lower() and mnemonic == "mrs":
        reads = reads + [FLAGS]
    if mnemonic in SETS_FLAGS or mnemonic == "msr" and "nzcv" in text.lower():
        sets = sets + [FLAGS]
    return reads, set(sets)


def functions(program):
    out = subprocess.run(["otool", "-tvV", program], capture_output=True, text=True, check=True).stdout
    name, body = None, []
    for line in out.splitlines()[1:]:
        if line.endswith(":") and "\t" not in line:
            if body:
                yield name, body
            name, body = line[:-1], []
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            operands = "\t".join(parts[2:])
            comment = operands.partition(";")[2]
            body.append((int(parts[0], 16), parts[1].strip(), operands.partition(";")[0].strip(), comment))
    if body:
        yield name, body


# How many of x0 to x7 each function that the runtime calls takes. A call reads them, and its words don't say so.
ARGUMENTS = dict((name, count) for count, names in enumerate((
    "__NSGetEnviron ___error _abort _getpid _getuid _kqueue _pthread_self _sched_yield _task_self_trap",
    "__exit _chdir _close _exit _fchdir _fsync _pthread_attr_destroy _pthread_attr_init _pthread_detach _pthread_exit "
    "_pthread_get_stackaddr_np _pthread_get_stacksize_np _pthread_getspecific _sysconf",
    "_OSAtomicAdd32 _clock_gettime _dup2 _fchmod _flock _fstat _ftruncate _futimens _getentropy _getrlimit _listen _munmap "
    "_nanosleep _pipe _pthread_attr_setstacksize _pthread_key_create _pthread_setspecific _shutdown _signal",
    "___fcntl ___ioctl ___ulock_wake _accept _bind _connect _fchown _getpeername _getsockname _lseek _mkdirat _mprotect _poll "
    "_proc_pidpath _read _readv _recvmsg _sendmsg _sigprocmask _socket _symlinkat _unlinkat _write _write$NOCANCEL _writev",
    "___openat _fchmodat _fcopyfile _fstatat _pread _preadv _pthread_create _pwrite _pwritev _readlinkat _renameat "
    "_socketpair _utimensat",
    "___ulock_wait2 _fchownat _getattrlistbulk _getsockopt _linkat _renameatx_np _setsockopt",
    "__kernelrpc_mach_vm_map_trap _kevent _mmap _recvfrom _sendto",
)) for name in names.split())
# The `blr` of `_spawn` calls the words that open C's frame, which take four.
BY_ADDRESS_ARGUMENTS = {"_spawn": 4}
BY_ADDRESS = ("_call_c", "_call_c_in_registers")
NEVER_BACK = re.compile(r"symbol stub for: (_exit|__exit|_pthread_exit)\b")


def is_stub_call(mnemonic, operands, comment):
    return mnemonic == "bl" and ("symbol stub" in comment or operands == "_import_stub")


def is_c_call(function, body, n):
    """A `blr` outside `_call_c` calls C's way only if it goes to words of ours that `adr` has just pointed at, which keep
    C's convention. Any other goes to Rattle's code, which keeps the registers that the words read after it."""
    _, mnemonic, operands, comment = body[n]
    if mnemonic == "blr":
        return function in BY_ADDRESS or n > 0 and body[n - 1][1] == "adr" and body[n - 1][2].startswith(operands + ",")
    return is_stub_call(mnemonic, operands, comment)


def check(function, body):
    """The reads of what a call of C may have changed, and how many instructions no path reaches."""
    at = {address: n for n, (address, *_) in enumerate(body)}
    starts = {0: frozenset()}
    for n, (address, mnemonic, operands, _) in enumerate(body[:-1]):
        if mnemonic != "adr":
            continue
        register, _, offset = operands.partition(",")
        offset = offset.strip()
        target = address + int(offset[1:], 0) if offset.startswith("#") else int(offset, 16)
        then, after = body[n + 1][1], body[n + 1][2]
        if target not in at:
            continue
        if register == "x2" or then == "blr" and after == register:
            starts[at[target]] = frozenset()
    state, todo, wrong, unknown = dict(starts), list(starts), set(), set()
    while todo:
        n = todo.pop()
        gone = state[n]
        address, mnemonic, operands, comment = body[n]
        after, nexts = set(gone), [n + 1]
        target = re.search(r"0x[0-9a-fA-F]+", operands)
        target = at.get(int(target[0], 16)) if target else None
        if is_c_call(function, body, n):
            if mnemonic == "bl":
                callee = comment.split(": ")[-1].strip()
                if callee not in ARGUMENTS:
                    unknown.add(callee)
                count = ARGUMENTS.get(callee, 0)
            else:
                count = BY_ADDRESS_ARGUMENTS.get(function, 0)
            reads = registers(operands) + [f"x{n}" for n in range(count)]
            after |= VOLATILE
            after -= UNKNOWN_RESULTS if mnemonic == "blr" else RESULTS
            if NEVER_BACK.search(comment):
                nexts = []
        elif mnemonic in ("bl", "blr"):
            reads = registers(operands)
        elif mnemonic in ("ret", "retab", "retaa"):
            reads, nexts = registers(operands) or ["x30"], []
        elif mnemonic in ("b", "br"):
            reads, nexts = registers(operands) if mnemonic == "br" else [], [target] if target is not None else []
        elif mnemonic.startswith("b."):
            reads, nexts = [FLAGS], nexts + ([target] if target is not None else [])
        elif mnemonic in ("cbz", "cbnz", "tbz", "tbnz"):
            reads, nexts = registers(operands)[:1], nexts + ([target] if target is not None else [])
        elif mnemonic in ("udf", "brk"):
            reads, nexts = [], []
        else:
            reads, sets = effect(mnemonic, operands)
            after -= sets
        for name in reads:
            if name in gone:
                wrong.add((address, mnemonic, operands, name))
        for next_ in nexts:
            if next_ < len(body):
                joined = frozenset(after) | state.get(next_, frozenset())
                if next_ not in state or joined != state[next_]:
                    state[next_] = joined
                    todo.append(next_)
    missed = sum(1 for n, it in enumerate(body) if n not in state and it[1] != "udf")
    return sorted(wrong), missed, unknown


def defined(objects):
    out = subprocess.run(["nm", "-j", "-U", *objects], capture_output=True, text=True, check=True).stdout
    return set(out.split())


def main(arguments):
    objects = [path for path in arguments if path.endswith(".o")]
    of_c = defined(objects) if objects else set()
    failed = False
    for program in (path for path in arguments if not path.endswith(".o")):
        checked, calls, unreached = set(), 0, 0
        for name, body in functions(program):
            stubs = any(is_stub_call(m, o, c) for _, m, o, c in body)
            if name in of_c or name == "_import_stub" or not (stubs or name in BY_ADDRESS):
                continue
            checked.add(name)
            calls += sum(is_c_call(name, body, n) for n in range(len(body)))
            wrong, missed, unknown = check(name, body)
            for callee in sorted(unknown):
                failed = True
                print(f"FAIL: {program}: {name} calls {callee}, whose arguments ARGUMENTS doesn't say", file=sys.stderr)
            unreached += missed
            for address, mnemonic, operands, register in wrong:
                failed = True
                print(f"FAIL: {program}: {name}: {address:#x} {mnemonic} {operands}: reads {register} after a call of C",
                      file=sys.stderr)
        if not checked:
            failed = True
            print(f"FAIL: {program}: no function that calls C was found", file=sys.stderr)
        print(f"call reads: {program}: {len(checked)} functions that call C, {calls} calls, {unreached} instructions not reached")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
