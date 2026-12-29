#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""run.py: compares `src/` with arm64 Linux's own headers, and checks that wrong versions are refused.

    ANTT=... CC=aarch64-linux-gnu-gcc run.py [scripts/syscall.tbl of Linux 6.17]

CC is any C compiler for arm64 Linux with the kernel's headers. Nothing is run on arm64: the compiler checks
`_Static_assert`s. Headers older than 6.17 lack the newest calls, which are then listed as not compared. The kernel's
own table, if given, has them all."""
import os, re, shutil, subprocess, sys, tempfile
here = os.path.dirname(os.path.dirname(os.path.realpath(__file__))); linux = os.path.dirname(here); rattle = os.path.realpath(f"{here}/../../..")
ANTT, CC = os.path.realpath(os.environ["ANTT"]), os.environ.get("CC", "cc")

def read(module): return open(f"{here}/src/{module}.antt").read()
numbers = [(int(n), name.rstrip("_")) for n, name in re.findall(r"^  \((\d+), Sysno\.(\w+)\),$", read("Numbers"), re.M)]
missing = [name.rstrip("_") for name in re.findall(r"Sysno\.(\w+)", re.search(r"^only_x86 = \[(.*?)\]", read("Numbers"), re.M | re.S)[1])]
flags = [(name, int(value.replace("_", ""), 16)) for name, value in re.findall(r"^(O_\w+) = (0x[\w]+)$", read("Open"), re.M)]
assert len(numbers) == 284 and len(missing) == 36 and len(flags) == 4, "the tables' form has changed"

def compile_c(text):
    return subprocess.run([CC, "-x", "c", "-fsyntax-only", "-"], input=text, text=True, capture_output=True)

START = "#include <asm/unistd.h>\n#include <asm/fcntl.h>\n#if !defined __aarch64__ || !defined __linux__\n#error not arm64 Linux\n#endif\n"
def asserts(numbers, missing, flags):
    out = START
    for number, name in numbers: out += f'#ifdef __NR_{name}\n_Static_assert(__NR_{name} == {number}, "{name}");\n#endif\n'
    for name in missing: out += f'#ifdef __NR_{name}\n#error {name} is there\n#endif\n'
    for name, value in flags: out += f'_Static_assert({name} == {value}, "{name}");\n'
    return out

def with_headers():
    r = compile_c(asserts(numbers, missing, flags))
    if r.returncode: sys.exit(f"the headers disagree:\n{r.stderr}")
    out = START + "".join(f"#ifndef __NR_{name}\n#pragma message \"lacks {name}.\"\n#endif\n" for _, name in numbers)
    unknown = sorted(set(re.findall(r"lacks (\w+)\.", compile_c(out).stderr)))
    print(f"headers: {len(numbers) - len(unknown)} numbers, {len(missing)} missing calls and {len(flags)} flags agree")
    if unknown: print(f"  not compared, because these headers don't have them: {' '.join(unknown)}")
    # The same comparison has to notice wrong tables.
    swapped = [(number, {"read": "write", "write": "read"}.get(name, name)) for number, name in numbers]
    for what, text in [("read and write swapped", asserts(swapped, missing, flags)), ("x86-64's O_DIRECT", asserts(numbers, missing, [("O_DIRECT", 0x4000)])), ("openat missing", asserts(numbers, ["openat"], flags))]:
        if compile_c(text).returncode == 0: sys.exit(f"the headers don't refuse this: {what}")
        print(f"  refused by the headers: {what}")

def with_table(path):
    # arm64's lines, as `arch/arm64/kernel/Makefile.syscalls` picks them.
    lines = [line.split() for line in open(path)]; abis = {"common", "64", "renameat", "rlimit", "memfd_secret"}
    table = {p[2]: int(p[0]) for p in lines if len(p) > 2 and p[0].isdigit() and p[1] in abis}
    wrong = [name for number, name in numbers if table.get(name) != number] + [name for name in missing if name in table]
    if wrong: sys.exit(f"the kernel's table disagrees: {wrong}")
    print(f"kernel's table: all {len(numbers)} numbers and {len(missing)} missing calls agree")

# A module, a text in it, a wrong one, and the theorem that then fails.
WRONG = [
    ("Numbers", "  (56, Sysno.openat),", "  (57, Sysno.openat),", "has_one_call_each"),
    ("Numbers", "  (56, Sysno.openat),\n", "", "covers_the_model"),
    ("Numbers", "[ Sysno.open_, ", "[ ", "covers_the_model"),
    ("Instead", "  (Sysno.poll, Sysno.ppoll),\n", "", "each_row_has_a_way"),
    ("Instead", "(Sysno.poll, Sysno.ppoll)", "(Sysno.poll, Sysno.select)", "each_row_has_a_way"),
    ("Instead", "(Sysno.poll, Sysno.ppoll)", "(Sysno.poll, Sysno.ptrace)", "each_row_has_a_way"),
    ("Instead", "  (Sysno.poll, Sysno.ppoll),", "  (Sysno.poll, Sysno.ppoll),\n  (Sysno.read, Sysno.readv),", "replaces_only_missing"),
    ("Open", "O_DIRECT = 0x1_0000", "O_DIRECT = 0x4000", "shared_test_allows_direct"),
    ("Open", "not (has_flag flags O_DIRECT)", "not (has_flag flags 0x4000)", "refuses_direct"),
]
def check(at): return subprocess.run([ANTT, "check", at], text=True, capture_output=True)
def trial(wrong):
    with tempfile.TemporaryDirectory() as at:
        copy = f"{at}/logic/linux/arm64"; os.makedirs(os.path.dirname(copy)); shutil.copytree(here, copy)
        for name in "calls", "table": os.symlink(f"{linux}/{name}", f"{at}/logic/linux/{name}")
        os.symlink(f"{rattle}/logic/semantics", f"{at}/logic/semantics"); os.symlink(f"{rattle}/antt", f"{at}/antt")
        if wrong:
            module, old, new, _ = wrong; file = f"{copy}/src/{module}.antt"; text = open(file).read()
            assert text.count(old) == 1, wrong
            open(file, "w").write(text.replace(old, new))
        return check(copy)

def with_checker():
    r = trial(None)
    if r.returncode: sys.exit(r.stdout[-3000:] + r.stderr[-3000:])
    print("antt: accepts the library")
    for wrong in WRONG:
        r = trial(wrong); said = r.stdout + r.stderr
        if r.returncode != 1 or wrong[3] not in said: sys.exit(f"antt doesn't refuse {wrong} at that theorem ({r.returncode}):\n{said[-2000:]}")
        print(f"  refused by antt at {wrong[3]}: {wrong[0]}, {' '.join(wrong[1].split())} -> {' '.join(wrong[2].split()) or 'nothing'}")

with_headers()
if len(sys.argv) > 1: with_table(sys.argv[1])
with_checker()
