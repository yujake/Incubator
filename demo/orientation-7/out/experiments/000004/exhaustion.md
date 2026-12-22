# exp:000004 的数值实验读数（作者：E）

- 命题：设 G 是 n≤10 顶点的简单连通无桥 k-正则图，2≤k≤n−1，nk 为偶数，且 2k>n；则存在 G 的一个定向，使得每个顶点都属于某个有向 3-圈。
- 命题键：E-global-triangle-orientation-k-gt-n-half-n-le-10
- 程序：code/exp/exp-000004.py（sha256 2c23b44cc6dc8c3a07af450968e0a1a6885d14e31849eb225e964740146b4e32）
- 搜索空间：{"algorithm": "backtracking generator with N(0)={1..d}, d=min(k,n-1-k), complement when d<k; individualization-refinement canonical-certificate dedupe; complete MRV witness-choice backtracking; brute force over 2^m orientations when m<=16", "n_max": 10, "space": "{(n,k): 3<=n<=10, 2<=k<=n-1, nk even, 2k>n} x all isomorphism classes of simple connected bridgeless k-regular graphs"}
- 结论：supports（档位 proof）
- 读数落点：out/experiments/000004/exhaustion.md

## 程序设计思路

程序设计思路：判定 2k>n 的每个简单连通无桥 k-正则图是否有全局三角定向。(1) 生成：对每个 (n,k) 取 d=min(k,n-1-k)，先回溯枚举 [0..n-1] 上全部 d-正则带标号图且固定 N(0)={1..d}：按顶点编号从小到大给每个顶点选 deg(v) 个编号更大的未满度邻点，剪枝只保留『剩余活跃顶点度数 <= 活跃数-1、度数和为偶、度数和 <= c(c-1)』的状态。k-正则图与 (n-1-k)-正则图在取补下是双射，故 d<k 时对枚举结果取补即得全部 k-正则图。(2) 去重：对生成图算个体化-细化（individualization-refinement）典范证书，按同构不变的规则选要个体化的颜色类（(size, colour) 最小者），取全部叶子证书的字典序最小值；同构 <=> 证书相等，故每个同构类恰好留一个代表。(3) 过滤：连通（位掩码 BFS）、无桥（逐条边删去后看是否仍连通）。(4) 判定：v 被覆盖 <=> 存在有序对 (a,b)，a,b in N(v)，ab in E，且弧 v->a, a->b, b->v 都在定向里；把『给每个顶点选一个见证对』当 CSP，用 MRV 加前向检查回溯，冲突=同一弧被要求两个方向。一致的见证集可任意补全成定向，故判定完备；m=|E|<=16 的图另用 2^m 穷举全定向交叉验证。

## 穷举论证

穷举论证：搜索空间 = 所有 (n,k) 满足 3<=n<=10、2<=k<=n-1、nk 偶数且 2k>n，以及每个 (n,k) 的全部同构类。完备性依据：(a) 固定 N(0)={1..d} 不丢类——任一 d-正则图都可把 0 的邻点重标为 1..d；(b) 取补是 k-正则 <-> (n-1-k)-正则的同构类双射；(c) 典范证书按同构不变规则取最小值，同构 <=> 证书相等，每个类恰好留一个代表。剪枝只删『剩余度数超过可能』与『度数和为奇 / 超过 c(c-1) 上限』的状态，这些状态补不成 d-正则图，故不丢解；无其它剪枝。生成的带标号图个数、同构类数、连通无桥类数逐 (n,k) 印在 PROGRESS 与 REPRO_RESULT 的 scaling 表里（generated / iso_classes / connected_bridgeless）。边界：n 上界是 10；n=10 只枚举 k>n/2 的 k in {6,7,8,9}，n<=9 枚举全部合法 k（其中 k<=n/2 的图只作额外读数，不进本 claim）；k=n-1 时 d=0 退化为 K_n；k=2 时是圈；判定对 m<=16 另有 2^m 全定向穷举交叉验证。

## 运行环境

Python 3.11.4；exit_code=0；runtime=373.078s

作者：E
