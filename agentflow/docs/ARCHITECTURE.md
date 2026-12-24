# 多智能体运行架构

agentflow 的多智能体不是预先画好的流程图，而是"模型决定下一步 + 确定性代码守边界"的两层结构。下面是它怎样从命令行走成代理树、一行台账与一次收工。

## 1. 角色、边与两层声明

系统共 11 个角色：`schema.ROLES` 是十个专家 A、B、C、D、E、F、G、H、V、L，加上 `CONDUCTOR_ROLE = "M"`。`capabilities.ALLOWED_EDGES` 有 32 条边：M → A、B、C、D、E、G、H；A → B；B → C、D、H、L、V；D → A、B、C、E、F；E → B、D、V；F → A、C、D、E、V；G → C、D、H；H → A、E；L → C；C 与 V 无出边。因此 **F 只能经 D 到达，V 只能由 B、E、F 唤起，L 只能由 B 唤起**；`NON_SUMMONABLE` 只有 M。C 只做结构读数，V 只做验证签发，两者都不派活。

角色能力有两层声明。`specs/<role>.py` 的 `ACTIONS` 定义职责动作，`specs.action_table()` 汇总出 68 个动作；"主控可召唤 57 个动作"是 M 的 7 条出边上的目标动作之和，不是 M 自己的动作数——M 的动作表是 0，它靠 `conductor.*` 工具动手。另一层是工具面：`tools.build_registry(store=…, workspace_root=…)` 按角色装配，`for_role` 决定可见性；完整装配下 Lean 开 129 件 / 18 模块，关 126 件 / 17 模块（少 `formal_tools`），无参 `build_registry()` 又少 `fs_tools`、`research_tools`。`action=""` 时 `LlmBackend` 把该角色没有同名工具的动作包成 `own.<action>` 注入本趟循环。

## 2. 从命令行到树根：进程和线程

`agentflow start --task "…"`（`cli.cmd_start`）走 `startup.speak`：已有在跑的 M 就把这句话当用户插话投给它，没有就起一趟 `run-agent M`。`run-agent` 经 `_exec_role`，由 `host.wired_llm_conductor` 装配 `Conductor`、`LocalBackend` / `LlmBackend`、工具表与 loops 表，再交 `agent_loop.run_role`。`run_role` 先做"同一 task 不许两个循环"的 `loop_conflict_reading` 检查，再让 M 认领顶趟行：有就在原号续（`claim_top_level_run`），没有才 `open_top_level_run` 新开 `role="M"`、`action="run"`、`called_by="user"`、`parent_task_id=None`、`depth=1` 的一行。这一行是"这一趟"的身份，不是一次召唤；`conductor.ledger(view="stats")` 的 `started_total` 才是召唤次数。

一个顶层进程里只有守护线程，没有为每个子代理另起进程。M 的 `AgentLoop.run` 跑在调用线程；循环里的 `summon` / `summon_many` 走 `summon_preemptible`：`summon_begin` 留在调用线程，`summon_run` 在 `agentflow-summon-<task_id>` 线程（同步 `conductor.summon` 则在同线程跑两段）。`summon_many` 走 `scheduler.start_waves`：第一波每项一条 `agentflow-item-<i>` 线程，另有 `agentflow-waves` 协调线程等上一波落定再派下一波。线程用 `contextvars.copy_context()` 继承 `calling_as` / `consuming_as` 挂的任务号、角色、父、会话与实例，否则第二波就不知道自己是谁；实例由 `host._Builder.get(role, store, instance)` 按"(角色, 实例)"造对象，`actor` 为 `agent-<role>-<instance>`。E 的实验脚本、Lean 检查器等外部程序才是子进程（`stopctl.register_pid` 登记，`conductor.stop(force=True)` 按登记杀进程树）。Web 服务是另一个进程，只读同一批工作区文件，默认无写权限，`--allow-writes` 才开；跨进程共享的只有 `Store` 与文件锁。

## 3. 一个 AgentLoop 的回合

"一个回合"指一次模型调用。`AgentLoop.run` 先 `_arm_lifeline_once`、读收件箱/板项/V 判决摘要；`_prompt` 拼系统说明、技能手册、工具面与当前事实（`PROMPT_VERSION` 为 `p411`，`_system_at_step` 确认 system 每步不变，`_maybe_compact` 在步边界压缩历史），再进入 `for step in self._step_counter(start_step)`。步首 `_user_stop_reason(run)` 读停机开关与取消信号，命中就 `_block_remaining` 并 `_notify_children_of_stop` 后 break；再用 `seam.budget_limit()` 与 `_global_spend()`（读 `usage_ledger`）比较，超了以 `stop_reason="budget"` 收工。两者都是正常中途停止（退出码 4），可补预算后 `--resume`。

若上一回合的调用都执行完了（`pending` 为空），就处理用户插话（`read_interjections`，只有 M 有用户通道）、压缩、`_stamp_step`，再进 `_deliver_mailbox`——全循环唯一的投递点：`_pump_clock` 推到点计时器、`_take_wakes` 消费唤醒、`_children_round_trip` 收子代理返场、`mailbox_digest` 读板项与留言，再由 `workdemand.monitor_turn_verdict` 判回合类型，合并成一条 user 消息并落 `agent_mailbox` 事件。`_park_gate` 随后决定这一拍是否真的问模型（可能挂机或 `handoff`/空场收口），`skip_model=True` 就 `continue`。

真正问模型走 `_ask_step_with_reconnect` → `LlmSeam.ask_step(self._prompt(...), system=…, task_id=…, face=…)`：优先原生工具调用，拿不到再回落文本 JSON；每次调用落一条 `SeamCall`（模型、token、美元、缓存读数等），进 `llm_call` 事件与账本。连接类失败按 `reconnect.BackoffGate` 退避后在同一轮重试，步号不动。

返回后 `_decode_shape` 定成 `SHAPES` 之一（`tool`、`summon`、`summon_many`、`message`、`handoff`、`note`、`ask_user`、`final` 等）；一步多条由 `stepdispatch` 拆成 `pending` 逐条执行、逐条计步。每条经 `_execute` 分派：`tool` 走 `_do_tool`（`registry.call`），`summon` / `summon_many` 走 `_do_summon` / `_do_summon_many`，`final` 走 `_final_gate_reading`。每个调用落一条 `agent_step`；整趟结束落 `runs/<role>-<YYYYMMDD-HHMMSS>-<seq>.json`（`_write_run_artifact`，`O_EXCL` 防同秒重名）。

工具结果经 `_clip` 压到 `RESULT_CHARS=6000`；拒信前 `policy.REFUSAL_HEAD_CHARS=400` 字是模型实际能读到的窗口，"判定、正路、前提、禁令"四样必须在这 400 字内。`final` 前 `_final_gate_reading` 会因孩子未回（`children_running`）或收工门未过拒成 `final_refused`；`max_steps` 只是步数上报节奏（`_step_report_every`），不是硬上限。

**监控回合。** "被唤醒"不等于"监控回合"。`workdemand.monitor_turn_verdict` 看投递里有没有要它干活的项：板项 `expects="work"`、`kind="message"`、或 `input_key` 以 `relay@` 开头的 `notice` 都算；有就是执行回合，工具面不收窄；只有纯通报（到点、轮查、保活、回执）才是监控回合。此时 `MONITOR_TURN_SHAPES` 只放行 `tool` / `summon` / `summon_many` / `note` / `final`，`MONITOR_TURN_TOOLS` 只放行 `conductor.watch`、`guide`、`patrol`、`patrol_verdict`；非 M 没有这几件工具，只能补派、`note` 或 `final`。M 在监控回合仍可派活（补派），但不许开新研究方向；越界调用被 `_monitor_refusal` 拒成 `monitor_turn_restricted`。

**挂机与轮查。** `_park_gate` 判断"只有等待、没有可做的事"时这一拍不调模型，交给 `_park_sleep_once` 睡在时钟上（片长 0.5→300 秒退避、按下一个到点封顶），并落 `agent_park` / `agent_wake` / `agent_clock` 事件。M 挂机时经 `_arm_patrol_timer` 挂恰好一条轮查计时器（`PATROL_INTERVAL_SEC=1200`，`patrol.interval_min` 可选 20/30/50 分钟）；到点唤醒正文是 `clockpatrol.patrol_sop_text` 的四步 SOP：`conductor.patrol` 拿全活跃子代理 → `conductor.patrol_verdict` 对每一个给 `pass` 或 `guide` → 结完这一轮才做别的 → 无事可做时再挂下一轮。`patrol` 只读名册树、任务、板项、计时器与异常清单；`patrol_verdict(verdict="guide")` 走 `conductor.guide` 同一条秘书链。轮查唤醒刻意不进监控回合（否则 SOP 第③步的自由行动会被收窄），而 `patrol` / `patrol_verdict` 已列入 `MONITOR_TURN_TOOLS`。

## 4. Conductor：把一个召唤变成一行台账

`Conductor` 是确定性的策略执行者，自己不调模型。"想做什么"由父循环的调用或调用方给的 `role/action/task` 决定；`summon` 只有一种实现，由 `summon_begin`（前半）与 `summon_run`（后半）两段组成。`_summon_preflight` 的次序就是判据：

- **[0] 取消 / `dispose`、[0b] 停机开关、[1] 角色/动作、[2] 参数。** 被取消、被停或已 `dispose` 时连 `tasks` 行都不落，返回 `task_id=None`；`action=""` 合法，`role="M"` 先撞 `NON_SUMMONABLE`（`forbidden_edge`），给了动作就按 `ActionSpec` 用 `tools.base.validate_params` 校验，不过关落 `invalid_params`；这些拒绝都在写 running 行之前。
- **[3] 深度、[4] 策略、[4-pre] 扇出等待。** `_depth_of(parent_task_id)` 从台账算深度（M 的直接子 `depth=1`，子 = 父 + 1）；`policy.check(policy, Decision(...))` 按顺序判边、链长、循环、直接子数、并发、总量、墙钟。预算不在这份 `Decision` 里，而由 `_meter_guard`（`TokenMeter`，读 `usage_ledger`）在写 running 行之前判。真实装配的 `fanout_wait_sec=DEFAULT_FANOUT_WAIT_SEC=900` 秒：直接子满了先等一个返回腾位，超时仍满才以 `fanout_exceeded` 拒并把等待读数写进拒信。
- **[5] 写 running 行、[5b] 名册登记、[5c] 挂等待计时器。** 在 `store.tx("tasks")` 里由 `_write_new_row` 在同一临界区取号并建行，写 `called_by`（发起方 M/D/F 等）、`parent_task_id`（父的绝对编号，不是父的角色）、`depth`、`input_key`、`instance`、`inputs` 受理标记，`status="running"`；随后 `_register_roster` 写名册并发回 `roster_*` 读数（见另文），`arm_child_waiter` 给这条子代理挂一条等它的计时器。
- **[6] 执行、[7] 记账与终态。** `backend.call(role, action, params, token=…, instance=…, task_id=tid)`：`LocalBackend` 从 `host` 的登记表解析角色对象调确定性 handler；`LlmBackend` 组装任务文本、新建子 `AgentLoop` 并 `run(...)`，返回带 `llm_run_path`、`final`、`stop_reason`、`status`、`outcome` 的 dict。`action=""` 也进循环，因为接活的人要自己选动作。`_charge_and_settle` 先把 `TokenMeter` 的账抄回 `tasks.tokens/usd`，再由 `_end` / `finish` 写终态（先到先得、幂等），两处花销同源由 `verify_all` 核。

结果映射在 `_end_from_payload` 与 `summon_run`：`None` → `done/no_result`；带 `status`/`outcome` 的 dict 原样取；其它 → `done/ok`。取消 → `cancelled/cancelled`（`schema.child_ending` 是唯一判定点），未接线 → `done/refused`（`not_wired`），业务拒绝 → `done/refused` + `invalid_params`，其余异常 → `failed/failed`。`status` 与 `outcome` 正交，`ok` 只在 `done` 且 `ok` 时为真；策略拒绝是 `done/refused` + `refusal_reason`，**没有 `tasks` 行、没有 `task_id`**，只往 `out/roster/refusals/dispatch/<父>.jsonl` 落 `dispatch_refused`。

| 轴 | 缺省 | 边界与拒因 |
|---|---|---|
| 边 | `ALLOWED_EDGES` | 不在允许边里 ⇒ `forbidden_edge` |
| 链长 | `max_chain_depth=6` | 台账跳数 1..6 放行，即链上最多 7 个代理（`max_agents_on_chain`）；超 `depth_exceeded`；`reviewer_roles={V}` 超深时不吃此闸 |
| 循环 | `(role, action, input_key)` 已在祖先链 | `cycle_detected`；`input_key` 缺省 `action@sha12(参数)` |
| 直接子 | `max_direct_children=25`；M 档 100 | `fanout_exceeded`；只数 `status∈{pending,running}` 且 `kind==""` 的代理行，返回即腾位；满时先等 |
| 全局并发 | `max_concurrency=None` | 不装闸；给正整数时 `concurrency_exceeded` |
| 总量 | `max_tasks_per_run=5000` | 按 run 计，超了 `budget_exceeded` |
| 钱 | `usd_budget=None` | `_meter_guard` 读 `usage_ledger`；耗尽 `budget_exceeded` |
| 墙钟 | `wall_clock_sec=None` | 到点 `deadline_exceeded`，同时 `_signal_stop("deadline")` 协作式取消在飞的 |

规则顺序也是产品行为：越权优先、链长先于循环。`Policy.validate()` 要求链长、直接子、总量为正数；`None` 只留给墙钟、钱与并发。

## 5. scheduler：按写集分波

批量派活落到 `scheduler.TaskCall`（`role`、`action`、`params`、`by`、`parent_task_id`、`input_key`、`budget`、`lineage`、`instance`、`roster`）。深度不在 `TaskCall` 里，而从父任务号在台账上算；`lineage=None` 表示由 `Conductor` 从 `tasks` 重建祖先链。

`waves_of` 是保持输入顺序的贪心装箱：依次把调用放进第一个"与波内每个成员都不冲突"的波。冲突判据是 `capabilities.WRITE_SETS`（角色级写集）上的 `policy.estimate_write_conflict`，不靠依赖图；允许两种窄豁免：同角色、显式给了不同 `instance`、且动作有行级互斥（`rowscope.row_isolated`；`action=""` 是委派，先放行，实际写由行归属与事务锁守），或者共享的每一张表都登记在 `rowscope.ROW_DISJOINT_WRITERS` 里。任何一张共享表没登记就照旧分波。`max_concurrency=None` 时只按写集分波；给数时满员的波不再接人，运行时再加 `threading.Semaphore`。波内并发、波间串行；结果按输入顺序返回。

`start_waves` 把第一波同步派出去：每项一条线程，先 `summon_begin`（落 running 行、登记名册、挂计时器），拿到 `task_id` 后放行 `begin_done`，再 `summon_run`。所以 `WaveHandle` 返回时 `dispatched()` 里的编号一个不少，而孩子可能都没跑完；后几波由协调线程等上一波全部落定再派。`run_waves` / `run_plan(preemptible=False)` 是同一台引擎的阻塞拼法（`handle.results()`）；`agent_loop._do_summon_many` 在 `child_step_wait_sec=180` 秒内等，没回来的报 `status="running"`，还在排队的报 `status="pending", queued=true`（带 `queued_behind` / `expected_start`），**都不是失败，都不要重派**。

## 6. 落账、事件、收工与观测

所有结构化状态都在 `Store`（`store.py`）：16 张在用表（`schema.TABLES`）各有 `data/<表>.json` 快照，`data/events.jsonl` 是追加式事件日志，`data/counters.json` 放计数与版本。一次写走 `Store.tx(*tables, actor=…, note=…)`：按 `LOCK_ORDER` 固定顺序取表锁，事务体只改内存与 `Tx._events`；提交时先校验、再追加事件、再逐张原子落盘。事件是整行 upsert/append，`Store.rebuild()` 按主键 last-wins 重放即可重建；先事件后快照是刻意的——崩在中间时事件还在，重建不会丢掉那一次提交。`statements`、`dependencies` 的建行/改行只许走秘书登记写口，通用表工具只能删不能改（`direct_write_refusal`）。

盘上记录不要混读：`data/events.jsonl` 是 store 事务事件；`sessions/<sid>.jsonl` 是每次 run 的对话与行为流（`agent_step`、`llm_call`、`agent_run_start/end`、`agent_mailbox`、`agent_park/wake/clock`、`agent_note` 等）；`runs/<role>-<stamp>-<seq>.json` 是一趟循环的完整记录（`steps`、`final`、`stop_reason`，每步带 `task_id`）；`out/roster/`、`out/clock/`、`out/secretary/` 是追加式台账；`out/report/STATUS-<YYYYMMDD-HHMM>.{md,json}` 是 `status-report` 产物。`usage_ledger` 是钱与 token 的权威账，`tasks.tokens/usd` 由它抄回；`MemoryBudgetTracker` 只是本次 run 的即时视图，不是账。

收工门是 `closing.py` 的 8 格：`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`（`DEFAULT_CHECKS`；`paper` 已退役进 `RETIRED_CHECKS`）。每格五态 `pass/fail/unknown/na/blocked_pending_fix`；`na` 不进分母、也不是 `pass`，有 `na` 时 `machine_pass=false`，而 `can_close` 允许带着 `na` 为真。`closing_verdict(rep)` 折成 `pass/fail/unknown` 与 `can_close`，`tri_state_exit_code` 折成 0/1/2；M 用 `conductor.closing(goal=…, goal_met=…, basis=…)` 读结论，`final` 前循环还会再走 `closing_gate_requirement` / `closing_machine_gate`。退出码按 `cli.EXIT_CODE_BY_STOP`：`final` 0；`closing_failed` 与模型类 1；`closing_unknown`、检查点问题 2；`waiting_for_user` 3；`budget` / `stop_file` / `force_stop` 4；`no_progress_limit` / `escalated` / `final_refused` 5；未登记记 1。

只读页面不是第二套状态。`webui/readers.py` 把既有读口包成一个个面（`state_face`、`run_view`、`run_events`、`evidence_chain`、`roster_face` 等），每面带 `tri`（`computed` / `unreadable` / `not_applicable`）与 `reason`，读不成不折成 0 或空。`routes.ROUTES` 40 条（GET 29 / POST 11），SSE 6 种事件，默认只读，写端点要 `--allow-writes`；页面与 CLI 读同一份盘上事实。

## 7. 最容易误读的地方

模型决定"做什么、派给谁、写什么内容"，代码决定"这条边有没有、钱够不够、位置有没有人占、终态怎么写"；预算、深度、扇出、循环、收工门都不由模型自报。`M` 在动作表里是 0 不等于没有能力，它的能力在 `conductor.*` 工具；非 M 角色派活用循环形状 `summon` / `summon_many`，不是 M 专属的 `conductor.summon`，形状里没有 `action`，`task` 必填。

`status` 与 `outcome` 要分开读：`done/refused` 是框架正确地说了"不"，`failed/failed` 才是执行出错，`running` 不是失败；`status="pending"` 的排队项连 task 行都还没有。顶层 `M.run` 行不是召唤；`tasks` 全量行数不等于召唤次数；`WRITE_SETS` 不是权限表；`max_steps` 不是上限；`max_concurrency=None` 是"这道闸不装"；`max_chain_depth=6` 是台账 6 跳、链上 7 个代理。多条 `summon_many` 的调度顺序由写集决定，同角色多实例要显式给不同 `instance`（工具面缺省会补 `<角色>#N`）。

`M` 的 p411 教法把"pending 多"当作在办事项的存量而不是债：分诊是排优先级，不是清债；能放弃的只有重复劳动，`no_longer_needed` 的命题类放弃还要过 `abandonnecessity` 的独立必要性判定。这是教法，边界由策略、`abandonnecessity`、`closing` 与审计代码兜底。名册与派发的细节见 `ROSTER-AND-DISPATCH.md`。
