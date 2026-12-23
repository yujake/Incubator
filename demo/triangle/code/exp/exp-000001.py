#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# e1_atlas.py -- E: n<=7 全图册扫描 (W)/(S) 判定
# Source: networkx.graph_atlas_g() (complete for n<=7).
# For every connected bridgeless simple graph G on n=4..7 vertices decide:
#   (c) every vertex lies in some triangle
#   (a) exists a global triangle orientation (every vertex in a directed 3-cycle)
#   (b) exists a strongly connected global triangle orientation
# Output: T1 = connected bridgeless k-regular graphs by (n,k);
#         T2 = all connected bridgeless graphs by n;
#         counterexample lists.
# Each n prints PROGRESS; last line prints REPRO_RESULT:<json>
import json
import random
import sys
import time

import networkx as nx


def bridgeless(n, edges):
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        adj[u].append((v, i))
        adj[v].append((u, i))
    for skip in range(len(edges)):
        seen = [False] * n
        seen[0] = True
        stack = [0]
        cnt = 1
        while stack:
            u = stack.pop()
            for (w, i) in adj[u]:
                if i == skip or seen[w]:
                    continue
                seen[w] = True
                cnt += 1
                stack.append(w)
        if cnt != n:
            return False
    return True


def build_struct(n, edges):
    adj = [set() for _ in range(n)]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    es = sorted(tuple(sorted(e)) for e in edges)
    eid = {e: i for i, e in enumerate(es)}
    return adj, es, eid


def vertex_candidates(n, adj, eid):
    # per vertex v: list of (cover_mask, {edge_idx: val}) for each cyclic orientation
    # of each triangle containing v. val=1 means min-endpoint -> max-endpoint.
    cands = [[] for _ in range(n)]
    for v in range(n):
        nb = sorted(adj[v])
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                a, b = nb[i], nb[j]
                if b not in adj[a]:
                    continue
                for (x, y, z) in ((v, a, b), (v, b, a)):
                    d = {}
                    ok = True
                    for (p, q) in ((x, y), (y, z), (z, x)):
                        e = (p, q) if p < q else (q, p)
                        val = 1 if p < q else 0
                        ei = eid[e]
                        if ei in d and d[ei] != val:
                            ok = False
                            break
                        d[ei] = val
                    if ok:
                        cands[v].append(((1 << v) | (1 << a) | (1 << b), d))
    return cands


def scc(n, arcs):
    g = [[] for _ in range(n)]
    gr = [[] for _ in range(n)]
    for u, v in arcs:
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
    c = 0
    for s in reversed(order):
        if comp[s] != -1:
            continue
        comp[s] = c
        stack = [s]
        while stack:
            u = stack.pop()
            for w in gr[u]:
                if comp[w] == -1:
                    comp[w] = c
                    stack.append(w)
        c += 1
    return comp, c


def triangle_cover_solutions(n, cands, full_mask, rng, node_budget, max_solutions):
    solutions = []
    state = {'nodes': 0, 'truncated': False}

    def dfs(covered, assign):
        if len(solutions) >= max_solutions:
            state['truncated'] = True
            return
        state['nodes'] += 1
        if state['nodes'] > node_budget:
            state['truncated'] = True
            return
        if covered == full_mask:
            solutions.append(dict(assign))
            return
        best_opts = None
        for v in range(n):
            if (covered >> v) & 1:
                continue
            opts = []
            for (cm, d) in cands[v]:
                ok = True
                for ei, val in d.items():
                    if ei in assign and assign[ei] != val:
                        ok = False
                        break
                if ok:
                    opts.append((cm, d))
            if best_opts is None or len(opts) < len(best_opts):
                best_opts = opts
                if not opts:
                    break
        if not best_opts:
            return
        if rng is not None:
            rng.shuffle(best_opts)
        for (cm, d) in best_opts:
            added = []
            for ei, val in d.items():
                if ei not in assign:
                    assign[ei] = val
                    added.append(ei)
            dfs(covered | cm, assign)
            for ei in added:
                del assign[ei]
            if len(solutions) >= max_solutions or state['nodes'] > node_budget:
                state['truncated'] = True
                return

    dfs(0, {})
    return solutions, state['truncated'], state['nodes']


def complete_strong(n, es, assign, rng):
    # extend a partial orientation to a strongly connected orientation if possible
    m = len(es)
    orient = dict(assign)
    for _ in range(4 * m + 20):
        arcs = []
        for ei, val in orient.items():
            u, v = es[ei]
            arcs.append((u, v) if val == 1 else (v, u))
        comp, c = scc(n, arcs)
        if c == 1:
            for ei in range(m):
                if ei not in orient:
                    orient[ei] = rng.randint(0, 1)
            return orient
        has_out = set()
        has_in = set()
        for (u, v) in arcs:
            if comp[u] != comp[v]:
                has_out.add(comp[u])
                has_in.add(comp[v])
        sinks = [x for x in range(c) if x not in has_out]
        sources = [y for y in range(c) if y not in has_in]
        progress = False
        for X in sinks:
            for ei in range(m):
                if ei in orient:
                    continue
                u, v = es[ei]
                cu, cv = comp[u], comp[v]
                if cu == X and cv != X:
                    orient[ei] = 1
                    progress = True
                    break
                if cv == X and cu != X:
                    orient[ei] = 0
                    progress = True
                    break
            if progress:
                break
        if not progress:
            for Y in sources:
                for ei in range(m):
                    if ei in orient:
                        continue
                    u, v = es[ei]
                    cu, cv = comp[u], comp[v]
                    if cv == Y and cu != Y:
                        orient[ei] = 1
                        progress = True
                        break
                    if cu == Y and cv != Y:
                        orient[ei] = 0
                        progress = True
                        break
                if progress:
                    break
        if not progress:
            return None
    return None


def verify_orientation(n, es, orient):
    out = [set() for _ in range(n)]
    for ei, val in orient.items():
        u, v = es[ei]
        a, b = (u, v) if val == 1 else (v, u)
        out[a].add(b)
    for v in range(n):
        ok = False
        for a in out[v]:
            for b in out[a]:
                if v in out[b]:
                    ok = True
                    break
            if ok:
                break
        if not ok:
            return False, 'vertex %d not in directed triangle' % v
    comp, c = scc(n, [(a, b) for a in range(n) for b in out[a]])
    if c != 1:
        return False, 'not strongly connected (%d scc)' % c
    return True, 'ok'


def decide(n, edges, rng, node_budget=30000, max_solutions=30, strong_tries=4):
    adj, es, eid = build_struct(n, edges)
    cands = vertex_candidates(n, adj, eid)
    uncovered = [v for v in range(n) if not cands[v]]
    rec = {'n': n, 'm': len(es), 'c': len(uncovered) == 0, 'a': False, 'b': False,
           'a_status': 'no', 'b_status': 'no', 'nodes': 0, 'truncated': False}
    if uncovered:
        rec['a_status'] = 'no_vertex_no_triangle'
        rec['b_status'] = 'no_vertex_no_triangle'
        rec['uncovered_vertices'] = uncovered
        return rec
    sols, truncated, nodes = triangle_cover_solutions(
        n, cands, (1 << n) - 1, rng, node_budget, max_solutions)
    rec['nodes'] = nodes
    rec['truncated'] = bool(truncated)
    rec['nsol'] = len(sols)
    if sols:
        rec['a'] = True
        rec['a_status'] = 'yes_witness'
        for sol in sols:
            for _ in range(strong_tries):
                o = complete_strong(n, es, sol, rng)
                if o is None:
                    continue
                ok, why = verify_orientation(n, es, o)
                if ok:
                    rec['b'] = True
                    rec['b_status'] = 'yes_witness'
                    break
            if rec['b']:
                break
        if not rec['b']:
            rec['b_status'] = 'undetermined_no_strong_witness_in_%d_sols' % len(sols)
    else:
        rec['a_status'] = 'undetermined_budget' if truncated else 'no_exhaustive'
    return rec


def main():
    t0 = time.time()
    atlas = nx.graph_atlas_g()
    rng = random.Random(20261222)
    cands = []
    for idx, G in enumerate(atlas):
        n = G.number_of_nodes()
        if n < 4 or n > 7:
            continue
        if not nx.is_connected(G):
            continue
        edges = [tuple(sorted(e)) for e in G.edges()]
        if not bridgeless(n, edges):
            continue
        cands.append((n, idx, G, edges))
    cands.sort(key=lambda t: (t[0], len(t[3]), t[1]))
    print('candidate connected bridgeless graphs (n=4..7): %d' % len(cands))
    recs = []
    cur_n = None
    ns = {}
    for (n, idx, G, edges) in cands:
        if n != cur_n:
            if cur_n is not None:
                print('PROGRESS: ' + json.dumps({'n': cur_n, 'checked': ns.get(cur_n, 0),
                                                 'elapsed_sec': round(time.time() - t0, 2)}))
            cur_n = n
        rec = decide(n, edges, rng)
        rec['idx'] = idx
        rec['edges'] = edges
        degs = [d for _, d in G.degree()]
        rec['k'] = degs[0] if len(set(degs)) == 1 else None
        try:
            rec['graph6'] = nx.to_graph6_bytes(G, header=False).decode().strip()
        except Exception:
            rec['graph6'] = ''
        recs.append(rec)
        ns[n] = ns.get(n, 0) + 1
    if cur_n is not None:
        print('PROGRESS: ' + json.dumps({'n': cur_n, 'checked': ns.get(cur_n, 0),
                                         'elapsed_sec': round(time.time() - t0, 2)}))

    t1 = {}
    for r in recs:
        if r['k'] is None:
            continue
        key = '%d,%d' % (r['n'], r['k'])
        d = t1.setdefault(key, {'n': r['n'], 'k': r['k'], 'nn': 0, 'c': 0, 'a': 0, 'b': 0,
                                'fails_a': [], 'fails_b': [], 'a_status': {}, 'b_status': {}})
        d['nn'] += 1
        d['c'] += int(r['c'])
        d['a'] += int(r['a'])
        d['b'] += int(r['b'])
        d['a_status'][r['a_status']] = d['a_status'].get(r['a_status'], 0) + 1
        d['b_status'][r['b_status']] = d['b_status'].get(r['b_status'], 0) + 1
        if r['c'] and not r['a']:
            d['fails_a'].append(r['graph6'])
        if r['c'] and not r['b']:
            d['fails_b'].append(r['graph6'])
    print('== T1: connected bridgeless k-regular graphs, by (n,k) ==')
    for key in sorted(t1, key=lambda s: (t1[s]['n'], t1[s]['k'])):
        print(json.dumps(t1[key], ensure_ascii=False, sort_keys=True))

    t2 = {}
    for r in recs:
        d = t2.setdefault(r['n'], {'n': r['n'], 'nn': 0, 'c': 0, 'a': 0, 'b': 0,
                                   'ce_a': [], 'ce_b': [], 'undetermined': 0})
        d['nn'] += 1
        d['c'] += int(r['c'])
        d['a'] += int(r['a'])
        d['b'] += int(r['b'])
        if r['a_status'].startswith('undetermined') or r['b_status'].startswith('undetermined'):
            d['undetermined'] += 1
        if r['c'] and not r['a']:
            d['ce_a'].append(r['graph6'])
        if r['c'] and not r['b']:
            d['ce_b'].append(r['graph6'])
    print('== T2: all connected bridgeless graphs, by n ==')
    for n in sorted(t2):
        print(json.dumps(t2[n], ensure_ascii=False, sort_keys=True))

    ce_a = [r['graph6'] for r in recs if r['c'] and not r['a']]
    ce_b = [r['graph6'] for r in recs if r['c'] and not r['b']]
    und = [r['graph6'] for r in recs
           if r['a_status'].startswith('undetermined') or r['b_status'].startswith('undetermined')]
    print('counterexample c_true_a_false: %d' % len(ce_a))
    print('counterexample c_true_b_false: %d' % len(ce_b))
    print('undetermined: %d' % len(und))

    if ce_a or ce_b:
        res = 'refutes'
    elif und:
        res = 'inconclusive'
    else:
        res = 'supports'
    out = {
        'result': res,
        'bound': 'n<=7 全部连通无桥简单图 %d 个 (graph_atlas_g 完备)' % len(recs),
        'strategy': 'graph_atlas_g + witness DFS(MRV) + strong completion + exact verify',
        'scaling': {'checked': len(recs), 'elapsed_sec': round(time.time() - t0, 2),
                    'by_n': {str(k): v for k, v in ns.items()}},
        't1': t1,
        't2': {str(k): v for k, v in t2.items()},
        'counterexamples_c_true_a_false': ce_a[:20],
        'counterexamples_c_true_b_false': ce_b[:20],
        'undetermined': und[:20],
    }
    if ce_a or ce_b:
        out['counterexample'] = {'graph6': (ce_a + ce_b)[0]}
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False))
    print('total_elapsed_sec: %.2f' % (time.time() - t0))


if __name__ == '__main__':
    main()
