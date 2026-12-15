#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B1-B3 判据在中间带小格上的可满足性：逐 (n,k) 格的有限穷举判定。

判据来源（只引用，不重证）：
  stmt:000098（Lemma B，已签）：(B1) 覆盖 V(G)、(B2) 每 T 恰含 F 中一条边、
    (B3) 出现在 T 里的边要么只在唯一三角形里且不在 F、要么在 F 且在每一个含它的 T 里自由
    => G 有定向使每顶点在长度 3 的有向圈上。
  mss 000010（消去引理，已签）：存在这样的 F <=> (i) T 是 G 的三角形集合且覆盖 V(G)；
    (ii) 每个 T in T 至多含一条「在 T 里出现于 >=2 个三角形」的边（共享边）。
本脚本只做 (i)+(ii) 的逐图判定与逐格计数，并把找到的族按 (B1)(B2)(B3) 原文逐条复核；
不写任何定理级结论。

生成侧：k > n/2 的 k-正则图 = d = n-1-k 正则图的补图（同构类一一对应），
  用 code/exp/exp-000019.py 里已验证的 gen_d_regular（逐层构造 + 谱键分桶 + 精确彩色同构去重）。
判定侧：先扫全部 C(n,3) 三元组得三角形表；再对「覆盖族」做完备 DFS：
  每层挑一个未覆盖顶点、枚举含它的三角形；剪枝只用一条单调约束
  （加入新三角形后，任一已选三角形含 >=2 条共享边即剪；共享边数随选取只增不减
   => 剪掉的分支不可能补成合法族，故不漏解）。
互核：三角形数 <= 14 的图另用 2^m 全子集暴力（按 (B1)(B2)(B3) 原文，而不是 (i)+(ii)）
  作第二路判定；两路不一致即记 mismatch 并把整条实验记 inconclusive。
"""
import hashlib
import importlib.util
import itertools
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "exp-000019.py")
NODE_CAP = 400000
CELLS = [(7, 4), (8, 5), (10, 6), (11, 6), (12, 7)]
BRUTE_MAX_TRI = 14


def load_gen():
    spec = importlib.util.spec_from_file_location("e19gen", GEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ek(u, v):
    return (u, v) if u < v else (v, u)


def tri_list(n, adj):
    out = []
    for a, b, c in itertools.combinations(range(n), 3):
        if b in adj[a] and c in adj[a] and c in adj[b]:
            out.append((a, b, c))
    return out


def tri_edges(t):
    a, b, c = t
    return (ek(a, b), ek(a, c), ek(b, c))


def literal_check(n, tris, family):
    """按 stmt:000098 原文：(B1)(B2)(B3)。由族构造 F，再逐条核（不假定 (ii)）。"""
    fam = list(family)
    counts = {}
    for i in fam:
        for e in tri_edges(tris[i]):
            counts[e] = counts.get(e, 0) + 1
    F = set()
    for i in fam:
        es = tri_edges(tris[i])
        shared = [e for e in es if counts[e] >= 2]
        if len(shared) > 1:
            return False, {"why": "family triangle has >=2 shared edges", "triangle": tris[i]}
        F.add(shared[0] if shared else es[0])
    cov = set()
    for i in fam:
        cov.update(tris[i])
    B1 = (cov == set(range(n)))
    B2 = True
    for i in fam:
        es = tri_edges(tris[i])
        if sum(1 for e in es if e in F) != 1:
            B2 = False
    B3 = True
    for e in counts:
        if e in F:
            for i in fam:
                es = tri_edges(tris[i])
                if e in es:
                    fits = [x for x in es if x in F]
                    if not (len(fits) == 1 and fits[0] == e):
                        B3 = False
        else:
            if counts[e] != 1:
                B3 = False
    info = {"B1": B1, "B2": B2, "B3": B3, "F": sorted(F),
            "shared_edges": sorted([e for e, c in counts.items() if c >= 2])}
    return (B1 and B2 and B3), info


def decide(n, tris, cap=NODE_CAP):
    """完备判定 (i)+(ii)。返回 status in {sat, unsat, cap}。"""
    m = len(tris)
    if m == 0:
        return {"status": "unsat", "witness": None, "nodes": 1}
    eidx = {}
    for t in tris:
        for e in tri_edges(t):
            if e not in eidx:
                eidx[e] = len(eidx)
    tedges = [tuple(eidx[e] for e in tri_edges(t)) for t in tris]
    NE = len(eidx)
    tmask = [(1 << a) | (1 << b) | (1 << c) for (a, b, c) in tris]
    at_v = [[] for _ in range(n)]
    for i, t in enumerate(tris):
        for v in t:
            at_v[v].append(i)
    full = (1 << n) - 1
    sel = [False] * m
    ecnt = [0] * NE
    st = {"nodes": 0, "cap": False, "found": None}
    sys.setrecursionlimit(20000)

    def dfs(covered, chosen):
        st["nodes"] += 1
        if st["nodes"] > cap:
            st["cap"] = True
            return False
        if covered == full:
            st["found"] = list(chosen)
            return True
        bestc = None
        for v in range(n):
            if (covered >> v) & 1:
                continue
            c = at_v[v]
            if not c:
                return False  # 该顶点不在任何三角形里
            if bestc is None or len(c) < len(bestc):
                bestc = c
                if len(c) == 1:
                    break
        for t in bestc:
            for e in tedges[t]:
                ecnt[e] += 1
            bad = False
            if sum(1 for e in tedges[t] if ecnt[e] >= 2) > 1:
                bad = True
            if not bad:
                for s in chosen:
                    if sum(1 for e in tedges[s] if ecnt[e] >= 2) > 1:
                        bad = True
                        break
            if bad:
                for e in tedges[t]:
                    ecnt[e] -= 1
                continue
            sel[t] = True
            if dfs(covered | tmask[t], chosen + [t]):
                return True
            sel[t] = False
            for e in tedges[t]:
                ecnt[e] -= 1
            if st["cap"]:
                return False
        return False

    dfs(0, [])
    if st["found"] is not None:
        return {"status": "sat", "witness": st["found"], "nodes": st["nodes"]}
    if st["cap"]:
        return {"status": "cap", "witness": None, "nodes": st["nodes"]}
    return {"status": "unsat", "witness": None, "nodes": st["nodes"]}


def brute_decide(n, tris):
    """第二路：全部子集，按 (B1)(B2)(B3) 原文判（不假定 (ii)）。"""
    m = len(tris)
    if m > BRUTE_MAX_TRI:
        return None
    for mask in range(1 << m):
        fam = [i for i in range(m) if (mask >> i) & 1]
        ok, _ = literal_check(n, tris, fam)
        if ok:
            return True
    return False


def comp_graphs(mod, n, k):
    """k-正则图（k>n/2）的同构类边表：生成 d=n-1-k 正则图再取补。"""
    d = n - 1 - k
    allpairs = [(a, b) for a in range(n) for b in range(a + 1, n)]
    out = []
    for edges in mod.gen_d_regular(n, d):
        es = set(tuple(sorted(e)) for e in edges)
        out.append(tuple(e for e in allpairs if e not in es))
    return out, d


def g15k8():
    """I = 0..6（7 元独立集）；B = x_j = 7+2j, y_j = 8+2j（j=0..3）。
    边 = I x B 全部 56 条 + 4 条配对边 {x_j, y_j}；每个顶点度 8。"""
    n = 15
    I = list(range(7))
    X = [7 + 2 * j for j in range(4)]
    Y = [8 + 2 * j for j in range(4)]
    edges = set()
    for i in I:
        for j in range(4):
            edges.add(ek(i, X[j]))
            edges.add(ek(i, Y[j]))
    for j in range(4):
        edges.add(ek(X[j], Y[j]))
    return n, tuple(sorted(edges)), I, X, Y


def main():
    t0 = time.time()
    mod = load_gen()
    with open(GEN, "rb") as f:
        dep_sha = hashlib.sha256(f.read()).hexdigest()[:16]
    print("PROGRESS: " + json.dumps({"stage": "generator_loaded", "dep": "code/exp/exp-000019.py", "dep_sha16": dep_sha}, ensure_ascii=False))

    cells = {}
    mismatches = []
    ref_info = []
    cap_hits = []
    all_unsat = []
    lit_fail = []
    verdict_refutes = None

    for (n, k) in CELLS:
        tc = time.time()
        tri0 = time.time()
        graphs, d = comp_graphs(mod, n, k)
        gen_sec = time.time() - tri0
        ref = mod.REF.get((n, d))
        ref_info.append({"cell": [n, k], "d": d, "generated_isoclasses": len(graphs), "ref_count": ref, "ref_match": (ref is None or ref == len(graphs))})
        total = 0
        sat = 0
        unsat = 0
        classA = 0
        classB = 0
        ntris = []
        dfs_nodes = 0
        codes = []
        witness = None
        for g in graphs:
            adj = mod.adj_sets(n, g)
            if not mod.is_connected(n, adj):
                codes.append("x")
                continue
            total += 1
            tris = tri_list(n, adj)
            ntris.append(len(tris))
            inv = [v for v in range(n) if not any(v in t for t in tris)]
            if inv:
                unsat += 1
                classA += 1
                codes.append("A")
                all_unsat.append({"cell": [n, k], "edges": [list(e) for e in g], "class": "A",
                                  "vertex_without_triangle": inv[0], "triangles": len(tris)})
                if verdict_refutes is None:
                    verdict_refutes = {"kind": "classA", "cell": [n, k], "edges": [list(e) for e in g], "vertex": inv[0],
                                       "why": "该顶点不属于任何三角形 => (i) 无解"}
                continue
            r = decide(n, tris)
            dfs_nodes += r["nodes"]
            if r["status"] == "cap":
                cap_hits.append({"cell": [n, k], "edges": [list(e) for e in g], "nodes": r["nodes"]})
                codes.append("C")
                continue
            if r["status"] == "sat":
                sat += 1
                codes.append("S")
                ok, info = literal_check(n, tris, r["witness"])
                if not ok:
                    lit_fail.append({"cell": [n, k], "edges": [list(e) for e in g], "info": info})
                if witness is None:
                    witness = {"edges": [list(e) for e in g],
                               "triangles_total": len(tris),
                               "family": [list(tris[i]) for i in r["witness"]],
                               "literal_check": info,
                               "literal_ok": ok,
                               "dfs_nodes": r["nodes"]}
            else:
                unsat += 1
                classB += 1
                codes.append("B")
                br = brute_decide(n, tris)
                all_unsat.append({"cell": [n, k], "edges": [list(e) for e in g], "class": "B",
                                  "triangles": len(tris), "dfs_nodes": r["nodes"],
                                  "brute_says_sat": br})
                all_unsat[-1]["why"] = "完备搜索枚举全部覆盖族，无一个满足 (ii)" + ("" if br is None else "；2^%d 全子集按 (B1)(B2)(B3) 原文亦判不可满足" % len(tris))
                if verdict_refutes is None:
                    verdict_refutes = {"kind": "classB", "cell": [n, k], "edges": [list(e) for e in g],
                                       "triangles": len(tris),
                                       "why": "完备搜索枚举全部覆盖族，无一个满足 (ii)（每个覆盖族都含一条带 >=2 条共享边的三角形）"}
            # 互核（三角形数不大时）
            if len(tris) <= BRUTE_MAX_TRI:
                br = brute_decide(n, tris)
                if br is not None:
                    want = (r["status"] == "sat")
                    if br != want:
                        mismatches.append({"cell": [n, k], "edges": [list(e) for e in g],
                                           "decide": r["status"], "brute": br})
        secs = time.time() - tc
        nt = sorted(ntris) if ntris else [0]
        cells["%d,%d" % (n, k)] = {
            "n": n, "k": k, "d_complement": d,
            "generated_isoclasses": len(graphs), "connected": total,
            "sat": sat, "unsat": unsat, "classA": classA, "classB": classB,
            "node_cap_hits": sum(1 for c in codes if c == "C"),
            "triangles_min_median_max": [nt[0], nt[len(nt) // 2], nt[-1]],
            "dfs_nodes_total": dfs_nodes,
            "secs": round(secs, 3), "gen_secs": round(gen_sec, 3),
            "witness": witness,
            "codes": "".join(codes),
        }
        print("CELL: " + json.dumps({"cell": [n, k], "connected": total, "sat": sat, "unsat": unsat,
                                      "classA": classA, "classB": classB,
                                      "tri_min_med_max": [nt[0], nt[len(nt) // 2], nt[-1]],
                                      "secs": round(secs, 3)}, ensure_ascii=False))
        print("PROGRESS: " + json.dumps({"stage": "cell_done", "cell": [n, k], "connected": total,
                                         "sat": sat, "unsat": unsat}, ensure_ascii=False))

    # ---------- (b) n=15, k=8 ----------
    tb = time.time()
    n15, g15, I15, X15, Y15 = g15k8()
    adj15 = {v: set() for v in range(n15)}
    adj15 = [set() for _ in range(n15)]
    for (a, b) in g15:
        adj15[a].add(b)
        adj15[b].add(a)
    degs = sorted(set(len(adj15[v]) for v in range(n15)))
    tris15 = tri_list(n15, adj15)
    claimed = set()
    for i in I15:
        for j in range(4):
            claimed.add(tuple(sorted((i, X15[j], Y15[j]))))
    found = set(tuple(sorted(t)) for t in tris15)
    tb_info = {
        "n": n15, "k": 8, "m": len(g15), "degree_set": degs,
        "triangles": len(tris15),
        "triangles_equal_claimed_28": (found == claimed),
        "found_but_not_claimed": sorted(found - claimed),
        "claimed_but_not_found": sorted(claimed - found),
        "vertex_no_triangle": [v for v in range(n15) if not any(v in t for t in tris15)],
    }
    r15 = decide(n15, tris15)
    tb_info["status"] = r15["status"]
    tb_info["dfs_nodes"] = r15["nodes"]
    if r15["status"] == "sat":
        ok, info = literal_check(n15, tris15, r15["witness"])
        tb_info["family"] = [list(tris15[i]) for i in r15["witness"]]
        tb_info["family_size"] = len(r15["witness"])
        tb_info["literal_check"] = info
        tb_info["literal_ok"] = ok
        # 与最大顶点不相交族(4)对照：报告族里各 j 的重数
        jcount = {}
        for i in r15["witness"]:
            t = tris15[i]
            jj = [j for j in range(4) if X15[j] in t and Y15[j] in t]
            jcount[str(jj[0] if jj else -1)] = jcount.get(str(jj[0] if jj else -1), 0) + 1
        tb_info["family_pairs_per_j"] = jcount
    elif r15["status"] == "unsat":
        br15 = brute_decide(n15, tris15)
        tb_info["brute_says_sat"] = br15
        tb_info["why"] = "完备搜索枚举全部覆盖族，无一个满足 (ii)"
        if verdict_refutes is None:
            verdict_refutes = {"kind": "g15k8", "edges": [list(e) for e in g15],
                               "triangles": len(tris15),
                               "why": "完备搜索枚举全部覆盖族，无一个满足 (ii)"}
    else:
        cap_hits.append({"cell": [15, 8], "nodes": r15["nodes"]})
    tb_info["secs"] = round(time.time() - tb, 3)
    print("PROGRESS: " + json.dumps({"stage": "g15k8_done", "status": r15["status"]}, ensure_ascii=False))

    # ---------- (c) n<=11, k>n/2 旁证 ----------
    tc0 = time.time()
    side = []
    side_bad = []
    for n in range(4, 12):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2:
                continue
            graphs, d = comp_graphs(mod, n, k)
            cnt = 0
            bad = 0
            for g in graphs:
                adj = mod.adj_sets(n, g)
                tris = tri_list(n, adj)
                cnt += 1
                inv = [v for v in range(n) if not any(v in t for t in tris)]
                if inv:
                    bad += 1
                    if len(side_bad) < 20:
                        side_bad.append({"n": n, "k": k, "edges": [list(e) for e in g], "vertex": inv[0]})
                    if verdict_refutes is None:
                        verdict_refutes = {"kind": "side_c", "n": n, "k": k, "edges": [list(e) for e in g],
                                           "vertex": inv[0], "why": "该 k-正则图的某顶点不属于任何三角形"}
            side.append({"n": n, "k": k, "graphs": cnt, "graphs_with_vertex_in_no_triangle": bad})
    side_secs = round(time.time() - tc0, 3)
    print("PROGRESS: " + json.dumps({"stage": "side_c_done", "pairs": len(side), "secs": side_secs}, ensure_ascii=False))

    # ---------- 结论 ----------
    result = "supports"
    if mismatches or lit_fail or cap_hits:
        result = "inconclusive"
    elif verdict_refutes is not None:
        result = "refutes"

    per_cell_counts = {ck: {kk: v[kk] for kk in ("connected", "sat", "unsat", "classA", "classB", "generated_isoclasses", "node_cap_hits")} for ck, v in cells.items()}
    res = {
        "result": result,
        "strategy": "k-正则图=补 d=n-1-k 正则图（逐层构造+谱键分桶+精确彩色同构去重）；判定=(i)+(ii) 的覆盖族完备 DFS（按未覆盖顶点的最少候选分支、共享边数的单调剪枝）；每张 sat 图的族按 (B1)(B2)(B3) 原文构造 F 后逐条复核；三角形数<=14 时另跑 2^m 全子集按原文判作第二路互核",
        "bound": {
            "cells": per_cell_counts,
            "cells_in_scope": [[n, k] for (n, k) in CELLS],
            "node_cap_per_graph": NODE_CAP,
            "brute_max_triangles": BRUTE_MAX_TRI,
            "g15k8": {"status": tb_info["status"], "triangles": tb_info["triangles"],
                       "triangles_equal_claimed_28": tb_info["triangles_equal_claimed_28"],
                       "family_size": tb_info.get("family_size"), "literal_ok": tb_info.get("literal_ok")},
            "side_c_pairs": side,
        },
        "scaling": {
            "per_cell_secs": {ck: v["secs"] for ck, v in cells.items()},
            "per_cell_gen_secs": {ck: v["gen_secs"] for ck, v in cells.items()},
            "g15k8_secs": tb_info["secs"],
            "side_c_secs": side_secs,
            "total_secs": round(time.time() - t0, 3),
        },
        "sanity": {"ref_counts": ref_info, "cross_check_mismatches": mismatches,
                   "literal_check_failures": lit_fail, "node_cap_hits": cap_hits,
                   "generator_dep": {"path": "code/exp/exp-000019.py", "sha256_16": dep_sha}},
        "unsat_graphs": all_unsat,
        "side_c_counterexamples": side_bad,
        "conventions": "顶点标号 0..n-1（脚本内整数标号；g15k8 里 I=0..6, x_j=7+2j, y_j=8+2j）；边表为升序 (min,max) 列表；三角形为三元组升序",
        "note": "本行只是有限搜索的逐格读数与见证，不是定理级证据；(a)(b)(c) 三段为同一份脚本一次运行的三段输出",
    }
    if result == "refutes":
        res["counterexample"] = verdict_refutes
    print("CELLS_FULL: " + json.dumps(cells, ensure_ascii=False))
    print("G15K8: " + json.dumps(tb_info, ensure_ascii=False))
    print("SIDE_C: " + json.dumps({"pairs": side, "counterexamples": side_bad}, ensure_ascii=False))
    print("REPRO_RESULT: " + json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
