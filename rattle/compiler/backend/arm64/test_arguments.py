#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""test_arguments.py: performs/prove.py and quick/prove.py do what their arguments say. It proves nothing and takes a second.

Each of them imports another prove.py, which reads sys.argv too. quick/prove.py once lost --wrong that way: it tried no
wrong variant, and ended with 0."""
import collections, importlib.util, os, sys, tempfile
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))


def runs(which, words):
    """The crates that it would check, and whether it would try the wrong variants."""
    for name in ("prove", "performs", "layers"): sys.modules.pop(name, None)
    with tempfile.TemporaryDirectory() as out:
        file = f"{HERE}/{which}/prove.py"
        sys.argv = [file, out, *words]
        spec = importlib.util.spec_from_file_location("tried", file)
        tried = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tried)
        crates, wrong = [], []

        class Proof:
            def __init__(self, *_): pass
            def logic(self, *_): pass

        def check(_, crate, *__): crates.append(crate)
        tried.lay_out = tried.lay_out_all = lambda *_: None
        tried.Proof, tried.wrong = Proof, lambda *_: wrong.append(True)
        # What is left out is read from a tree that was laid out, and there is none.
        tried.left_out = lambda *_: collections.defaultdict(lambda: (0, {}))
        # quick/prove.py calls performs' check by a name of its own.
        tried.check = check
        tried.main()
        return crates, bool(wrong)


def main():
    for which, start in (("performs", "o3_bytes"), ("quick", "flat_machine")):
        every, wrong = runs(which, [])
        assert every and not wrong, f"{which}: tries wrong variants unasked"
        crates, wrong = runs(which, ["--wrong"])
        assert crates == every and wrong, f"{which}: --wrong is ignored"
        crates, wrong = runs(which, ["--wrong", "--from", start])
        assert crates[0] == start and len(crates) < len(every) and wrong, f"{which}: --from or --wrong is ignored"
        for words in (["--worng"], ["--from"], ["--from", "nothing"], ["--wrong", "--about"], ["--wrong", "--about", "nothing"]):
            try: runs(which, words)
            except SystemExit as end: assert end.code not in (0, None), f"{which}: {words} ends with 0"
            else: raise AssertionError(f"{which}: {words} is ignored")
    crates, wrong = runs("performs", ["--wrong", "--about", "Shifts"])
    assert crates and wrong, "performs: --about is ignored"
    print("accepted: the arguments of performs/prove.py and quick/prove.py")


if __name__ == "__main__": main()
