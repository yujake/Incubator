# exp:000019 的数值实验读数（作者：E）

- 命题：设 G 是 n 顶点连通无桥 k-正则简单图，且 (n,k) 取自 {(6,2),(6,3),(6,4),(6,5),(9,2),(9,4),(9,6),(9,8),(12,2),(12,3),(12,7),(12,8),(12,9),(12,10),(12,11),(15,12),(15,14)}；则 G 存在 K_3-因子 当且仅当 G 存在全局三角定向（每顶点恰在一个有向 3-圈中）。
- 命题键：global-tri-orientation-k3factor
- 程序：code/exp/exp-000019.py（sha256 092e8da031a959165d03445518954c743df44edb93c806a74da51754ddf56f26）
- 搜索空间：{"algorithm": "2-switch BFS by canonical representative, exhaustive over the listed pairs", "space": "17 listed (n,k) pairs; all isomorphism classes of k-regular simple graphs per pair (complement symmetry kk=min(k,n-1-k))"}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000019/exhaustion.md

## 程序设计思路

对命题所列 17 个 (n,k) 对：用补图对称降到 kk=min(k,n-1-k) 后取补图；k<=2 闭式（1-正则=完美匹配；2-正则=长度>=3 圈分拆）；k>=3 用 2-switch BFS 从循环图种子出发枚举全部合法 2-switch，canonical()（1-WL 颜色细化 + 个体化细化最小邻接编码）去重；对每张连通无桥代表图，triangles_list + k3_factor 精确覆盖求 K3-因子，has_global_tri_orientation 把边定向化 CNF 用 DPLL 解；另独立判定 H2 候选图 (12,7) 并打印其邻接表。程序 code/exp/rerun_exp000018_exh.py 是薄包装，载入 driver code/exp/exp-000000.py 并调用 main()，支撑库 code/exp/rtlib.py。

## 穷举论证

搜索空间 = 命题所列 17 个 (n,k) 对的全部 k-正则简单图同构类（由 regular_classes 全枚举，非抽样；类数读数：n=6 各 1-2 类，n=9 各 1-16 类，n=12 各 1-1547 类，n=15 各 1-17 类）。穷尽判据：2-switch BFS 从循环图种子出发遍历全部标号实现（2-switch 连通定理），canonical() 是为严格同构不变量的最小邻接编码，故每同构类恰一个代表、不漏不重。剪枝只用补图对称（保同构类数）与 k<=2 闭式。边界处理：命题的 (n,k) 集合止于 17 对所列（n<=15）；(12,4),(12,5),(12,6),(15,10) 不在命题的集合内，未跑，不影响对该命题的全域穷尽。

## 运行环境

Python 3.11.4；exit_code=0；runtime=70.157s

作者：E
