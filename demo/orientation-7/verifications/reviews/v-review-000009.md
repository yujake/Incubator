# V 审阅报告 v-review-000009

- 生成时间：2026-12-22T19:15:30+08:00
- 被审稿：`manuscripts/B/b-proof-000027.md`
- 稿族 / 稿号：`b-proof` / `000027`
- 被审正文 sha256：`88c7b3bf5fb5aba7b9cf6e8f0451b05b02e307cabb7de1187b86bad6e7d69088`
- 结论：有毛病（V 的秘书语义判定：fault）
- 判词原文：有毛病
- 缺陷步：第 4 步
- 缺陷类别：math
- 台账锚点：`verifications/000027.jsonl#v-000001`
- 命题号（若在册）：`000027`

## findings（含 warning）

- [error] 第 4 步 · 先行概念未定位：第4步只用「compatible orientations」「K↻3-free orientation」「greedy/extremal 之前的计数概念」笼统指称先行概念，却未点名任何在册条目；`## 依赖` 又为空，读者无法核对这些记号的用法与所依赖定义一致。应补出这些先行概念的在册 id 并在依赖表登记，或在本定义之前给出定义。
- [error] 未指步 · 命题层定义不完整：缺陷在命题层：`## 命题` 的第一句只是名词短语，第二句是用途描述，第三句说该数记作 extG(A,B)，但没有明确写出 `extG(A,B) := max{...}` 这一等式；应把被定义项与「在 G[A]∪G[B] 的 K↻3-free 定向上取兼容扩展数最大值」明确连成一个定义式。

## 理由

V 的回复逐条指出第4步先行概念未点名未登记、且命题未写出 extG(A,B) 的定义等式，属于对证明/定义链的实质缺陷指认，而不是「未发现问题」。；定义所依赖的先行概念未被点名或在依赖面登记，且命题没有明确写出 extG(A,B) 与所描述最大值之间的等式，范围与依赖未能闭合。（依据：v_reply: "verdict":"有毛病","defect_step":4；v_reply: "level":"error","step":4,"kind":"先行概念未定位"；v_reply: "第4步只用「compatible orientations」「K↻3-free orientation」「greedy/extremal 之前的计数概念」笼统指称先行概念，却未点名任何在册条目；`## 依赖` 又为空，读者无法核对这些记号的用法与所依赖定义一致。"；v_reply: "level":"error","step":null,"kind":"命题层定义不完整"）

## 判据（写报告的人与读报告的人都按这一条读）

- 只要不是完全没毛病就叫有毛病；`warning` 也算有毛病。
- 程序性 / 文风 fault 同样落这份报告（它不是对数学缺陷的认定，但它是「这一份没有通过」的读数）。
