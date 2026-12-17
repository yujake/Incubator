# 取证报告｜《投影度量论》与 11 篇论文

- **对象**：`C:\Users\ysc20\Desktop\投影度量论`（下称 `R`；只读，未修改其任何文件）。
- **取证时点**：以盘上最后修改 **2026-09-21 23:16:17** 的状态为准（当前 2026-12-17，无更晚文件）。
- **交付路径**：`D:\Incubator\temp\pptrework\evidence\projection_case.md`。
- **清点**：3844 个文件 / 32,957,234 字节（11 卷 + 11 篇论文 + analysis/papers）；逐文件 SHA-256 清单 `_projection_sha256.tsv`、清单 `_projection_inventory.tsv`、11 篇 PDF 文本 `_projection_pdftext/`。
- **读法**：程序逐字节读取并哈希全部 3844 文件，另全量扫文本关键词；语义精读 11 篇 `main.tex`/`REVIEW.md`/`SUBMISSION.md`、全部 `*_REFEREE.md`、关键 `*_FIXLOG.md`、`SERIES_VERDICT.md`、`task_board.md`、`BACKFILL_VERDICT.md`、旧稿快照、核心说明与抽样证书代码。未声称对 3844 份逐行做数学复核。

## 结论先行

1. **确证存在实质错误**：包括假定理（与自身引理矛盾）、非良定义的“同构”、证明中被错用 √N 的紧性界、自相矛盾的密度断言与定义、与自身定理矛盾的推论。不是只有排版/风格问题。
2. **不是“完全无人审稿”**：有作者自己组织的六角色自审，后有 11 名**内部 AI 审稿代理**、393 条意见（19 fatal、97 severe）、逐条修复；**未找到外部编辑/人类审稿/投稿决定记录**。准确口径是“**有内部 AI 审稿，无外部独立审稿**”。
3. **审稿—修复流程部分版本化、整体未闭环**：11 份审稿报告都写了 SHA-256；但仅 8/11 的留存快照与报告哈希一致，P1a 无旧稿快照，P2/N2 报告哈希与留存快照不同；主文修过后，7 份仍在使用的支撑文档继续印着已被否定的“同秩 2”，书卷第五卷也仍保留被 P2 修掉的错误证明。
4. **“幻觉叠幻觉”有直接证据，但限于“错误被复述/被当作前提/修复再引错”**：最硬的是 P4→P4N1 的同一条假 rank 断言、自审“Yes, 2 on both sides”的背书，以及书卷第五卷与 P2 共有的错误紧性证明。**没有**原始用户/agent 对话记录，不能证明谁“明知未证仍继续推”或主观编造。

## 1. 工作区是什么，有哪些版本与结论

### 1.1 书

研究对象是“投影形”（在 m 个晶格方向上各走一次的闭链）、主坐标、墙/腔、邻接距离，以及由模仿射 Weyl 群腔图引出的周期图、Cayley 图、谱与随机游走。根 `README.md:3` 仍写“全书分三卷”（旧总纲）；实际交付是 **11 卷、99 章 + 6 附录**（`最终交付说明.md:10-24,453-455`）。2026-09-21 又在书旁生产了 11 篇英文论文（P4 与合并版 P4N1 共存，故论文目录实为 11 个、基础稿十篇）。

### 1.2 论文（终稿：`main.tex` 重算 SHA-256 与 `analysis/evidence/final_sweep_20260921_231005.txt:1-12` 逐项一致）

| ID | 标题（LaTeX 去除换行） | 主结论 | 页 / SHA-256 前 12 |
|---|---|---|---|
| P1a | The distance between two projection shapes: walls, layers, and the type graph | 距离=隔墙数=Σ\|q_ab(C)−q_ab(C′)\|；类型图由 companion 的 type-readout 定理（引理）给出，直径引 AAR | 6 / `1aa31602a1ce` |
| P1b | Explicit distance formulas for projection shapes in low dimension, and the boundary of the bridging decomposition | 低维/特殊距离式；桥接式 m=3 成立、m=4,5,6 有显式反例 | 16 / `353ad1a580fd` |
| P2 | The distance covered by a random walk on the chamber graph: diffusion limit, exact constants, and a tail bound | 主坐标 CLT、泛函 CLT、d_N/√N⇒L 与精确常数、κ_m 尾 | 14 / `4ec2aea4a6dd` |
| P3 | Infinite graphs in which every edge lies in two shortest cycles: constructions, and the four exceptional grids | 1/m+1/k≤1/2 及 (5,3) 有无限 R(m,k)-例；四球面格只有有限例 | 26 / `4630313d48ae` |
| P4 | What determines the identity of a periodic graph? Spectrum, group, and cell | Spec Cl(3;2)=Spec K(6)；谱、群都不决定身份；周期数据识别（部分引 companion） | 11 / `e5cf9e656b54` |
| P4N1 | What determines the identity of a periodic graph? Spectrum, group, cell, and the cospectral pair K(m), S̃_m | 合并 P4+N1；K(m),S̃_m 等谱等度等秩；谱、群、cell 的对照 | 14 / `924c5fe14e6c` |
| P5 | What survives of distance after the quotient? Stable norms and closed-walk densities of periodic graphs | 稳定范数存在、精确性判据、闭走密度迹公式（计数定理引 companion） | 7 / `8c5c431b46f7` |
| P6 | The quotient group Z^m/⟨a1⟩ and flat tori: an embedding criterion | Q_{m,a} 为有限生成无限群；无闭像嵌入环面，但有到 T¹ 的稠密单射；对偶侧为 μ_a×T^{m−1} | 10 / `bb840565e6bf` |
| P7 | Permutation matrices as a port for principal coordinates: an exact description of the coordinate set and its convex hull | C(w)=C(W(w)^T)；完备刻画/生成元；conv C_m 为 permutohedron 仿射像 | 10 / `02d34f0bdacd` |
| N1 | Cospectral periodic graphs: the spectrum does not determine the graph | K(m) 与 S̃_m 对 m=4,5 等谱、同度、同秩而围长不同 | 8 / `31c935b00fe2` |
| N2 | Two Cayley graphs with one name: bipartiteness and odd girth of Cl(m;a) | 周期图与有限商图二分性、奇围长不同；差异恰在 a 奇 | 10 / `bb1e439347ef` |

版本层级：`research_papers/` 是论文工作区；`analysis/style/snapshots/` 存改前/改中快照（p1a 无 `.pre.tex`；p1b 另有 pre2；p2、n2 的快照并非审稿报告所审版本）；各卷 `archive_v1/v2` 是书旧稿。11 篇终稿作者均署 Jiaqi Yu，日期 2026-09-21，无第二作者/审稿人署名。**8 篇 SUBMISSION 明写 `Target: **arXiv preprint**`；P1b/P2/P7 无 Target 行；全部未见投稿编号、编辑或录用记录。**

## 2. 可证实的实质错误（逐条）

> 旧稿引文位于 `analysis/style/snapshots/` 或审稿报告所引；标“已改”的不再把旧句算作终稿结论。终稿 PDF 不主张仍含已修掉的旧句。

### E1｜P4/P4N1：假 rank 断言（自引自身引理却取错参数）及假推论、错误零点见证

- 原文（旧稿，`snapshots/p4_identity_of_periodic_graphs.pre.tex:432`）：“**Both have periodic rank $2$, by Lemma~\\ref{lem:ranks}.**” 同一文件 439 行的引理却是：“**$\\Cl(m;a)$ has periodic rank $m-1$ for every $a$, and $K(m)$ has periodic rank $m-1$.**” 取 m=3（Cl(3;2)）得 2，取 m=6（K(6)）得 **5**。该假句还出现在摘要 44 行与定理 133 行。
- **为什么不是孤立笔误**：旧稿 435–436 行明说该事实“**is what makes the pair a counterexample inside one "rank class"**”。假前提被当作旗舰反例“同秩类”卖点。合并版 `snapshots/p4n1_cospectral_identity.pre.tex:134,593` 又原样重复（m=6 得 5，仍写 2）。
- 紧接的推论另有假句（旧稿 548–553）：“not one $\\mathrm{Cl}(m;a)$ from another with the same $m$ and the same parity of $am$”。审稿人给出反例：$\\lambda_{\\min}\\Cl(3;1)=-3$，而 $\\lambda_{\\min}\\Cl(3;3)=-6\\cos20^\\circ\\approx-5.6382$，两者 m=3、am 均奇。零点见证“the $(m-2)$-th roots of unity different from 1”也数量、和均错（`p4...REFEREE.md:14-21,30-33`）。
- **审稿/自审来源**：`p4_identity_of_periodic_graphs_REFEREE.md:14-21,30-33` 列 4 条 fatal，并说该 rank 句“contradicts the paper's own Lemma … poisons the framing”。但 P4 自审 `REVIEW.md:81-83` 反而写：“**Yes, `2` on both sides (Lemma 3.5), which is what makes it a counterexample within one rank class**”；同文件 172–174 行后来承认“**The rank clause was false … periodic ranks 2 and 5**”。P4N1 `REVIEW.md:139` 自称“**No invalid proof step was found; no two statements contradict each other.**”，其 192–196 行又记“false rank clause”“false `cor:shape`”。这是同一自审记录的前后矛盾。
- **终稿与残留**：当前 `p4.../main.tex:120-121,452-455` 已改为 ranks 2 与 5；`p4n1.../main.tex:154,612` 已改。**但 7 个当前支撑文件未同步，仍写同秩 2**：`p4/SUBMISSION.md:43`、`p4/EVIDENCE.md:10`、`p4/REVIEW.md:81`；`p4n1/SUBMISSION.md:38`、`p4n1/NOTES.md:45`、`p4n1/EVIDENCE.md:42`、`p4n1/LIT.md:73`。其中 `p4/EVIDENCE.md:10` 还把它标成“proved here … Lemma 3.5 the ranks”。这不是归档，是论文当前目录的活文件。

### E2｜P2 与书卷第五卷：紧性证明差 √N；论文已修，书卷仍保留；修复后的 KC 引用仍有疑点

- **书卷当前正文** `第五卷_随机游走与距离分布/第1章_代数结构与主坐标CLT.md:244-247`：
  “紧致性:命题 1.1(3) 给逐路径确定性界:对 s < t, |C_{⌊Nt⌋} − C_{⌊Ns⌋}| ≤ 2√2(⌊Nt⌋−⌊Ns⌋)(三角不等式),故 |Y_N(t) − Y_N(s)| ≤ 2√2(|t−s| + 1/N); … 族逐点有界、等度连续(界与 N 无关),Arzelà–Ascoli ⟹ C([0,1];H) 中相对紧。”
- **为什么错**：跨约 $N|t-s|$ 步、每步至多 $2\\sqrt2$，$|C_{\\lfloor Nt\\rfloor}-C_{\\lfloor Ns\\rfloor}|/\\sqrt N$ 的逐路径上界应是 $2\\sqrt2(\\sqrt N|t-s|+O(N^{-1/2}))$，随 N 发散，不是常数；$|Y_N|\\le2\\sqrt2(1+1/N)$ 也随之假。故“一致有界/等度连续”与 Arzelà–Ascoli 均不成立。同章 25 行却写“**全程无黑箱:唯一的外部标准定理是鞅 CLT**”。
- **审稿来源与论文旧稿**：`p2_random_walk_chamber_REFEREE.md:7,25` 把它列 fatal：旧句“$|Y_N(t)-Y_N(s)|\\le2\\sqrt2(|t-s|+1/N)$ pathwise” “false by a factor √N” “not yet submittable”；`p2.../REVIEW.md:162-165` 承认“false by √N … Arzelà–Ascoli failed”。而该自审 139 行原写“**Zero unresolved comments.**” 47–51 行还称 squeeze 两半已证。
- **修复与未闭环**：P2 当前 `main.tex:387-403` 已改为二阶矩路线；定理标注 `[Companion5]`（366 行）。**书卷第五卷现行正文仍是被否定的原证明**（现行正文与勘误未见提及 Kolmogorov/Chentsov 或记录此修正）；P2 的修复没有回流到它的“source”。这是最清楚的“同一错误同时写在书与论文、论文修了书没修”。
- **独立追加疑点（不是盘上既有裁定）**：P2 当前 396–397 行称 $\\E|Y_N(t)-Y_N(s)|^2\\le16|t-s|$ 是 “the moment condition of Kolmogorov–Chentsov criterion”。标准 KC/紧性判据要求 $\\E|X_t-X_s|^p\\le C|t-s|^{1+\\beta}$ 且 $\\beta>0$（典型 $p>2$）；此处 $p=2$、指数 $1+\\beta=1$（$\\beta=0$），不满足该条件。正文其余处未见可补齐的四阶/指数矩或 Azuma 论证。**若专家复核成立，则这层“修复”仍不充分**；列为待裁定疑点而非既证错误。候选补给是 Doob 极大不等式或 Azuma 的指数集中。

### E3｜P6：声称“同构”的映射根本不下沉到商群，证明断言了假等式

- 旧稿 `snapshots/p6_quotient_lattice_torus.pre.tex:129-143` 定义 `φ([x]):=(x_1,…,x_{m−1}, x_1+…+x_m)` 并称 “**is an isomorphism**”；证明写 “**If x'=x+ta1 then x'_i=x_i for i<m**”。取 t=1，$x'=x+a\\mathbf1$ 时前 m−1 个坐标改变 $a$，若 a≥1 立即矛盾；故 φ 不是 $Q_{m,a}$ 上的函数。审稿人连“fatal”都没抓到这一条（只提第二分量少 mod a），是内容轨道后来查出。
- **自审/修复来源**：`p6.../REVIEW.md:173` 自审“Overall: acceptable”，`p6...REFEREE.md:7` 却称“not submittable as written”；`p6.../REVIEW.md:207-211` 记“**The displayed isomorphism was not a map** … the printed ‘well-defined’ step asserted the false equality `x'_i = x_i`”，改为 ψ([x])=(x_1−x_m,…,x_{m−1}−x_m, x_m mod a)，现 `main.tex:132-160`。同次还修：对偶环面把不可数集合的“order/cardinality”写成体积 $a(2π)^{m−1}$。
- **要点**：这是“形式证明/ALL CHECKS PASS 之外还有内容级漏洞”的典型；旧稿还把它当 section 主命题。

### E4｜N1：同一篇里“态密度可能区分”与“态密度全一致、所有不变量都无用”并存；无任何证明

- 旧稿 `snapshots/n1_spectrum_not_identity.pre.tex:137-139`（`rem:why`）：“**We do not claim that no spectral invariant can: finer data, such as the spectral measure or the density of states, may well distinguish the pair, and the computations of Section~\\ref{sec:number} do not settle that question.**”
- 同文件 533–535 行（Discussion）却写：“**The degree, the periodic rank, the two spectral endpoints, bipartiteness and the density of states all agree for the pair, so any of them is useless for identification.**” 这是直接自相矛盾；后一句在正文与证书中无证明。任务看板 `task_board.md:2134` 自述：“**前者无任何证明（证书也不含）**”，随后收窄。
- **审稿来源**：`n1...REFEREE.md` 指出摘要结尾“Consequently no spectral invariant can decide the identity”超过 remark 允许范围（finding B5）；`n1.../REVIEW.md:136,180` 仍称“No fatal issue”“Overall: acceptable”，226 行把该点列为“Open”。终稿 `main.tex:513-516` 已改为“whether finer spectral data, such as the density of states, also agree is left open in Remark”。

### E5｜P7：同一篇 Φ 两个定义；凸包顶点证明用错排列泛函

- 旧稿 `snapshots/p7_permutation_ports.pre.tex:46` 写 `Φ=1−2L`，60 行又写 $\\operatorname{conv}\\Cm=\\Phi(\\Bm)=(m+1)\\mathbf1-2\\Perm$；101 行定义 `Φ(M):=\mathbf1-2L(M)`，102 行却把 $\mathcal C(M)=(m+1−2Σ_i(M))$。二者相差 $(m)\\mathbf1$，不能同时与 $C(w)=\\Phi(W(w)^T)$ 及 $\\mathcal C=\\Phi$ 成立。`analysis/book_backfill/BACKFILL_VERDICT.md:55-56` 确认“**属定义行漏 $(m+1)$**”，当前 `main.tex:96` 改为 $(m+1)\\mathbf1-2L(M)$。
- 旧稿 495 行证顶点时取 $f(x)=\\sum_i\\pi^{-1}(i)x_i$ 并在 $x=\\pi$ 取最大；`BACKFILL_VERDICT.md:57-59` 给出 m=3、π=(2,3,1)：$f(\\pi)=11<f(\\pi^{-1})=14$。结论对、证明错；当前 `main.tex:503` 改为 $\\sum_i\\pi(i)x_i$。
- **时序**：P7 已通过风格审稿（自审 `REVIEW.md:135` “Zero unresolved comments”，审稿人 fatal 0），上述两处是 **“gap list empty”之后**的回填轮 22:35 登记、22:45 才修（`task_board.md:2208-2218`；`BACKFILL_VERDICT.md:112-144`）。

### E6｜P3：推论末句与自己的定理 `thm:rigid` 矛盾，且是闭环声明之后才发现

- 旧稿 `snapshots/p3_R_examples.pre.tex:1621-1624` 的 `cor:35examples` 末句：“**among the five spherical grids, $(3,5)$ is the only one for which the excluded example is not unique.**”
- 自己 `main.tex:137-143` 的 `thm:rigid` 已写：R(4,3)-例为 K₅ **或** 八面体，R(3,4)-例为 K₃,₃ **或** 立方体（各有两例）。`BACKFILL_VERDICT.md:112-120` 据此判假（并指第七卷第 14 章同表），22:45 修；现 `main.tex:1684-1689` 改为“唯一恰在 (3,3)，其余三个各多于一个”。**这是作者自己的修正稿在闭环声明后被后续审计打回的直接证据。**

### E7｜P5：主定理“下确界只在极限取到”被本文定理直接否证；计数主定理只有“formal part”，核心依赖未发表 companion

- 旧稿 `snapshots/p5_stable_norm_counting.pre.tex:94-96`：“$\\lVert v\\rVert_s=\\inf_{k\\ge1}\\dist(x,x+kv)/k$, **the infimum being attained in the limit only.**” 审稿人 `p5...REFEREE.md:14-16` 指出与同文件 Theorem 2.2(i) 的 $\\dist_K(0,v)=\\sum|v_i|=\\lVert v\\rVert_s$（k=1 就取到）矛盾，因而是 fatal；终稿删去该从句。
- 同一文的中心计数定理 `thm:counting`（`main.tex:136-158`）在 169–171 行明确“**quoted from the companion volumes**”；其证明标题是 “Proof of Theorem … **formal part**”（362 行），唯一核心文献是 438–444 行无作者、无年份、仅“(in preparation)”的 `\\bibitem{Companion}`。审稿人 `p5...REFEREE.md:10-12` 原话： “**a reader cannot check Theorem 1.4 from this paper**”。这是“未证/不可独立复核”的明确记录，不等同于假定理。

### E8｜P1a：标题定理“type graph”旧稿没有证明；扰动存在被 bare assertion；自审仍 acceptable

- `p1a...REFEREE.md:7,13`：“**Theorem 1.2 is never established** … a reader cannot tell whether the paper proves its own Theorem 1.2 or quotes it”；“Proof of Theorem 1.2 is never given”。另“provided the segment is perturbed…”也缺存在性论证（F2）。自审 `p1a.../REVIEW.md:119` 仍写“**Overall: acceptable.**”（虽在 115 行记了未从零证明的 B3）。
- 修复不是补证，而是**诚实降级**：现 `main.tex:42,98` 写“through the type-readout theorem quoted from the companion volumes”“**Granting the type-readout theorem quoted in Section…**”；直径也标 quoted from AAR。故终稿是显式条件定理，前提未被独立审稿。

### E9｜P1b：“最小实例”按印出的有理式为假；公式用精确有理数、代码却用整除 `//`

- 旧句（`SERIES_VERDICT.md:125-130` 逐字引用）：“**the smallest instance is `m = 3`, `v = (2,−2,0)`: the right-hand side is `8/3` while `d = 3`**”。结论：“**the example is real, the word "smallest" is not.**” 同一文件 131–133：m=3 的 `v=(0,−1,1)`（|v|₁=2）已失败，右端 4/3、d=1，故被删句按字面假（任务看板 2144–2149 记同）。
- 根因：论文印的是精确式 `(1/m)Σ|v_i−v_j|`（398–399 行，v=(2,−2,0) 给 8/3），证书 `code/bridge_core.py:356-358` 却是 `sum(...) // m`。两者只在声明域 v∈L 上同为 0；域外不同（`SERIES_VERDICT.md:179-191`）。终稿删“smallest”，并在 764–768 行加约定说明/新证书。

### E10｜N2：错误理由“a·1 is primitive”、a=2 时“cover”假、摘要与正文“恰在 m 偶 a 奇”矛盾

- `n2...REFEREE.md:7,11-14`：旧文“Since $a\\one$ is primitive, $Q_{m,a}\\cong\\Z^{m-1}\\oplus\\Z_a$”对一切 a≥2 假（(a,…,a) content=a）；显式同构 `[x]↦(x_1,…,x_{m−1},Σx_i)` 不下沉；“π is in fact a covering map”在 a=2 假（F 是 m-正则、P 是 2m-正则）；摘要“differ exactly when m is even and a is odd”与自身 Remark（a 奇时对所有 m≥2 都不同）矛盾。
- 终稿 `main.tex:132-160,365,648-649` 改为 Smith 标准形与 ψ、a≥3 才 covering、“exactly when a is odd”；`n2.../REVIEW.md:252-265` 记录修复；`task_board.md:2147` 又发现“摘要已改、正文仍旧”的残留，后补。此例还显示“修一层、漏一层”。

### 其他已确认（不展开）

P4 的 `cor:shape` 假、零点见证错（E1）；P4N1 继承同一对错（E1）；P2 的 `Var(D_ab)` 中间式漏因子 2、`lem:varconst` “attained exactly at g∥c”假（`SERIES_VERDICT.md:193-212`）；P6 的“基数=体积”错误（E3）；N1 的旧撤回格点仍被印、非闭合 4-cycle 见证与错 6-cycle 次序（`n1.../REVIEW.md:210-222`）；N2 的三角形证明坏 clause（REFEREE F3）；P7 的 tight-facet 数只验到 m≤6、正文声称一切 m（`task_board.md:2160`）；P1b/p3 的“脚本 ALL CHECKS PASS”自述与脚本行为不符（`task_board.md:2225-2229`）。这些多数已在终稿 `main.tex` 修掉，但表明问题不止 E1–E10。

## 3. 审稿/修改流程：谁审、是否独立、是否绑 SHA、是否闭环

1. **书稿期（至 2026-09-18）**：作者/同一代理主笔，加“独立章节审计 subagent”“审计 agent”“Danus 工人”、自写脚本；`task_board.md:87-90,199-217`；`README.md:137-138` 的“Danus … 独立验证”是同工作流内的外部项目/工人，不是人类同行。`逐卷勘误核验_问题报告.md` 的正文列出 A-1…A-6、B-1…B-2、C-1…C-11 共 19 个编号条目（其摘要表却写 A=5、C=9，连一页内的计数也对不上）；A 类正是“勘误称已改、正文未改”，自勘误也会与实际正文脱节。
2. **论文自审**：`00_STANDARD.md:137-160` 门 C 为同一作者/agent 的“六角色自审 A 技术/B 逻辑/C 反方/D 格式/E 手糊/F 外行”，写入每篇 `REVIEW.md`。这些自审普遍给出“Overall acceptable / Zero unresolved comments / accept”；随后全部 11 篇都被找出问题（见上）。
3. **“独立”审稿**：`task_board.md:2074`：“**11 篇各派一名独立审稿代理**，报告落在 `analysis/style/<paper>_REFEREE.md`（每份带被审版本的 sha256）”；`FIX_PROTOCOL.md:5-14` 规定冻结、一次编辑、逐条复核、可拒稿。实际是**内部 AI 代理**：`P4N1 REVIEW.md:7-10` 自述两名 fresh readers、两轮角色 A–C–E 与 C–D–F；`SERIES_VERDICT.md:9-12` 说“one independent referee per paper … every finding re-verified here before adoption”。**未找到 V/H 命名角色**；角色命名是 A–F 与“审稿代理/审计 agent”；用户/作者始终同一，所有采纳/驳回由主代理“我”裁定。11 份报告 mtime 17:42–17:48，流程延续至 23:16 完成审稿到修补。
4. **审稿规模与可靠性**：`SERIES_VERDICT.md:16-29` 汇总 393 条（19 fatal、97 severe）；82–92 行列 **5 条经复核为假的审稿意见**（P4N1 2×2 Floquet、N1 6-圈次序、P3 圆盘计数、P3 “4-cycle”、P5 `\\dist`）。所以 AI 审稿既有真发现，也有假阳性；它是内部对抗性检查，不是外部裁决。
5. **SHA 绑定**：11/11 报告首部都有 `Hash of main.tex reviewed`；我们与快照比对：**8/11** 精确匹配（n1,p1b,p3,p4,p4n1,p5,p6,p7）；**P1a 无旧快照**（`task_board.md:2162-2165` 自认）；**P2** 报告 `9A079657…`（904 行）vs 留存 `pre.tex 0C1AE905…`（915 行），`p2..._FIXLOG.md:3-6,12` 自认报告哈希是“before parent's pre-pass”；**N2** 报告 `AE62EA0C…`（709 行）vs 留存 `pre.tex 58F5D906…`（改后）。终稿哈希则在 `REVIEW.md` 的 style 小节与 `final_sweep_20260921_231005.txt` 记录，实测磁盘一致。结论：**形式上有 SHA，可复现的版本绑定只有 8/11；3/11 存在旧审稿版本未留档/已漂移。**
6. **是否闭环**：工程门是绿的（23:10 sweep：11 篇 0 warning、证书 ALL CHECKS PASS；终稿哈希与磁盘一致）。但过程/记录未闭环：
   - `SERIES_VERDICT.md:312-313`（文件 mtime 21:42）称“**the gap list is empty: nothing recorded as outstanding … remains open**”；随后 `task_board.md:2177-2218` 回填轮又发现并修 P7 两处、P3 一处；`task_board.md:2225-2245` 又修 P1b 脚本自述、P3 脚本判证。
   - P4 假 rank 已在正文修正，**7 份当前支撑文档仍写同秩 2**（E1）；P4/P4N1 自审与新结论互斥但未全改写；N1 `REVIEW.md:226` 仍列“Open: density-of-states”，而任务看板 2134 与终稿已修。
   - 书卷第五卷保留 P2 已否定的证明（E2）。
   - 无外部编辑/审稿人/决定信；全部为 arXiv preprint 定位。故**不能称“经独立同行评审并闭环”**。

## 4. “幻觉叠幻觉”的证据边界

**确证（能逐字对上）：**

- **P4→P4N1 的复制**：同一假 rank 句、“同一 rank class”框架、假 `cor:shape` 在两篇论文的旧稿均出现；`task_board.md:2087-2090` 明说“P4 与 P4N1 共有三处内容级缺陷”“假 rank 句 + 假推论”；`2107` 明说“两篇同步”。这是“错误结论进入合并论文、被当作已证前提”的直接记录。
- **自审反向背书**：P4 `REVIEW.md:81-83` 用同一引理“确认”假 rank；P4N1 `REVIEW.md:139` 说“no invalid proof step … no contradictions”。随后 style pass 判为 false（172–181；192–195）。这不是“后来者独立证实”，而是检查层复述了同一错误。
- **书→论文的同一错误**：书第五卷第 1 章与 P2 旧稿印着同一错误紧性界（同一公式、同一路径界+Arzelà–Ascoli 论证）；P2 定理标注 `[Companion5]`。可以确证“共同错误/未回流”，但盘上无一份“我抄了书”的对话，**复制方向是强推断，不是有签名的操作记录**。
- **修补层再生产错误**：`task_board.md:2160`：“审计替我抓出并已修好的三处（都是我自己的笔误）：① P3 中我给 $r\\nsim v$ 写的理由是假的（把距离三的端口当成 $N^2(v)$）”；N2 摘要改而正文未改（2147）；P1b 先称“待证、要证实”，搜索却反而否证“smallest”（2142–2149）；P3/P7 在“gap list empty”后才被回填/审计抓到（2208–2218）。
- **“写成已证”的文本形态**：P4 旧稿把假 rank 写成 “by Lemma 3.5”；P6 旧稿把不良定义映射写成 “is an isomorphism” 且证明断言 `x'_i=x_i`；P7 旧稿把配错排列的泛函写成顶点最大；P2 旧稿把错界写成 pathwise、并据此引用 Arzelà–Ascoli；N1 把无证明的“态密度一致”写成结论。这些都是**把未经成立/未写出的步骤包装成已证**的直接物证。

**不能确证（不要写进 PPT 事实）：**

- “用户/agent 明知前一条未证仍继续推”“故意编造”：没有原始对话、没有模型内心记录，只有第一人称过程日志；`task_board.md` 的“我”是自我报告。
- “论文完全没人审”：盘上有 393 条 AI 审稿意见和修复记录；应改为“**无外部独立审稿；只有作者自审 + 内部 AI 审稿代理**”。
- “19 fatal=19 个假定理”：fatal 含“不可解析/不可恢复”，并不全是数学假命题。上列 E1–E10 是逐条核过的样本。

## 5. 适合 PPT 的 6 条短素材（均给位置）

1. **自审 vs 对抗审**：`research_papers/p2_random_walk_chamber/REVIEW.md:139` “**Zero unresolved comments.**” ↔ `analysis/style/p2_random_walk_chamber_REFEREE.md:7` “not yet submittable … steps that are false or unparseable”。配套数字：11 篇 / 393 findings / 19 fatal / 97 severe（`SERIES_VERDICT.md:16-29`）。
2. **自审复述假引理**：`research_papers/p4_identity_of_periodic_graphs/REVIEW.md:81-83` “**Yes, `2` on both sides (Lemma 3.5)** … counterexample within one rank class” ↔ 旧稿 `snapshots/p4_identity_of_periodic_graphs.pre.tex:432` “Both have periodic rank 2, by Lemma…” 与原引理 `:439` “rank $m-1$”；**7 份当前支撑文档仍留着假句**（E1 列表）。`REVIEW.md:139` of P4N1 的 “No invalid proof step …” 可与 `:192-195` 的 “false rank clause” 同屏。
3. **同篇互斥（未证断言）**：`snapshots/n1_spectrum_not_identity.pre.tex:137-139` “density of states **may well distinguish** … **do not settle**” ↔ `:533-535` “the density of states **all agree** … **any of them is useless**”。来源追记 `task_board.md:2134`：“前者无任何证明（证书也不含）”。
4. **“证明”即假等式**：`snapshots/p6_quotient_lattice_torus.pre.tex:133,142` “is an isomorphism”“If x'=x+ta1 then x'_i=x_i” ↔ `research_papers/p6_quotient_lattice_torus/REVIEW.md:207` “**The displayed isomorphism was not a map**”。一句话素材：“证明的第一步，就是假的。”
5. **同一错界在书里还活着**：`第五卷.../第1章_代数结构与主坐标CLT.md:244-247` 的 `≤2√2(|t−s|+1/N)`、`Arzelà–Ascoli` ↔ `analysis/style/p2..._REFEREE.md:25` “false by a factor √N”；书 25 行“全程无黑箱”；P2 `REVIEW.md:162-165` 已修，但书未改。
6. **闭环与版本数字**：`SERIES_VERDICT.md:312-313` “the gap list is empty … nothing … remains open” ↔ 之后又修 P7/P3/P1b 三处及脚本自述（`task_board.md:2208-2245`）；**8/11** 报告与留存快照同哈希，**3/11** 无匹配旧稿；**0** 条外部同行评审/编辑记录（全量扫描“同行评审/同行评议/peer review/peer-review”=0；“独立审稿”仅 1 处，指 `task_board.md:2074` 的内部代理）。文内另有“小事也是证据”：根 `README.md:3` 仍写“全书分三卷”，实际 11 卷。

## 6. 未找到 / 查询边界

- **没有原始对话 transcript**：`R` 下无 `.jsonl` 或聊天导出（扩展名统计见 `_projection_scan.py` / `_projection_keyword_scan.json`）；只有 `task_board.md`、`state_map.md`、`analysis/cycle_*` 的自我报告。故第 4 节只能证明文本/记录链，不能证明用户意图。
- **没有外部独立审稿证据**：没有期刊收稿号、编辑/审稿人邮件、决定信或外审报告。`SUBMISSION.md` 只写 arXiv 目标（8 篇）或仅存 submission note（3 篇）；11 篇均署 Jiaqi Yu；全量关键词扫描“同行评审/同行评议/peer review/peer-review”=0，“独立审稿”=1（内部代理）。
- **没有 V/H 命名的审稿角色**：实际是 A–F 六角色自审、每篇一名独立 AI 审稿代理；P4N1 另有 A–C–E / C–D–F 两轮。审计 subagent、Danus 工人、内部“独立验证者”均是同一工作流内部角色。
- **没有确证“完全虚构的外部文献”**：未发现被引外部条目是编造的；曾有一处虚构本地路径 `papers/1503.04706.pdf`（`最终交付说明.md:279-280` 记已改成“不依赖本地 PDF”），以及检索时丢弃的错 DOI 猜测。但多篇的核心定理依赖**无作者/无年份/无 DOI 的未发表 `Companion`**（如 P5 `main.tex:438-444`、P2 `main.tex:907-921`、P4N1 `main.tex:898-904`）；P4N1 `LIT.md:71` 自认 $\Spec\widetilde S_m$ 在外部“NOT FOUND … only quoted from Companion”。这是“不可独立核验的自引/未证前提”，不是伪造别家文献。未联网复核所有 DOI。
- **快照缺口**：P1a 无 `.pre.tex`；P2/N2 的 `.pre.tex` 非报告哈希；无法逐字回放裁判所见的全部原文，相关旧句以审稿报告逐字引文为据。 
- **独立数学复核限制**：E2 结尾的 KC 疑点、P2 修复后的紧性是否另有未印出论证，需概率论专家定稿；本报告不把它冒充盘上已有结论。其余 E1/E3–E10 的判定均能由所引文件/两行算术复算。

*本报告由 `projection-case` 于 2026-12-17 只读取证生成。清单、哈希、关键词汇总同在 `D:\Incubator\temp\pptrework\evidence\`。*
