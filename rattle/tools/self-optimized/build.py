#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""build.py: builds the compiler's own crates with an optimizing level, with a compiler that exists, for development.

`tools/release/build-native.sh` compiles them with `object --baseline`. This compiles the same generated sources with
`object -O3` (or with Quick, `--level dev`) and links them with the same runtime halves and Rust library. No compiler
code is changed, and what comes out is covered by no theorem: it's a tool for development, not for a release.

usage: build.py --crates tree.crates --rattle COMPILER --parts DIR --work DIR [--level o3|dev|baseline] [--dev-identity] [--no-own-c] [--jobs N]
DIR of --parts has shim.o, threads.o and librattle_image.a of a release build of the same sources.
With --no-own-c the compiler is linked with `--c-entry` and no shim.o and threads.o, so DIR needs the library alone;
the crates have to be compiled by a compiler whose code calls into neither.
Each crate has its own objects in --work. A step whose output is there is not run again, unless the sources of the crate
or of one below it, or the compiler, have changed since (--work/inputs.json). A crate that the level
refuses gets the baseline's object, and is listed at the end.
--dev-identity gives the compiler a development identity (identity.py) in the place of the hash of all its sources and
of ld's UUID. It rewrites the source-hash crate of the tree: give it a tree that nothing else builds from. No proof by
such a compiler is evidence for a tick or a release."""
import argparse, concurrent.futures as futures, hashlib, json, os, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import identity

LIBRARY = "core,os,access,heap,global,alloc,std"


def main():
    p = argparse.ArgumentParser()
    for name in ("--crates", "--rattle", "--parts", "--work"): p.add_argument(name, required=True)
    p.add_argument("--level", choices=("o3", "dev", "baseline"), default="o3")
    p.add_argument("--dev-identity", action="store_true")
    p.add_argument("--no-own-c", action="store_true")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    halves = [] if a.no_own_c else ["shim.o", "threads.o"]
    crates = {}
    for line in open(a.crates):
        name, root, *deps = line.split()
        crates[name] = (os.path.abspath(root), deps)
    order, seen = [], set()

    def visit(n):
        if n not in seen:
            seen.add(n)
            for d in crates[n][1]: visit(d)
            order.append(n)
    for n in crates: visit(n)
    below = {}
    for n in order: below[n] = sorted({x for d in crates[n][1] for x in below[d] + [d]}, key=order.index)

    def sum_of(path):
        with open(path, "rb") as f: return hashlib.sha256(f.read()).hexdigest()

    name = None
    if a.dev_identity:
        # The level is no part of it: it changes how fast the compiler is, and the optimizer is the bootstrap's.
        extra = [("target", "aarch64-macos"), ("compiled by", sum_of(a.rattle))] + [
            (p, sum_of(f"{a.parts}/{p}")) for p in ["librattle_image.a", *halves]]
        name = identity.identity(identity.graph(a.crates), extra)
        with open(crates["compiler_source"][0], "w") as f:
            f.write(f'#![dialect(Rust)]\npub const HASH: &[u8] = b"{name}";\n')
        print(f"dev identity {name}; compiled by {sum_of(a.rattle)}", flush=True)

    work = os.path.abspath(a.work)
    base, level = work + "/base", f"{work}/{a.level}"
    for d in (base, level, work + "/logs"): os.makedirs(d, exist_ok=True)
    lock, log = threading.Lock(), open(work + "/steps.tsv", "a")

    # What is kept has to be of these sources: an identity says what a compiler was made of.
    compiler, marks = sum_of(a.rattle), work + "/inputs.json"

    def inputs_of(n):
        h = hashlib.sha256(f"{compiler}\0{crates[n][1]}".encode())
        for f in identity.sources(crates[n][0]): h.update(f"\0{os.path.relpath(f, os.path.dirname(crates[n][0]))}\0{sum_of(f)}".encode())
        return h.hexdigest()

    now = {n: inputs_of(n) for n in order}
    before = json.load(open(marks)) if os.path.exists(marks) else {}
    old = identity.stale(crates, before, now)
    for n in old:
        for mark in (f"{base}/{n}.interface.done", f"{base}/{n}.rtb.done", f"{level}/{n}.object.done"):
            if os.path.exists(mark): os.remove(mark)
    if old and os.path.exists(f"{level}/rattle.o.done"): os.remove(f"{level}/rattle.o.done")
    with open(marks, "w") as f: json.dump(now, f)

    def run(crate, step, words, output):
        if os.path.exists(output + ".done"): return True
        start = time.time()
        with open(f"{work}/logs/{crate}.{step}.log", "wb") as out:
            child = subprocess.Popen([a.rattle, *words], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            _, status, used = os.wait4(child.pid, 0)
        ok = os.waitstatus_to_exitcode(status) == 0 and os.path.exists(output)
        with lock:
            log.write(f"{crate}\t{step}\t{int(ok)}\t{time.time() - start:.1f}\t{used.ru_maxrss}\n"); log.flush()
        if ok: open(output + ".done", "w").close()
        return ok

    def common(n, step, output):
        return [step, "--library-crates", LIBRARY, "--crate-name", n, "--output", output, "--target", "aarch64-macos"]

    def deps_of(n):
        return [w for d in crates[n][1] for w in ("--interface", f"{base}/{d}.interface", "--codegen-interface", f"{base}/{d}.rtc")]

    def interface(n):
        words = common(n, "interface", f"{base}/{n}.interface") + ["--codegen-output", f"{base}/{n}.rtc"] + deps_of(n)
        return run(n, "interface", words + [crates[n][0]], f"{base}/{n}.interface")

    def bodies(n):
        words = common(n, "bodies", f"{base}/{n}.rtb") + ["--export-output", f"{base}/{n}.rtg"] + deps_of(n)
        return run(n, "bodies", words + [crates[n][0]], f"{base}/{n}.rtb")

    def optimized(n):
        # As bazel/rules.bzl's _optimize: O3 reads every body below, a dev build only what the crates below export.
        ext = "rtb" if a.level == "o3" else "rtg"
        words = common(n, "object", f"{level}/{n}.object") + [f"{base}/{n}.rtb"] + [f"{base}/{d}.{ext}" for d in below[n]]
        words += ["-O3"] if a.level == "o3" else []
        if a.level != "baseline" and run(n, a.level, words + ["--threads", "1"], f"{level}/{n}.object"): return True
        words = common(n, "object", f"{level}/{n}.object") + ["--baseline"] + deps_of(n) + [crates[n][0]]
        return run(n, a.level if a.level == "baseline" else a.level + "-fallback", words, f"{level}/{n}.object")

    def dag(step):
        """Every crate, each after its dependencies."""
        done, failed, running = set(), set(), {}
        with futures.ThreadPoolExecutor(a.jobs) as pool:
            while len(done) + len(failed) < len(order):
                for n in order:
                    if n in done or n in failed or n in running.values(): continue
                    if any(d in failed for d in crates[n][1]): failed.add(n)
                    elif all(d in done for d in crates[n][1]) and len(running) < a.jobs: running[pool.submit(step, n)] = n
                if not running: continue
                for f in futures.wait(running, return_when=futures.FIRST_COMPLETED).done:
                    n = running.pop(f)
                    (done if f.result() else failed).add(n)
        if failed: sys.exit(f"{step.__name__} failed or was not tried for: {' '.join(sorted(failed))}; see {work}/logs")
        print(f"{step.__name__}: {len(done)} crates", flush=True)

    for step in (interface, bodies, optimized): dag(step)
    fell = sorted({l.split("\t")[0] for l in open(work + "/steps.tsv") if l.split("\t")[1] == a.level + "-fallback"})
    print(f"baseline instead of {a.level}: {len(fell)} crates: {' '.join(fell)}", flush=True)
    main_crate = next(n for n in order if crates[n][0].endswith("/main.rt"))
    program = f"{level}/rattle.o"
    words = ["link", "--library-crates", LIBRARY, "--crate-name", main_crate, "--output", program, "--unproved",
             "--target", "aarch64-macos"] + (["--c-entry"] if a.no_own_c else []) + [f"{level}/{n}.object" for n in sorted(order, key=lambda n: n + ".object")]
    if not run(main_crate, "link-" + a.level, words, program): sys.exit(f"link failed; see {work}/logs")
    parts = os.path.abspath(a.parts)
    out = f"{work}/rattle-{a.level}"
    subprocess.run(["cc", "-arch", "arm64", "-mmacosx-version-min=13.0", "-o", out, program,
                    *[f"{parts}/{h}" for h in halves], *(["-Wl,-e,_rattle_darwin_main"] if a.no_own_c else []),
                    parts + "/librattle_image.a", "-liconv", "-lc", "-lm", "-Wl,-dead_strip",
                    "-Wl,-S"], check=True)
    if name:
        identity.set_uuid(out, name)
        subprocess.run(["codesign", "-f", "-s", "-", out], check=True)
        # The same text is in the files that it writes and, hashed, in its UUID.
        if identity.name_of(out) != name: sys.exit(f"{out} does not hold its identity {name}")
    print(out, flush=True)


if __name__ == "__main__": main()
