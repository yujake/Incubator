# 通信与交接：消息、板项、手稿与义务

多智能体协作里，“说过”不等于“送达”，“送达”不等于“记住”，“记住”也不等于“办完”。agentflow 把这几个环节拆到不同落点：会话事件记叙事，`tasks` 表记工作项与任务，`work/handoffs.jsonl` 记交接正文，名册与秘书台账记地址和转发。一条信息通常先落盘，再由读侧在某个回合边界渲染进模型上下文，之后才谈确认与收口。按这层看，超时、漏读、假 ack、无主稿都能对到具体字段。

## 1. 落点：一次通信写进哪里

| 落点 | 写什么 |
|---|---|
| `sessions/<sid>.jsonl` | 用户问答与插话、`agent_message`、`agent_inbox`、`agent_mailbox`、`agent_park`、`agent_wake`、`agent_clock`、`agent_step`、`agent_run_end` 等；追加式会话事件 |
| `tasks` 表（`data/tasks.json`） | 代理任务行、顶趟行，以及 `kind` 非空的板项行；**板项就是 `tasks` 表的行，`data/board.jsonl` 已不存在** |
| `work/handoffs.jsonl` | 交接手稿正文，一行一份，编号由框架发；`manuscripts.read` / `list` 读，M 用 `fs.*` 读 |
| `out/roster/<父>.jsonl` | 父与直接子的名册项；同目录另有 `-index` / `-retired` / `-surfaces`，拒绝流水在 `refusals/<父>.jsonl` |
| `out/secretary/<角色>.jsonl`、`<角色>-<任务号>.jsonl`、`relay.jsonl` | 秘书决定（一实例一片）与逐跳转发记录；一笔 `relay_id` 贯穿整条链 |

同一件事在不同层有不同状态，不能互相替代：板项看 `item_state`，消息看投递登记，任务看 `status` / `outcome`，交接手稿只有行。一次投递分四步：写盘 → 投递/渲染 → 承认 → 收口；`agent_mailbox` 记渲染，`agent_inbox` 记留言已投，`mark_item_seen` 把板项从 `queued` 推到 `seen`；承认与收口看板项类型：`acked` 是看到，`completed` 是办完，`expired` 是作废。

## 2. 用户到 M：提问、回答与插话

用户只面对主控。`capabilities.NON_SUMMONABLE = {"M"}` 让 M 不能被任何角色召唤，永远是顶层入口；`_do_ask_user` 也按角色判，非 M 调 `ask_user` 直接回 `not_conductor`，只把未决问题交回召唤者。

**提问与回答。** `ask_user` 把问题追加成 `user_question` 事件（`qid`、`question`、`options` 等），等会话里的一条 `user_answer`；`agentflow answer` 经 `userio.answer_question` 写它。默认一直等——`NO_ANSWER` 的含义是“还停在等”，不是提问失败。循环见 `state="pending"` 就把这一趟停成 `stop_reason="waiting_for_user"`（退出码 3），不再发模型请求，人答完后 `--resume` 续跑。迟到的回答也留在盘上：`read_replies` 会把它连同问题一起捞出来（`late` 字段），`user_replies_digest` 念进下一趟提示词。`--no-ask` 是无人值守档，确定性拒绝（`ask_refused`），不落问题、不停循环，要求模型按最保守的做法继续，并把“本该问而没人可问”写进结论。

**插话。** `agentflow interject` 调 `agent_loop.send_interjection`：只能是用户发（`sender == userio.USER`）、只能发给 M，`i-NNNNNN` 按会话内顺序编号。它先尝试把一条 `kind="message"`、`expects="ack"` 的回执挂到正在跑的 M 名下（`inbox_state` 记 `delivered` / `no_conductor` / `failed`），再把 `agent_interjection` 追加进会话——正文只有事件里这一份，回执不抄正文。M 的下一步开头单列【插话】，当前步不被打断；读后记 `agent_interjection_seen`。改不改做法、要不要停，由 M 按语义决定。

## 3. 角色之间的留言：`message` 形状

“传话”不是工具，而是循环形状 `message`（`agent_loop.SHAPES`）：发给谁要用“我是谁”的上下文校验，工具层拿不到 per-call 身份。

寻址只有一处判据——名册。写名册名或绝对编号时，`_address_of` 解析成成员的角色与 `task_id`；只写角色名时，在册恰好一个就兼容落到它（`role_fallback`），多个拒绝 `ambiguous_in_roster`，零个 `not_in_roster`，不静默挑一个；名册读不成不回退（`roster_unavailable`）。能发给谁还受协作边限制，`message_admission` 检查父子/边关系与 `reply_to`，越权先于路由报出。

投递有两种形状。发给具体实例时，落成收件人名下一条 `kind="message"`、`expects="ack"` 板项（`input_key=message@<发信角色>:<发信台账号>-><收件台账号>`），只有它自己读得到，父不代读。发给 M、用户或不在名册上的角色名时落 `send_message`（角色级收件箱；`read_messages` 只认 `agent_message`）。广播 `to=ALL` 的写入口已退场（`broadcast_retired`），读侧仍认旧行。回执要读清楚：落板项只是 `receipt="queued"`，写进会话也只代表“写进盘”，不等于“有人读”。

`conductor.escalate` 是子代理的显式上行：往父的收件箱写一条带 `escalation{need,kind,evidence}` 的 `agent_message`，同时落 `agent_escalation`，本趟以 `stop_reason="escalated"`（退出码 5）收工；顶层没有召唤者时受控拒绝 `not_caller`，不会把自己停掉。它不是新的权限边，父子天然双向。

## 4. 板项：`tasks` 表里的工作项状态机

板项是 `tasks` 表里 `kind` 非空的行；`schema.ITEM_KINDS = (delegation, message, report, notice)`，`ITEM_EXPECTS = (ack, work)`。`expects` 决定什么算做完：`ack` 是最小行为“确认读过”，`work` 是要交付的活。

状态有两个轴。`item_state ∈ (queued, claimed, seen, done, block)` 是工作项轴；`status ∈ (pending, running, done, cancelled, failed, block)` 与 `outcome` 是任务轴。`item_close ∈ (acked, completed, expired)`：acked 只配 ack 类，completed 只配 work 类，expired 是作废。`Conductor.ITEM_MOVES` 只许前进，重复设置同一终态是幂等空操作；`block → done` 在状态机里仍是倒退，`_set_item` 只开两个窄口：框架凭盘上证据（`by_evidence=True`）收口，或 `close="acked"` 且 `expects="ack"` 的停止压住的 ack 类项。

`conductor.ack(item_ids, close=...)` 有三个硬约束：只能 ack 收件人是自己的项（`parent_task_id == by_task_id`，或行上的 `instance` 就是自己；否则 `not_yours`）；只能 ack 板项；`close` 与 `expects` 必须配对，且收件人只能报 `acked` / `completed`，`expired` 只归 `conductor.void_items` 或框架证据收口。没 `seen` 的项由 `ack_items` 先补记一次 `seen`；直接调 `_set_item` 的空口 ack 报 `ack_unbacked`。`done` 那一刻两根轴一起落：`status="done"`、`ended_at` 补齐、`outcome="ok"`（`expired` 走 `voided`）。

**读即收口**只对信息型：`kind ∈ (notice, message)`、`expects="ack"`，且 `input_key` 不在 `ACK_REQUIRED_ITEM_PREFIXES = (v-verdict@, stop-notice@, relay@)` 时，`mark_item_seen` 当拍把项收成 `done/acked`。这三个前缀是“读了不等于办了”的例外：V 的判词要送审者改稿，停止通知的 ack 要由 `_ack_stop_notice` 写 `stop-acked:` 时刻，沿链指导可能要办事，都得模型自己 ack。其余读只到 `seen`，项仍在板上。

`conductor.post_task` 给自己落一条 `delegation/work` 项，办完用 `ack(close="completed")` 收口；`conductor.void_items` 由有权限的父 / M / 人按三档证据作废；`conductor.wake_blocked` 是停后被压成 `block` 的项重新放回可处理状态的审批口（先看后写，`approve="yes"` 才动）。

## 5. 派出去以后：不变量、返场与“处理了没有”

父派活时，`conductor` 在写子任务行与名册项的同时自动挂一条等这个子的计时器（`arm_child_waiter`）。不变量是“有活跃子代理，必有一条等它的计时器”，读侧判据是 `conductor.child_wait_invariant`，`patrol` 与 `watch` 都会列进读数。

子回来的结果走与板项、留言同一个投递点：`_deliver_mailbox` 先推时钟，再消费唤醒，再取回子结果，最后读信箱；返回文本与板项、留言拼成一条增量。若这一拍欠模型一个回合（`_return_reading` 的 `owed`），就不等子、先让模型看到“活派出去了”；给过这次之后照常按“无事可做就挂机”走。

“处理了子产出”不是白名单，而是效应证据。`agent_loop.summon_consumption` 在后续步骤里找指得到这条子产出的证据：台账号或产物路径出现在某个非只读、非受控拒绝、真落了盘的步骤里，才算 `consumed`；确实不处理时，要写受控的 `not_consumed`（理由码只认 `superseded` / `out_of_scope` / `waiting_on_other`，加一句理由），算 `waived`；拿不到能归到这一条的字面量算 `unknown`；其余是 `unconsumed`。收工时 `closing.summon_consumption` 汇总，`summons_unconsumed > 0` 出一条 `child_output_not_processed` warning 并点名编号——“不一定要 fail，但必须可见”，它不改八格结论，也不改退出码。

## 6. 交接手稿：`work/handoffs.jsonl` 与 `out/clock/handoffs.json`

**交接手稿**走循环形状 `handoff`，把“内容”与“通知”一起做：先经本角色的秘书 `handoff_add` 追加一行（注意：没有 `manuscripts.write` 这个工具；真实写口是秘书的 `handoff_add`），再给收件人发一条带编号与摘要的留言 `手稿 NNNN：<summary>`，正文用 `manuscripts.read(id=…)` 取。一行就是一份，必填 `to` / `summary` / `body`，另有 `id`、`sender`、`refs`、`task_id`、`sid`、`created_at`、`note`、`sha256`、`bytes`、`path`，收件人实例编码写进 `to_task_id`。编号与追加在同一把文件锁里完成，不会撞号或覆盖；订正用追加一条 `kind="revision"` 的新行，`revises` 指回旧号，旧行不改。`to=ALL` 受控拒绝 `broadcast_retired`。收工读数 `handoff_rows` 数的是这个文件的行数。M 没有 `manuscripts.*` 工具面，读它走 `fs.*`。

**`out/clock/handoffs.json` 是另一件东西，而且没有启用。** 它原意是“我无事可做、无计时器了”的静默信号（`record_handoff`，行字段如 `handoff_id` / `task_id` / `timers` / `children`），让父读到子交差。但写侧唯一入口在 `_park_gate` 第 ② 支：要求 `wait_any` 意图在账上且零计时器；而唯一能写这条意图的 `request_wait_any` 在零计时器时受控拒绝 `no_timers_to_wait`——两个条件互斥。代码把状态写死为 `HANDOFF_LEDGER_STATE = "unused"`，`handoff_ledger_reading()` 也如实报 `used=false`。父侧读静默走 `conductor.agent_state` 第 ⑩ 步（台账已终态 + 没有任何计时器 ⇒ `silent`），不是这份账；读侧三态与 `mark_handoff_seen` 仍在，别把“盘上没有它”读成“还没轮到”。

## 7. 写权、孤儿稿与认领

稿的写权占用记在 `runs/manuscript-claims.json`。持有者收工或实例被销号之后，`manuscripthandover.sweep_terminal_claims` 逐条判：还有同族活实例就转交（`handover_claim` 内部走 `adopt_claim`，读数 `handed_over`）；没有同族活实例就只标 `orphaned`，占用一个字节不改，并列进只读的 `adoptable`。同一实例还有别的在飞任务时，占用仍归它，不会因为其中一个任务结束就被转走；多个同族活实例按实例码定序取一个，不判“无法唯一确定”。

接手的唯一工具口是 `manuscripts.adopt_claim(manuscript=…, why=…)`（B / E / F），写口本体在 `manuscriptids.adopt_claim`：族必须相同、原主必须已不活、稿必须真实在盘；跨族、有活主都会被拒，接手条目记 `adopted_from`、`chain`、`audit`。2026-12-22 口径是**孤儿稿不再作为需清义务**：`_open_orphan_obligation` 直接返回 `checked=True, item_id=""`（稿可能被换下、放弃或由父派同族重做），`orphaned` 读数照旧记录，M 可按三档证据 void 同族通知。

## 8. 义务：凭证据收口，不靠 ack

板上的“必须做”不是普通 `ack` 类通知，而是 `expects="work"` 的义务项；关闭条件在盘上，不在模型的一句声明里。`obligations.py` 登记的族包括：`v-resubmit@<命题号>@<proof_sha256>`（V 判有毛病后的重送）、`b-register@<命题号>@<被签正文sha>`（B 的收录）、`d-handoff@<猜想号>`（D 的交接）、`tier@<命题号>`（档位未判或依赖变）、`fix-defect@` / `fix-reopen@`（站在盘上的 fault 的修复）、`e-resubmit@`、`v-review@`。

收口只走 `conductor.close_item_by_evidence`：`v-resubmit` 的条件是同一命题出现更新的干净“成立”行；`b-register` 是 `statements` 行出现正文且 `reviewed=true`；命题被放弃、被推翻或来源实验全部作废时，相应义务 `close="expired"`。`conductor.ack` 对这两族报 `obligation_needs_evidence`——收件人不能自报 `completed` 或 `expired`；`v-verdict@` 之类判词通知仍要 ack，但它只是“看到了”，与义务是两条。

签与收录的传递因此分两段：V 签出成立行后，`ensure_registration` 给 B 开 `b-register@` 并唤醒；B 的秘书经唯一写口 `secretary_statement.record_statement` 落命题与依赖（非 B 角色受控拒 `not_statement_writer`），`secretary_evidence` 在正文与 `reviewed` 齐了之后凭证据把项关掉。V 判有毛病时，判词通知给送审者，同时开 `v-resubmit@`；F 改稿、重送 V，V 出新签才算清。修复义务按 `FIX_ROLE_BY_KIND` 分派：数学类给 F，命题/契约与风格类给 B；`_fix_target_live` 发现 fault 指向的稿已被换下或放弃，就记 `skipped`，不再开新义务。

## 9. 秘书：执笔、转发与判定

每个角色、每个实例都有自己的秘书；它不占角色表、不拿注册工具，只在模型之外做“过手”的事。三件与通信交接直接相关：**执笔**——`handoff_add` / `handoff_revise` 是 `work/handoffs.jsonl` 的写口，失败必须报错留痕，`sender` 仍是被服务的角色；**转发**——`conductor.guide` 先用 `resolve_chain` 把收件人写法解析成绝对编号链并逐跳校验，发送方秘书 `relay_out` 交给第一跳，每跳秘书只看剩余链的头，只有链尾的 `deliver_local` 开一条 `notice/ack`、`input_key=relay@<relay_id>` 的板项把正文交给本人；中间各跳不开板项、`content_read=False`，正文不进被转发者的上下文，每跳记一行 `out/secretary/relay.jsonl`，同一 `relay_id` 贯穿；**判定**——V 的秘书 `judge_v_reply` 只按 V 的回复正文与台账行做语义判定（轴只有 clean / fault），给出 `checked` / `axis` / `defect_step`。

## 10. 读侧：事件投影与三态

盘上记了不等于页面看得到。`webui/readers.py` 的 `_EVENT_FIELDS` 是事件页白名单：`task_id`、`stop_reason`、`steps`、`spend`、`final_gaps_reading`、`shape`、`ok`、`usd`、`tokens_in` / `tokens_out`、`payload`、`result`、`text`，以及 `agent_children` 的 `running` / `settled` / `wait_reason`。放进 `payload` 的读数（如 `agent_park` / `agent_wake` / `agent_clock` 的等待原因、唤醒编号）才会被放行；没在名单里的顶层键属于“记了但没被放行”，不能据此说“没有记录”。`/api/run/{sid}/events` 按游标分页（默认 50、上限 500）；`/api/state`、`/api/roster`、`/api/obligations`、`/api/chat`、`/api/live` 读全局、名册、义务、问答与在飞读数。

所有读口都守三态：`checked=false` 是“没查成”，不是“没有”；板项读不成不折成空板，名册读不成不折成“没有子代理”，收件箱读不成不折成“没有新消息”。跨层口径对齐：板项收口看 `item_state` / `item_close`，任务终态看 `status` / `outcome`，销号闸看 `agent_state` 的 `flying / standby / silent / unknown` 四态，不是单看 `tasks.status`。

## 11. 三个情形

**用户答问或插话。** M 调 `ask_user` 后问题作为 `user_question` 落进当前会话；循环见 `pending` 停成 `waiting_for_user`。用户运行 `agentflow answer <qid> …`，`user_answer` 追加进同一会话；再 `--resume` 时 `read_replies` 把这条回答（含 `selected` / `custom`）念进提示词。若 M 此刻还在跑，用户改用 `interject`：`agent_interjection` 落盘、M 名下多一条 `message/ack` 回执，M 的下一步开头读到【插话】，不打断当前步；M 若判断该停，自己调 `conductor.stop`。

**父派子、子返回、父收口。** M 用 `conductor.summon` 给 D 派活：`tasks` 多一把子任务行，`out/roster/<M 的台账号>.jsonl` 多一项，同时挂一条等 `task:<D>` 的计时器。D 收工落到终态后，M 下一次进入 `_deliver_mailbox` 时，子结果以【子代理返场】进入增量。M 若只“知道”了而不处理，收工读数出 `child_output_not_processed` warning；M 在后续步骤里引用 D 的台账号或产物路径，则记 `consumed`。M 对该结果相关的 `message` 或 `report` 项调 `conductor.ack`，`expects="work"` 的项用 `close="completed"` 收口。

**无主稿与接手。** B 的某个实例收工后，`runs/manuscript-claims.json` 里它占着的稿没有活主；启动自愈 S2 发现同族还有活着的 B 实例，就调 `adopt_claim` 把占用转过去，并给接盘者开一条 message 项叫醒。若没有同族活实例，就只记 `orphaned` 并列进 `adoptable`，不改占用；M 可以派一个新的同族实例，让它用 `manuscripts.adopt_claim` 接手。

## 12. 边界与复核

- `ack` 只表示看到；`seen` 只在信息型且非例外前缀时等于 ack；`expects="work"` 的义务只能凭证据 `completed` / `expired`。
- `out/clock/handoffs.json` 当前是 `unused`；`work/handoffs.jsonl` 才是交接手稿正文；`data/tasks.json` 是板项与任务落点，没有 `data/board.jsonl`。
- 复核入口：`conductor_tools.py`、`agent_loop.py`（`_deliver_mailbox`、`_hear`、`_do_message`、`_do_handoff`、`summon_consumption`）、`conductor.py`（`_set_item`、`ack_items`）、`obligations.py`、`manuscripts.py`、`manuscripthandover.py`、`secretary_relay.py`、`webui/readers.py`。
