# exp:000125 的数值实验读数（作者：E）

- 命题：设 n=10、k=6（nk=60 为偶数，n/2<k≤⌈2n/3⌉=7）。则每个 10 个顶点的连通、无桥、6-正则简单图 G 都存在边定向使每个顶点落在某条长度恰为 3 的有向圈上（即 p(G)=3）。
- 命题键：midband-n10-k06
- 程序：code/exp/exp-000125.py（sha256 cb09a956dd531f224f77a1b1cebe52dd94591267def9977ed7754b5689026fe0）
- 搜索空间：{"decision_budget": "exact DFS, node budget 4e6 per graph, deadline per case; undecided is recorded as undecided and never as a decision", "generator": "own vertex-by-vertex enumeration on the complement degree d = n-1-k = 3 (isomorphism-complete), per-level dedup by isomorphism, then complement (k-regular <-> (n-1-k)-regular is a bijection on n vertices)", "k": 6, "n": 10, "size": "21 isomorphism classes; 21 connected; 21 connected and bridgeless", "universe": "connected+bridgeless 6-regular graphs on 10 vertices, one representative per isomorphism class"}
- 结论：supports（档位 cross_check）
- 读数落点：out/experiments/000125/exhaustion.md

## 程序设计思路

程序设计思路。单一自足程序（生成器 + 判定器 + 报告全在这一份文件里，无外部模块）。步骤：(1) 生成 —— 对补图度 d=n-1-k=3 做逐顶点加边枚举：顶点按 0..n-1 引入，引入 i 时确定它在 {0..i-1} 内的邻域；任何 d-正则图都有某个顶点编号次序使这一步足以确定它，故不漏类。每层按同构去重（先用 WL 颜色细化+三角形度数的完全不变式分桶，桶内再用回溯同构判定去重），去重只作用于「图清单」（每个同构类留一个代表），因为 p(G) 在同构下不变，故不丢解。(2) 取补：d-正则图与 (n-1-d)-正则图在 n 个顶点上互补是双射，取补后即得 6-正则图清单。(3) 过滤：对每个图做 BFS 连通性与「逐边删除后重测连通」的无桥判定，得到论域 𝒢(10,6)。(4) 判定：取该图全部三角形，每个三角形有两种循环定向；在「三角形×定向」对上做精确 DFS，要求所选的循环定向三角形族覆盖全部顶点且同一条无向边的方向处处一致；不一致立即回退。有解则输出见证（所选三角形族 + 每顶点一个承载三角形），无解则搜索树穷尽即证书。见证在程序里当场自检：每顶点确实被覆盖、每条被用到的无向边方向唯一、每个所列三角形三边方向确实是循环的；自检不过则抛错并记为 inconclusive（绝不当通过）。

## 穷举论证

穷举论证。搜索空间：10 个顶点 6-正则简单图的同构类全体，经补图双射化为 3-正则简单图的同构类全体（d=3，规模由程序逐层计数并报告：第 1..10 层的候选数与类数都打进 PROGRESS 行，末层类数即论域大小）。这个数怎么算出来的：由上界 C(C(10,2), 3*10/2) 显然不可直接枚举，所以走上面 (1) 的逐顶点构造 + 逐层同构去重，程序把每层类数打印出来，末层 21 就是「3-正则图 on 10 顶点」的同构类数，取补后即 6-正则的类数。为什么不漏：① 逐顶点构造完备（每个 d-正则图都有某个编号次序使其前向邻域被逐层确定）；② 逐层剪枝只用可完成性的必要条件 —— 残留度 ≤ 剩余顶点数、残留度之和 ≤ d×剩余顶点数、残留度之和与 d×剩余顶点数同奇偶；被砍的偏图不可能补成 d-正则图，故不丢类；③ 去重只做同构类合并（同构的偏图可完成性相同），不丢类；④ 取补是双射；⑤ 连通、无桥用精确判定过滤，不是采样。边界处理：k=6 落在中间带内部（5 < 6 ≤ 7），不触端点；k=n-1 等退化档不在本次范围。若论域为空，程序记 universe_empty_vacuous 并如实报空域，不读成支持。判定侧的剪枝说明：搜索里唯一的「剪枝」是边方向一致性检查（必要条件）与「未覆盖顶点的可选定向最少者优先」的变量序（只影响效率、不影响完备性，程序里不改变搜索树的可达集合）。未使用的对称性归约（逐条声明，避免报告与程序对不上）：没有用自同构群（automorphism / iso rejection）、没有用规范形（canonical form）破缺、没有用「只取一个代表后代」的对称性归约；程序里带 iso 字样的构造（函数 is_iso 与 dedupe）只用于第 (1) 步的图清单去重，不作用于定向解空间。

## 运行环境

Python 3.11.4；exit_code=0；runtime=1.203s

作者：E
