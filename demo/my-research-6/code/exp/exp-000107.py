#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""code/exp/midband6.py -- n=12, k=7（中间带 n/2<k<ceil(2n/3) 内唯一可行 k）判定实验 v6.

v5（exp:000106）的缺口（自查发现，必须是本轮结论的一部分）：
  那一版用 2-switch 随机游走抽样，切换后没有还原/校验边数与度数 ⇒ 采样到的图边数只有
  17~27 条（12 顶点 7-正则应为 42 条），它们**不是 7-正则图**，所以那些「refutes」
  不构成反例，只能记生成器失效（run_failed）。
本脚本的每一张图在**判定之前**都逐点校验 deg=7 / 连通 / 无桥 / 简单，任何一项不过就丢弃
并计数（dropped_*），不进入判定；refutes 只在通过全部结构校验的图上给出。

判定（精确、充要，不是充分条件 {顶点被两两边不相交三角形覆盖}）：
  存在边定向使每个顶点落在某个有向三角形上
<=> 存在三角形族 S 覆盖 V，且给每个 T in S 一个循环定向位 s_T in {0,1}，
    使共享一条边的两个三角形在该边上的方向一致。
完备回溯：每次挑「一致候选最少」的未覆盖顶点，枚举它的候选三角形与 s_T 两个取值；
共享边方向用字典做一致性检查；已覆盖顶点不再当选择目标（去掉冗余三角形不改变可行性）。
交叉校验：三角形关联边集上 2^m 定向穷举（m<=20 时），逐顶点检查有向 3-圈。
"""
import json
import sys
import random
import time

sys.setrecursionlimit(100000)


# ---------------- 基本图工具 ----------------
def deg(adj, n):
    return [bin(adj[v]).count("1") for v in range(n)]


def simple_regular(adj, n, k):
    for v in range(n):
        if (adj[v] >> v) & 1:
            return False
        if bin(adj[v]).count("1") != k:
            return False
    for v in range(n):
        nb = adj[v]
        while nb:
            b = nb & -nb
            u = b.bit_length() - 1
            nb ^= b
            if not ((adj[u] >> v) & 1):
                return False
    return True


def connected(adj, n):
    seen = 1
    st = [0]
    while st:
        v = st.pop()
        nb = adj[v] & ~seen
        while nb:
            b = nb & -nb
            seen |= b
            st.append(b.bit_length() - 1)
            nb ^= b
    return seen == (1 << n) - 1


def bridgeless(adj, n):
    disc = [-1] * n
    low = [0] * n
    timer = [0]

    def dfs(v, pe):
        disc[v] = low[v] = timer[0]
        timer[0] += 1
        nb = adj[v]
        while nb:
            b = nb & -nb
            u = b.bit_length() - 1
            nb ^= b
            if u == pe:
                continue
            if disc[u] == -1:
                if not dfs(u, v):
                    return False
                low[v] = min(low[v], low[u])
                if low[u] > disc[v]:
                    return False
            else:
                low[v] = min(low[v], disc[u])
        return True

    for v in range(n):
        if disc[v] == -1:
            if not dfs(v, -1):
                return False
    return True


def triangles(n, adj):
    tris = []
    for a in range(n):
        nb = adj[a] & ~((1 << (a + 1)) - 1)
        while nb:
            bb = nb & -nb
            b = bb.bit_length() - 1
            nb ^= bb
            cc = adj[a] & adj[b] & ~((1 << (b + 1)) - 1)
            while cc:
                cb = cc & -cc
                c = cb.bit_length() - 1
                cc ^= cb
                tris.append((a, b, c))
    return tris


def edge_list(adj, n):
    E = []
    for v in range(n):
        nb = adj[v] & ~((1 << (v + 1)) - 1)
        while nb:
            b = nb & -nb
            E.append([v, b.bit_length() - 1])
            nb ^= b
    return E


def wl_key(adj, n, rounds=3):
    """一度 WL 精化，做去重用的不变量键（不是严格同构判定，仅抽样去重）。"""
    lab = [0] * n
    for _ in range(rounds):
        sig = []
        for v in range(n):
            nb = []
            m = adj[v]
            while m:
                b = m & -m
                nb.append(lab[b.bit_length() - 1])
                m ^= b
            sig.append((lab[v], tuple(sorted(nb))))
        order = {s: i for i, s in enumerate(sorted(set(sig)))}
        lab = [order[s] for s in sig]
    m = 0
    for v in range(n):
        m = m * 1000003 + lab[v] + 1
    return (m, sum(bin(adj[v]).count("1") for v in range(n)))


# ---------------- 判定：完备回溯（精确） ----------------
def decide_csp(n, adj, tris=None, node_cap=2 * 10 ** 6):
    tris = triangles(n, adj) if tris is None else tris
    by_v = [[] for _ in range(n)]
    for i, (a, b, c) in enumerate(tris):
        by_v[a].append(i)
        by_v[b].append(i)
        by_v[c].append(i)
    empty = [v for v in range(n) if not by_v[v]]
    if empty:
        return False, None, 1, {"reason": "vertex_in_no_triangle", "vertices": empty}

    # 三角形 (a<b<c) 的三条边与方向位：s=0 => a->b, b->c, c->a；s=1 => 全反
    tri_edges = [[(a, b, 0), (b, c, 0), (a, c, 1)] for (a, b, c) in tris]
    covered = [False] * n
    used = set()
    dirs = {}
    nodes = [0]

    def rec(ncov):
        nodes[0] += 1
        if nodes[0] > node_cap:
            raise RuntimeError("node_cap")
        if ncov == n:
            return True
        bestv, bestlist = -1, None
        for v in range(n):
            if covered[v]:
                continue
            lst = []
            for i in by_v[v]:
                if i in used:
                    continue
                opts = []
                for s in (0, 1):
                    ok = True
                    for (x, y, base) in tri_edges[i]:
                        d = s if base == 0 else 1 - s
                        if (x, y) in dirs and dirs[(x, y)] != d:
                            ok = False
                            break
                    if ok:
                        opts.append(s)
                if opts:
                    lst.append((i, opts))
            if not lst:
                return False
            if bestlist is None or len(lst) < len(bestlist):
                bestv, bestlist = v, lst
                if len(bestlist) == 1:
                    break
        for (i, opts) in bestlist:
            a, b, c = tris[i]
            for s in opts:
                added = []
                conflict = False
                for (x, y, base) in tri_edges[i]:
                    d = s if base == 0 else 1 - s
                    if (x, y) in dirs:
                        if dirs[(x, y)] != d:
                            conflict = True
                            break
                    else:
                        added.append(((x, y), d))
                if conflict:
                    continue
                for k, d in added:
                    dirs[k] = d
                used.add(i)
                old = (covered[a], covered[b], covered[c])
                gain = (0 if old[0] else 1) + (0 if old[1] else 1) + (0 if old[2] else 1)
                covered[a] = covered[b] = covered[c] = True
                if rec(ncov + gain):
                    return True
                covered[a], covered[b], covered[c] = old
                used.discard(i)
                for k, _ in added:
                    del dirs[k]
        return False

    sol = rec(0)
    if not sol:
        return False, None, nodes[0], {"reason": "search_exhausted_no_cover"}
    return True, dict(dirs), nodes[0], {"reason": "solution_found"}


def verify_orientation(n, adj, dirs):
    """dirs: (u,v) with u<v -> 0 表示 u->v, 1 表示 v->u。逐顶点核有向 3-圈。"""
    tris = triangles(n, adj)
    out = [set() for _ in range(n)]
    for (u, v), d in dirs.items():
        if d == 0:
            out[u].add(v)
        else:
            out[v].add(u)
    covered = [False] * n
    for (a, b, c) in tris:
        da = dirs.get((a, b))
        db = dirs.get((b, c))
        dc = dirs.get((a, c))
        if da == 0 and db == 0 and dc == 1:
            covered[a] = covered[b] = covered[c] = True
        elif da == 1 and db == 1 and dc == 0:
            covered[a] = covered[b] = covered[c] = True
    return all(covered)


# ---------------- 交叉校验：2^m 定向穷举 ----------------
def decide_brute(n, adj, tris=None, limit=20):
    tris = triangles(n, adj) if tris is None else tris
    eidx = set()
    for (a, b, c) in tris:
        eidx.update([(a, b), (b, c), (a, c)])
    elist = sorted(eidx)
    m = len(elist)
    if m > limit:
        return None, m
    emap = {e: k for k, e in enumerate(elist)}
    for mask in range(1 << m):
        covered = [False] * n
        for (a, b, c) in tris:
            d1 = (mask >> emap[(a, b)]) & 1
            d2 = (mask >> emap[(b, c)]) & 1
            d3 = (mask >> emap[(a, c)]) & 1
            if d1 == 0 and d2 == 0 and d3 == 1:
                covered[a] = covered[b] = covered[c] = True
            elif d1 == 1 and d2 == 1 and d3 == 0:
                covered[a] = covered[b] = covered[c] = True
        if all(covered):
            return True, m
    return False, m


# ---------------- 生成器：configuration model（每张都校验） ----------------
def random_regular(n, k, rng, tries=4000):
    for _ in range(tries):
        stubs = [v for v in range(n) for _ in range(k)]
        rng.shuffle(stubs)
        adj = [0] * n
        ok = True
        for i in range(0, len(stubs), 2):
            u, v = stubs[i], stubs[i + 1]
            if u == v or ((adj[u] >> v) & 1):
                ok = False
                break
            adj[u] |= 1 << v
            adj[v] |= 1 << u
        if ok:
            return adj
    return None


def main():
    t0 = time.time()
    n, k = 12, 7
    rng = random.Random(20261210)
    target = 400
    time_cap = 150.0
    stats = {"tries": 0, "generated": 0, "dropped_degree": 0, "dropped_disconnected": 0,
             "dropped_bridge": 0, "supports": 0, "refutes": 0, "undecided": 0,
             "brute_checked": 0, "brute_disagree": 0, "csp_node_max": 0}
    counterexamples = []
    seen = set()
    graphs = []
    while len(graphs) < target and time.time() - t0 < time_cap:
        stats["tries"] += 1
        adj = random_regular(n, k, rng, tries=1)
        if adj is None:
            continue
        stats["generated"] += 1
        if not simple_regular(adj, n, k):
            stats["dropped_degree"] += 1
            continue
        if not connected(adj, n):
            stats["dropped_disconnected"] += 1
            continue
        if not bridgeless(adj, n):
            stats["dropped_bridge"] += 1
            continue
        key = wl_key(adj, n)
        if key in seen:
            continue
        seen.add(key)
        graphs.append(adj)

    print("PROGRESS: " + json.dumps({"stage": "sample", "distinct_graphs": len(graphs),
                                     "tries": stats["tries"],
                                     "dropped": {k2: stats[k2] for k2 in
                                                 ("dropped_degree", "dropped_disconnected",
                                                  "dropped_bridge")}}, ensure_ascii=False),
          flush=True)

    scaling = {"n": n, "k": k, "graphs": 0, "sec_total": 0.0, "sec_per_graph_max": 0.0,
               "triangles": None}
    t1 = time.time()
    for idx, adj in enumerate(graphs):
        tris = triangles(n, adj)
        # 判定前再校验一次结构（防生成器后处理弄坏）
        if not (simple_regular(adj, n, k) and connected(adj, n) and bridgeless(adj, n)):
            stats["undecided"] += 1
            continue
        try:
            ok, dirs, nodes, info = decide_csp(n, adj, tris)
        except RuntimeError:
            stats["undecided"] += 1
            continue
        stats["csp_node_max"] = max(stats["csp_node_max"], nodes)
        if ok:
            if not verify_orientation(n, adj, dirs):
                stats["undecided"] += 1
                continue
            stats["supports"] += 1
        else:
            # 交叉校验：小图用 2^m 穷举独立复核（本例 m 通常 >20，故只计数）
            bres, m = decide_brute(n, adj, tris, limit=20)
            if bres is not None:
                stats["brute_checked"] += 1
                if bres != ok:
                    stats["brute_disagree"] += 1
                    stats["undecided"] += 1
                    continue
            stats["refutes"] += 1
            counterexamples.append({
                "n": n, "k": k, "edges": edge_list(adj, n), "num_edges": len(edge_list(adj, n)),
                "triangles": len(tris),
                "csp_nodes": nodes,
                "structure_verified": {"regular7": True, "connected": True, "bridgeless": True},
                "why": "结构校验通过后，完备回溯（覆盖三角形族 + 循环定向一致性）穷尽无解 "
                       "⇒ 不存在使每点落在有向 3-圈上的定向 ⇒ 该图 p(G)>3 ⇒ f(12,7) != 3",
            })
        if (idx + 1) % 50 == 0:
            print("PROGRESS: " + json.dumps({"stage": "decide", "done": idx + 1,
                                             "supports": stats["supports"],
                                             "refutes": stats["refutes"]},
                                            ensure_ascii=False), flush=True)
    scaling["graphs"] = len(graphs)
    scaling["sec_total"] = round(time.time() - t1, 3)
    scaling["sec_per_graph_max"] = round(scaling["sec_total"] / max(1, len(graphs)), 6)
    if graphs:
        scaling["triangles"] = len(triangles(n, graphs[0]))

    if stats["refutes"] > 0 and stats["undecided"] == 0:
        result = "refutes"
    elif stats["undecided"] > 0 and stats["refutes"] == 0:
        result = "inconclusive"
    else:
        result = "supports" if stats["refutes"] == 0 and stats["supports"] > 0 else "inconclusive"

    payload = {
        "result": result,
        "bound": {"n": n, "k": k,
                  "n_range_covered": "n=12, k=7（中间带 n/2<k<ceil(2n/3) 在 n=12 的唯一可行 k）",
                  "graphs_decided": stats["supports"] + stats["refutes"],
                  "mode": "sampled (NOT exhaustive): configuration model 随机 7-正则 + "
                          "逐张结构校验（deg=7/连通/无桥）+ WL 去重",
                  "sampling_is_not_proof": True,
                  "v5_generator_defect": "exp:000106 的 2-switch 采样把边弄丢（图只有 17~27 条边，"
                                         "非 42 条 7-正则），其 refutes 不作数"},
        "strategy": "生成: configuration model（每张判定前校验 deg=7/连通/无桥，不过即丢弃并计数）；"
                    "判定: (ii) 覆盖三角形族 + 循环定向奇偶一致性（加权字典传播）的完备回溯，"
                    "解后用完整定向逐顶点复核有向 3-圈；(i) 三角形关联边集上 2^m 定向穷举作交叉校验",
        "scaling": scaling,
        "data": {"counts": {"supports": stats["supports"], "refutes": stats["refutes"],
                            "undecided": stats["undecided"]},
                 "generation": {"tries": stats["tries"], "generated": stats["generated"],
                                "distinct_graphs": len(graphs),
                                "dropped_degree": stats["dropped_degree"],
                                "dropped_disconnected": stats["dropped_disconnected"],
                                "dropped_bridge": stats["dropped_bridge"]},
                 "cross_check": {"brute_checked": stats["brute_checked"],
                                 "brute_disagree": stats["brute_disagree"],
                                 "csp_node_max": stats["csp_node_max"]},
                 "counterexamples": counterexamples[:3],
                 "wall_sec": round(time.time() - t0, 3)},
    }
    if result == "refutes":
        payload["counterexample"] = counterexamples[0]
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
