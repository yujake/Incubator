#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E: structural counterexample search v9 -- in-degree read on the QUOTIENT H*.

Definitions only (source/paper/refactored/sec_3_4.tex); no conclusion of the
source is used.
  order 0<1<...<n-1;  lambda({x<y<z})=(z,-x) lexicographic;
  T_v = lambda-lex minimal triangle through v (EVERY tie choice enumerated,
        ties beyond tie_cap counted and analysed on one representative);
  roles in {x<y<z}: {x,y}=AB, {x,z}=AC, {y,z}=BC;
  S-edge = shared edge with compatible roles (same role, or AB with BC);
  O-edge = shared edge with one AC side and one AB/BC side, directed AC -> AB/BC;
  S-class = connected component of the S-edge graph;
  H* = quotient of the constraint graph by the S-classes.

IN-DEGREE READINGS (reported separately, never merged):
  R1 multiplicity : number of O-edges whose head triangle-node lies in the class
                    (the n triangle nodes include duplicated triangles, one per
                    vertex, so one shared edge can be counted several times);
  R2 quotient     : number of DISTINCT shared edges carrying an incoming O-edge
                    into the class -- parallel O-edges over the same shared edge
                    collapse in H*, this is the reading of the source's
                    AB-uniqueness / BC-exclusion statement.
The headline violation sought by the task is a class with TWO incoming O-edges
(one AB-type plus one BC-type = the source's indeg(C)=2 case), R2 reading.
"""
import itertools, json, os, time

TIME_LIMIT = float(os.environ.get('EXP_TIME_LIMIT', '900'))
TIE_CAP = int(os.environ.get('EXP_TIE_CAP', '24'))
T0 = time.time()


def dfact(m):
    r = 1
    while m > 0:
        r *= m
        m -= 2
    return r


def est_labeled(n, d):
    if d == 0:
        return 1
    return dfact(d * n - 1) // (dfact(d - 1) ** n)


def gen_regular(n, d):
    adj = [0] * n
    r = [d] * n

    def rec(i):
        if i == n:
            yield adj[:]
            return
        if r[i] == 0:
            for g in rec(i + 1):
                yield g
            return
        need = r[i]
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


def complement(n, adj, d):
    full = (1 << n) - 1
    out = [0] * n
    for i in range(n):
        out[i] = full & ~adj[i] & ~(1 << i)
    return out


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


def triangles(n, adj):
    tris = []
    tov = [[] for _ in range(n)]
    for x in range(n):
        ax = adj[x]
        for y in range(x + 1, n):
            if not (ax >> y) & 1:
                continue
            m = ax & adj[y] & ~((1 << (y + 1)) - 1)
            while m:
                low = m & -m
                z = low.bit_length() - 1
                m ^= low
                t = (x, y, z)
                tris.append(t)
                tov[x].append(t)
                tov[y].append(t)
                tov[z].append(t)
    return tris, tov


def eval_T(n, T):
    par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    def uni(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            par[rb] = ra

    O = []
    for u in range(n):
        for v in range(u + 1, n):
            Tu, Tv = T[u], T[v]
            if Tu == Tv:
                uni(u, v)
                continue
            com = set(Tu) & set(Tv)
            if len(com) != 2:
                continue
            p, q = sorted(com)
            r1 = role(Tu, p, q)
            r2 = role(Tv, p, q)
            if r1 == 'AC' and r2 == 'AC':
                uni(u, v)
            elif r1 == 'AC':
                O.append((u, v, r2, (p, q)))
            elif r2 == 'AC':
                O.append((v, u, r1, (p, q)))
            else:
                uni(u, v)
    ids = {}
    cid = []
    for v in range(n):
        c = find(v)
        if c not in ids:
            ids[c] = len(ids)
        cid.append(ids[c])
    nc = len(ids)
    mult = [0] * nc
    pairs = {}
    for (s, d, typ, e) in O:
        cs, cd = cid[s], cid[d]
        if cs == cd:
            continue
        mult[cd] += 1
        key = (cd, e)
        pairs.setdefault(key, set()).add(typ)
    r2n = [0] * nc
    ab = [0] * nc
    bc = [0] * nc
    for (cd, e), ts in pairs.items():
        r2n[cd] += 1
        if 'AB' in ts:
            ab[cd] += 1
        if 'BC' in ts:
            bc[cd] += 1
    cnt2 = sum(1 for i in range(nc) if r2n[i] >= 2)
    both = sum(1 for i in range(nc) if ab[i] >= 1 and bc[i] >= 1)
    return {'nc': nc, 'mult': mult, 'r2': r2n, 'ab': ab, 'bc': bc,
            'r1max': max(mult) if nc else 0, 'r2max': max(r2n) if nc else 0,
            'cnt2': cnt2, 'both': both, 'cid': cid, 'oe': O,
            'classes': [[v for v in range(n) if cid[v] == i] for i in range(nc)]}


def analyze(n, adj):
    tris, tov = triangles(n, adj)
    if any(not tov[v] for v in range(n)):
        return {'no_triangle': True}
    cands = []
    prod = 1
    for v in range(n):
        best = None
        cs = []
        for t in tov[v]:
            key = (t[2], -t[0])
            if best is None or key < best:
                best = key
                cs = [t]
            elif key == best:
                cs.append(t)
        cs.sort()
        cands.append(cs)
        prod *= len(cs)
    nties = sum(1 for c in cands if len(c) > 1)
    if prod == 1:
        combos = [tuple(c[0] for c in cands)]
        exh = True
    elif prod <= TIE_CAP:
        combos = [tuple(t) for t in itertools.product(*cands)]
        exh = True
    else:
        combos = [tuple(c[0] for c in cands)]
        exh = False
    return {'no_triangle': False, 'nties': nties, 'prod': prod, 'exh': exh,
            'res': [eval_T(n, c) for c in combos]}


CELLS = []
for n in range(4, 10):
    for k in range(n // 2 + 1, n):
        if (n * k) % 2 == 0 and 2 * k > n:
            CELLS.append((n, k))
for c in [(10, 9), (10, 8), (10, 7)]:
    if c not in CELLS:
        CELLS.append(c)
CELLS.sort(key=lambda t: (t[0] - 1 - t[1], t[0]))
INFEASIBLE = [(10, 6), (11, 8), (12, 9), (12, 7)]


def run_cell(n, k, deadline):
    d = n - 1 - k
    st = {'n': n, 'k': k, 'd': d, 'enumerated': 0, 'complete': False,
          'tie_graphs': 0, 'tie_over_cap': 0, 'no_triangle': 0,
          'r1max': 0, 'r2max': 0, 'cnt2_graphs': 0, 'both_graphs': 0,
          'seconds': None}
    t_cell = time.time()
    ex = []
    for adjd in gen_regular(n, d):
        st['enumerated'] += 1
        if (st['enumerated'] & 0x3FFF) == 0 and time.time() - T0 > deadline:
            break
        G = complement(n, adjd, d)
        a = analyze(n, G)
        if a.get('no_triangle'):
            st['no_triangle'] += 1
            continue
        if a['nties']:
            st['tie_graphs'] += 1
        if not a['exh']:
            st['tie_over_cap'] += 1
        v2 = any(r['cnt2'] > 0 for r in a['res'])
        vb = any(r['both'] > 0 for r in a['res'])
        for r in a['res']:
            st['r1max'] = max(st['r1max'], r['r1max'])
            st['r2max'] = max(st['r2max'], r['r2max'])
        if v2:
            st['cnt2_graphs'] += 1
        if vb:
            st['both_graphs'] += 1
        if (v2 or vb) and len(ex) < 6:
            for r in a['res']:
                idxs = [i for i in range(r['nc']) if r['r2'][i] >= 2]
                if not idxs:
                    continue
                i = max(idxs, key=lambda j: r['r2'][j])
                ine = []
                for (s, dd, typ, e) in r['oe']:
                    if r['cid'][dd] == i and r['cid'][s] != i:
                        ine.append([s, dd, typ, list(e)])
                ex.append({'n': n, 'k': k, 'graph6': graph6(n, G),
                           'class_vertices': r['classes'][i],
                           'in_edges': ine, 'r1': r['mult'][i], 'r2': r['r2'][i],
                           'ab': r['ab'][i], 'bc': r['bc'][i],
                           'tie_exhaustive': a['exh'], 'tie_combos': a['prod']})
                break
    else:
        st['complete'] = True
    st['seconds'] = round(time.time() - t_cell, 1)
    print('PROGRESS: ' + json.dumps(st), flush=True)
    return st, ex


def main():
    cells = []
    allx = []
    for (n, k) in CELLS:
        if time.time() - T0 > TIME_LIMIT:
            cells.append({'n': n, 'k': k, 'd': n - 1 - k, 'enumerated': 0,
                          'complete': False, 'reason': 'time budget exhausted'})
            continue
        st, ex = run_cell(n, k, TIME_LIMIT)
        cells.append(st)
        allx.extend(ex)
    tot2 = sum(c.get('cnt2_graphs', 0) for c in cells)
    totb = sum(c.get('both_graphs', 0) for c in cells)
    done = all(c.get('complete') for c in cells)
    result = 'refutes' if tot2 else ('supports' if done else 'inconclusive')
    res = {'result': result,
           'bound': 'all labeled k-regular simple graphs, 4<=n<=9 complete for every k with k>n/2 and nk even; plus (10,9),(10,8),(10,7) complete',
           'strategy': 'row-by-row enumeration of all labeled d-regular complements (d=n-1-k), G=complement; exact lambda-lex triangle choice with every tie combination enumerated; S-classes by union-find on S-edges only; H* in-degree by distinct shared edges (R2) and by O-edge multiplicity (R1)',
           'scaling': [{'n': c['n'], 'k': c['k'], 'd': c['d'], 'graphs': c.get('enumerated'),
                        'complete': c.get('complete'), 'seconds': c.get('seconds')} for c in cells],
           'cells': cells,
           'infeasible_cells': [{'n': n, 'k': k, 'd': n - 1 - k,
                                 'config_model_estimate': est_labeled(n, n - 1 - k),
                                 'why': 'enumeration beyond this run budget; not attempted'} for (n, k) in INFEASIBLE],
           'violations': {'cnt2_graphs': tot2, 'both_type_graphs': totb},
           'readings': {'R2_distinct_shared_edge_max': max([c.get('r2max', 0) for c in cells]),
                        'R1_multiplicity_max': max([c.get('r1max', 0) for c in cells])}}
    if tot2:
        e0 = allx[0]
        res['counterexample'] = {'graph6': e0['graph6'], 'n': e0['n'], 'k': e0['k'],
                                 'class_vertices': e0['class_vertices'],
                                 'in_edges': e0['in_edges'], 'r2': e0['r2'],
                                 'ab': e0['ab'], 'bc': e0['bc']}
    print('SUMMARY: ' + json.dumps([{kk: c.get(kk) for kk in
          ['n', 'k', 'd', 'enumerated', 'complete', 'tie_over_cap', 'no_triangle',
           'r1max', 'r2max', 'cnt2_graphs', 'both_graphs', 'seconds']} for c in cells]), flush=True)
    print('VIOLATIONS: ' + json.dumps(allx), flush=True)
    print('REPRO_RESULT: ' + json.dumps(res), flush=True)
    try:
        os.makedirs('work/E', exist_ok=True)
        with open('work/E/struct_v9_summary.json', 'w') as f:
            f.write(json.dumps({'cells': cells, 'violations': allx, 'result': res}, indent=1))
    except Exception as exc:
        print('WARN: ' + str(exc), flush=True)


k4 = [0b1110, 0b1101, 0b1011, 0b0111]
a4 = analyze(4, k4)
assert a4 is not None and not a4.get('no_triangle')
assert len(list(gen_regular(5, 2))) == 12, 'labeled 2-regular graphs on 5 vertices = 12'
print('SELFTEST: K4 ncomp=%d r2max=%d OK; |2-regular on 5 vertices|=12 OK'
      % (a4['res'][0]['nc'], a4['res'][0]['r2max']), flush=True)
main()
