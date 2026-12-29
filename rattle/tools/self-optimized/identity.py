#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""identity.py: the identity of a development compiler: which compilers may read each other's proofs.

A release compiler's identity is the hash of all its sources (in every file that it writes) and its executable's
LC_UUID (in every part that AnTT seals). A development compiler's is one hash for both, of what can influence the
proving steps: the sources of the crates that they reach, and what else the executable is made of (`extra`). So a
change to code generation that no proving step reaches leaves the proofs of an earlier development compiler readable.
It begins with "dev" in the files and its UUID has the version 13, which ld never writes: it is never a release's.

usage: identity.py reached tree.crates      prints the crates that the proving steps reach
       identity.py of COMPILER              prints the development identity of an executable, or fails: it has none"""
import hashlib, os, re, struct, sys

# The files of crate `rattle` that the steps logic, interface, contracts, theorem, typing and verdict start from.
ENTRIES = ("main", "proofs")
STAMP = "compiler_source"  # it holds the identity itself
# The modules that write a program. proofs.rt names them only in `verdict` and `conditional_verdict`, whose outputs
# nobody takes from a cache; test_identity.py fails if it names one anywhere else.
WRITERS = ("proved", "declared", "hosted")


def graph(path):
    crates = {}
    for line in open(path):
        name, root, *deps = line.split()
        crates[name] = (os.path.abspath(root), deps)
    return crates


def sources(root):
    # .rs too: a module may be one (std's os.rs, which says cfg(target_os) and can't be a .rt file).
    return sorted(os.path.join(d, f) for d, _, files in os.walk(os.path.dirname(root), followlinks=True)
                  for f in files if f.endswith((".rt", ".rs")))


def reached(crates):
    """The crates that the proving steps reach, `rattle` among them. Of `rattle`'s own modules, main.rt counts only for the
    crates that it names itself (it dispatches every step), and each other module for the modules and crates that it names."""
    root, deps = crates["rattle"]
    modules = {}
    for f in sources(root):
        first = os.path.relpath(f, os.path.dirname(root)).split(os.sep)[0]
        modules.setdefault(first.removesuffix(".rt"), []).append(f)
    todo, seen, named = list(ENTRIES), set(), set()
    while todo:
        m = todo.pop()
        if m in seen or m in WRITERS or m not in modules: continue
        seen.add(m)
        for f in modules[m]:
            text = re.sub(r"//.*", "", open(f).read())
            named |= {d for d in deps if re.search(r"(?<![\w:])(?:::)?%s::|\buse %s\b|\buse \{[^}]*\b%s\b" % (d, d, d), text)}
            if m == "main": continue
            for one, many in re.findall(r"\bcrate::(?:(\w+)|\{([^}]*)\})", text):
                todo += [one] if one else re.findall(r"(?:^|,)\s*(\w+)", many)
    out, todo = {"rattle"}, sorted(named)
    while todo:
        n = todo.pop()
        if n in out: continue
        out.add(n)
        todo += crates[n][1]
    return out


def stale(crates, before, now):
    """The crates whose kept objects aren't of the sources any more: those whose entry in `now` isn't that in `before`,
    and all that rest on them."""
    out = {n for n in crates if before.get(n) != now[n]}
    while True:
        more = {n for n, (_, deps) in crates.items() if out & set(deps)} - out
        if not more: return out
        out |= more


def identity(crates, extra):
    """16 bytes, as a source hash: "dev" and 13 hex digits. `extra` is a list of (what, value)."""
    h = hashlib.sha256(b"dev identity 1\0")
    for name in sorted(reached(crates) - {STAMP}):
        root = crates[name][0]
        for f in sources(root):
            body = open(f, "rb").read()
            h.update(f"{name}\0{os.path.relpath(f, os.path.dirname(root))}\0{len(body)}\0".encode() + body)
    for what, value in sorted(extra):
        h.update(f"{what}\0{value}\0".encode())
    return "dev" + h.hexdigest()[:13]


def uuid_of(name):
    """The 16 bytes of the LC_UUID of a development compiler with the identity `name`."""
    u = bytearray(hashlib.sha256(b"dev uuid\0" + name.encode()).digest()[:16])
    u[6] = 0xd0 | (u[6] & 0x0f)
    return bytes(u)


def _uuid_at(data):
    if data[:4] != b"\xcf\xfa\xed\xfe": return None
    at = 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        kind, size = struct.unpack_from("<II", data, at)
        if kind == 0x1b: return at + 8
        at += size
    return None


def set_uuid(path, name):
    """Writes the identity's UUID into an executable; it has to be signed again."""
    with open(path, "r+b") as f:
        head = f.read(1 << 16)
        at = _uuid_at(head)
        if at is None: raise SystemExit(f"{path}: no LC_UUID")
        f.seek(at); f.write(uuid_of(name))


def of(path):
    """The UUID (hex) of a development compiler, or None for any other file."""
    with open(path, "rb") as f: head = f.read(1 << 16)
    at = _uuid_at(head)
    if at is None or head[at + 6] >> 4 != 0xd: return None
    return head[at:at + 16].hex()


def name_of(path):
    """A development compiler's identity as its files have it ("dev" and 13 hex digits), or None. The executable says it itself:
    the one such text in it that its UUID was made from."""
    uuid = of(path)
    if uuid is None: return None
    with open(path, "rb") as f: data = f.read()
    for found in re.finditer(rb"dev[0-9a-f]{13}", data):
        if uuid_of(found[0].decode()).hex() == uuid: return found[0].decode()
    return None


def note():
    """The line that a script adds to what it says is accepted, or "" for a release's compiler. $RATTLE_REAL, or $RATTLE, is it."""
    path = os.environ.get("RATTLE_REAL") or os.environ.get("RATTLE")
    name = path and name_of(path)
    if not name: return ""
    return f"\nWith dev identity {name}, a development compiler: for work and daily runs only, never for a tick or a release."


if __name__ == "__main__":
    if sys.argv[1:2] == ["reached"]: print("\n".join(sorted(reached(graph(sys.argv[2])))))
    elif sys.argv[1:2] == ["of"] and of(sys.argv[2]): print(of(sys.argv[2]))
    else: sys.exit(f"no development identity: {sys.argv[1:]}")
