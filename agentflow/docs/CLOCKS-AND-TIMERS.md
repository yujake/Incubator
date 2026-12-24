# 时钟与计时器：一套时钟、若干计时器与到点之后的唤醒

agentflow 里只有一个系统时钟，依附在它上面的计时器可以很多。“等 20 分钟再回来看看”“等某个子代理收口”都是同一本账上的条目：登记在 `out/clock/state.json`，由各循环在步进点推一次 `fire_due` 判定到点，到点后落一条 `tasks` 通知与一条唤醒标记，再由收件人的循环在下一次进入时消费。计时器不阻塞模型动作——它只是账上的一条；什么时候真的停一拍去等，是 `agent_loop._park_gate` 的另一件事。

## 1. 取时与三态

业务代码经 `clock.now()` 取时（判据可注入 `FakeClock`）。`RealClock` 一次读墙钟 `time.time()` 与单调计数 `time.monotonic()`，返回三态：`ok`（两者都读到）、`partial`（只读到一个，`source` 说明是哪一个）、`unknown`（都读不到，`wall` 与 `monotonic` 都是 `None`，不是 0）。

`clock.now` 工具除时刻外还给这一趟跑了多久（`elapsed_sec`，读不到是 `null`）、待消费唤醒数、挂机读数、等待账覆盖率与在跑程序。计时器上的 `remaining_sec` 同样是三态：时钟读不到时是 `None`；`is_due` 判不了就保持 `pending`，等时钟恢复，不会被误触发，也不会被丢掉。

每条表同时记 `due_at`（墙钟绝对时刻）与 `due_mono`（起表进程的单调计数）。只有 `clock_token` 相同才用单调计数；进程重启后 token 变了，退化到墙钟比较——单调计数跨重启没有意义。

## 2. 四个落点

| 文件 | 内容 |
|---|---|
| `out/clock/state.json` | `schema`、`saved_at`、`clock_token`、`next_seq`、`dropped_terminal`、`timers`、`periodics`。每个计时器一行，含 `timer_id`、`kind`、`purpose`、`task_id`、`due_at`、`state`、`wait_for`、`max_wait_sec`、`triggered_by`、`woke_reason`、`message` 等 |
| `out/clock/wake.json` | `events` 数组，每条 `wake_id`（`wk-NNNNNN`）、`task_id`、`timer_id`、`reason`、`purpose`、`message`、`triggered_by`、`mailbox_item_id`；文件级 `next_seq` |
| `out/clock/wait_any.json` | “等任意计时器返回”的意图行：`wait_id`、`task_id`、`role`、`purpose`、`at`、`at_seq`。每个台账号只留最新一条 |
| `out/clock/waits.json` | 等待账：同一 `(kind, where, purpose, waited_for)` 聚合成一行，累加次数与时长；`clock.now` 会顺手 `flush_waits` 落盘 |

另有 `out/clock/handoffs.json`（“我无事可做”的交差信号）：写侧入口被 `no_timers_to_wait` 堵死，`HANDOFF_LEDGER_STATE = "unused"`，当前不产生。

`state.json` 的终态条目（`fired` / `cancelled`）保存时压到 `MAX_TERMINAL_KEPT = 200` 条以内，最老的先丢，`dropped_terminal` 记累计丢了多少；`pending` 不丢。读坏的行进 `load_error`，读不成的账不许被“保存一次空表”覆盖。写盘走原子替换（同一份唯一 tmp + 重试）。

## 3. 计时器的类型与状态

`TIMER_KINDS = (timer, alarm, periodic, program, lifeline)`；`TIMER_STATES = (pending, fired, cancelled)`，`fired` / `cancelled` 是终态，不回退。

- `timer`：给 `after_sec` 或 `wait_for`，到点即消耗，不自动重排；
- `alarm`：给 `at`（ISO 时刻；naive 按 UTC，必须晚于现在），一次性；
- `periodic`：单独存 `periodics`，`running / stopped / until_reached / cancelled` 四态，到点不消耗、`next_at` 前移、`fires` 递增；
- `program`：起外部程序时自动登记，结束时写 `outcome ∈ (exited, failed, timed_out, killed)`、`elapsed_sec`、`exit_code`；
- `lifeline`：框架维护的兜底计时器，代理对它无感；被打掉即续一条，“只续不叫”与“收件箱有来信”的 `triggered_by="inbox"` 分开。

到点触发 `triggered_by` 取自 `DUE_TRIGGERS = (deadline, target_closed, target_event, cap, program_exit, inbox)`；为什么醒 `woke_reason` 取自 `WOKE_REASONS = (event, closed, timeout, retired, program)`。`wait_state` 是等谁能判的三态（`open` / `closed` / `unjudgeable`）；读不成时保持 `pending`，等下一次对账。

## 4. 九件时钟工具

`clock.*` 恰好九件，所有角色（含 M、只读的 C/H/V）都能用：登记在 `tools.UNIVERSAL_TOOLS`，不受“只读角色不拿写工具”的剥离；写盘的几件只写簿记（`tasks` 通知行与 `out/clock` 文件），不动知识表。

| 工具 | 要点 |
|---|---|
| `clock.now` | 读数：时刻、elapsed、待消费唤醒、等待账、程序；不写 |
| `clock.timer_start` | `after_sec` 与 `wait_for` 二选一（都给或都不给受控拒绝）；`wait_for` 可带 `max_wait_sec`；`to` 缺省 `self`，也可给 `tasks` 台账号 |
| `clock.alarm_start` | 到 `at` 叫醒；可再给 `wait_for`，先到者报醒 |
| `clock.periodic_start` / `periodic_stop` | 每 `every_sec` 报醒；可给 `until_sec`、`wait_for`；`stopped_reason` 写清 |
| `clock.timer_cancel` | 取消未到点条目（`pd-` 号则停周期性条目） |
| `clock.timer_purpose` / `timer_list` | 补目的（同一个编号）；列条目并给唤醒与等待账读数 |
| `clock.wait_any` | 记“等任意计时器返回”的意图；零计时器拒 `no_timers_to_wait` |

目的（`reason` / `purpose`）缺了**不报错**：照常受理，读数带 `purpose_missing=true` 与 `purpose_prompt`，到点消息把目的写成“（目的未填）”并追问。`purpose_source` 四档：`given`、`target_task`（等谁时从对方 task 文本自动填，截 200 字）、`program`、`unavailable`。`wait_for` 三种指称：名册名 / `agent:<名>`、`task:<号>`、`program:<句柄>`。

`clock.wait_any` 不是计时器，记的是“我手上没事了，谁先回来都行”。受理前提是该台账号名下（`task_id == 我` 或 `to == 我`）至少有一条 pending 计时器或 running 周期性条目；没有就拒绝，不写意图。读侧 `requested` / `waiting` / `pending` / `woke` 四格说清要求过没有、还有没有表、是哪几条、起意之后回来了哪些。意图在模型回一拍时被消费掉（`cancel_wait_any`），要再等就再要一次。

## 5. 到点：通知与唤醒两件一起

到期检测在 `clock.fire_due(workspace)`：扫全工作区的 pending 计时器，到点/被等对象收口/到 `max_wait_sec` 上限的进 `fired`，把到点项交给 `_deliver_due`。`_deliver_due` 做两件独立的事（各一个 `try`，一件失败不吞另一件）：

1. 落一条 `tasks` 行：`kind="notice"`、`expects="ack"`、`input_key=clock:<timer_id>`，`parent_task_id` 是收件人的台账号，`detail` 就是到点那句原文（`summary` 取前 200 字）；
2. 置一条唤醒标记：`wake.json` 里一条 `wk-…`，带 `task_id`、`timer_id`、`mailbox_item_id`、`message`。

两件都做成才算投递成功；但“到点”本身是已发生的事实，`fire_due` 仍把计时器标成 `fired`，失败那一件写进 note/读数，不靠重复触发来补（那会产生重复 notice）。`clock:<timer>` 的 notice 是信息型：读即 ack。

到点消息只有一个拼法（`clockrun.due_message`）：一次性 `时间到：<目的>｜等了 <时长>（起于 HH:MM:SS，到于 HH:MM:SS）`；周期性 `巡查时间到：<目的>｜每 <间隔>一次（第 N 次）`；等谁的再加一句反馈——等到了抄对方的话，到点没等到写“等的是 X，它还没交/没说”。

收件人已终态或已销号，且等的是另一个 `task:` 时，按 `target_closed` 收口：计时器照常 `fired`，但不开板项也不记唤醒。`lifeline` 不投件，只打掉、续一条并叫醒。

**事件驱动的消账。** `clock.observe_event` / `observe_message` 在事件到达时用反查索引把等它的计时器当场判掉：`observe_message` 只认 `kind="agent_message"`，进度上报不算；带 `reply_to` 是 `reply`，其余 `message`，另记 `delivery`；子收工走 `submit`，交差走 `handoff`，程序收口走 `finish_program`。每类产生点都登记在 `EVENT_CLOSE_HOOKS`，漏登记当场报错；兜底是 `RECONCILE_EVERY_SEC = 30` 的补偿对账，事件漏发时最迟 30 秒被救回。

**周期性条目。** 每次到期不消耗：`fires` 递增、`next_at` 前移一拍，同一拍最多补 `MAX_CATCHUP_FIRES = 1000` 次。`until_sec` 到点转 `until_reached`，`wait_for` 对象收口转 `stopped`，`periodic_stop` 转 `cancelled`。

## 6. 挂机与唤醒：谁在睡、谁被叫醒

生产时钟没有后台线程，到点动作由正在跑的循环推：`agent_loop._pump_clock` 在步进点与拆出的条目执行前调 `fire_due`，再由 `_take_wakes` 读 `wake.json` 并消费属于本台账号的唤醒，落一条 `agent_wake` 事件；`fire_due` 按工作区扫全表，别的循环也会替没在跑的收件人把到点项推响。

“这一拍调不调模型”只在 `_park_gate` 判。它读四份事实：等谁的唤醒与挂机、`wait_any` 意图、这一拍有没有待办（新投递、未消板项、待消费子产出、已登记未送签的稿），以及 `researchpending` 与整树是否有人干活。主要分支：要求过 `wait_any` 且还有表没回来、又确实无事可做 ⇒ 挂机（还有活就先给模型一拍）；要求过等却零计时器 ⇒ 交差（`handoff`），但名下还有在跑的下级时先给一拍；消费到“等谁”的唤醒 ⇒ 这一拍不调模型（`woke`），内容已进上下文，下一拍再问；没有显式要求等、有表在等且无事可做 ⇒ 挂机，有活就照常调模型；连着 3 拍只消费到唤醒而别无他事，或连续 3 拍零计时器、零待办、零下级 ⇒ 受控收口 `idle`（`IDLE_WAKE_LIMIT` / `EMPTY_SCENE_LIMIT`）。

挂机一拍从 `PARK_SLICE_MIN_SEC = 0.5` 秒起步、每拍翻倍、封顶 `PARK_SLICE_MAX_SEC = 300` 秒；若已知更早的时刻（`due_at`、`max_wait_sec` 上限、下一次轮查或补偿对账），再按它封顶，所以“到点立刻”不会被长拍拖成 5 分钟后。一“拍”内切成不超过 `PARK_STOP_POLL_SEC = 5` 秒的小片，每片后读一次停止开关与唤醒标记，命中就提前退出，下一拍照旧从 `_deliver_mailbox` 读起。挂机期间不产生 `agent_step`，每拍落 `agent_park` 事件（`decision`、`woke_reason`、`waited_sec` 等），睡眠经 `clock.await_io` 记入等待账（`kind="park"`）；`_park_reading` 只认 `park_state="parked"` 的 waiter 并排除 `lifeline`，`agent_state` 把它读成 `standby`，与 `flying` / `silent` / `unknown` 分开。

唤醒标记只属于一个 `task_id`，消费一次即删。该号正在跑就由它自己的循环下一拍读到；已经静默的号由投递侧经兜底表/板项叫起（`_sweep_lifelines` 的 `inbox` 那一路“收件箱有未读”）。

## 7. 周期巡查：M 的轮查

轮查是主控 M 的一种**特殊计时器**：`kind` 仍是 `timer`，只是 `reason="轮查"`；`is_patrol_timer` 只按目的格认。它只在 `_park_gate` 真的要挂机的两支里由 `_arm_patrol_timer` 自动挂上（第 ①、④ 支），不在每拍都挂：

- 只给 M 挂（`PATROL_ROLE = "M"`）——轮查要做的动作只有 M 有；
- 同一时刻恰好一条：已有 pending 的轮查就 `skipped="already"`，不挂第二条；
- 间隔现读 `settings.patrol.interval_min`，三档 20 / 30 / 50 分钟，缺省 20；环境变量 `AGENTFLOW_PATROL_INTERVAL_MIN` 优先；非法值报错、这一拍不挂，不悄悄用别的值；
- 到点正文是四步 SOP（`patrol_sop_text`）：① 立刻 `conductor.patrol`；② 对每个活跃子代理给 `conductor.patrol_verdict`（pass / guide，可批量 `codes`）；③ 结完这一轮才自由行动；④ 挂机时框架会自动挂下一条，不要手工起第二条。正文以 `轮查到点：` 开头，末尾附当拍异常清单（`patrol_section`），三件（目的 / 等了多久 / 到于何时）照旧在抬头里。

轮查那一拍不是监控回合（`_deliver_mailbox` 把轮查唤醒从 `wake_list` 摘掉，正文由 `_patrol_wake_block` 投进增量），按普通回合走 SOP，不套出口限定。

## 8. 墙钟与预算

计时器与运行预算不是一个东西。`Policy.wall_clock_sec` 是这一趟运行的墙钟上限（`--wall-clock-sec`；不给 = 不限）；到点后新的召唤被拒（`deadline_exceeded`），已在跑的任务走协作式取消。`conductor.state` 给 `wall_clock` 读数（`limited`、`elapsed_sec`、`remaining_sec`、`deadline_hit` 等）；`limited=false` 时 `remaining_sec=null`（不限不等于用完）。美元上限是另一格 `usd_budget`，在每次请求前检查。计时器不负责“到点就停”：它到点只发一条消息、唤醒一个人；停不停由模型、策略闸与停止开关决定。

## 9. 边界与常见误用

- 起表条件都给或都没给 ⇒ `param_error`；`at` 已过去、`wait_for` 解析不成、编号不存在或零计时器各有受控拒（`not_found` / `no_timers_to_wait` 等），都不写。
- 时钟读不到时 `remaining_sec=null`、`is_due` 判不了，条目留 `pending`；推不动或读不成落 `checked=false`。
- 计时器不阻塞：有表在走就照常调模型，只有“等任意计时器返回”的意图加无事可做才睡。手动 sleep 已从工具面退役（`sleep` / `sleep_until` 指向 `timer_start` / `alarm_start`），原始等待由 `clock.await_io` / `note_wait` 记入同一本账，`raw_wait_census` / `coverage` 给出未记账清单（读不成报 `checked=false`）。周期巡查间隔改了只影响下一次挂表。
- 程序计时器：`program_span` 进作用域就登记 `kind="program"` 的计时器，出作用域写结局；`program.list` / `program.stop` 是另外两件（`program.stop` 先宽限再真杀，按 `killed` 收口后唤醒等它的人）。
- “到点已投递”不等于“收件人已读”：`wake.json` 被消费只说明这一拍有人拿到了唤醒，`tasks` 的 `item_state` 才说明有没有被读、被确认。

## 10. 两个情形

**父等子，事件先到还是上限先到。** D 给 F 派活后，系统自动挂一条 `wait_for="task:<F>"`、可带 `max_wait_sec` 的计时器。F 一收工，`observe_event` 按 `task:<F>` 撞索引，当场把这条表判掉；事件漏发也有 30 秒对账补上。D 的循环下次 `_deliver_mailbox` 读到唤醒与子结果，进入返场回合。若 F 迟迟不回、`max_wait_sec` 先到，则 `triggered_by="cap"`、`woke_reason="timeout"`，到点消息写“等的是 F，它还没交”。

**M 挂机，轮查自动接上。** M 派完活、做完手上的事（或不再有活）；`_park_gate` 发现还有表在走且无事可做，就在挂机前自动挂下一条 20 分钟的轮查表（`_arm_patrol_timer`），然后睡。20 分钟后 `fire_due` 落 `轮查到点：…` 的 notice 与一条 `wk-…`；M 下一拍读到 SOP，调 `conductor.patrol` 巡一圈、逐个 `patrol_verdict`；若又无事可做，框架再挂下一条。挂机期间若有子消息或程序到点，`wake.json` 会让挂机片提前退出，先处理这一拍。

（源码：`clock*.py`、`tools/clock_tools.py`、`agent_loop.py` 的 `_park_gate` 一族、`conductor.py`、`settings.py`。）
