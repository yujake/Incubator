# exp:000069 的数值实验读数（作者：E）

- 命题：设 G 是 n 个顶点（4≤n≤12）、k-正则（1≤k≤n−1，nk 为偶数）、连通、无桥的简单图。则对 n=4..10 的全部可行 (n,k)、n=11 的 k∈{2,4,6,8,10} 以及 n=12 的 k∈{1,2,3,4,5,6,8,9,10,11}，下列三者恰有一个成立：不存在这样的 G；或每个这样的 G 的边集都存在一种定向使每个顶点落在某个长度 3 的有向圈上；或存在这样的 G 使得其边集的任何定向都不能使每个顶点落在长度 3 的有向圈上。
- 命题键：T-truth-table-final
- 程序：code/exp/exp-000069.py（sha256 92eaaad4934a160f）
- 搜索空间：{"covered_cells": "由 claim_cells() 现算并与产物逐格匹配（v2：不写常量）", "decision_side_cap": {"cells_unknown_due_to_node_cap": "见 REPRO_RESULT.node_cap.cells_unknown_due_to_node_cap（本版为空表：48 格全部判出，无一格因 cap 用尽记 UNKNOWN；n=11,k=6 用 523.01s 未爆 cap，n=12 稀疏/中间 k 格同样无一 UNKNOWN）", "dpll_node_cap": 3000000, "scope": "per_graph", "site": "code/exp/exp-000021.py: def decide(adj, n, node_cap=3000000)"}, "excluded_from_claim": [{"cell": "12,7", "note": "原运行 SKIP：需枚举 12 顶点 4-正则图全部同构类（补图侧 kk=4），实测 >1391s 未完成；命题正文已把它排除在外", "reason": "enumeration_budget_exceeded"}], "per_cell_readings": "逐格 n_cases（=ROWS.classes_total）、enum_candidates、enum_degree、via_complement、dpll_nodes_max、secs 见 REPRO_RESULT.n_cases_by_cell / enum_scale_by_cell / node_cap 三张表（数值由脚本从产物读出，不手填）", "scope": "T-truth-table-final 命题内的 48 格（n=4..12 的可行 (n,k) 去掉命题明确排除的 (12,7)）"}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000069/exhaustion.md

## 程序设计思路

v2：不重放判定，只抽「界」。读同一次运行（脚本 code/exp/exp-000021.py，sha16=fdc14bb7e8ac359b，与 out/exp-logs/exp-000021.log 头第 2 行同一指纹）自己收尾落盘的 ROWS（out/tt/table.json），逐格抽 n_cases（classes_total；构造式反例格未枚举则如实记 null，不补 0）、enum_candidates（枚举器分支候选计数）、enum_degree/via_complement（枚举的是哪一侧，k>n/2 走补图）、dpll_nodes_max、counts、reason、secs；同时读日志 PROGRESS 行逐格比对三态，不一致即判 inconclusive。修复 V 的 F1：命题格集由 claim_cells() 显式循环构造，covered/in_claim 现算不写常量；「n=4..12 全范围可行格数」与「命题内格数」分两个标签报。DPLL 上界取自 decide(adj, n, node_cap=3000000) 默认参数，并点名因 node_cap 用尽记 UNKNOWN 的格。脚本当场自核三件：源脚本 sha16、三态逐格一致、命题格集被产物完全覆盖；任一不过报 inconclusive 而非 supports。

## 穷举论证

口径（按实报，不补）：(a) 每格 n_cases = 该格枚举到的 k-正则图同构类代表个数（k>n/2 时枚举补图侧度 min(k,n−1−k)，同构类与 k-侧一一对应，读数按枚举侧记并在 enum_degree/via_complement 标明）；k<=n/2 且用构造式反例定的格没有枚举，n_cases 记 null —— 本版共 32 格有 n_cases 值、16 格为 null（4,2 / 5,2 / 6,2 / 6,3 / 7,2 / 8,2 / 8,3 / 8,4 / 9,2 / 10,2 / 10,3 / 10,4 / 10,5 / 11,2 / 11,4 / 12,2 / 12,3 / 12,4 / 12,5 / 12,6 中的构造式见证格）。(b) 枚举规模 = enum_candidates（tt_graphs.enum_regular 按顶点逐个加入时对每个状态枚举 i 与未加入顶点之间候选边集 S 的计数，带 Erdős–Gallai 剪枝与 WL 签名 + 精确同构去重）。(c) 总枚举量 = 全部格 n_cases 之和与 enum_candidates 之和分别给，不混算。(d) 判定侧上界 = DPLL node_cap=3000000（逐图），另给每格 dpll_nodes_max 实测最大值；本版因 cap 用尽记 UNKNOWN 的格为空表。边界处理：n 下端 4（n<4 不属命题）、k=n−1 即 d=0 单独成档、n=12 为本趟界（命题不含 n≥13），(12,7) 由命题正文明确排除并单列。脚本给不出的量如实报缺：classes_by_level（enum_regular 有返回但原运行未落 ROWS）、枚举/判定耗时分解、构造式反例格的 n_cases。

## 运行环境

Python 3.11.4；exit_code=0；runtime=0.297s

作者：E
