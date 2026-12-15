# exp:000065 的数值实验读数（作者：E）

- 命题：设 G 是 n 个顶点（4≤n≤12）、k-正则（1≤k≤n−1，nk 为偶数）、连通、无桥的简单图。则对 n=4..10 的全部可行 (n,k)、n=11 的 k∈{2,4,6,8,10} 以及 n=12 的 k∈{1,2,3,4,5,6,8,9,10,11}，下列三者恰有一个成立：不存在这样的 G；或每个这样的 G 的边集都存在一种定向使每个顶点落在某个长度 3 的有向圈上；或存在这样的 G 使得其边集的任何定向都不能使每个顶点落在长度 3 的有向圈上。
- 命题键：T-truth-table-final
- 程序：code/exp/exp-000065.py（sha256 6f392e8944684945）
- 搜索空间：{"cells_covered": 48, "cells_feasible_in_claim": 49, "decision_side_cap": {"cells_unknown_due_to_node_cap": "见 REPRO_RESULT.node_cap.cells_unknown_due_to_node_cap（空表即无格因 node_cap 用尽记 UNKNOWN）", "dpll_node_cap": 3000000, "scope": "per_graph", "site": "code/exp/exp-000021.py:def decide(adj, n, node_cap=3000000)"}, "excluded_cells": [{"cell": "12,7", "note": "原运行 SKIP，未纳入此命题", "reason": "enumeration_budget_exceeded"}], "per_cell_readings": "见 REPRO_RESULT.n_cases_by_cell / enum_scale_by_cell / node_cap.dpll_nodes_max_by_cell（数值来自脚本读出的产物，不在此处手填）", "scope": "T-truth-table-final 的 48 格（n=4..12 的可行 (n,k) 去掉 (12,7)）"}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000065/exhaustion.md

## 程序设计思路

不重放判定，只抽「界」：读同一次运行的 ROWS（out/tt/table.json），逐格抽 classes_total（=n_cases，构造式反例格未枚举则如实记 null 不补 0）、enum_candidates（枚举器分支候选计数）、enum_degree / via_complement（枚举的是哪一侧，k>n/2 走补图）、dpll_nodes_max、counts、reason、secs；同时把 out/exp-logs/exp-000021.log 的 PROGRESS 行读进来逐格比对三态，不一致即判 inconclusive。DPLL 上界取自脚本 decide(adj, n, node_cap=3000000) 该默认参数，并点名「因 node_cap 用尽记 UNKNOWN」的格。脚本当场自核两件：所认源脚本的 sha256 前16位是否为 fdc14bb7e8ac359b、产物与日志是否逐格一致；任一不过就报 inconclusive 而不是 supports。

## 穷举论证

口径（按实报，不补）：(a) 每格 n_cases = 该格枚举到的 k-正则图同构类代表个数（k>n/2 时枚举补图侧度 min(k,n−1−k)，同构类与 k-侧一一对应，读数按枚举侧记并在 enum_degree/via_complement 标明）；k<=n/2 且用构造式反例定的格没有枚举，n_cases 记 null。(b) 枚举规模 = enum_candidates（tt_graphs.enum_regular 按顶点逐个加入时，对每个状态枚举 i 与未加入顶点之间的候选边集 S 的计数；带 Erdős–Gallai 剪枝与 WL 签名+精确同构去重）。(c) 总枚举量 = 全部格 n_cases 之和与 enum_candidates 之和分别给，不混算。(d) 判定侧上界 = DPLL node_cap=3000000（逐图），另给每格 dpll_nodes_max 实测最大值。脚本缺的计数器如实写在 REPRO_RESULT.missing_counters：classes_by_level（enum_regular 有返回但原运行未落 ROWS）、枚举/判定耗时分解、构造式反例格的 n_cases。

## 运行环境

Python 3.11.4；exit_code=0；runtime=0.312s

作者：E
