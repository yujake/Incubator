# exp:000010 的数值实验读数（作者：E）

- 命题：设 G 是 4≤n≤7 的简单无向图；若 G 的每个顶点都属于 G 的某个 4-圈（T4），则 G 存在一个定向 D 使其每个顶点都属于 D 的某个有向 4-圈（W4）。
- 命题键：4cycle-t4-implies-w4-n7
- 程序：code/exp/exp-000008.py（sha256 6e9b844713141654ae924ae47ff8dfdb0a6c3ee899cef3e42b448f776ba60934）
- 搜索空间：{"algorithm": "enumerate all 4-cycles; per-vertex candidate cyclic orientations; complete backtracking over candidate assignments with witness validation", "space": "all simple graphs on 4<=n<=7 from networkx.graph_atlas_g (complete for n<=7): 11+34+156+1044 = 1245 graphs"}
- 结论：refutes（档位 cross_check）
- 读数落点：out/experiments/000010/exhaustion.md

## 程序设计思路

遍历 networkx.graph_atlas_g() 中 4≤n≤7 的全部简单图（该图册对 n≤7 完备，1245 个）。对每个图：枚举所有 4-圈（按顶点四元组寻找无弦要求的任意 4-圈路径），(T4) 逐顶点判定是否存在含它的 4-圈；(W4) 用完备回溯：每个顶点选取其所属某个 4-圈的循环定向作为候选，回溯检查定向一致性（同一对边不相容则回溯），找到一个一致赋值即 W4 成立；穷尽所有候选赋值都不一致则 W4 不成立。找到 W4 见证时用 witness_is_valid 复核（每条弧一致、每个顶点确有有向 4-圈）。另对 T4 成立且 W4 不成立的图逐个记录为反例并输出最小者。

## 穷举论证

搜索空间为 n=4..7 的全部简单无向图（graph_atlas_g 完备），按 n 逐个全数处理，不抽样、不剪除同构类以外的任何对象；W4 判定的剪枝仅为「同一条边被赋两个相反方向 ⇒ 该候选分支无解」，不影响完备性（任何合理定向必与某候选集合相容）。边界：n<4 无 4-圈（平凡 T4 假），不计入；n=7 是穷举上界，n≥8 只有随机采样（另报、不计入穷举）。

## 运行环境

Python 3.11.4；exit_code=0；runtime=2.579s

作者：E
