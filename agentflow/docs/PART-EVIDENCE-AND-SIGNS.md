# 证据与签：一条断言怎样走到 proof 级

## 0. 目的与三层结构

系统要回答的问题不是「模型说得对不对」，而是「这句话凭什么可以当依据」。做法是把「信」拆成可核的三层：

1. **证据位**（`evidencebits.py` 的五元位 `numeric` / `proof` / `reviewed` / `formal` / `audited`）：每格由固定的 owner 填，写侧只写状态，读侧现算；
2. **等级**（`evidencebits.derive_grade`）：由五元位机械派生，任何角色都不许自报等级；
3. **签**（`vsigns.py`）：V 对**一份正文的 sha** 签「成立」，签文件与台账各有落点；收工门只认能够复算到这一份正文的签。

贯穿这三层的一条不变式是：**结论 + 它依据的那一份正文的指纹**。正文改了，sha 就变，旧签不自动继承到新正文；sha 对不上、读不出来、签被撤掉，都属于「当前没有有效签」，而不是「以前签过」。

## 1. 五元位与等级

五元位的身分与凭据（`evidencebits.BIT_OWNERS`）：

| 位 | 名字 | owner | 凭据 | 读到什么算数 |
|---|---|---|---|---|
| 1 | `numeric` | E | 数值/穷举实验行 | `verified`：`experiments` 有对应行；若带 `certificate` 标记，须是穷举证书（`numericproof.is_exhaustion_proof`） |
| 2 | `proof` | F | 证明正文/证明过程 | 有 `proof` 或 `proof_process`；文献引用命题则凭逐字回验过的引文 |
| 3 | `reviewed` | V | V 的签 | `reviewed=true` 才算；引用命题的文献占位签**不**翻这一位 |
| 4 | `formal` | L | Lean 检查 | 逐路径 `{证明号: 状态}`，`verified` 才算；`stale` 只在读侧出现 |
| 5 | `audited` | H | 审校 | `audited=true` 只追加「已过正式审查」的徽标，不改变等级 |

第 4 位的 owner 是 L 而不是 E：`formal` 那一行只由 `formal.record` 落（`recorded_by="agent-L"`）；E 的 `run_experiment(method="formal")` 一律受控拒并指回 L。

等级（`evidencebits.GRADES`，由弱到强）：

| 等级 | 条件（`derive_grade`） | 含义 |
|---|---|---|
| `conjecture` | 没有达标凭据 | 猜想 |
| `strong_conjecture` | 第 1 位 `verified`（普通数值实验支撑） | 强猜想 |
| `pre_theorem` | 第 2 位真 ∧ 第 3 位真 | 有证明过程且 V 签过，但没有机器可核凭据 |
| `theorem` | 第 2 位真 ∧（第 4 位任一形式化路径 `verified` ∨ 第 1 位是穷举证书且 `verified`） | 正式定理；Lean 与穷举同级 |

几条例外：

- `kind="concept"` 短路为 `not_applicable`，概念不参与等级链；`definition` 照常走等级链（既有口径）。
- `bits.evidence.refutation_sign` 合规，或 `voided_by.kind` 属证伪凭据族，等级直接是「错误」——它先于五元位，任何真签/形式化/穷举都不能把「错误」抬回来。
- 被证伪之外的其他作废，等级清零回 `conjecture`（`cascade` 等）。
- 文献引用命题（`origin="external_lit"` + `quote_verified=True`）第 2 位凭据是文献代号，但第 3 位仍是假；因此最多到「猜想」，要升档须重写并拿正常 V 签。
- `kind`（命题种类：theorem/lemma/…/concept）与 `grade` 是两根轴，互不冒充；`kind_following_grade` 凭盘上三路依据把 `conjecture` 抬成 `theorem`/`lemma`：成立的 V 签（含可认领的 pending 签）、`bits.evidence.formal_by_proof` 某条 verified、或调用方已判的 `signed_via`；纯形式化 verified 即使没有 V 签也升（与 `derive_grade` 的 `theorem` 口径一致）。

## 2. 引文回验：三态与五档

写侧 `quoteverify.check_quote` 是纯文本比对，返回 True / False / None（还没查）。「通过」分两档，方式写在 `quote_mode`：

- `verbatim`：逐字命中（`quote_span` 记 `p{页}:norm[起:止]`）；
- `semantic`：H 的 `review.judge_quote_semantics` 判「引文与来源说同一件事」，允许改写、换记号、跨语言；要求 `quote_call_sha256` 记下是哪一次判的；「结论强于引文」仍判不通过。

读侧 `evidencebits.quote_state` 是唯一读口径，五个值：`verbatim` / `semantic` / `mismatch` / `unchecked` / `no_evidence`。`quote_state` 的规则是：`quote_verified is True` 却没有可复算的 `quote_span`（语义档还要 `quote_call_sha256`）⇒ `no_evidence`；方式词表外 ⇒ `unchecked`。`no_evidence` 绝不按「通过」算，引用学分（`clean_statement_ids`）与收工门的 `quote_verified_rows` 都不给它。因此「说通过却说不清核了哪一段」在盘上是读得出来的，而不是一个布尔 true 顶过去。

`no_source` 四态（`quoteevidence.no_source_state`）另管「引到的来源在不在库」：有出处有原文 / 有出处无原文 / 无出处 / 不适用，四档分开。

## 3. V 的三转与发签

### 3.1 三转是一次调用内的独立重读

一次 `V.verify_proof` 对**同一份正文**连判 `review_pass_bound()` 轮，它现读 `v_vocab.SIGN_STREAK_NEED`（缺省 3）。每一轮都是独立重读：提问尾部追加「这是同一份证明的第 n 次独立重读」。判词只有两态：`clean`（成立）或 `fault`（有毛病，逐条指到步号）；`fault` 立即终止并打回，不签，也不给后续轮次凑票的机会。

计数单位是「同一份正文」（稿路径 + 正文 sha），按时间**跨送审**累计（`sign_counting.count_registered` → `count_manuscript_history`）。同一 `review_call` 内 `review_pass=1..need` 连续 clean 为一趟；台帐里的 `review_call` / `review_pass` 是身份，历史遗留的、没有这两格的行只作历史读数，不参与新签判断。同一个正文如果出现过站得住的 fault，后续新送审的 clean 行记作废（`v_streak.void_after_rejection`），计数停在 0。

### 3.2 need 的分档

- F / B 的证明：`SIGN_STREAK_NEED`，缺省 3；
- E 的穷举证据：`EXHAUSTION_SIGN_STREAK_NEED = 1`（「实验侧报告不承重，承重的是程序」；E 那条路只判一轮就够）；
- 机械会审（`exhaustionreport.review`）的判词在 `sign_counting` 里整组只算 1 轮，因此 E 的 need=1 下够，F/B 的 need=3 下永远不够。

### 3.3 系统计数与秘书判定

发签权在 V 的秘书，不在 V 自己：「这一签发不发」由 `secretary_sign.decide_sign_issuance` 定，它是 `sign_counting` 从台账现数的结果，**不再问模型**。判据只有一层：同一份正文的秘书断言（`secretary_judge.axis` 的 clean / fault）累计到门槛，且这一签的轴为 clean，且没有任何历史 fault。V 自己写的 `verdict` 字面不参与这一判定；`within_call`（调用方自报第几轮）只是读数，不改变发不发签。没有 V 的秘书、台账读不成、坏 JSON ⇒ `checked=False` 且不发签（fail-closed），不许折成「可以签」。

#### 3.3.1 门槛可配：`sign.streak_need`

缺省 3，可设为 **1 / 2 / 3**（`settings.sign_streak_need()`）：先看环境变量 `AGENTFLOW_SIGN_STREAK_NEED`，再看设置文件 `sign.streak_need`，都没有回缺省 3；留空也算没设；非法值当场 `ValueError`，不静默回退。该值在导入时由 `v_vocab._resolve_sign_streak_need()` 求一次并存成 `SIGN_STREAK_NEED`，所以**改完要重开进程**才生效。

### 3.4 签文件、信封与落签

签文件写在 `out/vsigns/<artifact_sha>.json`，`schema="vsign/1"`。身份两样：`artifact_sha`（正文 sha，与台账 `proof_sha256` 同一把尺）与 `artifact_path`（稿路径）；另记 `verdict="成立"`、`streak`、`need`、`counted_by="sign_counting"`、`decided_by="secretary_judge"`、`count_unit`、`count`、`passes`（逐转的 `review_call`/`review_pass`/`objection`）、`objections`、`at`、`written_by`、`envelope`。签文件**不写 `proof_no`**：号只在台账；旧签里的 `proof_no`/`statement_id` 只作读数、不据此认签。`out/vsigns/issued.json` 是派生索引，可从签文件重算（`vsigns.rebuild_index`）。

一稿一签：同一份正文已存在且逐字相同 ⇒ `idempotent`；已存在而内容不同 ⇒ `conflict`，不覆盖（覆盖会抹掉「先签后不认」的历史）。`by` 只认收方秘书 `secretary:F` / `secretary:B` / `secretary:E`；`written_by` 与信封 `to` 记它。**颁发与落签是两半**：`issue` 只写签文件与归档；手稿头的 `- V 签：` 块与台账那一格由收方秘书的 `vsigns.land` 落（`secretary:F` 落 F 稿与 F 的台账，`secretary:B` 落 B 稿，`secretary:E` 落 E 的穷举稿）。签成一笔也会触发 `manuscriptsubmission.mark_sign_submitted` 把稿置为「已提交」。

### 3.5 三种稿的签路径

- **F 稿**：F 的 `step(product=…)` 把证明落成 `manuscripts/F/f-proof-<F稿号>.md`；B 或 M 派 V 用 `verify_proof(proof_manuscript=…)` 送审；三转干净、秘书判发后签块写回稿、F 的台账落 `reviewed_by_proof`。命题入册由 B 的 `register_statement` / `ingest_manuscript` 完成。
- **B 稿**（改写/优化/证伪）：改已签稿须先走 `own.open_polish_copy` 复制成 B 号副本（源稿只读），改完重新送 V；证伪稿同样走 B 号稿 + 证伪形态的 V 签，再由 `own.refute_by_sign` 走证伪通道。
- **E 的穷举证据**：`run_experiment(method="exhaustive_search")` 落 `experiments` 行，机械会审 `exhaustionreport.review` 出判词；`need=1`，落地由 E 的秘书。穷举证书与 Lean 同级：`theorem` = proof + 穷举证书（`numericproof.is_exhaustion_proof`、`exhaustion_backing`）。

## 4. 穷举与 Lean

- **穷举**：E 的 `run_experiment` 只负责跑与登记，`method` 三档 `numeric` / `symbolic` / `exhaustive_search`；证据等级由凭据机械约束，不由脚本自报。会审自检（`exhaustionreport.review`）与 `v_vocab.EXHAUSTION_SIGN_STREAK_NEED=1` 使穷举证成一档可机器复核的凭据。`bits.evidence.numeric.certificate` 标记它，`numericproof` 读侧认它是不是「穷尽了整个论域」；普通数值抽样只能抬到 `strong_conjecture`。
- **Lean**：L 的三件工具 `formal.formalize`（写源码、运行检查、读覆盖） / `formal.check_formal`（只跑） / `formal.record`（把一次检查登记成 `experiments` 的 `method="formal"` 行）。`formalize` 对忠实复述有可核读数：源码里每一步用 `-- step <k>` 标出，假设用 `-- assume …`；漏步或 sorry ⇒ 结论只能 `unknown`。`record` 现跑检查器并核对调用方读数，不一致受控拒 `reading_mismatch`；它不动 `statements`，命题升档仍要 V 的签。第 4 位 `formal` 是一条逐路径的 `{证明号: 状态}` 表；`verified` 才是真，`stale`（验过但现行正文已变）只在读侧出现。Lean 开关缺省关；关时 `formal.*` 不装配、L 不可见（`leanscope`），`theorem` 通常只能靠穷举证书或停在 `pre_theorem`。**Lean 或缺省开关都不改变「文本证明 + V 签 = `pre_theorem`」这条常态**。

## 5. 写侧闸、读回与复算

- **写侧闸**：`vsigns.issue` 在写任何字节之前核门槛、格式（`sign_file_problems`）、台账背书（`sign_ledger_backing`，三态四档）、一稿一签、且 `streak >= need`；任何一项不过 ⇒ 零字节。`sign_object_gate` 判「这一签该不该存在」。签格式不对的旧签不拿来自证，读侧报 `malformed_sign_file`。
- **读回**：`vsigns.sign_reading` 是「有没有签、签的是哪一版」的唯一读口径；`credential_reading` / `_recomputable` 复算到正本；`bits_after_sign` 是唯一认签口（把签的 `reviewed` 位翻真，pending 只认领一次）。
- **`optimized_by_proof` / `hard_to_prove`**：B 对已签稿的改写只有「洗过并重新签在现行正文上」才记 true；`optimized_state` 四档 `true` / `false` / `not_recorded` / `hard_to_prove`，读侧用 `optimized_signature` / `optimized_standing` 按正文 sha 对拍现行签，说得出口才算。
- **`verify_all`**：`verify.verify_all` 做跨表不变量（编号连续、计数器、引用、证据位、稿与签的载体等），`--deep` 另做引文复核。它默认快、可随时跑。

## 6. 秘书与 `verify_fixes`

**秘书**（`secretary.py`）不是同级角色：不占 `schema.ROLES`、不进工具面、不改权限面。每个角色自带一份配置，只做四件事：优化发件、评估委派、加工来件、闭环提醒；库表只读，写面只有手稿通道与自己的 `out/secretary/<role>.jsonl`。在证据链上它承担三类「独立判词」：签前判 `clean`/`fault`（`secretary_judge.axis`）、命题登记的同一性与证法判定、以及 `no_longer_needed` 的必要性判定（`Secretary.judge_abandon_necessity`）。它不替本体表态：判不了就 `checked=False`，放行按 fail-closed 处理。

**`verify_fixes`** 是 H 的复审动作（`review.verify_fixes(doc_id, round_no, close_as=…)`）：重跑检查、把上轮 finding 判 `fixed` 或仍 open，并逐条列出仍 open 的。它同时写两条轴：finding 轴与 `documents` 行上的审核轴（`review_verdict` / `reviewed_at` / `reviewed_by` / `reviewed_paper_sha256`）。审核轴不是「状态」的附属：稿件已是 `accepted` 时，正向判词也照样落（`review_tools._set_doc_status` 的 `_needs_row_write` 判据），否则旧「有毛病」会滞留并把收工门拦红。`close_as="unresolved_review"` 才把稿置终态交人复核；轮数上限已撤除。

## 7. 签后风险

签不是终点，以下情形在收工门与读数里各有一档：

- **签后出 fault**（`sign_then_fault`）：同一份正文先签、之后又落了站得住的 fault ⇒ 签被撤（`vsigns.withdraw_sign_for_fault`），不计为审过；`verifications.sign_then_fault_scars` 与收工门 blocker 会点名。
- **签后放弃**：`voided_after_sign` 列交付风险（「作废可以，但要显式列出来」）；签早于放弃（`sign_after_abandon`）与义务没清就被作废（`voided_while_owed`）是 hard blocker；`completed_while_owed` 不重开历史账，但逐条列交付风险。
- **签而无行**：`sign_without_row` 是签有效而 `statements` 没有能收它的行；`sign_count_short` / `signs_incomplete` / `sign_manuscript_mismatch` 等码分别说「票不够」「三转有缺」「签与稿不是同一份」。
- **旧 fault 污染**：继承来的稿上若有未继承稿的旧 fault，不得把继承后的新签判成 `sign_then_fault`（`v_carrier` 的 `inherit_reading` 判据）；继承签按稿路径反查现行 `proof_no`。
- **`verification_required` / `signed_after_registration`**：签了但未入册、或签约在登记之后而未收录，都是「签而无行」一族，由 `v_sign_obligations` 与 `b-register` 义务追踪；新版本干净成立会自动清旧重送义务（`obligations.resubmit_cleared`）。

## 8. 边界

这一套的边界要说清：V 的 clean/fault、秘书的必要性/同一性判词、H 的语义判词都是**语言模型判断**，不是数学证明本身；机器可核凭据（Lean 编译、穷举证书）与人的审稿才是更硬的两档。签是「这一份正文被谁、在什么门槛下、按哪几次判词认定为成立」的可复算记录，不等于「结论绝对正确」。`proof_no` 退场后，签只认正文 sha 与稿路径；证明号、命题号与 `status` 只在台账里。清点数字请现算：`python -c "import sys;sys.path.insert(0,'src');from agentflow import evidencebits as E;print(E.GRADES,E.BIT_NAMES)"`。
