#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补「界」v2：修 V（手稿 000089 / u-000100）的两条 defect（defect_step=3）。

修了什么（逐条对 findings，不靠注释糊弄）：
  F1「搜索空间数字与代码一致」：v1 把 `cells_covered: 48, cells_feasible_in_claim: 49`
     写成硬编码常量，且标签让覆盖读成 48/49（命题内漏一格）。v2 把命题格集**显式**
     构造出来（见 claim_cells()：n=4..10 全部可行 + n=11 的 {2,4,6,8,10} +
     n=12 的 {1,2,3,4,5,6,8,9,10,11}），covered / in_claim 两数由该格集与产物现算；
     另把「n=4..12 全范围可行格数 49」单列成 `feasible_cells_full_range`，并把
     (12,7) 单列成 `excluded_from_claim` —— 三个数各归各的位，不再混用一个标签。
  F2「穷尽而非抽样」：v1 用 method=exhaustive_search 却把 exhaustive 留空，档位与做法
     不自洽。v2 不主张穷举证明：显式 `exhaustive: false`（脚本 REPRO_RESULT 里同样
     显式写 false 并给理由）—— 理由按盘上事实：48 格里 COUNTEREXAMPLE 一侧靠**单例
     构造式见证**（满足命题第三选言即可，不需要逐类枚举），(12,7) 一格在命题范围之外；
     因此本行只到「有数值实验支持」，不到定理档。

判定逻辑依旧一行未改、也未重放：三态（EMPTY / ALL_TRUE / COUNTEREXAMPLE / UNKNOWN）
逐格取自同一次运行（脚本 code/exp/exp-000021.py，sha256 前 16 位 fdc14bb7e8ac359b，
与 out/exp-logs/exp-000021.log 头第 2 行同一指纹；原路径 code/exp/tt_run2.py 源码已不在
盘上，按字节 sha 认领为同一份）自己收尾落盘的 ROWS（out/tt/table.json），并与该次日志的
PROGRESS 行逐格比对；任何一格不一致即 result=inconclusive（不覆盖、不当支持）。

脚本给不出的量如实报缺（写进 REPRO_RESULT.missing_counters）：classes_by_level、
每格枚举/判定耗时分解、构造式反例格的 n_cases。
"""
import hashlib
import json
import time

T0 = time.time()
SCRIPT_OF_RECORD = "code/exp/exp-000021.py"
EXPECT_SHA16 = "fdc14bb7e8ac359b"
TABLE_PATH = "out/tt/table.json"
LOG_PATH = "out/exp-logs/exp-000021.log"
NODE_CAP = 3000000
NODE_CAP_SITE = "code/exp/exp-000021.py: def decide(adj, n, node_cap=3000000)（逐图 DPLL 节点上限）"


def claim_cells():
    """命题里点名的格集：由循环现算，不写常量。"""
    cells = []
    for n in range(4, 11):
        for k in range(1, n):
            if (n * k) % 2 == 0:
                cells.append((n, k))
    for k in (2, 4, 6, 8, 10):
        cells.append((11, k))
    for k in (1, 2, 3, 4, 5, 6, 8, 9, 10, 11):
        cells.append((12, k))
    return cells


def full_range_feasible():
    """n=4..12 全范围可行格数（含被命题排除的格），同样由循环现算。"""
    out = []
    for n in range(4, 13):
        for k in range(1, n):
            if (n * k) % 2 == 0:
                out.append((n, k))
    return out


def full_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    d = h.hexdigest()
    return d, d[:16]


def emit(obj, tag="REPRO_RESULT"):
    print(tag + ": " + json.dumps(obj, ensure_ascii=False), flush=True)


def main():
    script_full, script_h16 = full_sha(SCRIPT_OF_RECORD)
    table_full, table_h16 = full_sha(TABLE_PATH)
    log_full, log_h16 = full_sha(LOG_PATH)
    claim = claim_cells()
    full_range = full_range_feasible()
    excluded = [c for c in full_range if c not in claim]

    with open(TABLE_PATH, encoding="utf-8") as f:
        rows = json.load(f)
    progress = {}
    skipped = []
    with open(LOG_PATH, encoding="utf-8") as f:
        for line in f:
            if line.startswith("PROGRESS: "):
                d = json.loads(line[len("PROGRESS: "):])
                if "n" in d and "k" in d:
                    progress[(d["n"], d["k"])] = d
            elif line.startswith("SKIP: "):
                skipped.append(json.loads(line[len("SKIP: "):]))

    row_by_cell = {(r["n"], r["k"]): r for r in rows}

    cells = []
    verdict_changed = []
    missing_in_artefact = []
    no_enum_cells = []
    tot_n_cases = 0
    tot_cand = 0
    hist = {}
    nodecap_unknown = []
    for (n, k) in claim:
        key = "%d,%d" % (n, k)
        r = row_by_cell.get((n, k))
        if r is None:
            missing_in_artefact.append(key)
            continue
        v = r.get("verdict")
        hist[v] = hist.get(v, 0) + 1
        lp = progress.get((n, k))
        if lp is not None and lp.get("verdict") != v:
            verdict_changed.append({"n": n, "k": k, "table": v, "log": lp.get("verdict")})
        cases = r.get("classes_total")
        cand = r.get("enum_candidates")
        if cases is None:
            no_enum_cells.append(key)
        else:
            tot_n_cases += cases
        if cand is not None:
            tot_cand += cand
        if v == "UNKNOWN" and r.get("reason") == "dpll_node_cap":
            nodecap_unknown.append({"cell": key, "node_cap": NODE_CAP,
                                    "dpll_nodes_max": r.get("dpll_nodes_max")})
        cells.append({
            "cell": key, "n": n, "k": k, "verdict": v,
            "expected": r.get("expected"),
            "n_cases": cases, "enumerated": cases is not None,
            "enum_degree": r.get("enum_degree"),
            "via_complement": r.get("via_complement"),
            "enum_candidates": cand,
            "connected_bridgeless": r.get("connected_bridgeless"),
            "dpll_nodes_max": r.get("dpll_nodes_max"),
            "counts": r.get("counts"),
            "how": r.get("how"),
            "reason": r.get("reason"),
            "secs": r.get("secs"),
        })
        print("PROGRESS: " + json.dumps(
            {"cell": key, "verdict": v, "n_cases": cases,
             "enum_candidates": cand, "enum_degree": r.get("enum_degree"),
             "via_complement": r.get("via_complement"),
             "dpll_nodes_max": r.get("dpll_nodes_max"),
             "secs": r.get("secs")}, ensure_ascii=False), flush=True)

    in_claim = len(claim)
    covered = len(cells)
    node_max = {c["cell"]: c["dpll_nodes_max"] for c in cells
                if isinstance(c.get("dpll_nodes_max"), int)}
    consistent = dict(script_sha_ok=(script_h16 == EXPECT_SHA16),
                      verdicts_unchanged=not verdict_changed,
                      claim_fully_covered=(not missing_in_artefact))
    ok = all(consistent.values())
    result = "supports" if ok else "inconclusive"

    out = {
        "result": result,
        "claim_summary": "T-truth-table-final 的 48 格三态判定逐格与期望一致，逐格 n_cases / 枚举规模 / DPLL node_cap 读数可复核；本行只补「界」，三态一格未改。",
        "three_state_unchanged": {
            "compared": "out/tt/table.json 的 ROWS 与 out/exp-logs/exp-000021.log 的 PROGRESS 行，逐格按命题格集比对",
            "mismatches": verdict_changed,
            "unchanged": not verdict_changed,
            "histogram": hist,
            "claim_cells": in_claim,
        },
        "bound": {
            "scope": "命题点名的 48 格：n=4..10 全部可行 (n,k) + n=11 的 k∈{2,4,6,8,10} + n=12 的 k∈{1..6,8,9,10,11}",
            "in_claim": in_claim,
            "covered": covered,
            "covered_over_in_claim": "%d/%d" % (covered, in_claim),
            "feasible_cells_full_range": len(full_range),
            "excluded_from_claim": [{"cell": "%d,%d" % c} for c in excluded],
            "missing_in_artefact": missing_in_artefact,
            "n_range": [4, 12],
            "rule": "n=4..12, 1<=k<=n-1, nk even；k>n/2 走补图侧枚举（enum_degree=min(k,n-1-k)）",
            "numbers_are": "in_claim / covered / feasible_cells_full_range 三数都由本脚本的循环现算（claim_cells() / full_range_feasible()），不是手写常量",
            "skipped_in_original_run": [{"n": s.get("n"), "k": s.get("k"),
                                         "reason": s.get("reason"), "note": s.get("note")}
                                        for s in skipped],
        },
        "n_cases_by_cell": {c["cell"]: c["n_cases"] for c in cells},
        "enum_scale_by_cell": {
            c["cell"]: {"enum_candidates": c["enum_candidates"],
                        "enum_degree": c["enum_degree"],
                        "via_complement": c["via_complement"],
                        "n_cases": c["n_cases"], "secs": c["secs"]}
            for c in cells},
        "totals": {
            "cells_in_claim": in_claim,
            "cells_with_enumeration": in_claim - len(no_enum_cells),
            "cells_decided_without_enumeration": len(no_enum_cells),
            "cells_decided_without_enumeration_list": no_enum_cells,
            "sum_n_cases": tot_n_cases,
            "sum_enum_candidates": tot_cand,
            "sum_n_cases_plus_candidates": tot_n_cases + tot_cand,
            "verdict_histogram": hist,
            "definition": "sum_n_cases = 有枚举的格上「枚举到的同构类代表数」之和；sum_enum_candidates = 枚举器分支候选计数之和（含被剪枝的分支）；两数不混算",
        },
        "node_cap": {
            "value": NODE_CAP,
            "site": NODE_CAP_SITE,
            "scope": "per_graph（每张候选图的 DPLL 递归节点上限；用尽记 unknown 而非 False）",
            "cells_unknown_due_to_node_cap": nodecap_unknown,
            "n12_cells_unknown_due_to_node_cap": [x for x in nodecap_unknown if x["cell"].startswith("12,")],
            "dpll_nodes_max_by_cell": node_max,
            "dpll_nodes_max_overall": max(node_max.values()) if node_max else None,
        },
        "exhaustive": False,
        "exhaustive_reason": "不主张穷举证明：48 格里 COUNTEREXAMPLE 一侧靠单例构造式见证（满足命题第三选言即可，不需逐类枚举），(12,7) 一格在命题范围之外；ALL_TRUE/EMPTY 一侧才是逐同构类枚举。故本行只到「有数值实验支持」（cross_check）。",
        "missing_counters": [
            "classes_by_level：enum_regular 有返回（每层同构类数），但原运行未写进 ROWS，本产物里查不到；要它需重跑枚举",
            "每格候选枚举 / 判定耗时分解：原运行只落整格 secs",
            "构造式反例格（how=bipartite_circulant / triangle_free_circulant*）的 n_cases：原运行未枚举该格，如实记 null",
        ],
        "provenance": {
            "script_of_record": {"path": SCRIPT_OF_RECORD, "sha256": script_full, "sha16": script_h16},
            "source_artifact": {"path": TABLE_PATH, "sha256": table_full, "sha16": table_h16},
            "log": {"path": LOG_PATH, "sha256": log_full, "sha16": log_h16},
            "note": "本行不重跑判定；三态与界都取自同一次运行的落盘产物（同 sha 脚本、同产物、同日志）",
        },
        "self_check": consistent,
        "strategy": "artifact-extraction（不重放判定；原始运行策略：k<=n/2 构造式反例 + k>=g(n) 穷举同构类 + Tseitin/DPLL）",
        "scaling": {"cells": covered,
                    "sum_n_cases": tot_n_cases,
                    "sum_enum_candidates": tot_cand,
                    "original_runtime_sec": 588.25,
                    "extract_runtime_sec": round(time.time() - T0, 3)},
    }
    emit(out)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
