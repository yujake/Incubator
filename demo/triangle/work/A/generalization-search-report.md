# A 泛化搜索三档清单（三角定向 / 强连通 / k-正则图，阈值 k>n/2）

## 本轮委托与终局
- r-000008 `orientation every vertex in a directed triangle`（topical, openalex）→ outcome=ok，入库 lit:000002
- r-000009 `strongly connected orientation directed triangles`（topical）→ outcome=all_rejected（15 条全判拒）
- r-000010 `regular graph every vertex in a triangle`（topical）→ outcome=ok，入库 lit:000003
- 全表待裁 pending_total=0（94 行候选，0 pending）

## 三档
### 推广（已知结论蕴含/推广本题）
- lit:000000 Counting Graph Orientations with No Directed Triangles（EJC 2025）——D(n,K↻3)=2^{⌊n²/4⌋}（n≥8，唯一极图 K_{⌊n/2⌋,⌈n/2⌉}）；互补方向（避免有向三角的定向计数），给出全局性结论：边数超过 ⌊n²/4⌋ 的图没有 K↻3-free 定向。不是「每顶点落在有向三角中」的等价命题。
- lit:000001 Cyclic Triangle Factors in Regular Tournaments（2019）——正则竞赛图中的循环三角因子（题名层，未读正文）。
- lit:000002 On short cycles in triangle-free oriented graphs（CMJ 2018）——无有向三角形的定向图，δ0 ≥ (1/(4−2α0)+ε)n ⇒ 每个顶点都落在长 4≤l<(4−2α0)εn/(3−2α0)+2 的有向圈里。度阈值型局部圈结论（长 ≥4，不含三角）。

### 类比
- lit:000003 Searching for regular, triangle-distinct graphs（arXiv 2401.10971）——triangle-degree t(v)（含 v 的三角形数）；正则 triangle-distinct 图的存在构造（阶 21–27，VNS）；与 (iii) 同题域，不涉定向。
- lit:000000 —— 「定向 × 有向三角」家族的计数/极值类比。

### 特例
- Robbins 定理（连通无桥 ⟺ 存在强连通定向）：本题 (ii) 去掉「每顶点在有向三角中」后的特例。
- 特例 k=n−1（K_n）：每顶点必在某三角形中（n≥3）；k>n/2 ⇒ 每顶点在某三角形中（若 N(v) 独立则 k−1 ≤ n−1−k ⇒ k ≤ n/2，矛盾）。
- Andrásfai–Erdős–Sós / Dirac / Mantel：δ>2n/5 的非二部图有三角；δ≥n/2 ⇒ Hamilton 圈。

## 检索失败/缺口（如实）
- 本地书架：起手 shelf 0 本全文（rows_total=0）。
- 源探测：openalex/crossref/doaj/europepmc available；fixture 不可用（fixtures/candidates.json 不存在）。
- 三条检索各 1 源 ok、命中 15/15/15，入口挡掉 download_unavailable 2/0/4（有题录无地址）。
- 下载失败：cand 000088 http_403（all_sources_failed）。
- 未找到任何明确陈述「存在每顶点在有向三角中的定向 ⟺ 每顶点在某三角形中」的文献；未找到 Robbins 定理的局部三角加强版；未找到 k>n/2 正则阈值猜想的直接文献。
