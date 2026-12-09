# -*- coding: utf-8 -*-
"""V 回复那一问的答案 → 写侧四格（从 `secretary_sign.py` 逐字搬出）。

为什么单独成文件：`secretary_sign.py` 顶在 800 行软基线上，业主口径是「不许抬
体量软基线」⇒ 把这一件纯函数搬出来。它是写侧分类的第一半：零 IO、不碰模型，
只把 `decision` / `defect_kind` / `report_gap` / `reason` 翻成 `axis` /
`fault_kind` / `fault_cause` / `report_gap`。第二半（写行处的护栏与兜底）仍在
`agent_v/core.py` 的 `_write_fault_cell`。

函数体与 docstring 一个字没改：`secretary_sign` 在原位按名字回引，公开面不变
（`temp/closeE/probe_equiv.py` 按 AST 逐名对拍）。
"""

from __future__ import annotations

from typing import Any

from .secretary_vocab import V_REPLY_AXIS


def v_reply_fault_reading(*, decision: str, defect_kind: Any = "",
                          report_gap: Any = "", reason: Any = "",
                          advisory_kind: Any = "") -> dict[str, Any]:
    """把 `v_reply_defect` 那一问的答案读成 `(axis, fault_kind, fault_cause, report_gap, advisory_kind)`。

    这是写侧分类的第一半（纯函数，零 IO、不碰模型）：秘书那一问的
    `decision` / `defect_kind` / `report_gap` / `advisory_kind` 四格 + 它自己的 `reason`，
    在这里翻译成台账 `secretary_judge` 格里要落的那几个键。第二半（写行处的护栏与兜底）
    在 `agent_v/core.py` 的 `_write_fault_cell`：那里才拿得到 findings / defect_step。

    判据（与 D3 §3.1 / §5.3 逐条对得上）：

    1. `decision` 不在两档词表里（`判不了` / 空 / 别的写法）⇒ `axis=""`：那不是一种
       结论（"没有判不了"这条纪律），四个类别格全部留空，由调用方按"没查成"处置。
    2. `decision=没问题` ⇒ `axis="clean"`、`kind=""`；`report_gap` 非空时
       `cause="report_gap"`（报告质量读数，不影响投票）。模型若同时给了 `defect_kind`
       ⇒ 不采信（clean 行带 kind 是自相矛盾行；`is_a_vote` 会 fail-closed 把它吞掉，
       所以归一必须在写侧做 —— D3 §5.3）。
       `advisory_kind` 只在这一支收：它是"判没问题的那一轮里，回复中的措辞 / 记号 /
       排版建议属于哪一类"的读数（2026-12-09 业主口径：措辞建议看 V 秘书的理解，不钉死
       定性）。取 `verifications.FAULT_KINDS` 里的四类；词表外一律留空。它不挡签、
       不改轴、不进 `fault_kind`。
    3. `decision=有缺陷要指出` ⇒ `axis="fault"`，`kind` 只认
       `verifications.FAULT_KINDS` 里的四类；不认识的写法一律留空（写行处按 `math`
       兜底 —— 缺 kind 的新行不许静默解锁，D3 §5.3）。这一支 `advisory_kind` 恒空。
    4. `defect_kind="report_gap"`（模型把"只缺反例尝试记录"写进这一格）⇒ 归到
       `kind=""`、`cause="report_gap"`：它不是缺陷。`axis` 这里仍是 `fault`，
       由写行处（拿到 findings / defect_step 之后）决定要不要翻成 clean ——
       只有"没有数学证据"时才翻（护栏只许往更严的方向折）。
    5. `kind="procedural"` ⇒ `cause="self_declared"`（V 自己说没逐行验证）；
       其余类别 `cause=""`。

    返回键固定五个，每一行都写：`fault_kind` / `advisory_kind` 可以为空串、
    `fault_cause` 可以为空串，但键必须在 —— 键在不在是"新行 / 老行"的唯一分界
    （`verifications.fault_kind_of` 读的就是它）。
    """
    from . import verifications as _VR   # 惰性：词表本体只有一处（`FAULT_KINDS`）

    out: dict[str, Any] = {
        "axis": "", "fault_kind": "", "fault_cause": "", "report_gap": "",
        "advisory_kind": "",
    }
    gap = str(report_gap or "").strip()
    kind = str(defect_kind or "").strip()
    advisory = str(advisory_kind or "").strip()
    axis = V_REPLY_AXIS.get(str(decision or "").strip(), "")
    if axis == "clean":
        out.update(axis="clean", fault_kind="",
                   advisory_kind=(advisory if advisory in _VR.FAULT_KINDS else ""),
                   fault_cause=("report_gap" if gap else ""), report_gap=gap)
        return out
    if axis != "fault":
        # 词表外（`判不了` / 空串 / 历史写法）：不是一种结论 ⇒ 没有轴、没有类别。
        return out
    if kind == "report_gap":
        # 模型把"只缺反例尝试记录"写进 kind（批 1 的旧写法）：按裁定 ① 归到 cause。
        out.update(axis="fault", fault_kind="", fault_cause="report_gap",
                   report_gap=(gap or str(reason or "").strip()))
        return out
    if kind not in _VR.FAULT_KINDS:
        # 不认识的写法 / 没给：kind 留空，写行处按 math 兜底（缺 kind 的新行不许静默解锁）。
        kind = ""
    cause = "self_declared" if kind == "procedural" else ""
    out.update(axis="fault", fault_kind=kind, fault_cause=cause, report_gap=gap)
    return out
