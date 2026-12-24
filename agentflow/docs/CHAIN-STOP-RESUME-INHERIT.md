# 情形链：停跑、续跑、自愈、继承与交还

这一条不是一次研究内的推理链，而是“这趟怎么停、下一趟怎么接上”的运维链：用户说停或到点了，M 走优雅停；停机把没办完的板项压成 `block`，续跑时由启动自愈把存量病态清一遍；空工作区可以从既有工作区继承资产；实例收工或换新后，没写完的稿交给同族活实例或记为无主。核心纪律：停下来不等于没发生，续上不等于从头再来。

## 1. 触发

- 用户说停 / 收工 / 够了；墙钟或预算见底；`stop_file` 出现；父代理叫停。M 的教法：用户说停先调 `conductor.stop`，缺省优雅停，不要拿 `closing`/`final` 当停——`final` 未就绪会 `final_refused`（5）。
- 进程被杀、异常中断或跑完一段要继续：`--resume` 从检查点续跑；或在新工作区继承旧资产。
- 起跑前发现盘上有存量病态：死父板项、挂着已终态任务的写权占用、有 fault 没开义务、空载体签、继承来的未签概念、优化中 token 没人接。
- 一个实例收工后，它占着的稿或写权没有活主；同族活实例要接手。

## 2. 优雅停：`conductor.stop`

`conductor.stop(reason="user", drain_sec=30.0, force=False, …)` 的次序是“先落停机开关 → 不再新开任务 → 有界等飞 → 合成终态 → 落续跑简报”：

- `stopctl.request_stop` 写停止开关。它是唯一能打断在飞工作的通道：E 的实验脚本等子进程每 0.2 秒看一次开关，于是被立刻终止。`force=true` 只在必须立刻停时用。
- 叫停沿边逐层下发（`Conductor.notify_children_of_stop`）；`_summon_preflight` 拒新召唤；子代理 `conductor.ack` 之后才不留待办。
- `stopsurvey.settle_before_stop` 在停点按盘上事实结算能结算的产出（无可结算时一字节不写）；`stopctl.kill_registered` / `stop_programs` 收尾受管程序；`stopctl.block_remaining_tasks` 把未完成板项翻成 `block`。
- 合成终态时不重试未知项，落续跑简报 `resume_brief`；返回含 `reason`、`inflight_at_stop`、`drained_sec`、`disposed`、`stop_switch`、`notified`、`killed_children`。

**停止通知与 ack。** `conductor.ack` 对 stop-notice 项（含幂等重试）写 `stop-acked:` 与 `edge-ack|` 留痕；`agent_loop._hear` 在 `mark_item_seen` 后也自动 ack。

**退出码**（`cli.EXIT_CODE_BY_STOP`）：`final`→0；`waiting_for_user`→3；预算/停文件/强制停/父叫停→4；`no_progress_limit`/`escalated`/`final_refused`→5；`closing_failed`→1；`closing_unknown` 与续跑前置失败（`checkpoint_mismatch` 等）→2。

## 3. 停点上的 `block` 项怎么收口

优雅停把未完成板项转 `item_state=block`。`block` 在 `Conductor.ITEM_MOVES` 里没有出边，收件人不能自己从 `block` 报 `completed`；`conductor._set_item` 只开两个窄口：

1. `by_evidence=True` 的框架证据收口（`conductor.close_item_by_evidence`）：按盘上事实，例如重送已有干净签、命题已放弃、收录已有行；
2. `close="acked"` 且 `expects="ack"` 的项：停机把到点通知这类 ack 类通知压成 block 后，收件人 ack 是唯一合法出口；`expects="work"` 的义务（`d-handoff`、`b-register`、`v-resubmit`…）只能 `completed`，进不了这一条。

## 4. 续跑：`--resume` 与启动自愈

`start --resume` 从检查点续跑，是给“闲着的那一段”用的；M 正在跑时不许 resume——要说话就不带它再发一次，消息会投进它的收件箱。续跑起不来有 `checkpoint_mismatch`、`no_checkpoint`、`already_finished`、`resume_no_transcript`、`loop_already_running`（都退出码 2，不是“跑完了”）。

`start` / `run-agent` 起跑前默认先跑 `selfheal.sweep`；`--no-selfheal` 是唯一关闭开关（一字节不写）；`--selfheal` 只跑清扫不起跑（缺省只读，真写加 `--apply`）。`sweep` 先快照，逐类判 `healed` / `unrepairable` / `nothing`，写后回读，记账到 `data/selfheal-ledger.jsonl`；再跑不重复 healed。任何一类读不成，类级 `state=unreadable`、顶层 `checked=False`，其余类照跑并逐类点名。

S1–S6 各治什么：

| 类 | 病 | 处置 |
|---|---|---|
| S1 死父未消项 | 挂在已终态任务名下的 `expects=work` 未消项 | 转交最近的存活祖先（或唯一 M 顶趟），开 message 板项叫醒 |
| S2 收工转交/无主 | 写权占用挂在已终态任务/实例名下 | 按实例码转交同族活实例；没有就标无主并列 `adoptable` |
| S3 缺陷未开义务 | 有站得住的 fault、没有修复义务 | `obligations.ensure_fix_defect` 幂等开 `fix-defect@…` 并叫醒能改的人 |
| S4 空载体签 | `verdict=成立` 而 `manuscript` 为空的 pending 签 | 按行上记着的载体回填（只补记录载体且 sha 一致那档；候选唯一那档自动钩子只列 `planned`，要显式 `repair --fix-pending-carrier --apply`） |
| S5 未签概念 | 继承依赖面里 `bits.reviewed` 不为真的概念 | 开 `selfheal:concept-proof@<stmt>` 工作项给 M，派 D/F 补稿送 V 签；幂等 |
| S6 优化中 token | 台账里非 `unoptimized` 的 polish token | B 仍在册 ⇒ 开 `b-optimize-resume@<source>@<mid>` 并叫醒；B 销号/不在册 ⇒ 复位 `unoptimized`、旧续跑板项收 `expired`；名册读不出 ⇒ `checked=False` |

## 5. 孤儿稿与同族接手

写权占用记在 `runs/manuscript-claims.json`。一旦占用者已终态或已释放，`manuscripthandover.sweep_terminal_claims` 逐条判：有同族活实例就转交（`handover_claim` 内部走 `adopt_claim`，记 `healed`）；没有可接的同族 ⇒ 只标无主（`orphaned`）、一个字节都不改占用，并列进只读的 `adoptable`。

2026-12-22 口径：**orphan 不作为需清义务**。`manuscripthandover._open_orphan_obligation` 直接返回 `checked=True, item_id=""`；`orphaned`/`adoptable` 照常记录。接手只能由同族活实例经 `manuscripts.adopt_claim`：跨族、有活主、不是真实在盘稿都会被拒。同实例在飞的稿不会被误标无主。

## 6. 用旧工作区继承：`init --inherit-from`

空工作区初始化时可从既有工作区继承：`agentflow init --inherit-from <源工作区>` 把源里**被台账引用**的资产复制进新工作区（文献库、命题台账、所引手稿、程序与实验产物），未引稿与其它文件剔除。常用旗标：`--preserve-ids`、`--dry-run`（只算引用闭包、映射与读数，一字节不写）、`--json`。

- **继承是“在目标台账里注册源命题”。** 只继承有真 V 签的命题与同一把审核尺下的好概念（`reviewed` 且有载体）；refuted、猜想、假签占位都拒，原因写进台账 `triage`（`inherit_filter.statement_triage` 是唯一口径）。依赖面未签概念保留并挂 needs_proof，裁掉 `doc:` 悬空依赖。
- **编号两种模式。** 默认走系统分配器、按族压实重编号；`--preserve-ids` 保留源实体号与稿号，counters 抬到已用号 + 1。默认重编号时，若未继承的旧 `stmt` 引用会撞到语义不同的新号，`inherit_preserve._stale_stmt_ref_collisions` 判出、抛 `InheritStaleReferences` 受控拒——一字节不写；文件落点相撞由 `inherit_land.InheritFileCollision` 拦。
- **签与路径。** 继承证明路径只保留自己的已签路径与手稿，剔除 unsigned / 借签的坏路径并重编 1..N（`inherit_proofpaths.keep_signed_proof_paths`）；继承签文件按稿路径反查现行 `proof_no`；未继承稿上的旧 fault 不把继承后的签判成 `sign_then_fault`；`proof_no` 不入 V 签。继承 `verifications/pending/<sha>.jsonl` 与 `out/vsigns/<sha>.json`。
- **幂等与落盘。** 继承账在 `data/inherit-ledger.json`，按源工作区绝对路径分段；同一源第二次继承只搬新增实体。落盘整表复制 statements / literature / relations / experiments / dependencies 五张，事件日志带 `inherit_baseline` 锚点，`rebuild` 到锚点校验、不符即 fail-closed。继承落盘后 `open_polish_read._reset_inherited_optimization_state` 把 polish token 全复位 `unoptimized`。

## 7. 失败读数

- 停：`stop_switch`、`inflight_at_stop`、`drained_sec`、`disposed`、`killed_children`；`stop_reason` 对应退出码见上；`block` 项收不口时先看 `item_move` 是否 `back`；`stop-acked:` 与 `edge-ack|` 是停止通知已读的留痕。
- 自愈：`classes[*].counts.{healed,unrepairable,nothing}` 与 `state`；`checked=False` 不是“没有病”。
- 继承：`InheritStaleReferences`、`InheritFileCollision`；`triage`；`--dry-run` 读数与真写同形。
- 无主：`orphaned`、`adoptable`、`handover_no_same_family_peer`。

## 8. 结束与下一步

续跑后回到正常情形链：缺文献看 `CHAIN-RETRIEVAL.md`，研究看 `CHAIN-CONJECTURE-TO-THEOREM.md`，成文看 `CHAIN-PAPER-AND-REVIEW.md`，修复看 `CHAIN-FAULT-REPAIR.md`，优化看 `CHAIN-OPTIMIZE.md`。继承来的工作区先读 `conductor.state` 的 `tables` / `ledger_assets` / `manuscript_assets`，资产已在盘上，不要从头再来。

## 9. 源码

- 停：`tools/conductor_tools.py::conductor_stop`、`stopctl.py::request_stop`、`stopctl.py::block_remaining_tasks`、`stopsurvey.py::settle_before_stop`、`conductor.py::Conductor.notify_children_of_stop`、`conductor.py::Conductor._set_item`、`conductor.py::Conductor.close_item_by_evidence`、`agent_loop.py::MONITOR_TURN_TOOLS`
- 退出码：`cli.py::EXIT_CODE_BY_STOP`
- 自愈：`selfheal.py::sweep`、`selfheal_concept.py::sweep_concept_proofs`、`open_polish_read.py::_reconcile_optimizing_on_startup`
- 交接与无主：`manuscripthandover.py::sweep_terminal_claims`、`manuscripthandover.py::handover_claim`、`manuscripthandover.py::_open_orphan_obligation`、`manuscriptids.py::adopt_claim`
- 继承：`inherit.py::inherit_workspace`、`inherit_preserve.py::InheritStaleReferences`、`inherit_preserve.py::_stale_stmt_ref_collisions`、`inherit_filter.py::statement_triage`、`inherit_proofpaths.py::keep_signed_proof_paths`、`inherit_land.py::InheritFileCollision`
