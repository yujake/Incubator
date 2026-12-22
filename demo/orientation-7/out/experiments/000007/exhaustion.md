# exp:000007 的数值实验读数（作者：E）

- 命题：对每个 4 ≤ n ≤ 9 与合法 k（2 ≤ k ≤ n−1，nk 为偶数），在全部 n 顶点简单连通无桥 k-正则图（按同构类计）上：G 存在全局三角定向（每个顶点属于某个有向 3-圈）当且仅当 G 的每个顶点都落在某个三角形中；且 k ≤ n/2 时至少存在一个不具备该性质的图，k > n/2 时全部这样的图都具备该性质。
- 命题键：e-gto-exhaustive-n9
- 程序：code/exp/exp-000007.py（sha256 68435982c43bef4acd021b26897972b4f342d3f39e74d8c1e0d2e310cdbfff52）
- 搜索空间：{"space": "n<=9, 2<=k<=n-1, nk even; all labelled k-regular graphs normalised to N(0)={1..k}; isomorphism classes enumerated"}
- 结论：inconclusive（档位 heuristic）
- 读数落点：out/experiments/000007/exhaustion.md

## 程序设计思路



## 穷举论证



## 运行环境

Python 3.11.4；runtime=8.172s

作者：E
