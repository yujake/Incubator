# -*- coding: utf-8 -*-
"""`no_longer_needed` 的独立性语义判定（唯一题面 + 材料形状 + 回复归一）。

## 为什么要有这一问（2026-12-23 审计 S-4，业主裁定为真缺陷）

`no_longer_needed` 上一版对任意 kind 只要 `abandon_basis` 非空就放行：一条
theorem / lemma 由主人（B）自己写一句「不再需要」就能清掉 `statements_unsigned`，
不需要任何独立证据。已签证明与 MAPPING 引用两道硬闸后来补上了，但它们只挡住
「已经签过 / 还被论文包引用」的那一部分；一条没签、没被引的命题仍然可以只凭
主人自述消失。判据必须问一个独立于主人的问题：这条命题是不是真的对核心理论成果
不再需要？

## 复用已有的缝，不另造 LLM 通道

这一问和 `difficulty` 档的 `Secretary.judge_abandon_difficulty` 是同一个架构：
`Secretary` 自己的模型缝（`self.seam.ask_json`）发一次独立判定，稳定题面进
`system` 位、逐趟材料进 `user` 位。没有新网关、没有第二个计费口、没有新台账。
`statementabandon.check_abandon_reason` 只认 `necessity_judge` 回调；
`Secretary.amend_statement_meta` 把 `self.judge_abandon_necessity` 传下去。
低层 `apply_abandonment` 也必须显式拿到同一个回调（或一个等价判定面），否则受控拒
`abandon_necessity_not_judged` —— 没判成不许折成「有理由」。

## 三态（本仓最贵的那条纪律）

没缝 / 开关关着 / 超时 / 坏 JSON / 非布尔 / 说「是」却读不出「为什么」/
说「否」却一条 `problems` 都不给 ⇒ `checked=False`（判不成，受控拒）。
`checked=True` + `genuinely_unneeded=False` ⇒ 判否（`abandon_necessity_not_genuine`）。

## 它不承诺什么（留给人的那一格）

- 不判这条命题数学上对不对、也不判该不该用别的档放弃；
- 判否 / 判不成都只意味着「按现状不能用 no_longer_needed 丢掉它」，保留 active
  或改走 `math_error` / `difficulty` / 证伪通道 / 显式 `superseded` 即可；
- 它仍是语言模型判定，不是数学证明。它不能越过两道硬闸（有效 V 签 / MAPPING 引用），
  也替代不了人对高价值或争议命题的裁决 —— 有争议就保持 active，由人或后续流程处置。
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

#: 这一问的稳定题面（进 `system` 位）。只取决于「这是必要性判定」，逐字节不变。
NECESSITY_SYSTEM = (
    "你是「放弃命题的必要性判定」：B 想用 `no_longer_needed` 放弃一条命题类"
    "（theorem / lemma / proposition / corollary / conjecture 等；概念/定义不经过这一问）"
    "且没有有效 V 签证明的命题。你只回答一个问题：这条命题是不是确实对核心理论成果不再需要，"
    "而不是命题有数学错误、证不出来、证明有困难、暂时没空，或只是主人不想再做了。\n"
    "判「确实不再需要」（genuinely_unneeded=true）必须同时满足："
    "① abandon_basis 给出具体、可核的理由 —— 它原先在理论里做什么、现在为什么可以放下"
    "（贡献/相关度不足、被哪条现行活性命题覆盖或取代、论文/证明链不再使用它）；"
    "② 若 basis 声称被另一条活性命题取代/覆盖，必须点名那一条（形如 stmt:NNNNNN），"
    "并在 other_active_statements 里核对它真的 active、确实覆盖这条命题的主要结论；"
    "③ 不是把数学错误、证明困难、尚未签收、或「暂时没空」换一种说法。\n"
    "判「仍需要 / 判不了」（genuinely_unneeded=false）：basis 空泛（只有「不再需要」"
    "「边角」「没用」之类）、只说不被论文引用而说不出它原来的作用、与其它活性命题对不上、"
    "或读起来像在给别的放弃档找借口。此时 problems 必须逐条说清缺什么。\n"
    "不要因为在 other_active_statements 里找不到同名条目就判 true；找不到替代不是"
    "「不需要」的证据。也不判这条命题对不对、不判该不该用别的档放弃。\n"
    "只回一个 JSON 对象，字段：genuinely_unneeded（布尔，只有两态）、"
    "where（你读出的「它原来做什么 / 为什么现在不需要」；为 true 时不许为空）、"
    "replacement（若 basis 声称被取代，写那条活性命题的 stmt:NNNNNN；否则空串）、"
    "problems（字符串数组：false 时逐条说为什么，true 时给空数组）、"
    "decision（一句话判词）。\n\n"
)


def necessity_material(*, statement: Mapping[str, Any], basis: Any,
                       candidates: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """这一趟给模型看的材料（进 `user` 位）：待放弃命题 + 主人写的理由 + 现行活性命题。

    不在代码里做「字数 / 关键词」预筛：那会把语义判断降成机械配额。只做形状归一与
    截断，并在截断时保留读数（`statement_truncated` 等），让人看得出「没给全」。
    """
    row = dict(statement or {})
    body = str(row.get("statement_full") or "")
    proof = str(row.get("proof_text") or "")
    return {
        "candidate_statement": {
            "stmt_id": str(row.get("stmt_id") or ""),
            "kind": str(row.get("kind") or ""),
            "label": str(row.get("label") or ""),
            "statement_text": str(row.get("statement_text") or "")[:2000],
            "statement_full": body[:4000],
            "statement_full_chars": len(body),
            "statement_full_truncated": len(body) > 4000,
            "proof_text": proof[:2000],
            "proof_text_chars": len(proof),
            "proof_text_truncated": len(proof) > 2000,
        },
        "abandon_basis": str(basis or "").strip(),
        "other_active_statements": [dict(x) for x in (candidates or ())],
    }


def normalize_necessity_reply(data: Any, *, call_ok: bool = True,
                              call_problem: str = "", call_detail: str = "") -> dict[str, Any]:
    """把模型回复归一成两态判定（三态 fail-closed：没判成不是「有理由」）。

    返回键集合固定：`checked` / `genuinely_unneeded` / `where` / `replacement` /
    `problems` / `decision` / `refused` / `reason`。
    """
    out: dict[str, Any] = {
        "checked": False, "genuinely_unneeded": False, "where": "",
        "replacement": "", "problems": [], "decision": "", "refused": "", "reason": "",
    }
    if not call_ok:
        out["reason"] = (
            "必要性判定没拿到可用的 JSON（"
            f"{call_problem or 'no_reply'}:{str(call_detail or '')[:160]}）⇒ 没判成")
        return out
    if not isinstance(data, Mapping):
        out["reason"] = "必要性判定回复不是 JSON 对象 ⇒ 没判成"
        return out
    genuine = data.get("genuinely_unneeded")
    if not isinstance(genuine, bool):
        out["reason"] = (
            f"模型给的 genuinely_unneeded 不是布尔（收到 {genuine!r}）⇒ 不采信："
            "这一问只有两态，第三档会让「没判成」冒充「有理由」")
        return out
    where = str(data.get("where") or "").strip()
    replacement = str(data.get("replacement") or "").strip()
    problems = [str(x).strip() for x in (data.get("problems") or []) if str(x).strip()]
    decision = str(data.get("decision") or "").strip()
    if genuine and not where:
        out["reason"] = (
            "模型判「确实不再需要」，却读不出为什么（where 是空的）⇒ 这一格没判成："
            "判「是」必须能复述「它原来做什么、为什么现在不需要」")
        return out
    if not genuine and not problems:
        out["reason"] = (
            "模型判不合格，却一条 problems 都没点名 ⇒ 这一格没判成："
            "拒收必须逐条说缺什么")
        return out
    out.update(checked=True, genuinely_unneeded=genuine, where=where,
               replacement=replacement, problems=problems, decision=decision)
    if genuine:
        out["reason"] = f"必要性判定：确实不再需要（{where}）"
    else:
        out.update(refused="abandon_necessity_not_genuine",
                   reason=("必要性判定：仍需要 / 理由不成立"
                           + (f"（{decision}）" if decision else "")))
    return out
