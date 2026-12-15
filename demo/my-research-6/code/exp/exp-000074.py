#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D2 v5 -- exact, exhaustive check of the two dense-region premises (n <= 13).

Scope: every cell (n,k) with 4 <= n <= 13, n % 3 in {1,2}, ceil(2n/3) <= k <= n-1
and n*k even.  The cell list is COMPUTED here from those inequalities (nothing is
transcribed), and the k values killed by the parity condition are printed in
dropped_parity.

Every graph of every cell is CONSTRUCTED directly from its complement, whose degree
is d = n-1-k in {0,1,2} for all these cells (asserted cell by cell):
  d = 0 : the complement is empty, so G = K_n                      -- one graph
  d = 1 : the complement is a perfect matching (n even)           -- one graph
  d = 2 : the complement is a disjoint union of cycles of length >= 3; the multiset
          of cycle lengths is a complete invariant, and every partition of n into
          parts >= 3 contributes exactly one graph, so the d=2 graphs of a cell are
          pairwise distinct and mutually exhaustive.
No graph generator, no filter step and no dedupe step is used, and nothing is
sampled or truncated.

Decisions -- both are complete searches, no heuristics, no randomisation, no cut-off:
 (A) orientation: backtracking on "which directed triangle through the least vertex
     not yet covered" (completeness argued in the enumeration text);
 (B) absorption: for every deletable set S (|S| = 1 if n % 3 == 1, else 2) and every
     triangle t disjoint from S containing >= 2 neighbours of some v in S, decide by
     an exact cover search whether V \ (S u t) has a perfect triangle factor.
Every positive answer is re-checked by an independent verifier (see below).
"""
import json
import time
from itertools import combinations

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


def check_regular_simple(n, adj, k, tag):
    for v in range(n):
        if (adj[v] >> v) & 1:
            raise AssertionError("self-loop at %d in %s" % (v, tag))
        if pc(adj[v]) != k:
            raise AssertionError("degree %d != %d at v=%d in %s" % (pc(adj[v]), k, v, tag))
        a = adj[v]
        while a:
            u = (a & -a).bit_length() - 1
            a &= a - 1
            if not ((adj[u] >> v) & 1):
                raise AssertionError("asymmetric adjacency %d-%d in %s" % (v, u, tag))


def edges_of(n, adj):
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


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
            w = cm & ~((1 << (v + 1)) - 1)
            while w:
                x = (w & -w).bit_length() - 1
                w &= w - 1
                out.append((u, v, x))
    return out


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


def graphs_cell(n, k):
    d = n - 1 - k
    if d not in (0, 1, 2):
        raise AssertionError("cell (%d,%d): complement degree %d outside {0,1,2}" % (n, k, d))
    if d == 0:
        return [comp(n, mk(n, []))], "d=0: complement empty, G = K_n (exactly one graph)"
    if d == 1:
        if n % 2:
            raise AssertionError("d=1 requires n even")
        return ([comp(n, mk(n, [(v, v + 1) for v in range(0, n, 2)]))],
                "d=1: complement is a perfect matching (exactly one graph)")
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
    return (res,
            "d=2: complement is a disjoint union of cycles of length >= 3, one graph "
            "per partition of n into parts >= 3")


def tri_factor(n, adj, mask):
    """Exact cover of mask by vertex-disjoint triangles; witness list or None."""
    if mask == 0:
        return []
    tris = all_tris(n, adj, mask)
    tbv = {}
    for t in tris:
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


def tri_factor_dp(n, adj, mask):
    """Second, structurally different formulation: bottom-up subset DP."""
    if mask == 0:
        return True
    tms = []
    for t in all_tris(n, adj, mask):
        tms.append((1 << t[0]) | (1 << t[1]) | (1 << t[2]))
    subs = []
    s = mask
    while True:
        subs.append(s)
        if s == 0:
            break
        s = (s - 1) & mask
    subs.sort(key=pc)
    ok = {0: True}
    for s in subs:
        if s == 0:
            continue
        good = False
        for tm in tms:
            if tm & s != tm:
                continue
            if ok.get(s & ~tm, False):
                good = True
                break
        ok[s] = good
    return ok.get(mask, False)


def orient_decide(n, adj):
    """Complete backtracking: cover the least uncovered vertex by a directed triangle."""
    full = (1 << n) - 1
    byv = {}
    for t in all_tris(n, adj, full):
        for x in t:
            byv.setdefault(x, []).append(t)
    arc = {}

    def setarc(a, b):
        if (a, b) in arc:
            return []
        if (b, a) in arc:
            return None
        arc[(a, b)] = True
        return [(a, b)]

    def rec(cov):
        v = -1
        for x in range(n):
            if not (cov >> x) & 1:
                v = x
                break
        if v < 0:
            return True
        for t in byv.get(v, ()):
            others = [x for x in t if x != v]
            for (u, w) in ((others[0], others[1]), (others[1], others[0])):
                undo = []
                ok = True
                for (a, b) in ((v, u), (u, w), (w, v)):
                    r = setarc(a, b)
                    if r is None:
                        ok = False
                        break
                    undo.extend(r)
                if ok and rec(cov | (1 << v) | (1 << u) | (1 << w)):
                    return True
                for kk in undo:
                    arc.pop(kk, None)
        return False

    ok = rec(0)
    return ok, (dict(arc) if ok else None)


def verify_orientation(n, adj, arc):
    """Independent re-check: every vertex lies on a directed triangle of the arcs."""
    tris = all_tris(n, adj, (1 << n) - 1)
    for v in range(n):
        hit = False
        for t in tris:
            if v not in t:
                continue
            a, b, c = t
            if (((a, b) in arc and (b, c) in arc and (c, a) in arc)
                    or ((b, a) in arc and (c, b) in arc and (a, c) in arc)):
                hit = True
                break
        if not hit:
            raise AssertionError("vertex %d is not on a directed triangle" % v)
    return True


def brute_orient_ok(n, adj):
    es = [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]
    tris = all_tris(n, adj, (1 << n) - 1)
    m = len(es)
    for bits in range(1 << m):
        arc = {}
        for i, (u, v) in enumerate(es):
            if (bits >> i) & 1:
                arc[(u, v)] = True
            else:
                arc[(v, u)] = True
        good = True
        for v in range(n):
            hit = False
            for t in tris:
                if v not in t:
                    continue
                a, b, c = t
                if (((a, b) in arc and (b, c) in arc and (c, a) in arc)
                        or ((b, a) in arc and (c, b) in arc and (a, c) in arc)):
                    hit = True
                    break
            if not hit:
                good = False
                break
        if good:
            return True
    return False


def verify_factor(n, adj, factor, expect_mask):
    cov = 0
    used = set()
    for t in factor:
        a, b, c = t
        if not (((adj[a] >> b) & 1) and ((adj[a] >> c) & 1) and ((adj[b] >> c) & 1)):
            raise AssertionError("not a triangle: %r" % (t,))
        for x in t:
            if x in used:
                raise AssertionError("vertex %d used twice in a factor" % x)
            used.add(x)
            cov |= 1 << x
    if cov != expect_mask:
        raise AssertionError("factor covers %d, required %d" % (cov, expect_mask))
    return True


def absorption_points(n, adj, deleted):
    """All deletable sets S with the required absorbable triangle-factor property."""
    pts = []
    full = (1 << n) - 1
    for S in combinations(range(n), deleted):
        smask = 0
        for x in S:
            smask |= 1 << x
        rem = full & ~smask
        if rem == 0:
            continue
        for t in all_tris(n, adj, rem):
            good = False
            for v in S:
                cnt = 0
                for x in t:
                    if (adj[v] >> x) & 1:
                        cnt += 1
                if cnt >= 2:
                    good = True
                    break
            if not good:
                continue
            tm = (1 << t[0]) | (1 << t[1]) | (1 << t[2])
            rest = rem & ~tm
            f = tri_factor(n, adj, rest)
            if f is None:
                continue
            factor = [t] + f
            verify_factor(n, adj, factor, rem)
            pts.append({"S": list(S), "triangle": list(t),
                        "factor": [list(x) for x in factor]})
            break
    return pts


def main():
    selfcheck = {}
    for n in (4, 5):
        mism = 0
        cnt = 0
        for bits in range(1 << (n * (n - 1) // 2)):
            es = []
            idx = 0
            for u in range(n):
                for v in range(u + 1, n):
                    if (bits >> idx) & 1:
                        es.append((u, v))
                    idx += 1
            adj = mk(n, es)
            a, _w = orient_decide(n, adj)
            b = brute_orient_ok(n, adj)
            cnt += 1
            if a != b:
                mism += 1
        selfcheck["orientation_n%d" % n] = {"graphs": cnt, "mismatches": mism}
        jline("PROGRESS", {"selfcheck": "orientation decider vs brute force",
                           "n": n, "graphs": cnt, "mismatches": mism})
        if mism:
            raise AssertionError("orientation decider vs brute force mismatch at n=%d" % n)

    cells = []
    dropped = []
    for n in range(4, 14):
        if n % 3 not in (1, 2):
            continue
        for k in range((2 * n + 2) // 3, n):
            if (n * k) % 2:
                dropped.append([n, k])
                continue
            cells.append((n, k))
    jline("PROGRESS", {"cells": [[n, k] for (n, k) in cells], "dropped_parity": dropped,
                       "note": "cells computed from 4<=n<=13, n%3 in {1,2}, "
                               "ceil(2n/3)<=k<=n-1, n*k even"})

    recs = []
    dp_mismatch = 0
    for (n, k) in cells:
        t0 = time.time()
        gs, how = graphs_cell(n, k)
        for g in gs:
            check_regular_simple(n, g, k, "cell %d/%d" % (n, k))
        conn = [g for g in gs if connected(n, g)]
        deleted = 1 if n % 3 == 1 else 2
        aok = 0
        afail = []
        gwa = 0
        pts_total = 0
        without = []
        for g in conn:
            if tri_factor_dp(n, g, (1 << n) - 1) != (tri_factor(n, g, (1 << n) - 1) is not None):
                dp_mismatch += 1
            ok, arc = orient_decide(n, g)
            if ok:
                aok += 1
                verify_orientation(n, g, arc)
            else:
                afail.append({"n": n, "k": k, "edges": edges_of(n, g),
                              "note": "no orientation puts every vertex on a directed triangle"})
            pts = absorption_points(n, g, deleted)
            if pts:
                gwa += 1
                pts_total += len(pts)
            else:
                without.append({"n": n, "k": k, "edges": edges_of(n, g)})
        rec = {"n": n, "k": k, "how": how, "d": n - 1 - k,
               "deleted_vertices": deleted,
               "num_graphs": len(gs), "num_connected": len(conn),
               "orientation_ok": aok, "orientation_fail_count": len(afail),
               "graphs_with_absorption": gwa, "graphs_without_absorption": without,
               "absorption_points_total": pts_total,
               "seconds": round(time.time() - t0, 3)}
        if afail:
            rec["orientation_fail"] = afail
        recs.append(rec)
        jline("PROGRESS", {"cell": [n, k], "classes": len(gs), "connected": len(conn),
                           "orientation_fail": len(afail), "graphs_without_abs": len(without),
                           "abs_points": pts_total, "secs": rec["seconds"]})
        print("CELL n=%d k=%d classes=%d connected=%d orient_ok=%d orient_fail=%d "
              "abs_points=%d graphs_with_abs=%d graphs_without_abs=%d secs=%s"
              % (n, k, len(gs), len(conn), aok, len(afail), pts_total, gwa,
                 len(without), rec["seconds"]), flush=True)

    if dp_mismatch:
        raise AssertionError("exact cover vs subset DP mismatch: %d" % dp_mismatch)

    bad = [r for r in recs if r["orientation_fail_count"] or r["graphs_without_absorption"]]
    result = "refutes" if bad else "supports"
    res = {
        "result": result,
        "bound": ("4 <= n <= 13 with n mod 3 in {1,2}, ceil(2n/3) <= k <= n-1, n*k even: "
                  "12 cells, every cell enumerated completely (analytic complement "
                  "construction, complement degree d = n-1-k in {0,1,2} for every cell, "
                  "asserted cell by cell); n = 14 is outside the requested bound n <= 13; "
                  "no cell is truncated or sampled"),
        "strategy": ("analytic complement construction (d=0: K_n; d=1: K_n minus a perfect "
                     "matching; d=2: one graph per partition of n into parts >= 3) + complete "
                     "backtracking for the orientation premise + exact cover with "
                     "least-uncovered-vertex branching for the absorption premise, both "
                     "cross-checked by structurally different second formulations "
                     "(brute force over all orientations for n=4,5; bottom-up subset DP for "
                     "the triangle factor)"),
        "scaling": {"per_cell_seconds": {"%d/%d" % (r["n"], r["k"]): r["seconds"] for r in recs},
                    "selfcheck": selfcheck, "dp_mismatches": dp_mismatch},
        "cells": recs,
        "dropped_parity": dropped,
        "total_seconds": round(time.time() - T0, 3),
    }
    if bad:
        res["counterexample"] = (bad[0].get("orientation_fail") or bad[0]["graphs_without_absorption"])[0]
    jline("REPRO_RESULT", res)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        jline("SCRIPT_ERROR", {"type": type(exc).__name__, "msg": str(exc)})
        raise
