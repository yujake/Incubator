# -*- coding: utf-8 -*-
"""S5：继承依赖面里的未签概念，每次开跑自愈都要认出并开补证工作项（幂等）。"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import schema as S  # noqa: E402
from agentflow import selfheal as SH  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools.conductor_tools import conductor_for, reset_cache  # noqa: E402
from inherit_signs import make_concept_row  # noqa: E402


def _ws(tmp_path: pathlib.Path) -> Store:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id="t-000001", role="M", action="run", called_by="user",
            status="running", detail="顶层那一趟", started_at="2026-12-19T17:00:00+08:00",
        ).to_dict())
    with st.tx("statements", actor="fixture") as tx:
        for row in (make_concept_row("000001", label="继承来的未签概念", reviewed=False),
                    make_concept_row("000002", label="审过的好概念", reviewed=True)):
            tx.upsert("statements", S.Statement(
                **{k: v for k, v in row.items()
                   if k in S.Statement.__dataclass_fields__}).to_dict())
    return st


def _s5(out: dict) -> dict:
    return next(c for c in out["classes"] if c["class"] == "S5")


def test_s5_opens_one_dispatch_item_for_unsigned_concept_and_is_idempotent(tmp_path):
    st = _ws(tmp_path)
    dry = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=False)
    s5d = _s5(dry)
    assert s5d["counts"]["healed"] == 1 and s5d["counts"]["nothing"] == 0, s5d
    assert [r for r in st.rows("tasks") if str(r.get("input_key") or "").startswith(
        "selfheal:concept-proof@")] == [], "dry-run 不许开项"

    out = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s5 = _s5(out)
    assert s5["counts"]["healed"] == 1, s5
    items = [r for r in st.rows("tasks") if str(r.get("input_key") or "") ==
             "selfheal:concept-proof@000001"]
    assert len(items) == 1, items
    assert items[0]["parent_task_id"] == "t-000001", items[0]
    assert items[0]["expects"] == "work" and items[0]["role"] == "M", items[0]
    assert "000002" not in str(items[0].get("summary") or ""), items[0]

    again = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s5b = _s5(again)
    assert s5b["counts"]["healed"] == 0 and s5b["counts"]["nothing"] == 1, s5b
    assert len([r for r in st.rows("tasks") if str(r.get("input_key") or "") ==
                "selfheal:concept-proof@000001"]) == 1


def test_s5_also_flags_reviewed_concept_whose_proof_is_unsigned(tmp_path):
    """bits.reviewed=true 但 proof_text 未获 V 签的继承概念也须补证（2026-12-20）。"""
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id="t-000001", role="M", action="run", called_by="user",
            status="running", detail="顶层那一趟", started_at="2026-12-20T08:00:00+08:00",
        ).to_dict())
    with st.tx("statements", actor="fixture") as tx:
        row = make_concept_row("000003", label="自报审过但证明未签", reviewed=True)
        row["proof_text"] = "这段良定义证明没有 V 签，也没有 manuscript 载体。"
        tx.upsert("statements", S.Statement(
            **{k: v for k, v in row.items()
               if k in S.Statement.__dataclass_fields__}).to_dict())
    out = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s5 = _s5(out)
    assert s5["counts"]["healed"] == 1, s5
    items = [r for r in st.rows("tasks") if str(r.get("input_key") or "") ==
             "selfheal:concept-proof@000003"]
    assert len(items) == 1, items
    assert "000003" in str(items[0].get("detail") or ""), items[0]
