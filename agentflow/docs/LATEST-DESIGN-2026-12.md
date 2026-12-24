# 2026-12-19 → 24 的设计变更总览

这一轮改的是三件事：**数学结论的来源与边界更硬**（定义必须来自台账、放弃要过独立判定、继承不带旧号与坏签），**收工与交接更诚实**（残项有出口、有签不得放弃、作废实验记下被谁取代），以及**调度更贴合真实研究**（M 不被 pending 吓住，D 的派活按语境认猜想，`summon_many` 按写集分波并逐目标审计）。以下 L1–L15 每条写清「改了什么 / 为什么 / 用户可感知效果 / 源码符号」；版本以 `agent_prompts.py::PROMPT_VERSION` 为准（当前 `p411`）。

## L1 定义出处：定义只能来自台账 active 概念

- **改了什么**：G 写定义不再自造散文。定义节必须由 `\begin{definition}` 环境组成，定义映射行必须指向 `statements` 里 `kind` 为 `concept`/`definition` 且 `status=active` 的行；被映射定理的现行证明若引用了 active 概念而对应表没有定义行，写口直接拒（`DefinitionCoverageError`）。引用 abandoned/superseded/refuted 概念、定义行指向非 active 行、定义节只有散文没有环境，都阻断。缺定义时 G 召 D 生产（D 派 F 起草、B 登记、V 审签，成 active 概念后再写），H 审定义覆盖。落盘后被放弃的定义，读侧折成 `mapping_definition_*` 进收工门；仍被 MAPPING/`path_order`/正文/在册证明引用的 `stmt:` 不得直接放弃（`abandon_while_mapped`）。
- **为什么**：真机出现过定义写成散文、挂在已放弃概念上，而对应表只核「定理环境 ↔ 表行」就报 pass；来源不可追，整篇论文的数学地基就是假的。
- **用户可感知效果**：每个定义都能追到台账一条 active 可审的概念行，不会挂在已废弃或没签过的概念上；旧 `stmt:000002`/`000053` 保持 abandoned，由新开的 `stmt:000071`/`000072` 承重。
- **源码**：`definitioncoverage.py::ledger_definition_coverage`、`blocking`、`abandon_reference_guard`；`papermapping.py::mapping_reading`；`secretary_statement_meta.py` 放弃口；`agent_h/mapping_judge.py`。判据：`tests/test_definition_provenance_gate.py`。

## L2 MAPPING：定义行 File、`lean_enabled` 与短说明

- **改了什么**：① 概念/定义行的 `File` 填定义所在正文（通常 `main.tex`）：`mapping_cells` 从该 label 的定义环境取 `file`，`write_mapping` 对空 `file` 补 `PC.TEX_NAME`，`_appendix_file_cell` 对没有证明稿的定义行回落 `main.tex`，不把历史证明稿印给定义行。② `MAPPING.json` 顶层新记 `lean_enabled`（生成 md 那一刻的 Lean 档）；`MAPPING.md` 与读侧对拍按这个记录档渲染，`mapping_reading` 不再随读者环境的 Lean 开关漂移。③ 旧包缺该字段时接受两种占位渲染中的任一种（只限占位等价）；手改一个字符仍报 `md_drifted`。④ 附录英文说明压到 588 字（上限 600，中文 288 字），写明「定义行没有证明稿，File 是定义所在正文」；附录仍与 json 渲染逐字对拍（`mapping_paper_mismatch`）。
- **为什么**：同一份已交付的包换一个 Lean 开关的 shell 就报 `md_drifted` 是假红；概念行 File 留空则读者不知道定义写在哪。
- **用户可感知效果**：定义行 File 指向真实正文；同一份 MAPPING 在 Lean 开/关下都判 pass；附录说明更短更准。
- **源码**：`papermapping.py::LEAN_MODE_FIELD`、`write_mapping`、`sync_markdown`、`_appendix_file_cell`、`render_appendix`、`_APPENDIX_TEXT`、`mapping_reading`、`mapping_cells`。判据：`tests/test_mapping_names_the_lean_artifact.py`。

## L3 五档放弃与 S-4 独立必要性判定

- **改了什么**：`no_longer_needed` 是五档放弃理由之一。命题类走这一档时，除「有有效成立 V 签不得放弃」（`abandon_signed_proof_present`）与「仍被 MAPPING/正文/在册证明引用不得放弃」（`abandon_while_mapped`）两道硬闸外，还必须过秘书一次**独立于主人**的语义判定：`Secretary.judge_abandon_necessity` 用 `seam.ask_json` 问「是否真的对核心理论不再需要」，看它原来做什么、为何可放下、被哪条活性命题覆盖。判否/没判成/缺判定面/替代命题不 active 或指自己，分别受控拒为 `abandon_necessity_not_genuine` / `not_judged` / `replacement_invalid`；概念/定义不过这一问。
- **为什么**：此前没签、没被引的命题，主人（B）一句「不再需要」就能清掉 `statements_unsigned`；那是把数学欠账改名成行政决定。p410 起由独立判词兜底。
- **用户可感知效果**：没签的命题也不能凭一句自述消失；放弃留下独立判词、理由与替代指针；真研究不会为了清读数被「不再需要」掉。
- **源码**：`abandonnecessity.py::NECESSITY_SYSTEM`、`necessity_material`、`normalize_necessity_reply`；`statementabandon.py::check_abandon_reason`、`apply_abandonment`（`necessity_judge` 回调）；`secretary_statement_meta.py::judge_abandon_necessity`。判据：`tests/test_no_longer_needed_cannot_drop_a_signed_proof.py`。

## L4 p411：M 的「分诊是排优先级，不是清债」

- **改了什么**：M 手册「交差之前：全量看 pending」整段重写：pending 多不是坏读数，而是在办事项存量；不可轻举妄动，不得终止真研究（未决命题、开放方向、未完成证明、探索性计划/实验即使难、慢、久无进展也要保留并推进或如实交接）；能放弃/撤销的只有重复劳动；算力充足，不要害怕多开子智能体——有独立方向就按写集分波，用 `summon_many` 配不同 `instance` 并发。旧的「边角概念/旧证据/未引用旧稿 ⇒ 优先放弃」一类教法删去。
- **为什么**：真机出现 M 为把 pending 清零而劝退真研究方向、压低读数；那是「收口优先于数学正确性」的翻版。
- **用户可感知效果**：M 的收口行为趋向保留与推进真研究，只清重复劳动；待办数不再是必须压下去的指标。p411 是纯教法变更（重冻快照），之后没有新真机跑。
- **源码**：`agent_skills.py` 的 M 收工技能段（搜索「分诊是排优先级」）；`specs/m.py`；`agent_prompts.py::PROMPT_VERSION`。判据：`tests/test_m_prompt_protects_real_research.py`。

## L5 D-1 / D-4：猜想引用要有语境，`summon_many` 按目标拆行

- **改了什么**：只有带猜论语境才认「点名猜想」：前缀 `conj:`/`conj-`/`猜想 N`/`conjecture N`、结构化键 `conj_id`/`conjecture_id`/`problem_key`，或「N 这条猜想」这类措辞；`experiments 表 000001`、`stmt_id=000001`、`exp:000001` 等裸号不算。`summon_many` 按每个 target 拆成独立 dispatch 记录，顶层 `why`/`notify.body` 与逐个 `brief`/`params` 一并审计；同角色多实例用 `instance` 标签，按写集分波并发。
- **为什么**：旧裸号正则会误伤 D 正常引用的实验号、命题号（真机 4 次拒绝里 2 次是误拒）；批量派活只看一行会漏掉某些子代理的正文。
- **用户可感知效果**：D 不因提实验/命题号被误拒；批量派活里每个子代理的任务都被单独审计；同角色多实例真正并发、同写集自动串行。
- **源码**：`dispatchpolicy.py::_dispatch_rows`、`CONJECTURE_PREFIX_RE`、`_NON_NAMING_KEYS`；`agent_loop.py::_dispatch_policy_reading`；`conductor.py::summon_many`；`scheduler.py::start_waves`。判据：`tests/test_d_conjecture_context_and_summon_many.py`。

## L6 F5 / F7 / F8：收工文案忠实与实验取代链

- **改了什么**：F5，`closing._check_load_bearing` 的 `suspect_self_signed_retired` 信息按逐行 `claimed_signed_by` 分流：`signed_by=""` 的已作废行给中性文案（不再欠会审、没有假背书、`repair_cell=0`），只有确为 `signed_by="V"` 的假背书行才点名并给修复脚本。F7，放弃读数注释由「四档」改为五档（键集随 `statementabandon.ABANDON_KINDS`，含 `no_longer_needed`）。F8，E 的 `void_experiment` 给了 `replaced_by_experiment_id` 时，同一事务在 `experiments.observations["evidence_supersession"]` 落结构化取代链（替代行号/时刻/操作者/理由码/说明，另带身份码与任务号）；目标必须存在、不得是自己、非 `code_changed` 档须有 64 位 `code_hash`；`at`/`by` 与 `voided_at`/`voided_by` 同源；`verify.list_experiments` 每行回投该链，旧行回 `""`/`{}`。
- **为什么**：旧文案对全部作废行一律喊「假背书」，与盘上「从未自称 V 签」相反；作废实验只留一句人话，机器读不出被谁取代。
- **用户可感知效果**：收工门不再误报假背书；从 `verify.list_experiments` 直接看到一条作废实验由哪条替代。F6（部分旧读侧未排除 voided 实验）只命中旧工作区，按用户口径不改并披露；triangle 历史作废行未回填取代链。
- **源码**：`closing.py::_check_load_bearing`、`statements_abandoned_reading`；`agent_e/void_experiment.py::SUPERSESSION_KEY`、`supersession_for`、`supersession_of`；`tools/verify_tools.py` 的 `_listed_experiment`。判据：`tests/test_f5_f7_closing_text_matches_the_disk.py`、`tests/test_f8_void_experiment_replacement_chain.py`。

## L7 停机残项的三态收口

- **改了什么**：优雅停机把未完成板项翻成 `item_state=block` 后原先无出口。现在 `ITEM_MOVES` 仍不给角色 `block` 出边（`ack`/`void_items` 照旧拒），只开两条窄路：① 框架凭证据收口 `close_item_by_evidence`（`by_evidence=True`）允许 `block→done`；② `expects="ack"` 的到点通知类项可由收件人 ack 收口。交接义务 `handoff_gap` 改三态 `source_voided`：只有全部源实验都 void 才算 moot；全 void 时 `settle_handoff` 收 expired。M 的 work-void 留痕在收工门归入 `voided_after_sign`（列交付风险；签早于放弃仍是 hard 的 `sign_after_abandon`）。
- **为什么**：真机优雅停机后 13 条 `v-resubmit@` 在 V 重签、B 收录后仍 `block`，收工门永远卡在 `v_sign_obligations`；若一律允许 block 直接 done，又等于让 ack 绕过证据。
- **用户可感知效果**：残项有可控出口——有证据的自动收、纯通知的按 ack 收；签后放弃被列为交付风险。
- **源码**：`conductor.py::_set_item`、`close_item_by_evidence`；`obligations.py::handoff_gap`、`settle_handoff`；`closing.py::_work_void_withdrawn_abandonment`。判据：`tests/test_block_work_item_closes_by_evidence_only.py`。

## L8 pending 签、同正文登记与「有签不得放弃」

- **改了什么**：① 已登记命题追加「无号先签」（pending）稿时，`register_statement` 只收本行自己的稿；`secretary_evidence` 用 `vsigns.pending_sign_covers` 把 pending 签收进后来登记的同一命题。② `obligations.registration_gap` 对「同一正文已由另一稿登记在唯一槽」回落为已收录（`same_body_registered`），同稿路径认不到时不绕道。③ 仍被 MAPPING/正文/在册证明引用的概念不得放弃；有有效 V 签的命题不得按 `no_longer_needed` 放弃。④ 同一命题的新版本若已干净「成立」，旧重送/修复义务自动清账：`obligations.resubmit_cleared` 既认同 proof_no 更晚的干净成立，也认现行正文正是更晚那条签的 sha；作废行不算清账，已明确放弃的命题义务作废。⑤ F 的修复义务不直呼：M 没有到 F 的边，`_wake_for_role(role="F")` 被拒后走 `_wake_fixer_via_dispatcher`（无活 D 就召一趟 D，同一 `fix-wake` 键幂等；有活 D 发 message）；义务被旁路满足后 `fixreap.reap_closed_obligation` 取消旧计时器、叫停旧 F 当前轮。
- **为什么**：先签后收曾被读成「签无行」；同正文换稿号重复开 `b-register`；已签证明若还能「不再需要」，审签都白做；旧修复链在义务已清后仍烧钱。
- **用户可感知效果**：先签后收不再硬阻塞；已签结论不会因放弃消失；新版本修好自动清旧义务；旧修复链随义务收口停下。
- **源码**：`vsigns.py::pending_sign_covers`、`registered_proof_slot_of_body`；`secretary_evidence.py`；`obligations.py::_registration_gap_same_body`、`resubmit_cleared`；`fixreap.py::reap_closed_obligation`。判据：`tests/test_pending_sign_and_same_body_registration.py`。

## L9 二阶段优化：只补没签的，点名只看未优化

- **改了什么**：自动二阶段只给「没有真 V 签」的稿（未签、占位 V 签、缺良定义证明的概念空白稿）；已有真 V 签的自产稿不再自动进二阶段，也不因此拦 B 收工，改由成文阶段点名优化（`targeted_only`/`not_required`）。点名优化只看这一份是否已优化（已优化回 `already_optimized`），不看 V 签或提交者归属。优化稿归属提交者 B，优化中状态直连任务台账（B 收工或被停且没洗 ⇒ 视为未优化，可接单）；状态读不出时 fail-closed，不猜「未在优化」、不重复开；副本不当源稿；已有副本时返回既有副本（`existing=True`）不新发号。概念/定义的良定义义务保留。
- **为什么**：真机出现已签稿被自动二阶段反复开副本、20 份副本并存、B 收工被「欠优化」拦；点名优化也被旧规则挡回。
- **用户可感知效果**：已签稿不再被自动拉去重洗；点名优化真的能点名；同一份稿不重复开副本。
- **源码**：`closing.py::_optimization_auto_required`、`statements_optimization_candidates`；`agent_b/open_polish_copy.py::open_optimization_drafts`、`open_polish_copy`；`open_polish_read.py::polish_progress`。判据：`tests/test_optimization_targeted_policy.py`。

## L10 启动自愈：S5 补证、S6 优化续跑

- **改了什么**：S5 每次启动扫描继承依赖面里 `bits.reviewed` 不为真的未签概念，为每个开 `selfheal:concept-proof@<stmt>` 工作项给 M（幂等）。S6 扫 `tasks.artifacts` 里「优化中」的 `kind=polish` 记号：承接 B 仍在名册就开 `b-optimize-resume@<source>@<mid>` 板项、挂到对应 B 任务并叫醒（`_ensure_consumer`），保持优化中；B 已销号/不在名册/无实例则把 token 复位 `unoptimized`，旧续跑板项收 expired；名册读不出则 `checked=False` 不猜。同一 task 多条 polish token 全部复位（内存快照回写合并）。继承落盘后 `_reset_inherited_optimization_state` 把全部 polish token 复位 unoptimized。S2 的 orphan 不再开板项；S3 修复义务看目标是否还在现行证明/盘上（`_fix_target_live`），已换下/放弃/取代就跳过。
- **为什么**：停机续跑会让在册 B 的优化义务消失或重复开副本；继承会带来「优化中」假状态；已不存在的目标不该再开修复义务。
- **用户可感知效果**：续跑时在册 B 的优化活被重新叫醒，已销号的不留假待办；继承后的稿从头标「未优化」；不再反复出现无主/过期板项。
- **源码**：`selfheal.py::sweep`；`selfheal_concept.py::sweep_concept_proofs`；`open_polish_read.py::_reconcile_optimizing_on_startup`、`_reset_inherited_optimization_state`；`inherit.py`；`obligations.py::_fix_target_live`；`manuscripthandover.py::_open_orphan_obligation`。判据：`tests/test_optimization_resume_and_inherit.py`。

## L11 继承、路径与 V 的 proof_no 退场

- **改了什么**：① `init --inherit-from … --preserve-ids` 保留源实体号与稿号并把 counters 抬到已用号 +1；默认继承遇「未继承的旧 `stmt:` 引用撞上语义不同的新号」受控拒（`InheritStaleReferences`），一字节不写。② 继承只带同一审核尺下的好概念；依赖面未签概念保留并挂 needs_proof；只留自己的已签证明路径与手稿，剔除 unsigned/借签坏路径并重编 1..N，同步 `reviewed_*_by_proof` 与 verifications 的 proof_no。③ **V 签不再写、不再读 `proof_no`**：签的身份是正文 sha 与稿路径，号只在台账；继承签文件按稿路径反查现行 proof_no（多行同稿不猜）。④ 未继承稿上的旧 fault 不再把继承后的签判成 `sign_then_fault`。⑤ 遗留高号 alias 不造新路径、新证明号不再从 p3 跳成 p62。⑥ 孤儿稿按占用结算终态、同实例仍在飞、同族多活实例与同实例接回处理。
- **为什么**：继承把旧号照搬会在引用面与新行错位；签文件再存 proof_no 等于第二套真身；一个实例多任务在飞时按单任务收工转交会反复造孤儿。
- **用户可感知效果**：继承后旧引用仍指对行，路径号连续；签只认正文；孤儿稿有人接。
- **源码**：`inherit_preserve.py::preserve_manuscripts`、`_stale_stmt_ref_collisions`；`inherit_proofpaths.py::keep_signed_proof_paths`、`credential_proof_no`；`inherit_land.py`；`vsigns.py::issue`；`v_carrier.py`；`manuscripthandover.py::_same_family_peer`。判据：`tests/test_inherit_preserve_ids.py`、`tests/test_inherit_uninherited_fault_does_not_withdraw_inherited_sign.py`。

## L12 审稿正轴：`verify_fixes` 在状态不变时也落 `review_verdict`

- **改了什么**：`review_tools._set_doc_status` 的「当前状态 == 目标状态就早退」增加条件：只要这一笔带正向审核判词（`review_checked`）、清放弃标记或放弃理由，就不早退。稿件已是 `accepted` 时，H 的 `review.verify_fixes` 仍把 `review_verdict=成立`、`reviewed_at`、`reviewed_by`、`reviewed_paper_sha256` 写进 `documents` 行。
- **为什么**：O9 里稿件已 accepted、H 第 10 轮判「成立」，但那行仍滞留旧「有毛病」，收工门按 `review_verdict` 判红，M 只能 exit 5 非正常收工。
- **用户可感知效果**：H 判成立后，收工门不再误报「审稿 verdict 还是有毛病」。
- **源码**：`tools/review_tools.py::_set_doc_status`。判据：`tests/test_agent_h.py`。

## L13 论文写前门与「台账引用只在 MAPPING 和附录」

- **改了什么**：写 MAPPING 前先跑 `papermapping.paper_quality_problems`（失败抛 `PaperQualityError`）：① 全部定义先于第一个 theorem/lemma/proposition/corollary；② 完整论文形态下每个带 label 的 lemma 至少被一处 `\ref` 引用，环境 label 唯一；③ 同一 proof 内两步（各 ≥120 字符）相似度 ≥0.72 视为重复论证；④ 正文不得出现「is not invoked in the proofs」「registered elsewhere in this project」这类内部台账元话语。只在完整论文形态生效（≥3 个命题类环境、有 theorem、有 proof 环境）。台账引用只在 MAPPING 与附录：正文零 `stmt:` 不再被拒，H 与收工门核的是附录/MAPPING 与正文环境对齐；附录由唯一 `mapping-appendix.tex`（`\input`）与固定 `ai-disclosure.tex` 生成。
- **为什么**：定义排在定理之后、引理从未被引、同一证明步骤重复两遍、正文写「本稿没用这条」等，都是 H 容易放过的体例问题；强迫正文塞台账号则是把内部编号写进数学论文。
- **用户可感知效果**：正文只写数学；定义先于定理、没有幽灵引理与重复步骤；台账号只在对应表和附录。
- **源码**：`papermapping.py::paper_quality_problems`、`write_package`；`doc_tools.py::paper_body_gate`。判据：`tests/test_paper_quality_gate.py`、`tests/test_mapping_is_the_only_ledger_citation_site.py`。

## L14 停止通知、巡检与无主通知

- **改了什么**：① `conductor.ack` 对停止通知（`input_key` 以 `stop-notice@` 开头）写父行 `stop-acked:` 与 `edge-ack|` 落痕；重复 ack 也补写缺的留痕；agent 在 step-tail 读到停止通知即由框架代 ack（`_ack_stop_notice`），不再要模型自己 ack。② 监控回合放行 `conductor.patrol` / `conductor.patrol_verdict`，M 真能巡检全树。③ 无主稿通知按角色地址（`parent_task_id=None`），不挂顶趟 M 名下，M 可 void。④ 收工 sweep 不再唤醒新 worker。
- **为什么**：exit 5 的根因之一是子代理读到了停止通知，却因「边没 ack」被当成没传达到；监控回合拿不到巡检工具，轮查形同虚设。
- **用户可感知效果**：读到了就算传达到；巡检能在监控回合真的跑；无主通知归角色而不是顶趟 M。
- **源码**：`conductor.py::ack_items`、`_record_stop_ack_for_item`；`agent_loop.py::_hear`、`_ack_stop_notice`、`MONITOR_TURN_TOOLS`；`manuscripthandover.py::_open_orphan_obligation`。判据：`tests/test_ack_tool_records_stop_ack_trace.py`、`tests/test_hear_autoacks_stop_notice.py`。

## L15 真实边界（未修与不承诺）

- **F6 未修**：部分收工读侧（`numeric_citation_reading`、`claims_supported_by_evidence`、`_has_t3`）没有排除 `status=voided` 的实验行；按用户口径只命中旧工作区，triangle 无命中，已披露。
- **历史行不回填**：triangle 的 `exp:000004`/`000006` 是旧写口作废的，`observations` 里没有 `evidence_supersession`；新写口之后才带链。
- **真机版本**：p411 是纯教法变更，之后没有新真机跑；triangle repair13 用的是 p410，其读数不能当作 p411 的行为证据。
- **不承诺**：这些改动不把模型判定变成数学证明（必要性判定、H 的语义判词、秘书的 clean/fault 轴仍是语言模型判断）；它们只是把模型判断放到可复核的位置，并让读侧能看见「没查成」。
