#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D2 v3 (supersedes exp:000043 v1 and exp:000052 v2, which crashed in its own
self-check with 'orientation decider vs brute force mismatch'; v3 rewrites the
orientation decider as a clean complete search over 'which cyclic triangle
satisfies which vertex' and re-does the brute-force cross-check from scratch).

WHAT IS DECIDED, exactly and exhaustively.
Cells: 4 <= n <= 13, n % 3 in {1,2}, k integer with ceil(2n/3) <= k <= n-1 and
n*k even.  The list is COMPUTED by the program from these inequalities (nothing is
transcribed by hand); the k values killed by the parity condition are printed in
REPRO_RESULT.dropped_parity.
For every cell and every connected n-vertex k-regular simple graph G in it:
  (A) some orientation of G puts every vertex on a directed triangle;
  (B) some S subset of V(G) with |S| = 1 if n%3==1 else |S| = 2 makes G-S admit a
      perfect triangle factor T that contains a triangle having at least two
      neighbours (in G) of some vertex of S.

ENUMERATION (complete up to isomorphism, no sampling, no time cut-off).
For every cell d := n-1-k satisfies 0 <= d <= 2 (the program asserts this), so the
complement of G is d-regular and the isomorphism classes are analytic:
  d=0: G = K_n, exactly one class;
  d=1: n even, complement is a perfect matching, exactly one class;
  d=2: complement is 2-regular = disjoint union of cycles of length >= 3, and a
disjoint union of cycles is determined up to isomorphism by the multiset of its
component lengths; so classes <-> partitions of n into parts >= 3, one class each.
The class count of every cell is therefore exact and is printed (num_classes_all).
Connectivity is decided per graph (bitmask BFS) and printed (num_connected); the
claim quantifies over connected graphs only, and no graph is dropped silently.

DECISION SIDE (complete, not heuristic).
(A) complete backtracking: pick an unsatisfied vertex v, try every triangle through v
    and every cyclic orientation of that triangle consistent with the orientations
already fixed, commit, recurse; every solution has v satisfied by some cyclic
triangle, so no solution is lost.  Every witness produced is verified independently
(verify_orientation) before it is believed.
(B) existential over factors T, so the decision is: for each S, for each candidate
triangle tau (in G-S) that carries >= 2 neighbours of some vertex of S, ask whether
G-S-tau has a perfect triangle factor; that sub-question is a complete exact-cover
recursion (branch on the lowest uncovered vertex, memoise failed masks) and is
cross-checked by an independent bottom-up subset DP that builds its triangles
directly from the adjacency bits (it does not share any triangle list with the
recursion) -- mismatches are counted and must be 0.
"""
import sys, json, time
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


def edges_of(n, adj):
    return [[u, v] for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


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


def assert_regular_simple(n, adj, k):
    for v in range(n):
        assert not ((adj[v] >> v) & 1), "self-loop at %d" % v
        assert pc(adj[v]) == k, "degree of %d is %d, expected %d" % (v, pc(adj[v]), k)
    for u in range(n):
        for v in range(u + 1, n):
            assert ((adj[u] >> v) & 1) == ((adj[v] >> u) & 1), "asymmetric edge %d%d" % (u, v)


def tri_in(n, adj, mask):
    """All triangles (a<b<c) with all three vertices inside mask."""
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


def tri_factor(n, adj, mask, memo=None):
    """Exact cover of mask by vertex-disjoint triangles: a witness list or None."""
    if memo is None:
        memo = set()
    if mask == 0:
        return []
    if mask in memo:
        return None
    v = (mask & -mask).bit_length() - 1
    for t in tri_in(n, adj, mask):
        if v not in t:
            continue
        tm = (1 << t[0]) | (1 << t[1]) | (1 << t[2])
        r = tri_factor(n, adj, mask & ~tm, memo)
        if r is not None:
            return [t] + r
    memo.add(mask)
    return None


def tri_factor_dp(n, adj, mask):
    """Independent bottom-up decision: cov[mask] built from adjacency bits alone."""
    cov = [False] * (mask + 1)
    cov[0] = True
    for m in range(1, mask + 1):
        if m & ~mask:
            continue
        low = m & -m
        v = low.bit_length() - 1
        rest = m & ~low
        ok = False
        others = [u for u in range(n) if (rest >> u) & 1]
        for a in range(len(others)):
            u = others[a]
            if not ((adj[v] >> u) & 1):
                continue
            for b in range(a + 1, len(others)):
                w = others[b]
                if not (((adj[v] >> w) & 1) and ((adj[u] >> w) & 1)):
                    continue
                if cov[m & ~((1 << v) | (1 << u) | (1 << w))]:
                    ok = True
                    break
            if ok:
                break
        cov[m] = ok
    return cov[mask]


# ---------------- (A) orientation: every vertex on a directed triangle -------------

def _cyclic_opts(t, cur):
    """Cyclic orientations of triangle t consistent with the partial orientation cur.

    cur maps (min,max) -> True if min->max else False.  Returns list of dicts of new
    edge assignments (possibly empty).
    """
    a, b, c = t
    perms = [(a, b, c), (a, c, b), (b, a, c), (b, c, a), (c, a, b), (c, b, a)]
    out = []
    for (x, y, z) in perms:
        if not (((adj_global[x] >> y) & 1) and ((adj_global[y] >> z) & 1)
                and ((adj_global[z] >> x) & 1)):
            continue
        need = {}
        ok = True
        for (p, q) in ((x, y), (y, z), (z, x)):
            key = (p, q) if p < q else (q, p)
            val = True if p < q else False
            if key in cur:
                if cur[key] != val:
                    ok = False
                    break
            else:
                if key in need and need[key] != val:
                    ok = False
                    break
                need[key] = val
        if ok:
            out.append(need)
    return out


adj_global = None


def orient_decide(n, adj):
    """Complete search: returns orientation dict {(min,max): bool} or None."""
    global adj_global
    adj_global = adj
    tris = tri_in(n, adj, (1 << n) - 1)
    by_v = {v: [t for t in tris if v in t] for v in range(n)}
    cur = {}

    def rec(unsat):
        if not unsat:
            return True
        best = None
        best_opts = None
        for v in unsat:
            opts = []
            for t in by_v[v]:
                for need in _cyclic_opts(t, cur):
                    opts.append((t, need))
            if not opts:
                return False
            if best_opts is None or len(opts) < len(best_opts):
                best, best_opts = v, opts
                if len(best_opts) == 1:
                    break
        rest = tuple(x for x in unsat if x != best)
        seen_sig = set()
        for (t, need) in best_opts:
            sig = (tuple(sorted(need.items())), tuple(sorted(t)))
            if sig in seen_sig:
                continue
            seen_sig.add(sig)
            added = [k for k in need if k not in cur]
            for k in added:
                cur[k] = need[k]
            newly = set(x for x in t if x in rest)
            if rec(tuple(x for x in rest if x not in newly)):
                return True
            for k in added:
                del cur[k]
        return False

    ok = rec(tuple(range(n)))
    return dict(cur) if ok else None


def verify_orientation(n, adj, orient):
    """Independent verification of a witness: every vertex lies on a cyclic triangle."""
    base = {(min(u, v), max(u, v)): True for u in range(n) for v in range(u + 1, n)
            if ((adj[u] >> v) & 1) and False}
    arcs = set()
    for u in range(n):
        for v in range(u + 1, n):
            if not ((adj[u] >> v) & 1):
                continue
            d = orient.get((u, v))
            assert d is not None, "edge %d-%d unoriented" % (u, v)
            arcs.add((u, v) if d else (v, u))
    bad = []
    for v in range(n):
        ok = False
        for t in tri_in(n, adj, (1 << n) - 1):
            if v not in t:
                continue
            a, b, c = t
            if ((a, b) in arcs and (b, c) in arcs and (c, a) in arcs) or \
               ((a, c) in arcs and (c, b) in arcs and (b, a) in arcs):
                ok = True
                break
        if not ok:
            bad.append(v)
    return bad


def brute_orient_ok(n, adj):
    """Brute force over all 2^|E| orientations (only used as a self-check on tiny graphs)."""
    es = [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]
    m = len(es)
    assert m <= 12, "brute force refused on %d edges" % m
    tris = tri_in(n, adj, (1 << n) - 1)
    for bits in range(1 << m):
        arcs = set()
        for i, (u, v) in enumerate(es):
            arcs.add((u, v) if ((bits >> i) & 1) else (v, u))
        covered = set()
        for (a, b, c) in tris:
            if ((a, b) in arcs and (b, c) in arcs and (c, a) in arcs) or \
               ((a, c) in arcs and (c, b) in arcs and (b, a) in arcs):
                covered |= {a, b, c}
        if len(covered) == n:
            return True
    return False


# ---------------- (B) absorption -------------

def absorption_for_graph(n, adj, k):
    """Return (list of absorbing S, total #absorbing S, deleted-size s, witness)."""
    s = 1 if n % 3 == 1 else 2
    full = (1 << n) - 1
    hits = []
    witness = None
    for S in combinations(range(n), s):
        mask = full
        for x in S:
            mask &= ~(1 << x)
        nbrs = set()
        for x in S:
            for u in range(n):
                if (adj[x] >> u) & 1:
                    nbrs.add(u)
        nbrs &= {v for v in range(n) if (mask >> v) & 1}
        found = None
        for tau in tri_in(n, adj, mask):
            cnt = len([x for x in tau if x in nbrs])
            if cnt < 2:
                continue
            tm = (1 << tau[0]) | (1 << tau[1]) | (1 << tau[2])
            rest = tri_factor(n, adj, mask & ~tm)
            if rest is not None:
                found = {"S": list(S), "tau": list(tau),
                         "factor": [list(x) for x in ([tau] + rest)]}
                break
        if found is not None:
            hits.append(list(S))
            if witness is None:
                witness = found
    return hits, len(hits), s, witness


# ---------------- enumeration -------------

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


def graphs_for_cell(n, k):
    d = n - 1 - k
    assert d in (0, 1, 2), "cell (%d,%d) has complement degree %d" % (n, k, d)
    if d == 0:
        return [tuple(((1 << n) - 1) & ~(1 << v) for v in range(n))], "d=0: G = K_n (exactly 1 class)"
    if d == 1:
        assert n % 2 == 0, "1-regular graph on odd n"
        es = [(v, v + 1) for v in range(0, n, 2)]
        return [comp(n, mk(n, es))], "d=1: complement is a perfect matching (exactly 1 class)"
    out = []
    for part in partitions_min3(n):
        es = []
        base = 0
        for p in part:
            cyc = list(range(base, base + p))
            for i in range(p):
                a, b = cyc[i], cyc[(i + 1) % p]
                es.append((min(a, b), max(a, b)))
            base += p
        out.append(comp(n, mk(n, es)))
    return out, ("d=2: complement is 2-regular; one iso class per partition of n into "
                "parts >= 3 (%d partitions here)" % len(out))


def cells_computed():
    cells = []
    dropped = []
    for n in range(4, 14):
        if n % 3 not in (1, 2):
            continue
        lo = -((-2 * n) // 3)
        for k in range(lo, n):
            if (n * k) % 2:
                dropped.append([n, k])
            else:
                cells.append((n, k))
    return cells, dropped


def main():
    cells, dropped = cells_computed()
    jline("PROGRESS", {"cells": [[a, b] for a, b in cells], "dropped_parity": dropped,
                       "note": "cells computed from n<=13, n%3 in {1,2}, ceil(2n/3)<=k<=n-1, n*k even"})

    # --- self-check 1: decider vs brute force on the two smallest enumerated graphs
    selfcheck = []
    for (n, k) in [(4, 3), (5, 4)]:
        gs, _ = graphs_for_cell(n, k)
        mism = 0
        for g in gs:
            w = orient_decide(n, g)
            a = w is not None
            b = brute_orient_ok(n, g)
            if a != b:
                mism += 1
        selfcheck.append({"n": n, "k": k, "edges": len(edges_of(n, gs[0])),
                          "decider_vs_bruteforce_mismatches": mism})
        jline("PROGRESS", {"selfcheck": "orientation decider vs brute force", "n": n,
                           "mismatches": mism})
        assert mism == 0, "orientation decider vs brute force mismatch on n=%d" % n

    # --- self-check 2: exact-cover recursion vs independent subset DP, all (graph, mask)
    pairs = 0
    mism2 = 0
    for (n, k) in cells:
        gs, _ = graphs_for_cell(n, k)
        for g in gs:
            full = (1 << n) - 1
            s = 1 if n % 3 == 1 else 2
            for S in combinations(range(n), s):
                m = full
                for x in S:
                    m &= ~(1 << x)
                pairs += 1
                if (tri_factor(n, g, m) is not None) != tri_factor_dp(n, g, m):
                    mism2 += 1
    jline("PROGRESS", {"selfcheck": "exact cover vs subset DP", "pairs": pairs,
                       "mismatches": mism2})
    assert mism2 == 0, "exact-cover recursion vs subset DP mismatch"

    out_cells = []
    bad = []
    for (n, k) in cells:
        t0 = time.time()
        graphs, how = graphs_for_cell(n, k)
        assert len(graphs) == len(set(graphs)), "duplicate object inside cell %d/%d" % (n, k)
        conn = []
        for g in graphs:
            assert_regular_simple(n, g, k)
            if connected(n, g):
                conn.append(g)
        or_fail = []
        or_ok = 0
        no_abs = []
        abs_total = 0
        abs_pts = 0
        s_size = 1 if n % 3 == 1 else 2
        for g in conn:
            w = orient_decide(n, g)
            if w is None:
                or_fail.append(edges_of(n, g))
            else:
                badv = verify_orientation(n, g, w)
                assert not badv, "witness does not verify on an n=%d graph: %s" % (n, badv)
                or_ok += 1
            hits, cnt, _s, _w = absorption_for_graph(n, g, k)
            if cnt == 0:
                no_abs.append(edges_of(n, g))
            else:
                abs_total += 1
                abs_pts += cnt
        rec = {"n": n, "k": k, "d": n - 1 - k, "how": how,
               "num_classes_all": len(graphs), "num_connected": len(conn),
               "orientation_ok": or_ok, "orientation_fail_count": len(or_fail),
               "orientation_fail_witnesses": or_fail[:3],
               "graphs_with_absorption": abs_total,
               "graphs_without_absorption": no_abs[:3],
               "graphs_without_absorption_count": len(no_abs),
               "absorbing_sets_total": abs_pts, "deleted_vertices": s_size,
               "seconds": round(time.time() - t0, 3)}
        if or_fail or no_abs:
            bad.append({"n": n, "k": k, "orientation_fail": or_fail[:1],
                        "graphs_without_absorption": no_abs[:1]})
        out_cells.append(rec)
        jline("PROGRESS", {"cell": [n, k], "classes": len(graphs), "connected": len(conn),
                           "orient_fail": len(or_fail), "without_abs": len(no_abs),
                           "secs": rec["seconds"]})
        print("CELL n=%d k=%d classes=%d connected=%d orient_ok=%d orient_fail=%d "
              "abs_graphs=%d absorbing_sets=%d (|S|=%d) secs=%s"
              % (n, k, len(graphs), len(conn), or_ok, len(or_fail), abs_total, abs_pts,
                 s_size, rec["seconds"]), flush=True)

    result = "refutes" if bad else "supports"
    res = {
        "result": result,
        "bound": ("4 <= n <= 13 with n % 3 in {1,2}, ceil(2n/3) <= k <= n-1, n*k even; "
                  "every cell enumerated completely up to isomorphism (complement degree "
                  "d = n-1-k is 0, 1 or 2 in every cell, so the class count is exact and "
                  "analytic); n = 14 is outside the requested bound n <= 13 (not too_large), "
                  "and the k values killed by n*k odd are listed in dropped_parity."),
        "strategy": ("analytic complement enumeration (d=0: K_n; d=1: K_n minus a perfect "
                     "matching; d=2: one class per partition of n into parts >= 3) + complete "
                     "backtracking over cyclic-triangle witnesses for (A) with independent "
                     "verification of every witness + complete exact-cover recursion for (B) "
                     "with an independent subset-DP cross-check"),
        "scaling": {"total_seconds": round(time.time() - T0, 3),
                    "per_cell_seconds": {"%d/%d" % (c["n"], c["k"]): c["seconds"]
                                         for c in out_cells},
                    "selfchecks": selfcheck,
                    "exact_cover_vs_dp": {"pairs": pairs, "mismatches": mism2}},
        "dropped_parity": dropped,
        "cells": out_cells,
        "counterexample": bad[0] if bad else None,
    }
    jline("REPRO_RESULT", res)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        jline("SCRIPT_ERROR", {"type": type(exc).__name__, "msg": str(exc)})
        raise
