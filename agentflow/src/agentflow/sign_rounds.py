# -*- coding: utf-8 -*-
"""送审轮数：同一份稿、同一份正文（稿路径 + 正文 sha）被送过几次、每一轮什么性质。

为什么单独成文件：`sign_counting.py` 顶在 800 行软基线上（业主口径：不许抬体量
软基线）⇒ 把这一件纯读搬出来。它是"读侧缺口"的落点，不是判定：
签不签仍只看 `sign_counting.count_manuscript_history` 的秘书断言计数。

调用方：`agent_f/step.py` 的每一轮读数与"同一份正文送审超过门槛 ⇒ 受控停机"那一条；
`agent_v/core.py` 写台账时用它算出 `submission_round`（这一行是第几次送审）。
"""
from __future__ import annotations

from typing import Any, Mapping

from .sign_rows import _axis, _text, row_call, row_pass, row_sha


def _judge_cell(row: Mapping[str, Any]) -> dict[str, Any]:
    got = row.get("secretary_judge")
    return dict(got) if isinstance(got, Mapping) else {}


def _findings_count(row: Mapping[str, Any]) -> int:
    findings = row.get("findings")
    if isinstance(findings, list):
        return len(findings)
    try:
        return int(findings or 0)
    except (TypeError, ValueError):
        return 0


def submission_rounds(root: Any, *, manuscript: Any, proof_sha256: Any) -> dict[str, Any]:
    """同一份稿、同一份正文（稿路径 + 正文 sha）被送审过几次、每一轮是什么性质（纯读）。

    ## 为什么要有这一格（读侧缺口，不改任何判定）

    「同一份稿被反复送审」在盘上一直读不出来是第几次：台账每行只知道自己那一转
    （`review_pass` / `review_call`），没有任何一处把它按（稿, sha）折成"这是第 N 次
    送审、这 N 次的 finding 分别是 math 还是 style"。于是"为什么还在送"只能靠人去数
    `verifications/*.jsonl` 的行数。本函数只做这一件事，一个判定都不加。

    计数单位与 :func:`sign_counting.count_manuscript_history` 同一份
    （`manuscript_of` + `row_sha`），但不去重 clean / fault 的语义：这里数的是
    "送审这件事发生了几次"，不是"够不够签"。

    - `submissions` = 不同的 `review_call` 个数（一次送审 = 一个 `review_call`；
      没有 `review_call` 的老行各算一次）；
    - `rounds` = 去重后的（`review_call`, `review_pass`）轮数 —— 一次送审里 V 可以连判
      1..need 轮；
    - `items` 逐轮给 `axis` / `fault_kind` / `advisory_kind` / `findings`，于是"这一轮的
      finding 是 style 还是 math"在读数里直接看得见；
    - 读不到（没有 sha / 台账坏行）⇒ `checked=False` 与 `why`：没查成不是 0 轮。

    反真空由 `tests/test_the_review_round_is_counted.py` 钉着：同一份稿同一 sha 的第 3 次
    送审必须数成 3；换 sha / 换稿都必须重新起算。
    """
    from . import sign_counting as _SC   # 惰性：台账读口与稿路径归一都在入口那一份

    sha = str(proof_sha256 or "").strip().lower()
    unit = _SC._norm_rel(manuscript)
    out: dict[str, Any] = {
        "checked": False, "manuscript": unit, "proof_sha256": sha,
        "submissions": None, "rounds": None, "items": [], "kinds": {}, "why": "",
    }
    if not sha:
        out["why"] = "没有正文 sha ⇒ 读不出这是第几次送审（不是 0 次）"
        return out
    rows, problems = _SC.all_ledger_rows(root)
    if problems:
        out["why"] = ("台账读不出来 ⇒ 这一份的送审次数没查成（不是「0 次」）："
                      + "；".join(problems[:3]))
        return out
    picked: list[tuple[str, str, int, dict[str, Any]]] = []
    for source, index, row in rows:
        if row_sha(row) != sha:
            continue
        path = _SC.manuscript_of(row)
        if unit and path and path != unit:
            continue  # 另一份稿（哪怕正文 sha 相同）：不是同一个计数单位
        picked.append((_text(row, "at") or "~", source, index, row))
    picked.sort(key=lambda one: (one[0], one[1], one[2]))
    seen: set[tuple[str, int]] = set()
    items: list[dict[str, Any]] = []
    calls: list[str] = []
    legacy = 0
    for at_text, source, _index, row in picked:
        call = row_call(row)
        pass_no = row_pass(row)
        if call and isinstance(pass_no, int) and pass_no >= 1:
            key = (call, pass_no)
            if key in seen:
                continue
            seen.add(key)
        elif call:
            if call in calls:
                # 同一趟、轮号读不出来：只算这一趟，不再加一条"轮"。
                continue
        else:
            legacy += 1
        judge = _judge_cell(row)
        axis = _axis(row)
        kind = str(judge.get("fault_kind") or "")
        advisory = str(judge.get("advisory_kind") or "")
        if call:
            calls.append(call)
        items.append({
            "round": len(items) + 1,
            "at": str(at_text if at_text != "~" else ""),
            "verification_id": _text(row, "verification_id"),
            "source": source,
            "axis": axis,
            "decision": str(judge.get("decision") or ""),
            "fault_kind": kind,
            "advisory_kind": advisory,
            "findings": _findings_count(row),
            "review_call": call,
            "review_pass": pass_no,
        })
    kinds: dict[str, int] = {}
    for one in items:
        label = (one["fault_kind"] or one["advisory_kind"]
                 or ("clean" if one["axis"] == "clean" else "unknown"))
        kinds[label] = int(kinds.get(label) or 0) + 1
    out.update(checked=True,
               submissions=len(dict.fromkeys(calls)) + legacy,
               rounds=len(items),
               items=items, kinds=kinds,
               legacy_rows=legacy,
               why=(f"同一份正文（`{unit or '（没记稿路径）'}` / {sha[:12]}…）"
                    f"共送审 {len(dict.fromkeys(calls)) + legacy} 次、{len(items)} 轮；"
                    f"按轮的性质：{kinds or '（没有轮）'}"))
    return out
