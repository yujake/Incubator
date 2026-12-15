#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E-2b：中间带 n/2 < k < 2n/3 的 k-正则图的 p(G)=3 判定（n<=13, k<=7）。

判据（全文用它）：p(G)=3  <=>  存在 E(G) 的一个边定向，使每个顶点都落在某个有向三角形上。

本脚本只做两件它能做完整的事，并把做不到的边界写清：

A. 完整枚举（无标号意义下穷尽、不重不漏）两对 (n,k)：(7,4) 与 (8,5)。
   方法：k > n/2 时改用补图 —— G 是 n 顶点 k-正则 <=> 补图 Gc 是 (n-1-k)-正则。
   (7,4) 的补图是 7 顶点 2-正则图；(8,5) 的补图是 8 顶点 2-正则图。
   2-正则图的同构类与「n 的分拆（每部分 >= 3）」一一对应（每个部分给一个圈），
   所以 (7,4) 的类 = 分拆 {7}、{3,4} 两张；(8,5) 的类 = {8}、{3,5}、{4,4} 三张。
   这两对的枚举是穷尽的：每个无标号 2-正则图恰对应一个分拆，取补图是一一映射。
   另外复核每张图：k-正则、连通、无桥（本题要的图类）。

B. 显式正例：n = 4m-1、k = 2m 那一族取 m=2 与 m=3：
   m=2 -> 7 顶点 4-正则 circulant C7(1,2)（每个顶点连 +-1、+-2）；
   m=3 -> 11 顶点 6-正则 circulant C11(1,2,3)（每个顶点连 +-1、+-2、+-3）。
   按构造直接建图（零枚举），逐图判 p(G)=3。若程序判它不是 3，先怀疑程序。

边界（如实写，不许当已穷尽）：
   (10,6)、(11,6)、(12,7) 的完整同构类枚举本脚本不做 —— 上一轮 exp:000130 在 1200 s 上限内
   只跑到 (10,6) 206 张、(11,6) 294 张（均 p=3）就被杀掉，不完备。
   本脚本的 search_bound 只承诺 (7,4)、(8,5) 两对穷尽，其余记 incomplete（结果里点名）。

p(G)=3 的判定有两条独立的路，两条都跑并记 agree：
  1) 完备回溯（主判据）：每个未覆盖顶点枚举含它的三角形 × 两种循环定向，
     带共享边定向一致性传播；回溯遍历的是「两两相容的循环三角形集合覆盖全部顶点」，
     与「存在定向使每个顶点落在有向三角形上」等价，故完备。
  2) 暴力（只对小图，m <= 15 条边）：枚举全部 2^m 个定向逐顶点核。
  两条不一致即当失败（断言炸，exit_code != 0），不许把不一致读成 supports。

输出协议：每个 (n,k) 打一行 PROGRESS: {...}；最后打一行 REPRO_RESULT: {...}
"""
import itertools
import json
import random
import sys
import time

T_START = time.time()
random.seed(20261212)


def circ(n, jumps):
    adj = [set() for _ in range(n)]
    for i in range(n):
        for d in jumps:
            j = (i + d) % n
            adj[i].add(j)
            adj[j].add(i)
    return [sorted(s) for s in adj]


def two_reg_classes(n):
    """n 的全体分拆，每部分 >= 3（= 无标号 2-正则图的全部同构类）。"""
    res = []

    def rec(rem, hi, cur):
        if rem == 0:
            res.append(list(cur))
            return
        for p in range(min(rem, hi), 2, -1):
            cur.append(p)
            rec(rem - p, p, cur)
            cur.pop()

    rec(n, n, [])
    return res


def two_reg_graph(n, parts):
    adj = [set() for _ in range(n)]
    v = 0
    for p in parts:
        cyc = list(range(v, v + p))
        for i in range(p):
            a, b = cyc[i], cyc[(i + 1) % p]
            adj[a].add(b)
            adj[b].add(a)
        v += p
    assert v == n
    return [sorted(s) for s in adj]


def complement(n, adj):
    S = [set(a) for a in adj]
    return [sorted(j for j in range(n) if j != i and j not in S[i]) for i in range(n)]


def is_regular(n, adj, k):
    return all(len(adj[i]) == k for i in range(n))


def is_connected(n, adj):
    seen = {0}
    st = [0]
    while st:
        u = st.pop()
        for w in adj[u]:
            if w not in seen:
                seen.add(w)
                st.append(w)
    return len(seen) == n


def has_bridge(n, adj):
    edges = [(u, v) for u in range(n) for v in adj[u] if u < v]
    for (a, b) in edges:
        seen = {0}
        st = [0]
        while st:
            u = st.pop()
            for w in adj[u]:
                if (u == a and w == b) or (u == b and w == a):
                    continue
                if w not in seen:
                    seen.add(w)
                    st.append(w)
        if len(seen) != n:
            return True
    return False


def triangles(n, adj):
    S = [set(a) for a in adj]
    tris = []
    for a in range(n):
        for b in range(a + 1, n):
            if b not in S[a]:
                continue
            for c in range(b + 1, n):
                if c in S[a] and c in S[b]:
                    tris.append((a, b, c))
    return tris


def p3_backtrack(n, adj, tries=400):
    """完备回溯判 p(G)=3。返回 (bool, 方法, 三角形个数)。"""
    edges = [(u, v) for u in range(n) for v in adj[u] if u < v]
    ei = {e: i for i, e in enumerate(edges)}
    m = len(edges)
    tris = triangles(n, adj)
    if not tris:
        return False, 'no_triangle', 0
    v2t = [[] for _ in range(n)]
    for t, (a, b, c) in enumerate(tris):
        for v in (a, b, c):
            v2t[v].append(t)
    if any(not v2t[v] for v in range(n)):
        return False, 'vertex_not_in_triangle', len(tris)
    # 快路：随机定向（只用来快速确认「是」，找不到再走完备搜索）
    for _ in range(tries):
        ori = [random.getrandbits(1) for _ in range(m)]
        cov = [False] * n
        for (a, b, c) in tris:
            ka, kb, kc = ei[(a, b)], ei[(b, c)], ei[(a, c)]
            if (ori[ka], ori[kb], ori[kc]) in ((1, 1, 0), (0, 0, 1)):
                cov[a] = cov[b] = cov[c] = True
        if all(cov):
            return True, 'random', len(tris)
    # 完备回溯：变量 = 边定向（u<w 的边，(u,w)=1 表示 u->w）
    cons = []
    for (a, b, c) in tris:
        ka, kb, kc = ei[(a, b)], ei[(b, c)], ei[(a, c)]
        # 循环定向 A：a->b, b->c, c->a ；B：反向
        cons.append((a, b, c, ((ka, 1), (kb, 1), (kc, 0)), ((ka, 0), (kb, 0), (kc, 1))))
    assign = {}

    def dfs(cov):
        if all(cov):
            return True
        best = None
        for v in range(n):
            if cov[v]:
                continue
            cand = v2t[v]
            if best is None or len(cand) < len(best[1]):
                best = (v, cand)
            if len(cand) == 1:
                break
        v, cand = best
        for t in cand:
            a, b, c, A, B = cons[t]
            for orient in (A, B):
                ok = True
                for (k, d) in orient:
                    if k in assign and assign[k] != d:
                        ok = False
                        break
                if not ok:
                    continue
                new = [(k, d) for (k, d) in orient if k not in assign]
                for (k, d) in new:
                    assign[k] = d
                cov2 = list(cov)
                cov2[a] = cov2[b] = cov2[c] = True
                if dfs(cov2):
                    return True
                for (k, _) in new:
                    del assign[k]
        return False

    return dfs([False] * n), 'exact', len(tris)


def p3_bruteforce(n, adj, cap_m=15):
    """小图交叉核对：枚举全部 2^m 个定向，逐顶点核有没有落在有向三角形上。"""
    edges = [(u, v) for u in range(n) for v in adj[u] if u < v]
    m = len(edges)
    if m > cap_m:
        return None
    ei = {e: i for i, e in enumerate(edges)}
    tris = []
    for (a, b, c) in triangles(n, adj):
        tris.append((a, b, c, ei[(a, b)], ei[(b, c)], ei[(a, c)]))
    full = (1 << n) - 1
    for mask in range(1 << m):
        cov = 0
        for (a, b, c, ka, kb, kc) in tris:
            t = (((mask >> ka) & 1) << 2) | (((mask >> kb) & 1) << 1) | ((mask >> kc) & 1)
            if t == 0b110 or t == 0b001:
                cov |= (1 << a) | (1 << b) | (1 << c)
        if cov == full:
            return True
    return False


def judge(n, adj, label, edges_cap=15):
    r, how, ntri = p3_backtrack(n, adj)
    bf = p3_bruteforce(n, adj, cap_m=edges_cap)
    agree = True if bf is None else (bf == r)
    return {
        'label': label,
        'n': n,
        'edges': sum(len(a) for a in adj) // 2,
        'triangles': ntri,
        'p3': r,
        'how': how,
        'bruteforce': bf,
        'bruteforce_agree': agree,
        'deg_seq': sorted(len(a) for a in adj),
    }


def main():
    per_pair = {}
    counterexamples = []
    all_agree = True

    # A. 完整枚举两对
    for (n, k) in ((7, 4), (8, 5)):
        t0 = time.time()
        parts_list = two_reg_classes(n)
        rows = []
        for parts in parts_list:
            g2 = two_reg_graph(n, parts)
            G = complement(n, g2)
            assert is_regular(n, G, k), 'not %d-regular: n=%d parts=%s' % (k, n, parts)
            conn = is_connected(n, G)
            br = has_bridge(n, G)
            j = judge(n, G, 'complement of 2-regular cycle type %s' % (parts,))
            j['connected'] = conn
            j['has_bridge'] = br
            rows.append(j)
            if j['bruteforce_agree'] is False:
                all_agree = False
            if j['p3'] is False:
                counterexamples.append({'n': n, 'k': k, 'cycle_type_of_complement': parts,
                                        'edges': [[u, v] for u in range(n) for v in G[u] if u < v]})
        info = {
            'pair': '(%d,%d)' % (n, k),
            'enumeration': 'complement of 2-regular graphs = all %d-regular graphs on %d vertices up to iso' % (k, n),
            'cycle_types': parts_list,
            'graphs': len(rows),
            'p3_true': sum(1 for r in rows if r['p3'] is True),
            'p3_false': sum(1 for r in rows if r['p3'] is False),
            'complete': True,
            'rows': rows,
            'sec': round(time.time() - t0, 2),
        }
        per_pair['(%d,%d)' % (n, k)] = info
        print('PROGRESS: ' + json.dumps({kk: info[kk] for kk in
              ('pair', 'graphs', 'p3_true', 'p3_false', 'complete', 'sec')}, ensure_ascii=False), flush=True)

    # B. 显式正例：n=4m-1, k=2m
    t0 = time.time()
    pos = []
    for (m, n, jumps) in ((2, 7, (1, 2)), (3, 11, (1, 2, 3))):
        G = circ(n, jumps)
        k = 2 * m
        assert is_regular(n, G, k), 'circulant degree mismatch n=%d k=%d' % (n, k)
        j = judge(n, G, 'circulant C%d%s' % (n, tuple(jumps)))
        j['connected'] = is_connected(n, G)
        j['has_bridge'] = has_bridge(n, G)
        j['family'] = 'n=4m-1, k=2m with m=%d' % m
        pos.append(j)
        if j['bruteforce_agree'] is False:
            all_agree = False
        if j['p3'] is False:
            counterexamples.append({'n': n, 'k': k, 'label': j['label'],
                                    'edges': [[u, v] for u in range(n) for v in G[u] if u < v]})
    per_pair['positive_examples'] = {
        'n': 'n=4m-1, k=2m', 'graphs': len(pos),
        'p3_true': sum(1 for r in pos if r['p3'] is True),
        'p3_false': sum(1 for r in pos if r['p3'] is False),
        'complete': True, 'rows': pos, 'sec': round(time.time() - t0, 2),
    }
    print('PROGRESS: ' + json.dumps({'pair': 'positive_examples (n=4m-1,k=2m; m=2,3)',
                                     'graphs': len(pos),
                                     'p3_true': sum(1 for r in pos if r['p3'] is True),
                                     'p3_false': sum(1 for r in pos if r['p3'] is False),
                                     'complete': True}, ensure_ascii=False), flush=True)

    assert all_agree, 'backtracking 与 bruteforce 读数不一致 —— 判据不可信，不许记 supports'

    res = 'refutes' if counterexamples else 'supports'
    out = {
        'result': res,
        'bound': {
            'pairs_fully_enumerated': ['(7,4)', '(8,5)'],
            'pairs_incomplete_not_covered_here': ['(10,6)', '(11,6)', '(12,7)'],
            'n_max': 13, 'k_max': 7, 'band': 'n/2 < k < 2n/3',
            'pairs_with_no_graph': ['(9,5)', '(13,7)'],
            'why_empty_pairs': '(9,5): nk=45 odd; (13,7): nk=91 odd ⇒ 不存在 k-正则图',
        },
        'strategy': 'complement-reduction (k-regular on n <-> (n-1-k)-regular) + cycle-type partition '
                    'enumeration for 2-regular complements + complete consistency backtracking for p3 '
                    '+ brute-force cross-check over all 2^m orientations for m<=15',
        'scaling': {kk: {'sec': v.get('sec'), 'graphs': v.get('graphs')} for kk, v in per_pair.items()},
        'per_pair': per_pair,
        'counterexamples': counterexamples,
        'cross_check_all_agree': all_agree,
        'note': '只有 (7,4) 与 (8,5) 两对是同构类意义下穷尽的；(10,6)/(11,6)/(12,7) 未穷尽，'
                '如实记 incomplete，不在此脚本的 search_bound 承诺内',
    }
    if counterexamples:
        out['counterexample'] = counterexamples[0]
    print('REPRO_RESULT: ' + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
