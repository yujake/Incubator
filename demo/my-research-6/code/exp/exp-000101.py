#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''E | Lemma B (B1)(B2)(B3) 中间密度带 n<=16 —— 图族覆盖面补跑（v7）

这一版补 exp:000100 缺的读数：逐候选打印构造失败 / 连通性过滤 / 无桥过滤的计数
（按族分开计、逐格分开计），并在同一跑里做逐图判定 + 独立核验器复核见证 + 三条负控。
判据不改：manuscripts/F/f-proof-000010.md（Lemma B，V 判成立）。

图族（每格）：
  circulant(1 张)；
  IB 图 3 张：独立集 |I|=n-k 与 B 全连 + B 上 (2k-n)-正则，B 侧取 circulant / 两个种子；
  随机 k-正则 3 张：circulant 起点 + 双 2-边交换（seeded），三个不同种子。
逐图分别判定，不做跨族去重（重复只在 canonical_duplicate_in_cell 与 WL-1 读数里标出）。
独立核验器按 C(n,3) 全三元组枚举三角形（与判定器的邻接枚举不同路），
另按 Lemma B 第 2/3/5 步重建定向、逐顶点核长度-3 有向圈覆盖。
本跑是抽样图族上的数值实验（exhaustive=false），不构成穷举证明。
'''
import json
import random
import time

T0 = time.time()
SEEDS = [20261209, 713, 20260101]
SWAP_MULT = 60
NODE_BUDGET = 400000


def te(t):
    a, b, c = t
    return [(a, b), (a, c), (b, c)]


def edges_of(a):
    n = len(a)
    return [(u, v) for u in range(n) for v in sorted(a[u]) if u < v]


def mk(n, es):
    a = [set() for _ in range(n)]
    for (u, v) in es:
        if u == v or u < 0 or v < 0 or u >= n or v >= n:
            return None
        if v in a[u]:
            return None
        a[u].add(v)
        a[v].add(u)
    return a


def connected(a):
    n = len(a)
    if n == 0:
        return False
    seen = {0}
    st = [0]
    while st:
        v = st.pop()
        for u in a[v]:
            if u not in seen:
                seen.add(u)
                st.append(u)
    return len(seen) == n


def bridge_count(a):
    n = len(a)
    c = 0
    for (x, y) in edges_of(a):
        seen = {0}
        st = [0]
        while st:
            v = st.pop()
            for u in a[v]:
                if (v == x and u == y) or (v == y and u == x):
                    continue
                if u not in seen:
                    seen.add(u)
                    st.append(u)
        if len(seen) != n:
            c += 1
    return c


def triangles(a):
    n = len(a)
    r = []
    for i in range(n):
        for j in sorted(a[i]):
            if j <= i:
                continue
            for l in sorted(a[j]):
                if l > j and l in a[i]:
                    r.append((i, j, l))
    return r


def wl_key(a, rounds=3):
    n = len(a)
    col = [len(a[v]) for v in range(n)]
    for _ in range(rounds):
        sig = [(col[v], tuple(sorted(col[u] for u in a[v]))) for v in range(n)]
        u1 = {s: i for i, s in enumerate(sorted(set(sig)))}
        col = [u1[s] for s in sig]
    return tuple(sorted((col[v], tuple(sorted(col[u] for u in a[v]))) for v in range(n)))


def circulant(n, k):
    if k < 1 or k >= n:
        return (None, 'param')
    if k % 2 == 0:
        b = list(range(1, k // 2 + 1))
        steps = b + [n - d for d in b]
    else:
        if n % 2 == 1:
            return (None, 'odd-k-odd-n')
        b = list(range(1, (k - 1) // 2 + 1))
        steps = b + [n - d for d in b] + [n // 2]
    if len(set(steps)) != k:
        return (None, 'dup-steps')
    e = []
    for v in range(n):
        for d in steps:
            u = (v + d) % n
            if v < u:
                e.append((v, u))
    a = mk(n, e)
    if a is None or any(len(s) != k for s in a):
        return (None, 'build')
    return (a, 'ok')


def swapped(n, k, seed, mult=SWAP_MULT, base=None):
    '''seeded 随机 k-正则：base(缺省 circulant) + 双 2-边交换；保证 k-正则与简单性。'''
    if base is None:
        base, why = circulant(n, k)
        if base is None:
            return (None, 'no-base:' + str(why))
    a = [set(s) for s in base]
    pairs = edges_of(a)
    if len(pairs) != n * k // 2:
        return (None, 'base-not-k-regular')
    rng = random.Random(seed)
    target = mult * n * k
    done = 0
    att = 0
    maxatt = 200 * target + 1000
    while done < target and att < maxatt:
        att += 1
        i = rng.randrange(len(pairs))
        j = rng.randrange(len(pairs))
        if i == j:
            continue
        u, v = pairs[i]
        x, y = pairs[j]
        if len({u, v, x, y}) < 4:
            continue
        if rng.random() < 0.5:
            x, y = y, x
        if x in a[u] or y in a[v]:
            continue
        a[u].discard(v)
        a[v].discard(u)
        a[x].discard(y)
        a[y].discard(x)
        a[u].add(x)
        a[x].add(u)
        a[v].add(y)
        a[y].add(v)
        pairs[i] = (u, x) if u < x else (x, u)
        pairs[j] = (v, y) if v < y else (y, v)
        done += 1
    if done < target:
        return (None, 'swap_stalled:%d/%d' % (done, target))
    if any(len(s) != k for s in a):
        return (None, 'swap-broke-regularity')
    return (a, 'swapped:%d' % done)


def ib(n, k, bside):
    '''IB 图：|I|=n-k 与 B 全连 + B 上 (2k-n)-正则；bside='circ' 或种子。'''
    ai = n - k
    if ai < 1:
        return (None, 'empty-I')
    I = list(range(ai))
    B = list(range(ai, n))
    m = len(B)
    r = 2 * k - n
    if r < 0 or r >= m:
        return (None, 'bad-r=%d' % r)
    e = [(i, j) for i in I for j in B]
    if r > 0:
        if bside == 'circ':
            h, why = circulant(m, r)
        else:
            h, why = swapped(m, r, bside)
        if h is None:
            return (None, 'B-side:' + str(why))
        for (u, v) in edges_of(h):
            e.append((B[u], B[v]))
    a = mk(n, e)
    if a is None or any(len(s) != k for s in a):
        return (None, 'build')
    return (a, 'ok')


def checker(a, sel, F):
    '''独立核验器：全 C(n,3) 三元组枚举三角形，与判定器的邻接枚举不同路。'''
    n = len(a)
    Fs = set(tuple(sorted(e)) for e in F)
    tri = set()
    for i in range(n):
        for j in range(i + 1, n):
            if j not in a[i]:
                continue
            for l in range(j + 1, n):
                if l in a[i] and l in a[j]:
                    tri.add((i, j, l))
    seenw = set()
    for t in sel:
        tt = tuple(sorted(t))
        if len(set(tt)) != 3:
            return (False, 'degenerate', list(tt))
        if tt not in tri:
            return (False, 'not_a_triangle', list(tt))
        if tt in seenw:
            return (False, 'dup_witness', list(tt))
        seenw.add(tt)
    for (u, v) in Fs:
        if u == v or v not in a[u]:
            return (False, 'free_edge_not_in_graph', [u, v])
    cov = set()
    for t in sel:
        cov.update(t)
    if len(cov) != n:
        return (False, 'B1', sorted(set(range(n)) - cov))
    for t in sel:
        tt = tuple(sorted(t))
        c = sum(1 for e in te(tt) if e in Fs)
        if c != 1:
            return (False, 'B2_%d' % c, list(tt))
    app = {}
    for t in sel:
        tt = tuple(sorted(t))
        for e in te(tt):
            app.setdefault(e, []).append((tt, e in Fs))
    for e, lst in app.items():
        if e in Fs:
            if any(not fr for (_, fr) in lst):
                return (False, 'B3b', list(e))
        else:
            if len(set(x[0] for x in lst)) > 1:
                return (False, 'B3a', list(e))
    return (True, 'ok', None)


def orient_ok(a, sel, F):
    Fs = set(tuple(sorted(f)) for f in F)
    dr = {f: f for f in Fs}
    for t in sel:
        es = [e for e in te(tuple(sorted(t))) if e in Fs]
        if len(es) != 1:
            return False
        f = es[0]
        x, y = dr[f]
        z = [v for v in t if v != f[0] and v != f[1]][0]
        dr[tuple(sorted((z, x)))] = (z, x)
        dr[tuple(sorted((y, z)))] = (y, z)
    out = {v: set() for v in range(len(a))}
    for (e, (u, v)) in dr.items():
        out[u].add(v)
    return all(any(v in out[w] for u in out[v] for w in out[u]) for v in out)


def decide(a, budget=NODE_BUDGET):
    n = len(a)
    trs = triangles(a)
    inc = {}
    for t in trs:
        for v in t:
            inc.setdefault(v, []).append(t)
    res = [None]
    nodes = [0]
    aborted = [False]

    def go(sel, F, blk, cov):
        if res[0] is not None or aborted[0]:
            return
        nodes[0] += 1
        if nodes[0] > budget:
            aborted[0] = True
            return
        if len(cov) == n:
            res[0] = (list(sel), sorted(tuple(sorted(e)) for e in F))
            return
        v = min(set(range(n)) - cov)
        for t in inc.get(v, []):
            es = te(t)
            hit = [e for e in es if e in F]
            if len(hit) > 1:
                continue
            if any(g in blk for g in es):
                continue
            for e in (hit if hit else es):
                go(sel + [t], F | frozenset([e]),
                   blk | frozenset(g for g in es if g != e), cov | set(t))
                if res[0] is not None or aborted[0]:
                    return

    go([], frozenset(), frozenset(), set())
    return res[0], trs, aborted[0], nodes[0]


def neg_controls(a, sel, F, trs):
    '''三条负控（从完整见证出发）：只许整拒，且拒因要看读数。'''
    out = []
    Fs = sorted(set(tuple(sorted(e)) for e in F))
    Fset = set(Fs)
    if len(Fs) >= 1:
        F2 = Fs[:-1]
        ok, why, _ = checker(a, sel, F2)
        out.append({'name': 'B2_drop_free', 'rejected': (not ok), 'why': why})
    done = False
    for t in sel:
        for e in te(tuple(sorted(t))):
            if e not in Fset:
                ok, why, _ = checker(a, sel, Fs + [e])
                out.append({'name': 'B2_extra_free', 'rejected': (not ok), 'why': why})
                done = True
                break
        if done:
            break
    selS = set(tuple(sorted(t)) for t in sel)
    done = False
    for t in sel:
        for e in te(tuple(sorted(t))):
            if e in Fset:
                continue
            for t2 in trs:
                tt2 = tuple(sorted(t2))
                if tt2 in selS:
                    continue
                if e not in te(tt2):
                    continue
                if sum(1 for g in te(tt2) if g in Fset) != 1:
                    continue
                ok, why, _ = checker(a, list(sel) + [tt2], Fs)
                out.append({'name': 'B3a_shared_nonfree', 'rejected': (not ok), 'why': why})
                done = True
                break
            if done:
                break
        if done:
            break
    return out


def cells():
    out = []
    for n in range(4, 17):
        for k in range(3, n):
            if 2 * k <= n:
                continue
            if k >= (2 * n + 2) // 3:
                continue
            if (n * k) % 2:
                continue
            out.append((n, k))
    return out


def candidates(n, k):
    out = []
    a, why = circulant(n, k)
    out.append(('circulant', 'circulant(n=%d,k=%d)' % (n, k), 'circ', a, why))
    a, why = ib(n, k, 'circ')
    out.append(('IB', 'IB(I=%d,B-side=circulant(%d,%d))' % (n - k, n - k, 2 * k - n),
                'circ', a, why))
    for s in SEEDS[:2]:
        a, why = ib(n, k, s)
        out.append(('IB', 'IB(I=%d,B-side=swapped(%d,%d,seed=%d))' % (n - k, n - k, 2 * k - n, s),
                    str(s), a, why))
    for s in SEEDS:
        a, why = swapped(n, k, s)
        out.append(('rand', 'random-k-regular(swapped,seed=%d)' % s, str(s), a, why))
    return out


def main():
    cs = cells()
    print('CELLS: %s' % json.dumps(cs), flush=True)
    rows = []
    allg = []
    ftot = {}
    wl_same = 0
    for (n, k) in cs:
        t_cell = time.time()
        cands = candidates(n, k)
        stats = {}
        kept = []
        for (fam, desc, tag, a, why) in cands:
            st = stats.setdefault(fam, {'attempted': 0, 'built': 0, 'not_built': 0,
                                        'not_built_why': [], 'filtered_disconnected': 0,
                                        'filtered_bridge': 0, 'kept': 0})
            st['attempted'] += 1
            if a is None:
                st['not_built'] += 1
                st['not_built_why'].append(str(why))
                print('CAND: n=%d k=%d family=%s desc=%s status=NOT_BUILT why=%s'
                      % (n, k, fam, desc, why), flush=True)
                continue
            st['built'] += 1
            if not connected(a):
                st['filtered_disconnected'] += 1
                print('CAND: n=%d k=%d family=%s desc=%s status=FILTERED_DISCONNECTED'
                      % (n, k, fam, desc), flush=True)
                continue
            bc = bridge_count(a)
            if bc > 0:
                st['filtered_bridge'] += 1
                print('CAND: n=%d k=%d family=%s desc=%s status=FILTERED_BRIDGE bridges=%d'
                      % (n, k, fam, desc, bc), flush=True)
                continue
            st['kept'] += 1
            kept.append((fam, desc, tag, a))
            print('CAND: n=%d k=%d family=%s desc=%s status=KEPT'
                  % (n, k, fam, desc), flush=True)

        circ_key = None
        for (fam, desc, tag, a) in kept:
            if fam == 'circulant':
                circ_key = wl_key(a)
        graphs = []
        seen_edges = {}
        for (fam, desc, tag, a) in kept:
            t0 = time.time()
            w, trs, aborted, nodes = decide(a)
            dt = round(time.time() - t0, 3)
            key = tuple(sorted(edges_of(a)))
            dup = key in seen_edges
            seen_edges[key] = True
            wk = wl_key(a)
            same_wl = (circ_key is not None and wk == circ_key)
            if same_wl and len(kept) > 1:
                wl_same += 1
            rec = {'family': fam, 'graph': desc, 'tag': tag, 'n': n, 'k': k,
                   'edges': len(edges_of(a)), 'triangles_in_graph': len(trs),
                   'canonical_duplicate_in_cell': dup,
                   'wl1_same_as_circulant': same_wl,
                   'nodes': nodes, 'seconds': dt, 'verdict': None}
            if aborted:
                rec['verdict'] = 'BUDGET_EXCEEDED'
            elif w is None:
                rec['verdict'] = 'NO_WITNESS_BY_CRITERION'
            else:
                sel, F = w
                ok, why, det = checker(a, sel, F)
                ok2 = orient_ok(a, sel, F)
                rec['witness_triangles'] = len(sel)
                rec['witness_free_edges'] = len(F)
                rec['checker_ok'] = ok
                rec['checker_why'] = why
                rec['checker_detail'] = det
                rec['orientation_covers_all'] = ok2
                if ok and ok2:
                    rec['verdict'] = 'SAT_CHECKED'
                elif ok and not ok2:
                    rec['verdict'] = 'WITNESS_CHECKED_ORIENT_FAIL'
                else:
                    rec['verdict'] = 'FALSE_WITNESS'
            graphs.append(rec)
            allg.append(rec)
            print('GRAPH: %s' % json.dumps(rec, ensure_ascii=False), flush=True)

        neg = []
        probe = None
        for g in graphs:
            if g.get('verdict') == 'SAT_CHECKED':
                probe = g
                break
        if probe is not None:
            for (fam, desc, tag, a) in kept:
                if desc == probe['graph']:
                    w, trs, _, _ = decide(a)
                    if w is not None:
                        neg = neg_controls(a, w[0], w[1], trs)
                    break
        for nrec in neg:
            print('NEG: %s' % json.dumps(nrec, ensure_ascii=False), flush=True)

        verds = [g['verdict'] for g in graphs]
        cov = {'circulant': sum(1 for g in graphs if g['family'] == 'circulant'),
               'IB': sum(1 for g in graphs if g['family'] == 'IB'),
               'rand': sum(1 for g in graphs if g['family'] == 'rand'),
               'rand_distinct_seeds': len(set(g['tag'] for g in graphs if g['family'] == 'rand'))}
        if not graphs:
            state = 'UNCHECKED'
        elif all(v == 'SAT_CHECKED' for v in verds):
            state = 'ALL_SAT'
        elif all(v in ('SAT_CHECKED', 'NO_WITNESS_BY_CRITERION') for v in verds):
            state = 'CONSTRUCTION_FAILURE'
        else:
            state = 'PARTIAL_OR_BUDGET'
        for fam, st in stats.items():
            agg = ftot.setdefault(fam, {'attempted': 0, 'built': 0, 'not_built': 0,
                                        'filtered_disconnected': 0, 'filtered_bridge': 0,
                                        'kept': 0})
            for key in agg:
                agg[key] += st[key]
        row = {'cell': [n, k], 'state': state, 'graphs_judged': len(graphs),
               'coverage': cov, 'families_judged': sorted(set(g['family'] for g in graphs)),
               'sat': sum(1 for v in verds if v == 'SAT_CHECKED'),
               'no_witness': sum(1 for v in verds if v == 'NO_WITNESS_BY_CRITERION'),
               'budget': sum(1 for v in verds if v == 'BUDGET_EXCEEDED'),
               'false_witness': sum(1 for v in verds if v == 'FALSE_WITNESS'),
               'orient_fail': sum(1 for v in verds if v == 'WITNESS_CHECKED_ORIENT_FAIL'),
               'filter_stats': stats,
               'neg_controls_run': len(neg),
               'neg_controls_rejected': sum(1 for x in neg if x['rejected']),
               'neg_controls': neg,
               'seconds': round(time.time() - t_cell, 3)}
        rows.append(row)
        print('CELL_ROW: %s' % json.dumps(row, ensure_ascii=False), flush=True)
        print('PROGRESS: %s' % json.dumps({'cell': [n, k], 'state': state,
                                           'graphs_judged': len(graphs),
                                           'coverage': cov, 'seconds': row['seconds']},
                                          ensure_ascii=False), flush=True)

    if rows and all(r['state'] == 'ALL_SAT' for r in rows):
        result = 'supports'
    else:
        result = 'inconclusive'
    payload = {
        'result': result,
        'bound': {'n_max': 16, 'cells': [list(c) for c in cs], 'graphs_per_cell_planned': 7,
                  'families': ['circulant', 'IB(B-side=circulant)',
                               'IB(B-side=swapped-r-reg)', 'random-k-regular(swapped)'],
                  'rand_seeds': SEEDS, 'swap_mult': SWAP_MULT,
                  'node_budget_per_graph': NODE_BUDGET,
                  'filters': 'connectivity + bridge_count==0, counted per family per cell'},
        'strategy': 'per-graph exact DFS on triangle family + free-edge system (B2/B3a pruning); '
                    'no cross-family dedup; independent checker on all C(n,3) triples; '
                    '3 negative controls per cell',
        'scaling': {('%d,%d' % (r['cell'][0], r['cell'][1])): r['seconds'] for r in rows},
        'graphs_total': len(allg),
        'sat': sum(1 for g in allg if g['verdict'] == 'SAT_CHECKED'),
        'no_witness': sum(1 for g in allg if g['verdict'] == 'NO_WITNESS_BY_CRITERION'),
        'false_witness': sum(1 for g in allg if g['verdict'] == 'FALSE_WITNESS'),
        'orient_fail': sum(1 for g in allg if g['verdict'] == 'WITNESS_CHECKED_ORIENT_FAIL'),
        'budget_exceeded': sum(1 for g in allg if g['verdict'] == 'BUDGET_EXCEEDED'),
        'cells_all_sat': sum(1 for r in rows if r['state'] == 'ALL_SAT'),
        'cells_total': len(rows),
        'filter_totals': ftot,
        'neg_controls_total': sum(r['neg_controls_run'] for r in rows),
        'neg_controls_rejected': sum(r['neg_controls_rejected'] for r in rows),
        'wl1_same_as_circulant': wl_same,
        'runtime_sec': round(time.time() - T0, 2),
    }
    print('SUMMARY: %s' % json.dumps(payload, ensure_ascii=False), flush=True)
    print('REPRO_RESULT: %s' % json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
