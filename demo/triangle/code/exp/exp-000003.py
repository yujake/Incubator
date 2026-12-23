#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""e4_construction.py -- E: verify D's odd-n construction (q:000001 notes, item (3)).

Targets (n,k) in {(9,4),(11,4),(13,6),(15,6)}:
  r = n - 2k (odd), b = k + r - 1 (even), t = kr // b, N = kr - t*b (even),
  d_F(j) in {t, t+1} (N vertices of degree t+1), beta_j = k - d_F(j).
  vertices: 0 = v ; A_i = 1+i (i<k) ; B_j = 1+k+j (j<b, B = Z_b)
  v ~ all A ; A independent ; G[B] = F = t-regular circulant on Z_b
  ({+-1..+-floor(t/2)} and b/2 mod b when t odd) plus N/2 disjoint chords.
  A-B bipartite: row degrees k-1, column degrees beta_j (Havel-Hakimi / Gale-Ryser).
Checks: simple, k-regular, connected, bridgeless, vertex v in no triangle.
"""
import json
import time

import networkx as nx


def circulant_edges(b, t):
    S = set()
    for i in range(1, t // 2 + 1):
        S.add(i % b)
        S.add((-i) % b)
    if t % 2 == 1:
        S.add(b // 2)
    es = set()
    for x in range(b):
        for s in S:
            y = (x + s) % b
            if y != x:
                es.add((min(x, y), max(x, y)))
    return es


def add_chords(b, es, N):
    chords = []
    used = set()
    cands = [(i, j) for i in range(b) for j in range(i + 1, b) if (i, j) not in es]
    for (i, j) in cands:
        if len(chords) == N // 2:
            break
        if i in used or j in used:
            continue
        chords.append((i, j))
        used.add(i)
        used.add(j)
    return chords


def bipartite_realize(rowdeg, coldeg):
    cols = list(coldeg)
    edges = []
    order = sorted(range(len(rowdeg)), key=lambda i: (-rowdeg[i], i))
    for i in order:
        need = rowdeg[i]
        cand = sorted(range(len(cols)), key=lambda j: (-cols[j], j))[:need]
        if len(cand) < need or any(cols[j] <= 0 for j in cand):
            raise ValueError('bipartite row %d not realizable' % i)
        for j in cand:
            edges.append((i, j))
            cols[j] -= 1
    if any(c != 0 for c in cols):
        raise ValueError('bipartite residual %r' % (cols,))
    return edges


def check_graph(n, k, edges, v0=0):
    info = {}
    adj = [set() for _ in range(n)]
    simple = True
    for (u, w) in edges:
        if u == w or w in adj[u] or u < 0 or w >= n:
            simple = False
            break
        adj[u].add(w)
        adj[w].add(u)
    info['simple'] = bool(simple)
    info['m'] = len(edges)
    degs = sorted(len(a) for a in adj)
    info['k_regular'] = bool(len(degs) == n and degs[0] == k and degs[-1] == k)
    info['deg_min'] = degs[0]
    info['deg_max'] = degs[-1]
    seen = [False] * n
    seen[0] = True
    st = [0]
    cnt = 1
    while st:
        u = st.pop()
        for w in adj[u]:
            if not seen[w]:
                seen[w] = True
                cnt += 1
                st.append(w)
    info['connected'] = bool(cnt == n)
    br = 0
    if info['connected']:
        for (u, w) in edges:
            seen = [False] * n
            seen[0] = True
            st = [0]
            cnt = 1
            while st:
                x = st.pop()
                for y in adj[x]:
                    if (x == u and y == w) or (x == w and y == u):
                        continue
                    if not seen[y]:
                        seen[y] = True
                        cnt += 1
                        st.append(y)
            if cnt != n:
                br += 1
    info['bridges'] = br
    info['bridgeless'] = bool(br == 0 and info['connected'])
    tri = [0] * n
    for v in range(n):
        nb = sorted(adj[v])
        c = 0
        for a in range(len(nb)):
            for b2 in range(a + 1, len(nb)):
                if nb[b2] in adj[nb[a]]:
                    c += 1
        tri[v] = c
    info['triangle_count_by_vertex'] = tri
    info['v0_triangles'] = tri[v0]
    info['triangle_free_vertices'] = [v for v in range(n) if tri[v] == 0]
    info['all_vertices_in_triangle'] = bool(all(t > 0 for t in tri))
    return info


def build(n, k):
    r = n - 2 * k
    b = k + r - 1
    t = (k * r) // b
    N = k * r - t * b
    esF = circulant_edges(b, t)
    chords = add_chords(b, esF, N)
    esF = esF | set(chords)
    degF = [0] * b
    for (i, j) in esF:
        degF[i] += 1
        degF[j] += 1
    beta = [k - d for d in degF]
    be = bipartite_realize([k - 1] * k, beta)
    edges = set()
    for i in range(k):
        edges.add((0, 1 + i))
    for (i, j) in be:
        edges.add((min(1 + i, 1 + k + j), max(1 + i, 1 + k + j)))
    for (i, j) in esF:
        edges.add((min(1 + k + i, 1 + k + j), max(1 + k + i, 1 + k + j)))
    meta = {'n': n, 'k': k, 'r': r, 'b': b, 't': t, 'N': N, 'chords': chords,
            'degF': degF, 'beta': beta, 'n_edges': len(edges)}
    return edges, meta


def main():
    t0 = time.time()
    targets = [(9, 4), (11, 4), (13, 6), (15, 6)]
    out_list = []
    fails = []
    for (n, k) in targets:
        rec = {'n': n, 'k': k}
        try:
            edges, meta = build(n, k)
            es = sorted(edges)
            G = nx.Graph()
            G.add_nodes_from(range(n))
            G.add_edges_from(es)
            chk = check_graph(n, k, es, v0=0)
            rec.update(meta)
            rec.update(chk)
            rec['graph6'] = nx.to_graph6_bytes(G, header=False).decode().strip()
            rec['ok'] = bool(chk['simple'] and chk['k_regular'] and chk['connected']
                             and chk['bridgeless'] and chk['v0_triangles'] == 0)
        except Exception as e:
            rec['ok'] = False
            rec['error'] = '%s: %s' % (type(e).__name__, e)
        if not rec['ok']:
            fails.append(rec)
        out_list.append(rec)
        print('PROGRESS: ' + json.dumps({'n': n, 'k': k, 'ok': rec['ok'],
                                         'elapsed_sec': round(time.time() - t0, 2)}))

    xc = {'checked': False}
    try:
        with open('out/exp-logs/exp-000002.log', 'r', encoding='utf-8') as fh:
            txt = fh.read()
        fails94 = None
        for line in txt.splitlines():
            if line.startswith('TABLE: '):
                d = json.loads(line[len('TABLE: '):])
                if d.get('n') == 9 and d.get('k') == 4:
                    fails94 = d.get('fails_a', [])
        rec94 = [r for r in out_list if r['n'] == 9 and r['k'] == 4][0]
        if fails94 and rec94.get('ok'):
            G1 = nx.from_graph6_bytes(rec94['graph6'].encode())
            iso = []
            for g6 in fails94:
                try:
                    H = nx.from_graph6_bytes(g6.encode())
                    iso.append(bool(nx.is_isomorphic(G1, H)))
                except Exception:
                    iso.append(False)
            xc = {'checked': True, 'exp000002_fails_94': fails94, 'isomorphic_to_fail': iso}
        else:
            xc = {'checked': False, 'reason': 'no fails94 or constructed graph not ok',
                  'fails94': fails94}
    except Exception as e:
        xc = {'checked': False, 'reason': '%s: %s' % (type(e).__name__, e)}
    print('CROSSCHECK: ' + json.dumps(xc, ensure_ascii=False))

    all_ok = len(fails) == 0
    res = 'supports' if all_ok else 'refutes'
    out = {
        'result': res,
        'bound': 'four explicit (n,k) targets {(9,4),(11,4),(13,6),(15,6)}; one constructed graph per target, all listed properties checked exactly',
        'strategy': 'explicit construction (D odd-n recipe) + Havel-Hakimi bipartite realization + exact checks (simple / k-regular / connected / bridgeless / triangle counts)',
        'scaling': {'targets': len(targets), 'elapsed_sec': round(time.time() - t0, 3),
                    'by_target': {'%d,%d' % (r['n'], r['k']): {'m': r.get('m'), 'ok': r['ok']} for r in out_list}},
        'constructions': out_list,
        'crosscheck_exp000002': xc,
    }
    if not all_ok:
        out['counterexample'] = {'failed_targets': [[r['n'], r['k']] for r in fails]}
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False))
    print('total_elapsed_sec: %.2f' % (time.time() - t0))


if __name__ == '__main__':
    main()
