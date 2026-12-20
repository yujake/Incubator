# exp:000004 的数值实验读数（作者：E）

- 命题：设 n=9，G 为 9 顶点简单图且 δ(G) ≥ 6；则 G 存在三角形 T 使 δ(G−T) ≥ 4。
- 命题键：good-triangle-lemma-k3
- 程序：code/exp/exp-000004.py（sha256 8f5cfa9e9b935f46d5b456bc5e6e1d424e9eec59ce3733d1d3d5bdece71d20c4）
- 搜索空间：{"algorithm": "gen_classes: all multisets of path/cycle components summing to 9, one labelled representative per class (build_H); per representative: brute force over all C(9,3) triples for triangles, all disjoint triangle pairs, exact-cover backtracking for K_3-factor", "n": 9, "search_bound_note": "no pruning needed: the class list is generated completely; the boundary case n=9 is fixed and all degrees Delta(H)=0,1,2 are included", "space": "all 9-vertex simple graphs G with delta(G) >= 6 up to isomorphism; equivalently complements H with Delta(H) <= 2, i.e. disjoint unions of paths P_s (s>=1) and cycles C_s (s>=3)"}
- 结论：refutes（档位 cross_check）
- 读数落点：out/experiments/000004/exhaustion.md

## 程序设计思路

要解决什么：在 k=3（n=9）上穷举全部 δ(G) ≥ 6 的 9 顶点简单图，逐图判定 P1（存在三角形 T 使 δ(G−T) ≥ 4）、P2（存在不交三角形 T1,T2 使 δ(G−T1−T2) ≥ 2）、P3（G 含 K_3-因子）。按什么结构搜：转补图 H=complement(G)，δ(G) ≥ 6 ⟺ Δ(H) ≤ 2 ⟺ H 是不交并的路径与圈；按同构类枚举 H（9 的分量长度多重集），每类构造一个代表 G；判定枚举全部 C(9,3) 三元组。为什么覆盖全域：Δ≤2 的每个连通分量是路径或圈，同构类由分量长度重数决定 ⇒ 全部同构类无遗漏；P1/P2/P3 都是同构不变量。附带核对：带标号图个数两条独立路线（DP 递推 f(t) 与 Σ 9!/|Aut(H)|）对照，n≤6 上对全部 2^{C(n,2)} 个带标号图暴力计数对照。

## 穷举论证

搜索空间：补图 H 满足 Δ(H) ≤ 2 的全部 9 顶点图按同构分类，同构类 = 9 的这些分量长度的多重集（长度 s≥1 可取路径 P_s；s≥3 还可取圈 C_s）；由程序 gen_classes 穷举全部多重集并数出类数（读 observations.isomorphism_classes_total），不漏：Δ≤2 的生成元只有路径（含孤立点 P_1、单边 P_2）与圈（s≥3），同构图的分量重数相同。剪枝：无（类数很小，全枚举），故不存在剪枝丢解。边界处理：n=9 固定；Δ(H) 的极值（0：H 空图 ⇒ G=K_9；1：匹配类；2：含 P_9、C_9 等）都在类清单里；每类现算 δ(G) 并断言 ≥ 6；带标号计数再用 DP 与 9!/|Aut| 双路核对、n≤6 暴力核对。

## 运行环境

Python 3.11.4；exit_code=0；runtime=0.235s

作者：E
