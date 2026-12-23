# Audit lane 1 —— 提示词 ↔ 实现严格对齐（B/E/F/M 2026-12-23 更新）

- 时间：2026-12-23 02:30（Asia/Shanghai）
- 仓库：`D:\Incubator\agentflow`；HEAD `837856ae`；审计期间树在动（lead 02:22–02:29 在压缩 b/m 并修「四档」），**下面所有结论按 02:30 的树**，行号会漂，以引用文字为准。
- 范围：只读审计；**未改任何 tracked 文件**；未跑全量/格式化；探针与输出只在 `D:\Incubator\temp\pptrework\`。
- 我跑的定向用例：新测试 6 文件 **61 passed**（02:12）；提示词/skill/快照批次 **93 passed, 3 failed**（02:18–02:24，见问题 2/3；失败在 02:29 复跑仍成立）。

---

## 一、当前仍确认的问题（按严重度）

### 1)【需用户审批 / 治理】本批改动命中 FC-27 禁 AI 区，门要求 2 名 reviewer
- 证据：`python scripts/noai_gate.py --git --since HEAD~1` → `[requires_human] required_approvals=2`，13 条命中，含
  `specs/b.py`、`specs/d.py`、`specs/e.py`、`specs/f.py`、`specs/m.py`、`tools/table_tools.py`、`tools/conductor_tools.py`、
  `tools/manuscript_tools.py`、`tools/verify_tools.py`、`schema.py`、`secretary_statement_meta.py`、`conductor.py`、`agent_loop.py`。
  其中除 `agent_loop.py` / `specs/d.py` 外，其余都在当前 `git status` 的 25 行未提交 diff 里（`--since HEAD~1` 也把上一提交算进来，故以 `git diff --name-only` 对照为准）。
- 为什么不是小事：这 13 处是权限/审计/口径真身（specs 是 capabilities 的来源、`_rows` 是可见面、schema 是磁盘契约）。按 `agentflow/AGENTS.md` 需人逐行走查 + 2 名 reviewer 批准；**报告不能代替批准，也不应把本批直接提交**。
- 建议：本批先由用户/人审；在批准前不要继续扩大这些文件的改动面。另 `--since HEAD` 会判 `unknown`（退化基线），复算请用 `--since HEAD~1`。

### 2)【当前红 / 中】新教法把 specs 体量顶过 800 行软基线
- `tests/test_prompt_difficulty_is_not_prejudged.py::test_j_the_additions_do_not_squeeze_out_other_constraints` 失败：
  ```
  FAILED ...test_j... - AssertionError: 加法把别的约束挤掉了：
    b.py 有 806 行 ⇒ 越过了本仓 800 行体量软基线
    m.py 有 820 行 ⇒ 越过了本仓 800 行体量软基线
  ```
- 复算：`python -c "from pathlib import Path; [print(f, len((Path('src/agentflow/specs')/f).read_text(encoding='utf-8').splitlines())) for f in ('b.py','m.py')]"` → `b.py 806`、`m.py 820`（02:29:52；PowerShell `Measure-Object -Line` 不计空行会误报 782/812，别用它）。
- 根因：B 的五档 + 老稿段、M 的全量分诊段直接追加进 `specs/*.py` 的 `policy` 元组（`b.py` 新增 6 行、`m.py` 新增 19 行）。
- 建议：按仓内既有做法把新增正文搬进 `specs/b_*_policy.py` / 新建 `specs/m_*_policy.py` 并由 spec 引用（只留指针），或压缩同文件既有重复句；**不要抬 800 基线**。改完复跑该用例与 `test_the_prompt_history_is_the_only_ledger.py`。

### 3)【当前红 / 中】agent 面 golden 快照落后于 02:22 后的提示词改动
- `tests/test_agent_surface_snapshot.py::test_the_agent_surface_matches_the_frozen_snapshot` 失败，差异点名 `roles.D.prompt`（第 1 行）；`test_the_comparison_actually_sees_a_change` 因基线本身对不上而失败（"基线本身对不上 ⇒ 先跑 --write"）。
- 证据：`tests/golden/agent_surface_snapshot.json` mtime **02:02:50**；而 `agent_prompts.py` 02:22:50、`specs/d.py` 02:22:49、`specs/f.py` 02:22:56、`specs/m.py` 02:22:50、`agent_skills.py` 02:23:01 之后仍在改（02:29 还在动）。golden 之后 prompt 又变 ⇒ 必然不一致。
- 建议：等提示词改完（含问题 2 的搬段）后**重冻** `tests/golden/agent_surface_snapshot.json`，并复跑 `test_agent_surface_snapshot.py`；`test_tool_surface_snapshot.py` 在本批 93 passed 里是绿的（tool 面自 01:59 后未再变），重冻时一并核。另 `test_prompt_stability.py` 未在我的批次里跑，改完 prompt 请一并跑（多数是哈希/版本账）。

### 4)【当前仍在 / 中】M 的「全量 pending」教法与 `conductor.board` 实现不符：`board_open_count` 不是总数
- 现状文字（02:30 仍在）：
  - `specs/m.py:248`：`` `board_open_count` 是总数 —— 先 `conductor.board(limit=500)` 或按 count 调大，若 `board_open_count` 仍大于返回条数就继续把 `limit` 调到覆盖全部 ``
  - `agent_skills.py:1112`（新 skill「清账-全量待办与价值分诊」）：`` `conductor.board` 的 `board_open_items` / `board_open_count` 就是全部板项 ``
  - skill 还写「若 `board_open_count > 条数` 就把 limit 再调大」= 把 `board_open_count == len(board_open_items)` 当作"已看全"的判据。
- 实现（`conductor.py:9446-9509`）：`board_open_count = len(board_items)`，**只数 `kind` 非空且 `item_state != done` 的真板项**；另有 `pending_attack_count/pending_attack_items`（已登记猜想没立项）与 `pending_search_count/pending_search_items`（文献缺口）是**合成项**，明确「不计入 `board_open_count`」（见其 docstring 9452-9456 与现有判据 `tests/test_one_open_count_name_one_denominator.py` 的 docstring：board_open_count==1 而 pending_attack_count==1）。
- 我的探针（`_lane1_probe_mflow.py`，201 条真板项 + 3 条无 plan 猜想 + 25 条无 path 文献）：
  ```
  board() default   : board_open_count=201  len(board_open_items)=200  pending_attack_count=3  pending_search_count=20  len(pending_search_items)=20
  board(limit=1)    : board_open_count=201  len(board_open_items)=1    pending_attack_count=3  len(pending_attack_items)=1
  board(limit=500)  : board_open_count=201  len(board_open_items)=201  pending_attack_count=3  pending_search_count=20  len(pending_search_items)=20
  ```
  - 25 条文献缺口只回 20 条，因为 `_pending_search_items()` 在 `conductor.py:9535` 硬 `if len(items) >= 20: break`（**不受 `limit` 影响**）。
  - `conductor.state` 的 keys：`root/tables/conjectures/tasks/queues/programs/states/wall_clock/budget/ledger_assets/manuscript_assets/proof_chain_report/registration_refusals` —— **没有** board/pending 计数；skill 说的「`conductor.state` 的计数用来交叉校验」并不能校验这几项。
- 后果：M 按教法用 `board_open_count` 与返回条数比，会在 `pending_attack_count > 0` 或 `pending_search_count > 20` 时**以为已经看全**（如 0 条真板项 + 30 条无计划猜想：board_open_count=0，按教法"已清完"）。这正是新 skill 想防的"只看前几项就以为清完"。
- 建议（改提示词即可，不改实现）：把「是总数 / 就是全部板项」改成「`board_open_count` 只数台账板项；合成项另看 `pending_attack_count` / `pending_search_count`（及 `*_items`），且 `pending_search_items` 最多列 20 条、`limit` 调不大 ⇒ 超过 20 时它不是全量」；`conductor.state` 那句删掉或改成"只看表行数/实例状态，不替代看板"。若要求真全量，需另改 `board_view`（属 auth-audit，需审批）。

### 5)【当前仍在 / 低】旧稿「不接手直接写会 `row_not_yours`」——对 B（及 F）的稿不是这个码
- 现状文字：`specs/b.py:584`「不接手直接写会 row_not_yours」；`agent_skills.py:589`「老实例留下的 b 稿（原主已终态/销号，直接改会 `row_not_yours`）」；`specs/m.py:261`「不接手直接改会 `row_not_yours`」；M skill §3 同样写「直接改它的行/稿会 `row_not_yours`」。
- 实测（`_lane1_probe_blog.py`，roster B1 done/B2 running，B1 land 落 `manuscripts/B/b-proof-000000.md`，B2 未 adopt 直接 `land_manuscript`）：
  ```
  B2 land WITHOUT adopt -> ok=False refused='claim_not_yours'
      why='`manuscripts/B/b-proof-000000.md` 已经由 agent-B-B1 占着 … 同一路径只允许一个实例写…'
  B2 adopt via tool -> ok=True state='adopted'
  B2 land AFTER adopt -> ok=True written=True（盘上确为 B2 接手后的正文）
  ```
  即：**B 的稿拒绝码是 `claim_not_yours`（写权占用），不是行级 `row_not_yours`**；`row_not_yours` 是 `experiments/documents` 的 rowscope 码（E 的老 experiments 行确实是它，见 `_lane1_probe_eflow.py`：`受控拒（row_not_yours）… instance_code='t-000180' vs 't-000500'`）。
- 影响：只影响模型对拒信的预期/自诊（按教法去找 `row_not_yours` 会找不到），动作本身仍被正确拒、adopt 后确实可写。F 侧同理走 `claim_for_write`（其测试 `test_k5...::test_a` 断言 `REFUSED_CLAIM_NOT_YOURS`）。
- 建议：把「行/稿会 `row_not_yours`」拆开写：「E 的老 experiments 行 → `row_not_yours`；B/F 的老稿写权 → `claim_not_yours`」；M skill §3 同步。

### 6)【低 / 闸偏松】F 的 plan「不再需要」不要求 `basis`，而 M/F 教法要求写清为什么
- `_lane1_probe_fflow2.py`：真名册 + `instance_code` 的孤儿 plan，`attack.abandon_plan(reason="不再需要", basis="")` → `ok=True, status='abandoned'`，`history[-1] = {"action":"abandon","abandon_kind":"不再需要","detail":"不再需要",…}`（detail 只剩档名，没有理由）。
- 根因：`planabandon.py:51 PLAN_ABANDON_EVIDENCE_REASONS = (math_error, difficulty)`，不含「不再需要」；`agent_f/abandon_plan.py:108-117` 只在 `got in PLAN_ABANDON_EVIDENCE_REASONS` 时要求 basis；tool 的 `basis` 说明也只提 math_error/difficulty（`tools/attack_tools.py:582-583`）。
- 教法侧：`specs/f.py` 新段写 `attack.abandon_plan(reason="不再需要", basis="为什么不再需要")`；`specs/m.py` 新段「放弃要如实写 basis/why」；新 skill「F 的 plan … 用「不再需要」+ basis 写清」；M skill §2 同。
- 建议（二选一，不可两套说法）：要么把 `PLAN_ABANDON_NOT_NEEDED` 加进 `PLAN_ABANDON_EVIDENCE_REASONS`（并把 `basis` 说明补上「不再需要 写清为什么不需要」）；要么在 M/F 教法里明说「plan 的 `不再需要` 的 basis 可选（但建议写）」。我倾向加必填：否则「放弃要如实写为什么」在 plan 级落不了盘。

### 7)【测试空洞 / 中】新测试的「F 孤儿 plan」用例没有真正走到孤儿判据
- `tests/test_old_instance_adoption_and_no_longer_needed.py:164-184` 造的 plan **没有 `instance_code`**（只有 `created_by_task`）。`agent_f/core.py::_plan_owner_of` 判归属只认 `instance_code`；没有它 → `state="unknown"`、`foreign=False` → `_require_own_plan` 根本不按归属拒（`unknown` 档仍推得动/放得下）。所以该用例在「孤儿放行」摘掉后仍会绿，甚至对活主的 plan 也会绿。
- 证据（我两个探针）：`_lane1_probe_fflow.py`（无 `instance_code`）把 plan 的 `created_by_task` 改成**仍在 running** 的 `t-000604`，F2 仍 `ok=True`；`_lane1_probe_fflow2.py`（有 roster + `instance_code`）：
  ```
  orphan (foreign + owner task done) -> ok=True
  live foreign (owner running)       -> ok=False  refuse plan_not_yours
  ```
  说明孤儿判据本身**是真的、可用**；只是新测试没测到它。另：该用例直接调 `AgentF.abandon_plan`，没走 `attack.abandon_plan` 工具（我 02:20 走工具实测带 basis/空 basis 都通，工具接线 OK）。
- 建议：夹具补 `instance_code`（用 roster 造 F1/F2 birth code；如 `test_experiment_owner_code_is_the_birth_code.py` 的 `SEC.Secretary.roster_add` 做法），并加两条断言：活主 foreign 被 `plan_not_yours` 拒、终态原主的孤儿可弃；再补一条经 registry 调 `attack.abandon_plan` 的用例。

---

## 二、测试覆盖缺口（只列证据，不凑数）

1. **M 新教法零覆盖**：全 `tests/` grep `清账-全量` = 0；grep `默认 200`/`limit=500` = 0；没有用例断言 `conductor.board` 默认 limit=200、`limit=500` 能回 >200 条、或新 skill 的 `tools/actions` 指针（validate() 只保证"存在/可达"，不保证内容对）。`tests/test_authorized_revocation_of_board_items.py` 等只覆盖旧的三档撤销与 revoke 格。
2. **「四档→五档」的文字矛盾没被绿测试抓住**：`test_abandon_four_tiers_are_taught.py::test_a` 只判 `SA.ABANDON_KINDS` 每个词在 `prompt(role)` 里出现（`missing_teachings`），不判「四档之一」这类自相矛盾的句子。审计中途确实存在：`specs/d.py:389-392`、`specs/f.py:296-304`、`specs/m.py:574-576`、`agent_prompts.py:1163`（PAPER_PACK 的 G/H/M）仍写「四档」并漏 `no_longer_needed`；D skill 标题还写「换号时把理由给清：四档」、同一节引言列 4 档、正文又列 5 档。**lead 02:22 已修**（我 02:24 复测 B/D/F/M/G/H 的 `再按四档给`/`理由按四档之一`/`换号时把理由给清：四档` 计数全 0）；但该用例仍只查词出现、不查"数量词自洽"，建议加一条反例扫描（例如禁止同段出现「四档」）。
3. **adopt 工具的调用路径无测试**：新测试用的是 `MID.adopt_claim(..., instance_code=new_tid)` 直调，不是 `.call("manuscripts.adopt_claim")`；也没有断言"未 adopt 时直接写被拒、adopt 后可写"。我用真实 tool+roster 补过（E 的 `_lane1_probe_eflow.py`、B 的 `_lane1_probe_blog.py`、F 的 `_lane1_probe_fflow2.py`），均通过；但仓里没有判据守着这条回归（例如 `rowscope._claim_responsible` 比对 `holder.instance_code` 与 `who["code"]` 这一对）。
4. **E 的 `no_longer_needed` 自动判档未覆盖**：`agent_e/void_experiment.py:57` 新加关键词 `("不再需要","不再需要了","已无必要","不需要了")` 分支；新测试显式传 `reason_code="no_longer_needed"`，没有用例测"不传 reason_code、why 写不再需要"能否判出该档。
5. **B 的命题级（非 concept/definition）`no_longer_needed`**：新测试只覆盖 concept；我用 conjecture 补测通过（`_lane1_probe_bflow.py`），仓内无用例。**空 basis 被拒**（`abandon_reason_missing`）只在我的探针里验证，无判据。
6. **table.list/table.search 的 `fields` 新提示**（"猜错会 param_error 并列出可投影字段"）无测试：我实测 `fields=["manuscripts"]` / `select=["content_read"]` 都回 `statements 没有字段 [...]；可投影的字段：[...]`，提示属实；但无判据防它以后漂。
7. 测试名/文档仍叫 `test_abandon_four_tiers_are_taught.py`、"四档两格都在"（内容已 5 档）——纯命名漂，不影响行为。

---

## 三、已核实「教法可实现 / 不是缺陷」（反问后的排除项）

用 `AP.system_prompt(role, registry=...)` + `build_registry(...).registry.for_role(role)` 实渲染/实注册表核过（B 40 件、E 42 件、F 49 件、M 41 件、D 58 件工具）。

| 教法 | 核实结果（证据） |
|---|---|
| B/E/F 都有 `manuscripts.adopt_claim`（参数 `manuscript`+`why`，required） | roles=[B,E,F] ✓；`test_policy_never_names_a_tool_the_role_lacks.py` 连同 5 个新测试 61 passed |
| E 接手 e-proof → 对应 experiments 行可读/可写/可 void | 真实 tool 路径（`_lane1_probe_eflow.py`，roster E1 done/E2 running）：adopt 前 `table.list` 0 行、void 受控拒 `row_not_yours`；adopt 后 `table.list` 1 行、`verify.void_experiment(reason_code="no_longer_needed")` → `status=voided, void_reason_code=no_longer_needed, voided_code_to=<64 hex>`；release 后 `RS.visible` 回 False（新测试也钉了 release）。**`_claim_responsible` 在真实身份码下确实生效** |
| E 的 `why` 必填、六档枚举进工具面 | `verify.void_experiment` required=["experiment_id","why"]；enum 6 档含 `no_longer_needed`；`replaced_by_experiment_id` 可选存在 ✓ |
| B 的 concept/definition 结构化 `no_longer_needed` 自动拼标记 | `_lane1_probe_bflow.py`：concept、definition、conjecture 三种 kind 均 `ok=True`、`quote_reason=abandoned@<ISO>@{...}`、`parse_abandon_reason` structured+complete+no_longer_needed；空 basis → `abandon_reason_missing`（盘上一字节不改）；只给 basis 不给 kind → 同样拒 |
| B 老 b 稿：adopt 后可改、未 adopt 被拒 | `_lane1_probe_blog.py`：未 adopt → `claim_not_yours`（拒后盘上未变）；tool adopt → `state=adopted`；再 `land_manuscript` → ok/written，盘上是接手后的正文。**流程本身成立**，只是拒绝码写错（问题 5） |
| F 孤儿 plan 可 `attack.abandon_plan(reason="不再需要", basis=...)` | 真实 roster+`instance_code` 下：原主任务 done → 放行；活主 foreign → `plan_not_yours`（`_lane1_probe_fflow2.py`）。tool 面 enum=[math_error,difficulty,不再需要]，required=[plan_id,reason] ✓；`created_by_task` 终态判据 `_plan_owner_task_ended` 已存在（2026-12-19） |
| M 的 `conductor.board` 默认 200 / `limit=500` / `revoke` 格 / `void_items(why=)` | 探针：默认回 200 条（count=201）；limit=500 回 201 条；每项带 `revoke`（keys: action/call/code/mode/revocable/why）；`conductor.void_items` required=[item_ids,why]（why minLength 4）；`conductor.board` 默认参数 200 与 `board_view(limit=200)` 一致 |
| M skill 里点的工具/动作都在 M 面上 | `conductor.board/ledger/closing/state/void_items` + `fs.search` + `fs.read` 全在 M 的 41 件里；两个 `actions`（B.run_once、E.run_experiment）经 `validate()` 过（M 出边可达）；`fs.read`/`fs.search` 读 `data/tasks.json` 实测 ok=True |
| skills validate / policy 工具名 | `agent_skills.validate()` → **0 problems**（默认 lean off 与 `AGENTFLOW_LEAN_ENABLED=1` 各跑一次均 0）；新 skill 0 问题；`test_policy_never_names_a_tool_the_role_lacks.py` 通过 |
| `table.list`/`table.search` 投影键提示 | 未知键确实回 `param_error` 文本并列出 `可投影的字段：[...]`；`manuscripts` / `content_read` 确实不是 statements 可投影列；有 `table.list` 的角色都有 `table.schema`/`table.get` |
| 旧「四档」残留 | 审计开始时 4 处（d/f/m specs、agent_prompts PAPER_PACK、D skill 标题）；lead 02:22 后复测已为 0。`test_abandon_four_tiers_are_taught.py` 的 `len(ABANDON_KINDS)==5` 断言已更新 ✓ |
| `table_tools._rows` 缩进回归 | audit-ownership 已修；我 02:15 复测：E 未 adopt 时 `table.list("experiments")` 返回 0 行（读侧收窄恢复）；adopt 后 1 行 ✓ |
| M 的「承重派人收、低价值放弃」清单与角色可达性 | 列的角色动作 B/V/F/D/G 都是 M 可派的角色（B.run_once/E.run_experiment 等）；`no_longer_needed` 与 `不再需要` 在不同层（B/E 英文码、F plan 中文档）与实现一致，**不是混用缺陷**（`planabandon.PLAN_ABANDON_REASONS` 就是 `不再需要`） |

---

## 四、没复现的口径（请 lead 校准）

- 你说「skills validate 已知基线 45 problems」：我在当前树 `agent_skills.validate()` 得到 **0**（lean 关、开都试了），新 skill 也在其中计 0 问题（人工逐条核过其 body 的工具/动作/参数也都能在 M 面上找到）。**请给我你用的 45 基线命令/validator**（是否有另一份 materialized skills 或别的校验器？）；否则我这边报「0 problems，未新增」。
- 你 02:22 说已修 D/F/M 四档：我 02:24 复测渲染面已无「四档」旧句（B/D/F/M/G/H 均 0）；但 `specs/m.py` 仍是 820 行、`specs/b.py` 806 行（问题 2），golden 仍 02:02（问题 3）。树在动，B2 请等这两件 + 问题 2/3 处理完再起。

---

## 五、建议处置顺序（给 lead 的 5 分钟清单）

1. `specs/m.py` / `specs/b.py` 压回 ≤800（搬去 `*_policy.py` 或合并重复句）→ 复跑 `test_prompt_difficulty_is_not_prejudged.py`。
2. 重冻 `tests/golden/agent_surface_snapshot.json` → 复跑 `test_agent_surface_snapshot.py`（+ `test_prompt_stability.py`）。
3. M 的 board 教法（问题 4）改一句：「board_open_count 只数台账板项；另看 pending_attack_count / pending_search_count（search 上限 20）」——只需改 `specs/m.py:248` 与 `agent_skills.py:1112` 附近。
4. B/M 的 `row_not_yours`（问题 5）拆成 claim_not_yours / row_not_yours。
5. 新测试 F 孤儿夹具补 `instance_code`（问题 7）；F plan 的 basis 要么必填要么教法改可选（问题 6）。
6. 以上完再起 B2；FC-27 的 2 reviewer 批准由用户/人来（问题 1），不随 B2 变绿而消失。

---

## 六、复算命令与产物

探针（全部在 `D:\Incubator\temp\pptrework\`）：
- `_lane1_probe_surface.py` → `_lane1_out/prompt_{B,E,F,M,D}.txt`、`surface_{...}.json`、`tool_meta.json`（工具名/参数/roles）
- `_lane1_probe_eflow.py` → `_lane1_out/eflow.txt`（E 真 tool 路径 adopt→void）
- `_lane1_probe_bflow.py` → `_lane1_out/bflow.txt`（B concept/definition/conjecture + 空 basis 拒）
- `_lane1_probe_blog.py` → `_lane1_out/blog.txt`（B 未 adopt `claim_not_yours` / adopt 后可写）
- `_lane1_probe_fflow.py`、`_lane1_probe_fflow2.py` → `_lane1_out/fflow.txt`、`fflow2.txt`（F plan；无 instance_code 的假孤儿 vs 真孤儿）
- `_lane1_probe_mflow.py` → `_lane1_out/mflow.txt`（board 201/200/合成项/25→20/revoke/fs.read tasks.json）
- `_lane1_out/now_contexts.txt`（02:29 现状 `board_open_count` / `row_not_yours` 上下文）
- `_lane1_out/fields_probe.txt`（table.list/search 投影拒信）

关键命令（可复算）：
```
cd D:\Incubator\agentflow
python -m pytest -q -p no:cacheprovider tests/test_old_instance_adoption_and_no_longer_needed.py tests/test_e_voids_experiment_through_its_own_write_path.py tests/test_e_side_abandon_reasons.py tests/test_abandon_four_tiers_are_taught.py tests/test_d_gives_a_direction_not_a_conjecture_order.py tests/test_policy_never_names_a_tool_the_role_lacks.py
# 02:12 → 61 passed

python -m pytest -q -p no:cacheprovider tests/test_prompt_difficulty_is_not_prejudged.py::test_j_the_additions_do_not_squeeze_out_other_constraints
# 02:29 → 1 failed (b.py 806 / m.py 820 > 800)

python -m pytest -q -p no:cacheprovider tests/test_agent_surface_snapshot.py
# 02:24 批次 → 2 failed (roles.D.prompt；golden 02:02:50 vs prompts 02:22+)

python -c "import sys;sys.path.insert(0,'src');from agentflow import agent_skills as A;print(len(A.validate()))"
# → 0 (AGENTFLOW_LEAN_ENABLED=1 也 0)

python scripts/noai_gate.py --git --since HEAD~1
# → requires_human required_approvals=2（13 files）
```
