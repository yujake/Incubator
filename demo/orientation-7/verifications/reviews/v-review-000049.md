# V 审阅报告 v-review-000049

- 生成时间：2026-12-23T00:49:11+08:00
- 被审稿：`manuscripts/F/f-proof-000007.md`
- 稿族 / 稿号：`f-proof` / `000007`
- 被审正文 sha256：`7144e61cd19dd03a5b6c46c34db3ee85550475786d0e93c1ec358d343685b0d4`
- 结论：有毛病（V 的秘书语义判定：fault）
- 判词原文：有毛病
- 缺陷步：第 1 步
- 缺陷类别：math
- 台账锚点：`verifications/pending/7144e61cd19dd03a5b6c46c34db3ee85550475786d0e93c1ec358d343685b0d4.jsonl#u-000022`

## findings（含 warning）

- [warning] 第 5 步 · 口径自相矛盾：第5步中 undetermined_budget 分支的 rec['a'] 保持 False；前句「程序对 a=False 的图不设第三态……收进 ce_a」若按字面涵盖该分支，就会把未定当反例并令 REPRO_RESULT.result 取 refutes，与后句「不记成否只适用于……undetermined_budget 分支」冲突。需把前句限定为 no_exhaustive 的 a=False 图，或明确 undetermined_budget 即使 rec['a']=False 也不进 ce_a。
- [error] 第 1 步 · dependency_source_not_usable：`stmt:000002`（在哪一步：证明正文第 1 步）· 类别：该条不可用（状态不是 active）（`dependency_source_not_usable`） · 期望：在册且 status=active（概念 / 定义是合法依赖，但不可用的行不许当依据） · 实得：`stmt:000002` 是 `concept` 类依赖，而 statements.status=abandoned · 怎么改：让 B 把这一条重新登记成 active（或换一条 active 的同类条目），再来引；概念 / 定义本身不是缺陷，缺的是可用状态

## 理由

该回复明确指出第5步中关于 a=False 图是否进入 ce_a 并触发 refutes 的口径前后矛盾，属于证明链上的缺陷。；第5步同一段先说所有 a=False 且 c 真的图都进 ce_a 并可使结果取 refutes，随后又说 undetermined_budget 分支“不记成否”；该分支的 rec['a'] 恰为缺省 False，因此它是否进 ce_a/是否被当作反例自相矛盾，需明确限定。；`stmt:000002`（在哪一步：证明正文第 1 步）· 类别：该条不可用（状态不是 active）（`dependency_source_not_usable`） · 期望：在册且 status=active（概念 / 定义是合法依赖，但不可用的行不许当依据） · 实得：`stmt:000002` 是 `concept` 类依赖，而 statements.status=abandoned · 怎么改：让 B 把这一条重新登记成 active（或换一条 active 的同类条目），再来引；概念 / 定义本身不是缺陷，缺的是可用状态（依据：第5步同一段先说所有 a=False 且 c 真的图都进 ce_a 并可使结果取 refutes，随后又说 undetermined_budget 分支“不记成否”；该分支的 rec['a'] 恰为缺省 False，因此它是否进 ce_a/是否被当作反例自相矛盾，需明确限定。；需把前句限定为 no_exhaustive 的 a=False 图，或明确 undetermined_budget 即使 rec['a']=False 也不进 ce_a。）

## 判据（写报告的人与读报告的人都按这一条读）

- 只要不是完全没毛病就叫有毛病；`warning` 也算有毛病。
- 程序性 / 文风 fault 同样落这份报告（它不是对数学缺陷的认定，但它是「这一份没有通过」的读数）。
