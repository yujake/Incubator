# V 审阅报告 v-review-000008

- 生成时间：2026-12-20T16:12:22+08:00
- 被审稿：`manuscripts/F/f-proof-000017.md`
- 稿族 / 稿号：`f-proof` / `000017`
- 被审正文 sha256：`bdf673c56e034ada6a3404ccf03d2f830721dd5d0c34131dde82c6b7464ebc0b`
- 结论：有毛病（V 的秘书语义判定：fault）
- 判词原文：有毛病
- 缺陷步：第 4 步
- 缺陷类别：math
- 台账锚点：`verifications/pending/bdf673c56e034ada6a3404ccf03d2f830721dd5d0c34131dde82c6b7464ebc0b.jsonl#u-000146`

## findings（含 warning）

- [error] 第 4 步 · 未写出的程序实现前提：第 4 步原句「由前提一，当 kk ≥ 3 时，程序从这个循环图种子出发，对每张代表图枚举其全部合法的 2-switch 邻图并做广度优先搜索，这一搜索遍历该 kk-正则度序列的全部标号实现」从 2-switch 连通定理推不出程序实现行为。第 1 步可见代码只是 base = rtlib.regular_classes(n, kk)，第 2 步又说明 rtlib.py 不在盘上；要使该穷尽性成立，需把「regular_classes 从该循环图种子出发、枚举全部合法 2-switch 邻图并做 BFS」也列为显式假设，或提供可核实现。

## 理由

审查回复明确指出第 4 步从 2-switch 连通定理推不出程序实现行为，属于证明链缺依据或未明示的前提。；前提一只断言同一度序列的标号实现可由 2-switch 互达，并未保证不可核的 regular_classes 实现确实以该循环图种子启动并执行全邻图 BFS；第 1 步只给出对 rtlib.regular_classes 的调用，第 2 步也披露 rtlib 不在盘，故该步把未列为前提的程序行为当成了已成立。（依据：defect_step:4, verdict:"有毛病"；why:\"前提一只断言同一度序列的标号实现可由 2-switch 互达，并未保证不可核的 regular_classes 实现确实以该循环图种子启动并执行全邻图 BFS\"；detail:\"从 2-switch 连通定理推不出程序实现行为。第 1 步可见代码只是 base = rtlib.regular_classes(n, kk)，第 2 步又说明 rtlib.py 不在盘上\"；detail:\"需把「regular_classes 从该循环图种子出发、枚举全部合法 2-switch 邻图并做 BFS」也列为显式假设，或提供可核实现\"）

## 判据（写报告的人与读报告的人都按这一条读）

- 只要不是完全没毛病就叫有毛病；`warning` 也算有毛病。
- 程序性 / 文风 fault 同样落这份报告（它不是对数学缺陷的认定，但它是「这一份没有通过」的读数）。
