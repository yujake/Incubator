#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(n,k)=(11,6) 穷举判定：每个 11 顶点、连通、无桥、6-正则简单图 G 是否 p(G)=3。

p(G) 的定义（manuscripts/B/b-proof-000001.md 第 1 步）：p(G) = 使 G 存在某定向、其中每个
顶点都落在某条长度不超过 m 的有向圈上的最小 m。故 p(G)=3 等价于：存在边定向使每个顶点
都落在某条有向三角形（长度 3 的有向圈）上。

自含脚本：全部算法在本文件内（外部只用 networkx 的图论原语，不 import 本项目自研文件）。

  (1) 补图双射：N 顶点 K-正则简单图 与 N 顶点 D-正则简单图（D=N-1-K）通过取补一一对应
      （补两次回到自身）⇒ 只枚举 D-正则图再逐个取补，不漏不多。本档 N=11,K=6 ⇒ D=4。
  (2) gen_regular：处理 i=0..N-1，只从 {i+1..N-1} 里挑 i 还缺的邻居 ⇒ 每个 D-正则图
      恰好被产生一次（i 的邻域只在它自己那一步决定，之后没人能再给 i 加边）。
  (3) feas：三条可行性必要条件（**唯一的剪枝**），每条只删「不可能再补成 D-正则」的中间状态：
      (a) 剩余度非负；(b) 每个未处理顶点剩余度 <= 它还能连的对象数上界 (N-1-start)；
      (c) 后缀剩余度总和必须为偶数（每次加边消耗 2）且 <= m(m-1)（m=N-start 个点的对数上界）。
      这三条都是必要条件，故删掉的都不是任何终态的前缀 ⇒ 不丢解。
  (4) dedup：中间状态（已处理顶点一色；未处理顶点按剩余度着色）先按着色桶键分组，桶内再用
      networkx 的 VF2（is_isomorphic + node_match）做**精确**同构判定。着色同构的两个中间
      状态其可补完终态集在同构下一一对应 ⇒ 每桶留一个代表不丢同构类；VF2 是精确判定，
      不会把不同构的状态误合并。这是**唯一**的对称性合并动作。
  (5) decide：p(G)=3 的完备回溯 —— 每步取一个尚未被覆盖的顶点 v，枚举「含 v 的三角形 ×
      它的两个循环定向」中与当前部分定向相容的分支。任何解都必须覆盖 v ⇒ 不漏解。
  (6) check_witness：见证自检（每条边恰一个方向 + 每个顶点落在某条有向三角形上）。

输出协议：每阶段一行 PROGRESS: {json}；末行 REPRO_RESULT: {json}。报告只引本程序打印出来的数。
"""
import itertools
import json
import platform
import time

try:
    import networkx as nx
except Exception as e:  # pragma: no cover
    nx = None
    _NXERR = repr(e)

N = 11
K = 6
D = N - 1 - K          # 补图度 = 4
CEIL2N3 = -((-2 * N) // 3)   # ceil(2N/3) = 8
T0 = time.time()


def p(o):
    print("PROGRESS: " + json.dumps(o, ensure_ascii=False), flush=True)


def bits(x):
    out = []
    while x:
        b = x & -x
        out.append(b.bit_length() - 1)
        x ^= b
    return out


def rows_edges(rows):
    out = []
    for v in range(N):
        for u in bits(rows[v] & ~((1 << (v + 1)) - 1)):
            out.append((v, u))
    return out


def feas(rows, start):
    res = [D - rows[v].bit_count() for v in range(start, N)]
    for r in res:
        if r < 0 or r > (N - 1 - start):
            return False
    s = sum(res)
    m = N - start
    if s % 2 != 0:
        return False
    if s > m * (m - 1):
        return False
    return True


def colored(rows, start):
    return [0] * start + [1 + (D - rows[v].bit_count()) for v in range(start, N)]


def mk(rows, colors):
    G = nx.Graph()
    G.add_nodes_from(range(N))
    for (u, v) in rows_edges(rows):
        G.add_edge(u, v)
    for v in range(N):
        G.nodes[v]["c"] = colors[v]
    return G


def nm(a, b):
    return a["c"] == b["c"]


def gen_regular():
    level = [[0] * N]
    stats = [1]
    iso = 0
    for i in range(N):
        buckets = {}
        nxt = []
        for rows in level:
            r = D - rows[i].bit_count()
            cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
            if r < 0 or r > len(cand):
                continue
            for S in itertools.combinations(cand, r):
                rows2 = list(rows)
                bi = 1 << i
                for j in S:
                    rows2[i] |= 1 << j
                    rows2[j] |= bi
                if not feas(rows2, i + 1):
                    continue
                cols = colored(rows2, i + 1)
                key = tuple(sorted((cols[v], tuple(sorted(cols[u] for u in bits(rows2[v]))))
                                   for v in range(N)))
                G = mk(rows2, cols)
                dup = False
                for rep in buckets.get(key, ()):
                    iso += 1
                    if nx.is_isomorphic(rep, G, node_match=nm):
                        dup = True
                        break
                if dup:
                    continue
                buckets.setdefault(key, []).append(G)
                nxt.append(rows2)
        level = nxt
        stats.append(len(level))
        p({"stage": "gen", "level": i + 1, "states": len(level), "iso_checks": iso})
        if not level:
            break
    return [rows_edges(r) for r in level], stats, iso


def tri_data(edges):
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
    return adj, tris


def decide(edges):
    adj, tris = tri_data(edges)
    by_v = [[] for _ in range(N)]
    for t in tris:
        a, b, c = t
        cyc = [[(a, b), (b, c), (c, a)], [(a, c), (c, b), (b, a)]]
        for v in t:
            for k in range(2):
                by_v[v].append((t, cyc[k]))
    for v in range(N):
        if not by_v[v]:
            return {"result": "unsat", "nodes": 0, "triangles": len(tris),
                    "why": "vertex %d in no triangle" % v}
    orient = {}
    nodes = [0]

    def ok(cyc):
        for (u, v) in cyc:
            if (u, v) in orient or (v, u) in orient:
                return False
        return True

    def rec(covered):
        nodes[0] += 1
        if len(covered) == N:
            return True
        v = min((x for x in range(N) if x not in covered),
                key=lambda x: sum(1 for (t, cyc) in by_v[x] if ok(cyc)))
        for (t, cyc) in by_v[v]:
            if not ok(cyc):
                continue
            for (a, b) in cyc:
                orient[(a, b)] = 1
            if rec(set(covered) | set(t)):
                return True
            for (a, b) in cyc:
                del orient[(a, b)]
        return False

    good = rec(set())
    if good:
        return {"result": "sat", "nodes": nodes[0], "triangles": len(tris),
                "witness": sorted(orient.keys())}
    return {"result": "unsat", "nodes": nodes[0], "triangles": len(tris),
            "why": "complete backtracking exhausted all branches"}


def check_witness(edges, dirs):
    und = set(tuple(sorted(e)) for e in edges)
    seen = {}
    for (u, v) in dirs:
        key = tuple(sorted((u, v)))
        if key not in und:
            return False, "not_an_edge:%s" % (key,)
        if key in seen:
            return False, "twice:%s" % (key,)
        seen[key] = (u, v)
    for key in und:
        if key not in seen:
            seen[key] = (key[0], key[1])
    adj = [set() for _ in range(N)]
    for (u, v) in seen.values():
        adj[u].add(v)
    bad = [v for v in range(N) if not any(b in adj[a] and v in adj[b]
                                          for a in adj[v] for b in adj[a])]
    if bad:
        return False, "uncovered:%s" % bad
    return True, "ok"


def main():
    band = {"n_over_2": N / 2, "ceil_2n_over_3": CEIL2N3,
            "k": K, "nk_even": (N * K) % 2 == 0, "k_le_n_minus_1": K <= N - 1,
            "in_band": (N / 2 < K <= CEIL2N3)}
    p({"stage": "env", "python": platform.python_version(),
       "networkx": getattr(nx, "__version__", "?"), "N": N, "K": K, "D": D,
       "edges_per_graph": N * K // 2,
       "orient_space_2pow_edges": 2 ** (N * K // 2), "band": band})
    HG, stats, iso = gen_regular()
    p({"stage": "gen_done", "classes_complement": len(HG), "level_states": stats,
       "iso_checks": iso})

    recs = []
    filt = {"not_k_regular": 0, "disconnected": 0, "with_bridge": 0}
    for he in HG:
        es = set((u, v) if u < v else (v, u) for (u, v) in he)
        ge = [(u, v) for u in range(N) for v in range(u + 1, N) if (u, v) not in es]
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
    p({"stage": "complement", "from_complement_classes": len(HG),
       "kept_connected_bridgeless": len(recs), "filtered": filt})

    sat = unsat = und = 0
    nodes_total = 0
    out = []
    for gi, ge in enumerate(recs):
        r = decide(ge)
        nodes_total += r["nodes"]
        rec = {"graph_id": gi, "edges": ge, "result": r["result"],
               "nodes": r["nodes"], "triangles": r["triangles"]}
        if r["result"] == "sat":
            good, why = check_witness(ge, r["witness"])
            rec["check"] = "ok" if good else "FAIL:" + why
            rec["witness"] = r["witness"]
            sat += 1
        elif r["result"] == "unsat":
            rec["why"] = r.get("why", "")
            unsat += 1
        else:
            und += 1
        out.append(rec)
        if (gi + 1) % 200 == 0:
            p({"stage": "decide", "done": gi + 1, "total": len(recs),
               "sat": sat, "unsat": unsat})
    p({"stage": "decide_done", "graphs": len(recs), "sat": sat, "unsat": unsat,
       "undetermined": und, "backtrack_nodes_total": nodes_total,
       "witness_check_failures": sum(1 for r in out if r.get("check", "ok") != "ok")})

    ce = None
    if len(recs) == 0:
        result, why = "inconclusive", "生成器产出空域（0 张 k-正则图）—— 自检失败，不当通过"
    elif unsat > 0:
        result, why = "refutes", ""
        gid = [r["graph_id"] for r in out if r["result"] == "unsat"][0]
        ce = {"n": N, "k": K, "graph_index": gid, "edges": recs[gid],
              "triangles": out[gid]["triangles"], "search_nodes": out[gid]["nodes"]}
    elif und > 0:
        result, why = "inconclusive", "有图未判定"
    else:
        result, why = "supports", ""

    rr = {"n": N, "k": K, "result": result, "why": why,
          "graphs": len(recs), "iso_classes_complement": len(HG),
          "sat": sat, "unsat": unsat, "undetermined": und,
          "level_states": stats,
          "bound": {"n": N, "k": K, "graphs": len(recs), "exhaustive": True,
                    "complement_degree": D,
                    "classes_of_complement_graphs": len(HG),
                    "edges_per_graph": N * K // 2,
                    "orient_space_per_graph_upper": 2 ** (N * K // 2),
                    "backtrack_nodes_total": nodes_total,
                    "band": band},
          "strategy": "complement-enumeration (vertex-by-vertex) + exact VF2 iso dedup + exact backtracking on uncovered vertices",
          "scaling": {"level_states": stats, "iso_checks": iso,
                      "total_sec": round(time.time() - T0, 3)},
          "filtered": filt}
    if ce is not None:
        rr["counterexample"] = ce
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
