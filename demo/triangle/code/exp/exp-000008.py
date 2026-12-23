#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""exp-000008.py -- E: 4-cycle analogue of the triangle-orientation theorem.

(T4)  every vertex of the simple undirected graph G lies in some 4-cycle of G.
(W4)  G has an orientation D in which every vertex lies in some directed 4-cycle.

Exhaustive part (the certified one): ALL simple graphs with 4 <= n <= 7 vertices
from networkx.graph_atlas_g() (complete for n <= 7: 11+34+156+1044 = 1245 graphs).
For each graph (T4) is decided by enumerating all 4-cycles and (W4) is decided by a
COMPLETE backtracking search over consistent sets of directed 4-cycles.

Key equivalence used by the search (sound and complete):
  G admits an orientation covering V(G) by directed 4-cycles
    <=>  there is a set S of directed 4-cycles such that
         (i) no edge is used in two different directions by members of S, and
         (ii) the vertices of the members of S cover V(G).
  (=>) take the directed 4-cycles of a covering orientation;
  (<=) orient the edges in union(S) as prescribed and all other edges arbitrarily.

Supplementary (NOT exhaustive, reported separately): seeded random graphs on
n = 8,9,10 and random unions of 4-cycles covering all vertices ((T4) by construction).

Output: one PROGRESS line per n; final line  REPRO_RESULT: {...}
"""
import itertools
import json
import random
import time

import networkx as nx

CAP = 4000000  # backtracking node cap per graph (honest "unknown" if hit)


def cycles4(n, edges):
    """All undirected 4-cycles, each as a cyclic tuple (v0,v1,v2,v3)."""
    adj = [set() for _ in range(n)]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    out = []
    for quad in itertools.combinations(range(n), 4):
        a, b, c, d = quad
        for order in ((a, b, c, d), (a, b, d, c), (a, c, b, d)):
            if all(order[(i + 1) % 4] in adj[order[i]] for i in range(4)):
                out.append(order)
    return out


def t4_check(n, cycs):
    cov = set()
    for c in cycs:
        cov.update(c)
    return len(cov) == n


def build_candidates(n, cycs):
    """cands[v] = list of (arc-keys, vertex-mask) for directed 4-cycles through v."""
    cands = [[] for _ in range(n)]
    seen = [set() for _ in range(n)]
    for order in cycs:
        for direction in (0, 1):
            seq = order if direction == 0 else order[::-1]
            arcs = []
            for i in range(4):
                p, q = seq[i], seq[(i + 1) % 4]
                e = (p, q) if p < q else (q, p)
                val = 1 if p < q else 0
                arcs.append((e, val))
            key = tuple(arcs)
            mask = 0
            for v in order:
                mask |= 1 << v
            for v in order:
                k = (key, mask)
                if k not in seen[v]:
                    seen[v].add(k)
                    cands[v].append(k)
    return cands


def decide_w4(n, cycs):
    """Complete backtracking. Returns (True, witness, nodes), (False, None, nodes),
    or (None, None, nodes) when the node cap is hit."""
    if n == 0:
        return True, [], 0
    cands = build_candidates(n, cycs)
    if any(len(cands[v]) == 0 for v in range(n)):
        return False, None, 0
    order_vertices = sorted(range(n), key=lambda v: len(cands[v]))
    arcs = {}
    chosen = []
    nodes = [0]
    cap_hit = [False]

    def rec(covered, idx):
        nodes[0] += 1
        if nodes[0] > CAP:
            cap_hit[0] = True
            return False
        while idx < n and ((covered >> order_vertices[idx]) & 1):
            idx += 1
        if idx == n:
            return True
        v = order_vertices[idx]
        scored = []
        for key, mask in cands[v]:
            ok = True
            score = 0
            for e, val in key:
                cur = arcs.get(e)
                if cur is None:
                    continue
                if cur != val:
                    ok = False
                    break
                score += 1
            if ok:
                scored.append((score, key, mask))
        scored.sort(key=lambda t: -t[0])
        for _, key, mask in scored:
            added = []
            for e, val in key:
                if e not in arcs:
                    arcs[e] = val
                    added.append(e)
            chosen.append(key)
            if rec(covered | mask, idx + 1):
                return True
            chosen.pop()
            for e in added:
                del arcs[e]
            if cap_hit[0]:
                return False
        return False

    ok = rec(0, 0)
    if cap_hit[0]:
        return None, None, nodes[0]
    if ok:
        return True, list(chosen), nodes[0]
    return False, None, nodes[0]


def witness_is_valid(n, edges, witness):
    arcs = {}
    cover = set()
    for key in witness:
        for e, val in key:
            if e in arcs and arcs[e] != val:
                return False, "conflicting arc on %s" % (e,)
            arcs[e] = val
            cover.add(e[0])
            cover.add(e[1])
    eset = set(edges)
    for e in arcs:
        if e not in eset:
            return False, "arc on non-edge %s" % (e,)
    if len(cover) != n:
        return False, "covers %d/%d vertices" % (len(cover), n)
    return True, "ok"


def is_bridgeless(G):
    if G.number_of_edges() == 0:
        return False
    for e in list(G.edges()):
        H = G.copy()
        H.remove_edge(*e)
        if not nx.is_connected(H):
            return False
    return True


def main():
    t_start = time.time()
    stats = {}
    t4_not_w4 = []
    w4_not_t4 = []
    cap_hits = []
    tot = {"graphs": 0, "t4": 0, "w4": 0, "conn": 0, "conn_t4": 0,
           "conn_bridgeless": 0, "conn_bridgeless_t4": 0,
           "conn_bridgeless_t4_not_w4": 0}
    n_seen = {}

    atlas = nx.graph_atlas_g()
    for G in atlas:
        n = G.number_of_nodes()
        if n < 4 or n > 7:
            continue
        n_seen[n] = n_seen.get(n, 0) + 1
        t0 = time.time()
        G = nx.convert_node_labels_to_integers(G)
        edges = sorted((min(u, v), max(u, v)) for u, v in G.edges())
        conn = nx.is_connected(G)
        bridgeless = is_bridgeless(G) if conn else False
        cycs = cycles4(n, edges)
        t4 = t4_check(n, cycs)
        w4, wit, nodes = decide_w4(n, cycs)
        if w4 is None:
            cap_hits.append({"n": n, "edges": edges})
            continue
        if w4:
            ok, why = witness_is_valid(n, edges, wit)
            if not ok:
                raise RuntimeError("invalid witness n=%d edges=%s: %s" % (n, edges, why))
        st = stats.setdefault(n, {"graphs": 0, "t4": 0, "w4": 0, "t4_and_w4": 0,
                                  "t4_not_w4": 0, "w4_not_t4": 0,
                                  "connected_t4": 0, "connected_t4_not_w4": 0,
                                  "max_nodes": 0, "sec": 0.0})
        st["graphs"] += 1
        st["t4"] += int(t4)
        st["w4"] += int(w4)
        st["t4_and_w4"] += int(t4 and w4)
        st["t4_not_w4"] += int(t4 and not w4)
        st["w4_not_t4"] += int(w4 and not t4)
        st["connected_t4"] += int(conn and t4)
        st["connected_t4_not_w4"] += int(conn and t4 and not w4)
        st["max_nodes"] = max(st["max_nodes"], nodes)
        st["sec"] = round(st["sec"] + (time.time() - t0), 3)
        tot["graphs"] += 1
        tot["t4"] += int(t4)
        tot["w4"] += int(w4)
        tot["conn"] += int(conn)
        tot["conn_t4"] += int(conn and t4)
        tot["conn_bridgeless"] += int(bridgeless)
        tot["conn_bridgeless_t4"] += int(bridgeless and t4)
        tot["conn_bridgeless_t4_not_w4"] += int(bridgeless and t4 and not w4)
        if t4 and not w4:
            t4_not_w4.append({"n": n, "edges": edges, "connected": conn,
                              "bridgeless": bridgeless, "nodes_searched": nodes})
        if w4 and not t4:
            w4_not_t4.append({"n": n, "edges": edges, "connected": conn})

    for n in sorted(stats):
        d = dict(stats[n])
        d["n"] = n
        d["atlas_count"] = n_seen.get(n, 0)
        print("PROGRESS: " + json.dumps(d, ensure_ascii=False), flush=True)

    # ---- supplementary (NOT exhaustive) random sample on n = 8,9,10 ----
    rnd = random.Random(20261123)
    rand_stats = {}
    sample_t4_not_w4 = []
    sample_w4_not_t4 = []
    for n in (8, 9, 10):
        t0 = time.time()
        st = {"trials": 0, "t4": 0, "w4": 0, "t4_not_w4": 0, "w4_not_t4": 0,
              "cap_hits": 0, "max_nodes": 0}
        for _ in range(250):
            perm = list(range(n))
            rnd.shuffle(perm)
            eset = set()
            for i in range(1, n):
                j = rnd.randrange(i)
                a, b = perm[i], perm[j]
                eset.add((a, b) if a < b else (b, a))
            p = rnd.uniform(0.15, 0.5)
            for a, b in itertools.combinations(range(n), 2):
                if (a, b) not in eset and rnd.random() < p:
                    eset.add((a, b))
            edges = sorted(eset)
            cycs = cycles4(n, edges)
            t4 = t4_check(n, cycs)
            w4, wit, nodes = decide_w4(n, cycs)
            st["trials"] += 1
            st["t4"] += int(t4)
            if w4 is None:
                st["cap_hits"] += 1
                continue
            st["w4"] += int(w4)
            st["t4_not_w4"] += int(t4 and not w4)
            st["w4_not_t4"] += int(w4 and not t4)
            st["max_nodes"] = max(st["max_nodes"], nodes)
            if w4:
                ok, why = witness_is_valid(n, edges, wit)
                if not ok:
                    raise RuntimeError("invalid witness (sample random) n=%d: %s" % (n, why))
            if t4 and not w4:
                sample_t4_not_w4.append({"n": n, "edges": edges, "source": "sample-random",
                                         "nodes_searched": nodes})
            if w4 and not t4:
                sample_w4_not_t4.append({"n": n, "edges": edges, "source": "sample-random"})
        for _ in range(250):
            eset = set()
            uncovered = set(range(n))
            guard = 0
            while uncovered and guard < 300:
                guard += 1
                quad = rnd.sample(range(n), 4)
                for i in range(4):
                    a, b = quad[i], quad[(i + 1) % 4]
                    eset.add((a, b) if a < b else (b, a))
                uncovered -= set(quad)
            if uncovered:
                continue
            edges = sorted(eset)
            cycs = cycles4(n, edges)
            t4 = t4_check(n, cycs)
            w4, wit, nodes = decide_w4(n, cycs)
            st["trials"] += 1
            st["t4"] += int(t4)
            if w4 is None:
                st["cap_hits"] += 1
                continue
            st["w4"] += int(w4)
            st["t4_not_w4"] += int(t4 and not w4)
            st["w4_not_t4"] += int(w4 and not t4)
            st["max_nodes"] = max(st["max_nodes"], nodes)
            if w4:
                ok, why = witness_is_valid(n, edges, wit)
                if not ok:
                    raise RuntimeError("invalid witness (sample union) n=%d: %s" % (n, why))
            if t4 and not w4:
                sample_t4_not_w4.append({"n": n, "edges": edges,
                                         "source": "sample-union-of-4-cycles",
                                         "nodes_searched": nodes})
            if w4 and not t4:
                sample_w4_not_t4.append({"n": n, "edges": edges,
                                         "source": "sample-union-of-4-cycles"})
        st["sec"] = round(time.time() - t0, 3)
        rand_stats[str(n)] = st
        d = dict(st)
        d["n"] = n
        d["part"] = "random-sample"
        print("PROGRESS: " + json.dumps(d, ensure_ascii=False), flush=True)

    elapsed = round(time.time() - t_start, 3)
    if t4_not_w4:
        result = "refutes"
    elif cap_hits:
        result = "inconclusive"
    else:
        result = "supports"

    out = {
        "result": result,
        "bound": ("exhaustive: all simple graphs 4<=n<=7 (networkx.graph_atlas_g, complete); "
                  "supplementary sample: n=8,9,10 (NOT exhaustive)"),
        "strategy": ("atlas enumeration + complete backtracking over consistent sets of "
                     "directed 4-cycles (most-constrained vertex first)"),
        "scaling": {"per_n_atlas": {str(k): stats[k] for k in sorted(stats)},
                    "random_sample": rand_stats,
                    "total_sec": elapsed},
        "checked": {
            "atlas_graphs_4_7": tot["graphs"],
            "atlas_t4_true": tot["t4"],
            "atlas_w4_true": tot["w4"],
            "atlas_connected": tot["conn"],
            "atlas_connected_t4": tot["conn_t4"],
            "atlas_connected_bridgeless_t4": tot["conn_bridgeless_t4"],
            "atlas_t4_not_w4": len(t4_not_w4),
            "atlas_w4_not_t4": len(w4_not_t4),
            "atlas_cap_hits": len(cap_hits),
            "sample_trials": sum(rand_stats[str(n)]["trials"] for n in (8, 9, 10)),
            "sample_t4_not_w4": len(sample_t4_not_w4),
            "sample_w4_not_t4": len(sample_w4_not_t4),
            "sample_cap_hits": sum(rand_stats[str(n)]["cap_hits"] for n in (8, 9, 10)),
        },
        "atlas_counts_by_n": {str(k): v for k, v in sorted(n_seen.items())},
    }
    if sample_t4_not_w4 or sample_w4_not_t4:
        out["sample_findings"] = {"sample_t4_not_w4": sample_t4_not_w4[:20],
                                  "sample_w4_not_t4": sample_w4_not_t4[:20]}
    if result == "refutes":
        ce = min(t4_not_w4, key=lambda r: (r["n"], len(r["edges"])))
        out["counterexample"] = {
            "n": ce["n"],
            "edges": ce["edges"],
            "connected": ce["connected"],
            "bridgeless": ce["bridgeless"],
            "why_no_orientation": ("complete backtracking over all consistent sets of "
                                   "directed 4-cycles found none (nodes searched: %d)"
                                   % ce["nodes_searched"]),
        }
        out["counterexamples_all"] = t4_not_w4[:20]
    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
