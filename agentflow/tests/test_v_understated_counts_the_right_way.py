"""V 的"低报缺陷"按哪一头算（2026-12-08 业主裁定：把判据改对）。

真机 `my-research-1` 的现场：V 十次指出"这一步写反了 / 这条依赖没登记"，
秘书判词原话也是"该回复逐条指出…属于证明链本身的错误"，`basis` 里逐字引着
V 的 `"verdict": "有毛病"` —— 旧判据（`decision == "有缺陷要指出"` 就记 V 一次）
把这十次全记成"V 低报"，与它自己的类目释义（"V 称未找到实质缺陷"）正好相反。

这一组把两头钉住：

a：回复指出了缺陷（decision=有缺陷要指出，台账也记着毛病）⇒ 不记 V；
b：回复判没问题、而台账那一行本来就记着毛病 ⇒ 记 V 一次（真低报）；
c：回复判没问题、台账也是"成立" ⇒ 不记（没有"该说没说"的证据）。
"""

from __future__ import annotations

import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import errorstats as ES  # noqa: E402

CATEGORY = "verdict_understated"


def _scene(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    """建一个最小工作区：只放 `out/secretary/V.jsonl`（errorstats 读的那一格）。"""
    root = tmp_path / "ws"
    (root / "out" / "secretary").mkdir(parents=True)
    lines = [json.dumps(r, ensure_ascii=False) for r in rows]
    (root / "out" / "secretary" / "V.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return root


def _row(decision: str, *, ledger_verdict: str, defect_step, seq: int = 1) -> dict:
    return {
        "at": "2026-12-08T19:26:27+08:00",
        "role": "V",
        "seq": seq,
        "decision": decision,
        "reason": "夹具：秘书对 V 回复的判词",
        "basis": ['v_reply: "verdict": "有毛病"'],
        "before": json.dumps({"ledger_row": {"verdict": ledger_verdict,
                                             "defect_step": defect_step}},
                             ensure_ascii=False),
        "target": {"judge": "v_reply_defect"},
    }


def _count(root: pathlib.Path) -> int:
    """V 在 `verdict_understated` 这一格上的计数（读模型自己给的 `by_role`）。"""
    by_role = ES.error_action_stats(str(root)).as_dict().get("by_role") or {}
    per_role = by_role.get("V")
    if not isinstance(per_role, dict):
        return 0
    return int(per_role.get(CATEGORY, 0) or 0)


def test_a_a_reply_that_points_out_the_defect_is_not_counted_as_understated(
        tmp_path: pathlib.Path) -> None:
    """a：V 说了"有毛病"、台账也记着毛病 ⇒ 这是它干对了，不许记成低报。"""
    root = _scene(tmp_path, [_row("有缺陷要指出", ledger_verdict="有毛病", defect_step=6)])
    assert _count(root) == 0


def test_b_a_clean_reply_over_a_known_defect_is_the_real_understatement(
        tmp_path: pathlib.Path) -> None:
    """b：V 判"没问题"、台账那一行却记着毛病 ⇒ 这才叫"该说没说"。"""
    root = _scene(tmp_path, [_row("没问题", ledger_verdict="有毛病", defect_step=3)])
    assert _count(root) == 1


def test_c_a_clean_reply_over_a_clean_ledger_is_not_an_understatement(
        tmp_path: pathlib.Path) -> None:
    """c：V 判"没问题"、台账也是"成立" ⇒ 没有"该说没说"的证据，不记。"""
    root = _scene(tmp_path, [_row("没问题", ledger_verdict="成立", defect_step=None)])
    assert _count(root) == 0
