#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""e0_probe.py -- E/小例先行 + 环境探测

问题: n=4,5,6 的「连通、无桥、k-正则」简单图 (2<=k<=n-1, nk 偶) 各有多少个?
数据源: networkx.graph_atlas_g() (n<=7 完备, 若 networkx 可用)。
打印: 每个 (n,k) 一行 PROGRESS; 最后一行 REPRO_RESULT。
"""
import json
import sys

EXPECTED = {(4, 2): 1, (4, 3): 1, (5, 2): 1, (5, 4): 1,
            (6, 2): 1, (6, 3): 2, (6, 4): 1, (6, 5): 1}


def is_bridgeless(g):
    """无桥: 对每条边删掉它做 BFS 判连通。"""
    nodes = list(g.nodes())
    adj = {u: set(g.neighbors(u)) for u in nodes}
    for u, v in g.edges():
        seen = {u}
        stack = [u]
        while stack:
            x = stack.pop()
            for y in adj[x]:
                if (x == u and y == v) or (x == v and y == u):
                    continue
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        if v not in seen:
            return False
    return True


def main():
    info = {"python": sys.version.split()[0]}
    try:
        import networkx as nx
    except Exception as exc:  # noqa: BLE001
        print("REPRO_RESULT: " + json.dumps(
            {"result": "inconclusive", "reason": "networkx_missing",
             "error": repr(exc), "env": info}, ensure_ascii=False))
        return 0
    info["networkx"] = getattr(nx, "__version__", "unknown")
    atlas = nx.graph_atlas_g()
    info["atlas_size"] = len(atlas)

    counts = {}
    witnesses = {}
    for g in atlas:
        n = g.number_of_nodes()
        if not (4 <= n <= 6):
            continue
        if not nx.is_connected(g):
            continue
        degs = [d for _, d in g.degree()]
        k = degs[0]
        if any(d != k for d in degs) or k < 2 or k > n - 1:
            continue
        if not is_bridgeless(g):
            continue
        key = (n, k)
        counts[key] = counts.get(key, 0) + 1
        witnesses.setdefault(key, []).append(
            nx.to_graph6_bytes(g, header=False).decode().strip())

    for (n, k) in sorted(counts):
        print("PROGRESS: " + json.dumps(
            {"n": n, "k": k, "count": counts[(n, k)],
             "graph6": witnesses[(n, k)]}, ensure_ascii=False))

    got = {f"{n},{k}": c for (n, k), c in sorted(counts.items())}
    exp = {f"{n},{k}": c for (n, k), c in sorted(EXPECTED.items())}
    g6 = {f"{n},{k}": witnesses[(n, k)] for (n, k) in sorted(witnesses)}
    if got == exp:
        res = {"result": "supports", "counts": got, "graph6": g6, "env": info}
    else:
        res = {"result": "refutes", "counts": got, "expected": exp,
               "counterexample": {"diff": {kk: [got.get(kk), exp.get(kk)]
                                           for kk in set(got) | set(exp)
                                           if got.get(kk) != exp.get(kk)}},
               "graph6": g6, "env": info}
    print("REPRO_RESULT: " + json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
