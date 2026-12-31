# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""declared-words.py ORDINARY PROVED [SKIPPED...]: each adapter of a declared C function in the ordinary build (`adapters::pushed::call`)
is in the proved build's file (`declared_adapter`, which the theorem is about) word for word. The proved file has no
symbols, so the words are searched for. The words that depend on the layout (`bl`, and a distance after a jump) are left
out of the match, and each `bl` must reach a call routine. SKIPPED names functions that aren't compared: the ordinary
build makes a smaller frame for one that returns nothing, so its adapter's words differ (both are right)."""
import struct, subprocess, sys

def words(path):
    data = open(path, 'rb').read()
    return data, struct.unpack('<%dI' % (len(data) // 4), data[:len(data) // 4 * 4])

def symbols(path):
    out = subprocess.run(['nm', '-n', path], capture_output=True, text=True, check=True).stdout
    return [(int(l.split()[0], 16), l.split(None, 2)[2]) for l in out.splitlines() if l[:1] == '0']

CALL_C = [0xD1018084, 0xA900789D, 0xA9011483, 0xA902348C]
if len(sys.argv) < 3:
    sys.exit("usage: declared-words.py ORDINARY PROVED [SKIPPED...]")
skipped = sys.argv[3:]
ordinary, proved = sys.argv[1], sys.argv[2]
_, o = words(ordinary)
_, p = words(proved)
table = symbols(ordinary)
bad = 0
names = [s[len('main::'):-len('::adapter')] for _, s in table if s.startswith('main::') and s.endswith('::adapter')]
if not names:
    sys.exit(f'{ordinary}: no adapters')

def adapter(name):
    """The words of the ordinary build's adapter of `name`, and which of them depend on the layout."""
    i = next(i for i, (_, s) in enumerate(table) if s == f'main::{name}::adapter')
    start, end = (table[i][0] - 0x100000000) // 4, (table[i + 1][0] - 0x100000000) // 4
    a = list(o[start:end])
    while a and a[-1] == 0:
        a.pop()
    free = {k for k, w in enumerate(a) if w >> 26 == 0x25}            # bl
    # `br x16` or `b .+8` followed by the distance that the ldrsw before it reads
    free |= {k for k in range(1, len(a)) if a[k - 1] in (0xD61F0200, 0x14000002)}
    return a, free

def same(a, free):
    """The words apart from those of the layout, which functions of one shape share."""
    return [None if k in free else w for k, w in enumerate(a)]

shapes = [same(*adapter(name)) for name in names if name not in skipped]
for name in names:
    if name in skipped:
        print(f'{name}: not compared')
        continue
    a, free = adapter(name)
    # how many adapters are this one but for the layout: the proved file has each of them once
    peers = shapes.count(same(a, free))
    def matches(at, k):
        return p[at + k] == a[k] or (k in free and (p[at + k] >> 26 == 0x25) == (a[k] >> 26 == 0x25))
    found = [at for at in range(len(p) - len(a)) if p[at] == a[0] and all(matches(at, k) for k in range(len(a)))]
    near = max(range(len(p) - len(a)), key=lambda at: sum(p[at + k] == a[k] for k in range(len(a))) if p[at] == a[0] else 0)
    if len(found) != peers:
        bad = 1
        diff = [(k, hex(a[k]), hex(p[near + k])) for k in range(len(a)) if not matches(near, k)]
        print(f'{name}: {len(a)} words, {len(found)} matches for {peers}; nearest differs at {len(diff)}: {diff[:12]}')
        continue
    for at, k in ((at, k) for at in found for k in sorted(free)):
        if a[k] >> 26 == 0x25:
            d = p[at + k] & 0x3FFFFFF
            to = at + k + (d - (1 << 26) if d >> 25 else d)
            if list(p[to:to + 4]) != CALL_C:
                bad = 1
                print(f'{name}: the bl does not reach the call routine')
    alike = f' ({peers} adapters of this shape)' if peers > 1 else ''
    print(f'{name}: {len(a)} words, same but {len(free)} layout words {sorted(free)}{alike}')
sys.exit(bad)
