# SYSTEM-CAPABILITIES —— 系统机制总览：当前代码里实际有什么（2026-12-24）

本文按机制域盘点 `src/agentflow/` 里真实存在并在运转的东西：每节讲它解决什么、靠哪些模块/函数/字段/文件运转、谁从哪个入口碰到、边界与缺口，并给可继续读的专题。它是机制底图；系统定位见 [SYSTEM-INTRO.md](SYSTEM-INTRO.md)，读代码见 [READING-MAP.md](READING-MAP.md)。

读数按 2026-12-24 现算：`PROMPT_VERSION="p411"`；11 个角色（A–H、V、L 加 `CONDUCTOR_ROLE="M"`）；68 个动作、32 条边；16 张在用表；8 格收工门；40 条 Web 路由；完整装配工具 Lean 开 129/关 126 件；Lean 缺省关。数字随代码变化，复算见文末。

## 1. 多智能体运行时：模型决定下一步，代码守边界

**解决什么。** 一条由模型驱动、被代码守边的角色循环，把研究意图变成可审计的多角色工作。

**怎么转。** `startup.speak`/`run_role` 认领 M 的 `tasks` 顶趟行跑 `AgentLoop.run`：`_prompt`→`LlmSeam.ask_step`→模型回 `SHAPES`（`tool/summon/summon_many/message/handoff/note/ask_user/final/retire/roster/interrupt`）→`stepdispatch`：`tool`→`ToolRegistry.call`，`summon`→`Conductor.summon`，`ask_user`→写 `sessions/<sid>.jsonl` 停 `waiting_for_user`，`final`→`notify_reading`；拒绝（`role_denied`/`forbidden_edge`/`invalid_params`）原样回模型。每步 `agent_step`，整趟 `runs/<role>-<ts>-<seq>.json`。子代理不另起进程：`host.wired_conductor` 的 `LocalBackend` 在同进程线程跑（`summon_preemptible`/`scheduler.start_waves`，`contextvars` 继承身份），`SubagentBackend` 显式 `NotWiredError`。`autonomy.run_autonomous` 多轮（`run-agent --rounds`），检查点 `runs/autonomy-<role>.json`。自保：`bad_json_limit`/`bad_args_limit`/`no_progress_limit`（`max_steps` 只报账）、`reconnect.BackoffGate`（5/60/300s）、`contextbudget`（剪 8000→head3000+tail1000、spill 64000、压缩 200000 留 8 条）、`tool_timeout` 协作截止；`--resume` 四档受控拒。

**谁/边界。** 用户 `start --task`/`run run-agent`/`--resume`；模型只看提示词、工具与形状；同任务不保证同路径；压缩不保真。

**深读。** [ARCHITECTURE.md](ARCHITECTURE.md)、[SYSTEM-INTRO.md](SYSTEM-INTRO.md)。

## 2. 角色权限、名册与派发

**解决什么。** 权限、边与派发有唯一声明；每趟有身份、有账、可销号。

**怎么转。** `specs/<角色>.py` 的 `ACTIONS`/`SPEC`→`specs.action_table()` 68 动作→`capabilities` 派生 `ALLOWED_EDGES`(32)、`WRITE_SETS`、`NON_SUMMONABLE={M}`；`assert_capabilities()` 守一致。可达：M→A/B/C/D/E/G/H；D→F/C/E/B/A；F→V/D/C/E/A；B→V/H/D/C/L；E→B/V/D；G→D/C/H；H→A/E；L→C；A→B。`leanscope` 判 L 存在（Lean 关时不可见、`formal.*` 不装）。`WRITE_SETS` 只喂并发分波；真拦越权：边表、`ToolRegistry.for_role`、`store.direct_write_refusal`（`statements`/`dependencies`）、`rowscope`/`manuscriptown`。`Conductor.summon`/`summon_many`：`summon_begin` 核角色/动作/边/`Policy`（链深 6、直接子代理 25、单趟 5000、并发/墙钟/预算可配）→落 `tasks` 行，`summon_run` 调 handler 落终态；`scheduler.waves_of` 按写集分波，`max_concurrency` 信号量。`instance_code` 绝对编码、`roster_name` 仅展示；名册 `out/roster/<owner>.jsonl`/`-index.jsonl`/`-retired.jsonl`，退役名不复用；写权占用 `runs/manuscript-claims.json`。D-1（D 点名猜想带语境）、D-4（`summon_many` 按 target 拆行）；p411 鼓励按写集多开。

**谁/边界。** M 用 `conductor.*`；用户 `run-agent`/`/api/roster`。M 不可召唤、写集空；F/V/L 不在 M 出边上；上限硬；未接线落 `refused/not_wired`。

**深读。** [ROSTER-AND-DISPATCH.md](ROSTER-AND-DISPATCH.md)、[ROLE-SPECS.md](ROLE-SPECS.md)、[ROLE-M.md](ROLE-M.md)。

## 3. 任务板项、义务与通信交接

**解决什么。** 代理行与板项行混装 `tasks`；义务把"看过"与"办完"分开；通信让每句话有落点、交接不是口头转述。

**怎么转。** `boardrows.tasks_row_reading`/`row_is_open`：`kind` 空=代理行（`status` 6 态）；非空=板项（`notice/message/report/delegation`），`status` 恒 `pending`，真状态在 `item_state`（`queued/claimed/seen/done/block`）与 `item_close`（`acked/completed/expired`），`expects` 分 `ack/work`。`open_item`/`claim_item`/`close_item`/`close_item_by_evidence`/`ack_items`/`void_items`/`_set_item` 写格；`block` 无角色出边，只由框架凭证据或 ack 收。义务 `obligations` 幂等键 `v-resubmit@`/`h-resubmit@`/`b-register@`/`d-handoff@`/`tier@`/`fix-defect@`/`fix-reopen@`/`e-resubmit@`/`v-review@`；`ensure_*/settle_*/sweep_*/reconcile_*` 凭事实收（干净「成立」行、`reviewed=true`），不是 ack；`_fix_target_live` 失效即 `skipped`；`pendingheal`/`staleboard`/`autoretire`/`stopsurvey`。通信：`message` 走私聊/角色通道（边+名册；`to=ALL` 退场 `broadcast_retired`）；`handoff` 写 `work/handoffs.jsonl`（`Secretary.handoff_add` 同锁发号；`manuscripts.read/list` 查回）并发"编号+摘要"；`note` 写本角色台账。`_deliver_mailbox` 是唯一投递时点（泵时钟/消费唤醒/收返场，合成一条 user 消息）；`seen`/已投递推迟到模型成功回答。`workdemand.monitor_turn_verdict` 按投递是否要干活分执行/监控回合；监控回合只放 `conductor.watch/guide/patrol/patrol_verdict` 与 `note/final`。`escalate` 上交父、`ack` 确认（停止通知自动 ack）；`manuscripthandover` 管写权责任链与 `adopt_claim`。注：`work/handoffs.jsonl` 是手稿正文，`out/clock/handoffs.json` 是 `wait_any` 交差账（`unused`）。

**谁/边界。** M 用 `conductor.board/state/closing/patrol`；用户 `interject`/`answer`/`/api/ack`/`/api/void`。ack≠办完；`block` 不能角色自关；义务读不成 `checked=False`；已投递≠已处理；广播退场；缺秘书 handoff 写路径关闭。

**深读。** [COMMUNICATION-AND-HANDOFF.md](COMMUNICATION-AND-HANDOFF.md)、[ARCHITECTURE.md](ARCHITECTURE.md)。

## 4. 账本、事件与编号

**解决什么。** 多进程共享工作区的原子账本与事件重放；编号互不冒用、继承不跳不撞。

**怎么转。** 16 表（`schema.TABLES`）：`search_requests`/`literature`/`relations`/`research_questions`/`conjectures`/`analysis_reports`/`reprocess_requests`（休眠，`NOT_ENABLED_TABLES`）/`experiments`/`attack_plans`/`documents`/`dependencies`/`statements`/`review_findings`/`tasks`/`usage_ledger`/`lit_candidates`；`eval_results` 退役。落点 `data/<表>.json`、`data/counters.json`、`data/events.jsonl`。`Store.tx()` 按 `LOCK_ORDER` 取表锁，`upsert`/`delete`/`alloc_id`/`raise_counter_to` 校验后提交：先事件、后原子写快照（临时文件+`os.replace`，6s 重试预算），失败整笔回滚。事件整行 upsert/delete 加 `seq/ts/batch/op`，批末 `op=commit`；`read_events` 标 `corrupt`，`rebuild` 只重放有 commit 的批次，`inherit_baseline` 是锚点。`direct_write_refusal` 挡直写 `statements`/`dependencies`；表外 `ARTIFACTS.jsonl`、`sessions/<sid>.jsonl`、`runs/*.json`。`verify.verify_all` 14 组 `_check_N`；`wellformed.check_workspace` 三态。编号：七族稿（`manuscriptfamily.FAMILIES`，`manuscripts/<F|B|E|A|C|D>/`），`manuscriptids.next_manuscript_id` 每族一计数器、六位、占盘查重、用尽 `ManuscriptIdError`；稿号与命题/实验号解耦（稿头记对应）。`proof_no` 退场：签不写不读，号只在台账（`statements.proof_no`/`proofs[]`/`manuscript_id`）。`programpaths`：`code/exp/exp-<6>.py`+`out/exp-logs/exp-<6>.log`（取实验号）、`code/formal/formal-<6>.lean`（`__p<n>`）与 `out/formal-logs/...steps.jsonl`（`formal` 号段）。实体号 `Tx.alloc_id`；继承重领、保留源号与碰撞审计见 §9。

**谁/边界。** 所有角色经 `Tx`；用户 `inspect verify/stats/artifacts`、`rebuild`、Web `/evidence`。手改只有 `verify`/`wellformed` 发现；`rebuild` counters 回"日志号+1"；读侧默认无锁；手稿号锁进程内 `RLock`；旧四位号可读。

**深读。** [PART-LEDGER-AND-STORE.md](PART-LEDGER-AND-STORE.md)、[LEDGER-MECHANICS.md](LEDGER-MECHANICS.md)、[MANUSCRIPT-NUMBERING.md](MANUSCRIPT-NUMBERING.md)。

## 5. 提示词、教法、缓存、模型、成本与工具面

**解决什么。** 提示词/教法可版本化、可缓存；每次模型调用可审、可记账、受预算闸；模型可见工具面按角色裁、按参数校验、按副作用分轴。

**提示词与调用。** `agent_prompts.system_prompt(role)` 按 `SECTION_ORDERS` 拼：身份/边界/政策来自 `specs` 与 `agent_skills`，动作/工具/伙伴/落点/失败词表由 `specs`/`registry`/`ALLOWED_EDGES`/`schema`/`judge` 现算。`PROMPT_VERSION="p411"`；抬版按 [TEACHING-VERSION-BUMP.md](TEACHING-VERSION-BUMP.md) 同步。`promptstability` 把易变事实移出 system 到 user，`step_stability` 守前缀逐字节稳定。缓存 `cachectl` 管两档（Lean 开/关）落地/新鲜/覆盖、`plan`/`warm`；`warm_prompt_cache.py` 真调花钱，入口 `inspect cache`/`/api/cache*`。`modelgw` 唯一读 key（`AGENTFLOW_MODEL_API_KEY/_BASE_URL/_NAME`；缺省 `https://api.deepseek.com/v1`/`deepseek-flash`；超时/重试/推理档/温度可配；环境变量>设置>默认）。`LlmSeam.ask/ask_json/ask_step` 唯一缝落 `SeamCall`；`TokenMeter.charge/charge_once` 唯一写 `usage_ledger`。预算 `budget.json`（`total_usd` 只增、`added` 历史）现读、可追加；`start` 缺省 topic 1.0/project 0.5 美元，role/research 不限；`--wall-clock-sec` 不给不设限。

**工具面。** `tools/__init__.py::_MODULES` 登记 18 个模块；`build_registry(store=…, workspace_root=…, roles=…, graph=…, conductor=…)` 返回 `RegistryBuild`（`loaded/skipped/lean_off/ok`），Lean 关跳 `formal_tools`。`ToolSpec` 声明参数 schema、`side_effect`、`external`、`roles`；`for_role` 结构裁面；`call` 核角色/参数（`role_denied`/`param_error`/`unknown_tool`/`tool_error`）。只读 `C/H/V` 写口只来自 `READONLY_CALL_EXCEPTIONS`（4+4+1=9），`UNIVERSAL_TOOLS` 10 件；`fs_observation` 读后写闸；`cache_tools` 唯一未装配。

**谁/边界。** 用户配 key/settings、`--model`、`doctor`；`inspect cache/budget/tools`（Lean 开 A54 B40 C42 D58 E42 F49 G55 H46 V30 L32 M41）。缓存靠前缀逐字节相同，提示词一改即失效；`cache.warm` 花钱；`api_key` 只写不读；预算是安全阀不是计费；只读角色的写口只来自登记例外。

**深读。** [TEACHING-VERSION-BUMP.md](TEACHING-VERSION-BUMP.md)、[KNOWN-UNWIRED.md](KNOWN-UNWIRED.md)。

## 6. 证据、等级、V 签、H 审与秘书

**解决什么。** "结论多硬"由可观察证据现算，不由作者自报；签发是独立审核加连续计数，不是一次聊天结论。

**怎么转。** `evidencebits` 五位 `numeric/proof/reviewed/formal/audited`（`pending/na/failed/verified`）。`derive_grade`：`concept`→`not_applicable`；合规证伪签/证伪类作废→`错误`；非证伪作废→清回 `conjecture`；`theorem`=`proof`∧(`formal` verified ∨ `numeric` verified∧穷举证书)；`pre_theorem`=`proof`∧`reviewed`；仅 `numeric` verified→`strong_conjecture`；否则 `conjecture`。引文五态 `verbatim/semantic/mismatch/unchecked/no_evidence`（`quoteverify` 逐字、H `judge_quote_semantics` 语义）。V 两态（`成立`/`有毛病`），轴由 `secretary_judge` 给；`sign_counting` 按 (稿路径,正文sha) 跨送审累计：clean +1、fault 归零打回、读不成不算；F/B 需 3 连（`SIGN_STREAK_NEED` 可 1/2/3），E 穷举 1 次；达标 `vsigns.issue`/`land` 落 `out/vsigns/<artifact_sha>.json` 与 `verifications/<命题号>.jsonl`；签后改稿 `sign_then_fault`，合规 fault 走 `withdraw_sign_for_fault`+修复义务；H：`gates.py` 的 G1–G15（自含、引用解析、台账对账、禁词、可复跑、版本冻结、自己的错入册等十五道），`texaudit.scan_tex` 机械扫描；发现落 `review_findings`（`error/warning/info`；`open/fixed/wontfix/disputed/superseded`）；`verify_fixes` 在状态不变时也写 `review_verdict` 轴。秘书是每智能体自带的 `Secretary`（不占角色/不给工具，mixin 组装，台账 `out/secretary/<role>.jsonl`），做格式、委派、闭环与判断，fail-open 留痕；命题只有 B 经 `secretary_statement.record_statement` 可写。

**谁/边界。** V `verify.verify_proof/list_verifications/read_proof`；B/E/F 送审；H `review.*/verify_fixes/review_report`；用户 `/evidence`、`inspect evidence/verify`；`load_bearing` 格看承重结论是否到 T3 或降档。自签/无载体签/读不成签不算；`proof_no` 非身份；G1–G15 是稿件判据不判数学；秘书只判不写领域表。

**深读。** [PART-EVIDENCE-AND-SIGNS.md](PART-EVIDENCE-AND-SIGNS.md)、[TWO-AXES-GRADE-AND-KIND.md](TWO-AXES-GRADE-AND-KIND.md)。

## 7. 论文：成文、MAPPING 与编译

**解决什么。** 把已签、有出处的结论做成可读论文包，正文每个定理能回查台账；未签/无定义来源/元话语不进正文。

**怎么转。** G：`doc.build_document` 写 `documents` 行并渲染 markdown（`survey/paper/note`，`claims` 带 citations）；`compose_claim`/`claimanatomy` 判断言形状；`revise` 按 `fixed_findings`/`new_claims` 改稿记 `review_rounds`。`doc.write_mapping`→`papermapping.write_mapping` 写 `out/package/MAPPING.json`、`MAPPING.md`、`mapping-appendix.tex`：行含 `kind/label/env_no/ledger_id/proof_no/file/evidence_kind/evidence_path/evidence_sha256/v_signature`；顶层 `lean_enabled`；`mapping_reading` 按该档核 md；`mapping_paper_mismatch` 查附录与 json。写前门 `paper_quality_problems`：定义先于定理环境；完整论文形态每个引理被 `\ref`、label 唯一；同 proof 两步相似度 ≥0.72（≥120 字）算重复；禁元话语。`definitioncoverage`：被 MAPPING 承载的定义须来自 active 概念（`DefinitionCoverageError`），缺定义 G 召 D 生产；台账号只进 MAPPING/附录。`doc.paper_compile`→`compile_paper` 编 `main.tex`→`main.pdf`、`read_receipt`/`receipt_matches_tex`；`ACCEPTANCE-TARGETS.json` 是验收行；`researchbase` 限定可依赖成果池。

**谁/边界。** G 用 `doc.*`；H 审稿写 `review_verdict`；M 按"研究落定才派 G"；用户开 `out/package/`。编译器只编译不生成内容；MAPPING.md 手改 `md_drifted`；旧包缺 `lean_enabled` 两占位都收；最硬 `theorem` 需形式化/穷举；`build_document` 指 `main.tex` 会拒覆盖。

**深读。** [PAPER-WRITING-PLAYBOOK.md](PAPER-WRITING-PLAYBOOK.md)、[CHAIN-PAPER-AND-REVIEW.md](CHAIN-PAPER-AND-REVIEW.md)。

## 8. 实验、穷举、Lean 与证明攻坚

**解决什么。** 证据的三条生产通道：E 数值/穷举、L 的 Lean、F 多轮攻坚；可回验、可作废、留替换链。

**怎么转。** E：`run_experiment`/`run_script_experiment`（`claim/claim_key/script_path/method∈numeric|symbolic|exhaustive_search/...`）登记 `experiments`（`code_path/code_hash/result/exit_code/artifact_paths/observations/owner_*`）；`evidence_for` 三态；穷举证书与 Lean 同级可抬 `theorem`，普通数值到 `strong_conjecture`；`void_experiment` 五格 + 带 `replaced_by_experiment_id` 时同事务 `observations.evidence_supersession`（`replaced_by_experiment_id/at/by/reason_code/why`），`verify.list_experiments` 回投。F：`create_plan`（`problem/problem_key` + 四键预算 `max_rounds/max_parallel_subgoals/max_persist_attempts/max_depth`）；`step(product=…)` 的 `proof`（`steps` 带 `cites` 或 `assumption`）或 `reduction`（`new_subgoals` 带 `goal/testable`）经 `attackround` 校验后落 `manuscripts/F/f-proof-<稿号>.md` 并渲染 `## 依赖`；拿到 V 签才进终态；`abandon_plan` 三档。L：`formalize` 写 `code/formal/formal-<6>.lean`（多路径 `__p<n>`）真跑，三态 `verified/failed/unknown`，`out/formal-logs/...steps.jsonl`；`check_formal` 只查；`record` 落 `experiments`（`method="formal"`）、**不动 `statements`**。Lean 关时 L 不可见、`formal.*` 不装；`formalgw/leantoolchain` 管探测自检。

**谁/边界。** D 派 E/F，B 派 L；M 看 `experiments`/`attack_plans`/`out/experiments`/`code/formal`；用户 `/evidence`、`inspect verify`。`method=formal` 与 `formal` 位不同；checker 不可用/超时是 `unknown`；E 穷举须 V 签过；F 未签不改"已解决"；`reprocess_requests` 休眠。

**深读。** [ROLE-E.md](ROLE-E.md)、[ROLE-L.md](ROLE-L.md)、[FORMAL-TOOLCHAIN.md](FORMAL-TOOLCHAIN.md)。

## 9. 自修复、优化与继承

**解决什么。** 存量病态能清、续跑活能接回、旧工作区好证据能继承而不带坏账。

**怎么转。** `selfheal.sweep(auto=True)` 在 M 顶趟开局（`--no-selfheal` 关）：S1 死父项转交最近活祖先；S2 终态写权占用转同族活实例；S3 fault 补开 `fix-defect@`；S4 空载体 pending 签回填；S5 未签概念开 `selfheal:concept-proof@<stmt>`（`selfheal_concept.sweep_concept_proofs`）；S6 `open_polish_read._reconcile_optimizing_on_startup`：承接 B 在册→开 `b-optimize-resume@…` 叫醒，否则 polish token 复位 `unoptimized`；每类 `checked/why/snapshot/readback`、幂等、fail-closed。优化：`closing._optimization_auto_required`/`statements_optimization_candidates` 定欠优化；自动二阶段只补无真签稿，点名只看未优化态；`open_polish_copy` 从已签源稿复制 B 号副本（源只读、副本清签行）。继承：`init --inherit-from <源> [--preserve-ids] [--dry-run]`→`inherit_workspace`；`inherit_guard`（空目标/同源一次/同版）；`inherit_closure`（statements/literature/relations/experiments/dependencies 的引用闭包）；`inherit_filter`（只带真 V 签，refuted/猜想/假签各有拒因，读数 `triage`）；`inherit_renumber`（逐族领号改引用）；`inherit_land`（先表后文件）；`inherit_assets` 等处理资产/实验/证明路径/签凭据；`data/inherit-ledger.json` 记映射；`inherit_preserve` 源号保护与碰撞审计；继承后优化状态复位。

**谁/边界。** M 读自愈开场事实；用户 `init --inherit-from`、`run repair` 的存量修复（`claimledgerrepair`/`proofhistoryrepair`/`tiernotapplicablerepair` 等，缺省干跑）。`--preserve-ids` 仅限空目标、单源、首次；继承无签发权；旧 documents/tasks 不带；S6 名册读不出 `checked=False`。

**深读。** [CHAIN-OPTIMIZE.md](CHAIN-OPTIMIZE.md)、[CHAIN-STOP-RESUME-INHERIT.md](CHAIN-STOP-RESUME-INHERIT.md)。

## 10. 停止、续跑、取消、作废与退场

**解决什么。** 停不丢账、续不重跑、取消能到已启动处理、"不要了"有合法路径而非删行。

**怎么转。** `stopctl`：`.agentflow-stop` 开关（JSON：谁/何时/为何/强制/范围）；`request_stop_detail`/`stop_scopes`/`consume_stop`/`clear_stop`；优雅停落 `block` 残项、通知子代理待 ack；`force_stop`→`kill_registered`/`kill_tree`。取消：`cancellation` 四纪律 + token（`LocalBackend.call` 放 ContextVar，handler `raise_if_cancelled()` 协作退出）；`Conductor.cancel`/`cancel_subtree`/`release_cancel`。`stop_reasons` 映退出码：0 `final`；1 失败/收工判不过；2 unknown/检查点/没查成；3 `waiting_for_user`；4 预算/叫停/强停/父叫停；5 `no_progress_limit`/`escalated`/`final_refused`。`--resume` 按检查点；`interrupt` 定向打断 F。退场：`retire_ready`/`retire_state_of`/`retire_integrity` + `autoretire`；退役名进 `out/roster/<owner>-retired.jsonl` 不复用；`void_items`（板项，须理由）与 `/api/void`；`agent_e.void_experiment`（`voided_by` 五格 + `evidence_supersession`）；命题放弃 `statementabandon` 五档（`math_error/difficulty/counterexample/space_too_large/no_longer_needed`）写 `abandoned@<ISO>@<理由>`；`no_longer_needed` 过 `abandonnecessity.judge_abandon_necessity`，有 V 签证明不得放弃（`abandon_signed_proof_present`），被 MAPPING/path_order/正文引用不得放弃（`abandon_while_mapped`）；证伪 `agent_b.refute_by_sign`→`refutation` 转 `refuted`/「错误」。

**谁/边界。** 用户 `stop`/`--resume`/`/api/stop`/`/api/void`；M `conductor.stop/retire/void_items/interrupt`；`inspect status-report`。作废不是删除；`block` 不能角色自关；有签证明不能按"不再需要"消失；签后放弃只进 `delivery_risk`；强制停只杀登记进程。

**深读。** [VOID-AND-RETIRE.md](VOID-AND-RETIRE.md)、[CHAIN-FAULT-REPAIR.md](CHAIN-FAULT-REPAIR.md)。

## 11. 监视、巡检与健康

**解决什么。** 长跑的轮查、到点叫醒、返场与异常盘点；用户随时能跑健康读数。

**怎么转。** 时钟：`clock.timer_start/alarm_start/periodic_start/periodic_stop/timer_cancel/timer_purpose/wait_any`（`clock_tools.py` 11 件），状态 `out/clock/`，到点 `clockfire.fire_due` 落 `tasks` notice 并置唤醒；`wait_any` 账在 `out/clock/waits.json`，零计时器拒 `no_timers_to_wait`；`clockpatrol` 做周期轮查文案。M 巡检：`conductor.patrol`（活跃子代理+板面）、`conductor.patrol_verdict`（`pass`/`guide`）；`patrol.interval_min` 20/30/50 分（缺省 20），监控回合才放行（见 §3）。健康读数：`statusreport`/`statussteps`、`errorstats`（`stats errors`、Web `/errors`）、`errorstate`、`doctor` 四档 `ok/fail/unknown/off`（model_key/lean_enabled/prover/lean_selfcheck/`--selfcheck`）、`verify`、`closing`、`wellformed`。

**谁/边界。** 用户 `inspect status-report`、`stats errors|gates|flow|cost|all`、`doctor [--selfcheck]`、`verify`；Web `/live`、`/errors`、`/machine`。监控回合不能开新方向；巡检查数是读数；`unknown` 不是健康；`off` 不算失败。

**深读。** [MONITORING.md](MONITORING.md)、[CLOCKS-AND-TIMERS.md](CLOCKS-AND-TIMERS.md)。

## 12. CLI、Web 与读投影

**解决什么。** 不用读源码就能起跑/看进度/答问/叫停/查证据/复算收工；读侧从盘上事实现算。

**怎么转。** CLI 四组 30：`incubate`(8)、`inspect`(10)、`run`(10)、`serve`(2)；旧名仍可敲（`--help-legacy`）；`--root` 在命令/组名前；`--mode` 七档；`inspect --json` 统一外层四格（[CLI-CONTRACT.md](CLI-CONTRACT.md)）。Web：40 API（29 GET/11 POST；只读 19/写 12），9 导航页（`/`、`/live`、`/evidence`、`/acceptance`、`/machine`、`/errors`、`/artifacts`、`/budget`、`/help`）+ `/run/:sid`；`ui/` 构建到 `web/static/`，类型由 `web/emit_types` 导出。写面缺省关：回环来源→CSRF→`--allow-writes`（`/api/settings` 另加 `--no-settings-write`）；每次写落 `web-actions.jsonl`。读侧：`webui/state.py` 快照、`readers.py` 读模型、`readscope` 共享读快照、`facecache` 缓存 `/api/package`/`/api/artifacts`、`sse.py` 六 kind（`state/question/answered/checkpoint/stop/heartbeat`）、`_EVENT_FIELDS` 白名单；`ui/` 的 `NAV` 9、`ROUTES` 10，前后端契约由测试对齐。

**谁/边界。** 用户命令行与网页；`--dry-run` 不写；只读档可看全页；`--allow-writes` 才可写；`--port 0` 系统选端口不写 `webui.json`。Web 不存独立状态；`api_key` 只写不读；`demo` 退役（exit 2）；`tests/` 不随仓库交付。

**深读。** [USER-GUIDE-CLI.md](USER-GUIDE-CLI.md)、[USER-GUIDE-WEB.md](USER-GUIDE-WEB.md)。

## 13. 守卫、诊断、测试与发布

**解决什么。** 让产物坏、碰禁改区、种子被当已登记文献三类问题在出事时被指出；让"没弄坏别的/能不能发"变成可复跑、带退出码的判据。

**怎么转。** `wellformed`（`RULES[kind][name]`）对 statements/tasks/experiments/manuscripts/signs/artifacts/sessions/usage_ledger/literature/relations/roster/paperpackage/acceptance/proofs/candidates/layout/naming 给 `ok/malformed/unchecked`，入口 `check_kind`/`check_workspace`/`workspace_reading`（`scripts/check_wellformed.py` 0/1/2）。`sysguard`/`sysresidue` 校验系统自动产物；`eguard.py`（audit hook 拦实验脚本写 `data/`）；`fs_observation` 读后写。FC-27 `scripts/noai_gate.py`：`.noai-paths` 71 条、7 类，命中需 2 reviewer、2 独立审计、3 维度；`.noai-approvals.json` 以内容 sha 钉版本、回执 `.noai-audit-receipts.jsonl`；退出码 0/1/2；`--git` 取已提交（需 `--since`）+未提交+未跟踪；与 `AGENTS.md` 按位对拍。种子：`seedinject.seed_workspace` 只写 `reference/`（不写 `library/`、不写台账）；`RELIABLE-REFERENCES.json` 声明可入库、A 判收；`unregistered_library_files` 查游离。诊断：`verify`/`doctor`/`statusreport`/`errorstats`/`refusalfault` 与只报不拦读数。测试：`tests/` 不随仓库交付，用例数不写死；全量 `scripts/pytest_all.py`（LPT 分片、`plan_sha256`、逐片日志，退出 0/1/2）；`run_each_test_file.py`/`coverage_zero_test.py` 做逐文件分类与零测分档。`tools/release_all.py` 串 8 步（`release-check` 到 `eol`），总判 fail>unknown>pass。`scripts/check_all.py` 串 `three_cells`、`lint`（R001–R012）、`collect`、三个快照与 `doc_numbers` 等；`sign_audit.py`/`usage_ledger_audit.py`/`verify_audit.py` 等为专检。

**谁/边界。** 开发者 `check_wellformed.py`、`noai_gate.py --git`、本地/收口串跑；用户 `inspect verify/doctor/status-report`；`init` 投种子；Web `/errors`、`/machine`。`wellformed` 只报不修；`eguard` 拦不住绕过 Python 的子进程；台账不能自证；空改动集是 unknown；`--skip` 记 unknown；快照要重冻；`release_all` 不是发布本身；`tests/` 缺失记 unknown。

**深读。** [GUARDS.md](GUARDS.md)、[NOAI-GOVERNANCE.md](NOAI-GOVERNANCE.md)。

## 贯穿全系统的五条纪律

1. **三态**：`pass/unknown/na`、`checked`、`ok/malformed/unchecked` 各有词表；`unknown` 绝不折成"没问题"，`na` 不是 pass。收工八格（`contradictions`、`load_bearing`、`delivery`、`user_pending`、`substance`、`acceptance`、`artifact_ledger`、`literature_pending`）与 `can_close`/`machine_pass`/`tri_state_exit_code` 是集中体现。
2. **单一真身 + 声明派生**：权限面出 `specs/`，工具面出 `_MODULES`，写口收在 `store.tx` 与秘书，判据词表只定义一次。
3. **模型决定、代码裁决**：模型选下一步，边/上限/状态机/门由代码判；被拒理由回模型，但不可越过。
4. **事实先落盘**：`tasks`/`sessions`/`events.jsonl`/`ARTIFACTS.jsonl`/`runs/` 是事实，读数现算。
5. **fail-closed 与留痕**：读不成、判不出、写失败记 `checked=False`/`unknown`/`why`；作废、放弃、停、销号都留痕，不删历史。

## 复算入口（在 `agentflow/`，先设 `PYTHONPATH=src`、`PYTHONUTF8=1`）

```powershell
python -m agentflow --help                                 # 四组 30 子命令；--help-legacy 看旧名
python -m agentflow --root data inspect tools              # 工具总数 129/126 与逐角色数
python -m agentflow inspect doctor --selfcheck             # 零花费本机自检
python -m agentflow --root <ws> verify             # 跨表不变量
python -m agentflow --root <ws> closing --sid <sid> --project-dir <ws> --acceptance-sid <sid> --no-index
python -c "from agentflow import schema, capabilities, closing; print(len(schema.TABLES), len(closing.DEFAULT_CHECKS), sum(len(v) for v in capabilities.ALLOWED_EDGES.values()))"
```

以上数字与路径随当前代码而定；发现与本文件不一致时，以命令输出与源码为准，并同步更新本文件。
