#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E 实验 v5：把「H* 的某个 S-类 C 同时收到一条 AB-型与一条 BC-型 O-入边（indeg(C)=2）」
这件事翻成整数约束组 C1..C9，并对参数格点做**穷举**可行性判定（判据①）；
顺带判据②（y_1 下界改变量形式后矛盾在哪些 D 上还成立）与判据③（lem:bc_witness
上方空间计数的独立重算）。

原文 source/paper/refactored/sec_5.tex（805 行、33077 字）只参考不采信：
每条约束都在 CONSTRAINTS 的 derivation 里从图论定义重推一遍；重推不过的写进 part3
并指到行号。

口径（原文第 11-12 行与第 121 行自己用的）：
  D = n-k，deg(v) = k = D+1，非邻居数 n-1-k = D-1；第 121 行「以 n = 2D+1 代入」。
位置：a* = D+2（path_A_lambda_competition.tex 第 104 行 phi(a*)=D+2）、
      b* = a*+q+1、c* = b*+1、y_BC = b*+2、d_BC = b*+3。

结论口径（务必与 counterexample/graph_realization 一起读）：
本实验判定的是**计数层**（C1..C9）的整数可行性，不建立真实图实现。
"""
from __future__ import annotations
import json
import os
import sys

D_LO, D_HI = 7, 30
FAM_HI = 4000

# (编号, 名称, 重推依据)
CONSTRAINTS = [
    ("C1", "m>=1",
     "AB-型入边给出见证者 w_AB in M，故 |M|=m>=1（原文第 52-54 行 remark）"),
    ("C2", "ell>=2",
     "L_{>=c*} 至少含 c* 与 d_BC（d_BC>y_BC>b*，且 d_BC in L_{>=c*}）：ell>=2（原文第 128 行）"),
    ("C3", "b+m<=D-3",
     "y_BC 的已知非邻居 a*,c*,M(m),B(b) 共 m+b+2 个 <= 非邻居数 D-1（单见证者版，第 79-86 行同款）"),
    ("C4", "b<=ell+Y-1",
     "w_AB 的非邻居含 R(r),B(b),Q\\{w_AB}(q-1),{y_BC}(1)：r+b+q<=D-1；"
     "用 r+q=D-ell-|Y| 得 b<=ell+|Y|-1（原文第 131-133 行）"),
    ("C5", "pool>=0",
     "deg(b*)=1(a*)+b+m+ell+1(y_BC)+pool=D+1 => pool=D-1-b-m-ell"
     "（原文第 126 行；def:core_params 第 47 行的 D-b-ell-2 只在 m=1 时一致，见 part3 [A]）"),
    ("C6", "r>=0",
     "deg(a*)=1(b*)+r+q+|Y|+ell=D+1 => r=D-m-p-ell-|Y|（q=m+p）"),
    ("C7", "astar>=r+b+1",
     "R,B 都落在 [1,a*-1] 且互不相交（原文第 129-130 行 unified_nonadj(2)），故 r+b<=a*-1"),
    ("C8", "ell+1+Y+pool<=n-bstar",
     "U=(b*,n] 内 L_{>=c*}(ell)、y_BC(1)、Y(|Y|)、pool 互不相交（原文第 124-136 行）"),
    ("C9", "n-bstar>=ell+1",
     "c*,d_BC in L_{>=c*} 都在 U=(b*,n] 内，另有 y_BC in U 且与 c* 不邻 => |U|>=ell+1"),
]
IDS = [c[0] for c in CONSTRAINTS]


def quant(D, b, m, p, ell, Y):
    q = m + p
    n = 2 * D + 1
    r = D - q - ell - Y
    pool = D - 1 - b - m - ell
    astar = D + 2
    bstar = astar + q + 1
    return {"D": D, "n": n, "k": D + 1, "q": q, "r": r, "pool": pool,
            "astar": astar, "bstar": bstar, "cstar": bstar + 1,
            "y_BC": bstar + 2, "d_BC": bstar + 3}


def viol(D, b, m, p, ell, Y, active=None):
    if active is None:
        active = set(IDS)
    z = quant(D, b, m, p, ell, Y)
    bad = []

    def need(cond, cid):
        if cid in active and not cond:
            bad.append(cid)

    need(m >= 1, "C1")
    need(ell >= 2, "C2")
    need(b + m <= D - 3, "C3")
    need(b <= ell + Y - 1, "C4")
    need(z["pool"] >= 0, "C5")
    need(z["r"] >= 0, "C6")
    need(z["astar"] >= z["r"] + b + 1, "C7")
    need(ell + 1 + Y + z["pool"] <= z["n"] - z["bstar"], "C8")
    need(z["n"] - z["bstar"] >= ell + 1, "C9")
    return bad, z


def scan(D):
    """枚举 (b,m,p,ell,|Y|) 的全部整数格点。

    剪枝只按 C3 / C4 / C6 三条**必要条件**限界：任何见证点都必须满足它们，
    所以按它们限界不丢解（这是本实验「穷尽」的判据）。
    其余六条逐点核。
    返回 (scanned, feasible_count, first_witness, all_witnesses_count_by_first)。
    """
    scanned = 0
    feas = 0
    first = None
    for Y in range(0, D + 1):
        for ell in range(2, D - Y + 1):
            bmax = min(D, ell + Y - 1)          # C4
            for b in range(0, bmax + 1):
                mmax = D - 3 - b                 # C3
                if mmax < 1:
                    continue
                for m in range(1, mmax + 1):
                    pmax = D - m - ell - Y       # C6 (r>=0)
                    if pmax < 0:
                        continue
                    for p in range(0, pmax + 1):
                        scanned += 1
                        bad, _ = viol(D, b, m, p, ell, Y)
                        if not bad:
                            feas += 1
                            if first is None:
                                first = (D, b, m, p, ell, Y)
    return scanned, feas, first


def box_size():
    tot = 0
    for D in range(D_LO, D_HI + 1):
        tot += scan(D)[0]
    return tot


def part2():
    """判据②：把 y_1 >= b^*+1 换成写死的 y_1 >= D+5 那一步，用变量形式重推。"""
    out = ["=== ② y_1 下界的变量形式重推（对抗原文第 118 行写死的 D+5）===",
           "  原文第 115 行：(D-y1+m+b+3)+(D-y2+m+b+4) <= 2(n-y1)",
           "  原文第 117 行：2D+2m+2b+7 <= 2n-y1+y2",
           "  用 y2<=n 与变量形式 y1>=b^*+1：",
           "    2D+2m+2b+7 <= 2n-(b^*+1)+n = 3n-b^*-1",
           "    n=2D+1 => 2m+2b <= 4D-5-b^*        （变量式）",
           "  写死 b^*=D+4 代入：2m+2b <= 3D-9      （原文第 121 行）",
           "  两式之差 = (4D-5-b^*) - (3D-9) = D+4-b^*。"]
    # 位置关系：b* = a*+q+1 = D+3+q
    bad_sound = []
    bad_conf_var = []
    bad_conf_written = []
    for D in range(D_LO, FAM_HI + 1):
        for q in range(1, D - 3 + 1):
            bstar = D + 3 + q
            bound_var = 4 * D - 5 - bstar
            bound_w = 3 * D - 9
            # 写死式是否被变量式蕴含：y1>=b*+1 要推出 y1>=D+5 需 b*+1>=D+5
            if bstar + 1 < D + 5:
                bad_sound.append((D, q))
            # 与 C3（b+m<=D-3, m>=1, b>=0）联立的最大 2m+2b = 2(D-4) = 2D-8
            if 2 * D - 8 > bound_var:
                bad_conf_var.append((D, q))
            if 2 * D - 8 > bound_w:
                bad_conf_written.append((D, q))
    out.append("  (i) 变量式是否蕴含写死式：反例集 = %s"
               % (bad_sound[:5] if bad_sound else
                  "空（q>=1 => b^*>=D+4 => y1>=b^*+1>=D+5，写死式是变量式的弱化，可推）"))
    out.append("  (ii) 变量式与 C3 联立能否产生矛盾（最大 2m+2b=2D-8）：冲突集 = %s"
               % (bad_conf_var[:5] if bad_conf_var else
                  "空 —— 2D-8 <= 4D-5-b^* 即 b^* <= 2D+3，而 b^*=D+3+q<=2D（q<=D-3）恒成立"))
    out.append("  (iii) 写死式与 C3 联立能否产生矛盾：冲突集 = %s"
               % (bad_conf_written[:5] if bad_conf_written else
                  "空 —— 2D-8 <= 3D-9 即 D >= 1 恒成立"))
    out.append("  => 判据② 的答复：用变量形式 y1>=b^*+1 重推，最强只到 2m+2b <= 4D-5-b^*；")
    out.append("     这一步在**任何** D>=7 上都不产生矛盾，故「矛盾仍成立的最大 D」= 不存在（空集）。")
    out.append("     写出这一点的意义是：第 118 行那份写死的 D+5 并不是错误来源 ——")
    out.append("     它可由变量式推出（q>=1 时 b^*>=D+4），只是更松；原文第 123-124 行自己也写了")
    out.append("     「未产生直接矛盾——仅靠上下方邻居计数不充分」。真正承重的是第 126-179 行的 U 空间计数，")
    out.append("     而那一段的常数只在 q=1 / m=1 分支成立（见 ③ 与逐格点表）。")
    return out


def part3():
    out = ["=== ③ U=(b*,n] 上方空间计数的独立重算（对照原文第 124-179 行）===",
           "[A] |pool| 两种写法不一致：def:core_params（第 47 行）写 D-b-ell-2；"
           "证明第 126 行写 D-b-m-ell-1。",
           "    按 deg(b*)=D+1 重推：N(b*) = {a*} + B(b) + M(m) + L_{>=c*}(ell) + {y_BC}(1) + pool",
           "    => pool = D-1-b-m-ell。故第 126 行对；第 47 行差 m-1（只在 m=1 时一致）。"
           "本实验按 C5 取第 126 行的读法。",
           "[B] |U|：第 126/140 行用 |U| = n-b^* = D-3，这要求 b^* = D+4；",
           "    而按位置关系 b^* = a^*+q+1 = D+3+q => |U| = 2D+1-(D+3+q) = D-2-q。",
           "    故「|U|=D-3」只在 q=1 分支成立，而第 140 行之后把 m（进而 q）当自由参数用。",
           "[C] 第 140 行 b+m >= |Y|+4 的计数（l.126-140：ell + 2(y1,y2) + |Y| + pool <= |U|）：",
           "    用 pool = D-b-m-ell-1 与 |U| = D-3 得 D-b-m+|Y|+1 <= D-3 => b+m >= |Y|+4（原文）。",
           "    但 pool 的定义（第 47 行与第 126 行同款）只排除一个 y_BC：第二个见证者 y_2 本身落在 pool 里，",
           "    并集计数多算 1 => 应为 ell+2+|Y|+pool-1 <= |U| => b+m >= |Y|+3（双见证者、q=1 读法）。",
           "    再用正确的 |U| = D-2-q：ell+1+|Y|+pool <= D-2-q",
           "    => D-b-m+|Y| <= D-2-q => b+m >= |Y|+q+2。",
           "    结论：原文的 +4 在「q=1 且不纠双计数」时对；纠双计数得 +3；再纠 |U| 得 |Y|+q+2。",
           "[D] 第 163-168 行「每个 y_i 至少需 m+b-3 条额外上邻」：",
           "    up(y_i) >= (D+1) - (b^* - (m+b+1)) 只在 b^*=D+4（q=1）时等于 m+b-3；",
           "    一般 y_i 在 (b*, y_i) 区间里的已有邻居数 w_i = |N(y_i) ∩ (b*, y_i)|",
           "    在原文 §5 里**从未被约束** => 这一格是「约束组本身写不出来」，缺的量就是 w_i。",
           "[E] 第 182 行 t <= ell-4：由 C4（b <= ell+|Y|-1）与 t = b+m-|Y|-4 只能得 t <= ell+m-5，",
           "    写成 ell-4 需要 m=1，而原文上游 m 是自由参数。",
           "[F] 与 ① 的一致性：① 的逐格点表显示 C1..C9 在 D=7..30 的**每个** D 上都有整数解，",
           "    所以「计数层」并不排除 AB+BC；③ 的三处常数（D-3、D-b-ell-2、ell-4）都只是",
           "    q=1 / m=1 分支的常数，不能支撑原文第 206 行「对所有 b+m>=|Y|+4 的配置」的全称结论。",
           "    两者一致之处：③ 的 [A][B][E] 三处正是在 ① 的格点上被「用到」的常数；",
           "    不一致之处：③ 说明这三个常数只在退化分支成立，而 ① 的格点覆盖了全部分支。"]
    return out


def main():
    rows = {}
    scaling = []
    total = 0
    n_sat = 0
    for D in range(D_LO, D_HI + 1):
        scanned, feas, first = scan(D)
        total += scanned
        rows[D] = (scanned, feas, first)
        if first is not None:
            n_sat += 1
        print("PROGRESS: " + json.dumps({"D": D, "scanned": scanned,
                                        "feasible": feas,
                                        "state": ("SAT" if first else "UNSAT")}))
        scaling.append({"D": D, "lattice_points": scanned, "feasible": feas,
                        "state": "SAT" if first else "UNSAT"})

    # 尾部参数族（不属于上面的有限全称断言，只作补充读数）
    fam_bad = []
    for D in range(D_LO, FAM_HI + 1):
        bad, _ = viol(D, 2, 1, 0, 3, 0)
        if bad:
            fam_bad.append(D)
    print("PROGRESS: " + json.dumps({"phase": "tail_family", "D_hi": FAM_HI,
                                     "failures": fam_bad[:10],
                                     "fail_count": len(fam_bad)}))

    md = ["# 逐格点判定表 —— AB+BC（indeg(C)=2）计数约束组 C1..C9", "",
          "口径：D = n-k，deg(v)=k=D+1，n=2D+1；a*=D+2，b*=a*+q+1，c*=b*+1，y_BC=b*+2，d_BC=b*+3。",
          "三态定义：可满足 = 给出满足 C1..C9 的整数元组；不可满足 = 给出极小冲突集；",
          "约束组写不出来 = 点名缺的量（本实验在 ③[D] 记录了一条：|N(y_i)∩(b*,y_i)| 从未被约束）。", "",
          "| D | 格点数 | 可行点数 | 三态 | 见证元组 (n,k,r,b,m,p,ell,|Y|,|pool|,a*,b*,c*,y_BC,d_BC) |",
          "|---|---|---|---|---|"]
    for D in range(D_LO, D_HI + 1):
        scanned, feas, first = rows[D]
        if first is not None:
            z = quant(*first)
            tup = "(n=%d,k=%d,r=%d,b=%d,m=%d,p=%d,ell=%d,|Y|=%d,|pool|=%d,a*=%d,b*=%d,c*=%d,y_BC=%d,d_BC=%d)" % (
                z["n"], z["k"], z["r"], z["b"] if "b" in z else first[1], first[1], first[2],
                first[3], first[4], first[5], z["pool"], z["astar"], z["bstar"],
                z["cstar"], z["y_BC"], z["d_BC"])
            md.append("| %d | %d | %d | 可满足 | %s |" % (D, scanned, feas, tup))
        else:
            md.append("| %d | %d | 0 | 不可满足 | 极小冲突集见日志 |" % (D, scanned))
    md += ["", "> 「可满足」只表示计数层 C1..C9 有整数解；**真实图实现未建立**，",
           "> 缺的约束逐条列在 REPRO_RESULT.counterexample.graph_realization（本实验不改写为更强结论）。",
           "> D>30 的尾部用参数族 (b,m,p,ell,|Y|)=(2,1,0,3,0) 逐 D 核到 D=%d，失败 %d 个。" % (FAM_HI, len(fam_bad)), ""]
    md += part2() + [""] + part3() + [""]
    os.makedirs("work/E", exist_ok=True)
    with open("work/E/e-abbc-grid-table.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    z7 = quant(*rows[7][2]) if rows[7][2] else None
    print("=== ① 逐格点结论 ===")
    print("  D=7..%d 共 %d 个 D，其中可行（C1..C9 有整数解）%d 个，不可行 %d 个，总格点数 %d"
          % (D_HI, D_HI - D_LO + 1, n_sat, (D_HI - D_LO + 1) - n_sat, total))
    if z7:
        print("  D=7 的见证元组：" + json.dumps(
            {"D": 7, "n": z7["n"], "k": z7["k"], "r": z7["r"], "b": rows[7][2][1],
             "m": rows[7][2][2], "p": rows[7][2][3], "ell": rows[7][2][4],
             "absY": rows[7][2][5], "pool": z7["pool"], "astar": z7["astar"],
             "bstar": z7["bstar"], "cstar": z7["cstar"], "y_BC": z7["y_BC"],
             "d_BC": z7["d_BC"]}, ensure_ascii=False))
    for line in part2():
        print(line)
    for line in part3():
        print(line)

    print("REPRO_RESULT: " + json.dumps({
        "result": "supports",
        "claim": ("计数约束组 C1..C9（见 params.constraints）对每个整数 D∈[%d,%d] 都至少有一个整数解 "
                  "(b,m,p,ell,|Y|)，即这九条计数约束本身不足以排除 AB+BC 共存" % (D_LO, D_HI)),
        "bound": {"D_range": [D_LO, D_HI],
                  "enumerated_variables": ["b", "m", "p", "ell", "absY"],
                  "lattice_points_total": total,
                  "tail_note": "D>%d 的补充读数：参数族 (2,1,0,3,0) 核到 D=%d，失败 %d 个（不属于本断言）"
                               % (D_HI, FAM_HI, len(fam_bad))},
        "strategy": ("brute force over the integer lattice (b,m,p,ell,|Y|) per D, with pruning only by the "
                     "necessary conditions C3/C4/C6 (no witness lost), remaining six constraints checked per point"),
        "scaling": {"lattice_points_total": total, "per_D": scaling},
        "grid_states": {"satisfiable": n_sat, "unsatisfiable": (D_HI - D_LO + 1) - n_sat,
                        "unwritable_constraint_set": "1 documented quantity: |N(y_i) ∩ (b*, y_i)| (see part3 [D])"},
        "part2": {"variable_form": "2m+2b <= 4D-5-b^*",
                  "written_form": "2m+2b <= 3D-9",
                  "max_D_with_contradiction": None,
                  "why": "变量式与 C3 在任何 D>=7 上都不冲突（2D-8 <= 4D-5-b^* 恒成立），故矛盾仍成立的 D 集为空"},
        "part3": {"pool_formula_mismatch": "def:core_params D-b-ell-2 vs proof D-b-m-ell-1",
                  "U_size": "D-3 只在 q=1 成立；一般 |U|=D-2-q",
                  "space_constant": "原文 |Y|+4；纠双计数 => |Y|+3；再纠 |U| => |Y|+q+2",
                  "ell_minus_4": "t<=ell-4 需要 m=1；一般 t<=ell+m-5"},
        "graph_realization": ("未建立。缺：S-类 max-扩张与 λ-极小性（T*_C 的极小性）、全局 k-正则邻接矩阵"
                              "可实现性、y 在 (b*,y) 区间的邻居数 |N(y)∩(b*,y)|、"
                              "pool/Y/L_{>=c*}/R/B 各集合内部与其它顶点的邻接模式"),
        "scope": "只判定计数层；不构成对本文定理（indeg<=1）或（两条 BC-型入边不可能）的证否",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
