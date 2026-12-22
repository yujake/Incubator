#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E check: all simple connected bridgeless k-regular graphs on n <= 9
vertices, and the exact decision of the existence of a global triangle
orientation (GTO: an orientation in which every vertex lies in a directed
3-cycle).

Coverage (why the search is exhaustive):
  * every k-regular graph on n labelled vertices has a labelling with
    N(0) = {1,...,k}; gen_regular_fixed0 enumerates ALL k-regular labelled
    graphs with that normalisation (backtracking, degree + capacity pruning)
    so every isomorphism class occurs at least once.
  * isomorphism dedupe: label-invariant key (per-vertex triangle counts,
    1-WL cell structure) + exact backtracking isomorphism test against the
    representatives kept in the bucket.

Decision `has_gto` (exact, does not assume P1):
  * a vertex v is covered by choosing distinct a,b with va,ab,bv in E and
    requiring arcs v->a, a->b, b->v; a partial choice is consistent iff no
    unordered pair is forced in both directions; unchosen edges are free.
  * sound & complete: an orientation with the property yields one witness
    triple per vertex; a consistent family of triples extends to an
    orientation.
  * cross-check 1 (brute force): for every class with m <= 12 edges, loop
    over all 2^m orientations.
  * cross-check 2: compare the decision with "every vertex lies in a
    triangle" (the P1 characterisation).

stdout: PROGRESS {...} per (n,k); final line `REPRO_RESULT: {...}`.
"""
import itertools
import json
import os
import time
from collections import Counter, defaultdict

T0 = time.time()

try:
    _popcount = int.bit_count
except AttributeError:  # pragma: no cover
    def _popcount(x):
        return bin(x).count("1")


# ---------------- k-regular labelled graph generator ----------------
def gen_regular_fixed0(n, k):
    """All k-regular labelled graphs on [0..n-1] with N(0) = {1,...,k}."""
    if k < 0 or k > n - 1:
        return []
    deg = [k] * n
    edges = []
    for j in range(1, k + 1):
        deg[0] -= 1
        deg[j] -= 1
        edges.append((0, j))
    out = []

    def ok_state():
        act = [w for w in range(n) if deg[w] > 0]
        if not act:
            return True
        c = len(act)
        s = 0
        for w in act:
            dw = deg[w]
            if dw > c - 1:
                return False
            s += dw
        return (s % 2 == 0) and (s <= c * (c - 1))

    def rec(v):
        while v < n and deg[v] == 0:
            v += 1
        if v == n:
            out.append(tuple(edges))
            return
        need = deg[v]
        cands = [w for w in range(v + 1, n) if deg[w] > 0]
        if len(cands) < need:
            return
        for comb in itertools.combinations(cands, need):
            deg[v] -= need
            for w in comb:
                deg[w] -= 1
            edges.extend((v, w) for w in comb)
            if ok_state():
                rec(v + 1)
            for w in comb:
                deg[w] += 1
            deg[v] += need
            del edges[len(edges) - need:]

    rec(1)
    return out


# ---------------- basic graph predicates ----------------
def to_adj(n, edges):
    adj = [0] * n
    for u, v in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return adj


def is_connected(adj, n):
    full = (1 << n) - 1
    seen = 1
    stack = [0]
    while stack:
        v = stack.pop()
        m = adj[v] & ~seen
        while m:
            low = m & -m
            u = low.bit_length() - 1
            m ^= low
            seen |= low
            stack.append(u)
    return seen == full


def is_bridgeless(n, edges, adj):
    """G - e connected for every edge e (exact definition of bridgeless)."""
    full = (1 << n) - 1
    for skip in range(len(edges)):
        su, sv = edges[skip]
        seen = 1
        stack = [0]
        while stack:
            v = stack.pop()
            m = adj[v] & ~seen
            while m:
                low = m & -m
                u = low.bit_length() - 1
                m ^= low
                if (v == su and u == sv) or (v == sv and u == su):
                    continue
                seen |= low
                stack.append(u)
        if seen != full:
            return False
    return True


# ---------------- invariants / isomorphism ----------------
def tri_data(adj, n):
    t = [0] * n
    for v in range(n):
        m = adj[v]
        s = 0
        while m:
            low = m & -m
            u = low.bit_length() - 1
            m ^= low
            s += _popcount(adj[v] & adj[u])
        t[v] = s // 2
    return t


def wl_colors(adj, n, init=None):
    col = list(init) if init is not None else [0] * n
    for _ in range(n + 2):
        sig = []
        for v in range(n):
            nb = tuple(sorted(col[u] for u in range(n) if (adj[v] >> u) & 1))
            sig.append((col[v], nb))
        vals = {s: i for i, s in enumerate(sorted(set(sig)))}
        new = [vals[s] for s in sig]
        if new == col:
            break
        col = new
    return col


def inv_key(adj, n):
    t = tri_data(adj, n)
    col = wl_colors(adj, n, init=t)
    hist = tuple(sorted(Counter(col).values()))
    nb_cols = tuple(sorted(
        tuple(sorted(col[u] for u in range(n) if (adj[v] >> u) & 1))
        for v in range(n)))
    return (tuple(sorted(t)), hist, nb_cols)


def iso_check(adj1, adj2, n):
    c1 = wl_colors(adj1, n)
    c2 = wl_colors(adj2, n)
    if Counter(c1) != Counter(c2):
        return False
    cls2 = defaultdict(list)
    for w, c in enumerate(c2):
        cls2[c].append(w)
    if any(c1[v] not in cls2 for v in range(n)):
        return False
    verts = sorted(range(n), key=lambda v: (len(cls2[c1[v]]), c1[v]))
    mapping = {}

    def rec(i, used):
        if i == n:
            return True
        v = verts[i]
        for w in cls2[c1[v]]:
            if (used >> w) & 1:
                continue
            ok = True
            for u, wu in mapping.items():
                if ((adj1[v] >> u) & 1) != ((adj2[w] >> wu) & 1):
                    ok = False
                    break
            if ok:
                mapping[v] = w
                if rec(i + 1, used | (1 << w)):
                    return True
                del mapping[v]
        return False

    return rec(0, 0)


# ---------------- exact decision: global triangle orientation ----------------
def triangle_coverage(adj, n):
    """True iff every vertex lies in at least one triangle."""
    for v in range(n):
        found = False
        m = adj[v]
        while m:
            low = m & -m
            u = low.bit_length() - 1
            m ^= low
            if adj[v] & adj[u]:
                found = True
                break
        if not found:
            return False
    return True


def has_gto(adj, n):
    """Exact: does an orientation exist in which every vertex lies in a
    directed 3-cycle?  Backtracking over per-vertex witness triples."""
    wit = []
    for v in range(n):
        lst = []
        m = adj[v]
        while m:
            low = m & -m
            a = low.bit_length() - 1
            m ^= low
            mm = adj[v] & adj[a]
            while mm:
                lo2 = mm & -mm
                b = lo2.bit_length() - 1
                mm ^= lo2
                if b != a and b != v:
                    lst.append((a, b))
        if not lst:
            return False
        wit.append(lst)

    out = [0] * n
    inn = [0] * n

    def rec(uncovered):
        if uncovered == 0:
            return True
        best = None
        m = uncovered
        while m:
            low = m & -m
            v = low.bit_length() - 1
            m ^= low
            feas = []
            for (a, b) in wit[v]:
                if (inn[v] >> a) & 1:
                    continue
                if (inn[a] >> b) & 1:
                    continue
                if (inn[b] >> v) & 1:
                    continue
                feas.append((a, b))
            if not feas:
                return False
            if best is None or len(feas) < len(best[1]):
                best = (v, feas)
                if len(feas) == 1:
                    break
        v, feas = best
        for (a, b) in feas:
            added = []
            for (x, y) in ((v, a), (a, b), (b, v)):
                if not ((out[x] >> y) & 1):
                    out[x] |= 1 << y
                    inn[y] |= 1 << x
                    added.append((x, y))
            unc2 = uncovered & ~((1 << a) | (1 << b) | (1 << v))
            if rec(unc2):
                return True
            for (x, y) in added:
                out[x] &= ~(1 << y)
                inn[y] &= ~(1 << x)
        return False

    return rec((1 << n) - 1)


def brute_force_gto(adj, n, edges):
    """Cross-check: loop over all 2^m orientations."""
    m = len(edges)
    eidx = {}
    for i, (u, v) in enumerate(edges):
        eidx[(u, v)] = i
        eidx[(v, u)] = i
    tris = []
    for a in range(n):
        for b in range(a + 1, n):
            if not ((adj[a] >> b) & 1):
                continue
            for c in range(b + 1, n):
                if ((adj[a] >> c) & 1) and ((adj[b] >> c) & 1):
                    tris.append((a, b, c))
    full = (1 << n) - 1
    for mask in range(1 << m):
        cov = 0
        for (a, b, c) in tris:
            ab = (mask >> eidx[(a, b)]) & 1
            bc = (mask >> eidx[(b, c)]) & 1
            ac = (mask >> eidx[(a, c)]) & 1
            if ab == 1 and bc == 1 and ac == 0:
                cov |= (1 << a) | (1 << b) | (1 << c)
            elif ab == 0 and bc == 0 and ac == 1:
                cov |= (1 << a) | (1 << b) | (1 << c)
        if cov == full:
            return True
    return False


def main():
    detail = []
    expected_fail = []
    p1_discrep = []
    bf_checked = 0
    bf_mismatch = []
    scaling = []

    for n in range(3, 10):
        for k in range(2, n):
            if (n * k) % 2 != 0:
                continue
            t0 = time.time()
            labeled = gen_regular_fixed0(n, k)
            buckets = defaultdict(list)
            for edges in labeled:
                adj = to_adj(n, edges)
                key = inv_key(adj, n)
                bl = buckets[key]
                dup = False
                for (radj, redges) in bl:
                    if iso_check(adj, radj, n):
                        dup = True
                        break
                if not dup:
                    bl.append((adj, edges))
            all_classes = []
            for bl in buckets.values():
                all_classes.extend(bl)

            cbc = []
            for (adj, edges) in all_classes:
                if not is_connected(adj, n):
                    continue
                if not is_bridgeless(n, edges, adj):
                    continue
                cbc.append((adj, edges))

            gto_true = 0
            gto_false = []
            for (adj, edges) in cbc:
                g = has_gto(adj, n)
                tc = triangle_coverage(adj, n)
                if g != tc:
                    p1_discrep.append({"n": n, "k": k, "edges": [list(e) for e in edges],
                                       "has_gto": g, "triangle_coverage": tc})
                if len(edges) <= 12:
                    bf = brute_force_gto(adj, n, edges)
                    bf_checked += 1
                    if bf != g:
                        bf_mismatch.append({"n": n, "k": k, "edges": [list(e) for e in edges],
                                            "has_gto": g, "brute_force": bf})
                if g:
                    gto_true += 1
                else:
                    gto_false.append([list(e) for e in edges])

            ncls = len(cbc)
            if 2 * k > n:
                ok = (len(gto_false) == 0) and ncls > 0
            else:
                ok = len(gto_false) > 0
            if not ok:
                expected_fail.append({"n": n, "k": k, "classes": ncls,
                                      "classes_without_GTO": len(gto_false),
                                      "classes_with_GTO": gto_true,
                                      "sample_edges": (gto_false[0] if gto_false else None)})

            el = round(time.time() - t0, 3)
            rec = {"n": n, "k": k, "labeled_fixed_N0": len(labeled),
                   "classes_total": len(all_classes),
                   "classes_connected_bridgeless": ncls,
                   "classes_with_GTO": gto_true,
                   "classes_without_GTO": len(gto_false),
                   "threshold_ok": ok, "sec": el}
            detail.append(rec)
            scaling.append({"n": n, "k": k, "labeled": len(labeled),
                            "classes": ncls, "sec": el})
            print("PROGRESS: " + json.dumps(rec, ensure_ascii=False), flush=True)

    if bf_mismatch:
        result = "inconclusive"
    elif expected_fail:
        result = "refutes"
    elif p1_discrep:
        result = "inconclusive"
    else:
        result = "supports"

    counterexample = None
    if expected_fail:
        counterexample = expected_fail[0]

    out = {
        "result": result,
        "bound": {"n_max": 9, "k": "2..n-1 with nk even"},
        "strategy": "backtracking generation (N(0)={1..k} normalisation) + exact iso dedupe (invariant + backtracking iso) + exact GTO witness-backtracking; brute-force cross-check for m<=12",
        "scaling": scaling,
        "detail": detail,
        "threshold_failures": expected_fail,
        "p1_discrepancies": p1_discrep,
        "brute_force_checked_classes": bf_checked,
        "brute_force_mismatches": bf_mismatch,
        "counterexample": counterexample,
        "elapsed_sec": round(time.time() - T0, 3),
    }

    try:
        os.makedirs("work/E", exist_ok=True)
        with open("work/E/gto-exhaustive-n9.json", "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
    except Exception as exc:  # pragma: no cover
        print("WARN: could not dump work/E/gto-exhaustive-n9.json: %r" % (exc,))

    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
