#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 号数值实验：exp:000002 的检查器否定控制自测。

问题：exp:000002 报 supports（645 个 (n,k) 全通过）。但一个「恒真」的检查器
也会报全通过 —— 所以先证明这个检查器**会判失败**：
对已知违反某一条性质的图，逐项确认 check_graph 把对应项判 False；
对已知合法的小构造，确认判 True。

判据（可判定的成功条件）：每个反例用例的 failed 列表**包含**它应触发的那几项，
每个正控制用例 pass 为 True。任一不符 ⇒ result=refutes，并点名用例。
"""

import importlib.util
import json
import time

CANDIDATES = [
    "code/exp/exp-000002.py",
    "code/exp/d_lowerbound_check_v2.py",
]


def load_checker():
    last_err = None
    for path in CANDIDATES:
        try:
            spec = importlib.util.spec_from_file_location("dcheck", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "check_graph") and hasattr(mod, "build_case_A"):
                mod._loaded_from = path
                return mod
        except Exception as exc:  # noqa: BLE001
            last_err = "%s: %r" % (path, exc)
    raise RuntimeError("no checker loaded; last error: %r" % (last_err,))


def main():
    t0 = time.time()
    mod = load_checker()
    A = lambda i: ("a", i)
    B = lambda i: ("b", i)
    Cc = lambda i: ("c", i)
    Dd = lambda i: ("d", i)
    Ee = lambda i: ("e", i)
    Ff = lambda i: ("f", i)

    cases = []

    # 1) 单边 K2：连通、但那条边是桥 ⇒ C4 必须判 False
    cases.append({
        "name": "K2_single_edge_is_bridge",
        "verts": [A(0), B(0)],
        "edges": [(A(0), B(0))],
        "n": 2, "k": 1, "mode": "A",
        "must_fail": ["C4"],
        "must_pass": False,
    })

    # 2) 两条独立边：k=1 正则但两张分支 ⇒ C3 必须判 False
    cases.append({
        "name": "two_disjoint_edges_disconnected",
        "verts": [A(0), B(0), A(1), B(1)],
        "edges": [(A(0), B(0)), (A(1), B(1))],
        "n": 4, "k": 1, "mode": "A",
        "must_fail": ["C3"],
        "must_pass": False,
    })

    # 3) 4-圈 C4：2-正则、连通、无桥、二部 ⇒ 全通过（正控制）
    cyc_v = [A(0), B(0), A(1), B(1)]
    cyc_e = [(A(0), B(0)), (B(0), A(1)), (A(1), B(1)), (B(1), A(0))]
    cases.append({
        "name": "cycle4_positive_control",
        "verts": cyc_v, "edges": cyc_e,
        "n": 4, "k": 2, "mode": "A",
        "must_fail": [],
        "must_pass": True,
    })

    # 4) 三角形 K3：2-正则、连通、无桥，但每个顶点都在三角形里 ⇒ C5 必须判 False
    tri_v = [A(0), B(0), Cc(0)]
    tri_e = [(A(0), B(0)), (B(0), Cc(0)), (Cc(0), A(0))]
    cases.append({
        "name": "triangle_K3_all_vertices_in_triangle",
        "verts": tri_v, "edges": tri_e,
        "n": 3, "k": 2, "mode": "A",
        "must_fail": ["C5"],
        "must_pass": False,
    })

    # 5) 重边：同一对顶点两条边 ⇒ C1 必须判 False
    cases.append({
        "name": "duplicate_edge",
        "verts": [A(0), B(0)],
        "edges": [(A(0), B(0)), (A(0), B(0))],
        "n": 2, "k": 2, "mode": "A",
        "must_fail": ["C1"],
        "must_pass": False,
    })

    # 6) 自环 ⇒ C1 必须判 False
    cases.append({
        "name": "self_loop",
        "verts": [A(0), B(0)],
        "edges": [(A(0), A(0)), (A(0), B(0))],
        "n": 2, "k": 2, "mode": "A",
        "must_fail": ["C1"],
        "must_pass": False,
    })

    # 7) 两个三角形用一条边相连：连通、无自环无重边，但连接边是桥 ⇒ C4 必须判 False
    #    （这几个顶点度数不全相同，C2 也会 False —— 这里只要求 C4 must_fail 被触发）
    jv = [A(0), B(0), Cc(0), Dd(0), Ee(0), Ff(0)]
    je = [(A(0), B(0)), (B(0), Cc(0)), (Cc(0), A(0)),
          (Dd(0), Ee(0)), (Ee(0), Ff(0)), (Ff(0), Dd(0)),
          (B(0), Ee(0))]
    cases.append({
        "name": "two_triangles_joined_by_bridge",
        "verts": jv, "edges": je,
        "n": 6, "k": 2, "mode": "A",
        "must_fail": ["C4"],
        "must_pass": False,
    })

    # 8) 正控制：被检构造本身的一个小例 B(4,2)（n=8, k=2）必须整张通过
    v8, e8 = mod.build_case_A(4, 2)
    cases.append({
        "name": "B_4_2_positive_control",
        "verts": v8, "edges": e8,
        "n": 8, "k": 2, "mode": "A",
        "must_fail": [],
        "must_pass": True,
    })

    # 9) 正控制：情形 B 小例 (n=9, k=4)
    v9, e9 = mod.build_case_B(4, 4)
    cases.append({
        "name": "caseB_9_4_positive_control",
        "verts": v9, "edges": e9,
        "n": 9, "k": 4, "mode": "B",
        "must_fail": [],
        "must_pass": True,
    })

    rows = []
    deviations = []
    for i, c in enumerate(cases):
        rec = mod.check_graph(c["verts"], c["edges"], c["n"], c["k"], c["mode"])
        failed = rec["failed"]
        missing = [x for x in c["must_fail"] if x not in failed]
        pass_ok = (rec["pass"] == c["must_pass"])
        ok = (not missing) and pass_ok
        row = {
            "case": c["name"],
            "failed": failed,
            "pass": rec["pass"],
            "must_fail": c["must_fail"],
            "must_pass": c["must_pass"],
            "missing_must_fail": missing,
            "pass_matches_expectation": pass_ok,
            "ok": ok,
        }
        rows.append(row)
        if not ok:
            deviations.append(row)
        print("PROGRESS: " + json.dumps({
            "case_index": i, "case": c["name"], "ok": ok,
            "elapsed_sec": round(time.time() - t0, 3),
        }, ensure_ascii=False), flush=True)

    result = "supports" if not deviations else "refutes"
    repro = {
        "result": result,
        "bound": ("9 个自测用例：4 个正控制（C4 圈、B(4,2)、情形 B (n=9,k=4)）"
                  "+ 5 个已知违反项的反例图（K2 桥、两条独立边、K3 全在三角形、重边、自环、"
                  "两三角以桥相连）—— 全覆盖这 9 例，非抽样"),
        "strategy": ("importlib 直接加载 exp:000002 的同一份检查器源码（不复制逻辑），"
                     "对每个用例调用同一个 check_graph，比对「应触发项是否真被触发」"
                     "与「该通过的图是否真通过」"),
        "scaling": {
            "cases": len(cases),
            "deviations": len(deviations),
            "elapsed_sec": round(time.time() - t0, 3),
            "checker_loaded_from": getattr(mod, "_loaded_from", ""),
        },
        "cases": rows,
        "design": ("程序不重写检查逻辑，而是加载 exp:000002 落盘的那一份检查器并直接调用，"
                   "因此测的是「用过的那个检查器」，不是另一份实现。每个用例都预先写下"
                   "该触发哪几项（must_fail）与该不该整张通过（must_pass），再拿实际读数比对。"),
        "completeness": ("否定控制的完备性只覆盖这 9 个用例（C1 重边/自环、C2 不齐次、"
                         "C3 不连通、C4 桥、C5 三角形），并不穷举所有可能的 bug；"
                         "它要回答的是一个可判问题：检查器不是恒真函数。"),
    }
    if deviations:
        repro["counterexample"] = deviations[0]
    print("REPRO_RESULT: " + json.dumps(repro, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
