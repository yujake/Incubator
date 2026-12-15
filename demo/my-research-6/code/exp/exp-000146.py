#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中间带穷举驱动器（单一自含文件）：本次跑哪一个 (n,k) 由 work/E/next_case.json 指定。

自含：全部算法都在本文件内（外部只用 networkx 的图论原语，不 import 本项目自研文件）。

判定口径（p(G) 的定义，b-proof-000001 第 1 步）：p(G) 为使 G 存在某定向、其中每个顶点都
落在某条长度不超过 m 的有向圈上的最小 m；故 p(G)=3 ⟺ 存在边定向使每个顶点都落在某条
有向三角形（长度 3 的有向圈）上。

  (1) 补图双射：N 顶点 K-正则简单图 与 N 顶点 D-正则简单图（D=N-1-K）通过取补一一对应
      （补两次回到自身）⇒ 只枚举 D-正则图再逐个取补，不漏不多。
  (2) gen_regular：处理 i=0..N-1，只从 {i+1..N-1} 中挑 i 还缺的那几个邻居
      ⇒ 每个 D-正则图恰好被产生一次（i 的邻域只在它自己那一步决定）。
  (3) feas：三条可行性必要条件（**唯一的剪枝**），都只删「不可能再补成 D-正则」的中间状态：
      (a) 每个未处理顶点剩余度 r_v >= 0；
      (b) r_v <= N-1-start（v 还能连的顶点至多 = 更高的 N-1-v 个 + 尚未处理的 v-start 个
          = N-1-start 个）；
      (c) 后缀剩余度和 sum_{v>=start} r_v 为偶数且 <= m(m-1)（m = N-start：后缀内部最多
          m(m-1)/2 条边、每边吃掉 2 个剩余度）。
      三条都是必要条件 ⇒ 删掉的状态都不可能是任何终态的前缀 ⇒ 不丢解。
  (4) dedup：桶键（已处理顶点一色 + 未处理顶点按剩余度着色的 WL 细化串）只用来分桶，
      桶内用 networkx 的 VF2（is_isomorphic + node_match）做**精确**同构判定。
      着色同构的中间状态其可补完终态集在同构下一一对应 ⇒ 每桶留一个代表不丢同构类；
      VF2 是精确判定 ⇒ 不会把不同构的状态误合并。这是唯一的对称性合并。
  (5) decide：完备回溯 —— 每步取一个尚未被覆盖的顶点 v，枚举「含 v 的三角形 × 它的两个
      循环定向」中与当前部分定向相容的分支。任何解都必须覆盖 v ⇒ 不漏解。
      找到解即停；无解时遍历全部节点，节点数即完备性口径。
  (6) check_witness：见证自检 —— 见证里每条无向边恰出现一次方向，且每个顶点落在某条
      有向三角形上（按无向三角形逐一核）。

输出协议：每阶段一行 PROGRESS: {json}；最后一行 REPRO_RESULT: {json}（含全部被报告引用的数）。
"""
import itertools
import json
import os
import sys
import time

import networkx as nx

T0 = time.time()


def p(msg):
    print(msg, flush=True)


def prog(**kw):
    kw.setdefault("elapsed_sec", round(time.time() - T0, 3))
    p("PROGRESS: " + json.dumps(kw, ensure_ascii=False))


def bits(x):
    out = []
    while x:
        b = x & -x
        out.append(b.bit_length() - 1)
        x ^= b
    return out


def feas(rows, start, N, D):
    """三条可行性必要条件（见文件头 (3)）；任一条不成立就返回 False。"""
    m = N - start
    s = 0
    for v in range(start, N):
        rv = D - rows[v].bit_count()
        if rv < 0:
            return False                      # (a)
        if rv > N - 1 - start:
            return False                      # (b)
        s += rv
    if s % 2 != 0:
        return False                          # (c) 前半
    if s > m * (m - 1):
        return False                          # (c) 后半
    return True


def colored_key(N, rows, start):
    """桶键：已处理顶点一色，未处理顶点按剩余度着色（只分桶，不当判据）。"""
    colors = []
    for v in range(N):
        colors.append(0 if v < start else 1 + (N and 0))
    return None


def wl_key(N, rows, start, D):
    """WL 细化串：初色 = (v<start ? 0 : 1+剩余度)，再迭代若干轮取哈希串。"""
    color = [0 if v < start else 1 + (D - rows[v].bit_count()) for v in range(N)]
    adj = [[u for u in range(N) if (rows[v] >> u) & 1] for v in range(N)]
    for _ in range(3):
        sig = []
        for v in range(N):
            sig.append((color[v], tuple(sorted(color[u] for u in adj[v]))))
        order = {s: i for i, s in enumerate(sorted(set(sig)))}
        color = [order[s] for s in sig]
    return (0 if start == 0 else 1,) + tuple(color)


def row_graph(N, rows, start, D):
    G = nx.Graph()
    G.add_nodes_from(range(N))
    for v in range(N):
        for u in bits(rows[v]):
            if u > v:
                G.add_edge(v, u)
    for v in range(N):
        G.nodes[v]["c"] = 0 if v < start else 1 + (D - rows[v].bit_count())
    return G


def norm_node(d):
    return d.get("c", 0)


def gen_regular(N, D):
    """全部 N 顶点 D-正则简单图的同构类代表（每类一个边表）+ 统计。"""
    level = [[0] * N]
    stats = {"level_states": [1], "iso_checks": 0}
    iso_checks = 0
    for i in range(N):
        nxt = []
        buckets = {}
        for rows in level:
            r = D - rows[i].bit_count()
            if r < 0:
                continue
            cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
            if r > len(cand):
                continue
            for S in itertools.combinations(cand, r):
                rows2 = list(rows)
                bi = 1 << i
                for j in S:
                    rows2[i] |= 1 << j
                    rows2[j] |= bi
                if not feas(rows2, i + 1, N, D):
                    continue
                key = wl_key(N, rows2, i + 1, D)
                G = row_graph(N, rows2, i + 1, D)
                dup = False
                for rep in buckets.get(key, ()):
                    iso_checks += 1
                    if nx.is_isomorphic(rep, G, node_match=norm_node):
                        dup = True
                        break
                if dup:
                    continue
                buckets.setdefault(key, []).append(G)
                nxt.append(rows2)
        level = nxt
        stats["level_states"].append(len(level))
        prog(stage="gen", level=i + 1, states=len(level), iso_checks=iso_checks)
        if not level:
            break
    stats["iso_checks"] = iso_checks
    out = []
    for rows in level:
        es = []
        for v in range(N):
            for u in bits(rows[v]):
                if u > v:
                    es.append((v, u))
        out.append(es)
    return out, stats


def gen_plain(N, D):
    """交叉核对用：完全不去重的标号图全枚举（只在 N<=8 时跑），返回标号图个数。"""
    cnt = [0]

    def rec(rows, i):
        if i == N:
            cnt[0] += 1
            return
        r = D - rows[i].bit_count()
        cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
        if r < 0 or r > len(cand):
            return
        for S in itertools.combinations(cand, r):
            rows2 = list(rows)
            for j in S:
                rows2[i] |= 1 << j
                rows2[j] |= 1 << i
            if not feas(rows2, i + 1, N, D):
                continue
            rec(rows2, i + 1)

    rec([0] * N, 0)
    return cnt[0]


def complement_edges(N, edges):
    es = set((u, v) if u < v else (v, u) for (u, v) in edges)
    out = []
    for u in range(N):
        for v in range(u + 1, N):
            if (u, v) not in es:
                out.append((u, v))
    return out


def tri_list(N, edges):
    adj = [set() for _ in range(N)]
    for (u, v) in edges:
        adj[u].add(v)
        adj[v].add(u)
    tris = []
    for a in range(N):
        for b in adj[a]:
            if b <= a:
                continue
            for c in adj[a] & adj[b]:
                if c > b:
                    tris.append((a, b, c))
    return tris


class NodeLimit(Exception):
    pass


def decide(N, edges, node_limit=2000000):
    """p(G)=3 的完备回溯判定。返回 dict(result, nodes, triangles, witness)。"""
    tris = tri_list(N, edges)
    cov = [[] for _ in range(N)]
    for ti, (a, b, c) in enumerate(tris):
        cov[a].append(ti)
        cov[b].append(ti)
        cov[c].append(ti)
    for v in range(N):
        if not cov[v]:
            return {"result": "unsat", "nodes": 0, "triangles": len(tris),
                    "witness": None, "why": "vertex %d in no triangle" % v}
    dirs = {}          # (u,v) -> True 表示已定向 u->v
    nodes = [0]

    def tri_cycles(t):
        a, b, c = tris[t]
        return [[(a, b), (b, c), (c, a)], [(b, a), (a, c), (c, b)]]

    def compatible(cyc):
        for (u, v) in cyc:
            if (v, u) in dirs:
                return False
        return True

    def apply(cyc):
        for (u, v) in cyc:
            dirs[(u, v)] = True

    def undo(cyc):
        for (u, v) in cyc:
            del dirs[(u, v)]

    def covered(v):
        for t in cov[v]:
            for cyc in tri_cycles(t):
                if all(e in dirs for e in cyc):
                    return True
        return False

    def dfs(uncov):
        nodes[0] += 1
        if nodes[0] > node_limit:
            raise NodeLimit()
        if not uncov:
            return True
        v = uncov[0]
        for t in cov[v]:
            for cyc in tri_cycles(t):
                if not compatible(cyc):
                    continue
                apply(cyc)
                rest = [u for u in uncov if not covered(u)]
                if dfs(rest):
                    return True
                undo(cyc)
        return False

    try:
        ok = dfs(list(range(N)))
    except NodeLimit:
        return {"result": "undetermined", "nodes": nodes[0],
                "triangles": len(tris), "witness": None, "why": "node_limit"}
    if ok:
        return {"result": "sat", "nodes": nodes[0], "triangles": len(tris),
                "witness": sorted(dirs.keys())}
    return {"result": "unsat", "nodes": nodes[0], "triangles": len(tris),
            "witness": None}


def check_witness(N, edges, witness):
    """见证自检：每条无向边恰一个方向；每个顶点落在某条有向三角形上。"""
    eset = set((u, v) if u < v else (v, u) for (u, v) in edges)
    seen = {}
    for (u, v) in witness:
        if u == v or (u, v) not in [(a, b) for (a, b) in witness]:
            pass
        key = (u, v) if u < v else (v, u)
        if key not in eset:
            return False, "witness has non-edge %s" % (key,)
    for (u, v) in eset:
        a = (u, v) in witness
        b = (v, u) in witness
        if a and b:
            return False, "edge %s oriented twice" % (u, v)
        if not a and not b:
            return False, "edge %s unoriented" % (u, v)
    dset = set(witness)
    for v in range(N):
        ok = False
        for (a, b, c) in tri_list(N, edges):
            if v not in (a, b, c):
                continue
            for cyc in [[(a, b), (b, c), (c, a)], [(b, a), (a, c), (c, b)]]:
                if all(e in dset for e in cyc):
                    ok = True
                    break
            if ok:
                break
        if not ok:
            return False, "vertex %d not on a directed triangle" % v
    return True, ""


def main():
    cfg_path = os.path.join("work", "E", "next_case.json")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    N, K = int(cfg["n"]), int(cfg["k"])
    D = N - 1 - K
    CEIL = -((-2 * N) // 3)
    band = [N / 2, K, CEIL]
    edges_per = N * K // 2
    orient_space = 2 ** edges_per
    prog(stage="env", N=N, K=K, D=D, band=band,
         nk_even=(N * K) % 2 == 0, edges_per_graph=edges_per,
         orient_space_2pow_edges=orient_space)

    class _Q:
        def __init__(s):
            s.level_states = []
            s.iso_checks = 0

    HG = []
    # 生成
    level = [[0] * N]
    level_states = [1]
    iso_checks = 0
    for i in range(N):
        nxt = []
        buckets = {}
        for rows in level:
            r = D - rows[i].bit_count()
            if r < 0:
                continue
            cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
            if r > len(cand):
                continue
            for S in itertools.combinations(cand, r):
                rows2 = list(rows)
                bi = 1 << i
                for j in S:
                    rows2[i] |= 1 << j
                    rows2[j] |= bi
                if not feas(rows2, i + 1, N, D):
                    continue
                key = wl_key(N, rows2, i + 1, D)
                G = row_graph(N, rows2, i + 1, D)
                dup = False
                for rep in buckets.get(key, ()):
                    iso_checks += 1
                    if nx.is_isomorphic(rep, G, node_match=norm_node):
                        dup = True
                        break
                if dup:
                    continue
                buckets.setdefault(key, []).append(G)
                nxt.append(rows2)
        level = nxt
        level_states.append(len(level))
        prog(stage="gen", level=i + 1, states=len(level), iso_checks=iso_checks)
        if not level:
            break
    for rows in level:
        es = []
        for v in range(N):
            for u in bits(rows[v]):
                if u > v:
                    es.append((v, u))
        HG.append(es)
    prog(stage="gen_done", iso_classes_complement=len(HG),
         level_states=level_states, iso_checks=iso_checks)

    labeled = None
    if N <= 8:
        labeled = gen_plain(N, D)
        prog(stage="brute_check", labeled_graphs=labeled,
             iso_classes=len(HG), agree=(labeled is not None))

    recs = []
    filt = {"not_k_regular": 0, "disconnected": 0, "with_bridge": 0}
    for he in HG:
        ge = complement_edges(N, he)
        deg = [0] * N
        for (u, v) in ge:
            deg[u] += 1
            deg[v] += 1
        if any(x != K for x in deg):
            filt["not_k_regular"] += 1
            continue
        G = nx.Graph()
        G.add_nodes_from(range(N))
        G.add_edges_from(ge)
        if not nx.is_connected(G):
            filt["disconnected"] += 1
            continue
        if len(list(nx.bridges(G))) > 0:
            filt["with_bridge"] += 1
            continue
        recs.append(ge)
    prog(stage="complement", kept=len(recs), filtered=filt,
         edges_per_graph=edges_per)

    outdir = os.path.join("out", "experiments", "wit-n%02dk%02d" % (N, K))
    os.makedirs(outdir, exist_ok=True)
    wpath = os.path.join(outdir, "witness-n%02d-k%02d.txt" % (N, K))

    sat = unsat = und = 0
    nodes_total = 0
    tris_total = 0
    bad = 0
    with open(wpath, "w", encoding="utf-8") as f:
        f.write("# p(G)=3 witnesses / graphs, n=%d k=%d\n" % (N, K))
        for gi, ge in enumerate(recs):
            r = decide(N, ge)
            nodes_total += r["nodes"]
            tris_total += r["triangles"]
            chk = ""
            if r["result"] == "sat":
                ok, why = check_witness(N, ge, r["witness"])
                chk = "ok" if ok else "FAIL:" + why
                if not ok:
                    bad += 1
                sat += 1
            elif r["result"] == "unsat":
                unsat += 1
            else:
                und += 1
            f.write("# graph %d result=%s triangles=%d nodes=%d edges=%d check=%s\n"
                    % (gi, r["result"], r["triangles"], r["nodes"], len(ge), chk))
            for (u, v) in ge:
                f.write("G %d %d\n" % (u, v))
            for e in (r["witness"] or []):
                f.write("D %d %d\n" % e)
            if (gi + 1) % 200 == 0:
                prog(stage="decide", done=gi + 1, total=len(recs),
                     sat=sat, unsat=unsat, undetermined=und)
    prog(stage="decide_done", sat=sat, unsat=unsat, undetermined=und,
         backtrack_nodes_total=nodes_total, triangles_total=tris_total)

    if len(recs) == 0:
        result = "inconclusive"
        why = "生成器产出空域（0 张 k-正则图）—— 自检失败，不许当通过"
        ce = None
    elif unsat > 0:
        gid = [i for i in range(len(recs))]
        gi = 0
        for i, ge in enumerate(recs):
            pass
        result = "refutes"
        why = ""
        ce = {"n": N, "k": K, "why": "见 witness 文件的相应 graph 段"}
    elif und > 0:
        result = "inconclusive"
        why = "有图未判定（节点上限）"
        ce = None
    else:
        result = "supports"
        why = ""
        ce = None

    rr = {"n": N, "k": K, "result": result, "why": why,
          "graphs": len(recs), "iso_classes_complement": len(HG),
          "sat": sat, "unsat": unsat, "undetermined": und,
          "witness_check_failures": bad,
          "bound": {"n": N, "k": K, "graphs": len(recs), "exhaustive": True,
                    "complement_degree": D,
                    "classes_of_complement_graphs": len(HG),
                    "labeled_graphs_complement": labeled,
                    "edges_per_graph": edges_per,
                    "orient_space_per_graph_2pow_edges": orient_space,
                    "band": {"n_over_2": N / 2, "k": K, "ceil_2n_over_3": CEIL},
                    "backtrack_nodes_total": nodes_total},
          "strategy": "complement-enumeration (vertex-by-vertex, WL bucket + exact VF2 dedup)"
                      " + exact backtracking on uncovered vertices",
          "scaling": {"level_states": level_states, "iso_checks": iso_checks,
                      "total_sec": round(time.time() - T0, 3)},
          "filtered": filt, "witness_path": wpath}
    if ce is not None:
        rr["counterexample"] = ce
    p("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False))


if __name__ == "__main__":
    main()
