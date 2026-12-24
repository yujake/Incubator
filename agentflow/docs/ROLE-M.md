# 角色 M：主控调度

> 2026-12-24。一句话：M 是一个研究项目的「总调度」与用户接口——它读台账、决定派谁做什么、按什么顺序做，并把结果收敛成一份可读的交付。声明真身是 `specs/m.py::SPEC` 与 `specs/m.py::ACTIONS`，实现落在 `conductor.py` 与 `tools/conductor_tools.py`。

## 1. 定位：为什么需要 M

十一个角色各有不能越过的边界。分工清楚之后，还缺一个人回答「现在该派谁、按什么顺序、什么时候收手、最后交什么」——M 就站在这个位置。

M 是**调度者，不是研究者**：它没有动作表（`specs/m.py::ACTIONS == ()`），不产出任何领域对象，也不写知识表（`WRITE_SETS["M"] == frozenset()`；`write_set_of("M")` 返回全部 16 张在用表，是因为派生任务可能写任何表，M 在并发轴上与所有人串行）。也没有人能召唤它：`NON_SUMMONABLE == frozenset({"M"})`。它的典型误根写在 `specs/m.py::SPEC.brief.signature_error` 里：把派活本身当成结论——派得再多，如果交付没落盘、验收表空着、收工门没调，那也不算交付。

一句话记住 M：**让对的人做对的事，再把结果收敛成一份经得起收工门读的交付。**

## 2. 能干什么：三个真实场景

### 场景一：开工——读现状、定方向、把活派出去

M 先读：`conductor.state` 看表行数、猜想状态、`tasks` 规模、三条队列、`literature.unprocessed`、阈值与程序；`conductor.ledger` 看 `tree`/`stats`/`issues`/`verify`/`relays`；`conductor.board` 看板上未消项；`conductor.watch` 看任意任务树每节点的状态、`recent_steps`、`products`、`last_handoff`（`depth` 缺省 0 = 全树）。进新工作区先清点已有资产（`tables` / `ledger_assets` / `manuscript_assets`）——继承来的工作区没有会话记录，但资产已在盘上。要看盘就 `fs.*`；M 没有 `table.*`，读任务台账只有 `conductor.*` 内部读与 `fs.read data/*.json` 两条路。

派活只有 `conductor.summon` 与 `conductor.summon_many`（一批最多 8 个 target，给 `target_role`/`task`/`params`/可选 `instance`，不写 `instance` 就确定性补 `<角色>#N`）。**没有 `action` 参数**，由被派者自选。两者共用 `_summon_preflight`：取消/停机 → 可召唤与动作存在 → 参数 → `policy.check`（全部上限）。派错角色得 `unknown_role`；派 M 或不在出边里的得 `forbidden_edge`，拒信会现算绕路。派活写清四样：**派谁、要他做什么、依据哪条验收、产出落到哪**；`notify`（`summary` + `body`）留痕。派完先看返回值：`payload_preview` 与 `artifacts`（完整那份在 `out/tasks/<task_id>.json`）。

分工固定：A 收编用户点名的本地材料与检索；B 抽取/登记/洗稿；C 做关系读数；D 是研究侧总入口；E 只接 M 的核验脚本或 G8 复跑（研究执行归 D）；G 在方向落定后成文；H 审校（由 G 派）。M 不直连 F（`M→D→F`）、V（`M→B→V` / `M→D→F→V`）与 L（只走 `B→L`）。一批同类活用 `summon_many`、同角色不同 `instance` 才并发；按写集分波。

### 场景二：监控、分诊与纠偏

`conductor.patrol` 到点巡检，逐个 `patrol_verdict`（过/指导）；`review_child` 看一个子代理的全部读数与整棵名册树；`watch` 看每节点 `handoff`、产出是否落盘、卡在哪里。要指导就用 `conductor.guide(to=…, text=…)`——沿绝对编号链逐级由秘书转发，只有链尾看得到。被拒了换条路（换伙伴、换动作、或把缺口写进交付）；收到「请代唤」留言本轮必须处理：要么替它派，要么写明为什么没派。子代理交完差、不再需要它后，`retire_child(child_name=…, reason=…)` 销号（只有静默的可销）；收口 ≠ 销号，还要再派同类就新建。孩子名下不再需要的板项用 `void_items(item_ids=…, why=…)` 撤销。

**分诊（p411）**：M 的「交差之前：全量看 pending」技能已重写为「分诊是排优先级，不是清债」。pending 多不是坏读数——那是在办事项的存量，不是债、污点或 KPI；不可轻举妄动、不得终止真研究——未决命题、开放方向、未完成证明、探索性计划/实验，哪怕难、慢、久无进展，也要保留并推进或如实交接，不许用 `no_longer_needed`、`difficulty`、`void_items` 或叫停来关掉它们；能放弃或撤销的只有重复劳动，且要如实写 `basis`；算力充足，不要害怕多开子智能体——有独立方向就按写集分波、用 `summon_many` 多实例并发，不要为省预算或怕 pending 变多而串行。

用户说停就调 `conductor.stop`（理解意思后启动，不靠关键词）：不再新开任务 → 等在飞收尾 → 合成终态 → 落续跑简报 `resume_brief`；只有明确要立刻停才 `force=true`。`cancel` 是硬取消。

### 场景三：收工——把读数合成结论，向用户交付

M 在 `final` 前**必须在本趟调用 `conductor.closing`**。八格 `closing.DEFAULT_CHECKS`：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`；每格五态 pass / fail / unknown / na / blocked_pending_fix。`na` 不进分母也不是 pass；有 `na` 时 `machine_pass=false`，但只要没有 fail 且其余读数支持，`can_close=true` 仍可成立。`closing_verdict` 由八格、`goal_met`、名册全部销号、程序全部停止与 blocker 合成，退出码 0/1/2；运行退出码另按 `stop_reason` 分档（0–5）。**交付文案必须忠实**：不把 `na` 写成 pass、不虚报完成、不写没有依据的完成语；`voided_after_sign` 列交付风险。收工门看盘上那份，不管怎么收（预算耗尽/墙钟到点/原地打转）都要写交付说明与自检——交付说明就是 `final`；只写在对话里没落盘的交付不算交付。

交付本体与验收表落在既有落点（`documents` 一行 / `out/package/main.tex` + `main.pdf` + 编译回执）与 `out/package/ACCEPTANCE-TARGETS.json`（`ACCEPTANCE.md` 同落）。收工门报红时先读它点名哪张表，再决定派谁：`lit_candidates`、文献未处理、C 报告、审校文件、`reviewed_current_rows`、G8 可复跑、`MAPPING` 各有出口。预算余量低于阈值先把收工必需物落盘；给成文留时间（剩余墙钟不够时先派 G）。**缺 V 签**：M 没有 V 签的编辑权与获取义务；「攻」里出现 `statement_id` 就交 D 核签；E/F 拿着带 V 签的穷举报告来上报，按「上报」处理——派 D，不向下派 V。**G8** 证据只在 `experiments` 台账（`code_hash` + 整数 `exit_code`），不接受回执。**审校**由 G 派 H；**形式化**用户要时 M 派 B。

## 3. 关键工具逻辑与实现

M 的工具面 41 件 = `conductor.*` 24 件 + 时钟 9 + `fs.*` 6 + `program.*` 2。这一节按「读状态 → 派活 → 监控 → 收口 → 自愈」拆开关键几件。

### 3.1 读状态：`state` / `ledger` / `board` / `watch` / `acceptance`

- `conductor.state`：各表行数、猜想按状态、`tasks` 规模、三条队列（`queues.<表>.unfinished`）、`literature.unprocessed`、阈值与程序；`tables["tasks"]` 含顶趟行。它是 M 判断「现在有什么、缺什么」的第一读数。
- `conductor.ledger`：`tree` / `stats` / `issues` / `verify` / `relays`；召唤数看 `stats.started_total`。
- `conductor.board`：板上还挂着什么——工作项 + 走到哪一档 + 谁读的；每项带 `revoke` 格（`revocable` / `action` / `call` / `mode` / `code` / `why`），`revocable=true` 就照 `call` 抄参数去 `void_items`，别自己搬 id 再被拒。销号闸与收工闸都读它。
- `conductor.watch`：任意任务树每节点的状态、`recent_steps`、`subtask_refusals`、`products`、`last_handoff`（`depth` 缺省 0 = 全树；别的角色只有 `trace.children` 一层）。
- `conductor.acceptance`：读项目验收表（哪几行成立、读数原文可引用）；`conductor.role_spec`：读某角色的职责 / 交付 / 边界 / 政策 / 立场（不列动作与工具名）。

`tasks` 是板项与任务行的同一张表（没有单独的 `board.jsonl`）；名册落 `out/roster/<父>.jsonl`、`<父>-index.jsonl`、`<父>-retired.jsonl`，拒信落 `out/roster/refusals/<父>.jsonl`；`out/report/STATUS-<时刻>.{md,json}` 是 `status_report` 的产物。

### 3.2 派活：`summon` 与 `summon_many` 的参数与闸门

`conductor.summon(target_role, task, params=None, input_key="")`：`target_role` 一个角色；`task` 是派活文字（四样写清）；`params` 是动作参数（走参数接缝校验）；`input_key` 用于同键幂等。`conductor.summon_many(targets, why="")`：`targets` 每项给 `target_role`、`task`、`params`、可选 `instance`（同角色多个实例就靠它区分；不写则确定性补 `<角色>#N`）；一批最多 8 个 target（`summon_many_payload` 统一读键与补实例标签，工具体与循环里的 `_do_summon_many` 共用这一份）；返回里有 `waves`（按写集分波）与 `concurrent_peak`，看它们就知道「真的并发了没有」。`notify`（`summary` + `body`）留痕；不带就给框架派生行。两者都过 `Conductor._summon_preflight`：取消/停机 → 可召唤性与动作存在 → 参数 → `policy.check`（边、链长、循环、扇出、并发、总量、预算、墙钟）。派给不存在角色得 `unknown_role`；派 M 或不在出边里的得 `forbidden_edge`，`detail` 会现算绕路（`M→F` 指向 D）；`unknown_action` 是动作不在目标角色动作表里。

### 3.3 监控：`patrol` / `patrol_verdict` / `guide` / `review_child` / `wake_blocked`

`conductor.patrol` 给全树巡检读数（`patrol.interval_min` 有三档 20/30/50；监控回合 `MONITOR_TURN_TOOLS` 放行 `conductor.patrol` / `patrol_verdict`）。`conductor.patrol_verdict` 对每项给「过 / 指导」；`conductor.guide(to, text)` 沿绝对编号链逐级由秘书转发（`to` 认绝对编号链、`M->D1->F2->V1` 混写、或只写链尾由秘书现算路径；只有链尾看得到内容）；`conductor.review_child` 给某一子代理的全部读数与整棵名册树；`conductor.wake_blocked` 是只读审计（看有哪些 block 板项在等什么，不叫醒）；`conductor.post_task` 对任意角色发消息（收件人按名册名/绝对编号/角色名）；`conductor.escalate` 是子代理向父请求指导的入口，父读到后照常处置。

### 3.4 收口：`retire_child` / `void_items` / `ack` / `stop` / `resume_brief` / `cancel`

`conductor.retire_child(child_name, reason)` 销号（名册名如 `D1`；判定与落盘在秘书那一侧，只有静默的子代理可销——干完活了、名下没有它在等的计时器；收口 ≠ 销号）。`conductor.void_items(item_ids, why)` 撤销孩子名下不再需要的板项（`why` 必填、逐字进留痕；撤销让四个 open 读数各少一）。`conductor.ack` 对 stop-notice 项（含 `already_done` 幂等重试）写父行 `stop-acked:` 与 `edge-ack|` 落痕；`agent_loop._hear` 在 `mark_item_seen` 成功后也自动 ack——不 ack 则边释放不成立、子代理销号会卡。`conductor.stop` 优雅停止：不再新开任务 → 等在飞收尾 → 合成终态（无僵尸）→ 落续跑简报；只有明确要立刻停才 `force=true`。`conductor.resume_brief` 读续跑简报（做了什么 / 剩什么 / 从哪继续）；`conductor.cancel` 硬取消（不等收尾，协作式）；`conductor.ensure_project` 冷/热启动四态。

### 3.5 收工门：`closing` 的八格五态与结论

`conductor.closing` 跑收工门八格 + 同一次调用里的内容级验收读数（两层各自三态）。八格 `closing.DEFAULT_CHECKS`：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`；每格五态 `closing.CELL_STATUSES`：`pass` / `fail` / `unknown` / `na` / `blocked_pending_fix`。`na` 不进分母、也不是 pass；有 `na` 时 `machine_pass=false`；`can_close` 三态（True/False/None）由 `closing.closing_verdict` 合成：八格全 pass ∧ M 交的 `goal_met` ∧ 名册全部销号 ∧ 程序都停了 ∧ 没有 blocker；退出码 `tri_state_exit_code` 0/1/2 由同一份派生。`paper` 不是门（`RETIRED_CHECKS`），落 `readings.paper` 由 M 判断。`readings` 里的关键读数：`statements_unsigned`（无签且未放弃的非概念命题）、`unsigned_manuscripts`（有稿无签）、`reviewed_current_rows`、`review_verdict_not_accepted`、`run_evidence`（G8：正文引到的每个 `exp:` 号都在 `experiments` 有行、带 `code_hash` 与整数 `exit_code`）、`b_optimization_pending`。收工门报红时，M 读 `problems[].code` 与截图 `evidence`，按表派回对应角色再调一次。

### 3.6 自愈与继承：`selfheal.sweep`（S1–S6）

`start` / `--resume` 开局先跑 `selfheal.sweep`：**S1** 未消的 `expects=work` 项挂在已终态任务名下 ⇒ 转交给最近的存活祖先（没有活祖先就交唯一 M 顶趟）并开 message 项叫醒；**S2** 写权占用挂在已终态任务/实例名下 ⇒ 转交同族活实例，没有才标无主 + 开义务（`manuscripthandover.sweep_terminal_claims`）；**S3** 盘上有站得住的 fault 却没修复义务 ⇒ `obligations.ensure_fix_defect` 补开并叫醒；**S4** `verdict=成立` 而 `manuscript` 空的 pending 签 ⇒ 按行上记着的载体回填（自动钩子只写「记录载体 + 正文 sha 一致」那一档，候选唯一那一档不替你挑）；**S5** 继承依赖面里的未签概念 ⇒ 开「补良定义证明」工作项（`selfheal:concept-proof@<stmt>`）；**S6** 优化中 token 续跑/复位（`open_polish_read._reconcile_optimizing_on_startup`：B 在册就把义务送回 B、已销号/不在册就复位 `unoptimized`）。每类逐条给 `healed` / `unrepairable` / `nothing` 三态与理由；读不成 `checked=False`（不折成「没有要清的」）；幂等，账落 `data/selfheal-ledger.jsonl`。`--inherit-from` 加 `--preserve-ids` 走 `inherit_preserve.preserve_tables` / `preserve_manuscripts`（保留源号并抬计数器）；重编号时 `stale_stmt_ref_collisions` 拦旧引用撞新号（`inherit_stale_references`），继承落盘把优化中 token 复位 `unoptimized`。

## 4. 工作纪律

**必须先做的。** 先读再派：`state`/`ledger`/`board`/`watch` 是 M 的眼睛，`fs.*` 是它直接看盘的唯一方式；派活前先看清「当前有什么、缺什么、谁在飞」，开工先弄清领域全貌。派活必须走能力表与策略；越权边、超深度链、超预算轮次都会被拒，被拒时如实报告并换路。四样写清；一批同类活按写集分波、给不同 `instance`。研究侧执行由 D 主导：M 不自己派 E 做实验、不驱动攻坚、不替 D 决定下一步（亲自派 E 只限自己写的核验脚本与 G8 复跑）。用户表达停意就调 `conductor.stop`；发 `final` 前必调 `conductor.closing`。

**绝不能做的。** 不产出领域对象、不写任何知识表（通用写口与表级闸都拒）；不直召 F、V、L；不拿 V 签；不自己判哪份文献可靠（只认用户点名）；不重写论文正文——只许锚定替换已定稿的那几处（`fs.edit`），不许 `fs.write` 整篇；不删/移工作区文件（文件面只有 `fs.list/read/search/stat/write/edit` 六件）；不把「停」做成关键词匹配；不把只读调用当进展（现状侦察最多一次，随后必须派活或留言）；不替角色下结论；不预判「这题做不了 / 太难」；不把多个方向塞给同一个下属。

**失败、三态与留痕。** `summon` 的拒信带理由码：`forbidden_edge`（会现算绕路）、`unknown_role`、`unknown_action`、`budget_*`、`depth_*` 等；被拒不是失败，是信息——换伙伴、换动作或如实写进交付。`conductor.ack` 对 stop-notice 项写父行 `stop-acked:` 与 `edge-ack|` 落痕；`agent_loop._hear` 在 `mark_item_seen` 成功后也自动 ack——不能省，否则子代理销号会卡。`patrol`/`patrol_verdict` 在监控回合放行；`revoked_recent` 里的项不欠 ack。被无主稿通知按角色地址挂（不挂顶趟 M 名下），M 可按三档证据 void 同族通知。

**等待、取消与预算。** 等下属用挂机不要反复看：`clock.timer_start(wait_for=<名册名或 task:编号>, reason=<目的>)`（认名册名、绝对编号、`task:<号>`，与 `after_sec` 二选一）；周期性巡查用 `clock.periodic_start`；「谁先回来都行」的意图用 `clock.wait_any`。长文本不要内联进 `params`（引号/换行没转义 ⇒ 连着三次 `bad_json_limit` 整趟作废）——先 `fs.write` 落盘，再传路径。M 不能把「没查成」折成「通过」；`closing` 的 `unknown` 要如实交回用户；`na` 不是 pass。

**自愈与继承（开头自动做的）。** `start` 与 `--resume` 开局先跑 `selfheal.sweep`：S1 死父项转交、S2 占用转交、S3 补开修复义务并叫醒能改的人、S4 给空载体补签载体、S5 未签概念补良定义证明、S6 优化中 token 续跑/复位。`--inherit-from` 加 `--preserve-ids` 保留源号并抬计数器；重编号撞旧引用受控拒 `inherit_stale_references`；继承落盘把优化中 token 复位 `unoptimized`。

## 5. 协作方式

M 没有入边（没有「召唤主控」），行动一律以自己在 `tasks` 里发起；与用户通过 CLI / Web / `final` / 插话交互。出边是 **A、B、C、D、E、G、H** 七条——不直连 F、V、L。

一个按情形的交接故事：用户说「研究这个方向并写成论文」→ M 读 `state` 清点资产，派 A 检索、派 D 立题 → D 派 F 攻坚、派 E 做实验；F 的稿由 V 签、经 D 携带给 B 收录；M 用 `watch`/`ledger` 看进度，需要时 `guide` 一句话、派 C 做 `proof_chain` 核链、把被拒的任务换个伙伴补派 → 方向落定后 M 派 G 成文，G 自己派 H 审稿、缺定义召 D 生产 → 论文与验收表落盘后 M 调 `closing` 读八格，把红格派回对应角色，再调一次 → 名册 `retire_child` 销号、程序停掉 → `final` 交一份如实的交付说明。用户说停时 M 调 `conductor.stop`、等在飞收尾、落续跑简报，下次 `--resume` 接着干。

M 在这条链上不可替代的地方：**它是唯一能派活的人，也是唯一能调 `conductor.closing`、向用户说 `final` 的人**。所有角色各自把一段做对；把它们组织成能收口的工程、并在收口时对读数负责，是 M 的位置。

## 6. 关键边界与常见误读

1. **「M 是最懂数学的那个」——不是。** M 是调度者，不是研究者；不产出领域对象、不写证明、不判数学对错。它的价值是让对的人做对的事。
2. **「M 能直接派 F / V / L」——不能。** 出边只有 `A B C D E G H`；派 F 会得 `forbidden_edge` 并指向 D；V 只能经 B 或 D→F→V；L 只走 B→L。
3. **「pending 多就是坏读数，要赶紧清掉」——p411 明确反对。** pending 是在办存量，不是债；不得终止真研究，能放弃/撤销的只有重复劳动；算力充足，按写集分波多开子智能体。
4. **「M 写集为空所以什么都不能写」——分清口径。** 它不写知识表、不产出领域对象；它写的是编排状态（`tasks` 行、板项、停止回执、续跑简报）；`write_set_of("M")` 在并发轴上按全表串行。
5. **「M 可以自己判谁对谁错、自己定等级」——不能。** 等级由 `evidencebits.derive_grade` 与 V 的签现算；M 读 `closing` 与 `ledger` 的读数，不替角色下结论。
6. **「`machine_pass` 是收口目标」——不是。** 权威是 `can_close=true` 与 `verdict=pass`；有 `na` 时 `machine_pass` 必为 false——那不是门红。

## 7. 源码与复算指针

- 声明与政策：`specs/m.py::SPEC`（`duty`、`boundary`、`policy`、`signature_error`、`deliverable`）、`specs/m.py::ACTIONS == ()`；`agent_prompts.system_prompt("M", registry=…)`；`agent_skills` 的 M 技能（把用户一句话拆成三件可派的活、规划与按写集分波、卡住了先定位、用户说停先 `conductor.stop`、收工前三样对齐、p411 的「全量看 pending」）。
- 实现：`conductor.py`（`Conductor`、`_summon_preflight`、`_set_item`、`ack_items`、`note_stop_ack`、`patrol`）、`tools/conductor_tools.py`（24 件 `conductor.*`）、`obligations.py`（`_wake_fixer_via_dispatcher`、`ensure_fix_defect`）、`selfheal.py`（S1–S6）、`open_polish_read.py::_reconcile_optimizing_on_startup`。
- 判据与词表：`capabilities.CAPABILITIES["M"]` / `ALLOWED_EDGES["M"]` / `WRITE_SETS["M"]` / `EMPTY_WRITE_SETS["M"]`、`policy.check`、`closing.DEFAULT_CHECKS` / `CELL_STATUSES` / `closing_verdict` / `tri_state_exit_code`、`schema.TASK_OUTCOMES`、`agent_loop.B_OPTIMIZATION_PENDING_CODE`。
- 关键测试：`tests/test_m_prompt_protects_real_research.py`、`tests/test_m_prompt_has_no_stale_design.py`、`tests/test_m_learns_to_stop_through_conductor_stop.py`、`tests/test_m_patrol_interval_and_pending.py`、`tests/test_cl1_must_run_the_closing_gate.py`、`tests/test_align_m_delivery.py`。

复算（`agentflow/` 下，`$env:PYTHONPATH='src'`）：

```powershell
python -c "from agentflow import specs,capabilities as C;print(len(specs.action_table()['M']),sorted(C.ALLOWED_EDGES['M']),sorted(C.WRITE_SETS['M']))"
python -c "import agentflow.closing as CL;print(CL.DEFAULT_CHECKS)"
python -c "from agentflow import agent_prompts as AP;print(AP.PROMPT_VERSION)"
```
