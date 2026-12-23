# 真机 triangle 收尾轮错误动作归因与根因修复（2026-12-23 02:10）

范围：`projects/triangle/sessions/triangle-close.jsonl`（23:37:51–01:48:29）与 `triangle.jsonl`（Run1/Run2）；计数脚本见 `temp/pptrework/_err_tally.py`（按 `agent_step` 的 `result.ok=false`、`meta.kind` 汇总）。目标：把「本次真机产生的错误动作」逐条归因，能修的按根因修，并保证**提示词教的都能实现**。

## 0. 错误动作总览（triangle-close，共 55 次 ok=false）

| 类 | 次数 | 角色/工具 | 现象 |
|---|---:|---|---|
| param_error（投影字段猜错） | 27 | G/H/V/B/E/A 的 table.list/search | 传 `manuscripts`、`content_read` 等不存在的列，被列出可用字段 |
| no_kind（D 派活被拒） | 9（其中 4 次 D 派活、2 次 D 其他） | D 派 E/F | 文本里的 `000001..000007` 被误判成点名 D 的猜想号 |
| row_not_visible | 5 | E table.get | 读不到旧 E 实例的 exp:000004/000006 |
| mapping_not_clean / mapping_cells_incomplete / validation_error | 5 | G | 论文映射/断言声明缺格；G 经 H 审校回环后已补（非框架缺陷） |
| path_denied（写错目录名） | 2 | V fs.list | 把 `000008` 写成 `exp-000008`（已自纠） |
| row_not_yours | 2 | E table.update | 改旧 E 实例的实验行被归属闸拒 |
| void_refused | 2 | E verify.void_experiment | 同上（旧 E 实例的 exp:000004/000006） |
| validation（concept 放弃没 marker） | 1 | B table.update | concept 行 status=abandoned 缺可解析 quote_reason；B 手写标记后成功 |
| unknown_tool | 1 | E exhaustionreport.land_report | 拼了不存在的工具名（无提示词教过；E 自探） |
| dangling_citation | 1 | M fs.write ACCEPTANCE.md | 正式论文/验收表引 doc:000002 手稿，系统正确拒（M 已改） |
| 其他 | 7 | D/M 参数等 | D 4 次派活被拒（已含在 no_kind）、M void_items 缺 why 等，均重试成功 |

Run1/Run2（triangle.jsonl，139 次）里同类大头：param_error 58、no_kind 23、path_denied 17、row_not_visible 7、unexpected 6（negative shift）、row_not_yours 4；其中 negative shift 已在 `837856ae` 修，重复副本/S6 已在 55e18df5/10387682/555a3399/0952a456 修。

## 1. E 的旧行读不到/改不了/作废被拒（row_not_visible 5 + row_not_yours 2 + void_refused 2）——已修

**现场**：23:41:46 / 01:29 等 E 对 exp:000004/000006：`table.get` 回 `row_not_visible`；`table.update`/`verify.void_experiment` 回 `row_not_yours`，说归 `t-000180`/`t-000311`。E 在 01:29:51/54 两次 `verify.void_experiment` 还漏了必填 `why`（param_error）；01:29:59 补上后仍 row_not_yours。

**根因（盘上证据）**：
- `experiments` 行 `owner_instance_code` = 旧 E1 实例 `t-000180`/`t-000311`（22:25 随 D1/F-repair-1 已销号，名册 retired 不复用）；新 E 实例 code 不同，`rowscope.visible/write_refusal` 只认 owner_instance_code 相等 ⇒ 读不到、改不了、`verify.void_experiment` 同拒。
- 当时 E 的作废词表只有 5 档（没有「不再需要」），也没有「先接手老稿 → 该行归我责任面」的判据；`verify.void_experiment` 的 `why` 虽然 schema 必填，但 E 旧手册只写「一句 why」，未强调必填（两连 param_error 后自纠）。
- 旧行对应的 `manuscripts/E/e-proof-000000.md`/`e-proof-000001.md` 的 claim 已在 19:49 released（可由同族活实例 adopt）；但 adopt 之后，rowscope 并没有把该 experiments 行归给接手者。

**修法（本批）**：
1. `rowscope._claim_responsible`：仅 `experiments` + role=E + 行有 `manuscript` + 当前 E 持有该稿**未释放**的 claim（`instance_code == caller code`）⇒ `visible/scope_rows/write_refusal` 视同责任主；`table_tools`/`verify_tools list`/`AgentE.void_experiment`/`run_experiment` 全部接 `store` 传入（call-site 全接）。
2. `schema.VOID_REASON_CODE_NO_LONGER_NEEDED = "no_longer_needed"` + `VOID_REASON_CODES`；`void_experiment` 关键词「不再需要」可推档；tool 声明 `verify.void_experiment` 加该档并写清「自己的行，或已接手 e-proof 稿的老 E 实例行」。
3. 提示词：`specs/e.py` 教「先 manuscripts.adopt_claim 接手老 e-proof 稿（同族、无活主）→ 对应 experiments 行归责任面（可读/改/void）→ `verify.void_experiment(reason_code="no_longer_needed")`；why 必填」；E 不再猜内建模块名当工具（unknown_tool 归因见 §5）。
4. 判据：`tests/test_old_instance_adoption_and_no_longer_needed.py::test_e_adopts_old_eproof_and_then_voids_experiment_no_longer_needed`（未接手：row_not_yours；接手后：可见并 void no_longer_needed；release 后责任面失效）。

**真机验证（02:05）**：重启轮 sid=triangle-close2，M 派 E t-000828：
- 02:05:40 `manuscripts.adopt_claim manuscripts/E/e-proof-000000.md` ok；02:05:46 第二份 ok（第一次 02:05:43 漏 why，param_error 后改对）。
- 02:05:50 两次 `verify.void_experiment` 漏 why → param_error；02:05:53/56 补 why 后 **ok=True**（reason_code=no_longer_needed，replaced_by=000009/000008）。
- 02:07:03 M conductor.closing：**failed=[]，load_bearing 已 pass**，唯一剩余 blocker 是 v_sign_obligations（13 条）。

## 2. B 放弃 concept 行被 schema 拒（00:46:13 validation 1 次）——已修

**现场**：B t-000748 在 00:46:13 调 `table.update(status=abandoned, abandon_kind="math_error", abandon_basis=…, defect_ref=…)`（没有手写 quote_reason）。返回 `validation：…status='abandoned' 必须在 quote_reason 里写一条可解析的放弃标记…收到旧 quote_reason '概念不参与等级链…'`。B 在 00:46:18 自己 `table.list` 看别人写好的 marker，00:46:29 手拼 `abandoned@…@…` 才成功。

**根因**：`secretary_statement_meta._abandon_reason_gate` 对 `concept/definition` 直接 `return {}`（豁免），但 `schema.Statement.validate` 对所有 status=abandoned（含 concept）都要求可解析 marker；于是**结构化理由路径（系统自动拼 marker）对 concept 失效**，而手册写「标记与时间戳由系统按你给的档拼，不用手写」——提示词教的和实现不一致。另 46 条 selfheal:concept-proof 都是概念类，低价值要放弃时正撞在这。

**修法**：豁免只在「**没交结构化理由 given**」时短路（旧自由文本路径保持）；交了 `abandon_kind/basis` 就照常过 `check_abandon_reason` 并由框架拼 marker。判据：`test_b_concept_abandon_no_longer_needed_builds_the_marker`（concept + no_longer_needed，不手写 quote_reason，断言 marker 结构化完整）。

## 3. D 派活被误判「点名猜想号」（23:47:02 等 4 次 dispatch_names_a_conjecture_id）——已修

**现场**：D t-000660 派两个 F 修 b-proof：`brief="修 b-proof-000001 第2步穷举无据缺陷…"`, params 带 `stmt_id:"000001"`, `manuscript:"manuscripts/B/b-proof-000001.md"`, `related_exp:"exp:000001"`, `obligation_task:"t-000222"`，结果整条派活被拒，说「派活文本点名了 D 自己登记的猜想号 000001…000007」。但 D 的 conjectures 台账里确有 000001–000007，且 `_id_hits` 对载荷所有字符串做裸 6 位匹配：
- `BARE_ID_RE = (?<!\d)(\d{6})(?!\d)` 会匹配 `b-proof-000001.md` 里的 000001（前后是 '-'/'.'），也会匹配 64 位 sha 里被字母夹住的 6 位串；
- `_dispatch_rows.text = "\n".join(_strings_of(payload))` 把 `stmt_id`、`manuscript`、`obligation_task`、`related_exp`、`proof_sha256` 等结构化 id 字段全算进「派活文本」。
D 手册本来已教「不点名 conjecture_id」，D 也照做（给的是 stmt/稿/义务号）；这是**判据误伤**，不是 D 越权。

**修法**：`dispatchpolicy`：
- `_NON_NAMING_KEYS` 跳过结构化 id/路径/哈希字段；`_naming_strings` 只摊平自然语言字段（task/brief/why/problem/notify 等），`text` 改用它；
- `BARE_ID_RE` 边界改为 `(?<![\dA-Za-z_\-:/.])(\d{6})(?![\dA-Za-z_\-/.])`，`b-proof-000001.md`、`stmt:000001`、`exp:000001`、`t-000222` 里的 6 位不再算裸猜想号；`conj:000007` 前缀与正文裸号仍照旧命中。
- 判据：`tests/test_d_gives_a_direction_not_a_conjecture_order.py::test_d_prefixed_ids_and_structured_ids_are_not_conjecture_naming` + 原有红/绿/反真空全部通过（11 passed）。

## 4. 表投影字段 param_error（close 27 次 / run1 58 次）——提示词/工具说明对齐

**现场**：G/H/V/B/E/A 的 `table.list`/`table.search` 传 `manuscripts`、`content_read`、`content_read_why` 等不存在列；工具返回可投影字段清单后模型能重交（没写坏数据）。
**根因**：工具声明 `fields/select` 只说「只回这几个键」，没有说「键名必须来自 table.schema / 真实行键、不能猜别名」；`_TABLE_FIELD_HINTS` 只覆盖 statements 的一小撮别名。
**修法**：`tools/table_tools.py` 的 `_PROJECTION_PROP`/`_SELECT_PROP` 描述明确「键名必须取 table.schema 或 table.get 返回的真实键，不要猜别名；未知列会 param_error 并列出可用字段，按清单重交」。未放宽投影校验。
**残余**：若模型仍猜别名，仍会走同一拒信；该项只影响一次调用，不丢数据。

## 5. E 拼不存在的工具名（exhaustionreport.land_report，00:19:44 1 次 unknown_tool）——提示词对齐

**现场**：E t-000717 自探「核实任务书点名的落盘写口在不在我这一趟的面上」调 `exhaustionreport.land_report`，工具面没有，unknown_tool 列候选。**根因**：E 凭内部模块名猜工具名；任务书/提示词没有教这个工具（也没教不能猜）。**修法**：`specs/e.py` 明确「工具名以本趟工具面为准，不凭内部模块名拼；不存在的工具会 unknown_tool 并给候选，改走工具面上真有的出口（送审交给 B/V）」；不新增假工具。同时强调 `verify.void_experiment` 的 `why` 必填（上面两次 param_error 的直接原因）。

## 6. 收工门 load_bearing 与 M 分诊（本轮最关键）——机制已补

- 旧现场：M 在 01:42:14 final 再被拒（final_refused，load_bearing stale 2 条）；M 曾尝试让 E/V 重审 000004/6，但 000004 缺题号/重落材料口径、000006 报告改版，V 反复 missing_material；D6/E 的 `table.update`/`void_experiment` 全部 row_not_yours；M 没有代撤权。
- 本次修法不靠「M 代撤」：**E 先 adopt 老 e-proof → 责任面 → no_longer_needed 作废**（§1），B/F 同样可 adopt 老稿后按 no_longer_needed / 不再需要放弃（§2；F orphan plan 早已允许同族活实例接手：`_require_own_plan` 的 orphaned 判据）。另补 `repair --supersede-exhaustion --ids … --by …` 作为 owner 已销号时的维护兜底（不放松 rowscope；dry-run/apply/幂等已在 triangle 副本验证 changes=2，原行 active/proof、同 claim、替代行有 V 签、未被 documents 引用才动）。
- M 教法：`specs/m.py` 与 `agent_skills._m_skills()` 新增「清账-全量待办与价值分诊」：`conductor.board(limit=500)` + `board_open_count` 全量看；价值=对核心理论成果的贡献度/相关度，低价值优先放弃、承重派人收；老稿先接手再放弃；`no_longer_needed` 不能拿来掩盖数学错误。`conductor.board` 默认 limit 20→200（工具描述同步），仍可传大/按 count 调大。
- 真机已观察：02:05:01 M 首步 `conductor.board(limit=500)`；02:05:24 closing 读到 load_bearing stale；派 E 按新法放弃；02:07:03 closing **failed=[]**（load_bearing pass），仅剩 v_sign_obligations 13 条由 M 继续处置。

## 7. 已改文件 / 测试（待 B2 + push）

- 代码：`rowscope.py`（claim responsibility）、`schema.py`（no_longer_needed）、`agent_e/void_experiment.py`、`agent_e/run_experiment.py`、`tools/verify_tools.py`、`tools/table_tools.py`、`tools/manuscript_tools.py`、`tools/conductor_tools.py`、`conductor.py`、`secretary_statement_meta.py`（concept given 不豁免）、`statementabandon.py`（no_longer_needed）、`dispatchpolicy.py`（假阳性修复）、`exhaustionrelinkrepair.py` + `cli.py`（supersede 维护兜底）。
- 提示词/教法：`specs/b.py`、`specs/e.py`、`specs/f.py`、`specs/m.py`、`agent_skills.py`（B 五档、E/F 接手、M 分诊 skill）。
- 测试：新增 `tests/test_old_instance_adoption_and_no_longer_needed.py`（3）、D 派活回归 1 条；更新 `test_e_voids…`（六档）、`test_e_side_abandon_reasons.py`（五档计数）、`test_abandon_four_tiers_are_taught.py`（5 档）；重冻 golden `agent_surface_snapshot.json`/`tool_surface_snapshot.json`（FC-27 禁改区，diff 逐项已看：prompts A/B/D/E/F/G/M 变化来自 tool/spec 文本；tool declarations 变化仅 conductor.board/manuscripts.adopt_claim/table.list/table.search/table.update/verify.void_experiment）。
- 待办：全量 B2（expected 16581）结果；push；将本轮真机结果写入最终报告 / demo 替换按 goal（正常收工后）。

## 8. 残余与提醒

- `verify.void_experiment` 的 `why` 两次 param_error 是模型漏必填（工具立刻指回；随后补对）；提示词已加粗「why 必填」，但无法从根上禁止模型第一次漏参。
- `row_not_visible` 的 exp:000009 一次是 E 查另一实例的替代行（E 只接手了 000004/000006 的稿）；这是归属闸正确行为，不是缺陷；E 可直接用 000009 的签读数（回执里已有），无需读它的行。
- F 的 plan 放弃本来就允许孤儿接管（`_require_own_plan` 的 `orphaned`），本批补提示词与测试确认；未改 plan 权限。
- 本批改动了 FC-27 禁改区（`schema.py`、`specs/b.py`、`specs/e.py`、`specs/f.py`、`specs/m.py`、golden 快照、`rowscope` 责任面/`secretary_statement_meta` 等），按 AGENTS 需 2 名 reviewer；已按业主明确指令（2026-12-23「不再需要扩充给 B 和 E」「确认 B/E/F 接老稿责任面」「M 全量分诊」「对本次真机错误归因并修」）执行，最终报告如实披露。
