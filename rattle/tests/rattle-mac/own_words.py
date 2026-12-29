# SPDX-License-Identifier: Apache-2.0
"""own_words.py [--recipes TOOL] [--wrong] PROGRAM[=OBJECTS]...: no word of a built program's own code is an SVC. A sanity
check.

`MacQuiet` (arm64/darwin/specs/MacAssumed.antt) assumes that macOS is asked for nothing at a word of the program's code
that the model decodes, other than its two traps. An SVC, where the kernel is asked, decodes to no instruction, so the
assumption says nothing of it, and no theorem rests on this script. A program reaches the kernel through libSystem, whose
code is not in the file. This looks at everything in the Mach-O file that is mapped to run, but the recipes.

A recipe is the data that a generic function's table is filled from. Codegen puts it with the code, and its distances
make any word. Which bytes are recipes is what the compiler says: OBJECTS names a file that lists the compiler's object
files of the program (a build's `link.objects`), and TOOL (recipes/main.rt, built) gives each recipe in them. A word is
left out only if it lies wholly within such a recipe, where the program has its bytes under its name. A branch into one
fails too. Without OBJECTS nothing is left out.

With --wrong, each PROGRAM with OBJECTS is also changed in three ways, each of which has to fail: an SVC in a function,
an SVC just after a recipe's end, and a branch into a recipe."""
import bisect
import struct
import subprocess
import sys

MAGIC_64 = 0xFEEDFACF
LC_SEGMENT_64 = 0x19
LC_SYMTAB = 2
# S_ATTR_PURE_INSTRUCTIONS and S_ATTR_SOME_INSTRUCTIONS
INSTRUCTIONS = 0x80000400
EXECUTE = 4
SVC = 0xD4001001


def load_commands(data):
    magic, _, _, _, count, _ = struct.unpack_from("<6I", data, 0)
    if magic != MAGIC_64:
        raise ValueError("not a thin 64-bit Mach-O file")
    at = 32
    for _ in range(count):
        command, size = struct.unpack_from("<2I", data, at)
        yield command, at
        at += size


def code_parts(data):
    """(name, address, file offset, bytes) of everything that is mapped to run: of an executable segment with sections,
    those that hold instructions; of one without sections, as Rattle's own linker writes them, all of it after the load
    commands."""
    commands_size = struct.unpack_from("<I", data, 20)[0]
    for command, at in load_commands(data):
        if command == LC_SEGMENT_64:
            segment, address, _, offset, length, _, rights, sections = struct.unpack_from("<16sQQQQIII", data, at + 8)
            segment = segment.rstrip(b"\0").decode()
            if rights & EXECUTE and not sections:
                skip = 32 + commands_size if offset == 0 else 0
                yield segment, address + skip, offset + skip, data[offset + skip : offset + length]
            elif rights & EXECUTE:
                for k in range(sections):
                    section = at + 72 + 80 * k
                    name, _, start, bytes_, where = struct.unpack_from("<16s16sQQI", data, section)
                    if struct.unpack_from("<I", data, section + 64)[0] & INSTRUCTIONS:
                        name = segment + "," + name.rstrip(b"\0").decode()
                        yield name, start, where, data[where : where + bytes_]


def symbols(data):
    """(name, address) of the file's symbols, without the debugger's entries."""
    for command, at in load_commands(data):
        if command == LC_SYMTAB:
            offset, count, strings, size = struct.unpack_from("<4I", data, at + 8)
            names = data[strings : strings + size]
            for k in range(count):
                name, kind, section, _, value = struct.unpack_from("<IBBHQ", data, offset + 16 * k)
                if section and not kind & 0xE0:
                    yield names[name : names.index(b"\0", name)].decode(), value


def compiled_recipes(tool, listed):
    """(name, bytes, [(offset, width) of each part that the linker fills in]) of each recipe in the listed objects."""
    with open(listed) as file:
        objects = [line.strip() for line in file if line.strip().endswith(".object")]
    if not objects:
        raise ValueError(f"{listed} lists no object of the compiler")
    out = subprocess.run([tool, *objects], check=True, capture_output=True, text=True).stdout
    found = []
    for line in out.splitlines():
        name, code, filled = line.split("\t")
        found.append((name, bytes.fromhex(code), [tuple(map(int, it.split(":"))) for it in filled.split()]))
    if not found:
        raise ValueError(f"{listed}: the objects have no recipe")
    return found


def placed(parts, table, compiled):
    """The (start, end) of each recipe in the program: at a symbol of its name, with its bytes but those filled in."""
    named = {}
    for name, address in table:
        named.setdefault(name, []).append(address)
    found = set()
    for name, code, filled in compiled:
        varies = {offset + k for offset, width in filled for k in range(width)}
        for address in named.get(name, []) + named.get("_" + name, []):
            for _, start, _, body in parts:
                here = body[address - start : address - start + len(code)] if address >= start else b""
                if len(here) == len(code) and all(a == b for k, (a, b) in enumerate(zip(here, code)) if k not in varies):
                    found.add((address, address + len(code)))
    return sorted(found)


def branch_target(word, address):
    """Where this word goes, if it is B, BL, B.cond, CBZ, CBNZ, TBZ or TBNZ."""
    signed = lambda value, bits: value - (value >> (bits - 1) << bits)
    if word & 0x7C000000 == 0x14000000:
        return address + 4 * signed(word & 0x3FFFFFF, 26)
    if word & 0xFF000010 == 0x54000000 or word & 0x7E000000 == 0x34000000:
        return address + 4 * signed(word >> 5 & 0x7FFFF, 19)
    if word & 0x7E000000 == 0x36000000:
        return address + 4 * signed(word >> 5 & 0x3FFF, 14)
    return None


def is_svc(word):
    return word & 0xFFE0001F == 0xD4000001


def look(data, compiled):
    """(faults as (kind, address, text), words looked at, the parts' names, the recipes in the program)."""
    parts = list(code_parts(data))
    ranges = placed(parts, list(symbols(data)), compiled)
    starts = [start for start, _ in ranges]

    def recipe_at(address):
        k = bisect.bisect_right(starts, address)
        return ranges[k - 1] if k and address < ranges[k - 1][1] else None

    faults, words = [], 0
    for name, start, _, body in parts:
        for at, (word,) in enumerate(struct.iter_unpack("<I", body[: len(body) // 4 * 4])):
            here = start + 4 * at
            own = recipe_at(here)
            if own and here + 4 <= own[1]:
                continue
            words += 1
            if is_svc(word):
                faults.append(("svc", here, f"{name} at {here:#x}: {word:#010x} is an SVC"))
            to = branch_target(word, here)
            if to is not None and recipe_at(to):
                faults.append(("into", here, f"{name} at {here:#x}: {word:#010x} goes into the recipe at {to:#x}"))
    if not words:
        faults.append(("none", 0, "no instructions found"))
    return faults, words, ", ".join(part[0] for part in parts), ranges


def wrong_variants(data, compiled):
    """Says which of the three changes `look` doesn't catch."""
    parts = list(code_parts(data))
    _, _, _, ranges = look(data, compiled)
    addresses = sorted({address for _, address in symbols(data)})
    recipe_starts = {start for start, _ in ranges}

    def changed(address, word):
        for _, start, offset, body in parts:
            if start <= address and address + 4 <= start + len(body):
                copy = bytearray(data)
                struct.pack_into("<I", copy, offset + address - start, word)
                return bytes(copy)
        raise ValueError(f"{address:#x} is in no code")

    def after(end):
        """The first whole word after a recipe that is before the next symbol."""
        at = (end + 3) & ~3
        k = bisect.bisect_left(addresses, end)
        return at if k < len(addresses) and at + 4 <= addresses[k] else None

    function = next(it for it in addresses if it not in recipe_starts and any(s <= it < s + len(b) for _, s, _, b in parts))
    past = next((after(end) for _, end in ranges if after(end) is not None), None)
    if not ranges or past is None:
        return ["no recipe with room after it was found, so two wrong variants can't be made"]
    recipe = ranges[0][0]
    branch = 0x14000000 | ((recipe - function) // 4 & 0x3FFFFFF)
    cases = [("an SVC in a function", "svc", function, SVC), ("an SVC just after a recipe's end", "svc", past, SVC),
             ("a branch into a recipe", "into", function, branch)]
    missed = []
    for what, kind, address, word in cases:
        faults = look(changed(address, word), compiled)[0]
        if not any(found == kind and at == address for found, at, _ in faults):
            missed.append(f"{what}, at {address:#x}, was not refused")
        else:
            print(f"wrong variant refused: {what}, at {address:#x}")
    return missed


def main(arguments):
    tool, wrong = None, False
    while arguments and arguments[0].startswith("--"):
        option = arguments.pop(0)
        if option == "--recipes":
            tool = arguments.pop(0)
        elif option == "--wrong":
            wrong = True
        else:
            raise ValueError(f"unknown option {option}")
    failed = not arguments
    for argument in arguments:
        path, _, listed = argument.partition("=")
        with open(path, "rb") as file:
            data = file.read()
        compiled = compiled_recipes(tool, listed) if listed else []
        faults, words, parts, ranges = look(data, compiled)
        for _, _, text in faults:
            print(f"FAIL: {path}: {text}", file=sys.stderr)
        print(f"own words: {path}: {words} words in {parts}, and {len(ranges)} recipes left out")
        failed |= bool(faults)
        if wrong and listed:
            for text in wrong_variants(data, compiled):
                print(f"FAIL: {path}: {text}", file=sys.stderr)
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
