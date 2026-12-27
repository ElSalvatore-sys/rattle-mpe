#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""rows.py: when a wrong variant's result may be taken from an earlier run, and the check on that.

A row is one wrong variant, or one of prove.py's functions that try several. Its key has everything that decides what the check
says of it: the compiler and AnTT, the code that runs and judges it, the row itself, and the text of every folder that its
steps can read, before the change. The changed text is that text, the row and the code, so an equal key means the very same
check. Which folders that is comes from the commands of the real run, not from a list that somebody keeps.

Where in doubt the row runs. About 1 in 20 of those that could be taken runs all the same, and has to say what it said.

ci_proofs.py has what knows the scripts. This file has no knowledge of them."""
import ast, functools, hashlib, json, math, os, re, time

VERSION = 1  # of the key and the stored entry. Another number takes nothing.
MAX_AGE = 30 * 24 * 3600  # seconds since the row last ran
SHARE = 0.05
SKEW = 3600  # seconds that the clocks of two runners may differ


def text_sum(text): return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def file_sum(path):
    with open(path, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()


@functools.cache
def folder_sum(path):
    """Every file in it, links followed. Python and Markdown files aren't read by any step, and the code that runs a row is in
    the key by itself."""
    if not os.path.exists(path): return "absent"
    if os.path.isfile(path): return file_sum(path)
    h = hashlib.sha256()
    for at, folders, names in os.walk(path, followlinks=True):
        folders[:] = sorted(f for f in folders if f not in ("__pycache__", "target"))
        for name in sorted(names):
            if name.endswith((".py", ".pyc", ".md")): continue
            file = os.path.join(at, name)
            h.update(f"{os.path.relpath(file, path)}\0{file_sum(file) if os.path.exists(file) else 'absent'}\n".encode())
    return h.hexdigest()


@functools.cache
def code(path, data=None, roots=()):
    """The parts of a Python file that can have a part in running or judging a row, without comments and docstrings: the
    functions `roots` (all but `main`, if none are named), what stands at the top outside them, and each name that those reach.
    An assignment to a name that matches `data` is left out: those are the rows' tables, and a row's own value is in its key."""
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
    data = data and re.compile(data)
    todo = list(roots) or [n for n, its in named.items() if n != "main" and isinstance(its[0], (ast.FunctionDef, ast.ClassDef))]
    kept, seen = set(map(id, plain)), set()
    def reach(node):
        for it in ast.walk(node):
            if isinstance(it, ast.Name): todo.append(it.id)
    for node in plain: reach(node)
    while todo:
        name = todo.pop()
        if name in seen or (data and data.fullmatch(name) and not isinstance(named.get(name, [None])[0], (ast.FunctionDef, ast.ClassDef))): continue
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


def key(parts):
    def plain(it):
        if isinstance(it, (set, frozenset)): return sorted(it)
        return repr(it)  # an address in it matches nothing, so the row runs
    return text_sum(json.dumps([VERSION, image(), environment(), parts], default=plain, sort_keys=True))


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
