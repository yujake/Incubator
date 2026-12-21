# ACCEPTANCE — orientation-9

**目标**：完善四种极值（T_强(n)、T_弱(n)、K_min^强(n)、K_min^弱(n)）的研究，并产出论文。
**机读口径**：`out/package/ACCEPTANCE-TARGETS.json`（13 行：R1–R8 研究链八环，P1–P5 论文包）。
**本表**：写给人读 —— 每行「名称 / 结论 / 读数」。读数 = 台账现读（`data/*.json`）+ 最近一次 `conductor.closing`（2026-12-21T19:02+08:00，中间态）。结论三档：成立 / 未成立 / 待核。

## 一、研究链八环（R1–R8）

| id | 名称 | 结论 | 读数 |
|---|---|---|---|
| R1 | 立题（research_questions） | 成立 | 2 行：`000000`（status=open）、`000001`（status=needs_evidence，等 `r-000004`） |
| R2 | 检索（真的取回） | 成立 | `search_requests` 4 条：`r-000001` all_rejected（7 候选 no_fulltext）、`r-000002` all_rejected（6 候选 no_fulltext）、`r-000003` ok（入库 lit:000016）；`retrieval_ok_rows`=1，三档终局均为合法终局 |
| R3 | 算或造（五位现算到预备定理级/正式定理） | 成立 | `statements` 93 行，其中 pre_theorem 22 行带 V 签；`statements_unsigned`=3（000012、000019、000021，正在处置） |
| R4 | 想（在册命题行） | 成立 | `statements` 93 行；另 `concepts` 67（核心定义 K_3-因子 / 全局三角定向 / 弱三角定向 / 可行度集 F_n / k_min / 四种极值已自产） |
| R5 | 看（关系/证明链分析） | 成立 | `analysis_reports` 5 行，kind=proof_chain：报告 000004 + 分读数 000000–000003；000023/000025/000027 三链闭合、000024/000026 链不闭合已如实记 |
| R6 | 攻（攻坚推进） | 成立 | `attack_plans` 多份计划有 `outcome=progress` 的推进轮（非仅立项） |
| R7 | 交（手稿落盘） | 成立 | `documents` 2 行（含 1 条 kind=paper：documents 第 000000 行，status=in_review） |
| R8 | 闭（请求闭环，上限 0） | 未成立 | `r-000004` 仍 `done=false`（D 提交、for_question_id=000001）；已派 A1（t-000220）认领闭合 |

## 二、论文包（P1–P5）

| id | 名称 | 结论 | 读数 |
|---|---|---|---|
| P1 | 论文对应表 MAPPING.json | 成立 | `out/package/MAPPING.json` 在盘上（G 用 doc.write_mapping 落） |
| P2 | H 审校钉住现行版本 | 待核 | H 首轮判不通过（12 条 findings）；G（t-000218）改稿 → 重编 → H.verify_fixes 后复核 |
| P3 | 审校报告文件 | 成立 | `out/report/000000-review.md`（H 的 review_report 落点） |
| P4 | 正文文献引用 | 待核 | 正文 `lit:` 引用随后一轮 G 改稿复算（`document_literature_citations` ≥1） |
| P5 | 数值实验行 | 成立 | `experiments` 28 行，conclusive 20 行 |

## 三、尚欠（下一拍补）

- `statements_unsigned`×3：000012（K_min^强 承重，必须拿签）、000019、000021 —— 已派 B2（t-000219）按「落签 / 重送 / 明确放弃」三选一处置。
- `open_questions`×2（000000 open、000001 needs_evidence）—— 随 `r-000004` 闭合一并复核。
- 非拦门读数：`manuscript_unsigned`×66（B 的二阶段优化副本尚未全部签完，逐份 §V 义务；不拦门，计入读数）。
