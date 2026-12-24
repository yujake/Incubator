# 情形链：从已签结论到可交论文

研究阶段积累命题、证明稿、实验与 V 的签；成文阶段把它们变成可审、可复算、可交付的论文。相位是硬的：全部方向落定（命题 + 证明或证据 + V 的签齐了）之后 M 才派 G；G 统一成文、写对应表、自己送 H 审；H 只判稿件说没说清楚，改稿归 G；最后 M 调 `conductor.closing`，八格给出能不能交的唯一结论。八格里没有“论文”一格——要不要出论文由 M 判断时机，但出了就必须正文、PDF、对应表与验收表彼此对得上。

## 1. 触发：M 什么时候派 G

M 的规划手册要求“研究落定才成文”：研究阶段只积累研究手稿、命题与证明；题面没说“整理成论文 / 交付论文 / 稿件”时不要派 G；所有方向落定后才统一派 G 一次成文。

派 G 前先做两件事：**资产判断**——读 `conductor.state` 的 `tables` / `ledger_assets` / `manuscript_assets`，把写哪几条、每条的在册号 / 稿 / 签 / 等级写进 `out/report/ASSET-BASIS.json`（`sufficient` / `why` / `scope` / `writes`）；缺行、缺稿、缺签就不派 G。**证明链核对**——派 C 用 `proof_chain` 读链并登记 `kind="proof_chain"` 报告，看 `proof_chain_report` 三态；`suggestions` 非空不许静默收工。

派 G 的 `task` 写清四件：依赖面、证明链、环境与台账号（`kind=lemma` 用 `\begin{lemma}`、导言区有 `\newtheorem{lemma}{Lemma}`、对应表每行带 `stmt_id`）、送 H 审（现行 `main.tex` 送 `H.review`，改过版走 `H.verify_fixes`）。

## 2. G 成文：从台账到 main.tex

G 的动作：`compose_claim`、`register_dependency`、`build_document`、`revise`、`write_mapping` 等七个；正文与 PDF 由 G 用 `fs.write` 与 `doc.paper_compile` 落成 `out/package/main.tex`、`main.pdf`、`mapping-appendix.tex`（`\input`）与固定的 `ai-disclosure.tex`。

`compose_claim` 的 `citations` 至少 1 项；`build_document` 写一行 `documents` 并渲染 markdown（`kind` 取 `schema.DOC_KINDS`）；已有且不属于任何 `documents` 行的 `out_path` 拒绝覆盖。`register_dependency` 的 `status="closed"` 须核到已入库来源；`revise` 按 H 的发现修订并推成 `revised`。定理、引理、命题结构以 B 登记的命题为准，一条命题对一个环境；L 的形式化产物只作“这条命题已验证”的凭据，内部 lemma/step 分解不进正文。没有引用的断言进不了稿；等级由 `evidencebits.derive_grade` 现算，G 不自报等级。

**定义只能来自 active 台账。** `definition` 映射行必须指向 active 的 `concept`/`definition` 行（`definitioncoverage.ledger_definition_coverage`）；被映射命题证明引用的 active 概念必须有 `kind="definition"` 映射行覆盖，否则 `definitioncoverage.blocking` 为真、`write_mapping` 拒写（`mapping_definition_uncovered` / `mapping_definition_blocked_referenced` / `mapping_definition_invalid_row` / `mapping_definitions_not_envs`）。定义节不能是手写散文：要有 `\begin{definition}` 环境并与映射行一一对应。缺定义时 G 只能召 D 生产（D 可派 F 起草、B 登记、V 签）；G 不自造，定义行的 `file` 取 `main.tex`。

**论文写前门。** `papermapping.paper_quality_problems` 在完整论文形态（≥3 个定理类环境、含 theorem、有 proof）下查：定义先于第一个定理类环境；每个带 label 的引理至少被一处 `\ref` 引用；label 不重复；同一 proof 内两步（各 ≥120 字符）相似度 ≥0.72 视为重复；正文不得有台账/审计元话语（`is not invoked in the proofs` 等）。不过抛 `PaperQualityError`。

**对应表三份同源。** `doc.write_mapping` 一次落 `MAPPING.json`、`MAPPING.md` 与正文附录；六格必填（`kind` `label` `env_no` `ledger_id` `proof_no` `file`）加条件必填（`numeric_evidence` / `exhaustion_note` / `lean_file` / `lean_target` / 索引四格）。`MAPPING.json` 顶层记 `lean_enabled`（`papermapping.LEAN_MODE_FIELD`）；`mapping_reading` 按 json 记录的档位对拍，不随读者 Lean 档漂移；手改仍 `md_drifted`；附录与 json 不一致判 `mapping_paper_mismatch`。**台账号只在对应表与附录**，正文只写数学。

## 3. H 审稿：只判稿件，不判数学

H 只读。`H.review(doc_id)` 读稿、读台账、读签，用 `review.scan` 取机械读数，逐条指到行或逐字引文，落 `review_findings` 并更新 `documents.status` 与审核轴。`dependencies` 三态：不传 = 从库读；显式 `None` = 没查（`checked=False`，verdict `unverified`，不许 `accepted`）。finding 的 `level` 取 `error`/`warning`/`info`，`status` 取 `open`/`fixed`/`wontfix`/`disputed`/`superseded`。

机械分档（`review.review_document`）：有 error → `rejected`；依赖没查 → `unverified`；仅 warning → `accepted_with_warnings`；干净 → `accepted`，且必须有签名钉住被接受的那一版（否则 `accept_without_pin`）。裁决写进 `documents.review_verdict`（`成立`/`有毛病`）与 `documents.status`。

**复审由 H 重跑。** `H.verify_fixes` 重跑检查，判每条 finding `fixed` 或仍 `open`；轮次再大也不自动进 `unresolved_review`，只有显式 `close_as="unresolved_review"` 才收尾。`status` 不变时也落正向审核轴：`review_tools._set_doc_status` 在 `accepted` 时仍写 `review_verdict=成立`、`reviewed_at`、`reviewed_by`、`reviewed_paper_sha256`，避免遗留的「有毛病」滞留成 `review_verdict_not_accepted`。每轮由 `hreviews.record_round` 落一行 `out/report/h-review-ledger.jsonl`。

H 还审 MAPPING 与定义覆盖（`agent_h/mapping_judge.py::DEFINITION_OBJECTIVE_KINDS` 接 `papermapping.DEFINITION_KINDS`）：`mapping_*`/`md_*`/`mapping_paper_mismatch` 可拦；逻辑颠倒、缺铺垫、术语未定义属主观档，点名到句、不拦门。H 也做 `judge_quote_semantics`。数学错误归 V，不归 H。

## 4. 修稿回路与 PDF

H 落 finding 后，G 用 `revise`（`fixed_findings[]` / `new_claims[]` / `note`）把稿推成 `revised`，再送 H `verify_fixes` 或重审。G 对 `review_findings` 只能改 `status` 与 `resolution_note`；`review_verdict_not_accepted` 是“有毛病没修好”的收工读数，未收口的 finding 会挡 `review_acceptance`。细节见 `CHAIN-FAULT-REPAIR.md`。

`doc.paper_compile` 只有 G 拿得到：它编出 `out/package/main.pdf` 并写 `COMPILE-RECEIPT.json`（含 `tex_sha256`）；收工前要再调一次让回执对上现行正文。M 的 `readings["delivery"]["bodies"]["paper"]` 读 `receipt_matches_tex`：`True` 对得上；`False` 是正文改过而 PDF 没跟上；`None` 是没查成；`checked=False` 是盘上没有 `main.tex`。这一格不进八格、不产生 blocker，但不许写成“已完成”。

## 5. M 收工：八格与唯一结论

M 在 `final` 前必须在本趟调 `conductor.closing`。八格（`closing.DEFAULT_CHECKS`）：

- `contradictions`：没有未裁决的矛盾（`dependencies.status` 为 disputed/refuted、`statements.status=disputed`、稿件 `unresolved_review`）。
- `load_bearing`：正文 `evidence_kind="proof"` 的承重断言要有背书——T3（`method="formal"`、`verifier_output` 非空且被引用）或 Lean 关时该命题现行版有 V 签；已降档不算承重。无承重断言记 `na`；读不到记 `unknown`。
- `delivery`：M 本趟 `final` 有“收件人=用户”与“投递/已读”两格，交付本体落在既有落点之一（`final` / `documents` 行 / `main.tex`+`main.pdf` / 可选工作报告）。
- `user_pending`：没有还在等用户回答的问题。
- `substance`：`documents`/`relations`/`experiments`/`review_findings`/`statements` 至少一张非空（`tasks`/`usage_ledger` 不算）。
- `acceptance`：验收表逐行现算；读不懂的行记 `unreadable`、整格 `unknown`。
- `artifact_ledger`：`ARTIFACTS.jsonl` 与盘上一致；`missing`/`unreadable` 是 fail，`changed` 是 pass + warning；台账不在是 `na`。
- `literature_pending`：`lit_candidates` 还有 `pending` 或缺 `cleared_at` ⇒ fail + blocker；表读不到是 `unknown`。

每格取 `pass`/`fail`/`unknown`/`na`/`blocked_pending_fix` 五态；`na` 不进分母、也不是 pass（有 `na` 时 `machine_pass=false`，`can_close` 仍可为真）；八格全 `na` 记 `unknown`（exit 2）。`closing.closing_verdict` 把八格、`m_says_done`、名册全部销号、程序全部停止与 blocker 合成 `verdict`、`can_close`、`machine_pass`、`exit_code`（0/1/2）。另有四条能拦的门读数：`dependency_face`、`review_verdict`、`v_sign_obligations`、`review_acceptance`；读数不在或 `checked=false` 按没查成读，整份结论 `unknown`、退出码 2。

交付文案必须忠实：不把 `na` 写成 pass。M 的 `final` 若交论文而现行 `main.tex` 没有 H 审校记录，会被 `h_review_required` 受控拒——先送审或 `verify_fixes`。`write_mapping` 被拒看 `definitioncoverage` 与 `paper_quality_problems`；`md_drifted` 看 `mapping_reading`。

## 6. 结束与下一步

`can_close=true` 且无 blocker 时 M 可以 `final` 交付（出口码按 `stop_reason` 映射）。八格有 fail/unknown 就逐格读 `why`：缺审校走 `CHAIN-FAULT-REPAIR.md`；缺签走 `CHAIN-CONJECTURE-TO-THEOREM.md`；欠优化走 `CHAIN-OPTIMIZE.md`；文献未清表走 `CHAIN-RETRIEVAL.md`；停跑或续跑见 `CHAIN-STOP-RESUME-INHERIT.md`。

## 7. 源码

- 动作与词表：`specs/g.py::ACTIONS`、`specs/h.py::ACTIONS`、`schema.py::DOC_STATUSES`、`schema.py::REVIEW_VERDICTS`、`schema.py::FINDING_KINDS`
- 对应表与写前门：`papermapping.py::write_mapping`、`papermapping.py::paper_quality_problems`、`papermapping.py::mapping_reading`、`papermapping.py::_appendix_file_cell`
- 定义与审校：`definitioncoverage.py::ledger_definition_coverage`、`definitioncoverage.py::blocking`、`hreviews.py::record_round`、`review_tools.py::_set_doc_status`
- 收工门：`closing.py::DEFAULT_CHECKS`、`closing.py::closing_verdict`、`closing.py::_check_load_bearing`、`closing.py::_check_sign_then_fault`
