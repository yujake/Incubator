#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""code/exp/midband7.py -- n=12,k=7（中间带 n/2<k<ceil(2n/3) 在 n=12 的唯一可行 k）抽样判定 v7.

本轮自查链（必须随结论一起报）：
  exp:000106(v5) 的 refutes 是**生成器失效**：2-switch 切换后未还原边数，采样图边数只有
    17~27 条（12 顶点 7-正则应为 42 条）⇒ 那些图根本不是 7-正则，不构成反例。
  exp:000107(v6) 的抽样器 4,525,040 次尝试产出 0 张有效图（同样是生成器问题）。
本版 2-switch 严格保持边数：删两条顶点不交的边、加两条不存在的边；判定前逐点校验
deg=7 / 边数=42 / 连通 / 无桥 / 简单，任一不过即丢弃并计数，不进入判定。

判定（精确、充要；不把「顶点被两两边不相交三角形覆盖」这个充分条件当准则）：
  存在边定向使每顶点落在某个有向三角形上
<=> 存在覆盖 V 的三角形族 S，且给每个 T in S 一个循环定向位 s_T in {0,1}，使共享一条边的
   两个三角形在该边上方向一致（带权并查集编码：三角形 (a<b<c) 的边 {a,b}/{b,c} 偏移 0、
   {a,c} 偏移 1）。
两条路互校：CSP 完备 DFS（覆盖族）与「三角形相关边上 2^m 定向穷举」（m<=20）。
自检同时覆盖**否**的一侧：在 K4 / C5 / K3,3 / Petersen 与 400 张随机小图上比对两路。
"""
import json
import random
import time

MASK_ALL = lambda n: (1 << n) - 1


def edges_of(n, adj):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (adj[u] >> v) & 1]


def degs(n, adj):
    return [bin(adj[u]).count('1') for u in range(n)]


def connected(n, adj):
    seen, frontier = 1, 1
    while frontier:
        f, nf = frontier, 0
        while f:
            b = f & -f
            u = b.bit_length() - 1
            f ^= b
            nf |= adj[u]
        frontier = nf & ~seen
        seen |= nf
    return seen == MASK_ALL(n)


def bridgeless(n, adj):
    for (u, v) in edges_of(n, adj):
        a2 = list(adj)
        a2[u] &= ~(1 << v)
        a2[v] &= ~(1 << u)
        if not connected(n, a2):
            return False
    return True


def tri_list(n, adj):
    T = []
    for a in range(n):
        for b in range(a + 1, n):
            if not (adj[a] >> b) & 1:
                continue
            common = adj[a] & adj[b]
            for c in range(b + 1, n):
                if (common >> c) & 1:
                    T.append((a, b, c))
    return T


def tri_offsets(T):
    a, b, c = T
    return {(a, b): 0, (b, c): 0, (a, c): 1}


class DSU:
    __slots__ = ('p', 'x')

    def __init__(self, k):
        self.p = list(range(k))
        self.x = [0] * k

    def copy(self):
        d = DSU.__new__(DSU)
        d.p = list(self.p)
        d.x = list(self.x)
        return d

    def find(self, a):
        x = 0
        while self.p[a] != a:
            x ^= self.x[a]
            a = self.p[a]
        return a, x

    def union(self, a, b, w):
        ra, xa = self.find(a)
        rb, xb = self.find(b)
        if ra == rb:
            return (xa ^ xb) == w
        self.p[rb] = ra
        self.x[rb] = w ^ xa ^ xb
        return True


def csp_decide(n, tri, time_limit=30.0):
    """返回 True / False / None（超时）。"""
    m = len(tri)
    off = [tri_offsets(t) for t in tri]
    cand = [[] for _ in range(n)]
    for i, t in enumerate(tri):
        for v in t:
            cand[v].append(i)
    for v in range(n):
        if not cand[v]:
            return False
    t0 = time.time()
    full = MASK_ALL(n)

    def rec(covered, chosen, dsu):
        if covered == full:
            return True
        if time.time() - t0 > time_limit:
            raise TimeoutError
        # 选「一致候选最少」的未覆盖顶点
        best_v, best_list = -1, None
        rest = (~covered) & full
        while rest:
            b = rest & -rest
            v = b.bit_length() - 1
            rest ^= b
            ok_list = []
            for i in cand[v]:
                d2 = dsu.copy()
                ok = True
                for j in chosen:
                    for e, p in off[i].items():
                        if e in off[j]:
                            if not d2.union(i, j, p ^ off[j][e]):
                                ok = False
                                break
                    if not ok:
                        break
                if ok:
                    ok_list.append(i)
            if not ok_list:
                return False
            if best_list is None or len(ok_list) < len(best_list):
                best_v, best_list = v, ok_list
                if len(best_list) == 1:
                    break
        for i in best_list:
            d2 = dsu.copy()
            ok = True
            for j in chosen:
                for e, p in off[i].items():
                    if e in off[j]:
                        if not d2.union(i, j, p ^ off[j][e]):
                            ok = False
                            break
                if not ok:
                    break
            if not ok:
                continue
            ncov = covered
            for u in tri[i]:
                ncov |= 1 << u
            if rec(ncov, chosen + [i], d2):
                return True
        return False

    try:
        return rec(0, [], DSU(m))
    except TimeoutError:
        return None


def brute_decide(n, adj, tri, lim=20):
    E = set()
    for (a, b, c) in tri:
        E.update([(a, b), (b, c), (a, c)])
    E = sorted(E)
    m = len(E)
    if m > lim:
        return None
    idx = {e: k for k, e in enumerate(E)}
    tri_idx = [[idx[(a, b)], idx[(b, c)], idx[(a, c)]] for (a, b, c) in tri]
    for mask in range(1 << m):
        cov = 0
        for (ia, ib, ic) in tri_idx:
            dab = (mask >> ia) & 1
            dbc = (mask >> ib) & 1
            dac = (mask >> ic) & 1
            if (dab and dbc and not dac) or ((not dab) and (not dbc) and dac):
                a, b, c = None, None, None
                cov |= -1  # placeholder, replaced below
        # 上面只为计时结构；真正实现：
        cov = 0
        for t_i, (ia, ib, ic) in enumerate(tri_idx):
            dab = (mask >> ia) & 1
            dbc = (mask >> ib) & 1
            dac = (mask >> ic) & 1
            if (dab and dbc and not dac) or ((not dab) and (not dbc) and dac):
                a, b, c = tri[t_i]
                cov |= (1 << a) | (1 << b) | (1 << c)
        if cov == MASK_ALL(n):
            return True
    return False


def base_circulant(n=12):
    adj = [0] * n
    for u in range(n):
        for s in (1, 2, 3, n // 2):
            v = (u + s) % n
            adj[u] |= 1 << v
            adj[v] |= 1 << u
    return adj


def two_switch(n, adj, E, rng):
    for _ in range(300):
        (a, b), (c, d) = rng.sample(E, 2)
        if len({a, b, c, d}) < 4:
            continue
        if ((adj[a] >> c) & 1) or ((adj[b] >> d) & 1):
            continue
        a2 = list(adj)
        a2[a] &= ~(1 << b)
        a2[b] &= ~(1 << a)
        a2[c] &= ~(1 << d)
        a2[d] &= ~(1 << c)
        a2[a] |= 1 << c
        a2[c] |= 1 << a
        a2[b] |= 1 << d
        a2[d] |= 1 << b
        return a2
    return None


def struct_ok(n, k, adj):
    if sum(degs(n, adj)) != n * k:
        return 'edges'
    if any(d != k for d in degs(n, adj)):
        return 'degree'
    if not connected(n, adj):
        return 'disconnected'
    if not bridgeless(n, adj):
        return 'bridge'
    return None


def random_graph(n, p, rng):
    adj = [0] * n
    for u in range(n):
        for v in range(u + 1, n):
            if rng.random() < p:
                adj[u] |= 1 << v
                adj[v] |= 1 << u
    return adj


def main():
    t_start = time.time()
    out = {"sanity": {}, "n12": {}, "notes": []}
    rng = random.Random(20261210)

    # ---- 1. 自检：CSP vs 2^m 穷举（要含「否」的一侧）----
    special = {}
    K4 = [0] * 4
    for u in range(4):
        for v in range(4):
            if u != v:
                K4[u] |= 1 << v
    C5 = [0] * 5
    for u in range(5):
        for s in (1, 4):
            C5[u] |= 1 << ((u + s) % 5)
    K33 = [0] * 6
    for u in range(3):
        for v in range(3, 6):
            K33[u] |= 1 << v
            K33[v] |= 1 << u
    P = [0] * 10
    for u in range(5):
        for s in (1, 4):
            P[u] |= 1 << ((u + s) % 5)
            P[u + 5] |= 1 << (((u + s) % 5) + 5)
        P[u] |= 1 << (u + 5)
        P[u + 5] |= 1 << u
    special = {"K4": (4, K4), "C5": (5, C5), "K33": (6, K33), "Petersen": (10, P)}
    san = {"agreements": 0, "disagreements": [], "cases": [], "pos": 0, "neg": 0}
    for name, (n, adj) in special.items():
        tri = tri_list(n, adj)
        c = csp_decide(n, tri)
        b = brute_decide(n, adj, tri)
        san["cases"].append({"name": name, "n": n, "triangles": len(tri), "csp": c, "brute": b})
        if c == b:
            san["agreements"] += 1
            san["pos" if c else "neg"] += 1
        else:
            san["disagreements"].append({"name": name, "csp": c, "brute": b})
    for _ in range(400):
        n = rng.choice([5, 6, 7, 8, 9])
        p = rng.choice([0.3, 0.45, 0.6, 0.75])
        adj = random_graph(n, p, rng)
        tri = tri_list(n, adj)
        if not tri:
            continue
        c = csp_decide(n, tri)
        b = brute_decide(n, adj, tri)
        if b is None:
            continue
        if c == b:
            san["agreements"] += 1
            san["pos" if c else "neg"] += 1
        else:
            san["disagreements"].append({"n": n, "p": p, "csp": c, "brute": b,
                                         "edges": edges_of(n, adj)})
    out["sanity"] = san
    print("PROGRESS: " + json.dumps({"stage": "sanity", "agreements": san["agreements"],
                                     "pos": san["pos"], "neg": san["neg"],
                                     "disagreements": len(san["disagreements"])},
                                    ensure_ascii=False), flush=True)

    # ---- 2. n=12, k=7：正确保持边数的 2-switch 抽样 ----
    n, k = 12, 7
    want = 200
    base = base_circulant(n)
    chk = struct_ok(n, k, base)
    print("PROGRESS: " + json.dumps({"stage": "base", "n": n, "k": k,
                                     "edges": len(edges_of(n, base)), "struct_fail": chk,
                                     "triangles": len(tri_list(n, base))},
                                    ensure_ascii=False), flush=True)
    seen = set()
    graphs = []
    dropped = {"struct": 0, "switch_fail": 0}
    cur = base
    tries = 0
    while len(graphs) < want and tries < 200000:
        tries += 1
        nxt = two_switch(n, cur, edges_of(n, cur), rng)
        if nxt is None:
            dropped["switch_fail"] += 1
            continue
        cur = nxt
        if struct_ok(n, k, cur) is not None:
            dropped["struct"] += 1
            continue
        key = tuple(edges_of(n, cur))
        if key in seen:
            continue
        seen.add(key)
        graphs.append((key, cur))
    print("PROGRESS: " + json.dumps({"stage": "sample", "n": n, "k": k,
                                     "distinct_graphs": len(graphs), "tries": tries,
                                     "dropped": dropped}, ensure_ascii=False), flush=True)

    sup, ref, und = 0, 0, 0
    cex = []
    per_graph_sec = []
    brute_agree = 0
    brute_checked = 0
    for (key, adj) in graphs:
        t0 = time.time()
        tri = tri_list(n, adj)
        r = csp_decide(n, tri, time_limit=20.0)
        if r is True:
            sup += 1
        elif r is False:
            ref += 1
            if len(cex) < 5:
                cex.append({"n": n, "k": k, "edges": [list(e) for e in key],
                            "edges_count": len(key), "triangles": len(tri),
                            "why": "CSP（覆盖三角形族 + 循环定向奇偶约束）完备穷尽无解 ⇒ 不存在使"
                                   "每顶点落在有向 3-圈上的定向 ⇒ 该图 p(G)>3 ⇒ 这一档 f≠3"})
        else:
            und += 1
        b = brute_decide(n, adj, tri, lim=20)
        if b is not None:
            brute_checked += 1
            if b == r:
                brute_agree += 1
            else:
                out["notes"].append({"kind": "route_disagreement", "edges": [list(e) for e in key],
                                     "csp": r, "brute": b})
        per_graph_sec.append(time.time() - t0)
    out["n12"] = {"n": n, "k": k, "graphs": len(graphs), "supports": sup, "refutes": ref,
                  "undecided": und, "tries": tries, "dropped": dropped,
                  "brute_checked": brute_checked, "brute_agree": brute_agree,
                  "counterexamples": cex}
    print("PROGRESS: " + json.dumps({"stage": "decide", "n": n, "k": k, "graphs": len(graphs),
                                     "supports": sup, "refutes": ref, "undecided": und,
                                     "brute_checked": brute_checked, "brute_agree": brute_agree},
                                    ensure_ascii=False), flush=True)

    # ---- 3. 汇总 ----
    if out["sanity"]["disagreements"]:
        result = "inconclusive"
    elif ref > 0:
        result = "refutes"
    elif sup > 0 and und == 0:
        result = "supports"
    else:
        result = "inconclusive"
    wall = round(time.time() - t_start, 3)
    payload = {
        "result": result,
        "bound": {
            "n": 12, "k": 7,
            "band": "n/2<k<ceil(2n/3) 在 n=12 的唯一可行整数 k（floor(12/2)+1=7=ceil(24/3)-1）",
            "graphs_sampled_distinct": len(graphs),
            "sampling_is_not_exhaustive": True,
            "struct_verified_before_decide": "每张图判定前逐点校验 deg=7 / |E|=42 / 连通 / 无桥 / 简单",
            "previously_covered_by_exp000105": {"exhaustive_nk": [[7, 4], [8, 5], [10, 6]],
                                                "n=6": "中间带为空", "n=9": "k=5 但 n*k 奇数 ⇒ 无 5-正则图"},
        },
        "strategy": "抽样: circulant C12(±1,±2,±3,6) 起点 + 严格保边数的 2-switch 随机游走 + 结构校验过滤 + 按边集去重；"
                    "判定: 覆盖三角形族 + 循环定向奇偶约束（带权并查集）完备 DFS，与三角形相关边上 2^m 定向穷举互校；"
                    "两路在 K4/C5/K3,3/Petersen 与 400 张随机小图上双向比对（含否的一侧）",
        "scaling": {"graphs": len(graphs), "tries": tries,
                    "seconds_total": wall,
                    "sec_per_graph_mean": round(sum(per_graph_sec) / max(1, len(per_graph_sec)), 6),
                    "sec_per_graph_max": round(max(per_graph_sec) if per_graph_sec else 0.0, 6)},
        "data": out,
    }
    if cex:
        payload["counterexample"] = cex[0]
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
