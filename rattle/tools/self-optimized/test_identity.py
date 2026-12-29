#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""test_identity.py TREE.CRATES: checks what identity.py leaves out of a development identity, on a generated tree.
`test_identity.py TREE.CRATES --write` writes reached.txt anew."""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import identity as I

listed = os.path.join(os.path.dirname(os.path.realpath(__file__)), "reached.txt")
crates = I.graph(sys.argv[1])
got = I.reached(crates)
if sys.argv[2:] == ["--write"]:
    open(listed, "w").write("".join(n + "\n" for n in sorted(got)))
    sys.exit()
# A crate that is newly reached is taken into the identity by itself; that it is, has to be seen.
new, gone = got - set(open(listed).read().split()), set(open(listed).read().split()) - got
assert not new and not gone, f"reached.txt: newly reached {sorted(new)}, no longer reached {sorted(gone)}; look, then --write"
assert all(d in got for n in got - {"rattle"} for d in crates[n][1]), "a reached crate rests on one that is left out"
text = open(os.path.join(os.path.dirname(crates["rattle"][0]), "proofs.rt")).read()
inside = None
for line in text.split("\n"):
    head = re.match(r"(?:pub(?:\([a-z]+\))? )?fn (\w+)", line)
    if head: inside = head.group(1)
    if re.search(r"\b(%s)::" % "|".join(I.WRITERS), line) and not line.startswith("//"):
        assert inside in ("verdict", "conditional_verdict"), f"proofs.rt, fn {inside}, names a writer: {line.strip()}"
# build.py builds again what has changed, and all that rests on it.
graph = {"a": ("", []), "b": ("", ["a"]), "c": ("", ["b"]), "d": ("", ["a"])}
same = dict.fromkeys(graph, 1)
assert I.stale(graph, same, same) == set() and I.stale(graph, same, {**same, "b": 2}) == {"b", "c"}
assert I.stale(graph, {}, same) == set(graph) and I.stale(graph, same, {**same, "a": 2}) == set(graph)
print(f"ok: {len(got)} of {len(crates)} crates reached")
