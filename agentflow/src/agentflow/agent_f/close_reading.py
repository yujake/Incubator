# -*- coding: utf-8 -*-
"""收工那一趟的逐条读数（从 `agent_f/step.py` 搬出；入口按名字回引）。

为什么单独成文件：`step.py` 顶在 800 行软基线上（业主口径：不许抬体量软基线）⇒
把这一段搬出来。调用点、返回形状一个字没变：`_Step._close_reading` 仍是薄壳，
`step` 里的四处收工出口与 `out` 的逐格复制都读同一份 `_CLOSE_KEYS`。

## 它回答什么

收工的四条出口（终态 / 连续无进展 / 轮数用尽 / 没有可推进的子目标）都走这里：
把「还有哪些成果没签」逐条点名、把出路（举例）与它自己的留痕一并带出去，
未签且没有处置时把这一句写进 `reason` —— 收工这件事不能只剩一句"停"。
"""
from __future__ import annotations

from typing import Any, Mapping

#: 收工读数里要原样带出去的那几格（键名与 `agent_f/delivery.py` 的 `summary` 同一份）。
#:
#: 最后三格是 2026-11-11（业主裁定 ①「F侧报告收工时自动提交其名下未提交的V签稿」）：
#: 收工那一趟由 :func:`close_reading` 现读写进 `tasks.artifacts`；推进轮次里它们读的是
#: 「有稿、签还没到」的逐条（INV7：等签的稿不许被读成「没有可提交的」）。
_CLOSE_KEYS: tuple[str, ...] = (
    "total", "signed_count", "pending_count", "unsigned_count",
    "proof_count", "proof_output_count", "proof_statements", "draft_count",
    "abandoned_count", "abandoned_statements",
    "unfinished", "unfinished_count", "trail", "trail_required",
    "legal_exits", "exits_note", "legal_stop", "is_failure", "close_problems",
    "coverage", "coverage_reading", "coverage_ratio", "coverage_why",
    "auto_submitted", "auto_submitted_count", "still_unsubmitted",
)


def close_reading(step: Any, out: dict, row: Mapping[str, Any]) -> dict:
    """收工那一趟的逐条读数（业主 2026-11-02：「不许静默收工」）。

    详见模块 docstring。`step` 是 `_Step` 的实例（要 `_delivery_reading` /
    `_auto_submit_signed` / `store` / `cfg`）。
    """
    from . import delivery as _DL

    try:
        got = step._delivery_reading(row)
    except Exception as exc:  # noqa: BLE001 - 收工读数坏了不许把"停"也带走
        got = _DL.empty_reading(
            f"收工读数没跑成（{type(exc).__name__}: {exc}）⇒ 未签的那些没查成")
    # ---- 收工自动提交（业主 2026-11-11 裁定 ①）-----------------------------
    #
    # 位置在交差读数之后、逐格复制之前：三格进 `_CLOSE_KEYS` 的同一排，
    # 而完整的候选级读数另挂一份在 `out["auto_submit"]`（`still_unsubmitted`
    # 里每条都带 `state` / `why` / 两个 sha）。
    try:
        auto = step._auto_submit_signed(row)
    except Exception as exc:  # noqa: BLE001 - 自动提交坏了不许把"停"也带走
        auto = {"checked": False, "auto_submitted": [], "auto_submitted_count": 0,
                "still_unsubmitted": [], "why": (
                    f"收工自动提交没跑成（{type(exc).__name__}: {exc}）"
                    " ⇒ 这一趟没有提交（不是「没有要提交的」）")}
    got["auto_submitted"] = [dict(x) for x in (auto.get("auto_submitted") or [])]
    got["auto_submitted_count"] = int(auto.get("auto_submitted_count") or 0)
    got["still_unsubmitted"] = [dict(x) for x in (auto.get("still_unsubmitted") or [])]
    got["auto_submit_checked"] = bool(auto.get("checked"))
    got["auto_submit_why"] = str(auto.get("why") or "")
    out["auto_submit"] = dict(auto)
    if got["auto_submitted_count"]:
        out["reason"] = (str(out.get("reason") or "").rstrip()
                         + "；收工自动提交：这一趟真写进 `tasks.artifacts` 的拿签稿 "
                         + "、".join(
                             f"mss:{x.get('manuscript_id')}"
                             f"（正文 sha {str(x.get('body_sha') or '')[:12]}…）"
                             for x in got["auto_submitted"][:8])
                         + f" 共 {got['auto_submitted_count']} 份")
    blocked = [x for x in got["still_unsubmitted"]
               if str(x.get("state") or "") in
               ("body_changed_after_sign", "ambiguous_path", "write_failed",
                "sign_unbacked")]
    if blocked:
        out["reason"] = (str(out.get("reason") or "").rstrip()
                         + "；有拿签稿没提交（逐条）："
                         + "；".join(str(x.get("why") or x.get("state") or "")
                                    for x in blocked[:5])
                         + (f" 等 {len(blocked)} 条" if len(blocked) > 5 else ""))
    out["delivery"] = got
    out["delivered"] = bool(got.get("delivered"))
    for key in _CLOSE_KEYS:
        out[key] = got.get(key)
    out["delivery_state_plan"] = str(got.get("state") or "")
    out["delivery_label_plan"] = str(got.get("state_label") or "")
    out["self_assessment"] = dict(got.get("self_assessment") or {})
    problems = [str(x) for x in (got.get("close_problems") or [])]
    if problems:
        out["reason"] = (str(out.get("reason") or "").rstrip()
                         + "；收工读数（逐条）：" + "；".join(problems))
    # 未签成果逐条点名（收工说明里也要点得到，不只在结构化读数里）
    open_rows = [dict(x) for x in (got.get("unfinished") or [])]
    if open_rows:
        out["reason"] = (str(out.get("reason") or "").rstrip()
                         + "；未签成果（逐条）："
                         + "、".join(
                             str(o.get("output_id") or f"stmt:{o.get('statement_id')}")
                             + (f"（手稿 {o.get('manuscript')}）" if o.get("manuscript") else "")
                             + f"[{o.get('claim_label')}]" for o in open_rows[:8])
                         + f" 共 {len(open_rows)} 条")
    return out
