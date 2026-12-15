# C 的分析报告（proof_chain）

- 产出者：agent-C
- 报告号：000004
- 报告种类：proof_chain
- 稿号：000004（族 c-analysis）

# C 分析报告：论文证明依赖链核查（proof_chain）

## 0. 一句话

主定理 stmt:000368（The​orem 3.5）与 stmt:000204（Theorem 3.4）的依赖链都走到根：000368 = 1 组路径 / 4 跳 / closed，000204 = 3 组路径 / 每组 3 跳 / closed；87 条依赖边 status 全 closed、dangling=0；唯一病态是 **dep:000033 自环（used_by=stmt:000061 / source_stmt_id=000061）**，proof_chain 在 000368 的走查里把它读成 cycle；承重项是 **stmt:000002（19 边）、stmt:000006（19 边）、stmt:000059（15 边）** 三条概念，加引理 **stmt:000165（5 边）→ stmt:000171（3 边）→ stmt:000204（3 边）→ stmt:000368** 这条脊。

派活给的 `stmt:000369` / `stmt:000205` 在台账里是 **concept** 行（filtered common neighborhood graph / triangle decomposition），不是定理；实算目标是按 `statement_full` 与 `out/package/main.tex` 逐款比对定下的 000368 / 000204（见 §1）。

## 1. 目标号对账（读数，不是判断）

| 号 | table.get 读到的 kind / label | 与派活/论文映射 |
|---|---|---|
| 000369 | concept · filtered common neighborhood graph · origin=external_lit · lit:000020 · p.27 | 派活与 main.tex 附录说它是 Theorem 3.5 ✗ |
| 000205 | concept · triangle decomposition · origin=external_lit · lit:000007 · p.1 | 派活与 main.tex 附录说它是 Theorem 3.4 ✗ |
| 000172 | concept · balanced triangle · lit:000006 | ASSET-BASIS 说它是 Lemma 3.3 ✗ |
| 000368 | theorem · 连通无桥 k-正则图的短有向圈参数定理 · grade=pre_theorem | `statement_full` 与 main.tex `thm:main` 的 (i)(ii)(iii) 三款逐款一致 ⇒ Theorem 3.5 真身 |
| 000204 | theorem · 设 G 是 n 个顶点的连通、无桥、k-正则简单图…2k > n…则 p(G) = 3 · pre_theorem | 与 main.tex Theorem 3.4 正体一致（主文并注明该证明未用无桥性）⇒ Theorem 3.4 真身 |

- 000369 / 000205 没有任何依赖边入账：`fs.search(data/dependencies.json, "000369|000205")` → 0 命中；两次 `own.proof_chain` 对它们都回 `target-is-root`（concept 无依赖面）⇒ 「链闭合」是技术上对 concept 行成立，**不能**读成「主定理的链闭合」。
- `table.list(statements, filter kind=lemma)` 回 7 行（000068 / 000069 / 000072 / 000165 / 000167 / 000169 / 000171），**不含 000172**。
- `out/package/main.tex` 第 471–478 行附录表把 Theorem 3.4 / 3.5 与 Lemma 3.2 / 3.3 写成 stmt:000205 / 000369 / 000165 / 000172，并写稿源 `manuscripts/B/b-proof-000086.md`；`out/report/ASSET-BASIS.json` 同。⇒ 成稿与台账的台账号错位，属 G 的写面，本条只报不改。

## 2. 链的条数与走法（代码读数：C.proof_chain，max_depth=6，k=1）

### 2.1 stmt:000368（Theorem 3.5）

- 候选路径：**1 组**（第 1 条证明 · 第 1 组），最短 **4 跳**，reached=True、closed=True、path_shapes_checked=True。
- 直接依赖边（dep 000070–000074）：000059 ← 000070、000002 ← 000071、000006 ← 000072、000204 ← 000073、000064 ← 000074。
- 走查里命中环：`stmt:000061`（依赖 `000033`）→ 报告原文一行「（cycle）：依赖里出现环」。
- 前沿 0 个待接节点（down 搜到根，没有 depth_limit 截断）。

### 2.2 stmt:000204（Theorem 3.4）

- 候选路径：**3 组**（第 1 条证明的第 1、3、4 组），每组 **3 跳**，reached=True、cycle=False、truncated=False。
- 第 1 组 hops（示例，取自 payload）：000059←000049 → 000165←000050 → 000059←000036 → 000006←000051 → 000002←000052 → 000171←000053 → 000059←000045 → 000006←000046 → 000002←000047 → 000165←000048 → 000059←000036。
- leaves：{000002, 000006, 000059, 000165, 000171}（组 3、组 4 另多一跳 000035，dep 000059 / 000065）。
- 直接依赖边（dep 000049–000065）：000059、000165、000006、000002、000171（#p3 / #p4 另加 000035）。

## 3. 断点

1. **悬空（dangling）依赖边 = 0**：`table.count(dependencies, {status: dangling})` → 0；87 条边全部 `status=closed`（table.list 87/87 逐行）。台账口径**没有**「悬空依赖」这一类断点。
2. **唯一真断点 = dep:000033 自环**：`table.get(dependencies, 000033)` → kind=theorem、path_group=1、source_stmt_id=**000061**、used_by=**stmt:000061**、status=closed、label=「手稿依赖段（第 42 行）：记号与约定。本稿沿用三个在册概念：简单图的定向（oriented graph）、有向圈与顶点落在有向圈上（cyclic triangle）、k-正则图…」。这是 000061（T(n,k) 真值表冒烟命题）把自己写成自己的依赖 —— 从 label 看应为 000002 / 000006 / 000059 三条概念，属**登记笔误**，不是数学上的循环论证。
3. **逐边核对 87 条边**（table.list 三次分页输出，去 `#pN` 后缀后比 `used_by` 与 `source_stmt_id`）：形如 used_by == source_stmt_id 的只有 dep:000033 一条。
4. 影响面（带读数）：000061 被 000030（dep 000032）与 000063（dep 000034）引用；000063 → 000064（dep 000009 / 000034 一线）→ 000368（dep 000074）与 000399、000400。⇒ **这条自环落在 000368（Theorem 3.5）的深层依赖链上，不在 000204 的链上**（000204 三组 cycle=False）。

## 4. 承重项（`table.count(dependencies, {source_stmt_id: …})`）

| 命题 | 类别 | 被引依赖边数 |
|---|---|---|
| 000002 | concept（oriented graph） | **19** |
| 000006 | concept（cyclic triangle） | **19** |
| 000059 | concept（k-regular graphs） | **15** |
| 000165 | lemma（2k>n 时的邻点交集与三角形存在性） | **5** |
| 000171 | lemma | 3 |
| 000204 | theorem（Theorem 3.4） | 3 |
| 000064 | corollary（Corollary 3.1） | 2 |
| 000063 | theorem | 2 |

- 口径说明：这是**依赖边条数**，同一 (source, used_by) 在 path_group 1 / 3 / 4 各记一条（如 000204#p3、000204#p4 重复计），**不是**「不同被引命题数」。计数全部来自 table.count，未手算。
- 骨架 = 三条概念（19+19+15 = 53 条边）；承重脊 = 000165 → 000171 → 000204（Thm 3.4）→ 000368（Thm 3.5）；000064（Cor 3.1）只以 2 条边被引（000368 dep 000074、000399 dep 000082）。
- **风险项**：000165 是 M 派活点名的 4 条无 V 签命题（000069 / 000071 / 000072 / 000165）之一，却在承重脊上（5 条边）。若补不到签，Thm 3.4 的链要按未签降档 —— 处置在 B / G 侧。

## 5. 循环

- 唯一一处：dep:000033 自环（见 §3）。
- code 读数：000204 三组 `cycle=False`；000368 一组走查中只有 `stmt:000061` 命中 cycle。
- 判定：**自环是登记笔误（source 应为概念 000002/000006/000059），不构成论证上的循环**；但它会让任何沿依赖链回搜的代码在该点中止一次（000368 的 proof_chain 报告里那一行就是）。

## 6. 文献闭包

- 000204 那次 proof_chain 的 `literature_citations.checked = true`，rows 里读到 `lit_id=000000`、title《Cyclic Triangle Factors in Regular Tournaments》、year=2019（cited_by 列表在观测层被截断，完整行见同次自动登记的 analysis_reports 行 payload）。
- 本条只照 proof_chain 的 `literature_citations` 与 `dependency_provenance` 两格写，未自行去 literature 表挑条目充数；被截断的部分如实标「本次观测层未取全」。

## 7. 边界（我没做 / 做不了的）

1. **没做逐节点正文核**：本条只到图与计数层（度数、路径组、跳数、status、环），未逐节点读 `statement_full` 与证明正文判「这一跳类型对不对」。要做的话需按 walked_nodes 逐个读正文，另起一轮。
2. **没改 main.tex / ASSET-BASIS 的号**（不是我的写面）：需 G 把附录表 471–478 行的 stmt:000205 / 000369 / 000172 改到台账里的真身（000204 / 000368 / 对应引理），否则论文附录的 ledger id 对不上 statements 表。
3. 「87 条边里只有 dep:000033 自称自环」是逐边核对 table.list 输出（观测层），不是代码图统计 —— 本岗没有依赖图的代码统计口。
4. 派活给的 000369 / 000205 已注册的两条 proof_chain 报告（000000 / 000001）说「已经根、链闭合」，技术上对 concept 行成立，但会被读成主定理闭合 —— 已用 analysis.edit_report 在该两份报告上补注，未动任何人别人的产出。