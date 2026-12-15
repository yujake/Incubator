#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H* 约束图底图的小 n 穷举/反例搜索 v2（E，纯 Python，无第三方依赖）

定义（照 source/paper/refactored/sec_1_2.tex 与 sec_3_4.tex）：
  * G 为 n 顶点 k-正则简单图，k>n/2、k<=n-1，n 奇时 k 偶（握手引理）；逐张核连通与无桥。
  * 对每个顶点 v，在含 v 的三角形中取 lambda(T)=(z,-x) 字典序极小者 T_v
    （T={x,y,z}, x<y<z；平局先按 y 小；另在 tie='max_y' 下复算做敏感性核对）。
  * 共享一条边 e 的两个三角形：角色同为 AB/AC/BC，或一 AB 一 BC -> S-边（同标号）；
    一方 AC、另一方 AB/BC -> O-边（反标号）。
  * 收缩 S-连通分量得商图 H*；O-边为 H* 的有向边（AC 侧 -> AB/BC 侧）。

v2 相对 v1（exp:000027）的三处改动，都是修 V 机械会审指出的缺陷：
  (a) 搜索下界补到 n=3（n=3,k=2 即 K3，是无桥 2-正则图）；上界仍 n=9，n=10 未覆盖。
  (b) 搜索宇宙 = **全部标号图**：lambda(T)=(z,-x) 依赖顶点标号，命题的实例是带标号的图，
      只查同构类代表会漏掉「某个标号下才出现的反例」；同构类数只作报告参考，不用于判定。
  (c) REPRO_RESULT.readings 给出三档读数的显式计数与两种入度口径（多重边 / 去重邻居）。

输出协议：每个 (n,k) 一行 `PROGRESS: {...}`；结束一行 `REPRO_RESULT: {...}`
（行首就是这五个字加冒号，后面直接跟一个单行 JSON 对象）。
"""

import itertools
import json
import time
from collections import deque

NMIN, NMAX = 3, 9
MODE = "undirected_cycle"   # 被判定的命题：H* 底图不含无向圈


# ---------------------------------------------------------------- 枚举
def enumerate_regular(n, k, handle):
    """枚举 n 顶点 k-正则简单图的全部**标号**实现，每个恰好一次。"""
    deg = [0] * n
    nbr = [0] * n

    def rec(i):
        if i == n:
            handle(tuple(nbr))
            return
        need = k - deg[i]
        if need < 0:
            return
        cand = [j for j in range(i + 1, n)
                if not ((nbr[i] >> j) & 1) and deg[j] < k]
        if need > len(cand):
            return
        for comb in itertools.combinations(cand, need):
            for j in comb:
                nbr[i] |= 1 << j
                nbr[j] |= 1 << i
                deg[i] += 1
                deg[j] += 1
            ok = True
            stubs = 0
            for j in range(i + 1, n):
                r = k - deg[j]
                if r < 0:
                    ok = False
                    break
                stubs += r
            if ok and stubs % 2 == 0:
                cap = 0
                for a in range(i + 1, n):
                    if deg[a] >= k:
                        continue
                    for b in range(a + 1, n):
                        if deg[b] < k and not ((nbr[a] >> b) & 1):
                            cap += 1
                if stubs <= 2 * cap:
                    rec(i + 1)
            for j in comb:
                nbr[i] &= ~(1 << j)
                nbr[j] &= ~(1 << i)
                deg[i] -= 1
                deg[j] -= 1

    rec(0)


def edge_list(n, nbr):
    out = []
    for i in range(n):
        m = nbr[i]
        for j in range(i + 1, n):
            if (m >> j) & 1:
                out.append([i, j])
    return out


def is_connected(n, nbr):
    seen = 1
    stack = [0]
    while stack:
        u = stack.pop()
        m = nbr[u] & ~seen
        while m:
            b = m & -m
            v = b.bit_length() - 1
            m ^= b
            seen |= b
            stack.append(v)
    return seen == (1 << n) - 1


def is_bridgeless(n, nbr):
    edges = edge_list(n, nbr)
    if len(edges) < n:          # 连通无桥 => 每条边都在圈上 => |E| >= n
        return False
    for (a, b) in edges:
        nb = list(nbr)
        nb[a] &= ~(1 << b)
        nb[b] &= ~(1 << a)
        if not is_connected(n, tuple(nb)):
            return False
    return True


# ---------------------------------------------------------- H* 构造
def all_triangles(n, nbr):
    tris = []
    for a in range(n):
        na = nbr[a]
        for b in range(a + 1, n):
            if not ((na >> b) & 1):
                continue
            common = na & nbr[b]
            for c in range(b + 1, n):
                if (common >> c) & 1:
                    tris.append((a, b, c))
    return tris


def lam_key(t, tie):
    x, y, z = t
    if tie == "max_y":
        return (z, -x, -y)
    return (z, -x, y)


def analyze(n, nbr, tie="min_y"):
    """按论文定义构造 H*，返回三档读数所需的全部原始量。"""
    tris = all_triangles(n, nbr)
    if not tris:
        return {"ok": False, "why": "no_triangle"}
    Tv = []
    for v in range(n):
        cand = [t for t in tris if v in t]
        if not cand:
            return {"ok": False, "why": "vertex_in_no_triangle"}
        Tv.append(min(cand, key=lambda t: lam_key(t, tie)))

    def roles(t):
        x, y, z = t
        return {(x, y): "AB", (x, z): "AC", (y, z): "BC"}

    S = []
    O = []
    for i in range(n):
        Ri = roles(Tv[i])
        for j in range(i + 1, n):
            Rj = roles(Tv[j])
            for e, ri in Ri.items():
                rj = Rj.get(e)
                if rj is None:
                    continue
                if ri == rj or (ri == "AB" and rj == "BC") or (ri == "BC" and rj == "AB"):
                    S.append((i, j, e, ri, rj))
                else:
                    if ri == "AC":
                        O.append((i, j, e, ri, rj))
                    else:
                        O.append((j, i, e, rj, ri))

    # S-连通分量（并查集）
    par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    for (i, j, _e, _ri, _rj) in S:
        a, b = find(i), find(j)
        if a != b:
            par[a] = b
    class_of = [find(v) for v in range(n)]
    groups = {}
    for v in range(n):
        groups.setdefault(class_of[v], []).append(v)
    roots = sorted(groups)
    cid = {r: t for t, r in enumerate(roots)}
    m = len(roots)

    adj = [set() for _ in range(m)]
    outdeg = [0] * m
    indeg_multi = [0] * m
    indeg_simple = [set() for _ in range(m)]
    selfloops = 0
    lam_viol = 0
    O_edges = []
    pair_count = {}
    for (i, j, e, ri, rj) in O:
        ci, cj = cid[class_of[i]], cid[class_of[j]]
        O_edges.append({"src_tri": i, "dst_tri": j,
                        "edge": [e[0], e[1]],
                        "src_role": ri, "dst_role": rj,
                        "src_class": ci, "dst_class": cj})
        if not (lam_key(Tv[i], tie) < lam_key(Tv[j], tie)):
            lam_viol += 1
        if ci == cj:
            selfloops += 1
            continue
        adj[ci].add(cj)
        adj[cj].add(ci)
        outdeg[ci] += 1
        indeg_multi[cj] += 1
        indeg_simple[cj].add(ci)
        key = (min(ci, cj), max(ci, cj))
        pair_count[key] = pair_count.get(key, 0) + 1
    parallel_pairs = sum(1 for x in pair_count.values() if x > 1)

    def find_cycle():
        visited = [False] * m
        in_stack = [False] * m
        stack = []
        pos = {}
        found = [None]

        def dfs(u):
            visited[u] = True
            in_stack[u] = True
            pos[u] = len(stack)
            stack.append(u)
            for w in sorted(adj[u]):
                if not visited[w]:
                    if dfs(w):
                        return True
                elif in_stack.get(w, False):
                    found[0] = stack[pos[w]:] + [w]
                    return True
            stack.pop()
            in_stack[u] = False
            return False

        for s in range(m):
            if not visited[s] and dfs(s):
                return found[0]
        return None

    cycle_path = find_cycle()
    has_undirected_cycle = cycle_path is not None or selfloops > 0

    # 二分（底线，自环不算二分）
    color = [None] * m
    odd = selfloops > 0
    for s in range(m):
        if color[s] is not None:
            continue
        color[s] = 0
        dq = deque([s])
        while dq:
            u = dq.popleft()
            for w in sorted(adj[u]):
                if color[w] is None:
                    color[w] = 1 - color[u]
                    dq.append(w)
                elif color[w] == color[u]:
                    odd = True

    return {
        "ok": True,
        "Tv": [list(t) for t in Tv],
        "lam": [list(lam_key(t, tie)) for t in Tv],
        "S": [{"i": i, "j": j, "edge": [e[0], e[1]], "role_i": ri, "role_j": rj}
              for (i, j, e, ri, rj) in S],
        "O": O_edges,
        "classes": [sorted(groups[r]) for r in roots],
        "class_of_triangle": [cid[c] for c in class_of],
        "hstar_nodes": m,
        "hstar_oedges": len(O_edges),
        "max_indeg_multi": max(indeg_multi) if m else 0,
        "max_indeg_simple": max((len(s) for s in indeg_simple), default=0),
        "max_outdeg": max(outdeg) if m else 0,
        "indeg_multi": indeg_multi,
        "indeg_simple": [sorted(s) for s in indeg_simple],
        "has_undirected_cycle": has_undirected_cycle,
        "cycle_path": cycle_path,
        "bipartite": not odd,
        "odd_cycle": odd,
        "selfloops": selfloops,
        "lam_violation": lam_viol,
        "parallel_pairs": parallel_pairs,
    }


# ------------------------------------------------------------- 主流程
def main():
    t_start = time.time()
    per_case = []
    cycle_hits = []
    odd_hits = []
    hist_multi = {}
    hist_simple = {}
    tie_sensitive = []
    filtered = {"disconnected": 0, "with_bridge": 0, "no_triangle": 0}
    lam_total = 0
    selfloop_graphs = 0
    parallel_graphs = 0
    total_labeled = 0

    for n in range(NMIN, NMAX + 1):
        for k in range(1, n):
            if 2 * k <= n:
                continue
            if n % 2 == 1 and k % 2 == 1:
                continue
            t_case = time.time()
            st = {"n": n, "k": k, "labeled": 0, "analyzed": 0,
                  "with_undirected_cycle": 0, "with_odd_cycle": 0,
                  "max_indeg_multi_max": 0}

            def handle(nbr, n=n, k=k, st=st):
                st["labeled"] += 1
                if not is_connected(n, nbr):
                    filtered["disconnected"] += 1
                    return
                if not is_bridgeless(n, nbr):
                    filtered["with_bridge"] += 1
                    return
                res = analyze(n, nbr, tie="min_y")
                if not res["ok"]:
                    filtered["no_triangle"] += 1
                    return
                st["analyzed"] += 1
                hist_multi[res["max_indeg_multi"]] = hist_multi.get(res["max_indeg_multi"], 0) + 1
                hist_simple[res["max_indeg_simple"]] = hist_simple.get(res["max_indeg_simple"], 0) + 1
                st["max_indeg_multi_max"] = max(st["max_indeg_multi_max"], res["max_indeg_multi"])
                if res["lam_violation"]:
                    nonlocal_lam[0] += res["lam_violation"]
                if res["selfloops"]:
                    selfloop_graphs_local[0] += 1
                if res["parallel_pairs"]:
                    parallel_local[0] += 1
                if res["has_undirected_cycle"]:
                    st["with_undirected_cycle"] += 1
                    cycle_hits.append({"n": n, "k": k, "edges": edge_list(n, nbr), "res": res})
                if res["odd_cycle"]:
                    st["with_odd_cycle"] += 1
                    odd_hits.append({"n": n, "k": k, "edges": edge_list(n, nbr), "res": res})
                # 平局敏感性：n<=8 全查；n=9 只在出现圈/奇圈时查（省时，报告里写明口径）
                if n <= 8 or res["has_undirected_cycle"] or res["odd_cycle"]:
                    alt = analyze(n, nbr, tie="max_y")
                    if alt["ok"] and (alt["has_undirected_cycle"] != res["has_undirected_cycle"]
                                      or alt["bipartite"] != res["bipartite"]):
                        tie_sensitive.append({"n": n, "k": k, "edges": edge_list(n, nbr)})

            nonlocal_lam = [0]
            selfloop_graphs_local = [0]
            parallel_local = [0]
            enumerate_regular(n, k, handle)
            lam_total += nonlocal_lam[0]
            selfloop_graphs += selfloop_graphs_local[0]
            parallel_graphs += parallel_local[0]
            st["sec"] = round(time.time() - t_case, 3)
            total_labeled += st["labeled"]
            per_case.append(st)
            print("PROGRESS: " + json.dumps(st, ensure_ascii=False), flush=True)

    def minimal(hits):
        if not hits:
            return None
        return min(hits, key=lambda r: (r["n"], r["k"], len(r["edges"]),
                                        r["res"]["hstar_nodes"], r["res"]["hstar_oedges"]))

    cyc_min = minimal(cycle_hits)
    odd_min = minimal(odd_hits)

    if MODE == "undirected_cycle":
        result = "refutes" if cyc_min else "supports"
    elif MODE == "bipartite":
        result = "refutes" if odd_min else "supports"
    else:
        result = "inconclusive"

    counterexample = None
    pick = cyc_min if MODE == "undirected_cycle" else odd_min
    if pick:
        r = pick["res"]
        counterexample = {
            "n": pick["n"], "k": pick["k"],
            "graph_edges": pick["edges"],
            "graph_degrees": [sum(1 for e in pick["edges"] if v in e) for v in range(pick["n"])],
            "Tv_table": [{"v": v, "triangle": r["Tv"][v], "lambda": r["lam"][v]}
                         for v in range(pick["n"])],
            "S_edges": r["S"],
            "O_edges": r["O"],
            "S_classes": r["classes"],
            "class_of_triangle": r["class_of_triangle"],
            "cycle_path": r["cycle_path"],
            "max_indeg_multi": r["max_indeg_multi"],
            "max_indeg_simple": r["max_indeg_simple"],
            "bipartite": r["bipartite"],
            "odd_cycle": r["odd_cycle"],
            "selfloops": r["selfloops"],
        }

    payload = {
        "result": result,
        "claim_mode": MODE,
        "bound": ("n=3..9 的全部可行 (n,k)（k>n/2、k<=n-1、n 奇则 k 偶），"
                  "搜索宇宙 = 全部标号图（不是同构类代表：lambda 依赖标号）；n=10 未覆盖"),
        "strategy": ("degree-constrained lexicographic backtracking（标号完全枚举，不重不漏）"
                     "→ 逐张核连通/无桥 → 每张图按论文定义构造 T_v、S/O-边、收缩得 H*"
                     "→ 判无向圈 / 奇圈 / 二分 / 两种入度口径；同构类数只作报告参考"),
        "search_space": ("n=3..9 的可行 (n,k) 全部可行档："
                         "labeled 总数 = 本 REPRO_RESULT.scaling.total_labeled；"
                         "逐档标号图数见 scaling.per_case"),
        "scaling": {
            "per_case": per_case,
            "total_labeled": total_labeled,
            "total_sec": round(time.time() - t_start, 3),
        },
        "readings": {
            "undirected_cycle_graphs": len(cycle_hits),
            "odd_cycle_graphs": len(odd_hits),
            "max_indeg_histogram_multi": {str(a): b for a, b in sorted(hist_multi.items())},
            "max_indeg_histogram_simple": {str(a): b for a, b in sorted(hist_simple.items())},
            "lambda_monotonicity_violations": lam_total,
            "selfloop_graphs": selfloop_graphs,
            "graphs_with_parallel_oedges": parallel_graphs,
            "tie_break_sensitive_graphs": tie_sensitive,
            "filtered": filtered,
        },
        "witness_table": [{
            "n": c["n"], "k": c["k"],
            "labeled_graphs": c["labeled"],
            "analyzed": c["analyzed"],
            "graphs_with_undirected_cycle": c["with_undirected_cycle"],
            "graphs_with_odd_cycle": c["with_odd_cycle"],
            "max_indeg_multi_max": c["max_indeg_multi_max"],
        } for c in per_case],
        "counterexample": counterexample,
    }
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
