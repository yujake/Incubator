# ACCEPTANCE — 全局三角定向阈值（n 顶点简单连通无桥 k-正则图）

逐行：名称 / 结论 / 读数。读数取自本趟台账现读（2026-12-23 00:2x，收尾轮）。

| 行 | 名称 | 结论 | 读数 |
|---|---|---|---|
| P1 | 立题（research_question_rows） | 成立 | research_questions 3 行：q:000000（强连通变体上界）、q:000001（下界反例）、q:000002（上界 (W) 版）全部 answered |
| P2 | 检索真的取回（retrieval_ok_rows） | 成立 | search_requests 13 条：outcome=ok 4 条 / all_rejected 其余、无 outcome=null；literature 4 篇入库；relations 61 条 |
| P3 | 造（reviewed_proof_rows） | 成立 | 5 条 V 签 pre_theorem：stmt:000064 (W)⟺(T)（f-proof-000000）、stmt:000065 强连通版（f-proof-000001）、stmt:000066 k>n/2 密度引理（f-proof-000002）、stmt:000067 k>n/2 推论（f-proof-000003）、stmt:000068 下界三族构造 G1/G2/G3（f-proof-000004，V 签成立 u-000013） |
| P3b | 算（numeric_experiment_rows / search_frontier_rows） | 成立 | experiments 10 条活行（numeric 与 exhaustive_search）；exp:000008 / exp:000009 已由 V 判「成立」并落签（u-000015 / u-000021） |
| P4 | 想（conjecture_rows） | 成立 | conjectures 12 行：needs_evidence 5 / supported_not_proved 5 / refuted 1 / testing 1 |
| P5 | 看（c_analysis_runs） | na | analysis_reports 0 行：C 未被派关系分析（本问题为自足图论命题，证据走 F 证明 + V 签 + E 数值，不走关系图）；proof_chain 报告亦未派（state=absent） |
| P6 | 攻（plan_progress_rows） | 成立 | attack_plans 5 份（000000–000004），000000 与 000001 各有 outcome=progress 的推进轮 |
| P7 | 交（document_rows） | 成立 | documents 3 行：两条 research 报告（000000、000001）+ 一条 kind=paper 论文稿（000002，status=accepted，review_verdict=成立）；F 稿 f-proof-000000..000004 五份 |
| P8 | 闭（unfinished_request_rows，上限 0） | 成立 | search_requests 无 outcome=null（r-000012 已终局 all_rejected）；reprocess_requests 0；lit_candidates 待裁 0 |
| P9 | 未签稿 / 未收签清单 | 未收口（读数，不拦门） | statements_unsigned 4（000001、000062、000063、000069）；manuscript_unsigned 6（f-proof-000007、b-proof-000001、b-proof-000093、e-proof-000000..000002）；signed_unregistered 4（t-000238、t-000251、t-000322、t-000719）；open_questions 0 |
| P10 | 论文对应表（paper_mapping_rows） | 成立 | out/package/MAPPING.json + MAPPING.md + mapping-appendix.tex 已由 doc.write_mapping 落盘（G，2026-12-23 00:11）；逐行把 claim 指到 stmt:000064–000068 |
| P11 | H 审校（reviewed_current_rows / review_files） | 成立 | 稿 000002 经 H 三轮审校（review_rounds 3），review_verdict=成立，reviewed_paper_sha256=a3be4f62…（= 盘上 main.tex 现行 sha）；审校报告 out/report/000002-review.md |
| P12 | 文献进稿（document_literature_citations） | 成立 | main.tex 正文引 3 篇入库文献：\cite{ref:shortcycles}（lit:000002）、\cite{ref:counting}（lit:000000）、\cite{ref:regdistinct}（lit:000003） |
| P13 | 论文编译（main.pdf） | 成立 | COMPILE-RECEIPT.json：tex_sha256=a3be4f62fcac389098e469b9091d36628e77ae7f27232a58f1b5c0c69f7bc17d（= 盘上 main.tex 现行 sha，已 fs.stat 复核）、pages=10、pdf_bytes=253370、exit_codes=[0,0] |

## 结论摘要

- **阈值结论（上界）**：k > n/2（k 合法）⇒ 存在强连通定向使每个顶点属于有向 3-圈（stmt:000064 → stmt:000065 → stmt:000066 ⇒ stmt:000067），普通变体与强连通变体共享上界 n/2。
- **阈值结论（下界）**：k ≤ n/2（k 合法）⇒ 存在 n 顶点简单连通无桥 k-正则图没有全局三角定向（stmt:000068，三族构造 G1/G2/G3 无缝覆盖全部合法 (n,k)，V 签成立 u-000013）。
- **强连通变体下界**：由 (S) ⇒ (W) 自动继承 —— 无全局三角定向的图当然也没有强连通全局三角定向。
- **阈值**：k = n/2 是锐的，普通与强连通两个变体同阈值。
- **论文交付物**：out/package/main.tex（39977 B，sha a3be4f62…）、out/package/main.pdf（10 页，253370 B）、out/package/COMPILE-RECEIPT.json、out/package/MAPPING.json / MAPPING.md / mapping-appendix.tex、out/package/LIT.md、out/report/000002-review.md。
- **欠账（如实读数，不拦门）**：statements_unsigned 4、manuscript_unsigned 6、signed_unregistered 4（逐条见 P9）。
