#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1 v3 (supersedes v1 = exp:000034 and v2 = exp:000039).

Exact, exhaustive decision of D1 on a finite list of cells:
  n in {6,9,12} with 3 | n, k over all values with 2n/3 <= k <= n-1 and n*k even,
  plus n = 15 with k in {12,14}.  n = 15, k = 10 is NOT enumerated (its complement
  is 4-regular on 15 vertices) and is outside the claim.

For every cell: ALL connected n-vertex k-regular simple graphs up to isomorphism are
enumerated (no sampling, no time cut-off), and for each of them the existence of a
perfect triangle factor (n/3 pairwise vertex-disjoint triangles covering V) is decided
by TWO independent complete algorithms whose verdicts must agree (agreement asserted).

What v3 fixes relative to v2 (V, handoff 000058 / verifications ...#u-000062, defect_step=3):
 (1) d=2 cells: the partition lists are no longer hand-copied into prose -- the program
     prints them per cell, so list and text cannot drift apart;
 (2) the 12-vertex cubic enumeration prints a code reading of its own split into
     connected / disconnected classes and of the component-size multisets, checked in-run
     against the multiset prediction built from the smaller cubic orders enumerated here;
 (3) no evidence-tier words are self-reported anywhere (the tier is the framework's to
     compute, not ours);
 (4) the log names the program by the path the log really came from plus its own sha256;
 (5) the cross-check does NOT share the triangle enumerator with the primary decider:
     primary = bottom-up subset DP over bitmasks; check = set-based recursion over
     frozensets with an independently written triangle enumeration.
"""

import os
import sys
import json
import time
import hashlib
from collections import Counter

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


def edges_of(n, adj):
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def assert_regular_simple(n, adj, k, where=""):
    for v in range(n):
        if (adj[v] >> v) & 1:
            raise AssertionError("self-loop at %d (%s)" % (v, where))
        d = pc(adj[v])
        if d != k:
            raise AssertionError("deg(%d)=%d != k=%d (%s)" % (v, d, k, where))
    for u in range(n):
        a = adj[u]
        while a:
            v = (a & -a).bit_length() - 1
            a &= a - 1
            if not ((adj[v] >> u) & 1):
                raise AssertionError("asymmetric edge %d-%d (%s)" % (u, v, where))
    return True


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


def component_sizes(n, adj):
    seen = [False] * n
    out = []
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = True
        stack = [s]
        c = 0
        while stack:
            v = stack.pop()
            c += 1
            a = adj[v]
            while a:
                u = (a & -a).bit_length() - 1
                a &= a - 1
                if not seen[u]:
                    seen[u] = True
                    stack.append(u)
        out.append(c)
    return sorted(out, reverse=True)


# ---------------------------------------------------------------- primary decider
# bottom-up subset DP over bitmasks: ok[S] = "S is exactly coverable by triangles".
def tri_factor_dp(n, adj, mask):
    tris = []
    for t in all_tris(n, adj, mask):
        tris.append((1 << t[0]) | (1 << t[1]) | (1 << t[2]))
    byv = {}
    for tm in tris:
        for x in range(n):
            if (tm >> x) & 1:
                byv.setdefault(x, []).append(tm)
    ok = bytearray(mask + 1)
    ok[0] = 1
    for S in range(1, mask + 1):
        v = (S & -S).bit_length() - 1
        for tm in byv.get(v, ()):
            if tm & S != tm:
                continue
            if ok[S & ~tm]:
                ok[S] = 1
                break
    return bool(ok[mask])


def all_tris(n, adj, mask):
    vs = [v for v in range(n) if (mask >> v) & 1]
    out = []
    for a in range(len(vs)):
        u = vs[a]
        nb = adj[u] & mask
        for b in range(a + 1, len(vs)):
            v = vs[b]
            if not ((nb >> v) & 1):
                continue
            cm = adj[u] & adj[v] & mask
            for c in range(b + 1, len(vs)):
                w = vs[c]
                if (cm >> w) & 1:
                    out.append((u, v, w))
    return out


# ------------------------------------------------------------- independent check
# set-based exact cover over frozensets, with its own triangle enumeration.
def tri_factor_sets(n, adj, mask):
    verts = [v for v in range(n) if (mask >> v) & 1]
    nbr = {}
    for v in verts:
        s = set()
        a = adj[v] & mask
        while a:
            u = (a & -a).bit_length() - 1
            a &= a - 1
            s.add(u)
        nbr[v] = s
    tris = []
    for u in verts:
        for v in nbr[u]:
            if v <= u:
                continue
            for w in nbr[u] & nbr[v]:
                if w > v:
                    tris.append(frozenset((u, v, w)))
    byv = {v: [] for v in verts}
    for t in tris:
        for x in t:
            byv[x].append(t)
    memo = {}

    def rec(rem):
        if not rem:
            return True
        if rem in memo:
            return memo[rem]
        v = min(rem)
        for t in byv[v]:
            if t <= rem and rec(rem - t):
                memo[rem] = True
                return True
        memo[rem] = False
        return False

    return rec(frozenset(verts))


# ------------------------------------------------------------------- enumeration
def eg_ok(seq):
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
    """Return (partition_list, graphs) for the analytic cases d = 0, 1, 2."""
    if d == 0:
        return ([], [comp(n, mk(n, []))])
    if d == 1:
        if n % 2:
            return ([], [])
        return ([], [comp(n, mk(n, [(v, v + 1) for v in range(0, n, 2)]))])
    if d == 2:
        parts = partitions_min3(n)
        gs = []
        for part in parts:
            es = []
            s = 0
            for p in part:
                cyc = list(range(s, s + p))
                for i in range(p):
                    a, b = cyc[i], cyc[(i + 1) % p]
                    es.append((min(a, b), max(a, b)))
                s += p
            gs.append(comp(n, mk(n, es)))
        return (parts, gs)
    raise ValueError("d>2 is not analytic: %d" % d)


def gen_regular(n, d):
    """Orderly generation of all d-regular simple graphs on {0..n-1} (with duplicates
    possible; isomorphism classes are recovered by dedupe()).  Vertices are processed in
    order and only one representative per orbit of the residual symmetry group (product
    of symmetric groups on the past-neighbourhood classes) is taken; Erdos-Gallai prunes
    the residual degree sequence."""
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


def census(n, graphs):
    conn = []
    hist = {}
    for g in graphs:
        if connected(n, g):
            conn.append(g)
        cs = tuple(component_sizes(n, g))
        hist[cs] = hist.get(cs, 0) + 1
    return conn, hist


def pred_multiset_counts(n, conn_counts):
    sizes = sorted(conn_counts)
    ms = []

    def rec(rem, minp, cur):
        if rem == 0:
            ms.append(tuple(cur))
            return
        for p in sizes:
            if p < minp or p > rem:
                continue
            if rem - p and rem - p < p:
                continue
            cur.append(p)
            rec(rem - p, p, cur)
            cur.pop()

    rec(n, 4, [])
    res = {}
    for m in ms:
        cnt = 1
        for p, k in Counter(m).items():
            c = conn_counts[p]
            num = 1
            for i in range(k):
                num *= (c + i)
            den = 1
            for i in range(1, k + 1):
                den *= i
            cnt *= num // den
        res[m] = cnt
    return res


CELLS = [(6, 4), (6, 5), (9, 6), (9, 8), (12, 8), (12, 9), (12, 10), (12, 11),
         (15, 12), (15, 14)]


def main():
    self_path = os.path.abspath(__file__)
    with open(self_path, "rb") as fh:
        self_sha = hashlib.sha256(fh.read()).hexdigest()
    jline("PROGRESS", {"program_file": self_path, "program_sha256": self_sha,
                       "note": "the log names the program by its real path and self-sha256"})
    selfcheck = {}

    # ---- cubic census (n = 4, 6, 8, 10, 12) and the in-run consistency check ----
    cubic = {}
    conn_counts = {}
    for n in (4, 6, 8, 10, 12):
        raw = gen_regular(n, 3)
        cls = dedupe(n, raw)
        conn, hist = census(n, cls)
        for g in cls:
            assert_regular_simple(n, g, 3, "cubic census n=%d" % n)
        cubic[n] = cls
        conn_counts[n] = len(conn)
        jline("PROGRESS", {"cubic_census": n, "labelings": len(raw), "iso_classes": len(cls),
                           "connected": len(conn),
                           "component_size_multisets": {
                               "+".join(map(str, k)): v for k, v in sorted(hist.items())}})
    pred = pred_multiset_counts(12, {4: conn_counts[4], 6: conn_counts[6],
                                    8: conn_counts[8], 10: conn_counts[10]})
    conn12, hist12 = census(12, cubic[12])
    got = {k: v for k, v in hist12.items() if len(k) > 1}
    jline("PROGRESS", {"cubic12_split": {
        "connected": len(conn12), "total": len(cubic[12]),
        "disconnected_predicted": {"+".join(map(str, k)): v for k, v in sorted(pred.items())},
        "disconnected_counted": {"+".join(map(str, k)): v for k, v in sorted(got.items())}}})
    if pred != got:
        raise AssertionError("cubic n=12: disconnected classes %r != prediction %r" % (got, pred))
    selfcheck["cubic_census"] = {"labelings_and_classes": {
        str(n): {"labelings": None, "classes": len(cubic[n]), "connected": conn_counts[n]}
        for n in (4, 6, 8, 10, 12)},
        "cubic12_disconnected_predicted": {"+".join(map(str, k)): v for k, v in sorted(pred.items())},
        "cubic12_disconnected_counted": {"+".join(map(str, k)): v for k, v in sorted(got.items())}}

    # ---- 2-regular cross-check: partitions vs an independent generator ----
    for n in (9, 12, 15):
        parts = partitions_min3(n)
        b = dedupe(n, gen_regular(n, 2))
        jline("PROGRESS", {"two_regular_check": n, "partitions_min3": len(parts),
                           "generator_iso_classes": len(b),
                           "partitions": ["+".join(map(str, p)) for p in parts]})
        if len(parts) != len(b):
            raise AssertionError("2-regular n=%d: %d partitions vs %d generator classes"
                                 % (n, len(parts), len(b)))
    selfcheck["two_regular"] = "partitions_min3(n) and dedupe(gen_regular(n,2)) agree for n=9,12,15 (see PROGRESS)"

    cells = []
    for (n, k) in CELLS:
        d = n - 1 - k
        t0 = time.time()
        rec = {"n": n, "k": k, "complement_degree": d}
        if d <= 2:
            parts, G = graphs_comp_deg(n, d)
            rec["partitions"] = ["+".join(map(str, p)) for p in parts]
            rec["num_classes_all"] = len(G)
            if d == 0:
                how = "complement is the empty graph: G = K_n, exactly 1 class"
            elif d == 1:
                how = "complement is a perfect matching (n even): exactly 1 class"
            else:
                how = ("complement is a disjoint union of cycles: exactly one class per partition "
                       "of n into parts >= 3; the partition list of this cell is printed in its "
                       "PROGRESS line (no hand-copied list)")
        elif d == 3:
            H = cubic[n]
            G = [comp(n, h) for h in H]
            rec["num_classes_all"] = len(G)
            connH, histH = census(n, H)
            rec["complement_side"] = {
                "classes": len(H), "connected": len(connH),
                "component_size_multisets": {"+".join(map(str, kk)): vv
                                             for kk, vv in sorted(histH.items())}}
            how = ("complement side is 3-regular on %d vertices: %d classes from the orderly "
                   "generator + isomorphism dedupe; its connected/disconnected split and the "
                   "component-size multisets are printed above and checked in-run against the "
                   "multiset prediction built from the smaller cubic orders" % (n, len(H)))
        else:
            rec["status"] = "too_large_out_of_scope"
            rec["reason"] = ("complement degree %d on %d vertices: the number of isomorphism "
                             "classes lies far beyond this run's budget, so this cell is NOT "
                             "enumerated and lies outside the claim" % (d, n))
            cells.append(rec)
            jline("PROGRESS", {"cell": [n, k], "status": "too_large_out_of_scope",
                               "complement_degree": d})
            continue
        for g in G:
            assert_regular_simple(n, g, k, "cell n=%d k=%d" % (n, k))
        conn = [g for g in G if connected(n, g)]
        rec["how"] = how
        rec["num_connected"] = len(conn)
        rec["num_disconnected"] = len(G) - len(conn)
        verdict = "EMPTY"
        cex = None
        if conn:
            verdict = "ALL_TRUE"
            for g in conn:
                w1 = tri_factor_dp(n, g, (1 << n) - 1)
                w2 = tri_factor_sets(n, g, (1 << n) - 1)
                if w1 != w2:
                    raise AssertionError("the two deciders disagree at n=%d k=%d" % (n, k))
                if not w1:
                    verdict = "COUNTEREXAMPLE"
                    cex = {"n": n, "k": k, "edges": edges_of(n, g),
                           "note": ("connected k-regular graph whose vertex set admits no "
                                    "perfect triangle factor (no n/3 disjoint triangles)")}
                    break
        rec["status"] = verdict
        if cex is not None:
            rec["counterexample"] = cex
        rec["seconds"] = round(time.time() - t0, 3)
        cells.append(rec)
        jline("PROGRESS", {"cell": [n, k], "status": verdict,
                           "classes": rec["num_classes_all"],
                           "connected": rec["num_connected"],
                           "partitions": rec.get("partitions", []),
                           "seconds": rec["seconds"]})

    for c in cells:
        print("CELL n=%d k=%d status=%s classes=%s connected=%s secs=%s"
              % (c["n"], c["k"], c["status"], c.get("num_classes_all"),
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
        "bound": ("n in {6,9,12} with 3|n: every k with 2n/3<=k<=n-1 and nk even -> 8 cells, "
                  "each enumerated completely up to isomorphism; plus n=15 with k in {12,14} "
                  "(2 cells). n=15,k=10 NOT enumerated (complement degree 4 on 15 vertices) "
                  "and outside this claim."),
        "strategy": ("complement enumeration (analytic for complement degree <=2: one class per "
                     "partition of n into parts >=3 / matching / K_n; orderly generation with "
                     "residual-symmetry breaking + isomorphism dedupe for complement degree 3) "
                     "+ two independent complete deciders for perfect triangle factors "
                     "(bitmask subset DP; set-based exact cover over frozensets) whose verdicts "
                     "are asserted to agree"),
        "scaling": {"per_cell_seconds": {"%d/%d" % (c["n"], c["k"]): c.get("seconds") for c in cells},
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
