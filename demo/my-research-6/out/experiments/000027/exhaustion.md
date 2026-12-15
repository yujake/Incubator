# exp:000033 的数值实验读数（作者：E）

- 命题：对每个整数 D ∈ [7,30]（n=2D+1，k=D+1，q=m+p，a*=D+2，b*=a*+q+1，c*=b*+1，y_BC=b*+2，d_BC=b*+3），存在非负整数五元组 (b,m,p,ell,|Y|) 且 m≥1、ell≥2，同时满足 C1 m≥1；C2 ell≥2；C3 b+m≤D−3；C4 b≤ell+|Y|−1；C5 pool=D−1−b−m−ell≥0；C6 r=D−m−p−ell−|Y|≥0；C7 a*≥r+b+1；C8 ell+1+|Y|+pool≤n−b*；C9 n−b*≥ell+1 —— 即这九条计数约束在 D∈[7,30] 的每个格点上都可满足，故计数层本身不足以排除 AB-型与 BC-型入边共存。
- 命题键：hstar-indeg2-two-bc-witness
- 程序：code/exp/exp-000033.py（sha256 bf8c355e885ae539）
- 搜索空间：{"D_range": [7, 30], "algorithm": "brute force over the integer lattice per D, pruning only by the necessary conditions C3/C4/C6", "lattice_points": "逐 D 见 REPRO_RESULT.scaling.per_D，总数见 lattice_points_total", "variables": ["|Y|", "ell", "b", "m", "p"]}
- 结论：inconclusive（档位 heuristic）
- 读数落点：out/experiments/000033/exhaustion.md

## 程序设计思路

按 D 从 7 到 30 逐个固定；对每个 D 用四重循环枚举 (|Y|,ell,b,m)，最内层枚举 p。循环边界只用 C3 / C4 / C6 三条必要条件限界（任何见证点都必须满足它们，所以按它们限界不丢解）；每个格点核全部九条，记录首个见证与可行点计数；每完成一个 D 打印一行 PROGRESS。另用参数族 (b,m,p,ell,|Y|)=(2,1,0,3,0) 对 D=7..4000 逐条核验，作为 D>30 的尾部补充读数（不属于本断言的边界）。

## 穷举论证

搜索空间：D∈[7,30] 共 24 个 D；每个 D 枚举 (|Y|,ell,b,m,p) 五元组，其中 b≤ell+|Y|−1（C4）、m≤D−3−b（C3）、p≤D−m−ell−|Y|（C6 即 r≥0），其余三条下界取 |Y|≥0、ell≥2、m≥1。穷尽的判据：剪枝只用必要条件 C3/C4/C6，任何可行点必然落在这些界内，故枚举不漏解、不少点；格点总数与逐 D 点数写在 REPRO_RESULT 的 lattice_points_total 与 scaling.per_D。边界处理：下界 D=7 取原文使用的 D≥7；上界 D=30 是本断言的边界（断言只对 D∈[7,30] 成立，不作全称推广）；退化档 m=1、p=0、|Y|=0 均在枚举范围（p 从 0 起、|Y| 从 0 起）。类别格：这是对有限整数格点的穷举，不涉及图实现。

## 运行环境

Python 3.11.4；exit_code=1；runtime=6.032s

作者：E
