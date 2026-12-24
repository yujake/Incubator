# 情形链：打回、修复、重签与放弃

没有一条研究链能一次走完：V 可能判「有毛病」，H 可能落 finding，签过之后又可能发现站得住的 fault，成文时可能缺定义，命题也可能因数学错误、困难、反例或不再需要而被放弃。共同点是——先留一条可核的账（fault、finding、缺口或放弃理由），再由该改的人改、该判的人重判、该收口的按证据收口，不许用“已修好/不再需要”盖过去。

## 1. 先分诊

| 触发 | 谁开出账 | 谁修 | 收口凭据 |
|---|---|---|---|
| V 判证明「有毛病」 | `obligations.ensure_fix_defect` 开 `fix-defect@<命题号[#pN]>@<正文sha>` | `math`→F；`contract`/`style`→B | 同一份正文拿到干净「成立」（`obligations.resubmit_cleared`），或命题终态 |
| H 落 finding | `review_findings` + `documents.review_verdict=有毛病` | G 改稿（H 不改稿） | H `verify_fixes` 判 fixed，或显式 `close_as="unresolved_review"` |
| 签之后又出现站得住的 fault | 收工扫描（`closing._check_sign_then_fault`） | 自动撤签 + 交恢复链 | 撤签留痕；重签后不再有共存对 |
| 论文写前缺定义/定义被弃 | `definitioncoverage` 读写两侧 | G 召 D（D 可派 F 起草、B 登记、V 签） | `statements` 出现 active、经签的定义行，`blocking` 为假 |
| 要放弃一条命题 | B 写放弃（`statementabandon`） | 按理由分档，必要时证伪 | 五档之一且凭据齐；`no_longer_needed` 还要独立必要性判定 |
| 实验被新实验替代/作废 | E `verify.void_experiment` | E 写替换链 | `experiments.observations["evidence_supersession"]` |

## 2. V 打回：fault → 修复义务 → 重签

V 判「有毛病」时每条 finding 带步号与依据，类别取 `v_vocab.FAULT_KINDS` 的 `math`/`procedural`/`style`/`contract`。`math` 类由 `obligations.ensure_fix_defect` 开 `fix-defect@…` 义务；角色分派在 `FIX_ROLE_BY_KIND`：`math`→F、`contract`/`style`→B。类别没读到就不猜：按这份稿的产出角色派；产出角色也认不出才按登记/文本的默认责任（B）派。

M 不能直召 F：`obligations._wake_fixer_via_dispatcher` 把派 F 的通知交给活的 D，或召一趟 D，由 D 召 F 改稿。F 改完自己派 V 重审。收口只认干净的「成立」或命题终态，不由收件人自报：同一份正文（同证明号或同一份稿的更晚 clean 行）⇒ `resubmit_cleared` 说已清，义务按证据关掉；板上同键项已经 `done` 而证据说没清 ⇒ 开 `fix-reopen@…` 重开；目标已换下 / 放弃 / 被取代，或 `obligations.statement_terminal` 说命题终态 ⇒ `_fix_target_live` 记 `skipped`、不再开；台账读不成 ⇒ `skipped` + 理由。另有 `sign_after_abandon`：放弃早于签，等于 V 给已废止的命题盖章，hard 拦。

## 3. 签后 fault：撤签与交付风险

「先签、后有 fault」是病态：签是「这份正文成立」的唯一凭据。`closing._check_sign_then_fault` 在收工扫描时先调 `vsigns.repair_sign_then_faults` 自动撤签（标 withdrawn、留证不删），再把仍存在的共存对列为 blocker（`machine_pass=false`、`can_close=false`）；撤签失败或读不成都按 warning/blocker 如实报。

两类与放弃有关的交付读数要分开：`sign_after_abandon`（放弃早于签）是 hard 拦；`voided_after_sign`（签之后才明确放弃）不拦，但列进交付风险。仍被 MAPPING / `path_order` / 正文 / 在册证明引用时不许放弃（`abandon_while_mapped`）；有成立签的不得按 `no_longer_needed` 放弃（`abandon_signed_proof_present`，读不成是 `abandon_signed_proof_unreadable`）。

## 4. H 的 finding：G 改稿、H 重跑

H 的 `review` 把问题落成 `review_findings`（`level`、`kind`、`status`、`target`、`evidence`、`message`）并写 `documents.review_verdict`（`成立`/`有毛病`）与 `status`。机械分档：有 error→`rejected`；依赖没查→`unverified`；仅 warning→`accepted_with_warnings`；干净→`accepted`（须有签名钉住这一版，否则 `accept_without_pin`）。

修的路固定：G 用 `revise`（`fixed_findings[]` / `new_claims[]` / `note`）把稿推成 `revised`，再送 H `verify_fixes` 或重审。G 对 `review_findings` 只能改 `status` 与 `resolution_note`；H 的 `verify_fixes` 重跑检查，判每条 `fixed` 或仍 `open`：

- 轮次再大也不自动进 `unresolved_review`；只有显式 `close_as="unresolved_review"` 才收尾并逐条列出未解决项。
- `status` 不变时也落正向审核轴：`review_tools._set_doc_status` 的 `_needs_row_write` 让 `accepted` 的稿件在 `verify_fixes` 后仍写 `review_verdict=成立`、`reviewed_at`、`reviewed_by`、`reviewed_paper_sha256`，避免旧的「有毛病」滞留成 `review_verdict_not_accepted`。
- 每轮 `hreviews.record_round` 落一行 `out/report/h-review-ledger.jsonl`；`reviewed_current_rows` 数的是现行版本被审校记录钉住的稿件份数。
- 未收口的 finding 会挡 `review_acceptance`；M 的 `final` 若带没有 H 审校记录的论文，会被 `h_review_required` 受控拒。

H 的 `review_report` 另出 G1–G15 报告；`judge_quote_semantics` 判语义引文（由 B 回填 `quote_mode`）。数学错误归 V。

## 5. 缺定义：写前门与定义来源

G 的 `write_mapping` 先过 `definitioncoverage.ledger_definition_coverage`：所有 `definition` 映射行必须指向 active 的 `concept`/`definition` 行；被映射命题现行证明引用的 active 概念必须有 `kind="definition"` 映射行覆盖；定义节必须是 `\begin{definition}` 环境而非手写散文。四种缺口（`uncovered`、`blocked_referenced`、`invalid_definition_rows`、`definitions_not_envs`）任一出现，`definitioncoverage.blocking` 为真，写口拒绝、一字节不写。

拒信把下一步写死：G 用循环形状 `summon` 召 D（`G→D`；`conductor.summon` 工具只在 M 面）生产缺失的台账定义——D 可再派 F 起草，由 B 登记或 `ingest_manuscript` 收录成 `statements.kind=concept|definition`、`status=active` 的行，V 签过；G 拿到 `stmt:<号>` 后再写正文定义环境并加 `kind="definition"` 映射行（`file` 取 `main.tex`）。D 没交回之前写口拒绝；G 不得自己编定义，不得挂 abandoned 概念。放弃口也有挡板：`definitioncoverage.abandon_reference_guard` 拒绝放弃仍被现行 MAPPING、`path_order`、正文或在册证明引用的 `stmt:`；读成 `checked=False` 按不放行处理。

## 6. 放弃与证伪：五档理由各有凭据

`statementabandon.ABANDON_KINDS` 五档：`math_error`、`difficulty`、`counterexample`、`space_too_large`、`no_longer_needed`。结构化理由住在 `statements.quote_reason` 的 `abandoned@<ISO8601>@<JSON>` 里，字段齐不齐由 `parse_abandon` / `parse_abandon_reason` 三态读；只写一句散文化“不再需要”不算。

- `math_error`：指出错误（`defect_ref` / `basis`）；`difficulty`：指出难在哪并给 `salvaged`；`counterexample`：给可核的 `experiment_id`；`space_too_large`：给可核的 `space` 读数。
- `no_longer_needed` 只用于“命题没错，但对核心理论不再需要”。命题类还要过秘书一次独立于主人的语义判定 `Secretary.judge_abandon_necessity`（`abandonnecessity.py`，三态 fail-closed）：判否、没判成、缺判定面、替代命题非 active 或指自身，分别拒 `abandon_necessity_not_genuine`、`abandon_necessity_not_judged`、`abandon_necessity_replacement_invalid`。`concept`/`definition` 不走这一问。
- 判错只有一条正路：B 的 `refute_by_sign`，用 V 对证伪论证稿的签走证伪通道；不能 `table.update` 直接写 `refuted`。有证伪凭据时 `derive_grade` 先于任何抬档给「错误」。
- 数学错误走 `math_error`/证伪，困难走 `difficulty`；不能拿 `no_longer_needed` 掩盖错误或困难，也不能为把 pending 清零而放弃真研究（p411）。

## 7. 实验作废、替换链与递交义务

E 的 `verify.void_experiment` 把一行实验标 `voided`，记 `void_reason` / `void_reason_code`。带 `replaced_by_experiment_id` 时，同一事务在 `experiments.observations["evidence_supersession"]` 落结构化链：`replaced_by_experiment_id`、`at`、`by`、`reason_code`、`why`（有身份再加 `by_instance_code`/`by_task`）；目标必须存在、不得自身；非 `code_changed` 档要 64 位 `code_hash`。`verify.list_experiments` 每行回投 `replaced_by_experiment_id` 与 `evidence_supersession`。历史作废行没有这条链，不回填。

由数值猜想撑起的递交义务在来源实验全部作废时作废：`obligations.handoff_gap` 读 `source_voided`——只认 `experiment_ids ∪ origin=experiment:` 里记过的实验，全部 void 才 `source_voided=True`；这时 `settle_handoff` 按 `expired` 收口。只 void 一部分而仍有 active 支撑不算 moot；台账里查不到某一条是“判不了”，不折成“撤了”。

## 8. 结束与下一步

修好并重签成功 ⇒ 回 `CHAIN-CONJECTURE-TO-THEOREM.md`（收录/等级）或 `CHAIN-PAPER-AND-REVIEW.md`（重审）；H 判 fixed ⇒ 回审校/收工；定义补齐 ⇒ 回 `write_mapping`；放弃/证伪终态 ⇒ 命题不再欠修复。任何一环读不成都要保留 `checked=False`/`unknown`，不许写成通过。

## 9. 源码

- 修复义务：`obligations.py::ensure_fix_defect`、`obligations.py::_wake_fixer_via_dispatcher`、`obligations.py::_fix_target_live`、`obligations.py::resubmit_cleared`、`obligations.py::FIX_ROLE_BY_KIND`
- 签后 fault：`closing.py::_check_sign_then_fault`、`vsigns.py::repair_sign_then_faults`
- 审校：`review_tools.py::verify_fixes`、`review_tools.py::_set_doc_status`、`hreviews.py::record_round`
- 定义：`definitioncoverage.py::ledger_definition_coverage`、`definitioncoverage.py::blocking`、`definitioncoverage.py::abandon_reference_guard`
- 放弃与作废：`statementabandon.py::ABANDON_KINDS`、`abandonnecessity.py::NECESSITY_SYSTEM`、`agent_e/void_experiment.py::supersession_for`、`obligations.py::handoff_gap`
