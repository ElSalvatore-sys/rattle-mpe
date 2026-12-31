#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""take.py NAME FOLDER: tools/ci-proofs/tools.py's `fetch`, from our own runs of ci-proofs and of linux-deb.

The keys and the way of keeping are ci-proofs'. This file only adds which runs' artifacts are taken: those of ci-proofs
as tools.py says, and those of linux-deb started by hand, by the clock, or by a push to our branch linux-deb (that is how
it is started before the default branch has it). ci-proofs.yml goes on taking its own alone. Exit code 1: there is none."""
import json, os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)) + "/../ci-proofs")
import tools

LINUX, BRANCH = ".github/workflows/linux-deb.yml", "linux-deb"
WORKFLOWS = (tools.WORKFLOW, LINUX)
by_tools = tools.is_ours


def is_ours(run, repo, workflows=WORKFLOWS):
    """A push can only be made by who may write to the repository, and a fork's commit is another repository's."""
    if by_tools(run, repo, workflows): return True
    r = json.loads(tools.gh("api", f"repos/{repo}/actions/runs/{run}"))
    return (r["path"].split("@")[0] == LINUX and r["event"] == "push" and r["head_branch"] == BRANCH
            and r["head_repository"]["full_name"] == r["repository"]["full_name"] == repo)


def fetch(name, folder):
    before = tools.runs_with, tools.is_ours
    tools.runs_with, tools.is_ours = lambda name, repo: before[0](name, repo, WORKFLOWS), is_ours
    try: return tools.fetch(name, folder)
    finally: tools.runs_with, tools.is_ours = before


if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    sys.exit(0 if fetch(sys.argv[1], sys.argv[2]) else 1)
