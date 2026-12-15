#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(工具探路) 用「谱键分桶 + 桶内精确彩色同构」去重的 d-正则简单图生成器。

为什么换键：前面几版用 Weisfeiler-Leman 颜色多重集作分桶键，而 WL 对**正则图**恒为平凡
（全同色），所以桶等于整层 —— 桶内两两精确同构判定把时间吃光（(12,4) 1500s/2400s 超时）。
这里改用**着色邻接矩阵的谱**（对角元 = 顶点颜色：已定完的顶点记 0，自由顶点记 1+当前度）
作分桶键：同构的着色图必给同一谱（sound），谱不完备只会让桶变大（慢），桶内仍然用精确
彩色同构 iso_colored 逐个比对 ⇒ 不丢解、也不把不同构的图并掉。

这不是数学断言：只回答「生成器在重头 (n,d) 上要多久、逐层剩多少代表、同构类数是否等于
文献值 16 / 59 / 266 / 94 / 1547」。
输出：逐层 PROGRESS + 最后一行 REPRO_RESULT。
"""
import itertools
import json
import time

import numpy as np

EXPECT = {(9, 4): 16, (10, 4): 59, (11, 4): 266, (12, 3): 94, (12, 4): 1547}


def adj_sets(n, edges):
    adj = [set() for _ in range(n)]
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    return adj


def feasible(n, d, deg, start, edges):
    adj = adj_sets(n, edges)
    tot = 0
    for j in range(start, n):
        r = d - deg[j]
        if r < 0:
            return False
        if r:
            avail = 0
            for k in range(start, n):
                if k != j and deg[k] < d and k not in adj[j]:
                    avail += 1
            if r > avail:
                return False
            tot += r
    if tot % 2:
        return False
    slots = 0
    for a in range(start, n):
        if deg[a] >= d:
            continue
        for b in range(a + 1, n):
            if deg[b] < d and b not in adj[a]:
                slots += 2
    return tot <= slots


def spectrum_key(n, edges, deg, start):
    M = np.zeros((n, n), dtype=float)
    for a, b in edges:
        M[a, b] = 1.0
        M[b, a] = 1.0
    for v in range(n):
        M[v, v] = float(1 + deg[v]) if v >= start else 0.0
    w = np.linalg.eigvalsh(M)
    return tuple(round(float(x), 5) for x in w)


def iso_colored(n, e1, d1, e2, d2, start):
    """精确判定：是否存在保持「已定完/自由」分区与各顶点度数的置换。"""
    if len(e1) != len(e2):
        return False
    a1 = adj_sets(n, e1)
    a2 = adj_sets(n, e2)
    c1 = [0 if v < start else 1 + d1[v] for v in range(n)]
    c2 = [0 if v < start else 1 + d2[v] for v in range(n)]
    if sorted(c1) != sorted(c2):
        return False
    s1 = [(c1[v], len(a1[v]), tuple(sorted(c1[u] for u in a1[v]))) for v in range(n)]
    s2 = [(c2[v], len(a2[v]), tuple(sorted(c2[u] for u in a2[v]))) for v in range(n)]
    if sorted(s1) != sorted(s2):
        return False
    cand = {v: [u for u in range(n) if s2[u] == s1[v]] for v in range(n)}
    order = sorted(range(n), key=lambda v: (len(cand[v]), v))
    mp = {}
    used = set()

    def bt(i):
        if i == n:
            return True
        v = order[i]
        for u in cand[v]:
            if u in used:
                continue
            ok = True
            for w, uw in mp.items():
                if (w in a1[v]) != (uw in a2[u]):
                    ok = False
                    break
            if not ok:
                continue
            mp[v] = u
            used.add(u)
            if bt(i + 1):
                return True
            del mp[v]
            used.discard(u)
        return False

    return bt(0)


def gen_d_regular(n, d, progress=None):
    if d < 0 or d > n - 1 or (n * d) % 2:
        return []
    if d == 0:
        return [frozenset()]
    level = [(frozenset(), (0,) * n)]
    sizes = [1]
    for i in range(n):
        buckets = {}
        newlevel = []
        for edges, deg in level:
            need = d - deg[i]
            cand = [j for j in range(i + 1, n) if deg[j] < d]
            if need < 0 or need > len(cand):
                continue
            for S in itertools.combinations(cand, need):
                ne = set(edges)
                nd = list(deg)
                for j in S:
                    ne.add((i, j))
                    nd[i] += 1
                    nd[j] += 1
                nd = tuple(nd)
                if not feasible(n, d, nd, i + 1, ne):
                    continue
                key = spectrum_key(n, ne, nd, i + 1)
                b = buckets.get(key)
                if b is None:
                    buckets[key] = [(ne, nd)]
                    newlevel.append((frozenset(ne), nd))
                else:
                    hit = False
                    for (e2, d2) in b:
                        if iso_colored(n, ne, nd, e2, d2, i + 1):
                            hit = True
                            break
                    if not hit:
                        b.append((ne, nd))
                        newlevel.append((frozenset(ne), nd))
        level = newlevel
        sizes.append(len(level))
        if progress:
            progress(i, len(level), len(buckets))
    out = [e for (e, deg) in level]
    for (e, deg) in level:
        if any(x != d for x in deg):
            raise RuntimeError("non_regular_output")
    return out, sizes


def main():
    t0 = time.time()
    rows = []
    ok = True
    for (n, d) in [(9, 4), (10, 4), (11, 4), (12, 3), (12, 4)]:
        t1 = time.time()
        got, sizes = gen_d_regular(n, d,
                                   progress=lambda i, k, nb: print(
                                       "PROGRESS: " + json.dumps(
                                           {"n": n, "d": d, "gen_level": i, "kept": k, "buckets": nb}),
                                       flush=True))
        sec = time.time() - t1
        exp = EXPECT[(n, d)]
        rows.append({"n": n, "d": d, "expected": exp, "generated": len(got),
                     "match": len(got) == exp, "sec": round(sec, 2),
                     "level_sizes": sizes})
        if len(got) != exp:
            ok = False
        print("PROGRESS: " + json.dumps(rows[-1]), flush=True)
    payload = {
        "result": "inconclusive",
        "bound": "tool probe only (no mathematical claim): d-regular unlabeled counts",
        "strategy": "level-wise generation of d-regular graphs, bucket key = spectrum of colored "
                    "adjacency matrix, exact colored isomorphism inside bucket",
        "scaling": {("%d,%d" % (r["n"], r["d"])): r["sec"] for r in rows},
        "all_counts_match": ok,
        "detail": rows,
        "total_sec": round(time.time() - t0, 2),
    }
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
