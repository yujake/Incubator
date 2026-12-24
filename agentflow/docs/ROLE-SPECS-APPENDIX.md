# 角色规格附录：动作面与工具面核对表

同名动作有两条声明轴：能力层的 `capabilities.CAPABILITIES`（按 `specs.action_table()` 收出）与工具层的 `tools.build_registry()`（`ToolSpec`）。下面的读数按 2026-12-24 的代码现算：动作数来自 `capabilities.actions_for(role)`，工具面来自 `tools/verify_role_specs.py::live_tool_face`（含 `store` 与 `workspace_root` 的完整装配，Lean 开档）。两份数不是同一件事：动作是"这个角色被召唤时能做的功能"，工具面是"这个角色手里直接拿得到的工具"。

复算入口（先设 `PYTHONPATH=src`、`PYTHONIOENCODING=utf-8`）：

```powershell
python -B tools/verify_role_specs.py
python -B -c "from agentflow import capabilities as C, schema as S; print([(r, len(C.actions_for(r))) for r in list(S.ROLES)+['M']]); print(sum(len(C.actions_for(r)) for r in C.ALLOWED_EDGES['M']))"
```

## 动作面

| 角色 | 动作数 | 可召唤（出边） | 写集（`capabilities.WRITE_SETS`） |
|---|---:|---|---|
| A | 6 | B | literature、search_requests、lit_candidates |
| B | 11 | C、D、H、L、V | statements、relations、dependencies、conjectures、literature、reprocess_requests |
| C | 10 | 无 | analysis_reports、search_requests |
| D | 14 | A、B、C、E、F | research_questions、documents、search_requests |
| E | 4 | B、D、V | experiments、conjectures |
| F | 5 | A、C、D、E、V | attack_plans、conjectures、reprocess_requests、search_requests |
| G | 7 | C、D、H | documents、dependencies、review_findings |
| H | 5 | A、E | documents、review_findings |
| V | 3 | 无 | 无 |
| L | 3 | C | experiments |
| M | 0 | A、B、C、D、E、G、H | 无 |

合计 **68** 个动作（十个专家的 `CAPABILITIES` 之和），M 可召唤动作 **57** 个（A 6 + B 11 + C 10 + D 14 + E 4 + G 7 + H 5）。M 的 `CAPABILITIES["M"] == ()` 是设计如此：主控不生产领域对象，只编排；它的 41 件工具是编排面与文件白名单。F 与 V 不在 M 的出边上：F 由 D 召唤，V 由 B/E/F 召唤；L 只由 B 安排。

## 工具面

| 角色 | 工具件数 | `side_effect` 分布 | `external` 分布 | 需审批 |
|---|---:|---|---|---:|
| A | 54 | read 24 / write_local 30 | none 49 / egress 5 | 33 |
| B | 40 | read 17 / write_local 23 | none 39 / egress 1 | 23 |
| C | 42 | read 28 / write_local 14 | none 42 | 14 |
| D | 58 | read 30 / write_local 23 / none 5 | none 58 | 23 |
| E | 42 | read 19 / write_local 23 | none 41 / exec 1 | 23 |
| F | 49 | read 22 / write_local 25 / none 2 | none 48 / exec 1 | 25 |
| G | 55 | read 25 / write_local 25 / none 5 | none 53 / exec 2 | 25 |
| H | 46 | read 27 / write_local 14 / none 5 | none 46 | 14 |
| V | 30 | read 19 / write_local 11 | none 30 | 11 |
| L | 32 | read 17 / write_local 15 | none 29 / exec 3 | 16 |
| M | 41 | read 17 / write_local 24 | none 41 | 24 |

合计 129 件、18 个已装模块；`side_effect` 为 read 61 / write_local 63 / none 5，`external` 为 none 118 / egress 6 / exec 5，需审批 67 件。按 A–H 八角色求交集，共有的工具面是 26 件（`clock.*` 9、`conductor.*` 3、`fs.*` 4、`manuscripts.*` 3、`program.*` 1、`table.*` 5、`trace.*` 1）。

**Lean 档**：默认关闭时工具面是 126 件、17 个模块，`formal.*` 三件不装配，L 在角色表与工具面上都缺席（`leanscope` 的 `LEAN_ONLY_ROLES`）；打开后 129 件、18 个模块，L 有 32 件（A–H、V、M 两档逐角色相同）。

**只读角色与登记例外**：C、H、V 是只读角色，`for_role` 在结构上不给它们**未登记的**写工具；它们各有逐条登记的落库代理（`tools/base.py::READONLY_CALL_EXCEPTIONS`）：C 4 件、H 4 件、V 1 件（共 9 件例外）。这些代理只写自己侧的产物或审校状态，不碰别人的知识表；判据看的是"有没有**未登记**的泄漏"，不是"清单是否为空"。

**两轴词表**：动作声明的两根轴用 `agentspec.EFFECT == ("none","read","write_own","write_local")` 与 `agentspec.EXTERNAL`（none / egress / exec）；工具层 `ToolSpec.side_effect` 与 `ToolSpec.external` 必须和它逐值一致。`write_own` 只写自己的产出（不在 `SIDE_EFFECTS_WRITE` 里，结构裁面不剥它）；`needs_approval` 是推导量：`effect == write_local`，或 `external != none` 且沙箱不可用。

## 关键不变量

- **动作总数只从能力表算**：`capabilities.two_layer_reconciliation()["total"]` 与 `specs.action_table()` 同源，不允许另抄一份；每个动作的 `handler_name` 必须真实可调用。
- **可召唤动作数只从边表算**：`sum(len(capabilities.actions_for(r)) for r in ALLOWED_EDGES["M"])`；F、V、L 不在 M 的边里是有意的，改动它就是改权限面。
- **工具面只从装配算**：`live_tool_face` 是"同一件事怎么量"的唯一实现；`build_registry()` 不传 `store`/`workspace_root` 时只装配部分模块（无参为 Lean 开 116/关 113 件；本表用带 store+workspace_root 的完整装配 129/126 件，等价 `agentflow --root data tools`）。
- **L 的存在由 `leanscope` 判**：开关关着时不装配 `formal_tools`，L 的件数是 0/缺席，不按"少了几件"处理。
- **只读不是没有写口**：C/H/V 的**未登记**写工具为 0；已登记例外分别 4/4/1 件（共 9 件，写入面按各角色工具面实际装配包含 `write_local` 代理）；未登记的新泄漏才是缺陷。
