#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E task1: exhaustive enumeration of simple connected bridgeless k-regular
graphs for 3<=n<=9 (all valid k) and n=10 (k in {6,7,8,9}), plus exact
decision of the global-triangle-orientation property (every vertex lies in
some directed 3-cycle).

Method:
  * generator: backtracking over labeled d-regular graphs on [0..n-1] with
    N(0) = {1..d}, d = min(k, n-1-k).  If d < k the complement is taken
    (k-regular <-> (n-1-k)-regular is a bijection on graph classes).
  * iso dedupe: individualization-refinement canonical certificate; for small
    generated counts a pairwise isomorphism check is run as well and the two
    class counts are compared.
  * decision: complete backtracking over witness choices (for each vertex an
    ordered triangle v->a->b->v, consistency = no opposite arc forced),
    MRV + forward checking.  For m<=16 brute force over all 2^m orientations.

Output: PROGRESS per (n,k); last line `REPRO_RESULT: {...}`.
Also dumps the kept graph list to work/E/enum.json for tasks 2 and 3.
"""
import itertools
import json
import os
import sys
import time

T0 = time.time()


# ---------------- k-regular labeled graph generator ----------------
def gen_regular_fixed0(n, d):
    """All d-regular labeled graphs on [0..n-1] with N(0) = {1..d}."""
    deg = [d] * n
    edges = []
    for j in range(1, d + 1):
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


def adj_masks(n, edges):
    adj = [0] * n
    for u, v in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return adj


def complement_edges(n, edges):
    s = set()
    for u, v in edges:
        s.add((u, v) if u < v else (v, u))
    return tuple((i, j) for i in range(n) for j in range(i + 1, n) if (i, j) not in s)


# ---------------- canonical certificate (individualization-refinement) ----------------
def canonical_cert(n, adj):
    nbrs = [[w for w in range(n) if (adj[v] >> w) & 1] for v in range(n)]
    best = [None]

    def refine(col):
        while True:
            sigs = [(col[v], tuple(sorted(col[w] for w in nbrs[v]))) for v in range(n)]
            uniq = sorted(set(sigs))
            if len(uniq) == len(set(col)):
                return col
            m = {s: i for i, s in enumerate(uniq)}
            col = tuple(m[s] for s in sigs)

    def cert_of(col):
        order = sorted(range(n), key=lambda v: col[v])
        pos = [0] * n
        for i, v in enumerate(order):
            pos[v] = i
        rows = []
        for v in order:
            m = 0
            for w in nbrs[v]:
                m |= 1 << pos[w]
            rows.append(m)
        return tuple(rows)

    def search(col):
        col = refine(col)
        cells = {}
        for v, c in enumerate(col):
            cells.setdefault(c, []).append(v)
        cand = [(len(vs), c) for c, vs in cells.items() if len(vs) > 1]
        if not cand:
            cc = cert_of(col)
            if best[0] is None or cc < best[0]:
                best[0] = cc
            return
        cell = cells[min(cand)[1]]
        lo = min(col) - 1
        for v in cell:
            nc = list(col)
            nc[v] = lo
            search(tuple(nc))

    search(tuple([0] * n))
    return best[0]


def cert_to_edges(n, cert):
    es = []
    for i, row in enumerate(cert):
        for j in range(i + 1, n):
            if (row >> j) & 1:
                es.append((i, j))
    return tuple(es)


def dedupe_canonical(n, gen):
    seen = {}
    for edges in gen:
        adj = adj_masks(n, edges)
        cert = canonical_cert(n, adj)
        if cert not in seen:
            seen[cert] = cert_to_edges(n, cert)
    return list(seen.values())


# ---------------- pairwise isomorphism check (small cases) ----------------
def tri_counts(n, adj):
    tc = []
    for v in range(n):
        nb = [w for w in range(n) if (adj[v] >> w) & 1]
        c = 0
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                if (adj[nb[i]] >> nb[j]) & 1:
                    c += 1
        tc.append(c)
    return tc


def is_iso(n, adj1, adj2):
    tc1 = tri_counts(n, adj1)
    tc2 = tri_counts(n, adj2)
    if sorted(tc1) != sorted(tc2):
        return False
    order = sorted(range(n), key=lambda v: (-tc1[v], v))
    mapping = [-1] * n
    used = [False] * n

    def bt(i):
        if i == n:
            return True
        v = order[i]
        for w in range(n):
            if used[w] or tc2[w] != tc1[v]:
                continue
            ok = True
            for j in range(i):
                u = order[j]
                if ((adj1[v] >> u) & 1) != ((adj2[w] >> mapping[u]) & 1):
                    ok = False
                    break
            if ok:
                mapping[v] = w
                used[w] = True
                if bt(i + 1):
                    return True
                used[w] = False
                mapping[v] = -1
        return False

    return bt(0)


def dedupe_pairwise(n, gen):
    reps = []
    rep_adjs = []
    for edges in gen:
        adj = adj_masks(n, edges)
        hit = False
        for radj in rep_adjs:
            if is_iso(n, adj, radj):
                hit = True
                break
        if not hit:
            reps.append(edges)
            rep_adjs.append(adj)
    return reps


# ---------------- connected / bridgeless ----------------
def is_connected(n, adj):
    seen = 1
    stack = [0]
    while stack:
        u = stack.pop()
        m = adj[u]
        while m:
            b = m & -m
            w = b.bit_length() - 1
            m ^= b
            if not ((seen >> w) & 1):
                seen |= 1 << w
                stack.append(w)
    return seen == (1 << n) - 1


def is_bridgeless(n, edges):
    m = len(edges)
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        adj[u].append((v, i))
        adj[v].append((u, i))
    for skip in range(m):
        seen = [False] * n
        seen[0] = True
        st = [0]
        c = 1
        while st:
            u = st.pop()
            for (w, i) in adj[u]:
                if i == skip or seen[w]:
                    continue
                seen[w] = True
                c += 1
                st.append(w)
        if c != n:
            return False
    return True


# ---------------- exact decision: global triangle orientation ----------------
def decide_W(n, edges):
    """True iff some orientation puts every vertex in a directed 3-cycle.

    Equivalence: an orientation makes v covered iff there is an ordered pair
    (a,b) with a,b in N(v), ab in E, and arcs v->a, a->b, b->v.  So we search
    over choices of one witness pair per vertex with consistency = no arc is
    forced in both directions.  Completeness: any orientation yields such a
    choice; any consistent choice extends to an orientation.
    """
    adj = adj_masks(n, edges)
    cands = []
    for v in range(n):
        nb = [w for w in range(n) if (adj[v] >> w) & 1]
        lst = []
        for a in nb:
            for b in nb:
                if a != b and ((adj[a] >> b) & 1):
                    lst.append((a, b))
        cands.append(lst)
    no_tri = [v for v in range(n) if not cands[v]]
    if no_tri:
        return False, {"reason": "vertex_in_no_triangle", "vertices": no_tri}, 0

    out = [0] * n
    assigned = [False] * n
    nodes = [0]
    LIMIT = 400000

    def dfs(cnt):
        if cnt == n:
            return True
        nodes[0] += 1
        if nodes[0] > LIMIT:
            raise RuntimeError("node_limit_exceeded")
        bestv = -1
        bestlist = None
        for v in range(n):
            if assigned[v]:
                continue
            vl = []
            ov = out[v]
            for (a, b) in cands[v]:
                if (out[a] >> v) & 1:
                    continue
                if (out[b] >> a) & 1:
                    continue
                if (ov >> b) & 1:
                    continue
                vl.append((a, b))
            if not vl:
                return False
            if bestlist is None or len(vl) < len(bestlist):
                bestv = v
                bestlist = vl
        v = bestv
        assigned[v] = True
        for (a, b) in bestlist:
            saved = out[:]
            out[v] |= 1 << a
            out[a] |= 1 << b
            out[b] |= 1 << v
            if dfs(cnt + 1):
                return True
            out[:] = saved
        assigned[v] = False
        return False

    ok = dfs(0)
    return bool(ok), {}, nodes[0]


def brute_force_W(n, edges, max_m=16):
    m = len(edges)
    if m > max_m:
        return None
    for mask in range(1 << m):
        out = [0] * n
        for i in range(m):
            u, v = edges[i]
            if (mask >> i) & 1:
                out[u] |= 1 << v
            else:
                out[v] |= 1 << u
        inn = [0] * n
        for u in range(n):
            mm = out[u]
            while mm:
                b = mm & -mm
                w = b.bit_length() - 1
                mm ^= b
                inn[w] |= 1 << u
        ok = True
        for v in range(n):
            mm = out[v]
            cov = False
            while mm:
                b = mm & -mm
                a = b.bit_length() - 1
                mm ^= b
                if out[a] & inn[v]:
                    cov = True
                    break
            if not cov:
                ok = False
                break
        if ok:
            return True
    return False


# ---------------- main ----------------
def main():
    print("cwd=%s" % os.getcwd())
    cases = []
    for n in range(3, 10):
        for k in range(2, n):
            if (n * k) % 2 == 0:
                cases.append((n, k))
    for k in (6, 7, 8, 9):
        cases.append((10, k))
    cases.sort()

    scaling = {}
    records = []
    gt_total = gt_true = gt_false = 0
    le_total = le_true = le_false = 0
    counterexamples = []
    failures_le = []
    unknown = []
    checks = {}

    for (n, k) in cases:
        t1 = time.time()
        d = min(k, n - 1 - k)
        use_comp = d < k
        gen = gen_regular_fixed0(n, d)
        n_gen = len(gen)
        key = "%d,%d" % (n, k)
        if n_gen <= 1500:
            classes = dedupe_pairwise(n, gen)
            classes_c = dedupe_canonical(n, gen)
            agree = (len(classes) == len(classes_c))
            checks[key] = {"pairwise_classes": len(classes), "canonical_classes": len(classes_c), "agree": agree}
            if not agree:
                classes = classes_c
        else:
            classes = dedupe_canonical(n, gen)
            checks[key] = {"canonical_classes": len(classes)}
        if use_comp:
            kgraphs = [complement_edges(n, e) for e in classes]
        else:
            kgraphs = list(classes)
        kept = []
        for e in kgraphs:
            adj = adj_masks(n, e)
            if is_connected(n, adj) and is_bridgeless(n, e):
                kept.append(e)
        w_true = 0
        w_false = 0
        bf_checked = 0
        bf_agree = 0
        for e in kept:
            try:
                w, info, nodes = decide_W(n, e)
            except Exception as ex:
                w = None
                info = {"error": str(ex)}
                nodes = -1
                unknown.append({"n": n, "k": k, "edges": [list(x) for x in e], "error": str(ex)})
            m = len(e)
            bf = None
            if m <= 16 and w is not None:
                bf = brute_force_W(n, e)
                bf_checked += 1
                if bf == w:
                    bf_agree += 1
            if w is True:
                w_true += 1
            elif w is False:
                w_false += 1
            records.append({"n": n, "k": k, "edges": [[int(u), int(v)] for (u, v) in e],
                            "m": m, "W": w, "bf": bf, "nodes": int(nodes)})
            if 2 * k > n:
                gt_total += 1
                if w is True:
                    gt_true += 1
                elif w is False:
                    gt_false += 1
                    counterexamples.append({"n": n, "k": k, "edges": [[int(u), int(v)] for (u, v) in e]})
            else:
                le_total += 1
                if w is True:
                    le_true += 1
                elif w is False:
                    le_false += 1
                    if len(failures_le) < 5:
                        failures_le.append({"n": n, "k": k, "edges": [[int(u), int(v)] for (u, v) in e]})
        dt = time.time() - t1
        scaling[key] = {"generated": n_gen, "iso_classes": len(classes), "connected_bridgeless": len(kept),
                        "W_true": w_true, "W_false": w_false, "sec": round(dt, 2),
                        "d": d, "complement": bool(use_comp),
                        "bruteforce_checked": bf_checked, "bruteforce_agree": bf_agree}
        print("PROGRESS: " + json.dumps({"n": n, "k": k, "generated": n_gen, "iso_classes": len(classes),
                                         "connected_bridgeless": len(kept), "W_true": w_true,
                                         "W_false": w_false, "sec": round(dt, 2)}, ensure_ascii=False))
        sys.stdout.flush()

    if unknown:
        result = "inconclusive"
    elif counterexamples:
        result = "refutes"
    else:
        result = "supports"

    out = {
        "result": result,
        "bound": "k>n/2 with n<=10 exhaustively: n=3..9 all valid k (nk even, 2<=k<=n-1) plus n=10 with k in {6,7,8,9}; all simple connected bridgeless k-regular graphs up to isomorphism",
        "strategy": "backtracking generator N(0)={1..d} d=min(k,n-1-k) + complement when d<k + individualization-refinement canonical dedupe (pairwise iso check cross-checked for small cases) + complete witness-choice backtracking (MRV+forward checking), brute force over 2^m orientations when m<=16",
        "scaling": scaling,
        "k_gt_half": {"graphs": gt_total, "W_true": gt_true, "W_false": gt_false, "counterexamples": counterexamples},
        "k_le_half": {"graphs": le_total, "W_true": le_true, "W_false": le_false, "sample_failures": failures_le},
        "dedupe_checks": checks,
        "undetermined": len(unknown),
        "total_elapsed_sec": round(time.time() - T0, 2),
    }
    if counterexamples:
        out["counterexample"] = counterexamples[0]

    payload = {"cases": [{"n": n, "k": k} for (n, k) in cases], "graphs": records}
    try:
        os.makedirs("work/E", exist_ok=True)
        with open("work/E/enum.json", "w") as f:
            json.dump(payload, f)
        print("WROTE work/E/enum.json graphs=%d" % len(records))
    except Exception as ex:
        print("ENUM_FILE_WRITE_FAILED: %s" % ex)
    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
