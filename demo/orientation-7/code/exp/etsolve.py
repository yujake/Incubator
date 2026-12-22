'''etsolve.py -- E numerical experiment core (self-contained, deterministic).

Graph: tuple of n ints; bit j of adj[i] is 1 iff edge {i,j} in graph.

Provides:
  canonical(a): exact isomorphism-invariant canonical form
    (1-WL colour refinement + individualization refinement, minimum encoding).
  gen_labeled(n, k): all labelled n-vertex simple k-regular graphs with
    N(0) = {1,...,k} (wlog complete for isomorphism classes).
  classes(n, k): all isomorphism classes of n-vertex simple k-regular graphs
    (complement symmetry k <-> n-1-k used to reduce).
  weak_witness(a), strong_witness(a): exact decision, return a witness
    orientation list (per edge bit: 1 = min->max) or None, verified internally.
'''

import itertools
import random
import ethr


def complement(a):
    n = len(a)
    full = (1 << n) - 1
    return tuple(full ^ (1 << i) ^ a[i] for i in range(n))


def _refine(a, col):
    n = len(a)
    while True:
        keys = []
        for i in range(n):
            nb = [col[j] for j in range(n) if (a[i] >> j) & 1]
            nb.sort()
            keys.append((col[i], tuple(nb)))
        uniq = sorted(set(keys))
        nc = [uniq.index(x) for x in keys]
        if len(uniq) == len(set(col)):
            return nc
        col = nc


def canonical(a):
    n = len(a)
    best = [None]

    def rec(col):
        cls = {}
        for i, c in enumerate(col):
            cls.setdefault(c, []).append(i)
        big = [c for c in cls if len(cls[c]) > 1]
        if not big:
            order = [0] * n
            for i, c in enumerate(col):
                order[c] = i
            bits = []
            for i in range(n):
                ai = a[order[i]]
                for j in range(i + 1, n):
                    bits.append((ai >> order[j]) & 1)
            b = tuple(bits)
            if best[0] is None or b < best[0]:
                best[0] = b
            return
        c0 = min(big, key=lambda c: len(cls[c]))
        for v in cls[c0]:
            nc = list(col)
            nc[v] = max(col) + 1
            rec(_refine(a, nc))

    rec(_refine(a, [bin(x).count('1') for x in a]))
    return best[0]


def gen_labeled(n, k):
    adj = [0] * n
    deg = [k] * n
    for u in range(1, k + 1):
        adj[0] |= 1 << u
        adj[u] |= 1 << 0
        deg[u] -= 1
    deg[0] = 0
    res = []

    def rec(v):
        if v == n:
            res.append(tuple(adj))
            return
        need = deg[v]
        if need < 0:
            return
        later = [u for u in range(v + 1, n) if deg[u] > 0]
        if need > len(later):
            return
        for comb in itertools.combinations(later, need):
            for u in comb:
                deg[u] -= 1
                adj[v] |= 1 << u
                adj[u] |= 1 << v
            deg[v] = 0
            ok = True
            for u in range(v + 1, n):
                if deg[u] < 0 or deg[u] > n - 2 - v:
                    ok = False
                    break
            if ok:
                rec(v + 1)
            deg[v] = need
            for u in comb:
                deg[u] += 1
                adj[v] ^= 1 << u
                adj[u] ^= 1 << v

    rec(0)
    return res


def classes(n, k):
    if k < 0 or k > n - 1 or (n * k) % 2:
        return []
    if k > n - 1 - k:
        return [complement(g) for g in classes(n, n - 1 - k)]
    seen = {}
    for g in gen_labeled(n, k):
        c = canonical(g)
        if c not in seen:
            seen[c] = g
    return list(seen.values())


def _arcs(t):
    x, y, z = t
    return ([(x, y), (y, z), (z, x)], [(x, z), (z, y), (y, x)])


def counts(a, edges, orient):
    n = len(a)
    out = [0] * n
    for i, (u, v) in enumerate(edges):
        if orient[i]:
            out[u] |= 1 << v
        else:
            out[v] |= 1 << u
    cnt = [0] * n
    for t in ethr.triangles(a):
        x, y, z = t
        c1 = ((out[x] >> y) & 1) and ((out[y] >> z) & 1) and ((out[z] >> x) & 1)
        c2 = ((out[x] >> z) & 1) and ((out[z] >> y) & 1) and ((out[y] >> x) & 1)
        if c1 or c2:
            cnt[x] += 1
            cnt[y] += 1
            cnt[z] += 1
    return cnt


def k3_factors(n, tris):
    by_v = [[] for _ in range(n)]
    for idx, t in enumerate(tris):
        for v in t:
            by_v[v].append(idx)
    used = [False] * n
    cur = []
    res = []

    def rec():
        v = -1
        for i in range(n):
            if not used[i]:
                v = i
                break
        if v < 0:
            res.append(tuple(cur))
            return
        for idx in by_v[v]:
            t = tris[idx]
            if used[t[0]] or used[t[1]] or used[t[2]]:
                continue
            for x in t:
                used[x] = True
            cur.append(idx)
            rec()
            cur.pop()
            for x in t:
                used[x] = False

    rec()
    return res


def strong_witness(a):
    '''witness for c_D(v)=1 for all v, or None.
    Uses: a K3-factor + cyclic orientations + cross edges oriented by part order
    (never creates a new directed triangle); every candidate is verified by
    recomputing c_D from scratch.'''
    n = len(a)
    if n % 3:
        return None
    tris = ethr.triangles(a)
    if not tris:
        return None
    edges = ethr.edges_of(a)
    m = len(edges)
    for fac in k3_factors(n, tris):
        part = {}
        for j, idx in enumerate(fac):
            for v in tris[idx]:
                part[v] = j
        for choice in itertools.product((0, 1), repeat=len(fac)):
            assign = {}
            for j, idx in enumerate(fac):
                cyc = _arcs(tris[idx])[choice[j]]
                for (x, y) in cyc:
                    for i, (u, v) in enumerate(edges):
                        if (u, v) == (min(x, y), max(x, y)):
                            assign[i] = 1 if x < y else 0
                            break
            o = []
            for i, (u, v) in enumerate(edges):
                if i in assign:
                    o.append(assign[i])
                else:
                    o.append(1 if part[u] < part[v] else 0)
            if all(c == 1 for c in counts(a, edges, o)):
                return o
    return None


def weak_witness(a):
    n = len(a)
    tris = ethr.triangles(a)
    if not tris:
        return None
    by_v = [[] for _ in range(n)]
    for t in tris:
        for v in t:
            by_v[v].append(t)
    for v in range(n):
        if not by_v[v]:
            return None
    edges = ethr.edges_of(a)
    m = len(edges)
    rnd = random.Random(20261222)
    for _ in range(300):
        o = [rnd.getrandbits(1) for _ in range(m)]
        if min(counts(a, edges, o)) >= 1:
            return o
    eidx = {}
    for i, (u, v) in enumerate(edges):
        eidx[(u, v)] = i
    full = (1 << n) - 1

    def new_assign(assign, t, cyc):
        new = dict(assign)
        for (x, y) in cyc:
            if x < y:
                i2, val = eidx[(x, y)], 1
            else:
                i2, val = eidx[(y, x)], 0
            if i2 in new and new[i2] != val:
                return None
            new[i2] = val
        return new

    def dfs(covered, assign):
        if covered == full:
            o = [assign.get(i, 0) for i in range(m)]
            if min(counts(a, edges, o)) >= 1:
                return o
            return None
        v = 0
        while (covered >> v) & 1:
            v += 1
        for t in by_v[v]:
            for cyc in _arcs(t):
                new = new_assign(assign, t, cyc)
                if new is None:
                    continue
                nc = covered | (1 << t[0]) | (1 << t[1]) | (1 << t[2])
                r = dfs(nc, new)
                if r is not None:
                    return r
        return None

    return dfs(0, {})
