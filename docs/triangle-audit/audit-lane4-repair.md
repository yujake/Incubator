# Audit lane 4：exhaust / repair / load_bearing 与 FC-27 保护面（2026-12-23 02:34 +0800）

只读审计；未改任何 tracked 文件。所有探针写在 `D:\Incubator\temp\pptrework\`（`_l4_*.py/json/txt`）。
**审计时树一直在被其他 lane 修改**；本报告的测试读数带时间点，收尾前请重跑一次。

> **02:35 终检更新**：审计期间 `agent_surface_snapshot.json` 已被重冻（02:32:23，1763801 B），
> `test_agent_surface_snapshot.py + test_tool_surface_snapshot.py` **5 passed**（02:35）⇒
> 原先的 F1「golden 落后于 D/F/G/H/M 提示词」**已解决/已排除**，见 §5。
> 当前仍红的是读图文档（F2）：`test_reading_map*` 3 failed（02:35），
> 且 headline 现盘 `416,486 行`（文档 416,231）、**72 个 >800 行已对齐**（02:36 复算）。

**重大状态变化（审计期间）**：`repair --supersede-exhaustion` 已按 lane3 高风险发现整体撤掉——
`exhaustionrelinkrepair.py` 回到 HEAD（328 行）、`cli.py` 回到 HEAD（8203 行），全树已无
`supersede-exhaustion` / `repair_supersede_exhaustion` / `evidence_supersession` 实现。
本报告把该命令的发现列在「§5 已撤掉、不计为当前缺陷」，**不当作当前问题**。

---

## 1. 结论清单（只列当前树仍确认的问题）

| # | 严重性 | 真是缺陷？ | 证据（可复算） | 建议 |
|---|---|---|---|---|
| ~~F1~~ | ~~高~~ → **已排除（已修复）** | 02:30 时是；02:32:23 已重冻 | 02:30 时 `test_agent_surface_snapshot.py` 2 failed：golden（02:02:50，1762550 B）落后于 D/F/G/H/M 五角色 prompt（D 四档→五档、F 措辞、G/H/M `PAPER_PACK` 五档/`no_longer_needed`）。**审计期间已重冻**：`agent_surface_snapshot.json` 02:32:23、1763801 B；02:35 实测 `test_agent_surface_snapshot.py + test_tool_surface_snapshot.py` **5 passed**，实时 diff 五角色为空。 | 无需动作；收尾重跑一次防再漂。 |
| F2 | **高（B2 会红）** | 是 | 读图文档过期，**3 个测试红**（02:29、02:31、02:35 复跑仍红）：`tests/test_reading_map.py::test_the_line_counts_in_the_big_file_table_are_current`、`test_reading_map_counts.py::test_the_headline_counts_equal_the_disk`、`test_reading_map_matches_disk.py::test_h_reading_map_headline_matches_the_source_tree`；`test_cleanup_registry_gaps.py::test_b_every_numbered_row_in_the_reading_map_equals_the_disk` 也红（02:33）。过期行（02:35 读数）：`secretary_statement_meta.py` 613→**619**、`agent_skills.py` 5074→**5144**、`schema.py` 5080→**5086**。headline（02:36 复算）：文档 `525 个 .py、416,231 行；72 个 >800 行`，现盘 `525 个、416,486 行；72 个 >800 行` ⇒ **行数差 255**（>800 行文件数已对齐 72；02:29~02:31 曾为 73/74，树在动）。`tests/test_repo_survey_does_not_get_worse.py` 在 02:30 曾 2 failed（73–74 files >800、96 funcs >200 vs 基线 72/95）；**02:38 重跑仍 2 failed，但只报 `src_functions_gt200_lines` 现在 96 > 基线 95**（`src_files_gt800_lines` 已对齐 72、不再报）。 | 用 `scripts/recompute_map_headline.py --write` 更新开头三格（行数）；改 §3 三行数字（别改判据）；survey：把新增的 >200 行函数拆回软基线，或按 `test_repo_survey_does_not_get_worse.py` 的要求对基线 95→96 写明理由。 |
| F3 | **发布闸（非代码缺陷）** | 是，需人审 | FC-27 gate：`python scripts/noai_gate.py --root . --paths <当前 26 个改动文件>` → **exit 1 / verdict `requires_human` / required_approvals=2**，命中 **13 个受保护文件**：`agent_loop.py, conductor.py, schema.py, secretary_statement_meta.py, specs/{b,d,e,f,m}.py, tools/{conductor_tools,manuscript_tools,table_tools,verify_tools}.py`。13 条在 `.noai-approvals.json` 里**全部 stale**、approvals=0（`--check-approvals` 不通过）。`--check-consistency` 绿（清单 71 条，与 AGENTS.md 一致）；`--check-ledger` 绿。`agent_prompts.py`/`agent_skills.py`/`rowscope.py`/`statementabandon.py`/`dispatchpolicy.py`/`agent_e/*`/`cli.py`/golden 当前都**不在** `.noai-paths` 命中面（golden 只留在历史 ledger 里）。 | 按 AGENTS.md「命中之后要做什么」：停/人逐行走查 + **2 名 reviewer approve**（或 `noai_gate.py` 支持的独立审计通道：≥2 auditors × ≥3 dimensions）；用 `--baseline`/`--approve`/`--record-audit` 重登记这 13 个新 hash。**不得沿用旧批准**；最终报告如实披露用户已授权动禁改区 + 待 2 reviewer。 |
| F4 | 中（交付风险） | 是 | 新判据文件 `tests/test_old_instance_adoption_and_no_longer_needed.py` 未跟踪且被 `.gitignore:352`（`/agentflow/tests/`）忽略：`git add --dry-run` 报 “paths are ignored … Use -f”；`git status --short` 看不到它。普通 `git add -A` 会把它漏掉，B2 却会按目录扫到它（shard 7 列表有它）。 | 提交时显式 `git add -f agentflow/tests/test_old_instance_adoption_and_no_longer_needed.py`（或把新判据挪进受跟踪路径/修 ignore 规则并说明）；提交后 `git ls-files` 复核。 |
| F5 | 低（读数文案假话，不拦门） | 是 | 02:07:03 closing 的 info finding `load_bearing/suspect_self_signed_retired` 说 000004/000006「仍写着『穷举证明已由 V 签下』…那一格是假背书…用 scripts/repair_exhaustion_self_endorsement.py 把 signed_by 改回空串」，但实测两行 `observations.e_signature.signed_by==""`、`signature_of` 的 claimed=`""`、`account.repair_cell=0`（02:05:24 与 02:07:03 两次 closing 都如此）。`closing.py:12699-12706` 对任何 retired 行无条件输出这段。 | 该 info 只在 `claimed_signed_by == "V"`（或 `repair_cell>0`）时点名/建议修复脚本；否则改成「已作废、不再欠会审」的中性文案。 |
| F6 | 低-中（存量读侧口径不一致；triangle 当前不受影响） | 是 | `voided` 实验行在几个读侧**没有**按 `experiment_is_voided` 排除：`closing.numeric_citation_reading`（`closing.py:2584-2623`）→ `run_evidence_reading`（2712-2757）仍把被论文 claim 引用的 voided exp 算「数值/穷举结论」并可能判 backed；`claims_supported_by_their_evidence`（4443-4478）同样不过滤 status；`load_bearing._has_t3`（12146-12182）及 `exhaustion_backing` 不看 voided（若 voided 行仍被正文引用且有现行 V 签，仍给 T3 背书）。对照 `verify_tools.evidence_for`（591-597）与 `obligations`（6149/6495/6521/6863-6870）是正确排除的。真实存量：`sylow-3` doc 000001 claim-4 引 `exp:000000`（voided/code_changed）；`lp-ball-12` doc 000000 claim-8/9 引 `exp:000007`（voided）；`lp-ball-4` claim-7 引 `exp:000002`（voided）——`numeric_citation_reading` 均把它们列入 numeric_claims。`_has_t3` 目前无真实命中（triangle 无 theorem 级正文断言）。 | 统一读侧：给这些入口加 `not experiment_is_voided(row)`（voided 的引用应进新的 `revoked`/`unbacked` 读数并逐条点名，不是静默消失）；至少 `_has_t3` 须排除 voided。改 `closing.py` 属 FC-27（eval-criteria），需人审。 |
| F7 | 低（仅文档字符串/注释） | 是（文案） | `closing.py:11478-11483, 11494, 11542` 仍写「放弃理由有四档…四个键恒在」「换号理由的四档读数」；实际 `abandon_kinds` 由 `_SA.ABANDON_KINDS` 动态生成 **5 键**（含 `no_longer_needed`），运行行为正确（`test_e_side_abandon_reasons.py` 已改并绿）。`specs/d.py:375` 注释仍引旧标题「四档」。 | 只改 docstring/注释为五档；无需行为改动。 |
| F8 | 低（审计链完整性，取决于业主口径） | 是（事实） | E 走 `verify.void_experiment(no_longer_needed, replaced_by_experiment_id=000009/000008)` 后，000004/000006 行上**没有**结构化的「被谁取代」：`schema.Experiment` 没有 `replaced_by_experiment_id` 列；`void_experiment.py:232-238` 只用它算 `voided_code_to`；`void_reason` 有「已被 exp:000009 取代」人话。原 `repair` 才写的 `observations.evidence_supersession` 已随命令撤掉，现在**无任何读者**读 replaced_by。实测 000004/000006 的 `observations` 无 supersession 键、行上 `replaced_by_experiment_id` 空。 | 若「旧行→替代行」要可机读：在 `void_experiment` 给出 `replaced_by_experiment_id` 时落 `observations.evidence_supersession`（或 `replaced_by_experiment_id` 格），并给读侧；若只靠 `void_reason` 人话可接受，则在交付报告写明。 |

**不存在/已排除（当前树）**：
- `--ids` 校验改动影响 `--void-experiments`：无。`tests/test_void_experiments_repair_from_session_words.py` + `test_e_exhaustion_report_relink.py` **7 passed**（02:26）；`cli.py` 已回 HEAD。
- `abandon_kinds` 四键漏 `no_longer_needed`：无。`closing.py:11495/11504` 用 `_SA.ABANDON_KINDS` 动态生成 5 键；`test_e_side_abandon_reasons.py` 绿；`webui/readers.py` 状态词表按 `schema.*_STATUSES` 覆盖（实验状态只有 active/voided，理由码不硬编码）；`table_tools` 的 `abandon_kind` enum / `verify.void_experiment` 的 `reason_code` enum 都取单一来源。
- `no_longer_needed` 教法漏面（本报告早先看到的 D/F/M/G/H 仍写「四档」）：**后批已修**。02:32 源码 grep：已无面向模型的「四档」放弃表述（只剩 `specs/d.py:375` 注释、`closing` docstring，见 F7）；`agent_loop.py`、`agent_prompts.py`、`specs/d.py` 已改为五档/`no_longer_needed`。
- **F1 golden 过期：已在 02:32:23 重冻并 02:35 实测 5 passed**（`agent_surface`+`tool_surface`）；不再是当前缺陷。
- 文档更新除了 READING-MAP：`README.md` 不在（README 在仓库根/`agentflow/docs` 下没有本批 repair 命令清单）；`docs/USER-GUIDE-CLI.md` 等无 `relink`/`downgrade` 命令清单，只有 `docs/READING-MAP.md` 需同步（F2）。
- `exhaustionrelinkrepair.py` 新增函数的 unused import/参数/死分支：随命令撤回，**不存在**。当前 `exhaustionrelinkrepair.py`=HEAD 328 行；`dispatchpolicy._strings_of` 仍被 281 行用，`_naming_strings` 被用，无死函数。
- 死代码/遗留引用：全树精确 grep `supersede-exhaustion|repair_supersede_exhaustion|evidence_supersession` 无实现/无 docs 遗留（只匹配无关的 `superseded` 常量）。

---

## 2. load_bearing / 000004 / 000006 / 000008 / 000009（真实 triangle，决定性读数）

- **02:05:24 closing**（E 作废前）：`readings.suspect_self_signed.states = {signed:2, stale:2}`，`account = {owed_to_v:2, owed_to_producer:0, repair_cell:0, retired:0, measured:4}`，行 000004/000006 = `stale/owed_to_v/retired=False`；blockers 含 `load_bearing/suspect_self_signed`（2 条）与 `v_sign_obligations`。
- **02:05:53/56** E 对 000004/000006 `verify.void_experiment(no_longer_needed)` ok（`voided_by=agent-E-E2`，`voided_by_task=t-000828`，`voided_code_to` = 各行 64 位 code_hash，`void_reason` 写「已被 exp:000009/000008 取代…」）。
- **02:07:03 closing**：`failed=[]`（仅剩 blocker `v_sign_obligations`）。`suspect_self_signed.states={signed:2, stale:2, unchecked:0, unsigned:0, defective:0}`，`account={measured:4, signed:2, retired:2, owed_to_v:0, owed_to_producer:0, repair_cell:0}`；000004/000006 = `stale/retired/retired=True`；000008/000009 = `signed/retired=False`。当时 load_bearing 的 findings 只有 `info load_bearing/suspect_self_signed_retired`（文案见 F5）与 `info load_bearing/load_bearing_no_claims`。
- **注意口径**：02:07:03 的 `readings.load_bearing.state = "not_applicable"`、`claims_with_proof=0`、`why` 明说「本文没有声明任何承重断言…没有任何一条 `grade=theorem` 的正文断言；这不是 pass」。所以「02:07:03 failed=[] 是 load_bearing pass」**不准确**：它证明的是 **suspect_self_signed 欠账从 owed_to_v=2 变 retired=2/owed=0、blocker 消失**；load_bearing 格本身是 `na`（triangle 论文 5 条 claim 全是 `proof_review`，不是 `theorem`）。它**不能**证明任何承重论证由 000008/000009 背书。真正承重读数是下面的 backing。
- **当前 `numericproof.exhaustion_backing`（实测，02:22）**：
  - 000008：active / proof；`state=signed, backed=True, verdict='成立'`；报告 `out/experiments/000008/exhaustion.md` sha `d7586f92…`，V 签 `verifications/pending/ef9cd99f….jsonl#u-000015`；该行 `observations.e_signature.signed_by=""`、`review_state=pending_review`（新写侧不再自签，符合设计）。
  - 000009：active / proof；`state=signed, backed=True, verdict='成立'`；报告 sha `d566279d…`，V 签 `verifications/pending/9040a706….jsonl#u-000021`；`e_signature.signed_by=""`。
  - 000004/000006：voided；`state=stale, backed=False`（行上记的报告 sha `ebf06e33…`/`e51da325…` 与盘上现行 `47e36acb…`/`b56a7607…` 不一致；不是因为作废才 false，而是本来就 stale）。`suspect_self_signed` 现在 `account={measured:4, signed:2, retired:2, owed_to_v:0, owed_to_producer:0, repair_cell:0}`。
- **voided 读侧**：`verify_tools.evidence_for`（591-597）与 `obligations`（6149/6495/6521/6863-6870）按 `experiment_is_voided` 排除/收口；`suspect_self_signed` 按 `retired` 单列；`exhaustionreport` 的 `report_facts` 只看行上 observations；没有发现会把 000004/000006 的 voided 状态改回 active 的写口（`run_experiment._void_superseded_rows` 跳过 voided；`repair relink/downgrade/restore` 都跳过 voided；`repair supersede` 已撤）。**但** `load_bearing._has_t3` / `exhaustion_backing` 不过滤 voided（F6）；triangle 两行 stale 且正文不引 `exp:`，所以当前不命中。
- **剩余其它欠账**：02:07:03 的 `v_sign_obligations` 13 条仍开（`open_owed` 8 个 task t-000065/69/104/126/134/189/221/233 + `sign_without_row` 2 条 + `stale_open` 3 条）；其中 `sign_without_row` 的 `000006`/`000007` 是 **statements 号**（F 稿 `manuscripts/F/f-proof-000006.md` / `f-proof-000007.md` 的文稿上有 V 成立签，但 statements 里同号是 concept 行），**与 exp:000006 / exp:000007 无关**；`voided_after_sign=[]`、`voided_while_owed=[]`、`sign_after_abandon=[]`。所以 void 后没有发现新的隐藏 stale exp 欠账；13 条是收口轮仍要 B/M 处理的独立欠账（不属于本 lane 修复面）。
- **clobber 检查**：未发现任何现存写口会把 000004/000006 从 voided 改回 active 或覆盖 `void_reason*`；`repair relink` 只碰 `exhaustion_report` 且先 `experiment_is_voided` 跳过（`exhaustionrelinkrepair.py:53`）；`downgrade/restore` 同样跳过 voided（`defectiveexhaustionrepair.py:213`、`exhaustionrestorerepair.py:67`）。

---

## 3. FC-27 保护面（当前树，02:33）

- `.noai-paths` 与 `AGENTS.md` 清单**未改**；`--check-consistency` 绿；`--check-ledger` 绿（68 条唯一路径全在台账；`release_check.py` 预登记属刻意）。
- `git diff --stat` 当前 26 files（+384/-88 左右，以你收尾时为准），**受保护命中 13 个**（见 F3 列表）；未命中但有改动的相关：`agent_prompts.py`、`agent_skills.py`、`rowscope.py`、`statementabandon.py`、`dispatchpolicy.py`、`agent_e/run_experiment.py`、`agent_e/void_experiment.py`、`cli.py`（已回 HEAD）、`tests/*`、`tests/golden/*`。
- 当前 `noai_gate` 实测（正确传 repo 相对路径）：`exit=1, verdict=requires_human, required_approvals=2, hit=13`；13 条 stale（例：`agent_loop.py` 台账 `e84202997ba3` ≠ 盘上 `35cd428f1f63`；`conductor.py` `040194448aaf` ≠ `ac5bb758fc24`；`schema.py` `9683e2f7cbb2` ≠ `9509424ca941`；`secretary_statement_meta.py` `0493d9ae9258` ≠ `e1cd82a2f78e`；…），approvals 空。
- 需要：**人逐行走查 + 2 名 reviewer approve**（或 2 独立 auditor × 3 维度独立审计通道），重登记 13 个新 hash；最终交付披露「用户明确允许，但 2 reviewer 尚缺，需人审」。`tests/test_noai_gate.py` 在 02:19 的定向跑中 **通过**（它测门本身，不代表这 13 条已批准）。
- golden 快照**不在** `.noai-paths` 当前清单（只在 ledger 历史条目），无需 2 reviewer；但 F1 仍需重冻。

---

## 4. 测试 / 探针读数（本 lane 复跑）

- 02:19 定向跑（当时树）：`test_agent_surface_snapshot, test_tool_surface_snapshot, test_prompt_stability, test_policy, test_old_instance_adoption_and_no_longer_needed, test_e_voids_experiment_through_its_own_write_path, test_d_gives_a_direction_not_a_conjecture_order, test_e_side_abandon_reasons, test_abandon_four_tiers_are_taught, test_noai_gate` → **240 passed, 2 warnings (190.58s)**。**该批当时是绿的；之后 agent_loop/agent_prompts/specs/d 又改，agent snapshot 现在红了（F1），prompt_stability/policy 需收尾重跑**。
- 02:26：`test_void_experiments_repair_from_session_words.py + test_e_exhaustion_report_relink.py` → **7 passed**。
- 02:29/02:31：reading-map 三文件 → **3 failed, 9 passed**；`test_cleanup_registry_gaps.py` → **1 failed**（仅读图行数；dead-name ledger 相关失败在 revert 后消失）；`test_repo_survey_does_not_get_worse.py` → **2 failed**（73–74 files >800 vs 72、96 funcs >200 vs 95）。
- 02:30：`test_agent_surface_snapshot.py + test_tool_surface_snapshot.py` → **2 failed, 3 passed**（仅 agent surface；tool surface 绿）。
- **02:35（重冻后）**：`test_agent_surface_snapshot.py + test_tool_surface_snapshot.py` → **5 passed (37.26s)**；`test_reading_map*.py` → **3 failed, 9 passed**；`recompute_map_headline.py` → 现盘 416,486 行 / 525 files / 72 个 >800（文档 416,231 / 72）。
- 02:38：`test_repo_survey_does_not_get_worse.py` → **2 failed, 4 passed**，仅剩 `src_functions_gt200_lines` 96 > 基线 95（>800 文件数 72 已对齐）。
- 02:22：真实 triangle 只读读数：`exhaustion_backing` 000008/000009 = `signed/backed/成立`；000004/000006 = `stale/backed=False`；`suspect_self_signed` 如上；`closing` 02:05:24 vs 02:07:03 对拍如上。

---

## 5. 已撤掉、不计为当前缺陷（`repair --supersede-exhaustion` 探针留档）

以下均为**撤回前**（`triangle-lane4-probe` 副本，从 supersede-probe 的 pre-apply 快照恢复）实测；命令已删，故只留作「为何撤掉」的证据，不再要求修：

- **自取代（R-1）**：`--ids 000008 --by 000008`、`000009 --by 000009` 均 dry-run `changes=1`（无 `old_id != new_id` 检查）；apply 后把活跃且 V 签的 000008 作废。更严重：作废后 `_has_t3(000008)` 仍 True、`exhaustion_backing` 仍 `signed/backed=True`（读侧不过滤 voided，见 F6 的机制），而 `evidence_for` 已把它算 revoked。
- **引用保护读错字段（R-2）**：guard 拼的是 `body + markdown_path + sections`，**不含 `documents.claims[].citations`**。探针：把 `exp:000004` 只放进 `documents[000002].claims[0].citations` → `changes=1`（已通过）；只放进 `out/package/main.tex` → `changes=1`；放进 `sections[0].body` → 才 `cited_by_document`。真实跨库扫描：363 条 claim 级 exp 引用中 **7 条 `evidence_kind=proof`（theorem 级）的引用不在该 guard 字段**（`orientation-2` doc 000001/000004 的 claim-3/4/5 引 `exp:000001/5/14`；`my-research-7` claim-2 引 `exp:500000`）；30/49 个带 exp 引用的 document 至少一条 claim 引用不在 guard 字段。`main.tex`/`MAPPING.*` 磁盘文件也不在 guard 内（如 `lp-ball-18/out/package/main.tex` 引 `exp:000004` 而 documents 行不引）。
- **owner fail-open（R-3）**：只查 `owner_instance_code`，且把 `blocked/waiting/queued/in_progress/assigned` 当活档（这些不是 `TASK_STATUSES` 词表值），却**漏了真实的 `block`**（`TASK_STATUSES=("pending","running","done","cancelled","failed","block")`；`LIVE_TASK_STATUSES=("pending","running")`，`block` 是「停了但活没做完」），也不看 `owner_task`。探针：`t-000180.status=block` → 仍 `changes=1`；`owner_instance_code=""` + `owner_task=t-000180` 为 `pending`/`block` → `changes=1`；`owner_instance_code=t-999999` + `owner_task=t-000180` 为 `running` → `changes=1`；`running`/`pending`（owner code 匹配时）才 `owner_still_active`。真实跨库：182 条 active 穷举 proof 行中 **68 条 owner_instance_code 为空**；其中 18 条 owner_task=pending、2 条 running、22 条 task 缺失；另有 1 条 `block`（`orientation-4 exp:000001`，且同 claim 有活跃 peer 000019）、23 条 owner code 对不到 task。即 fail-open 在存量上是真实可达的。
- **替代行 code_hash 回退**：新行 `code_hash=""` 时 `code_to = new.code_hash or old.code_hash` 取旧行 sha，`schema.validate` 仍通过（因非空 64 位）；`voided_code_to` 变成旧脚本指纹，而文案说「由新行取代」。探针 `new 000009 code_hash empty` → `changes=1, voided_code_to=2c23b44c…`（旧行）；`code_hash="deadbeef"` → `schema_refused`。
- **其它**：`--ids` 重复（`000004,000004`）→ `changes=1` 但 `supersede`/ledger 列两条；全部 refused 时 dry-run **exit 0**（`owner_still_active`/`claim_mismatch` 都是 rc=0，与 `--void-experiments` 的 1 不一致）；`repair --apply`（无子动作）错误提示的 `--apply` 白名单**不含** `--supersede-exhaustion`（也不含 `--relink-exhaustion-report`）；全库无任何 supersede 测试；`evidence_supersession` 无读者。
- 反面：正常条件探针均按设计受控拒/通过——`claim_mismatch`、`not_exhaustion_proof`、`replacement_not_proof`、`replacement_not_signed`（报告 sha 被改→stale；删报告指针→unsigned）、`owner running/pending`、`doc sections 引用`；baseline dry-run exit 1；apply exit 0 + written/unmoved/unexpected 正确；二次 apply exit 0 `already=2`；snapshot/ledger 生成；`voided_code_to` 对 000004/000006 为 64 位新行 sha；`void_reason_code=superseded`；`schema.validate` 通过；dump 显示 `evidence_supersession` 落了（但无读者）。

---

## 6. 建议给 lead 的收尾顺序（当前树）

1. ~~重冻 `agent_surface_snapshot.json`~~ —— 02:32:23 已重冻，02:35 实测 5 passed；收尾只需再确认没再漂。
2. 更新 `docs/READING-MAP.md`（F2：3 处行数 + headline 行数 416,231→约 416,486）+ 处理 survey 软基线（只剩 `src_functions_gt200_lines` 96>95）；重跑 reading-map 4 个测试 + survey 2 个测试。
3. `git add -f` 新判据（F4）并 `git ls-files` 复核；确保 `tests/golden` 改动也在提交里。
4. 把 13 个 FC-27 命中文件送人审 / 按门登记 2 reviewer（F3）；报告如实披露。
5. 低优先级随缘：F5 文案、F6 读侧 voided 过滤（若本轮不做，交付报告写明为存量口径不一致+建议）、F8 结构化 replaced_by 口径。
6. 收尾前最终 `git status` + `git diff --stat` 快照 + 定向测试重跑（我的读数是 02:31 的；树在动，必须重新取）。

---

*原始探针*：`_l4_probe_cases.py`（supersede 条件矩阵，已随命令撤掉仅留档）、`_l4_self_probe.py`、`_l4_backing.py`、`_l4_closing_detail.py`、`_l4_vsign_detail.py`、`_l4_claimgrade.py`、`_l4_ownercount.py`、`_l4_voidcited.py`、`_l4_promptdiff.py`、`_l4_live_snapdiff.py`、`_l4_noai_now.json`、`_l4_targeted_tests.log`、`_l4_registry_now.log`。
