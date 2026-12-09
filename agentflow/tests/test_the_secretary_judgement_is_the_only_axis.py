# -*- coding: utf-8 -*-
"""B3 判据：判「措辞建议算不算毛病」的轴只有 V 秘书那一问，代码不替它分类。

## 业主口径（2026-12-09，逐字）

    「措辞建议看 V 秘书的理解，不钉死定性」

所以这一组不钉"style 级 finding 算不算缺陷"这条定义，只钉三件事：

1. 同一份稿、同一批 style 级建议，秘书判 `没问题` ⇒ 这一轮算 clean 的那一票、
   可以攒够门槛签发（不被 "findings 非空" 或 finding 的 `level` 卡住）；
2. 秘书判 `有缺陷要指出` ⇒ 不签（现状保持）；
3. 反真空：把"秘书判断"这一轴绕过去（改成按 finding 的 `level` 自动判）⇒ 第 1 条
   必须变红。

## 另一根轴：`style` 在不签发时不是"必须改"

秘书判 `fault` 且 `fault_kind=style` 时：不签（现状），但同一份正文可以原样再送
（`_rejection_stands` 不锁 sha），报告层面的待改项 `requires_rewrite=False`。
这一条与上面三条一起，才说明"不签发"不等于"必须改"。
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from agentflow import sign_counting as SC
from agentflow import v_defect as VD
from agentflow import verifications as VR
from agentflow.agent_v.core import _rejection_stands

MS = "manuscripts/B/b-proof-000900.md"
SHA = "c" * 64


def _rows(ws: pathlib.Path, *, n: int, axis: str, fault_kind: str = "",
          advisory: str = "", levels: tuple[str, ...] = ("warning",),
          call: str = "callclean") -> list[dict[str, Any]]:
    """同一趟送审的 n 轮（`review_pass=1..n`）；findings 是 style 级的建议。"""
    findings = []
    if levels:
        findings = [{"step": 3, "level": lv, "detail": "夹具：这一处措辞可以更好"}
                    for lv in levels]
    rows = []
    for i in range(1, n + 1):
        rows.append({
            "verification_id": f"v-{i:06d}",
            "statement_id": "000900", "stmt_id": "000900",
            "verifier": "agent-V-V1",
            "verdict": ("有毛病" if axis == "fault" else "成立"),
            # style / procedural 不是"指到证明的某一步"的缺陷：写 defect_step 会让
            # `fault_kind_of` 的写侧护栏把它折回 math（那条护栏只该拦"带着数学证据
            # 却被标成文风"的行，不该逼着每一条文风建议都指一步）。
            "defect_step": (3 if (axis == "fault"
                                  and fault_kind not in ("style", "procedural"))
                            else None),
            "quote": "",
            "why": "判据夹具：V 的回复里带了几条措辞建议",
            "findings": findings,
            "unresolved_errors": 0,
            "citation_checks": [],
            "proof_sha256": SHA, "proof_chars": 128,
            "round": i,
            "review_pass": i, "review_call": call,
            "manuscript": MS,
            "at": f"2026-12-09T09:{i:02d}:00+08:00",
            "secretary_judge": {
                "axis": axis, "checked": True, "decision": "",
                "fault_kind": fault_kind, "fault_cause": "", "report_gap": "",
                "advisory_kind": (advisory if axis == "clean" else ""),
            },
        })
    path = ws / "verifications" / "000900.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                    encoding="utf-8", newline="\n")
    return rows


def test_a_clean_secretary_verdict_signs_even_with_style_suggestions(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """①：同一批 style 级建议，秘书判 `没问题` ⇒ 攒够门槛、可签发；建议的类别仍被记录。"""
    need = int(VR.SIGN_STREAK_NEED)
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    rows = _rows(ws, n=need, axis="clean", advisory="style",
                 levels=("warning", "info"))

    got = SC.count_manuscript_history(ws, manuscript=MS, proof_sha256=SHA, need=need)
    assert got["ok"] is True, (
        "秘书判「没问题」时，style 级建议 / findings 非空仍把这一签卡住了", got)
    assert got["count"] == need, got
    for row in rows:
        reading = VD.vote_reading(row)
        assert reading["vote"] is True, reading
        assert reading["why"] == "clean", reading
        # 判没问题的那一轮，建议的性质仍可追溯（不写进 fault_kind，写进 advisory_kind）。
        assert reading["advisory_kind"] == "style", reading

    # ②：同一批建议、秘书判 `有缺陷要指出`（math）⇒ 不签（现状保持）。
    ws2 = tmp_path / "ws2"
    ws2.mkdir(parents=True)
    _rows(ws2, n=need, axis="fault", fault_kind="math")
    got2 = SC.count_manuscript_history(ws2, manuscript=MS, proof_sha256=SHA, need=need)
    assert got2["ok"] is False, ("秘书判有缺陷却签得下去", got2)
    assert got2.get("fault"), got2

    # ③ 反真空：把轴绕过去、改成按 finding 的 level 自动判 ⇒ 第 ① 条必须变红。
    def _by_level(row: Any) -> str:
        levels = {str(f.get("level") or "") for f in (row.get("findings") or [])
                  if isinstance(f, dict)}
        return "fault" if ({"error", "warning"} & levels) else "clean"

    monkeypatch.setattr(VR, "ledger_axis", _by_level)
    got3 = SC.count_manuscript_history(ws, manuscript=MS, proof_sha256=SHA, need=need)
    assert got3["ok"] is False, (
        "把秘书那一轴换成按 level 自动判之后这一签仍然签得下去 ⇒ "
        "这一组量的不是秘书的判断", got3)


def test_a_style_fault_withholds_the_sign_but_is_not_a_must_fix(
        tmp_path: pathlib.Path) -> None:
    """`style` fault：不签（现状），但同一份正文可原样再送、待改项不要求改稿。"""
    need = int(VR.SIGN_STREAK_NEED)
    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    _rows(ws, n=need, axis="fault", fault_kind="style")

    got = SC.count_manuscript_history(ws, manuscript=MS, proof_sha256=SHA, need=need)
    assert got["ok"] is False, got

    # 同一份正文（同 sha）可以原样再送：style / procedural 不锁 sha。
    assert _rejection_stands({"state": "rejected"}, fault_kind="style") is False
    assert _rejection_stands({"state": "rejected"}, fault_kind="math") is True

    # 报告层面的待改项：待改的是 V 的报告，不是这份证明（requires_rewrite=False）。
    fix = VD.report_fix_list(ws, statement_id="000900")
    assert fix.get("checked") is True, fix
    assert fix.get("items"), fix
    for one in fix["items"]:
        assert one["kind"] == "style", one
        assert one["requires_rewrite"] is False, one


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
