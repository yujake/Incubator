#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1 exhaustive exact check: perfect triangle factors in dense regular graphs.

Scope of the claim checked here (finite, all cells):
  n in {6,9,12} with n % 3 == 0, and n = 15 for k in {12,14};
  k ranges over all values with 2n/3 <= k <= n-1 and n*k even.
  For every connected k-regular simple graph G on n vertices: G has a perfect
  triangle factor (n/3 pairwise vertex-disjoint triangles covering V(G)).
  n = 15, k = 10 is NOT enumerated here (complement degree 4 on 15 vertices);
  it is reported as too_large and is outside the scope of this claim.

Every decision is exact (backtracking exact cover over triangle systems; no heuristics,
no sampling).  Graph enumeration is complete up to isomorphism:
  * complement degree d = n-1-k <= 1 : K_n / K_n minus a perfect matching (1 graph each);
  * d = 2 : the complement is 2-regular, i.e. a disjoint union of cycles; isomorphism
    classes of 2-regular graphs correspond bijectively to the partitions of n into
    parts >= 3, so one graph per such partition;
  * d = 3 (n = 12, k = 8) : orderly generation of all cubic graphs on 12 vertices with
    residual-symmetry breaking (see gen_regular), then complementation;
  * d >= 4 : not enumerated (recorded as too_large).
"""
import sys, json, time

T0 = time.time()


def jline(tag, obj):
    print(tag + ": " + json.dumps(obj, sort_keys=True, ensure_ascii=False), flush=True)


def pc(x):
    return bin(x).count("1")


def eg_ok(seq):
    """Erdos-Gallai feasibility test for a simple-graph degree sequence."""
    seq = sorted((s for s in seq if s > 0), reverse=True)
    m = len(seq)
    if any(d > m - 1 for d in seq):
        return False
    if sum(seq) % 2:
        return False
    pref = 0
    for k in range(1, m + 1):
        pref += seq[k - 1]
        rhs = k * (k - 1) + sum(min(seq[j - 1], k) for j in range(k + 1, m + 1))
        if pref > rhs:
            return False
    return True


def edges_of(adj):
    n = len(adj)
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def comp(n, adj):
    full = (1 << n) - 1
    return tuple((full & ~adj[v]) & ~(1 << v) for v in range(n))


def mk(n, edges):
    adj = [0] * n
    for u, v in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return tuple(adj)


def connected(n, adj):
    seen = 1
    fr = 1
    while fr:
        nf = 0
        f = fr
        while f:
            v = (f & -f).bit_length() - 1
            f &= f - 1
            nf |= adj[v]
        nf &= ~seen
        seen |= nf
        fr = nf
    return seen == (1 << n) - 1


def all_tris(n, adj, mask):
    vs = [v for v in range(n) if (mask >> v) & 1]
    out = []
    for a in range(len(vs)):
        u = vs[a]
        nb = adj[u] & mask
        for b in range(a + 1, len(vs)):
            v = vs[b]
            if not (nb >> v) & 1:
                continue
            cm = adj[u] & adj[v] & mask
            for c in range(b + 1, len(vs)):
                w = vs[c]
                if (cm >> w) & 1:
                    out.append((u, v, w))
    return out


def tri_factor(n, adj, mask):
    """Exact cover of `mask` by vertex-disjoint triangles; returns witness list or None."""
    tbv = {}
    for t in all_tris(n, adj, mask):
        for x in t:
            tbv.setdefault(x, []).append(t)
    memo = set()

    def rec(m):
        if m == 0:
            return []
        if m in memo:
            return None
        v = (m & -m).bit_length() - 1
        for t in tbv.get(v, ()):
            tm = (1 << t[0]) | (1 << t[1]) | (1 << t[2])
            if tm & m != tm:
                continue
            r = rec(m & ~tm)
            if r is not None:
                return [t] + r
        memo.add(m)
        return None

    return rec(mask)


def partitions_min3(total):
    out = []

    def rec(rem, mxp, cur):
        if rem == 0:
            out.append(tuple(cur))
            return
        p = min(mxp, rem)
        while p >= 3:
            if rem - p == 0 or rem - p >= 3:
                cur.append(p)
                rec(rem - p, p, cur)
                cur.pop()
            p -= 1

    rec(total, total, [])
    return out


def graphs_comp_deg(n, d):
    """All n-vertex graphs with k = n-1-d regular, complete up to iso, for d <= 2."""
    if d == 0:
        return [comp(n, mk(n, []))]
    if d == 1:
        if n % 2:
            return []
        return [comp(n, mk(n, [(v, v + 1) for v in range(0, n, 2)]))]
    if d == 2:
        res = []
        for part in partitions_min3(n):
            es = []
            s = 0
            for p in part:
                cyc = list(range(s, s + p))
                for i in range(p):
                    a, b = cyc[i], cyc[(i + 1) % p]
                    es.append((min(a, b), max(a, b)))
                s += p
            res.append(comp(n, mk(n, es)))
        return res
    raise ValueError("d>2 not analytic: %d" % d)


def gen_regular(n, d):
    """Orderly generation of all d-regular simple graphs on {0..n-1}.

    Vertices are processed in order; at step i the set N(i) subset of {j>i : res[j]>0}
    is chosen.  Two future vertices with the same past neighbourhood are interchangeable,
    so only one representative per orbit of the residual symmetry group (product of
    symmetric groups on the past-neighbourhood classes) is generated; feasibility of the
    remaining degree sequence is checked by Erdos-Gallai.  Every isomorphism class is
    thus generated at least once (duplicates, if any, are removed by dedupe()).
    """
    adj = [0] * n
    res = [d] * n
    out = []

    def feasible(i):
        seq = res[i:]
        if any(s > n - 1 - i for s in seq):
            return False
        return eg_ok(seq)

    def rec(i):
        if i == n:
            out.append(tuple(adj))
            return
        need = res[i]
        if need == 0:
            rec(i + 1)
            return
        cand = [j for j in range(i + 1, n) if res[j] > 0]
        if len(cand) < need:
            return
        pmask = (1 << i) - 1
        cmap = {}
        for j in cand:
            cmap.setdefault(adj[j] & pmask, []).append(j)
        cls = [cmap[k] for k in sorted(cmap)]
        suf = [0] * (len(cls) + 1)
        for t in range(len(cls) - 1, -1, -1):
            suf[t] = suf[t + 1] + len(cls[t])
        old = adj[i]
        chosen = []

        def go(ci, rem):
            if rem == 0:
                picks = []
                for cl, c in chosen:
                    picks.extend(cl[:c])
                m = 0
                for j in picks:
                    m |= 1 << j
                adj[i] = old | m
                for j in picks:
                    adj[j] |= 1 << i
                    res[j] -= 1
                res[i] = 0
                if feasible(i + 1):
                    rec(i + 1)
                for j in picks:
                    adj[j] &= ~(1 << i)
                    res[j] += 1
                adj[i] = old
                res[i] = need
                return
            if ci == len(cls) or suf[ci] < rem:
                return
            cl = cls[ci]
            for c in range(min(len(cl), rem), -1, -1):
                if rem - c > suf[ci + 1]:
                    continue
                chosen.append((cl, c))
                go(ci + 1, rem - c)
                chosen.pop()

        go(0, need)

    rec(0)
    return out


def canon_key(n, adj):
    degs = tuple(sorted(pc(adj[v]) for v in range(n)))
    tri = tuple(sorted(sum(pc(adj[v] & adj[u]) for u in range(n) if (adj[v] >> u) & 1)
                       for v in range(n)))
    nd = []
    for v in range(n):
        lst = []
        a = adj[v]
        while a:
            u = (a & -a).bit_length() - 1
            a &= a - 1
            lst.append(pc(adj[u]))
        nd.append(tuple(sorted(lst)))
    return (degs, tri, tuple(sorted(nd)))


def isomorphic(n, a1, a2):
    if a1 == a2:
        return True
    d1 = [pc(a1[v]) for v in range(n)]
    d2 = [pc(a2[v]) for v in range(n)]
    if sorted(d1) != sorted(d2):
        return False
    cand = {v: [w for w in range(n) if d2[w] == d1[v]] for v in range(n)}
    order = sorted(range(n), key=lambda v: len(cand[v]))
    mp = {}
    used = set()

    def bt(i):
        if i == n:
            return True
        v = order[i]
        for w in cand[v]:
            if w in used:
                continue
            ok = True
            for u, wu in mp.items():
                if ((a1[v] >> u) & 1) != ((a2[w] >> wu) & 1):
                    ok = False
                    break
            if ok:
                mp[v] = w
                used.add(w)
                if bt(i + 1):
                    return True
                del mp[v]
                used.discard(w)
        return False

    return bt(0)


def dedupe(n, graphs):
    buckets = {}
    for adj in graphs:
        key = canon_key(n, adj)
        b = buckets.setdefault(key, [])
        if not any(isomorphic(n, adj, r) for r in b):
            b.append(adj)
    return [g for b in buckets.values() for g in b]


CELLS = [(6, 4), (6, 5), (9, 6), (9, 8), (12, 8), (12, 9), (12, 10), (12, 11),
         (15, 12), (15, 14)]
KNOWN_CUBIC = {4: 1, 6: 2, 8: 5, 10: 19}


def main():
    selfcheck = {}
    for n in (4, 6, 8, 10):
        raw = gen_regular(n, 3)
        gs = dedupe(n, raw)
        selfcheck["cubic_n%d" % n] = {"labelings": len(raw),
                                      "iso_classes": len(gs),
                                      "known_count": KNOWN_CUBIC[n]}
        jline("PROGRESS", {"selfcheck": "cubic n=%d (orderly generator)" % n,
                           "iso_classes": len(gs), "known": KNOWN_CUBIC[n]})
    for n in (9, 12):
        a = len(graphs_comp_deg(n, 2))
        b = len(dedupe(n, gen_regular(n, 2)))
        selfcheck["two_reg_n%d" % n] = {"partitions_min3": a, "generator_iso_classes": b}
        jline("PROGRESS", {"selfcheck": "2-regular n=%d" % n,
                           "partitions_min3": a, "generator_iso_classes": b})

    cells = []
    for (n, k) in CELLS:
        d = n - 1 - k
        t0 = time.time()
        if d <= 2:
            graphs = graphs_comp_deg(n, d)
            how = "analytic, complement is %d-regular (partition of n into cycles / matching)" % d
        elif d == 3:
            raw = gen_regular(n, 3)
            graphs = dedupe(n, raw)
            how = ("orderly generation on the complement (degree 3): %d labelings, "
                   "%d iso classes" % (len(raw), len(graphs)))
        else:
            cells.append({"n": n, "k": k, "status": "too_large_out_of_scope",
                          "reason": ("complement degree %d on %d vertices: iso-class count "
                                     "far beyond this run's budget; not enumerated, so this "
                                     "cell is outside the scope of the claim" % (d, n))})
            jline("PROGRESS", {"cell": [n, k], "status": "too_large_out_of_scope"})
            continue
        conn = [g for g in graphs if connected(n, g)]
        verdict = "EMPTY"
        cex = None
        if conn:
            verdict = "ALL_TRUE"
            for g in conn:
                if tri_factor(n, g, (1 << n) - 1) is None:
                    verdict = "COUNTEREXAMPLE"
                    cex = {"n": n, "k": k, "edges": edges_of(g),
                           "note": "connected k-regular graph with no perfect triangle factor"}
                    break
        rec = {"n": n, "k": k, "status": verdict, "num_graphs": len(graphs),
               "num_connected": len(conn), "how": how,
               "seconds": round(time.time() - t0, 3)}
        if cex is not None:
            rec["counterexample"] = cex
        cells.append(rec)
        jline("PROGRESS", {"cell": [n, k], "status": verdict,
                           "graphs": len(graphs), "connected": len(conn),
                           "seconds": rec["seconds"]})

    for c in cells:
        print("CELL n=%d k=%d status=%s graphs=%s connected=%s secs=%s"
              % (c["n"], c["k"], c["status"], c.get("num_graphs"),
                 c.get("num_connected"), c.get("seconds")), flush=True)

    bad = [c for c in cells if c["status"] == "COUNTEREXAMPLE"]
    covered = [c for c in cells if c["status"] != "too_large_out_of_scope"]
    if bad:
        result = "refutes"
    elif any(c["status"] not in ("ALL_TRUE", "EMPTY") for c in covered):
        result = "inconclusive"
    else:
        result = "supports"

    res = {
        "result": result,
        "bound": ("n in {6,9,12}: every k with 2n/3<=k<=n-1 and nk even (8 cells, all "
                  "connected k-regular graphs up to iso); n=15: k=12,14 (2 cells); "
                  "n=15,k=10 too_large (not enumerated, outside the claim's scope)"),
        "strategy": ("complement enumeration (analytic for complement degree <=2, orderly "
                     "generation with residual-symmetry breaking + iso dedupe for degree 3) "
                     "+ exact backtracking exact-cover decision for perfect triangle factors"),
        "scaling": {"per_cell_seconds": {"%d/%d" % (c["n"], c["k"]): c.get("seconds")
                                         for c in cells},
                    "selfcheck": selfcheck},
        "cells": cells,
        "total_seconds": round(time.time() - T0, 3),
    }
    if bad:
        res["counterexample"] = bad[0]["counterexample"]
    jline("REPRO_RESULT", res)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        jline("SCRIPT_ERROR", {"type": type(exc).__name__, "msg": str(exc)})
        raise
