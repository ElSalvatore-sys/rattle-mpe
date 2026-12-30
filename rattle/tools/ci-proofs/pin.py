#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""pin.py: the fixed checker of a run that is put together from steps proved from nothing. pin.json names it.

    pin.py guard            fails if something has changed since the pin's commit that a check's answer may rest on. With $DAILY=yes it
                            is about pin.json's `daily` checker, and fails only if that one would be wrong (STOPS)
    pin.py changed OLD NEW  the same between two commits, as a list
    pin.py take TOOLS NEW   puts the pinned checker in the folder TOOLS, and what this run built in NEW
    pin.py name             the artifact that keeps the checker for later runs

pin.json has the sums of the three programs, the commit they were built from, and the run from nothing that they checked it in.
`seed_step` is only for a run that didn't note how it ran its steps: the sum of the one_step.py that counts as that. The verdict says so.
`red` is only for a run that ended red in jobs that no run takes from, those with wrong variants and the second checks (`recheck`): each such job by its name, and why. No other job of the run may be red.
README.md says when the pin has to move."""
import json, os, re, shutil, subprocess, sys

import tools

HERE, REPO = os.path.dirname(os.path.realpath(__file__)), tools.ROOT
PROGRAMS = {"rattle": "rattle", "antt": "antt", "antt_core": "antt-core"}
# The backend's crates that the proving steps name in their sources. All that these rest on counts too.
USED = ("compiler/backend/abi/ffi/foreign", "compiler/backend/abi/layout", "compiler/backend/abi/tables", "compiler/backend/codegen", "compiler/backend/object")
# Files of `cli` and `rattle` that only compile, link or interpret. All others there count.
ONLY_BUILDS = tuple("compiler/cli/" + p for p in ("rattle/src/build.rt", "rattle/src/build/", "rattle/src/foreign.rt", "rattle/src/hosted.rt", "rattle/src/interpret.rt",
                                                  "rattle/src/bodies.rt", "rattle/src/notes.rt", "rattle/src/testing.rt", "src/imports.rs", "src/imports/"))


# What stops a daily run: there the pinned tools would be wrong, and not only older. AnTT, which is in the checker, and the bootstrap,
# which says what is built from what. The logic's libraries are inputs in the steps' keys, so a change only makes steps run again. But a
# compiler holds those of compiler_logic and stated_logic to the hashes that it was built with (compiler/proving/known-logic), and
# refuses others, so a change there stops the run before it starts.
STOPS = ("antt/", "x86-model/", "rattle/bootstrap/", "rattle/bazel/", "rattle/compiler/antt-facade/")
# Below STOPS, and no part of the checker: it only copies license texts beside what is shipped, and no build or check runs it.
NO_STOP = ("rattle/bootstrap/notices.sh",)
# Below STOPS too: the proofs of the bootstrap's small linker. They can't make the daily checker wrong. It is built from a seed by
# build.sh, not by AnTT and reference/stage0, which is what checks Theorem.antt before it builds; no tool's key and no step of a daily
# round reads them; and AnTT, which judges them where they are checked (reference/check.sh, the job `x86-original`), stops a run by
# itself if it changes. A daily round accepts nothing about them, so its verdict names each that differs (daily_changed).
PROOF = "rattle/bootstrap/proof/"
# A daily checker's run has these green, so that it is a compiler that the whole round accepted.
GROUNDS = {"arm64-ground", "o3-ground", "quick-ground", "x86-ground"}
PINNING = "Put the pinned checker in the place of what was built"  # the step of the job `build` that only a run with a pinned checker takes


def pin():
    with open(HERE + "/pin.json") as f: return json.load(f)


def daily(): return os.environ.get("DAILY") == "yes"


def checker():
    """The programs that check in this run: a daily run has its own entry in pin.json."""
    return pin()["daily"] if daily() else pin()


def built_in_logic():
    """The folders of the logic's libraries that a compiler holds to its own hashes."""
    with open(f"{REPO}/rattle/bazel/BUILD.bazel") as f: text = f.read()
    lists = re.findall(r'name = "(?:compiler|stated)_logic",(.*?)^\)', text, re.M | re.S)
    found = tuple(f"rattle/{p}/" for l in lists for p in re.findall(r'"//([^:"]+)[^"]*": "', l) if p != "antt")
    if len(lists) != 2 or not found: raise SystemExit("::error::pin.py can't read the logic's libraries in rattle/bazel/BUILD.bazel")
    return found


def stops(old, new):
    logic = built_in_logic()
    def is_its(n): return n not in NO_STOP and not n.startswith(PROOF) and (n.startswith(STOPS) or n.startswith(logic) and n.endswith(".antt"))
    # Many of the logic's sources are links to third_party, where git's list of changes has only the file itself.
    behind = {os.path.relpath(os.path.realpath(f"{REPO}/{p}"), REPO) for p in tools.tracked() if is_its(p) and os.path.islink(f"{REPO}/{p}")}
    return [n for n in names(old, new) if is_its(n) or any(n == t or n.startswith(t + "/") for t in behind)]


def crates():
    """The folder of each crate of the compiler, and those of the backend that the proving steps rest on."""
    import ci_proofs
    its = ci_proofs.x86_crates(["compiler/cli/rattle"])
    at = {c: ci_proofs.folder_of(path) for c, (path, *_) in its.items()}
    ahead = [c for c in its if at[c] in USED]
    if len(ahead) != len(USED): raise SystemExit("pin.py: a crate of USED isn't there any more")
    found = set(ahead)
    while ahead:
        for d in its[ahead.pop()][1:]:
            if d not in found: found.add(d); ahead.append(d)
    return set(at.values()), {at[c] for c in found}


def is_guarded(path, folders, used):
    """Whether a check's answer may rest on the file. What isn't known counts."""
    if not tools.is_read(path) or path.startswith(("rattle/tools/", "rattle/library/")): return False
    if not path.startswith("rattle/compiler/"): return True  # AnTT, the logic, the bootstrap and the build's rules
    own = path.removeprefix("rattle/")
    if own.startswith(ONLY_BUILDS): return False
    if not own.startswith("compiler/backend/"): return True
    # The checker runs on Linux, and has none of the Mac's runtime.
    if own.startswith("compiler/backend/runtime/darwin/") or "/macos_arm64" in own: return False
    crate = max((f for f in folders if own.startswith(f + "/")), key=len, default=None)
    return crate is None or crate in used


def behind_links(folders, used):
    """What the guarded links lead to: some sources are links to third_party, and git's list of changes has only the file itself."""
    links = [p for p in tools.tracked() if os.path.islink(f"{REPO}/{p}") and is_guarded(p, folders, used)]
    return {os.path.relpath(os.path.realpath(f"{REPO}/{p}"), REPO) for p in links}


def names(old, new):
    found = subprocess.run(["git", "-C", REPO, "diff", "--name-only", "--no-renames", "-z", old, new], check=True, capture_output=True, text=True).stdout
    return [n for n in found.split("\0") if n]


def changed(old, new):
    folders, used = crates()
    behind = behind_links(folders, used)
    return [n for n in names(old, new) if (is_guarded(n, folders, used) or any(n == t or n.startswith(t + "/") for t in behind))]


def daily_changed(old, new):
    """What a daily verdict names: the files that a check's answer may rest on and that differ, and the proofs that no daily step checks."""
    return sorted({*changed(old, new), *(n for n in names(old, new) if n.startswith(PROOF))})


def have(commit):
    if subprocess.run(["git", "-C", REPO, "cat-file", "-e", commit + "^{commit}"], capture_output=True).returncode:
        subprocess.run(["git", "-C", REPO, "fetch", "--quiet", "--depth", "1", "origin", commit], check=True)


def red_jobs(run, repo):
    """The jobs of a run that has ended that aren't green, by our names. The verdict is left out, as it is red whenever another one is."""
    if (its := json.loads(tools.gh("api", f"repos/{repo}/actions/runs/{run}")))["status"] != "completed": raise SystemExit(f"::error::run {run}, the pin's, hasn't ended")
    got = json.loads(tools.gh("api", f"repos/{repo}/actions/runs/{run}/jobs?filter=latest&per_page=100"))
    if its["head_sha"] != checker()["commit"] or got["total_count"] != len(got["jobs"]): raise SystemExit(f"::error::run {run} is of commit {its['head_sha']}, with {got['total_count']} jobs, and that isn't what the pin says or what could be read")
    if daily():
        # A run with a pinned checker didn't have its own compiler accept its sources.
        if any(s["name"] == PINNING and s["conclusion"] != "skipped" for j in got["jobs"] for s in j.get("steps", [])):
            raise SystemExit(f"::error::run {run} checked with a pinned checker, so its own compiler accepted nothing there")
        if gone := GROUNDS - {j["name"] for j in got["jobs"] if j["conclusion"] == "success"}:
            raise SystemExit(f"::error::run {run} has no green {', '.join(sorted(gone))}, so it didn't accept its compiler")
    return {re.sub(r" \((\d+)\)$", r"-\1", j["name"]) for j in got["jobs"] if j["conclusion"] not in ("success", "skipped")} - {"verdict"}


def same_red():
    """The pin's run is green, but for the jobs that pin.json names. Those may only be jobs with wrong variants and second checks: nothing is taken from them, and they always run again."""
    said, repo = checker().get("red", {}), os.environ.get("GITHUB_REPOSITORY", "")
    if more := [n for n, why in said.items() if not re.fullmatch(r"(arm64|o3|quick)-wrong-\d+|((o3|quick)-)?recheck", n) or not why.strip()]:
        raise SystemExit(f"::error::pin.json may name only jobs with wrong variants and second checks as red, each with a reason, and not {', '.join(more)}")
    if not repo: raise SystemExit("::error::GITHUB_REPOSITORY isn't set, so nobody can tell how the pin's run ended")
    if (its := red_jobs(checker()["run"], repo)) != set(said):
        raise SystemExit(f"::error::run {checker()['run']}, the pin's, is red in {', '.join(sorted(its)) or 'no job'}, and pin.json names {', '.join(sorted(said)) or 'none'}")
    print(f"the pin's run is green{', but for ' + ', '.join(sorted(said)) if said else ''}")


def guard():
    same_red()
    have(old := checker()["commit"])
    if daily():
        if found := stops(old, "HEAD"):
            print("\n".join(found))
            raise SystemExit(f"::error::{len(found)} files of AnTT, the bootstrap or the logic that the compiler holds to its own hashes have changed since the daily checker "
                             f"was built from {old}, so it would check them wrongly or refuse them. Start an ordinary run, and then move pin.json's daily entry to it")
        found = daily_changed(old, "HEAD")
        print(f"the daily checker is from {old}. {len(found)} files that a check's answer may rest on differ since, and the verdict names them")
        return
    if found := changed(old, "HEAD"):
        print("\n".join(found))
        raise SystemExit(f"::error::{len(found)} files that a check's answer may rest on have changed since the pinned checker was built from {old}. "
                         "Run ci-proofs with from_nothing, and then move the pin to that run")
    print(f"nothing that a check's answer may rest on has changed since {old}")


def name(): return "pin-" + checker()["rattle"][:32]


MADE_BY = ".github/workflows/daily-checker.yml"  # builds the daily checker with -O3


def take(to, new):
    """There is no other way out: without the pinned checker the run fails, rather than check with another."""
    its, repo, got = checker(), os.environ["GITHUB_REPOSITORY"], to + ".pin"
    for run, artifact in [*((r, name()) for r in tools.runs_with(name(), repo, (tools.WORKFLOW, MADE_BY))), (its["run"], "tools")]:
        shutil.rmtree(got, ignore_errors=True)
        try:
            tools.download(run, artifact, got + "/in", repo)
            archive, = os.listdir(got + "/in")
            subprocess.run(["tar", "--extract", "--use-compress-program", "zstd -d", "--file", f"{got}/in/{archive}", "--directory", got], check=True)
            wrong = [p for k, p in PROGRAMS.items() if tools.sum_of(f"{got}/{p}") != its[k]]
        except (OSError, ValueError, subprocess.SubprocessError) as e: print(f"::warning::{artifact} of run {run}: {e} {getattr(e, 'stderr', '') or ''}"); continue
        if wrong: print(f"::warning::{artifact} of run {run} has another {', '.join(wrong)}"); continue
        os.makedirs(new)
        for p in PROGRAMS.values(): os.replace(f"{to}/{p}", f"{new}/{p}"); os.replace(f"{got}/{p}", f"{to}/{p}")
        shutil.rmtree(got)
        print(f"the pinned checker is {artifact} of run {run}, with the sums in pin.json")
        return
    raise SystemExit("::error::the pinned checker can't be had, so nothing can be put together. A run from nothing has to make a new one")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["guard"]: guard()
        case ["changed", old, new]: print("\n".join(changed(old, new)))
        case ["take", to, new]: take(to, new)
        case ["name"]: print(name())
        case _: sys.exit(__doc__)
