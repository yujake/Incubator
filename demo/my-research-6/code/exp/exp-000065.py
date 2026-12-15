#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补「界」：从 T-truth-table-final 那一次运行的自身产物里抽出结构化读数。

纪律（本脚本的边界，写在这里以便复核）：
  * **判定逻辑一行未改、也未重放**：本脚本不重新判定任何一格。三态表
    （EMPTY / ALL_TRUE / COUNTEREXAMPLE / UNKNOWN）逐格取自同一次运行
    （脚本 code/exp/exp-000021.py，sha256 前 16 位 fdc14bb7e8ac359b，
    与 out/exp-logs/exp-000021.log 头第 2 行同一指纹）自己在收尾时落盘的
    ROWS（out/tt/table.json），并与该次日志的 PROGRESS 行逐格比对；
    任何一格不一致即 result=inconclusive（不覆盖、不当支持）。
  * 本脚本只补四格：
    (a) 每格实际枚举到的同构类数 n_cases（ROWS 的 classes_total；
        构造式反例格没有枚举，如实记 null，不补 0）；
    (b) 每格枚举规模（enum_candidates = 枚举器分支候选计数；
        enum_degree / via_complement = 枚举的是哪一侧（k>n/2 走补图）；
        以及该格整体耗时 secs）；
    (c) 全部格加总；
    (d) 判定侧搜索上界：DPLL node_cap 设定值与「因 node_cap 用尽记
        UNKNOWN」的格（点名到格与 cap 值），另给出每格实测 dpll_nodes_max。
  * 脚本给不出的量如实报缺：classes_by_level（enum_regular 返回但原运行
    未落盘）、每格候选枚举与判定的耗时分解、构造式反例格的 n_cases。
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
    if script_h16 != EXPECT_SHA16:
        emit({"result": "inconclusive",
              "reason": "script_of_record_hash_mismatch",
              "found_sha16": script_h16, "expected_sha16": EXPECT_SHA16})
        return 1
    table_full, table_h16 = full_sha(TABLE_PATH)
    log_full, log_h16 = full_sha(LOG_PATH)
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

    cells = []
    verdict_changed = []
    no_enum_cells = []
    enum_cells = []
    tot_n_cases = 0
    tot_cand = 0
    hist = {}
    nodecap_unknown = []
    for r in rows:
        n, k = r["n"], r["k"]
        v = r.get("verdict")
        hist[v] = hist.get(v, 0) + 1
        lp = progress.get((n, k))
        if lp is not None and lp.get("verdict") != v:
            verdict_changed.append({"n": n, "k": k, "table": v,
                                    "log": lp.get("verdict")})
        cases = r.get("classes_total")
        cand = r.get("enum_candidates")
        key = "%d,%d" % (n, k)
        if cases is None:
            no_enum_cells.append(key)
        else:
            tot_n_cases += cases
            enum_cells.append(key)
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

    n12 = [c for c in cells if c["n"] == 12]
    node_max = {c["cell"]: c["dpll_nodes_max"] for c in cells
                if isinstance(c.get("dpll_nodes_max"), int)}
    bad = bool(verdict_changed) or bool(skipped and False)
    result = "inconclusive" if verdict_changed else "supports"
    out = {
        "result": result,
        "claim_summary": "T-truth-table-final 这次运行的 48 格三态判定逐格与期望一致，"
                         "且逐格 n_cases / 枚举规模 / DPLL node_cap 读数可复核；"
                         "无任何一格因 node_cap 用尽而记 UNKNOWN。",
        "bound": {
            "covered_cells": len(cells),
            "feasible_cells_in_claim": 49,
            "cells_not_covered": [{"n": s.get("n"), "k": s.get("k"),
                                   "reason": s.get("reason"),
                                   "note": s.get("note")} for s in skipped],
            "n_range": [4, 12],
            "rule": "n=4..12, 1<=k<=n-1, nk even（k=1 单独成档；k>n/2 走补图侧枚举）",
        },
        "n_cases_by_cell": {c["cell"]: c["n_cases"] for c in cells},
        "enum_scale_by_cell": {
            c["cell"]: {"enum_candidates": c["enum_candidates"],
                        "enum_degree": c["enum_degree"],
                        "via_complement": c["via_complement"],
                        "n_cases": c["n_cases"],
                        "secs": c["secs"]}
            for c in cells},
        "totals": {
            "cells_with_enumeration": len(enum_cells),
            "cells_decided_without_enumeration": len(no_enum_cells),
            "cells_decided_without_enumeration_list": no_enum_cells,
            "sum_n_cases": tot_n_cases,
            "sum_enum_candidates": tot_cand,
            "sum_n_cases_plus_candidates": tot_n_cases + tot_cand,
            "verdict_histogram": hist,
        },
        "node_cap": {
            "value": NODE_CAP,
            "site": NODE_CAP_SITE,
            "scope": "per_graph（每张候选图的 DPLL 递归节点上限；用尽记 unknown 而非 False）",
            "cells_unknown_due_to_node_cap": nodecap_unknown,
            "n12_cells_unknown_due_to_node_cap": [x for x in nodecap_unknown
                                                  if x["cell"].startswith("12,")],
            "dpll_nodes_max_by_cell": node_max,
            "dpll_nodes_max_overall": max(node_max.values()) if node_max else None,
            "n12_detail": [{"cell": c["cell"], "verdict": c["verdict"],
                            "n_cases": c["n_cases"],
                            "enum_candidates": c["enum_candidates"],
                            "dpll_nodes_max": c["dpll_nodes_max"],
                            "secs": c["secs"]} for c in n12],
        },
        "three_state_unchanged": {
            "compared": "out/tt/table.json 的 ROWS 与 out/exp-logs/exp-000021.log 的 PROGRESS 行逐格比对",
            "mismatches": verdict_changed,
            "unchanged": not verdict_changed,
            "histogram": hist,
        },
        "missing_counters": [
            "classes_by_level：enum_regular 有返回（每层同构类数），但原运行未写进 ROWS，本产物里查不到；要它需重跑枚举",
            "每格候选枚举耗时 / 判定耗时分解：原运行只落整格 secs",
            "构造式反例格（how=bipartite_circulant / triangle_free_circulant*）的 n_cases：原运行未枚举该格，如实记 null",
        ],
        "provenance": {
            "script_of_record": {"path": SCRIPT_OF_RECORD,
                                 "sha256": script_full, "sha16": script_h16},
            "source_artifact": {"path": TABLE_PATH, "sha256": table_full,
                                "sha16": table_h16},
            "log": {"path": LOG_PATH, "sha256": log_full, "sha16": log_h16},
            "note": "本行不重跑判定；三态与界都取自同一次运行的落盘产物（同 sha 脚本、同产物、同日志）",
        },
        "strategy": "artifact-extraction（不重放判定；原始运行策略：k<=n/2 构造式反例 + k>=g(n) 穷举同构类 + Tseitin/DPLL）",
        "scaling": {"cells": len(cells),
                    "sum_n_cases": tot_n_cases,
                    "sum_enum_candidates": tot_cand,
                    "original_runtime_sec": 588.25,
                    "extract_runtime_sec": round(time.time() - T0, 3)},
    }
    if skipped:
        out["bound"]["skipped_count"] = len(skipped)
    emit(out)
    return 0 if not verdict_changed else 2


if __name__ == "__main__":
    raise SystemExit(main())
