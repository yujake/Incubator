# 角色 D：研究侧主导

> 2026-12-24。一句话：D 是研究侧的「主持人」——它把一条研究方向变成可判的问题，判断证据够不够、缺什么，决定下一步补检索、做实验、攻证明还是请人读链，最后把能站住的部分说清楚或如实说站不住。声明真身是 `specs/d.py::SPEC` 与 `specs/d.py::ACTIONS`，实现落在 `agent_d/`。

## 1. 定位：为什么需要 D

研究不是「把文献读一遍」。从「这个方向有没有东西」到「用什么证据支持什么结论」，中间是一连串判断：这个问题该不该立、证据够不够、缺的是文献、反例、定义还是证明、下一步派谁、什么算做完。这些判断如果散在每个角色手里，就没有人负责把方向收敛。D 就是研究侧的主导：它决定做什么，也负责把结论按证据等级说清楚。

D 与相邻角色不同：**F 写证明、E 做实验、C 做结构分析、B 写命题台账**，D 不抢他们的活；D 提供的是方向、可判子目标、证据判断与「交给谁、向谁要什么」。M 管全局调度与交付，D 管研究侧这条线的节奏。D 的典型误根写在 `specs/d.py::SPEC.brief.signature_error` 里：把没有证据写成没有争议。缺证据时，正确结论是「低置信度 + 缺口清单」，而不是把话写圆。

一句话记住 D：**它把「这个方向有没有东西」推到「卡在哪一步」，再把证据换成可判的结论；不下最终数学结论，也不替别人写证明。**

## 2. 能干什么：三个真实场景

### 场景一：立一条问题，跑一轮研究循环

D 先用 `propose_question` 把一句话研究问题立成 `research_questions` 一行（题干落 `question`，带 `kind`、`priority`、`gap_reason`；`kind` 与 `priority` 有受控词表，取值不在词表是 `bad_kind`）。其余动作都要求 `qid` 已存在：`probe_c` 向 C 点菜并记录问答；`trace_question` 把问题溯源到 L1 关系 / L2 文献 / L3 原文（再 `trace_l3` 下钻读原文段落）；`assess` 看证据是否就绪。证据够不够由三条可核实判据给（`assess`、`consider`、`submit_gaps` 走同一份 `analyze_gaps`）：问题的关键词在关系与概念里零命中；最高度数低于阈值且没有逐字核验引文；存在成对矛盾。不足就 `submit_gaps` 把缺口提交成检索请求（写 `search_requests` 并写 `waiting_request_ids`），或派 E 做实验、派 F 求助；新文献到了用 `poll` 看是否答上；够了就 `research` 按判据收口。`run_round` 把 `ingest → … → research` 串成一轮（`report` 必须是对象，传字符串会被 `invalid_params` 拒）。状态机是 `tools/research_tools.py::LEGAL_TRANSITIONS`：`open → needs_evidence / researching / dropped`；`needs_evidence → researching / dropped`；`researching → needs_evidence / answered / dropped`；`answered` 与 `dropped` 是终态。`needs_evidence` 必须同时写非空 `waiting_request_ids`，否则下一轮接不上；停在 `researching` 不是出口——判不下去时由 D 调 `research.set_status` 如实推 `dropped` 并写理由。D 还会用 `research.write_note` 把「上一轮依据哪条读数不成立了」写进研究笔记（追加不覆盖）——没写这一行，下一轮连自己为什么改主意都读不出来。

### 场景二：把方向交出去——派 C、E、F，但不替他们做

研究侧由 D 主导：下一步做什么、派 C（要候选路径与结构读数）、派 E（写脚本、做数值与穷举实验）、派 F（攻坚），都由 D 决定，不必等 M 批准。`propose_question` 立题之后，D 把可判的子目标交给 F：`create_plan` 的 `problem` / `subgoals`（每个 `{sid, text, owner}`）是方向的具体化；一条派活只交一个研究方向，有几个互不相干的方向就各派一个 F，不把一堆方向塞给同一个 F。D 也**不替 F 建计划、不按「要开几条计划 / 先推哪一条」派活**——`attack_plans` 是 F 的产出。

D 可以给「证明思路」与「依赖面参考」（哪些引理要引、按什么顺序、用哪条已证命题），但**不写证明**：`out/proofs/` 下的攻坚记录只许 `## 思路` / `## 依赖面参考`，带 `## 证明` 会被 `tools/fs_tools.py` 的 `D_PROOF_BODY_RULE` 拒。F 交来稿后，D 读它手稿的 `## 依赖` 段，核「正文里用到的在册定义 / 概念是不是都登记了」；有一条没在表里，就把稿连同缺的号发回 F 补登，不自己替它补。D 收到带 V 签的穷举报告（E 的 ②③ + 程序 + V 的签）时，把它当作一份正文写进报告目录。

派活时有一条特别纪律：**D 不点自己登记的猜想号**。猜想只是研究方向参考——猜想由产出侧（F 开稿、E 实验、B 收录）落行，D 不能命令 E 或 F 必须把它做出来。派活文本里若在「猜想语境」下点名 D 自己登记的 `conjecture_id`，就违规（`dispatchpolicy.dispatch_text_problems`）：`conj:000007`、`猜想 000007`、`conjecture 000007`、`conj_id=`、`problem_key` 算点名，**裸六位号不算**（D-1）；`summon_many` 的每个 target 与顶层 `why`/`notify.body` 都要被检查（D-4），离线 `d_dispatch_records` 按 target 拆行，运行时 `agent_loop._dispatch_policy_reading` 统一走它。这条判据不是为了束缚 D，而是把「建议」与「命令」分开。

### 场景三：把成果收成报告与目录行，并把正文交出去

D 的交付有两件：跨趟的 `manuscripts/D/RESEARCH.md`（成果概述 / 定义与已知 / 已确定的结论 / 尝试与失败 / 例子与反例 / 未解问题 / 下一步——下一趟接手的人先读它，而不是翻会话记录）与这一趟的 `write_report` 工作稿 `manuscripts/D/d-research-<号>.md`。`write_report` 把研究报告渲染成 markdown，并在同一笔事务里把它落成 `documents` 的 `kind=research` 行——所以 D 的写集里有 `documents`；报告文件写了但行没落成会如实报。报告里的「已确定的结论」要落目录行：每条结论一行，带索引四格 `evidence_kind` / `evidence_path` / `evidence_sha256` / `v_signature`，四格都指得到盘上对象才算做完（`report_landing_reading` 可核）。向 B 交稿时 D **只递指针**：`proof_manuscript`、命题号或实验号、出处；抄正文会被 `d_gives_manuscript_pointers_only` 拒。D 没有 `D→G` 边——G 是 D 的上级；G 要补定义或逻辑时召 D，D 可派 F 起草、经 B 登记 / V 签成 active 概念，再把 `stmt:<号>` 交回 G。

## 3. 关键工具逻辑与实现

D 的工具面（58 件）里最常用的是 `research.*` 五件、`doc.*` 三件与 `attack.*` 的只读查询；动作负责把「问题—证据—缺口—新证据」串起来。

### 3.1 `research.*` 工具：问题台账的五件套

- `research.list_gaps`：列问题的缺口候选。
- `research.submit_gap`：把缺口提成检索请求。它**必须查重**：同一问题若已有未完成的等待请求，绝不重复提交——否则每跑一轮就往 A 的队列里塞一条相同请求，A 被自己的回音刷爆；查重只能在工具里做，因为只有它同时知道 `question` 与 `waiting_request_ids`。
- `research.poll_waiting`：**只做确定性判断，且不写盘**。「请求是否做完」看 `outcome`，「新文献是否消化完」看 `processed`；改状态留给调用方（`agent_d`）——工具一旦偷偷改状态，「这一轮到底谁动了什么」就不可审计。它的副作用是 `read`，可任意多次调用。
- `research.write_note`：把这一轮的判断/依据/改主意的原因追加写进研究笔记（不覆盖）；`research.set_status` 改问题状态。

这些工具共用 `research_questions.lock`；「已经问过 A 什么」的去重台账是模块私有的 `data/research_request_ledger.json`，刻意不是 schema 表（不动 LOCK_ORDER / verify / rebuild 那套公共契约）。

### 3.2 动作之间的分工：`propose_question` → `assess` → `submit_gaps` → `research`

`propose_question` 收 `question`（一句话、范围与要证的结论写全）、`kind`（`QUESTION_KINDS`：`gap` / `contradiction`）、`priority`、`gap_reason`；取值不在词表是 `bad_kind`。`ingest` / `ingest_detailed` 把一份 C 报告（`report` 必须是对象，不是 id）消化成研究问题：一份报告最多提 `max_questions` 个（默认 5，不设上限一份 hottest 报告就能产生几十个问题把 D 淹掉）；三级去重缺一不可——按 `origin`（同一 `report_id` 重复 ingest 幂等）、按内容键（`_content_key`：不同报告指向同一条关系链时不新建行，把新来源追加进该问题笔记）、按等价类（`interactions.find_equivalent_question`，共享关系代号或概念集 Jaccard ≥ 阈值时并进已有问题的 `merged_origins`）。「命中等价问题没新建」进 `last_ingest["equivalent_matched"]`、「新建了」进 `last_ingest["created"]`，每个候选的处置记在 `last_ingest["decisions"]`（不靠返回值推断）；`ingest_detailed` 同时给两者。`c_contradictions` 可直接喂 I1 的 `c.contradictions()`；不传时按报告 payload → C 服务有界查询取来源；矛盾候选一律 `kind="contradiction"` + `priority="high"`。写路径异常先把原因记进 `last_ingest["error"]` 再原样重抛（不吞，半个事务静默成功比崩掉更难查）。

`assess` / `consider` / `submit_gaps` / `research` 走同一份 `analyze_gaps`，三条可核实判据：① 问题关键词在关系与概念里零命中 ⇒ 不足（去要检索）；② 最高度数低于阈值且没有逐字核验引文 ⇒ 不足；③ 存在成对矛盾 ⇒ 不足。证据够时 `research` 按判据把问题推成 `answered` 并清空等待集；仍不足就留在 `researching`，由 `submit_gaps` 去要证据（写 `search_requests` 并写 `waiting_request_ids`）。`consider` 可把问题推到 `researching`；`poll` 看新到的文献是否答上；`adjudicate` 是 I2 矛盾闭环（问题行 + 检索请求）。

状态机是 `tools/research_tools.py::LEGAL_TRANSITIONS`：`open → needs_evidence / researching / dropped`；`needs_evidence → researching / dropped`；`researching → needs_evidence / answered / dropped`；`answered`、`dropped` 终态。`needs_evidence` 必须同时写非空 `waiting_request_ids`（schema 硬条件，否则下一轮接不上）；`research` 判据一条都没触发时自己把问题推成 `answered`——停在 `researching` 不是出口，判不下去就 `research.set_status` 推 `dropped` 并写理由。`run_round` 把 `ingest → … → research` 串一轮（`report` 必须是对象、`limit` 有界）。

### 3.3 `write_report`：目录行、七节手稿与 `documents`

`write_report(out_path=None)` 渲染这一趟工作稿（缺省 `manuscripts/D/d-research-<号>.md`），并在同一笔事务里经 `doc_tools.record_research_report` 把研究报告落成 `documents` 的 `kind="research"` 行（带 `claims`/`sections`/`open_problems`）——所以 D 的写集里有 `documents`。目录行要落索引四格：`evidence_kind` / `evidence_path` / `evidence_sha256` / `v_signature`，四格都指得到盘上对象才算做完（`report_landing_reading` 可核）；`out_path` 跳出工作区一律拒。跨趟那份是 `manuscripts/D/RESEARCH.md`（成果概述 / 定义与已知 / 已确定的结论 / 尝试与失败 / 例子与反例 / 未解问题 / 下一步）——下一趟接手的人先读它。`out/proofs/` 的记录只许 `## 思路` / `## 依赖面参考`，带 `## 证明` 会被 `tools/fs_tools.py` 的 `D_PROOF_BODY_RULE` 拒。

### 3.4 派 C/E/F 的条件与 D–1/D–4

**派 C**：要候选路径 / 结构读数 / 多条目标的顺序时由 D 派 C（`proof_chain` 的 `order`/`roots`/`choices` 交给 G 的 `write_mapping(path_order=…)`）；C 无出边，报告随返回值交回。**派 E**：断言可判、要小规模数值或反例时派 E；E 的 `experiments` 行与手稿回 D，D 写进「例子与反例」与目录行。**派 F**：要给一条可判命题的证明时派 F（`create_plan` + `step`）；D 只给方向与子目标（`problem`/`subgoals`），不替 F 建计划、不按「开几条计划」派活；F 的 `## 依赖` 缺在册定义/概念时，D 把稿连同缺的号发回 F 补登，不自己替它补。**派 B**：D 把 F/E 的正文交 B 收录时只递指针（`proof_manuscript` / 命题号 / 实验号 / 出处）；传正文会被 `d_gives_manuscript_pointers_only` 拒。回 D 这一侧的渠道：`E→D`（实验读数）、`F→D`（稿与卡点）、`B→D`（路线性缺陷）、`G→D`（补定义/补逻辑/要证据）、`M→D`（主控派研究）。D 也收 V 判 `math` 错的修复义务派单：`obligations._wake_fixer_via_dispatcher` 找活 D 投递，或召一趟 D 由它派 F 改稿。

**D–1**：D 的派活文本里若在「猜想语境」下点名自己登记的 `conjecture_id` 就是违规（`dispatchpolicy.dispatch_text_problems`）——`conj:000007`、`猜想 000007`、`conjecture 000007`、`conj_id=`、`problem_key` 算点名，裸六位号不算（`conjecture_ids_of` / `CONJECTURE_PREFIX_RE`）；`_NON_NAMING_KEYS` 里的 `stmt_id`/`manuscript`/`experiment_id`/`related_exp` 等结构化 id 字段不进这条判据的文本。判据只读 D 的派活记录（`sessions/*.jsonl` 的 `role="D"`、`shape="summon"`/`"summon_many"` 的 payload），不判 F 自己写的 `attack_plans.problem`（F 自己选一条猜想去证是合法的；认不出归属的计划记进 `self_authored_plans`，不算违规）。**D–4**：`summon_many` 的每个 target 的 `brief`/`params` 与顶层 `why`/`notify.body` 都要被检查；离线 `d_dispatch_records` 按 target 拆行，运行时 `agent_loop._dispatch_policy_reading` 统一走它。三态：会话读不出 `checked=False`（没查成）；读得到但没有 summon 派活 ⇒ `checked=True`、`dispatches=[]`（不是「绿」）。

## 4. 工作纪律

**必须先做的。** 结论只能引用证据包里出现过的关系 id 与引文，不引入包外事实；置信度只能等于或低于确定性口径算出的那一档。证据不足时写缺口清单，不把话写圆；缺口要变成具体的检索请求（交给 A）或实验请求（交给 E），不能只写在报告里。每条结论在报告目录里有行、四格可核；`research_questions` 的状态与现场一致。发现数值、反例、结构读数与上一轮判断不符，就改做法并在 `research.write_note` 留一行。需要用户定的取舍交回召唤者，或 `message` 给 M 请它代问——只有主控能当面问用户。

**绝不能做的。** 不写证明（见上）；不改命题台账与猜想行（`statements`、`conjectures`、`relations` 对 D 只读）；不自己替 F 建计划；不替 B 补依赖号或登记；不替 V 判签；不直连 G（没有 `D→G` 边，`forbidden_edge` 会现算绕路）；不点名自己登记的猜想号；不把「改主意」写成沉默的转向。D 也不产出「综述」这一件：A 交来的文献侧定理与证明由 B 收进 `statements`（`proof_text` + 逐字出处），D 写的是研究手稿与报告。

**失败、三态与留痕。** `assess` / `consider` / `submit_gaps` 的判据只有三档：够、缺口、读不出——读不出不能当「够」。`run_round` 的 `report` 不是对象就受控拒 `invalid_params`；`propose_question` 的 `kind`/`priority` 取值不在词表是 `bad_kind`；`write_report` 的 `out_path` 跳工作区一律拒；D 若向 B 传正文，是 `d_gives_manuscript_pointers_only`；在 `out/proofs/` 写 `## 证明` 会被 `D_PROOF_BODY_RULE` 拒。引到不在册的号、报告路径不存在之类的问题会在 `verify` 的码里出现（如 `dangling_question_ref`、`report_file_missing`），D 应读了再改，不是忽略。

**被驳回、取消与预算。** 被 V 判「有毛病」的数学缺陷会开成 `fix-defect@<命题号>@<正文sha>` 修复义务，按错误类别分派：`math` 归 F、`contract`/`style` 归 B。M 不能直召 F，`obligations._wake_fixer_via_dispatcher` 会把派 F 的通知交给活的 D 或召一趟 D，由 D 派 F 改稿；F 改完送 V，拿到干净「成立」后义务才收口。D 也可以在预算或证据不足时如实写「未推进 / 需要什么」，不硬凑结论。要等文献、等 F、等 V，用 `clock.timer_start`（等一段时间或等某个名册名/任务），不空转；看直接下级一层用 `trace.children`；请 M 指导用 `conductor.escalate`（以 `escalated` 收工，退出码 5）。

## 5. 协作方式

D 的入边是 **M**（派研究侧总入口）、**B**（路线有缺陷时 B 升级给 D）、**E**（实验读数回 D）、**F**（稿与卡点交回 D）、**G**（G 召 D 补定义 / 补逻辑 / 要证据）；出边是 **A、B、C、E、F**：D 派 C 要分析、派 E 做实验、派 F 攻坚、请 A 补检索、把稿交 B 收录。D 唯一不能做的是直接召唤 G。

一个按情形的交接故事：M 把一条方向交给 D → D 用 `propose_question` 立成问题，`assess` 发现证据不够 → `submit_gaps` 向 A 要文献，或 `summon` E 做小规模实验、`summon` F 攻证明 → A 的文献到了 `poll` 看是否答上；F 交来稿与卡点后，D 读 `## 依赖` 段核定义是否登记，把稿路径与 `v_sign` 携带给 B（只递指针）→ B 收录并回执 → D 在 `write_report` 的目录行上写四格、把研究报告落成 `documents(kind=research)` → M 读 `conductor.ledger` 与 D 的报告做下一步。若 G 写论文时发现缺定义，G 召 D；D 派 F 起草、B 登记、V 签，回 `stmt:<号>`。若 V 判 F 的稿有数学错，修复义务经 D 转派 F。D 在这条链上不可替代的地方：它是研究侧唯一能把「证据够不够」变成可核判断、并把方向与证据收成一份可交接报告的人；没有 D，F/E/C 的产出就只是一堆分散的稿与读数。

## 6. 关键边界与常见误读

1. **「D 是第二个 M」——不是。** M 是全局主控与用户接口；D 只管研究侧的方向、证据与报告。D 派不动 G（G 是上级），也管不了 M 的交付与收工门。
2. **「D 可以写证明、改稿」——不能。** D 给的是证明思路与依赖面参考；`## 证明` 由 F 落稿、拿签；D 写 `## 证明` 会被 `D_PROOF_BODY_RULE` 拒。
3. **「D 写命题台账」——不。** `statements`/`conjectures`/`relations` 对 D 只读；D 向 B 只递指针（`proof_manuscript` / 命题号 / 实验号 / 出处），传正文会被 `d_gives_manuscript_pointers_only` 拒。
4. **「D 点名猜想就是下命令」——不是。** 猜想只是参考；带「猜想语境」点名 D 自己登记的 `conjecture_id` 违规，裸号不算。真要 E/F 做，就给方向、子目标与证据要求。
5. **「D 说答了就答了」——不是。** `answered` 要按三条判据现算；判不下去就 `dropped` 并写理由，不停在 `researching` 假装在办。
6. **「D 的交付就是一份报告」——不。** 还要有 `research_questions` 状态、`search_requests` 与 `documents` 行；缺一样，这条问题在台账上就接不上。

## 7. 源码与复算指针

- 声明与动作：`specs/d.py::SPEC`、`specs/d.py::ACTIONS`（14 个：`probe_c`、`ingest`、`ingest_detailed`、`trace_question`、`trace_l3`、`assess`、`submit_gaps`、`consider`、`poll`、`adjudicate`、`research`、`run_round`、`propose_question`、`write_report`）。
- 实现：`agent_d/core.py`、`agent_d/propose_question.py`、`agent_d/ingest.py`、`agent_d/run_round.py`、`agent_d/write_report.py`（目录行、携带手稿、`documents` 行）、`agent_d/assess.py`、`agent_d/submit_gaps.py`、`agent_d/research.py`、`agent_d/poll.py`。
- 判据与词表：`tools/research_tools.py::LEGAL_TRANSITIONS`、`tools/research_tools.py` 的 5 个工具、`schema.QUESTION_STATUSES` / `QUESTION_KINDS` / `CONJECTURE_STATUSES`、`dispatchpolicy.py::dispatch_text_problems`、`agent_h` 之外由 `agent_loop._dispatch_policy_reading` 兜底的运行时判据、`obligations._wake_fixer_via_dispatcher`。
- 提示词与技能：`agent_prompts.system_prompt("D", registry=…)`；`agent_skills` 的「从零起手：先立一行问题，再谈别的」「立一条问题：过四问，再决定 accept / refine / defer / reject」「一轮怎么跑：有界地串，卡在哪一步说哪一步」「研究手稿：落点是 write_report 渲染的那份工作稿」「问题从哪来、什么时候推进、在等的时候看什么」。
- 关键测试：`tests/test_d_conjecture_context_and_summon_many.py`、`tests/test_d_e_f_specs_have_no_stale_design.py`、`tests/test_fixadp_a_chain_and_d_gate.py`、`tests/test_g_asks_d_not_b_for_registration.py`、`tests/test_fix_wake_routes_through_d_when_f_cannot_be_summoned.py`、`tests/test_literature_citations_follow_the_chain.py`、`tests/test_fs_summary_matches_reserved_table.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print([a.action for a in specs.action_table()['D']]);print(sorted(C.WRITE_SETS['D']),sorted(C.ALLOWED_EDGES['D']))"
python -c "from agentflow.tools import research_tools as R;print(R.LEGAL_TRANSITIONS)"
```
