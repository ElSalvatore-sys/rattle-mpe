#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""build.py OUT: writes the compiler and the generator as modules, and the library's files that they read, into
OUT, for ../site/build.py --compiler. Experimental, not verified. See ../README.md.

ANTT names an antt executable. RATTLE_BIN and RATTLE_WASM_CACHE are those of rattle-wasm. Node has to be on PATH."""
import importlib.util
import os
import subprocess
import sys

BROWSER = os.path.dirname(os.path.realpath(__file__))
HERE = os.path.dirname(BROWSER)
TREE = os.path.dirname(os.path.dirname(HERE))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(words):
    if len(words) != 1:
        sys.exit(__doc__)
    out = os.path.realpath(words[0])
    os.makedirs(out, exist_ok=True)
    work = os.path.join(out, "work")
    subprocess.run([sys.executable, os.path.join(BROWSER, "generate.py"), work], check=True)

    # As the page's other programs: from the tree, with relative paths, so that no path of this machine is in a module.
    command = load("rattle_wasm_site", os.path.join(HERE, "site", "build.py")).command_module()
    os.chdir(TREE)
    for name, crates in (("rattlec", os.path.join(work, "compiler.crates")),
                         ("gen", os.path.join(command.GENERATOR, "wasm.crates"))):
        print(name, flush=True)
        at = os.path.join(work, name)
        os.makedirs(at, exist_ok=True)
        try:
            module = command.module_of(crates, at, False)
        except command.Failed as error:
            sys.exit(str(error))
        with open(os.path.join(out, name + ".wasm"), "wb") as f:
            f.write(module)
    # The compiler as a module writes the files that it will read: they name the compiler that made them.
    subprocess.run(["node", "--stack-size=60000", os.path.join(BROWSER, "library.mjs"),
                    os.path.join(out, "rattlec.wasm"), out], check=True)


if __name__ == "__main__":
    main(sys.argv[1:])
