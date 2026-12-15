#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""计数专用：逐 (n,k) 格统计「补图 d=n-1-k 正则简单图同构类数」并逐格与文献值 REF 对账。

用途：为升级档（穷举档）实验表提供**逐格**对象数（不是汇总成一个总数），
      并独立自校核枚举器的完备性（有文献值的格必须逐个相符）。
本脚本不做定向判定 —— 判定在 exp-dense-upgrade*.py 那条线上，两边各自跑、各自留读数。

范围：n in [N_MIN, N_MAX] = [3, 12]；k > n/2；k <= n-1；n*k 为偶数。
      只做 k>n/2 这一半（k<=n/2 那一档已有反例构造，不在本程序范围）。
生成器：复用 code/exp/exp-000019.py 的 gen_d_regular（逐层决定顶点 i 与 {i+1..n-1} 的邻居；
        层间键 = 着色邻接矩阵（已定完的顶点记 0、自由顶点记 1+当前度）的四舍五入特征值多重集分桶，
        桶内用 iso_colored 精确彩色同构逐个比对去重；可行性剪枝是同一文件里的 feasible_deg）。
        谱键只是 sound（同构必同键），完备性靠桶内精确同构判定：碰撞只让桶变大、不同构绝不并成一个代表。

输出：每个 (n,k) 一行 PROGRESS；末尾一行 CELLCOUNTS（紧凑逐格表）与一行 REPRO_RESULT。
"""
import importlib.util
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_PATH = os.path.join(HERE, "exp-000019.py")

N_MIN, N_MAX = 3, 12


def load_base():
    spec = importlib.util.spec_from_file_location("e19base_counts", BASE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BASE = load_base()
gen_d_regular = BASE.gen_d_regular
is_connected = BASE.is_connected
find_bridges = BASE.find_bridges
REF = BASE.REF


def feasible_pairs(nmin=N_MIN, nmax=N_MAX):
    """n in [nmin,nmax]; k > n/2; k <= n-1; n*k even."""
    out = []
    for n in range(nmin, nmax + 1):
        for k in range(n // 2 + 1, n):
            if (n * k) % 2 == 0:
                out.append((n, k))
    return out


def main():
    t_start = time.time()
    sys.setrecursionlimit(1000000)
    pairs = feasible_pairs(N_MIN, N_MAX)
    print("SEARCH_SPACE: " + json.dumps({
        "cells": len(pairs),
        "derivation": "len(feasible_pairs(N_MIN,N_MAX))，N_MIN=3、N_MAX=12；k 取 range(n//2+1, n) 即 k>n/2 且 k<=n-1；再筛 (n*k)%2==0",
        "n_min": N_MIN, "n_max": N_MAX,
        "k_rule": "n//2 + 1 <= k <= n-1",
        "parity": "(n*k) % 2 == 0",
    }, ensure_ascii=False), flush=True)

    cells = {}
    mism = []
    for (n, k) in pairs:
        ts = time.time()
        d = n - 1 - k
        graphs = gen_d_regular(n, d)
        classes = len(graphs)
        allp = [(a, b) for a in range(n) for b in range(a + 1, n)]
        conn = bridge = 0
        for E in graphs:
            eset = set(E)
            cadj = [set() for _ in range(n)]
            for (a, b) in allp:
                if (a, b) not in eset:
                    cadj[a].add(b)
                    cadj[b].add(a)
            if not is_connected(n, cadj):
                continue
            conn += 1
            if find_bridges(n, cadj):
                continue
            bridge += 1
        ref = REF.get((n, d))
        if ref is not None and ref != classes:
            mism.append({"n": n, "k": k, "d": d, "generated": classes, "literature": ref})
        rec = {"d": d, "classes": classes, "connected": conn,
               "connected_bridgeless": bridge, "ref": ref,
               "sec": round(time.time() - ts, 3)}
        cells["%d,%d" % (n, k)] = rec
        print("PROGRESS: " + json.dumps(dict(rec, n=n, k=k), ensure_ascii=False), flush=True)

    totals = {
        "cells": len(cells),
        "sum_classes": sum(v["classes"] for v in cells.values()),
        "sum_connected": sum(v["connected"] for v in cells.values()),
        "sum_connected_bridgeless": sum(v["connected_bridgeless"] for v in cells.values()),
        "cells_with_ref": sum(1 for v in cells.values() if v["ref"] is not None),
        "ref_mismatches": len(mism),
        "cells_with_zero_classes": sum(1 for v in cells.values() if v["classes"] == 0),
        "total_sec": round(time.time() - t_start, 3),
    }
    print("CELLCOUNTS: " + json.dumps({"cells": cells, "totals": totals,
                                       "ref_mismatch": mism}, ensure_ascii=False), flush=True)

    if mism:
        result = "refutes"
        counterexample = mism[0]
    elif totals["cells_with_zero_classes"] > 0:
        result = "inconclusive"
        counterexample = None
    else:
        result = "supports"
        counterexample = None

    out = {
        "result": result,
        "bound": "n in [%d,%d], k>n/2, k<=n-1, n*k even -> %d cells" % (N_MIN, N_MAX, len(pairs)),
        "strategy": "complement d=n-1-k regular class enumeration (levelwise construction + spectral bucket + exact coloured iso dedup + feasible_deg pruning)",
        "scaling": dict(("%s" % key, v["sec"]) for key, v in cells.items()),
        "cells": cells,
        "totals": totals,
    }
    if counterexample is not None:
        out["counterexample"] = counterexample
    print("REPRO_RESULT: " + json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
