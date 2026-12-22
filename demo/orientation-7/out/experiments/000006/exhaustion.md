# exp:000006 的数值实验读数（作者：E）

- 命题：设 G 为 4≤n≤7 顶点的简单连通无桥图；则 (W) G 存在全局三角定向（每顶点属于某个有向 3-圈）⟺ G 的每个顶点都属于某个三角形，(S) G 存在强连通全局三角定向 ⟺ G 的每个顶点都属于某个三角形
- 命题键：e-atlas-n7-ws
- 程序：code/exp/exp-000001.py（sha256 0a7566b3bf9e53eeb8141c7db1f6988646866448923cfb7000acd9413683e396）
- 搜索空间：{"boundary_handling": "n=4 and n=7 endpoints are inside the scan (3 and 502 graphs counted in the PROGRESS lines); n<=3 outside the claim, n>=8 outside the completeness range of graph_atlas_g; disconnected or bridged graphs are outside the quantifier, not omissions", "by_n": {"4": 3, "5": 11, "6": 60, "7": 502}, "n_cases": 576, "n_range": [4, 7], "prompt_cutoffs": {"max_solutions": 30, "node_budget": 30000, "strong_tries": 4}, "search_algorithm": "full scan of graph_atlas_g filtered by connectivity and bridgelessness; per graph a per-vertex triangle enumeration (c), then MRV backtracking DFS over cyclic triangle orientations with node_budget=30000, max_solutions=30 (a), then randomized SCC-condensation strong completion with strong_tries=4 and exact verification verify_orientation (b)", "space": "connected bridgeless simple graphs on 4..7 vertices, one representative per isomorphism class (networkx.graph_atlas_g, complete for n<=7)"}
- 结论：supports（档位 proof）
- 读数落点：out/experiments/000006/exhaustion.md

## 程序设计思路

要判定命题（4≤n≤7 的全部简单连通无桥图上的 (W)/(S) 双向等价）。程序分两级搜：(1) 图的空间：取 networkx.graph_atlas_g()（对 n≤7 的无标号简单图完备），按连通性与无桥性（逐条边删除后从 0 号顶点 BFS，若到达顶点数不足 n 即为桥）筛出候选，按 (n, |E|, 图册序号) 排序，共 576 个，逐个处理，不抽样、不商、不做对称性破缺。(2) 单个图：先判 c（每个顶点是否落在某个三角形里——对每个顶点枚举所有含它的三角形；只要存在一个顶点没有任何含它的三角形就 c=false，此时两条左向方向的否定由平凡蕴含直接给出：顶点不在任何三角形里 ⇒ 不可能属于任何有向 3-圈 ⇒ (W)、(S) 都不成立，记 a_status=b_status=no_vertex_no_triangle）；c=true 时，用 MRV（每次挑候选项最少的未覆盖顶点）回溯 DFS 在「三角形圆周定向」的候选集里挑一组彼此边定向不冲突、覆盖全顶点的三角形集 ⇒ (W) 的构造性见证（rec['a']=True）；再对这组见证跑 complete_strong（把当前定向的 SCC 缩点后按 sink/source 补边定向，最多 strong_tries=4 次，每次随机），成功则由 verify_orientation 独立核验（逐顶点查是否落在某个有向 3-圈里 + SCC 个数是否为 1）⇒ (S) 见证（rec['b']=True）。为什么覆盖全域：结论只依赖「图册完备枚举 ＋ 见证构造/核验」，不依赖在定向空间内穷尽搜索；截断出口（undetermined_budget / undetermined_no_strong_witness_in_N_sols）把未定显式记成 undetermined，见 enumeration。

## 穷举论证

① 搜索空间多大、怎么算出：图这一层 = 4≤n≤7 的全部无标号简单图（graph_atlas_g 完备）中连通无桥者 = 576 个（n=4:3，5:11，6:60，7:502；576=3+11+60+502）。这个数由程序现算并打印：日志首行 candidate connected bridgeless graphs (n=4..7): 576，四条 PROGRESS 行（checked 3/11/60/502）逐 n 对账，REPRO_RESULT 的 scaling.by_n 与 T2 的 nn 三处一致。
② 对称性/剪枝：图这一层不再做商 —— graph_atlas_g 每个同构类恰给一个代表，而题设三性质（连通性、无桥性、各顶点的三角形关系与 (W)/(S) 存在性）在顶点重标号下不变，故取代表不丢解；被筛掉的图（不连通或有桥）不属于命题的论域，不是漏项。单图这一层的 MRV 只决定「先展开哪个未覆盖顶点」，是搜索顺序而不是剪枝，不砍掉任何候选；全程序无对称破缺剪枝。
③ 截断会不会漏解（如实写）：程序有三处上限 —— node_budget=30000（每图 DFS 展开结点上限）、max_solutions=30（每图最多保留 30 个覆盖解）、strong_tries=4（每个解最多 4 次随机补全尝试）。前两处触顶时置 state['truncated']=True，处理方式是**显式未定出口**而不是吞掉：若触顶时已有解，则 (W) 见证由构造已成立（截断只限制「再找更多解」，不影响已得见证的正确性），再用这些解求 (S) 见证；若触顶时没有解，a_status 记 'undetermined_budget'；若已有解但 30 个解、每解 4 次尝试都没补出强连通定向，b_status 记 'undetermined_no_strong_witness_in_N_sols'；两者都以 undetermined 前缀计入 undetermined 计数，而**不**计入 counterexample。总判定规则：有 counterexample ⇒ refutes；无 counterexample 但有 undetermined ⇒ inconclusive；两者皆无 ⇒ supports。故截断只会把结论降级为 inconclusive，不可能造出假 supports，也不可能把反例藏掉。
④ 日志读数为何仍支持穷尽：out/exp-logs/exp-000001.log（exit_code=0, runtime 0.86s）给出 undetermined: 0、counterexample c_true_a_false: 0、counterexample c_true_b_false: 0，且 T2 四行 undetermined 全为 0 ⇒ 576 个图上没有一次落在未定出口：每个 c=true 的图都拿到了 (W) 见证与经 verify_orientation 核验的 (S) 见证（c/a/b 的逐 n 计数都是 2/7/36/282），每个 c=false 的图都因存在无三角形的顶点而 a=b=false；REPRO_RESULT 的 counterexamples_c_true_a_false / counterexamples_c_true_b_false / undetermined 三列表均为空。故「全部 576 图判定完毕、无悬置、无反例」这一句由 undetermined=0 与完备图册共同背书，且可由该脚本按同一 sha256 重跑复核。
⑤ 边界处理：n 的下边界 4 与上边界 7 都在扫描内（n=4 的 3 个图与 n=7 的 502 个图都在计数里，PROGRESS 行落在每个 n 结束时）；n≤3 不在命题范围；n≥8 超出 graph_atlas_g 的完备范围（该图册对 n≤7 完备）⇒ 不在本次断言范围。
⑥ 一处如实声明：(W) 的见证由 DFS 内的定向一致性保证（覆盖全顶点、每个被选三角形按圆周定向），程序**没有**把 (W) 见证再送 verify_orientation 独立核验（verify_orientation 只在 (S) 分支调用）。这一处不影响上面的穷尽性结论，但转述「独立核验」时须按程序实际行为写。

## 运行环境

Python 3.11.4；exit_code=0；runtime=0.859s

作者：E
