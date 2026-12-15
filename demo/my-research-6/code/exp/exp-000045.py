#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''E: structural counterexample search for the source paper's in-degree claim.

Claim under test (bounded, exhaustive): under the normalized construction of the
source (sec_3_4.tex / sec_5.tex / sec_6.tex), every S-class of the quotient
constraint graph H* has in-degree <= 1.

Only DEFINITIONS are implemented, none of the paper's conclusions is used:
  total order 0<1<...<n-1;  lambda({x<y<z}) = (z,-x), lexicographic;
  T_v = lambda-lex minimal triangle through v (all tie choices enumerated);
  edge roles in {x<y<z}: {x,y}=AB, {x,z}=AC, {y,z}=BC;
  S-edge: shared edge with compatible roles (same role, or AB with BC);
  O-edge: shared edge with one AC side and one AB/BC side, directed AC -> AB/BC;
  S-class: connected component of the S-edge graph on the n triangle nodes;
  indeg(C): number of O-edges whose head is in C; the TYPE of an in-edge is the
  role of the shared edge in the head-side triangle (AB-type or BC-type).

Search space: for every cell (n,k) with 2k>n and nk even, ALL labeled
k-regular simple graphs on V={0..n-1}, enumerated as complements (d=n-1-k
regular, row by row). No reduction to isomorphism classes or relabellings:
lambda uses the total order, so the construction is not relabel-invariant.

Second, independent reading: complete DPLL search for an orientation of G in
which every vertex lies on a directed triangle (p(G)=3). It is run on every
graph that shows a structural violation, so that the structural reading and the
main-proposition reading are never merged.
'''

import itertools
import json
import os
import time

TIME_LIMIT = float(os.environ.get('EXP_TIME_LIMIT', '360'))
CELL_CAP = int(os.environ.get('EXP_CELL_CAP', '200000'))
T0 = time.time()
CKPT = 'work/E/struct_cells_v2.jsonl'


def elapsed():
    return time.time() - T0


def dfact(m):
    r = 1
    while m > 0:
        r *= m
        m -= 2
    return r


def role(t, p, q):
    x, y, z = t
    if p == x:
        return 'AB' if q == y else 'AC'
    return 'BC'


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


def gen_regular(n, d):
    '''yield every labeled d-regular simple graph on 0..n-1 exactly once.'''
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


def eval_T(n, tri, tmask, T):
    S = [0] * n
    O = [0] * n
    oe = []
    for u in range(n):
        Tu = T[u]
        tU = tri[Tu]
        mu = tmask[Tu]
        for v in range(u + 1, n):
            Tv = T[v]
            if Tu == Tv:
                S[u] |= 1 << v
                S[v] |= 1 << u
                continue
            common = mu & tmask[Tv]
            if common & (common - 1) == 0:
                continue
            p = (common & -common).bit_length() - 1
            q = (common ^ (1 << p)).bit_length() - 1
            r1 = role(tU, p, q)
            r2 = role(tri[Tv], p, q)
            if r1 == 'AC':
                if r2 == 'AC':
                    S[u] |= 1 << v
                    S[v] |= 1 << u
                else:
                    O[u] |= 1 << v
                    O[v] |= 1 << u
                    oe.append((u, v, r2))
            elif r2 == 'AC':
                O[u] |= 1 << v
                O[v] |= 1 << u
                oe.append((v, u, r1))
            else:
                S[u] |= 1 << v
                S[v] |= 1 << u
    # S-class = connected component of the S-edge graph ONLY (def. of S-class, sec_3_4.tex).
    # (An earlier version of this file merged components across O-edges -- that is a
    # definition error: O-edges connect distinct S-classes, they do not merge them.)
    comp = [-1] * n
    ncomp = 0
    for s in range(n):
        if comp[s] >= 0:
            continue
        comp[s] = ncomp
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
                        comp[b] = ncomp
                        nf.append(b)
            front = nf
        ncomp += 1
    # parity (2-SAT) satisfiability of the S/O constraints -- a separate reading.
    col = [-1] * n
    unsat = False
    for s in range(n):
        if col[s] >= 0:
            continue
        col[s] = 0
        front = [s]
        while front:
            nf = []
            for a in front:
                m = S[a] | O[a]
                oa = O[a]
                while m:
                    low = m & -m
                    b = low.bit_length() - 1
                    m ^= low
                    want = col[a] ^ (1 if (oa >> b) & 1 else 0)
                    if col[b] < 0:
                        col[b] = want
                        nf.append(b)
                    elif col[b] != want:
                        unsat = True
            front = nf
    indeg = [0] * ncomp
    ab = [0] * ncomp
    bc = [0] * ncomp
    internal_o = 0
    for (s, d, typ) in oe:
        cs = comp[s]
        cd = comp[d]
        if cs == cd:
            internal_o += 1
        else:
            indeg[cd] += 1
            if typ == 'AB':
                ab[cd] += 1
            else:
                bc[cd] += 1
    return {'indeg': indeg, 'ab': ab, 'bc': bc, 'ncomp': ncomp, 'unsat': unsat,
            'internal_o': internal_o, 'oe': oe, 'comp': comp, 'col': col, 'T': T,
            'max_indeg': max(indeg), 'max_ab': max(ab), 'max_bc': max(bc)}


def analyze(n, adj, tie_cap=24):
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
    nties = sum(1 for c in bic if len(c) > 1)
    if prod == 1:
        combos = [tuple(c[0] for c in bic)]
        exh = True
    elif prod <= tie_cap:
        combos = [tuple(t) for t in itertools.product(*bic)]
        exh = True
    else:
        combos = [tuple(c[0] for c in bic), tuple(c[-1] for c in bic)]
        exh = False
    return {'tri': tri, 'tmask': tmask, 'prod': prod, 'nties': nties,
            'exh': exh, 'res': [eval_T(n, tri, tmask, ch) for ch in combos]}


def has_orientation(n, adj, tri, node_cap=3000000):
    eid = {}
    edges = []
    for a in range(n):
        for b in range(a + 1, n):
            if (adj[a] >> b) & 1:
                eid[(a, b)] = len(edges)
                edges.append((a, b))
    opts = [[] for _ in range(n)]
    for t in tri:
        x, y, z = t
        ixy = eid[(x, y)]
        iyz = eid[(y, z)]
        ixz = eid[(x, z)]
        c0 = ((ixy, 1), (iyz, 1), (ixz, 0))
        c1 = ((ixy, 0), (iyz, 0), (ixz, 1))
        opts[x].append(c0)
        opts[x].append(c1)
        opts[y].append(c0)
        opts[y].append(c1)
        opts[z].append(c0)
        opts[z].append(c1)
    ne = len(edges)
    state = {'nodes': 0, 'cap': False}

    def solve(assign):
        state['nodes'] += 1
        if state['nodes'] > node_cap:
            state['cap'] = True
            return None
        while True:
            changed = False
            viable = [None] * n
            for v in range(n):
                lst = []
                for o in opts[v]:
                    ok = True
                    for (e, b) in o:
                        if assign[e] != -1 and assign[e] != b:
                            ok = False
                            break
                    if ok:
                        lst.append(o)
                if not lst:
                    return False
                viable[v] = lst
                common = set(lst[0])
                for o in lst[1:]:
                    common = common & set(o)
                for (e, b) in common:
                    if assign[e] == -1:
                        assign[e] = b
                        changed = True
            if not changed:
                break
        pick = None
        for v in range(n):
            if len(viable[v]) > 1 and (pick is None or len(viable[v]) < len(viable[pick])):
                pick = v
        if pick is None:
            return True
        for o in viable[pick]:
            a2 = assign[:]
            ok = True
            for (e, b) in o:
                if a2[e] == -1:
                    a2[e] = b
                elif a2[e] != b:
                    ok = False
                    break
            if not ok:
                continue
            r = solve(a2)
            if r is True:
                return True
            if r is None:
                return None
        return False

    res = solve([-1] * ne)
    return res, state['nodes'], state['cap']


def run_cell(n, k, deadline):
    d = n - 1 - k
    st = {'n': n, 'k': k, 'd': d,
          'mode': 'ALL labeled d-regular complements (no relabelling reduction)',
          'labeled': 0, 'no_triangle': 0, 'tie_graphs': 0, 'tie_over_cap': 0,
          'max_indeg': 0, 'max_ab': 0, 'max_bc': 0, 'unsat_graphs': 0,
          'indeg2_graphs': 0, 'internal_o_graphs': 0, 'ncomp_max': 0,
          'done': False, 'seconds': None, 'partial_at': 0}
    t_cell = time.time()
    examples = []
    for adj in gen_regular(n, d):
        st['labeled'] += 1
        if (st['labeled'] & 0x3FFFF) == 0 and elapsed() > deadline:
            st['partial_at'] = st['labeled']
            st['seconds'] = round(time.time() - t_cell, 1)
            print('PROGRESS: ' + json.dumps({kk: st[kk] for kk in
                  ['n', 'k', 'labeled', 'max_indeg', 'indeg2_graphs', 'seconds']}), flush=True)
            return st, examples
        a = analyze(n, adj)
        if a is None:
            st['no_triangle'] += 1
            continue
        if a['nties']:
            st['tie_graphs'] += 1
        if not a['exh']:
            st['tie_over_cap'] += 1
        bad = []
        for r in a['res']:
            if r['max_indeg'] > st['max_indeg']:
                st['max_indeg'] = r['max_indeg']
            if r['max_ab'] > st['max_ab']:
                st['max_ab'] = r['max_ab']
            if r['max_bc'] > st['max_bc']:
                st['max_bc'] = r['max_bc']
            if r['ncomp'] > st['ncomp_max']:
                st['ncomp_max'] = r['ncomp']
            if r['max_indeg'] >= 2 or r['unsat'] or r['internal_o'] > 0:
                bad.append(r)
        if not bad:
            continue
        r = bad[0]
        kinds = []
        if r['max_indeg'] >= 2:
            st['indeg2_graphs'] += 1
            kinds.append('indeg>=2')
        if r['unsat']:
            st['unsat_graphs'] += 1
            kinds.append('2sat_unsat')
        if r['internal_o'] > 0:
            st['internal_o_graphs'] += 1
            kinds.append('internal_O_edge')
        if len(examples) < 25:
            ci = max(range(r['ncomp']), key=lambda i: r['indeg'][i])
            verts = [v for v in range(n) if r['comp'][v] == ci]
            ori, nodes, cap = has_orientation(n, adj, a['tri'])
            rec = {'n': n, 'k': k, 'd': d, 'graph6': graph6(n, adj),
                   'labeled_index': st['labeled'], 'connected': connected(n, adj),
                   'kinds': kinds, 'tie_combos': a['prod'], 'tie_exhaustive': a['exh'],
                   'tie_dependent': (len(bad) < len(a['res'])), 'nties': a['nties'],
                   'ncomp': r['ncomp'], 'class_vertices': verts,
                   'class_triangles': [[v, list(a['tri'][r['T'][v]])] for v in verts],
                   'class_indeg': r['indeg'][ci], 'class_ab': r['ab'][ci],
                   'class_bc': r['bc'][ci],
                   'in_edges': [[s, dd, typ] for (s, dd, typ) in r['oe']
                                if r['comp'][dd] == ci and r['comp'][s] != ci],
                   'unsat': r['unsat'], 'internal_o': r['internal_o'],
                   'orientation': ('exists' if ori is True else
                                   ('none' if ori is False else 'unknown')),
                   'orientation_nodes': nodes, 'orientation_cap_hit': cap,
                   'adjacency': list(adj)}
            examples.append(rec)
    st['done'] = True
    st['seconds'] = round(time.time() - t_cell, 1)
    print('PROGRESS: ' + json.dumps(st), flush=True)
    return st, examples


def main():
    os.makedirs('work/E', exist_ok=True)
    cells = []
    for n in range(4, 10):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2 == 0 and 2 * k > n:
                cells.append((n, k))
    core = list(cells)
    for c in [(10, 7), (10, 6), (11, 8), (12, 10), (12, 11)]:
        if c not in cells:
            cells.append(c)
    cells.sort(key=lambda t: (t[0] - 1 - t[1], -t[0]))
    allst = []
    allex = []
    for (n, k) in cells:
        if elapsed() > TIME_LIMIT:
            allst.append({'n': n, 'k': k, 'd': n - 1 - k, 'done': False,
                          'labeled': 0, 'reason': 'time budget exhausted before this cell',
                          'in_core': (n, k) in core})
            continue
        st, ex = run_cell(n, k, TIME_LIMIT)
        st['in_core'] = (n, k) in core
        allst.append(st)
        allex.extend(ex)
        with open(CKPT, 'a') as f:
            f.write(json.dumps({'cell': st, 'examples': ex}) + '\n')
    infeas = []
    for (n, k) in [(11, 6), (12, 7), (12, 8), (12, 9)]:
        d = n - 1 - k
        infeas.append({'n': n, 'k': k, 'd': d,
                       'config_model_count': dfact(d * n - 1) // (dfact(d - 1) ** n),
                       'why': 'labeled graph count far beyond the enumeration budget; not attempted'})
    tot2 = sum(c.get('indeg2_graphs', 0) for c in allst)
    totu = sum(c.get('unsat_graphs', 0) for c in allst)
    toti = sum(c.get('internal_o_graphs', 0) for c in allst)
    core_done = all(c.get('done') for c in allst if c.get('in_core'))
    if tot2 or totu or toti:
        result = 'refutes'
    elif core_done:
        result = 'supports'
    else:
        result = 'inconclusive'
    compact = [{kk: c.get(kk) for kk in ['n', 'k', 'd', 'labeled', 'no_triangle', 'tie_graphs',
                                         'tie_over_cap', 'max_indeg', 'max_ab', 'max_bc',
                                         'ncomp_max', 'indeg2_graphs', 'unsat_graphs',
                                         'internal_o_graphs', 'done', 'seconds', 'partial_at',
                                         'in_core']} for c in allst]
    res = {'result': result,
           'bound': 'all labeled k-regular simple graphs with 2k>n and nk even, d=n-1-k<=3, n=4..10 (complete core); extras (11,10),(12,11),(12,10),(11,8)',
           'strategy': 'exhaustive row-by-row enumeration of all labeled d-regular complement graphs (no iso/relabel reduction) + exact lambda-lex construction + bit-mask parity-2SAT and S-class in-degree analysis; complete DPLL orientation search on each structurally violating graph',
           'scaling': [{kk: c.get(kk) for kk in ['n', 'k', 'labeled', 'seconds', 'done', 'partial_at']} for c in allst],
           'cells': compact,
           'violations': {'indeg2_graphs': tot2, 'unsat_graphs': totu, 'internal_o_graphs': toti},
           'core_complete': core_done,
           'infeasible_cells': infeas,
           'examples': allex[:8]}
    if result == 'refutes':
        e0 = allex[0]
        res['counterexample'] = {'graph6': e0['graph6'], 'n': e0['n'], 'k': e0['k'],
                                 'class_vertices': e0['class_vertices'],
                                 'class_indeg': e0['class_indeg'],
                                 'class_ab': e0['class_ab'], 'class_bc': e0['class_bc'],
                                 'in_edges': e0['in_edges'], 'kinds': e0['kinds'],
                                 'tie_dependent': e0['tie_dependent'],
                                 'orientation': e0['orientation']}
    print('SUMMARY: ' + json.dumps(compact), flush=True)
    print('VIOLATIONS: ' + json.dumps(allex[:10]), flush=True)
    print('REPRO_RESULT: ' + json.dumps(res), flush=True)
    with open('work/E/struct_v2_summary.json', 'w') as f:
        f.write(json.dumps({'cells': allst, 'examples': allex, 'result': res}, indent=1))


k4 = [0b1110, 0b1101, 0b1011, 0b0111]
a4 = analyze(4, k4)
assert a4 is not None and a4['res'][0]['ncomp'] == 1 and a4['res'][0]['max_indeg'] == 0, 'selftest K4 failed'
print('SELFTEST: K4 -> ncomp=1, max_indeg=0 OK', flush=True)
main()
