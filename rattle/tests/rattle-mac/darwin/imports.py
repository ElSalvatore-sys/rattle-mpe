# SPDX-License-Identifier: Apache-2.0
"""imports.py PROGRAM: the functions that an arm64 Mach-O executable imports, one line each, `NAME LIBRARY`, read from
the file itself: from the import table of its chained fixups, or else from its undefined symbols.

`dyld_info -imports` of macOS 15 lists no function of the proved build's file, which `macho_image` writes (no
sections and no symbols), while macOS 26 lists all of them. So the check doesn't depend on that tool's version."""
import struct, sys


def main(path):
    with open(path, "rb") as file:
        data = file.read()
    magic, _, _, _, count = struct.unpack_from("<5I", data)
    if magic != 0xFEEDFACF:
        sys.exit(f"imports.py: {path} isn't a 64-bit Mach-O file")
    at, libraries, fixups, symbols = 32, [], None, None
    for _ in range(count):
        command, size = struct.unpack_from("<2I", data, at)
        if command in (0xC, 0x80000018, 0x8000001F, 0x80000023):  # a dylib: its ordinal is its place among them
            name = at + struct.unpack_from("<I", data, at + 8)[0]
            libraries.append(data[name : data.index(0, name)].decode())
        elif command == 0x80000034:  # LC_DYLD_CHAINED_FIXUPS
            fixups = struct.unpack_from("<I", data, at + 8)[0]
        elif command == 0x2:  # LC_SYMTAB
            symbols = struct.unpack_from("<3I", data, at + 8)
        at += size
    found = []
    if fixups is not None:
        _, _, table, names, imports, form, _ = struct.unpack_from("<7I", data, fixups)
        step = {1: 4, 2: 8, 3: 16}[form]
        for index in range(imports):
            entry = struct.unpack_from("<Q" if form == 3 else "<I", data, fixups + table + step * index)[0]
            ordinal = entry & (0xFFFF if form == 3 else 0xFF)
            name = fixups + names + (entry >> (32 if form == 3 else 9))
            found.append((data[name : data.index(0, name)].decode(), ordinal))
    elif symbols is not None:
        first, number, names = symbols
        for index in range(number):
            name, kind, _, description, _ = struct.unpack_from("<IBBHQ", data, first + 16 * index)
            if kind & 0xEF == 0x01:  # external and undefined
                found.append((data[names + name : data.index(0, names + name)].decode(), description >> 8))
    for name, ordinal in found:
        print(name, libraries[ordinal - 1] if 0 < ordinal <= len(libraries) else f"ordinal-{ordinal}")


main(sys.argv[1])
