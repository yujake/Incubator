# 处置记录：manuscripts/F/f-proof-000018.md（不予收录）

- 时间：2026-12-17（t-000275）
- 稿：`manuscripts/F/f-proof-000018.md`，正文 sha `da9f046377f69e147afba4613e5d1c41885cbe65cbed5d7123d0fb5376627989`
- 签：V 判「成立」3/3（verifications/pending/da9f….jsonl#u-000266/267/268；out/vsigns/da9f….json）
- 结论：**不予收录**（该稿没有可归的 statements 行）

## 理由

1. 业主收口·方案A：`stmt:000368`（thm:main）已按业主裁定以 `math_error` abandoned
   （`abandon_kind=math_error`、`defect_ref=verifications/000368.jsonl#v-000011`、`abandon_basis` 见该行 `quote_reason`），
   不再修证、不再作为已证定理收录。
2. `own.register_statement(proof_manuscript="manuscripts/F/f-proof-000018.md")`（只传 proof_manuscript）
   被受控拒 `manuscript_owner_mismatch`，拒信原话：
   「这份稿的稿号是 000018，不是 stmt:000368 这一条的稿 —— 它不是这条命题自己的稿（按证明正文里的引用 / 携带单 / 兜底读盘找到的，或调用方点名递来的）。拿它给这一条登记正文 / 依赖面，等于把别条命题的稿与依赖记到这条头上 ⇒ 整笔不写（盘上一个字节都不落）。改法：交这一条命题自己的稿 —— `proof_manuscript=<这条命题的稿路径>`（工作区相对、按号命名 `manuscripts/<角色>/{f,e,b}-proof-<号>.md`）；如果递来的这份确实是另一条命题的稿，请用那一条的 `statement_id` 重送（或先让 B 把它收录进那一行）。」
3. 该稿的 `## 命题` 是「(ii) 补 𝒢(n,k)≠∅ 前提」的改述版，与已 abandoned 的 000368 的 `statement_full` 不是同一条；
   若另立新命题属新方向（本轮不开），故不登记新行。
4. 义务 `t-000133`（b-register@000018@da9f…）已由 t-000001（M）于 2026-12-17T07:54:12+08:00 撤销
   （item_state=done，item_close=expired，outcome=voided；理由=业主收口方案A）。
