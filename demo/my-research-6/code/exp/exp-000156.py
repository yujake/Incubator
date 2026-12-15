"""midband_self_n10_k07.py -- E (leg 2), mid band, case (n,k) = (10,7). SELF-CONTAINED.

p(G) := least m such that G has an orientation in which every vertex lies on a directed
cycle of length <= m.  A simple graph has no loop and no double edge, so no orientation has
a directed 1- or 2-cycle; hence p(G)=3 iff some orientation puts every vertex on a directed
triangle.

Claim tested (claim_key = midband-n10-k07): every connected, bridgeless, 7-regular simple
graph on 10 vertices has p(G)=3.

WHY A NEW FILE: exp:000122 was rejected by V (defect_step=4) because its registered program
was a 9-line entry shell importing an outside module, so the recorded sha256 covered only the
shell and the generator/decider constructs named in the report were not in the program of
record.  Here generator, isomorphism test, filters, exact decider, witness verification and
the report live in this single file.
"""

import json
import sys
import time

VERSION = "midband-self-1"
N = 10
K = 7
EDGE_BUDGET = 3000000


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


def from_edges(n, edges):
    adj = [0] * n
    for (u, v) in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return tuple(adj)


def is_connected(adj, n):
    if n == 0:
        return True
    seen = 1
    frontier = 1
    while frontier:
        nxt = 0
        for v in bbits(frontier):
            nxt |= adj[v]
        nxt &= ~seen
        seen |= nxt
        frontier = nxt
    return seen == (1 << n) - 1


def is_bridgeless(adj, n):
    if n <= 2:
        return True
    for u in range(n):
        for v in bbits(adj[u]):
            if u >= v:
                continue
            a2 = list(adj)
            a2[u] &= ~(1 << v)
            a2[v] &= ~(1 << u)
            a2 = tuple(a2)
            seen = 1 << u
            frontier = 1 << u
            while frontier:
                nxt = 0
                for w in bbits(frontier):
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
        for v in bbits(hi):
            common = adj[u] & adj[v] & ~((1 << (v + 1)) - 1)
            for w in bbits(common):
                tris.append((u, v, w))
    return tris


def refine(adj, n, rounds=6):
    colors = degs(adj, n)
    for _ in range(rounds):
        sigs = []
        for v in range(n):
            sigs.append((colors[v], tuple(sorted(colors[u] for u in bbits(adj[v])))))
        uniq = sorted(set(sigs))
        idx = {s: i for i, s in enumerate(uniq)}
        colors = [idx[s] for s in sigs]
    return colors


def inv(adj, n):
    c = refine(adj, n)
    tc = [0] * n
    for (a, b, cc) in triangles(adj, n):
        tc[a] += 1
        tc[b] += 1
        tc[cc] += 1
    return (tuple(sorted(c)), tuple(sorted(zip(c, tc, degs(adj, n)))))


def is_iso(a1, a2, n):
    if a1 == a2:
        return True
    d1 = degs(a1, n)
    if sorted(d1) != sorted(degs(a2, n)):
        return False
    c1 = refine(a1, n)
    c2 = refine(a2, n)
    if sorted(c1) != sorted(c2):
        return False
    order = sorted(range(n), key=lambda v: (d1[v], c1[v]))
    mapping = [-1] * n
    used = [False] * n

    def bt(k):
        if k == n:
            return True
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


def dedupe(batch, n):
    buckets = {}
    out = []
    for a in batch:
        key = inv(a, n)
        b = buckets.setdefault(key, [])
        if not any(is_iso(a, o, n) for o in b):
            b.append(a)
            out.append(a)
    return out


def gen_regular(n, d, deadline=None, log=None):
    """All d-regular simple graphs on n vertices, one per isomorphism class.

    Vertices are introduced in the order 0..n-1; introducing i we fix its neighbourhood
    inside {0..i-1}.  Every d-regular graph admits such a vertex numbering (take any
    numbering), so no isomorphism class is missed.  Pruning at each step uses only
    (P1) residual degree of a vertex <= number of future vertices,
    (P2) sum of residuals == d * (#future vertices) including parity,
    (P3) the new vertex can be filled: d - r <= #future vertices.
    Each is a necessary condition for completability, so no completable partial graph is
    dropped.  Dedup by exact isomorphism is applied to the LIST of partial graphs (one
    representative per class), which cannot lose a class either.
    """
    level = [()]
    for i in range(n):
        if deadline is not None and time.time() > deadline:
            raise RuntimeError("gen_deadline")
        rem = n - i - 1
        cands = []
        for adj in level:
            res = [d - bin(adj[v]).count("1") for v in range(i)]
            avail = [v for v in range(i) if res[v] > 0]
            for r in range(0, min(d, len(avail)) + 1):
                if d - r > rem:
                    continue
                for S in __import__("itertools").combinations(avail, r):
                    tot = sum(res) - r + (d - r)
                    if tot < 0 or tot > d * rem or (tot - d * rem) % 2:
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
        level = dedupe(cands, i + 1)
        if log is not None:
            log.append({"level": i + 1, "candidates": len(cands), "iso_classes": len(level)})
    return level


TOPT = (
    ((0, 1, True), (1, 2, True), (0, 2, False)),
    ((0, 1, False), (1, 2, False), (0, 2, True)),
)


def p3(adj, n, budget=EDGE_BUDGET, deadline=None):
    """Exact: is there an orientation with every vertex on a directed triangle?

    Returns dict with result True/False/None (None = budget/deadline hit -> undecided, never
    reported as a decision).  A True answer carries a witness that is re-verified from
    scratch: the chosen cyclic triangles are rebuilt into an edge-direction map, every one
    of them is re-checked to be cyclic under that map, and their vertex union must be V(G).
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
                    "why": "vertex %d in no triangle" % v,
                    "certificate": {"kind": "vertex_without_triangle", "vertex": v}}
    ori = {}
    cov = [False] * n
    nodes = [0]
    hit = [False]
    chosen = []

    def dirs(t, f):
        a, b, c = tris[t]
        verts = (a, b, c)
        return [((verts[i], verts[j]), val) for (i, j, val) in TOPT[f]]

    def consistent(t, f):
        for key, val in dirs(t, f):
            cur = ori.get(key)
            if cur is not None and cur != val:
                return False
        return True

    sys.setrecursionlimit(100000)

    def dfs(cnt):
        nodes[0] += 1
        if nodes[0] > budget:
            hit[0] = True
            return False
        if deadline is not None and (nodes[0] & 4095) == 0 and time.time() > deadline:
            hit[0] = True
            return False
        if cnt == n:
            return True
        best = None
        for v in range(n):
            if cov[v]:
                continue
            opts = [(t, f) for t in per_v[v] for f in (0, 1) if consistent(t, f)]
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
                del ori[key]
            if hit[0]:
                return False
        return False

    ok = dfs(0)
    if hit[0]:
        return {"result": None, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "search budget/deadline hit before a decision (undecided)"}
    if not ok:
        return {"result": False, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "complete search tree has no consistent cyclic-triangle family covering V(G)",
                "certificate": {"kind": "search_tree_exhausted", "nodes": nodes[0],
                                "n_triangles": len(tris)}}
    rebuilt = {}
    for (t, f) in chosen:
        for (key, val) in dirs(t, f):
            rebuilt[key] = val
    cyc = []
    for (t, f) in chosen:
        a, b, c = tris[t]
        if rebuilt.get((a, b)) is True and rebuilt.get((b, c)) is True and rebuilt.get((a, c)) is False:
            cyc.append([a, b, c])
        elif rebuilt.get((a, b)) is False and rebuilt.get((b, c)) is False and rebuilt.get((a, c)) is True:
            cyc.append([a, b, c])
        else:
            cyc = None
            break
    if cyc is None or len({x for tri in cyc for x in tri}) != n:
        return {"result": None, "nodes": nodes[0], "n_triangles": len(tris),
                "why": "witness self-check failed (rebuilt orientation does not cover V(G)); undecided"}
    per = {}
    for tri in cyc:
        for x in tri:
            per.setdefault(x, tri)
    return {"result": True, "nodes": nodes[0], "n_triangles": len(tris),
            "why": "consistent family of cyclically oriented triangles covering V(G)",
            "witness": {"cyclic_triangles": cyc,
                        "per_vertex_triangle": dict((str(v), per[v]) for v in sorted(per)),
                        "chosen_triangles": len(chosen)},
            "selfcheck_all_vertices_covered": True}


def main():
    t0 = time.time()
    deadline = t0 + 900.0
    n, k = N, K
    d = n - 1 - k
    log = []
    if (n * k) % 2 or not (n // 2 < k <= (2 * n + 2) // 3) or k > n - 1:
        print("REPRO_RESULT: " + json.dumps({"result": "inconclusive", "bound": {"n": n, "k": k},
              "strategy": "out of the mid band / parity condition, nothing to decide",
              "scaling": {}}), flush=True)
        return 0
    print("PROGRESS: " + json.dumps({"stage": "start", "n": n, "k": k, "complement_degree": d}), flush=True)
    try:
        regs = gen_regular(n, d, deadline=deadline, log=log)
    except RuntimeError as e:
        print("REPRO_RESULT: " + json.dumps({"result": "inconclusive",
              "bound": {"n": n, "k": k, "complement_degree": d,
                        "stopped_at": str(e), "levels_done": log[-1:]},
              "strategy": "vertex-by-vertex enumeration of the complement degree, aborted",
              "scaling": {"gen_sec": round(time.time() - t0, 2)}}, ensure_ascii=False), flush=True)
        return 3
    t_gen = time.time() - t0
    print("PROGRESS: " + json.dumps({"stage": "generated", "n": n, "k": k,
          "iso_classes_complement": len(regs), "gen_sec": round(t_gen, 2)}), flush=True)
    graphs = [complement(a, n) for a in regs]
    conn = [G for G in graphs if is_connected(G, n)]
    universe = [G for G in conn if is_bridgeless(G, n)]
    print("PROGRESS: " + json.dumps({"stage": "filtered", "iso_classes": len(graphs),
          "connected": len(conn), "universe": len(universe)}), flush=True)
    t_dec0 = time.time()
    ok = 0
    infeasible = []
    undecided = []
    nodes_total = 0
    sample = None
    for idx, G in enumerate(universe):
        r = p3(G, n, deadline=deadline)
        nodes_total += r["nodes"]
        if r["result"] is True:
            ok += 1
            if sample is None:
                sample = {"graph_edges": edge_list(G, n), "nodes": r["nodes"],
                          "witness": r["witness"],
                          "selfcheck_all_vertices_covered": r["selfcheck_all_vertices_covered"]}
        elif r["result"] is False:
            infeasible.append({"graph_edges": edge_list(G, n), "why": r["why"],
                               "certificate": r["certificate"], "nodes": r["nodes"]})
        else:
            undecided.append({"graph_edges": edge_list(G, n), "why": r["why"], "nodes": r["nodes"]})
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
        "bound": {"n": n, "k": k, "nk_even": (n * k) % 2 == 0,
                  "midband": "n/2 < k <= ceil(2n/3)", "complement_degree": d,
                  "universe_size": len(universe),
                  "search_bound": "ALL isomorphism classes of %d-regular simple graphs on %d vertices, then exact connected + bridgeless filter" % (k, n)},
        "strategy": "iso-class enumeration (own vertex-by-vertex generator on the complement degree %d, per-level exact iso dedup, necessary-condition pruning P1/P2/P3) + exact connected/bridgeless filters + exact consistent-cyclic-triangle DFS with witness verification" % d,
        "scaling": {"gen_sec": round(t_gen, 2), "decide_sec": round(t_dec, 2),
                    "iso_classes_complement": len(regs), "universe_connected_bridgeless": len(universe),
                    "decide_sec_per_graph": round(t_dec / max(1, len(universe)), 4), "levels": log},
        "observations": {
            "universe": "connected, bridgeless, %d-regular simple graphs on %d vertices (one per isomorphism class)" % (k, n),
            "iso_classes_enumerated": len(graphs),
            "connected": len(conn),
            "connected_and_bridgeless": len(universe),
            "decided_p3": ok,
            "decided_not_p3": len(infeasible),
            "undecided": len(undecided),
            "decision_nodes_total": nodes_total,
            "decision_space": "every triangle with both cyclic orientations; only pruning is a genuine edge-direction conflict and a vertex with no consistent triangle left (both necessary conditions)",
            "symmetry_reduction_in_decider": "none",
            "dedup_scope": "exact isomorphism dedup acts only on the list of partial graphs (one representative per class); it never removes a completion",
            "sample_feasible_witness": sample,
            "infeasible_detail": infeasible[:3],
            "undecided_detail": undecided[:3],
            "universe_empty_vacuous": (len(universe) == 0),
            "env": {"python": sys.version.split()[0], "lib": VERSION},
        },
    }
    if result == "refutes":
        first = infeasible[0]
        payload["counterexample"] = ("n=%d k=%d graph on vertices 0..%d edges=%s ; p(G)>3 because %s"
                                     % (n, k, n - 1, json.dumps(first["graph_edges"]), first["why"]))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
