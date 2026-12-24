# 销号、作废、放弃与退场：几种“结束”各走哪条路

“结束”不是一件事。板项作废、实验撤销、命题放弃或判错、子代理销号，对象、写口、留痕与读侧判据都不同；折成同一个 `done`，读台账的人就分不出“做完了”“被证明做坏了”“不做了”。

| 情形 | 写口 | 落点 |
|---|---|---|
| 板项作废/撤销 | `Conductor.void_items` | `tasks`：`item_state=done`、`item_close=expired`、`outcome=voided`，行不删 |
| 实验撤销 | `AgentE.void_experiment` | `experiments.status=voided` + 五格留痕 + 可选取代链 |
| 命题放弃 | `statementabandon.apply_abandonment` | `status=abandoned` + `quote_reason` 标记 |
| 命题判错 | `refutation.refute_by_sign` | `status=refuted` + `bits.voided_by.refutation_sign`，与放弃不互换 |
| 子代理销号 | `Secretary.retire` / `conductor.retire_child` | 台账终态、边释放、名册三份 JSONL，名字永久不复用 |

## 1. 板项作废与撤销

板项是 `tasks` 里 `kind` 非空的行。`status` 是实例生命周期；`item_state` 是“读没读、办没办完”（`queued → claimed → seen → done`，另有 `block`）；`expects` 是 `ack`（知道了）或 `work`（要交付）；`item_close` 是 `acked` / `completed` / `expired`。

`Conductor.void_items(item_ids, by_task_id, why, revoke=False, by_human=False)` 原位改行，不新建不删除：`item_state=done`、`item_close=expired`、`status=done`、`outcome=voided`、`ended_at`；原 `expects` 清空、原值进 `expects_was`；`inputs` 追加 `void-trace|…`。返回 `voided`/`refused`/`traces`/`notified` 等逐条读数。

**先判权限。** 直接父代理可改自己名下的板项；M 可改任意代理的板项，但顶趟 M 之间不算父子、不改另一条顶趟 M 名下的项；祖父、兄弟、更远层都不行。无台账号/查无此行是 `checked=False`（`no_actor`/`unknown_actor`）；查过而无权 `not_authorized`。网页上由人处置走 `void_items_by_user`：`by_human=True` 不查代理权限、留痕 `by=user`。

**`revoke=False`（作废）对 `expects="ack"` 的项要求收件人“叫不醒”。** 静默不够：一条消息就能把它叫醒，它自己能 ack。所以要核 `retired_verdict` 已销号，或 `lifeline_suppressed` 兜底计时器被永久抑制；名单读不全记 `unknown_retired`，同样不作废。`expects="work"` 不走这一档的 deaf 判据，必须过下面的三档证据闸。

**`revoke=True`（撤销）以权限为正当性。** 直接父代理或 M 可撤“不再需要做”的板项，不再要求证明收件人叫不醒；工具面恒传 `revoke=True`。必须留六格痕（`by`/`owner`/`reason`/`from`/`to`/`at`），落 `inputs` 的 `revoke:expired:…` 与事件 `note=item:expired:revoke:…`；`reason` 空由写点补值并记 `void_reason_derived`。提醒不另落通知行：被撤行的 `inputs` 即载体（收件人侧 `revoked_recent_of` 渲染）；顶层项无收件人记 `notification_problems`。

**`expects="work"` 的三档闸。** 要交付的活只许按“数学错误/困难/不再需要”三档撤，且每档带证据，写在 `why` 里：

```text
[数学错误] defect=<判词或缺陷台账引用> :: <错在哪>
[困难] salvaged=<引理1>|<引理2> :: <难在哪>
[不再需要] withdrawn=<被撤掉的那条需求> :: <为什么不再需要>
```

`conductor.parse_work_void_reason` 是唯一判据：档名三选一；`::` 后要有理由；`defect`/`salvaged`/`withdrawn` 与档匹配且非空；“困难”档还要用 `|` 拆出至少一条引理。缺格受控拒，码 `work_void_needs_evidence`，拒信点名缺哪一格。这道闸**不看 `revoke`**，工具面绕不过。证据落 `inputs` 的 `void-evidence|tier=…|field=…|value=…|lemmas=…|rationale=…` 与 `traces[].work_evidence`。

其余受控拒：行不存在、不是板项、已经 `item_state=done`（重复作废不改任何格）、`expects` 为空（`no_obligation`）。`status=block` 的 `work` 项，收件人自报 `completed` 仍撞 `back`；只有框架凭证据收口（`by_evidence=True`）才开 `block → done`；`expects="ack"` 可按 `close="acked"` 收口；未到 `seen` 就 ack 被 `ack_unbacked` 拒。

## 2. 实验作废：`e.void_experiment`

行不删除；`status` 写 `voided`，读侧统一用 `schema.experiment_is_voided` 不计它。`AgentE.void_experiment(experiment_id, why, reason_code="", replaced_by_experiment_id="")` 只让模型给“哪一行 + 为什么”，五格由 `void_trail_for` 现算：`voided_by`、`voided_at`、`void_reason_code`、`void_reason`、`voided_code_to`；有身份时另写 `voided_by_instance_code`/`voided_by_task`。`void_reason_note` 永远存模型原话，`code_changed` 档的 `void_reason` 是框架拼的 64 位 canonical 串。

理由码闭集 `schema.VOID_REASON_CODES`：`code_changed`（同一 `code_path` 上脚本字节变了）、`duplicate_registration`、`superseded`、`no_longer_needed`、`run_failed`、`refuted_by_v`。不给码时 `infer_reason_code` 判：脚本确实变了即 `code_changed`；其余只接受唯一命中一档关键词，零个或命中两档以上都拒，不猜。硬边界：行不在、已 `voided`、`why` 为空都拒；`code_changed` 必须盘上算得出新脚本 64 位 sha 且与行上 `code_hash` 不同；非 `code_changed` 的 `voided_code_to` 取替代行 `code_hash`，无替代则取盘上或行上的 64 位 sha，空则拒；撤销者还要过 `rowscope.write_refusal` 的归属判据。

**取代链。** 给 `replaced_by_experiment_id` 时：目标必须存在、不得是本行自己；非 `code_changed` 档目标还要有 `code_hash`。同一事务在 `observations.evidence_supersession` 写链：`replaced_by_experiment_id`、`at`、`by`、`reason_code`、`why`，`at`/`by` 与五格同源。不新开列；旧行没有这一格照样合法，`verify.list_experiments` 回投这两个字段（旧行是 `""`/`{}`），不回填历史行。例：`exp:000038` 与 `exp:000042` 同脚本同命题重复登记，把 38 撤掉并给 `replaced_by_experiment_id=000042`，即判 `duplicate_registration`，`voided_code_to` 取 42 行指纹，取代链落在 38 行上。历史 16 位 `voided_code_to` 可用 `agentflow repair --fix-void-sha` 按盘上脚本 sha 修（缺省 dry-run）。实验撤销撤的是证据行，命题的 `counterexample` 放弃是拿 `result="refutes"` 的实验去放弃命题，两件事。

## 3. 命题放弃：五档理由与挡板

`statementabandon` 把放弃收成一条路：`status="abandoned"`，`quote_reason` 写 `abandoned@<ISO8601>@<理由>`。时间由写侧盖、理由非空；读不出时间或理由按“未签”计，不当“已放弃”放行。放弃是终态：已判错的不能改成放弃（`abandon_on_error`）；同一标记重放幂等（`already=True`、零写入）；改理由须重过同一道闸，但不改原 `at`。成功后同一刻作废该命题名下的重送与修复义务（`close_resubmits_for`/`close_fixes_for`，`close="expired"`），否则“放弃”会被“名下还有未消板项”反锁。

`abandon_kind` 是闭集 `ABANDON_KINDS`：

| 档 | 必须给 | 判据 |
|---|---|---|
| `math_error` | `defect_ref` + `abandon_basis` | 引用形如 `verifications/<六位命题号>.jsonl#v-<六位验证号>`；那行存在、判词“有毛病”或轴为 `fault`；`proof_sha256` 等于现行正文；理由点名 `defect_step` |
| `difficulty` | `difficulty` + `abandon_basis` | `salvaged` 可整格不给；给了则逐条核在册、active、可复核、真引理（非就地改 kind）、非本命题、非抄本命题；再过独立语义判定 `difficulty_judge`；时间戳不作判据 |
| `counterexample` | `experiment_id` + `abandon_basis` | 实验行存在，`result="refutes"` 或带非空 `counterexample`，且 `claim_key`/`claim` 对得上本命题 |
| `space_too_large` | `space` + `abandon_basis` | `space` 是 `numericproof` 结构化读数，读得出 `[lo, hi]` 或枚举例数；只有文字拒 |
| `no_longer_needed` | `abandon_basis` | 有签挡板 + 命题类独立性判定，见下 |

缺档或缺理由 `abandon_reason_missing`；词表外 `abandon_kind_not_allowed`；`math_error` 缺引用 `abandon_defect_ref_required`，`counterexample` 缺实验 `abandon_counterexample_required`；`difficulty` 三码 `abandon_difficulty_not_judged` / `abandon_difficulty_not_genuine` / `abandon_salvaged_not_from_proof`。

**`no_longer_needed`（S-4）** 只表达“命题没错，只是对核心理论成果不再需要”，不许掩盖错误、困难、未签或没空。命题类（除 `concept`/`definition` 外的一切 kind；先改 concept 再放弃的旧 kind 也按命题判）依次过：

1. **有效 V 签挡板**：有 V 签过“成立”的证明 ⇒ `abandon_signed_proof_present`；签读数没查成 ⇒ `abandon_signed_proof_unreadable`。合法出路是 `math_error` + `defect_ref`、证伪通道、明确 `superseded` 点名取代者，或保留 active。
2. **独立性必要性判定**：`abandonnecessity` 用秘书的模型缝问一个独立于主人的问题（材料含待放弃命题、`abandon_basis`、最多 40 条其它 active 命题），三态 fail-closed：没判定面/没判成/说“是”却读不出 `where` ⇒ `abandon_necessity_not_judged`；判否 ⇒ `abandon_necessity_not_genuine`；声称被取代而指针不是 `stmt:NNNNNN`、不在册、非 active 或指回自己 ⇒ `abandon_necessity_replacement_invalid`。`concept`/`definition` 不走这一问，但仍受有签与 MAPPING 挡板约束。

**MAPPING 挡板：** 首次放弃前 `definitioncoverage.abandon_reference_guard` 查是否仍被现行论文包引用；被引用 `abandon_while_mapped`，查不成 `abandon_reference_unchecked`。

**放弃之后。** `manuscriptretire` 视 `abandoned` 与错误档为命题退休：名下稿一律只读（写面拒 `manuscript_retired`），文件保留、不删不移；归属取 `statements.manuscript_id`/`manuscripts`、`verifications[].manuscript` 与 `exp:<号>` 反推的并集。收工门 `closing` 对已 `expired` 的义务逐条分桶：`sign_after_abandon`（放弃早于签）硬拦；`voided_after_sign`（签后放弃且义务已清）不拦但列交付风险；其余硬拦桶为 `voided_while_owed`、`sign_without_row`、`open_owed`。

## 4. 证伪通道与“难以自证”

**判错（`refuted`）只走证伪通道。** 业主 2026-11-29 裁定：`refuted` 必须有自己的证伪稿和证伪形态 V 签；表外入口（`table.update`、经 `Secretary.amend_statement_meta` 的改写）一律被 `refute_shortcut_refusal` 拒并指路。生产唯一写口是 `refutation.refute_by_sign(store, *, statement_id=…, manuscript=…)`：输入只有被证伪的命题 P 与 B 的证伪论证稿路径（必须是 `manuscripts/B/b-proof-*.md` 且正是 V 签盖住的那一份）；不调秘书、不读稿上自称的签块，只读 `## 证明` 正文 sha 与 `out/vsigns/` 的签。`sign_payload` 把“V 对证伪论证 Q 的签”翻译成 P 的证伪签。同一事务写 P 行：`status=refuted`、`bits.voided_by` 载荷、`bits.grade` 现算成“错误”，同事务读回核对状态与等级恒等，不等整笔回滚。不写 `out/vsigns/`、不改 Q、只落根这一条；被牵连者由 `closing` 的 pollution 栏按依赖倒排扫出。受控码如 `refutation_missing_manuscript`、`refutation_bad_manuscript`、`refutation_on_retired`、`refutation_not_signed`。`refuted` 与 `abandoned` 都是终态：已 `refuted` 重放 `already=True`；已 `abandoned`/`superseded` 再判错被 `refutation_on_retired` 拒；状态读不出 `refutation_state_unreadable`。`statementrefute.refute_statement` 的三选一证据只作内部与历史形状，生产不走。

**“难以自证”不是退休。** `statementrefute.mark_hard_to_prove` 只写 `bits.evidence.hard_to_prove_by_proof[证明号] = {basis, at}`，`status`、`bits.reviewed`、V 签占位一个字节不动。必须给 `basis`；概念/定义没有优化栏；已 `abandoned`/`refuted` 或已 `optimized=true` 的同一份证明不能再记。收工门不再要签，但也不算已优化；稿仍可写。

## 5. 销号：名字永久退场，不是停跑

销号（`Secretary.retire` / `conductor.retire_child`，都走 `RetireMixin.retire`）改变的是名册：名字一经退役永久不复用，绑过的号一并落定，父名下扇出名额腾出，父行 `inputs` 落 `edge-released:` 痕。只可针对静默子代理，不可逆，fail-closed。

闸按序：**程序闸**（先于静默闸，`programs_in_subtree`；还有程序在跑或读数没查成就拒）；**静默闸**（`retire_state_of` 判“无工作 ∧ 无计时器 ∧ 无活跃子”，`checked=False` 或 `state≠silent` 不销；静默但还绑着在飞号，整笔不销）；**就绪读数**（`retire_ready(owner)` 只报不动作，分 `active`、`waiting_with_children`、`waiting_no_children`，并给 `items_open` 与逐条 `expects`/`states`；只有 `waiting_no_children` 可退，`items_open` 只报不拦）；**孤儿闸**（目标静默而名下还有没销号的静默子代理 ⇒ 拒；父先销号后子代理再无人有权销，`retire_integrity` 永远不 complete；正路是 `retire_child` 从最深一层整支销）；**撤兜底计时器**（`clock.kill_lifeline` 并落抑制；失败则一个字节不落盘、可重试）；**先落台账、再写名册**：`settle_retired_row` 把还在飞的 `pending`/`running` 行写 `status=cancelled`、`outcome=cancelled`、`ended_at`，再 `note_edge_release` 认边，最后在 per-owner 临界区写 `out/roster/<owner>.jsonl`、`<owner>-index.jsonl`、`<owner>-retired.jsonl`，每个绑过的号一行。反过来先写名册、后台账失败会“名字已销、名额还占着”，重试被“已经销号过”挡住。面归还池，名不回收。

`autoretire.plan_retire` / `project_retire` 与 `agent_loop._auto_retire_ready` 共用只读投影：只认 `waiting_no_children`，读与写口同一份 `retire_state_of`；唯一允许的代办作废是“名下只剩 `expects="ack"` 且 `item_state="block"`”的项，`work` 一条都不许；`MAX_ROUNDS=6`。

`retire_integrity(root)` 是 M 收工前的结构完整性闸：`complete` 要求 `nodes`（还在册的节点，带 `open_items`/`expects`/`states`/三态/`blocking` 等）与 `dirty`（已销号而名下还有未消项）都空。`programs`、`stalled`、`states`、`clock` 只是读数，不参与 `complete`。

## 6. 停跑、取消、到期与 `block`

**停机开关是一次性信号。** `conductor.stop(reason, drain_sec, force, root_task_id)` 先写 `.agentflow-stop`，再置取消信号（`cancel` / `cancel_subtree`），有界排水（不 `force` 时等 `drain_sec`），停前结算，`dispose` 合成终态，强停时按登记杀子进程，写续跑简报，最后 `block_remaining_tasks` 把剩余任务翻 `block`。`reason` 属 `CANCEL_CODES`：`user`、`deadline`、`budget`、`dispose`、`cancelled`；词表外按 `user` 映射并记 `reason_mapped_from`。首次生效的原因先到先得，返回同时给请求值与生效值。开关结局四态：`created`（新写，调用方可清）、`upgraded`、`scoped`、`existing`（没改）。给 `root_task_id` 只管那一支（`cancel_subtree` 只让那一支 `cancelled_for()` 为真，全局 `cancelled` 不变）；不给即全工作区。作用面只许变宽；多支并列记在 `root_task_ids` 与 `scope_log`。`consume_stop` 先记 `runs/stop-history.jsonl` 再撤开关；`remove=False` 的成员只记一笔；树根删后留墓碑 `runs/stop-closed.jsonl`，`stop_closure` 三态答停过没有。

**取消信号。** `CancelToken` 共享，调度与每次召唤读同一个 token，关键点 `raise_if_cancelled()`；`cancel()` 幂等、first-wins，不改第一次的理由。被砍掉的活记 `outcome` 未知（写进 detail），不自动重试，不声称“失败”。`dispose(scope_task_id="")` 幂等：把仍在 `pending`/`running` 的代理行合成 `cancelled` 终态，但不碰 `item_state`；子树 `dispose` 不置全局 `_disposed` 与全局 token。逐子代理中断在 `runs/interrupts/<task_id>.json`（理由 `interrupted_by_parent`，同目标幂等），只停那一个孩子当前一轮。

**`block`、`cancelled`、`expired` 不是一回事。** `tasks.status` 有 `pending`/`running`/`done`/`cancelled`/`failed`/`block`；`block` 是优雅停止时框架翻的“停在这里、没做完”，不是收口方式；`expired` 是 `item_close` 的一档（板项作废/撤销），不是任务状态；`cancelled` 是有人叫停了一趟在跑的活。`block_remaining_tasks` 把 `pending`/`running` 的行写 `status=block`（带 `detail`/`ended_at`），把名下 `queued`/`claimed`/`seen` 的板项 `item_state` 翻 `block`；已 `done` 的不翻。`ITEM_MOVES` 里 `block` 没有出边；两条窄口只开在 `_set_item`：框架凭证据收口（`by_evidence=True`），或 `expects="ack"` 的收件人按 `close="acked"` 收口。`wake_blocked` 直写两根轴（`status: block→running`、`item_state: block→queued`，清 `ended_at`/`outcome`）并自校 schema；它不是作废，也不承诺清掉板项。

## 7. 复算

在 `agentflow/` 下：

```powershell
python -B -c "import sys;sys.path.insert(0,'src');from agentflow import conductor as C;print(C.parse_work_void_reason('[困难] salvaged=引理A|引理B :: 剩下的路走不通'));print(C.Conductor.item_move('block','done'))"
```

主要源码：`conductor.py`、`stopctl.py`、`secretary_retire.py`、`agent_e/void_experiment.py`、`statementabandon.py`、`statementrefute.py`/`refutation.py`、`manuscriptretire.py`。板项常规收口另见 `CHAIN-STOP-RESUME-INHERIT.md`；写入如何落盘另见 `LEDGER-MECHANICS.md`。
