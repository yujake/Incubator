# 监视与巡检：谁在看、看什么、看到以后能做什么

研究在跑的时候，“有没有人在动”不能靠猜。agentflow 的监视分成三层：一是随时可读的现状读数（`conductor.state` / `board` / `watch` / `patrol`、会话事件、名册与网页）；二是主控 M 的定时轮查（挂一条计时器，到点执行固定的巡检动作）；三是起跑与停机时框架自己做的自愈（把盘上已知的存量病态收干净）。此外还有一类特殊的“监控回合”：循环被唤醒时，如果投递过来的只是纯通报、没有要它干活的内容，这一回合的出口就被收窄，免得把一次叫醒变成偷偷开新研究方向。

## 1. 巡检看什么：三态与逐项读数

**`conductor.patrol`（M 专属，只读）** 一次拿全所有活跃子代理。它按名册深度优先遍历“活着的代理”（台账行 `kind` 为空、`status` 属活跃档、不是顶趟行），逐项给出：`code` / `chain` / `chain_text` / `name` / `role`；`state` 与 `state_label`（`flying` 在飞、`standby` 待机、`silent` 静默、`unknown` 未读到，由 `agent_state` 一处判）；`status`；`doing`（任务、动作、步号、步时刻、停顿时长、最近一次被拒）；`board`（未消板项、正在做哪项、还有几项）；`timers`（目的、等谁、已等多久、还有多久、状态）；`last_guidance`（relay 编号、时刻、正文、跳数、送到谁）；`unconsumed`（已落定、产出没被消费的子代理）；`notes`。

顶层另有 `checked`、`root`、`count`、`order`、`by_state`、`anomalies`、`clock`、`own_pending`、`reason`；`order` 就是这一轮合法的活跃号清单，`own_pending` 是 M 自己相关的未消项。`conductor.review_child(code)` 用同一份实现看一个号并附整棵名册树。

**`conductor.watch`（M 专属，只读）** 看任意一支任务树：`task_id` / `role_name` 选根，`depth`（0 或缺省 = 全树）、`window` 给最近几步。每个节点给 `status`、`outcome`、`recent_steps`、`subtask_refusals`、`products`、`last_handoff`；顶层另有 `silent_children`（交过差的子代理编号）与 `child_wait_invariant`（“活跃子代理 ⇒ 必有一条等它的计时器”的逐父读数）。普通代理只有 `trace.children` 看一层。

**`conductor.state`** 是一屏全局：各表计数、猜想分布、`tasks` 全量、`programs`（在跑与无主、`no_timer`、`finished_but_alive`、`pid_reused` 三类异常）、`wall_clock`、`budget`、`ledger_assets`、`manuscript_assets`、`proof_chain_report`；只给读数，不构成门。**`conductor.board`** 看板上还挂着什么：一行一个工作项，`expects=ack` 读过算完，`expects=work` 交付算完；读不成抛错（`checked=false` 不是空板）。

所有读数守三态：台账读不成，`patrol` 一条不列并说明“判不了谁是活跃子代理”；时钟读不成，条目照列但每条 `state` 都是 `unknown`。`anomalies` 会把读不成、等子不变量破了（在飞却没等它的计时器）、名册断链、`unknown`、静默却还占活跃行等逐条点名。

## 2. 定时轮查：什么时候巡、按什么步骤

轮查是 M 的一条特殊计时器：`reason="轮查"`、`kind` 仍是 `timer`。它**只**在 `_park_gate` 真的要挂机的两支里由 `_arm_patrol_timer` 自动挂上：

- 只有 M 挂（`PATROL_ROLE = "M"`）；子代理不挂——它没有 `conductor.patrol` 可执行；
- 同一时刻恰好一条：已有 pending 的轮查就 `skipped="already"`，不会越挂越多；
- 间隔现读 `settings.patrol.interval_min`，三档 **20 / 30 / 50 分钟**，缺省 **20**；环境变量 `AGENTFLOW_PATROL_INTERVAL_MIN` 优先。非法值报错、这一拍不挂，不悄悄用别的值。

到点正文不是一句提醒，而是一套四步 SOP（`patrol_sop_text`，抬头 `轮查到点：`，末尾附当拍异常清单）：① 立刻调 `conductor.patrol`，一次拿全；② 对每一个活跃子代理给结论——`conductor.patrol_verdict(code, "pass")` 或 `conductor.patrol_verdict(code, "guide", text)`，也可用 `codes=[…]` 一次交全；③ 结完这一轮才允许自由行动；④ 再要挂机时框架会自动挂下一条，不要手工再起。轮查那一拍**不是**监控回合：`_deliver_mailbox` 把轮查唤醒从 `wake_list` 里摘掉，正文由 `_patrol_wake_block` 投进增量，所以它按普通回合走 SOP，不套出口限定。

**`conductor.patrol_verdict`（M 专属）** 的输入是 `verdict`（`pass` / `guide`）、`code` 或 `codes`、必要时 `text`。规则与读数：

- `pass` 只落一条痕迹，不改任何人的台账或任务；`guide` 复用 `conductor.guide` 沿秘书链逐级下发到链尾，正文只到链尾那个代理，每个号各记一行 `out/secretary/relay.jsonl`（`kind="patrol_verdict"`）；
- 一轮用 `codes` 给全时，`missing` 点名这一轮漏掉的活跃号；有漏号则聚合 `status="incomplete"`、`ok=false`——“漏掉任何一个活跃号都算没做完”是机器判据，不是教法；
- 单码形态 `missing_checked=false`（漏没漏判不了），不折成 `missing=[]`；
- 号不合法、不在名册、已静默 ⇒ 逐号 `refused`；链解析失败或没查成 ⇒ `status="unknown"` / `refused`，不冒充送达；`trace=false` 时说清“结论的落痕没写成，巡过了这件事没有账”。

销号、作废仍走 `conductor.retire_child` / `void_items`，不在 `patrol_verdict` 里。

## 3. 监控回合：什么时候是、能做什么

M 在 `_park_gate` 第 ③ 支“消费到等谁的唤醒”、`autonomy` 的轮边界（`monitor_of` 非空）或收到纯通报时，这一回合可能是监控回合，但**被唤醒本身不是判据**。判据在 `workdemand.monitor_turn_verdict`：看这一拍以及刚过去两拍（`FRESH_STEP_WINDOW = 2`）投到它板上的东西里，有没有一条“要它干活”——

- `expects="work"`（不论 `kind`）；
- `kind="message"`（有人写信给它）；
- `kind="notice"` 且 `input_key` 以 `relay@` 开头（沿秘书链下发的指导）。

有任意一条 ⇒ **执行回合**：不套监控限定，工具面照常。只有纯通报——`notice` 的收工汇报、`clock:<timer>` 的到点通知、兜底保活——才判 **监控回合**（轮查唤醒单独摘出，见 §2）。板上读不成时回落为监控回合并如实报 `checked=false`。

监控回合里放行的**形状**（`MONITOR_TURN_SHAPES`）是 `tool`、`summon`、`summon_many`、`note`、`final`；其中 `tool` 只放行 `MONITOR_TURN_TOOLS = {conductor.watch, conductor.guide, conductor.patrol, conductor.patrol_verdict}`。这四件只有 M 有，所以 M 在监控回合能看全树、给指导、巡检、下巡查结论，还能补派（`summon` / `summon_many`）、写自己的台账（`note`）或收口（`final`）；非 M 只有 `summon` / `summon_many` / `note` / `final`。其余动作一律受控拒绝，码为 `monitor_turn_restricted`，拒信写明“本回合可用什么、被拒的是什么、要做它先 `final` 收本回合，再让 M 在普通回合重新派”。连拒 3 次（`MONITOR_REFUSAL_LIMIT`）之后限定自动放开并留一条读数，免得一个把名字写错的模型被永久拒在原地。

监控回合限的是“这一回合的类型”，不是永久禁令：想写代码、改论文、跑 `doc.paper_compile`、调 `conductor.ack` / `void_items` / `retire_child`、写 `fs.*`，都先 `final`，由派它的一方在普通回合重新派。监控回合可以补派新活，但不能拿这一回合直接做研究。轮查那一拍是普通回合，但它要做的动作就是 SOP 里的巡检与结论。

## 4. 避免空转：假 pending、自愈与受控收口

**假 pending 的自愈。** 盘上可能出现 `item_state="done"` 而 `status` 还是 `pending` / `block` 的板项（历史上只改工作项轴不落任务轴，或旧停机把已完成行也翻成 `block`）。`pendingheal.heal_done_task_rows` 在每个循环起跑时（`run()` 开头）与停机时各跑一遍，逐行补成 `status="done"`、补 `ended_at`、按 `item_close` 写 `outcome`（`expired` ⇒ `voided`，其余 `ok`）；`expired` 且带 `expects` 的行把 `expects` 清空并记 `expects_was`。它是幂等的：没有这种行就零写；只改终态列，不碰 `item_state` / `item_close`。读不成报 `checked=false`。

**启动自愈。** `start` / `run-agent` 的 M 顶趟在第一拍之前跑 `selfheal.sweep(auto=True)`（只有 M 顶趟跑，子代理不跑；`--no-selfheal` 显式关，一个字节不写）。它先给写前文件做快照（`data/selfheal/<stamp>/`），逐类处置，写后回读，并追加 `data/selfheal-ledger.jsonl`；`checked` 是“各类都查成了”，不是“各类都能修”。六类各管一件事：

| 类 | 病 | 处置 |
|---|---|---|
| S1 死父未消项 | 未消的 `expects=work` 项挂在已终态任务名下 | 转交最近的存活祖先（没有就交唯一 M 顶趟），开 message 项叫醒 |
| S2 收工转交 / 无主 | 写权占用挂在已终态的任务 / 实例名下 | 转交同族活实例；没有就标 `orphaned`、列 `adoptable`（不再开无主稿义务） |
| S3 缺陷未开义务 | 盘上有站得住的 fault，却没有对应修复义务 | `obligations.ensure_fix_defect` 幂等开 `fix-defect@…` 并叫醒 |
| S4 空载体签 | `verdict=成立` 而 `manuscript` 为空的 pending 签 | 自动钩子只写“记录载体 + sha 一致”一档；候选唯一只列 `planned`，要显式 `repair --fix-pending-carrier --apply` |
| S5 未签概念 | 继承依赖面里 `bits.reviewed` 不为真的概念 | 开 `selfheal:concept-proof@<stmt>` 给 M，派 D/F 补稿送 V |
| S6 优化中 token | 台账里非 `unoptimized` 的 polish token | B 仍在册 ⇒ 开 `b-optimize-resume@` 并叫醒；已销号 ⇒ 复位 `unoptimized`、旧续跑项收 `expired` |

每一类逐条给 `healed` / `unrepairable` / `nothing`（以及 `planned`、`orphaned`、`report_only`）；读不成记 `checked=false`、类级 `state="unreadable"`，一类读不成其余照跑。`_selfheal_opening_line` 写进开场事实，有未查成或写后问题另落 `agent_note`，不带走这一趟。`repair --selfheal --dry-run` 只读，不加 `--apply` 不写盘。

**空转的收口。** 挂机与唤醒的判据在 `_park_gate`：连续 3 拍（`IDLE_WAKE_LIMIT`）只消费到唤醒且没有新投递、未消项、计时器、研究欠账，或连续 3 拍（`EMPTY_SCENE_LIMIT`）零计时器、零等谁、零待办、零下级，就以 `decision="idle"` 受控收口。反方向也有闸：`researchpending.pending_reading` 非空（盘上研究未尽）时，M 不许在“无事可做”时交差或挂机，必须先排 `next_action`；整棵树是否有人干活也进这一格。于是“板上 pending 为 0”不会被误当成“研究做完了”。

## 5. 体检、门与网页读数

- `agentflow inspect verify`：`verify.verify_all` 的跨表不变量审计（关系、引文、台账、命题载体等；`--deep` 会重新打开文献逐条复核引文）。只读；退出码 0 无 error、1 查过了有 error（`--strict` 时 warning 也算）、2 没查成。
- `agentflow inspect doctor`：这台机器能做什么——模型 key、证明检查器、Mathlib 与工具链自检；不读不写工作区、零模型调用。退出码 0 齐 / 1 查过了有缺 / 2 没查成。`--selfcheck` 只扫包内源码。
- `agentflow inspect stats gates [--project-dir …]`（或 `stats all`）：收工门八格现算成一张表。只读、零模型调用；不给项目根时那几格如实记 `unknown`；退出码 0 查过了 / 2 没查成（没有 1）。`stats` 另有 `errors` / `flow` / `cost` 三个读数，三态合一。
- Web 只读面：`/api/state`（全局）、`/api/live`（在飞）、`/api/roster`（名册树与收件箱三格：未读 / 已读未 ack / 未消）、`/api/obligations`、`/api/errors`、`/api/status-reports`、`/api/run-index`；`/api/stream` 是 SSE（`state` / `question` / `answered` / `checkpoint` / `stop` / `heartbeat` 六类）。`/api/roster` 与 `/api/obligations` 只有读面；网页“只读默认、`--allow-writes` 才写”也管着它们。
- `conductor.state` 的 `programs` 要盯三档：`no_timer`（起了程序却无计时器）、`finished_but_alive`（账说收了、进程还在）、`pid_reused`（pid 现在是别的程序）。

## 6. 三个情形

**一轮定时轮查。** M 无事可做，`_park_gate` 挂上 20 分钟轮查表并睡；到点 `fire_due` 落 `轮查到点：` 与 `wk-…`。M 被叫醒，读到 SOP：先 `conductor.patrol()`，回 `items` 与 `anomalies`；看到某在飞子代理 `doing.step` 停在很久以前、`timers` 里有一条目的缺失的表。M 调 `patrol_verdict(codes=[…], verdict="pass")` 给多数号过关，对卡住的那个用 `guide` 发一句可执行的话，`delivered_to` 是链尾编号、`relay_id` 落 `relay.jsonl`；漏了一个活跃号时 `missing` 非空、`status="incomplete"`，补交后再 `final`；下次挂机框架自动挂下一条。

**指导叫醒的是执行回合。** M 在监控回合用 `conductor.guide` 给正写论文的 G 发“先把两条定理写进正文，再 `doc.paper_compile`”。G 被唤醒时，读到的板项是 `kind="notice"`、`input_key=relay@…`，`workdemand` 判“有要它干活的投递” ⇒ 这是执行回合，写正文、编译、写映射都不受限。反过来，若 G 只被 `clock:<timer>` 到点通知叫醒、板上没有要它干活的项，就是监控回合：它只能 `summon` / `note` / `final`，写正文的调用会被 `monitor_turn_restricted` 拒；要做那件事，先 `final`，让 M 在普通回合重新派。

**起跑时清存量。** M 顶趟起跑时，`pendingheal` 把一批 `item_state=done` 而 `status=pending` 的旧板项收成 `status=done`；启动自愈 `selfheal.sweep` 也把挂在已终态任务下的 `expects=work` 项转交给最近的存活祖先，给没有活主的稿转交同族实例或标 `orphaned`，写完回读，账记进 `data/selfheal-ledger.jsonl`。开场事实里有一行“本次启动自愈：…”，M 第一步就能看到；若某一类读不成，那一行如实说没查成，M 不会把“没清”当成“已清”。

## 7. 边界与复核

- 巡检读的是盘上事实，不是“模型说它在忙”。停滞只是 `flying` 上的一格 `stalled` 读数，不改三态、也不进销号门；`silent` 才可销号，销号只能由父 / M 走 `conductor.retire_child`。
- 监控回合的限定是安全阀，不是永久禁令：连拒 3 次后自动放开并留痕。
- `patrol_verdict` 的“过”只落痕，不改台账；`guide` 只到链尾；`missing` 判的是“这一轮活跃号交全没有”，不是“每个号都被修好”。
- 自愈只做有明确判据的转移与回填，不做新判断；`orphaned` 不再开无主稿义务。
- 复核：`tools/conductor_tools.py`、`conductor.py`、`agent_loop.py`（`_monitor_block`、`_monitor_refusal`、`MONITOR_TURN_TOOLS`、`_park_gate`）、`workdemand.py`、`clockpatrol.py`、`pendingheal.py`、`selfheal.py`、`verify.py`、`webui/readers.py`、`settings.py`。
