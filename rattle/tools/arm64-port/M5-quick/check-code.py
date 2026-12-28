# SPDX-License-Identifier: Apache-2.0
"""Check in check.sh's Quick objects that each leaf has the proved encoder's code, and which functions it leaves out.

The fixtures exit 42 with the baseline generator too, so the exit status doesn't show which code ran. The compiler
names each function that Quick leaves to the baseline generator (--notes, in TEST-quick.notes). EXPECTED below is
the exact set of those: the proved encoder has no words for some instructions, and a change either way fails here."""
from pathlib import Path
import re
import subprocess
import sys

work = Path(sys.argv[1])

# The compiler gives one reason for all of them: too large, or an instruction without words. What is said of each
# here is the construct in its source that arm64/performs/README.md lists as refused, where there is one; no run has
# shown which instruction it is.
EXPECTED = {
    "wide": {
        "negative32",        # signed `/` and `%` of i32: `idiv`
        "signed_division",   # signed `/` and `%` of i64: `idiv`
        "signed_product",    # `overflowing_mul` of i64: a multiplication of the other forms
    },
    "vectors": {"main"},     # not determined
    "scalar-test": {
        "equal",             # `==` of two f64 as a bool: not determined
        "less",              # `<` of two f64 as a bool: not determined
        "main",              # not determined
    },
    "table": set(), "calls": set(), "memory": set(), "constant": set(), "compare": set(), "narrow": set(),
    "words": {"negative"},   # `>> 3` of i32: not determined
    "counts": {
        "ones",              # `count_ones` of u64: not determined
        "small",             # `count_ones` of u32: not determined
    },
}

def require(ok, message):
    if not ok:
        raise SystemExit(message)


def functions(test):
    assembly = subprocess.check_output(["otool", "-tv", work / f"{test}-quick.o"], text=True)
    found, name = {}, None
    for line in assembly.splitlines():
        if line.endswith(":"):
            name = line[:-1]
            # A function of the baseline generator has its label twice: before its marker and before its code.
            found.setdefault(name, [])
        elif name and re.match(r"[0-9a-f]{16}\s", line):
            found[name].append(" ".join(line.split()[1:]))
    return found


objects = {test: functions(test) for test in EXPECTED}
for test, expected in EXPECTED.items():
    notes = (work / f"{test}-quick.notes").read_text()
    left = {name.removeprefix("app::")
            for name in re.findall(r"^note: `([^`]+)` is left to the baseline generator", notes, re.M)}
    require(left == expected, f"{test}: left to the baseline generator: {sorted(left)}, expected {sorted(expected)}")


def leaf(test, name, *patterns):
    """app::name of the test is Quick code without a frame and holds each pattern."""
    code = objects[test].get("app::" + name)
    require(code, f"missing {name}")
    body = "\n".join(code) + "\n"
    require("ret x16" in body and "stp x29" not in body,
            f"{name} did not use the expected Quick leaf lowering")
    for pattern in patterns:
        require(re.search(pattern, body, re.M), f"unexpected Quick code for {name}: no {pattern!r}")
    return code


# A constant leaf is the value and the return.
require(objects["constant"]["app::main"][:3] == ["mov x0, #0x2a", "ldr x16, [x4], #0x8", "ret x16"],
        "unexpected quick entry sequence")

for name, op in (("combine", "eor"), ("mix", "orr"), ("product", "smull"), ("signed", "sxtb"),
                 ("shifts", "extr"), ("times", "mul"), ("rotate", "ror")):
    leaf("words", name, rf"^{op} ")
for name in ("less", "below"):
    for kind, cond in (("i", "lt"), ("u", "lo")):
        for bits in (8, 16):
            leaf("words", f"{name}_{kind}{bits}", rf"^cset x\d+, {cond}$")
for name, op in (("left", "lsl"), ("right", "lsr"), ("signed_right", "asr")):
    for width in (32, 64):
        leaf("words", f"{name}{width}", rf"^{op} [wx]\d+, [wx]\d+, [wx]\d+$")

# Memory: each access, the scaled ones and the branches.
for name, suffix, register in (("byte", "b", "w"), ("half", "h", "w"), ("word", "", "w"), ("wide", "", "x")):
    leaf("memory", name, rf"^ldur{suffix} {register}\d+,")
    leaf("memory", "put_" + name, rf"^stur{suffix} {register}\d+,")
for name, pattern in (
    ("literal_u8", r"^sturb w17, \[x16\]"),
    ("literal_u16", r"^strh w\d+, \[x\d+, x\d+, lsl #1\]"),
    ("literal_u32", r"^stur w17, \[x16\]"),
    ("literal_u64", r"^stur x17, \[x16\]"),
    ("pick", r"^ldr x\d+, \[x\d+, x\d+, lsl #3\]"),
    ("put_index", r"^str x\d+, \[x\d+, x\d+, lsl #3\]"),
    ("signed_less", r"^cset x\d+, lt$"),
    ("lower", r"^cset x\d+, ls$"),
    ("branch", r"^b\.(ls|hi) "),
):
    leaf("memory", name, pattern)
loop = leaf("memory", "loop_sum", r"^b\.ne ")
target = next(int(op.split()[1], 16) for op in loop if op.startswith("b.ne "))
# The loop's body begins before its branch back, so the target lies inside the function.
start = subprocess.check_output(["otool", "-tv", work / "memory-quick.o"], text=True)
start = int(re.search(r"^app::loop_sum:\n([0-9a-f]+)", start, re.M)[1], 16)
branch = start + 4 * next(i for i, op in enumerate(loop) if op.startswith("b.ne "))
require(start <= target < branch, "missing loop back edge")
# A value in the frame as a comparison's operand.
slots = "\n".join(objects["memory"]["app::compare_slots"])
require(re.search(r"^ldur x0, \[x4, #0x[0-9a-f]+\]\ncmp x0, x\d+$", slots, re.M),
        "missing Quick comparison with a spill slot")

# A constant in a comparison.
for name, pattern in (
    ("u8_2", r"^cmp w17, w16, lsl #24$"),
    ("i16_3", r"^cmp w\d+, w16$"),
    ("u32_1", r"^cmp w\d+, #0x1$"),
    ("i32_7", r"^cmp w\d+, w16$"),
    ("u64_5", r"^cmp x\d+, x16$"),
    ("i64_7", r"^mov x16, #-0x1\ncmp x\d+, x16$"),
):
    leaf("compare", name, pattern)

# A 32-bit operation writes a W register, which clears the high half by itself.
for name, op in (("add", "adds"), ("sub", "subs"), ("and", "and"), ("or", "orr"), ("xor", "eor"),
                 ("mul", "smull"), ("more", "adds"), ("less", "subs"), ("mask", "and"), ("low", "and"),
                 ("flip", "eor")):
    leaf("narrow", name, rf"^{op} (w\d+|x16), ")

for name, patterns in {
    "exchange": [r"^ldur d\d+, \[x16\]", r"^stur d\d+, \[x16\]"],
    "convert": [r"^scvtf d"],
    "as_int": [r"^fcvtzs x", r"^fcmp d"],
    "fused": [r"^fmadd s"],
    "single": [r"^fmul s", r"^fadd s"],
    "double": [r"^fsub d", r"^fdiv d"],
    "truncate": [r"^fcvt s"],
    "extend": [r"^fcvt d"],
    "negative_zero": [r"^fmul d"],
    "bits": [r"^fmov x"],
}.items():
    leaf("scalar-test", name, *patterns)

leaf("wide", "unsigned_product", r"^umulh x16, x0, x7\nmul x0, x0, x7$")
leaf("wide", "long_division", r"^adcs ", r"^ccmp ")
leaf("wide", "plus", r"^adcs ")
leaf("wide", "division32", r"^udiv x", r"^msub x")
# Division of signed_division and the others left out above is the baseline's.
division = "\n".join(objects["wide"]["app::unsigned_division"])
require(re.search(r"^udiv x16, x0, x11\nmsub x2, x16, x11, x0$", division, re.M),
        "unexpected ARM64 Quick sequence in unsigned_division")

for name, patterns in {
    "leading": (r"^clz w",),
    "trailing": (r"^rbit x", r"^clz x"),
    "reverse": (r"^rev x",),
    "reverse32": (r"^rev w",),
    "pause": (r"^yield",),
}.items():
    leaf("counts", name, *patterns)

require(re.search(r"^br x0\n(b 0x\w+\n){8}", "\n".join(objects["table"]["app::choose"]) + "\n", re.M),
        "missing scaled ARM64 jump table")
print("Quick leaf code and the functions left to the baseline generator are as expected")
