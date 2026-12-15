#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""b-proof-000007 族 G_m：m=2,3,4 即 (n,k)=(7,4),(11,6),(15,8) 上 p(G)=3 的判定。

G_m 的定义（与 manuscripts/B/b-proof-000007.md 第 1 段逐字一致）：
  I = {0,…,2m-2}（2m-1 个点），B = {x_j, y_j : 0<=j<m}（2m 个点），
  E(G) = { {i,b} : i∈I, b∈B } ∪ { {x_j,y_j} : 0<=j<m }，
  n = |V| = 4m-1，k = 2m。

判定口径（任务书 (3)）：p(G)=3 ⟺ 存在边定向使每个顶点落在某条有向三角形上。
本脚本做三件事，互相独立：
  (A) 结构核对：度数全为 k、连通、无桥、三角形个数 = (2m-1)*m；
  (B) D 给的显式定向 D* 的逐项核验：每条边恰一个方向、每个顶点落在某条有向三角形上；
  (C) 完备回溯判定（不依赖 D*）：每步取一个尚未覆盖的顶点 v，枚举「含 v 的三角形 ×
      它的两个循环定向」中与当前部分定向相容的分支；任何解都必须覆盖 v ⇒ 不漏解。
      找到即 sat 并落见证；枚举尽而无解才 unsat（节点数即完备性口径）。

输出协议：stdout 每阶段一行 PROGRESS: {json}，最后一行 REPRO_RESULT: {json}。
"""
import json
import os
import time

import networkx as nx

T0 = time.time()
OUT = os.path.join("out", "experiments", "family-bp7")


def p(o):
    print("PROGRESS: " + json.dumps(o, ensure_ascii=False), flush=True)


def bp7(m):
    """I, x_j, y_j 的编号约定：I 取 0..2m-2；x_j = 2m-1+2j；y_j = 2m+2j。"""
    I = list(range(2 * m - 1))
    xs = [2 * m - 1 + 2 * j for j in range(m)]
    ys = [2 * m + 2 * j for j in range(m)]
    B = [v for j in range(m) for v in (xs[j], ys[j])]
    E = [(i, b) for i in I for b in B] + [(xs[j], ys[j]) for j in range(m)]
    n = 4 * m - 1
    return n, I, xs, ys, B, E


def dstar(m):
    """D 给的显式定向：x_j->y_j；对每个 i 与每个 j：i->x_j、y_j->i。"""
    n, I, xs, ys, B, E = bp7(m)
    D = [(xs[j], ys[j]) for j in range(m)]
    for i in I:
        for j in range(m):
            D.append((i, xs[j]))
            D.append((ys[j], i))
    return n, E, D


def check_orientation(n, E, D):
    """逐项核验一个定向：每条无向边恰出现一次、无自环、每顶点落在某条有向三角形上。"""
    es = set((min(u, v), max(u, v)) for (u, v) in E)
    seen = {}
    for (u, v) in D:
        if u == v:
            return {"ok": False, "why": "self_loop(%d)" % u}
        k = (min(u, v), max(u, v))
        if k not in es:
            return {"ok": False, "why": "not_an_edge:%s" % (k,)}
        if k in seen:
            return {"ok": False, "why": "edge_twice:%s" % (k,)}
        seen[k] = (u, v)
    if len(seen) != len(es):
        missing = sorted(es - set(seen))
        return {"ok": False, "why": "edges_missing:%d first=%s" % (len(missing), missing[:3])}
    adj = [set() for _ in range(n)]
    for (u, v) in D:
        adj[u].add(v)
    cov, tris = set(), 0
    for a in range(n):
        for b in adj[a]:
            for c in adj[b]:
                if c != a and c in adj[a]:
                    tris += 1
                    cov |= {a, b, c}
    if len(cov) != n:
        return {"ok": False, "why": "uncovered:%s" % sorted(set(range(n)) - cov),
                "directed_triangles_counted_thrice": tris}
    return {"ok": True, "why": "ok", "directed_triangles": tris // 3}


def triangle_cycles(n, E):
    adj = [set() for _ in range(n)]
    for (u, v) in E:
        adj[u].add(v)
        adj[v].add(u)
    T = []
    for a in range(n):
        for b in adj[a]:
            if b <= a:
                continue
            for c in adj[a] & adj[b]:
                if c > b:
                    T.append((a, b, c))
    cycles = []
    for (a, b, c) in T:
        cycles.append((frozenset((a, b, c)), [(a, b), (b, c), (c, a)]))
        cycles.append((frozenset((a, b, c)), [(a, c), (c, b), (b, a)]))
    return T, cycles


def decide(n, E, node_limit=2000000):
    """完备回溯：未覆盖顶点 × 含它的三角形循环定向。返回 result/nodes/witness。"""
    T, cycles = triangle_cycles(n, E)
    # 预筛：压根不在任何三角形里的顶点 ⇒ 不可能被覆盖
    inv = set(range(n))
    for (a, b, c) in T:
        inv -= {a, b, c}
    if inv:
        return {"result": "unsat", "nodes": 0, "triangles": len(T), "witness": None,
                "why": "vertices_in_no_triangle:%s" % sorted(inv)}
    dirs = {}
    nodes = [0]

    def covered():
        s = set()
        for vs, es in cycles:
            ok = True
            for (a, b) in es:
                if dirs.get((min(a, b), max(a, b))) != (a, b):
                    ok = False
                    break
            if ok:
                s |= vs
        return s

    def rec():
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise RuntimeError("node_limit")
        cur = covered()
        if len(cur) == n:
            return True
        bestv, bestopts = None, None
        for v in range(n):
            if v in cur:
                continue
            opts = []
            for vs, es in cycles:
                if v not in vs:
                    continue
                good = True
                for (a, b) in es:
                    d = dirs.get((min(a, b), max(a, b)))
                    if d is not None and d != (a, b):
                        good = False
                        break
                if good:
                    opts.append(es)
            if bestopts is None or len(opts) < len(bestopts):
                bestv, bestopts = v, opts
                if not opts:
                    break
        if not bestopts:
            return False
        for es in bestopts:
            added = []
            for (a, b) in es:
                k = (min(a, b), max(a, b))
                if k not in dirs:
                    dirs[k] = (a, b)
                    added.append(k)
            if rec():
                return True
            for k in added:
                del dirs[k]
        return False

    try:
        ok = rec()
    except RuntimeError:
        return {"result": "undetermined", "nodes": nodes[0], "triangles": len(T),
                "witness": None, "why": "node_limit=%d" % node_limit}
    if ok:
        return {"result": "sat", "nodes": nodes[0], "triangles": len(T),
                "witness": sorted(dirs.values())}
    return {"result": "unsat", "nodes": nodes[0], "triangles": len(T),
            "witness": None, "why": "exhausted_all_branches"}


def main():
    os.makedirs(OUT, exist_ok=True)
    p({"stage": "env", "python": __import__("platform").python_version(),
       "networkx": getattr(nx, "__version__", "?")})
    rows = []
    all_sat = True
    all_dstar = True
    for m in (2, 3, 4):
        n, I, xs, ys, B, E = bp7(m)
        k = 2 * m
        deg = [0] * n
        for (u, v) in E:
            deg[u] += 1
            deg[v] += 1
        G = nx.Graph()
        G.add_nodes_from(range(n))
        G.add_edges_from(E)
        T, _ = triangle_cycles(n, E)
        struct = {"m": m, "n": n, "k": k,
                  "n_over_2": n / 2, "two_n_over_3": 2 * n / 3,
                  "band_ok": (n / 2 < k < 2 * n / 3) and (k <= n - 1) and ((n * k) % 2 == 0),
                  "edges": len(E), "nk_over_2": n * k // 2,
                  "regular": all(d == k for d in deg),
                  "connected": nx.is_connected(G),
                  "bridges": len(list(nx.bridges(G))),
                  "triangles": len(T), "triangles_expected": (2 * m - 1) * m}
        p({"stage": "struct", "detail": struct})

        # (B) D* 核验
        nd, Ed, D = dstar(m)
        dchk = check_orientation(n, Ed, D)
        p({"stage": "dstar", "m": m, "detail": dchk})
        if not dchk.get("ok"):
            all_dstar = False

        # (C) 完备回溯判定
        dec = decide(n, E)
        p({"stage": "decide", "m": m, "result": dec["result"],
           "nodes": dec["nodes"], "triangles_cycles": dec["triangles"]})
        if dec["result"] == "sat":
            wchk = check_orientation(n, E, dec["witness"])
            p({"stage": "witness_check", "m": m, "detail": wchk})
            wp = os.path.join(OUT, "witness-m%d-n%d-k%d.txt" % (m, n, k))
            with open(wp, "w", encoding="utf-8") as f:
                f.write("# b-proof-000007 family m=%d n=%d k=%d\n# (1) search witness\n" % (m, n, k))
                for (u, v) in dec["witness"]:
                    f.write("W %d %d\n" % (u, v))
                f.write("# (2) D* (explicit construction from D)\n")
                for (u, v) in D:
                    f.write("D %d %d\n" % (u, v))
                f.write("# (3) undirected edges of G\n")
                for (u, v) in E:
                    f.write("G %d %d\n" % (u, v))
        else:
            wp = ""
            all_sat = False
        rows.append({"m": m, "struct": struct, "dstar": dchk,
                     "decide": {kk: dec[kk] for kk in ("result", "nodes", "triangles")},
                     "witness_path": wp,
                     "witness_check": (check_orientation(n, E, dec["witness"])
                                       if dec["result"] == "sat" else None)})

    if any(r["decide"]["result"] == "unsat" for r in rows):
        result = "refutes"
        ce = [r for r in rows if r["decide"]["result"] == "unsat"][0]
        ce["counterexample"] = {"n": ce["struct"]["n"], "k": ce["struct"]["k"],
                                "edges": bp7(ce["m"])[5]}
    else:
        ce = None
        result = "supports" if all_sat else "inconclusive"

    rr = {"result": result,
          "claim_scope": "m in {2,3,4} => p(G_m)=3",
          "rows": rows,
          "dstar_all_consistent": all_dstar,
          "bound": {"m": [2, 3, 4], "n": [7, 11, 15], "k": [4, 6, 8],
                    "exhaustive": False,
                    "note": "单图判定：每张图用完备回溯判 p(G)=3（非穷举全部图，故本行只作数值证据）"},
          "strategy": "explicit D* verification + complete backtracking on uncovered vertices",
          "scaling": {"total_sec": round(time.time() - T0, 3),
                      "backtrack_nodes_per_m": [r["decide"]["nodes"] for r in rows]}}
    if ce is not None:
        rr["counterexample"] = ce["counterexample"]
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
