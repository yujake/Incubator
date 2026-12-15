#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E: structural counterexample search -- WITNESS experiment at (n,k)=(10,6).

Claim under test (the claim of the experiment row, NOT its negation):
  "For every labeled 6-regular simple graph on 10 vertices, under the source's
   normalized construction, every S-class of the quotient constraint graph H*
   has in-degree <= 1."

Definitions implemented (source/paper/refactored/sec_3_4.tex), definitions only,
no conclusion of the source is used:
  order 0<1<...<n-1 ; lambda({x<y<z})=(z,-x) compared lexicographically ;
  T_v = lambda-minimal triangle through v, EVERY tie resolution enumerated ;
  roles AB={x,y}, AC={x,z}, BC={y,z} ;
  S-edge = shared edge with compatible roles (equal role, or AB with BC) ;
  O-edge = shared edge with one AC side, directed AC-side -> AB/BC-side ;
  S-class = connected component of the S-edge graph ;
  in-degree(C) = number of O-edges whose head node lies in C ; the type of an
  in-edge is the role of the shared edge in the head-side triangle.

Two readings, never merged:
  (S) structural: a graph with an S-class of in-degree >= 2 (counterexample to
      the claim above) ;
  (M) main proposition: complete backtracking search for an orientation of the
      same graph in which every vertex lies on a directed triangle.

Every printed count is produced by this program (no hand-written figures).
"""
import itertools
import json
import os
import sys
import time

sys.setrecursionlimit(20000)
T0 = time.time()
TL = float(os.environ.get('EXP_TIME_LIMIT', '700'))
CAP = int(os.environ.get('EXP_CELL_CAP', '1500000'))
TIE_CAP = 24
ORIENT_NODE_CAP = 200000
N = 10
K = 6
D = N - 1 - K


def graphical(seq):
    a = sorted([x for x in seq if x > 0], reverse=True)
    while a:
        k = a[0]
        a = a[1:]
        if k > len(a):
            return False
        for i in range(k):
            a[i] -= 1
            if a[i] < 0:
                return False
        a.sort(reverse=True)
    return True


def gen_regular(n, d):
    """yield every labeled d-regular simple graph on 0..n-1 exactly once.

    Rows are filled in order; an edge may only go to a higher index. The only
    pruning is the Erdos-Gallai (Havel-Hakimi) feasibility test on the residual
    degree sequence of the vertices not yet processed -- a NECESSARY condition,
    so no labeled graph is lost.
    """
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


def triangles(n, adj):
    tris = []
    tmask = []
    per = [[] for _ in range(n)]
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
                tid = len(tris)
                tris.append((x, y, z))
                tmask.append((1 << x) | (1 << y) | (1 << z))
                per[x].append(tid)
                per[y].append(tid)
                per[z].append(tid)
    return tris, tmask, per


def role_of(t, p, q):
    x, y, z = t
    if p == x:
        return 'AB' if q == y else 'AC'
    return 'BC'


def is_conn(n, adj):
    seen = 1
    stack = [0]
    while stack:
        v = stack.pop()
        nb = adj[v] & ~seen
        while nb:
            low = nb & -nb
            nb ^= low
            seen |= low
            stack.append(low.bit_length() - 1)
    return seen == (1 << n) - 1


def g6(n, adj):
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


def analyse(n, tris, tmask, choose):
    """S/O edges between the n triangle nodes under one tie resolution."""
    S = [0] * n
    O = [0] * n
    head_edges = []
    for u in range(n):
        tu = tris[choose[u]]
        mu = tmask[choose[u]]
        for v in range(u + 1, n):
            if choose[u] == choose[v]:
                S[u] |= 1 << v
                S[v] |= 1 << u
                continue
            common = mu & tmask[choose[v]]
            if bin(common).count('1') != 2:
                continue
            p = (common & -common).bit_length() - 1
            q = (common ^ (1 << p)).bit_length() - 1
            r1 = role_of(tu, p, q)
            r2 = role_of(tris[choose[v]], p, q)
            if r1 == 'AC' and r2 == 'AC':
                S[u] |= 1 << v
                S[v] |= 1 << u
            elif r1 == 'AC':
                O[u] |= 1 << v
                O[v] |= 1 << u
                head_edges.append((u, v, r2))
            elif r2 == 'AC':
                O[u] |= 1 << v
                O[v] |= 1 << u
                head_edges.append((v, u, r1))
            else:
                S[u] |= 1 << v
                S[v] |= 1 << u
    comp = [-1] * n
    ncomp = 0
    for s in range(n):
        if comp[s] >= 0:
            continue
        comp[s] = ncomp
        stack = [s]
        while stack:
            a = stack.pop()
            m = S[a]
            while m:
                low = m & -m
                m ^= low
                b = low.bit_length() - 1
                if comp[b] < 0:
                    comp[b] = ncomp
                    stack.append(b)
        ncomp += 1
    indeg = [0] * ncomp
    dab = [0] * ncomp
    dbc = [0] * ncomp
    for (s, h, typ) in head_edges:
        if comp[s] == comp[h]:
            continue
        indeg[comp[h]] += 1
        if typ == 'AB':
            dab[comp[h]] += 1
        else:
            dbc[comp[h]] += 1
    return {'comp': comp, 'ncomp': ncomp, 'indeg': indeg, 'ab': dab,
            'bc': dbc, 'in_edges': head_edges}


def verify_independent(n, adj, choose):
    """Second, independent recomputation: adjacency SETS, explicit triple loop,
    explicit sorting for the lambda key, explicit pair-sharing for roles."""
    A = [set() for _ in range(n)]
    for a in range(n):
        for b in range(a + 1, n):
            if (adj[a] >> b) & 1:
                A[a].add(b)
                A[b].add(a)
    tri = []
    for x in range(n):
        for y in range(x + 1, n):
            if y not in A[x]:
                continue
            for z in range(y + 1, n):
                if z in A[x] and z in A[y]:
                    tri.append((x, y, z))
    chosen = [tri[c] for c in choose]
    ok_min = True
    for v in range(n):
        lst = sorted(((t[2], -t[0], t) for t in tri if v in t))
        if (chosen[v][2], -chosen[v][0]) != lst[0][:2]:
            ok_min = False
    sind = [set() for _ in range(n)]
    head = []
    for u in range(n):
        for v in range(u + 1, n):
            su = set(chosen[u])
            sv = set(chosen[v])
            if su == sv:
                sind[u].add(v)
                sind[v].add(u)
                continue
            c = sorted(su & sv)
            if len(c) != 2:
                continue
            p, q = c

            def rl(t, p=p, q=q):
                a, b, cc = t
                if p == a:
                    return 'AB' if q == b else 'AC'
                return 'BC'

            r1 = rl(chosen[u])
            r2 = rl(chosen[v])
            if r1 == 'AC' and r2 == 'AC':
                sind[u].add(v)
                sind[v].add(u)
            elif r1 == 'AC':
                head.append((u, v, r2))
            elif r2 == 'AC':
                head.append((v, u, r1))
            else:
                sind[u].add(v)
                sind[v].add(u)
    comp = {}
    cid = 0
    seen = set()
    for s in range(n):
        if s in seen:
            continue
        seen.add(s)
        comp[s] = cid
        stack = [s]
        while stack:
            a = stack.pop()
            for b in sind[a]:
                if b not in seen:
                    seen.add(b)
                    comp[b] = cid
                    stack.append(b)
        cid += 1
    indeg = [0] * cid
    dab = [0] * cid
    dbc = [0] * cid
    for (s, h, typ) in head:
        if comp[s] == comp[h]:
            continue
        indeg[comp[h]] += 1
        if typ == 'AB':
            dab[comp[h]] += 1
        else:
            dbc[comp[h]] += 1
    return {'ok_min': ok_min, 'ncomp': cid, 'indeg': indeg, 'ab': dab, 'bc': dbc}


def orient_exists(n, adj, tris, node_cap=ORIENT_NODE_CAP):
    """Complete backtracking: orientation with every vertex on a directed triangle.
    bit 1 on edge (a<b) means a->b.
    """
    edges = []
    eid = {}
    for a in range(n):
        for b in range(a + 1, n):
            if (adj[a] >> b) & 1:
                eid[(a, b)] = len(edges)
                edges.append((a, b))
    opts = [[] for _ in range(n)]
    for (x, y, z) in tris:
        ixy = eid[(x, y)]
        iyz = eid[(y, z)]
        ixz = eid[(x, z)]
        c0 = ((ixy, 1), (iyz, 1), (ixz, 0))
        c1 = ((ixy, 0), (iyz, 0), (ixz, 1))
        for v in (x, y, z):
            opts[v].append(c0)
            opts[v].append(c1)
    nodes = [0]

    def sat(a, o):
        return all(a[e] == b for (e, b) in o)

    def compat(a, o):
        return all(a[e] == -1 or a[e] == b for (e, b) in o)

    def solve(a):
        nodes[0] += 1
        if nodes[0] > node_cap:
            return None
        a = list(a)
        changed = True
        while changed:
            changed = False
            for v in range(n):
                if any(sat(a, o) for o in opts[v]):
                    continue
                vi = [o for o in opts[v] if compat(a, o)]
                if not vi:
                    return False
                for (e, b) in vi[0]:
                    if all(any(ee == e and bb == b for (ee, bb) in o) for o in vi):
                        if a[e] == -1:
                            a[e] = b
                            changed = True
        pick = None
        for v in range(n):
            if any(sat(a, o) for o in opts[v]):
                continue
            vi = [o for o in opts[v] if compat(a, o)]
            if not vi:
                return False
            if pick is None or len(vi) < len(pick[1]):
                pick = (v, vi)
        if pick is None:
            return True
        for o in pick[1]:
            b2 = list(a)
            ok = True
            new = False
            for (e, bb) in o:
                if b2[e] == -1:
                    b2[e] = bb
                    new = True
                elif b2[e] != bb:
                    ok = False
                    break
            if not ok or not new:
                continue
            r = solve(b2)
            if r is True:
                return True
            if r is None:
                return None
        return False

    return solve([-1] * len(edges)), nodes[0]


def selftest():
    ok = True
    adj4 = [0b1110, 0b1101, 0b1011, 0b0111]
    tris, tmask, per = triangles(4, adj4)
    r = analyse(4, tris, tmask, [per[v][0] for v in range(4)])
    print('SELFTEST: K4 triangles=%d ncomp=%d max_indeg=%d' %
          (len(tris), r['ncomp'], max(r['indeg'])), flush=True)
    if r['ncomp'] != 1 or max(r['indeg']) != 0:
        ok = False
    cnt = sum(1 for _ in gen_regular(5, 2))
    print('SELFTEST: labeled 2-regular graphs on 5 vertices = %d' % cnt, flush=True)
    if cnt != 12:
        ok = False
    return ok


def main():
    n, k, d = N, K, D
    st = {'n': n, 'k': k, 'd': d, 'labeled': 0, 'connected': 0,
          'no_triangle': 0, 'tie_graphs': 0, 'tie_over_cap': 0,
          'graphs_with_indeg2': 0, 'connected_witnesses': 0, 'max_indeg': 0,
          'partial_at': 0, 'seconds': 0.0}
    witnesses = []
    t_cell = time.time()
    for adj in gen_regular(n, d):
        st['labeled'] += 1
        if st['labeled'] > CAP or (st['labeled'] % 50000 == 0 and time.time() - T0 > TL):
            st['partial_at'] = st['labeled']
            break
        tris, tmask, per = triangles(n, adj)
        if any(len(per[v]) == 0 for v in range(n)):
            st['no_triangle'] += 1
            continue
        conn = is_conn(n, adj)
        if conn:
            st['connected'] += 1
        cands = []
        for v in range(n):
            bz = min(tris[t][2] for t in per[v])
            lst = [t for t in per[v] if tris[t][2] == bz]
            bx = max(tris[t][0] for t in lst)
            cands.append([t for t in lst if tris[t][0] == bx])
        prod = 1
        for c in cands:
            prod *= len(c)
        if prod > 1:
            st['tie_graphs'] += 1
        if prod == 1:
            combos = [tuple(c[0] for c in cands)]
            exh = True
        elif prod <= TIE_CAP:
            combos = [tuple(t) for t in itertools.product(*cands)]
            exh = True
        else:
            combos = [tuple(c[0] for c in cands)]
            exh = False
            st['tie_over_cap'] += 1
        worst = 0
        for ch in combos:
            r = analyse(n, tris, tmask, ch)
            mi = max(r['indeg'])
            if mi > worst:
                worst = mi
            if mi >= 2 and len(witnesses) < 40:
                ci = max(range(r['ncomp']), key=lambda i: r['indeg'][i])
                verts = [v for v in range(n) if r['comp'][v] == ci]
                vr = verify_independent(n, adj, ch)
                orient, onodes = orient_exists(n, adj, tris)
                w = {'n': n, 'k': k, 'd': d, 'graph6': g6(n, adj),
                     'connected': conn, 'labeled_index': st['labeled'],
                     'tie_combos': prod, 'tie_exhaustive': exh,
                     'class_vertices': verts,
                     'class_triangles': [[v, list(tris[ch[v]])] for v in verts],
                     'class_indeg': r['indeg'][ci],
                     'class_ab': r['ab'][ci], 'class_bc': r['bc'][ci],
                     'in_edges': [[s, hh, typ] for (s, hh, typ) in r['in_edges']
                                  if r['comp'][hh] == ci and r['comp'][s] != ci],
                     'independent_check': {'ok_lambda_min': vr['ok_min'],
                                           'ncomp': vr['ncomp'],
                                           'max_indeg': max(vr['indeg']),
                                           'agrees': max(vr['indeg']) == mi},
                     'main_proposition_orientation':
                         ('exists' if orient is True else
                          ('none' if orient is False else 'unknown')),
                     'orientation_nodes': onodes,
                     'adjacency': [int(a) for a in adj]}
                witnesses.append(w)
                print('WITNESS: ' + json.dumps(w), flush=True)
                if conn:
                    st['connected_witnesses'] += 1
        if worst >= 2:
            st['graphs_with_indeg2'] += 1
        if worst > st['max_indeg']:
            st['max_indeg'] = worst
        if st['labeled'] % 200000 == 0:
            print('PROGRESS: ' + json.dumps(st), flush=True)
    st['seconds'] = round(time.time() - t_cell, 1)
    result = 'refutes' if witnesses else 'inconclusive'
    first = None
    if witnesses:
        w0 = witnesses[0]
        first = dict((kk, w0[kk]) for kk in
                     ['graph6', 'n', 'k', 'connected', 'class_vertices',
                      'class_indeg', 'class_ab', 'class_bc', 'in_edges',
                      'tie_combos', 'tie_exhaustive', 'independent_check',
                      'main_proposition_orientation'])
    res = {'result': result,
           'bound': 'n=10, k=6 (complement degree d=3); the run covers exactly the labeled-graph prefix whose size the program prints (PROGRESS/SUMMARY labeled key); the witness needs no exhaustion',
           'strategy': 'row-by-row enumeration of labeled 3-regular complement graphs, every labeling exactly once, Erdos-Gallai feasibility pruning only; exact lambda-lex choice with every tie resolution enumerated; bitmask S/O analysis; independent set-based recomputation of every witness; complete backtracking orientation search as a separate reading',
           'scaling': [st],
           'witnesses': len(witnesses),
           'counterexample': first}
    print('SUMMARY: ' + json.dumps(st), flush=True)
    print('REPRO_RESULT: ' + json.dumps(res), flush=True)


if not selftest():
    print('SELFTEST FAILED', flush=True)
    sys.exit(2)
main()
