"""midband_self_n12_k08.py -- E (leg 2), mid band, case (n,k) = (12,8). SELF-CONTAINED.

p(G) := least m such that G has an orientation in which every vertex lies on a directed
cycle of length <= m.  A simple graph has no loop and no double edge, so no orientation has
a directed 1- or 2-cycle; hence  p(G)=3  iff  some orientation puts every vertex on a
directed triangle.

Claim tested (claim_key = midband-n12-k08): every connected, bridgeless, 8-regular simple
graph on 12 vertices has p(G)=3.

Everything needed is in this one file: generator (vertex-by-vertex on the complement degree
d = n-1-k, per-level exact isomorphism dedup), exact connected/bridgeless filters, an exact
consistent-cyclic-triangle-cover DFS decider, external cross-checks, and the report.
No external module, no nauty, no SAT library.
"""

import itertools
import json
import sys
import time

N = 12
K = 8
D = N - 1 - K  # complement degree = 3


def bbits(x):
    out = []
    while x:
        low = x & -x
        out.append(low.bit_length() - 1)
        x ^= low
    return out


def degs(adj, n):
    return [bin(adj[v]).count("1") for v in range(n)]


def complement(adj, n):
    full = (1 << n) - 1
    return tuple((full & ~adj[v]) & ~(1 << v) for v in range(n))


def edge_list(adj, n):
    return [[u, v] for u in range(n) for v in bbits(adj[u]) if u < v]


def is_connected(adj, n):
    seen = 1
    front = 1
    while front:
        nxt = 0
        for v in bbits(front):
            nxt |= adj[v]
        nxt &= ~seen
        seen |= nxt
        front = nxt
    return seen == (1 << n) - 1


def is_bridgeless(adj, n):
    for u in range(n):
        for v in bbits(adj[u]):
            if u >= v:
                continue
            a2 = list(adj)
            a2[u] &= ~(1 << v)
            a2[v] &= ~(1 << u)
            seen = 1 << u
            front = 1 << u
            while front:
                nxt = 0
                for w in bbits(front):
                    nxt |= a2[w]
                nxt &= ~seen
                seen |= nxt
                front = nxt
            if not ((seen >> v) & 1):
                return False
    return True


def triangles(adj, n):
    out = []
    for u in range(n):
        hi = adj[u] & ~((1 << (u + 1)) - 1)
        for v in bbits(hi):
            common = adj[u] & adj[v] & ~((1 << (v + 1)) - 1)
            for w in bbits(common):
                out.append((u, v, w))
    return out


def tri_counts(adj, n):
    c = [0] * n
    for (a, b, cc) in triangles(adj, n):
        c[a] += 1
        c[b] += 1
        c[cc] += 1
    return c


def refine(adj, n, rounds=4):
    colors = degs(adj, n)
    for _ in range(rounds):
        sig = [(colors[v], tuple(sorted(colors[u] for u in bbits(adj[v])))) for v in range(n)]
        uniq = sorted(set(sig))
        idx = dict((s, i) for i, s in enumerate(uniq))
        colors = [idx[s] for s in sig]
    return colors


def inv(adj, n):
    c = refine(adj, n)
    tc = tri_counts(adj, n)
    dl = degs(adj, n)
    return (tuple(sorted(c)), tuple(sorted(zip(c, tc, dl))))


def is_iso(a1, a2, n, budget=400000):
    if a1 == a2:
        return True
    d1 = degs(a1, n)
    d2 = degs(a2, n)
    if sorted(d1) != sorted(d2):
        return False
    c1 = refine(a1, n)
    c2 = refine(a2, n)
    if sorted(c1) != sorted(c2):
        return False
    order = sorted(range(n), key=lambda v: (d1[v], c1[v]))
    mapping = [-1] * n
    used = [False] * n
    nodes = [0]

    def bt(k):
        if k == n:
            return True
        nodes[0] += 1
        if nodes[0] > budget:
            raise RuntimeError("iso_budget")
        v = order[k]
        for w in range(n):
            if used[w] or c2[w] != c1[v]:
                continue
            ok = True
            for u in range(n):
                if mapping[u] >= 0 and ((a1[v] >> u) & 1) != ((a2[w] >> mapping[u]) & 1):
                    ok = False
                    break
            if not ok:
                continue
            mapping[v] = w
            used[w] = True
            if bt(k + 1):
                return True
            mapping[v] = -1
            used[w] = False
        return False

    return bt(0)


def dedupe(lst, n):
    buckets = {}
    out = []
    for a in lst:
        key = inv(a, n)
        b = buckets.setdefault(key, [])
        hit = False
        for o in b:
            if is_iso(a, o, n):
                hit = True
                break
        if not hit:
            b.append(a)
            out.append(a)
    return out


def gen_regular(n, d, log=None):
    """All d-regular simple graphs on n labelled vertices up to isomorphism.

    Vertices are introduced in the order 0..n-1: when vertex i is introduced, its
    neighbourhood inside {0..i-1} is fixed.  Any d-regular graph on n vertices has such an
    ordering, so no isomorphism class is lost.  After each level the list is deduplicated up
    to isomorphism (dedup acts on the LIST of partial graphs, i.e. it keeps one representative
    per class; it never removes a completion).
    Pruning used at level i (all are necessary conditions for completability, so none can cut
    a completable partial graph):
      P1  residual degree of every old vertex <= number of remaining vertices;
      P2  sum of residuals == d * (number of remaining vertices)  (counting parity);
      P3  d - |S| <= number of remaining vertices (the new vertex must still be fillable).
    """
    levels = [[()]]
    for i in range(n):
        cur = levels[i]
        rem = n - 1 - i
        cands = []
        for adj in cur:
            res = [d - bin(adj[v]).count("1") for v in range(i)]
            avail = [v for v in range(i) if res[v] > 0]
            for r in range(0, min(d, len(avail)) + 1):
                if d - r > rem:          # P3
                    continue
                for S in itertools.combinations(avail, r):
                    tot = sum(res) - r + (d - r)
                    if tot < 0 or tot > d * rem:   # P2 (upper part)
                        continue
                    if (tot - d * rem) % 2:        # P2 (parity)
                        continue
                    Sset = set(S)
                    bad = False
                    for v in avail:
                        if res[v] - (1 if v in Sset else 0) > rem:   # P1
                            bad = True
                            break
                    if bad:
                        continue
                    newadj = list(adj) + [0]
                    for v in S:
                        newadj[v] |= 1 << i
                        newadj[i] |= 1 << v
                    cands.append(tuple(newadj))
        out = dedupe(cands, i + 1)
        levels.append(out)
        if log is not None:
            log.append({"level": i + 1, "candidates": len(cands), "iso_classes": len(out)})
    return levels[n]


# ---------------------------------------------------------------- exact decider

# for a triangle a<b<c: the two cyclic orientations, as ((i,j),val) with verts (a,b,c)
TRI_DIRS = (
    ((0, 1, True), (1, 2, True), (0, 2, False)),
    ((0, 1, False), (1, 2, False), (0, 2, True)),
)


def p3_decide(adj, n, node_budget=3000000, deadline=None):
    """Exact: exists an orientation with every vertex on a directed triangle?

    result True  -> witness (cyclic triangles + one covering triangle per vertex), self-checked;
    result False -> certificate (a vertex in no triangle, or the search tree written out);
    result None  -> budget/deadline exhausted (undecided, never reported as True/False).
    """
    tris = triangles(adj, n)
    per_v = [[] for _ in range(n)]
    for idx, (a, b, c) in enumerate(tris):
        per_v[a].append(idx)
        per_v[b].append(idx)
        per_v[c].append(idx)
    for v in range(n):
        if not per_v[v]:
            return {"result": False, "nodes": 0, "n_triangles": len(tris),
                    "why": "vertex %d lies in no triangle, so no orientation puts it on a directed triangle" % v,
                    "certificate": {"kind": "vertex_without_triangle", "vertex": v},
                    "witness": None}
    ori = {}
    cov = [False] * n
    chosen = []
    nodes = [0]
    over = [False]

    def dirs(t, f):
        a, b, c = tris[t]
        verts = (a, b, c)
        return [((verts[i], verts[j]), val) for (i, j, val) in TRI_DIRS[f]]

    def consistent(t, f):
        for key, val in dirs(t, f):
            cur = ori.get(key)
            if cur is not None and cur != val:
                return False
        return True

    sys.setrecursionlimit(100000)

    def dfs(cnt):
        nodes[0] += 1
        if nodes[0] > node_budget:
            over[0] = True
            return False
        if deadline is not None and (nodes[0] & 4095) == 0 and time.time() > deadline:
            over[0] = True
            return False
        if cnt == n:
            return True
        best = None
        for v in range(n):
            if cov[v]:
                continue
            opts = []
            for t in per_v[v]:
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
            for key, val in dirs(t, f):
                if key not in ori:
                    ori[key] = val
                    added.append(key)
            a, b, c = tris[t]
            newly = [x for x in (a, b, c) if not cov[x]]
            for x in (a, b, c):
                cov[x] = True
            chosen.append((t, f))
            if dfs(cnt + len(newly)):
                return True
            chosen.pop()
            for x in newly:
                cov[x] = False
            for key in added:
                del ori[key]
            if over[0]:
                return False
        return False

    ok = dfs(0)
    if over[0]:
        return {"result": None, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "search budget/deadline exhausted before a decision (undecided)",
                "certificate": None, "witness": None}
    if not ok:
        return {"result": False, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "the complete search tree over pairwise-consistent families of cyclically oriented triangles contains no family covering V(G)",
                "certificate": {"kind": "search_tree_exhausted", "nodes": nodes[0],
                                "n_triangles": len(tris)},
                "witness": None}
    # rebuild the orientation from the chosen triangles and self-check it
    ori2 = {}
    for (t, f) in chosen:
        for key, val in dirs(t, f):
            cur = ori2.get(key)
            if cur is not None and cur != val:
                return {"result": None, "nodes": nodes[0], "n_triangles": len(tris),
                        "why": "witness self-check failed: inconsistent edge direction in reconstruction",
                        "certificate": None, "witness": None}
            ori2[key] = val
    cyc = []
    for (a, b, c) in tris:
        if ori2.get((a, b)) is True and ori2.get((b, c)) is True and ori2.get((a, c)) is False:
            cyc.append([a, b, c])
    per = {}
    for tri in cyc:
        for x in tri:
            if x not in per:
                per[x] = tri
    if len(per) != n:
        return {"result": None, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "witness self-check failed: the reconstructed orientation covers %d of %d vertices" % (len(per), n),
                "certificate": None, "witness": None}
    return {"result": True, "nodes": nodes[0], "n_triangles": len(tris),
            "why": "found a consistent family of cyclically oriented triangles covering V(G)",
            "certificate": None,
            "witness": {"cyclic_triangles": cyc,
                        "per_vertex_triangle": dict((str(v), per[v]) for v in sorted(per)),
                        "chosen_triangles": len(chosen)},
            "selfcheck_all_vertices_covered": True}


def main():
    t0 = time.time()
    deadline = t0 + 1500.0
    n, k, d = N, K, D
    log = []
    print("PROGRESS: " + json.dumps({"stage": "start", "n": n, "k": k,
                                    "complement_degree": d}), flush=True)
    regs = gen_regular(n, d, log=log)
    for row in log:
        print("PROGRESS: " + json.dumps({"stage": "gen", "level": row["level"],
                                        "candidates": row["candidates"],
                                        "iso_classes": row["iso_classes"]}), flush=True)
    t_gen = time.time() - t0
    # external cross-check: the number of CONNECTED cubic graphs on 12 vertices is 85 (A002851)
    conn_cubic = sum(1 for a in regs if is_connected(a, n))
    ext = {"connected_cubic_found": conn_cubic, "connected_cubic_expected": 85,
           "match": conn_cubic == 85}
    print("PROGRESS: " + json.dumps({"stage": "external_check", "check": ext}), flush=True)
    graphs = [complement(a, n) for a in regs]
    n_conn = 0
    n_bfree = 0
    universe = []
    for G in graphs:
        if not is_connected(G, n):
            continue
        n_conn += 1
        if not is_bridgeless(G, n):
            continue
        n_bfree += 1
        universe.append(G)
    print("PROGRESS: " + json.dumps({"stage": "filtered", "iso_classes": len(graphs),
                                    "connected": n_conn,
                                    "connected_bridgeless": n_bfree}), flush=True)
    t_dec0 = time.time()
    ok = 0
    infeasible = []
    undecided = []
    nodes_total = 0
    sample = None
    for idx in range(len(universe)):
        G = universe[idx]
        r = p3_decide(G, n, deadline=deadline)
        nodes_total += r["nodes"]
        if r["result"] is True:
            ok += 1
            if sample is None:
                sample = {"graph_edges": edge_list(G, n), "nodes": r["nodes"],
                          "witness": r["witness"],
                          "selfcheck_all_vertices_covered": r.get("selfcheck_all_vertices_covered")}
        elif r["result"] is False:
            infeasible.append({"graph_edges": edge_list(G, n), "why": r["why"],
                               "certificate": r["certificate"], "nodes": r["nodes"]})
        else:
            undecided.append({"graph_edges": edge_list(G, n), "why": r["why"],
                              "nodes": r["nodes"]})
        if (idx + 1) % 200 == 0:
            print("PROGRESS: " + json.dumps({"stage": "deciding", "done": idx + 1,
                                            "of": len(universe), "p3": ok,
                                            "not_p3": len(infeasible),
                                            "undecided": len(undecided)}), flush=True)
    t_dec = time.time() - t_dec0
    if infeasible:
        result = "refutes"
    elif undecided:
        result = "inconclusive"
    elif ok == len(universe) and len(universe) > 0:
        result = "supports"
    else:
        result = "inconclusive"
    payload = {
        "result": result,
        "bound": {"n": n, "k": k, "nk_even": (n * k) % 2 == 0,
                  "midband": "n/2 < k <= ceil(2n/3)", "complement_degree": d,
                  "universe_size": len(universe),
                  "search_bound": "ALL isomorphism classes of 8-regular simple graphs on 12 vertices (then connected + bridgeless), i.e. the entire universe of the claim"},
        "strategy": "isomorphism-class enumeration (own vertex-by-vertex generator on complement degree 3, per-level exact iso dedup, necessary-condition pruning P1/P2/P3) + exact connected/bridgeless filter + exact consistent-cyclic-triangle DFS (options ordered by fewest consistent triangle orientations)",
        "scaling": {"gen_sec": round(t_gen, 2), "decide_sec": round(t_dec, 2),
                    "iso_classes_complement": len(graphs),
                    "universe_connected_bridgeless": len(universe),
                    "decide_sec_per_graph": round(t_dec / max(1, len(universe)), 4),
                    "levels": log},
        "observations": {
            "universe": "connected, bridgeless, 8-regular simple graphs on 12 vertices (one per isomorphism class)",
            "iso_classes_enumerated": len(graphs),
            "connected": n_conn,
            "connected_and_bridgeless": n_bfree,
            "decided_p3": ok,
            "decided_not_p3": len(infeasible),
            "undecided": len(undecided),
            "decision_nodes_total": nodes_total,
            "external_generator_check": ext,
            "pruning_used": "P1 residual<=remaining, P2 sum residuals == d*remaining (incl. parity), P3 new vertex fillable; all are necessary conditions for completability, hence no completable partial graph is dropped. Dedup by exact isomorphism acts only on the list of partial graphs (one representative per class), never on the set of completions. The decider uses no symmetry reduction at all: it enumerates every triangle with both cyclic orientations and prunes only on a genuine direction conflict (a necessary condition).",
            "sample_feasible_witness": sample,
            "infeasible_detail": infeasible[:5],
            "undecided_detail": undecided[:5],
            "universe_empty_vacuous": (len(universe) == 0),
        },
    }
    if result == "refutes":
        first = infeasible[0]
        payload["counterexample"] = ("n=%d k=%d graph on vertices 0..%d with edges=%s ; p(G)>3 because %s"
                                     % (n, k, n - 1, json.dumps(first["graph_edges"]), first["why"]))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
