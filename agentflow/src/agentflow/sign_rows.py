# -*- coding: utf-8 -*-
"""签计数的行词汇与空壳（从 `sign_counting.py` 逐字搬出；入口按名字回引）。

为什么单独成文件：`sign_counting.py` 顶在 800 行软基线上，业主口径是「不许抬体量
软基线」⇒ 把「一行台账怎么读」那一段搬出来：受控常量、`_text` / `row_*` 三个行
字段读口、轴与签资格的转发、`fault_stands` / `mechanical_judgment` / `ticket`
三件判定、以及读数的空壳 `_out`。计数本身（`count_rows` / `count_manuscript_history`
等）仍留在入口。

函数体与 docstring 一个字没改；入口在原位按名字回引，公开面不变
（`temp/closeE/probe_equiv.py` 按 AST 逐名对拍）。
"""

from __future__ import annotations

from typing import Any, Mapping


#: 这一格读数的来源（签文件 / 返回值都写它）：框架现数，不是调用方递进来的数。
COUNTED_BY = "sign_counting"
#: 判定的主体（2026-11-28 业主裁定）：每一轮的 clean / fault 取自秘书分析后的断言
#: （`secretary_judge.axis`），`COUNTED_BY` 那一格只是"谁数的"。
DECIDED_BY = "secretary_judge"
#: 计数单位（2026-11-28）：同一份正文 =（稿相对路径, 正文 sha），按时间跨送审累计。
COUNT_UNIT = "manuscript+proof_sha256"
#: 老形态（没有 `review_call` 的行）：按台账尾部连续数，显式标注。
LEGACY_TAIL = "legacy:ledger_tail"
#: 登记在册的单轮会审（穷举型证据那一档）：一次送审只有一行，显式标注。
LEGACY_SINGLE_ROUND = "legacy:single_round_review"
#: 单轮会审的写侧标记（`verifications.record_verification(review_scope=...)`）。
SINGLE_ROUND = "single_round"
#: 机械会审的判词来路（`secretary_judge.source`）：七项确定性核对，不是模型判定。
MECHANICAL_SOURCE = "exhaustion_report"
#: 这一组停在"只有机械会审"（读数用；E 档 need=1 时它照样够）。
NOT_REAL_JUDGMENT = "not_real_judgment"
#: 「不是对正文的判定」的那两类 fault（2026-11-09 D3 批 2 的既有裁定）：
#: 程序性（V 自己说没逐行验证）/ 文风（依据落在不归 V 判的面）。它们仍然终止当前这一串
#: clean（不是票），但不永久拦住同一份正文：既有的出路是"原样再送、新的一趟从 0
#: 起算"（`v_defect` 的 `_rejection_stands` / `previous_judgment` 同一条）。2026-11-28
#: 的 fault 终止符只吃"站得住的 fault"（数学 / 命题 / 契约），否则会把那条既有出路堵死。
NON_STANDING_FAULT_KINDS = ("procedural", "style")


def _text(row: Mapping[str, Any], key: str) -> str:
    return str(row.get(key) or "").strip()


def row_call(row: Mapping[str, Any]) -> str:
    """这一行的送审 id（`review_call`；老行 ⇒ 空串）。"""
    return _text(row, "review_call")


def row_pass(row: Mapping[str, Any]) -> int:
    """这一行是这一趟的第几轮（`review_pass`；读不出 ⇒ 0 = 不是新形态的轮号）。"""
    got = row.get("review_pass")
    if isinstance(got, bool) or got is None:
        return 0
    try:
        return int(got)
    except (TypeError, ValueError):
        return 0


def row_sha(row: Mapping[str, Any]) -> str:
    return _text(row, "proof_sha256").lower()


def _axis(row: Mapping[str, Any]) -> str:
    """秘书给的轴（唯一来源：`verifications.ledger_axis`，不在这里另立一套）。"""
    from . import verifications as _VR

    return str(_VR.ledger_axis(row) or "")


def _signable(row: Mapping[str, Any]) -> bool:
    from . import verifications as _VR

    return bool(_VR.row_signable(row))


def fault_stands(row: Mapping[str, Any]) -> bool:
    """这一条 fault 是不是"站得住、能永久拦住这一份正文"的那一类。

    `procedural` / `style`（`NON_STANDING_FAULT_KINDS`）不是对正文的否定：既有裁定
    （2026-11-09 D3 批 2）给它们的出路是「同一份正文可以原样再送，新的一趟从 0 起算」
    —— 如果 2026-11-28 的终止符把它们也算进去，那条出路就被堵死了（`tests/
    test_fault_kind_consequences.py` 的 `test_the_same_sha_can_be_resubmitted_after_a_
    procedural_fault` 钉着）。类别只从 `v_defect.fault_kind_of` 读（唯一判据，不在这里
    另立一套）；读不出来 ⇒ 按"站得住"处理（fail-closed：拦住比放过去安全）。
    """
    try:
        from . import v_defect as _VD

        kind = str((_VD.fault_kind_of(row) or {}).get("kind") or "")
    except Exception:  # noqa: BLE001 —— 读不出类别 ⇒ 按最严的那一档（站得住）
        kind = ""
    return kind not in NON_STANDING_FAULT_KINDS


def mechanical_judgment(row: Mapping[str, Any]) -> bool:
    """这一行的判词是不是「确定性机械会审」（不是模型判定）。

    两个标记都是写侧本来就落的读数，不新增字段：

    - `review_scope == "single_round"`：登记在册的机械会审（一次送审只判一轮）；
    - `secretary_judge.source == "exhaustion_report"`：七项机械会审给的轴。

    两格都读不出（老行 / 散文支 / 夹具）⇒ `False`：那些行不是机械会审。
    """
    judge = row.get("secretary_judge")
    source = ""
    if isinstance(judge, Mapping):
        source = str(judge.get("source") or "")
    return (source == MECHANICAL_SOURCE
            or _text(row, "review_scope") == SINGLE_ROUND)


def real_judgment(row: Mapping[str, Any]) -> bool:
    """这一行是不是一次「真实判定」（模型真判过的那一轮）。

    「机械会审整组只算 1 轮」的唯一判据：同一份确定性判词复制成多行不构成多轮。
    注意它不是"机械行永远不算"—— E 这一档的 `need=1` 是业主 2026-11-17 的裁定
    （实验侧报告不承重、承重的是程序），一次机械过审就够；F / B 的 `need=3` 不受影响。

    反真空判据把它打桩成恒真，"同一份判词复制三份"必须立刻被数成 3 轮。
    """
    return not mechanical_judgment(row)


def ticket(row: Mapping[str, Any]) -> dict[str, Any]:
    """把一行台账翻成签文件 `passes` 里的一张票（`verification_id` / `at` / sha 三格必填）。

    2026-11-17 起多带三格身份：`review_call`（哪一次送审）、`review_pass`（第几轮）、
    `object_sha256`（稿的字节 sha）—— 于是签文件自己就能回答"这三票是不是同一趟"，
    不用回台账旁证。
    """
    return {
        "verification_id": _text(row, "verification_id"),
        "at": _text(row, "at"),
        "proof_sha256": _text(row, "proof_sha256"),
        "review_call": row_call(row),
        "review_pass": row.get("review_pass"),
        "object_sha256": _text(row, "object_sha256"),
        "object_path": _text(row, "object_path"),
        "round": row.get("round"),
        "verdict": _text(row, "verdict"),
        "axis": _axis(row),
    }


def _out(*, review_call: str, proof_sha256: str, need: int) -> dict[str, Any]:
    """读数的空壳（键无条件存在：读的人不必按分支猜这一格在不在）。"""
    return {
        #: 这一格查成没有（台账读不出来 ⇒ False，不是"0 次"）。
        "checked": False,
        #: 数出来的连续 clean 轮数够不够（`count >= need` 且没有 fault 终止）。
        "ok": False, "count": 0, "need": max(1, int(need or 1)),
        "review_call": str(review_call or ""), "proof_sha256": str(proof_sha256 or ""),
        "passes": [], "legacy": False, "counted_by": "", "legacy_rows": 0,
        #: 2026-11-28：判定主体（秘书断言）与计数单位（同一份正文、按时间跨送审）。
        "decided_by": "", "count_unit": "", "unit_manuscript": "",
        "crossed_calls": 0, "calls": [], "anchor_is_last": True,
        #: 终止计数的那一条 fault（空 dict = 没有 fault）。带文件 / 时刻 / 台账行号 /
        #: `defect_step` / findings：发签被它拦住时，这几格就是"打回给作者"的材料。
        "fault": {}, "faults": 0,
        #: 程序性 / 文风 fault 的条数（不是对正文的判定：打断连续但不永久拦住，只作读数）。
        "non_standing_faults": 0,
        #: 同一份正文里「机械会审」的行数（整组只算 1 轮，多出来的只作读数）。
        "mechanical_rows": 0,
        #: 同号重放的条数（不增加计数，只作读数）。
        "replayed": 0,
        #: 这一组停在哪（空串 = 没停，1..need 齐了）：`fault` / `not_signable` /
        #: `missing_pass` / `no_call` / `single_round` / `not_real_judgment` /
        #: `anchor_not_clean`。
        "terminated": "",
        "why": "",
    }
