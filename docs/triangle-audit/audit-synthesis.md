# 多 lane 审计处置汇总（2026-12-23 02:50）

四 lane 审计报告（只读、临时探针在 temp/pptrework/）：
- `audit-lane1-prompt.md`：提示词↔实现对齐、旧口径残留、覆盖缺口
- `audit-lane2-ownership.md`：责任面/rowscope/权限边界/旧路
- `audit-lane3-dispatch.md`：dispatch/放弃/repair 与旧路（57KB，含逐条证据）
- `audit-lane4-repair.md`：exhaust/load_bearing/FC-27/读数（repair 撤回后更新）

## 一、审计发现并已直接修的小问题（有决定性证据 + 测试）

1. **R0 阻断回归（lane2 急报）**：`tools/table_tools._rows` 的 `_RS.owned(table)` 分支被我前批补丁误缩进到 `if table=="tasks": return` 之后 ⇒ `table.list/count/search` 对 experiments/documents 不再收窄（E-2 能读 E-1 的行）。修：缩进退回函数体 4 空格。证据：`tests/test_k11_row_ownership.py::test_b_e2_cannot_see_e1_experiment_row` 由 FAIL→PASS；`test_k11_row_ownership.py` 7 passed；新 E 探针 list/count/search/get/verify 全正确。
2. **D1 责任面漏给自动撤销（lane2）**：`run_experiment._void_superseded_rows` 仍只走 `same_writer`，E adopt 后改脚本重跑不会撤老行（`unclear` 而非 `voided`）。修：`same_writer` 接 `store` 并复用 `_claim_responsible`；`_void_superseded_rows` 透传 `store`。判据：新测试 `test_old_instance...` 内断言 adopt 后 `_void_superseded_rows` → 1 voided/0 unclear；不传 store → 0/1（反真空）。
3. **D2 责任面可改归属格（lane2，越权过户）**：E adopt 后用 `table.update(patch={"owner_instance_code":<自己>})` 可把归属改成自己（`forged_owner_fields` 允许写成自己身份；随后释放 claim 仍永久可见可改）。修：`_responsibility_reown_refusal` helper：责任面-only（当前 owner code≠caller code 且靠 claim 放行）时禁改 `owner_instance_code/owner_task/owner_instance`，kind=`row_owner_readonly`；同时把这段移出 `table_update`（保持该函数 ≤200 行，repo_survey 96→95）。判据：新测试断言 reown 被拒 `row_owner_readonly`，普通 void 仍成功。
4. **T1 孤儿 plan 测试空洞（lane1/lane2）**：原夹具没写 `instance_code`，走 unknown 放行。修：测试补 `instance_code=旧实例码` + 原主 running 负控（`plan_not_yours`）；孤儿机制本身真实（lane2 探针证实）。
5. **S-1 提示词仍写「四档」（lane1/lane3）**：渲染后的 D/F/M prompt、`agent_prompts.py`、`agent_loop.py`、D 手册标题/①-④ 仍教四档；M 同时出现四档/五档。修：D/F/M specs、D 手册、agent_prompts、agent_loop 全部改五档并补 `no_longer_needed` 语义；B 手册补第五档 + 老稿接手；E spec 补 adopt→责任面→no_longer_needed/why 必填/不猜工具名。
6. **提示词行数基线（lane1）**：b.py 806→**800**、m.py 820→**800**（不抬基线）：b 新增段移到 `b_sign_policy.ABANDON_ADOPT_POLICY`（用既有 import 行导入）；m 新段压缩并由长行承载，`python splitlines()` 复算均 800；`test_prompt_difficulty_is_not_prejudged` 通过。
7. **M「全量 pending」表述与实现不符（lane1）**：`board_open_count` 只数台账真板项、不含合成 pending_attack_*/pending_search_*（search items 上限 20）；原教法说「就是全部」。修：specs/m + M skill 改为准确口径（count 只数板项；另读合成 count；fs/tasks 交叉核）。
8. **B/F 未接手拒绝码写错（lane1）**：原教法说 B/F 老稿直接写会 `row_not_yours`；实测是 `claim_not_yours`（E 的 experiments 行才是 row_not_yours）。修：specs/b（b_sign_policy 常量）/ M spec / M skill / B 手册改准确。
9. **F plan「不再需要」basis 门槛口径（lane1）**：gate 不要求 basis、原教法建议写清；改教法为「建议给 basis（可选，非硬门槛）」，与实现/测试一致；未改 plan 放弃语义。
10. **D-2/D-3/D-5 局部修复（lane3）**：`_NON_NAMING_KEYS` 补 `question_id/research_question_id/experiments/experiment_ids/obligation_key/statement/experiment/experiment_id/target_exp/stmt_ids/tier_key/batch_id`；移出 `problem_key`（取消绕行口；新增 test_d_problem_key_naming_a_conjecture_is_still_red）；`BARE_ID_RE` 把 `=` 也排除（`stmt_id=000007` 不误中）；`CONJECTURE_PREFIX_RE` 支持 `conj-000007`；回归测试参数补真机出现键。
11. **F2 READING-MAP 过期（lane4，B2 会红）**：跑 `scripts/recompute_map_headline.py --write`（525 py / 416,488 行→文档已追平）；§3 表三行手抄数字更新：secretary_statement_meta 613→619、agent_skills 5074→5144、schema 5080→5086；`test_reading_map*` 12 passed。
12. **F1 golden 过期**：最终提示词改完后重冻 `agent_surface_snapshot.json`（`tool_surface` 未变）；04:xx snapshot/prompt/policy 测试通过。
13. **F4 新测试被 .gitignore:352 忽略**：提交时 `git add -f tests/test_old_instance_adoption_and_no_longer_needed.py`（及新 `test_block_work_item_closes_by_evidence_only.py` 检查是否同样被忽略；两者都需 -f 并在 git ls-files 复核）。

## 二、收尾门真阻断：block 状态义务永远关不掉 —— 已修（重要）

**现场（lane4/lane3 与真机读数）**：close2 在 02:26 后，v_sign_obligations 仍 12 条 open_owed，对应 t-000065/69/104/126/134/189/233/244 等行虽已 `item_state=done,item_close=completed`（由 reconcile 02:35:52 写）但该次 closing 读数仍报 12；更早 close2 时行仍是 `item_state=block`。根因链：
- 优雅停 `stopctl.block_remaining_tasks` 把未完成板项翻 `item_state=block`；
- `ITEM_MOVES` 刻意没有 `block` 出边；角色 `ack` 对 work 项受 `obligation_needs_evidence` 拒、`void_items` 对 expects=work 拒、`wake_blocked` 因 owner=M 在飞 skip；
- `obligations.reconcile` 的 `_close_by_evidence`（重送已干净成立/已放弃、收录已有行等）也走 `_set_item(state=done)`，撞 `back` ⇒ 永远关不掉；
- 02:35:52 close3 首次 closing 的 `v_sign_obligations: open_owed 12` 是 reconcile 写盘**之前**算的读数（读数顺序），下一次 closing 应看到 done。

**修法**（`conductor._set_item`）：只对 `by_evidence=True` 的框架证据收口允许 `block → done`（`move = ITEM_MOVE_FORWARD` 的窄例外）；`item_move("block","done")` 图仍返回 back，角色 ack/void 不放宽。`close_item_by_evidence` docstring 同步说明。
**判据**：`tests/test_block_work_item_closes_by_evidence_only.py`（block work 行：ack 仍 refused；close_item_by_evidence→done/completed/status done/outcome ok；图仍 back）；`test_ack_expired_cannot_self_close.py` 等 7 passed。
**真机验证（close3）**：02:35:52 closing 触发 reconcile 后：block 49→**3**，done 730→776（46 条按证据收口，含 20 条 v-resubmit）；t-000065 等 12 条现为 `done/completed`；剩余 block 仅 d-handoff+clock 两项；load_bearing 维持 pass；M 继续让 B/V 处理承重概念良定义补写与剩余 v_sign/selfheal。

## 三、已撤掉的高风险自加功能（lane3 高发现）

`repair --supersede-exhaustion`（我 01:50–02:02 自加的兜底维护口）被 lane3 发现 R-1 自取代（--ids 000008 --by 000008 会把有效签行作废）、R-2 documents 引用保护读错字段（claims[].citations 不读）、R-3 归属/引用保护 fail-open、R-4 重复 pair、R-5 TOCTOU、无测试等。因 **E adopt+void no_longer_needed 已真机走通**（close2 E t-000828 02:05:53/56 ok；load_bearing suspect 清），该命令非必需 ⇒ **整体撤回** `exhaustionrelinkrepair.py`/`cli.py` 回 HEAD（328/8203 行，全树无 supersede-exhaustion/evidence_supersession 引用），R 类不再计为当前缺陷。audit-lane3/lane4 报告保留探针证据作为未来若要维护口的加固清单（需用户审批后再做）。

## 四、需用户审批/未改的大问题（有证据，未擅自改）

1. **D-1 裸 6 位猜想号判据仍会误伤（高，lane3）**：按当前树重放真机 4 次误拒，仍有 2 次会拒：`（experiments 表 000001，…` 命中 conjecture 000001；`现行 sha —— 000004 = …` / `['1253','000005']` 命中 000004/5/6。根因是 conjecture/stmt/exp 三表共用 000000 号段，自然语言裸号无法与真猜想想区分；仅修边界治不了。建议口径改为「需 `conj:`/“猜想 N”语境」或「排除已知 stmt/exp 号」；属判据射程变更，待你审批。
2. **D-4 summon_many 双盲区（中，lane3）**：离线 `_dispatch_rows` 只认 shape=summon（11 条 D summon_many 不进 dispatches）；运行时 `_dispatch_policy_reading` 只拆 targets[].brief/params，顶层 notify.body/why 的 `conj:000007` 实测抓不到。需扩检测面（新判据），待审批后做。
3. **S-4 `no_longer_needed` 对任意 kind 只要求非空 basis（信息，lane3/lane1）**：无语义判定/外部证据；实测 theorem+basis "x" 也过。当前按「M/B 按价值判断 + basis 如实写」的口径实现；若要求只限 concept/低价值或加独立审批，需你裁定。
4. **F6 voided 实验行仍被部分 closing 读侧计入（中，lane4）**：`numeric_citation_reading`→`run_evidence_reading`、`claims_supported_by_their_evidence`、`load_bearing._has_t3` 未按 `experiment_is_voided` 排除（旧工作区 sylow-3/lp-ball-12/lp-ball-4 有真实存量；triangle 论文不引 exp，不受影响）。修需改 FC-27 `closing.py` 的读侧，建议批准后统一加排除并跑全量（影响历史读数）。
5. **F5 低（读数文案假话，不拦门）**：suspect_self_signed_retired 的 info 总建议 `repair_exhaustion_self_endorsement.py` 清 signed_by，即使 `e_signature.signed_by=""`、repair_cell=0；triangle 000004/6 已如此。可改中性文案；未改（仅读数文字）。
6. **F7 低（docstring/注释残留）**：closing.py 11478-11583 的「四档/四个键」等注释仍写旧数；运行由 `ABANDON_KINDS` 动态生成 5 键正确；未改（不影响模型面/读数）。
7. **F8 低（审计链口径）**：E 用 `replaced_by_experiment_id` 时 schema 无该列，只在 voided_code_to/void_reason 留人话；无结构化 replaced_by 字段。可选在 `observations.evidence_supersession` 留链；未加（需 schema/读侧约定）。
8. **F3 FC-27 发布闸**：`python scripts/noai_gate.py --git --since HEAD~1` → requires_human / 2 reviewers；命中 15 个受保护文件（agent_loop, conductor, schema, secretary_statement_meta, specs/{b,d,e,f,m}, tools/{conductor_tools,manuscript_tools,table_tools,verify_tools}）；用户已明确允许必要时动禁改区，但**仍须 2 名 reviewer 人审**；B2 绿不能替代。交付报告必须披露。

## 五、测试/提交状态

- 新增测试：`tests/test_old_instance_adoption_and_no_longer_needed.py`（3，含 D1/D2/T1 扩展）、`tests/test_block_work_item_closes_by_evidence_only.py`（1）、`test_d_gives...` +2（problem_key 红、D-2 键）；更新 test_e_voids/test_e_side/test_abandon_four_tiers（六档/五档/5 档）。
- B2：run18 因 reading-map 红中止；修复 F2/repo_survey 后重起 **run19 expected 16583**（日志 `temp/pptrework/b2_run19.log`）；等待结果。
- 真机 close3（sid=triangle-close3，02:34:57 起）：B t-000834/ V t-000835/838 在补承重概念良定义并送签；M 等回执；仍未 final。
- 收工后待办：替换 demo/orientation-7（仅正常收工后）、更新 README/demo 文档、push GitHub；交付报告 + 本报告。

---

## 六、收尾最终结果（2026-12-23 04:00:51，补充）

- close3（02:34:57–03:09:34）第一次 closing 触发 reconcile 后 block 49→3、done 730→776（+46）；但 M 在 03:09 以「交差：无事可做且没有任何计时器」提前 final（exit 0，**非正常收工**，当时 B/D 仍在飞、v_sign 尚有 2+2）。已记录为编排/交差教训，不当作通过。
- close4（03:13:23–03:37:36）按用户 stop 优雅停；期间 M 把 t-000719/t-000784 按 `[不再需要] withdrawn=stmt:000001,stmt:000006,stmt:000007` 三档证据 void 成功（done/expired），但旧 closing 仍把签而无行读成 hard blocker（2+2 只降到 2）。lead 因此修 `closing.py`：`_work_void_withdrawn_abandonment` 读取 M 的 work-void 留痕，只有 withdrawn= 指向确实 abandoned 且可解析标记的命题时，才把该 expired 项归入既有 `voided_after_sign`（delivery_risk，非 hard；若签早于放弃仍归 hard `sign_after_abandon`）；新回归测试通过，真机 03:35 只读探针 open_owed=0、sign_without_row=0、voided_after_sign=2、gate=pass。
- close5（03:37:52–04:00:56，exit 0，**正常收工**）：`conductor.closing(goal_met=True)` 04:00:04 → `can_close=true`、`closable=true`、`failed=[]`、`unknowns=[]`、`blocker_count=0`、`m_says_done=true`、八格 7 pass + 1 na（load_bearing not_applicable）、retire 干净、programs 停止。**`machine_pass=false`** 只因 `load_bearing=na`（machine_pass 是八格轴，na 不进分母；不是 fail）；目标里「machine_pass=true」的表述与代码口径不符，未伪造 theorem 断言。M final 04:00:51。
- close5 收尾动作：B（t-000879）把 46 条 selfheal:concept-proof 分诊：20 早已 abandoned、17 本趟按 no_longer_needed 放弃、9 保留且 bits.reviewed=true（V 成立）；M 用 ack completed 收 46 条 work 项（void_items 对 parent=t-000001 判 not_authorized）；3 条 tier 用 `[不再需要] withdrawn=stmt:000062,000063,000069` void；t-000675 d-handoff ack completed；5 个静默子代理全部 retire。最终 tasks 880：done 876 / block 3 / cancelled 1，pending 0、running 0；statements 71（active 30 / abandoned 41）；experiments 10（active 7 / voided 3）；statements_unsigned=0；v_sign open_owed=0/sign_without_row=0/voided_after_sign=2。
- 残余（如实）：3 条 block（t-000294 d-handoff@000007；t-000349/t-000350 旧 clock 通知）工具路全拒（ack state_error / void not_authorized / wake in_flight），留人处置；`pending_attack_count=5`（合成项）；targeted_only=7；`ACCEPTANCE.md` 是 00:2x 历史快照（旧 statements_unsigned 4 等），最终以 closing 实时读数为准；**MAPPING 的 stmt:000002 (def:oriented) 与 stmt:000053 (def:regular) 是 abandoned 无签概念**，论文/MAPPING 未改（若要签过的 ledger 定义需下一趟新开 active 命题+V 签）；2 条 delivery_risk（t-000719/t-000784 签后原命题被放弃，F 稿 000006/000007 不收录）。
- FC-27：15 个受保护文件被本批改动；noai gate requires_human/2 reviewers；B2 绿不替代人审。
- 最终测试数 16584；B2 run20 结果见最终报告/提交信息（run dir `agentflow/temp/b2/runs/b2-20261223-040810`）。
