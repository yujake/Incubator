'''etrun.py -- helpers for E small-n exhaustive experiments.

Graph: tuple of n ints, bit j of adj[i] is 1 iff edge {i,j} in the graph.
Provides: K_of, iso (exact iso test), classes_bfs (all iso classes of
n-vertex k-regular graphs via 2-switch BFS), brute (all orientations),
analyse (per (n,k) counts of connected bridgeless graphs with weak/strong
triangle orientation).
'''

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ethr
import etsolve


def K_of(n):
    return [k for k in range(2, n) if (n * k) % 2 == 0]


def _wl(g):
    n = len(g)
    col = [bin(x).count('1') for x in g]
    while True:
        keys = []
        for i in range(n):
            nb = tuple(sorted(col[j] for j in range(n) if (g[i] >> j) & 1))
            keys.append((col[i], nb))
        uniq = sorted(set(keys))
        nc = [uniq.index(x) for x in keys]
        if len(set(nc)) == len(set(col)):
            return nc
        col = nc


def iso(g, h):
    n = len(g)
    cg = _wl(g)
    ch = _wl(h)
    if sorted(cg) != sorted(ch):
        return False
    cand = [[j for j in range(n) if ch[j] == cg[i]] for i in range(n)]
    order = sorted(range(n), key=lambda i: len(cand[i]))
    mp = {}
    used = [False] * n

    def rec(k):
        if k == n:
            return True
        i = order[k]
        for j in cand[i]:
            if used[j]:
                continue
            ok = True
            for u, v in mp.items():
                if ((g[i] >> u) & 1) != ((h[j] >> v) & 1):
                    ok = False
                    break
            if ok:
                mp[i] = j
                used[j] = True
                if rec(k + 1):
                    return True
                used[j] = False
                del mp[i]
        return False

    return rec(0)


def _cycle_classes(n):
    out = []

    def parts(rem, mx):
        if rem == 0:
            yield []
            return
        for p in range(min(rem, mx), 2, -1):
            for rest in parts(rem - p, p):
                yield [p] + rest

    for pt in parts(n, n):
        es = []
        base = 0
        for p in pt:
            for i in range(p):
                es.append((base + i, base + (i + 1) % p))
            base += p
        out.append(ethr.adj_from_edges(n, es))
    return out


def classes_bfs(n, k):
    if k < 0 or k > n - 1 or (n * k) % 2:
        return []
    if k > n - 1 - k:
        return [etsolve.complement(g) for g in classes_bfs(n, n - 1 - k)]
    if k == 0:
        return [tuple([0] * n)]
    if k == 2:
        return _cycle_classes(n)
    reps = [ethr.seed_graph(n, k)]
    i = 0
    while i < len(reps):
        for h in ethr.switch_neighbors(reps[i]):
            if not any(iso(h, r) for r in reps):
                reps.append(h)
        i += 1
    return reps


def brute(g):
    edges = ethr.edges_of(g)
    m = len(edges)
    weak = False
    strong = False
    for mask in range(1 << m):
        o = [(mask >> i) & 1 for i in range(m)]
        cnt = etsolve.counts(g, edges, o)
        if all(c >= 1 for c in cnt):
            weak = True
        if all(c == 1 for c in cnt):
            strong = True
        if weak and strong:
            break
    return weak, strong


def analyse(n, k, brute_limit=14):
    cls = classes_bfs(n, k)
    ncb = 0
    nw = 0
    ns = 0
    bf = 0
    bfbad = 0
    for g in cls:
        if not ethr.is_connected(g):
            continue
        if not ethr.is_bridgeless(g):
            continue
        ncb += 1
        w = etsolve.weak_witness(g) is not None
        s = etsolve.strong_witness(g) is not None
        nw += int(w)
        ns += int(s)
        m = len(ethr.edges_of(g))
        if m <= brute_limit:
            bw, bs = brute(g)
            bf += 1
            if bw != w or bs != s:
                bfbad += 1
    return {'n': n, 'k': k, 'classes': len(cls), 'connected_bridgeless': ncb,
            'with_weak': nw, 'with_strong': ns,
            'brute_checked': bf, 'brute_mismatch': bfbad}


def analyse_n(n, brute_limit=14):
    out = {}
    for k in K_of(n):
        out[k] = analyse(n, k, brute_limit)
    return out
