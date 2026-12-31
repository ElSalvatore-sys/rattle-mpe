#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""rows.py: when a wrong variant's result may be taken from an earlier run, and the check on that.

A row is one wrong variant, or one of prove.py's functions that try several. Its key has everything that decides what the check
says of it: the compiler and AnTT, the code that runs and judges it, the row itself, and every file of the repository but two
kinds: those that LEFT_OUT names, and those of crates that none of its commands names, listed by the scripts or not. So a file
that nobody thought of, outside every crate, is in the key. Both kinds are away while the row runs: its job runs in a copy of the repository without the first (`export`), and
during each command the files of the other crates are moved aside (`hidden`). A command that needs one of them fails.

Where in doubt the row runs. About 1 in 20 of those that could be taken runs all the same, and has to say what it said.

ci_proofs.py has what knows the scripts. This file has no knowledge of them."""
import ast, contextlib, functools, hashlib, json, math, os, re, shutil, subprocess, time

VERSION = 2  # of the key and the stored entry. Another number takes nothing.
MAX_AGE = 30 * 24 * 3600  # seconds since the row last ran
SHARE = 0.05
SKEW = 3600  # seconds that the clocks of two runners may differ
# What no row reads, as paths from the repository's root. A row's job runs without these files, so a wrong entry here makes a
# job fail, and takes nothing that it shouldn't. Forgetting one only makes rows run again.
LEFT_OUT = re.compile(r"\.md$|^(docs|hotswap|skills|\.github|\.claude)/|^rattle/(docs|bench-native|examples|reference|tests)/"
                      r"|^rattle/tools/(?!ci-proofs/|rattle-store/)"
                      # Of ci-proofs, what the code of a job of rows loads or reads, and nothing else: the scripts of the other jobs,
                      # the tests and the times by which the jobs are cut are of no row. A new module that rows import has to be named.
                      r"|^rattle/tools/ci-proofs/(?!((ci_proofs|rows|one_step|pin|tools)\.py|pin\.json)$)"
                      # Of arm64/, what no row loads: the scripts for daily work and of the jobs `recheck` and `library`, and the
                      # tables that only checks of the sources read.
                      r"|^rattle/compiler/backend/arm64/((quick|recheck|targets)\.py|targets\.tsv|check\.sh)$"
                      r"|^rattle/compiler/backend/arm64/([^/]+/)*(test_[^/]*\.py|statements\.tsv|definitions\.tsv)$")
COPY = ".rows-copy"  # the file that marks a copy made by `export`
AWAY = ".hidden-row"  # the end of a file's name while it is moved aside


def data_module(path, tables, users):
    """The parts of a module of rows' tables that can have a part beside the rows' own values: what `code` gives, with the
    tables left out and each other name that the scripts `users` take from it. A script that does anything with the module but
    take a name from it counts it whole."""
    name, used = os.path.basename(path).removesuffix(".py"), set()
    for user in users:
        with open(user) as f: tree = ast.parse(f.read())
        attributes = {id(n.value): n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == name}
        used |= set(attributes.values())
        if any(isinstance(n, ast.Name) and n.id == name and id(n) not in attributes or isinstance(n, ast.ImportFrom) and n.module == name
               for n in ast.walk(tree)): return file_sum(path)
    return code(path, tables, also=tuple(sorted(n for n in used if not re.fullmatch(tables, n))))


def text_sum(text): return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def file_sum(path):
    with open(path, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()


def is_copy(root): return os.path.isfile(os.path.join(root, COPY))


def present(root):
    """The repository's files, as paths from its root: git's tracked ones, or all that a folder without git has."""
    if os.path.exists(os.path.join(root, ".git")):
        every = subprocess.run(["git", "-C", root, "ls-files", "-z"], check=True, capture_output=True, text=True).stdout.split("\0")[:-1]
    else:
        every = [os.path.relpath(os.path.join(at, n), root) for at, folders, names in os.walk(root)
                 for n in names + [f for f in folders if os.path.islink(os.path.join(at, f))] if "__pycache__" not in at and n != COPY]
    return every


def keyed(root):
    """The repository's files that a row may read: those of `present` but for LEFT_OUT, and with what the links among them lead to."""
    every = present(root)
    found = {p for p in every if not LEFT_OUT.search(p)}
    real, ahead = os.path.realpath(root), [p for p in found if os.path.islink(os.path.join(root, p))]
    while ahead:
        path = ahead.pop()
        to = os.path.relpath(os.path.realpath(os.path.join(root, path)), real)
        if to == ".." or to.startswith("../"): raise SystemExit(f"{path} is a link that leads out of the repository, so no key can have what it names")
        its = {p for p in every if p == to or p.startswith(to + "/")} - found
        ahead += [p for p in its if os.path.islink(os.path.join(root, p))]
        found |= its
    return sorted(found)


def export(root, to, also=None, without=None):
    """A copy of the repository with the files of `keyed` and no others. A ground job, which stores no row, gets the files
    whose paths start with `also` too, and a job of rows loses those that start with `without`."""
    if os.path.lexists(to):
        if not is_copy(to): raise SystemExit(f"{to} is there already, and isn't a copy that a job of rows made")
        shutil.rmtree(to)
    files = [p for p in keyed(root) if not (without and p.startswith(without))]
    if also: files = sorted({*files, *(p for p in present(root) if p.startswith(also))})
    for path in files:
        at, new = os.path.join(root, path), os.path.join(to, path)
        os.makedirs(os.path.dirname(new), exist_ok=True)
        if os.path.lexists(at) and not os.path.isdir(at) or os.path.islink(at): shutil.copy2(at, new, follow_symlinks=False)
    with open(os.path.join(to, COPY), "w") as f: f.write("")
    print(f"the rows run on a copy with {len(files)} files of the repository: {to}", flush=True)


@functools.cache
def listing(root):
    """Each keyed file with what it is. A link counts by where it leads, and what is there is listed by itself."""
    found = {}
    for path in keyed(root):
        at = os.path.join(root, path)
        if os.path.islink(at): found[path] = f"link {os.readlink(at)}"
        elif os.path.isfile(at): found[path] = f"{'program' if os.access(at, os.X_OK) else 'file'} {file_sum(at)}"
        else: found[path] = "absent"
    return found


def crate_folders(paths):
    """The folders that hold a crate's root. A crate is read by a command that names it or one above it, so one that no row
    names is read by none, whether the scripts list it or not: the compiler's own front end, and the programs of tests."""
    return {m[1] for p in paths if (m := re.fullmatch(r"(.+)/src/(lib|main)\.rt", p))}


def owner(path, folders, stripped=(), shared=()):
    """The folder of `folders` that a file belongs to, the deepest one, or None: then every row has it in its key. `stripped`
    are starts that a path may have before such a folder, and `shared` folders whose files belong to all."""
    for start in stripped:
        if path.startswith(start): path = path.removeprefix(start); break
    if any(path.startswith(f + "/") for f in shared): return None
    while "/" in path:
        path = path.rsplit("/", 1)[0]
        if path in folders: return path
    return None


def tops(gone, every):
    """The fewest files and folders that hold the files `gone` and no other file of `every`, so that few have to be moved."""
    gone = set(gone)
    stays = set()
    for path in set(every) - gone:
        while "/" in path and (path := path.rsplit("/", 1)[0]) not in stays: stays.add(path)
    found = set()
    for path in gone:
        names = path.split("/")
        found.add(next((top for i in range(1, len(names)) if (top := "/".join(names[:i])) not in stays), path))
    return sorted(found)


@contextlib.contextmanager
def hidden(root, paths):
    """Moves these files and folders aside, so that whatever runs meanwhile can't read them."""
    away = []
    try:
        for path in paths:
            at = os.path.join(root, path)
            if os.path.lexists(at): os.rename(at, at + AWAY); away.append(at)
        yield
    finally:
        for at in away: os.rename(at + AWAY, at)


@functools.cache
def code(path, data=None, roots=(), cut=None, also=()):
    """The parts of a Python file that can have a part in running or judging a row, without comments and docstrings: the
    functions `roots` (all but `main`, if none are named), what stands at the top outside them, the names `also`, and each name
    that those reach.
    An assignment to a name that matches `data` is left out: those are the rows' tables, and a row's own value is in its key. So is
    everything, functions too, whose name matches `cut`: what only decides which job runs what, or where results are fetched."""
    with open(path) as f: tree = ast.parse(f.read())
    named, plain, todo = {}, [], []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): named.setdefault(node.name, []).append(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)]
            if not names: plain.append(node)
            for name in names: named.setdefault(name, []).append(node)
        elif not (isinstance(node, ast.If) and "__name__" in ast.dump(node.test)): plain.append(node)
    data, cut = data and re.compile(data), cut and re.compile(cut)
    todo = [*(roots or [n for n, its in named.items() if n != "main" and isinstance(its[0], (ast.FunctionDef, ast.ClassDef))]), *also]
    kept, seen = set(map(id, plain)), set()
    def reach(node):
        for it in ast.walk(node):
            if isinstance(it, ast.Name): todo.append(it.id)
    for node in plain: reach(node)
    while todo:
        name = todo.pop()
        if name in seen or (cut and cut.fullmatch(name)) or (data and data.fullmatch(name) and not isinstance(named.get(name, [None])[0], (ast.FunctionDef, ast.ClassDef))): continue
        seen.add(name)
        for node in named.get(name, []):
            if id(node) not in kept: kept.add(id(node)); reach(node)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Pass()]
    return text_sum("\n".join(ast.dump(node) for node in tree.body if id(node) in kept))


def environment():
    """What a step sees of the variables that name options, but for the paths of the tools, whose sums are in the key."""
    skip = ("RATTLE", "ANTT", "ANTT_CORE", "RATTLE_REAL", "RATTLE_STORE", "RATTLE_STORE_GB", "RATTLE_STORE_WAIT", "RATTLE_STORE_COMPARE")
    return sorted((k, v) for k, v in os.environ.items() if k.startswith(("RATTLE_", "ANTT_")) and k not in skip)


def image(): return [os.environ.get("ImageOS", ""), os.environ.get("ImageVersion", "")]


def plain(it):
    if isinstance(it, (set, frozenset)): return sorted(it)
    return repr(it)  # an address in it matches nothing, so the row runs


def key(parts): return text_sum(json.dumps([VERSION, image(), environment(), parts], default=plain, sort_keys=True))


def part(it): return text_sum(json.dumps(it, default=plain, sort_keys=True))[:12]


def age(entry, now=None): return (now or time.time()) - entry["date"]


def usable(entry, now=None):
    """Whether an entry has all that it needs to be taken, leaving its key aside."""
    try:
        return (entry["version"] == VERSION and isinstance(entry["key"], str) and isinstance(entry["run"], str) and bool(entry["steps"])
                and all(v.startswith("accepted") for v in entry["steps"].values()) and isinstance(entry["folders"], list)
                and {"head", "places", "all"} <= set(entry["judged"]) and -SKEW <= age(entry, now) <= MAX_AGE)
    except (KeyError, TypeError, AttributeError): return False


def judgement(lines, texts, outputs=()):
    """What was said of a row, for the next time that it runs: the lines that the scripts print for it, without the reasons, the
    place that was judged, and every place that the whole refusal names. The checker may print the errors of two modules in
    either order, so `same` asks of a place only that the other run's refusal names it too."""
    def tidy(text):
        for path, word in outputs: text = text.replace(path, word)
        return text
    head, places = [], set()
    for line in map(tidy, lines):
        if line.startswith("    |") or re.fullmatch(r"  \S.*: \d+ s", line) or ": from run " in line: continue
        if m := re.fullmatch(r"(refused (?:by|in) [^,]*?), at (\S+): (.*)", line): head.append(f"{m[1]}: {m[3]}"); places.add(m[2])
        elif m := re.fullmatch(r"    (\S+:\d+), ([^:]*): .*", line): places.add(m[1]); head.append(f"claim {m[2]}")
        elif m := re.fullmatch(r"(ok |BAD) ?(.*?): (.*)", line):
            said, premise = m[3], " (the premise is used)" * m[3].endswith("(the premise is used)")
            if "refused in " in said: said = said.split(": ")[0]
            head.append(f"{m[1].strip()} {m[2]}: {said}{premise}")
        elif re.match(r"accepted|refused |rings: |silent: |ALARM|BROKEN", line): head.append(line)
    every = {tidy(it) for text in texts for it in re.findall(r"--> (\S+?:\d+)", text)}
    return {"head": sorted(head), "places": sorted(places), "all": sorted(every)}


def same(old, new):
    """Whether a row that ran again says what its stored entry says: verdict, claim and place."""
    a, b = old["judged"], new["judged"]
    return (old["steps"] == new["steps"] and a["head"] == b["head"] and set(b["places"]) <= set(a["places"]) | set(a["all"])
            and set(a["places"]) <= set(b["places"]) | set(b["all"]))


def sample(run, names):
    """About 1 in 20 of the rows that could be taken, and at least one, by the run's number: the same ones each time."""
    ordered = sorted(names, key=lambda n: (text_sum(f"{run} {n}"), n))
    return ordered[:math.ceil(len(ordered) * SHARE)]
