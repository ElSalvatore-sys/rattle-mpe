#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ci-proof-store.py: carries rattle-prove's proofs of the library from one arm64-darwin run to a later one, as artifacts.

  take COMPILER CACHE ARCHIVE_NAME_FILE   fetches into CACHE, which must not exist, the newest artifact kept by one of our runs
                                          under this compiler's name, and writes that name to ARCHIVE_NAME_FILE
  keep COMPILER CACHE USED ARCHIVE        packs what the runs that wrote USED (RATTLE_PROVE_USED) used of CACHE
  compare COMPILER CACHE USED             for a run from nothing: fails if a kept folder of the same key has other bytes

An artifact, not actions/cache: the proofs are some hundred MB for each compiler, and the repository's 10 GB of caches would
drop others' for them.

Whether a result may be used is rattle-prove's own decision, by its keys (the compiler's sha256, the words of each step, the
paths, every source). The artifact's name only says what to download. It also holds what those keys don't: rattle-prove and its
lock, this script, the runner's system and the RATTLE_ and ANTT_ variables, so a change to any of them proves everything again.
It can't hit when the compiler's bytes changed. A run at night or with from_nothing takes nothing."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "ci-proofs"))
import tools

WORKFLOW = ".github/workflows/arm64-darwin.yml"
BRANCHES = ("main", "arm64-macos")  # arm64-macos is the default branch, where the runs at night are
HOW = ("../prove/rattle-prove", "../prove/lock.sh", "ci-proof-store.py")
# Where a run puts things. The paths that a proof rests on are in rattle-prove's own keys.
PLACES = ("RATTLE_BIN", "RATTLE_PROVE_CACHE", "RATTLE_PROVE_USED")
UNKEPT = shutil.ignore_patterns("*.cache", "*.rto", "*.object.*")


def name_of(compiler, environ=None, here=HERE):
    environ = os.environ if environ is None else environ
    lines = [f"compiler {tools.sum_of(compiler)}", f"system {environ.get('ImageOS', '')}"]
    lines += [f"file {name} {tools.sum_of(here / name)}" for name in HOW]
    lines += [f"env {k}={v}" for k, v in sorted(environ.items()) if k.startswith(("RATTLE_", "ANTT_")) and k not in PLACES]
    return "mac-proofs-" + hashlib.sha256("\n".join(lines).encode()).hexdigest()[:32]


def takes(environ):
    return environ.get("GITHUB_EVENT_NAME") != "schedule" and environ.get("FROM_NOTHING") != "true"


def is_ours(run, repo, workflows=None):
    """Made by arm64-darwin.yml in this repository, on main or the default branch. Only who may write here can start such a
    run: a pull request's run has another event, and a fork's another repository."""
    r = json.loads(tools.gh("api", f"repos/{repo}/actions/runs/{run}"))
    return (r["path"].split("@")[0] == WORKFLOW and r["event"] in ("push", "workflow_dispatch", "schedule")
            and r["head_branch"] in BRANCHES and r["head_repository"]["full_name"] == r["repository"]["full_name"] == repo)


def fetch(name, folder):
    """The number of the run whose artifact is now unpacked in `folder`, or None."""
    before, runs = (tools.is_ours, tools.download), []
    tools.is_ours = is_ours
    tools.download = lambda run, *rest: (runs.append(run), before[1](run, *rest))
    try: return runs[-1] if tools.fetch(name, str(folder)) else None
    finally: tools.is_ours, tools.download = before


def say(text):
    print(text)
    if to := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(to, "a") as f: f.write(text + "\n")


def folders_of(top):
    """The logic and the crates below `top`, by their paths from it."""
    return sorted(p.relative_to(top).as_posix() for p in [*top.glob("logic-*"), *top.glob("crates/*")] if p.is_dir())


def used_folders(cache, used):
    """The folders of CACHE that USED names. rattle-prove names one only when its proofs are done."""
    if not used.exists(): return []
    cache = cache.resolve()
    named = sorted(set(used.read_text().split("\n")) - {""})
    return [Path(d).resolve().relative_to(cache).as_posix() for d in named]


def taken_list(cache): return Path(f"{cache}.taken")


def take(compiler, cache, name_file):
    name = name_of(compiler)
    name_file.write_text(name + "\n")
    if not takes(os.environ):
        say(f"Library proofs ({name}): a run from nothing, so none are taken and all are proved here.")
    elif cache.exists():
        say(f"::warning::{cache} is there already, so no kept proofs are taken")
    elif run := fetch(name, cache):
        folders = folders_of(cache)
        taken_list(cache).write_text("\n".join(folders) + "\n")
        say(f"Library proofs **taken from a cache**: run {run}, "
            f"{name}, {len(folders)} folders: {', '.join(folders)}. Each counts only under rattle-prove's own key.")
    else:
        say(f"Library proofs ({name}): none are kept for this compiler, so all are proved here.")


def keep(compiler, cache, used, archive):
    used_now = used_folders(cache, used)
    taken = set(taken_list(cache).read_text().split()) if taken_list(cache).exists() else set()
    from_cache, proved = [f for f in used_now if f in taken], [f for f in used_now if f not in taken]
    who = f"{compiler.parent.parent.name} build's compiler, sha256 {tools.sum_of(compiler)[:16]}"
    say(f"Library results used with the {who}: {len(from_cache)} from a cache ({', '.join(from_cache) or 'none'}), "
        f"{len(proved)} proved in this run ({', '.join(proved) or 'none'}).")
    new = "yes" if proved else "no"  # nothing new: the artifact that was taken stays the newest
    if proved:
        # Hard links beside the cache: the proofs are some GB, and a Mac runner has little room.
        with tempfile.TemporaryDirectory(dir=cache.resolve().parent) as work:
            for folder in used_now:
                shutil.copytree(cache / folder, Path(work, folder), ignore=UNKEPT, copy_function=os.link)
            tools.keep(name_of(compiler), work, str(archive))
    if to := os.environ.get("GITHUB_OUTPUT"):
        with open(to, "a") as f: f.write(f"new={new}\n")


def differing(here, kept, folders):
    """The files of `folders` that both have, and have differently; and how many they both have."""
    same_key = [f for f in folders if (kept / f).is_dir()]
    bad, shared = [], 0
    for folder in same_key:
        for path in sorted((kept / folder).rglob("*")):
            name = path.relative_to(kept).as_posix()
            if path.is_file() and (here / name).is_file():
                shared += 1
                if tools.sum_of(path) != tools.sum_of(here / name): bad.append(name)
    return bad, shared


def compare(compiler, cache, used):
    name = name_of(compiler)
    with tempfile.TemporaryDirectory() as work:
        kept = Path(work, "kept")
        if not fetch(name, kept):
            say(f"Library proofs ({name}): none are kept, so there is nothing to compare this run from nothing with.")
            return
        bad, shared = differing(cache.resolve(), kept, used_folders(cache, used))
    for it in bad: print(f"::error::{it} differs from the kept proofs")
    say(f"Library proofs ({name}) from nothing against the kept ones: {shared} files under the same keys, {len(bad)} differ.")
    if bad: raise SystemExit(1)


if __name__ == "__main__":
    commands = {"take": (take, 3), "keep": (keep, 4), "compare": (compare, 3)}
    command, count = commands.get(sys.argv[1] if len(sys.argv) > 1 else "", (None, 0))
    if command is None or len(sys.argv) != count + 2:
        raise SystemExit(__doc__)
    command(*map(Path, sys.argv[2:]))
