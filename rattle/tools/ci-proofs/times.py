#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""times.py FOLDER: puts what a run's steps and rows took into times.json, by which ci_proofs.py cuts the jobs. FOLDER holds the run's
results, as `gh run download RUN -p 'result-*' -D FOLDER` fetches them. Take an accepted run. What it has no time for keeps the old one.

A time only decides the order and which job runs what. So a wrong or missing one costs time and nothing else."""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.realpath(__file__))


def measured(results):
    """{kind: {name: seconds}}: for the jobs of theorems each crate's theorem and typing, and for those of wrong variants each row that
    ran."""
    found = {}
    for result in results:
        job = re.sub(r"-\d+$", "", result["job"])
        kind = "x86-shared" if job == "x86-long" else job.removesuffix("-theorems") if job in ("arm64-theorems", "quick-theorems") else job
        if kind in ("arm64", "x86-shared", "x86-library", "quick"):
            crates = {}
            for name, code, seconds, *_ in result["commands"]:
                crate, _, step = name.partition(" ")
                if step in ("theorem", "typing"): crates[crate] = crates.get(crate, 0) + seconds
            found.setdefault(kind, {}).update(crates)
        elif rows := result.get("rows"):
            of = found.setdefault(rows["kind"], {})
            for name, seconds in rows["seconds"].items(): of[name] = max(seconds, of.get(name, 0))  # a control may run in several jobs
    return found


def merged(old, new):
    return {kind: dict(sorted(({**old.get(kind, {}), **{n: round(s) for n, s in new.get(kind, {}).items()}}).items())) for kind in sorted({*old, *new})}


def main(folder, table=HERE + "/times.json"):
    results = []
    for path in glob.glob(folder + "/**/*.json", recursive=True):
        with open(path) as f: it = json.load(f)
        if isinstance(it, dict) and {"job", "commands"} <= set(it): results.append(it)
    if not results: raise SystemExit(f"no results in {folder}")
    old = {}
    if os.path.exists(table):
        with open(table) as f: old = json.load(f)
    new = measured(results)
    with open(table, "w") as f: f.write(json.dumps(merged(old, new), indent=1) + "\n")
    print(f"{len(results)} results: " + ", ".join(f"{len(of)} times of {kind}" for kind, of in sorted(new.items())))


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
