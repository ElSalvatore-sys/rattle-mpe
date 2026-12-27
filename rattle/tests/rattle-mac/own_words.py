# SPDX-License-Identifier: Apache-2.0
"""own_words.py PROGRAM...: no word of a built program's own code is an SVC. A sanity check.

`MacQuiet` (arm64/darwin/specs/MacAssumed.antt) assumes that macOS is asked for nothing at a word of the program's code
that the model decodes, other than its two traps. An SVC, where the kernel is asked, decodes to no instruction, so the
assumption says nothing of it, and no theorem rests on this script. A program reaches the kernel through libSystem, whose
code is not in the file. This looks at everything in the Mach-O file that is mapped to run. A constant in them that reads
as an SVC would fail this too."""
import struct
import sys

MAGIC_64 = 0xFEEDFACF
LC_SEGMENT_64 = 0x19
# S_ATTR_PURE_INSTRUCTIONS and S_ATTR_SOME_INSTRUCTIONS
INSTRUCTIONS = 0x80000400
EXECUTE = 4


def code_parts(data):
    """(name, address, bytes) of everything that is mapped to run: of an executable segment with sections, those that
    hold instructions; of one without sections, as Rattle's own linker writes them, all of it after the load commands."""
    magic, _, _, _, count, commands_size = struct.unpack_from("<6I", data, 0)
    if magic != MAGIC_64:
        raise ValueError("not a thin 64-bit Mach-O file")
    at = 32
    for _ in range(count):
        command, size = struct.unpack_from("<2I", data, at)
        if command == LC_SEGMENT_64:
            segment, address, _, offset, length, _, rights, sections = struct.unpack_from("<16sQQQQIII", data, at + 8)
            segment = segment.rstrip(b"\0").decode()
            if rights & EXECUTE and not sections:
                skip = 32 + commands_size if offset == 0 else 0
                yield segment, address + skip, data[offset + skip : offset + length]
            elif rights & EXECUTE:
                for k in range(sections):
                    section = at + 72 + 80 * k
                    name, _, start, bytes_, where = struct.unpack_from("<16s16sQQI", data, section)
                    if struct.unpack_from("<I", data, section + 64)[0] & INSTRUCTIONS:
                        yield segment + "," + name.rstrip(b"\0").decode(), start, data[where : where + bytes_]
        at += size


def is_svc(word):
    return word & 0xFFE0001F == 0xD4000001


def main(paths):
    wrong = False
    for path in paths:
        with open(path, "rb") as file:
            data = file.read()
        parts = list(code_parts(data))
        words = 0
        for name, address, body in parts:
            for at, (word,) in enumerate(struct.iter_unpack("<I", body[: len(body) // 4 * 4])):
                words += 1
                if is_svc(word):
                    wrong = True
                    print(f"FAIL: {path}: {name} at {address + 4 * at:#x}: {word:#010x} is an SVC", file=sys.stderr)
        if not words:
            wrong = True
            print(f"FAIL: {path}: no instructions found", file=sys.stderr)
        print(f"own words: {path}: {words} words in {', '.join(n for n, _, _ in parts)}")
    return 1 if wrong or not paths else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
