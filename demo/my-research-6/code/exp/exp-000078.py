#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间密度带 n=13..20，n/2 < k < 2n/3：有界随机/构造搜索（**抽样，不是穷举**）。

命题（可判形式）
--------------
给定 n,k（2k>n、3k<2n、k<=n-1、nk 偶）与一张 k-正则简单**连通**图 G，问：
是否存在 G 的一个定向，使**每个顶点**都落在长度 <= 3 的有向圈上？
（简单有向图没有 2-圈 => 长度 <= 3 等价于长度 = 3，即每顶点在某个有向三角形上。）

样本域（= claim 的域，严格小于「全部连通 k-正则图」）
------------------------------------------------
每个可行 (n,k)：
  * 起点 = 循环图（k 偶：跳 1..k/2；k 奇：跳 1..(k-1)/2 与 n/2），保证 k-正则简单；
  * 每个样本 = 从循环图出发做 SWAP_FACTOR*|E| 次双边交换后的图
    （**链式随机采样**，不是 i.i.d. 均匀抽样 —— 这一点在结论里必须写明）；
  * 共 PER_CELL 个样本；BFS 单独筛连通，不连通者不进判定、单独计数。
=> claim 的域 = 本次实际抽样并判定过的那些连通图，不是全部连通 k-正则图。

判定
----
每顶点可选「经过它的一条有向三角形」（两条循环定向之一），跨顶点的选择必须在共享边上
一致。该 CSP 与「存在合格定向」精确等价（正向：任取一个合格定向，每顶点取它的一条
有向三角形；反向：一致的见证并起来就是一个合格定向，其余边任取）。回溯带节点上限；
解出后用独立见证核验器逐顶点复核；判 unsolvable 者用相反顶点顺序重搜一次，
两次都在未触上限的情况下穷尽，才算完备的否定结论。
"""
import json
import random
import time

PER_CELL = 24
SWAP_FACTOR = 10
NODE_CAP = 200000
N_LO, N_HI = 13, 20


def feasible_cells():
    out = []
    for n in range(N_LO, N_HI + 1):
        for k in range(1, n):
            if 2 * k > n and 3 * k < 2 * n and (n * k) % 2 == 0:
                out.append((n, k))
    return out


def circulant_adj(n, k):
    if k % 2 == 0:
        steps = list(range(1, k // 2 + 1))
    else:
        if n % 2:
            return None
        steps = list(range(1, (k - 1) // 2 + 1)) + [n // 2]
    A = [set() for _ in range(n)]
    for v in range(n):
        for s in steps:
            u = (v + s) % n
            if u == v:
                return None
            A[v].add(u)
            A[u].add(v)
    for v in range(n):
        if len(A[v]) != k:
            return None
    return A


def norm(u, v):
    return (u, v) if u < v else (v, u)


def swap_chain(A0, n, rng, rounds):
    A = [set(a) for a in A0]
    edges = [norm(u, v) for u in range(n) for v in A[u] if u < v]
    for _ in range(rounds):
        m = len(edges)
        if m < 2:
            break
        i = rng.randrange(m)
        j = rng.randrange(m)
        if i == j:
            continue
        a, b = edges[i]
        c, d = edges[j]
        if rng.random() < 0.5:
            c, d = d, c
        if len({a, b, c, d}) < 4:
            continue
        if d in A[a] or c in A[b]:
            continue
        A[a].discard(b); A[b].discard(a)
        A[c].discard(d); A[d].discard(c)
        A[a].add(d); A[d].add(a)
        A[c].add(b); A[b].add(c)
        edges[i] = norm(a, d)
        edges[j] = norm(c, b)
    return A


def edge_list(A, n):
    es = []
    for u in range(n):
        for v in A[u]:
            if u < v:
                es.append((u, v))
    return es


def connected(A, n):
    seen = [False] * n
    stack = [0]
    seen[0] = True
    cnt = 1
    while stack:
        v = stack.pop()
        for u in A[v]:
            if not seen[u]:
                seen[u] = True
                cnt += 1
                stack.append(u)
    return cnt == n


def witness_domains(n, A):
    doms = [[] for _ in range(n)]
    for v in range(n):
        nb = sorted(A[v])
        for i in range(len(nb)):
            u = nb[i]
            for j in range(i + 1, len(nb)):
                w = nb[j]
                if w in A[u]:
                    doms[v].append({norm(v, u): (v, u), norm(u, w): (u, w), norm(w, v): (w, v)})
                    doms[v].append({norm(v, w): (v, w), norm(w, u): (w, u), norm(u, v): (u, v)})
    return doms


def csp_solve(n, doms, cap, reverse=False):
    for v in range(n):
        if not doms[v]:
            return "unsolvable", None, 0
    order = sorted(range(n), key=lambda v: (len(doms[v]), v), reverse=reverse)
    nodes = [0]
    capped = [False]
    assign = {}

    def conflict(d1, d2):
        for kk, dr in d1.items():
            if kk in d2 and d2[kk] != dr:
                return True
        return False

    def bt(idx, avail):
        if idx == n:
            return True
        v = order[idx]
        for wi in avail[v]:
            nodes[0] += 1
            if nodes[0] > cap:
                capped[0] = True
                return False
            dv = doms[v][wi]
            ok = True
            for j in range(idx):
                u = order[j]
                if conflict(dv, doms[u][assign[u]]):
                    ok = False
                    break
            if not ok:
                continue
            assign[v] = wi
            newav = {}
            dead = False
            for j in range(idx + 1, n):
                u = order[j]
                vals = [wj for wj in avail[u] if not conflict(dv, doms[u][wj])]
                if not vals:
                    dead = True
                    break
                newav[u] = vals
            if not dead and bt(idx + 1, newav):
                return True
            del assign[v]
        return False

    ok = bt(0, {v: list(range(len(doms[v]))) for v in order})
    if ok:
        return "solvable", [doms[v][assign[v]] for v in range(n)], nodes[0]
    if capped[0]:
        return "unknown", None, nodes[0]
    return "unsolvable", None, nodes[0]


def verify_witness(n, A, wit):
    if wit is None:
        return False
    dirn = {}
    for dv in wit:
        for kk, dr in dv.items():
            if kk in dirn and dirn[kk] != dr:
                return False
            dirn[kk] = dr
    for v in range(n):
        found = False
        nb = sorted(A[v])
        for i in range(len(nb)):
            u = nb[i]
            for j in range(i + 1, len(nb)):
                w = nb[j]
                if w not in A[u]:
                    continue
                if (dirn.get(norm(v, u)) == (v, u) and dirn.get(norm(u, w)) == (u, w)
                        and dirn.get(norm(w, v)) == (w, v)):
                    found = True
                    break
                if (dirn.get(norm(v, w)) == (v, w) and dirn.get(norm(w, u)) == (w, u)
                        and dirn.get(norm(u, v)) == (u, v)):
                    found = True
                    break
            if found:
                break
        if not found:
            return False
    return True


def main():
    cells = feasible_cells()
    t_all = time.time()
    per_n_sec = {}
    scaling_cells = []
    tot = {"samples": 0, "connected": 0, "disconnected": 0, "solvable": 0,
           "unsolvable": 0, "unknown": 0, "capped": 0, "witness_bad": 0}
    counterexample = None

    for (n, k) in cells:
        t0 = time.time()
        rng = random.Random(1000000 + 100 * n + k)
        base = circulant_adj(n, k)
        if base is None:
            print("PROGRESS: %s" % json.dumps({"n": n, "k": k, "skip": "no_circulant_base"}), flush=True)
            continue
        m_edges = len(edge_list(base, n))
        rounds = SWAP_FACTOR * max(1, m_edges)
        stat = {"n": n, "k": k, "sampled": 0, "connected": 0, "disconnected": 0,
                "solvable": 0, "unsolvable": 0, "unknown": 0, "capped": 0, "witness_bad": 0}
        for s in range(PER_CELL):
            G = base if s == 0 else swap_chain(base, n, rng, rounds)
            stat["sampled"] += 1
            if not connected(G, n):
                stat["disconnected"] += 1
                continue
            stat["connected"] += 1
            doms = witness_domains(n, G)
            st, wit, nodes = csp_solve(n, doms, NODE_CAP)
            if st == "solvable" and not verify_witness(n, G, wit):
                stat["witness_bad"] += 1
                st = "unknown"
            if st == "unsolvable":
                st2, _w2, nodes2 = csp_solve(n, doms, NODE_CAP, reverse=True)
                if st2 == "unknown":
                    st = "unknown"
                    stat["capped"] += 1
                else:
                    st = "unsolvable"
            if st == "unknown":
                stat["unknown"] += 1
                stat["capped"] += 1
            else:
                stat[st] += 1
            if st == "unsolvable" and counterexample is None:
                counterexample = {
                    "n": n, "k": k, "sample_index": s,
                    "edges": edge_list(G, n),
                    "why": "per-vertex directed-triangle CSP exhausted (both vertex orders, no node-cap hit) => no orientation puts every vertex on a directed cycle of length <= 3",
                }
        dt = time.time() - t0
        per_n_sec[str(n)] = round(per_n_sec.get(str(n), 0.0) + dt, 3)
        scaling_cells.append({"n": n, "k": k, "edges": m_edges, "swap_rounds": rounds,
                              "sec": round(dt, 3), **{x: stat[x] for x in
                              ("sampled", "connected", "disconnected", "solvable",
                               "unsolvable", "unknown")}})
        for x in ("sampled", "connected", "disconnected", "solvable", "unsolvable", "unknown", "capped", "witness_bad"):
            tot[x] += stat[x]
        print("PROGRESS: %s" % json.dumps({"n": n, "k": k, "t": round(dt, 3), **{x: stat[x] for x in
              ("sampled", "connected", "disconnected", "solvable", "unsolvable", "unknown")}}, ensure_ascii=False), flush=True)

    if counterexample is not None:
        result = "refutes"
    elif tot["connected"] > 0 and tot["unsolvable"] == 0 and tot["unknown"] == 0 and tot["witness_bad"] == 0:
        result = "supports"
    else:
        result = "inconclusive"

    out = {
        "result": result,
        "bound": {
            "domain": "n=%d..%d, 2k>n, 3k<2n, k<=n-1, nk even" % (N_LO, N_HI),
            "cells": cells,
            "cells_done": len(scaling_cells),
            "per_cell_samples": PER_CELL,
            "sampler": "circulant base + double-edge-swap chain (SWAP_FACTOR=%d x |E| rounds per sample); chained, NOT i.i.d. uniform" % SWAP_FACTOR,
            "connectivity_filter": "BFS; disconnected graphs counted separately and NOT judged => claim domain = sampled connected k-regular graphs only",
            "decision": "per-vertex directed-triangle witness CSP, complete backtracking, node cap %d; solutions independently witness-verified; unsolvable re-searched with reversed vertex order; unknown when node cap hit" % NODE_CAP,
            "sampling": "NOT exhaustive",
        },
        "totals": tot,
        "strategy": "circulant_base+double_edge_swap_chain | connectivity_filter | witness_CSP(complete, node-cap)+independent verifier",
        "scaling": {"per_n_sec": per_n_sec, "cells": scaling_cells, "total_sec": round(time.time() - t_all, 3)},
        "counterexample": counterexample,
    }
    print("REPRO_RESULT: %s" % json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
