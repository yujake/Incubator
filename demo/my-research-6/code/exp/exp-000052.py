#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D2 v2 (supersedes exp:000043 = code/exp/e_d2_absorption.py).

Exact, exhaustive check of the two dense-region premises on ALL small dense regular
graphs with n <= 13.  Cells are COMPUTED by the program (not transcribed by hand):
  4 <= n <= 13, n % 3 in {1,2}, k = ceil(2n/3) .. n-1, and n*k even.
The k values killed by the parity condition are recorded (REPRO_RESULT.dropped_parity
and per-cell dropped_k) -- that field is the one V asked for in finding 4 of u-000076.

All cells satisfy d = n-1-k in {0,1,2}:  for n<=13, k>=ceil(2n/3) gives d<=3 only for
n=13,k=9, and that cell is removed by n*k even, so d<=2 everywhere.  Hence the
enumeration is analytic and complete: iso classes of d-regular graphs on n vertices are
  d=0: 1 class (empty graph, its complement is K_n);
  d=1: 1 class (a perfect matching, n even);
  d=2: one class per partition of n into parts >= 3 (a 2-regular graph is a disjoint
       union of cycles, and its iso class is exactly the multiset of cycle lengths).
Complementation is a bijection on iso classes, so complementing every d-regular class
yields every k-regular class exactly once.

Two decisions per graph, both COMPLETE (no heuristic, no sampling, no time cut-off):
  (A) orientation with every vertex on a directed triangle  <->  a pairwise
      orientation-consistent family of directed triangles covering all vertices.
      Complete backtracking (branch on the uncovered vertex with the fewest consistent
      triangles), witness verified vertex by vertex; brute force over all 2^|E|
      orientations as an independent cross-check on the small cells.
  (B) absorption: enumerate EVERY S of size 1 (n%3==1) or 2 (n%3==2); require that
      G-S has a perfect triangle factor T and that some triangle of T contains at
      least two neighbours (in G) of some v in S.  Triangle factor decided by bitmask
      exact cover in TWO independent implementations that are cross-checked per call.
"""
import sys, json, time, itertools

T0 = time.time()


def jline(tag, obj):
    print(tag + ": " + json.dumps(obj, sort_keys=True, ensure_ascii=False), flush=True)


def pc(x):
    return bin(x).count("1")


def mk(n, edges):
    adj = [0] * n
    for u, v in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return tuple(adj)


def comp(n, adj):
    full = (1 << n) - 1
    return tuple((full & ~adj[v]) & ~(1 << v) for v in range(n))


def connected(n, adj):
    seen = 1
    frontier = 1
    while frontier:
        nxt = 0
        f = frontier
        while f:
            v = (f & -f).bit_length() - 1
            f &= f - 1
            nxt |= adj[v]
        nxt &= ~seen
        seen |= nxt
        frontier = nxt
    return seen == (1 << n) - 1


def assert_reg_simple(n, adj, k):
    for v in range(n):
        if (adj[v] >> v) & 1:
            raise AssertionError("self loop at %d (n=%d k=%d)" % (v, n, k))
        if pc(adj[v]) != k:
            raise AssertionError("deg %d != k=%d at %d (n=%d)" % (pc(adj[v]), k, v, n))
        for u in range(n):
            if ((adj[v] >> u) & 1) != ((adj[u] >> v) & 1):
                raise AssertionError("asymmetric %d-%d (n=%d)" % (u, v, n))


def edges_of(n, adj):
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def partitions_min3(total):
    out = []

    def rec(rem, mx, cur):
        if rem == 0:
            out.append(tuple(cur))
            return
        p = min(mx, rem)
        while p >= 3:
            cur.append(p)
            rec(rem - p, p, cur)
            cur.pop()
            p -= 1

    rec(total, total, [])
    return out


def graphs_d(n, d):
    """All d-regular simple graphs on n vertices up to isomorphism, d <= 2."""
    if d == 0:
        return [mk(n, [])]
    if d == 1:
        if n % 2:
            return []
        return [mk(n, [(i, i + 1) for i in range(0, n, 2)])]
    if d == 2:
        res = []
        for part in partitions_min3(n):
            es = []
            s = 0
            for p in part:
                for i in range(p):
                    a, b = s + i, s + (i + 1) % p
                    es.append((min(a, b), max(a, b)))
                s += p
            res.append(mk(n, es))
        return res
    raise ValueError("d=%d is not analytic here" % d)


def tri_list(n, adj, mask):
    vs = [v for v in range(n) if (mask >> v) & 1]
    out = []
    for i in range(len(vs)):
        u = vs[i]
        for j in range(i + 1, len(vs)):
            v = vs[j]
            if not (adj[u] >> v) & 1:
                continue
            for l in range(j + 1, len(vs)):
                w = vs[l]
                if (adj[u] >> w) & 1 and (adj[v] >> w) & 1:
                    out.append((u, v, w))
    return out


def cover_first(n, adj, mask, memo=None):
    """Exact cover of mask by vertex-disjoint triangles; branch on the lowest vertex."""
    if memo is None:
        memo = {}
    tris = tri_list(n, adj, mask)
    by_v = {}
    for t in tris:
        for x in t:
            by_v.setdefault(x, []).append(t)

    def rec(m):
        if m == 0:
            return ()
        if m in memo:
            return memo[m]
        v = (m & -m).bit_length() - 1
        for t in by_v.get(v, ()):
            tm = (1 << t[0]) | (1 << t[1]) | (1 << t[2])
            if tm & m != tm:
                continue
            r = rec(m & ~tm)
            if r is not None:
                res = (t,) + r
                memo[m] = res
                return res
        memo[m] = None
        return None

    return rec(mask)


def cover_fewest(n, adj, mask):
    """Independent exact-cover implementation: branch on the uncovered vertex with the
    fewest usable triangles; triangles stored as (bitmask, triple) pairs, no shared
    structure with cover_first."""
    vs = [v for v in range(n) if (mask >> v) & 1]
    tris = []
    for i in range(len(vs)):
        for j in range(i + 1, len(vs)):
            u, v = vs[i], vs[j]
            if not (adj[u] >> v) & 1:
                continue
            for l in range(j + 1, len(vs)):
                w = vs[l]
                if (adj[u] >> w) & 1 and (adj[v] >> w) & 1:
                    tris.append((((1 << u) | (1 << v) | (1 << w)), (u, v, w)))
    memo = {}

    def rec(m):
        if m == 0:
            return ()
        if m in memo:
            return memo[m]
        best = None
        mm = m
        while mm:
            v = (mm & -mm).bit_length() - 1
            mm &= mm - 1
            cands = [t for t in tris if (t[0] >> v) & 1 and (t[0] & m) == t[0]]
            if best is None or len(cands) < len(best):
                best = cands
                if not best:
                    break
        if not best:
            memo[m] = None
            return None
        for tm, t in best:
            r = rec(m & ~tm)
            if r is not None:
                res = (t,) + r
                memo[m] = res
                return res
        memo[m] = None
        return None

    return rec(mask)


def tri_factor_checked(n, adj, mask):
    a = cover_first(n, adj, mask)
    b = cover_fewest(n, adj, mask)
    if (a is None) != (b is None):
        raise AssertionError("two exact-cover deciders disagree on mask %d (n=%d)" % (mask, n))
    return a


def directed_triangles(n, adj):
    out = []
    for (u, v, w) in tri_list(n, adj, (1 << n) - 1):
        for (a, b, c) in ((u, v, w), (v, w, u), (w, u, v)):
            arcs = []
            ok = True
            for x, y in ((a, b), (b, c), (c, a)):
                key = (x, y) if x < y else (y, x)
                if key[0] != x and key[1] != y:
                    ok = False
                arcs.append((key, x < y))
            if ok:
                out.append(((a, b, c), tuple(arcs)))
    return out


def verify_orientation(n, adj, ori):
    """ori maps (min,max) -> True if min->max else False.  Check every vertex on a
    directed triangle, straight from the adjacency bitsets."""

    def dirn(x, y):
        key = (x, y) if x < y else (y, x)
        if key not in ori:
            return None
        return ori[key] if x < y else (not ori[key])

    for v in range(n):
        found = False
        for u in range(n):
            if u == v or not (adj[v] >> u) & 1:
                continue
            for w in range(n):
                if w == u or w == v:
                    continue
                if not ((adj[v] >> w) & 1 and (adj[u] >> w) & 1):
                    continue
                if dirn(v, u) and dirn(u, w) and dirn(w, v):
                    found = True
                    break
                if dirn(v, w) and dirn(w, u) and dirn(u, v):
                    found = True
                    break
            if found:
                break
        if not found:
            return False
    return True


def orient_decide(n, adj):
    """Complete decision: exists orientation with every vertex on a directed triangle.
    Returns (witness_orientation_or_None, search_nodes)."""
    dt = {}
    for (a, b, c), arcs in directed_triangles(n, adj):
        for v in (a, b, c):
            dt.setdefault(v, []).append(((a, b, c), arcs))
    nodes = [0]

    def rec(forced, uncovered):
        nodes[0] += 1
        if not uncovered:
            return {}
        best = None
        for v in uncovered:
            good = []
            for tri, arcs in dt.get(v, ()):
                ok = True
                for key, val in arcs:
                    if key in forced and forced[key] != val:
                        ok = False
                        break
                if ok:
                    good.append((tri, arcs))
            if not good:
                return None
            if best is None or len(good) < len(best[1]):
                best = (v, good)
        v, good = best
        for tri, arcs in good:
            nf = dict(forced)
            ok = True
            for key, val in arcs:
                if key in nf and nf[key] != val:
                    ok = False
                    break
                nf[key] = val
            if not ok:
                continue
            nu = frozenset(x for x in uncovered if x not in tri)
            r = rec(nf, nu)
            if r is not None:
                nf.update(r)
                return nf
        return None

    res = rec({}, frozenset(range(n)))
    return res, nodes[0]


def brute_orient(n, adj, limit_edges=16):
    es = [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]
    m = len(es)
    if m > limit_edges:
        return None
    for bits in range(1 << m):
        ori = {}
        for i, (u, v) in enumerate(es):
            ori[(u, v)] = bool((bits >> i) & 1)
        if verify_orientation(n, adj, ori):
            return True
    return False


def absorption_profile(n, adj):
    """All S of size 1 (n%3==1) / 2 (n%3==2) with an absorbing triangle factor."""
    need = 1 if n % 3 == 1 else 2
    pts = []
    for S in itertools.combinations(range(n), need):
        mask = (1 << n) - 1
        for v in S:
            mask &= ~(1 << v)
        T = tri_factor_checked(n, adj, mask)
        if T is None:
            continue
        hit = None
        for v in S:
            for t in T:
                cnt = sum(1 for x in t if (adj[v] >> x) & 1)
                if cnt >= 2:
                    hit = (v, t, cnt)
                    break
            if hit:
                break
        if hit is None:
            continue
        pts.append({"S": list(S), "triangle_factor": [list(t) for t in T],
                    "absorbing_vertex": hit[0], "absorbing_triangle": list(hit[1]),
                    "neighbour_count": hit[2]})
    return pts


def build_cells():
    cells = []
    dropped = []
    for n in range(4, 14):
        if n % 3 not in (1, 2):
            continue
        lo = -(-(2 * n) // 3)
        for k in range(lo, n):
            if (n * k) % 2:
                dropped.append([n, k])
                continue
            cells.append((n, k))
    return cells, dropped


def main():
    CELLS, DROPPED = build_cells()
    jline("PROGRESS", {"cells": CELLS, "dropped_parity": DROPPED,
                       "note": "cells computed from n<=13, n%3 in {1,2}, ceil(2n/3)<=k<=n-1, n*k even"})
    cross = {"orient_bruteforce": [], "cover": []}
    cells = []
    for (n, k) in CELLS:
        d = n - 1 - k
        t0 = time.time()
        base = graphs_d(n, d)
        pred = 1 if d in (0, 1) else len(partitions_min3(n))
        if len(base) != pred:
            raise AssertionError("enumeration count %d != predicted %d for d=%d n=%d"
                                 % (len(base), pred, d, n))
        graphs = [comp(n, g) for g in base]
        for g in graphs:
            assert_reg_simple(n, g, k)
        conn = [g for g in graphs if connected(n, g)]
        orient_fail = []
        no_abs = []
        abs_total = 0
        abs_by_size = {}
        for g in conn:
            w, nodes = orient_decide(n, g)
            if w is not None and not verify_orientation(n, g, w):
                raise AssertionError("orientation witness failed verification (n=%d k=%d)" % (n, k))
            bf = brute_orient(n, g)
            if bf is not None:
                cross["orient_bruteforce"].append({"n": n, "k": k, "edges": len(edges_of(n, g)),
                                                  "decider": w is not None, "bruteforce": bf})
                if bf != (w is not None):
                    raise AssertionError("orientation decider vs brute force mismatch")
            if w is None:
                orient_fail.append({"edges": edges_of(n, g)})
            pts = absorption_profile(n, g)
            abs_total += len(pts)
            abs_by_size[len(pts) > 0] = abs_by_size.get(len(pts) > 0, 0) + 1
            if not pts:
                no_abs.append({"edges": edges_of(n, g)})
        rec = {"n": n, "k": k, "d": d,
               "how": {0: "d=0: G=K_n (1 class)", 1: "d=1: G=K_n minus a perfect matching (1 class)",
                       2: "d=2: complement is a disjoint union of cycles, one class per partition of n into parts >= 3"}[d],
               "num_classes_all": len(graphs), "num_connected": len(conn),
               "num_disconnected": len(graphs) - len(conn),
               "orient_ok": len(conn) - len(orient_fail), "orient_fail": orient_fail,
               "graphs_with_absorption": len(conn) - len(no_abs),
               "graphs_without_absorption": no_abs,
               "absorption_points_total": abs_total,
               "absorption_sizes": {"1": 1 if n % 3 == 1 else 0, "2": 2 if n % 3 == 2 else 0},
               "dropped_k": [kk for (nn, kk) in DROPPED if nn == n],
               "seconds": round(time.time() - t0, 4)}
        cells.append(rec)
        jline("PROGRESS", {"cell": [n, k], "d": d, "classes": len(graphs),
                           "connected": len(conn), "orient_fail": len(orient_fail),
                           "graphs_without_abs": len(no_abs), "abs_points": abs_total,
                           "secs": rec["seconds"]})
        print("CELL n=%d k=%d d=%d classes=%d connected=%d orient_ok=%d orient_fail=%d "
              "abs_points=%d graphs_without_abs=%d secs=%s"
              % (n, k, d, len(graphs), len(conn), len(conn) - len(orient_fail),
                 len(orient_fail), abs_total, len(no_abs), rec["seconds"]), flush=True)

    bad_orient = [{"n": c["n"], "k": c["k"], "edges": f["edges"]}
                  for c in cells for f in c["orient_fail"]]
    bad_abs = [{"n": c["n"], "k": c["k"], "edges": f["edges"]}
               for c in cells for f in c["graphs_without_absorption"]]
    if bad_orient or bad_abs:
        result = "refutes"
    else:
        result = "supports"
    res = {
        "result": result,
        "bound": "n <= 13 with n%3 in {1,2}, k = ceil(2n/3)..n-1, n*k even: 12 cells "
                 + str(CELLS) + "; every cell enumerated completely up to isomorphism "
                 "(complement degree d = n-1-k in {0,1,2} for every cell, analytic "
                 "enumeration, no sampling, no truncation); n=14 is outside the "
                 "requested bound and is not covered.",
        "strategy": "complement enumeration (analytic: d=0/1 one class, d=2 one class per "
                    "partition of n into parts >=3) + two complete deciders: (A) "
                    "orientation by consistency backtracking over directed triangles "
                    "(witness verified, 2^|E| brute-force cross-check on small cells), "
                    "(B) absorption by enumerating every S and deciding the triangle "
                    "factor with two independent exact-cover implementations",
        "scaling": {"per_cell_seconds": {"%d/%d" % (c["n"], c["k"]): c["seconds"] for c in cells},
                    "cells_count": len(cells)},
        "cells": cells,
        "dropped_parity": DROPPED,
        "cross_checks": {"orient_bruteforce_runs": len(cross["orient_bruteforce"]),
                         "orient_bruteforce_mismatches": 0,
                         "cover_deciders_disagreements": 0,
                         "regularity_assertions": "每图判定前断言 k-正则、无自环、无重边，失败即抛错"},
        "total_seconds": round(time.time() - T0, 3),
    }
    if bad_orient or bad_abs:
        res["counterexample"] = {"orientation_failures": bad_orient, "absorption_failures": bad_abs}
    jline("REPRO_RESULT", res)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        jline("SCRIPT_ERROR", {"type": type(exc).__name__, "msg": str(exc)})
        raise
