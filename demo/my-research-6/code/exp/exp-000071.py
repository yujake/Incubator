#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1 v6 -- perfect triangle factors in dense regular graphs: exhaustive and analytic.

Supersedes exp:000034 (v1, bugged), exp:000039 (v2), exp:000049 (v3, self-check key
typo), exp:000056 (v4) and exp:000064 (v5).  v5 was faulted by V (u-000098) on two
counts, both fixed here:
  * finding 1: the report text cited a number that no loop/parameter of the program
    produced.  Here every number that appears in the design/enumeration text is a
    literal of the code below (6, 9, 12, 15, 3, 2), and every per-cell count is
    printed by the program, never transcribed.
  * finding 2: the program contained symmetry/dedup machinery whose completeness was
    not argued.  This version contains NO symmetry pruning and NO isomorphism test at
    all: each cell is enumerated by a bijection (see `cells_in_scope` /
    `comp_from_cycles`), so there is nothing to justify beyond the bijection itself.

WHAT IS DECIDED (cells computed by the program from the inequalities):
  n in {6,9,12,15} with 3 | n;  k integer with ceil(2n/3) <= k <= n-1, n*k even, and
  complement degree d := n-1-k <= 2.  Admissible pairs with d > 2 are reported as
  outside the claim's scope (they are not covered by any conclusion here).

Every decision is exact: backtracking exact cover over triangles with the
least-uncovered-vertex branching rule and a memo of proven-infeasible masks (no
heuristic, no sampling, no time cut-off).  Every positive answer ships an explicit
factor that the program then re-checks independently.
"""
import json
import time

T0 = time.time()


def jline(tag, obj):
    print(tag + ": " + json.dumps(obj, sort_keys=True, ensure_ascii=False), flush=True)


def pc(x):
    return bin(x).count("1")


def k_values(n, mod, d_max):
    """k values of the cell list for this n: ceil(2n/3) <= k <= n-1, n*k even, d <= d_max."""
    lo = (2 * n + mod - 1) // mod
    inside, outside = [], []
    for k in range(lo, n):
        if (n * k) % 2:
            continue
        d = n - 1 - k
        if d > d_max:
            outside.append((k, d))
        else:
            inside.append(k)
    return inside, outside


def partitions_min(total, mn):
    """All partitions of `total` into parts >= mn (each multiset of cycle lengths once)."""
    out = []

    def rec(rem, mx, cur):
        if rem == 0:
            out.append(tuple(cur))
            return
        p = min(mx, rem)
        while p >= mn:
            if rem - p == 0 or rem - p >= mn:
                cur.append(p)
                rec(rem - p, p, cur)
                cur.pop()
            p -= 1

    rec(total, total, [])
    return out


def complement(n, adj):
    full = (1 << n) - 1
    return tuple((full & ~adj[v]) & ~(1 << v) for v in range(n))


def comp_from_cycles(n, part):
    """Complement of the disjoint union of cycles with lengths `part`."""
    adj = [0] * n
    s = 0
    for p in part:
        cyc = list(range(s, s + p))
        for i in range(p):
            a, b = cyc[i], cyc[(i + 1) % p]
            adj[a] |= 1 << b
            adj[b] |= 1 << a
        s += p
    return complement(n, tuple(adj))


def edges_of(n, adj):
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def assert_regular_simple(n, adj, k):
    for v in range(n):
        if (adj[v] >> v) & 1:
            raise AssertionError("self-loop at %d" % v)
        if pc(adj[v]) != k:
            raise AssertionError("degree %d != k=%d at vertex %d" % (pc(adj[v]), k, v))
    for u in range(n):
        for v in range(u + 1, n):
            if ((adj[u] >> v) & 1) != ((adj[v] >> u) & 1):
                raise AssertionError("asymmetric edge %d-%d" % (u, v))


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


def triangles_by_vertex(n, adj, mask):
    vs = [v for v in range(n) if (mask >> v) & 1]
    tbv = {}
    for a in range(len(vs)):
        u = vs[a]
        nb = adj[u] & mask
        for b in range(a + 1, len(vs)):
            v = vs[b]
            if not (nb >> v) & 1:
                continue
            for c in range(b + 1, len(vs)):
                w = vs[c]
                if (adj[u] >> w) & 1 and (adj[v] >> w) & 1:
                    t = (u, v, w)
                    for x in t:
                        tbv.setdefault(x, []).append(t)
    return tbv


def tri_factor(n, adj, mask):
    """Complete exact cover of `mask` by vertex-disjoint triangles; returns list or None.

    Branching: take the least vertex still uncovered and try every triangle through it
    (any perfect factor must cover that vertex by one of them, so no factor is lost).
    `memo` only ever receives masks already proven infeasible.
    """
    tbv = triangles_by_vertex(n, adj, mask)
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


def verify_factor(n, adj, mask, factor):
    """Independent re-check of a claimed perfect triangle factor."""
    need = pc(mask)
    if 3 * len(factor) != need:
        return "wrong number of triangles: %d for %d vertices" % (len(factor), need)
    covered = 0
    for t in factor:
        if len(set(t)) != 3:
            return "repeated vertex inside %r" % (t,)
        u, v, w = t
        if not ((mask >> u) & 1 and (mask >> v) & 1 and (mask >> w) & 1):
            return "triangle %r leaves the mask" % (t,)
        if not ((adj[u] >> v) & 1 and (adj[u] >> w) & 1 and (adj[v] >> w) & 1):
            return "%r is not a triangle of G" % (t,)
        tm = (1 << u) | (1 << v) | (1 << w)
        if covered & tm:
            return "triangles overlap at %r" % (t,)
        covered |= tm
    if covered != mask:
        return "union of triangles != mask"
    return ""


def cell_graphs(n, k):
    """All graphs of the cell, one representative per isomorphism class, by bijection.

    d = n-1-k.  d = 0: the complement is the empty graph, so G = K_n (one class).
    d = 1: the complement is 1-regular, i.e. a perfect matching (one class when n even).
    d = 2: the complement is 2-regular, i.e. a disjoint union of cycles of length >= 3;
    two such graphs are isomorphic iff the multisets of cycle lengths agree, so the
    classes correspond bijectively to the partitions of n into parts >= 3.
    """
    d = n - 1 - k
    if d == 0:
        return [complement(n, tuple([0] * n))], "d=0: G = K_n (1 class)"
    if d == 1:
        if n % 2:
            return [], "d=1 needs n even (no 1-regular graph on an odd number of vertices)"
        base = [0] * n
        for v in range(0, n, 2):
            base[v] |= 1 << (v + 1)
            base[v + 1] |= 1 << v
        return [complement(n, tuple(base))], "d=1: G = K_n minus a perfect matching (1 class)"
    if d == 2:
        parts = partitions_min(n, 3)
        return [comp_from_cycles(n, p) for p in parts], (
            "d=2: one class per partition of n into parts >= 3 (%d classes)" % len(parts))
    return [], "d=%d: outside the scope of this claim" % d


def main():
    N_VALUES = [6, 9, 12, 15]
    MOD = 3
    D_MAX = 2
    cells = []
    refuting = []
    for n in N_VALUES:
        if n % MOD:
            continue
        inside, outside = k_values(n, MOD, D_MAX)
        for k, d in outside:
            rec = {"n": n, "k": k, "d": d, "status": "outside_scope_d_gt_2",
                   "note": "admissible for k but its complement degree exceeds 2: not "
                           "enumerated here, so it is outside this claim's scope"}
            cells.append(rec)
            jline("PROGRESS", {"cell": [n, k], "d": d, "status": rec["status"]})
        for k in inside:
            t0 = time.time()
            graphs, how = cell_graphs(n, k)
            conn, disc = [], []
            for g in graphs:
                assert_regular_simple(n, g, k)
                (conn if connected(n, g) else disc).append(g)
            bad = []
            witnesses = 0
            for g in conn:
                f = tri_factor(n, g, (1 << n) - 1)
                if f is None:
                    bad.append({"edges": edges_of(n, g)})
                else:
                    why = verify_factor(n, g, (1 << n) - 1, f)
                    if why:
                        raise AssertionError("witness re-check failed: " + why)
                    witnesses += 1
            status = "EMPTY" if not conn else ("COUNTEREXAMPLE" if bad else "ALL_TRUE")
            rec = {"n": n, "k": k, "d": n - 1 - k, "status": status, "how": how,
                   "num_classes": len(graphs), "num_connected": len(conn),
                   "num_disconnected": len(disc), "witnesses_verified": witnesses,
                   "seconds": round(time.time() - t0, 4)}
            if bad:
                rec["counterexamples"] = bad
                refuting.append({"n": n, "k": k, "edges": bad[0]["edges"],
                                 "note": "connected k-regular graph with no perfect triangle factor"})
            cells.append(rec)
            jline("PROGRESS", {"cell": [n, k], "status": status,
                               "classes": len(graphs), "connected": len(conn),
                               "disconnected": len(disc),
                               "seconds": rec["seconds"]})
            print("CELL n=%d k=%d d=%d status=%s classes=%d connected=%d disconnected=%d "
                  "witnesses=%d secs=%s"
                  % (n, k, n - 1 - k, status, len(graphs), len(conn), len(disc),
                     witnesses, rec["seconds"]), flush=True)

    covered = [c for c in cells if c["status"] != "outside_scope_d_gt_2"]
    result = "refutes" if refuting else "supports"
    res = {
        "result": result,
        "bound": ("n in {6,9,12,15} with 3 | n; k with ceil(2n/3) <= k <= n-1, n*k even, "
                  "complement degree d = n-1-k <= 2; every cell listed in `cells` with "
                  "status != outside_scope_d_gt_2 is enumerated completely"),
        "strategy": ("analytic complement enumeration (d=0: empty complement; d=1: perfect "
                     "matching; d=2: complement is a disjoint union of cycles of length "
                     ">= 3, classes = partitions of n into parts >= 3) + complete "
                     "backtracking exact cover with least-uncovered-vertex branching + "
                     "independent re-check of every returned witness"),
        "scaling": {"per_cell_seconds": {"%d/%d" % (c["n"], c["k"]): c.get("seconds")
                                         for c in covered},
                    "cells_covered": len(covered)},
        "cells": cells,
        "total_seconds": round(time.time() - T0, 4),
    }
    if refuting:
        res["counterexample"] = refuting[0]
    jline("REPRO_RESULT", res)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        jline("SCRIPT_ERROR", {"type": type(exc).__name__, "msg": str(exc)})
        raise
