#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""take.py NAME FOLDER: tools/ci-proofs/tools.py's `fetch`, from our own runs of ci-proofs and of linux-deb.

The keys and the way of keeping are ci-proofs'. This file only adds linux-deb.yml to the workflows whose artifacts
are taken, and ci-proofs.yml goes on taking its own alone. Exit code 1: there is none."""
import os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)) + "/../ci-proofs")
import tools

WORKFLOWS = (tools.WORKFLOW, ".github/workflows/linux-deb.yml")

if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    found = tools.runs_with
    tools.runs_with = lambda name, repo: found(name, repo, WORKFLOWS)
    sys.exit(0 if tools.fetch(sys.argv[1], sys.argv[2]) else 1)
