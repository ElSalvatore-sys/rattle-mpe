# SPDX-License-Identifier: Apache-2.0
"""Exercise the actual assembler and std, including C-only thread cleanup roots."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "M7-writes"))
from measure import section

root = Path(__file__).resolve().parents[3]
# The functions of each fixture that Quick may leave to the baseline generator: the proved encoder has no words for
# some instruction of each. --require-quick fails on a change either way.
# The compiler gives one reason for all: too large, or an instruction without words.
EXPECTED = {
    # Which instruction it is in each of these nine encoder functions isn't determined.
    "compact": {
        "arm64_encode::imm::bitmask",
        *("assembler::assembler::" + name for name in
          ("address_words", "condition_words", "fill_compact", "fill", "impl-Assembler::branch_to_label",
           "impl-Assembler::refer")),
        "assembler::machine::pair_at", "assembler::machine::relative",
    },
    "atomic": {
        "atomic::replace",   # a swap of 16 bits: arm64/performs has no words for atomic updates of 8 and 16 bits
        "atomic::attempt",   # a compare-exchange of 8 bits: the same
    },
}



def check_words(obj):
    """Each atomic function of atomic.rt has the word of its operation, in the form that the lemmas below are about."""
    code = section(obj.read_bytes())
    assembly = subprocess.check_output(["otool", "-tv", obj], text=True)
    words, name = {}, None
    for line in assembly.splitlines():
        if line.endswith(":"):
            name = line[:-1]
        elif name and re.match(r"[0-9a-f]{16}\s", line):
            at = int(line.split()[0], 16)
            words.setdefault(name, []).append(int.from_bytes(code[at:at+4], "little"))
    # (mask, bits): the size is bits 30 and 31. LDAR and STLR name x16, as do all of these but for their data registers.
    for function, mask, bits in (
        ("publish", 0xFFFFFFE0, 0xC89FFE00),     # STLR of 64 bits
        ("observe", 0xFFFFFFE0, 0xC8DFFE00),     # LDAR of 64 bits
        ("add", 0xFFE0FFE0, 0xB8E00200),         # LDADDAL of 32 bits
        ("sequential", 0xFFE0FFE0, 0xF8E08200),  # SWPAL of 64 bits
        ("replace", 0xFFE0FC00, 0x78E08000),     # SWPALH
        ("attempt", 0xFFE0FC00, 0x08E0FC00),     # CASALB
    ):
        # The baseline generator has a function's body under the label of its thunk.
        body = words.get("atomic::" + function, []) + words.get(f"atomic::{function}.thunk", [])
        found = [word for word in body if word & mask == bits]
        if len(found) != 1:
            raise SystemExit(f"atomic::{function} has {len(found)} words {bits:#010x} under {mask:#010x}, not one")
    for function, body in words.items():
        for i, word in enumerate(body):
            # CASAL of every width: DMB ISHLD is the next word.
            if word & 0x3FE0FC00 == 0x08E0FC00 and body[i+1:i+2] != [0xD50339BF]:
                raise SystemExit(f"a CASAL in {function} isn't followed by DMB ISHLD")
    print("The atomic functions have the words that the lemmas are about", flush=True)


parser = argparse.ArgumentParser()
parser.add_argument("compiler")
parser.add_argument("--atomic", action="store_true")
parser.add_argument("--prove-atomics", action="store_true",
                    help="check the atomic operations' AnTT models")
parser.add_argument("--require-quick", action="store_true", help="fail unless the functions left to the baseline are those of EXPECTED")
parser.add_argument("--native-o3", action="store_true", help="compare whole-program ARM64 O3 with baseline")
parser.add_argument("--keep-encoders", action="store_true",
                    help="preserve five real encoder bodies as calls in a temporary source copy")
args = parser.parse_args()
if args.keep_encoders and not args.native_o3:
    parser.error("--keep-encoders requires --native-o3")
if args.native_o3 and (args.require_quick or args.atomic):
    parser.error("--native-o3 is for the assembler comparison only")
if args.prove_atomics and not args.atomic:
    parser.error("--prove-atomics requires --atomic")
atomic = args.atomic
fixture = Path(__file__).with_name("atomic.crates") if atomic else root / "tools/arm64-port/M7-compact/test.crates"
runtime = root / "compiler/backend/runtime/darwin"
work = Path(tempfile.mkdtemp(prefix="quick-std."))
print(work, flush=True)
subprocess.run([sys.executable, root / "tools/rattle-mac/crates.py", "plan",
                fixture, root / "library", work], check=True)
lines = (work / "rattle.crates").read_text().splitlines()
if args.native_o3:
    sys.path.insert(0, str(root / "tools/arm64-port/M6-native"))
    import assembler
    if args.keep_encoders:
        assembler.keep_encoders(lines, work)
        print("Diagnostic variant with non-inlined encoder calls", flush=True)
roots = [name + "=" + ",".join(rest) for name, *rest in (line.split() for line in lines)]
outputs = []
for mode in ("native" if args.native_o3 else "quick", "baseline"):
    obj = work / (mode + ".o")
    flags = ["--baseline"] if mode == "baseline" else ["--notes"]
    if mode == "native":
        flags.extend(["-O3", "--whole-program"])
    built = subprocess.run([args.compiler, "build", "--unproved", "--threads", "3", "--target", "aarch64-macos",
                    "--crate-name", "atomic" if atomic else "compact", "--output", obj, "--library-crates",
                    "core,os,access,heap,global,alloc,std", *flags, *roots],
                   stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                   env={**os.environ, "RATTLE_NATIVE_TRACE": "1"} if mode == "native" else None)
    (work / (mode + ".log")).write_text(built.stderr)
    if built.returncode:
        sys.stderr.write(built.stderr)
        built.check_returncode()
    if mode == "native":
        selected = re.findall(r"native selection, (\d+) optimized machine functions", built.stderr)
        if len(selected) != 1:
            raise SystemExit("missing native selector report")
        print(selected[0], "native replacements", flush=True)
        names = assembler.diagnostics(built.stderr, int(selected[0]))
        if args.keep_encoders:
            assembler.check_encoders(obj, names, work, runtime)
    if mode == "quick":
        marker = " is left to the baseline generator ("
        counts = Counter(line.split(marker, 1)[1].removesuffix(")")
                         for line in built.stderr.splitlines() if marker in line)
        left = set(re.findall(r"`([^`]+)`" + re.escape(marker), built.stderr))
        print(sum(counts.values()), "fallback notes")
        for reason, count in counts.most_common():
            print(f"  {count:4d}  {reason}")
    subprocess.run(["cc", "-arch", "arm64", obj, runtime / "shim.c", runtime / "threads.c",
                    "-o", work / mode], check=True)
    result = subprocess.run([work / mode], check=True, timeout=30, capture_output=True)
    outputs.append((result.stdout, result.stderr))
    size = len(section((work / mode).read_bytes()))
    print(mode, len(roots), "crates passed,", size, "__text bytes", flush=True)
if outputs[0] != outputs[1]:
    raise SystemExit("program output differs")

if atomic:
    check_words(work / "quick.o")

    if args.prove_atomics:
        # The models and their wrong variants. The words of the object are checked above, against the forms that these
        # lemmas of compiler/backend/arm64 are about, for one thread:
        #   Quick's own words (LDAR, STLR, LDADDAL, SWPAL): `sync_words` in performs/specs/Forms/Syncing.antt, proved in
        #     performs/lemmas/Updating.antt (`adds_it`, `swaps_it`), and to other threads in performs/lemmas/Ordered.antt
        #   the words of the functions left to the baseline generator (SWPALH; CASALB and its DMB ISHLD): `makes_access`
        #     in theory/lemmas/Atomic.antt, `are_words` in theory/lemmas/Follows.antt, `is_ordered` in
        #     theorems/lemmas/Ordering.antt, each for every width
        # A compare-exchange of 32 or 64 bits is in performs/lemmas/Exchanging.antt (`exchanges_word`). A --dev program
        # without threads is covered by `mac_quick_program_follows` (build/mac/followed/lemmas/Quick.antt); its thread
        # runs, as of this fixture, aren't yet: tools/arm64-port/M7/UNCHECKED.md.
        for suite in ("M7-fetch-add", "M7-rmw-sync", "M7-arm-events"):
            subprocess.run([sys.executable, "-B", root / "tools/arm64-port" / suite / "check.py"], check=True)

expected = EXPECTED["atomic" if atomic else "compact"]
if args.require_quick and (left != expected or sum(counts.values()) != len(left)):
    raise SystemExit(f"left to the baseline generator: also {sorted(left - expected)}, no longer {sorted(expected - left)}")
