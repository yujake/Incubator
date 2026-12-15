#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E | Lemma B (B1)(B2)(B3) 中间密度带 n<=16 —— 图族覆盖面补跑

判据稿：manuscripts/F/f-proof-000010.md（Lemma B，V 判成立）
这一跑要回答：中间带 11 格里，每格至少三类图族（circulant / IB / 3 个固定种子的随机
k-正则）各取若干张代表图，**逐图分别判定**（不做跨族去重，不用去重吞掉族成员）；
连通性 / 无桥过滤掉几张如实计数（那是读数，不是沉默）。

判据读法（沿用上一跑 exp:000097 的口径，未改动判据本身）：
 B1 见证三角形族覆盖全部顶点；
 B2 每个见证三角形恰含自由边系统 F 中一条边；
 B3 见证三角形族里出现的边 e：e∈F ⇒ e 在每个含它的见证三角形里都是自由边；
    e∉F ⇒ e 只出现在唯一一个见证三角形里（就见证族而言）。
见证由独立核验器 checker_b123 复核（按 C(n,3) 全三元组独立枚举三角形，与判定器的
邻接枚举不是同一条路），并另按 Lemma B 的重建步骤核长度-3 有向圈覆盖。
"""
import json
import random
import sys
import time

sys.setrecursionlimit(20000)
T0 = time.time()
NODE_BUDGET = 150000
SEEDS = [20261209, 713, 20260101]


# ---------------- 图构造 ----------------
def build(n, elist):
    a = [set() for _ in range(n)]
    for (u, v) in elist:
        if u == v:
            return None, 'loop'
        if v in a[u]:
            return None, 'dup_edge'
        a[u].add(v)
        a[v].add(u)
    return a, None


def edges_of(a):
    out = []
    for u in range(len(a)):
        for v in a[u]:
            if u < v:
                out.append((u, v))
    return out


def circulant(n, k):
    if k < 1 or k >= n:
        return None, 'k_out_of_range'
    if k % 2 == 0:
        b = list(range(1, k // 2 + 1))
        steps = b + [n - d for d in b]
    else:
        if n % 2 == 1:
            return None, 'odd_k_odd_n'
        b = list(range(1, (k - 1) // 2 + 1))
        steps = b + [n - d for d in b] + [n // 2]
    if len(set(steps)) != k:
        return None, 'steps_not_distinct'
    el = []
    for v in range(n):
        for d in steps:
            u = (v + d) % n
            if v < u:
                el.append((v, u))
    a, why = build(n, el)
    if a is None:
        return None, why
    if any(len(s) != k for s in a):
        return None, 'not_k_regular'
    return a, 'circulant(k=%d)' % k


def random_regular(n, k, seed, tries=3000):
    rng = random.Random(seed)
    for _ in range(tries):
        st = []
        for v in range(n):
            st += [v] * k
        rng.shuffle(st)
        a = [set() for _ in range(n)]
        ok = True
        for i in range(0, len(st), 2):
            u = st[i]
            v = st[i + 1]
            if u == v or v in a[u]:
                ok = False
                break
            a[u].add(v)
            a[v].add(u)
        if ok:
            return a, 'seed=%d' % seed
    return None, 'pairing_failed(seed=%d)' % seed


def ib_build(n, k, side):
    """独立集 I 大小 n-k 与 B 全连（I 顶点度 = |B| = k），B 上 (2k-n)-正则。"""
    ai = n - k
    if ai < 1:
        return None, 'empty_I'
    B = list(range(ai, n))
    m = len(B)
    r = 2 * k - n
    if r < 0:
        return None, 'r_negative'
    el = []
    for i in range(ai):
        for j in B:
            el.append((i, j))
    if r == 0:
        pass
    elif r == 1:
        if m % 2 == 1:
            return None, 'r1_odd_B'
        for t in range(0, m, 2):
            el.append((B[t], B[t + 1]))
    else:
        if side == 'circ':
            h, why = circulant(m, r)
        else:
            h, why = random_regular(m, r, side)
        if h is None:
            return None, 'B_side:' + str(why)
        for (u, v) in edges_of(h):
            el.append((B[u], B[v]))
    a, why = build(n, el)
    if a is None:
        return None, why
    if any(len(s) != k for s in a):
        return None, 'not_k_regular'
    return a, 'IB(a=%d,r=%d,side=%s)' % (ai, r, side)


# ---------------- 过滤 ----------------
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


# ---------------- 判据与见证 ----------------
def triangles(a):
    n = len(a)
    res = []
    for i in range(n):
        for j in sorted(a[i]):
            if j <= i:
                continue
            for l in sorted(a[j]):
                if l > j and l in a[i]:
                    res.append((i, j, l))
    return res


def te(t):
    return [(t[0], t[1]), (t[0], t[2]), (t[1], t[2])]


def decide(a, budget=NODE_BUDGET):
    """在（取未覆盖顶点 → 含它的三角形 → 该三角形的边作自由边）上分支；
    剪枝只删必错的解。返 (witness|None, triangles, aborted, nodes)。"""
    n = len(a)
    trs = triangles(a)
    inc = {}
    for t in trs:
        for v in t:
            inc.setdefault(v, []).append(t)
    res = [None]
    nodes = [0]
    aborted = [False]

    def go(sel, F, blk):
        if res[0] is not None or aborted[0]:
            return
        nodes[0] += 1
        if nodes[0] > budget:
            aborted[0] = True
            return
        cov = set()
        for t in sel:
            cov.update(t)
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
                go(sel + [t], F | frozenset([e]), blk | frozenset(g for g in es if g != e))
                if res[0] is not None or aborted[0]:
                    return

    go([], frozenset(), frozenset())
    return res[0], trs, aborted[0], nodes[0]


def checker_b123(a, sel, F):
    """独立核验器：按 C(n,3) 全三元组重枚举三角形（不调用判定器的 triangles）。"""
    n = len(a)
    Fs = set(tuple(sorted(e)) for e in F)
    tri_all = set()
    for i in range(n):
        for j in range(i + 1, n):
            if j not in a[i]:
                continue
            for l in range(j + 1, n):
                if l in a[i] and l in a[j]:
                    tri_all.add((i, j, l))
    seenw = set()
    for t in sel:
        tt = tuple(sorted(t))
        if len(set(tt)) != 3:
            return False, 'degenerate_witness', list(tt)
        if tt not in tri_all:
            return False, 'witness_not_a_triangle', list(tt)
        if tt in seenw:
            return False, 'duplicate_witness_triangle', list(tt)
        seenw.add(tt)
    for (u, v) in Fs:
        if u == v or v not in a[u]:
            return False, 'free_edge_not_in_graph', [u, v]
    cov = set()
    for t in sel:
        cov.update(t)
    if len(cov) != n:
        return False, 'B1_coverage', sorted(set(range(n)) - cov)
    for t in sel:
        tt = tuple(sorted(t))
        c = sum(1 for e in te(tt) if e in Fs)
        if c != 1:
            return False, 'B2_count_%d' % c, list(tt)
    app = {}
    for t in sel:
        tt = tuple(sorted(t))
        for e in te(tt):
            app.setdefault(e, []).append((tt, e in Fs))
    for e, lst in app.items():
        ts = set(x[0] for x in lst)
        if e in Fs:
            if any(not fr for (_, fr) in lst):
                return False, 'B3b', list(e)
        else:
            if len(ts) > 1:
                return False, 'B3a', list(e)
    return True, 'ok', None


def orient_ok(a, sel, F):
    Fs = set(tuple(sorted(f)) for f in F)
    dr = {}
    for f in Fs:
        dr[f] = f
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
    for e, (u, v) in dr.items():
        out[u].add(v)
    cov = 0
    for v in out:
        if any(v in out[w] for u in out[v] for w in out[u]):
            cov += 1
    return cov == len(a)


# ---------------- 格与族 ----------------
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
    out.append(('circulant', 'circulant', a, why))
    a, why = ib_build(n, k, 'circ')
    out.append(('IB', 'IB-Bside=circulant', a, why))
    a, why = ib_build(n, k, SEEDS[0])
    out.append(('IB', 'IB-Bside=random-r-regular(seed=%d)' % SEEDS[0], a, why))
    for s in SEEDS:
        a, why = random_regular(n, k, s)
        out.append(('rand', 'random-k-regular(seed=%d)' % s, a, why))
    return out


def main():
    cs = cells()
    print('CELLS: %s' % json.dumps(cs), flush=True)
    cell_rows = []
    all_graphs = []
    for (n, k) in cs:
        t_cell = time.time()
        cands = candidates(n, k)
        stats = {}
        kept = []
        canon = {}
        for fam, desc, a, why in cands:
            st = stats.setdefault(fam, {'attempted': 0, 'built': 0, 'not_built': 0,
                                        'not_built_why': [], 'filtered_disconnected': 0,
                                        'filtered_bridge': 0, 'kept': 0})
            st['attempted'] += 1
            if a is None:
                st['not_built'] += 1
                st['not_built_why'].append(str(why))
                print('CAND: %s n=%d k=%d family=%s desc=%s NOT_BUILT why=%s'
                      % ('exp', n, k, fam, desc, why), flush=True)
                continue
            st['built'] += 1
            if not connected(a):
                st['filtered_disconnected'] += 1
                print('CAND: n=%d k=%d family=%s desc=%s FILTERED disconnected' % (n, k, fam, desc), flush=True)
                continue
            bc = bridge_count(a)
            if bc > 0:
                st['filtered_bridge'] += 1
                print('CAND: n=%d k=%d family=%s desc=%s FILTERED bridges=%d' % (n, k, fam, desc, bc), flush=True)
                continue
            st['kept'] += 1
            key = tuple(sorted(edges_of(a)))
            dup = key in canon
            canon[key] = True
            kept.append((fam, desc, a, dup))
        graphs = []
        for fam, desc, a, dup in kept:
            t0 = time.time()
            w, trs, aborted, nodes = decide(a)
            dt = round(time.time() - t0, 3)
            rec = {'family': fam, 'graph': desc, 'n': n, 'k': k,
                   'edges': len(edges_of(a)), 'triangles_in_graph': len(trs),
                   'canonical_duplicate_in_cell': dup, 'nodes': nodes, 'seconds': dt,
                   'verdict': None}
            if aborted:
                rec['verdict'] = 'BUDGET_EXCEEDED'
            elif w is None:
                rec['verdict'] = 'NO_WITNESS_BY_CRITERION'
            else:
                sel, F = w
                ok, why, det = checker_b123(a, sel, F)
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
            all_graphs.append(rec)
            print('GRAPH: %s' % json.dumps(rec, ensure_ascii=False), flush=True)
        verds = [g['verdict'] for g in graphs]
        if not graphs:
            state = 'UNCHECKED'
        elif all(v == 'SAT_CHECKED' for v in verds):
            state = 'ALL_SAT'
        elif all(v in ('SAT_CHECKED', 'NO_WITNESS_BY_CRITERION') for v in verds):
            state = 'CONSTRUCTION_FAILURE'
        else:
            state = 'PARTIAL_OR_BUDGET'
        fams = sorted(set(g['family'] for g in graphs))
        row = {'cell': [n, k], 'state': state, 'graphs_judged': len(graphs),
               'families_judged': fams,
               'sat': sum(1 for v in verds if v == 'SAT_CHECKED'),
               'no_witness': sum(1 for v in verds if v == 'NO_WITNESS_BY_CRITERION'),
               'budget': sum(1 for v in verds if v == 'BUDGET_EXCEEDED'),
               'false_witness': sum(1 for v in verds if v == 'FALSE_WITNESS'),
               'orient_fail': sum(1 for v in verds if v == 'WITNESS_CHECKED_ORIENT_FAIL'),
               'filter_stats': stats,
               'seconds': round(time.time() - t_cell, 3)}
        cell_rows.append(row)
        print('PROGRESS: %s' % json.dumps({'cell': [n, k], 'state': state,
                                           'graphs_judged': len(graphs),
                                           'seconds': row['seconds']}, ensure_ascii=False), flush=True)

    if cell_rows and all(r['state'] == 'ALL_SAT' for r in cell_rows):
        result = 'supports'
    else:
        result = 'inconclusive'
    scaling = {('%d,%d' % (r['cell'][0], r['cell'][1])): r['seconds'] for r in cell_rows}
    payload = {
        'result': result,
        'bound': {'n_max': 16, 'cells': [list(c) for c in cs],
                  'graphs_per_cell_planned': 6,
                  'families': ['circulant', 'IB(B-side=circulant)', 'IB(B-side=random-r-reg)', 'random-k-regular'],
                  'rand_seeds': SEEDS, 'node_budget_per_graph': NODE_BUDGET},
        'strategy': 'per-graph exact DFS on triangle-family + free-edge system (canonical pruning), no cross-family dedup',
        'scaling': scaling,
        'graphs_total': len(all_graphs),
        'sat': sum(1 for g in all_graphs if g['verdict'] == 'SAT_CHECKED'),
        'no_witness': sum(1 for g in all_graphs if g['verdict'] == 'NO_WITNESS_BY_CRITERION'),
        'budget_exceeded': sum(1 for g in all_graphs if g['verdict'] == 'BUDGET_EXCEEDED'),
        'false_witness': sum(1 for g in all_graphs if g['verdict'] == 'FALSE_WITNESS'),
        'orient_fail': sum(1 for g in all_graphs if g['verdict'] == 'WITNESS_CHECKED_ORIENT_FAIL'),
        'cells_all_sat': sum(1 for r in cell_rows if r['state'] == 'ALL_SAT'),
        'cells_total': len(cell_rows),
        'runtime_sec': round(time.time() - T0, 2),
    }
    print('SUMMARY: %s' % json.dumps(payload, ensure_ascii=False), flush=True)
    print('REPRO_RESULT: %s' % json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
