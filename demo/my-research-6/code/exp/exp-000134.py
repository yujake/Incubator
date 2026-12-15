"""midband_self_n12_k07.py -- E (leg 2), mid band, case (n,k)=(12,7). SELF-CONTAINED.

p(G) := least m such that G has an orientation in which every vertex lies on a directed
cycle of length <= m.  A simple graph has no loop and no double edge, so no orientation has
a directed 1- or 2-cycle; hence p(G)=3 iff some orientation puts every vertex on a
directed triangle.  Claim tested (claim_key=midband-n12-k07): every connected, bridgeless,
7-regular simple graph on 12 vertices has p(G)=3.

Everything needed (generator, iso test, filters, exact decider, report) is in THIS file.
"""
import itertools
import json
import sys
import time

CASE = (12, 7)
VERSION = "midband-self-2"


def bits(x):
    out = []
    while x:
        b = x & -x
        out.append(b.bit_length() - 1)
        x ^= b
    return out


def degs(adj, n):
    return [bin(adj[v]).count("1") for v in range(n)]


def complement(adj, n):
    full = (1 << n) - 1
    return tuple((full & ~adj[v]) & ~(1 << v) for v in range(n))


def edge_list(adj, n):
    return [[u, v] for u in range(n) for v in bits(adj[u]) if u < v]


def is_connected(adj, n):
    seen = 1
    fr = 1
    while fr:
        nx = 0
        for v in bits(fr):
            nx |= adj[v]
        nx &= ~seen
        seen |= nx
        fr = nx
    return seen == (1 << n) - 1


def is_bridgeless(adj, n):
    if n <= 2:
        return True
    for u in range(n):
        for v in bits(adj[u]):
            if u >= v:
                continue
            a2 = list(adj)
            a2[u] &= ~(1 << v)
            a2[v] &= ~(1 << u)
            seen = 1 << u
            fr = 1 << u
            while fr:
                nx = 0
                for w in bits(fr):
                    nx |= a2[w]
                nx &= ~seen
                seen |= nx
                fr = nx
            if not ((seen >> v) & 1):
                return False
    return True


def tris(adj, n):
    out = []
    for u in range(n):
        hi = adj[u] & ~((1 << (u + 1)) - 1)
        for v in bits(hi):
            com = adj[u] & adj[v] & ~((1 << (v + 1)) - 1)
            for w in bits(com):
                out.append((u, v, w))
    return out


def wl(adj, n, rounds=5):
    col = degs(adj, n)
    for _ in range(rounds):
        sig = []
        for v in range(n):
            sig.append((col[v], tuple(sorted(col[u] for u in bits(adj[v])))))
        uniq = sorted(set(sig))
        idx = {s: i for i, s in enumerate(uniq)}
        col = [idx[s] for s in sig]
    return col


def inv(adj, n):
    c = wl(adj, n)
    tc = [0] * n
    for (a, b, d) in tris(adj, n):
        tc[a] += 1
        tc[b] += 1
        tc[d] += 1
    return (tuple(sorted(c)), tuple(sorted(zip(c, tc))))


def iso(a, b, n):
    """exact isomorphism test a ~= b (WL colour classes + backtracking)."""
    if a == b:
        return True
    ca = wl(a, n)
    cb = wl(b, n)
    if sorted(ca) != sorted(cb):
        return False
    da = degs(a, n)
    order = sorted(range(n), key=lambda v: (da[v], ca[v]))
    m = {}
    used = set()

    def bt(k):
        if k == n:
            return True
        v = order[k]
        for w in range(n):
            if w in used or cb[w] != ca[v]:
                continue
            ok = True
            for u in m:
                if ((a[v] >> u) & 1) != ((b[w] >> m[u]) & 1):
                    ok = False
                    break
            if not ok:
                continue
            m[v] = w
            used.add(w)
            if bt(k + 1):
                return True
            del m[v]
            used.discard(w)
        return False

    return bt(0)


def gen_regular(n, d, log=None):
    """All d-regular simple graphs on n vertices up to isomorphism.

    Vertices are introduced in the order 0..n-1; when vertex i enters, its neighbourhood
    inside {0..i-1} is fixed.  Every d-regular graph has SOME vertex ordering of this shape,
    so no class is lost.  After each level the list is deduplicated up to isomorphism, and
    p(G) is isomorphism invariant, so keeping one representative per class loses no solution.
    Prunings at a level are only NECESSARY conditions for completability:
      (P1) residual degree of every old vertex <= number of remaining vertices;
      (P2) sum of residuals <= d * (number of remaining vertices);
      (P3) sum of residuals == d * (#remaining)  (mod 2).
    """
    levels = [[()]]
    for i in range(n):
        cur = levels[i]
        rem = n - i - 1
        cands = []
        for adj in cur:
            res = [d - bin(adj[v]).count("1") for v in range(i)]
            avail = [v for v in range(i) if res[v] > 0]
            for r in range(0, min(d, len(avail)) + 1):
                if d - r > rem:
                    continue
                for S in itertools.combinations(avail, r):
                    tot = sum(res) - r + (d - r)
                    if tot < 0 or tot > d * rem:
                        continue
                    if (tot - d * rem) % 2:
                        continue
                    Sset = set(S)
                    if any(res[v] - (1 if v in Sset else 0) > rem for v in avail):
                        continue
                    na = list(adj) + [0]
                    for v in S:
                        na[v] |= 1 << i
                        na[i] |= 1 << v
                    cands.append(tuple(na))
        out = []
        buckets = {}
        for a in cands:
            key = inv(a, i + 1)
            b = buckets.setdefault(key, [])
            if not any(iso(a, o, i + 1) for o in b):
                b.append(a)
                out.append(a)
        levels.append(out)
        if log is not None:
            log.append({"level": i + 1, "candidates": len(cands), "classes": len(out)})
    return levels[n]


# cyclic orientations of a triangle (a<b<c): dir0 = a->b->c->a, dir1 = a->c->b->a
TRI = (((0, 1, True), (1, 2, True), (0, 2, False)),
       ((0, 1, False), (1, 2, False), (0, 2, True)))


def p3(adj, n, budget=4000000):
    """Exact decision of p(G)=3.  True -> witness; False -> certificate; None -> undecided."""
    T = tris(adj, n)
    per = [[] for _ in range(n)]
    for i, (a, b, c) in enumerate(T):
        per[a].append(i)
        per[b].append(i)
        per[c].append(i)
    for v in range(n):
        if not per[v]:
            return {"result": False, "nodes": 0, "n_triangles": len(T),
                    "why": "vertex %d lies in no triangle of G" % v,
                    "certificate": {"kind": "vertex_without_triangle", "vertex": v}}
    orient = {}
    cov = [False] * n
    covtri = [None] * n
    chosen = []
    nodes = [0]
    hit = [False]

    def dirs(t, f):
        a, b, c = T[t]
        vs = (a, b, c)
        return [((vs[i], vs[j]), val) for (i, j, val) in TRI[f]]

    def consistent(t, f):
        for k, val in dirs(t, f):
            cur = orient.get(k)
            if cur is not None and cur != val:
                return False
        return True

    sys.setrecursionlimit(100000)

    def dfs(cnt):
        nodes[0] += 1
        if nodes[0] > budget:
            hit[0] = True
            return False
        if cnt == n:
            return True
        best = None
        for v in range(n):
            if cov[v]:
                continue
            opts = []
            for t in per[v]:
                for f in (0, 1):
                    if consistent(t, f):
                        opts.append((t, f))
            if not opts:
                return False
            if best is None or len(opts) < len(best[1]):
                best = (v, opts)
            if len(opts) == 1:
                break
        for (t, f) in best[1]:
            added = []
            for k, val in dirs(t, f):
                if k not in orient:
                    orient[k] = val
                    added.append(k)
            a, b, c = T[t]
            newly = [x for x in (a, b, c) if not cov[x]]
            for x in newly:
                cov[x] = True
                covtri[x] = t
            chosen.append((t, f))
            if dfs(cnt + len(newly)):
                return True
            chosen.pop()
            for x in newly:
                cov[x] = False
                covtri[x] = None
            for k in added:
                del orient[k]
            if hit[0]:
                return False
        return False

    ok = dfs(0)
    if hit[0]:
        return {"result": None, "nodes": nodes[0], "n_triangles": len(T),
                "why": "node budget exhausted before a decision (undecided)"}
    if not ok:
        return {"result": False, "nodes": nodes[0], "n_triangles": len(T),
                "why": "the complete consistent-cyclic-triangle search tree contains no family "
                       "covering V(G)",
                "certificate": {"kind": "search_tree_exhausted", "nodes": nodes[0],
                                "n_triangles": len(T)}}
    per_v = {str(x): list(T[covtri[x]]) for x in range(n)}
    viol = 0
    for (t, f) in chosen:
        for k, val in dirs(t, f):
            if orient.get(k) != val:
                viol += 1
    sc_cov = (len(per_v) == n and all(covtri[x] is not None for x in range(n)))
    return {"result": True, "nodes": nodes[0], "n_triangles": len(T),
            "why": "found a consistent family of cyclically oriented triangles covering V(G)",
            "witness": {"per_vertex_triangle": per_v, "chosen_triangles": len(chosen),
                        "orientation_edges": [[k[0], k[1], v] for k, v in sorted(orient.items())]},
            "selfcheck_covers_all_vertices": sc_cov,
            "selfcheck_orientation_conflicts": viol}


def main():
    n, k = CASE
    t0 = time.time()
    d = n - 1 - k
    log = []
    regs = gen_regular(n, d, log=log)
    t_gen = time.time() - t0
    for row in log:
        print("PROGRESS: " + json.dumps(dict(stage="gen", **row)), flush=True)
    graphs = [complement(a, n) for a in regs]
    conn = [g for g in graphs if is_connected(g, n)]
    uni = [g for g in conn if is_bridgeless(g, n)]
    print("PROGRESS: " + json.dumps({"stage": "generated", "n": n, "k": k,
                                     "iso_classes": len(graphs), "connected": len(conn),
                                     "connected_and_bridgeless": len(uni),
                                     "gen_sec": round(t_gen, 3)}), flush=True)
    t1 = time.time()
    ok = 0
    bad = []
    und = []
    nodes = 0
    sample = None
    integrity = 0
    for idx, g in enumerate(uni):
        r = p3(g, n)
        nodes += r["nodes"]
        if r["result"] is True:
            if not (r["selfcheck_covers_all_vertices"] and r["selfcheck_orientation_conflicts"] == 0):
                integrity += 1
            ok += 1
            if sample is None:
                sample = {"graph_edges": edge_list(g, n), "nodes": r["nodes"],
                          "witness": r["witness"],
                          "selfcheck": [r["selfcheck_covers_all_vertices"],
                                        r["selfcheck_orientation_conflicts"]]}
        elif r["result"] is False:
            bad.append({"graph_edges": edge_list(g, n), "why": r["why"],
                        "certificate": r["certificate"], "nodes": r["nodes"]})
        else:
            und.append({"graph_edges": edge_list(g, n), "why": r["why"], "nodes": r["nodes"]})
        if (idx + 1) % 200 == 0:
            print("PROGRESS: " + json.dumps({"stage": "deciding", "done": idx + 1,
                                             "of": len(uni), "p3": ok,
                                             "not_p3": len(bad), "undecided": len(und)}),
                  flush=True)
    t_dec = time.time() - t1
    if bad:
        result = "refutes"
    elif und or integrity:
        result = "inconclusive"
    elif ok == len(uni):
        result = "supports"
    else:
        result = "inconclusive"
    payload = {
        "result": result,
        "bound": {"n": n, "k": k, "nk_even": (n * k) % 2 == 0,
                  "midband": "n/2 < k <= ceil(2n/3)", "complement_degree": d,
                  "universe_size": len(uni),
                  "search_bound": "ALL isomorphism classes of %d-regular simple graphs on %d "
                                  "vertices (then connected + bridgeless filter) = the entire "
                                  "universe of the claim" % (k, n)},
        "strategy": "isomorphism-class enumeration (own vertex-by-vertex generator on complement "
                    "degree d=%d with per-level exact iso dedup, necessary-condition pruning "
                    "P1/P2/P3) + exact connected/bridgeless filter + exact true-false DFS over "
                    "consistent families of cyclically oriented triangles" % d,
        "scaling": {"gen_sec": round(t_gen, 3), "decide_sec": round(t_dec, 3),
                    "iso_classes": len(graphs), "universe": len(uni),
                    "decide_sec_per_graph": round(t_dec / max(1, len(uni)), 5)},
        "observations": {
            "universe": "connected, bridgeless, %d-regular simple graphs on %d vertices" % (k, n),
            "iso_classes_enumerated": len(graphs), "connected": len(conn),
            "connected_and_bridgeless": len(uni), "decided_p3": ok,
            "decided_not_p3": len(bad), "undecided": len(und), "decision_nodes_total": nodes,
            "decision_integrity_failures": integrity,
            "generator": {"name": "own vertex-by-vertex on complement degree d",
                          "prunings": "P1 residual<=remaining, P2 sum(residual)<=d*remaining, "
                                      "P3 parity (all necessary conditions)",
                          "dedup": "per level, WL colour refinement + triangle-count invariant "
                                   "bucketing, then exact iso test inside buckets"},
            "decision_space": "all pairwise-consistent families of cyclically oriented triangles "
                              "(exact DFS, no automorphism reduction applied)",
            "env": {"python": sys.version.split()[0], "lib": VERSION, "geng": None},
            "sample_feasible_witness": sample,
            "infeasible_detail": bad[:3], "undecided_detail": und[:3],
            "universe_empty_vacuous": (len(uni) == 0),
        },
    }
    if result == "refutes":
        f = bad[0]
        payload["counterexample"] = ("n=%d k=%d edges=%s : p(G)>3 because %s"
                                     % (n, k, json.dumps(f["graph_edges"]), f["why"]))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0 if result != "inconclusive" else 4


if __name__ == "__main__":
    raise SystemExit(main())
