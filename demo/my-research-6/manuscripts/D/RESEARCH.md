# D 研究手稿｜stmt:000368 命题层缺陷修订（v-000011 / t-000106）

- 更新：2026-12-17，D（t-000124）
- 依据：verifications/000368.jsonl#v-000011；manuscripts/F/f-proof-000018.md；verifications/pending/da9f046377f69e147afba4613e5d1c41885cbe65cbed5d7123d0fb5376627989.jsonl#u-000268；work/handoffs.jsonl#000018

## 成果概述

- 任务：修复义务 t-000106（M 手稿 000017）—— V 判词 v-000011：stmt:000368 第 11 步有缺陷（类别 math，defect_scope=statement）：命题只约定 𝒢(n,k)≠∅ 时的 f(n,k)，而 (ii) 的前提只要求 2≤k≤n−1。
- 已产出：F1（t-000125）落新稿 `manuscripts/F/f-proof-000018.md`（正文 sha256 `da9f046377f69e147afba4613e5d1c41885cbe65cbed5d7123d0fb5376627989`）：## 命题 (ii) 与第 11 步末句都按「前提补 𝒢(n,k)≠∅」改述。V 判「成立」3/3（`verifications/pending/da9f….jsonl` 第 1–3 行 u-000266 / u-000267 / u-000268，02:34:42；statement_id 与 stmt_id 为空）。
- 未落地：B1（t-000141 / t-000144）走证明入口收录 stmt:000368 被三道受控拒挡住（manuscript_owner_mismatch / proposition_locked / statement_scope_fault_unamended）；`verifications/000368.jsonl` 零新增（仍 11 行，尾行 v-000011）；stmt:000368 的 statement_full 未改；t-000106 仍 pending / item_state=seen。待 M 裁定。

## 定义与已知

- stmt:000368 三条：(i) nk 偶 ⇒ 𝒢(n,k)≠∅；(ii) f(n,k)=3 当且仅当 k>n/2 且 𝒢(n,k)≠∅（**旧措辞**，现行在册）；(iii) g(n) 的取值公式。
- 依赖（f-proof-000018 的 `## 依赖` 5 行）：stmt:000059（k-regular graphs）、stmt:000002（oriented graph）、stmt:000006（cyclic triangle）、stmt:000063、stmt:000204。
- 论文 Theorem thm:main(ii)（out/package/main.tex:324，现行）仍是旧措辞：`(ii) If $2\le k\le n-1$, then $f(n,k)=3$ if and only if $k>n/2$ and $\cG(n,k)\neq\emptyset$.`（本趟未动 out/package）。

## 已确定的结论

- 改后 (ii)（逐字，来自 manuscripts/F/f-proof-000018.md 的 ## 命题）：

  `(ii) 若整数 k 满足 2 ≤ k ≤ n−1 且 𝒢(n,k) ≠ ∅，则 f(n,k) = 3 当且仅当 k > n/2；`

- 第 11 步末句（逐字）：

  `两种情形合起来即：对满足 2 ≤ k ≤ n−1、n ≥ 3 且 𝒢(n,k) ≠ ∅ 的整数 k，f(n,k) = 3 当且仅当 k > n/2。这就是 (ii)。`

- V 对新稿的签（读数）：verdict=成立，unresolved_errors=0，审计行 u-000266/u-000267/u-000268（landed=pending，statement_id=""）。

## 尝试与失败

- B 的三条 amend 写口（2026-12-17 02:08，handoff 000015）：register_statement(theorem)→must_start_as_conjecture；register_statement(conjecture)→duplicate_statement；table.update(statement_full)→routed 无变化。
- B 本趟收录（t-000141，m000032/m000033）：register_statement(proof_manuscript=f-proof-000018)→manuscript_owner_mismatch（稿号 000018≠000368）；ingest 命题格→proposition_locked；ingest proof_text→statement_scope_fault_unamended。
- 闸原话（handoff 000018 ④(c)）：「V 已把缺陷归到命题层（v-000011），而这条命题之后没被真改过 ⇒ 不能再靠另挂一份稿让它 active；两条正路：证伪通道，或 table.update 该命题 abandoned + math_error + defect_ref；改述后的命题是另一条命题，旧行先 refuted/abandoned。」
- D 试 conductor.void_items(t-000133)→not_authorized（t-000124 不是直接父）。
- B adopt_claim(b-proof-000059) 曾被拒 adopt_held_by_live_owner（handoff 000015）。

## 例子与反例

- V 给的未定义反例：n=5, k=3 —— 2≤3≤4 满足 (ii) 前提，但 nk=15 为奇数 ⇒ 𝒢(5,3)=∅ ⇒ 旧 (ii) 中的 f(5,3)=3 无定义。

## 未解问题

- statement_scope_fault_unamended 闸未清 ⇒ 新 (ii) 未能落在 stmt:000368 的 statement_full；t-000106 未收口；t-000133（B 收录义务）仍开。
- 论文 main.tex thm:main(ii) 与 stmt:000368 的旧措辞需与 F 的新措辞逐字对齐（由 G 做、H 复送）。
- 待 M 裁定：是否走 abandoned + math_error + defect_ref（v-000011）另立改述命题（与「不许放弃 000368」冲突）。

## 下一步

1. M 裁定闸的两条正路取哪一条（或给新的手续）；裁定前不放弃 000368、不动 out/package。
2. 若另立改述命题：新题面用上文的 (ii) 逐字措辞，旧行按闸原话 abandoned+math_error+defect_ref；随后 G 对齐 main.tex、H 复送、MAPPING 更新。
