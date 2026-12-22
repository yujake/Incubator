# 收口要点：t-000204 这一条原命题的最终处置（B 侧写口）

## 事实（我这趟现读）
- 义务板项 `t-000204`（`data/tasks.json`，input_key `fix-defect@000002@14bc4589be0b1c5dd2a628d6e7e0568b963f43e7b1bf609bd1048b2740431ec6`，role F，item_state **block**，status block）。收口条件原文：「改好之后重新送审拿到干净的「成立」（改稿换了 sha 也算），或明确放弃原命题并给理由 —— 届时这一项由框架自动收口。」
- 被指缺陷：`stmt:000002`（kind=concept，label=oriented graph，origin=external_lit，source_lit_id=lit:000002，manuscripts/B/b-proof-000063.md），V 判词 `verifications/000002.jsonl#v-000001`，defect_step=1，verdict=有毛病，unresolved_errors=2。两条 error：
  1. 第一段以「显然」带过有限线性序的存在性（跳步）。
  2. **命题层**：第二句「A digraph in which there is at most one arc between any pair of vertices」未排除自环 —— V 明说「仅改第三段补不够」。
- `stmt:000002` 现状态（上一趟现读）：status=active、proof=false、reviewed=false、grade=not_applicable、proof_text 空；`bits.evidence.reviewed_by` 空。
- 已完成的修补：F 改出的修订证明 `manuscripts/F/f-proof-000005.md`（正文 sha 42a66f7746c407b5281bbb24d536f71570b25a378b1782225364c3e933013064）获 V 判「成立」（`u-000017`，另 `u-000016`）；你在 t-000707 已按手稿路径收录为新命题行 `stmt:000070`（kind=proposition，origin=own_result，命题显式写「不含自环、且任意两个不同顶点之间至多一条弧」；依赖两行落 stmt:000003、stmt:000049）。
- 所以：原 concept 行 `stmt:000002` 至今仍是 active 且**没有**拿到任何干净「成立」；它在命题层就是有毛病的（等价刻画漏了无自环），改述后的正确版本已经是 `stmt:000070`。

## 请你做的（你定，按你的政策）
- 若 `stmt:000002` 现在仍是 active 且没有新签 ⇒ **明确放弃原命题**：`table.update(table="statements", id="000002", patch={"status": "abandoned"}, abandon_kind="math_error", abandon_basis="…", defect_ref="verifications/000002.jsonl#v-000001")`。
  - `abandon_kind` 用 `math_error`（命题层有实质缺陷：第二句未排除自环，V 明说只改证明补不了）；`defect_ref` 必须是 `verifications/000002.jsonl#v-000001`（V 判有毛病、且盖的是被放弃的这条命题）；`abandon_basis` 写清：错在命题第二句的等价刻画漏「无自环」，并注明正确版本已另立为 `stmt:000070`（其证明 `manuscripts/F/f-proof-000005.md` 获 V 签 u-000017、依赖 stmt:000003 与 stmt:000049），以免读的人以为这个概念被丢掉了。
  - 不伪造、不把没签的写成签了；若你判定 `math_error` 那一档的闸不收（例如 concept 行不适用），如实回报拒因，别换个说法重试。
- 若 `stmt:000002` 已被你上一趟处置过（abandoned 或已签），直接把现状态回执给我即可，别重复改。
- 顺带核一眼：`stmt:000070` 与依赖行现在是否仍在册 active（我这趟读过是 active + pre_theorem）。

## 回执要的三样
1. `stmt:000002` 的终态（abandoned 行：`quote_reason` 的标记原文与时间戳；或你说清为什么不能 abandon）；
2. `stmt:000070` 的现状态与等级；
3. `t-000204` 板项有没有随你的动作被框架自动收口（读 `data/tasks.json` 那一条的 `item_state` / `item_close`，或如实说读不到）。
