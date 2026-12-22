'''etlib.py -- E numerical experiment helpers: canonical form, k-regular class
enumeration, weak/strong triangle orientation exact decision (self-contained).

Graph representation: tuple of n ints, adj[i] bit j = 1 iff edge {i,j}.
'''

import itertools
import ethr


def complement(a):
    n = len(a)
    full = (1 << n) - 1
    return tuple(full ^ (1 << i) ^ a[i] for i in range(n))


def _cells(a):
    n = len(a)
    deg = [bin(x).count('1') for x in a]
    tri = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            if (a[i] >> j) & 1:
                c = bin(a[i] & a[j]).count('1')
                tri[i] += c
                tri[j] += c
    quad = [0] * n
    for v in range(n):
        nb = [j for j in range(n) if (a[v] >> j) & 1]
        c4 = 0
        for x in range(len(nb)):
            for y in range(x + 1, len(nb)):
                c4 += bin(a[nb[x]] & a[nb[y]]).count('1') - 1
        quad[v] = c4
    sig = [(deg[i], tri[i], quad[i]) for i in range(n)]
    uniq = sorted(set(sig))
    col = [uniq.index(s) for s in sig]
    while True:
        key = [(col[i], tuple(sorted(col[j] for j in range(n) if (a[i] >> j) & 1))) for i in range(n)]
        u2 = sorted(set(key))
        nc = [u2.index(k) for k in key]
        if len(set(nc)) == len(set(col)):
            col = nc
            break
        col = nc
    cells = {}
    for i in range(n):
        cells.setdefault(col[i], []).append(i)
    return [cells[c] for c in sorted(cells)]


_CAN = {}


def canonical(a):
    got = _CAN.get(a)
    if got is not None:
        return got
    n = len(a)
    deg = [bin(x).count('1') for x in a]
    if all(d == 0 for d in deg):
        r = tuple([0] * (n * (n - 1) // 2))
    elif all(d == n - 1 for d in deg):
        r = tuple([1] * (n * (n - 1) // 2))
    else:
        cells = _cells(a)
        best = [None]
        order = []

        def rec(ci):
            if ci == len(cells):
                bits = []
                for i in range(n):
                    ai = a[order[i]]
                    for j in range(i + 1, n):
                        bits.append((ai >> order[j]) & 1)
                b = tuple(bits)
                if best[0] is None or b < best[0]:
                    best[0] = b
                return
            for perm in itertools.permutations(cells[ci]):
                order.extend(perm)
                rec(ci + 1)
                del order[len(order) - len(perm):]

        rec(0)
        r = best[0]
    if len(_CAN) > 300000:
        _CAN.clear()
    _CAN[a] = r
    return r


def cycle_classes(n):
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


def classes(n, k):
    if k < 0 or k > n - 1 or (n * k) % 2:
        return []
    if k > n - 1 - k:
        return [complement(g) for g in classes(n, n - 1 - k)]
    if k == 0:
        return [tuple([0] * n)]
    if k == 1:
        return [ethr.adj_from_edges(n, [(2 * i, 2 * i + 1) for i in range(n // 2)])]
    if k == 2:
        return cycle_classes(n)
    g0 = ethr.seed_graph(n, k)
    seen = {canonical(g0): g0}
    frontier = [g0]
    while frontier:
        nxt = []
        for g in frontier:
            for h in ethr.switch_neighbors(g):
                c = canonical(h)
                if c not in seen:
                    seen[c] = h
                    nxt.append(h)
        frontier = nxt
    return list(seen.values())


def _cyc_opts(t):
    x, y, z = t
    return ([(x, y), (y, z), (z, x)], [(x, z), (z, y), (y, x)])


def _getd(d, u, v):
    key = (u, v) if u < v else (v, u)
    if key not in d:
        return None
    return d[key] if u < v else 1 - d[key]


def _setd(d, u, v):
    key = (u, v) if u < v else (v, u)
    d[key] = 1 if u < v else 0


def weak_exists(a):
    n = len(a)
    tris = ethr.triangles(a)
    if not tris:
        return False
    by_v = [[] for _ in range(n)]
    for t in tris:
        for v in t:
            by_v[v].append(t)
    for v in range(n):
        if not by_v[v]:
            return False
    full = (1 << n) - 1
    d = {}

    def dfs(covered):
        if covered == full:
            return True
        v = 0
        while (covered >> v) & 1:
            v += 1
        for t in by_v[v]:
            for cyc in _cyc_opts(t):
                added = []
                ok = True
                for (u, w) in cyc:
                    g = _getd(d, u, w)
                    if g is None:
                        _setd(d, u, w)
                        added.append((u, w))
                    elif g == 0:
                        ok = False
                        break
                if ok:
                    nc = covered | (1 << t[0]) | (1 << t[1]) | (1 << t[2])
                    if dfs(nc):
                        return True
                for (u, w) in added:
                    key = (u, w) if u < w else (w, u)
                    del d[key]
        return False

    return dfs(0)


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
            if any(used[x] for x in t):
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


def _dpll(clauses, assign):
    while True:
        changed = False
        for cl in clauses:
            sat = False
            un = []
            for (v, val) in cl:
                if v in assign:
                    if assign[v] == val:
                        sat = True
                        break
                else:
                    un.append((v, val))
            if sat:
                continue
            if not un:
                return False
            if len(un) == 1:
                assign[un[0][0]] = un[0][1]
                changed = True
        if not changed:
            break
    for cl in clauses:
        if not any(assign.get(v) == val for (v, val) in cl):
            break
    else:
        return True
    for cl in clauses:
        if not any(assign.get(v) == val for (v, val) in cl):
            for (v, val) in cl:
                if v not in assign:
                    for tv in (0, 1):
                        a2 = dict(assign)
                        a2[v] = tv
                        if _dpll(clauses, a2):
                            return True
                    return False
    return True


def strong_exists(a):
    n = len(a)
    if n % 3:
        return False
    tris = ethr.triangles(a)
    if not tris:
        return False
    facs = k3_factors(n, tris)
    if not facs:
        return False
    edges = ethr.edges_of(a)
    eidx = {(u, v): i for i, (u, v) in enumerate(edges)}
    for fac in facs:
        fset = set(fac)
        clauses = []
        for i in range(len(tris)):
            if i in fset:
                continue
            t = tris[i]
            for cyc in _cyc_opts(t):
                cl = []
                for (x, y) in cyc:
                    if x < y:
                        cl.append((eidx[(x, y)], 0))
                    else:
                        cl.append((eidx[(y, x)], 1))
                clauses.append(cl)
        for choice in itertools.product((0, 1), repeat=len(fac)):
            assign = {}
            ok = True
            for j, idx in enumerate(fac):
                cyc = _cyc_opts(tris[idx])[choice[j]]
                for (x, y) in cyc:
                    if x < y:
                        idx2, val = eidx[(x, y)], 1
                    else:
                        idx2, val = eidx[(y, x)], 0
                    if idx2 in assign and assign[idx2] != val:
                        ok = False
                        break
                    assign[idx2] = val
                if not ok:
                    break
            if not ok:
                continue
            if _dpll(clauses, assign):
                return True
    return False
