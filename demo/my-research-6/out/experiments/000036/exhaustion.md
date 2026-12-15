# exp:000050 的数值实验读数（作者：E）

- 命题：For every labeled k-regular simple graph G on n ≤ 10 vertices with k > n/2, nk even and complement degree d = n−1−k ≤ 2, under the source's normalized construction (order 0<…<n−1; λ({x<y<z})=(z,−x) compared lexicographically; T_v = λ-minimal triangle through v with every tie choice enumerated; edge roles AB/AC/BC; S-edge = shared edge with compatible roles; O-edge = shared edge with one AC side, directed AC-side → AB/BC-side; S-class = connected component of the S-edge graph; in-degree = number of O-edges whose head triangle lies in the class), every S-class of the quotient constraint graph H* has in-degree ≤ 1.
- 命题键：e-indeg2-structural
- 程序：code/exp/exp-000050.py（sha256 99ba746fba76d1b3）
- 搜索空间：{"complement_degree": "d=n-1-k<=2 complete; d=3 (n=10,k=6) prefix only and recorded as partial", "k": "k>n/2, nk even, k<=n-1", "labeled_graph_count_selfcheck": "n=6,d=1 -> 15; n=7,d=2 -> 1140; n=8,d=2 -> 8988; n=9,d=2 -> 80864 (computed independently from cycle-type formula, compared against the program's counters)", "n": "4..10"}
- 结论：refutes（档位 cross_check）
- 读数落点：out/experiments/000050/exhaustion.md

## 程序设计思路

按 d=n-1-k 从小到大逐格枚举：每格用逐行枚举生成补图的全部 d-正则标号图（第 i 行选 i 的后继集合，剩余度用可行性剪枝），对每个图按定义算 T_v（收集全部 λ-最小并列三角形）、标 S/O-边、按 S-边求连通分量得 S-类、统计每个 S-类收到的 O-边条数与类型（AB/BC），并用奇偶 2-SAT 判定 S/O 约束可满足性；出现 max_indeg>=2 的图另跑完备回溯搜索判定主命题（每顶点落在有向三角形上的定向是否存在），两个读数分开记。

## 穷举论证

搜索空间=各格『全部标号 d-正则简单图』的张数（λ 依赖全序，故必须逐个标号图枚举，不按同构化简）。生成器逐行枚举、每图恰出现一次，故覆盖完整；穷尽性用独立公式校验：n=7,d=2 应 1140 张、n=8,d=2 应 8988 张、n=9,d=2 应 80864 张、n=6,d=1 应 15 张。剪枝只在『当前行剩余度无法由剩余顶点满足』时裁掉无解分支，不丢图。边界：k>n/2（否则 T_v 可能不存在，单独记 no_triangle）；自环/平行边在生成器中结构上不可能；n 的上界由枚举成本定（d=3,n=10 约 1.4e7 张超预算，只跑前缀并如实记 partial）。

## 运行环境

Python 3.11.4；exit_code=0；runtime=17.812s

作者：E
