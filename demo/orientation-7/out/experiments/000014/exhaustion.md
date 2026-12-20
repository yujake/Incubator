# exp:000014 的数值实验读数（作者：E）

- 命题：设 G 是 n 顶点连通无桥 k-正则简单图，n∈{6,9,12}，(n,k) 取自 {(6,4),(6,5),(9,6),(9,8),(12,7),(12,8),(12,9),(12,10),(12,11)}（即 k>n/2 的全部可跑对）；则 G 存在弱全三角定向（给每条边定向使每个顶点至少落在一个有向 3-圈中；不要求唯一、不要求三角形顶点不交、不要求 K_3-因子）。
- 命题键：weak-total-tri-orientation-above-half-n6n9n12
- 程序：code/exp/exp-000014.py（sha256 e2739abde08433dca7dc9c54ecd4777a2997cef1d587adbb82c0363de6057d8d）
- 搜索空间：{"algorithm": "2-switch BFS in class space + canonical()); k=2 closed form; complement symmetry kk=min(k,n-1-k)", "space": "n∈{6,9,12} 的 k-正则简单图同构类（k>n/2 的可跑对：6/4,5; 9/6,8; 12/7..11），无抽样"}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000014/exhaustion.md

## 程序设计思路

对每个 (n,k)：用 rtlib.regular_classes（补图对称 kk=min(k,n−1−k)，k≥3 用类空间 2-switch BFS + canonical() 去重）生成全部 k-正则简单图同构类；按 is_connected / is_bridgeless(Tarjan) 筛连通无桥；对每张筛选后的图判定弱全三角定向（精确 DFS，见下）。弱定向判定：边变量 x_e∈{0,1}（e=(u<v)，x_e=1 谓 u→v）；三角形 (a<b<c) 是有向 3-圈 ⟺ x_ab⊕x_ac=1 且 x_bc⊕x_ac=1（GF(2) 两条约束）；选一组覆盖全部顶点的三角形可行 ⟺ 其异或方程组相容（带奇偶并查集 ParityDSU）。故弱定向存在 ⟺ 存在相容的三角形覆盖。DFS 按未覆盖顶点做 MRV 剪枝、逐三角形 union + rollback，节点预算 4000，超预算记 undecided（绝不记 no）；节点预算耗尽 ⇒ 该 (n,k) 的 result 记 inconclusive。同时记录 k≤n/2 各对里有弱定向的类（反例：邻接表），以及 (12,7) 中无 K_3-因子类逐张的弱定向读数与邻接表/witness。

## 穷举论证

搜索空间：对 (n,k) 的 n∈{6,9,12}、k>n/2 且 nk 偶、2≤k≤n−1 —— (6,4),(6,5),(9,6),(9,8),(12,7),(12,8),(12,9),(12,10),(12,11) —— 取 n 顶点 k-正则简单图的**全部同构类**（无抽样）：由 2-switch 在标号实现上连通这一事实，类空间 BFS 从单一循环图种子出发、以 canonical()（1-WL 细化+个体化细化的最小邻接编码，严格同构不变量）去重，不重不漏；补图 k↔n−1−k 是保同构双射，故 kk=min(k,n−1−k) 降维不丢解；k=2 用圈分拆闭式。连通、无桥只是筛选（不是丢解）。每张连通无桥类上弱定向判定是精确 DFS：MRV 选未覆盖顶点 + 奇偶并查集在 GF(2) 上判相容，节点预算 4000 —— 超预算记 undecided（该 (n,k) result 落 inconclusive），不记为无。边界：n=6、9、12 固定；(12,5),(12,6) 本轮未跑（补图即 5-正则 12 点类数过大），在 bound.skipped_pairs 里如实记；k≤n/2 各对只做对照读数（不进入 claim），墙钟上限每对 240 s，超出的类如实记 undecided。

## 运行环境

Python 3.11.4；exit_code=0；runtime=84.125s

作者：E
