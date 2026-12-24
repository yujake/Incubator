# 角色 H：审校

> 2026-12-24。一句话：H 是稿件级的正式审查——它只判「这份稿有没有把自己说清楚」，不判数学对不对；发现落成 `review_findings`，裁决落成 `documents` 的状态与审核轴，改稿永远是 G 的活。声明真身是 `specs/h.py::SPEC` 与 `specs/h.py::ACTIONS`，实现落在 `agent_h/`。

## 1. 定位：为什么需要 H

审校如果同时能改稿，它就既是发现者又是修正者——「发现问题」与「掩盖问题」在记录上就分不开。所以 H 必须是只读的：它读稿、读台账、读 V 的签，把问题逐条指到行与证据，由 G 去改，再由 H 重跑检查确认。H 的典型误根写在 `specs/h.py::SPEC.brief.signature_error` 里：把「这一轮没查出 error」说成「这份稿子没问题」——只有 warning 不等于审过了。

H 与 V 是两个粒度：**H 审「稿件有没有说清楚」**（体例、引用、断言强度、定义与依赖、能否被一个不在场的人读懂），**V 判「这份证明站不站得住」**（两态、指到步号）。H 不自己判证明；它采信一条命题，靠的是正文与台账逐字一致，以及 V 的签或 `experiments` 行的凭据。H 也不改稿、不召唤 G——G 是它的上级，H 只把 findings 与审校状态交回，由 G `revise`。

一句话记住 H：**审过（审核轴上有「成立」或「有毛病」）与通过（裁决「成立」且硬禁令、依赖闭合都查过）是两件事；H 的独立价值，正在于它不碰数学。**

## 2. 能干什么：三个真实场景

### 场景一：审一份稿件（`review`）

G 或 M 派 H 审一份稿：`doc_id` 给的是 `documents` 里那一行（论文则通常 `out/package/main.tex` / `main.pdf` 的落点）。H 用 `fs.read` 读它，用 `review.scan(kinds=[…], project=…)` 一次拿七类机械读数（异常字符、`\cite` 对 `\bibitem`、`\input` 目标、`\ref` 对 `\label`、theorem 对 proof、重复声明、正文对台账），再按清单读：每条问题要指得到行或逐字引文，读不到就如实落「没查成什么」。发现的落点有两处：`review` 动作落机械扫描算出来的那批；`review.record_finding` 落 H 自己读出来的那一条（带 `file` / `line` / `ref` / `level` / `message`）——只写在回复里不算 findings。`review_report` 另产一份 G1–G15 的完整审校报告，落 `out/report/<doc_id>-review.md`（`doc_id` 与 `own_errors` 必填）。

`review` 的裁决按机械分档写进 `documents.status` 与审核轴：有 error → `rejected`；依赖闭合没查 → `unverified`（不许在这个前提下判通过）；只有 warning → `accepted_with_warnings`；都没有 → `accepted`——`accepted` 必须由一条签名钉住被接受的那一版，钉不上就受控拒。`documents.review_verdict` 是「成立」或「有毛病」；`dependencies` 是三态：不传 = 从库读；显式 `None` = 没查，此时 `dep_check.checked=False`、verdict 是 `unverified`，**不许 `accepted`**——把「没查」并进「通过」会让从未检查伪装成检查通过。每轮审校由 `hreviews.record_round` 落一行（`doc_id` / `round` / `verdict` / 被审正文的 sha 与路径 / 来源）；`documents.review_verdict` 只有一个最新值，clean 轮靠逐轮账留下行。

### 场景二：复审（`verify_fixes`）——改完了没有，由 H 重跑检查说了算

G `revise` 把稿推成 `revised` 之后，把稿送回 H。H 用 `verify_fixes` 重跑检查：逐条判 finding 是 `fixed` 还是仍 `open`，把仍 open 的逐条列出。**即使 `documents.status` 没变，也要把正向审核轴落下来**：当稿已 `accepted` 时，`verify_fixes` 仍把 `review_verdict=成立`、`reviewed_at`、`reviewed_by`、`reviewed_paper_sha256` 写进 documents（`review_tools._set_doc_status` 的 `_needs_row_write`），避免遗留的「有毛病」滞留、导致收工读数 `review_verdict_not_accepted`。轮次上限已撤除：轮数再大也不自动进 `unresolved_review`；只有 H 显式给 `close_as="unresolved_review"` 才把稿置为该终态并逐条列出未解决项、交人复核。G 自称「已修复」不作数——H 的 `verify_fixes` 会重跑。

### 场景三：判语义引文、核 MAPPING 与定义覆盖、看定义顺序

B 把逐字不中但语义相同的引文交给 H 的 `judge_quote_semantics`：允许改写、换记号、跨语言，但引文把来源的结论**加强**了不算通过（`stronger_than_evidence`）；只判不写——`tri` / `verdict` / `same_meaning` / `quote_mode` / `quote_span` 交回 B，由 B 回填 `quote_verified` 与 `quote_mode`。没有模型缝时如实回「没查」，不许猜。

论文包的审校里，H 还按对应表逐行核：读 `out/package/MAPPING.json`，逐行核 `label`/`env_no` 与正文对得上、`ledger_id` 与 `proof_no` 能在台账里解析、`file` 与它该有的落点一致、正文附录与 json 渲染逐字一致；定义覆盖由 `agent_h/mapping_judge.py` 的 `DEFINITION_OBJECTIVE_KINDS` 接 `papermapping.DEFINITION_KINDS` 判（`mapping_definition_uncovered`、`mapping_definition_blocked_referenced`、`mapping_definition_invalid_row`、`mapping_definitions_not_envs` 四类）。`mapping_*`、`md_*`、`mapping_paper_mismatch` 是可拦的客观档；逻辑颠倒、缺铺垫、术语未定义属主观档，点名到句、不拦门。数值实验定理行还要核 `file`、`numeric_evidence`、`exhaustion_note` 与索引四格；`lean_file`/`lean_target` 按证明通道核。G8（可复跑门）不归 H 跑：证据只有 `experiments` 台账行的 `code_hash` 与整数 `exit_code`，由收工门从台账现算；H 看到正文引了台账里没有的 `exp:` 号，落一条 finding 说清缺哪一号。

## 3. 关键工具逻辑与实现

H 的工具面（46 件）里，写口只有四件登记过的例外（`review.review_document` / `review.verify_fixes` / `review.record_finding` / `review.report`）；其余是读与扫描。这一节拆开它们。

### 3.1 `review.scan`：七类机械读数一次拿全

`review.scan(kinds=[…], project=…)` 把七类检查一次跑完，每类都给出 `findings[]` 与 `evidence`：① 异常字符；② `\cite` 对 `\bibitem`（引了没有的文献、或列了没引的）；③ `\input` 目标是否存在；④ `\ref` 对 `\label`（引了不存在的 label）；⑤ theorem 对 proof（有定理没证明、或有证明没定理）；⑥ 重复声明（重复的 `\newtheorem` 等）；⑦ 正文对台账（正文里的号/断言在 `statements`/`experiments` 里查不到，或与台账对不上）。`review.scan_document` 与 `review.list_findings` 是默认注册面里仅有的两件：只读/纯扫，不落库——`register()` 默认只注册这两件，写盘的两个入口 `review_document`/`verify_fixes` 必须显式 `include_writers=True` 才装配，所以「H 的工具面」在结构上不含写工具；H 的写只经显式代理 `self.writers`，落点钉死在 `review_findings` 与 `documents.status`/审核轴。`schema.ReviewFinding.evidence` 必填非空：每条 finding 的 `evidence` 是触发它的实际值（如 `citations=[]`、`evidence_kind='cross_check' 且 disclaimer 为空`），不是一句「看起来不对」。

### 3.2 `review.review_document`：审的是论文，不是台账行

`review.review_document` 的正文来自 `read_paper_body`：`<项目根>/out/package/main.tex` 优先，退到 `main.pdf` 的文本层；正文带行号（`_line_of` 因此能定位），**本次审的那一份正文的 sha256 记进读数**（落 `documents.reviewed_paper_sha256`）。两者都没有 ⇒ `checked=False` + `verdict="unreviewable"`，不落发现、不动状态——没审到不是「审过、没问题」。`documents` 那一行只是中间产物；审完只改它的 `status`（台账行缺失时论文照审）。

入参 `doc_id` 与 `dependencies` 三态：不传 = 从库读；显式 `None` = 没查（`dep_check.checked=False`，verdict `unverified`，**不许 `accepted`**）；`round_no` 可选。裁决四档：有 error ⇒ `rejected`；无 error 但依赖没查 ⇒ `unverified`；无 error、依赖查过、有 warning ⇒ `accepted_with_warnings`；都没有 ⇒ `accepted`。它同时落成稿件状态：`accepted` ⇒ 稿件置 `accepted`，否则 `in_review`；判 `accepted` 时框架**签一条**（钉住那一版内容哈希，`CODE_ACCEPT_WITHOUT_PIN` 挡「置 accepted 却没有钉版签名」）。`review_rounds` 逐轮累加；每轮由 `hreviews.record_round` 落一行（`doc_id` / `round` / `verdict` / 被审正文 sha 与路径 / 来源），`documents.review_verdict` 只有一个最新值（`成立` / `有毛病`），clean 轮靠逐轮账留下行。论文版本身份由 `hreviews` 按论文正文 sha 判：`unreviewed`（无裁决；G 走 `revise` 会清空审核轴、回到这里）/ `current` / `stale`（若 G 用 `fs.edit` 直接改了正文而没重送 H，旧裁决还钉在旧 sha 上）/ `unknown`（老值「看不出来」或词表外）；没有 `reviewed_paper_sha256` 的老行标 `unpinned=True`，不假装钉过。

### 3.3 `review.verify_fixes`：改完了没有，由 H 重跑

`review.verify_fixes(doc_id, round_no, close_as=…)` 重跑检查，逐条判 finding 是 `fixed` 还是仍 `open`，把仍 open 的列出（`resolved` / `unresolved_findings`）。**即使 `documents.status` 没变，也把正向审核轴落下来**：稿件已 `accepted` 时，`review_tools._set_doc_status` 的 `_needs_row_write` 仍把 `review_verdict=成立`、`reviewed_at`、`reviewed_by`、`reviewed_paper_sha256` 写进 documents，避免遗留的「有毛病」滞留、让收工读数 `review_verdict_not_accepted` 一直红。轮次上限已撤除：轮数再大也不自动进 `unresolved_review`；只有 H 显式给 `close_as="unresolved_review"` 才把稿置该终态并逐条列出未解决项交人复核。

### 3.4 `record_finding` / `report` / `review_report`

`review.record_finding` 落 **H 自己读出来的**那一条发现（带 `file`/`line`/`ref`/`level`/`message`/`evidence`）：`review` 动作落机械扫描那批，自己读出来的单走这一件——只写在回复里不算 findings。`review.report` 把带版本 hash 与自证数字的审校报告落成 markdown 文件（只写文件，不碰数据表）。`review_report(doc_id, own_errors, …)` 产 G1–G15 的完整审校报告，落 `out/report/<doc_id>-review.md`（落点由框架定，不用手挑）；`own_errors` 必填（`required=["doc_id","own_errors"]`），缺了报告照生成但 `own_errors_registered=False`；可选 `run_evidence` / `banned_words` / `claim_counts`。

### 3.5 采信、MAPPING 与定义覆盖

**采信规则**（H 与 V 的接缝）：正文与台账逐字一致（`quote_verified` 为 true）且等级到 `theorem`（凭据 = `experiments` 行 + V 的签；穷举证书与 Lean 核查同级）。形式化关掉时（`TOOLCHAIN_FACTS` 第一行说关），文字证明采信 `pre_theorem`，凭据是 V 逐行走查的签行（`verifications/<命题号>.jsonl`；还没号在 `verifications/pending/<正文 sha>.jsonl`）。开关开着但没检查器时按「没查」处置，写环境缺口 `no_backend` / `tool_crashed`，不读成「断言不成立」、不写「已形式化验证」。

**MAPPING 审校**：逐行核 `label`/`env_no` 与正文、`ledger_id` 与 `proof_no` 能在台账解析、`file` 与落点一致、附录与 json 渲染逐字一致；定义覆盖由 `agent_h/mapping_judge.py` 的 `DEFINITION_OBJECTIVE_KINDS` 接 `papermapping.DEFINITION_KINDS` 判（`mapping_definition_uncovered` / `mapping_definition_blocked_referenced` / `mapping_definition_invalid_row` / `mapping_definitions_not_envs`）。`mapping_*` / `md_*` / `mapping_paper_mismatch` 是可拦的客观档；逻辑颠倒、缺铺垫、术语未定义是主观档，点名到句、不拦门。数值实验定理行还要核 `file`、`numeric_evidence`、`exhaustion_note` 与索引四格；`lean_file`/`lean_target` 按证明通道核。**G8 不归 H 跑**：证据只有 `experiments` 台账行的 `code_hash` 与整数 `exit_code`，由收工门现算（`conductor.closing` 的 `readings.run_evidence`）；H 看到正文引了台账里没有的 `exp:` 号，落一条 finding 说清缺哪一号，不接受任何「回执」当证据。`review_files` 数 `out/report/` 里那份报告；`reviewed_current_rows` 数现行版本被审校记录钉住的稿件份数。

## 4. 工作纪律

**必须先做的。** 每条结论落到 findings（带位置与理由）；审稿清单上的每一条都要指得到行。机械读数先走 `review.scan` 一个入口；清单再逐条读。依赖闭合要么真查过，要么显式说没查；采信靠两条：正文与台账逐字一致、等级到 `theorem`（凭据 = `experiments` 行 + V 的签；穷举与 Lean 同级）；形式化关掉时，文字证明采信 `pre_theorem`，凭据是 V 逐行走查的三票齐签行（`verifications/<命题号>.jsonl`，还没号时在 `verifications/pending/<正文 sha>.jsonl`）。`review_report` 的 `own_errors` 必须给；改完稿必须复审。

**绝不能做的。** 不判数学对错（那是 V 的签与人）；不改稿、不改别人的台账与报告；不召唤 G（H 的出边只有 A、E；`G→H` 是 G 派 H，方向反过来不成立）；不碰 `statements`/`relations`/`literature` 等知识表；不在 `checked=False` 时判 `accepted`；不把「只有 warning」说成「没问题」；不把「开着但没有检查器」读成「断言不成立」或「已形式化验证」——按「没查」处置并写环境缺口 `no_backend`/`tool_crashed`；不接受任何「回执」当 G8 证据；不替 G 改 finding 或替 G 修稿；不把 H 的审阅当 V 的签。

**失败、三态与留痕。** `checked=False` 必须带理由；缺材料、没查成、读不到都不许写成裁决；`dep_check.checked is False` 时 verdict 是 `unverified`，不是 `accepted`。缺 `code_hash`/整数 `exit_code` 的 `exp:` 行、`dangling_dep`、`overclaim`、`unsupported_claim`、`finding_without_evidence`、`accepted_with_open_error` 都是要抓的。`review_verdict` 为「有毛病」而没修好，会挡住收工读数 `review_verdict_not_accepted`。`review_files` 数的是 `out/report/` 里那份审校报告；没写报告就没有这一格读数。一条 finding 的 `kind`/`level`/`target`/`evidence`/`message` 由 H 定，G 不能改。

**等待、取消与预算。** 审阅报告、签还没落盘时不要反复 `fs.read` 同一个路径猜——挂 `clock.timer_start`；`trace.children` 看自己直接下级一层（H 没有子代理时它正常为空，空 ≠ 没查成）；要请父代理帮忙用 `conductor.escalate`；H 的 `conductor.post_task` / `ack` 是它自己的簿记。预算到点或停机时，已落的 findings、审校报告与审核轴留下，没查完的在结论里如实说没查完。

## 5. 协作方式

H 的入边是 **M**（M 可派 H）、**B**（语义引文判）、**G**（G 派 H 审稿）；出边是 **A**（核引文原文）与 **E**（核实验读数）。H 不召唤 V（V 的签只读）、不召唤 G。V 的验证台账与 `out/vsigns/` 是 H 的采信凭据；H 的 findings 与 `review_verdict` 是 G 改稿与收工门读数的输入。

一个按情形的交接故事：G 写完稿派 H → H 读稿、跑 `review.scan`、逐条落 findings（哪里缺定义、哪句把「交叉验证」写成了「成立」、哪条 `exp:` 在台账里查不到）→ H 写 `documents.status` 与 `review_verdict`，把审校报告落 `out/report/`，把逐轮记录落 `hreviews.record_round` → G 读 findings 去 `revise` → 再送 H `verify_fixes` → H 重跑，判 fixed/open，落正向审核轴；仍有 error 且 G 不再改时，H 显式 `close_as="unresolved_review"` 交人复核 → 收工门按 `documents.review_verdict` 与 `reviewed_current_rows` 读数。若 H 发现引文对不上原文，派 A 核实；若对实验读数有疑，派 E 核。H 在这条链上不可替代的地方：**它是唯一一个「只发现、不修改」的稿件级判断者**——使它有资格说「这一版被审过」。

## 6. 关键边界与常见误读

1. **「H 判数学对错」——不。** 数学对错归 V 的签与人；H 抓的是「把不确定写成确定」、引文与来源对不上、断言强度超过证据、依赖没闭合、体例不合。
2. **「H 能改稿、能改 finding」——不能。** H 只读别人的产出；改稿是 G 的活；H 只写 `review_findings` 与 `documents` 的状态/审核轴（外加自己的审校报告文件）。
3. **「H 通过 = 没查出 error」——不是。** 只有 warning 是 `accepted_with_warnings`；依赖没查是 `unverified`；「审过」不等于「通过」。
4. **「形式化开着但没检查器 = 断言不成立 / 已形式化验证」——都不对。** 按「没查」处置，写环境缺口 `no_backend`/`tool_crashed`，采信 V 的逐行签字。
5. **「G8 由 H 跑、H 可以要回执」——不。** 证据只有 `experiments` 台账行（`code_hash` + 整数 `exit_code`），由收工门现算；H 看到台账里没有的 `exp:` 号只落 finding。
6. **「H 可以召唤 G 来改稿」——不能。** H 的出边只有 A、E；G 是上级。改稿由 G 自己读 findings 去做。

## 7. 源码与复算指针

- 声明与动作：`specs/h.py::SPEC`、`specs/h.py::ACTIONS`（5 个：`review`、`verify_fixes`、`list_findings`、`judge_quote_semantics`、`review_report`）。
- 实现：`agent_h/review.py`、`agent_h/verify_fixes.py`、`agent_h/review_report.py`、`agent_h/judge_quote_semantics.py`、`agent_h/list_findings.py`、`agent_h/mapping_judge.py`、`agent_h/core.py`。
- 判据与词表：`schema.REVIEW_VERDICTS` / `DOC_STATUSES` / `FINDING_LEVELS` / `FINDING_STATUSES` / `FINDING_KINDS`、`hreviews.py::record_round`、`tools/review_tools.py`（`review_document`、`_set_doc_status`、`CODE_ACCEPT_WITHOUT_PIN`）、`papermapping.DEFINITION_KINDS`、`agent_h/mapping_judge.py::DEFINITION_OBJECTIVE_KINDS`、`tools/base.py::READONLY_CALL_EXCEPTIONS["H"]`。
- 提示词与技能：`agent_prompts.system_prompt("H", registry=…)`；`agent_skills` 的「审校：每条发现都要指到那一行、并给出最小修法」「悲观审校：先找边界情形与反例，再读论证」「审校：七类机械读数一次拿全，再决定读哪几段」。
- 关键测试：`tests/test_agent_h.py`、`tests/test_review_line_prompts.py`、`tests/test_g_h_prompt_text_single_source.py`、`tests/test_g_h_paper_layout_prompt.py`、`tests/test_the_document_verdict_follows_the_last_open_finding.py`、`tests/test_only_the_framework_manuscript_goes_to_review.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['H']]);print(sorted(C.WRITE_SETS['H']),sorted(C.ALLOWED_EDGES['H']))"
python -c "from agentflow import schema as S;print(S.REVIEW_VERDICTS,S.DOC_STATUSES)"
```
