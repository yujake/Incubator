# 修稿要点 B（义务板项 t-000204 / 命题 stmt:000002）

## 义务与判词
- 义务板项：`data/tasks.json` 里 `task_id = t-000204`（input_key `fix-defect@000002@14bc4589…`，role F，item_state block）。
- 手稿：`manuscripts/B/b-proof-000063.md`（现稿正文 sha `f1e8b92ee13105a57888b767db6e88bf3007ba1acb7d7e1705af630ab61adaa5`；V 判的那一版正文 sha 是 `14bc4589be0b1c5dd2a628d6e7e0568b963f43e7b1bf609bd1048b2740431ec6`）。
- 命题：`stmt:000002`（概念 oriented graph；kind=concept，origin=external_lit，source_lit_id lit:000002）。
- V 判词：`verifications/000002.jsonl#v-000001`（defect_step=1，fault_kind=math，verdict=有毛病，unresolved_errors=2）。

## findings 原文（两条 error）
1. 第一段原句「（V 有限时显然存在；V 无限时由选择公理取一个良序即可）」以「显然」带过有限线性序的存在性，命中硬禁令中的「显然」类跳步。需给出有限线性序的明确构造/递归定义，或引在册依据，不能只写「显然存在」。
2. 缺陷在命题层。命题第二句只写「A digraph in which there is at most one arc between any pair of vertices」，未排除自环；但第三段逆推时写「若 D 无自环且任意两顶点间至多一条弧，把每条弧……」。若 digraph 允许自环，则命题第二句允许带自环且不同顶点间至多一弧的有向图，而它不是简单图的定向。需在命题中补明「无自环」，或点明所依赖的 digraph 定义已排除自环；仅改第三段补不够。

## 我这一趟现读到的盘上事实（供参考，你自己核实）
- 现稿（sha f1e8b92e…）里 (1) 已经改成明确构造：「若 V 有限，取 n=|V| 与双射 f:{1,…,n}→V，并对 x,y∈V 令 x ≤ y 当且仅当 f^{-1}(x) ≤ f^{-1}(y)…于是 ≤ 是 V 上的线性序」；无限情形写「由选择公理（良序定理）取 V 上的一个良序」。
- (2) 现稿在「范围与类型」段写：「反过来，命题第二句中的『有向图』按 stmt:000003 的约定不含自环与平行弧……」，而 `stmt:000003`（digraph，概念）确已在册且带 V 签「成立」（`verifications/000003.jsonl#v-000003`，proof_sha 062c77a1…），其 `statement_full` 是「有向图；本文只考虑不含自环和平行弧的有向图。」
- 但现稿 `## 依赖` 表是空表，而正文里点了 1 条 `stmt:` 引用（stmt:000003）⇒ 表与正文对不上（渲染时已经被标出来）。表里该补哪一行、或正文那处引用要不要改，由你定。
- 现稿的 `## 命题` 段仍是原样（「…at most one arc between any pair of vertices」），未把「无自环」写进命题句，而是靠引用 stmt:000003 的约定兜底。V 的 finding 2 说的是「仅改第三段补不够」——请你判断：是靠引言兜底可接受，还是必须把命题句本身改到自洽，并如实回报。

## 要求
- 按义务正文改稿；路子你自己定。
- 改完你自己把稿重送 V 审（F→V 是你的边），拿干净的「成立」，把签与 verifications 行落盘。
- 不要伪造签、不要把没修的说成修好。
- 回执给我：改后稿的正文 sha、V 的 verdict 与 verification_id（或卡在哪一步）。
