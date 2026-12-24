# 角色 B：整理、命题台账与手稿

> 2026-12-24。一句话：B 是台账的守门人，也是证明稿的第二作者——先把别人交来的文献与成果建成可引用、可签发的台账对象，再逐份把它们洗到读得懂、让 V 把签盖在洗过的那一版上。声明真身是 `specs/b.py::SPEC` 与 `specs/b.py::ACTIONS`（政策正文分居 `specs/b_ingest_policy.py`、`specs/b_sign_policy.py`、`specs/b_wait_policy.py`），实现落在 `agent_b/`。

## 1. 定位：为什么需要 B

研究里真正被引用、被签发的是台账里的对象：概念行、带逐字出处的命题行、带 `## 命题` / `## 证明` / `## 依赖` 的证明稿。这些对象不能由写证明的人自己定级，也不能由写论文的人自己补出处——所以有一个角色专门负责「把别人交来的东西，按证据建成能查的条目」，并且负责它们读起来、写起来是不是合格。这就是 B。

B 和相邻角色的区别：A 把文献找回来，B 才把文献读成概念与关系；D/F/E 产出结论与正文，B 把它们登记、认签、收录；G 用台账写论文，H 审论文，V 判证明——**命题台账 `statements` 与 `dependencies` 只有 B 能写**（写口是秘书 `record_statement`，不是 B 直接落表）。B 也是「审校这条链的第一环」：它写下的逐字引文、`quote_verified`、`proof_text`，是 H 采信、V 逐行走查与收工门读数的共同依据。

B 的典型误根写在 `specs/b.py::SPEC.brief.signature_error`：把规则抽取器的产出当成模型抽取的产出。抽取失败就如实写 `last_mine_error` 与退避租约，不能假装整理过。

一句话记住 B：**登记只是把原文搬进来，这一岗的价值在第二遍——把机械录入的那一版洗到读得懂，再让 V 把签盖在洗过的那一版上。**

## 2. 能干什么：三个真实场景

### 场景一：消化一篇文献（`run_once` / `run`）

A 或 M 派 B 做 `run_once`：B 从 `literature` 里领一篇未处理的（租约、退避都在 `agent_b/core.py::_Core._claim`），`extract_text` 抽正文，按正文抽概念与关系，对每条引文做逐字回验（`check_quote`）——`quote_verified` 是三态：`true` 逐字通过、`false` 比对不一致、`null` 还没查；不是 `true` 时必须写 `quote_reason`。概念写进 `statements`（`kind="concept"`），关系写进 `relations`（必须带 `quote` 与 `page_range`），再把这篇的 `processed=true`、记下 `download.fulltext`。有概念配额（回执 `concept_quota` 给 `limit`/`written`，多出的进 `concepts_refused`）：优先保留证据更硬的那几条，并在结论里说明被截掉了什么。有引文不实或冲突的候选，关系可以降 `suspect` 但不丢证据；概念同一性判不了就受控拒 `concept_identity_unjudged`，不是新建。回执里会带 `stage_two.unwashed`——这一批还有哪几条没洗，从这一刻起就是 B 的活。

### 场景二：收一份 F/E 的证明稿并收录（`register_statement` / `land_manuscript` / `ingest_manuscript`）

F 写完证明、自己派 V 审过之后，把稿路径与 `v_sign` 交给 D；D 只递指针给 B（给 `proof_manuscript`、命题号或实验号、出处——传正文会被 `d_gives_manuscript_pointers_only` 拒）。B 按稿读：`## 命题` 取命题正文、`## 证明` 取证明、`## 依赖` 取依赖面（`## 证明` 按三态读：`present`/`absent`/`unreadable`；缺节不等于证明为空，按「稿不完整」受控拒）。B 用 `register_statement` 登记：建行时现取命题号，行上记 F 的稿号（`manuscript_id`）与证明号，**不改稿名**；`pre_theorem` 只认盖在现行正文上的 `signed` 签——认签按正文 sha（稿上的签块与 pending 台账是同一把尺），`proof_authors` 由来源路径推断、不接受手写。F 的稿天生带 V 签；没有签的稿不润色、整笔退回。多证明时同一 `stmt` 占多条证明路径（`path_group` 由 B 收录时分配），每份签各认各的，`#p2` 不借 `#p1` 的光。E 的手稿分两族：`e-num-*` 走绿色通道（`strong_conjecture`、不送 V），`e-proof-*` 是穷举签载体，没有 V 会审签整笔拒。

### 场景三：二阶段洗稿、重签与精准替换

快录回执里的 `stage_two.unwashed` 不为空，B 就当拍用 `open_polish_copy` 把已签的那份稿复制成 B 号副本（源稿一个字节不动，副本清掉 `- V 签：` 行），在副本上把证明写成完整句、步骤间加衔接、难懂的一步展开，并顺手核 `## 依赖`；然后派 V `verify_proof`（`statement_id` + `proof_manuscript`）重签；签到位后 `ingest_manuscript(mode="apply", target_stmt_id=…, cells=["proof_text"], conflict="overwrite")` 精准替换——旧正文按号进 `proof_history`，`optimized_by_proof` 记 `true`。顺序不能颠倒：没有盖住这一版的签，替换被拒（`optimized_blocked` 给 `no_sign`/`sha_mismatch`）。自动二阶段只对没有真 V 签的稿保留（未签、占位签、缺良定义证明的概念空白稿）；已有真 V 签的自产稿不自动进二阶段，不拦收工。需要时由 G 通过 D 点名优化，只看逐份 `optimized` 是否 `true`；优化稿归属提交者 B，优化状态读不出时 fail-closed，同一稿不重复开副本。

## 3. 关键工具逻辑与实现

B 的活几乎都绕不开「稿（sha）↔ 台账行（命题号/证明号）」的对应关系。这一节把几件关键动作的输入、判据、写点与拒信拆开。

### 3.1 `register_statement`：把一个命题变成一行

必填是命题正文 `statement_full`、证明载体与出处，出处按 `origin` 分档：`external_lit` 要 `source_lit_id`（写库前核一次 `literature`，引了不存在的 `lit_id` 直接拒 `unknown_lit_id`）与非空 `page_range`（`start` 或 `label` 至少一个）；`own_result` 要 `doc_id` 或非空 `line_range`。自产命题的证明经 `proof_manuscript` 带进来（`manuscripts/F/f-proof-*` / `B/b-proof-*` / `E/e-proof-*` 三族）；只给 `proof_text` / 内联 `proofs` 不算交了稿，依赖面也读不出来。写库前为这一行现取命题号；行上记 `manuscript_id`（F 的稿号）+ `proof_no`，不改稿名；`proof_authors` 由来源路径推断，不接受手写。缺命题正文或出处才拒收；缺证明不拒收，落最低等级并进待办。`quote_verified` 是三态（不传＝还没查），不是 true 时必须给 `quote_reason`；`quote_mode` 说清逐字还是语义通过（语义由 H 判、B 回填）。同一篇文献侧的命题形态不过 `proposition_form_refused`；拿别人号的稿读正文/签/依赖面是 `manuscript_owner_mismatch`。

### 3.2 `ingest_manuscript`：按「位置 + 格」回填

`ingest_manuscript(target_stmt_id, cells, mode=…, conflict=…)`：`target_stmt_id` 是权威（是录到哪一条命题）；`cells` 只收命题行上的受控格（如 `["proof_text"]`），`label`、`evidence_kind`、`origin`、`line_range`、`bits`、`proof_no`、`proof_sha256`、`proof_authors`、`stmt_id` 这些派生列永远不许指定；可选 `manuscript_path` / `land_manuscript` 把稿号写进 `manuscripts`。`mode` 有 `preview`（只看会改什么，不写）/ `apply`（真回填）/ `register`（登记新命题）。清表/提取只在秘书层（`Secretary.extract_manuscript`），写库仍只走 `record_statement` / `land_statement` / `amend_statement_meta` 三个既有口。替换已签稿的 `proof_text` 必须带 `conflict="overwrite"` 且签盖现行正文：旧正文按号进 `proof_history`，`optimized_by_proof` 记 `true`；签对不上这一版是 `optimized_blocked`（`no_sign` / `sha_mismatch`）；就地改已签稿是 `manuscript_frozen`。同一正文重复收录沿用原号，多证明时新一份稿登记成下一条证明路径（`path_group` 由 B 收录时分配）。E 的手稿两族：`e-num-*` 绿色通道（`strong_conjecture`、`proof_text` 留空、不送 V），`e-proof-*` 只认 `## 证明` 的穷举论证并要 V 会审签（没有则 `proof_needs_third_party_signature`；程序地址去 `code_path` 读）。

### 3.3 待签与同正文登记

先签后登记的签行还在 `verifications/pending/<正文sha>.jsonl`（`statement_id` 空）。收录时 `vsigns.pending_sign_covers` 在 `state=="signed"` 后按同一签的 `review_call` 与 `proof_sha256` 把覆盖行算进来（票数少于 `need` 不补）；`vsigns.registered_proof_slot_of_body` 按正文 sha 在在册行里找唯一登记槽，于是「同一段正文已由另一份稿收进在册行」的 `obligations.registration_gap` 回落为已收录；两者都读不出时 `checked=False`，调用方 fail-closed，不拿它清义务。V 签过一份稿后板上多一条 `b-register@<命题号>@<被签正文的 sha>` 的「必须收录」义务（`REGISTER_PREFIX`，`expects=work`），收口只认「那个号在 `statements` 里出现正文且 `reviewed=true`」（逐份口径，`#p2` 不借 `#p1` 的光）；叫醒行的键是 `b-awake@`，与义务键分开。

### 3.4 二阶段与 `open_polish_copy`

`stage_two.unwashed` 逐条点名没洗的 `stmt_id` + 证明号（有没有开过稿）。快录回执本就会带它；V 签后的自动唤醒（空动作叫 B 做 `register_statement`/`ingest_manuscript`）也在 `_finish` 里算二阶段，所以「已收录、未洗」不再隐身。B 当拍用 `open_polish_copy` 开副本：① 拿原稿——先走已签读口 `vsigns.signed_manuscripts`，没有签也照样开（退到命题行的 `manuscript_id`，再退到行上 `proof_text`；三档都没有则 `no_source_draft`，概念/定义可渲染空白 b 稿 `## 证明` 写「待写：良定性证明（四件）」占位）；② 逐字复制；③ 用 `manuscriptids.next_manuscript_id(root, family="b-proof")` 发 B 号，落 `manuscripts/B/b-proof-<B稿号>.md`；④ 清掉副本里的 `- V 签：` 行（`vsigns.SIGN_MARK`），源稿只读不动；⑤ 经 `agent_b/open_polish_path.py` 登记成该命题的下一条证明路径（写口是秘书的 `land_statement(op="attach_proofs")`，记 `manuscripts[新号]` 与 `manuscript_sha256[新号]`）。之后派 V 重签 → `ingest_manuscript(mode="apply", cells=["proof_text"], conflict="overwrite")` 精准替换。自动二阶段只对没有真 V 签的稿保留；`optimized_by_proof` 为 true 跳过，false/not_recorded 都要洗；final 门有 `b_optimization_pending`。

### 3.5 放弃、必要性与证伪

放弃写侧唯一实现是 `statementabandon.apply_abandonment`：结构化理由五档（`math_error`、`difficulty`、`counterexample`、`space_too_large`、`no_longer_needed`），`math_error` 要点错误与 `defect_ref`，`difficulty` 在命题级可先不填 `salvaged`（plan 级必填）；理由空 `abandon_reason_missing`、困难不真 `abandon_difficulty_not_genuine`、`salvaged` 是空壳 `abandon_salvaged_not_reviewable`。命题类按 `no_longer_needed` 过独立必要性判定（`abandonnecessity.py` 的 `NECESSITY_SYSTEM` / `necessity_material` / `normalize_necessity_reply`，经 `Secretary.judge_abandon_necessity`）：判否 `abandon_necessity_not_genuine`、没判成 `abandon_necessity_not_judged`、替代命题不 active 或指不到 `abandon_necessity_replacement_invalid`；概念/定义不走这一问。挡板：`abandon_signed_proof_present`（有成立签）、`abandon_while_mapped`（仍被 MAPPING/`path_order`/正文/在册证明引用，读侧 `definitioncoverage.abandon_reference_guard`）；签读数查不成是 `abandon_signed_proof_unreadable`。放弃同时把名下开着的重送义务作废（`obligations.close_resubmits_for`，`close="expired"`）。

判错命题只有一条正路 `refute_by_sign`：它是薄壳，九步判据全在 `refutation.refute_by_sign` 里——锁命题号与 b-proof 稿 → 读 `## 证明`/`## 依赖` → V 的签必须盖在这份正文上（`signed`）→ 把签翻成证伪签 → 同事务写 `proof_text|proofs[n]` / `status=refuted` / `bits.evidence.refutation_sign` / `bits.voided_by` → `grade` 现算「错误」。不要用 `table.update` 直接写 `refuted`。

### 3.6 `adopt_claim` 与几族义务

`manuscripts.adopt_claim` 把一份合法、真实存在、且没有活主的稿接进自己的责任面：稿名必须是 `manuscripts/<角色>/` 下允许族（`manuscriptproducers.ROLE_FAMILIES`：B 只接 `b-proof`，F 只接 `f-proof`，E 接 `e-proof`/`e-num`）、六位稿号合法、文件真的能按 UTF-8 读、当前无活主（无登记/已释放/已标无主/持有者已终态/持有实例不在台账）；活主受控拒 `adopt_held_by_live_owner`，跨族 `adopt_family_forbidden`。写的是 `runs/manuscript-claims.json`（`owner`/`task_id`/`instance_code`/`adopted_from`/`adopt_state`/`chain`/`why`/`evidence`/`at`/`sha256`/`family`）与一行 `ADOPTIONS_REL`。

其余修复义务族：`v-resubmit@<命题号>@<proof_sha256>`（重送，`RESUBMIT_PREFIX`；不欠 ack，只有新的干净「成立」或父/M 显式撤销能收口）；`fix-defect@<命题号>@<正文sha>` / 重开族 `fix-reopen@…` / 叫醒 `fix-awake@…`（`FIX_ROLE_BY_KIND`：`math`→F，`contract`/`style`→B；收口只认干净「成立」或命题终态）；`h-resubmit@` / `h-review@` 是 H 那一侧的审校义务。

## 4. 工作纪律

**必须先做的。** 先定位再登记：在原文里逐字找到那一句（位置进 `quote_span` 与 `page_range`），找不到就写「未核到」，不许按记忆登记。命题的完整形态是三件：含完整假设的命题正文、证明（自产命题由 `proof_manuscript` 带进来，文献侧是逐字 `proof_text`）、出处（`source_lit_id` + `page_range`）；缺命题正文或出处才拒收，缺证明不拒收（落最低等级并进待办）。自己造的概念要显式 `self_authored=True`（否则 `concept_origin_refused`），`origin` 只有 `external_lit` 与 `own_result` 两档；改写要标 `origin=own_result`，不许把改写装成原文。每条文献侧命题或关系必须写 `citation_fit` 看得过去的引文：`mismatch`/`unjudged` 不是通过。把命题交给 D 之前先定位页与逐字摘录——那是原文长什么样的唯一可比对文本。

**绝不能做的。** 没有逐字引文支撑的关系不许产出；缺模型、缺正文、抽取失败不许假装整理过；同一篇文献不重复抽取，重复判定交给判重口径。已有成立 V 签的稿只读，就地改会被 `manuscript_frozen` 拒——要洗先开副本。收到没有 V 签的 F 证明不润色、整笔退回。D 只递手稿路径时，不从参数里抄正文，也不从稿头找命题号（稿里没有命题号），`target_stmt_id` 是权威；`label`、`evidence_kind`、`origin`、`line_range`、`bits`、`proof_no`、`proof_sha256`、`proof_authors`、`stmt_id` 这些派生列永远不许指定。不改别人的稿，不替 B 以外的角色写命题——`statements`/`dependencies` 的通用写口是关的，非 B 角色经秘书会被 `not_statement_writer` 拒。

**失败、三态与留痕。** `quote_verified` 三态不许折平；`concept_identity_unjudged`、`proof_kind_unjudged`、`concept_origin_refused`、`proposition_form_refused`、`missing_quote_reason`、`manuscript_owner_mismatch`、`dependency_source_not_registered`、`citation_below_proof_review` 都是有下一步的受控拒——照拒信的 `fix`/`next_step` 办，不换名字绕过去。`stage_two.unwashed` 不为空、`optimized_blocked` 点名卡在哪、回执 `stage_two.washed_count` 与 `unwashed` 都是「这一批洗了几份 / 还剩几份」的读数；「这一批看过了」不算处置。收工门有 `b_optimization_pending`：本实例负责提交、仍在自动范围内（无真 V 签）的稿还欠优化，final 门会挡。

**被驳回、放弃与证伪。** 命题被判错（假设缺失、表述为假、反例打掉命题）只有一条正路——写证伪论证稿（`manuscripts/B/b-proof-<B稿号>.md`，论证可派 D、再下派 F 起草）、送 V 拿证伪形态的签、再走 `refute_by_sign`；不许用 `table.update(patch={"status":"refuted"})` 跳过稿与签。放弃有五档：`math_error`（点错误与 `defect_ref`）、`difficulty`（说清难在哪，命题级可暂不填 `salvaged`）、`counterexample`、`space_too_large`、`no_longer_needed`。命题类按 `no_longer_needed` 必须过独立必要性判定（`abandonnecessity.py`，经 `Secretary.judge_abandon_necessity`）：判否 `abandon_necessity_not_genuine`、没判成 `abandon_necessity_not_judged`、替代命题指不到 `abandon_necessity_replacement_invalid`；`concept`/`definition` 不走这一问。有成立签的命题不能按 `no_longer_needed` 放弃（`abandon_signed_proof_present`），仍被 MAPPING、`path_order`、正文或在册证明引用的不能放弃（`abandon_while_mapped`）。

**等待、通知与板项。** V 签过一份稿后，板上会多一条 `b-register@<命题号>@<被签正文的 sha>` 的「必须收录」义务项（`expects=work`，不是回执）：收口只有一条——那个号在 `statements` 里出现正文且 `reviewed=true`（逐份口径）；`ack` 不会让它消失。先签后登记的签行留在 `verifications/pending/<正文sha>.jsonl`，`vsigns.pending_sign_covers` 会在登记后按同一签的 `review_call` 与 `proof_sha256` 把覆盖行补足；同正文已由另一份稿收进在册行的，`vsigns.registered_proof_slot_of_body` 让 `obligations.registration_gap` 回落为已收录。等签、等评审报告不要拿 `fs.read` 反复猜——挂 `clock.timer_start`；`trace.children` 看直接下级一层；要请父代理帮忙走 `conductor.escalate`。

## 5. 协作方式

B 的入边是 **A**（交来文献）、**M**（派抽取/登记/洗稿）、**D**（交来方向、命题与手稿指针）、**E**（交来实验手稿）；出边是 **C、D、H、L、V**：请 C 梳理证明链、把路线性缺陷升级给 D、请 H 判语义引文、用户点名形式化时派 L、把稿送 V 签。F 不在 B 的入边里（`F→B` 已撤）：F 的稿经 D 携带过来。

一个常见的交接故事：F 把一条引理写成 `f-proof` 稿并自己派 V 审；V 判 `成立` 后，F 把稿路径与 `v_sign` 交 D；D 派 B 收录，只给指针；B 读稿、认签（按正文 sha）、登记并现取命题号，翻第 3 位，回执给 D 与派它的人；V 签过的稿同时挂在 B 板上一条 `b-register@…` 义务，B 收录后义务才算收口。如果 V 判的是「有毛病、错在第 5 步（`math`）」，V 的判词会变成 `fix-defect@…` 修复义务，经 D 转派 F 改稿；若错在 `contract`/`style`，归 B 改——改完送 V 重签，再按「先拿签再入库」收录。快录回执里若还有 `stage_two.unwashed`，B 当拍 `open_polish_copy` → 洗 → 送 V → `ingest_manuscript`，并把 `washed_count` 与 `unwashed` 写进回执。

B 不可替代的地方：它是知识台账的唯一写者与签的认领者。D/F/E 可以写证明、写报告，但只有 B 能把它们变成 `statements` 里可引用、可计等级的行；也只有 B 负责「已签—已提交」这条链（`via=ingested_to_ledger` 才算提交）。

## 6. 关键边界与常见误读

1. **「B 只是录入员」——不是。** 快录是第一阶段，二阶段逐个优化是 B 的主职、自驱；快录交回那一刻它就是 B 的活，不必等 M 派。
2. **「B 缺证明就不收」——不对。** 缺命题正文或出处才拒收；缺证明落最低等级并进待办，补的是稿，不是往参数里贴正文。
3. **「B 能直接改已签的稿」——不能。** 已签稿只读；要改先 `open_polish_copy` 开副本，洗后重拿 V 签、再精准替换。
4. **「B 说不再需要就能放弃」——不能。** 命题级 `no_longer_needed` 要过独立必要性判定；有成立签、被 MAPPING/正文/在册证明引用的都不能放弃。
5. **「拿到 V 签就能标 pre_theorem」——还要收录。** 签必须盖在现行正文的 sha 上、票数够、无未解决 error，且 B 收录时翻第 3 位后等级才现算成立；签与行的对应按正文 sha 认，不按稿名或命题号猜。B 也不另写「综述」：收录表就是维护的综述。

## 7. 源码与复算指针

- 声明与政策：`specs/b.py::SPEC`（`duty`、`boundary`、`policy`、`stance`、`deliverable`、`signature_error`）、`specs/b.py::ACTIONS`（11 个：`run_once`、`run`、`reprocess_once`、`run_reprocess`、`decide_structural_duplicate`、`resolve_structural_duplicate`、`register_statement`、`land_manuscript`、`ingest_manuscript`、`open_polish_copy`、`refute_by_sign`）；政策长文在 `specs/b_ingest_policy.py`、`specs/b_sign_policy.py`、`specs/b_wait_policy.py`。
- 实现：`agent_b/register_statement.py`、`agent_b/ingest_manuscript.py`、`agent_b/land_manuscript.py`、`agent_b/open_polish_copy.py`、`agent_b/stage_two.py`、`agent_b/run_once.py`、`agent_b/refute_by_sign.py`、`agent_b/core.py`。
- 判据与词表：`secretary.STATEMENT_WRITER_ROLES == ("B",)`、`secretary_statement.py::record_statement`、`secretary_statement_meta.py`（放弃闸）、`vsigns.pending_sign_covers` / `vsigns.registered_proof_slot_of_body`、`abandonnecessity.py`、`statementabandon.py`、`obligations.registration_gap` / `ensure_fix_defect`、`definitioncoverage.abandon_reference_guard`。
- 提示词与技能：`agent_prompts.system_prompt("B", registry=…)` 与 `agent_skills` 的 B 技能（登记三件式、二阶段自驱、概念/定义良定义、形式化验过后重登记、收录的审美档位）。
- 关键测试：`tests/test_b_second_stage_is_a_duty.py`、`tests/test_b_stage_two_self_drives.py`、`tests/test_b_proof_review_threshold_is_signed.py`、`tests/test_pending_sign_and_same_body_registration.py`、`tests/test_no_longer_needed_cannot_drop_a_signed_proof.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['B']]);print(sorted(C.WRITE_SETS['B']),sorted(C.ALLOWED_EDGES['B']))"
python -m agentflow.cli tools --role B
```
