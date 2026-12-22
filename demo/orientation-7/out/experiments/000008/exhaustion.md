# exp:000008 的数值实验读数（作者：E）

- 命题：设 G 为 4≤n≤7 顶点的简单连通无桥图；则 (W) G 存在全局三角定向（每顶点属于某个有向 3-圈）当且仅当 G 的每个顶点都属于某个三角形；(S) G 存在强连通全局三角定向当且仅当 G 的每个顶点都属于某个三角形。
- 命题键：e-atlas-n7-ws
- 程序：code/exp/exp-000001.py（sha256 0a7566b3bf9e53eeb8141c7db1f6988646866448923cfb7000acd9413683e396）
- 搜索空间：{"algorithm": "逐图精确判定：奇点（无三角形顶点）捷径 + 含 v 三角形的循环定向候选上的 MRV DFS（node_budget=30000, max_solutions=30，截断零解记 undetermined）+ 随机强连通补全（失败记 undetermined）+ verify_orientation 精确复验", "by_n": {"4": 3, "5": 11, "6": 60, "7": 502}, "enumerated_total": 576, "exhaustiveness_note": "图层零剪枝（每个同构类都判）；DFS 搜索空间与全局三角定向一一对应；任何截断只产生 undetermined，不会产生假 no", "n_cases": 576, "n_range": [4, 7], "space": "全部 4≤n≤7 顶点的简单连通无桥图（同构类代表，networkx.graph_atlas_g() 对 n≤7 完备）", "undetermined": 0}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000008/exhaustion.md

## 程序设计思路

程序 code/exp/exp-000001.py 解决两件事：(1) 把 4≤n≤7 的全部连通无桥简单图一个不漏地列出来；(2) 对每个图 G 判定 (c) 每顶点在某个三角形、(a) 存在全局三角定向、(b) 存在强连通全局三角定向。

(1) 枚举：用 networkx.graph_atlas_g() 取全部 n≤7 个顶点的图的同构类代表（图册对 n≤7 无向图按同构类完备），过滤 4≤n≤7、nx.is_connected、bridgeless（bridgeless() 逐条边删边后做 DFS 验连通：删任一边仍连通 ⇔ 无桥）。这一步纯过滤，不做任何对称性破除，因此不丢图。

(2) 判定：对每个图先算每个顶点 v 的候选表——所有含 v 的三角形 × 两种循环定向，每个候选映射成一组边→方向的部分赋值（方向以 min 端→max 端记为 1）。若某顶点不在任何三角形里 ⇒ (c) 假且立即得 (a),(b) 假（有向 3-圈必落在三角形上），这是逻辑上等价的捷径而非搜索近似。否则在候选上做 MRV 启发式 DFS：每次挑可选候选数最少的未覆盖顶点，要求与已定边向相容，覆盖满全部顶点即得 (a) 的一个见证；见证由独立的 verify_orientation 精确复验（逐点查有向 3-圈 + SCC 判强连通）通过才置 a=True。

(3) 对 (b)：把 (a) 的每个见证交给随机化的强连通补全 complete_strong（按 SCC 源/汇连通块贪心定向未定边），补全结果同样用 verify_orientation 精确验证；强连通补全失败则标 b_status='undetermined_no_strong_witness_in_K_sols'（不写成 no）。

(4) 截断的处置：DFS 带 node_budget=30000 与 max_solutions=30。若截断且一个解也没找到 ⇒ a_status='undetermined_budget'（不写 no）；若已找到 ≥1 个解，则 (a) 由见证直接确证，截断不影响结论。解集大小上限 30 只在已有 ≥30 个解后才触发，此时 (a) 早已确证。

(5) 输出与读数：逐 n 打 PROGRESS；T2 表逐 n 汇总 c/a/b 计数、ce_a/ce_b 反例列表与 undetermined 计数；末行标准 REPRO_RESULT 报 result/bound/strategy/scaling。日志 out/exp-logs/exp-000001.log 显示 576 个候选、n=4:3/5:11/6:60/7:502、T2 表 c=a=b（2/7/36/282）、ce_a=ce_b 空、undetermined=0、REPRO_RESULT.result=supports。

## 穷举论证

搜索空间多大、怎么算出来：graph_atlas_g() 对 n≤7 无向图按同构类完备；逐个过筛 n∈[4,7] ∩ 连通 ∩ 无桥（逐边删边验连通）后：n=4 有 3 个、n=5 有 11 个、n=6 有 60 个、n=7 有 502 个，合计 576 个。这与日志首行 'candidate connected bridgeless graphs (n=4..7): 576' 和四条 PROGRESS 的 (checked) 完全一致；每个数都是程序现场筛出来的，不是抄来的。

穷尽的判据（为什么不漏）：
- 图层（零剪枝）：枚举不做任何对称性破除或抽样，图册里每个 n∈[4,7] 的连通无桥同构类都跑。命题中涉及的 (c),(a),(b) 都是同构不变性质，因此按同构类逐一判定与按全部标号图判定等价，不漏任何一张图。
- 判定层（(a) 的搜索空间完备）：DFS 在每个未覆盖顶点上选一个「含它的三角形 + 该三角形的循环定向」，并要求公共边方向相容。任一全局三角定向都对应一个相容的逐点选择（每顶点取它所属的那个有向 3-圈）；反之任一相容的逐点选择拼出所有被覆盖边的方向、每个顶点都落在一个有向 3-圈里，即一个全局三角定向。故 DFS 穷尽该空间时「无解」⇔ (a) 为假。
- 剪枝与截断为什么不丢解：唯一的提前退出「某顶点不在任何三角形 ⇒ a=b=false」是逻辑等价（有向 3-圈必落在三角形上），只会正确排除 c-假图，不会漏 c-真图。node_budget=30000 与 max_solutions=30 只可能导致截断：截断而零解一律记 a_status='undetermined_budget'；max_solutions 只在已有 ≥30 个解后才触发（此时 (a) 已由见证确证）；(b) 的强连通补全是随机启发式，失败也记 'undetermined…' 不记 no。于是这三处只可能让结论变成 inconclusive，绝不会把「c 真而 a 假」的反例漏读成 supports。
- 边界处理：n 的上下界 4 与 7 都是闭区间取到（n=4 的 3 张与 n=7 的 502 张全部在图册内）；图册对 n≤7 完备，这正是上界 7 的依据，命题只到 7 ⇒ 没有边界外推。n=3 与 n≥8 不在命题范围，不外推。
- undetermined=0 的读法：T2 表逐 n 与全表汇总里 undetermined 一栏为 0，即没有任何图的 a_status 或 b_status 以 'undetermined' 开头——没有任何图因预算截断或强连通补全失败而悬置。ce_a 与 ce_b 均为空：全部 576 张图上 c 真 ⇔ a 真 ⇔ b 真，反向（c 假 ⇒ a,b 假）由有向 3-圈必落在三角形上直接成立。故该命题在 4≤n≤7 的全部 576 个连通无桥简单图上得证（穷举）。

## 运行环境

Python 3.11.4；exit_code=0；runtime=1.391s

作者：E
