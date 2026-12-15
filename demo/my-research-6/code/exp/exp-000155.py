"""midband_self_n12_k07_v2.py -- E (leg 2), (n,k) = (12,7). SELF-CONTAINED.

p(G) := least m such that G has an orientation in which every vertex lies on a directed
cycle of length <= m.  A simple graph has no loop and no double edge, so no orientation has
a directed 1- or 2-cycle; hence  p(G)=3  iff  some orientation puts every vertex on a
directed triangle.

Claim tested (claim_key = midband-n12-k07): every connected, bridgeless, 7-regular simple
graph on 12 vertices has p(G)=3.

Difference vs exp:000134 (v1 of this case): that run was killed by the 600 s timeout inside
generation, exit_code=None, so nothing was claimed.  Same generator, larger timeout, and the
witness is now VERIFIED before it is accepted: if the reconstructed orientation does not
cover all n vertices, the graph is reported as undecided and never as True.

Everything needed is in this one file: generator, iso test, filters, exact decider, report.
"""
import itertools
import json
import sys
import time


def bits(x):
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
    return [[u, v] for u in range(n) for v in bits(adj[u]) if u < v]


def is_connected(adj, n):
    seen = 1
    fr = 1
    while fr:
        nxt = 0
        for v in bits(fr):
            nxt |= adj[v]
        nxt &= ~seen
        seen |= nxt
        fr = nxt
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
                nxt = 0
                for w in bits(fr):
                    nxt |= a2[w]
                nxt &= ~seen
                seen |= nxt
                fr = nxt
            if not ((seen >> v) & 1):
                return False
    return True


def triangles(adj, n):
    out = []
    for u in range(n):
        hi = adj[u] & ~((1 << (u + 1)) - 1)
        for v in bits(hi):
            com = adj[u] & adj[v] & ~((1 << (v + 1)) - 1)
            for w in bits(com):
                out.append((u, v, w))
    return out


def tri_counts(adj, n):
    c = [0] * n
    for (a, b, d) in triangles(adj, n):
        c[a] += 1
        c[b] += 1
        c[d] += 1
    return c


def wl(adj, n, rounds=6):
    col = degs(adj, n)
    for _ in range(rounds):
        sig = [(col[v], tuple(sorted(col[u] for u in bits(adj[v])))) for v in range(n)]
        uniq = sorted(set(sig))
        idx = {s: i for i, s in enumerate(uniq)}
        col = [idx[s] for s in sig]
    return col


def inv(adj, n):
    c = wl(adj, n)
    tc = tri_counts(adj, n)
    dl = degs(adj, n)
    return (tuple(sorted(c)), tuple(sorted(zip(c, tc, dl))))


def is_iso(a, b, n, budget=3000000):
    if a == b:
        return True
    d1 = degs(a, n)
    d2 = degs(b, n)
    if sorted(d1) != sorted(d2):
        return False
    c1 = wl(a, n)
    c2 = wl(b, n)
    if sorted(c1) != sorted(c2):
        return False
    order = sorted(range(n), key=lambda v: (d1[v], c1[v]))
    mp = [-1] * n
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
                if mp[u] >= 0 and ((a[v] >> u) & 1) != ((b[w] >> mp[u]) & 1):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = w
            used[w] = True
            if bt(k + 1):
                return True
            mp[v] = -1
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
    """All d-regular simple graphs on n vertices, one per isomorphism class.

    Vertex-by-vertex construction: when vertex i is introduced its neighbourhood inside
    {0..i-1} is fixed.  Every d-regular graph admits such an ordering, so no isomorphism
    class is missed.  Pruning uses only necessary conditions for completability:
      (a) d - r <= remaining vertices        (the new vertex must still be fillable)
      (b) 0 <= total residual <= d * remaining
      (c) total residual == d * remaining (mod 2)
      (d) every old vertex keeps residual <= remaining
    Dedup acts only on the LIST of partial graphs (one representative per class): p(G) is
    invariant under isomorphism, so keeping one representative per class loses no completion.
    """
    levels = [[()]]
    for i in range(n):
        cur = levels[i]
        rem = n - i - 1
        cands = []
        for adj in cur:
            res = [d - bin(adj[v]).count("1") for v in range(i)]
            avail = [v for v in range(i) if res[v] > 0]
            maxr = min(d, len(avail))
            for r in range(0, maxr + 1):
                if d - r > rem:
                    continue
                for S in itertools.combinations(avail, r):
                    tot = sum(res) - r + (d - r)
                    if tot < 0 or tot > d * rem:
                        continue
                    if (tot - d * rem) % 2:
                        continue
                    Sset = set(S)
                    bad = False
                    for v in avail:
                        rv = res[v] - (1 if v in Sset else 0)
                        if rv > rem:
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
        print("PROGRESS: " + json.dumps({"stage": "gen", "level": i + 1,
                                        "candidates": len(cands),
                                        "iso_classes": len(out)}), flush=True)
    return levels[n]


TRI_OPTS = (
    ((0, 1, True), (1, 2, True), (0, 2, False)),
    ((0, 1, False), (1, 2, False), (0, 2, True)),
)


def decide(adj, n, budget=4000000):
    """Exact: is there an orientation with every vertex on a directed triangle?

    Enumerates (triangle, one of its two cyclic orientations) and backtracks on a consistent
    family whose vertex union is V(G).  No symmetry reduction of any kind: the only pruning is
    a genuine direction conflict on a shared edge (a necessary condition).  On success the
    witness is REBUILT from the chosen triangles and verified vertex by vertex.
    """
    tris = triangles(adj, n)
    per = [[] for _ in range(n)]
    for i, (a, b, c) in enumerate(tris):
        per[a].append(i)
        per[b].append(i)
        per[c].append(i)
    for v in range(n):
        if not per[v]:
            return {"result": False, "nodes": 0,
                    "why": "vertex %d lies in no triangle" % v,
                    "certificate": {"kind": "vertex_without_triangle", "vertex": v},
                    "witness": None}
    orient = {}
    cov = [False] * n
    nodes = [0]
    hit = [False]
    chosen = []

    def dirs(t, f):
        a, b, c = tris[t]
        verts = (a, b, c)
        return [((verts[i], verts[j]), val) for (i, j, val) in TRI_OPTS[f]]

    def consistent(t, f):
        for k, val in dirs(t, f):
            cur = orient.get(k)
            if cur is not None and cur != val:
                return False
        return True

    def apply(t, f):
        added = []
        for k, val in dirs(t, f):
            if k not in orient:
                orient[k] = val
                added.append(k)
        return added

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
            added = apply(t, f)
            tri = tris[t]
            newly = [x for x in tri if not cov[x]]
            for x in tri:
                cov[x] = True
            chosen.append((t, f))
            if dfs(cnt + len(newly)):
                return True
            chosen.pop()
            for x in newly:
                cov[x] = False
            for k in added:
                del orient[k]
            if hit[0]:
                return False
        return False

    ok = dfs(0)
    if hit[0]:
        return {"result": None, "nodes": nodes[0],
                "why": "search budget exhausted before a decision (undecided)",
                "certificate": None, "witness": None}
    if not ok:
        return {"result": False, "nodes": nodes[0],
                "why": "the complete search tree over (triangle, cyclic orientation) pairs "
                       "contains no consistent family covering V(G)",
                "certificate": {"kind": "search_tree_exhausted", "nodes": nodes[0],
                                "n_triangles": len(tris)},
                "witness": None}
    ori = {}
    for (t, f) in chosen:
        for k, val in dirs(t, f):
            if k in ori and ori[k] != val:
                return {"result": None, "nodes": nodes[0],
                        "why": "witness self-check failed: inconsistent rebuilt orientation",
                        "certificate": None, "witness": None}
            ori[k] = val
    cyc = []
    covered = set()
    for (a, b, c) in tris:
        if ori.get((a, b)) is True and ori.get((b, c)) is True and ori.get((a, c)) is False:
            cyc.append([a, b, c])
            covered.update((a, b, c))
    if len(covered) != n:
        return {"result": None, "nodes": nodes[0],
                "why": "witness self-check failed: reconstructed orientation covers %d of %d"
                       % (len(covered), n),
                "certificate": None, "witness": None}
    per_vertex = {}
    for tri in cyc:
        for x in tri:
            if x not in per_vertex:
                per_vertex[x] = tri
    return {"result": True, "nodes": nodes[0],
            "why": "consistent cyclic-triangle family covering V(G)",
            "certificate": None,
            "witness": {"cyclic_triangles": cyc,
                        "per_vertex_triangle": {str(v): per_vertex[v]
                                                for v in sorted(per_vertex)},
                        "chosen_triangles": len(chosen),
                        "selfcheck_all_vertices_covered": True}}


def main():
    n, k = 12, 7
    d = n - 1 - k
    t0 = time.time()
    print("PROGRESS: " + json.dumps({"stage": "start", "n": n, "k": k,
                                     "complement_degree": d}), flush=True)
    log = []
    regs = gen_regular(n, d, log=log)
    graphs = [complement(a, n) for a in regs]
    tgen = time.time() - t0
    print("PROGRESS: " + json.dumps({"stage": "generated", "n": n, "k": k,
                                     "iso_classes_complement": len(regs),
                                     "gen_sec": round(tgen, 2)}), flush=True)
    universe = [G for G in graphs if is_connected(G, n) and is_bridgeless(G, n)]
    print("PROGRESS: " + json.dumps({"stage": "filtered", "iso_classes": len(graphs),
                                     "universe": len(universe)}), flush=True)
    ok = 0
    bad = []
    und = []
    nodes = 0
    sample = None
    t1 = time.time()
    for i in range(len(universe)):
        G = universe[i]
        r = decide(G, n)
        nodes += r["nodes"]
        if r["result"] is True:
            ok += 1
            if sample is None:
                sample = {"graph_edges": edge_list(G, n), "nodes": r["nodes"],
                          "witness": r["witness"]}
        elif r["result"] is False:
            bad.append({"graph_edges": edge_list(G, n), "why": r["why"],
                        "certificate": r["certificate"]})
        else:
            und.append({"graph_edges": edge_list(G, n), "why": r["why"]})
        if (i + 1) % 200 == 0:
            print("PROGRESS: " + json.dumps({"stage": "deciding", "done": i + 1,
                                             "of": len(universe), "p3": ok,
                                             "not_p3": len(bad),
                                             "undecided": len(und)}), flush=True)
    tdec = time.time() - t1
    if bad:
        result = "refutes"
    elif und:
        result = "inconclusive"
    else:
        result = "supports"
    payload = {
        "result": result,
        "bound": {"n": n, "k": k, "nk_even": (n * k) % 2 == 0,
                  "midband": "n/2 < k <= ceil(2n/3)", "complement_degree": d,
                  "universe_size": len(universe),
                  "search_bound": "ALL isomorphism classes of 7-regular simple graphs on "
                                  "12 vertices (then exact connected + bridgeless filter)"},
        "strategy": "iso-class enumeration (own vertex-by-vertex generator on the complement "
                    "degree 4, per-level exact iso dedup, necessary-condition pruning a/b/c/d) "
                    "+ exact connected/bridgeless filters + exact consistent-cyclic-triangle "
                    "DFS with witness verification",
        "scaling": {"gen_sec": round(tgen, 2), "decide_sec": round(tdec, 2),
                    "iso_classes_complement": len(regs),
                    "universe_connected_bridgeless": len(universe),
                    "decide_sec_per_graph": round(tdec / max(1, len(universe)), 4),
                    "levels": log},
        "observations": {
            "universe": "connected, bridgeless, 7-regular simple graphs on 12 vertices "
                        "(one per isomorphism class)",
            "iso_classes_enumerated": len(graphs),
            "connected_and_bridgeless": len(universe),
            "decided_p3": ok,
            "decided_not_p3": len(bad),
            "undecided": len(und),
            "decision_nodes_total": nodes,
            "k_regular_check": all(x == k for G in universe for x in degs(G, n)),
            "pruning_used": "generator: (a) new-vertex residual <= remaining, (b) 0 <= total "
                            "residual <= d*remaining, (c) parity total == d*remaining mod 2, "
                            "(d) every old vertex residual <= remaining -- all four are "
                            "necessary conditions for completability, so no completable "
                            "partial graph is dropped; dedup by exact isomorphism acts only on "
                            "the list of partial graphs.  decider: no symmetry reduction at "
                            "all, the only pruning is a direction conflict on a shared edge.",
            "sample_feasible_witness": sample,
            "infeasible_detail": bad[:3],
            "undecided_detail": und[:3],
        },
    }
    if result == "refutes":
        payload["counterexample"] = (
            "n=%d k=%d graph on vertices 0..%d with edges=%s ; p(G)>3 because %s"
            % (n, k, n - 1, json.dumps(bad[0]["graph_edges"]), bad[0]["why"]))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
