# 情形链：从问题、猜想或定义到可引用定理

一条结论要能被论文引用，须三样对齐：命题进了 B 的 `statements`，证据进了台账（`experiments` 或证明稿），V 的签盖住了现行正文。D 把方向立成问题、判断证据够不够；不够就派 E 算、派 F 证、派 C 看结构；产出经 V 判、经 B 收；等级由 `evidencebits.derive_grade` 按证据位现算。概念与定义也走这条路：先有良定义证明与 V 签，才能被依赖引用。

## 1. 触发

- D 有研究问题：自己 `propose_question` 立题，或把 C 的 `analysis_reports` 经 `ingest`/`ingest_detailed` 消化成 `research_questions` 行。
- 猜想要判真伪或做成定理：E 的 `run_experiment` 在同一事务写 `experiments` 与 `conjectures`，F 用 `create_plan` 立项。
- 论文要用到某概念/定义而台账里还没有 active、经 V 签的行：G 召 D，D 派人起草、B 登记、V 签；G 不自造。
- 已有命题只有数值支持没有证明，或证明只有初稿没有签：走 E 或 F 补证据位。缺文献走 `CHAIN-RETRIEVAL.md`，缺结构读数走 C。

## 2. D 立题与证据判断

`propose_question` 在 `research_questions` 落一行。状态由 `tools/research_tools.py::LEGAL_TRANSITIONS` 限定：`open → needs_evidence / researching / dropped`；`needs_evidence → researching / dropped`；`researching → needs_evidence / answered / dropped`；`answered`、`dropped` 是终态。

`assess` 用三条确定性判据（`agent_d/_support.py::analyze_gaps`）：a 关键词零命中（high）；b 度数 `< 2` 且没有 `quote_verified=True` 的关系（medium）；c 存在成对矛盾（high）。任一成立即 `insufficient` 并给 `criteria`。`submit_gaps` 把缺口写成 `search_requests` 并记 `waiting_request_ids`；`write_report` 渲染 `manuscripts/D/d-research-<号>.md`，同时经 `doc_tools.record_research_report` 落 `documents`（`kind="research"`）。

D 不写证明、不写台账：给 F 的只是证明思路与依赖面参考；往 B 交 F/E 正文只递指针，传正文被 `agent_b/register_statement.py` 的 `D_POINTER_ONLY_REFUSAL` 拒成 `d_gives_manuscript_pointers_only`。D 派活点名自己登记的猜想必须带语境（`conj:`、`猜想 N` 等），裸六位号不算；`summon_many` 每个 target 单独受检（`dispatchpolicy.dispatch_text_problems`、`dispatchpolicy._dispatch_rows`）。

## 3. 分支 A：E 的数值与穷举

`run_experiment` 必填 `claim`、`claim_key`、`script_path`；`method` 取 `numeric`/`symbolic`/`exhaustive_search`；`method="formal"` 不归 E。脚本 stdout 必须有一行 `REPRO_RESULT: {…}`；`result` 取 `schema.EXPERIMENT_RESULTS` 的 `supports`/`refutes`/`inconclusive`。`refutes` 必须带非空 `counterexample`，否则当场拒收。实验留 `exit_code`（没跑成是 `None`，不是 0）与脚本原文 `out/exp-logs/exp-<号>.log`；成功一笔落 `experiments` 行、按证据档落手稿，并在同一事务处理 `conjectures` 行。

- `supports`：抬第 1 位证据（`cross_check`），最多到 `strong_conjecture`；到 `pre_theorem`/`theorem` 还要证明位与签。
- `refutes`：否决项，`derive_grade` 直接给「错误」先于任何抬档，可作 `counterexample`/`math_error` 放弃凭据。
- `inconclusive`：跑过没结论，不抬档。

穷举档要有搜索空间、`exhaustive=true`、覆盖与边界说明（`numericproof.exhaustion_problems`）。穷举手稿是 `manuscripts/E/e-proof-<稿号>.md`（三节），程序地址去实验行 `code_path` 读；没有 V 签整笔拒 `proof_needs_third_party_signature`，门槛 `v_vocab.EXHAUSTION_SIGN_STREAK_NEED` = 1。普通数值手稿是 `manuscripts/E/e-num-<稿号>.md`（`## 命题`+`## 数值结果`），`proof_text` 留空、`strong_conjecture`、不过 V；E 用 `E→B` 交稿。作废实验走 `verify.void_experiment`（替换链见 `CHAIN-FAULT-REPAIR.md`）。

## 4. 分支 B：F 的多轮攻坚

D 用循环形状 `summon`（`role="F"`）派 F（`conductor.summon` 工具只在 M 面，M 不能直召 F）。`create_plan` 写 `attack_plans`：`problem`、`problem_key`，可带 `for_question_id`、`subgoals`（`{sid, text, owner}`）、`budget`、`depth`；预算四键缺一不可：`max_rounds`、`max_parallel_subgoals`、`max_persist_attempts`、`max_depth`（否则 `budget_incomplete`）。计划归立它的 F 实例，状态取 `schema.ATTACK_STATUSES`：`open`、`attacking`、`supported_not_proved`、`stalled`、`resolved`、`abandoned`。

`step` 是唯一会推进会改计划的方法，接收 `plan_id` 与 `product`（`kind=proof`/`reduction`）。产物过形态闸后渲染成 `manuscripts/F/f-proof-<稿号>.md`，三节固定 `## 命题`/`## 证明`/`## 依赖`；`## 依赖` 由每步的 `cites` 渲染（引用原话 / `stmt:号` / 用在哪一步），引用须在册（`dependency_source_not_registered`），门槛 `pre_theorem` 及以上。已签稿就地改被 `manuscript_frozen` 拒；形态不过被 `proposition_form_refused` 拒。

`stalled`/`resolved`/`supported_not_proved` 只在稿已拿到 V 签（或无需签）时出现，未完工的计划不关；提前收场只能 `abandon_plan`（`math_error`/`difficulty`/`不再需要`，带凭据）。同一定理要几种证法就是几份稿，各送各的 V 签，B 收录成不同路径（`path_group` 由 B 分配）。F 写完自己派 V（`F→V`，只点 `proof_manuscript`，不传 `proof_no`）；拿到签后把稿路径与 `v_sign` 交 D，由 D 携带给 B（`F→B` 已撤）。

## 5. V：两态、计票与签发

`verify_proof` 把证明按写成后的样子整体重读，只接受 `manuscripts/F/f-proof-*`、`B/b-proof-*`、`E/e-proof-*`。结论只有两态（`v_vocab.VERDICTS`）：`成立` 时 findings 为空；`有毛病` 时每条 finding 带步号与依据，类别取 `v_vocab.FAULT_KINDS` 的 `math`/`procedural`/`style`/`contract`。

- 在册命题：`verifications/<命题号>.jsonl` 追加验证行；在册必须带 `proof_manuscript`，只给内联 `proof_text` 拒 `proof_text_needs_a_manuscript`。
- 未在册档：`verifications/pending/<正文sha>.jsonl`（`statement_id` 为空）并写 `out/vsigns/<正文sha>.json` 信封。`artifact_sha` 是 `proof_sha256`，不是 `.md` 字节 sha。
- 计票不在 V：收方秘书 `secretary_sign.py::SignMixin.decide_sign_issuance` 现数同一份正文（稿路径 + 正文 sha）跨 `review_call` 累计的 clean 断言，达门槛且轴 clean 才落签；任一 fault 立即终止累计。F/B 门槛是 `v_vocab.SIGN_STREAK_NEED`（缺省 3，可改 1/2/3）；E 穷举是 1。台账读不到 `checked=False`，不发签。
- `proof_no` 退场：`verify_proof` 与签文件都不接收、不写、不读 `proof_no`；号只在 `statements`，读侧按稿路径 / 正文 sha 反查。

## 6. B：把证据变成可引用的行

B 是 `statements`/`dependencies` 的唯一写者（经 `secretary.record_statement`）。新命题走 `register_statement`（或 `ingest_manuscript(mode="register")`）；在册回填走 `ingest_manuscript(mode="apply", target_stmt_id=…, cells=[…])`；B 自己的稿先 `land_manuscript` 落成 `manuscripts/B/b-proof-<B稿号>.md`。登记时同一事务写 `bits`（`evidencebits.bits_of`）；等级由 `derive_grade` 现算：`concept` → `not_applicable`；有证伪凭据 → 「错误」；有证明位且（Lean `verified` 或穷举证书）→ `theorem`；有证明位且 `reviewed`（V 签）→ `pre_theorem`；只有数值位 → `strong_conjecture`；否则 `conjecture`。

文献来源命题要有 `source_lit_id`/`page_range`；`origin="own_result"` 要有 `doc_id` 或 `line_range`；缺 `proof_text` 得 `missing_proof_text`，坏号得 `bad_id`；`quote_verified` 非 `True` 必须给 `quote_reason`。先签后登记：签行 `statement_id` 为空；登记后 `vsigns.pending_sign_covers` 按同一签的 `review_call` 与 `proof_sha256` 补覆盖，`vsigns.registered_proof_slot_of_body` 按正文 sha 找唯一登记槽，`obligations.registration_gap` 据此回落为已收录（读不出即 `checked=False`）。

概念/定义同路但更严：`origin` 只有 `external_lit`/`own_result`，自造须 `self_authored=True`（否则 `concept_origin_refused`）；同一性判不了是 `concept_identity_unjudged`。概念要有良定义证明（B 稿 → V 签 → `ingest_manuscript(target_stmt_id=<概念号>, cells=["proof_text"])`）。被映射命题证明引用的 active 概念必须有 `kind="definition"` 映射行覆盖，否则 `definitioncoverage.blocking` 为真、`write_mapping` 拒写；缺定义由 G 召 D 生产。

## 7. C 的位置

C 只读、无出边；报告型动作（含 `proof_chain`）落 `analysis_reports` 与 `manuscripts/C/c-analysis-<号>.md`，查询型不落表。D 读 `analysis_reports.summary` 作第一入口；M、B、G、L 都可派 C。`proof_chain` 的 `payload.suggestions`（`detour`/`too_hard`）必须带 `proposed_statement`、`replaces`、`readings`、`why`，是否立项由 D/M 判断；C 的缺口否决读 `quote_verified`，显式开 `gaps(submit_requests=true)` 才提交检索请求。

## 8. 结束与下一步

签落定并收录成功 ⇒ 命题可按 `pre_theorem` 或 `theorem` 被引用（`CHAIN-PAPER-AND-REVIEW.md`）。判 `有毛病` ⇒ `CHAIN-FAULT-REPAIR.md`；已签但正文不清楚 ⇒ `CHAIN-OPTIMIZE.md`；缺外部证据 ⇒ `CHAIN-RETRIEVAL.md`。放弃命题须过独立必要性判定（`no_longer_needed` 对有成立签或仍被引用的不得用）。

## 9. 源码

- 动作与派活：`specs/d.py::ACTIONS`、`specs/e.py::ACTIONS`、`specs/f.py::ACTIONS`、`specs/b.py::ACTIONS`、`tools/research_tools.py::LEGAL_TRANSITIONS`、`agent_d/_support.py::analyze_gaps`、`dispatchpolicy.py::dispatch_text_problems`
- E/F 与等级：`schema.py::EXPERIMENT_RESULTS`、`schema.py::ATTACK_STATUSES`、`planabandon.py::PLAN_ABANDON_REASONS`、`evidencebits.py::derive_grade`
- 签与定义：`v_vocab.py::VERDICTS`、`v_vocab.py::SIGN_STREAK_NEED`、`secretary_sign.py::SignMixin.decide_sign_issuance`、`vsigns.py::pending_sign_covers`、`vsigns.py::registered_proof_slot_of_body`、`obligations.py::registration_gap`
