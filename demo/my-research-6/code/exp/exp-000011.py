#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(工具探路) 同构去重的加速器：本机没有 nauty geng/pynauty，试 pip 装 igraph，
用它的 BLISS 规范标号（canonical_permutation）做 O(1) 去重键。

这不是数学断言，只回答三件事：
 1) pip 能否在本机装上 igraph（不联网/无编译器时如实记失败）；
 2) 它的规范标号在同构样例上给同一个键、在非同构样例上给不同键（含顶点着色情形）；
 3) 12 顶点 4-正则图上一次规范标号要多久（决定 (12,4) 的 1547 张图能否快速去重）。
输出：最后一行 REPRO_RESULT（result=inconclusive，因为不是数学命题）。
"""
import json
import os
import subprocess
import sys
import time

out = {"pip": {}, "imports": {}, "tests": {}, "timing": {}}


def try_import(name):
    try:
        m = __import__(name)
        return m, getattr(m, "__version__", None)
    except Exception as e:
        return None, "ERR:%s" % type(e).__name__


mod, ver = try_import("igraph")
out["imports"]["before"] = {"ok": mod is not None, "version": ver}
if mod is None:
    for pkg in ("igraph", "python-igraph"):
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", pkg],
                               capture_output=True, text=True, timeout=300)
            rc, tail = r.returncode, ((r.stdout or "") + (r.stderr or ""))[-400:]
        except Exception as e:
            rc, tail = None, "EXC:%s" % type(e).__name__
        out["pip"][pkg] = {"rc": rc, "sec": round(time.time() - t0, 1), "tail": tail}
        mod, ver = try_import("igraph")
        if mod is not None:
            break
out["imports"]["after"] = {"ok": mod is not None, "version": ver}

nx_mod, nx_ver = try_import("networkx")
out["imports"]["networkx"] = {"ok": nx_mod is not None, "version": nx_ver}


if mod is not None:
    ig = mod

    def canon_key(g):
        # 规范标号：BLISS 给一个置换，把图按该置换重排后取排序边表 + 颜色作为键
        perm = g.canonical_permutation()
        h = g.permute_vertices(perm)
        edges = tuple(sorted(tuple(sorted(e)) for e in h.get_edgelist()))
        return (g.vcount(), edges)

    def canon_key_colored(g, colors):
        perm = g.canonical_permutation(color=list(colors))
        h = g.permute_vertices(perm)
        edges = tuple(sorted(tuple(sorted(e)) for e in h.get_edgelist()))
        return (g.vcount(), tuple(sorted(colors)), edges)

    # 1) 同构对：C5 与它的重标号
    a = ig.Graph(edges=[(0, 1), (1, 2), (2, 3), (3, 4), (4, 0)], n=5)
    ren = [3, 0, 4, 1, 2]
    b = a.permute_vertices(ren)
    out["tests"]["iso_pair_same_key"] = {"a": canon_key(a) == canon_key(b),
                                        "b": canon_key(a), "c": canon_key(b)}
    # 2) 非同构：P4 vs K1,3（度数序列相同）
    p4 = ig.Graph(edges=[(0, 1), (1, 2), (2, 3)], n=4)
    k13 = ig.Graph(edges=[(0, 1), (0, 2), (0, 3)], n=4)
    out["tests"]["noniso_differ"] = {"differ": canon_key(p4) != canon_key(k13)}
    # 3) 带颜色：同一张图两种颜色分配必须给不同键；同构+同色必须同键
    c1 = [0, 0, 1, 1, 1]
    c2 = [0, 0, 0, 1, 1]
    out["tests"]["colored"] = {
        "diff_colors_diff_key": canon_key_colored(a, c1) != canon_key_colored(a, c2),
        "iso_colored_same_key": canon_key_colored(a, c1) == canon_key_colored(b, [c1[i] for i in ren]),
    }
    # 4) 计时：12 顶点 4-正则图
    if nx_mod is not None:
        try:
            G = nx_mod.random_regular_graph(4, 12, seed=7)
            g = ig.Graph(n=12, edges=[tuple(e) for e in G.edges()])
            n_rep = 200
            t0 = time.time()
            for _ in range(n_rep):
                canon_key(g)
            out["timing"]["canon_12_4"] = {"per_call_ms": round(1000 * (time.time() - t0) / n_rep, 3),
                                           "reps": n_rep}
        except Exception as e:
            out["timing"]["canon_12_4"] = "ERR:%s" % type(e).__name__

payload = {
    "result": "inconclusive",
    "bound": "tooling probe only (no mathematical claim)",
    "strategy": "pip install igraph -> BLISS canonical labeling tests (iso / non-iso / colored) + timing",
    "scaling": out["timing"],
    "detail": out,
}
print("REPRO_RESULT:" + json.dumps(payload, ensure_ascii=False))
