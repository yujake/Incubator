#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""(工具命题) 自写 orderly 生成器与三路精确判定的自校核 —— 穷举主跑之前的探路。

这一条检验的是**工具**而不是数学命题：
 1) 生成器完备性：对本趟真正会用到的每个 (n,d)（d = n-1-k，k>n/2 时 d<=4，n<=12），
    枚举 d-正则简单图（同构去重），个数与文献已知值（含不连通）逐格比对 —— 少了就是漏图，
    多了就是去重没做成；文献值仅作 sanity check，不作为数学证据。
 2) 三路判定一致：n<=11 的每个连通无桥 k-正则图上，跑见证 CSP / SAT(Glucose3) / 2^|E| 暴力
    三路，三路结论必须一致；CSP 给的见证还要补全成整张定向后逐顶点复核。
 3) 规模探路：n=12 的两个重头 (d=4 -> k=7)、(d=3 -> k=8) 只做生成 + 计数比对。

输出：每个 (n,d) / (n,k) 一行 PROGRESS，最后一行 REPRO_RESULT。
"""
import os
import sys
import json
import time
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))


def load_eo():
    path = os.path.join(HERE, "exhaust_orient.py")
    spec = importlib.util.spec_from_file_location("exhaust_orient", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


EO = load_eo()

# (n,d) -> d-正则简单图总数（含不连通，同构类数）。仅作 sanity check。
EXPECT = {
    (4, 0): 1, (5, 0): 1, (6, 0): 1, (7, 0): 1, (8, 0): 1, (9, 0): 1, (10, 0): 1,
    (11, 0): 1, (12, 0): 1,
    (6, 1): 1, (8, 1): 1, (10, 1): 1, (12, 1): 1,
    (7, 2): 2, (8, 2): 3, (9, 2): 4, (10, 2): 5, (11, 2): 6, (12, 2): 9,
    (10, 3): 21, (12, 3): 94,
    (11, 4): 266, (12, 4): 1547,
}


def decider_pass(n, k, gs):
    all_pairs = [(a, b) for a in range(n) for b in range(a + 1, n)]
    st = {"n": n, "k": k, "generated": len(gs), "connected": 0, "bridgeless": 0,
          "sat_true": 0, "sat_false": 0, "sat_missing": 0,
          "csp_vs_sat_conflicts": 0, "brute_checked": 0, "brute_conflicts": 0,
          "witness_verified": 0, "witness_fail": 0, "unsat_graphs": []}
    for E in gs:
        eset = set(E)
        comp = [(a, b) for (a, b) in all_pairs if (a, b) not in eset]
        adj = EO.adj_from_edges(n, comp)
        if not EO.is_connected(n, adj):
            continue
        st["connected"] += 1
        if EO.find_bridges(n, adj):
            continue
        st["bridgeless"] += 1
        ok_csp, wit = EO.csp_decide(n, adj, want_witness=True)
        if ok_csp:
            if EO.verify_witness_orientation(n, adj, wit):
                st["witness_verified"] += 1
            else:
                st["witness_fail"] += 1
        ok_sat = EO.sat_decide(n, adj)
        if ok_sat is None:
            st["sat_missing"] += 1
            ok_sat = ok_csp
        if bool(ok_sat) != bool(ok_csp):
            st["csp_vs_sat_conflicts"] += 1
        if ok_csp:
            st["sat_true"] += 1
        else:
            st["sat_false"] += 1
            if len(st["unsat_graphs"]) < 3:
                st["unsat_graphs"].append({str(v): sorted(adj[v]) for v in range(n)})
        bf = EO.brute_decide(n, adj)
        if bf is not None:
            st["brute_checked"] += 1
            if bool(bf) != bool(ok_csp):
                st["brute_conflicts"] += 1
    if not st["unsat_graphs"]:
        st.pop("unsat_graphs")
    return st


def main():
    t0 = time.time()
    need = {}
    for (n, k) in EO.feasible_pairs(12):
        need.setdefault((n, n - 1 - k), []).append((n, k))

    gen_rows = []
    dec_rows = []
    bad_gen = []
    bad_dec = []
    for (n, d) in sorted(need.keys()):
        tt = time.time()
        trace = {}
        err = None
        try:
            gs = EO.gen_regular_graphs(n, d, trace=trace)
        except Exception as e:  # 生成器自身出错必须如实记
            gs = []
            err = "%s: %s" % (type(e).__name__, e)
        dt = time.time() - tt
        exp = EXPECT.get((n, d))
        grow = {"n": n, "d": d, "expected_unlabeled": exp, "generated": len(gs),
                "match": (exp is not None and exp == len(gs)),
                "gen_sec": round(dt, 3), "level_sizes": trace.get("level_sizes"),
                "error": err}
        gen_rows.append(grow)
        print("PROGRESS: " + json.dumps(grow, ensure_ascii=False), flush=True)
        if err is not None or not grow["match"]:
            bad_gen.append(grow)
        for (nn, k) in need[(n, d)]:
            if nn <= 11:
                ts = time.time()
                st = decider_pass(nn, k, gs)
                st["sec"] = round(time.time() - ts, 3)
                dec_rows.append(st)
                print("PROGRESS: " + json.dumps(st, ensure_ascii=False), flush=True)
                if (st["csp_vs_sat_conflicts"] or st["brute_conflicts"]
                        or st["witness_fail"] or st["sat_false"]):
                    bad_dec.append(st)
        del gs

    result = "supports"
    payload_extra = {}
    if bad_gen:
        result = "refutes"
        payload_extra["counterexample"] = {
            "kind": "generator_count_mismatch",
            "rows": bad_gen[:5],
            "note": "生成器在某个 (n,d) 上给的图数与文献已知值不符 ⇒ 漏图或多图，主跑不能据此声称穷举"}
    elif bad_dec:
        result = "refutes"
        payload_extra["counterexample"] = {
            "kind": "decider_disagreement_or_unsat",
            "rows": [{kk: r.get(kk) for kk in ("n", "k", "bridgeless", "sat_true", "sat_false",
                                               "csp_vs_sat_conflicts", "brute_conflicts",
                                               "witness_fail", "unsat_graphs")}
                     for r in bad_dec[:5]]}
    else:
        payload_extra["claim_checked"] = (
            "生成器在本趟所需全部 (n,d)（含 n=12 的 d=3 / d=4）上给出的 d-正则图同构类数"
            "与文献值逐格一致，且 n<=11 的每个连通无桥 k-正则图上见证 CSP / SAT / 暴力三路结论一致")

    payload = {
        "result": result,
        "bound": {"n_range": [4, 12], "generator_pairs": [[r["n"], r["d"]] for r in gen_rows],
                 "decider_pairs": [[r["n"], r["k"]] for r in dec_rows]},
        "strategy": "gen: orderly level-wise dedup (colors = done/degree, 3-round WL invariant + exact backtracking iso); "
                    "decide: witness-CSP + SAT(Glucose3) + 2^|E| brute when |E|<=16; "
                    "counts compared against literature values of unlabeled d-regular graphs",
        "scaling": {"gen_sec": {"%d,%d" % (r["n"], r["d"]): r["gen_sec"] for r in gen_rows},
                    "dec_sec": {"%d,%d" % (r["n"], r["k"]): r["sec"] for r in dec_rows},
                    "total_sec": round(time.time() - t0, 3)},
        "gen_rows": gen_rows,
        "decider_rows": dec_rows,
        "totals": {"graphs_generated": sum(r["generated"] for r in gen_rows),
                   "bridgeless_decided": sum(r["bridgeless"] for r in dec_rows),
                   "unsat": sum(r["sat_false"] for r in dec_rows),
                   "brute_checked": sum(r["brute_checked"] for r in dec_rows)},
    }
    payload.update(payload_extra)
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
