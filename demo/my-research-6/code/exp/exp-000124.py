#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(n,k)=(7,4) 穷举判定：每个 7 顶点、连通、无桥、4-正则简单图 G 是否 p(G)=3。

本文件自含全部算法（外部只用 networkx 的图论原语与 pysat 的 Glucose3，两者都是第三方库）：
  feas        三条可行性必要条件（唯一的剪枝，逐条见下），只删「不可能补成 D-正则」的前缀 ⇒ 不丢解
  gen_regular 逐顶点指定邻居生成全部 D-正则图（D 是补图度），每个图恰好产生一次
  colored_key + VF2  中间状态的着色同构去重（唯一的对称性合并，精确判定）
  gen_plain   交叉核对：完全不去重的标号图全枚举，给出 labeled_graphs
  dedup_exact 交叉核对：对 gen_plain 的产出做末级精确同构去重
  decide      p(G)=3 的完备回溯（未覆盖顶点 × 含它的三角形 × 2 个循环定向）
  check_witness 见证自检（每条边恰一个方向 + 每个顶点落在某条有向三角形上）
  pysat_check 独立 CNF 编码的交叉核对

本档的硬数字（报告只引这些被打印出来的数）：
  N=7, K=4, 补图度 D = N-1-K = 2, 每图边数 = N*K//2 = 14
  定向空间 = 2**(N*K//2) = 2**14 = 16384（完备回溯在含未覆盖顶点的三角形分支上枚举）
  带的位置：n/2 = 3.5 < K = 4 <= ceil(2n/3) = 5
"""
import itertools
import json
import os
import time

import networkx as nx

N, K = 7, 4
D = N - 1 - K                 # 2
EDGES_PER_GRAPH = N * K // 2  # 14
ORIENT_SPACE = 2 ** EDGES_PER_GRAPH   # 16384
CEIL2N3 = -((-2 * N) // 3)    # 5
OUTDIR = os.path.join("out", "experiments", "wit-n%02dk%02d" % (N, K))
T0 = time.time()


def p(obj):
    print("PROGRESS: " + json.dumps(obj, ensure_ascii=False), flush=True)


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


# ---------------------------------------------------------------- 生成段
def feas(rows, start):
    """三条可行性必要条件（必要、非充分）：
    (1) 后缀每个顶点剩余度 r_v >= 0；
    (2) r_v <= m-1（m = N-start：后缀内只有 m-1 个可能的伙伴，与已处理顶点之间的边已定死）；
    (3) 后缀剩余度总和 S 为偶数且 S <= m(m-1)（剩余边都落在后缀内部，握手引理）。
    三条都只排除「无论怎么补都补不成 D-正则」的前缀，故删掉的不是任何终态的前缀 ⇒ 不丢解。
    """
    m = N - start
    S = 0
    for v in range(start, N):
        r = D - rows[v].bit_count()
        if r < 0 or r > m - 1:
            return False
        S += r
    return (S % 2 == 0) and (S <= m * (m - 1))


def colored_key(rows, start):
    key = []
    for v in range(start, N):
        r = D - rows[v].bit_count()
        nb = sorted(D - rows[u].bit_count() for u in bits(rows[v]) if u >= start)
        hi = sum(1 for u in bits(rows[v]) if u < start)
        key.append((r, tuple(nb), hi))
    return (start, tuple(sorted(key)))


def make_nx(rows, start):
    G = nx.Graph()
    G.add_nodes_from(range(N))
    for (u, v) in rows_edges(rows):
        G.add_edge(u, v)
    for v in range(N):
        G.nodes[v]["c"] = 0 if v < start else 1 + (D - rows[v].bit_count())
    return G


def nm(a, b):
    return a["c"] == b["c"]


def gen_regular():
    level = [[0] * N]
    iso = 0
    stats = [{"level": 0, "states": 1}]
    for i in range(N):
        nxt = []
        buckets = {}
        for rows in level:
            r = D - rows[i].bit_count()
            cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
            if r < 0 or r > len(cand):
                continue
            for S in itertools.combinations(cand, r):
                r2 = list(rows)
                for j in S:
                    r2[i] |= 1 << j
                    r2[j] |= 1 << i
                if not feas(r2, i + 1):
                    continue
                key = colored_key(r2, i + 1)
                G = make_nx(r2, i + 1)
                dup = False
                for rep in buckets.get(key, ()):
                    iso += 1
                    if nx.is_isomorphic(rep, G, node_match=nm):
                        dup = True
                        break
                if dup:
                    continue
                buckets.setdefault(key, []).append(G)
                nxt.append(r2)
        level = nxt
        stats.append({"level": i + 1, "states": len(level)})
        p({"stage": "gen", "level": i + 1, "states": len(level), "iso_checks": iso})
        if not level:
            break
    return [rows_edges(r) for r in level], stats, iso


def gen_plain():
    out = []

    def rec(rows, i):
        if i == N:
            out.append(rows_edges(rows))
            return
        r = D - rows[i].bit_count()
        cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
        if r < 0 or r > len(cand):
            return
        for S in itertools.combinations(cand, r):
            r2 = list(rows)
            for j in S:
                r2[i] |= 1 << j
                r2[j] |= 1 << i
            if not feas(r2, i + 1):
                continue
            rec(r2, i + 1)

    rec([0] * N, 0)
    return out


def dedup_exact(edge_lists):
    reps = []
    for es in edge_lists:
        G = nx.Graph()
        G.add_nodes_from(range(N))
        G.add_edges_from(es)
        if not any(nx.is_isomorphic(G, H) for H in reps):
            reps.append(G)
    return reps


def complement_edges(edges):
    es = {(min(u, v), max(u, v)) for (u, v) in edges}
    return [(u, v) for u in range(N) for v in range(u + 1, N) if (u, v) not in es]


# ---------------------------------------------------------------- 判定段
def tri_data(edges):
    adj = {v: set() for v in range(N)}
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


def decide(edges, nodes_out, node_limit=2000000):
    idx = {(min(u, v), max(u, v)): i for i, (u, v) in enumerate(edges)}
    adj, tris = tri_data(edges)
    dirs = {}
    nodes = [0]

    def cyc(t):
        a, b, c = t
        return [[(a, b), (b, c), (c, a)], [(a, c), (c, b), (b, a)]]

    def cands_for(v):
        out = []
        for t in tris:
            if v not in t:
                continue
            for c in cyc(t):
                ok = True
                for (x, y) in c:
                    e = idx[(min(x, y), max(x, y))]
                    val = 1 if x < y else -1
                    if e in dirs and dirs[e] != val:
                        ok = False
                        break
                if ok:
                    out.append((t, c))
        return out

    def rec(uncovered):
        nodes[0] += 1
        if nodes[0] > node_limit:
            return None
        if not uncovered:
            return True
        best = None
        for v in uncovered:
            cs = cands_for(v)
            if not cs:
                return False
            if best is None or len(cs) < len(best[1]):
                best = (v, cs)
        v, cs = best
        for (t, c) in cs:
            added = []
            for (x, y) in c:
                e = idx[(min(x, y), max(x, y))]
                if e not in dirs:
                    dirs[e] = 1 if x < y else -1
                    added.append(e)
            rest = [w for w in uncovered if w not in t]
            got = rec(rest)
            if got:
                return True
            if got is None:
                return None
            for e in added:
                del dirs[e]
        return False

    got = rec(list(range(N)))
    if got is None:
        return {"result": "undetermined", "nodes": nodes[0], "triangles": len(tris), "witness": []}
    if not got:
        return {"result": "unsat", "nodes": nodes[0], "triangles": len(tris), "witness": []}
    # 补齐：未被任何有向三角形用到的边任意定向
    full = []
    for i, (u, v) in enumerate(edges):
        if i in dirs:
            full.append((u, v) if dirs[i] == 1 else (v, u))
        else:
            full.append((u, v))
    nodes_out.append(nodes[0])
    return {"result": "sat", "nodes": nodes[0], "triangles": len(tris), "witness": full}


def check_witness(edges, dirs_list):
    got = set()
    for (u, v) in dirs_list:
        k = (min(u, v), max(u, v))
        if k in got:
            return False, "edge directed twice:%s" % (k,)
        got.add(k)
    eset = {(min(u, v), max(u, v)) for (u, v) in edges}
    if got != eset:
        miss = eset - got
        ext = got - eset
        return False, "edges_missing:%d extra:%d first_missing:%s" % (len(miss), len(ext), sorted(miss)[:3])
    dadj = {v: set() for v in range(N)}
    for (u, v) in dirs_list:
        dadj[u].add(v)
    unc = []
    for v in range(N):
        found = False
        for a in dadj[v]:
            for b in dadj[a]:
                if b != v and v in dadj[b]:
                    found = True
                    break
            if found:
                break
        if not found:
            unc.append(v)
    if unc:
        return False, "uncovered:%s" % unc
    return True, ""


def pysat_check(edges):
    try:
        from pysat.solvers import Glucose3
    except Exception as e:
        return {"ok": None, "why": "pysat_missing:" + type(e).__name__}
    idx = {(min(u, v), max(u, v)): i + 1 for i, (u, v) in enumerate(edges)}
    nxt = [len(edges)]
    _, tris = tri_data(edges)
    clauses = []
    cover = {v: [] for v in range(N)}
    for t in tris:
        a, b, c = t

        def lit(x, y):
            e = idx[(min(x, y), max(x, y))]
            return e if x < y else -e

        x = nxt[0] + 1
        nxt[0] += 1
        p1 = [lit(a, b), lit(b, c), lit(c, a)]
        p2 = [lit(b, a), lit(c, b), lit(a, c)]
        for l in p1:
            clauses.append([-x, l])
        for l in p2:
            clauses.append([-x, l])
        clauses.append([x, -p1[0], -p1[1], -p1[2]])
        clauses.append([x, -p2[0], -p2[1], -p2[2]])
        for v in t:
            cover[v].append(x)
    for v in range(N):
        if not cover[v]:
            return {"ok": False, "why": "vertex %d in no triangle" % v, "clauses": len(clauses)}
        clauses.append(list(cover[v]))
    try:
        with Glucose3(bootstrap_with=clauses) as s:
            sat = s.solve()
    except Exception as e:
        return {"ok": None, "why": "pysat_error:" + type(e).__name__, "clauses": len(clauses)}
    return {"ok": bool(sat), "clauses": len(clauses), "vars": nxt[0]}


def main():
    band_ok = ((N * K) % 2 == 0) and (K <= N - 1) and (N / 2 < K <= CEIL2N3)
    p({"stage": "env", "python": __import__("platform").python_version(),
       "networkx": getattr(nx, "__version__", "?"), "N": N, "K": K, "D": D,
       "band": [N / 2, K, CEIL2N3], "band_ok": band_ok,
       "edges_per_graph": EDGES_PER_GRAPH, "orient_space": ORIENT_SPACE})
    if not band_ok:
        print("REPRO_RESULT: " + json.dumps({"result": "inconclusive", "n": N, "k": K,
                                             "why": "(n,k) 不在中间带内"}, ensure_ascii=False), flush=True)
        return
    os.makedirs(OUTDIR, exist_ok=True)

    HG, gstat, iso = gen_regular()
    p({"stage": "gen_done", "complement_classes": len(HG),
       "level_states": [s["states"] for s in gstat], "iso_checks": iso})

    labeled = gen_plain()
    reps = dedup_exact(labeled)
    brute = {"labeled_graphs": len(labeled), "iso_classes": len(reps),
             "agree_with_generator": (len(reps) == len(HG))}
    p({"stage": "brute_check", "detail": brute})

    recs = []
    filt = {"not_k_regular": 0, "disconnected": 0, "with_bridge": 0}
    for he in HG:
        ge = complement_edges(he)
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
    p({"stage": "complement", "kept": len(recs), "filtered": filt,
       "edges_per_graph": EDGES_PER_GRAPH})

    out = []
    sat = unsat = und = 0
    nodes_total = 0
    for gi, ge in enumerate(recs):
        nodes_out = []
        r = decide(ge, nodes_out)
        nodes_total += r["nodes"]
        rec = {"graph_id": gi, "edges": ge, "result": r["result"],
               "nodes": r["nodes"], "triangles": r["triangles"]}
        if r["result"] == "sat":
            good, why = check_witness(ge, r["witness"])
            rec["check"] = "ok" if good else "FAIL:" + why
            rec["witness"] = r["witness"]
            sat += 1
        elif r["result"] == "unsat":
            unsat += 1
        else:
            und += 1
        out.append(rec)
    p({"stage": "decide_done", "graphs": len(recs), "sat": sat, "unsat": unsat,
       "undetermined": und, "backtrack_nodes_total": nodes_total})

    xs = []
    for i in range(len(recs)):
        pr = pysat_check(recs[i])
        agree = None
        if pr.get("ok") is not None:
            agree = (pr["ok"] == (out[i]["result"] == "sat"))
        xs.append({"graph_id": i, "pysat": pr, "ours": out[i]["result"], "agree": agree})

    wpath = os.path.join(OUTDIR, "witness-n%02d-k%02d.txt" % (N, K))
    with open(wpath, "w", encoding="utf-8") as f:
        f.write("# p(G)=3 witnesses, n=%d k=%d; each block: 'G u v' undirected edges then 'D u v' directions\n" % (N, K))
        for rec in out:
            f.write("# graph %d result=%s triangles=%d nodes=%d\n"
                    % (rec["graph_id"], rec["result"], rec["triangles"], rec["nodes"]))
            for (u, v) in rec["edges"]:
                f.write("G %d %d\n" % (u, v))
            for (u, v) in rec.get("witness", []):
                f.write("D %d %d\n" % (u, v))

    ce = None
    if len(recs) == 0:
        result = "inconclusive"
        why = "生成器产出空域（0 张 k-正则图）—— 自检失败，不许当通过"
    elif unsat > 0:
        result = "refutes"
        gid = [i for i, r in enumerate(out) if r["result"] == "unsat"][0]
        ce = {"n": N, "k": K, "graph_index": gid, "edges": recs[gid],
              "triangles": out[gid]["triangles"], "search_nodes": out[gid]["nodes"]}
        why = ""
    elif und > 0:
        result = "inconclusive"
        why = "有图未判定（节点上限）"
    else:
        result = "supports"
        why = ""

    rr = {"n": N, "k": K, "result": result, "why": why,
          "graphs": len(recs), "iso_classes_complement": len(HG),
          "sat": sat, "unsat": unsat, "undetermined": und,
          "bound": {"n": N, "k": K, "graphs": len(recs), "exhaustive": True,
                    "complement_degree": D, "edges_per_graph": EDGES_PER_GRAPH,
                    "orient_space_per_graph": ORIENT_SPACE,
                    "classes_of_complement_graphs": len(HG),
                    "labeled_graphs": len(labeled),
                    "backtrack_nodes_total": nodes_total},
          "strategy": "complement-enumeration (vertex-by-vertex, colored key + exact VF2 dedup) + exact backtracking",
          "scaling": {"level_states": [s["states"] for s in gstat], "iso_checks": iso,
                      "total_sec": round(time.time() - T0, 3)},
          "filtered": filt, "brute_check": brute, "pysat_cross_check": xs,
          "witness_path": wpath}
    if ce is not None:
        rr["counterexample"] = ce
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
