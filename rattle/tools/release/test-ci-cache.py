#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tests of ci-cache.py on a small made-up cache."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

tool = Path(__file__).with_name("ci-cache.py")


def run(*args):
    done = subprocess.run([sys.executable, "-B", tool, *map(str, args)], capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def build(top, objects="code"):
    """A cache with two crates, an older entry and folders that no later build needs, and its work folder."""
    cache, work = top / "cache", top / "work"
    for name in ("core", "std"):
        for key in ("new", "old"):
            write(cache / f"store/crates/{name}/{key}/{name}.object", f"{objects} {name} {key}")
            write(cache / f"store/crates/{name}/{key}/meta.json", str(top))
    write(cache / "store/link/x/rattle", "program")
    write(cache / "cargo/x/target/y", "cargo")
    write(cache / "image/i1/librattle_image.a", "image")
    write(cache / "image/i0/librattle_image.a", "old image")
    write(cache / "antt/tree/antt", "antt")
    write(cache / "antt/older/antt", "older antt")
    write(work / "last-build.json", json.dumps({"keys": {"core": "new", "std": "new"}}))
    write(work / "dist/BUILDINFO", f"image_key i1\nantt_sha256 {hashlib.sha256(b'antt').hexdigest()}\n")
    return cache, work


def damaged(top, store, change):
    """What `unpack` does with a copy of `store` after `change`. A refused cache leaves nothing behind."""
    copy, cache = top / "copy", top / "copy-cache"
    shutil.copytree(store, copy)
    change(copy)
    status, text = run("unpack", copy, cache)
    assert status == 0 and "isn't used" in text, text
    assert not copy.exists() and not cache.exists()


with tempfile.TemporaryDirectory() as folder:
    top = Path(folder)
    cache, work = build(top / "a")
    store = top / "store"
    assert run("pack", cache, work, store)[0] == 0
    names = {path.relative_to(store).as_posix() for path in store.rglob("*") if path.is_file()}
    assert names == {"SUMS.json", "image/i1/librattle_image.a", "antt/tree/antt"} | {
        f"store/crates/{name}/new/{file}" for name in ("core", "std") for file in (f"{name}.object", "meta.json")}, names
    assert run("pack", cache, work, store)[0] != 0, "packed over an existing folder"

    obj = "store/crates/core/new/core.object"
    damaged(top, store, lambda s: (s / obj).write_text("other"))
    damaged(top, store, lambda s: (s / obj).unlink())
    damaged(top, store, lambda s: write(s / "image/i2/extra", "x"))
    damaged(top, store, lambda s: (s / "SUMS.json").unlink())
    damaged(top, store, lambda s: (s / "SUMS.json").write_text("{"))

    status, text = run("unpack", top / "absent", top / "none")
    assert status == 0 and "from nothing" in text and not (top / "none").exists()

    def packed(name, **kind):
        assert run("pack", *build(top / name, **kind), top / f"{name}-store")[0] == 0
        return top / f"{name}-store"

    status, text = run("compare", store, packed("b"))
    assert status == 0 and "2 files have the same key, 0 differ" in text, text
    status, text = run("compare", store, packed("c", objects="wrong"))
    assert status == 1 and "2 differ" in text, text

    copy = top / "last"
    shutil.copytree(store, copy)
    assert run("unpack", copy, top / "restored")[0] == 0
    assert (top / "restored" / obj).read_text() == "code core new" and not (top / "restored/SUMS.json").exists()

    copy = top / "link"
    shutil.copytree(store, copy)
    (copy / "store/crates/core/new/more").symlink_to("/etc/hosts")
    assert run("unpack", copy, top / "linked")[0] != 0 and not (top / "linked").exists()
# ci-compare-build.sh, with a stand-in for `gh`. STAND_IN names the store that a push to main kept, if one did.
with tempfile.TemporaryDirectory() as folder:
    top = Path(folder)
    for name, objects in (("kept", "code"), ("fresh", "code"), ("wrong", "wrong")):
        assert run("pack", *build(top / name, objects), top / f"{name}-store")[0] == 0
    write(top / "bin/gh", '#!/bin/sh\n[ "$2" = list ] && { echo 5; exit 0; }\n[ -n "$STAND_IN" ] || exit 1\n'
          'while [ "$1" != -D ]; do shift; done\ncp -R "$STAND_IN" "$2"\n')
    (top / "bin/gh").chmod(0o755)

    def compare(store, fresh, kept=""):
        env = {**os.environ, "PATH": f"{top / 'bin'}{os.pathsep}{os.environ['PATH']}", "GITHUB_REPOSITORY": "o/r",
               "GITHUB_STEP_SUMMARY": str(top / "summary"), "STAND_IN": str(kept)}
        write(top / "summary", "")
        done = subprocess.run(["bash", tool.with_name("ci-compare-build.sh"), "w.yml", "a", store, fresh], env=env,
                              capture_output=True, text=True)
        return done.returncode, (top / "summary").read_text(), done.stdout

    status, said, _ = compare(top / "none", top / "fresh-store")
    assert status == 0 and "nothing to compare with" in said, said
    status, said, out = compare(top / "a", top / "fresh-store", top / "kept-store")
    assert status == 0 and "run 5" in said and "0 differ" in out, said + out
    status, said, out = compare(top / "b", top / "wrong-store", top / "kept-store")
    assert status == 1 and "2 differ" in out, said + out
    status, said, out = compare(top / "kept-store", top / "fresh-store")
    assert status == 0 and "the restored cache" in said, said + out
print("ci-cache: all tests passed")
