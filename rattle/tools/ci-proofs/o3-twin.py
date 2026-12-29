#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""o3-twin.py: shows that the -O3 checker writes what the same compiler built at the baseline writes.

    o3-twin.py id FROM TO       gives the executable TO the GNU build id of FROM, which AnTT seals its parts with
    o3-twin.py sums FOLDER      the sha256 of every file under FOLDER, the .cache folders left out
    o3-twin.py same A B         fails unless the two lists of sums are the same, and not empty

Both compilers are of the same sources, so their files have the same header. With one build id too, the baseline-built
one is a twin of the other: what they write has to be the same, byte for byte, with nothing left out."""
import hashlib, os, struct, sys


def build_ids(data):
    """Where the GNU build ids of a 64-bit little-endian ELF file are, as (offset, length), from its note segments."""
    if data[:6] != b"\x7fELF\x02\x01": raise SystemExit("not a 64-bit little-endian ELF file")
    at, = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    found = []
    for i in range(count):
        kind, = struct.unpack_from("<I", data, at + i * size)
        if kind != 4: continue  # PT_NOTE
        start, = struct.unpack_from("<Q", data, at + i * size + 8)
        length, = struct.unpack_from("<Q", data, at + i * size + 32)
        align, = struct.unpack_from("<Q", data, at + i * size + 48)
        pad = lambda n: (n + max(align, 4) - 1) // max(align, 4) * max(align, 4)
        note, end = start, start + length
        while note + 12 <= end:
            name_len, len_, type_ = struct.unpack_from("<III", data, note)
            name = note + 12
            desc = start + pad(name + name_len - start)
            if type_ == 3 and data[name:name + name_len] == b"GNU\0": found.append((desc, len_))
            note = start + pad(desc + len_ - start)
    return sorted(set(found))


def take_id(source, target):
    a, b = open(source, "rb").read(), bytearray(open(target, "rb").read())
    from_, to = build_ids(a), build_ids(bytes(b))
    if not from_ or [n for _, n in from_] != [n for _, n in to]: raise SystemExit(f"the build ids don't match in form: {from_} {to}")
    for (s, n), (t, _) in zip(from_, to): b[t:t + n] = a[s:s + n]
    with open(target, "r+b") as f: f.write(b)
    print("build id", " ".join(a[s:s + n].hex() for s, n in from_))


def sums(folder):
    found = []
    for at, folders, names in os.walk(folder):
        folders[:] = sorted(d for d in folders if not d.endswith(".cache"))
        for name in sorted(names):
            with open(os.path.join(at, name), "rb") as f: found.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {os.path.relpath(os.path.join(at, name), folder)}")
    return found


def same(a, b):
    a, b = (set(open(p).read().splitlines()) for p in (a, b))
    if not a or a != b:
        print("\n".join(sorted(a ^ b)[:40]))
        raise SystemExit(f"::error::the -O3 checker and its twin don't write the same: {len(a)} and {len(b)} files, {len(a ^ b)} lines differ")
    print(f"the -O3 checker and its baseline twin wrote the same {len(a)} files")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["id", source, target]: take_id(source, target)
        case ["sums", folder]: print("\n".join(sums(folder)))
        case ["same", a, b]: same(a, b)
        case _: sys.exit(__doc__)
