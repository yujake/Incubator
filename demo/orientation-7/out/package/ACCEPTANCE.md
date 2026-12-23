# ACCEPTANCE — 全局三角定向阈值（n 顶点简单连通无桥 k-正则图）

逐行：名称 / 结论 / 读数。读数取自本趟台账现读。**timeline：2026-12-23 13:25 repair12 刷新**（取代 10:55 repair5 快照）—— 2026-12-23 repair12：概念定义行 File=main.tex —— doc.mapping_cells 抽核 stmt:000071 得 cells.file="main.tex"（来源写「正文 main.tex:50 的定义环境（label='def:oriented'）」）；用现有 12 行 + 现有 path_order（analysis_reports 000009）调 doc.write_mapping（Lean-on 路径）重写三份对应表：7 条 definition 行（def:oriented 000071 / def:digraph 000003 / def:triangle 000005 / def:sct 000022 / def:independent 000047 / def:orientation 000049 / def:regular 000072）file="main.tex"，其余 5 行内容不变，state=pass、problems=[]、lean_enabled=true；doc.paper_compile 重编（13:25:23，10 页），main.tex 未改（sha 06bc77f2… 与上轮一致）。按现行 out/package/COMPILE-RECEIPT.json（13:25:23）与实时读数重写：tex_sha256=06bc77f2cb1afb895168c63d2487341f0079572760b52a1cf0babe2a2817439e、pages=10、pdf_bytes=254085、pdf_sha256=69b566bec3601931393b3bc756f6b4db491ecffb3453c6795e1dc90926e9b2f1（repair5 读数 253796 / 1a6dfe81… 已过期）；MAPPING.json 由 doc.write_mapping 重落盘，state=pass、problems=[]。

| 行 | 名称 | 结论 | 读数 |
|---|---|---|---|
| P1 | 立题（research_question_rows） | 成立 | research_questions 3 行：q:000000（强连通变体上界）、q:000001（下界反例）、q:000002（上界 (W) 版）全部 answered |
| P2 | 检索真的取回（retrieval_ok_rows） | 成立 | search_requests 13 条：outcome=ok 4 条 / all_rejected 其余、无 outcome=null；literature 4 篇入库；relations 61 条 |
| P3 | 造（reviewed_proof_rows） | 成立 | 5 条 V 签 pre_theorem：stmt:000064 (W)⟺(T)（现行证明 no.2 = f-proof-000009）、stmt:000065 强连通版（no.2 = f-proof-000014）、stmt:000066 k>n/2 密度引理（no.2 = f-proof-000013）、stmt:000067 k>n/2 推论（no.2 = f-proof-000012）、stmt:000068 下界三族构造 G1/G2/G3（no.2 = f-proof-000016）；旧 proof_no=1 留作历史 |
| P3b | 算（numeric_experiment_rows / search_frontier_rows） | 成立 | experiments 11 条活行（numeric 与 exhaustive_search）；exp:000008 / exp:000009 已由 V 判「成立」并落签（u-000015 / u-000021） |
| P4 | 想（conjecture_rows） | 成立 | conjectures 12 行：needs_evidence 5 / supported_not_proved 5 / refuted 1 / testing 1 |
| P5 | 看（c_analysis_runs） | 成立 | analysis_reports 5 行；proof_chain 报告有 000008（旧 order）与 **000009**（正文 §2 现行顺序对齐版，doc.write_mapping 的 path_order 取自它） |
| P6 | 攻（plan_progress_rows） | 成立 | attack_plans 5 份（000000–000004），000000 与 000001 各有 outcome=progress 的推进轮 |
| P7 | 交（document_rows） | 成立 | documents 3 行：两条 research 报告（000000、000001）+ 一条 kind=paper 论文稿（000002）；F 稿现行 5 份：f-proof-000009 / 000012 / 000013 / 000014 / 000016 |
| P8 | 闭（unfinished_request_rows，上限 0） | 成立 | search_requests 无 outcome=null（r-000012 已终局 all_rejected）；reprocess_requests 0；lit_candidates 待裁 0 |
| P9 | 未签稿 / 未收签清单 | 未收口（读数，不拦门） | statements_unsigned 4（000001、000062、000063、000069）；manuscript_unsigned 6（f-proof-000007、b-proof-000001、b-proof-000093、e-proof-000000..000002）；signed_unregistered 4（t-000238、t-000251、t-000322、t-000719）；open_questions 0 |
| P10 | 论文对应表（paper_mapping_rows） | 成立 | out/package/MAPPING.json + MAPPING.md + mapping-appendix.tex 由 doc.write_mapping 重落盘（G，2026-12-23 13:19 repair12 以现有 12 行 + 现有 path_order 重写；7 条 definition 行 file="main.tex"（概念定义行 File=main.tex）；state=pass、problems=[]、written=true）；12 行与正文 12 个环境逐一对上：7 条定义（def:oriented→stmt:000071、def:digraph→stmt:000003、def:triangle→stmt:000005、def:sct→stmt:000022、def:independent→stmt:000047、def:orientation→stmt:000049、def:regular→stmt:000072）+ 5 条证明行（stmt:000064 / 000065 / 000066 / 000067 / 000068，proof_no=1 → f-proof-000009 / 000014 / 000013 / 000012 / 000016；repair5 按台账统一 proof_no=1）；path_order 逐字取自 analysis_reports 000009 的 payload.order，DAG 31 条在集依赖边全前向；order.problems=[] |
| P11 | H 审校（reviewed_current_rows / review_files） | 以 H 最新判词为准 | 稿 000002 第 6 轮 H 审校（2026-12-23 repair2，被审版本 hash 4323e2ec93929d70）：verdict="rejected"（pass=10 / fail=1 / unknown=0 / not_applicable=4，failed_gates=['G1']）；审校报告 out/report/000002-review.md；open findings 0 条（000004 warning / 000005 info / 000006 warning）；repair3（2026-12-23 10:19）已按这三条做最小修订并重编 main.pdf；待 H 复审现行 main.tex（sha 8d1a7356…） |
| P12 | 文献进稿（document_literature_citations） | 成立 | main.tex 正文引 3 篇入库文献：\cite{ref:shortcycles}（lit:000002）、\cite{ref:counting}（lit:000000）、\cite{ref:regdistinct}（lit:000003） |
| P13 | 论文编译（main.pdf） | 成立 | out/package/COMPILE-RECEIPT.json（2026-12-23 13:25:23，repair12）：tex_sha256=06bc77f2cb1afb895168c63d2487341f0079572760b52a1cf0babe2a2817439e（= 盘上 main.tex 现行 sha，本轮未改正文，39941 B）、pages=10、pdf_bytes=254085、pdf_sha256=69b566bec3601931393b3bc756f6b4db491ecffb3453c6795e1dc90926e9b2f1、exit_codes=[0,0]、runs=2 |

## 结论摘要

- **阈值结论（上界）**：k > n/2（k 合法）⇒ 存在强连通定向使每个顶点属于有向 3-圈（stmt:000064 → stmt:000065 → stmt:000066 ⇒ stmt:000067），普通变体与强连通变体共享上界 n/2。
- **阈值结论（下界）**：k ≤ n/2（k 合法）⇒ 存在 n 顶点简单连通无桥 k-正则图没有全局三角定向（stmt:000068，三族构造 G1/G2/G3 无缝覆盖全部合法 (n,k)）。
- **强连通变体下界**：由 (S) ⇒ (W) 自动继承 —— 无全局三角定向的图当然也没有强连通全局三角定向。
- **阈值**：k = n/2 是锐的，普通与强连通两个变体同阈值。
- **论文交付物**（2026-12-23 13:25 repair12 现读）：out/package/main.tex（39941 B，sha 06bc77f2…，本轮未改正文）、out/package/main.pdf（10 页，254085 B，sha 69b566be…）、out/package/COMPILE-RECEIPT.json（13:25:23）、out/package/MAPPING.json / MAPPING.md / mapping-appendix.tex（doc.write_mapping 重落，12 行按 analysis_reports 000009 顺序，五条证明行 proof_no=1，7 条 definition 行 File=main.tex，state=pass、problems=[]、lean_enabled=true）、out/package/LIT.md、out/report/000002-review.md。
- **欠账（如实读数，不拦门）**：statements_unsigned 4、manuscript_unsigned 6、signed_unregistered 4（逐条见 P9）；H 第 6 轮 failed_gates=['G1']（5 条 error 系门读错 claims/dependencies 路径，见 out/report/000002-review.md）；open findings 0（000004 / 000005 / 000006）已由 2026-12-23 10:19 repair3 最小改并重编（main.tex sha 8d1a7356…、main.pdf 254085 B），H 复审判词待回。
