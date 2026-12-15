#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E-2：中间带 n/2 < k < 2n/3 的 (n,k)（n <= 13, k <= 7）上，k-正则图的 p(G)=3 判定。

判据（本程序全文用它）：
  p(G)=3  <=>  存在 E(G) 的一个定向，使每个顶点都落在某个有向三角形（有向 3-圈）上。

一条结构性事实（写进实验结论，程序里不依赖它做剪枝，只做读数）：
  若 k > n/2，则任何 n 顶点 k-正则简单图都自动连通且无桥。
    - 不连通：取一个分支，大小 s 必须 >= k+1（每点度 k 要 s-1 >= k），两支即 2(k+1) > n，矛盾；
    - 有桥 e=uv：删 e 后 u 所在那一边大小 a >= k+1（u 的 k 个邻居都在这一边），同理 b >= k+1，矛盾。
  所以本题要求的「连通、无桥」在这批 (n,k) 上是自动满足的；程序仍旧逐图复核并报读数。

枚举域：
  (n,k) ∈ {(7,4),(8,5),(10,6),(11,6),(12,7)} —— 就是 n<=13、k<=7、n/2<k<2n/3、nk 为偶数、且存在
  这样的 k-正则图的那几对（(5,3) nk 奇、(6,4) 不满足严格 <2n/3、(9,5) nk 奇、(11,7) nk 奇、
  (12,8) k>7、(13,7) nk 奇 —— 逐对说明见 REPRO_RESULT 的 excluded_pairs）。
  取补图：G 是 k-正则 <=> 补图 H 是 d-正则，d = n-1-k。这几对的 d 是 2,2,3,4,4。
   - d=2：(7,4),(8,5)。H 是圈长 >=3 的不交圈之并，由 n 的整数分拆给出 —— **完备**，且不同分拆
     给出不同构的 H（圈型是构型不变量）。
   - d>=3：(10,6),(11,6),(12,7)。**随机构造 + 双边交换 MCMC 抽样**，不是完备枚举；每对的抽样
     张数与 complete=false 都写进读数。

p(G)=3 的判定（完备回溯，超时如实记 None）：
  一个定向里被覆盖的顶点 = 落在某个「循环三角形」上的顶点。任一循环三角形由它的 3 条边定向
  唯一确定，且在同一三角形上有 2 种循环定向；两个不同三角形最多共一条边（共两条边即同一三角形），
  故约束只是「共享边上定向一致」。于是 p(G)=3  <=>  存在一族两两相容的循环三角形覆盖 V。
  回溯：每次取一个未覆盖顶点 v，枚举含 v 的三角形 × 2 种循环定向，做赋值一致性传播。
  这是完备搜索（任一可行定向里 v 必被某个循环三角形覆盖，分支覆盖了这种情形）。

输出协议：每跑完一对打一行 `PROGRESS: {...}`；最后打一行 `REPRO_RESULT: {...}`。
"""
import json
import random
import sys
import time

T0 = time.time()
BUDGET = float(sys.argv[1]) if len(sys.argv) > 1 else 900.0
rng = random.Random(20261212)

PAIRS = [(7, 4), (8, 5), (10, 6), (11, 6), (12, 7)]
EXCLUDED = [
    ("(5,3)", "nk=15 为奇数 => 不存在 3-正则图"),
    ("(6,4)", "2n/3=4，严格不等式 k<2n/3 不成立"),
    ("(9,5)", "nk=45 为奇数"),
    ("(11,7)", "nk=77 为奇数"),
    ("(12,8)", "k=8 > 7（本题 k<=7）"),
    ("(13,7)", "nk=91 为奇数"),
]
NS = 400            # d>=3 的每一对抽多少张（互不相同的有标号图）
PER_GRAPH_TL = 20.0


def edges_of(n, adj):
    out = []
    for i in range(n):
        for j in range(i + 1, n):
            if (adj[i] >> j) & 1:
                out.append((i, j))
    return out


def connected(n, adj):
    seen = 1
    stack = [0]
    while stack:
        v = stack.pop()
        nb = adj[v] & ~seen
        while nb:
            u = (nb & -nb).bit_length() - 1
            nb &= nb - 1
            seen |= 1 << u
            stack.append(u)
    return seen == (1 << n) - 1


def bridgeless(n, adj):
    for (a, b) in edges_of(n, adj):
        seen = 1 << a
        stack = [a]
        while stack:
            v = stack.pop()
            nb = adj[v] & ~seen
            while nb:
                u = (nb & -nb).bit_length() - 1
                nb &= nb - 1
                if (v == a and u == b) or (v == b and u == a):
                    continue
                seen |= 1 << u
                stack.append(u)
        if seen != (1 << n) - 1:
            return False
    return True


def triangle_list(n, adj):
    out = []
    for a in range(n):
        for b in range(a + 1, n):
            if not ((adj[a] >> b) & 1):
                continue
            for c in range(b + 1, n):
                if ((adj[a] >> c) & 1) and ((adj[b] >> c) & 1):
                    out.append((a, b, c))
    return out


def p3_eval(n, adj, tl=PER_GRAPH_TL):
    """True / False / None(超时或读不出)。"""
    tris = triangle_list(n, adj)
    tv_mask = [(1 << a) | (1 << b) | (1 << c) for (a, b, c) in tris]
    tvs = [[] for _ in range(n)]
    for idx, (a, b, c) in enumerate(tris):
        tvs[a].append(idx)
        tvs[b].append(idx)
        tvs[c].append(idx)
    if any(len(tvs[v]) == 0 for v in range(n)):
        return False, 'vertex_not_in_triangle'
    es = edges_of(n, adj)
    eidx = {e: i for i, e in enumerate(es)}
    pats = []
    for (a, b, c) in tris:
        # 顺序固定为 (a,b), (b,c), (a,c)；循环定向 <=> bits (0,0,1) 或 (1,1,0)
        pats.append((eidx[(a, b)], eidx[(b, c)], eidx[(a, c)]))
    m = len(es)
    # 快速随机定向（只用来快速确认正例；找不到不影响完备性）
    for _ in range(300):
        ori = [rng.getrandbits(1) for _ in range(m)]
        cov = 0
        for t, (ka, kb, kc) in enumerate(pats):
            x, y, z = ori[ka], ori[kb], ori[kc]
            if (x, y, z) == (0, 0, 1) or (x, y, z) == (1, 1, 0):
                cov |= tv_mask[t]
        if cov == (1 << n) - 1:
            return True, 'random_orientation'
    # 完备回溯
    sys.setrecursionlimit(10000)
    deadline = time.time() + tl
    order = sorted(range(n), key=lambda v: len(tvs[v]))
    assign = {}

    def dfs(cov):
        if time.time() > deadline:
            raise TimeoutError
        v = -1
        for u in order:
            if not ((cov >> u) & 1):
                v = u
                break
        if v < 0:
            return True
        for t in tvs[v]:
            ks = pats[t]
            for pat in ((0, 0, 1), (1, 1, 0)):
                ok = True
                for kk, dd in zip(ks, pat):
                    if kk in assign and assign[kk] != dd:
                        ok = False
                        break
                if not ok:
                    continue
                added = []
                for kk, dd in zip(ks, pat):
                    if kk not in assign:
                        assign[kk] = dd
                        added.append(kk)
                if dfs(cov | tv_mask[t]):
                    return True
                for kk in added:
                    del assign[kk]
        return False

    try:
        if dfs(0):
            return True, 'exact_sat'
        return False, 'exact_unsat'
    except TimeoutError:
        return None, 'timeout'


def gen_2regular(n, minpart=3):
    """n 的全部「每部分 >= 3」的整数分拆（非降序），每个分拆 = 一个 2-正则图的圈型。"""
    out = []

    def rec(rem, lo, acc):
        if rem == 0:
            out.append(list(acc))
            return
        for p in range(lo, rem + 1):
            if rem - p == 0 or rem - p >= p:
                acc.append(p)
                rec(rem - p, p, acc)
                acc.pop()

    rec(n, minpart, [])
    return out


def complement_of_2regular(n, cyc):
    H = [0] * n
    s = 0
    for L in cyc:
        vs = list(range(s, s + L))
        for i in range(L):
            u, w = vs[i], vs[(i + 1) % L]
            H[u] |= 1 << w
            H[w] |= 1 << u
        s += L
    full = (1 << n) - 1
    G = [full & ~H[v] & ~(1 << v) for v in range(n)]
    return G


def random_regular(n, k, max_try=20000):
    for _ in range(max_try):
        stubs = []
        for v in range(n):
            stubs.extend([v] * k)
        rng.shuffle(stubs)
        adj = [0] * n
        ok = True
        for i in range(0, len(stubs), 2):
            a, b = stubs[i], stubs[i + 1]
            if a == b or ((adj[a] >> b) & 1):
                ok = False
                break
            adj[a] |= 1 << b
            adj[b] |= 1 << a
        if ok:
            return adj
    return None


def switch_mix(n, k, adj, rounds=3000):
    adj = list(adj)
    es = edges_of(n, adj)
    for _ in range(rounds):
        if len(es) < 2:
            break
        i = rng.randrange(len(es))
        j = rng.randrange(len(es))
        if i == j:
            continue
        a, b = es[i]
        c, d = es[j]
        if len({a, b, c, d}) < 4:
            continue
        if rng.getrandbits(1):
            c, d = d, c
        if ((adj[a] >> c) & 1) or ((adj[b] >> d) & 1):
            continue
        adj[a] &= ~(1 << b)
        adj[b] &= ~(1 << a)
        adj[c] &= ~(1 << d)
        adj[d] &= ~(1 << c)
        adj[a] |= 1 << c
        adj[c] |= 1 << a
        adj[b] |= 1 << d
        adj[d] |= 1 << b
        es[i] = (a, c) if a < c else (c, a)
        es[j] = (b, d) if b < d else (d, b)
    return adj


def circulant(n, conns):
    adj = [0] * n
    for i in range(n):
        for c in conns:
            j = (i + c) % n
            if j != i:
                adj[i] |= 1 << j
                adj[j] |= 1 << i
    return adj


def check_graph(n, k, adj):
    """基本检查：k-正则、连通、无桥；返回 (读数 dict, 是否通过)。"""
    degs = [bin(adj[v]).count('1') for v in range(n)]
    ok_reg = all(x == k for x in degs)
    ok_conn = connected(n, adj)
    ok_bridge = bridgeless(n, adj)
    return {'regular': ok_reg, 'connected': ok_conn, 'bridgeless': ok_bridge}, (
        ok_reg and ok_conn and ok_bridge)


def main():
    per_pair = {}
    counterexamples = []
    unknowns_total = 0
    complete_pairs = []
    sampled_pairs = []
    for (n, k) in PAIRS:
        t0 = time.time()
        d = n - 1 - k
        info = {'n': n, 'k': k, 'complement_degree': d}
        graphs = []          # [(adj, tag)]
        if d == 2:
            parts = gen_2regular(n)
            for cyc in parts:
                graphs.append((complement_of_2regular(n, cyc), cyc))
            info['enumeration'] = ('补图为 2-正则 => 圈长>=3 的不交圈之并；按整数分拆枚举，'
                                   '完备且无重复（圈型是构型不变量）')
            info['cycle_types'] = ['+'.join(str(x) for x in cyc) for cyc in parts]
            info['complete'] = True
            complete_pairs.append((n, k))
        else:
            info['enumeration'] = ('随机构造 k-正则图（配对模型，拒绝重边/自环）+ 双边交换 MCMC 3000 步；'
                                   '**不是完备枚举**')
            info['complete'] = False
            sampled_pairs.append((n, k))
            seen = set()
            guard = 0
            while len(graphs) < NS and time.time() - t0 < 0.45 * BUDGET and guard < 200000:
                guard += 1
                base = random_regular(n, k)
                if base is None:
                    continue
                g = switch_mix(n, k, base)
                key = tuple(g)
                if key in seen:
                    continue
                seen.add(key)
                graphs.append((g, None))
        nt = nf = nu = nbad = 0
        fails = []
        tri_tot = []
        checks = {'regular': True, 'connected': True, 'bridgeless': True}
        for (g, tag) in graphs:
            ck, ok = check_graph(n, k, g)
            for kk in checks:
                checks[kk] = checks[kk] and ck[kk]
            if not ok:
                nbad += 1
                continue
            tris = triangle_list(n, g)
            tri_tot.append(len(tris))
            ver, how = p3_eval(n, g)
            if ver is True:
                nt += 1
            elif ver is False:
                nf += 1
                fails.append({'n': n, 'k': k, 'edges': edges_of(n, g), 'why': how})
            else:
                nu += 1
        info['graphs_tested'] = nt + nf + nu
        info['p3_true'] = nt
        info['p3_false'] = nf
        info['unknown'] = nu
        info['dropped_not_regular_or_not_bridgeless'] = nbad
        info['automatic_checks'] = checks
        if tri_tot:
            info['triangles_total_min'] = min(tri_tot)
            info['triangles_total_max'] = max(tri_tot)
        info['orientation_search'] = ('完备回溯：每步取未覆盖顶点 v，枚举含 v 的三角形 × 2 种循环定向，'
                                      '做共享边定向一致性传播；深度 <= n，单步分支 <= 2*#triangles(v)；'
                                      '单图时限 %s 秒，超时记 unknown' % PER_GRAPH_TL)
        info['sec'] = round(time.time() - t0, 2)
        per_pair['(%d,%d)' % (n, k)] = info
        unknowns_total += nu
        counterexamples.extend(fails)
        print('PROGRESS: ' + json.dumps({'pair': '(%d,%d)' % (n, k),
                                         'graphs': info['graphs_tested'],
                                         'p3_true': nt, 'p3_false': nf, 'unknown': nu,
                                         'complete': info['complete'],
                                         'sec': info['sec']}, ensure_ascii=False), flush=True)

    # 正例（程序自检）：n = 4m-1, k = 2m 的循环图 C_n(±1..±m)
    positives = []
    for m in (2, 3):
        n = 4 * m - 1
        k = 2 * m
        g = circulant(n, list(range(1, m + 1)) + [-c for c in range(1, m + 1)])
        ver, how = p3_eval(n, g)
        positives.append({'m': m, 'n': n, 'k': k,
                          'graph': 'circulant C_%d(±1..±%d)' % (n, m),
                          'p3': ver, 'how': how, 'edges': edges_of(n, g)})
    pos_ok = all(p['p3'] is True for p in positives)

    if counterexamples:
        result = 'refutes'
    elif not pos_ok:
        result = 'inconclusive'
    elif unknowns_total > 0:
        result = 'inconclusive'
    else:
        result = 'supports'

    out = {
        'result': result,
        'bound': {
            'n_max': 13, 'k_max': 7,
            'pairs_enumerated': ['(%d,%d)' % p for p in PAIRS],
            'complete_pairs': ['(%d,%d)' % p for p in complete_pairs],
            'sampled_pairs': ['(%d,%d)' % p for p in sampled_pairs],
            'sample_size_per_sampled_pair': NS,
            'excluded_pairs': EXCLUDED,
        },
        'strategy': 'complement reduction (d = n-1-k = 2 closed-form; d>=3 pairing-model + double-edge-swap '
                    'MCMC sampling) + complete consistency backtracking for p(G)=3',
        'scaling': {p: {'sec': v['sec'], 'graphs': v['graphs_tested'], 'complete': v['complete']}
                    for p, v in per_pair.items()},
        'per_pair': per_pair,
        'positive_controls': positives,
        'unknowns_total': unknowns_total,
        'counterexamples': counterexamples,
        'note': ('(7,4),(8,5) 完备；(10,6),(11,6),(12,7) 是抽样（每对 %d 张互不相同的有标号图），'
                 '所以这几对的判定分布是「抽样分布」，不是全集分布。' % NS),
    }
    if counterexamples:
        out['counterexample'] = counterexamples[0]
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
