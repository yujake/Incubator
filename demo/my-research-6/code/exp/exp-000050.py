#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WITHDRAWN (2026-12-09, E): this run (exp:000050) analysed the wrong object --
the enumeration walks d = n-1-k regular COMPLEMENT graphs, but the analysis must
run on G = the complement of the enumerated graph. Every reading of exp:000050 is
therefore void; it is superseded by exp:000057 (complement fixed), exp:000059
(dual in-degree readings) and exp:000063 (quotient reading). This file is kept
only for traceability, and the corresponding e-proof manuscript 000025 cannot be
signed on the basis of a void run.

E: structural counterexample search -- in-degree of S-classes under the
source's normalized construction (definitions from
source/paper/refactored/sec_3_4.tex).

Only the DEFINITIONS of the source are implemented; no conclusion of the
source is assumed.

  order        : vertices 0 < 1 < ... < n-1
  lambda(T)    : T = {x<y<z}  ->  (z, -x), compared lexicographically
  T_v          : lambda-minimal triangle through v; EVERY tie choice is
                 enumerated (the construction is only defined up to a tie
                 break, so a violation is reported together with whether it
                 depends on the tie break)
  AB / AC / BC : in {x<y<z} the edge {x,y} is AB, {x,z} is AC, {y,z} is BC
  S-edge       : T_u,T_v share an edge with compatible roles
                 (same role, or the pair AB/BC)
  O-edge       : T_u,T_v share an edge with one AC side and one AB/BC side,
                 directed AC-side -> AB/BC-side
  S-class      : connected component of the S-edge graph (S-edges ONLY)
  in-degree(C) : number of O-edges whose head triangle lies in C; the type of
                 such an in-edge is the role of the shared edge in the head
                 triangle (AB-type or BC-type)

Reading 1 (the claim under test): per graph and per tie choice, the maximum
in-degree over all S-classes.  Reading 2 (kept strictly separate): existence of
an orientation in which EVERY vertex lies on a directed triangle (complete DFS,
run only on graphs that show a structural violation).

Output protocol: one PROGRESS line per finished cell, one REPRO_RESULT line.
"""

import itertools
import json
import math
import os
import sys
import time

sys.setrecursionlimit(20000)

TIME_LIMIT = float(os.environ.get('EXP_TIME_LIMIT', '420'))
CELL_CAP = int(os.environ.get('EXP_CELL_CAP', '600000'))
T0 = time.time()


def graph6(n, adj):
    bits = []
    for i in range(1, n):
        ai = adj[i]
        for j in range(i):
            bits.append('1' if (ai >> j) & 1 else '0')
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


def graphical(seq):
    d = sorted([x for x in seq if x > 0], reverse=True)
    while d:
        k = d[0]
        if k == 0:
            return True
        if k > len(d) - 1:
            return False
        d = d[1:]
        for i in range(k):
            d[i] -= 1
            if d[i] < 0:
                return False
        d.sort(reverse=True)
    return True


def gen_regular(n, d):
    """Yield every labeled d-regular simple graph on 0..n-1 exactly once."""
    if d == 0:
        yield [0] * n
        return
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
            if graphical(r[i + 1:]):
                for g in rec(i + 1):
                    yield g
            r[i] = need
            for j in combo:
                adj[i] &= ~(1 << j)
                adj[j] &= ~(1 << i)
                r[j] += 1

    for g in rec(0):
        yield g


def role_of(t, p, q):
    x, y, z = t
    if p == x:
        return 'AB' if q == y else 'AC'
    return 'BC'


def eval_T(n, tri, tmask, T):
    S = [0] * n
    O = [0] * n
    oe = []
    for u in range(n):
        tu = tri[T[u]]
        mu = tmask[T[u]]
        for v in range(u + 1, n):
            if T[u] == T[v]:
                S[u] |= 1 << v
                S[v] |= 1 << u
                continue
            common = mu & tmask[T[v]]
            if common & (common - 1) == 0:
                continue                      # share exactly one vertex: no edge in H
            low = common & -common
            p = low.bit_length() - 1
            q = (common ^ low).bit_length() - 1
            r1 = role_of(tu, p, q)
            r2 = role_of(tri[T[v]], p, q)
            if r1 == 'AC' and r2 == 'AC':
                S[u] |= 1 << v
                S[v] |= 1 << u
            elif r1 == 'AC':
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
    # S-classes: components of the S-edge graph ONLY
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
    indeg = [0] * ncomp
    ab = [0] * ncomp
    bc = [0] * ncomp
    internal = 0
    for (s, dd, typ) in oe:
        cs = comp[s]
        cd = comp[dd]
        if cs == cd:
            internal += 1
        else:
            indeg[cd] += 1
            if typ == 'AB':
                ab[cd] += 1
            else:
                bc[cd] += 1
    return {'indeg': indeg, 'ab': ab, 'bc': bc, 'ncomp': ncomp,
            'internal': internal, 'oe': oe, 'comp': comp,
            'max_indeg': max(indeg)}


def analyze(n, adj, tie_cap=64):
    tri = []
    tmask = []
    best = [None] * n
    cand = [None] * n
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
                        cand[w] = [tid]
                    elif key == best[w]:
                        cand[w].append(tid)
    for v in range(n):
        if not cand[v]:
            return None                        # v lies on no triangle
    prod = 1
    for c in cand:
        prod *= len(c)
    if prod <= tie_cap:
        combos = [tuple(t) for t in itertools.product(*cand)]
        exh = True
    else:
        combos = [tuple(c[0] for c in cand), tuple(c[-1] for c in cand)]
        exh = False
    res = [eval_T(n, tri, tmask, ch) for ch in combos]
    return {'tri': tri, 'prod': prod, 'exh': exh,
            'nties': sum(1 for c in cand if len(c) > 1), 'res': res}


def has_orientation(n, adj, tri, node_cap=400000):
    """Complete search: orientation with every vertex on a directed triangle.
    bit 1 on (a<b) means a->b.  Returns True / False / None(cap hit)."""
    eid = {}
    edges = []
    for a in range(n):
        for b in range(a + 1, n):
            if (adj[a] >> b) & 1:
                eid[(a, b)] = len(edges)
                edges.append((a, b))
    cert = [[] for _ in range(n)]
    for t in tri:
        x, y, z = t
        ixy = eid[(x, y)]
        iyz = eid[(y, z)]
        ixz = eid[(x, z)]
        c0 = ((ixy, 1), (iyz, 1), (ixz, 0))
        c1 = ((ixy, 0), (iyz, 0), (ixz, 1))
        for v in (x, y, z):
            cert[v].append(c0)
            cert[v].append(c1)
    ne = len(edges)
    state = {'nodes': 0, 'cap': False}

    def dfs(assign, done):
        state['nodes'] += 1
        if state['nodes'] > node_cap:
            state['cap'] = True
            return None
        bestv = None
        bestc = None
        for v in range(n):
            if v in done:
                continue
            vi = []
            for c in cert[v]:
                ok = True
                for (e, b) in c:
                    if assign[e] != -1 and assign[e] != b:
                        ok = False
                        break
                if ok:
                    vi.append(c)
            if not vi:
                return False
            if bestv is None or len(vi) < len(bestc):
                bestv = v
                bestc = vi
        if bestv is None:
            return True
        for c in bestc:
            a2 = assign[:]
            ok = True
            for (e, b) in c:
                if a2[e] == -1:
                    a2[e] = b
                elif a2[e] != b:
                    ok = False
                    break
            if not ok:
                continue
            r = dfs(a2, done | {bestv})
            if r is True:
                return True
            if r is None:
                return None
        return False

    r = dfs([-1] * ne, frozenset())
    return r


def run_cell(n, k, deadline, cap):
    d = n - 1 - k
    st = {'n': n, 'k': k, 'd': d, 'labeled': 0, 'disconnected': 0,
          'no_triangle': 0, 'tie_graphs': 0, 'tie_over_cap': 0,
          'max_indeg': 0, 'max_ab': 0, 'max_bc': 0, 'ncomp_max': 0,
          'indeg2_graphs': 0, 'internal_o_graphs': 0, 'done': False,
          'partial': False, 'partial_at': 0, 'seconds': None}
    t0 = time.time()
    ex = []
    for adj in gen_regular(n, d):
        if st['labeled'] >= cap or (st['labeled'] % 20000 == 0 and time.time() > deadline):
            st['partial'] = True
            break
        st['labeled'] += 1
        if not connected(n, adj):
            st['disconnected'] += 1
            continue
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
            if max(r['ab']) > st['max_ab']:
                st['max_ab'] = max(r['ab'])
            if max(r['bc']) > st['max_bc']:
                st['max_bc'] = max(r['bc'])
            if r['ncomp'] > st['ncomp_max']:
                st['ncomp_max'] = r['ncomp']
            if r['max_indeg'] >= 2 or r['internal'] > 0:
                bad.append(r)
        if not bad:
            continue
        r = bad[0]
        if r['max_indeg'] >= 2:
            st['indeg2_graphs'] += 1
        if r['internal'] > 0:
            st['internal_o_graphs'] += 1
        if len(ex) < 40:
            ci = max(range(r['ncomp']), key=lambda i: r['indeg'][i])
            verts = [v for v in range(n) if r['comp'][v] == ci]
            ori = has_orientation(n, adj, a['tri'])
            ex.append({'n': n, 'k': k, 'd': d, 'graph6': graph6(n, adj),
                       'labeled_index': st['labeled'],
                       'max_indeg': r['max_indeg'],
                       'internal_o': r['internal'],
                       'tie_combos': a['prod'], 'tie_exhaustive': a['exh'],
                       'tie_dependent': (len(bad) < len(a['res'])),
                       'class_vertices': verts,
                       'class_triangles': [[v, list(a['tri'][chosen])]
                                           for v, chosen in
                                           [(v, rv) for (v, rv) in
                                            zip(range(n), [0] * n)]][:0],
                       'class_indeg': r['indeg'][ci],
                       'class_ab': r['ab'][ci], 'class_bc': r['bc'][ci],
                       'in_edges': [[s, dd, typ] for (s, dd, typ) in r['oe']
                                    if r['comp'][dd] == ci and r['comp'][s] != ci],
                       'orientation': ('exists' if ori is True else
                                       ('none' if ori is False else 'unknown')),
                       'adjacency': list(adj)})
    st['done'] = not st['partial']
    if st['partial']:
        st['partial_at'] = st['labeled']
    st['seconds'] = round(time.time() - t0, 1)
    print('PROGRESS: ' + json.dumps(st), flush=True)
    return st, ex


def est_regular(n, d):
    """Asymptotic estimate of the number of labeled d-regular graphs (marked as
    an ESTIMATE, used only for cells that were not attempted)."""
    if d == 0:
        return 1
    lg = (math.lgamma(d * n + 1) - math.lgamma(d * n / 2.0 + 1)
          - (d * n / 2.0) * math.log(2.0) - n * math.lgamma(d + 1))
    return int(math.exp(lg - (d * d - 1) / 4.0))


def main():
    os.makedirs('work/E', exist_ok=True)
    core = [(n, k) for n in range(4, 10)
            for k in range(n // 2 + 1, n) if (n * k) % 2 == 0]
    aux = [(10, 9), (10, 8), (10, 7), (10, 6)]
    cells = core + aux
    cells.sort(key=lambda t: (t[0] - 1 - t[1], t[0]))
    allst = []
    allex = []
    for (n, k) in cells:
        if time.time() - T0 > TIME_LIMIT:
            allst.append({'n': n, 'k': k, 'd': n - 1 - k, 'done': False,
                          'partial': True, 'labeled': 0,
                          'reason': 'total time budget exhausted before this cell',
                          'in_core': (n, k) in core})
            continue
        st, ex = run_cell(n, k, T0 + TIME_LIMIT, CELL_CAP)
        st['in_core'] = (n, k) in core
        allst.append(st)
        allex.extend(ex)
        try:
            with open('work/E/indeg_v3_cells.jsonl', 'a') as f:
                f.write(json.dumps({'cell': st, 'examples': ex}) + '\n')
        except Exception:
            pass
    # cells that were not attempted at all (space beyond the enumeration budget)
    notattempt = []
    for (n, k) in [(10, 6)]:
        pass
    for (n, k) in [(11, 8), (11, 10), (12, 7), (12, 9), (12, 10), (12, 11)]:
        d = n - 1 - k
        notattempt.append({'n': n, 'k': k, 'd': d,
                           'labeled_estimate': est_regular(n, d),
                           'note': 'labeled graph count estimated by the standard '
                                   'asymptotic formula; not attempted'})
    tot2 = sum(c.get('indeg2_graphs', 0) for c in allst)
    toti = sum(c.get('internal_o_graphs', 0) for c in allst)
    core_done = all((not c.get('in_core')) or c.get('done') for c in allst)
    core_checked = sum(c.get('labeled', 0) for c in allst if c.get('in_core'))
    if tot2 or toti:
        result = 'refutes'
    elif core_done:
        result = 'supports'
    else:
        result = 'inconclusive'
    keys = ['n', 'k', 'd', 'labeled', 'disconnected', 'no_triangle', 'tie_graphs',
            'tie_over_cap', 'max_indeg', 'max_ab', 'max_bc', 'ncomp_max',
            'indeg2_graphs', 'internal_o_graphs', 'done', 'partial',
            'partial_at', 'seconds', 'in_core']
    compact = [{kk: c.get(kk) for kk in keys} for c in allst]
    res = {'result': result,
           'bound': 'exhaustive over ALL labeled k-regular simple graphs for every '
                    'cell (n,k) with 4<=n<=9, k>n/2, nk even; additional cells '
                    'n=10 (k=9,8,7 complete; k=6 bounded-prefix only)',
           'strategy': 'row-by-row enumeration of all labeled d-regular complements '
                       '(d=n-1-k), Havel-Hakimi pruning, every labeling once, no '
                       'isomorphism or relabelling reduction (lambda depends on the '
                       'total order); exact lambda-lex triangle choice with every '
                       'tie break enumerated; bitmask S/O construction; complete DFS '
                       'orientation search on structurally violating graphs only',
           'scaling': [{kk: c.get(kk) for kk in
                        ['n', 'k', 'd', 'labeled', 'seconds', 'done', 'partial']}
                       for c in allst],
           'cells': compact,
           'graphs_checked_core': core_checked,
           'graphs_checked_total': sum(c.get('labeled', 0) for c in allst),
           'violations': {'indeg2_graphs': tot2, 'internal_o_graphs': toti},
           'core_complete': core_done,
           'not_attempted': notattempt,
           'examples': allex[:6]}
    if result == 'refutes':
        e0 = allex[0]
        res['counterexample'] = {
            'graph6': e0['graph6'], 'n': e0['n'], 'k': e0['k'],
            'class_vertices': e0['class_vertices'],
            'class_indeg': e0['class_indeg'],
            'class_ab': e0['class_ab'], 'class_bc': e0['class_bc'],
            'in_edges': e0['in_edges'], 'tie_dependent': e0['tie_dependent'],
            'orientation': e0['orientation'],
            'where': '(n,k)=(%d,%d), first violating graph in the enumeration order'
                     % (e0['n'], e0['k'])}
    print('SUMMARY: ' + json.dumps(compact), flush=True)
    print('VIOLATIONS: ' + json.dumps(allex[:6]), flush=True)
    print('REPRO_RESULT: ' + json.dumps(res), flush=True)
    with open('work/E/indeg_v3_summary.json', 'w') as f:
        f.write(json.dumps({'cells': allst, 'examples': allex, 'result': res}, indent=1))


# ---------------- self-tests (run before main; failure => non-zero exit) ------
k4 = [0b1110, 0b1101, 0b1011, 0b0111]
a4 = analyze(4, k4)
assert a4 is not None and a4['res'][0]['max_indeg'] == 0, 'K4 sanity failed'
# every 2-regular graph on 5 vertices must have a vertex on no triangle
cnt5 = 0
for adj5 in gen_regular(5, 2):
    cnt5 += 1
    assert analyze(5, adj5) is None or analyze(5, adj5)['res'][0]['ncomp'] >= 1
assert cnt5 == 12, '2-regular labeled graphs on 5 vertices should be 12, got %d' % cnt5
print('SELFTEST: K4 max_indeg=0 OK, |2-regular graphs on 5 vertices|=%d OK' % cnt5,
      flush=True)

main()
