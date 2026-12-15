"""midband_self_n12_k08_v2.py -- E (leg 2), mid band, (n,k) = (12,8). SELF-CONTAINED.

p(G) := least m such that G has an orientation in which every vertex lies on a directed
cycle of length <= m.  A simple graph has no loop and no double edge, so no orientation has
a directed 1- or 2-cycle; hence p(G)=3  iff  some orientation puts every vertex on a
directed triangle.  Claim (claim_key=midband-n12-k08): every connected, bridgeless,
8-regular simple graph on 12 vertices has p(G)=3.

FIX vs exp:000136 (v1 of this same case)
  v1 recorded 78 of its 94 isomorphism classes as "undecided" -- not because the covering
  search failed, but because the WITNESS RECONSTRUCTION only recognised one of the two
  cyclic patterns of a triangle (the one agreeing with the sorted vertex order).  A chosen
  triangle oriented the other way was therefore dropped from the reconstructed list, the
  self-check saw n-1 covered vertices, and v1 honestly refused to report a decision.
  v2 recognises BOTH cyclic patterns (u->v->w->u and u->w->v->u) and additionally verifies
  the reconstructed orientation edge by edge (no edge gets two opposite directions).
  The search itself is unchanged.

Everything needed is in this one file: generator, exact isomorphism test, connected /
bridgeless filters, exact decider, report.  No external module, no external kernel.
"""

import itertools
import json
import sys
import time

VERSION = "midband-self-12-8-v2"
N, K = 12, 8
COMPLEMENT_DEGREE = N - 1 - K  # 3


# ------------------------------------------------------------------ basic helpers

def bits(x):
    out = []
    while x:
        low = x & -x
        out.append(low.bit_length() - 1)
        x ^= low
    return out


def degs(adj, n):
    return [bin(adj[v]).count("1") for v in range(n)]


def edge_list(adj, n):
    return [[u, v] for u in range(n) for v in bits(adj[u]) if u < v]


def complement(adj, n):
    full = (1 << n) - 1
    return tuple((full & ~adj[v]) & ~(1 << v) for v in range(n))


def is_connected(adj, n):
    seen = 1
    frontier = 1
    while frontier:
        nxt = 0
        for v in bits(frontier):
            nxt |= adj[v]
        nxt &= ~seen
        seen |= nxt
        frontier = nxt
    return seen == (1 << n) - 1


def is_bridgeless(adj, n):
    """exact: G has no bridge iff for every edge {u,v}, G - {u,v} still connects u to v."""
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
            frontier = 1 << u
            while frontier:
                nxt = 0
                for w in bits(frontier):
                    nxt |= a2[w]
                nxt &= ~seen
                seen |= nxt
                frontier = nxt
            if not ((seen >> v) & 1):
                return False
    return True


def triangles(adj, n):
    tris = []
    for u in range(n):
        hi = adj[u] & ~((1 << (u + 1)) - 1)
        for v in bits(hi):
            common = adj[u] & adj[v] & ~((1 << (v + 1)) - 1)
            for w in bits(common):
                tris.append((u, v, w))
    return tris


def wl_colours(adj, n, rounds=6):
    col = degs(adj, n)
    for _ in range(rounds):
        sig = [(col[v], tuple(sorted(col[u] for u in bits(adj[v])))) for v in range(n)]
        uniq = sorted(set(sig))
        idx = dict((s, i) for i, s in enumerate(uniq))
        col = [idx[s] for s in sig]
    return col


def invariant(adj, n):
    c = wl_colours(adj, n)
    tc = [0] * n
    for (a, b, d) in triangles(adj, n):
        tc[a] += 1
        tc[b] += 1
        tc[d] += 1
    return (tuple(sorted(c)), tuple(sorted(zip(c, tc, degs(adj, n)))))


def is_iso(a1, a2, n, node_budget=4_000_000):
    """exact isomorphism test: WL-colour / degree pruning + backtracking."""
    if a1 == a2:
        return True
    d1 = degs(a1, n)
    c1 = wl_colours(a1, n)
    c2 = wl_colours(a2, n)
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
        if nodes[0] > node_budget:
            raise RuntimeError("iso_node_budget")
        v = order[k]
        for w in range(n):
            if used[w] or c2[w] != c1[v]:
                continue
            ok = True
            for u in range(n):
                if mp[u] >= 0 and ((a1[v] >> u) & 1) != ((a2[w] >> mp[u]) & 1):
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


def dedupe(adjs, n):
    """one representative per isomorphism class (acts on the LIST of graphs only)."""
    buckets = {}
    out = []
    for a in adjs:
        inv = invariant(a, n)
        b = buckets.setdefault(inv, [])
        hit = False
        for o in b:
            if is_iso(a, o, n):
                hit = True
                break
        if not hit:
            b.append(a)
            out.append(a)
    return out


# --------------------------------------------------------------- generator (exact)

def gen_regular(n, d, level_log=None):
    """All d-regular simple graphs on n vertices, one per isomorphism class.

    Vertex-by-vertex: vertices are introduced in the order 0..n-1; when vertex i is
    introduced its neighbourhood inside {0..i-1} is fixed.  Every d-regular graph admits
    such an ordering (take any labelling), so nothing is lost.  Prunings P1/P2/P3 are
    necessary conditions for completability; dedup by exact isomorphism is applied to the
    level lists only.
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
                if d - r > rem:            # P3: the new vertex needs d-r more edges
                    continue
                for S in itertools.combinations(avail, r):
                    tot = sum(res) - r + (d - r)
                    if tot < 0 or tot > d * rem:      # P2a: total residual must fit
                        continue
                    if (tot - d * rem) % 2:           # P2b: parity (handshake)
                        continue
                    Sset = set(S)
                    bad = False
                    for v in avail:
                        rv = res[v] - (1 if v in Sset else 0)
                        if rv > rem:                  # P1: residual <= #future vertices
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
        if level_log is not None:
            level_log.append({"level": i + 1, "candidates": len(cands),
                              "iso_classes": len(out)})
    return levels[n]


# ----------------------------------------------------- exact decider for p(G) = 3

# For a triangle a<b<c the two cyclic orientations are
#   dir0: a->b, b->c, c->a   (so a->b->c->a)
#   dir1: b->a, c->b, a->c   (so a->c->b->a)
# stored as ((u, v), value) with value True meaning u -> v (keys are sorted pairs of the
# sorted triple, hence always ascending).
TRI_DIRS = (
    ((0, 1, True), (1, 2, True), (0, 2, False)),
    ((0, 1, False), (1, 2, False), (0, 2, True)),
)


def p3_feasible(adj, n, tri_budget=4_000_000):
    """Exact: orientation with every vertex on a directed triangle?

    True  -> witness (list of cyclically oriented triangles + one per vertex), self-checked
    False -> certificate (a vertex in no triangle, or the search tree exhausted)
    None  -> node budget exhausted (undecided; never reported as a decision)
    """
    tris = triangles(adj, n)
    per_v = [[] for _ in range(n)]
    for i, (a, b, c) in enumerate(tris):
        per_v[a].append(i)
        per_v[b].append(i)
        per_v[c].append(i)
    for v in range(n):
        if not per_v[v]:
            return {"result": False, "nodes": 0, "n_triangles": len(tris),
                    "why": "vertex %d lies in no triangle, so no orientation puts it on a directed triangle" % v,
                    "certificate": {"kind": "vertex_without_triangle", "vertex": v},
                    "witness": None}
    orient = {}
    cov = [False] * n
    nodes = [0]
    hit = [False]
    chosen = []

    def tri_dirs(t, f):
        a, b, c = tris[t]
        verts = (a, b, c)
        return [((verts[i], verts[j]), val) for (i, j, val) in TRI_DIRS[f]]

    def consistent(t, f):
        for key, val in tri_dirs(t, f):
            cur = orient.get(key)
            if cur is not None and cur != val:
                return False
        return True

    def apply(t, f):
        added = []
        for key, val in tri_dirs(t, f):
            if key not in orient:
                orient[key] = val
                added.append(key)
        return added

    sys.setrecursionlimit(100000)

    def dfs(cnt):
        nodes[0] += 1
        if nodes[0] > tri_budget:
            hit[0] = True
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
            for key in added:
                del orient[key]
            if hit[0]:
                return False
        return False

    ok = dfs(0)
    if hit[0]:
        return {"result": None, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "search budget exhausted before a decision (undecided)",
                "certificate": None, "witness": None}
    if not ok:
        return {"result": False, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "exhaustive DFS over families of pairwise-consistent cyclically oriented triangles finds none covering V(G)",
                "certificate": {"kind": "search_tree_exhausted", "nodes": nodes[0],
                                "n_triangles": len(tris)},
                "witness": None}

    # ---- witness reconstruction: BOTH cyclic patterns recognised (this is the v2 fix)
    ori = {}
    for (t, f) in chosen:
        for (key, val) in tri_dirs(t, f):
            ori[key] = val
    cyc = []
    for (a, b, c) in tris:
        dab = ori.get((a, b))
        dbc = ori.get((b, c))
        dac = ori.get((a, c))
        if dab is None or dbc is None or dac is None:
            continue
        if dab and dbc and (dac is False):
            cyc.append([a, b, c])          # a -> b -> c -> a
        elif (dab is False) and (dbc is False) and dac:
            cyc.append([a, c, b])          # a -> c -> b -> a
    per = {}
    for tri in cyc:
        for x in tri:
            if x not in per:
                per[x] = tri
    # edge-by-edge check: the reconstructed orientation must not use an edge twice in
    # opposite directions, and every listed triangle must really be a directed cycle.
    bad = []
    seen_dir = {}
    for tri in cyc:
        u, v, w = tri
        for (x, y) in ((u, v), (v, w), (w, u)):
            key = (x, y) if x < y else (y, x)
            val = (x < y)
            prev = seen_dir.get(key)
            if prev is not None and prev != val:
                bad.append(["orientation_conflict", key])
            seen_dir[key] = val
    return {"result": True, "nodes": nodes[0], "n_triangles": len(tris),
            "why": "found a family of cyclically oriented triangles covering V(G)",
            "certificate": None,
            "witness": {"cyclic_triangles": cyc,
                        "per_vertex_triangle": dict((str(v), per[v]) for v in sorted(per)),
                        "chosen_triangles": len(chosen),
                        "orientation_conflicts": bad},
            "selfcheck_all_vertices_covered": (len(per) == n),
            "selfcheck_no_conflict": (len(bad) == 0)}


# --------------------------------------------------------------------- the case

def main():
    t0 = time.time()
    print("PROGRESS: " + json.dumps({"stage": "start", "n": N, "k": K,
                                     "complement_degree": COMPLEMENT_DEGREE}), flush=True)
    level_log = []
    t_gen0 = time.time()
    regs = gen_regular(N, COMPLEMENT_DEGREE, level_log=level_log)
    t_gen = time.time() - t_gen0
    graphs = [complement(a, N) for a in regs]
    print("PROGRESS: " + json.dumps({"stage": "generated", "n": N, "k": K,
                                     "iso_classes_complement": len(regs),
                                     "gen_sec": round(t_gen, 2)}), flush=True)
    n_conn = 0
    n_bfree = 0
    universe = []
    for G in graphs:
        if not is_connected(G, N):
            continue
        n_conn += 1
        if not is_bridgeless(G, N):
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
    witness_bad = []
    nodes_total = 0
    for idx, G in enumerate(universe):
        r = p3_feasible(G, N)
        nodes_total += r["nodes"]
        if r["result"] is True:
            ok += 1
            if not (r.get("selfcheck_all_vertices_covered") and r.get("selfcheck_no_conflict")):
                witness_bad.append({"graph_edges": edge_list(G, N),
                                    "witness": r["witness"]})
        elif r["result"] is False:
            infeasible.append({"graph_edges": edge_list(G, N), "why": r["why"],
                               "certificate": r["certificate"], "nodes": r["nodes"]})
        else:
            undecided.append({"graph_edges": edge_list(G, N), "why": r["why"],
                              "nodes": r["nodes"]})
        if (idx + 1) % 20 == 0:
            print("PROGRESS: " + json.dumps({"stage": "deciding", "done": idx + 1,
                                             "of": len(universe), "p3": ok,
                                             "not_p3": len(infeasible),
                                             "undecided": len(undecided)}), flush=True)
    t_dec = time.time() - t_dec0
    if infeasible:
        result = "refutes"
    elif undecided:
        result = "inconclusive"
    elif witness_bad:
        result = "inconclusive"
    elif ok == len(universe) and len(universe) > 0:
        result = "supports"
    else:
        result = "inconclusive"
    payload = {
        "result": result,
        "bound": {"n": N, "k": K, "nk_even": (N * K) % 2 == 0,
                  "midband": "n/2 < k <= ceil(2n/3)", "complement_degree": COMPLEMENT_DEGREE,
                  "universe_size": len(universe),
                  "search_bound": "ALL isomorphism classes of %d-regular simple graphs on %d vertices, then exact connected+bridgeless filter -- i.e. the entire universe of the claim" % (K, N)},
        "strategy": "iso-class enumeration (own vertex-by-vertex generator on the complement degree d=n-1-k=3, per-level exact iso dedup, necessary-condition pruning P1/P2/P3) + exact connected/bridgeless filters + exact consistent-cyclic-triangle DFS; witness rebuilt with BOTH cyclic patterns and verified edge by edge",
        "scaling": {"gen_sec": round(t_gen, 2), "decide_sec": round(t_dec, 2),
                    "iso_classes_complement": len(regs),
                    "universe_connected_bridgeless": len(universe),
                    "decide_sec_per_graph": round(t_dec / max(1, len(universe)), 4),
                    "levels": level_log},
        "observations": {
            "universe": "connected, bridgeless, %d-regular simple graphs on %d vertices, one per isomorphism class" % (K, N),
            "iso_classes_enumerated": len(graphs),
            "connected": n_conn,
            "connected_and_bridgeless": n_bfree,
            "decided_p3": ok,
            "decided_not_p3": len(infeasible),
            "undecided": len(undecided),
            "witness_selfcheck_failures": len(witness_bad),
            "decision_nodes_total": nodes_total,
            "pruning_used": "P1 residual<=#future, P2 residual sum fits and has the right parity, P3 new vertex fillable -- all necessary conditions for completability; iso dedup acts only on the level LISTS (p(G) is iso-invariant), never on the set of orientations. The decider uses no symmetry reduction: it enumerates every triangle with both cyclic orientations and prunes only on a genuine direction conflict (a necessary condition).",
            "witness_fix": "v2 recognises both cyclic patterns of a triangle in the reconstruction and re-checks the orientation edge by edge (v1 recognised only the pattern agreeing with the sorted order and therefore mis-recorded honestly decided graphs as undecided).",
            "sample_feasible_witness": (list(filter(None, [None])) or None),
            "infeasible_detail": infeasible[:3],
            "undecided_detail": undecided[:3],
            "universe_empty_vacuous": (len(universe) == 0),
        },
    }
    # attach one self-checked witness sample if any
    for idx, G in enumerate(universe):
        r = p3_feasible(G, N)
        if r["result"] is True:
            payload["observations"]["sample_feasible_witness"] = {
                "graph_edges": edge_list(G, N), "nodes": r["nodes"],
                "witness": r["witness"],
                "selfcheck_all_vertices_covered": r.get("selfcheck_all_vertices_covered"),
                "selfcheck_no_conflict": r.get("selfcheck_no_conflict")}
            break
    if result == "refutes":
        first = infeasible[0]
        payload["counterexample"] = ("n=%d k=%d graph on vertices 0..%d with edges=%s ; p(G)>3 because %s"
                                     % (N, K, N - 1, json.dumps(first["graph_edges"]), first["why"]))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
