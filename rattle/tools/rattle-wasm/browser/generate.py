#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""generate.py OUT: writes OUT/compiler.crates, the compiler's crates for tools/rattle-wasm, and the three
crates that it needs made. Experimental, not verified. See ../README.md.

The compiler is upstream's single-threaded one, compiler/cli/bootstrap. ANTT names an antt executable."""
import hashlib
import os
import re
import shutil
import subprocess
import sys

TREE = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
TOP = "compiler/cli/bootstrap"

# The two places where compiler/pool starts a thread. Both already go on without one if the system gives
# none, and neither is reached with one thread. The generator refuses a module that has either, reached or
# not, so the copy of the crate that goes into the module has neither.
NO_THREADS = {
    "workers.rt": (
        r"fn spawn\(queue: Arc<Queue>, threads: &mut Vec<JoinHandle<\(\)>>\) -> io::Result<\(\)> \{\n.*?\n\}\n",
        "fn spawn(queue: Arc<Queue>, threads: &mut Vec<JoinHandle<()>>) -> io::Result<()> {\n"
        "    let _ = (queue, threads);\n"
        "    Err(io::Error::from(io::ErrorKind::Unsupported))\n"
        "}\n",
    ),
    "task.rt": (
        r"            for _ in 0..count \{\n                let started = Builder::new\(\).*?\n            \}\n"
        r"(?=            drain\(indices, slots\))",
        "            let _ = (scope, count);\n",
    ),
}


def dependencies(label):
    folder = label.split(":")[0]
    found = [] if label == "library/core" else ["library/core"]
    with open(os.path.join(TREE, folder, "BUILD.bazel")) as f:
        for line in f:
            match = re.match(r'^ *(deps = \[)?"//([^"]*)', line)
            if match and not line.rstrip().endswith("# specs only"):
                found.append(match.group(2))
    return found


def closure(top):
    listed, seen = [], set()

    def visit(label):
        seen.add(label)
        for below in dependencies(label):
            if below not in seen:
                visit(below)
        listed.append(label)

    visit(top)
    return listed


def name(label):
    return re.split(r"[/:]", label)[-1]


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def table_listings(out):
    antt = os.environ.get("ANTT") or shutil.which("antt")
    if not antt:
        sys.exit("error: set ANTT to an antt executable (cargo build --release -p antt, in antt/)")
    with open(os.path.join(TREE, "compiler/backend/abi/tables/listings/line.rt")) as f:
        head = f.read()
    env = dict(os.environ, ANTT_CACHE_DIR=os.path.join(out, "antt-cache"))
    printed = subprocess.run(
        [antt, "nf", "--whole", "--no-cache", "compiler/backend/abi/tables/assembly/src/Print.antt", "text"],
        cwd=TREE, env=env, check=True, capture_output=True, text=True).stdout
    path = os.path.join(out, "table_listings/lib.rt")
    write(path, head + printed.replace('"', ""))
    return path


def pool(out):
    folder = os.path.join(out, "pool")
    shutil.copytree(os.path.join(TREE, "compiler/pool/src"), folder, dirs_exist_ok=True)
    for file, (pattern, replacement) in NO_THREADS.items():
        path = os.path.join(folder, file)
        with open(path) as f:
            text = f.read()
        text, count = re.subn(pattern, lambda _: replacement, text, flags=re.S)
        if count != 1:
            sys.exit("error: compiler/pool/src/%s has changed: update generate.py" % file)
        write(path, text)
    return os.path.join(folder, "lib.rt")


def source_hash(out, roots):
    """Stored files name the compiler's sources, so that another compiler doesn't read them."""
    lines = []
    for root in roots:
        for at, _, names in os.walk(os.path.dirname(root)):
            for file in names:
                if file.endswith(".rt"):
                    path = os.path.join(at, file)
                    with open(path, "rb") as f:
                        inside = os.path.relpath(path, out if path.startswith(out) else TREE)
                        lines.append("%s  %s\n" % (hashlib.sha256(f.read()).hexdigest(), inside))
    digest = hashlib.sha256("".join(sorted(lines)).encode()).hexdigest()[:16]
    path = os.path.join(out, "compiler_source/lib.rt")
    write(path, '#![dialect(Rust)]\npub const HASH: &[u8] = b"%s";\n' % digest)
    return path


def main(words):
    if len(words) != 1:
        sys.exit(__doc__)
    out = os.path.realpath(words[0])
    labels = [label for label in closure(TOP) if not label.startswith("library/")]
    roots = {"table_listings": table_listings(out), "pool": pool(out)}
    for label in labels:
        if name(label) in roots or name(label) == "compiler_source":
            continue
        folder = os.path.join(TREE, label.split(":")[0], "src")
        roots[name(label)] = next(
            path for path in (os.path.join(folder, "lib.rt"), os.path.join(folder, "main.rt")) if os.path.exists(path))
    roots["compiler_source"] = source_hash(out, roots.values())
    rows = ["%s %s %s\n" % (name(label), roots[name(label)], " ".join(name(d) for d in dependencies(label)))
            for label in labels]
    write(os.path.join(out, "compiler.crates"), "".join(rows))


if __name__ == "__main__":
    main(sys.argv[1:])
