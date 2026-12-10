# -*- coding: utf-8 -*-
"""登记那一刻把「哪个实例」写成实例级绝对编码：概念 / 命题才归得到人。

## 现场（2026-12-05 `projects/task-flt-1` → 2026-12-10 D6 / R2）

137 条概念的 `statements.created_by` 全是 `secretary-B`（角色级）⇒

- `obligations._statement_registrar` 逐字回：「登记者是 'secretary-B'（角色级）⇒ 没有实例标签
  （不拿角色桶当收件实例）」⇒ b-register 义务只能按角色地址留在板上；
- `agent_loop._statement_submitter`（没有稿的概念的归属）也读同一格 ⇒ 全部
  `attribution_unknown`。

2026-12-05 的修法写 `agent-B-<实例>`（actor 名）只是把「读不出」换成「读得出一个会重名的
名字」—— 两个父各自名下的第二个 B 都叫 `B2`。D6 / R2 的口径是实例级绝对编码
（名册项出生号，`identity.absolute_identity`），角色级 actor 另存 `created_by_role`。

## 判据

a 带实例的秘书写出来的 actor 仍是实例级（`agent-B-B1`），不带实例仍是角色级（`secretary-B`）；
b 绑了台账号 + 名册的秘书写进 `statements` 的 `created_by` = 名册项出生号，
  `created_by_role` = `secretary-B`（两格分开）；
c `obligations._statement_registrar` 读得出那个实例（地址与身份两格）；
d 反真空：老行（`secretary-B`）与 actor 名（`agent-B-B1`）都读不出实例 ——
  unknown，不拿角色名兜底。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import obligations as OBL  # noqa: E402
from agentflow import secretary as SEC  # noqa: E402
from agentflow import store as ST  # noqa: E402
from agentflow.secretary import Secretary  # noqa: E402
from agentflow.tools.conductor_tools import conductor_for  # noqa: E402

TS = "2026-12-10T10:00:00+08:00"
PARENT = "t-root"


def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _b_instance(st: ST.Store, *, name: str, task_id: str = "") -> str:
    """造一个 B 实例：台账行 + 父名册登记（出生号 = 这一号）。返回它的台账号。"""
    from agentflow.conductor import Conductor

    cond = conductor_for(st)
    tid = task_id or Conductor._write_new_row(cond, {
        "task_id": "", "role": "B", "action": "", "called_by": "M",
        "parent_task_id": PARENT, "depth": 2, "input_key": f"@t:B:{name}",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": name, "detail": "夹具", "error": None, "started_at": TS,
        "ended_at": None, "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:d6")
    if cond.roster_sink is None and cond.secretary is None:
        cond.roster_sink = SEC.Secretary("M", root=st.root, store=st, enable_model=False)
    reg = cond._register_roster(task_id=tid, role="B", owner=PARENT,
                                meta={"name": name, "brief": f"夹具：{name}",
                                      "task": "夹具：收录一份稿"})
    assert str(reg.get("state") or "") == "written", reg
    return tid


def _secretary(st: ST.Store, *, task_id: str = "", instance: str = "") -> Secretary:
    sec = Secretary("B", root=st.root, store=st, instance=instance, enable_model=False)
    if task_id:
        sec.bind_task(task_id, mark_alive=False)
    return sec


def _record(sec: Secretary, *, label: str = "夹具概念") -> dict:
    return sec.record_statement({"kind": "concept", "label": label,
                                 "statement_full": "夹具：这一条概念的良定义。",
                                 "origin": "own_result", "self_authored": True,
                                 "quote_verified": None,
                                 "quote_reason": "夹具：自产概念"}, role="B")


def _row(st: ST.Store) -> dict:
    rows = [dict(r) for r in st.rows("statements")]
    assert len(rows) == 1, rows
    return rows[0]


def _concept_row(stmt_id: str, *, created_by: str, created_by_role: str = "") -> dict:
    return {"stmt_id": stmt_id, "kind": "concept", "label": f"concept:{stmt_id}",
            "status": "active", "statement_full": "夹具概念", "origin": "external_lit",
            "source_lit_id": "000001", "quote_verified": False, "quote_reason": "夹具",
            "created_by": created_by, "created_by_role": created_by_role}


def test_a_the_secretary_actor_carries_the_instance_when_it_knows_one(tmp_path):
    st = _ws(tmp_path)
    plain = Secretary("B", root=str(st.root), store=st)
    named = Secretary("B", root=str(st.root), store=st, instance="B1")
    assert plain.write_actor == "secretary-B", plain.write_actor
    assert named.write_actor == "agent-B-B1", named.write_actor


def test_b_the_row_written_through_the_secretary_carries_the_instance_code(tmp_path):
    st = _ws(tmp_path)
    code = _b_instance(st, name="B1")
    sec = _secretary(st, task_id=code, instance="B1")
    got = _record(sec)
    assert got.get("checked") and got.get("created"), got
    row = _row(st)
    # 身份：名册项出生号（不是角色名、不是 actor 名）。
    assert row["created_by"] == code, row
    # 角色级那一份另存一格（改前那一格的值原样留在那里）。
    assert row["created_by_role"] == "secretary-B", row


def test_c_the_registration_instance_reading_sees_it(tmp_path):
    st = _ws(tmp_path)
    code = _b_instance(st, name="B1")
    sec = _secretary(st, task_id=code, instance="B1")
    assert _record(sec).get("created"), "夹具没写成"
    sid = str(_row(st)["stmt_id"])
    got = OBL._statement_registrar(st, sid)
    assert got["checked"] is True, got
    assert got["instance_code"] == code, got
    # 地址（名册名）也读得到：板项行 `Task.instance` 用的是这一格。
    assert got["instance"] == "B1", got
    assert got["created_by_role"] == "secretary-B", got


def test_d_a_role_level_row_reads_no_instance_and_no_code(tmp_path):
    """d 反真空：老行（角色级 created_by）与 actor 名都读不出实例，不猜一个。"""
    st = _ws(tmp_path)
    with st.tx("statements", actor="secretary-B", note="fixture") as tx:
        tx.upsert("statements", _concept_row("000005", created_by="secretary-B"))
        tx.upsert("statements", _concept_row("000006", created_by="agent-B-B1"))
    for sid in ("000005", "000006"):
        got = OBL._statement_registrar(st, sid)
        assert got["instance"] == "" and got["instance_code"] == "", got
        assert "不是实例级绝对编码" in str(got.get("why")), got


if __name__ == "__main__":
    raise pytest.main([__file__, "-q"])
