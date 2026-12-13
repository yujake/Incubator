# -*- coding: utf-8 -*-
"""收工读数在「放弃稿 + 未完工稿」同时在场时的两条演练（业主 2026-12-04 裁定）。

## 语义（设计原文，不是我加的）

- 重送义务绑在「命题 + 被审正文 sha」上；关闭条件只有两条：同一命题出现更新的干净
  「成立」行，或命题被明确放弃（`obligations.py` 三族义务）。
- 产出侧不许在还有稿没做完时收工（`agent_f/delivery.py::unfinished_manuscripts`
  的 finish_gate：「还有 N 条成果没签、也没被明确放弃 ⇒ 不许静默收工」）。
- `finish` 与 `abandon` 都是终态（`attack_tools.py:599`）。

## 两条演练

A 盘上同时有「放弃稿无签」与「未完工稿无签」⇒ 想收工「会」触发重送义务，
  但触发它的只能是那份「没做完」的稿；放弃那份不进 `open_owed`（进 `settled`）。
  这一条是反真空：不能因为加了口径就把所有义务都读没了。

B 盘上同时有「放弃稿无签」与「已完工（有签）稿」⇒ 想收工「不触发」重送义务，
  且不产生任何指向那份放弃稿的误导性读数：`open_owed` 空、gate 不拦、
  `delivery_risk` 里没有"还开着"那种话。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import closing as CL  # noqa: E402
from agentflow import obligations as OBL  # noqa: E402
from agentflow import store as ST  # noqa: E402

_DEAD = "000530"          # 放弃稿（无签）
_LIVE = "000571"          # 未完工稿（无签）
_DONE = "000600"          # 已完工（有签）稿
_SHA = "2b5585f19fbfa56" * 4


def _ws(tmp_path: pathlib.Path, *, rows: dict[str, str],
        items: list[tuple[str, str, str]]) -> ST.Store:
    """`rows`：命题号 → status；`items`：[(task_id, 命题号, item_state)]。"""
    st = ST.Store(tmp_path / "ws")
    st.init()
    with st.tx("statements", actor="test", note="fixture") as tx:
        for sid, status in rows.items():
            tx.upsert("statements", {
                "stmt_id": sid, "kind": "lemma", "label": f"lem:{sid}",
                "status": status, "statement_full": "夹具命题", "origin": "own_result",
                "quote_verified": False,
                "quote_reason": ("夹具" if status != "abandoned"
                                 else "abandoned@2026-12-04T12:11:41+08:00@夹具：前提面有洞")})
    with st.tx("tasks", actor="test", note="fixture") as tx:
        for tid, sid, state in items:
            tx.upsert("tasks", {
                "task_id": tid, "role": "F", "kind": "notice", "status": "pending",
                "item_state": state, "item_close": "", "parent_task_id": "t-000001",
                "action": "v-resubmit", "expects": "work",
                "seen_by": "F", "seen_step": 3,
                "input_key": f"{OBL.RESUBMIT_PREFIX}{sid}@{_SHA}",
                "created_at": "2026-12-04T11:00:00+08:00"})
    return st


def _read(st: ST.Store) -> dict:
    return CL.v_sign_obligations_reading(st, str(st.root))


def test_a_an_unfinished_manuscript_still_owes_while_the_abandoned_one_does_not(tmp_path):
    st = _ws(tmp_path,
             rows={_DEAD: "abandoned", _LIVE: "active"},
             items=[("t-000556", _DEAD, "seen"), ("t-000614", _LIVE, "seen")])
    got = _read(st)
    owed = [e["task_id"] for e in got["open_owed"]]
    assert owed == ["t-000614"], got["open_owed"]          # 只有没做完的那条欠
    assert got["gate"]["blocker"] is True, got["gate"]     # 收工仍该被拦（有一条真欠账）
    settled = [e for e in got["settled"] if e.get("matched_by") == "statement_terminal"]
    assert [e["task_id"] for e in settled] == ["t-000556"], got["settled"]
    # 交付风险里点名的是那条真欠账，不是放弃那条
    risk = "；".join(got["delivery_risk"])
    assert "t-000614" in risk and "t-000556" not in risk, risk


def test_b_an_abandoned_manuscript_with_a_finished_one_blocks_nothing(tmp_path):
    st = _ws(tmp_path,
             rows={_DEAD: "abandoned", _DONE: "active"},
             items=[("t-000556", _DEAD, "seen")])     # 已完工那条没有开口项（有签 ⇒ 已收口）
    got = _read(st)
    assert got["open_owed"] == [], got["open_owed"]
    assert got["gate"]["blocker"] is False, got["gate"]
    assert got["gate"]["state"] == "pass", got["gate"]
    assert got["delivery_risk"] == [], got["delivery_risk"]   # 不许有"还开着"那种误导性话
    assert got["sign_without_row"] == [] and got["voided_while_owed"] == [], got


def test_c_the_settled_bucket_says_why_not_just_drops_the_item(tmp_path):
    st = _ws(tmp_path, rows={_DEAD: "abandoned"}, items=[("t-000556", _DEAD, "seen")])
    got = _read(st)
    entry = next(e for e in got["settled"] if e.get("matched_by") == "statement_terminal")
    assert "终态" in str(entry["why"]) or "abandoned" in str(entry["why"]), entry
    assert "随命题结束" in str(entry["why"]), entry


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
