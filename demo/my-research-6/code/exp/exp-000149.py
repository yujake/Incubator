#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E-2c：中间带 n/2 < k < 2n/3 的 k-正则图的 p(G)=3 —— 只报做得到的部分，范围写清。

判据（全文用它）：p(G)=3  <=>  存在 E(G) 的一个边定向，使每个顶点都落在某个有向三角形上。

本脚本报三块，三块的强度不同，读数里分开写：

A. 完备枚举（不重不漏）两对：(7,4) 与 (8,5)。
   k > n/2 ⇒ 补图是 (n-1-k)-正则：(7,4) 的补图是 7 顶点 2-正则图，(8,5) 的补图是 8 顶点 2-正则图。
   无标号 2-正则图与「n 的分拆（每部分 >= 3）」一一对应（每个部分给一个圈），
   所以逐个分拆建圈、再取补，就穷尽了这两对的全部无标号 k-正则图。
   每张图都复核：度数全等于 k、连通、无桥。

B. 正例（任务点名必测）：n = 4m-1、k = 2m 那一族。
   m=2 即 (7,4)：取 A 里 7 圈 C7 的补图（就是 4-正则那张）；m=3 即 (11,6)：取 Z_11 上
   连接集 {±1,±2,±3} 的循环图（6-正则）。两张都独立判 p(G)=3；判不出 3 时先怀疑程序。

C. 抽样（**不是穷举**）：(10,6)、(11,6)、(12,7) 用配置模型随机生成 k-正则图，按边集去重后
   逐图判 p(G)=3，带每对的时间上限。这一块只能当「没找到反例」，不构成任何穷尽声明。

输出协议：每完成一个对象打一行 PROGRESS: {...}；最后打一行 REPRO_RESULT: {...}。
"""
import itertools
import json
import random
import sys
import time

T0 = time.time()
random.seed(20261212)


def p3_test(n, edges, rnd_tries=60):
    """True / False / None(=超时或无解读数). 完备的相容循环三角形覆盖搜索。"""
    ekey = {e: i for i, e in enumerate(edges)}
    tris = []
    vt = [[] for _ in range(n)]
    for a, b, c in itertools.combinations(range(n), 3):
        ka = ekey.get((a, b))
        kb = ekey.get((b, c))
        kc = ekey.get((a, c))
        if ka is None or kb is None or kc is None:
            continue
        tris.append((a, b, c, ka, kb, kc))
        for v in (a, b, c):
            vt[v].append(len(tris) - 1)
    if any(not vt[v] for v in range(n)):
        return False
    m = len(edges)
    # 快速正例：随机定向
    for _ in range(rnd_tries):
        ori = [random.getrandbits(1) for _ in range(m)]
        cov = [False] * n
        ok = True
        for (a, b, c, ka, kb, kc) in tris:
            if (ori[ka], ori[kb], ori[kc]) in ((0, 0, 1), (1, 1, 0)):
                cov[a] = cov[b] = cov[c] = True
        if all(cov):
            return True
    # 完备回溯：每条边一个定向位（i<j 时 0 表示 i->j），三角形 a<b<c 的有向循环是
    # a->b->c->a 对应 (ab,bc,ac)=(0,0,1)，另一向是 (1,1,0)。
    sys.setrecursionlimit(10000)
    assign = {}

    def dfs(cov):
        # 选候选三角形最少的未覆盖顶点
        best = -1
        best_n = 10 ** 9
        for v in range(n):
            if cov[v]:
                continue
            cnt = 0
            for t in vt[v]:
                a, b, c, ka, kb, kc = tris[t]
                for (da, db, dc) in ((0, 0, 1), (1, 1, 0)):
                    if all(assign.get(k, d) == d for k, d in ((ka, da), (kb, db), (kc, dc))):
                        cnt += 1
            if cnt == 0:
                return False
            if cnt < best_n:
                best, best_n = v, cnt
                if cnt == 1:
                    break
        if best == -1:
            return True
        for t in vt[best]:
            a, b, c, ka, kb, kc = tris[t]
            for (da, db, dc) in ((0, 0, 1), (1, 1, 0)):
                trip = ((ka, da), (kb, db), (kc, dc))
                if not all(assign.get(k, d) == d for k, d in trip):
                    continue
                new = [(k, d) for k, d in trip if k not in assign]
                for k, d in new:
                    assign[k] = d
                cov2 = list(cov)
                cov2[a] = cov2[b] = cov2[c] = True
                if dfs(cov2):
                    for k, _ in new:
                        del assign[k]
                    return True
                for k, _ in new:
                    del assign[k]
        return False

    return dfs([False] * n)


def degrees(n, edges):
    d = [0] * n
    for i, j in edges:
        d[i] += 1
        d[j] += 1
    return d


def is_connected(n, edges):
    adj = [[] for _ in range(n)]
    for i, j in edges:
        adj[i].append(j)
        adj[j].append(i)
    seen = {0}
    st = [0]
    while st:
        v = st.pop()
        for w in adj[v]:
            if w not in seen:
                seen.add(w)
                st.append(w)
    return len(seen) == n


def has_bridge(n, edges):
    """逐条边删掉看连通性（图很小，直接做；这是完备判据）。"""
    for idx in range(len(edges)):
        sub = edges[:idx] + edges[idx + 1:]
        if not is_connected(n, sub):
            return True
    return False


def partitions_min3(n, minpart=3):
    out = []

    def rec(rem, mx, cur):
        if rem == 0:
            out.append(tuple(cur))
            return
        for p in range(min(mx, rem), minpart - 1, -1):
            rec(rem - p, p, cur + [p])

    rec(n, n, [])
    return out


def cycle_union(n, parts):
    """按分拆建 2-正则图（每个部分一个圈）。"""
    edges = []
    base = 0
    for p in parts:
        vs = list(range(base, base + p))
        for i in range(p):
            a, b = vs[i], vs[(i + 1) % p]
            edges.append((min(a, b), max(a, b)))
        base += p
    return sorted(edges)


def complement(n, edges):
    s = set(edges)
    return [(i, j) for i in range(n) for j in range(i + 1, n) if (i, j) not in s]


def circulant(n, conn):
    s = set()
    for i in range(n):
        for d in conn:
            j = (i + d) % n
            if i != j:
                s.add((min(i, j), max(i, j)))
    return sorted(s)


def random_regular(n, k, tries=400):
    """配置模型 + 拒绝多重边/自环；返回一张 k-正则简单图或 None。"""
    for _ in range(tries):
        stubs = []
        for v in range(n):
            stubs += [v] * k
        random.shuffle(stubs)
        es = set()
        bad = False
        for i in range(0, len(stubs), 2):
            a, b = stubs[i], stubs[i + 1]
            if a == b:
                bad = True
                break
            e = (min(a, b), max(a, b))
            if e in es:
                bad = True
                break
            es.add(e)
        if not bad:
            return sorted(es)
    return None


def report_pair(tag, n, k, graphs, complete, kind):
    res = []
    for g in graphs:
        d = degrees(n, g)
        ok_deg = all(x == k for x in d)
        conn = is_connected(n, g)
        br = has_bridge(n, g)
        r = p3_test(n, g)
        res.append({'deg_ok': ok_deg, 'connected': conn, 'bridge': br,
                    'p3': r, 'edges': [list(e) for e in g] if r is False else None})
    ntrue = sum(1 for x in res if x['p3'] is True)
    nfalse = sum(1 for x in res if x['p3'] is False)
    nnone = sum(1 for x in res if x['p3'] is None)
    info = {'pair': tag, 'n': n, 'k': k, 'kind': kind, 'graphs': len(res),
            'graphs_complete': complete,
            'deg_ok_all': all(x['deg_ok'] for x in res),
            'connected_all': all(x['connected'] for x in res),
            'bridgeless_all': all(not x['bridge'] for x in res),
            'p3_true': ntrue, 'p3_false': nfalse, 'p3_unknown': nnone,
            'sec': round(time.time() - T0, 2)}
    print('PROGRESS: ' + json.dumps(info, ensure_ascii=False), flush=True)
    return res, info


def main():
    per_pair = {}
    counterexamples = []

    # ---- A: 完备枚举 (7,4) 与 (8,5) ----
    for (n, k) in ((7, 4), (8, 5)):
        comp_k = n - 1 - k  # 补图的度
        assert comp_k == 2, 'complement should be 2-regular'
        parts_list = partitions_min3(n)
        graphs = []
        for parts in parts_list:
            c = cycle_union(n, parts)
            assert all(x == 2 for x in degrees(n, c)), 'cycle_union not 2-regular'
            graphs.append(complement(n, c))
        res, info = report_pair('(%d,%d)' % (n, k), n, k, graphs, True,
                                'complete_enumeration_via_complement_2regular_partitions')
        info['complement_partitions'] = [list(p) for p in parts_list]
        info['graph_count_check'] = 'partitions of %d into parts >=3 个数 = %d' % (n, len(parts_list))
        per_pair['(%d,%d)' % (n, k)] = info
        for r in res:
            if r['p3'] is not True:
                counterexamples.append({'pair': '(%d,%d)' % (n, k), 'edges': r['edges'],
                                        'p3': r['p3']})

    # ---- B: 正例 n=4m-1, k=2m ----
    pos = {}
    # m=2: (7,4) 用 C7 的补图
    n, k = 7, 4
    g7 = complement(n, cycle_union(n, [7]))
    pos['m=2_n7_k4'] = {'n': n, 'k': k, 'deg': degrees(n, g7), 'p3': p3_test(n, g7),
                        'connected': is_connected(n, g7), 'bridgeless': not has_bridge(n, g7),
                        'edges': [list(e) for e in g7]}
    # m=3: (11,6) Z_11 上连接集 {±1,±2,±3}
    n, k = 11, 6
    g11 = circulant(n, [1, -1, 2, -2, 3, -3])
    pos['m=3_n11_k6'] = {'n': n, 'k': k, 'deg': degrees(n, g11), 'p3': p3_test(n, g11),
                         'connected': is_connected(n, g11), 'bridgeless': not has_bridge(n, g11),
                         'edges': [list(e) for e in g11]}
    print('PROGRESS: ' + json.dumps({'block': 'positive_examples', 'pos': {kk: {x: v[x] for x in ('n', 'k', 'p3', 'connected', 'bridgeless')} for kk, v in pos.items()}, 'sec': round(time.time() - T0, 2)}, ensure_ascii=False), flush=True)
    for kk, v in pos.items():
        if v['p3'] is not True:
            counterexamples.append({'pair': kk, 'edges': v['edges'], 'p3': v['p3']})

    # ---- C: 抽样（不是穷举） ----
    sampling = {}
    for (n, k, cap_sec, cap_graphs) in ((10, 6, 40.0, 60), (11, 6, 40.0, 60), (12, 7, 40.0, 60)):
        t_start = time.time()
        seen = set()
        res = []
        while len(res) < cap_graphs and time.time() - t_start < cap_sec:
            g = random_regular(n, k)
            if g is None:
                continue
            key = tuple(g)
            if key in seen:
                continue
            seen.add(key)
            if not is_connected(n, g) or has_bridge(n, g):
                continue
            r = p3_test(n, g)
            res.append({'p3': r, 'edges': [list(e) for e in g] if r is False else None})
        ntrue = sum(1 for x in res if x['p3'] is True)
        nfalse = sum(1 for x in res if x['p3'] is False)
        nnone = sum(1 for x in res if x['p3'] is None)
        info = {'pair': '(%d,%d)' % (n, k), 'kind': 'random_sampling_not_exhaustive',
                'graphs': len(res), 'p3_true': ntrue, 'p3_false': nfalse, 'p3_unknown': nnone,
                'sec': round(time.time() - t_start, 2)}
        print('PROGRESS: ' + json.dumps(info, ensure_ascii=False), flush=True)
        per_pair['(%d,%d)' % (n, k)] = info
        sampling['(%d,%d)' % (n, k)] = info
        for x in res:
            if x['p3'] is not True:
                counterexamples.append({'pair': '(%d,%d)' % (n, k), 'edges': x['edges'], 'p3': x['p3']})

    # ---- 汇总 ----
    if counterexamples:
        result = 'refutes'
    elif any(v.get('p3_unknown') for v in per_pair.values()):
        result = 'inconclusive'
    else:
        result = 'supports'
    out = {
        'result': result,
        'bound': {'n_max': 13, 'k_max': 7, 'band': 'n/2 < k < 2n/3',
                  'pairs_fully_enumerated': ['(7,4)', '(8,5)'],
                  'pairs_sampled_not_exhaustive': ['(10,6)', '(11,6)', '(12,7)'],
                  'pairs_with_no_graph_nk_odd': ['(9,5)', '(13,7)']},
        'strategy': 'complement-reduction (k-regular on n <-> (n-1-k)-regular) + 2-regular cycle-type '
                    'partition enumeration for (7,4)/(8,5); circulant construction for the (4m-1,2m) family; '
                    'configuration-model random sampling for the three dense pairs; complete consistency '
                    'backtracking for p(G)=3 on every graph',
        'scaling': {kk: {'sec': v['sec'], 'graphs': v['graphs'], 'complete': v.get('graphs_complete', False)}
                    for kk, v in per_pair.items()},
        'per_pair': per_pair,
        'positive_examples': {kk: {x: v[x] for x in ('n', 'k', 'p3', 'connected', 'bridgeless')} for kk, v in pos.items()},
        'counterexamples': counterexamples,
        'note': '只有 (7,4) 与 (8,5) 是完备枚举；(10,6)/(11,6)/(12,7) 是抽样，不能当穷尽。'
                'p(G)=3 的判定对每张图都是完备回溯（相容循环三角形覆盖全部顶点），不是启发式。',
    }
    if counterexamples:
        out['counterexample'] = counterexamples[0]
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
