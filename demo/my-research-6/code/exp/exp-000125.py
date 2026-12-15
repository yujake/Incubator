"""midband_self_n10_k06.py -- E (leg 2), mid band, case (n,k) = (10,6). SELF-CONTAINED.

WHAT IS DECIDED
  For a simple graph G let p(G) be the least m such that G admits an orientation in which
every vertex lies on a directed cycle of length <= m.  A simple graph has no loop and no
double edge, hence no orientation has a directed 1- or 2-cycle, so
      p(G) = 3  <=>  G has an orientation in which every vertex lies on a directed triangle.

  Claim tested (claim_key = midband-n10-k06):
    every connected, bridgeless, 6-regular simple graph G on 10 vertices satisfies p(G)=3.

  The script decides the claim for EVERY isomorphism class: it enumerates all 6-regular
  simple graphs on 10 vertices up to isomorphism with its own vertex-by-vertex generator
  (run on the complement degree d = n-1-k = 3, then complemented), filters to
  connected + bridgeless by exact tests, and decides each graph by an exact DFS over
  (triangle, cyclic orientation) pairs.

SELF-CONTAINED: python 3 standard library only (no networkx, no numpy, no SAT solver).
EVERY pruning used is argued where it is applied (P1/P2/P3 in gen_regular, Q1/Q2 in
p3_decide); ``selftest`` runs the pipeline on graphs whose answers are known by hand and
aborts the whole run if any of them fails.
"""

import json
import sys
import time
from itertools import combinations

N, K = 10, 6

# known number of CONNECTED d-regular graphs on n vertices, used as an external
# cross-check of the generator when d == 3 (classical counts: 19 on 10 vertices, 85 on 12).
KNOWN_CONNECTED_CUBIC = {10: 19, 12: 85}

VERSION = "midband-self-1"


class Abort(Exception):
    """raised when a budget/self-check stops the run: the answer is then UNDECIDED, not 'no'."""


# --------------------------------------------------------------- basic graph helpers

def bits(x):
    out = []
    while x:
        low = x & -x
        out.append(low.bit_length() - 1)
        x ^= low
    return out


def degs(adj, n):
    return [bin(adj[v]).count("1") for v in range(n)]


def from_edges(n, edges):
    adj = [0] * n
    for (u, v) in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return tuple(adj)


def edges_of(adj, n):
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
    """exact: delete each edge in turn and test connectivity (no approximation)"""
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
    out = []
    for u in range(n):
        hi = adj[u] & ~((1 << (u + 1)) - 1)
        for v in bits(hi):
            common = adj[u] & adj[v] & ~((1 << (v + 1)) - 1)
            for w in bits(common):
                out.append((u, v, w))
    return out


# ------------------------------------------------------- isomorphism test (exact)
def refine_colors(adj, n, rounds=6):
    """iterated 1-WL colours; deterministic, hence an isomorphism invariant (used as a filter)."""
    colors = degs(adj, n)
    for _ in range(rounds):
        sigs = [(colors[v], tuple(sorted(colors[u] for u in bits(adj[v])))) for v in range(n)]
        uniq = sorted(set(sigs))
        idx = {s: i for i, s in enumerate(uniq)}
        colors = [idx[s] for s in sigs]
    return colors


def tri_counts(adj, n):
    c = [0] * n
    for (a, b, d) in triangles(adj, n):
        c[a] += 1
        c[b] += 1
        c[d] += 1
    return c


def invariant(adj, n):
    col = refine_colors(adj, n)
    tc = tri_counts(adj, n)
    return (tuple(sorted(col)), tuple(sorted(zip(col, tc))))


def is_iso(a1, a2, n, budget=2000000):
    """exact isomorphism test: backtracking over vertex maps, WL-colour filter.

    Returns True only when a full isomorphism has been verified (never a guess), so a
    dedup built on it can only ever keep MORE graphs, never fewer.  A budget overrun
    raises Abort (the run is then reported undecided, never as a decision).
    """
    if a1 == a2:
        return True
    d1 = degs(a1, n)
    d2 = degs(a2, n)
    if sorted(d1) != sorted(d2):
        return False
    c1 = refine_colors(a1, n)
    c2 = refine_colors(a2, n)
    if sorted(c1) != sorted(c2):
        return False
    order = sorted(range(n), key=lambda v: (c1[v], d1[v]))
    mapping = [-1] * n
    used = [False] * n
    nodes = [0]

    def bt(k):
        if k == n:
            return True
        nodes[0] += 1
        if nodes[0] > budget:
            raise Abort("isomorphism test budget exhausted")
        v = order[k]
        for w in range(n):
            if used[w] or c2[w] != c1[v]:
                continue
            ok = True
            for u in range(k):
                uu = order[u]
                if ((a1[v] >> uu) & 1) != ((a2[w] >> mapping[uu]) & 1):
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


def dedupe(adjs, n):
    """keep one representative per isomorphism class (exact test inside an invariant bucket)."""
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


# ----------------------------------------------------- exact generator for d-regular graphs
def gen_regular(n, d, log=None, level_cap=400000):
    """All d-regular simple graphs on n vertices, one representative per isomorphism class.

    Completeness: vertices are introduced in the order 0..n-1; when vertex i is introduced
    its neighbourhood inside {0..i-1} is fixed.  Every d-regular graph arises this way
    (label its vertices arbitrarily).  After each level the partial graphs are deduplicated
    up to isomorphism: two isomorphic partial graphs have bijectively corresponding
    completions, so keeping one representative per class loses no completable class.

    Pruning (each is a NECESSARY condition for completability, hence loses no graph):
      P1  residual degree of a vertex <= number of future vertices  (else its edges cannot
          all be placed);
      P2  sum of residual degrees <= d * (#future vertices)  (total demand <= capacity);
      P3  d * (#future vertices) - sum(residual) is even  (past-future edges consume the two
          sides one for one; the rest of the capacity must be consumed in pairs).
    No canonical-form construction, no automorphism breaking, no 'representative of
    descendants' reduction is used: dedup only compares partial graphs of the SAME level.
    """
    levels = [[()]]
    for i in range(n):
        rem = n - i - 1
        cands = []
        for adj in levels[i]:
            res = [d - bin(adj[v]).count("1") for v in range(i)]
            avail = [v for v in range(i) if res[v] > 0]
            maxr = min(d, len(avail))
            for r in range(maxr + 1):
                if d - r > rem:
                    continue
                for S in combinations(avail, r):
                    Sset = set(S)
                    tot = sum(res) - r + (d - r)
                    if tot < 0 or tot > d * rem:
                        continue
                    if (d * rem - tot) % 2:
                        continue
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
        if len(cands) > level_cap:
            raise Abort("level %d produced %d partial graphs (level_cap=%d)" % (i + 1, len(cands), level_cap))
        levels.append(dedupe(cands, i + 1))
        if log is not None:
            log.append({"level": i + 1, "candidates": len(cands), "iso_classes": len(levels[-1])})
    return levels[n]


# ------------------------------------------- exact decision of p(G)=3 (backtracking)
# For a triangle a<b<c the only two cyclic orientations are
#   A: a->b, b->c, c->a   -> on keys (a,b),(b,c),(a,c): (True, True, False)
#   B: b->a, c->b, a->c   -> (False, False, True)      (True means the smaller one points)
_TRI_DIRS = (
    ((0, 1, True), (1, 2, True), (0, 2, False)),
    ((0, 1, False), (1, 2, False), (0, 2, True)),
)


def p3_decide(adj, n, node_budget=3000000):
    """Exact: is there an orientation with every vertex on a directed triangle?

    Search state: a partial map orient: edge -> direction, plus the set of covered vertices.
    Q1 (soundness of the state): if an edge already has a direction, the opposite one is a
       contradiction under ANY completion -> prune.  This is necessary, so no solution is lost.
    Q2: if some uncovered vertex has no consistent (triangle, orientation) option now, it will
       never get one (the assignment only grows) -> prune.  Necessary as well.
    Vertex choice (fewest options first) is only a heuristic, it removes no solution.
    Exhausting the tree therefore PROVES non-existence; a budget hit gives result None
    (undecided), never False.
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
                    "why": "vertex %d lies in no triangle of G, so no orientation puts it on a directed triangle" % v,
                    "certificate": {"kind": "vertex_without_triangle", "vertex": v}, "witness": None}
    orient = {}
    cov = [False] * n
    nodes = [0]
    hit = [False]
    chosen = []

    def tdirs(t, f):
        a, b, c = tris[t]
        verts = (a, b, c)
        return [((verts[i], verts[j]), val) for (i, j, val) in _TRI_DIRS[f]]

    def consistent(t, f):
        for key, val in tdirs(t, f):
            cur = orient.get(key)
            if cur is not None and cur != val:
                return False
        return True

    def apply(t, f):
        added = []
        for key, val in tdirs(t, f):
            if key not in orient:
                orient[key] = val
                added.append(key)
        return added

    sys.setrecursionlimit(100000)

    def dfs(cnt):
        nodes[0] += 1
        if nodes[0] > node_budget:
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
                "why": "node budget exhausted before a decision (undecided)",
                "certificate": None, "witness": None}
    if not ok:
        return {"result": False, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "the search tree was exhausted: no consistent family of cyclically oriented triangles covers V(G)",
                "certificate": {"kind": "search_tree_exhausted", "nodes": nodes[0],
                                "n_triangles": len(tris)},
                "witness": None}
    # rebuild the partial orientation and the covered triangles (BOTH cyclic directions)
    full = {}
    for (t, f) in chosen:
        for key, val in tdirs(t, f):
            full[key] = val
    cyc = []
    for (a, b, c) in tris:
        dab = full.get((a, b))
        dbc = full.get((b, c))
        dac = full.get((a, c))
        if dab is True and dbc is True and dac is False:
            cyc.append([a, b, c])
        elif dab is False and dbc is False and dac is True:
            cyc.append([a, b, c])
    per = {}
    for tri in cyc:
        for x in tri:
            if x not in per:
                per[x] = tri
    covered_ok = (len(per) == n)
    return {"result": True, "nodes": nodes[0], "n_triangles": len(tris),
            "why": "consistent family of cyclically oriented triangles covering V(G) found",
            "certificate": None,
            "witness": {"partial_orientation": dict(("%d-%d" % key, val) for key, val in sorted(full.items())),
                        "cyclic_triangles": cyc,
                        "per_vertex_triangle": dict((str(v), per[v]) for v in sorted(per)),
                        "chosen_triangles": len(chosen),
                        "note": "edges outside the chosen triangles are left free; the orientation of each listed triangle is cyclic by construction"},
            "selfcheck_all_vertices_covered": covered_ok}


# ---------------------------------------------------------------- self test on small graphs
def selftest():
    checks = {}
    k4 = from_edges(4, [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)])
    k3 = from_edges(3, [(0, 1), (0, 2), (1, 2)])
    c5 = from_edges(5, [(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)])
    two_tri = from_edges(5, [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (2, 4)])
    checks["K4_has_4_triangles"] = (len(triangles(k4, 4)) == 4)
    checks["K3_has_1_triangle"] = (len(triangles(k3, 3)) == 1)
    checks["C5_has_0_triangles"] = (len(triangles(c5, 5)) == 0)
    checks["K3_p3_true"] = (p3_decide(k3, 3)["result"] is True)
    checks["C5_not_p3"] = (p3_decide(c5, 5)["result"] is False)
    checks["K4_connected_bridgeless"] = (is_connected(k4, 4) and is_bridgeless(k4, 4))
    checks["C5_bridgeless"] = is_bridgeless(c5, 5)
    r = p3_decide(two_tri, 5)
    checks["two_triangles_p3_witness_covers_all"] = (
        r["result"] is True and r.get("selfcheck_all_vertices_covered") is True)
    # complement/generator consistency on a small case: 3-regular on 4 vertices = K4 only
    checks["gen_3reg_on_4_is_K4_only"] = (len(gen_regular(4, 3)) == 1)
    checks["k4_complement_is_0reg"] = (degs(complement(k4, 4), 4) == [0, 0, 0, 0])
    return checks


# ------------------------------------------------------------------------------- main run
def run():
    t0 = time.time()
    checks = selftest()
    if not all(checks.values()):
        payload = {"result": "inconclusive",
                   "bound": {"n": N, "k": K, "nk_even": (N * K) % 2 == 0,
                             "midband": "n/2 < k <= ceil(2n/3)"},
                   "strategy": "SELFTEST FAILED -- the pipeline is not trustworthy, nothing is claimed",
                   "scaling": {"sec": round(time.time() - t0, 3)},
                   "observations": {"selftest": checks, "version": VERSION}}
        print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
        return 3
    d = N - 1 - K
    level_log = []
    try:
        regs = gen_regular(N, d, log=level_log)
    except Abort as e:
        payload = {"result": "inconclusive",
                   "bound": {"n": N, "k": K, "complement_degree": d,
                             "stopped": str(e),
                             "search_bound": "enumeration of d-regular graphs aborted -- the space was NOT exhausted"},
                   "strategy": "vertex-by-vertex enumeration of the complement degree, aborted",
                   "scaling": {"sec": round(time.time() - t0, 3), "levels": level_log[-5:]},
                   "observations": {"selftest": checks, "version": VERSION,
                                    "note": "nothing is claimed: the enumeration did not finish"}}
        print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
        return 3
    t_gen = time.time() - t0
    print("PROGRESS: " + json.dumps({"stage": "generated", "n": N, "k": K, "complement_degree": d,
                                     "iso_classes_complement": len(regs),
                                     "gen_sec": round(t_gen, 3)}), flush=True)
    # external cross-check of the generator against the classical connected-cubic counts
    external = {"checked": False}
    if d == 3 and N in KNOWN_CONNECTED_CUBIC:
        conn_d = sum(1 for a in regs if is_connected(a, N))
        external = {"checked": True, "connected_cubic_found": conn_d,
                    "connected_cubic_expected": KNOWN_CONNECTED_CUBIC[N],
                    "match": conn_d == KNOWN_CONNECTED_CUBIC[N]}
        print("PROGRESS: " + json.dumps({"stage": "external_check", "external": external}), flush=True)
    if external.get("checked") and not external.get("match"):
        payload = {"result": "inconclusive",
                   "bound": {"n": N, "k": K, "complement_degree": d,
                             "search_bound": "generator failed its external count check -- the space cannot be claimed exhausted"},
                   "strategy": "vertex-by-vertex enumeration of the complement degree",
                   "scaling": {"gen_sec": round(t_gen, 3)},
                   "observations": {"external_check": external, "selftest": checks, "version": VERSION}}
        print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
        return 3
    graphs = [complement(a, N) for a in regs]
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
                                     "connected": n_conn, "connected_bridgeless": n_bfree}), flush=True)
    t_dec0 = time.time()
    ok = 0
    infeasible = []
    undecided = []
    nodes_total = 0
    sample = None
    for idx in range(len(universe)):
        G = universe[idx]
        r = p3_decide(G, N)
        nodes_total += r["nodes"]
        if r["result"] is True and r.get("selfcheck_all_vertices_covered"):
            ok += 1
            if sample is None:
                sample = {"graph_edges": edges_of(G, N), "nodes": r["nodes"],
                          "witness": r["witness"]}
        elif r["result"] is False:
            infeasible.append({"graph_edges": edges_of(G, N), "why": r["why"],
                               "certificate": r["certificate"], "nodes": r["nodes"]})
        else:
            undecided.append({"graph_edges": edges_of(G, N), "why": r["why"], "nodes": r["nodes"]})
    t_dec = time.time() - t_dec0
    if infeasible:
        result = "refutes"
    elif undecided:
        result = "inconclusive"
    elif ok == len(universe):
        result = "supports"
    else:
        result = "inconclusive"
    payload = {
        "result": result,
        "bound": {"n": N, "k": K, "nk_even": (N * K) % 2 == 0,
                  "midband": "n/2 < k <= ceil(2n/3)", "complement_degree": d,
                  "universe_size": len(universe),
                  "search_bound": "ALL isomorphism classes of 6-regular simple graphs on 10 vertices (then connected + bridgeless), i.e. the entire universe of the claim"},
        "strategy": "isomorphism-class enumeration (own vertex-by-vertex generator on complement degree 3, per-level exact iso dedup, necessary-condition pruning P1/P2/P3) + exact connected/bridgeless filter + exact consistent-cyclic-triangle DFS (prunes Q1/Q2)",
        "scaling": {"gen_sec": round(t_gen, 3), "decide_sec": round(t_dec, 3),
                    "iso_classes_complement": len(regs),
                    "universe_connected_bridgeless": len(universe),
                    "decide_sec_per_graph": round(t_dec / max(1, len(universe)), 5),
                    "levels": level_log},
        "observations": {
            "universe": "connected, bridgeless, 6-regular simple graphs on 10 vertices (one per isomorphism class)",
            "iso_classes_enumerated": len(graphs),
            "connected": n_conn,
            "connected_and_bridgeless": n_bfree,
            "decided_p3": ok,
            "decided_not_p3": len(infeasible),
            "undecided": len(undecided),
            "decision_nodes_total": nodes_total,
            "external_generator_check": external,
            "selftest": checks,
            "version": VERSION,
            "decision_space": "all families of cyclically oriented triangles with pairwise consistent edge directions (exact); Q1/Q2 are necessary conditions, the vertex order is only a heuristic",
            "sample_feasible_witness": sample,
            "infeasible_detail": infeasible[:5],
            "undecided_detail": undecided[:5],
            "universe_empty_vacuous": (len(universe) == 0),
            "symmetry_reductions_used": "none beyond per-level isomorphism dedup of partial graphs (argued in gen_regular); no canonical form, no automorphism breaking, no SAT/ILP, no sampling",
        },
    }
    if result == "refutes":
        first = infeasible[0]
        payload["counterexample"] = (
            "n=%d k=%d graph on vertices 0..%d with edges=%s ; p(G)>3 because %s"
            % (N, K, N - 1, json.dumps(first["graph_edges"]), first["why"]))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
