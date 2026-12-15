#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间密度带 n=13..20, n/2 < k < 2n/3：有界随机/构造搜索（**抽样，不是穷举**）。

命题（可判形式）
--------------
给定 n,k（2k>n、3k<2n、k<=n-1、nk 偶）与一张 k-正则简单**连通**图 G，问：
是否存在 G 的一个定向，使**每个顶点**都落在长度 <= 3 的有向圈上？
（简单有向图没有 2-圈 => 长度 <= 3 等价于长度 = 3，即每顶点在某个有向三角形上。）

样本域（= claim 的域，严格小于「全部连通 k-正则图」）
------------------------------------------------
每个可行 (n,k)：
  * 起点 = 循环图（k 偶：跳 1..k/2；k 奇且 n 偶：跳 1..(k-1)/2 与 n/2）；
  * 每个样本 = 上一张做 SWAP_FACTOR*|E| 次双边交换后的图（链式随机采样，不是 i.i.d. 均匀抽样）；
  * 共 PER_CELL 个样本；BFS 单独筛连通，不连通者不进判定、单独计数。

判定（同一把尺：每顶点需落在有向三角形上）
-----------
(a) 必要前提：某顶点不在任何三角形上 => 不可能，直接判 unsolvable（完备：无三角形就无有向三角形）；
(b) 完备回溯：按「候选见证数」升序排顶点，逐顶点选一个三角形见证（固定 3 条边的方向），
    冲突即剪，无解则回退 —— 这是对「见证选择」的全枚举，没有丢解的剪枝；
    节点数超过 NODE_CAP 记 unknown（不许当无解，也不许当有解）；
(c) 找到解后独立复核：在最终定向上逐顶点检查确有一个有向三角形（见证复核，不信任搜索器的自报）。
"""
import json
import random
import sys
import time

PER_CELL = 20
SWAP_FACTOR = 6
NODE_CAP = 300000


# ---------------- 图构造 ----------------
def circulant(n, k):
    offs = list(range(1, k // 2 + 1))
    if k % 2 == 1:
        assert n % 2 == 0
        offs.append(n // 2)
    E = set()
    for v in range(n):
        for d in offs:
            u = (v + d) % n
            E.add((min(v, u), max(v, u)))
    return E


def degrees(n, E):
    d = [0] * n
    for u, v in E:
        d[u] += 1
        d[v] += 1
    return d


def swap_step(E, rng):
    """一次双边交换，保持 k-正则与简单性；成功返回 True。"""
    El = list(E)
    for _ in range(30):
        i = rng.randrange(len(El))
        j = rng.randrange(len(El))
        if i == j:
            continue
        a, b = El[i]
        c, d = El[j]
        if len({a, b, c, d}) < 4:
            continue
        for (x, y), (z, w) in (((a, c), (b, d)), ((a, d), (b, c))):
            if x == y or z == w:
                continue
            e1 = (min(x, y), max(x, y))
            e2 = (min(z, w), max(z, w))
            if e1 == e2 or e1 in E or e2 in E:
                continue
            E.discard((min(a, b), max(a, b)))
            E.discard((min(c, d), max(c, d)))
            E.add(e1)
            E.add(e2)
            return True
    return False


def adj_of(n, E):
    adj = [set() for _ in range(n)]
    for u, v in E:
        adj[u].add(v)
        adj[v].add(u)
    return adj


def connected(n, adj):
    seen = {0}
    st = [0]
    while st:
        x = st.pop()
        for y in adj[x]:
            if y not in seen:
                seen.add(y)
                st.append(y)
    return len(seen) == n


# ---------------- 判定 ----------------
def ekey(u, v):
    return (u, v) if u < v else (v, u)


def candidate_witnesses(n, adj):
    """每个顶点的全部有向三角形见证；某个顶点为空 => 无解（完备）。"""
    cand = []
    for v in range(n):
        nb = sorted(adj[v])
        lst = []
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                u, w = nb[i], nb[j]
                if w in adj[u]:
                    lst.append(((v, u), (u, w), (w, v)))
                    lst.append(((v, w), (w, u), (u, v)))
        cand.append(lst)
    return cand


def complete_solve(n, cand, node_cap):
    """完备回溯：为每个顶点挑一个见证三角形，边方向冲突即剪。
    返回 (status, orient_or_None, nodes)；status in {solvable, unsolvable, unknown}。"""
    if any(len(c) == 0 for c in cand):
        return "unsolvable", None, 0
    order = sorted(range(n), key=lambda v: (len(cand[v]), v))
    assign = {}
    nodes = [0]

    def dfs(idx):
        if idx == n:
            return True
        nodes[0] += 1
        if nodes[0] > node_cap:
            raise RuntimeError("node_cap")
        v = order[idx]
        for wit in cand[v]:
            newk = []
            ok = True
            for (a, b) in wit:
                kk = ekey(a, b)
                prev = assign.get(kk)
                if prev is not None:
                    if prev != (a, b):
                        ok = False
                        break
                else:
                    newk.append((kk, (a, b)))
            if not ok:
                continue
            for kk, dr in newk:
                assign[kk] = dr
            if dfs(idx + 1):
                return True
            for kk, _ in newk:
                del assign[kk]
        return False

    try:
        res = dfs(0)
    except RuntimeError:
        return "unknown", None, nodes[0]
    if res:
        return "solvable", dict(assign), nodes[0]
    return "unsolvable", None, nodes[0]


def verify_witness(n, adj, E, orient):
    """独立复核：在 orient（未定的边任取一侧）下逐顶点找有向三角形。"""
    full = {}
    for (u, v) in E:
        kk = ekey(u, v)
        full[kk] = orient.get(kk, (u, v))
    for v in range(n):
        found = False
        for u in adj[v]:
            if full[ekey(v, u)] != (v, u):
                continue
            for w in adj[u]:
                if w == v:
                    continue
                if full[ekey(u, w)] != (u, w):
                    continue
                if w in adj[v] and full[ekey(w, v)] == (w, v):
                    found = True
                    break
            if found:
                break
        if not found:
            return False
    return True


def feasible_cells():
    cells = []
    for n in range(13, 21):
        for k in range(n // 2 + 1, (2 * n - 1) // 3 + 1):
            if k <= n - 1 and (n * k) % 2 == 0:
                cells.append((n, k))
    return cells


def main():
    t0 = time.time()
    cells = feasible_cells()
    per_cell = []
    tot = {"samples": 0, "connected": 0, "disconnected": 0, "solvable": 0,
           "unsolvable": 0, "unknown": 0, "swap_fail": 0}
    refutation = None

    for (n, k) in cells:
        rng = random.Random(1000000 + 100 * n + k)
        E = circulant(n, k)
        d = degrees(n, E)
        assert all(x == k for x in d), "circulant_not_regular"
        st = {"n": n, "k": k, "samples": 0, "connected": 0, "disconnected": 0,
              "solvable": 0, "unsolvable": 0, "unknown": 0, "swap_fail": 0,
              "nodes_max": 0}
        for s in range(PER_CELL):
            if s > 0:
                m = max(1, SWAP_FACTOR * len(E))
                for _ in range(m):
                    if not swap_step(E, rng):
                        st["swap_fail"] += 1
            st["samples"] += 1
            adj = adj_of(n, E)
            if not connected(n, adj):
                st["disconnected"] += 1
                continue
            st["connected"] += 1
            cand = candidate_witnesses(n, adj)
            status, orient, nodes = complete_solve(n, cand, NODE_CAP)
            st["nodes_max"] = max(st["nodes_max"], nodes)
            if status == "solvable":
                if not verify_witness(n, adj, E, orient):
                    raise RuntimeError("witness_verify_failed n=%d k=%d" % (n, k))
                st["solvable"] += 1
            elif status == "unsolvable":
                st["unsolvable"] += 1
                if refutation is None:
                    refutation = {
                        "n": n, "k": k, "sample_index": s,
                        "edges": sorted([list(e) for e in E]),
                        "edge_count": len(E),
                        "regular": all(x == k for x in degrees(n, E)),
                        "connected": True,
                        "nodes_explored": nodes,
                        "node_cap": NODE_CAP,
                        "method": "complete backtracking over per-vertex witness triangles (no solution-losing pruning); terminated without solution below node cap",
                    }
            else:
                st["unknown"] += 1
        for key in tot:
            tot[key] += st.get(key, 0)
        per_cell.append(st)
        print("PROGRESS: " + json.dumps(st, sort_keys=True), flush=True)

    if any(r["unsolvable"] > 0 for r in per_cell) and refutation is not None:
        result = "refutes"
    elif tot["unknown"] == 0 and tot["connected"] > 0:
        result = "supports"
    else:
        result = "inconclusive"

    out = {
        "result": result,
        "bound": {
            "n": [13, 20],
            "k_band": "n/2 < k < 2n/3 (strict), k <= n-1, nk even",
            "cells": [[n, k] for (n, k) in cells],
            "cells_done": len(per_cell),
            "per_cell_samples_target": PER_CELL,
            "sampling": "circulant start + double-edge swaps (chain sampling, NOT i.i.d. uniform, NOT exhaustive)",
            "connectivity_filter": "BFS; disconnected samples counted, not judged => claim domain = sampled CONNECTED k-regular graphs only",
            "decision": "per-vertex witness backtracking, complete up to node_cap=%d; witness independently re-verified; a vertex with no triangle => unsolvable" % NODE_CAP,
            "totals": tot,
            "per_cell": per_cell,
        },
        "strategy": "chain-randomized double-edge swaps + complete witness backtracking + independent witness verification",
        "scaling": {"cells": len(cells), "samples": tot["samples"],
                    "connected_judged": tot["connected"], "runtime_sec": round(time.time() - t0, 3)},
    }
    if refutation is not None:
        out["counterexample"] = refutation
    print("REPRO_RESULT: " + json.dumps(out, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
