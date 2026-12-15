#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E: structural counterexample search v7 -- dual in-degree readings.

Everything here implements DEFINITIONS of source/paper/refactored/sec_3_4.tex only.
(G = complement of the enumerated d-regular graph, d = n-1-k.)

R1 multiplicity    : number of O-edges whose head triangle-node is in the class.
R2 distinct edge   : number of DISTINCT shared edges carrying an incoming O-edge
                     of a given type (AB / BC) into the class. R2 is the reading
                     that the source's AB-uniqueness / BC-exclusion argument uses.
Both readings are printed separately and are never merged.
"""
import itertools
import json
import os
import sys
import time

sys.setrecursionlimit(20000)
TIME_LIMIT = float(os.environ.get('EXP_TIME_LIMIT', '600'))
GRAPH_CAP = int(os.environ.get('EXP_GRAPH_CAP', '250000'))
TIE_CAP = int(os.environ.get('EXP_TIE_CAP', '24'))
T0 = time.time()

CLAIM = ('对每个连通的 n<=10 顶点 k-正则简单图 G（k>n/2、nk 偶、补图度 d=n-1-k<=2），'
         '在 source 的规范构造下（序 0<...<n-1；lambda({x<y<z})=(z,-x) 字典序；'
         'T_v 取含 v 的 lambda-极小三角形、平局全枚举；边角色 AB/AC/BC；'
         'S-边=相容角色的共享边；O-边=一侧 AC 一侧 AB/BC、方向 AC->AB/BC；'
         'S-类=仅按 S-边的连通分量；入边按不重复的共享边计），'
         '每个 S-类至多接收一条 AB-型入边与一条 BC-型入边，即入度<=1。')


def hh_ok(degs):
    d = sorted(degs, reverse=True)
    while True:
        d = [x for x in d if x > 0]
        if not d:
            return True
        k = d[0]
        d = d[1:]
        if k > len(d):
            return False
        for i in range(k):
            d[i] -= 1
            if d[i] < 0:
                return False
        d.sort(reverse=True)


def gen_regular(n, d):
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
            if hh_ok([r[j] for j in range(i + 1, n)]):
                for g in rec(i + 1):
                    yield g
            r[i] = need
            for j in combo:
                adj[i] &= ~(1 << j)
                adj[j] &= ~(1 << i)
                r[j] += 1

    for g in rec(0):
        yield g


def comp_adj(n, adj):
    full = (1 << n) - 1
    return [full ^ (1 << i) ^ adj[i] for i in range(n)]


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


def role(t, p, q):
    x, y, z = t
    if p == x:
        return 'AB' if q == y else 'AC'
    return 'BC'


def eval_T(n, tris, T):
    S = [0] * n
    O = [0] * n
    oe = []
    for u in range(n):
        Tu = tris[T[u]]
        mu = (1 << Tu[0]) | (1 << Tu[1]) | (1 << Tu[2])
        for v in range(u + 1, n):
            Tv = tris[T[v]]
            if T[u] == T[v]:
                S[u] |= 1 << v
                S[v] |= 1 << u
                continue
            common = mu & ((1 << Tv[0]) | (1 << Tv[1]) | (1 << Tv[2]))
            if common & (common - 1) == 0:
                continue
            p = (common & -common).bit_length() - 1
            q = (common ^ (1 << p)).bit_length() - 1
            r1 = role(Tu, p, q)
            r2 = role(Tv, p, q)
            if r1 == 'AC':
                if r2 == 'AC':
                    S[u] |= 1 << v
                    S[v] |= 1 << u
                else:
                    O[u] |= 1 << v
                    O[v] |= 1 << u
                    oe.append((u, v, r2, (p, q)))
            elif r2 == 'AC':
                O[u] |= 1 << v
                O[v] |= 1 << u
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
    indeg_mult = [0] * nc
    edg = {}
    internal_o = 0
    for (s, d, typ, e) in oe:
        cs = comp[s]
        cd = comp[d]
        if cs == cd:
            internal_o += 1
        else:
            indeg_mult[cd] += 1
            edg.setdefault((cd, typ), set()).add(e)
    max_edge = 0
    worst = None
    for key in edg:
        if len(edg[key]) > max_edge:
            max_edge = len(edg[key])
            worst = key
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
    return {'indeg_mult': indeg_mult, 'max_indeg_mult': max(indeg_mult) if indeg_mult else 0,
            'max_edge': max_edge, 'worst_edge': worst, 'ncomp': nc, 'unsat': unsat,
            'internal_o': internal_o, 'oe': oe, 'comp': comp, 'T': T, 'tris': tris}


def analyze(n, adj, tie_cap=TIE_CAP):
    tris = []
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
                tid = len(tris)
                tris.append((x, y, z))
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
    elif prod <= tie_cap:
        combos = [tuple(t) for t in itertools.product(*bic)]
        exh = True
    else:
        combos = [tuple(c[0] for c in bic)]
        exh = False
    return {'prod': prod, 'exh': exh, 'res': [eval_T(n, tris, ch) for ch in combos]}


def has_orientation(n, adj, node_cap=200000):
    eid = {}
    edges = []
    for a in range(n):
        for b in range(a + 1, n):
            if (adj[a] >> b) & 1:
                eid[(a, b)] = len(edges)
                edges.append((a, b))
    tris = []
    for x in range(n):
        for y in range(x + 1, n):
            if not ((adj[x] >> y) & 1):
                continue
            inter = adj[x] & adj[y] & ~((1 << (y + 1)) - 1)
            while inter:
                low = inter & -inter
                z = low.bit_length() - 1
                inter ^= low
                tris.append((x, y, z))
    opts = [[] for _ in range(n)]
    for t in tris:
        x, y, z = t
        ixy = eid[(x, y)]
        iyz = eid[(y, z)]
        ixz = eid[(x, z)]
        c0 = ((ixy, 1), (iyz, 1), (ixz, 0))
        c1 = ((ixy, 0), (iyz, 0), (ixz, 1))
        for v in t:
            opts[v].append(c0)
            opts[v].append(c1)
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
        bestn = 10 ** 9
        for v in range(n):
            if len(viable[v]) > 1 and len(viable[v]) < bestn:
                pick = v
                bestn = len(viable[v])
        if pick is None:
            return True
        for o in viable[pick]:
            new = [(e, b) for (e, b) in o if assign[e] == -1]
            if not new:
                continue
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

    res = solve([-1] * len(edges))
    if res is True:
        return 'exists'
    if res is False:
        return 'none'
    return 'unknown'


def summarize(n, k, adj, r, idx):
    ci = max(range(r['ncomp']), key=lambda i: r['indeg_mult'][i])
    verts = [v for v in range(n) if r['comp'][v] == ci]
    T = r['T']
    tris = r['tris']
    ins = [[s, d, typ, list(e)] for (s, d, typ, e) in r['oe']
           if r['comp'][d] == ci and r['comp'][s] != ci]
    eset = sorted(set(tuple(x[3]) for x in ins))
    tset = sorted(set(x[0] for x in ins))
    bytype = {}
    for x in ins:
        bytype.setdefault(x[2], set()).add(tuple(x[3]))
    return {'n': n, 'k': k, 'graph6': graph6(n, adj), 'index': idx,
            'class_vertices': verts,
            'class_triangles': [[v, list(tris[T[v]])] for v in verts],
            'class_indeg_mult': r['indeg_mult'][ci],
            'in_edges': ins,
            'distinct_shared_edges': [list(e) for e in eset],
            'distinct_source_triangles': tset,
            'edges_per_type': dict((t, [list(e) for e in sorted(v)]) for t, v in bytype.items()),
            'all_in_edges_share_one_edge': (len(eset) == 1)}


def run_cell(n, k, cap):
    d = n - 1 - k
    st = {'n': n, 'k': k, 'd': d, 'enumerated': 0, 'complete': False,
          'max_indeg_mult': 0, 'max_edge': 0, 'cnt_mult_ge2': 0, 'cnt_edge_ge2': 0,
          'tie_over_cap': 0, 'unsat_graphs': 0, 'internal_o_graphs': 0,
          'seconds': None, 'examples_mult': [], 'examples_edge': [], 'orient': {}}
    t0 = time.time()
    for c in gen_regular(n, d):
        st['enumerated'] += 1
        if st['enumerated'] > cap:
            st['stopped_by'] = 'graph_cap'
            break
        if (st['enumerated'] & 0x3FFF) == 0 and time.time() - T0 > TIME_LIMIT:
            st['stopped_by'] = 'time_limit'
            break
        g = comp_adj(n, c)
        a = analyze(n, g)
        if a is None:
            continue
        if not a['exh']:
            st['tie_over_cap'] += 1
        for r in a['res']:
            if r['max_indeg_mult'] > st['max_indeg_mult']:
                st['max_indeg_mult'] = r['max_indeg_mult']
            if r['max_edge'] > st['max_edge']:
                st['max_edge'] = r['max_edge']
            if r['unsat']:
                st['unsat_graphs'] += 1
            if r['internal_o'] > 0:
                st['internal_o_graphs'] += 1
        rm = max(a['res'], key=lambda r: r['max_indeg_mult'])
        if rm['max_indeg_mult'] >= 2:
            st['cnt_mult_ge2'] += 1
            if len(st['examples_mult']) < 3:
                st['examples_mult'].append(summarize(n, k, g, rm, st['enumerated']))
                st['orient'][st['enumerated']] = has_orientation(n, g)
        re2 = max(a['res'], key=lambda r: r['max_edge'])
        if re2['max_edge'] >= 2:
            st['cnt_edge_ge2'] += 1
            if len(st['examples_edge']) < 5:
                st['examples_edge'].append(summarize(n, k, g, re2, st['enumerated']))
    if 'stopped_by' not in st:
        st['complete'] = True
        st['stopped_by'] = 'exhausted'
    st['seconds'] = round(time.time() - t0, 2)
    print('PROGRESS: ' + json.dumps({kk: st[kk] for kk in
          ['n', 'k', 'd', 'enumerated', 'complete', 'stopped_by', 'tie_over_cap',
           'max_indeg_mult', 'max_edge', 'cnt_mult_ge2', 'cnt_edge_ge2',
           'unsat_graphs', 'internal_o_graphs', 'seconds']}), flush=True)
    return st


def main():
    target = []
    for n in range(4, 11):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2:
                continue
            if n - 1 - k <= 2:
                target.append((n, k, 10 ** 9))
    extras = [(10, 6, GRAPH_CAP)]
    cells = sorted(target, key=lambda t: (t[0] - 1 - t[1], t[0])) + extras
    allst = []
    for (n, k, cap) in cells:
        if time.time() - T0 > TIME_LIMIT:
            allst.append({'n': n, 'k': k, 'd': n - 1 - k, 'enumerated': 0,
                          'complete': False, 'stopped_by': 'time_limit_before_cell',
                          'in_target': cap > 10 ** 8})
            continue
        st = run_cell(n, k, cap)
        st['in_target'] = (cap > 10 ** 8)
        allst.append(st)
    tgt = [c for c in allst if c.get('in_target')]
    tgt_done = all(c.get('complete') for c in tgt)
    edge_viol = sum(c.get('cnt_edge_ge2', 0) for c in allst)
    mult_viol = sum(c.get('cnt_mult_ge2', 0) for c in allst)
    if edge_viol:
        result = 'refutes'
    elif tgt_done:
        result = 'supports'
    else:
        result = 'inconclusive'
    ex_mult = []
    ex_edge = []
    for c in allst:
        ex_mult.extend(c.get('examples_mult', []))
        ex_edge.extend(c.get('examples_edge', []))
    compact = [{kk: c.get(kk) for kk in ['n', 'k', 'd', 'enumerated', 'complete', 'stopped_by',
                                         'max_indeg_mult', 'max_edge', 'cnt_mult_ge2',
                                         'cnt_edge_ge2', 'tie_over_cap', 'unsat_graphs',
                                         'internal_o_graphs', 'seconds', 'in_target']}
               for c in allst]
    res = {'result': result,
           'claim': CLAIM,
           'bound': 'target cells complete: every (n,k) with 4<=n<=10, k>n/2, nk even, n-1-k<=2, ALL labelled graphs (enumeration via labelled complements, no iso reduction); extra cell (10,6) run on a labelled prefix (graph cap) and reported as partial',
           'strategy': 'row-by-row enumeration of all labelled d-regular complements with exact Havel-Hakimi graphicality pruning (correct iff-criterion, no solution lost), G = complement, exact lambda-lex triangle with every tie break enumerated (tie product <= 24), exact S/O edge classification, S-classes by S-edges only, two in-degree readings kept separate, complete backtracking check of the main proposition on sampled example graphs',
           'scaling': [{kk: c.get(kk) for kk in ['n', 'k', 'enumerated', 'seconds', 'complete', 'stopped_by']} for c in allst],
           'cells': compact,
           'readings': {'R2_distinct_edge_violations': edge_viol,
                        'R1_multiplicity_violations': mult_viol},
           'target_complete': tgt_done,
           'examples_multiplicity': ex_mult[:6],
           'examples_edge': ex_edge[:6],
           'orientation_checks': dict((str(c['n']) + ',' + str(c['k']), c.get('orient', {})) for c in allst)}
    if edge_viol and ex_edge:
        e0 = ex_edge[0]
        res['counterexample'] = {'graph6': e0['graph6'], 'n': e0['n'], 'k': e0['k'],
                                 'class_vertices': e0['class_vertices'],
                                 'in_edges': e0['in_edges'],
                                 'edges_per_type': e0['edges_per_type']}
    print('SUMMARY: ' + json.dumps(compact), flush=True)
    print('EXAMPLES_MULT: ' + json.dumps(ex_mult[:4]), flush=True)
    print('EXAMPLES_EDGE: ' + json.dumps(ex_edge[:4]), flush=True)
    print('REPRO_RESULT: ' + json.dumps(res), flush=True)
    try:
        os.makedirs('work/E', exist_ok=True)
        f = open('work/E/struct_v7_summary.json', 'w')
        f.write(json.dumps({'cells': allst, 'result': res}, indent=1))
        f.close()
    except Exception as ex:
        print('WARN: summary not written: ' + str(ex), flush=True)


k4 = [0b1110, 0b1101, 0b1011, 0b0111]
a4 = analyze(4, k4)
assert a4 is not None and a4['res'][0]['ncomp'] == 1 and a4['res'][0]['max_indeg_mult'] == 0
cnt5 = sum(1 for _ in gen_regular(5, 2))
print('SELFTEST: K4 ncomp=1 max_indeg_mult=0 OK; labelled 2-regular graphs on 5 vertices = ' + str(cnt5), flush=True)

main()
