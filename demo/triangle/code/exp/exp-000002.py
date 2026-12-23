#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""e2_regen.py -- E: connected bridgeless k-regular graphs on n=8,9,10.

Own backtracking generator (N(0)={1..d} fixed, d = min(k, n-1-k)), complement when d<k,
isomorphism dedupe (triangle-count buckets + networkx VF2), then decide per graph:
  (c) every vertex lies in some triangle
  (a) exists a global triangle orientation (every vertex in a directed 3-cycle)
  (b) exists a strongly connected global triangle orientation
"""
import itertools
import json
import random
import time

import networkx as nx


# ---------------- generator ----------------

def gen_regular_fixed0(n, d):
    """All d-regular labeled graphs on [0..n-1] with N(0) = {1,...,d}."""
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


def complement_edges(n, edges):
    es = set()
    for u, v in edges:
        es.add((min(u, v), max(u, v)))
    return tuple((i, j) for i in range(n) for j in range(i + 1, n) if (i, j) not in es)


def graph_from_edges(n, edges):
    G = nx.Graph()
    G.add_nodes_from(range(n))
    G.add_edges_from(edges)
    return G


def tri_counts(n, edges):
    mask = [0] * n
    for u, v in edges:
        mask[u] |= 1 << v
        mask[v] |= 1 << u
    tri = [0] * n
    for v in range(n):
        nb = [w for w in range(n) if (mask[v] >> w) & 1]
        c = 0
        for i in range(len(nb)):
            a = nb[i]
            for j in range(i + 1, len(nb)):
                if (mask[a] >> nb[j]) & 1:
                    c += 1
        tri[v] = c
    return tuple(sorted(tri))


def dedupe(n, edge_lists):
    buckets = {}
    reps = []
    for edges in edge_lists:
        key = tri_counts(n, edges)
        bl = buckets.setdefault(key, [])
        G = graph_from_edges(n, edges)
        hit = False
        for H in bl:
            if nx.is_isomorphic(G, H):
                hit = True
                break
        if not hit:
            bl.append(G)
            reps.append(G)
    return reps


def is_bridgeless(n, edges):
    m = len(edges)
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        adj[u].append((v, i))
        adj[v].append((u, i))
    for skip in range(m):
        seen = [False] * n
        seen[0] = True
        stack = [0]
        cnt = 1
        while stack:
            u = stack.pop()
            for w, i in adj[u]:
                if i == skip or seen[w]:
                    continue
                seen[w] = True
                cnt += 1
                stack.append(w)
        if cnt != n:
            return False
    return True


# ---------------- orientation decision ----------------

def scc_labels(n, arcs):
    g = [[] for _ in range(n)]
    gr = [[] for _ in range(n)]
    for (u, v) in arcs:
        g[u].append(v)
        gr[v].append(u)
    seen = [False] * n
    order = []
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = True
        stack = [(s, 0)]
        while stack:
            u, idx = stack[-1]
            if idx < len(g[u]):
                w = g[u][idx]
                stack[-1] = (u, idx + 1)
                if not seen[w]:
                    seen[w] = True
                    stack.append((w, 0))
            else:
                order.append(u)
                stack.pop()
    comp = [-1] * n
    nc = 0
    for s in reversed(order):
        if comp[s] != -1:
            continue
        comp[s] = nc
        st = [s]
        while st:
            u = st.pop()
            for w in gr[u]:
                if comp[w] == -1:
                    comp[w] = nc
                    st.append(w)
        nc += 1
    return comp, nc


def verify_orientation(n, es, st):
    out = [[] for _ in range(n)]
    inn = [[] for _ in range(n)]
    for ei, val in enumerate(st):
        u, v = es[ei]
        a, b = (u, v) if val == 1 else (v, u)
        out[a].append(b)
        inn[b].append(a)
    for adj in (out, inn):
        seen = [False] * n
        seen[0] = True
        stack = [0]
        cnt = 1
        while stack:
            u = stack.pop()
            for w in adj[u]:
                if not seen[w]:
                    seen[w] = True
                    cnt += 1
                    stack.append(w)
        if cnt != n:
            return False, 'not strongly connected'
    out_set = [set(x) for x in out]
    for v in range(n):
        ok = False
        for a in out[v]:
            for b in out[a]:
                if v in out_set[b]:
                    ok = True
                    break
            if ok:
                break
        if not ok:
            return False, 'vertex %d not in directed triangle' % v
    return True, 'ok'


def complete_orientation(n, es, state, rng, tries=8):
    m = len(es)
    for _ in range(tries):
        st = list(state)
        for ei in range(m):
            if st[ei] == -1:
                st[ei] = rng.randint(0, 1)
        ok, _ = verify_orientation(n, es, st)
        if ok:
            return st
    st = list(state)
    for _ in range(30 * m + 60):
        arcs = []
        for ei in range(m):
            if st[ei] == -1:
                continue
            u, v = es[ei]
            arcs.append((u, v) if st[ei] == 1 else (v, u))
        comp, nc = scc_labels(n, arcs)
        if nc == 1:
            for ei in range(m):
                if st[ei] == -1:
                    st[ei] = rng.randint(0, 1)
            ok, _ = verify_orientation(n, es, st)
            return st if ok else None
        keys = sorted(set(comp))
        rng.shuffle(keys)
        prog = False
        for X in keys:
            cand = []
            for ei in range(m):
                if st[ei] != -1:
                    continue
                u, v = es[ei]
                cu, cv = comp[u], comp[v]
                if cu == X and cv != X:
                    cand.append((ei, 1))
                elif cv == X and cu != X:
                    cand.append((ei, 0))
            if cand:
                ei, val = rng.choice(cand)
                st[ei] = val
                prog = True
                break
        if not prog:
            return None
    return None


def search_coverage(n, cands, state, full_mask, max_sols, node_budget, rng):
    sols = []
    trunc = [False]
    nodes = [0]

    def dfs(covered):
        if len(sols) >= max_sols:
            trunc[0] = True
            return
        nodes[0] += 1
        if nodes[0] > node_budget:
            trunc[0] = True
            return
        if covered == full_mask:
            sols.append(list(state))
            return
        best = None
        for v in range(n):
            if (covered >> v) & 1:
                continue
            opts = []
            for (mask, asg) in cands[v]:
                ok = True
                for ei, val in asg:
                    if state[ei] != -1 and state[ei] != val:
                        ok = False
                        break
                if ok:
                    opts.append((mask, asg))
            if best is None or len(opts) < len(best):
                best = opts
                if not opts:
                    break
        if not best:
            return
        rng.shuffle(best)
        for (mask, asg) in best:
            added = []
            for ei, val in asg:
                if state[ei] == -1:
                    state[ei] = val
                    added.append(ei)
            dfs(covered | mask)
            for ei in added:
                state[ei] = -1
            if len(sols) >= max_sols or nodes[0] > node_budget:
                trunc[0] = True
                return

    dfs(0)
    return sols, trunc[0], nodes[0]


def decide_graph(n, edges, rng, node_budget=20000, max_sols=40, strong_tries=8):
    adj = [set() for _ in range(n)]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    es = sorted(tuple(sorted(e)) for e in edges)
    eid = {e: i for i, e in enumerate(es)}
    m = len(es)
    cflag = True
    for v in range(n):
        nb = sorted(adj[v])
        found = False
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                if nb[j] in adj[nb[i]]:
                    found = True
                    break
            if found:
                break
        if not found:
            cflag = False
            break
    rec = {'n': n, 'm': m, 'c': cflag}
    if not cflag:
        rec.update({'a': 'no', 'b': 'no', 'a_status': 'c_false', 'b_status': 'c_false'})
        return rec
    cands = [[] for _ in range(n)]
    for v in range(n):
        nb = sorted(adj[v])
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                a, b = nb[i], nb[j]
                if b not in adj[a]:
                    continue
                for (x, y, z) in ((v, a, b), (v, b, a)):
                    seen = {}
                    for (p, q) in ((x, y), (y, z), (z, x)):
                        e = (p, q) if p < q else (q, p)
                        val = 1 if p < q else 0
                        seen[eid[e]] = val
                    cands[v].append(((1 << v) | (1 << a) | (1 << b), tuple(sorted(seen.items()))))
    state = [-1] * m
    sols, truncated, nodes = search_coverage(n, cands, state, (1 << n) - 1, max_sols, node_budget, rng)
    rec['nodes'] = nodes
    rec['nsol'] = len(sols)
    rec['truncated'] = bool(truncated)
    if not sols:
        if truncated:
            rec.update({'a': 'unknown', 'a_status': 'budget', 'b': 'unknown', 'b_status': 'budget'})
        else:
            rec.update({'a': 'no', 'a_status': 'exhaustive_no', 'b': 'no', 'b_status': 'a_no'})
        return rec
    rec['a'] = 'yes'
    rec['a_status'] = 'yes_witness'
    strong = False
    for sol in sols:
        for _ in range(strong_tries):
            st = complete_orientation(n, es, sol, rng)
            if st is None:
                continue
            ok, why = verify_orientation(n, es, st)
            if ok:
                strong = True
                break
        if strong:
            break
    if strong:
        rec.update({'b': 'yes', 'b_status': 'yes_witness'})
    else:
        rec.update({'b': 'unknown', 'b_status': 'no_strong_witness'})
    return rec


def main():
    t0 = time.time()
    rng = random.Random(20261222)
    targets = [(6, 4), (8, 3), (8, 4), (8, 5), (9, 4), (9, 6), (10, 6)]
    tables = {}
    for (n, k) in targets:
        t1 = time.time()
        d = min(k, n - 1 - k)
        labs = gen_regular_fixed0(n, d)
        tgen = time.time() - t1
        if d < k:
            labs = [complement_edges(n, e) for e in labs]
        t2 = time.time()
        reps = dedupe(n, labs)
        tded = time.time() - t2
        kept = []
        for G in reps:
            edges = sorted(tuple(sorted(e)) for e in G.edges())
            degs = [G.degree(v) for v in range(n)]
            assert all(x == k for x in degs), (n, k, degs)
            if not nx.is_connected(G):
                continue
            if not is_bridgeless(n, edges):
                continue
            kept.append(edges)
        recs = []
        for edges in kept:
            r = decide_graph(n, edges, rng)
            r['k'] = k
            r['graph6'] = nx.to_graph6_bytes(graph_from_edges(n, edges), header=False).decode().strip()
            recs.append(r)
        key = '%d,%d' % (n, k)
        fails_a = [r['graph6'] for r in recs if r['a'] != 'yes']
        fails_b = [r['graph6'] for r in recs if r['b'] != 'yes']
        ce_w = [r['graph6'] for r in recs if r['c'] and r['a'] == 'no']
        ce_s = [r['graph6'] for r in recs if r['c'] and r['b'] == 'no']
        und = [r['graph6'] for r in recs if r['c'] and (r['a'] == 'unknown' or r['b'] == 'unknown')]
        tables[key] = {
            'n': n, 'k': k, 'gen_degree_d': d,
            'labeled_generated': len(labs),
            'iso_classes': len(reps),
            'connected_bridgeless': len(kept),
            'c_true': sum(1 for r in recs if r['c']),
            'a_true': sum(1 for r in recs if r['a'] == 'yes'),
            'b_true': sum(1 for r in recs if r['b'] == 'yes'),
            'a_unknown': sum(1 for r in recs if r['a'] == 'unknown'),
            'b_unknown': sum(1 for r in recs if r['b'] == 'unknown'),
            'fails_a': fails_a,
            'fails_b': fails_b,
            'ce_w': ce_w,
            'ce_s': ce_s,
            'undetermined': und,
            't_gen_sec': round(tgen, 2),
            't_dedupe_sec': round(tded, 2),
        }
        print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'iso_classes': len(reps),
                                          'kept': len(kept), 'elapsed_sec': round(time.time() - t0, 1)}))
        print('TABLE: ' + json.dumps(tables[key], ensure_ascii=False))

    hi = {}
    lo = {}
    for key, t in tables.items():
        if 2 * t['k'] > t['n']:
            hi[key] = {'graphs': t['connected_bridgeless'], 'b_true': t['b_true'],
                       'all_b_success': t['b_true'] == t['connected_bridgeless']}
        else:
            lo[key] = {'graphs': t['connected_bridgeless'], 'b_true': t['b_true'],
                       'has_b_failure': t['b_true'] < t['connected_bridgeless'],
                       'all_b_fail': t['b_true'] == 0}
    print('== k > n/2 : all (b) success? ==')
    print(json.dumps(hi, ensure_ascii=False, sort_keys=True))
    print('== k <= n/2 : (b) counterexample present? ==')
    print(json.dumps(lo, ensure_ascii=False, sort_keys=True))

    CE_W = sum(len(t['ce_w']) for t in tables.values())
    CE_S = sum(len(t['ce_s']) for t in tables.values())
    UND = sum(len(t['undetermined']) for t in tables.values())
    if CE_W or CE_S:
        res = 'refutes'
    elif UND:
        res = 'inconclusive'
    else:
        res = 'supports'
    out = {
        'result': res,
        'bound': 'n in {8,9,10}, connected bridgeless k-regular graphs, (n,k) in {(8,3),(8,4),(8,5),(9,4),(9,6),(10,6)}; generator exhaustive (own backtracking, N(0) fixed, complement when d<k)',
        'strategy': 'backtracking generator + iso dedupe (tri-count buckets + VF2) + MRV DFS triangle-cover search + SCC-guided strong completion + exact verification',
        'scaling': {key: {'graphs': t['connected_bridgeless'], 'classes': t['iso_classes'],
                          'labeled_generated': t['labeled_generated'],
                          'sec': round(t['t_gen_sec'] + t['t_dedupe_sec'], 2)}
                    for key, t in tables.items()},
        'tables': tables,
        'summary_k_gt_half': hi,
        'summary_k_le_half': lo,
        'counterexamples_W_count': CE_W,
        'counterexamples_S_count': CE_S,
        'undetermined_count': UND,
    }
    if CE_W or CE_S:
        for key, t in tables.items():
            if t['ce_w'] or t['ce_s']:
                out['counterexample'] = {'key': key, 'graph6': (t['ce_w'] or t['ce_s'])[0]}
                break
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False))
    print('total_elapsed_sec: %.2f' % (time.time() - t0))


if __name__ == '__main__':
    main()
