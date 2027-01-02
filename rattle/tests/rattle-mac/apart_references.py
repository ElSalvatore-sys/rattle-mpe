#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""apart_references.py [WORK]: the Mach-O object writer of this source tree refuses code whose references overlap.

RATTLE_BIN only compiles it, into a small driver, as for macho_link.py."""
import subprocess, sys, tempfile
from pathlib import Path

from macho_link import build_driver

HERE = Path(__file__).resolve().parent

with tempfile.TemporaryDirectory() as fallback:
    work = Path(sys.argv[1] if len(sys.argv) > 1 else fallback).resolve()
    work.mkdir(parents=True, exist_ok=True)
    build_driver(work, HERE / "apart-references/main.rt",
                 {"compiler/base": "base", "compiler/backend/link": "link", "compiler/backend/object": "object",
                  "compiler/pool": "pool", "compiler/backend/macho": "macho"})
    result = subprocess.run([work / "driver"], capture_output=True, text=True)
    print(result.stdout, end="")
    if result.returncode:
        sys.exit("apart references: FAIL")
    print("apart references: ok")
