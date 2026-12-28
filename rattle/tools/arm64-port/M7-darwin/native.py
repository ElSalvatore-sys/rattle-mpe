# SPDX-License-Identifier: Apache-2.0
"""Check the routines through which a built program calls macOS's functions by name, then exercise their ABI.

They are what `by_name` of `runtime/src/macos_arm64/syscalls.rt` writes. Each one in the object is compared in full with
40 words that are written out by hand below and assembled by clang, and its three calls must be the function's, `__error`
and `OSAtomicAdd32`. With `--prove`, AnTT compares the words that have a proof with the proof's. `NEEDED` are the calls
that the program makes: one that has no routine here fails, as does a routine that nothing branches to or a branch to
one of these functions from anywhere else."""
from pathlib import Path
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "M7-writes"))
from measure import section

# What `tests/rattle-mac/darwin/main.rt` has the program ask of macOS, by the names of `runtime/src/macos_arm64/named.rt`.
NEEDED = ["read", "write", "openat", "close", "unlinkat", "socket", "bind", "listen", "accept", "connect", "getsockname"]

rattle = here.parents[2]
runtime = rattle / "compiler/backend/runtime"
obj = Path(sys.argv[1])
code = section(obj.read_bytes())
table = {name: (function, answer) for name, function, answer in re.findall(
    r'\("(\w+)", "([\w$]+)", Answer::(\w+)\)', (runtime / "src/macos_arm64/named.rt").read_text())}
table["exit"] = "_exit", "Int"
symbols = subprocess.check_output(["nm", obj], text=True)
# The Mach-O writer's symbol_prefix puts "runtime." before a routine that starts with l, such as lseek.
addresses = {name: int(addr, 16) for addr, name in
             re.findall(r"^(\w+) [tT] (?:runtime\.)?(\w+)$", symbols, re.M)}
reloc = subprocess.check_output(["otool", "-rv", obj], text=True)
branches = {int(a, 16): symbol for a, symbol in re.findall(
    r"^([0-9a-f]+)\s+True\s+long\s+True\s+BR26\s+False\s+(\S+)$", reloc, re.M)}

# Written by hand from the routine's description, and not read from the runtime.
KEEP = ["mov x19,x4", "mov x20,x3", "mov x23,x5", "mov x24,x12", "mov x25,x13", "mov x26,x14", "mov x27,x15"]
BACK = ["mov x4,x19", "mov x3,x20", "mov x5,x23", "mov x12,x24", "mov x13,x25", "mov x14,x26", "mov x15,x27",
        "ldr x16,[x4],#8", "ret x16"]
ARGUMENTS = ["mov x3,x1", "mov x0,x7", "mov x1,x6", "mov x4,x8", "mov x5,x9"]
TEST = {"Int": "add w17,w0,#1", "Long": "add x17,x0,#1", "Unsigned": "movz x17,#1", "Zero": "add w17,w0,#0"}
RESULT = {"Int": "sxtw x0,w0", "Long": "mov x0,x0", "Unsigned": "ubfm x0,x0,#0,#31", "Zero": "sxtw x0,w0"}
BL = ".long 0x94000000"
CALLS = (12, 25, 28)


def routine(answer, label):
    return (KEEP + ARGUMENTS + [BL, TEST[answer], f"cbz x17,{label}", RESULT[answer]] + BACK
            + [f"{label}:", BL, "mov x1,x0", "movz x0,#0", BL, "ubfm x0,x0,#0,#31", "sub x0,xzr,x0"] + BACK)


def body(source, name):
    """What the function `name` of pushed.rt does, up to its closing brace."""
    found = re.findall(rf"^(?:pub )?fn {name}\(.*?^\{{\n(.*?)^\}}", source, re.M | re.S)
    if len(found) != 1:
        raise ValueError(f"pushed.rt has {len(found)} functions {name}")
    return found[0]


def proved_words():
    """The words that keep and put back what a call must not lose, as terms of the proof, and a function for the term of
    one word. Which words there are and in which order is read from pushed.rt. A word's value is what `runtime/words`
    ensures of the function that makes it, for every argument."""
    pushed = (runtime / "src/macos_arm64/pushed.rt").read_text()
    values = {"FP": 29, "LR": 30, "SP": 31}
    for name, value in re.findall(r"^(?:pub )?const (\w+): \w+ = ([-+\w ]+);", pushed, re.M):
        try:
            values[name] = eval(value, {"__builtins__": {}}, values)
        except NameError:
            pass  # one that isn't a number of this file, and that these routines can't use
    ensured = {}
    for file in ("pairs.rt", "others.rt"):
        source = (runtime / "words/src" / file).read_text()
        for name, given, value in re.findall(
                r"^pub fn (\w+)\(([^)]*)\) -> Word\n(?:    requires .*\n)*    ensures \{ result ≡ (.*) \}\n\{", source, re.M):
            ensured[name] = re.findall(r"(\w+): (\w+)", given), value

    # A word without arguments is a constant.
    constants = {name: str(int(bits, 16)) for name, bits in re.findall(
        r"^pub const (\w+): Word = Word \{ bits: (0x[0-9A-F_]+) \};", (runtime / "words/src/others.rt").read_text(), re.M)}

    def term(name, given=None):
        if given is None:
            return constants[name]
        parameters, value = ensured[name]
        numbers = [eval(it, {"__builtins__": {}}, values) for it in given.split(",")]
        if len(numbers) != len(parameters):
            raise ValueError(f"{name} takes {len(parameters)} arguments")
        for (parameter, kind), number in zip(parameters, numbers):
            shown = str(number)
            if kind == "i64":
                shown = f"(pos {number})" if number >= 0 else f"(negsuc {-number - 1})"
            value = re.sub(rf"\b{parameter}\b", shown, value)
        return value

    def words(name):
        found = []
        for line in body(pushed, name).splitlines():
            line = line.strip()
            put = re.fullmatch(r"w\.put\(runtime_words::(\w+)\((.*)\)\);", line)
            if put:
                found.append(term(*put.groups()))
            elif constant := re.fullmatch(r"w\.put\(runtime_words::(\w+)\);", line):
                found.append(constants[constant[1]])
            elif line == "put_return(w);":
                found += words("put_return")
            elif line and not line.startswith("//"):
                raise ValueError(f"{name} in pushed.rt has a line that isn't understood: {line}")
        return found

    return words("keep"), words("put_back"), term


def prove(tmp):
    """Asks AnTT whether the words but the three calls and the `CBZ`, which the writer of the routine works out, are the
    proof's. The calls are held to their relocations below, and the `CBZ` to clang's."""
    kept, back, term = proved_words()
    arguments = [term("mov_reg", it) for it in ("3, 1", "0, 7", "1, 6", "4, 8", "5, 9")]
    test = {"Int": lambda: term("ADD_W17_W0_1"), "Long": lambda: term("add_imm", "17, 0, 1"),
            "Unsigned": lambda: term("movz", "17, 1, 0"), "Zero": lambda: term("ADD_W17_W0_0")}
    result = {"Int": lambda: term("SXTW_X0"), "Long": lambda: term("mov_reg", "0, 0"),
              "Unsigned": lambda: term("UXTW_X0"), "Zero": lambda: term("SXTW_X0")}
    reading = [term("mov_reg", "1, 0"), term("movz", "0, 0, 0")]
    adding = [term("UXTW_X0"), term("sub_reg", "0, 31, 0")]
    mounts = {"std": rattle.parent / "antt/lib", "native": rattle.parent / "antt/lib/native",
              "RattleIntegers": rattle / "logic/semantics/integers", "Rattle.runtime_words": tmp / "words"}
    mounts = {name: str(path.resolve()) for name, path in mounts.items()}
    project = lambda name, mounts: json.dumps({"name": name, "mounts": mounts, "native-extensions": ["nat", "char", "string"]})
    src = tmp / "src"
    src.mkdir()
    (tmp / "antt-project.json").write_text(project("A64DarwinWords", mounts))
    # The proof's own files, as a library of their own.
    (tmp / "words/src/specs").mkdir(parents=True)
    for file in ("Pairs.antt", "Others.antt"):
        shutil.copy(runtime / "words/specs" / file, tmp / "words/src/specs")
    (tmp / "words/src/Lib.antt").write_text("pub mod specs\n")
    (tmp / "words/src/specs.antt").write_text("pub mod Others\npub mod Pairs\n")
    (tmp / "words/antt-project.json").write_text(project("RuntimeWords", {**mounts, "Rattle.runtime_words": "."}))
    text = """from Prim.Native.Nat use ◌+◌, ◌*◌, ◌/◌, ◌^◌
from RattleIntegers.Integer use negsuc, pos
from std.List use [], ◌∷◌
from std.Path use refl, ◌≡◌
use Rattle.runtime_words.specs.Others as forms
use Rattle.runtime_words.specs.Pairs as pairs
"""
    for i, (name, words, answer) in enumerate(wrappers):
        expected = (kept + arguments + [test[answer](), result[answer]()] + back + reading + adding + back)
        actual = [word for at, word in enumerate(words) if at not in (*CALLS, 14)]
        if len(expected) != len(actual):
            raise ValueError(f"{name}: the proof has another number of words")
        text += f"""
-- {name}
pub actual-{i} : [ {", ".join(expected)} ] ≡ [ {", ".join(map(str, actual))} ]
actual-{i} = refl
"""
    (src / "Lib.antt").write_text(text)
    subprocess.run([os.environ["ANTT"], "check", "-j", "1", "--no-cache", src], check=True)
    print(f"The {len(wrappers)} routines have the proof's words")


# The routines that are in the object. Its own branches are within it, so a function of macOS's is reached only by a
# relocation.
reference = []
actual = bytearray()
wrappers = []
claimed = set()
for name, (function, answer) in table.items():
    if name not in addresses:
        continue
    start = addresses[name]
    for word, wanted in zip(CALLS, (function, "__error", "OSAtomicAdd32")):
        found = branches.get(start + 4 * word)
        if found != "_" + wanted:
            raise ValueError(f"{name}: the call at its word {word} is {found}, not _{wanted}")
        claimed.add(start + 4 * word)
    words = list(struct.unpack_from("<40I", code, start))
    if any(words[at] != 0x94000000 for at in CALLS):
        raise ValueError(f"{name}: a call isn't a BL that the linker fills in")
    reference += routine(answer, f"Lfailed{len(wrappers)}")
    actual.extend(code[start:start + 160])
    wrappers.append((name, words, answer))

present = {name for name, _, _ in wrappers}
if missing := [name for name in NEEDED if name not in present]:
    raise ValueError(f"the program has no routine for: {', '.join(missing)}")
targets = set()
for at, (word,) in enumerate(struct.iter_unpack("<I", code[:len(code) // 4 * 4])):
    if word & 0x7C000000 == 0x14000000:  # B or BL
        offset = word & 0x3FFFFFF
        targets.add(4 * at + 4 * (offset - (offset >> 25 << 26)))
for name in NEEDED:
    # Within the object, the writer may have filled the branch in, or left it to the linker by the routine's name.
    if addresses[name] not in targets and not any(s in (name, "_" + name, "runtime." + name) for s in branches.values()):
        raise ValueError(f"{name}: nothing branches to its routine")
# The start and the runtime's own routines call some of these themselves, by their own words.
own = set()
for file, lists in (("begin.rt", ("LIBRARY", "IMPORTS")), ("pushed.rt", ("LIBRARY",))):
    source = (runtime / "src/macos_arm64" / file).read_text()
    for name in lists:
        listed, = re.findall(rf"^pub const {name}: \[&str; \d+\] = \[(.*?)\];", source, re.M | re.S)
        own |= set(re.findall(r'"([\w$]+)"', listed))
ours = {"_" + function for function, _ in table.values() if function not in own}
for at, symbol in sorted(branches.items()):
    if symbol in ours and at not in claimed:
        raise ValueError(f"a call of {symbol} at {at:#x} is in no routine that was checked")

with tempfile.TemporaryDirectory() as tmp:
    if "--prove" in sys.argv[2:]:
        prove(Path(tmp))
    target = Path(tmp) / "check.o"
    subprocess.run(["clang", "-arch", "arm64", "-x", "assembler", "-c", "-", "-o", target],
                   input=".text\n" + "\n".join(reference) + "\n", text=True, check=True)
    if section(target.read_bytes()) != actual:
        raise ValueError("native routine bytes differ from clang")
    print(f"Matched {len(wrappers)} routines that call macOS by name, and their relocations")

    # Replay the checked words, with each unresolved BL going to a hostile stand-in. x4 is the encoder's stack, apart
    # from sp. Each routine runs once where its function succeeds and, if it can fail, once where it doesn't.
    ADDRESS = lambda reg, label: [f"adrp {reg},{label}@PAGE", f"add {reg},{reg},{label}@PAGEOFF"]
    number = lambda reg, value: [f"movz {reg},#{value & 0xFFFF}"] + [
        f"movk {reg},#{value >> shift & 0xFFFF},lsl #{shift}" for shift in (16, 32, 48)]
    seed = lambda i: number(f"x{i}", 0x5A5A0000_00000000 + i + 11)
    same = lambda i, value: number("x16", value) + [f"cmp x{i},x16", "b.ne Lfail"]
    spoil = [line for i in (*range(1, 16), 17) for line in number(f"x{i}", 0xDEAD0000_00000000 + i)]
    spoil += [f"movi v{i}.16b,#0" for i in (*range(8), *range(16, 32))]
    kept = (3, 5, 12, 13, 14, 15)
    asm = [".text", ".globl _main", "_main:", "stp x29,x30,[sp,#-96]!"]
    asm += [f"stp x{i},x{i + 1},[sp,#{16 + 8 * (i - 19)}]" for i in range(19, 29, 2)]
    asm += ["mov x29,sp", "sub sp,sp,#1024"]
    called = []
    for i, (name, words, answer) in enumerate(wrappers):
        returned = 0x5A5A0000_00000007 if answer in ("Int", "Zero") else 0x1_00000007
        expected = {"Int": 7, "Zero": 7, "Long": 0x1_00000007, "Unsigned": 7}[answer]
        refused = {"Int": 0x5A5A0000_FFFFFFFF, "Long": 0xFFFFFFFF_FFFFFFFF, "Zero": 0x5A5A0000_00000000}
        runs = [(returned, expected)]
        if answer != "Unsigned":
            runs.append((refused[answer], (-13) & 0xFFFFFFFF_FFFFFFFF))
        for way, (gives, wanted) in enumerate(runs):
            asm += ["add x4,sp,#768"] + [line for r in (1, 2, 6, 7, 8, 9, *kept) for line in seed(r)]
            asm += number("x16", gives) + ADDRESS("x17", "Lgives") + ["str x16,[x17]"]
            asm += [f"adr x16,Lback{i}_{way}", "str x16,[x4,#-8]!", f"b Lwrap{i}", f"Lback{i}_{way}:"]
            asm += same(0, wanted) + ["add x16,sp,#768", "cmp x4,x16", "b.ne Lfail"]
            asm += [line for r in kept for line in same(r, 0x5A5A0000_00000000 + r + 11)]
            asm += ["add x16,sp,#1024", "cmp x16,x29", "b.ne Lfail"]
        labels = {CALLS[0]: f"Lfunction{i}", CALLS[1]: "Lerror", CALLS[2]: "Ladd"}
        called.append(f"Lwrap{i}:")
        called += [f"bl {labels[j]}" if j in labels else f".long {w}" for j, w in enumerate(words)]
        # MIR's arguments are in x7, x6, x2, x1, x8 and x9, and go to C's x0 to x5.
        called.append(f"Lfunction{i}:")
        for to, source in enumerate((7, 6, 2, 1, 8, 9)):
            called += same(to, 0x5A5A0000_00000000 + source + 11)
        called += ["mov x16,sp", "tst x16,#15", "b.ne Lfail"] + spoil + ADDRESS("x16", "Lgives") + ["ldr x0,[x16]", "ret"]
    asm += ["mov w0,#0", "b Lend", "Lfail:", "mov w0,#1", "Lend:", "mov sp,x29"]
    asm += [f"ldp x{i},x{i + 1},[sp,#{16 + 8 * (i - 19)}]" for i in range(19, 29, 2)]
    asm += ["ldp x29,x30,[sp],#96", "ret"]
    called += ["Lerror:"] + spoil + ADDRESS("x0", "Lerrno") + ["ret"]
    called += ["Ladd:", "cbnz w0,Lfail"] + ADDRESS("x16", "Lerrno") + ["cmp x1,x16", "b.ne Lfail"] + spoil
    called += ADDRESS("x16", "Lerrno") + ["ldr w0,[x16]", "ret"]
    data = [".data", ".p2align 3", "Lgives:", ".quad 0", "Lerrno:", ".long 13"]
    exe = Path(tmp) / "abi"
    subprocess.run(["clang", "-arch", "arm64", "-x", "assembler", "-", "-o", exe],
                   input="\n".join(asm + called + data) + "\n", text=True, check=True)
    subprocess.run([exe], timeout=10, check=True)
    print("Gave each function its six arguments, returned its result or minus its error, and kept x3-x5, x12-x15 and SP")
