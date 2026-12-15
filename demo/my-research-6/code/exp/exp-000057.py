#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E: structural counterexample search v6 -- CORRECTED GRAPH.

BUG FIXED relative to exp:000050 (code/exp/exp-000050.py) and exp:000055
(code/exp/exp-000055.py): the enumeration walks d-regular COMPLEMENT graphs, but the
analysis must run on G = complement of the enumerated graph (degree k = n-1-d).
In those two runs the d-regular graph itself was analysed, which is why nearly every
graph was counted as "no_triangle" in cells with k > n/2 -- a 6-regular graph on 10
vertices has every vertex in at least 6 triangles, so "no_triangle" for ~96% of the
cell was the tell. Their refutes readings are therefore artifacts of that bug.

Definitions implemented (source/paper/refactored/sec_3_4.tex), DEFINITIONS ONLY:
  order            0 < 1 < ... < n-1
  lambda({x<y<z})  = (z, -x), compared lexicographically
  T_v              = lambda-minimal triangle through v; every tie choice enumerated
                     (if the product of tie multiplicities exceeds TIE_CAP the cell
                     counts the graph in tie_over_cap and only one choice is used)
  edge roles       AB={x,y}, AC={x,z}, BC={y,z}
  S-edge           shared edge with compatible roles (equal role, or AB with BC)
  O-edge           shared edge with one AC side and one AB/BC side, directed
                   AC-side -> AB/BC-side; type = role of the shared edge in the
                   HEAD (AB/BC side) triangle
  S-class          connected component of the S-edge graph on the n triangle-nodes
  in-degree(C)     PRIMARY (literal "O-边数"): number of O-edges whose head node is
                   in C, counted per triangle-node pair. SECONDARY readings are
                   also printed: distinct triangle-node pairs, distinct shared
                   graph edges -- the three readings differ when several vertices
                   pick the SAME triangle (the source treats those as distinct
                   nodes joined by S-edges).

Cells: every (n,k) with 4<=n<=9, k>n/2, nk even is enumerated COMPLETELY unless the
cell cap stops it (a stopped cell sets partial=true and is NOT counted as done).
Larger cells (n=10,11,12) are attempted in prefix mode and reported as partial.
All search-space numbers that appear anywhere are printed by this program
(SEARCH_SPACE lines) -- none is narrated.
"""
import itertools, json, os, sys, time

T0 = time.time()
TIME_LIMIT = float(os.environ.get('EXP_TIME_LIMIT', '540'))
CELL_TIME = float(os.environ.get('EXP_CELL_TIME', '75'))
TIE_CAP = 24
CKPT = 'work/E/struct_v6.jsonl'


def graph6(n, adj):
    bits = []
    for i in range(1, n):
        for j in range(i):
            bits.append('1' if (adj[i] >> j) & 1 else '0')
    while len(bits) % 6:
        bits.append('0')
    s = chr(n + 63)
    for i in range(0, len(bits), 6):
        s += chr(int(''.join(bits[i:i + 6]), 2) + 63)
    return s


def complement(n, adj):
    full = (1 << n) - 1
    return [full ^ adj[i] ^ (1 << i) for i in range(n)]


def degrees_ok(n, adj, k):
    return all(bin(adj[i]).count('1') == k for i in range(n))


def connected(n, adj):
    seen = 1
    front = 1
    while front:
        nxt = 0
        m = front
        while m:
            low = m & -m
            v = low.bit_length() - 1
            m ^= low
            nxt |= adj[v]
        front = nxt & ~seen
        seen |= nxt
    return seen == (1 << n) - 1


def config_model_count(n, d):
    """(dn)! / ((dn/2)! 2^(dn/2) (d!)^n): configuration-model count of d-regular
    multigraphs on n labelled vertices -- an ESTIMATE (upper bound) for the number
    of simple labelled d-regular graphs; printed as such."""
    from math import factorial
    if (d * n) % 2:
        return 0
    return factorial(d * n) // (factorial(d * n // 2) * (2 ** (d * n // 2)) *
                                 (factorial(d) ** n))


def gen_regular(n, d):
    """yield every labelled d-regular simple graph on 0..n-1 exactly once
    (row by row; no isomorphism or relabelling reduction)."""
    adj = [0] * n
    r = [d] * n

    def rec(i):
        if i == n:
            yield adj[:]
            return
        need = r[i]
        if need == 0:
            for g in rec(i + 1):
                yield g
            return
        cand = [j for j in range(i + 1, n) if r[j] > 0]
        if len(cand) < need:
            return
        for combo in itertools.combinations(cand, need):
            for j in combo:
                adj[i] |= 1 << j
                adj[j] |= 1 << i
                r[j] -= 1
            r[i] = 0
            for g in rec(i + 1):
                yield g
            r[i] = need
            for j in combo:
                adj[i] &= ~(1 << j)
                adj[j] &= ~(1 << i)
                r[j] += 1

    for g in rec(0):
        yield g


def role(t, p, q):
    x, y, z = t
    if p == x:
        return 'AB' if q == y else 'AC'
    return 'BC'


def eval_T(n, tri, tmask, T):
    S = [0] * n
    O = [0] * n
    oe = []
    for u in range(n):
        Tu = tri[T[u]]
        mu = tmask[T[u]]
        for v in range(u + 1, n):
            if T[u] == T[v]:
                S[u] |= 1 << v
                S[v] |= 1 << u
                continue
            common = mu & tmask[T[v]]
            if common & (common - 1) == 0:
                continue
            p = (common & -common).bit_length() - 1
            q = (common ^ (1 << p)).bit_length() - 1
            r1 = role(Tu, p, q)
            r2 = role(tri[T[v]], p, q)
            if r1 == 'AC' and r2 == 'AC':
                S[u] |= 1 << v
                S[v] |= 1 << u
            elif r1 == 'AC' or r2 == 'AC':
                O[u] |= 1 << v
                O[v] |= 1 << u
                if r1 == 'AC':
                    oe.append((u, v, r2, (p, q)))
                else:
                    oe.append((v, u, r1, (p, q)))
            else:
                S[u] |= 1 << v
                S[v] |= 1 << u
    comp = [-1] * n
    nc = 0
    for s in range(n):
        if comp[s] >= 0:
            continue
        comp[s] = nc
        front = [s]
        while front:
            nf = []
            for a in front:
                m = S[a]
                while m:
                    low = m & -m
                    b = low.bit_length() - 1
                    m ^= low
                    if comp[b] < 0:
                        comp[b] = nc
                        nf.append(b)
            front = nf
        nc += 1
    indeg = [0] * nc
    ab = [0] * nc
    bc = [0] * nc
    pairs = [set() for _ in range(nc)]
    edges = [set() for _ in range(nc)]
    for (s, dnode, typ, e) in oe:
        cs, cd = comp[s], comp[dnode]
        if cs == cd:
            continue
        indeg[cd] += 1
        pairs[cd].add((min(s, dnode), max(s, dnode)))
        edges[cd].add(e)
        if typ == 'AB':
            ab[cd] += 1
        else:
            bc[cd] += 1
    return {'indeg': indeg, 'ab': ab, 'bc': bc, 'ncomp': nc,
            'max_indeg': max(indeg), 'max_ab': max(ab), 'max_bc': max(bc),
            'max_pair_reading': max(len(p) for p in pairs),
            'max_edge_reading': max(len(e) for e in edges),
            'oe': oe, 'comp': comp, 'T': T}


def analyze(n, adj):
    tri = []
    tmask = []
    best = [None] * n
    bic = [None] * n
    for x in range(n):
        ax = adj[x]
        for y in range(x + 1, n):
            if not ((ax >> y) & 1):
                continue
            inter = ax & adj[y] & ~((1 << (y + 1)) - 1)
            while inter:
                low = inter & -inter
                z = low.bit_length() - 1
                inter ^= low
                tid = len(tri)
                tri.append((x, y, z))
                tmask.append((1 << x) | (1 << y) | (1 << z))
                key = (z, -x)
                for w in (x, y, z):
                    if best[w] is None or key < best[w]:
                        best[w] = key
                        bic[w] = [tid]
                    elif key == best[w]:
                        bic[w].append(tid)
    for v in range(n):
        if not bic[v]:
            return None
    prod = 1
    for c in bic:
        prod *= len(c)
    if prod == 1:
        combos = [tuple(c[0] for c in bic)]
        exh = True
    elif prod <= TIE_CAP:
        combos = [tuple(t) for t in itertools.product(*bic)]
        exh = True
    else:
        combos = [tuple(c[0] for c in bic)]
        exh = False
    return {'tri': tri, 'prod': prod, 'exh': exh,
            'nties': sum(1 for c in bic if len(c) > 1),
            'res': [eval_T(n, tri, tmask, ch) for ch in combos]}


def run_cell(n, k):
    d = n - 1 - k
    print('SEARCH_SPACE: ' + json.dumps(
        {'n': n, 'k': k, 'd': d, 'enumerated': 'all labelled d-regular simple graphs',
         'config_model_estimate': config_model_count(n, d),
         'estimate_note': 'configuration-model count (upper estimate, not exact)'}), flush=True)
    st = {'n': n, 'k': k, 'd': d, 'labeled': 0, 'connected': 0, 'analyzed': 0,
          'no_triangle': 0, 'tie_graphs': 0, 'tie_over_cap': 0,
          'max_indeg': 0, 'max_ab': 0, 'max_bc': 0,
          'max_pair_reading': 0, 'max_edge_reading': 0,
          'indeg2_graphs': 0, 'ncomp_max': 0, 'done': False, 'partial': False,
          'seconds': None, 'examples': []}
    tc = time.time()
    for adj_c in gen_regular(n, d):
        st['labeled'] += 1
        if (st['labeled'] & 0x1FFF) == 0:
            if (time.time() - tc) > CELL_TIME or (time.time() - T0) > TIME_LIMIT:
                st['partial'] = True
                break
        G = complement(n, adj_c)
        if not degrees_ok(n, G, k):
            print('FATAL: analysed graph is not k-regular for n=%d k=%d' % (n, k), flush=True)
            st['partial'] = True
            break
        if not connected(n, G):
            continue
        st['connected'] += 1
        a = analyze(n, G)
        if a is None:
            st['no_triangle'] += 1
            continue
        st['analyzed'] += 1
        if a['nties']:
            st['tie_graphs'] += 1
        if not a['exh']:
            st['tie_over_cap'] += 1
        worst = 0
        for r in a['res']:
            st['max_indeg'] = max(st['max_indeg'], r['max_indeg'])
            st['max_ab'] = max(st['max_ab'], r['max_ab'])
            st['max_bc'] = max(st['max_bc'], r['max_bc'])
            st['max_pair_reading'] = max(st['max_pair_reading'], r['max_pair_reading'])
            st['max_edge_reading'] = max(st['max_edge_reading'], r['max_edge_reading'])
            st['ncomp_max'] = max(st['ncomp_max'], r['ncomp'])
            if r['max_indeg'] >= 2:
                worst += 1
        if worst:
            st['indeg2_graphs'] += 1
            if len(st['examples']) < 5:
                r = [x for x in a['res'] if x['max_indeg'] >= 2][0]
                ci = max(range(r['ncomp']), key=lambda i: r['indeg'][i])
                verts = [v for v in range(n) if r['comp'][v] == ci]
                st['examples'].append(
                    {'n': n, 'k': k, 'graph6': graph6(n, G), 'labeled_index': st['labeled'],
                     'class_vertices': verts,
                     'class_triangles': [[v, list(a['tri'][r['T'][v]])] for v in verts],
                     'class_indeg': r['indeg'][ci], 'class_ab': r['ab'][ci],
                     'class_bc': r['bc'][ci],
                     'pair_reading': r['max_pair_reading'],
                     'edge_reading': r['max_edge_reading'],
                     'in_edges': [[s, dd, typ] for (s, dd, typ, e) in r['oe']
                                  if r['comp'][dd] == ci and r['comp'][s] != ci],
                     'tie_exhaustive': a['exh'], 'tie_combos': a['prod'],
                     'adjacency_G': list(G)})
    st['done'] = not st['partial']
    st['seconds'] = round(time.time() - tc, 1)
    return st


def main():
    os.makedirs('work/E', exist_ok=True)
    core = []
    for n in range(4, 10):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2 == 0:
                core.append((n, k))
    extras = [(10, 8), (10, 9), (10, 7), (11, 8), (10, 6)]
    core.sort(key=lambda t: (t[0] - 1 - t[1], t[0]))
    allst = []
    ex = []
    for (n, k) in core + extras:
        if (time.time() - T0) > TIME_LIMIT:
            allst.append({'n': n, 'k': k, 'd': n - 1 - k, 'done': False, 'partial': True,
                          'labeled': 0, 'in_core': (n, k) in core,
                          'reason': 'time budget exhausted before this cell'})
            continue
        st = run_cell(n, k)
        st['in_core'] = (n, k) in core
        print('PROGRESS: ' + json.dumps({kk: v for kk, v in st.items() if kk != 'examples'}),
              flush=True)
        allst.append(st)
        ex.extend(st['examples'])
        with open(CKPT, 'a') as f:
            f.write(json.dumps(st) + '\n')
    tot2 = sum(c.get('indeg2_graphs', 0) for c in allst)
    core_done = all(c.get('done') for c in allst if c.get('in_core'))
    done_cells = [[c['n'], c['k']] for c in allst if c.get('done')]
    part_cells = [[c['n'], c['k'], c.get('labeled', 0)] for c in allst if not c.get('done')]
    if tot2:
        result = 'refutes'
    elif core_done:
        result = 'supports'
    else:
        result = 'inconclusive'
    compact = [{kk: c.get(kk) for kk in
                ['n', 'k', 'd', 'labeled', 'connected', 'analyzed', 'no_triangle',
                 'tie_graphs', 'tie_over_cap', 'max_indeg', 'max_ab', 'max_bc',
                 'max_pair_reading', 'max_edge_reading', 'indeg2_graphs',
                 'ncomp_max', 'done', 'partial', 'seconds', 'in_core']} for c in allst]
    res = {'result': result,
           'bound': ('complete enumeration of all labelled k-regular simple graphs on '
                     'n vertices for every cell (n,k) with 4<=n<=9, k>n/2, nk even; '
                     'prefix-only (partial) cells: ' + json.dumps(part_cells)),
           'completed_cells': done_cells,
           'strategy': ('row-by-row enumeration of all labelled d-regular complements '
                        '(d=n-1-k), each graph once, no isomorphism or relabelling '
                        'reduction; G = complement, degree checked; lambda-lex triangles '
                        'with all tie choices enumerated (cap %d); S/O edges by the '
                        'source definitions; S-classes as S-edge components' % TIE_CAP),
           'scaling': [{kk: c.get(kk) for kk in
                        ['n', 'k', 'd', 'labeled', 'connected', 'analyzed', 'seconds', 'done']}
                       for c in allst],
           'cells': compact,
           'violations': {'graphs_with_indeg_ge_2': tot2},
           'core_complete': core_done}
    if tot2:
        e0 = ex[0]
        res['counterexample'] = {kk: e0[kk] for kk in
                                 ['graph6', 'n', 'k', 'class_vertices', 'class_triangles',
                                  'class_indeg', 'class_ab', 'class_bc', 'in_edges',
                                  'pair_reading', 'edge_reading', 'tie_exhaustive']}
    print('SUMMARY: ' + json.dumps(compact), flush=True)
    print('VIOLATIONS: ' + json.dumps(ex[:5]), flush=True)
    print('WITNESS_CORRECTED: ' + json.dumps(reanalyse_disputed(), indent=1), flush=True)
    print('REPRO_RESULT: ' + json.dumps(res), flush=True)
    with open('work/E/struct_v6_summary.json', 'w') as f:
        f.write(json.dumps({'cells': allst, 'examples': ex, 'result': res}, indent=1))


def reanalyse_disputed():
    """The graph behind exp:000050 / exp:000055 (graph6 I|OOOSE@W): re-read it with
    the corrected pipeline (its stored adjacency is the d=3 COMPLEMENT, so the
    paper's G is the complement of that)."""
    adj_c = [14, 21, 11, 37, 194, 776, 400, 592, 608, 416]
    n = 10
    G = complement(n, adj_c)
    out = {'graph6_of_G': graph6(n, G), 'degrees_G': [bin(G[i]).count('1') for i in range(n)]}
    a = analyze(n, G)
    if a is None:
        out['note'] = 'some vertex of G lies in no triangle'
        return out
    out['T_v'] = [list(a['tri'][a['res'][0]['T'][v]]) for v in range(n)]
    out['tie_combos'] = a['prod']
    out['tie_exhaustive'] = a['exh']
    out['ncomp'] = a['res'][0]['ncomp']
    out['max_indeg_primary'] = max(r['max_indeg'] for r in a['res'])
    out['max_pair_reading'] = max(r['max_pair_reading'] for r in a['res'])
    out['max_edge_reading'] = max(r['max_edge_reading'] for r in a['res'])
    return out


if __name__ == '__main__':
    k4c = [0] * 4
    G4 = complement(4, k4c)
    assert degrees_ok(4, G4, 3)
    a4 = analyze(4, G4)
    assert a4 is not None and a4['res'][0]['ncomp'] == 1
    print('SELFTEST: K4 (enumerated complement empty -> G=K4) degrees_ok, ncomp=1', flush=True)
    cnt = sum(1 for _ in gen_regular(5, 2))
    print('SELFTEST: labelled 2-regular graphs on 5 vertices = %d (expect 12)' % cnt, flush=True)
    main()
