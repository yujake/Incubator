# 名册与智能体派发

名册回答"这个子代理是谁、叫什么、挂在谁名下"；派发回答"谁把什么活派给谁、何时成为台账行、何时被拒、结果怎样回父"。两者共用编号，对象却不同：名册项是常驻实例，`tasks` 行是一次调用，板项是另一轴的工作项。

## 1. 三个对象与四种标识

**名册项（实例）**的身份是 `owner` + `name`：`owner` 是父任务的绝对编号（不是父的角色），`name` 形如 `D1`、`F2`，由 `Secretary.next_name` 按"该父名下该角色用过的最大序号 + 1"发出。一个名字可接多件活（`reuse=<名>`），销号后永不复用。**`tasks` 行**是一次调用：`task_id` 形如 `t-000002`，带 `role`、`action`（父派活时通常为空）、`called_by`、`parent_task_id`、`depth`、`input_key`、`instance`、`status`、`outcome`、`detail`、`tokens`、`usd`、`artifacts`、`inputs` 等。**板项**也是 `tasks` 行，但 `kind` 非空（`delegation`、`message`、`report`、`notice`），走 `item_state`（`queued`/`claimed`/`seen`/`done`/`block`）、`expects`（`ack`/`work`）、`item_close`（`acked`/`completed`/`expired`）；板项不是代理、不占扇出、不进名册。盘上没有 `data/board.jsonl` 或 `out/secretary/roster.jsonl`。

`roster_name` 是展示与寻址的名字（`D1`），也是父在 `summon` 的 `name`/`reuse` 里填的那一格；`tasks.instance` 存实际收到的名（撞名被就地更名时由 `_retag_instance` 改写），`actor` 是 `agent-<role>-<instance>`。`task_id` 是这一次调用的绝对编号与主键。`instance_code` 是**名册项自己的出生号**（`out/roster/<父>.jsonl` 的 `add` 行 `first_task_id`，缺 `add` 时用第一条 `bind`），读口 `Secretary.resolve_roster_item(owner, name)`；它出生即定、跨 summon / 复用不变。归属判据认 `instance_code`：同一 `D1` 第一次是 `t-000002`、复用后是 `t-000120`，`task_id` 变了，`instance_code` 仍是 `t-000002`。

## 2. 名册文件与行

名册按父分片，都在 `out/roster/`：

| 文件 | 内容 |
|---|---|
| `<owner>.jsonl` | 名册正文：`add` 建项、`retire` 销号、`keep_alive` 只改读数 |
| `<owner>-index.jsonl` | 对照表：每次调用一条 `bind`（名字 ↔ `task_id`），第一次带 `first: true` |
| `<owner>-surfaces.jsonl` | 读写面池：`alloc`/`release`/`archive_failed`，槽位在 `out/surfaces/<owner>/<slot>` |
| `<owner>-retired.jsonl` | 销号名单：`branch`、`name`、`role`、`task_id`、`reason`、`seq` |
| `out/roster/refusals/<owner>.jsonl` | 名册登记被拒的流水（`name_taken`、`member_retired`、`task_id_reused` 等） |
| `out/roster/refusals/dispatch/<owner>.jsonl` | 派活闸拒的 `dispatch_refused`（**无 `task_id`**，拒在取号之前） |

主要行形如（来自演示工作区，略去 `at` 等长字段）：

```json
{"kind":"add","owner":"t-000001","name":"D1","role":"D","task_id":"t-000002","first_task_id":"t-000002","brief":"上界方向：…","brief_source":"parent","surface":"S01","seq":1}
```

`brief` 是单行、不超过 `BRIEF_MAX=60` 字；父没给时秘书用 `brief_from_task` 从任务原文确定性地代写（不调模型），`brief_source` 记 `parent` 或 `secretary`。`task_text` 折平空白并截到 `TASK_TEXT_MAX=200` 字。文件只追加，读侧做折叠：`Secretary.roster_rows` 按 `add`/`bind`/`retire`/`keep_alive` 折叠并把对照表的当前 `task_id` 合并进未退役项；`roster_index` 折叠 `bind`。

## 3. 名册行在什么时候写

唯一登记点是 `Conductor._summon_preflight` 的第 [5b] 步：之前 [5] 已在 `store.tx("tasks")` 里建好 `status="running"` 的子任务行，之后才 [6] `backend.call` 起子代理。也就是"**子行已落盘、子代理尚未执行**"的那一刻。被拒的召唤在更早的闸就返回，不建行、不登记、不占号；还没轮到波次的排队项也没有行可登记。批量派活由 `scheduler` 为每个 target 各走一次，名册行随每一波第一项真正开始才出现。

`_register_roster` 把 `roster={"brief","task","name","reuse"}` 交给 `sink.roster_add`。父没点名时走 `new=role`，由 `next_name` 发号；`brief` 超长或多行时改由秘书按 `task` 代写并记 `note`。撞名不拒派：写口 `_name_or_rename` 取下个未用名、把碰撞落进拒绝流水并回 `note`，`_retag_instance` 把 `tasks.instance` 改成实际发的名。登记后 `_roster_files_reading` 逐份回读三份文件（`roster`/`index`/`surfaces`），给出 `state="written" | "missing" | "unknown"` 与逐份 `problem`，读数落在 `SummonResult.roster_*` 与句柄的 `roster_reading()` 上；登记失败不打断派活，但必须如实报出。`roster_repair` 紧跟一次成功登记，把"台账有、名册没有"的历史漏行补上。

`reuse=<名>` 只往对照表追加一条 `bind`，不在名册正文新建项。写口检查：名字在册且未销号（否则 `member_retired`/`not_in_roster`）、`task_id` 没被别的名字占用（`task_id_reused`）、该号没销过号（`task_id_retired`）、`reuse` 与 `new`/`want_name` 不能同时给。

销号走 `conductor.retire_child(child_name=…, reason=…)` → `Secretary.retire`：先 `roster_repair`，再判目标是否静默（无工作、无计时器、无活跃子代理）、这一支是否还有程序在跑（`conductor.programs_in_subtree`）、是否还有未销号的静默子代理；不满足则受控拒绝（如 `target_not_silent`），一个字节不落。满足则按 `subtree_postorder` 由深到浅级联，往名册正文 / 对照表 / 销号名单各写退役记录。名字一经退役永久不复用。

## 4. 名册读取面

读名册不另起一套解析。`Secretary.roster_rows(owner)`、`roster_index(owner)`、`retired_names(owner)`/`retired_ledger`、`name_of(owner=…, task_id=…)`、`resolve_roster_item(owner=…, name=…)`、`surface_of(owner=…, task_id=…)`、`roster_view(owner, scope)` 分布在 `secretary_roster_read.py`、`secretary_addressing.py`、`secretary_retire.py`；没有独立的 `roster.py` 或 `agent_roster*` 模块，名册写口与读口共处 `secretary_roster_write.py`、`secretary_roster_read.py` 两个混入类。`identity.roster_name` / `resolve_identity` / `absolute_identity` 提供按台账号反查与实例级身份。

M 侧读名册：`conductor.patrol` 的 `items[].name`、`conductor.review_child(code=…).tree`、`summon` 回执里的 `roster_name`/`roster_problem`、拒信里 `direct_children_text` 的"名册名（编号）"；`conductor.watch` 的树按 `[t-…] 角色·状态` 标号，不展示名册名。Web 的 `webui.readers.roster_face(root)` 读 `out/roster/*.jsonl`。

寻址用 `Conductor.resolve_chain(written, sender_task_id=…, sender_role=…)`：接受绝对编号链（`t-000001->t-000005->t-000012`）、名册名混写（`M->D1->F2->V1`）或只写链尾（`t-000012`/`D1`）。它由 `tasks.parent_task_id` 现算链、逐跳校验：每一跳必须是上一跳的直接下级（否则 `broken_chain`），必须在册且未销号（`not_in_roster`/`retired_target`）；名册文件根本没写过的那一档记 `unwritten` 并放行（台账才是父子关系的权威）。`agent_loop.roster_addresses`/`_callable_members` 用同一批读口生成可通话清单。

## 5. 派发：两种入口、参数与结果

**工具面（只有 M）**：`conductor.summon(target_role, task, params=None, input_key="")` 与 `conductor.summon_many(targets=[{target_role, task, params?, instance?, input_key?}], why="")`。都没有 `action` 形参（父只派活）；`task` 必填，`input_key` 缺省由 `_summon_key("", params+task)` 派生 `action@sha12(…)`。`summon_many` 的 tools schema 规定 1..8 项；循环形状 `_decode_shape` 只要求非空数组，实际扇出由 `policy` 管。同角色重复且没给 `instance` 时自动补 `<role>#N`（`auto_instance`）。

**形状面（非 M，也可被 M 用）**：`summon`（`role`、`task`、`params`、`why`、`brief`、`name`、`reuse`、`input_key`、`notify`；**没有 `instance`**，写了会丢）与 `summon_many`（`targets` 每项 `role`、`task`、`params`、`instance`、`input_key`、`brief`、`name`、`reuse`，外加 `why`、`notify`）。形状面由 `AgentLoop._do_summon`/`_do_summon_many` 执行；M 在循环内的工具调用也分派到 `_do_summon_many_tool`，只有非循环调用走阻塞的 `run_plan()`。

`_do_summon` 的顺序：取 `owner = _summon_owner()`（父的绝对编号；空则拒、不落孤儿行）→ `_review_ownership_gate` → 若目标为 V 且发起方本来就有 V 边，先做 `v_defect.dispatch_precheck` → `conductor.summon_preemptible(...)` → `_register_child_handle` → 在 `child_step_wait_sec=180` 秒内等。孩子没回来时回 `status="running"`、`dispatched`/`running=[task_id]`、`ok=True`；孩子回来则带 `task_id`、`status`、`outcome`、`refusal_reason`、`detail`、`children`、`roster_name`（模型驱动的孩子还有 `llm_run_path` 与 `final`）。`_do_summon_many` 同样等 180 秒，为每项报告 `running` 或 `pending` + `queued=true`，随后汇总 `roster_names`/`roster_problems`。

派活前的闸都在 `Conductor._summon_preflight`：取消/`dispose` 与停机开关 → 角色/动作（`action=""` 合法；`role="M"` 撞 `NON_SUMMONABLE`）→ 参数（`validate_params`）→ 深度（`depth_exceeded`）→ `policy.check`（边 `forbidden_edge`、链长、循环 `(role, action, input_key)`、在飞直接子 `fanout_exceeded`、并发、总量）→ `_meter_guard` → 写 running 行。扇出只数父任务此刻 `status∈{pending,running}` 且 `kind==""` 的直接子，返回即腾位；满了先等 `DEFAULT_FANOUT_WAIT_SEC=900` 秒。闸拒走 `_refuse`：只落 `out/roster/refusals/dispatch/<父>.jsonl` 的 `dispatch_refused`，**不建 `tasks` 行、不取号**，返回 `task_id=None` 的 `SummonResult(status="done", outcome="refused", refusal_reason=…)`。派出去以后子代理自己拒绝/未接线则有行、有 `task_id`，终态 `done/refused` 带 `not_wired`/`invalid_params` 等。

`status` 与 `outcome` 正交（`done×ok/no_result/not_applicable/refused`、`failed`、`cancelled` 含 `refused`）；`cancelled` 与 `cut_off_by_parent` 统一由 `schema.child_ending(...)` 判定，父退场时还在跑的孩子记 `done/cut_off_by_parent`。子结果回父两条路：派活那一步等到的直接写进返回值；超过 180 秒没回来的挂在 `_child_handles` 上，父下一回合的 `_deliver_mailbox` 经 `_children_round_trip` 投出 `【子代理返场】`（子任务号、结局、`detail`、`llm_run_path`、`final`）；名下还有子在跑时 `_children_hold` 以 `children_running` 拒 `final`。`called_by` 是发起方，`parent_task_id` 是父的绝对编号；M 的孩子 `parent_task_id` 是 M 顶趟行 `t-000001`，不是 `null`。

## 6. D-1、D-4 与 p411

**D-1：D 派活不得点名自己登记的猜想号。** 规则是"猜想只是研究方向参考，D 不能命令 E/F 必须把它做出来"。机械判据在 `dispatchpolicy.py`：`d_dispatch_records(root)` 从 `sessions/*.jsonl` 的 `agent_step` 里筛 `role="D"`、`shape ∈ {summon, summon_many}` 的载荷，`_dispatch_rows` 产出逐条记录；`dispatch_text_problems(...)` 判其中有没有以"猜想语境"点名 `conjectures` 台账里真实存在的 6 位号。12-23 的 D-1 修正把裸 6 位号降级：只有 `conj:000007`/`conj-000007`/`猜想 000007`/`000007 这条猜想` 之类的前缀或前后关键词，以及 `_CONJECTURE_ID_KEYS`（`conj_id`、`conjecture_id`、`problem_key` 等）里的值才算；`experiments 表 000001`、`stmt_id=000001` 不再误报，`_NON_NAMING_KEYS` 的字段直接跳过（明写 `conj:` 仍算）。运行时 `AgentLoop._dispatch_policy_reading` 在每条派活执行前把载荷（`summon_many` 原样整份递给 `_dispatch_rows`）送去判；有 `violations` 就受控拒成 `dispatch_names_a_conjecture_id`（`refusal_reason="invalid_params"`、`executed=False`），逐条点名 `conjecture_id`；判据读不成则 `checked=False` 并留读数、放行。另有 `dispatch_directions(root)` 只读汇总。判据是 `test_d_conjecture_context_and_summon_many.py`。

**D-4：`summon_many` 按 target 拆行审计。** `_dispatch_rows` 把 `summon_many` 按 `targets` 展开成每 target 一行（`shape="summon_many"`、`target_index`），并把顶层 `why`/`notify` 的文本并进每行 `text`；离线读全量会话与运行时审当前载荷共用这份读法。没有 D 派活时 `dispatches=[]` 不算"绿"；"判据没读成"与"查过没违规"由 `checked` 分开。

**p411：把"多开子智能体"写成教法。** M 手册（`agent_skills.py`）写明：`pending` 多是在办事项的存量，不是债；分诊是排优先级，不是清债；只有重复劳动可以放弃，真研究要保留、推进或如实交接，`no_longer_needed` 的命题类放弃还要过 `abandonnecessity.Secretary.judge_abandon_necessity` 的独立必要性判定；算力充足，不要害怕多开子智能体——有独立方向就按写集分波、用 `summon_many` 多实例并发，预算与墙钟是安全阀，不是不派活的理由，但别把同一件活重复派出去。这条教法不是代码闸；对应机制是 `summon_many` 的自动实例标签、`scheduler` 的写集分波、`policy` 的边界，以及 `abandonnecessity`/`vsigns` 的放弃挡板。判据是 `tests/test_m_prompt_protects_real_research.py`。

## 7. 一个完整例子：M 派 D，D 派 F，F 派 V；另一支 B 派 L

设 M 顶趟行为 `t-000001`。每一步都走真实的边，不跳级：

1. **M → D。** M 调工具 `conductor.summon(target_role="D", task="…")`（工具面没有 `brief`，由秘书代写）；`by="M"`、`parent_task_id=t-000001`、`depth=1`。过闸后写 `tasks` 行 `t-000002`（`role="D"`、`called_by="M"`、`depth=1`、`status="running"`），[5b] 在 `out/roster/t-000001.jsonl` 写 `add`（`name="D1"`、`first_task_id="t-000002"`）并在 `-index.jsonl` 写 `bind`。M 在 180 秒内没等到就得到 `task_id=t-000002, status="running"`，稍后由子代理返场收到 D 的结局。
2. **D → F。** D 没有 `conductor.summon`，用形状 `summon`（`role="F"`, `task="证明命题 P"`）：`by="D"`、`parent_task_id=t-000002`、`depth=2`。新行 `t-000003`（`role="F"`、`called_by="D"`），名册 `out/roster/t-000002.jsonl` 写 `F1`（`first_task_id="t-000003"`），对照表写 `bind`。D 同样最多等 180 秒。
3. **F → V。** F 用形状 `summon` 找 V（`role="V"`, `task="核验命题 P 的证明稿"`）：`by="F"`、`depth=3`、`parent_task_id=t-000003`；新行 `t-000004`，`out/roster/t-000003.jsonl` 写 `V1`。V 没有出边、不派活；它用 `verify.*` 工具核验并把结论/签写入台账与 `out/vsigns/`，`summon_run` 把结局交回 F。F 再收尾；D 收到 F 的结局；M 收到 D 的结果。
4. **B → L（另一支）。** B 不在 D→F→V 链上，由 M 派（`M→B`，如行 `t-000005`、`called_by="M"`、`parent_task_id=t-000001`、`depth=1`，`out/roster/t-000001.jsonl` 写 `B1`）或由 D 派（`D→B`，`depth=2`）。B 交给 L 前要过 `leanscope`：Lean 关着时 L 是隐藏角色，`P.check` 直接给 `forbidden_edge`（理由 `lean_off`），**不建行**；Lean 开着时 `B→L` 合法，新行（如 `t-000006`、`called_by="B"`）与 B 名册下的 `L1` 一起生成。L 的动作是 `formalize`/`check_formal`/`record`：`formalize` 落源码并跑检查器、不写 `experiments`，`record` 才写 `method="formal"` 的 `experiments` 行；L 只能派 C（`L→C`）。V 不在 B→L 下游；要 V 签由 B、E 或 F 另派（B→V 是合法边）。

若把 `M→D→F→A→B→V` 拉成长链：D depth 1、F 2、A 3、B 4、V 5，均在 `max_chain_depth=6` 内（跳数 1..6 即链上最多 7 个代理）。M 直接派 F 会吃 `forbidden_edge`（M 的出边没有 F）；M 直接派 L 同理；V 是审稿人、`reviewer_roles={V}` 在超深时也不吃链长闸。`D1`、`F1`、`V1` 是 `roster_name`；`t-000002` 等是各自那一次调用的 `task_id`；F1 的 `instance_code` 是其 `add` 行的 `first_task_id`（`t-000003`），若 F1 之后被 `reuse` 接新活，`instance_code` 不变。`resolve_chain("M->D1->F1->V1")` 校验每一跳的直接父子关系与在册状态，不按名字猜。

## 8. 容易误读的地方

名册不是任务队列，`tasks` 行也不是名册项：前者是"这个人是谁"，后者是"这一趟干了什么"；一个名字可以有多条 `bind`，一个 `task_id` 只能属于一个名字。`called_by` 是召唤者、`parent_task_id` 是父调用的号；`depth` 是台账跳数，M 的直接子是 1。

`roster_name`、`task_id`、`instance_code` 三个别混：名字是展示与寻址；`task_id` 是这一次调用；`instance_code` 是名册项出生号、归属判定只认它。名册里"没写过"（`unwritten`）不等于"不在册"；`name_of` 要 `tasks` 行才问得到；`roster_repair` 补名是收口兜底，不等于原来那次登记成功，被闸拒的号永无名。派活闸拒只落 `dispatch_refused` 流水（没有 `task_id` 键）；`roster_add` 的拒绝流水在 `refusals/<owner>.jsonl`，两处别混。`conductor.summon_many` 的 8 项上限只在工具 schema；循环形状没有 8 的上限，扇出看 `policy`（M 100，默认 25）与总量（5000）。`summon` 形状没有 `instance`；要同角色多实例并发用 `summon_many`。`patrol`/`patrol_verdict` 不派活：`patrol` 只读，`patrol_verdict` 的 guide 沿 `conductor.guide` 的秘书链下发、不改名册；轮查唤醒不算监控回合，监控回合里 M 仍可补派，但不得开新研究方向。

销号是身份退场：名字永久不复用，`reuse` 指向它吃 `member_retired`，`wake_on_lifeline` 不叫醒已销号行；`resume_dispatched` 只对已终态、未销号的行同号续跑（`status` 翻回 `running`、新 `started_at`、旧段进 `runs[]`），不改名册、不新建行。同族的"认领"是另一条线（`manuscripts.adopt_claim`，同族 B/E/F 接责任面；不认领导致 `claim_not_yours`/`row_not_yours`）。M 没有 `conductor.roster` 工具，读名册名靠 `patrol`/`review_child`、`summon` 回执与拒信里的 `direct_children_text`。
