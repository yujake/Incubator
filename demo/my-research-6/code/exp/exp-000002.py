#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 号数值实验（v2，修 v1 的 TypeError 崩溃）：D 的下界构造在全部可行 (n,k) 上的图性质核验。

情形 A（n = 2m 偶，2 <= k <= m）:
  X = {x_0..x_{m-1}}, Y = {y_0..y_{m-1}},
  E = {(x_i, y_j) : (j-i) mod m in {0,...,k-1}} = B(m,k)   （k-正则二部图）
情形 B（n = 2m+1 奇, n >= 5, k 偶, 2 <= k <= m）:
  起点 B(m,k) 在 X∪Y 上（2m 个顶点）；然后
  (i)   删 (x_i, y_i), i = 0..k-1;
  (ii)  加 (y_{2t}, y_{2t+1}), t = 0..k/2-1;
  (iii) 加新顶点 v 并连到 x_0..x_{k-1}.

检查项:
  C1 简单（无自环、无重边、端点均在顶点集、顶点不重复）
  C2 每个顶点度数 = k
  C3 连通（BFS 覆盖全部 n 个顶点）
  C4 无桥（逐条边删除后 BFS 仍连通 <=> 该边不是桥）
  C5 邻域为独立集（情形 A：存在某顶点；情形 B：取 v）
  另: |V| = n, |E| = nk/2

v2 与 v1 的唯一差别：bfs_connected 的起点改用 next(iter(verts))，因为 C3/C4 传入的是
顶点集 set（v1 里 verts[0] 对 set 触发 TypeError，exit_code=1）。检查逻辑本身未放宽。

程序只做暴力枚举，不引用任何图论库，不把待检命题当前提。
"""

import json
import time


def build_case_A(m, k):
    """B(m,k): 顶点 X∪Y, 边 (x_i, y_j) 当 (j-i) mod m in {0..k-1}。"""
    verts = [("x", i) for i in range(m)] + [("y", j) for j in range(m)]
    edges = []
    for i in range(m):
        for d in range(k):
            j = (i + d) % m
            edges.append((("x", i), ("y", j)))
    return verts, edges


def build_case_B(m, k):
    """n = 2m+1: B(m,k) 上删 k 条对角边、加 k/2 条 Y 内边、加顶点 v 连 x_0..x_{k-1}。"""
    verts, edges = build_case_A(m, k)
    to_del = set(frozenset([("x", i), ("y", i)]) for i in range(k))
    edges = [e for e in edges if frozenset(e) not in to_del]
    for t in range(k // 2):
        edges.append((("y", 2 * t), ("y", 2 * t + 1)))
    verts = verts + [("v", 0)]
    for i in range(k):
        edges.append((("x", i), ("v", 0)))
    return verts, edges


def adjacency(verts, edges):
    adj = {v: set() for v in verts}
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    return adj


def bfs_connected(adj, verts):
    """BFS 从 verts 里任一顶点出发，返回是否覆盖全部顶点。

    入参 verts 可能是 set 也可能是 list ⇒ 用 next(iter(...)) 取起点（v1 的崩溃点）。
    """
    if not verts:
        return True
    start = next(iter(verts))
    seen = {start}
    stack = [start]
    while stack:
        u = stack.pop()
        for w in adj[u]:
            if w not in seen:
                seen.add(w)
                stack.append(w)
    return len(seen) == len(verts)


def neighborhood_independent(adj, v):
    """N(v) 是否为独立集：邻域内任意两点不邻接（等价于 v 不在任何三角形里）。"""
    nb = list(adj[v])
    for a in range(len(nb)):
        for b in range(a + 1, len(nb)):
            if nb[b] in adj[nb[a]]:
                return False
    return True


def check_graph(verts, edges, n, k, mode):
    failed = []
    vset = set(verts)

    # C1 简单
    c1 = len(vset) == len(verts)
    seen = set()
    duplicate = 0
    selfloop = 0
    for a, b in edges:
        if a == b:
            selfloop += 1
        if a not in vset or b not in vset:
            c1 = False
        key = frozenset([a, b])
        if key in seen:
            duplicate += 1
        seen.add(key)
    c1 = bool(c1 and selfloop == 0 and duplicate == 0)
    if not c1:
        failed.append("C1")

    adj = adjacency(verts, edges)

    # C2 k-正则
    deg = {v: len(adj[v]) for v in vset}
    c2 = all(deg[v] == k for v in vset)
    deg_bad = [str(v) for v in vset if deg[v] != k]
    if not c2:
        failed.append("C2")

    # C3 连通
    c3 = bfs_connected(adj, vset)
    if not c3:
        failed.append("C3")

    # C4 无桥：逐条边删除后仍连通
    c4 = True
    bridge_witness = None
    bridge_checked = 0
    for a, b in edges:
        bridge_checked += 1
        adj2 = {v: set(s) for v, s in adj.items()}
        adj2[a].discard(b)
        adj2[b].discard(a)
        if not bfs_connected(adj2, vset):
            c4 = False
            bridge_witness = "%s-%s" % (a, b)
            break
    if not c4:
        failed.append("C4")

    # C5 邻域独立
    if mode == "B":
        c5 = neighborhood_independent(adj, ("v", 0))
        witness = "v"
    else:
        c5 = False
        witness = None
        for v in verts:
            if neighborhood_independent(adj, v):
                c5 = True
                witness = "%s%d" % (v[0], v[1])
                break
    if not c5:
        failed.append("C5")

    c6 = (len(vset) == n)
    c7 = (len(edges) == n * k // 2)
    if not c6:
        failed.append("|V|!=n")
    if not c7:
        failed.append("|E|!=nk/2")

    return {
        "n": n,
        "k": k,
        "mode": mode,
        "V": len(vset),
        "E": len(edges),
        "C1": c1,
        "C2": c2,
        "C3": c3,
        "C4": c4,
        "C5": c5,
        "C5_witness": witness,
        "deg_bad_sample": deg_bad[:5],
        "bridge_edges_checked": bridge_checked,
        "bridge_witness": bridge_witness,
        "pass": len(failed) == 0,
        "failed": failed,
    }


def main():
    t_start = time.time()
    detail = []
    summary = []
    failures = []
    total_pairs = 0
    total_edges_deleted = 0
    max_pair_sec = 0.0
    max_pair = None

    for n in range(4, 61):
        pairs_n = 0
        fail_n = 0
        for k in range(2, n // 2 + 1):
            if (n * k) % 2 != 0:
                continue
            if n % 2 == 0:
                m = n // 2
                verts, edges = build_case_A(m, k)
                mode = "A"
            else:
                if n < 5:
                    continue
                if k % 2 != 0:
                    continue
                m = (n - 1) // 2
                if k > m:
                    continue
                verts, edges = build_case_B(m, k)
                mode = "B"
            t_pair = time.time()
            rec = check_graph(verts, edges, n, k, mode)
            dt = time.time() - t_pair
            total_edges_deleted += rec["bridge_edges_checked"]
            if dt > max_pair_sec:
                max_pair_sec = dt
                max_pair = [n, k]
            total_pairs += 1
            pairs_n += 1
            if not rec["pass"]:
                fail_n += 1
                failures.append({"n": n, "k": k, "mode": mode, "failed": rec["failed"]})
            if n <= 20:
                detail.append(rec)
        summary.append({"n": n, "pairs": pairs_n, "fail": fail_n})
        print("PROGRESS: " + json.dumps({
            "n": n,
            "pairs_so_far": total_pairs,
            "fail_so_far": len(failures),
            "elapsed_sec": round(time.time() - t_start, 3),
        }), flush=True)

    for rec in detail:
        print("DETAIL: " + json.dumps(rec, ensure_ascii=False), flush=True)

    result = "supports" if not failures else "refutes"
    elapsed = round(time.time() - t_start, 3)
    repro = {
        "result": result,
        "bound": ("n in [4,60]；对每个 n 取全部 k in [2, n//2] 且 n*k 为偶的参数对 —— "
                  "共 %d 个 (n,k) 对，全覆盖（每个参数对都建图并检查全部项），非抽样" % total_pairs),
        "strategy": ("brute force：逐 (n,k) 按定义确定性建图；C1 边表查自环/重边/端点；"
                     "C2 逐顶点度数；C3 BFS 全顶点覆盖；C4 逐条边删除后 BFS 判连通"
                     "（<=> 该边不是桥）；C5 邻域两两邻接检查"),
        "scaling": {
            "pairs_total": total_pairs,
            "edges_deleted_and_retested": total_edges_deleted,
            "elapsed_total_sec": elapsed,
            "max_pair_sec": round(max_pair_sec, 4),
            "max_pair": max_pair,
            "cost_model": ("每个 (n,k) 至多做 |E| = nk/2 次 BFS，每次 O(|V|+|E|)，"
                           "故单个参数对最坏 O(|E|*(|V|+|E|))；n=60,k=30 时 |E|=900"),
            "summary_n_gt_20": [s for s in summary if s["n"] > 20],
        },
        "counts": {
            "pairs_total": total_pairs,
            "pairs_passed": total_pairs - len(failures),
            "pairs_failed": len(failures),
            "detail_rows_n_le_20": len(detail),
        },
        "detail_n_le_20": detail,
        "design": ("程序设计思路：直接按两条构造的定义建图（情形 A 用二部邻接 (j-i) mod m in {0..k-1}；"
                   "情形 B 在 B(m,k) 上删 k 条对角边、加 k/2 条 Y 内边、加顶点 v 连 x_0..x_{k-1}），"
                   "不做随机抽样、不做同构筛除；每个 (n,k) 图都独立重建后逐项检查。检查器为暴力实现"
                   "（边表 + 邻接集 + BFS），不调用任何图论库，也不使用待检命题的任何结论，"
                   "因此不存在把结论当前提的循环。"),
        "completeness": (
            "完备性三条："
            "(1) 搜索空间 = 全参数域 {(n,k): 4<=n<=60, 2<=k<=n//2, nk 偶}，每个参数对唯一确定一张图"
            "（构造是确定性的，无随机、无自由参数），程序对每个参数对都建图并检查全部项，无抽样、无跳档；"
            "(2) 逐边删边判连通 <=> 无桥：G 连通时，边 e 是桥当且仅当 G-e 的连通分支数增加，"
            "而 G-e 顶点集不变，故等价于 G-e 不连通；程序对全部 |E| 条边逐条删除并 BFS，"
            "恰好在同一次枚举里判定无桥（不需要另跑桥算法）；"
            "(3) 邻域独立 <=> 顶点不含于任何三角形：若 u,w in N(v) 且 u~w，则 v,u,w 构成三角形；"
            "反之任一含 v 的三角形 {v,u,w} 给出 u,w in N(v) 且 u~w。两方向一一对应（只差次序），"
            "所以『N(v) 是独立集』与『v 不属于任何三角形』等价；"
            "边界处理：n=4 只有 k=2 一档（B(2,2)=C4，由程序覆盖）；n=5 只有 k=2 一档（情形 B，取 v）；"
            "n 奇且 k 奇时 nk 为奇、按题设不属于可行域，程序显式跳过并计数；"
            "n 的下界 4 与上界 60 都在程序里以循环端点写死，没有『取一段代表』的裁剪。"),
    }
    if failures:
        repro["counterexample"] = failures[0]
    print("REPRO_RESULT: " + json.dumps(repro, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
