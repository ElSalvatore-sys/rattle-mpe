#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Tests ci-proof-store.py. The last class runs rattle-prove with a stand-in for the compiler, which only writes the files
that a step writes: it shows which steps a changed input runs again, and that what is kept is enough for a hit."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RATTLE = HERE.parent.parent
spec = importlib.util.spec_from_file_location("store", HERE / "ci-proof-store.py")
store = importlib.util.module_from_spec(spec)
spec.loader.exec_module(store)
tools = store.tools

STAND_IN = """#!/bin/sh
# VERSION
echo "$1 $*" >> "$STAND_IN_LOG"
step=$1; out=; codegen=; crate=
while [ $# -gt 0 ]; do
  case $1 in --output) out=$2 ;; --codegen-output) codegen=$2 ;; --crate-name) crate=$2 ;; esac
  shift
done
if [ "$step" = logic ]; then mkdir -p "$out"; echo checked > "$out/checked"; exit 0; fi
echo "$step of $crate" > "$out"
[ -z "$codegen" ] || echo "codegen of $crate" > "$codegen"
[ "$step" != theorem ] || { mkdir -p "$out.cache"; echo scratch > "$out.cache/a"; }
"""


class Temp(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.work)
        self.compiler = self.work / "rattle"
        self.compiler.write_text(STAND_IN)
        self.compiler.chmod(0o755)


class Name(Temp):
    def test_each_input_changes_the_name(self):
        here = self.work / "tools/release"
        for name in store.HOW:
            at = Path(os.path.normpath(here / name))
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text(name)
        here.mkdir(parents=True, exist_ok=True)
        env = {"ImageOS": "macos15", "RATTLE_PROVE_ARGS": "--threads 3"}
        of = lambda environ=env: store.name_of(self.compiler, environ, here)
        first = of()
        self.assertRegex(first, "^mac-proofs-[0-9a-f]{32}$")
        for changed in ({**env, "ImageOS": "macos26"}, {**env, "RATTLE_PROVE_ARGS": "--threads 4"},
                        {**env, "RATTLE_NEW": "1"}, {**env, "ANTT_NEW": "1"}):
            self.assertNotEqual(first, of(changed), changed)
        for place in store.PLACES:
            self.assertEqual(first, of({**env, place: "/elsewhere"}), place)
        for name in store.HOW:
            at = Path(os.path.normpath(here / name))
            at.write_text(name + " changed")
            self.assertNotEqual(first, of(), name)
            at.write_text(name)
        self.compiler.write_text(STAND_IN + "#\n")
        self.assertNotEqual(first, of())

    def test_a_run_from_nothing_takes_nothing(self):
        self.assertTrue(store.takes({"GITHUB_EVENT_NAME": "push", "FROM_NOTHING": "false"}))
        for env in ({"GITHUB_EVENT_NAME": "schedule"}, {"GITHUB_EVENT_NAME": "workflow_dispatch", "FROM_NOTHING": "true"}):
            self.assertFalse(store.takes(env), env)
            with mock.patch.dict(os.environ, env), mock.patch.object(store, "fetch") as fetch, mock.patch.object(store, "say"):
                store.take(self.compiler, self.work / "cache", self.work / "name")
            fetch.assert_not_called()


class Whose(unittest.TestCase):
    def test_only_our_own_runs(self):
        repo = "o/r"
        good = {"path": store.WORKFLOW, "event": "push", "head_branch": "main",
                "head_repository": {"full_name": repo}, "repository": {"full_name": repo}}
        for change, ours in [({}, True), ({"event": "schedule", "head_branch": "arm64-macos"}, True),
                             ({"path": store.WORKFLOW + "@refs/heads/main"}, True), ({"event": "pull_request"}, False),
                             ({"event": "pull_request_target"}, False), ({"head_branch": "other"}, False),
                             ({"head_repository": {"full_name": "fork/r"}}, False),
                             ({"path": ".github/workflows/other.yml"}, False)]:
            with mock.patch.object(tools, "gh", return_value=json.dumps({**good, **change})):
                self.assertEqual(store.is_ours("1", repo), ours, change)


class WithRattleProve(Temp):
    def setUp(self):
        super().setUp()
        self.source = self.work / "source/rattle"
        # Links to this tree, except std, which a test changes.
        (self.source / "library").mkdir(parents=True)
        for part in ("logic", "bazel", "antt"):
            (self.source / part).symlink_to(RATTLE / part)
        for crate in (RATTLE / "library").iterdir():
            if crate.name == "std": shutil.copytree(crate, self.source / "library/std", symlinks=False)
            else: (self.source / "library" / crate.name).symlink_to(crate)
        (self.source / "tools/rattle-mac").mkdir(parents=True)
        shutil.copy(RATTLE / "tools/rattle-mac/lay_std.py", self.source / "tools/rattle-mac")
        (self.work / "app/src").mkdir(parents=True)
        (self.work / "app/src/main.rt").write_text("fn main() {}\n")
        self.cache, self.log = self.work / "cache", self.work / "steps.log"
        self.env = {"STAND_IN_LOG": str(self.log), "X86_MODEL": str(RATTLE.parent / "x86-model"),
                    "GITHUB_RUN_ID": "7", "GITHUB_REPOSITORY": "o/r", "GITHUB_EVENT_NAME": "push", "FROM_NOTHING": "false",
                    "GITHUB_STEP_SUMMARY": str(self.work / "summary"), "GITHUB_OUTPUT": str(self.work / "output")}
        patch = mock.patch.dict(os.environ, self.env)
        patch.start()
        self.addCleanup(patch.stop)

    def prove(self):
        """The crates of the library that a run proved, and the file that says what it used."""
        self.log.write_text("")
        used = self.work / "used"
        used.unlink(missing_ok=True)
        done = subprocess.run(["bash", str(RATTLE / "tools/prove/rattle-prove"), "--rattle", str(self.compiler),
                               "--source", str(self.source), "--cache", str(self.cache), "--target", "aarch64-macos",
                               "--prove-only", "--threads", "1", "--work", str(self.work / "proofs"), f"app={self.work}/app,std"],
                              env={**os.environ, "RATTLE_PROVE_USED": str(used)}, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        ran = set()
        for line in self.log.read_text().splitlines():
            words = line.split()
            if words[0] == "logic": ran.add("logic")
            elif words[0] == "theorem": ran.add(words[words.index("--crate-name") + 1])
        return ran - {"app"}, used

    def kept(self):
        """Proves from nothing, keeps it, and empties the cache. The archive, and what was proved."""
        ran, used = self.prove()
        archive = self.work / "kept.tar.zst"
        with mock.patch.object(sys, "stdout"):
            store.keep(self.compiler, self.cache, used, archive)
        shutil.rmtree(self.cache)
        return archive, ran

    def serve(self, archive, event="push"):
        """A stand-in for `gh`, with one artifact."""
        name = store.name_of(self.compiler)
        def gh(*words):
            if words[:2] == ("run", "download"):
                if words[words.index("--name") + 1] != name: raise AssertionError(words)
                shutil.copy(archive, Path(words[words.index("--dir") + 1], "kept.tar.zst"))
                return ""
            if "artifacts?name=" in words[1]:
                found = words[1].split("name=")[1].split("&")[0] == name
                return json.dumps({"artifacts": [{"name": name, "expired": False, "created_at": "1",
                                                  "workflow_run": {"id": 7}}] if found else []})
            return json.dumps({"path": store.WORKFLOW, "event": event, "head_branch": "main",
                               "head_repository": {"full_name": "o/r"}, "repository": {"full_name": "o/r"}})
        return mock.patch.object(tools, "gh", gh)

    def take(self, archive, **serve):
        with self.serve(archive, **serve), mock.patch.object(sys, "stdout"), mock.patch.object(sys, "stderr"):
            store.take(self.compiler, self.cache, self.work / "name")

    def test_what_is_kept_is_enough_and_each_change_misses(self):
        archive, ran = self.kept()
        self.assertTrue({"logic", "core", "std"} <= ran, ran)
        self.take(archive)
        self.assertIn("taken from a cache**: run 7", (self.work / "summary").read_text())
        self.assertFalse([p for p in self.cache.rglob("*.cache")], "the prover's own cache isn't kept")
        again, used = self.prove()
        self.assertEqual(again, set())
        with mock.patch.object(sys, "stdout"):
            store.keep(self.compiler, self.cache, used, self.work / "second.tar.zst")
        self.assertIn(", 0 proved in this run (none)", (self.work / "summary").read_text())
        self.assertTrue((self.work / "output").read_text().endswith("new=no\n"))
        # A source of one crate of the library: that crate, and those above it that name its key.
        with open(self.source / "library/std/src/lib.rt", "a") as f: f.write("// changed\n")
        changed, _ = self.prove()
        self.assertIn("std", changed)
        self.assertNotIn("core", changed)
        # The compiler's bytes: everything.
        self.compiler.write_text(STAND_IN.replace("VERSION", "another"))
        other, _ = self.prove()
        self.assertEqual(other, ran)

    def test_a_pull_request_s_artifact_isn_t_taken(self):
        archive, _ = self.kept()
        self.take(archive, event="pull_request")
        self.assertFalse(self.cache.exists())

    def test_a_run_from_nothing_compares(self):
        archive, ran = self.kept()
        _, used = self.prove()
        with self.serve(archive), mock.patch.object(sys, "stdout"):
            store.compare(self.compiler, self.cache, used)
            self.assertIn("0 differ", (self.work / "summary").read_text())
            next(self.cache.glob("crates/core-*/core.theorem")).write_text("another\n")
            with self.assertRaises(SystemExit):
                store.compare(self.compiler, self.cache, used)


if __name__ == "__main__":
    unittest.main()
