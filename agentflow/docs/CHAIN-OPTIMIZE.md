# 情形链：二阶段优化、点名优化与概念良定义补证

B 的第一阶段是快录：把 E/F 交来的证明原文和已有签机械录入台账。第二阶段才是 B 的主职——把证明正文逐份洗到读得懂，再让 V 把签盖在洗过的那一版上，最后精准替换原正文。这条链回答：哪些稿自动进入第二阶段、哪些只由成文阶段点名、良定义怎么补证，以及“优化中”在续跑、继承时怎么不丢也不假。

## 1. 触发：什么时候进入优化

- **自动二阶段（快录回执点名）。** B 的 `run_once` 回执带 `stage_two.unwashed`，逐条点名这一批还没洗的 `stmt_id` 与证明号；非空就当场用 `open_polish_copy` 开副本、洗、送 V、精准替换。`stage_two` 还有 `washed_count` / `proofs_total` / `opened` 等同族读数。`ingest_manuscript` 的收录出口也会调 `_stage_two_self_drive`。
- **自动范围（2026-12-22 口径）。** 自动二阶段只对**没有真 V 签**的稿保留并拦收工：未签、V 签占位稿（如 `proof_source="citation"`）、缺良定义证明的概念空白稿。已有真 V 签的自产稿不自动进入、不拦收工；需要时由成文阶段点名优化。良定义义务保留。
- **成文阶段点名优化。** G 经 D 要 B 对点名的若干 `stmt` 做优化（G 不能直连 B；`G→D`）。点名优化只看逐份的 `optimized` 这一格：已 `true` 跳过（`already_optimized`），不看 V 签或提交者。
- **概念/定义的良定义补证。** 非命题类概念没有良定义论证时，仍在优化候选面上（`prompt_class=="well_defined"`）；系统会渲染一份空白 B 稿，B 在占位处写四件；`stage_two.blank_open` 点名“已开过 B 稿、但还没有已签证明”的那几条；概念稿同样走 开稿 → 洗 → V 签 → `ingest_manuscript`。
- **重启后的续跑。** S6 在启动自愈时把“优化中”的 token 接回活的 B（见 `CHAIN-STOP-RESUME-INHERIT.md`）。

## 2. 谁欠优化：`optimized` 三态与两个清单

`bits.evidence.optimized_by_proof[证明号]` 的取值是三态：`true` / `false` / `not_recorded`。缺格不等于洗过；`false` 与 `not_recorded` 都要洗（仅在自动范围内）。`evidencebits.optimized_by_proof` 在读侧给 `optimized_state` 与 `optimized_blocked`：要打 `true`，那一刻的 V 签必须盖住这一版——没签是 `no_sign`，正文 sha 不符是 `sha_mismatch`。

两个清单分工不同：`closing.statements_optimization_candidates` 是**候选面**（未放弃/未退休，且没有原稿或至少一份正文的优化态不是 true / hard_to_prove；逐条给 `stmt_id` / `kind` / `draft` / `optimized_state` / `prompt_class` / `next_step`）。`prompt_class` 有 `theorem`、`exhaustive`、`well_defined` 三档；`optimization_obligation` 区分 `well_defined`、`placeholder_v`、`unsigned_v`、`targeted_only`（`closing._optimization_auto_required` 判：没有未优化正文 ⇒ 自动；否则任一未优化证明没有真签 ⇒ 自动）。`statements_unoptimized_reading` 是**作业面**：已经有正文、还没洗的那几份（按证明号逐份）。

收工与欠账：B 自己的收工门（`agent_loop` 的 `_b_optimization_gate_reading`）把“本实例负责提交的那批”与候选面取交集：落在 `pending` 的（自动范围内还欠优化）受控拒 `b_optimization_pending`；`not_mine` 是别人实例的账；`attribution_unknown`（无实例标签）只点名、不拒收工；`unattributed`（没有原稿）不欠优化；`not_required`（不自动进入）不在拒收工的对象里。候选面或归属读不成按 `checked=False` 挡。

## 3. 三步顺序：开副本 → 重签 → 精准替换

1. **开副本。** `open_polish_copy(statement_id=…)` 把这一条已拿签的稿复制成一份 B 号副本 `manuscripts/B/b-proof-<B稿号>.md`；源稿只读、一个字节不动，副本清掉 `- V 签：` 行；`stage_two.opened` 里已有 `path` 就直接接着洗，不重开第二份。同一份稿已 `true` ⇒ `already_optimized`；已有副本或任务在优化中 ⇒ `optimization_in_progress`（返回既有副本，不新发号）。状态读不出来时 fail-closed，不猜“未在优化”。优化副本的归属是提交者 B；有副本就复用，不重复开。
2. **洗。** 洗的是证明正文（完整句、步骤间有衔接、难懂的一步展开），不是命题措辞（“表述精炼/统一术语/与相邻命题去重”不是这份活）。洗时顺手核 `## 依赖`：正文每一处“根据 X / 由 X 可得”都回台账查 X 在不在册；在册就补进那一节，不在册留空，但整节不许缺。
3. **重拿 V 签。** `V.verify_proof(statement_id=…, proof_manuscript=<副本>)`；签只认最新一版，计票与在册档的落签仍归收方秘书。V 的 `verify_proof` 不接收 `proof_no`。
4. **精准替换。** `own.ingest_manuscript(mode="apply", target_stmt_id=…, cells=["proof_text"], conflict="overwrite")`；旧正文按号进 `proof_history`，`optimized_by_proof[证明号]` 记 `true`。没有盖住这一版的签，替换被拒并在 `optimized_blocked` 给 `no_sign`/`sha_mismatch`。已签稿就地改会被 `manuscript_frozen` 拒。

`path_group` 只在 `mode="apply"` 的优化线上收（≥1 的整数），用于换第 N 份已签正文；`mode=preview` / `register` 不接受。

## 4. 概念与定义的良定义义务

概念行（`kind` 为 `concept`/`definition`）不参与“定理还是猜想”的等级链（`derive_grade` 短路为 `not_applicable`），但有另一条硬义务：它要被当依赖用，必须有良定义证明与 V 签。路径与定理稿同形：`manuscripts/B/b-proof-*` → V 签 → `ingest_manuscript(target_stmt_id=<概念号>, cells=["proof_text"])`。

- 自产新概念在 `register_statement(kind="concept", origin="own_result", self_authored=True, …)` 时就要写清完整定义（`statement_full` 写全参数与量词）；`origin` 只有 `external_lit`/`own_result`，自造不带 `self_authored` 会被拒 `concept_origin_refused`。
- 文献概念从摘录里没有良定义证明是常态，同样在优化轮补齐；空白 B 稿的四件由 B 写。
- `selfheal_concept.sweep_concept_proofs`（自愈 S5）对继承依赖面里未签的概念每次启动开 `selfheal:concept-proof@<stmt>` 工作项（幂等），由 M 派 D/F 补稿送 V 审签。
- 论文写前，`definitioncoverage` 要求被映射证明引用的 active 概念有 `kind="definition"` 的定义行覆盖；缺定义时 G 召 D 生产（见 `CHAIN-FAULT-REPAIR.md`）。放弃仍被 MAPPING 承载的定义会被 `abandon_while_mapped` 一类挡住。

## 5. 续跑与继承时的“优化中”

“优化中”不是口头状态，它落在任务台账与 polish token 上：`tasks.artifacts` 里记 `mss:…#kind=polish#source=…`；`open_polish_read` 的 `_polish_tokens` / `polish_copies_of_statement` / `opened_polish_sources` / `polish_progress` 读同一份。

- **S6（启动自愈）。** `open_polish_read._reconcile_optimizing_on_startup` 由 `selfheal.sweep` 调用：台账里非 `unoptimized` 的 polish token，若承接的 B 仍在册 ⇒ 开 `b-optimize-resume@<source>@<mid>` 板项并叫醒（`_ensure_consumer`）继续洗；B 已销号/不在册 ⇒ 把 token 复位 `unoptimized`，并把旧续跑板项收成 `expired`。同一 task 多条 polish token 全部复位。名册读不出 ⇒ `checked=False`，不猜。
- **继承。** `inherit.py` 落盘后调 `open_polish_read._reset_inherited_optimization_state`，把继承来的 polish token 全复位 `unoptimized`——不把“优化中”的假状态带进新工作区。
- **读不出状态**（台账/名册读不出来）时按 fail-closed 处理，不把“读不到”当“未在优化”，也不重复开副本。
- **B 收工/被停未洗** ⇒ 未优化可接单：优化状态直连任务台账；优化稿归属提交者 B；副本不当源稿。

## 6. 门与失败读数

- B 收工门 `b_optimization_pending`：自动范围内、本实例提交的那批仍欠优化 ⇒ 受控拒；读数拆 `pending` / `not_mine` / `attribution_unknown` / `unattributed` / `not_required`。
- 收工读数 `closing.statements_optimization_candidates` 与 `statements_unoptimized`：候选面 / 作业面；`b_optimization_pending` 的判据只有这一处，不另立清单。
- `already_optimized`（已 true，无需重开）、`optimization_in_progress`（已有副本或优化中）、`optimized_blocked=no_sign|sha_mismatch`（替换前签没盖住这一版）。
- `manuscript_frozen`：已签稿被就地改。
- `stage_two.unwashed` 非空 / `blank_open` 非空 / `well_defined` 档仍在候选面上：说明这一岗的活没做完。
- 状态读不出：`checked=False`，按 fail-closed 挡或如实报“没查成”，不写成“都优化过了”。

## 7. 结束与下一步

洗过、重签、替换成功、`optimized_by_proof=true` 之后，该命题的正文就是可读且被签盖住的现行版本，可被论文引用（`CHAIN-PAPER-AND-REVIEW.md`）；若 V 在优化稿上判出「有毛病」，按数学/文本 fault 走 `CHAIN-FAULT-REPAIR.md`（优化阶段的 fault 不得以“赶收口”为由停掉或免除——R10）。概念良定义补证完成后，定义才能进 MAPPING 与正文。停机/续跑/S6 细节见 `CHAIN-STOP-RESUME-INHERIT.md`。

## 8. 源码

- 义务与口径：`specs/b_ingest_policy.py::STAGE_TWO_AUTHORITY`、`closing.py::_optimization_auto_required`、`closing.py::statements_optimization_candidates`
- 优化态：`evidencebits.py::optimized_by_proof`、`evidencebits.py::optimized_state`、`evidencebits.py::OPTIMIZED_BLOCKED_NO_SIGN`、`evidencebits.py::OPTIMIZED_BLOCKED_SHA_MISMATCH`
- 开稿与副本：`agent_b/open_polish_copy.py::_OpenPolishCopy`、`open_polish_read.py::polish_copies_of_statement`、`open_polish_read.py::polish_progress`
- 续跑与继承：`open_polish_read.py::_reconcile_optimizing_on_startup`、`open_polish_read.py::_reset_inherited_optimization_state`、`selfheal.py::sweep`
- 概念：`selfheal_concept.py::sweep_concept_proofs`
