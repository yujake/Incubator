#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""exp-midband-leg.py -- E: 中间带（n/2 < k <= ceil(2n/3)）可复算界的汇总行程序。

本程序做四件事，读数全部由代码给出，不手抄结论:
  A. 中间带格图: n in [4,24], k in (n/2, ceil(2n/3)], nk 偶, k <= n-1 —— 代码现算完整列表。
  B. 台账只读汇总: 把 claim_key 含 midband / orient-n12 的每一行照抄 (id/claim_key/method/
     result/status/exit_code/code_path/code_hash/逐格图数), 并挑出「全类穷尽档 (n<=12)」与
     「抽样档 (n>=13)」两支未撤销的证据行。不改写任何别人的读数。
  C. 最小新算: n=8, k in {5,6}（n=8 时中间带的全部可行 k）的全类复算 —— 补图 d=2 / d=1 的
     标号全枚举 + 精确同构去重 + 取补图 + 连通/桥过滤 + 完整回溯定向判定 + 独立见证复核。
     复用 code/exp/exp-midband-n08.py 的实现（以 __name__ != '__main__' 载入，不触发其 main）。
  D. 界断格 (13,8): 补图度 d=4 的标号枚举在时间帽内走不完 —— 给出实测规模数字。

去重 / 剪枝逐条为什么不丢解（与 exhaustion 报告同文）:
  * gen_labeled_regular: 完整回溯，每步取序号最小的未满度顶点 u，其剩余邻居只从序号更大的
    未满度顶点里选 —— 每条 d-正则标号图恰被生成一次；**本程序未用任何对称性剪枝**，故不可能丢图。
  * iso_classes: 每张标号图与已有代表做**精确**同构搜索（枚举至多 8! 个双射，带度数相容与
    「已映射邻域一致」剪枝；穷尽后无解才判「不同构」），并归到某个代表上 ⇒ 每个同构类至少一个
    代表、代表两两不同构（反向穷尽确认）。vertex_dist_profiles 只是同构不变量，用来跳过必然不同构
    的比较，跳过不丢解。
  * complement: d=n-1-k 的正则图 <-> k-正则图 是同构类之间的双射，故在补图上分类等于在原图上分类。
  * 连通 / 桥过滤: 只把 claim 定义域之外的图排除，排除计数逐格打印，不当作判定结果。
  * decide_orientation: 完整回溯；任一可行定向在每个未覆盖顶点上至少给出一个被循环定向的三角形，
    分支枚举该顶点全部候选（每个三角形两种循环定向）⇒ 不漏解；UNSAT 只来自穷尽全部候选。
  * verify_witness: 独立于搜索代码，只读原始方向数组，逐顶点复核有向三角形。
"""

import hashlib
import json
import time
from itertools import combinations

SRC = "code/exp/exp-midband-n08.py"
LEDGER = "data/experiments.json"
VERSION = "midband-leg-summary-1"

ns = {"__name__": "n08lib", "__file__": SRC}
with open(SRC, "r", encoding="utf-8") as f:
    exec(compile(f.read(), SRC, "exec"), ns)

gen_labeled_regular = ns["gen_labeled_regular"]
iso_classes = ns["iso_classes"]
complement = ns["complement"]
is_connected = ns["is_connected"]
has_bridge = ns["has_bridge"]
decide_orientation = ns["decide_orientation"]
verify_witness = ns["verify_witness"]
expected_labeled = ns["expected_labeled"]
ledger_summary = ns["ledger_summary"]


def band_cells(n_lo=4, n_hi=24):
    """中间带: n/2 < k <= ceil(2n/3), nk 偶, k <= n-1; ceil(2n/3) 用 (2n+2)//3。"""
    out = []
    for n in range(n_lo, n_hi + 1):
        hi = min((2 * n + 2) // 3, n - 1)
        for k in range(n // 2 + 1, hi + 1):
            if (n * k) % 2 == 0:
                out.append([n, k])
    return out


def pick(rows, pred):
    best = None
    for r in rows:
        if r.get("status") == "voided" or not pred(r):
            continue
        if best is None or str(r.get("experiment_id")) > str(best.get("experiment_id")):
            best = r
    return best


def probe_labeled_cap(n, d, time_cap):
    """与 gen_labeled_regular 同一枚举，但带时间帽: 只报「帽内完成了几张标号图、走了几个节点」。"""
    deg = [0] * n
    adj = [[0] * n for _ in range(n)]
    done = [0]
    nodes = [0]
    stopped = [False]
    t0 = time.time()

    def rec():
        nodes[0] += 1
        if nodes[0] % 8192 == 0 and (time.time() - t0) > time_cap:
            stopped[0] = True
            return
        u = -1
        for i in range(n):
            if deg[i] < d:
                u = i
                break
        if u < 0:
            done[0] += 1
            return
        need = d - deg[u]
        cands = [w for w in range(u + 1, n) if deg[w] < d and not adj[u][w]]
        if len(cands) < need:
            return
        for combo in combinations(cands, need):
            for w in combo:
                adj[u][w] = adj[w][u] = 1
                deg[u] += 1
                deg[w] += 1
            rec()
            for w in combo:
                adj[u][w] = adj[w][u] = 0
                deg[u] -= 1
                deg[w] -= 1
            if stopped[0]:
                return

    rec()
    return {"n": n, "d": d, "time_cap_sec": time_cap,
            "labeled_graphs_completed": done[0], "backtrack_nodes": nodes[0],
            "elapsed_sec": round(time.time() - t0, 3), "complete": (not stopped[0])}


def main():
    t_all = time.time()
    print("VERSION: " + VERSION)
    print("PROGRAM_SHA256: " + hashlib.sha256(open(SRC, "rb").read()).hexdigest())

    sha, picked = ledger_summary()
    print("LEDGER_SHA256: " + sha)
    print("LEDGER_ROWS_MATCHING: " + str(len(picked)))
    for r in sorted(picked, key=lambda x: str(x.get("experiment_id"))):
        print("LEDGER_ROW: " + json.dumps(r, ensure_ascii=False, sort_keys=True))

    bc = band_cells()
    print("BAND_CELLS_TOTAL: " + str(len(bc)))
    print("BAND_CELLS: " + json.dumps(bc))

    cited_exh = pick(picked, lambda r: "orient-n12" in str(r.get("claim_key"))
                     and isinstance(r.get("per_nk_graph_counts"), dict))
    if cited_exh is None:
        cited_exh = pick(picked, lambda r: isinstance(r.get("per_nk_graph_counts"), dict))
    cited_smp = pick(picked, lambda r: str(r.get("claim_key")) == "midband-oriented-triangle-cover"
                     and bool(r.get("cells_list")))
    if cited_smp is None:
        cited_smp = pick(picked, lambda r: bool(r.get("sampling_not_exhaustive")) and bool(r.get("cells_list")))
    for name, row in (("EXH_NLE12", cited_exh), ("SAMPLE_NGE13", cited_smp)):
        if row is None:
            print(name + ": NONE")
            continue
        print(name + ": " + json.dumps({
            "experiment_id": row.get("experiment_id"), "claim_key": row.get("claim_key"),
            "method": row.get("method"), "result": row.get("result"), "status": row.get("status"),
            "exit_code": row.get("exit_code"), "code_path": row.get("code_path"),
            "code_hash": row.get("code_hash"), "n_range": row.get("n_range"),
            "cells_list": row.get("cells_list"), "graphs_per_cell": row.get("graphs_per_cell"),
            "graphs_tested_total": row.get("graphs_tested_total"),
            "per_nk_graph_counts": row.get("per_nk_graph_counts")}, ensure_ascii=False, sort_keys=True))

    # ---- C. 最小新算: n=8, k in {5,6} 全类复算
    cells_out = []
    counterexample = None
    undecided = []
    for (n, k) in [(8, 5), (8, 6)]:
        t0 = time.time()
        d = n - 1 - k
        labeled = gen_labeled_regular(n, d)
        t_gen = time.time() - t0
        exp_lab = expected_labeled(n, d)
        reps, reps_distinct = iso_classes(n, labeled)
        t_dedup = time.time() - t0 - t_gen
        cell = {"cell": "n=%d,k=%d" % (n, k), "n": n, "k": k, "complement_degree": d,
                "labeled_graphs": len(labeled), "labeled_formula": exp_lab,
                "labeled_formula_agrees": (exp_lab == len(labeled)),
                "isomorphism_classes": len(reps),
                "class_size_sum_equals_labeled": (sum(c for _, c in reps) == len(labeled)),
                "representatives_pairwise_non_isomorphic": reps_distinct,
                "disconnected": 0, "with_bridge": 0, "connected_bridgeless": 0,
                "solvable": 0, "unsolvable": 0, "undecided": 0,
                "gen_sec": round(t_gen, 4), "dedup_sec": round(t_dedup, 4),
                "decision_sec": 0.0, "decision_nodes": 0, "decision_nodes_per_class": []}
        t_dec = time.time()
        for g, cnt in reps:
            G = complement(n, g)
            if not is_connected(n, G):
                cell["disconnected"] += cnt
                continue
            if has_bridge(n, G):
                cell["with_bridge"] += cnt
                continue
            cell["connected_bridgeless"] += cnt
            ok, assign, ntri, nodes, capped = decide_orientation(n, G)
            cell["decision_nodes"] += nodes
            cell["decision_nodes_per_class"].append(nodes)
            if ok is None:
                cell["undecided"] += cnt
                undecided.append({"cell": cell["cell"], "edges": G, "why": "node_cap"})
                continue
            if ok:
                bad, wit = verify_witness(n, G)(assign)
                if bad:
                    cell["undecided"] += cnt
                    undecided.append({"cell": cell["cell"], "edges": G,
                                      "why": "witness_bad_vertices=%s" % bad})
                else:
                    cell["solvable"] += cnt
            else:
                cell["unsolvable"] += cnt
                if counterexample is None:
                    counterexample = {"cell": cell["cell"], "n": n, "k": k, "graph_edges": G,
                                      "why": "完整回溯穷尽全部三角形-定向选择后无解"}
        cell["decision_sec"] = round(time.time() - t_dec, 4)
        cell["cell_state"] = ("存在不可定向图（全类反例）" if cell["unsolvable"] > 0 else
                              ("未判定（见 undecided）" if cell["undecided"] > 0 else
                               "存在好定向: 全部 %d 个连通无桥同构类均给出经独立复核的见证" % cell["connected_bridgeless"]))
        cells_out.append(cell)
        print("PROGRESS: " + json.dumps(cell, ensure_ascii=False, sort_keys=True))

    # ---- D. 界断格 (13,8): 补图度 d=4 的标号枚举在 6 秒帽内走不完
    probe = probe_labeled_cap(13, 4, 6.0)
    print("BOUND_PROBE: " + json.dumps(probe, ensure_ascii=False, sort_keys=True))

    # ---- 逐格三态（tier 全部由台账读数 + 本行实测拼出）
    exh = (cited_exh or {}).get("per_nk_graph_counts") or {}
    smp = {}
    for key, cnt in ((cited_smp or {}).get("graphs_per_cell") or {}).items():
        try:
            a, b = key.replace("n=", "").split(",k=")
            smp[(int(a), int(b))] = cnt
        except Exception:
            pass
    status = []
    for n, k in bc:
        key = "%d,%d" % (n, k)
        if n <= 12 and key in exh:
            status.append({"cell": key, "tier": "exhaustive_n_le_12",
                           "graphs_connected_bridgeless": exh[key].get("connected_bridgeless"),
                           "state": ("存在好定向（全类穷尽）" if exh[key].get("unsolvable") == 0
                                     else "存在不可定向图（全类反例）")})
        elif (n, k) in [(8, 5), (8, 6)]:
            status.append({"cell": key, "tier": "recomputed_this_run",
                           "state": "本行全类复算（读数见 PROGRESS）"})
        elif (n, k) in smp:
            status.append({"cell": key, "tier": "sampled_n_ge_13",
                           "graphs_sampled": smp[(n, k)], "sampling_not_exhaustive": True,
                           "state": "抽样内全部存在好定向（非全类）"})
        else:
            status.append({"cell": key, "tier": "undetermined",
                           "state": "未判定: 本行与已登记台账都没有该格的全类证据"})
    print("CELL_STATUS: " + json.dumps(status, ensure_ascii=False, sort_keys=True))

    all_ok = all(c["unsolvable"] == 0 and c["undecided"] == 0 for c in cells_out)
    result = "refutes" if counterexample else ("supports" if all_ok else "inconclusive")

    payload = {
        "result": result,
        "claim_checked": ("n=8, k in {5,6}: every connected bridgeless k-regular simple graph admits an "
                          "orientation in which every vertex lies on a cyclically oriented triangle; "
                          "this row is the mid-band leg summary (n<=12 exhaustive cited, n=13..20 sampled cited)"),
        "counterexample": counterexample,
        "bound": {
            "exhaustive_scope_this_run": {"cells": [[8, 5], [8, 6]], "n_range": [8, 8],
                                          "note": "exhaustive 只覆盖本行实测的 n=8,k in {5,6}；不含 n>=13 抽样"},
            "band_cells_total_n4_24": len(bc),
            "per_cell_this_run": {c["cell"]: {"labeled": c["labeled_graphs"],
                                              "classes": c["isomorphism_classes"],
                                              "connected_bridgeless": c["connected_bridgeless"],
                                              "solvable": c["solvable"], "unsolvable": c["unsolvable"],
                                              "undecided": c["undecided"], "state": c["cell_state"]}
                                   for c in cells_out},
            "bound_break": {"cell": [13, 8], "reason": "图数量爆炸", "probe": probe},
            "sampling_not_exhaustive": True,
        },
        "strategy": ("band cell list computed in code; ledger transcribed read-only; new cell: labeled full "
                     "enumeration of d-regular complements (d in {1,2}) + exact isomorphism-class dedup by "
                     "exhaustive 8! bijection search + complement + connectivity/bridge filter + complete "
                     "backtracking triangle-cover CSP + independent witness replay; bound probe: same "
                     "enumeration with a 6s time cap at (13,8) (d=4)"),
        "scaling": {"per_cell": {c["cell"]: {"labeled": c["labeled_graphs"],
                                             "classes": c["isomorphism_classes"],
                                             "gen_sec": c["gen_sec"], "dedup_sec": c["dedup_sec"],
                                             "decision_sec": c["decision_sec"],
                                             "decision_nodes": c["decision_nodes"]} for c in cells_out},
                    "total_sec": round(time.time() - t_all, 3)},
        "cell_status": status,
        "ledger_sha256": sha,
        "ledger_rows_matching": len(picked),
        "undecided": undecided,
        "version": VERSION,
    }
    print("REPRO_RESULT: " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
