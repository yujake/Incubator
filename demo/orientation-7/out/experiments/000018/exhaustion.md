# exp:000018 的数值实验读数（作者：E）

- 命题：设 G 是 n 顶点连通无桥 k-正则简单图，且 (n,k) 取自 {(6,2),(6,3),(6,4),(6,5),(9,2),(9,4),(9,6),(9,8),(12,2),(12,3),(12,7),(12,8),(12,9),(12,10),(12,11),(15,12),(15,14)}；则 G 存在 K_3-因子 当且仅当 G 存在全局三角定向（每顶点恰在一个有向 3-圈中）。
- 命题键：global-tri-orientation-k3factor
- 程序：code/exp/exp-000018.py（sha256 8ee5f3521245e8a1c6a530d6bbe429d8ef2d719aac6113ce8910ede501f6cbc6）
- 搜索空间：{"skipped_pairs": [[12, 4], [12, 5], [12, 6], [15, 10]], "space": "n in {6,9,12,15} 的 17 对 (n,k)；每对枚举全部同构类 k-正则简单图（补图对称 kk=min(k,n-1-k)）"}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000018/exhaustion.md

## 程序设计思路

对每个 (n,k) 用补图对称降到 kk=min(k,n-1-k) 后取补图；k<=2 闭式；k>=3 用 2-switch BFS 从循环图种子出发枚举全部合法 2-switch，canonical() 去重；对每张连通无桥代表图，triangles_list + k3_factor 精确覆盖求 K3-因子，has_global_tri_orientation 把边定向化 CNF 用 DPLL 解。

## 穷举论证

搜索空间 = 所列 (n,k) 的全部 k-正则简单图同构类（由 regular_classes 全枚举，非抽样）。穷尽判据：2-switch 连通定理 + canonical() 是严格同构不变量（最小邻接编码）。剪枝只用补图对称与 k<=2 闭式。边界：n<=15；未跑 (12,4),(12,5),(12,6),(15,10)（补图类数过大、非必需读数）⇒ 不全域，按 cross_check 落档。

## 运行环境

Python 3.11.4；exit_code=0；runtime=70.875s

作者：E
