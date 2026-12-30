#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""generate.py: writes src/*.antt from recording.json, and untouched.md, the instruction forms that no case runs.

recording.json is a64check/sample.json of ethaenall/a64-crosscheck (Apache-2.0, commit eb83877), by Ethan, unchanged:
32 functions, each with the words of its code and 32 inputs x, y and NZCV, and what an Apple processor left in x0, x1
and NZCV. For each case the generated file states that our model, run from those words, ends there, after as many
instructions as the function has on that path, with sp, x29 and x30 as before. `antt check .` in this folder computes
it.

Only x0, x1 and NZCV were recorded from a processor. That sp, x29 and x30 come back, that the RET goes where x30 said
and how many instructions run are not recorded: the values here are ours, `steps_of` below working the count out from
the function's letters, after their a64check/spec.py, whose letters and words it takes. The computations use AnTT's
native numbers (`nat`), which are trusted. This is a test of the model on 1,024 inputs, not a proof about it."""
import json
import os
import re

HERE = os.path.dirname(os.path.realpath(__file__))
MASK, SIGN = 2**64 - 1, 2**63
N, Z, C, V = 8, 4, 2, 1
CODE, STACK, FRAME, LINK = 0x10000, 0x800000, 0x1111111111111110, 0x2222222222222220

# The words of the recording, what our decoder has to make of each, and its form's name in the list of forms.
WORDS = {
    0x54000040: ("Arm64.Decode.branch_if 0 2", "branch_if"),
    0x54000042: ("Arm64.Decode.branch_if 2 2", "branch_if"),
    0x5400004B: ("Arm64.Decode.branch_if 11 2", "branch_if"),
    0x8B000800: ("Arm64.Decode.richer (Arm64.Richer.sum true false false Arm64.Richer.lsl 2 0 0 0)", "Richer.sum"),
    0x8B010000: ("Arm64.Decode.sum Arm64.Decode.add 0 0 1", "sum add"),
    0x910003FD: ("Arm64.Decode.add_stack 29 31 0", "add_stack"),
    0x91000400: ("Arm64.Decode.richer (Arm64.Richer.sum_constant true false false 1 0 0)", "Richer.sum_constant"),
    0x94000004: ("Arm64.Decode.richer (Arm64.Richer.call 4)", "Richer.call"),
    0xA8C17BFD: ("Arm64.Decode.richer (Arm64.Richer.pair true (Arm64.Richer.after_moving 31 16) 29 30)", "Richer.pair"),
    0xA9BF7BFD: ("Arm64.Decode.richer (Arm64.Richer.pair false (Arm64.Richer.before_moving 31 18446744073709551600) 29 30)", "Richer.pair"),
    0xAB010000: ("Arm64.Decode.sum Arm64.Decode.adds 0 0 1", "sum adds"),
    0xB4000040: ("Arm64.Decode.richer (Arm64.Richer.branch_zero true 2 0)", "Richer.branch_zero"),
    0xCA003400: ("Arm64.Decode.richer (Arm64.Richer.bitwise true Arm64.Richer.Bitwise.eor false Arm64.Richer.lsl 13 0 0 0)", "Richer.bitwise"),
    0xCA010000: ("Arm64.Decode.logic Arm64.Decode.eor 0 0 1", "logic eor"),
    0xCB010000: ("Arm64.Decode.sum Arm64.Decode.sub 0 0 1", "sum sub"),
    0xCB011C00: ("Arm64.Decode.richer (Arm64.Richer.sum true true false Arm64.Richer.lsl 7 0 0 1)", "Richer.sum"),
    0xD1000400: ("Arm64.Decode.sub_immediate 0 0 1", "sub_immediate"),
    0xD65F03C0: ("Arm64.Decode.richer (Arm64.Richer.return 30)", "Richer.return"),
    0xEA010000: ("Arm64.Decode.logic Arm64.Decode.ands 0 0 1", "logic ands"),
    0xEB010000: ("Arm64.Decode.sum Arm64.Decode.subs 0 0 1", "sum subs"),
    0xEB01001F: ("Arm64.Decode.sum Arm64.Decode.subs 31 0 1", "sum subs"),
}


def signed(value):
    return value - 2**64 if value & SIGN else value


def nz(value):
    return N if value & SIGN else Z if value == 0 else 0


def steps_of(program, x, y, flags):
    """(x0, NZCV, instructions run) of one function: each letter is one instruction and the RET is one more; a
    conditional skip adds one where it isn't taken, and a call five (STP, MOV, BL, ADD, LDP and RET are six)."""
    steps, frames = len(program) + 1, 0
    for letter in program:
        if letter == "a":
            x += y
        elif letter == "s":
            x -= y
        elif letter == "x":
            x ^= y
        elif letter == "f":
            x ^= x << 13
        elif letter == "t":
            x += x << 2
        elif letter == "m":
            x -= y << 7
        elif letter in "pqv":
            wide = x + y if letter == "p" else x - y
            exact = signed(x) + signed(y) if letter == "p" else signed(x) - signed(y)
            result = wide & MASK
            carry = wide > MASK if letter == "p" else x >= y
            flags = nz(result) | (C if carry else 0) | (V if not -SIGN <= exact < SIGN else 0)
            if letter != "v":
                x = result
        elif letter == "k":
            x &= y
            flags = nz(x)
        elif letter == "e" and not flags & Z:
            x, steps = x + 1, steps + 1
        elif letter == "l" and bool(flags & N) == bool(flags & V):
            x, steps = x - 1, steps + 1
        elif letter == "b" and not flags & C:
            x, steps = x ^ y, steps + 1
        elif letter == "z" and x != 0:
            x, steps = x + y, steps + 1
        elif letter == "c":
            frames, steps = frames + 1, steps + 5
        x &= MASK
    return (x + frames * y) & MASK, flags, steps


NAMES = """start_of runs_to after step lost code decode decode_more decode_richer logical_constant repeated load
  stored zeros_above reversed reversed_bits reversed_bytes load_bytes richer_stored richer_zeros gathered flag words"""

RUN = f"""-- SPDX-License-Identifier: Apache-2.0
-- Written by generate.py. Do not edit.

-- A function of the recording, run by our model: its words are the memory at {CODE}, x30 holds an address outside it,
-- and `after` runs that many instructions. A word the model doesn't know, or an access it doesn't allow, leaves the
-- program counter at 1, where nothing is, so it can't end well by luck.

from Arm64.Decode use decode, decode_more
from Arm64.Execute use Machine, execute, load, reversed, runs, stored, zeros_above
from Arm64.Richer use decode_richer, logical_constant, repeated
from Arm64.RicherRuns use gathered, load_bytes, reversed_bits, reversed_bytes, stored as richer_stored, zeros_above as richer_zeros
from Arm64.State use Registers, with_pc
from Prim.Native.Nat use suc, zero, ℕ, ◌%◌, ◌*◌, ◌+◌, ◌-◌, ◌/◌, ◌^◌
from native.Bool use eqb, leb, ltb
from native.List use get_or, length
from std.Bool use Bool, cond, false, true, ◌&&◌
from std.List use List, [], ◌∷◌
from std.Option use none, some

unfoldable pub code : List ℕ → (address : ℕ) → ℕ
code words a =
    cond (leb {CODE} a && ltb a ({CODE} + 4 * length words))
      (get_or words ((a - {CODE}) / 4) 0 / 256 ^ ((a - {CODE}) % 4) % 256) 0

unfoldable pub lost : Machine → Machine
lost m = record {{ registers = with_pc 1 m.registers; bytes = m.bytes }}

unfoldable pub step : Machine → Machine
step m = elim (decode (load 4 m.registers.pc m.bytes)) [
  | none ↦ lost m
  | some i ↦ cond (runs i m.registers) (execute i m) (lost m)
]

unfoldable pub after : (steps : ℕ) → Machine → Machine
after zero m = m
after (suc steps) m = after steps (step m)

unfoldable pub start_of : (words : List ℕ) (x y : ℕ) (n z c v : Bool) → Machine
start_of words x y n z c v = record {{
  registers = record {{
    x = λ i. cond (eqb i 0) x (cond (eqb i 1) y (cond (eqb i 29) {FRAME} (cond (eqb i 30) {LINK} 0)));
    sp = {STACK}; pc = {CODE}; n = n; z = z; c = c; v = v; q = λ _. 0 }};
  bytes = code words;
}}

unfoldable pub flag : Bool → ℕ
flag b = cond b 1 0

unfoldable pub runs_to : Machine → (x0 x1 nzcv : ℕ) → Bool
runs_to m x0 x1 nzcv = let r = m.registers in
  eqb (r.x 0) x0 && eqb (r.x 1) x1 && eqb (flag r.n * 8 + flag r.z * 4 + flag r.c * 2 + flag r.v) nzcv
  && eqb r.sp {STACK} && eqb (r.x 29) {FRAME} && eqb (r.x 30) {LINK} && eqb r.pc {LINK}
"""


def forms():
    """Every form of instruction that our decoder gives: the constructors of Instr and Richer, those of the small
    types of operations counted one by one."""
    found = []
    for file, name, prefix in (("Decode.antt", "Instr", ""), ("Richer.antt", "Richer", "Richer.")):
        text = open(f"{HERE}/../../compiler/backend/arm64/model/src/{file}").read()
        kinds = {kind: body.split() for kind, body in
                 re.findall(r"pub data (\w+) : Type 0 where\n  ([\w ]+) : \1\n", text)}
        body = text.split(f"pub data {name} : Type 0 where\n", 1)[1]
        for line in body.split("\n"):
            if line and not line.startswith(" "):
                break
            match = re.match(r"  ([a-z_0-9 ]+) : (.*)", line)
            if not match or line.startswith("  --") or match[1] == "richer":
                continue
            # The kinds of operations among its arguments.
            of = [kind for kind in re.findall(r"\b([A-Z]\w+)\b", match[2]) if kind in kinds]
            for constructor in match[1].split():
                names = [prefix + constructor]
                for kind in of[:1]:
                    names = [f"{names[0]} {it}" for it in kinds[kind]] if prefix == "" else names
                found += names
    return found


def main():
    with open(f"{HERE}/recording.json") as file:
        recording = json.load(file)
    os.makedirs(f"{HERE}/src", exist_ok=True)
    with open(f"{HERE}/src/Run.antt", "w") as out:
        out.write(RUN)
    total = 0
    for number, (program, words, rows) in enumerate(recording["images"]):
        text = f"""-- SPDX-License-Identifier: Apache-2.0
-- Written by generate.py from the recording of ethaenall/a64-crosscheck (Apache-2.0), by Ethan. Do not edit.

-- Function {number}: {program!r}

from Arm64.Decode use Instr, decode, decode_more
from Arm64.Execute use load, reversed, stored, zeros_above
from Arm64.Richer use decode_richer, logical_constant, repeated
from Arm64.RicherRuns use gathered, load_bytes, reversed_bits, reversed_bytes, stored as richer_stored, zeros_above as richer_zeros
from Cases.Run use after, code, flag, lost, runs_to, start_of, step
from Prim.Native.Nat use ℕ
from std.Bool use false, true
from std.List use List, [], ◌∷◌
from std.Option use Option, some
from std.Path use refl, ◌≡◌

words : List ℕ
words = [ {", ".join(str(w) for w in words)} ]

"""
        # Each word means what the list of forms says of it.
        for word in sorted(set(words)):
            meaning = WORDS[word][0]
            text += (f"word_{word:08x} : decode {word} ≡ some ({meaning})\n"
                     f"unfolding decode decode_more decode_richer logical_constant repeated\nword_{word:08x} = refl\n\n")
        for row, (x, y, flags, x_after, y_after, flags_after) in enumerate(rows):
            x0, nzcv, steps = steps_of(program, x, y, flags)
            assert (x0, y, nzcv) == (x_after, y_after, flags_after), (program, row)
            bits = " ".join("true" if flags >> i & 1 else "false" for i in (3, 2, 1, 0))
            text += (f"case_{row} : runs_to (after {steps} (start_of words {x} {y} {bits})) "
                     f"{x_after} {y_after} {flags_after} ≡ true\n"
                     f"unfolding {' '.join(NAMES.split())}\ncase_{row} = refl\n\n")
            total += 1
        with open(f"{HERE}/src/Function{number:02}.antt", "w") as out:
            out.write(text.rstrip() + "\n")
    with open(f"{HERE}/src/Lib.antt", "w") as out:
        out.write("-- SPDX-License-Identifier: Apache-2.0\n-- Written by generate.py. Do not edit.\n\nmod Run\n"
                  + "".join(f"mod Function{it:02}\n" for it in range(len(recording["images"]))))
    used = {form for _, form in WORDS.values()}
    every = forms()
    assert used <= set(every), used - set(every)
    with open(f"{HERE}/untouched.md", "w") as out:
        out.write(f"""# Forms that no recorded case runs

Written by generate.py. The {total} cases run {len(used)} of the {len(every)} forms of instruction that our decoder gives
(the constructors of `Instr` and `Richer`, with the operation where `Instr` names one). The others, which this recording
never compares with a processor. That doesn't mean that no processor has seen them: the hardware test of the model
(`hardware` in compiler/backend/arm64/prove.py, with tests/compare.py) draws words of all of these forms and runs them
on a Mac. The list:

""")
        out.write("".join(f"- `{form}`\n" for form in every if form not in used))
    print(f"{total} cases, {len(used)} of {len(every)} forms")


if __name__ == "__main__":
    main()
