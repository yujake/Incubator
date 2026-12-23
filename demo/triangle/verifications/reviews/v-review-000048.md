# V 审阅报告 v-review-000048

- 生成时间：2026-12-23T00:47:00+08:00
- 被审稿：`manuscripts/B/b-proof-000093.md`
- 稿族 / 稿号：`b-proof` / `000093`
- 被审正文 sha256：`ea1d33d2241e22d505feaad275e87d94bb937cc788f1946c2b23c8e2e62f946b`
- 结论：有毛病（V 的秘书语义判定：fault）
- 判词原文：有毛病
- 缺陷步：第 1 步
- 缺陷类别：math
- 台账锚点：`verifications/000001.jsonl#v-000009`
- 命题号（若在册）：`000001`

## findings（含 warning）

- [error] 第 5 步 · 程序行为陈述错误：第5步原句称被节点预算截断时记 undetermined_budget 并“不计入反例列表”，但按给出的 main() 聚合（第366–373行及第378–389行），undetermined 前缀并不排除 ce_a/ce_b 的独立收集；截断零解分支中 a 保持 False 而 c 必真，故该图既计入 undetermined 栏，也会被 append 进 ce_a（b 同理可进 ce_b），且全局 ce_a 非空会使 result='refutes'。本次实跑 undetermined=0 故读数未受影响，但该句对程序行为的陈述本身为假，应改写该句或先修程序聚合。
- [error] 未指步 · citation_inadmissible：引用核实：被引条目 000002 不够格被引（命题按 pre_theorem 等级门槛，概念 / 定义按在册且 active）：被引的 000002 是 `concept` 类依赖，但它不在册 / 不是 active ⇒ 不能当合法依赖（概念 / 定义本身与命题同级，判据是在册 ∧ active，不是等级）（V 原文：该 concept 当前不在册/不是 active，缺可用状态，不能作为依据；F 的引文也不是逐字抄录。）；不够格是事实，与原文一致不一致无关 ⇒ 这一份不能判「成立」
- [error] 第 1 步 · dependency_source_not_usable：`stmt:000002`（在哪一步：证明正文第 1 步）· 类别：该条不可用（状态不是 active）（`dependency_source_not_usable`） · 期望：在册且 status=active（概念 / 定义是合法依赖，但不可用的行不许当依据） · 实得：`stmt:000002` 是 `concept` 类依赖，而 statements.status=abandoned · 怎么改：让 B 把这一条重新登记成 active（或换一条 active 的同类条目），再来引；概念 / 定义本身不是缺陷，缺的是可用状态

## 理由

V 明确指出证明第5步关于截断时不计入反例列表的程序行为陈述与实际 main() 聚合逻辑不符，属于证明链上的实质缺陷。；第5步关于“截断时不计入反例列表”的程序行为陈述与实际 main() 聚合逻辑不符：截断零解时 a 保持假且 c 真，会被同时计入 undetermined 栏并进入 ce_a/ce_b；另外 stmt:000002 当前不可用，引用核实为 unknown。；引用核实挡下了「成立」：000002 判 inadmissible（被引的 000002 是 `concept` 类依赖，但它不在册 / 不是 active ⇒ 不能当合法依赖（概念 / 定义本身与命题同级，判据是在册 ∧ active，不是等级）（V 原文：该 concept 当前不在册/不是 active，缺可用状态，不能作为依据；F 的引文也不是逐字抄录。）） —— stronger 是引用被夸大、unrelated 是引错了、inadmissible 是被引条目不够格被引（命题按 pre_theorem 等级门槛；概念 / 定义按在册且 active，不看等级）、unknown 是判不了，四档都不许签；`stmt:000002`（在哪一步：证明正文第 1 步）· 类别：该条不可用（状态不是 active）（`dependency_source_not_usable`） · 期望：在册且 status=active（概念 / 定义是合法依赖，但不可用的行不许当依据） · 实得：`stmt:000002` 是 `concept` 类依赖，而 statements.status=abandoned · 怎么改：让 B 把这一条重新登记成 active（或换一条 active 的同类条目），再来引；概念 / 定义本身不是缺陷，缺的是可用状态（依据：第5步关于“截断时不计入反例列表”的程序行为陈述与实际 main() 聚合逻辑不符；该句对程序行为的陈述本身为假，应改写该句或先修程序聚合；level":"error","step":5,"kind":"程序行为陈述错误）

## 判据（写报告的人与读报告的人都按这一条读）

- 只要不是完全没毛病就叫有毛病；`warning` 也算有毛病。
- 程序性 / 文风 fault 同样落这份报告（它不是对数学缺陷的认定，但它是「这一份没有通过」的读数）。
