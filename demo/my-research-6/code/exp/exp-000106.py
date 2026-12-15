#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""code/exp/midband5.py -- n=12,k=7 抽样判定实验（E 复算版 v5）.

背景：中间带 n/2 < k < ceil(2n/3)。n=12 时该带内唯一可行整数 k = 7（floor(12/2)+1 = 7 =
ceil(2*12/3)-1）。exp:000105 的抽样器（configuration model）在 n=12,k=7 上 accepted=0
⇒ 那一档零覆盖。本脚本用「circulant 起点 + 2-switch 随机游走」把这一档真正抽到，并对每张图
做精确判定；**抽样不是穷举**，结果只作 strong_conjecture 档的旁证。

判定目标（每张 G：12 顶点、连通、无桥、7-正则简单图）：是否存在边定向，使每个顶点都落在
长度 3 的有向圈上。

精确判据（充要）：存在覆盖 V 的三角形族 S 与每个三角形 T 的循环定向位 s_T in {0,1}，使共享
一条边的两个三角形在该边上方向一致。记 T=(a<b<c)，d_{uv}=0 表示 u->v：
  d_ab = s_T, d_bc = s_T, d_ac = 1 xor s_T。
这些是 s_T 上的线性（奇偶）约束 ⇒ 加权并查集判可满足；覆盖用完备 DFS（每次挑候选最少的
未覆盖顶点）。判定为真后按**定义**独立复核：落成完整定向，逐顶点查「存在有向 3-圈经过它」。
"""
import json
import random
import sys
import time

sys.setrecursionlimit(100000)


def adj_of(n, edges):
    adj = [0] * n
    for a, b in edges:
        adj[a] |= 1 << b
        adj[b] |= 1 << a
    return adj


def edge_list(n, adj):
    return [(a, b) for a in range(n) for b in range(a + 1, n) if (adj[a] >> b) & 1]


def degs(n, adj):
    return [bin(adj[v]).count("1") for v in range(n)]


def connected(n, adj):
    seen = fr = 1
    while fr:
        nf = 0
        f = fr
        while f:
            v = (f & -f).bit_length() - 1
            f &= f - 1
            nf |= adj[v]
        nf &= ~seen
        seen |= nf
        fr = nf
    return seen == (1 << n) - 1


def bridgeless(n, adj):
    if not connected(n, adj):
        return False
    for (a, b) in edge_list(n, adj):
        a2 = list(adj)
        a2[a] &= ~(1 << b)
        a2[b] &= ~(1 << a)
        if not connected(n, a2):
            return False
    return True


def triangles(n, adj):
    T = []
    for a in range(n):
        for b in range(a + 1, n):
            if not (adj[a] >> b) & 1:
                continue
            com = adj[a] & adj[b]
            for c in range(b + 1, n):
                if (com >> c) & 1:
                    T.append((a, b, c))
    return T


def tpar(T):
    a, b, c = T
    return [((a, b), 0), ((b, c), 0), ((a, c), 1)]


class Par:
    __slots__ = ("p", "r", "x")

    def __init__(self, k):
        self.p = list(range(k))
        self.r = [0] * k
        self.x = [0] * k

    def find(self, a):
        p, x = self.p, self.x
        if p[a] == a:
            return a, 0
        r, px = self.find(p[a])
        p[a] = r
        x[a] ^= px
        return r, x[a]

    def union(self, a, b, w):
        ra, xa = self.find(a)
        rb, xb = self.find(b)
        if ra == rb:
            return (xa ^ xb) == w
        if self.r[ra] < self.r[rb]:
            ra, rb = rb, ra
            xa, xb = xb, xa
        self.p[rb] = ra
        self.x[rb] = xa ^ xb ^ w
        if self.r[ra] == self.r[rb]:
            self.r[ra] += 1
        return True

    def copy(self):
        q = Par.__new__(Par)
        q.p = self.p[:]
        q.r = self.r[:]
        q.x = self.x[:]
        return q


def decide(n, adj, node_limit=2000000):
    """返回 (verdict, chosen, nodes)：verdict True/False/None(节点超限=弃权)。"""
    T = triangles(n, adj)
    m = len(T)
    if n > 0 and m == 0:
        return False, None, 0
    et = {}
    for i, t in enumerate(T):
        for (e, p) in tpar(t):
            et.setdefault(e, []).append((i, p))
    vt = [[] for _ in range(n)]
    for i, t in enumerate(T):
        for v in t:
            vt[v].append(i)
    nodes = [0]

    def dfs(covered, chosen, chosen_set, par):
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise TimeoutError
        if covered == (1 << n) - 1:
            return chosen, par
        bestv, bestc = -1, None
        for v in range(n):
            if (covered >> v) & 1:
                continue
            cand = [i for i in vt[v] if i not in chosen_set]
            if bestc is None or len(cand) < len(bestc):
                bestv, bestc = v, cand
            if not cand:
                return None
        for i in bestc:
            par2 = par.copy()
            ok = True
            for (e, p) in tpar(T[i]):
                for (j, pj) in et.get(e, ()):
                    if j in chosen_set:
                        if not par2.union(i, j, p ^ pj):
                            ok = False
                            break
                if not ok:
                    break
            if not ok:
                continue
            t = T[i]
            nc = covered | (1 << t[0]) | (1 << t[1]) | (1 << t[2])
            res = dfs(nc, chosen + (i,), chosen_set | {i}, par2)
            if res is not None:
                return res
        return None

    try:
        res = dfs(0, (), frozenset(), Par(m))
    except TimeoutError:
        return None, None, nodes[0]
    if res is None:
        return False, None, nodes[0]
    chosen, par = res
    return True, (chosen, par), nodes[0]


def build_and_verify(n, adj, sol):
    """按定义独立复核：把选中的三角形落成定向，其余边任取，逐顶点查有向 3-圈。"""
    chosen, par = sol
    T = triangles(n, adj)
    d = {}
    for i in chosen:
        t = T[i]
        root, s = par.find(i)
        for (e, p) in tpar(t):
            d[e] = s ^ p

    def orient(u, w):
        e = (u, w) if u < w else (w, u)
        b = d.get(e, 0)
        return (b == 0) if u < w else (b == 1)

    bad = []
    for v in range(n):
        ok = False
        for a in range(n):
            if a == v or not ((adj[v] >> a) & 1):
                continue
            if not orient(v, a):
                continue
            for b in range(n):
                if b == v or b == a or not ((adj[a] >> b) & 1):
                    continue
                if not ((adj[b] >> v) & 1):
                    continue
                if orient(a, b) and orient(b, v):
                    ok = True
                    break
            if ok:
                break
        if not ok:
            bad.append(v)
    return bad


def base_graph(n):
    edges = set()
    for i in range(n):
        for dd in (1, 2, 3):
            j = (i + dd) % n
            edges.add((min(i, j), max(i, j)))
    for i in range(n // 2):
        edges.add((i, i + n // 2))
    return frozenset(edges)


def two_switch(edges, rng):
    E = list(edges)
    for _ in range(300):
        e1, e2 = rng.sample(E, 2)
        a, b = e1
        c, dd = e2
        if len({a, b, c, dd}) < 4:
            continue
        if rng.random() < 0.5:
            new = ((min(a, c), max(a, c)), (min(b, dd), max(b, dd)))
        else:
            new = ((min(a, dd), max(a, dd)), (min(b, c), max(b, c)))
        if any(x == y for x, y in new):
            continue
        if all(x in edges for x in new):
            continue
        s2 = set(edges)
        s2.discard(e1)
        s2.discard(e2)
        s2.update(new)
        return frozenset(s2)
    return None


def main():
    t0 = time.time()
    n, k = 12, 7
    lo, hi = n // 2 + 1, -((-2 * n) // 3) - 1
    band = [kk for kk in range(1, n) if 2 * kk > n and kk < -((-2 * n) // 3)]
    print("PROGRESS: " + json.dumps({"stage": "band", "n": n, "band": band,
                                     "note": "n=12 中间带唯一可行 k"}), flush=True)
    rng = random.Random(20261210)
    cur = base_graph(n)
    adj = adj_of(n, cur)
    print("PROGRESS: " + json.dumps({"stage": "base", "degrees": degs(n, adj),
                                     "regular": all(x == k for x in degs(n, adj)),
                                     "connected": connected(n, adj),
                                     "bridgeless": bridgeless(n, adj),
                                     "triangles": len(triangles(n, adj))}), flush=True)
    accepted = {}
    tries = 0
    target = 300
    while len(accepted) < target and tries < 60000:
        tries += 1
        nxt = two_switch(cur, rng)
        if nxt is None:
            continue
        cur = nxt
        if tries % 3:
            continue
        a2 = adj_of(n, cur)
        if not connected(n, a2) or not bridgeless(n, a2):
            continue
        accepted[cur] = a2
    print("PROGRESS: " + json.dumps({"stage": "sample", "distinct_edge_sets": len(accepted),
                                     "tries": tries}), flush=True)

    sec_per = []
    res = {"supports": 0, "refutes": 0, "undecided": 0}
    cex = []
    und = []
    for idx, (key, a2) in enumerate(sorted(accepted.items())):
        ts = time.time()
        verdict, sol, nodes = decide(n, a2)
        dt = time.time() - ts
        sec_per.append(round(dt, 4))
        if verdict is True:
            bad = build_and_verify(n, a2, sol)
            if bad:
                res["undecided"] += 1
                und.append({"why": "solution failed independent verification", "uncovered": bad,
                            "edges": [list(e) for e in key]})
            else:
                res["supports"] += 1
        elif verdict is False:
            res["refutes"] += 1
            cex.append({"n": n, "k": k, "edges": [list(e) for e in key],
                        "why": "完备 DFS（覆盖三角形族 + 循环定向奇偶约束）穷尽无解 ⇒ 不存在使每点落在"
                               "有向 3-圈上的定向 ⇒ 该图 p(G) > 3 ⇒ f(n,k) != 3",
                        "csp_nodes": nodes})
        else:
            res["undecided"] += 1
            und.append({"why": "node limit", "csp_nodes": nodes, "edges": [list(e) for e in key]})
        if (idx + 1) % 50 == 0:
            print("PROGRESS: " + json.dumps({"stage": "decide", "done": idx + 1,
                                             "partial": res,
                                             "sec_so_far": round(time.time() - t0, 2)}), flush=True)

    if res["refutes"] > 0:
        result = "refutes"
    elif res["undecided"] > 0:
        result = "inconclusive"
    elif res["supports"] > 0:
        result = "supports"
    else:
        result = "inconclusive"

    payload = {
        "result": result,
        "bound": {"n": n, "k": k, "mid_band": [lo, hi], "band_by_definition": band,
                  "graphs_sampled_distinct": len(accepted), "tries": tries,
                  "mode": "sampled (NOT exhaustive): circulant C12(+-1,+-2,+-3,6) 起点 + 2-switch 随机游走",
                  "sampling_is_not_proof": True},
        "strategy": "抽样: 2-switch 随机游走（保持 7-正则）+ 连通/无桥过滤 + 按边集去重; "
                    "判定: 覆盖三角形族 + 循环定向奇偶约束（加权并查集）的完备 DFS，"
                    "判真后落成完整定向并按定义逐顶点复核有向 3-圈",
        "scaling": {"graphs": len(accepted),
                    "seconds_total": round(time.time() - t0, 2),
                    "sec_per_graph_mean": round(sum(sec_per) / max(1, len(sec_per)), 4),
                    "sec_per_graph_max": max(sec_per) if sec_per else None},
        "data": {"counts": res, "counterexamples": cex, "undecided_detail": und[:5],
                 "band_note": "n=12 中间带 floor(12/2)+1=7 .. ceil(24/3)-1=7 ⇒ 唯一 k=7"},
    }
    if cex:
        payload["counterexample"] = cex[0]
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
