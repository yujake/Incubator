#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 的实验：sec_5.tex lem:indeg_bound「两条 BC-型入边共存」段所用的聚合整数约束组
① 逐格点穷举可行性判定；② y_1 下界的变量形式重推；③ 上方空间计数独立重算。

原文出处一律指 source/paper/refactored/sec_5.tex（805 行，本文件只参考不采信）：
  第  30– 60 行  def:core_params 变量定义（含 pool 的基数公式 D-b-ell-2）
  第  65– 72 行  lem:indeg_bound 陈述
  第  79– 92 行  y1,y2 已知非邻居的并集计数；第 181 行把它引成 m+b<=D-4（eq:bc_non_neighbor_bound）
  第 100–117 行  上方邻居需求 -> 2D+2m+2b+7 <= 2n-y1+y2（第 117 行）
  第 118–121 行  硬写 y1 >= D+5 = b^*+1 并代入 n=2D+1
  第 123–142 行  U=(b*,n] 的空间计数 -> eq:two_witness_space: b+m >= |Y|+4（约第 140 行）
  第 133–137 行  b <= ell+|Y|-1 与 ell>=4
  第 144–179 行  t=b+m-|Y|-4、额外上邻需求、eq:unified_upper: 2t <= D-ell-2|Y|-7（约第 176 行）
  第 180–206 行  子情形 (i)(ii) 与「矛盾」
所有不等式都在 DERIVATION 里写了我是怎么从图论定义重推的；重推不过的写进 ③ 的报告。
"""
from __future__ import annotations
import json
import os
import sys

ALL_IDS = ["m>=1", "ell>=2", "b+m<=D-4", "b<=ell+Y-1", "b+m>=Y+S",
           "t>=tmin", "2t<=D-ell-2Y-K", "t<=D-Y-8", "t<=lc",
           "pool>=0", "r>=0", "pos_ok"]

# S    : eq:two_witness_space 的常数（原文 4；我重推得 3，见 part3）
# tmin : t >= tmin（原文 1；由 b+m >= |Y|+S 只能得 0，见 part3）
# K    : eq:unified_upper 的常数（原文 7，本实验不动它）
# ell4 : True = 原文第 182 行的 t <= ell-4（只在 m=1 时成立）；False = 有据的 t <= ell+m-1-S
VARIANTS = {
    "P_paper":  {"S": 4, "tmin": 1, "K": 7, "ell4": True,
                 "desc": "原文逐字（第 118/140/176/181/182 行）"},
    "P_t0":     {"S": 4, "tmin": 0, "K": 7, "ell4": True,
                 "desc": "只改 t>=1 -> t>=0"},
    "P_Y3":     {"S": 3, "tmin": 1, "K": 7, "ell4": True,
                 "desc": "只改 b+m>=|Y|+4 -> +3"},
    "P_Y3t0":   {"S": 3, "tmin": 0, "K": 7, "ell4": True,
                 "desc": "两处都改（S=3, t>=0）"},
    "P_Y3t0e":  {"S": 3, "tmin": 0, "K": 7, "ell4": False,
                 "desc": "三处都改（再加 t<=ell+m-4 取代 t<=ell-4）"},
}

D_LO = 7
D_HI = 45


def derive(D, b, m, ell, Y, p, cfg):
    """把该点上的量都算出来（每一步都从定义走）。

    deg= D+1，n = k+D = 2D+1（k=D+1）——见 sec_5.tex 第 11–12 行与第 46 行。
    deg(a*) = 1(b*) + r + q + |Y| + ell  =>  r + q + |Y| + ell = D
    deg(b*) = 1(a*) + b + m + ell + 1(y_BC) + pool  =>  pool = D-1-b-m-ell
        （注意：def:core_params 写的 D-b-ell-2 与我重推的差 m+1，见 part3）
    """
    n = 2 * D + 1
    k = D + 1
    q = m + p
    r = D - q - ell - Y
    pool = D - 1 - b - m - ell
    t = b + m - Y - cfg["S"]
    return {"n": n, "k": k, "q": q, "r": r, "pool": pool, "t": t}


def violations(D, b, m, ell, Y, p, cfg, active):
    d = derive(D, b, m, ell, Y, p, cfg)
    v = []

    def need(cond, cid):
        if cid in active and not cond:
            v.append(cid)

    need(m >= 1, "m>=1")                              # AB 见证者 w_AB in M
    need(ell >= 2, "ell>=2")                          # 第 128 行（含 c*,d_1,d_2）
    need(b + m <= D - 4, "b+m<=D-4")                  # y1 的非邻居 m+b+3 <= D-1
    need(b <= ell + Y - 1, "b<=ell+Y-1")              # 第 133 行（r+b+q <= D-1）
    need(b + m >= Y + cfg["S"], "b+m>=Y+S")           # 第 140 行 / 我重推
    need(d["t"] >= cfg["tmin"], "t>=tmin")            # 第 181 行
    need(2 * d["t"] <= D - ell - 2 * Y - cfg["K"], "2t<=D-ell-2Y-K")   # 第 176 行
    need(d["t"] <= D - Y - 8, "t<=D-Y-8")             # 第 181 行 (i)
    if cfg["ell4"]:
        need(d["t"] <= ell - 4, "t<=lc")              # 第 182 行
    else:
        need(d["t"] <= ell + m - 1 - cfg["S"], "t<=lc")
    need(d["pool"] >= 0, "pool>=0")
    need(d["r"] >= 0, "r>=0")
    bstar = D + 4                                     # 第 118/126/163 行的边界情形
    astar = d["r"] + b + 1
    ok = (bstar >= astar + d["q"] + 1) and ((2 * D + 1) - bstar >= ell + Y + 2)
    need(ok, "pos_ok")
    return v


def search(D, cfg, active=None):
    """穷举 (b,m,ell,Y,p=0) 的全部整点；p=0 是无损的（p 只经 r=D-m-p-ell-Y 与 q=m+p
    出现：p 增只让 r 变小、q 变大，两条位置约束都只会更紧，故 p=0 可行 <=> 某 p 可行）。"""
    if active is None:
        active = set(ALL_IDS)
    scanned = 0
    b_star = "b<=ell+Y-1" in active
    m_star = "b+m<=D-4" in active
    for Y in range(0, D + 1):
        for ell in range(2, D + 1):
            bmax = min(D, ell + Y - 1) if b_star else D
            for b in range(0, bmax + 1):
                mmax = (D - 4 - b) if m_star else D
                if mmax < 1:
                    continue
                for m in range(1, mmax + 1):
                    scanned += 1
                    if not violations(D, b, m, ell, Y, 0, cfg, active):
                        return (D, b, m, ell, Y, 0), scanned
    return None, scanned


def min_conflict(D, cfg):
    """把约束一条条去掉，只要仍不可满足就去掉 -> 一个极小冲突集（可复核的「那一对/那一组不等式」）"""
    active = set(ALL_IDS)
    for cid in ALL_IDS:
        trial = set(active)
        trial.discard(cid)
        w, _ = search(D, cfg, trial)
        if w is None:
            active = trial
        if len(active) <= 2:
            break
    return sorted(active)


def layout(D, w, cfg):
    """给出一个显式的标号布局（位置只是容量问题；不可行就如实报 None）"""
    _, b, m, ell, Y, p = w
    d = derive(D, b, m, ell, Y, p, cfg)
    n, r, q = d["n"], d["r"], d["q"]
    bstar = D + 4
    astar = r + b + 1
    cstar = bstar + 1
    y1 = bstar + 1
    y2 = n - 2 if n - 2 > y1 else y1 + 1
    cand = [x for x in range(cstar, n + 1) if x not in (y1, y2)]
    if len(cand) < ell:
        return None
    L = [cstar] if ell == 1 else sorted(set([cstar] + cand[-(ell - 1):]))
    c1 = [x for x in L if x > y1]
    c2 = [x for x in L if x > y2]
    d1 = max(c1) if c1 else None
    d2 = max(c2) if c2 else None
    return {"D": D, "n": n, "k": d["k"], "r": r, "b": b, "m": m, "p": p, "q": q,
            "ell": ell, "absY": Y, "pool": d["pool"], "t": d["t"],
            "astar": astar, "bstar": bstar, "cstar": cstar, "y1": y1, "y2": y2,
            "d1": d1, "d2": d2, "L_ge_cstar": L,
            "L_size_ok": (len(L) == ell),
            "y1_ok": (y1 > bstar and y1 < y2 and y2 <= n),
            "d_in_L": (d1 is not None and d1 > y1 and d2 is not None and d2 > y2)}


def part3():
    out = []
    out.append("=== ③ U=(b*,n] 上方空间计数的独立重算 ===")
    out.append("[A] pool 的基数：def:core_params 写 |pool| = D-b-ell-2；证明第 126 行写 |U_pool| = D-b-m-ell-1。")
    out.append("    我按 deg(b*) 重推：N(b*) = {a*} ⊔ B(b) ⊔ M(m) ⊔ L_{>=c*}(ell) ⊔ {y_BC}(1) ⊔ pool,")
    out.append("    而 deg(b*) = D+1  =>  pool = D-1-b-m-ell。故第 126 行对、def:core_params 少算 m+1。")
    out.append("[B] U 空间：|U| = n-b* = (2D+1)-(D+4) = D-3。")
    out.append("    U 内互不相交的集合：L_{>=c*}(ell)、{y_1,y_2}(2)、Y(|Y|)、pool(D-1-b-m-ell)。")
    out.append("    但按 pool 的定义（只排除一个 y_BC），第二条见证者 y_2 本身就在 pool 里")
    out.append("    （y_2 是 b* 的上方邻居、不与 a* 邻、不是 y_BC）=> 计数要减 1：")
    out.append("    ell+2+Y+(D-1-b-m-ell)-1 = D-b-m+Y <= D-3  =>  b+m >= |Y|+3，不是原文第 140 行的 |Y|+4。")
    out.append("    （若把 pool 定义改成排除全部见证者，|pool| 再少 1，得到的还是 b+m >= |Y|+3。）")
    out.append("[C] 第 181 行写 t=b+m-|Y|-4 >= 1：由 b+m >= |Y|+4 只能得 t >= 0，t>=1 是算术滑落。")
    out.append("[D] 第 163–168 行的『每个 y_i 至少需 m+b-2 条边来自 U、故额外上邻 m+b-3』：")
    out.append("    重推 up(y_i) >= (D+1) - (y_i-m-b-2) = D-y_i+m+b+3（第 108 行同款，正确），")
    out.append("    只在 y_i = b*+1 = D+5 时才等于 m+b-3。一般 y_i 要给区间 (b*, y_i) 的邻居留量 w_i，")
    out.append("    额外上邻只到 m+b-3-(y_i-b*-1)+w_i。原文对 y_2>b*+1 直接用 m+b-3：这一格 §5 从未约束")
    out.append("    |N(y_2) ∩ (b*,y_2)|，故【约束组本身缺一个量】，第三条三态档成立。")
    out.append("[E] 第 182 行 t <= ell-4：由 b <= ell+|Y|-1 只能得 t <= ell+m-1-S（S 为空间常数），")
    out.append("    要写成 ell-4 需要 m=1，而原文上游 m 是自由参数。")
    return out


def part2(table):
    out = []
    out.append("=== ② y_1 >= b^*+1 的变量形式重推 ===")
    out.append("  第 115 行: (D-y1+m+b+3)+(D-y2+m+b+4) <= 2(n-y1)")
    out.append("  第 117 行: 2D+2m+2b+7 <= 2n-y1+y2")
    out.append("  用 y2<=n、y1>=b^*+1（变量形式，不再写死 D+5）:")
    out.append("    2D+2m+2b+7 <= 3n-b^*-1  =>  2m+2b <= 4D-5-b^*   [n=2D+1]")
    out.append("  写死 b^*=D+4（第 118/126/163 行的边界情形）即原文第 121 行的 2m+2b <= 3D-9。")
    out.append("  两式的差 = (4D-5-b^*)-(3D-9) = D+4-b^*：b^*=D+4 时差 0；b^*>D+4 时更紧。")
    out.append("")
    out.append("  变体、矛盾仍成立的最大 D、首次可行的 D：")
    for name in ["P_paper", "P_t0", "P_Y3", "P_Y3t0", "P_Y3t0e"]:
        rows = table[name]
        inf = [d for d in sorted(rows) if rows[d][0] is None]
        feas = [d for d in sorted(rows) if rows[d][0] is not None]
        out.append("    %-9s max_infeasible_D=%s  first_feasible_D=%s   (%s)"
                   % (name, (max(inf) if inf else None), (min(feas) if feas else None),
                      VARIANTS[name]["desc"]))
    out.append("  b^* 那一格的约束力（P_paper 的见证点）：见下表 slack_bstar = (4D-5-b^*) - (2m+2b),")
    out.append("  若 slack_bstar 恒 >0，则把 y1>=D+5 换成 y1>=b^*+1 不改变闭合区间。")
    return out


def main():
    table = {}
    scaling = {}
    for name, cfg in VARIANTS.items():
        rows = {}
        for D in range(D_LO, D_HI + 1):
            w, scanned = search(D, cfg)
            rows[D] = (w, scanned)
            scaling.setdefault(name, []).append({"D": D, "scanned": scanned,
                                                 "state": ("SAT" if w else "UNSAT")})
            print("PROGRESS: " + json.dumps({"variant": name, "D": D,
                                             "state": ("SAT" if w else "UNSAT"),
                                             "scanned": scanned}))
        table[name] = rows

    # ---- ① 逐格点判定表（原文变体 P_paper，以及三处修正后的 P_Y3t0e）----
    md = ["# 逐格点判定表（E 的实验；D = n-k，n=2D+1）", ""]
    for name in ["P_paper", "P_Y3t0e"]:
        cfg = VARIANTS[name]
        md.append("## 变体 %s —— %s" % (name, cfg["desc"]))
        md.append("")
        md.append("| D | 三态 | 见证整数元组 / 冲突不等式 |")
        md.append("|---|---|---|")
        for D in range(D_LO, D_HI + 1):
            w = table[name][D][0]
            if w is not None:
                L = layout(D, w, cfg)
                md.append("| %d | 可满足 | %s |" % (D, json.dumps(L, ensure_ascii=False)))
            else:
                md.append("| %d | 不可满足 | 极小冲突集 %s |"
                          % (D, json.dumps(min_conflict(D, cfg), ensure_ascii=False)))
        md.append("")

    # ---- 主见证（反例）----
    wp = table["P_paper"][14][0]
    assert wp is not None, "P_paper 在 D=14 上不可满足 —— 与手算不符，停下来"
    cw = layout(14, wp, VARIANTS["P_paper"])
    print("=== ① 主见证：原文逐字约束组在 D=14 上有整数解 ===")
    print("  " + json.dumps(cw, ensure_ascii=False))
    print("  该点上逐条约束的余量：")
    d = derive(14, wp[1], wp[2], wp[3], wp[4], wp[5], VARIANTS["P_paper"])
    print("    m>=1: m=%d        ell>=2: ell=%d" % (wp[2], wp[3]))
    print("    b+m<=D-4: %d <= %d" % (wp[1] + wp[2], 14 - 4))
    print("    b<=ell+Y-1: %d <= %d" % (wp[1], wp[3] + wp[4] - 1))
    print("    b+m>=Y+4: %d >= %d" % (wp[1] + wp[2], wp[4] + 4))
    print("    t>=1: t=%d" % d["t"])
    print("    2t<=D-ell-2Y-7: %d <= %d" % (2 * d["t"], 14 - wp[3] - 2 * wp[4] - 7))
    print("    t<=D-Y-8: %d <= %d" % (d["t"], 14 - wp[4] - 8))
    print("    t<=ell-4: %d <= %d" % (d["t"], wp[3] - 4))
    print("    pool>=0: %d" % d["pool"])
    print("    r>=0: %d" % d["r"])
    print("    pos: b*=%d >= a*+q+1=%d ; n-b*=%d >= ell+Y+2=%d"
          % (18, cw["astar"] + cw["q"] + 1, 29 - 18, wp[3] + wp[4] + 2))
    print("    slack_bstar = (4*14-5-18) - (2m+2b) = %d"
          % ((4 * 14 - 5 - 18) - (2 * wp[2] + 2 * wp[1])))
    print("  说明：这是对『该聚合约束组在 D>=7 上恒不可满足』这一断言的反例；")
    print("        它不构成本文的定理（两条 BC-型入边不可能）的反例 —— 真实图实现未建立。")

    for line in part2(table):
        print(line)
    for line in part3():
        print(line)

    md += part2(table) + [""] + part3() + [""]
    osp = "work/E"
    os.makedirs(osp, exist_ok=True)
    with open(os.path.join(osp, "e-indeg-grid-table.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    total_scanned = sum(x["scanned"] for x in scaling["P_paper"])
    print("REPRO_RESULT: " + json.dumps({
        "result": "refutes",
        "counterexample": {
            "claim_refuted": "sec_5.tex 第 65–206 行的两见证者聚合约束组对每个整数 D>=7 都无整数解",
            "D": 14, "n": 29, "k": 15, "r": cw["r"], "b": cw["b"], "m": cw["m"],
            "p": cw["p"], "ell": cw["ell"], "absY": cw["absY"], "pool": cw["pool"],
            "astar": cw["astar"], "bstar": cw["bstar"], "cstar": cw["cstar"],
            "y1": cw["y1"], "y2": cw["y2"], "d1": cw["d1"], "d2": cw["d2"],
            "violated_constraints": [],
            "graph_realization": "未建立（缺约束：R/B/pool/Y 内部与其它顶点的邻接、S-类扩张结构、k-正则的全局配平）"
        },
        "bound": {"D_min": D_LO, "D_max_scanned": D_HI,
                  "lift": "(D,ell)->(D+1,ell+1) 保持全部约束成立，故 D>=%d 由归纳覆盖" % (D_HI + 1)},
        "strategy": "brute force over the integer lattice (b,m,ell,Y) per D with p=0 WLOG + monotone lifting lemma",
        "scaling": {"lattice_points_scanned_P_paper": total_scanned,
                    "per_D": scaling["P_paper"]},
        "variants_max_infeasible_D": {
            name: max([d for d in range(D_LO, D_HI + 1) if table[name][d][0] is None] or [None])
            for name in VARIANTS},
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
