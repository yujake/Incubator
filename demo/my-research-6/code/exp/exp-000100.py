#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E | Lemma B (B1)(B2)(B3) 中间密度带 n<=16 —— 图族覆盖面补跑（v6）

背景（可复跑的缺陷记录）：上一版脚本在 exp:000099 里跑出 9/11 格 graphs_judged=3，
因为随机 k-正则用的是「配置模型 + 顺序配对 + 重试」法：k=6 时简单图概率 ~ exp(-(k^2-1)/4)
≈ 1.6e-4，k=8 时 ~1e-7，600 次重试必然全败（日志读数 NOT_BUILT why=pairing_failed）。
于是「随机 k-正则」这一族在 9 格里从未进入判定集 —— 那一版的 claim 超出了实跑域。

本版把随机 k-正则换成**保证成功**的采样器：circulant 起点 + 固定种子的双 2-边交换
（double-edge swap，每次交换保持 k-正则与简单性），交换 60*n*k 次后取图。
这是 seeded 随机 k-正则图的一个具体实现，**不是**配置模型下的精确均匀采样 —— 报告写明。

判据（沿用已获 V「成立」签的 Lemma B，manuscripts/F/f-proof-000010.md，未改动判据）：
 B1 见证三角形族覆盖全部顶点；
 B2 每个见证三角形恰含自由边系统 F 中一条边；
 B3 见证族里出现的边 e：e in F => e 在每个含它的见证三角形里都是自由边(B3b)；
    e not in F => e 只出现在唯一一个见证三角形里(B3a)。
每个见证由**独立核验器** checker_b123 复核：它按 C(n,3) 全三元组独立枚举三角形，
与判定器的邻接表枚举不是同一条路；另按 Lemma B 第 2/3/5 步重建定向并逐顶点核
长度-3 有向圈覆盖。

逐图分别判定，不做跨族去重（重复只在 canonical_duplicate_in_cell 里如实标出）；
连通性 / 无桥过滤掉几张按族分别计数（读数，不是沉默）。
"""
import json
import random
import time

T0 = time.time()
SEEDS = [20261209, 713, 20260101]
NODE_BUDGET = 400000
SWAP_MULT = 60


# ---------------- 图的基本工具 ----------------
def te(t):
    a, b, c = t
    return [(a, b), (a, c), (b, c)]


def edges_of(a):
    n = len(a)
    out = []
    for u in range(n):
        for v in sorted(a[u]):
            if u < v:
                out.append((u, v))
    return out


def mk(n, edges):
    a = [set() for _ in range(n)]
    for (u, v) in edges:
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
    cnt = 0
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
            cnt += 1
    return cnt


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


# ---------------- 三类图族的构造 ----------------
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
    if a is None:
        return (None, 'build')
    if any(len(s) != k for s in a):
        return (None, 'not-regular')
    return (a, 'ok')


def swapped_regular(n, k, seed, mult=SWAP_MULT, base=None):
    """seeded random k-regular graph: base (default circulant) + double-edge swaps."""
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


def ib_build(n, k, bside):
    """IB 图：独立集 I(|I|=n-k) 与 B 全连 + B 上 (2k-n)-正则（bside='circ' 或种子）。"""
    ai = n - k
    if ai < 1:
        return (None, 'empty-I')
    I = list(range(ai))
    B = list(range(ai, n))
    m = len(B)
    r = 2 * k - n
    if r < 0 or r >= m:
        return (None, 'bad-r=%d' % r)
    e = []
    for i in I:
        for j in B:
            e.append((i, j))
    if r == 0:
        pass
    elif bside == 'circ':
        h, why = circulant(m, r)
        if h is None:
            return (None, 'B-side:' + str(why))
        for (u, v) in edges_of(h):
            e.append((B[u], B[v]))
    else:
        h, why = swapped_regular(m, r, bside)
        if h is None:
            return (None, 'B-side:' + str(why))
        for (u, v) in edges_of(h):
            e.append((B[u], B[v]))
    a = mk(n, e)
    if a is None:
        return (None, 'build')
    if any(len(s) != k for s in a):
        return (None, 'not-regular')
    return (a, 'ok')


# ---------------- 独立核验器（全三元组枚举，与判定器不同路） ----------------
def checker_b123(a, sel, F):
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
            return (False, 'degenerate_witness', list(tt))
        if tt not in tri_all:
            return (False, 'witness_not_a_triangle', list(tt))
        if tt in seenw:
            return (False, 'duplicate_witness_triangle', list(tt))
        seenw.add(tt)
    for (u, v) in Fs:
        if u == v or v not in a[u]:
            return (False, 'free_edge_not_in_graph', [u, v])
    cov = set()
    for t in seenw:
        cov.update(t)
    if len(cov) != n:
        return (False, 'B1_coverage', sorted(set(range(n)) - cov))
    for tt in seenw:
        c = sum(1 for e in te(tt) if e in Fs)
        if c != 1:
            return (False, 'B2_count_%d' % c, list(tt))
    app = {}
    for tt in seenw:
        for e in te(tt):
            app.setdefault(e, []).append((tt, e in Fs))
    for e, lst in app.items():
        ts = set(x[0] for x in lst)
        if e in Fs:
            if any(not fr for (_, fr) in lst):
                return (False, 'B3b', list(e))
        else:
            if len(ts) > 1:
                return (False, 'B3a', list(e))
    return (True, 'ok', None)


# ---------------- 判定器（对每张固定图的判定是完备的） ----------------
def decide(a, node_budget=NODE_BUDGET):
    n = len(a)
    trs = triangles(a)
    inc = {}
    for t in trs:
        for v in t:
            inc.setdefault(v, []).append(t)
    res = [None]
    counter = [0]

    def go(sel, F, blk):
        counter[0] += 1
        if counter[0] > node_budget:
            return
        if res[0] is not None:
            return
        cov = set()
        for t in sel:
            cov.update(t)
        if len(cov) == n:
            res[0] = (list(sel), list(F))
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
                   blk | frozenset(g for g in es if g != e))
                if res[0] is not None:
                    return

    go([], frozenset(), frozenset())
    aborted = (res[0] is None and counter[0] > node_budget)
    return res[0], trs, aborted, counter[0]


def orient_ok(a, sel, F):
    Fs = set(tuple(sorted(e)) for e in F)
    dr = {}
    for e in F:
        dr[tuple(sorted(e))] = (tuple(e)[0], tuple(e)[1])
    for t in sel:
        tt = tuple(sorted(t))
        es = [e for e in te(tt) if e in Fs]
        if len(es) != 1:
            return False
        f = tuple(sorted(es[0]))
        x, y = dr[f]
        z = [v for v in tt if v != f[0] and v != f[1]][0]
        dr[tuple(sorted((z, x)))] = (z, x)
        dr[tuple(sorted((y, z)))] = (y, z)
    out = {v: set() for v in range(len(a))}
    for e, (u, v) in dr.items():
        out[u].add(v)
    cov = 0
    for v in out:
        found = False
        for u in out[v]:
            for w in out[u]:
                if v in out[w]:
                    found = True
                    break
            if found:
                break
        if found:
            cov += 1
    return cov == len(a)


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
    out.append(('circulant', 'circulant(n=%d,k=%d)' % (n, k), a, why, 'circ'))
    r = 2 * k - n
    a, why = ib_build(n, k, 'circ')
    out.append(('IB', 'IB(I=%d,B-side=circulant(%d,%d))' % (n - k, k, r), a, why, 'circ'))
    for s in SEEDS[:2]:
        a, why = ib_build(n, k, s)
        out.append(('IB', 'IB(I=%d,B-side=swapped(%d,%d,seed=%d))' % (n - k, k, r, s), a, why, str(s)))
    for s in SEEDS:
        a, why = swapped_regular(n, k, s)
        out.append(('rand', 'random-k-regular(swapped,seed=%d)' % s, a, why, str(s)))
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
        seen_canon = {}
        for fam, desc, a, why, tag in cands:
            st = stats.setdefault(fam, {'attempted': 0, 'built': 0, 'not_built': 0,
                                        'not_built_why': [], 'filtered_disconnected': 0,
                                        'filtered_bridge': 0, 'kept': 0})
            st['attempted'] += 1
            if a is None:
                st['not_built'] += 1
                st['not_built_why'].append(str(why))
                print('CAND: n=%d k=%d family=%s desc=%s NOT_BUILT why=%s'
                      % (n, k, fam, desc, why), flush=True)
                continue
            st['built'] += 1
            if not connected(a):
                st['filtered_disconnected'] += 1
                print('CAND: n=%d k=%d family=%s desc=%s FILTERED disconnected'
                      % (n, k, fam, desc), flush=True)
                continue
            bc = bridge_count(a)
            if bc > 0:
                st['filtered_bridge'] += 1
                print('CAND: n=%d k=%d family=%s desc=%s FILTERED bridges=%d'
                      % (n, k, fam, desc, bc), flush=True)
                continue
            st['kept'] += 1
            key = tuple(sorted(edges_of(a)))
            dup = (key in seen_canon)
            seen_canon[key] = True
            kept.append((fam, desc, a, dup, tag))
        graphs = []
        for fam, desc, a, dup, tag in kept:
            t0 = time.time()
            w, trs, aborted, nodes = decide(a)
            dt = round(time.time() - t0, 3)
            rec = {'family': fam, 'graph': desc, 'tag': tag, 'n': n, 'k': k,
                   'edges': len(edges_of(a)), 'triangles_in_graph': len(trs),
                   'canonical_duplicate_in_cell': dup, 'nodes': nodes,
                   'seconds': dt, 'verdict': None}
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
        fam_judged = {}
        for g in graphs:
            fam_judged.setdefault(g['family'], []).append(g)
        coverage = {
            'circulant': len(fam_judged.get('circulant', [])),
            'IB': len(fam_judged.get('IB', [])),
            'rand': len(fam_judged.get('rand', [])),
            'rand_distinct_seeds': len(set(g['tag'] for g in fam_judged.get('rand', []))),
        }
        cover_ok = (coverage['circulant'] >= 1 and coverage['IB'] >= 1
                    and coverage['rand_distinct_seeds'] >= 3)
        if not graphs:
            state = 'UNCHECKED'
        elif any(v == 'FALSE_WITNESS' for v in verds):
            state = 'FALSE_WITNESS_SEEN'
        elif any(v == 'WITNESS_CHECKED_ORIENT_FAIL' for v in verds):
            state = 'ORIENT_FAIL_SEEN'
        elif any(v == 'BUDGET_EXCEEDED' for v in verds):
            state = 'BUDGET_EXCEEDED_SOME'
        elif any(v == 'NO_WITNESS_BY_CRITERION' for v in verds):
            state = 'CONSTRUCTION_FAILURE'
        elif not cover_ok:
            state = 'COVERAGE_INCOMPLETE'
        else:
            state = 'ALL_SAT'
        row = {'cell': [n, k], 'state': state, 'graphs_judged': len(graphs),
               'families_judged': sorted(set(g['family'] for g in graphs)),
               'coverage': coverage, 'coverage_ok': cover_ok,
               'sat': sum(1 for v in verds if v == 'SAT_CHECKED'),
               'no_witness': sum(1 for v in verds if v == 'NO_WITNESS_BY_CRITERION'),
               'budget': sum(1 for v in verds if v == 'BUDGET_EXCEEDED'),
               'false_witness': sum(1 for v in verds if v == 'FALSE_WITNESS'),
               'orient_fail': sum(1 for v in verds if v == 'WITNESS_CHECKED_ORIENT_FAIL'),
               'filter_stats': stats, 'seconds': round(time.time() - t_cell, 3)}
        cell_rows.append(row)
        print('PROGRESS: %s' % json.dumps({'cell': [n, k], 'state': state,
                                           'graphs_judged': len(graphs),
                                           'coverage': coverage,
                                           'seconds': row['seconds']}, ensure_ascii=False), flush=True)

    all_sat = bool(cell_rows) and all(r['state'] == 'ALL_SAT' for r in cell_rows)
    result = 'supports' if all_sat else 'inconclusive'
    scaling = {('%d,%d' % (r['cell'][0], r['cell'][1])): r['seconds'] for r in cell_rows}
    payload = {
        'result': result,
        'bound': {'n_max': 16, 'cells': [list(c) for c in cs],
                  'graphs_per_cell_planned': 7,
                  'families': ['circulant', 'IB(B-side=circulant)', 'IB(B-side=swapped-r-reg)',
                               'random-k-regular(swapped)'],
                  'rand_seeds': SEEDS, 'swap_mult': SWAP_MULT,
                  'node_budget_per_graph': NODE_BUDGET},
        'strategy': 'per-graph exact DFS on triangle-family + free-edge system (with B2/B3a pruning); no cross-family dedup; independent checker on all C(n,3) triples',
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
