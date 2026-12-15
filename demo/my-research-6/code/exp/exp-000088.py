#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reglib6 的标定探针：用四个文献已知的 d-正则图**同构类**计数验枚举器。

已知值（含不连通图，全部为 n 顶点 d-正则简单图的同构类数）：
  (9,4)  -> 16
  (10,4) -> 59
  (11,4) -> 266
  (12,4) -> 1547

为什么先做这一件：reglib5 的标定格 (10,4) 给出 60（文献 59，见 exp:000087 的读数），
说明那一版的自写规范形欠合并。reglib6 把去重换成「WL 分桶 + VF2 精确同构判定」，
本探针就是它的硬判据：四个数全对才准拿它去跑薄边界层的 (13,8) 与 (14,9) 两格。

本脚本只在标定域内下结论，不对 T(n,k) 真值表下任何结论。
"""
import importlib.util
import json
import os
import time

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
CALIB = [((9, 4), 16), ((10, 4), 59), ((11, 4), 266), ((12, 4), 1547)]
TOTAL_CAP = 1500.0


def prog(obj):
    print("PROGRESS: " + json.dumps(obj, ensure_ascii=False), flush=True)


def load_lib():
    cands = [os.path.join(HERE, "reglib6.py"), os.path.abspath("code/exp/reglib6.py")]
    for p in cands:
        if not os.path.exists(p):
            continue
        spec = importlib.util.spec_from_file_location("reglib6", p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m, p
    raise RuntimeError("reglib6 not found; tried=%r" % (cands,))


def main():
    lib, src = load_lib()
    prog({"loaded_lib_from": src})
    rows = []
    all_ok = True
    unresolved = False
    for ((n, d), expect) in CALIB:
        t0 = time.time()

        def hook(v, cnt, _n=n, _t=t0, _d=d):
            prog({"calib": "%d,%d" % (_n, _d), "level": v, "states": cnt,
                  "elapsed": round(time.time() - t0, 2)})

        states, levels, status = lib.enumerate_classes(
            n, d, node_cap=None, deadline=T0 + TOTAL_CAP, hook=hook)
        got = None if states is None else len(states)
        ok = (status == "ok" and got == expect)
        row = {"n": n, "d": d, "status": status, "got": got, "expected": expect,
               "ok": ok, "elapsed": round(time.time() - t0, 2),
               "levels_tail": (levels[-4:] if levels else [])}
        prog({"calib": row})
        rows.append(row)
        if status != "ok":
            unresolved = True
            break
        if not ok:
            all_ok = False
            break

    if unresolved:
        res = "inconclusive"
    elif all_ok:
        res = "supports"
    else:
        res = "refutes"
    print("REPRO_RESULT: " + json.dumps({
        "result": res,
        "bound": {"calib_cells": ["%d,%d" % (n, d) for ((n, d), _e) in CALIB],
                  "total_cap_sec": TOTAL_CAP,
                  "scope": "n 顶点 d-正则简单图同构类计数（含不连通），不涉及 T(n,k) 真值表"},
        "strategy": "vertex-by-vertex labeled generation + level-wise colored-isomorphism merge "
                    "(WL bucket + VF2 exact iso test) + Erdos-Gallai necessary pruning",
        "scaling": {("%d,%d" % (r["n"], r["d"])): {"elapsed": r["elapsed"], "got": r["got"]}
                    for r in rows},
        "rows": rows,
        "all_ok": all_ok,
        "unresolved": unresolved,
    }, ensure_ascii=False), flush=True)
    return 0 if (all_ok and not unresolved) else 3


if __name__ == "__main__":
    raise SystemExit(main())
