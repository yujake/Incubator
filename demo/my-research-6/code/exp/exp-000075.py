#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间密度带 n=13..20, n/2<k<2n/3 的有界随机/构造搜索（抽样，不是穷举）。

判定对象（claim 的可判形式）
---------------------------
给定 n、k 满足  n/2 < k < 2n/3、k <= n-1、nk 偶，取一张 k-正则简单**连通**图 G。
问：是否存在 G 的一个定向，使**每个顶点**都落在长度 <= 3 的有向圈上？
（简单有向图没有 2-圈 ⇒ 长度 <= 3 等价于长度 = 3，即每个顶点在某个有向三角形上。）

本脚本的取样域
-------------
对每个可行 (n,k)：固定种子（seed = 1000000 + 100*n + k）抽 PER_CELL 张 k-正则简单图
（配对模型 + 拒绝重抽：自环 / 重边即整张作废重来），另加至多 2 张确定性构造（循环图）。
连通性单独筛：不连通者不进判定、单独计数。因此 claim 的域 = 「抽样到的连通图」，
严格 ⊆ 「全部 (n,k) 上全部连通图」—— 本实验是抽样，不是穷举。

判定器（三路，全部走同一把尺：每顶点需落在有向三角形上）
-------------------------------------------------------
(A) 见证 CSP（完备）：每顶点 v 从其三角形集合里选一个**循环定向**的三元组 (v->u, u->w, w->v)；
    跨顶点共享的边必须同向。完备性：任一合格定向下，每顶点至少在一个有向三角形上，
    取该三角形即得一致见证；反之一致见证可扩展成一个合格定向（未被见证覆盖的边任意定向）。
    回溯 + 前向检查，节点上限 NODE_CAP。
(B) 独立复核：Tseitin 编码 SAT。变量 x_e = 「边 e 取 min->max 方向」；每个三角形一个辅助变量
    y_T <-> (三边按循环向)，每顶点一条子句 OR_{T 含 v} y_T。DPLL + 单元传播，节点上限 SAT_CAP。
    用途：(a) CSP 判「无定向」时确认反例（独立编码）；(b) 对所有 CSP 判「有定向」的图抽 10% 交叉核对。
(C) 见证核验：对所有 CSP 判「有定向」的图，逐顶点核验其见证三元组确实构成有向三角形、
    且共享边同向（verify_witness）。这一步是"有解"的确定性读数，不依赖搜索过程。

三态纪律
--------
- 找到「无定向」的图：CSP 判 False 且 SAT 独立判 unsat ⇒ 记 counterexample，result=refutes；
- 某格出现节点上限 / CSP 与 SAT 冲突 ⇒ 该格计 unknown；unknown 比例高或出现冲突 ⇒ result=inconclusive；
- 全部抽样图都有合格定向（见证核验通过）且无 unknown ⇒ result=supports（仅对抽样域成立）。

输出协议
--------
每格一行 `PROGRESS: {...}`；末尾一行 `REPRO_RESULT: {...}`（行首就是这五个字加冒号）。
"""

import json
import random
import sys
import time

sys.setrecursionlimit(20000)

T0 = time.time()
DEADLINE = 600.0          # 脚本内部墙钟上限（秒）：到点就收，余下的格如实记 skipped
NODE_CAP = 120000         # CSP 回溯节点上限（每张图）
SAT_CAP = 200000          # DPLL 节点上限（每张图）
PER_CELL = 60             # 每个 (n,k) 格的随机图张数
N_RANGE = (13, 20)        # n 区间（含两端）
SEED_BASE = 1000000
XCHECK_RATIO = 0.10       # CSP 判「有定向」的图里，抽这个比例用 SAT 独立核对


def el():
    return round(time.time() - T0, 3)


class Cap(Exception):
    pass


# ---------------------------------------------------------------- 生成
def gen_regular(n, k, rng, max_try=4000):
    """配对模型抽一张 k-正则简单图；自环/重边整张作废重来。失败返回 None。"""
    if (n * k) % 2:
        return None
    for _ in range(max_try):
        stubs = []
        for v in range(n):
            stubs.extend([v] * k)
        rng.shuffle(stubs)
        es = set()
        ok = True
        for i in range(0, len(stubs), 2):
            a, b = stubs[i], stubs[i + 1]
            if a == b:
                ok = False
                break
            e = (a, b) if a < b else (b, a)
            if e in es:
                ok = False
                break
            es.add(e)
        if ok:
            return sorted(es)
    return None


def circulant(n, k):
    """确定性构造：循环图（k 偶取 +-1..k/2；k 奇且 n 偶取 +-1..(k-1)/2 并加 n/2）。非正则返回 None。"""
    if k % 2 == 0:
        h = k // 2
        if 2 * h > n - 1:
            return None
        conn = list(range(1, h + 1))
    else:
        if n % 2:
            return None
        h = (k - 1) // 2
        if 2 * h + 1 > n - 1:
            return None
        conn = list(range(1, h + 1)) + [n // 2]
    es = set()
    for d in conn:
        for v in range(n):
            u = (v + d) % n
            if u == v:
                return None
            es.add((min(u, v), max(u, v)))
    if len(es) != n * k // 2:
        return None
    deg = [0] * n
    for a, b in es:
        deg[a] += 1
        deg[b] += 1
    if any(d != k for d in deg):
        return None
    return sorted(es)


def adj_masks(n, edges):
    a = [0] * n
    for u, v in edges:
        a[u] |= 1 << v
        a[v] |= 1 << u
    return a


def conn_ok(n, edges):
    adj = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)
    seen = [False] * n
    seen[0] = True
    st = [0]
    c = 1
    while st:
        v = st.pop()
        for u in adj[v]:
            if not seen[u]:
                seen[u] = True
                c += 1
                st.append(u)
    return c == n


def bridge_count(n, edges):
    """桥数（只对连通图调用；返回值 -1 表示读不出来）。"""
    adj = [[] for _ in range(n)]
    for i, (u, v) in enumerate(edges):
        adj[u].append((v, i))
        adj[v].append((u, i))
    disc = [-1] * n
    low = [0] * n
    t = [0]
    cnt = [0]

    def dfs(v, pe):
        disc[v] = low[v] = t[0]
        t[0] += 1
        for u, ei in adj[v]:
            if ei == pe:
                continue
            if disc[u] == -1:
                dfs(u, ei)
                low[v] = min(low[v], low[u])
                if low[u] > disc[v]:
                    cnt[0] += 1
            else:
                low[v] = min(low[v], disc[u])

    dfs(0, -1)
    if any(d == -1 for d in disc):
        return -1
    return cnt[0]


# ---------------------------------------------------------------- 判定 (A) 见证 CSP
def build_domains(n, am):
    """每顶点 v 的候选：循环定向的三元组列表；同时保留 dmap（按无向边键 -> 有向边）与有序三元组。"""
    D = []
    for v in range(n):
        nb = [u for u in range(n) if (am[v] >> u) & 1]
        lst = []
        for i in range(len(nb)):
            u = nb[i]
            for j in range(i + 1, len(nb)):
                w = nb[j]
                if (am[u] >> w) & 1:
                    for tri in (((v, u), (u, w), (w, v)), ((v, w), (w, u), (u, v))):
                        dm = {}
                        for (x, y) in tri:
                            dm[(x, y) if x < y else (y, x)] = (x, y)
                        lst.append((dm, tri))
        if not lst:
            return None, v
        D.append(lst)
    return D, -1


def csp_decide(n, am):
    D, bad = build_domains(n, am)
    if D is None:
        return False, None, 0, "no_triangle_at_%d" % bad
    order = sorted(range(n), key=lambda v: (len(D[v]), -v))
    nodes = [0]
    assign = {}

    def conflict(d1, d2):
        if len(d1) > len(d2):
            d1, d2 = d2, d1
        for k, dr in d1.items():
            if k in d2 and d2[k] != dr:
                return True
        return False

    def bt(idx, avail):
        if idx == n:
            return True
        v = order[idx]
        for wi in avail[v]:
            nodes[0] += 1
            if nodes[0] > NODE_CAP:
                raise Cap()
            dm = D[v][wi][0]
            ok = True
            for j in range(idx):
                u = order[j]
                if conflict(dm, D[u][assign[u]][0]):
                    ok = False
                    break
            if not ok:
                continue
            assign[v] = wi
            newav = {}
            dead = False
            for j in range(idx + 1, n):
                u = order[j]
                vals = [wj for wj in avail[u] if not conflict(dm, D[u][wj][0])]
                if not vals:
                    dead = True
                    break
                newav[u] = vals
            if not dead and bt(idx + 1, newav):
                return True
            del assign[v]
        return False

    try:
        ok = bt(0, {v: list(range(len(D[v]))) for v in order})
    except Cap:
        return None, None, nodes[0], "node_cap"
    return ok, (assign if ok else None), nodes[0], ""


def verify_witness(n, am, D, assign):
    """确定性核验：见证给出的边定向必须全局一致，且每个顶点的三元组确实是有向三角形。"""
    dirn = {}
    for v in range(n):
        dm = D[v][assign[v]][0]
        for kk, dr in dm.items():
            if kk in dirn and dirn[kk] != dr:
                return False, "edge_conflict"
            dirn[kk] = dr
    for v in range(n):
        tri = D[v][assign[v]][1]
        if len(tri) != 3:
            return False, "triple_size"
        (x, y), (y2, z), (z2, w) = tri
        if y != y2 or z != z2:
            return False, "not_chain"
        if x != v or w != v:
            return False, "not_through_v"
        for (p, q) in tri:
            kk = (p, q) if p < q else (q, p)
            if dirn.get(kk) != (p, q):
                return False, "triple_edge_mismatch"
        if not ((am[x] >> y) & 1 and (am[y] >> z) & 1 and (am[z] >> x) & 1):
            return False, "not_a_triangle"
    return True, "ok"


# ---------------------------------------------------------------- 判定 (B) SAT（Tseitin）
def dpll(clauses, nv, cap=SAT_CAP):
    nodes = [0]

    def up(asg):
        changed = True
        while changed:
            changed = False
            for c in clauses:
                un = []
                sat = False
                for lit in c:
                    s = asg.get(abs(lit))
                    if s is None:
                        un.append(lit)
                    elif (s and lit > 0) or ((not s) and lit < 0):
                        sat = True
                        break
                if sat:
                    continue
                if not un:
                    return False
                if len(un) == 1:
                    lit = un[0]
                    v = abs(lit)
                    val = lit > 0
                    if v in asg:
                        if asg[v] != val:
                            return False
                    else:
                        asg[v] = val
                        changed = True
        return True

    def rec(asg):
        nodes[0] += 1
        if nodes[0] > cap:
            raise Cap()
        if not up(asg):
            return None
        brk = None
        for c in clauses:
            done = False
            for lit in c:
                s = asg.get(abs(lit))
                if s is not None and ((s and lit > 0) or ((not s) and lit < 0)):
                    done = True
                    break
            if not done:
                brk = c
                break
        if brk is None:
            return asg
        v = abs(brk[0])
        for val in (True, False):
            a2 = dict(asg)
            a2[v] = val
            r = rec(a2)
            if r is not None:
                return r
        return None

    try:
        r = rec({})
    except Cap:
        return None, nodes[0]
    return (r is not None), nodes[0]


def sat_decide(n, edges, am):
    """独立完整编码：x_e = 边 e 取 min->max；y_T <-> 三角形 T 三边按循环向；每顶点 OR y_T。"""
    eidx = {}
    for i, e in enumerate(edges):
        eidx[e] = i
    nv = len(edges)
    clauses = []
    tri_vars = [[] for _ in range(n)]
    for a in range(n):
        nb = [u for u in range(n) if u > a and ((am[a] >> u) & 1)]
        for i in range(len(nb)):
            for j in range(i + 1, len(nb)):
                b, c = nb[i], nb[j]
                if not ((am[b] >> c) & 1):
                    continue
                # 三角形 a<b<c；循环向 a->b, b->c, c->a
                lits = [(eidx[(a, b)] + 1, True), (eidx[(b, c)] + 1, True), (eidx[(a, c)] + 1, False)]
                nv += 1
                y = nv
                for (v_, fw) in lits:
                    L = v_ if fw else -v_
                    clauses.append((-y, L))                     # y -> l
                negs = tuple(-(v_ if fw else -v_) for (v_, fw) in lits)
                clauses.append((y,) + negs)                     # (l1 & l2 & l3) -> y
                tri_vars[a].append(y)
                tri_vars[b].append(y)
                tri_vars[c].append(y)
    for v in range(n):
        if not tri_vars[v]:
            return False, 0, "no_triangle_at_%d" % v
        clauses.append(tuple(tri_vars[v]))                      # OR_T y_T
    ok, nodes = dpll(clauses, nv)
    if ok is None:
        return None, nodes, "sat_node_cap"
    return ok, nodes, ""


# ---------------------------------------------------------------- 主循环
def feasible_pairs(n_lo, n_hi):
    out = []
    for n in range(n_lo, n_hi + 1):
        for k in range(n // 2 + 1, n):        # k > n/2 且 k <= n-1
            if 3 * k >= 2 * n:                # k < 2n/3（严格）
                continue
            if (n * k) % 2:                   # nk 必须为偶（k-正则简单图存在性）
                continue
            out.append((n, k))
    return out


def main():
    cells = feasible_pairs(*N_RANGE)
    scaling = []
    totals = {"graphs": 0, "connected": 0, "disconnected": 0, "solvable": 0,
              "unsolvable": 0, "unknown": 0, "conflict": 0, "xchecked": 0, "xcheck_ok": 0}
    counterexample = None
    skipped_cells = []

    for (n, k) in cells:
        if el() > DEADLINE:
            skipped_cells.append([n, k])
            continue
        rng = random.Random(SEED_BASE + 100 * n + k)
        graphs = []
        tries = 0
        while len(graphs) < PER_CELL and tries < 6 * PER_CELL:
            tries += 1
            g = gen_regular(n, k, rng)
            if g is not None:
                graphs.append(("random", g))
        cg = circulant(n, k)
        if cg is not None:
            graphs.append(("circulant", cg))

        cell = {"n": n, "k": k, "tried": len(graphs), "connected": 0, "disconnected": 0,
                "solvable": 0, "unsolvable": 0, "unknown": 0, "conflict": 0,
                "xchecked": 0, "xcheck_ok": 0, "t": None}
        t_cell = time.time()

        for (kind, edges) in graphs:
            if el() > DEADLINE:
                break
            totals["graphs"] += 1
            if not conn_ok(n, edges):
                cell["disconnected"] += 1
                totals["disconnected"] += 1
                continue
            cell["connected"] += 1
            totals["connected"] += 1
            am = adj_masks(n, edges)
            ok, assign, nodes, why = csp_decide(n, am)
            if ok is None:
                cell["unknown"] += 1
                totals["unknown"] += 1
                print("UNKNOWN: " + json.dumps({"n": n, "k": k, "kind": kind, "why": why,
                                                "csp_nodes": nodes}))
                continue
            if ok:
                D, _ = build_domains(n, am)
                vok, vwhy = verify_witness(n, am, D, assign)
                if not vok:
                    cell["conflict"] += 1
                    totals["conflict"] += 1
                    print("WITNESS_BAD: " + json.dumps({"n": n, "k": k, "why": vwhy}))
                    continue
                cell["solvable"] += 1
                totals["solvable"] += 1
                # 10% 独立交叉核对
                if hash((n, k, len(edges), edges[0])) % 10 == 0:
                    sok, snodes, swhy = sat_decide(n, edges, am)
                    cell["xchecked"] += 1
                    totals["xchecked"] += 1
                    if sok:
                        cell["xcheck_ok"] += 1
                        totals["xcheck_ok"] += 1
                    else:
                        cell["conflict"] += 1
                        totals["conflict"] += 1
                        print("XCHECK_MISMATCH: " + json.dumps({"n": n, "k": k, "sat": sok,
                                                               "why": swhy, "nodes": snodes}))
            else:
                # CSP 判「无定向」：用独立 SAT 编码确认，两路都 unsat 才算反例
                sok, snodes, swhy = sat_decide(n, edges, am)
                if sok is False:
                    cell["unsolvable"] += 1
                    totals["unsolvable"] += 1
                    if counterexample is None:
                        counterexample = {
                            "n": n, "k": k, "kind": kind,
                            "edges": [list(e) for e in edges],
                            "edge_count": len(edges),
                            "connected": True,
                            "bridges": bridge_count(n, edges),
                            "degree_check": "all degrees == k (by construction of stubs)",
                            "csp_nodes": nodes, "csp_reason": why,
                            "sat": "unsat", "sat_nodes": snodes,
                            "completeness_note": (
                                "CSP 完备：每顶点从其三角形集合中选一个循环定向三元组，"
                                "共享边必须同向；搜索穷尽全部一致见证（节点数见 csp_nodes，未触上限）。"
                                "任一合格定向必然给出每个顶点的一个有向三角形，故其一致见证族必被搜到；"
                                "搜不到 ⇔ 不存在合格定向。独立 SAT 编码（Tseitin）另判 unsat。"),
                        }
                        print("COUNTEREXAMPLE: " + json.dumps(counterexample))
                        break
                else:
                    cell["conflict"] += 1
                    totals["conflict"] += 1
                    print("CSP_SAT_MISMATCH: " + json.dumps({"n": n, "k": k, "sat": sok,
                                                             "why": swhy, "csp_nodes": nodes}))
        t_cell = round(time.time() - t_cell, 3)
        cell["t"] = t_cell
        scaling.append({"n": n, "k": k, "graphs": cell["connected"], "t": t_cell,
                        "per_graph_ms": round(1000.0 * t_cell / max(1, cell["connected"]), 1)})
        print("PROGRESS: " + json.dumps(cell))
        if counterexample is not None:
            break

    # ---------------- 结论 ----------------
    if counterexample is not None:
        result = "refutes"
    elif totals["unknown"] > 0 or totals["conflict"] > 0 or skipped_cells:
        result = "inconclusive"
    elif totals["connected"] > 0:
        result = "supports"
    else:
        result = "inconclusive"

    n_conn = max(1, totals["connected"])
    repro = {
        "result": result,
        "bound": {"n": list(N_RANGE),
                  "k_band": "n/2 < k < 2n/3 (strict), k <= n-1, nk even",
                  "cells": [list(c) for c in cells],
                  "cells_done": len(scaling),
                  "cells_skipped": skipped_cells,
                  "per_cell_random_graphs_target": PER_CELL,
                  "sampling": "random k-regular (pairing model, fixed seeds) + circulant constructions; NOT exhaustive",
                  "connected_graphs_judged": totals["connected"]},
        "strategy": ("random k-regular pairing-model sampling with connectivity filter; "
                     "decider = witness-CSP (complete) verified per-graph by witness check, "
                     "cross-checked 10% by independent Tseitin-SAT; "
                     "unsolvable candidates confirmed by independent SAT"),
        "scaling": scaling,
        "totals": totals,
        "counts_definition": {
            "graphs": "生成出来的图张数（含不连通）",
            "connected": "通过连通性筛选、真正进入判定的图张数",
            "solvable": "CSP 判有定向且见证核验通过（确定性读数）",
            "unsolvable": "CSP 判无定向且独立 SAT 判 unsat（= 反例）",
            "unknown": "CSP 触节点上限 / SAT 触上限，判不了",
            "xchecked": "被 SAT 独立交叉核对的图数（连通图的 10%）",
            "xcheck_ok": "交叉核对一致（SAT 也判 sat）的图数",
        },
        "runtime_sec": el(),
    }
    if counterexample is not None:
        repro["counterexample"] = counterexample
    print("REPRO_RESULT: " + json.dumps(repro, ensure_ascii=False))


if __name__ == "__main__":
    main()
