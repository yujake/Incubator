#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(n,k)=(7,4) 穷举判定：每个 7 顶点、连通、无桥、4-正则简单图是否 p(G)=3。

自含脚本：全部算法都在本文件里（外部只用 networkx 的图论原语与 pysat 的 Glucose3，两者都是库、不是本项目的自研文件）：
  gen_regular   补图枚举：补图度 D = N-1-K = 2，逐顶点指定邻居生成全部 D-正则图
                （每个图恰好产生一次：顶点 i 的邻接只在自己那一步决定）
  feas          三条可行性必要条件（唯一的剪枝，见下）
  colored       中间状态着色（已处理顶点一色；未处理顶点按剩余度着色）
  gen_plain     交叉核对：完全不去重的标号图全枚举（只在 N<=8 时跑），给出 labeled_graphs
  dedup_exact   交叉核对：对 gen_plain 的产出做末级精确同构去重（networkx VF2）
  decide        p(G)=3 的完备回溯（未覆盖顶点 × 含它的三角形 × 2 个循环定向）
  check_witness 见证自检（每条边恰一个方向 + 每个顶点落在某条有向三角形上）
  pysat_check   独立 CNF 编码的交叉核对

报告里引用的每一个数都由本程序打印出来（level_states / labeled_graphs / iso_classes /
orient_space = 2^(N*K/2) / band 三元组 / filtered 计数），不引任何没打印过的数。
"""

import itertools
import json
import os
import platform
import time

import networkx as nx

N, K = 7, 4
D = N - 1 - K
CEIL2N3 = -((-2 * N) // 3)
EDGES = N * K // 2
OUTDIR = os.path.join("out", "experiments", "wit-n%02dk%02d" % (N, K))
T0 = time.time()


def p(rec):
    print("PROGRESS: " + json.dumps(rec, ensure_ascii=False), flush=True)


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
    """三条可行性必要条件；只删「不可能补成 D-正则图」的前缀 ⇒ 不丢解。
    ① 剩余度非负；② 剩余度不超过它后面还没满的位置数；③ 后缀残量容量 sum res <= m(m-1)。
    """
    res = [D - rows[v].bit_count() for v in range(N)]
    for v in range(start, N):
        if res[v] < 0:
            return False
        open_after = sum(1 for j in range(v + 1, N) if res[j] > 0)
        if res[v] > open_after:
            return False
    m = N - start
    if sum(res[start:]) > m * (m - 1):
        return False
    return True


def colored(rows, start):
    col = [0] * N
    for v in range(start, N):
        col[v] = 1 + (D - rows[v].bit_count())
    return col


def to_nx(rows, col):
    G = nx.Graph()
    G.add_nodes_from(range(N))
    for (u, v) in rows_edges(rows):
        G.add_edge(u, v)
    nx.set_node_attributes(G, {i: col[i] for i in range(N)}, "c")
    return G


def nm(a, b):
    return a["c"] == b["c"]


def gen_regular():
    """全部 N 顶点 D-正则简单图的同构类代表（每类一个）。去同构 = 每级用 VF2 精确判定
    （先按着色不变式分桶，桶内逐个 nx.is_isomorphic 精确比对，不是哈希/启发式）。
    两个着色同构的中间状态，其可补完终态集在同构下一一对应 ⇒ 留一个代表不丢类；
    反过来 VF2 精确，不会把不同构的两个状态误合并。
    """
    level = [[0] * N]
    level_states = [1]
    iso_checks = 0
    for i in range(N):
        nxt, buckets = [], {}
        for rows in level:
            r = D - rows[i].bit_count()
            cand = [j for j in range(i + 1, N) if D - rows[j].bit_count() > 0]
            if r < 0 or r > len(cand):
                continue
            for S in itertools.combinations(cand, r):
                rows2 = list(rows)
                for j in S:
                    rows2[i] |= 1 << j
                    rows2[j] |= 1 << i
                if not feas(rows2, i + 1):
                    continue
                col = colored(rows2, i + 1)
                key = tuple(sorted((col[u], col[v]) for (u, v) in rows_edges(rows2)))
                G = to_nx(rows2, col)
                dup = False
                for rep in buckets.get(key, ()):
                    iso_checks += 1
                    if nx.is_isomorphic(rep, G, node_match=nm):
                        dup = True
                        break
                if dup:
                    continue
                buckets.setdefault(key, []).append(G)
                nxt.append(rows2)
        level = nxt
        level_states.append(len(level))
        p({"stage": "gen", "level": i + 1, "states": len(level), "iso_checks": iso_checks})
    return [rows_edges(r) for r in level], {"level_states": level_states, "iso_checks": iso_checks}


def gen_plain():
    """交叉核对：不去重的标号图全枚举。"""
    out = []

    def rec(rows, i):
        if i == N:
            out.append(list(rows))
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
            if feas(rows2, i + 1):
                rec(rows2, i + 1)

    rec([0] * N, 0)
    return out


def dedup_exact(labeleds):
    reps = []
    for rows in labeleds:
        G = nx.Graph()
        G.add_nodes_from(range(N))
        G.add_edges_from(rows_edges(rows))
        if not any(nx.is_isomorphic(G, H) for H in reps):
            reps.append(G)
    return reps


def complement_edges(es):
    s = set((u, v) if u < v else (v, u) for (u, v) in es)
    return [(u, v) for u in range(N) for v in range(u + 1, N) if (u, v) not in s]


def tri_list(es):
    adj = [set() for _ in range(N)]
    for (u, v) in es:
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


def decide(es):
    """p(G)=3 的完备回溯。任取尚未覆盖的顶点 v：任何合法定向都必须让 v 落在某条有向
    三角形上，故解必属「含 v 的三角形 × 2 个循环定向」之一 —— 枚举它不漏解。
    找到即停（存在性）；无解时枚举全部节点，节点数即完备性口径。
    """
    tris = tri_list(es)
    cov = [[] for _ in range(N)]
    for ti, (a, b, c) in enumerate(tris):
        for v in (a, b, c):
            cov[v].append(ti)
    for v in range(N):
        if not cov[v]:
            return {"result": "unsat", "nodes": 0, "triangles": len(tris),
                    "witness": None, "why": "vertex %d in no triangle at all" % v}
    eid = {}
    for i, (u, v) in enumerate(es):
        eid[(min(u, v), max(u, v))] = i
    val = [None] * len(es)
    nodes = [0]

    def orient(a, b, c, rev):
        """三角形 (a<b<c) 的两条循环定向之一；输入边已定值则返回 False。"""
        if rev:
            cyc = [(b, a), (c, b), (a, c)]
        else:
            cyc = [(a, b), (b, c), (c, a)]
        setz = []
        ok = True
        for (u, v) in cyc:
            i = eid[(min(u, v), max(u, v))]
            want = 0 if u < v else 1
            if val[i] is None:
                val[i] = want
                setz.append(i)
            elif val[i] != want:
                ok = False
                break
        if not ok:
            for i in setz:
                val[i] = None
            return None
        return setz

    def rec(uncovered):
        nodes[0] += 1
        if not uncovered:
            return True
        v = uncovered[0]
        for ti in cov[v]:
            a, b, c = tris[ti]
            for rev in (False, True):
                if any(val[eid[(min(x, y), max(x, y))]] is not None and
                       val[eid[(min(x, y), max(x, y))]] != (0 if x < y else 1)
                       for (x, y) in ((b, a), (c, b), (a, c)) if rev) and rev:
                    continue
                setz = orient(a, b, c, rev)
                if setz is None:
                    continue
                newun = [w for w in uncovered if not any(
                    val[eid[(min(x, y), max(x, y))]] == (0 if x < y else 1)
                    for (x, y) in [(tris[tj][0], tris[tj][1]), (tris[tj][1], tris[tj][2]),
                                   (tris[tj][2], tris[tj][0])] for tj in cov[w])]
                if rec(newun):
                    return True
                for i in setz:
                    val[i] = None
        return False

    ok = rec(list(range(N)))
    if ok:
        wit = []
        for i, (u, v) in enumerate(es):
            wit.append((u, v) if val[i] == 0 else (v, u))
        return {"result": "sat", "nodes": nodes[0], "triangles": len(tris),
                "witness": wit, "why": ""}
    return {"result": "unsat", "nodes": nodes[0], "triangles": len(tris),
            "witness": None, "why": "exhausted all branches"}


def check_witness(es, dirs):
    s = set()
    for (u, v) in dirs:
        assert (min(u, v), max(u, v)) in set((min(a, b), max(a, b)) for (a, b) in es)
        s.add((u, v))
    for (u, v) in es:
        if ((u, v) in s) == ((v, u) in s):
            return False, "edge %d-%d not exactly one direction" % (u, v)
    tris = tri_list(es)
    covd = set()
    for (a, b, c) in tris:
        for cyc in ([(a, b), (b, c), (c, a)], [(b, a), (c, b), (a, c)]):
            if all(x in s for x in cyc):
                covd |= {a, b, c}
    miss = [v for v in range(N) if v not in covd]
    if miss:
        return False, "vertices not on directed triangle: %s" % miss
    return True, "ok"


def pysat_check(es):
    try:
        from pysat.solvers import Glucose3
    except Exception as e:
        return {"ok": None, "why": "pysat_missing:" + type(e).__name__}
    eid, nv = {}, 0
    for (u, v) in es:
        nv += 1
        eid[(min(u, v), max(u, v))] = nv
    clauses, cov = [], [[] for _ in range(N)]
    for (a, b, c) in tri_list(es):
        for rev in (False, True):
            nv += 1
            aux = nv
            for (u, v) in (([(b, a), (c, b), (a, c)] if rev else [(a, b), (b, c), (c, a)])):
                i = eid[(min(u, v), max(u, v))]
                lit = i if u < v else -i
                clauses.append([-aux, lit])
            for v in (a, b, c):
                cov[v].append(aux)
    for v in range(N):
        if not cov[v]:
            return {"ok": False, "why": "vertex %d in no triangle" % v, "clauses": len(clauses)}
        clauses.append(list(cov[v]))
    try:
        with Glucose3(bootstrap_with=clauses) as s:
            sat = s.solve()
    except Exception as e:
        return {"ok": None, "why": "pysat_error:" + type(e).__name__, "clauses": len(clauses)}
    return {"ok": bool(sat), "clauses": len(clauses), "vars": nv}


def main():
    ok_nk = ((N * K) % 2 == 0) and (K <= N - 1) and (N / 2 < K <= CEIL2N3)
    if not ok_nk:
        print("REPRO_RESULT: " + json.dumps({"result": "inconclusive", "n": N, "k": K,
                                            "why": "(n,k) 不在中间带内"}, ensure_ascii=False))
        return
    os.makedirs(OUTDIR, exist_ok=True)
    p({"stage": "env", "python": platform.python_version(),
       "networkx": getattr(nx, "__version__", "?"), "N": N, "K": K, "D": D,
       "band": [N / 2, K, CEIL2N3], "nk_even": (N * K) % 2 == 0,
       "edges_per_graph": EDGES, "orient_space_2pow_edges": 2 ** EDGES})

    HG, gstat = gen_regular()
    p({"stage": "gen_done", "complement_classes": len(HG),
       "level_states": gstat["level_states"], "iso_checks": gstat["iso_checks"]})

    brute = None
    if N <= 8:
        lab = gen_plain()
        reps = dedup_exact(lab)
        brute = {"labeled_graphs": len(lab), "iso_classes": len(reps),
                 "agree": (len(reps) == len(HG))}
        p({"stage": "brute_check", "detail": brute})

    recs, filt = [], {"not_k_regular": 0, "disconnected": 0, "with_bridge": 0}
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
       "edges_per_graph": EDGES})

    out, sat, unsat, und, nodes_total = [], 0, 0, 0, 0
    for gi, ge in enumerate(recs):
        r = decide(ge)
        nodes_total += r["nodes"]
        rec = {"graph_id": gi, "m": len(ge), "result": r["result"],
               "nodes": r["nodes"], "triangles": r["triangles"],
               "orient_space": 2 ** len(ge)}
        if r["result"] == "sat":
            good, why = check_witness(ge, r["witness"])
            rec["check"] = "ok" if good else "FAIL:" + why
            rec["witness"] = r["witness"]
            sat += 1
        elif r["result"] == "unsat":
            unsat += 1
            rec["why"] = r["why"]
        else:
            und += 1
        out.append(rec)
    p({"stage": "decide_done", "sat": sat, "unsat": unsat, "undetermined": und,
       "backtrack_nodes_total": nodes_total})

    xs = []
    for i in sorted(set(list(range(min(25, len(out)))) +
                        [j for j, r in enumerate(out) if r["result"] != "sat"])):
        pr = pysat_check(recs[i])
        agree = None if pr.get("ok") is None else (pr["ok"] == (out[i]["result"] == "sat"))
        xs.append({"graph_id": i, "pysat": pr, "ours": out[i]["result"], "agree": agree})

    wpath = os.path.join(OUTDIR, "witness-n%02d-k%02d.txt" % (N, K))
    with open(wpath, "w", encoding="utf-8") as f:
        f.write("# p(G)=3 witnesses, n=%d k=%d; each block: 'G u v' undirected then 'D u v' directed\n" % (N, K))
        for rec in out:
            f.write("# graph %d result=%s triangles=%d nodes=%d m=%d\n"
                    % (rec["graph_id"], rec["result"], rec["triangles"], rec["nodes"], rec["m"]))
            for (u, v) in recs[rec["graph_id"]]:
                f.write("G %d %d\n" % (u, v))
            for (u, v) in rec.get("witness", []):
                f.write("D %d %d\n" % (u, v))

    if len(recs) == 0:
        result, why = "inconclusive", "生成器产出空域（0 张 k-正则图）—— 自检失败，不许当通过"
    elif unsat > 0:
        result, why = "refutes", ""
    elif und > 0:
        result, why = "inconclusive", "有图未判定（节点上限）"
    else:
        result, why = "supports", ""

    rr = {"n": N, "k": K, "result": result, "why": why,
          "graphs": len(recs), "iso_classes_complement": len(HG),
          "sat": sat, "unsat": unsat, "undetermined": und,
          "bound": {"n": N, "k": K, "graphs": len(recs), "exhaustive": True,
                    "complement_degree": D, "classes_of_complement_graphs": len(HG),
                    "edges_per_graph": EDGES, "orient_space_2pow_edges": 2 ** EDGES,
                    "backtrack_nodes_total": nodes_total},
          "strategy": "complement-enumeration (vertex-by-vertex, cyan bucket + VF2 exact iso dedup) + exact backtracking",
          "scaling": {"level_states": gstat["level_states"], "iso_checks": gstat["iso_checks"],
                      "total_sec": round(time.time() - T0, 3)},
          "filtered": filt, "brute_check": brute, "pysat_cross_check": xs,
          "witness_path": wpath}
    if result == "refutes":
        gi = [i for i, r in enumerate(out) if r["result"] == "unsat"][0]
        rr["counterexample"] = {"n": N, "k": K, "graph_index": gi, "edges": recs[gi],
                                "triangles": out[gi]["triangles"],
                                "search_nodes": out[gi]["nodes"]}
    print("REPRO_RESULT: " + json.dumps(rr, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
