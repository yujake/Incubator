#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
H* 约束图底图的小 n 穷举 / 反例搜索（E 的实验程序，纯 Python，不依赖 networkx）

定义来源（逐字照抄论文，见 source/paper/refactored/sec_1_2.tex, sec_3_4.tex）：
  * G 为 n 顶点 k-正则连通无桥简单图；k>n/2，k<=n-1，n 奇时 k 偶（握手引理）。
  * 对每个顶点 v，在含 v 的全部三角形中取 lambda(T)=(z,-x) 字典序极小者 T_v
    （x<y<z 为三角形排序后的三元组；平局时论文说「任选其一」，本程序默认取
     中间元 y 最小者，并在 tie='max_y' 下重算一遍做敏感性核对）。
  * 共享一条边 e 的两个三角形：角色相同或 {AB,BC} -> S-边（同标号）；
    一方 AC、另一方 AB/BC -> O-边（反标号）。
  * 收缩 S-连通分量得商图 H*；O-边为 H* 的有向边（AC 侧 -> AB/BC 侧）。

三档读数（每张图各记一份，最后汇总）：
  ① H* 底图是否含奇圈（等价于 S/O 2-SAT 实例不可满足；自环=长度 1 的奇圈）
  ② H* 底图是否含无向圈（不论奇偶）—— 直接判 lem:Hstar_DAG 里「底图不含无向圈」这一句
  ③ 每张图 H* 的最大入度分布（用来看「DAG + 入度<=2」是否足够）

输出协议：每完成一个 (n,k) 打一行 PROGRESS: {...}；结束打一行
REPRO_RESULT: {...}（行首就是这五个字加冒号，后接一个 JSON 对象，单行）。
"""

import itertools
import json
import sys
import time

# ----------------------------------------------------------------------------
# 1. k-正则简单图的完全枚举（标号意义下完全：每个标号图恰好出现一次）
# ----------------------------------------------------------------------------


def enumerate_regular(n, k, handle):
    """枚举 n 顶点 k-正则简单图的全部标号实现，每个恰好一次。

    做法：按顶点 0..n-1 依次定度。处理顶点 i 时，边 (j,i) (j<i) 已经定死，
    故只需在 {i+1..n-1} 里挑 need = k - deg[i] 个顶点连边，使 i 的度恰为 k。
    任何标号 k-正则图都由它的边集唯一决定这些选择，故不重不漏。
    """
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


# ----------------------------------------------------------------------------
# 2. 同构去重：WL 颜色细化做筛子 + 精确回溯同构判定
# ----------------------------------------------------------------------------


def wl_colors(n, nbr, rounds=5):
    col = [bin(nbr[v]).count("1") for v in range(n)]
    for _ in range(rounds):
        sig = []
        for v in range(n):
            nb = tuple(sorted(col[u] for u in range(n) if (nbr[v] >> u) & 1))
            sig.append((col[v], nb))
        order = {s: i for i, s in enumerate(sorted(set(sig)))}
        new = [order[s] for s in sig]
        if len(set(new)) == len(set(col)):
            col = new
            break
        col = new
    return col


def wl_hash(n, nbr):
    col = wl_colors(n, nbr)
    sig = []
    for v in range(n):
        nb = tuple(sorted(col[u] for u in range(n) if (nbr[v] >> u) & 1))
        sig.append((col[v], nb))
    return tuple(sorted(sig))


def iso_check(n, A, B):
    """精确同构判定（回溯，用 WL 颜色类做剪枝）。A,B 为邻接位掩码元组。"""
    ca = wl_colors(n, A)
    cb = wl_colors(n, B)
    if sorted(ca) != sorted(cb):
        return False
    order = sorted(range(n), key=lambda v: (sum(1 for u in range(n) if ca[u] == ca[v]), v))
    mapping = [-1] * n
    used = [False] * n

    def bt(idx):
        if idx == n:
            return True
        v = order[idx]
        for w in range(n):
            if used[w] or cb[w] != ca[v]:
                continue
            ok = True
            for t in range(idx):
                u = order[t]
                x = mapping[u]
                if ((A[v] >> u) & 1) != ((B[w] >> x) & 1):
                    ok = False
                    break
            if ok:
                mapping[v] = w
                used[w] = True
                if bt(idx + 1):
                    return True
                mapping[v] = -1
                used[w] = False
        return False

    return bt(0)


# ----------------------------------------------------------------------------
# 3. 图论小工具（连通 / 无桥 / 圈 / 二分）
# ----------------------------------------------------------------------------


def is_connected(n, nbr):
    if n == 0:
        return True
    seen = 1
    frontier = 1
    while frontier:
        newf = 0
        f = frontier
        while f:
            v = (f & -f).bit_length() - 1
            f &= f - 1
            newf |= nbr[v]
        newf &= ~seen
        seen |= newf
        frontier = newf
    return seen == (1 << n) - 1


def edge_list(n, nbr):
    return [(u, v) for u in range(n) for v in range(u + 1, n) if (nbr[u] >> v) & 1]


def is_bridgeless(n, nbr):
    for (u, v) in edge_list(n, nbr):
        m = list(nbr)
        m[u] &= ~(1 << v)
        m[v] &= ~(1 << u)
        if not is_connected(n, m):
            return False
    return True


def find_cycle(nodes, adj):
    """在简单无向图上找一条圈，返回节点序列（首尾相接）；无圈返回 None。"""
    for v in nodes:
        if v in adj[v]:
            return [v]
    state = {v: 0 for v in nodes}
    par = {v: None for v in nodes}
    for s in nodes:
        if state[s]:
            continue
        stack = [s]
        state[s] = 1
        while stack:
            v = stack[-1]
            advanced = False
            for w in adj[v]:
                if state[w] == 0:
                    state[w] = 1
                    par[w] = v
                    stack.append(w)
                    advanced = True
                    break
                if state[w] == 1 and w != par[v]:
                    cyc = [v]
                    u = v
                    while u != w:
                        u = par[u]
                        cyc.append(u)
                    cyc.reverse()
                    return cyc
            if not advanced:
                state[v] = 2
                stack.pop()
    return None


def bipartite(nodes, adj):
    color = {v: -1 for v in nodes}
    for v in nodes:
        if v in adj[v]:
            return False, None
    for s in nodes:
        if color[s] != -1:
            continue
        color[s] = 0
        q = [s]
        while q:
            v = q.pop()
            for w in adj[v]:
                if color[w] == -1:
                    color[w] = 1 - color[v]
                    q.append(w)
                elif color[w] == color[v]:
                    return False, (v, w)
    return True, None


# ----------------------------------------------------------------------------
# 4. H* 构造与三档读数
# ----------------------------------------------------------------------------


def all_triangles(n, nbr):
    tris = []
    for x in range(n):
        for y in range(x + 1, n):
            if not ((nbr[x] >> y) & 1):
                continue
            common = nbr[x] & nbr[y]
            for z in range(y + 1, n):
                if (common >> z) & 1:
                    tris.append((x, y, z))
    return tris


def role(t, e):
    x, y, z = t
    if e == (x, y):
        return "AB"
    if e == (x, z):
        return "AC"
    if e == (y, z):
        return "BC"
    return None


def analyze(n, nbr, tie="min_y"):
    tris = all_triangles(n, nbr)
    Tv = []
    for v in range(n):
        cands = [t for t in tris if v in t]
        if not cands:
            return {"ok": False, "reason": "vertex_without_triangle", "vertex": v}
        if tie == "min_y":
            key = lambda t: (t[2], -t[0], t[1])
        else:
            key = lambda t: (t[2], -t[0], -t[1])
        Tv.append(min(cands, key=key))

    m = len(Tv)
    S = []
    O = []
    for i in range(m):
        si = set(itertools.combinations(Tv[i], 2))
        for j in range(i + 1, m):
            sj = set(itertools.combinations(Tv[j], 2))
            for e in sorted(si & sj):
                ri = role(Tv[i], e)
                rj = role(Tv[j], e)
                if ri == rj or {ri, rj} == {"AB", "BC"}:
                    S.append({"i": i, "j": j, "edge": list(e), "role_i": ri, "role_j": rj})
                elif ri == "AC" or rj == "AC":
                    src, dst = (i, j) if ri == "AC" else (j, i)
                    O.append({"src": src, "dst": dst, "edge": list(e),
                              "role_src": role(Tv[src], e), "role_dst": role(Tv[dst], e)})
                else:  # 不可能到，留作防御
                    S.append({"i": i, "j": j, "edge": list(e), "role_i": ri, "role_j": rj})

    par = list(range(m))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    for s in S:
        ra, rb = find(s["i"]), find(s["j"])
        if ra != rb:
            par[ra] = rb
    roots = {}
    for i in range(m):
        roots.setdefault(find(i), []).append(i)
    cid = {}
    classes = []
    for idx, r in enumerate(sorted(roots, key=lambda r: min(roots[r]))):
        members = sorted(roots[r])
        classes.append(members)
        for i in members:
            cid[i] = idx

    lam = [(t[2], -t[0]) for t in Tv]
    lam_class = [min(lam[i] for i in members) for members in classes]

    # O-边 -> 商图
    selfloops = 0
    lam_violation = 0
    indeg = [0] * len(classes)
    outdeg = [0] * len(classes)
    simple_adj = {c: set() for c in range(len(classes))}
    edge_records = []
    for o in O:
        cu, cv = cid[o["src"]], cid[o["dst"]]
        edge_records.append({"from": cu, "to": cv,
                             "src_tri": o["src"], "dst_tri": o["dst"],
                             "edge": o["edge"],
                             "role_src": o["role_src"], "role_dst": o["role_dst"],
                             "lam_src": list(lam[o["src"]]), "lam_dst": list(lam[o["dst"]])})
        if not (lam[o["src"]] < lam[o["dst"]]):
            lam_violation += 1
        if cu == cv:
            selfloops += 1
            simple_adj[cu].add(cu)
        else:
            indeg[cv] += 1
            outdeg[cu] += 1
            simple_adj[cu].add(cv)
            simple_adj[cv].add(cu)

    nodes = list(range(len(classes)))
    cyc = find_cycle(nodes, simple_adj)
    bip, _conflict = bipartite(nodes, simple_adj)
    has_cycle = cyc is not None
    max_in = max(indeg) if indeg else 0
    max_out = max(outdeg) if outdeg else 0

    return {
        "ok": True,
        "Tv": [list(t) for t in Tv],
        "S": S,
        "O_edges": edge_records,
        "classes": classes,
        "lam_class": [list(x) for x in lam_class],
        "hstar_nodes": len(classes),
        "hstar_oedges": len(O),
        "selfloops": selfloops,
        "lam_violation": lam_violation,
        "has_undirected_cycle": has_cycle,
        "cycle_path": cyc,
        "bipartite": bip,
        "has_odd_cycle": not bip,
        "max_indeg": max_in,
        "max_outdeg": max_out,
        "indeg_list": indeg,
        "class_of_triangle": [cid[i] for i in range(m)],
    }


# ----------------------------------------------------------------------------
# 5. 主流程
# ----------------------------------------------------------------------------


def main(mode):
    t_start = time.time()
    NMAX = 9
    per_case = []
    cycle_hits = []
    odd_hits = []
    max_indeg_hist = {}
    lam_violations_total = 0
    selfloop_total = 0
    tie_sensitive = []
    filtered = {"disconnected": 0, "with_bridge": 0, "no_triangle": 0}
    unique_bridgeless = 0

    for n in range(4, NMAX + 1):
        for k in range(1, n):
            if 2 * k <= n:
                continue
            if n % 2 == 1 and k % 2 == 1:
                continue
            t_case = time.time()
            stats = {"n": n, "k": k, "labeled": 0, "unique": 0, "eligible": 0}
            hashes = {}

            def process(nbr_tuple, n=n, k=k, stats=stats):
                # 连通 / 无桥过滤（k>n/2 时二者理论上自动成立，这里仍逐张核）
                if not is_connected(n, nbr_tuple):
                    filtered["disconnected"] += 1
                    return
                if not is_bridgeless(n, nbr_tuple):
                    filtered["with_bridge"] += 1
                    return
                stats["eligible"] += 1
                res = analyze(n, nbr_tuple, tie="min_y")
                if not res["ok"]:
                    filtered["no_triangle"] += 1
                    return
                alt = analyze(n, nbr_tuple, tie="max_y")
                if alt["ok"] and (alt["has_undirected_cycle"] != res["has_undirected_cycle"]
                                  or alt["bipartite"] != res["bipartite"]):
                    tie_sensitive.append({"n": n, "k": k, "edges": edge_list(n, nbr_tuple)})
                rec = {
                    "n": n, "k": k,
                    "edges": edge_list(n, nbr_tuple),
                    "hstar_nodes": res["hstar_nodes"],
                    "hstar_oedges": res["hstar_oedges"],
                    "max_indeg": res["max_indeg"],
                    "max_outdeg": res["max_outdeg"],
                    "indeg_list": res["indeg_list"],
                    "has_undirected_cycle": res["has_undirected_cycle"],
                    "cycle_path": res["cycle_path"],
                    "bipartite": res["bipartite"],
                    "selfloops": res["selfloops"],
                    "lam_violation": res["lam_violation"],
                }
                max_indeg_hist[res["max_indeg"]] = max_indeg_hist.get(res["max_indeg"], 0) + 1
                if res["has_undirected_cycle"]:
                    cycle_hits.append(dict(rec, detail=res))
                if res["has_odd_cycle"]:
                    odd_hits.append(dict(rec, detail=res))

            def handle(nbr_tuple, n=n, k=k, stats=stats, hashes=hashes):
                stats["labeled"] += 1
                h = wl_hash(n, nbr_tuple)
                for rep in hashes.get(h, []):
                    if iso_check(n, nbr_tuple, rep):
                        return
                hashes.setdefault(h, []).append(nbr_tuple)
                stats["unique"] += 1
                process(nbr_tuple)

            enumerate_regular(n, k, handle)
            stats["sec"] = round(time.time() - t_case, 3)
            per_case.append(stats)
            unique_bridgeless += stats["eligible"]
            print("PROGRESS: " + json.dumps(
                {"n": n, "k": k, "labeled": stats["labeled"], "unique": stats["unique"],
                 "eligible": stats["eligible"], "sec": stats["sec"]},
                ensure_ascii=False), flush=True)

    # ---- 汇总 ----
    def minimal(hits):
        if not hits:
            return None
        return min(hits, key=lambda r: (r["n"], r["k"], r["hstar_nodes"], r["hstar_oedges"]))

    cyc_min = minimal(cycle_hits)
    odd_min = minimal(odd_hits)

    if mode == "undirected_cycle":
        result = "refutes" if cyc_min else "supports"
        counterexample = None
        if cyc_min:
            counterexample = {
                "n": cyc_min["n"], "k": cyc_min["k"],
                "graph_edges": cyc_min["edges"],
                "Tv": {str(v): cyc_min["detail"]["Tv"][v] for v in range(cyc_min["n"])},
                "S_edges": cyc_min["detail"]["S"],
                "O_edges": cyc_min["detail"]["O_edges"],
                "S_classes": cyc_min["detail"]["classes"],
                "class_of_triangle": cyc_min["detail"]["class_of_triangle"],
                "lambda_class": cyc_min["detail"]["lam_class"],
                "cycle_path_classes": cyc_min["cycle_path"],
                "max_indeg": cyc_min["max_indeg"],
                "bipartite": cyc_min["bipartite"],
            }
    elif mode == "bipartite":
        result = "refutes" if odd_min else "supports"
        counterexample = None
        if odd_min:
            counterexample = {
                "n": odd_min["n"], "k": odd_min["k"],
                "graph_edges": odd_min["edges"],
                "Tv": {str(v): odd_min["detail"]["Tv"][v] for v in range(odd_min["n"])},
                "S_edges": odd_min["detail"]["S"],
                "O_edges": odd_min["detail"]["O_edges"],
                "S_classes": odd_min["detail"]["classes"],
                "selfloops": odd_min["selfloops"],
                "max_indeg": odd_min["max_indeg"],
            }
    else:
        result = "inconclusive"
        counterexample = None

    payload = {
        "result": result,
        "claim_mode": mode,
        "bound": "n=4..9 的全部可行 (n,k)（k>n/2, k<=n-1, n 奇则 k 偶）；n=10 未覆盖",
        "strategy": "degree-constrained lexicographic backtracking（标号完全枚举，不重不漏）+ WL 颜色细化预筛 + 精确回溯同构去重；每张去重后的图逐张构造 H* 并做圈/二分/入度判定",
        "search_space": "n<=9 的可行 (n,k) 全部：标号图总数见 scaling.per_case.labeled 之和，去重后见 unique 之和",
        "scaling": {
            "per_case": per_case,
            "total_labeled": sum(c["labeled"] for c in per_case),
            "total_unique": sum(c["unique"] for c in per_case),
            "total_eligible": sum(c["eligible"] for c in per_case),
            "total_sec": round(time.time() - t_start, 3),
        },
        "readings": {
            "unique_graphs_with_undirected_cycle_in_hstar": len(cycle_hits),
            "unique_graphs_with_odd_cycle_in_hstar": len(odd_hits),
            "max_indeg_histogram": {str(kk): max_indeg_hist[kk] for kk in sorted(max_indeg_hist)},
            "lambda_monotonicity_violations": sum(r["detail"]["lam_violation"] for r in cycle_hits)
            + sum(r["detail"]["lam_violation"] for r in odd_hits),
            "selfloops_in_hstar": sum(r["selfloops"] for r in cycle_hits)
            + sum(r["selfloops"] for r in odd_hits),
            "tie_break_sensitive_graphs": tie_sensitive,
            "filtered": filtered,
        },
        "cycle_hit_summary": [
            {"n": r["n"], "k": r["k"], "hstar_nodes": r["hstar_nodes"],
             "hstar_oedges": r["hstar_oedges"], "max_indeg": r["max_indeg"],
             "bipartite": r["bipartite"], "cycle_path": r["cycle_path"]}
            for r in cycle_hits
        ],
    }
    if counterexample is not None:
        payload["counterexample"] = counterexample

    print("=== SUMMARY ===")
    print(json.dumps(payload, ensure_ascii=False, indent=1))
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False))
    return payload


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "undirected_cycle"
    main(mode)
