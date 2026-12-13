# -*- coding: utf-8 -*-
"""判据（未落名册的父不是树根）：名册漏接的那个子代理不许被抬成 d1 上的「第二个 M」。

## 事故形态（真机 my-research-1，08:2x 的名册页）

`t-001032` 在台账里是 `role=B`、`parent_task_id=t-000002`，但 `t-000002` 的
`out/roster/t-000002.jsonl` 里没有任何一项接过它（名册登记被 `reuse+want_name`
受控拒绝，见 `out/roster/refusals/t-000002.jsonl`）。它自己却派过三个 V，
于是盘上有它自己的一份 `out/roster/t-001032.jsonl`。改前 `roster_face` 的根判定是
「没有谁接过这个 owner」⇒ `t-001032` 进 `roots`，而根的两格又被
`_roster_root_identity` 补成主控 ⇒ 页面在 d1 上画出第二个 `M`，与同一页
`unplaced` 里那句「父 t-000002、角色 B」自相矛盾。

## 这一条钉什么

- 有父、却没有任何名册项接过的 owner：挂回台账父的节点下，`role` 取台账（B），
  不补 M；它的子树照旧展开（节点总数不变，只换父）。
- 它仍然出现在 `unplaced` 里（"名册漏了它"这件事不许因为换了个位置就消失）。

## 反真空（两端）

- 把它的 `parent_task_id` 清空（真的没有父）⇒ 它必须是根、必须补成 M。
  只做前一半的修法会把"真顶趟"也压到别人下面，这一端会红。

盘上判据（`agentflow/tests/` 被 .gitignore 忽略，但文件留在盘上）。
"""
from __future__ import annotations

import pathlib
from typing import Any

from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.webui import readers as R

BR = "2026-12-09T07:16:45+08:00"


def _row(cond: Conductor, *, role: str, parent: str | None, status: str,
         instance: str = "") -> str:
    return str(cond._write_new_row({
        "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 1, "input_key": f"judge:{role}@{parent}",
        "status": status, "outcome": ("ok" if status == "done" else None),
        "refusal_reason": None,
        "instance": instance, "detail": ("判据夹具：已收口" if status == "done" else ""),
        "error": None,
        "started_at": BR, "ended_at": BR if status == "done" else None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="judge:unrostered-owner"))


def _env(tmp_path: pathlib.Path, *, no_parent: bool = False) -> tuple[pathlib.Path, dict[str, str]]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    sec = Secretary("M", root=ws, store=st, enable_model=False)
    cond.secretary = sec
    cond.roster_sink = sec
    top = cond.open_top_level_run("M", "顶趟")
    d = _row(cond, role="D", parent=str(top), status="running")
    e = _row(cond, role="E", parent=d, status="done")
    # B 的台账父 = D；no_parent 那一端把它清空（真的没有父）。
    b = _row(cond, role="B", parent=(None if no_parent else d), status="running",
             instance="B#2")
    v = _row(cond, role="V", parent=b, status="done")
    # M 名下接走 D；D 名下接走 E；B 自己的名册接走 V —— 但 D 的名册里没有 B。
    assert sec.roster_add(owner=str(top), role="D", task_id=d, brief="D1").get("problem") == ""
    assert sec.roster_add(owner=d, role="E", task_id=e, brief="E1").get("problem") == ""
    assert sec.roster_add(owner=b, role="V", task_id=v, brief="V1").get("problem") == ""
    return ws, {"top": str(top), "d": d, "e": e, "b": b, "v": v}


def _node(face: dict[str, Any], tid: str) -> dict[str, Any]:
    rows = [n for n in (face.get("nodes") or []) if str(n.get("task_id")) == tid]
    assert len(rows) == 1, (tid, [n.get("task_id") for n in face.get("nodes") or []])
    return rows[0]


def test_an_unrostered_child_with_its_own_roster_stays_under_its_ledger_parent(
        tmp_path: pathlib.Path) -> None:
    # 反真空另一端先立：它真的没有父 ⇒ 它必须是根、必须补成 M。
    # 只做前一半的修法会把"真顶趟"也压到别人下面，这一端会红。
    ws0, ids0 = _env(tmp_path / "no-parent", no_parent=True)
    face0 = R.roster_face(ws0)
    assert ids0["b"] in face0["roots"], face0["roots"]
    root0 = _node(face0, ids0["b"])
    assert (root0["role"], root0["name"]) == ("M", "M"), root0

    # 正题：台账里有父、名册里没有接走它 ⇒ 挂在父节点下，role 取台账 B，不补 M。
    ws, ids = _env(tmp_path)
    face = R.roster_face(ws)
    assert face["roots"] == [ids["top"]], face["roots"]
    b_node = _node(face, ids["b"])
    assert b_node["role"] == "B", b_node
    assert b_node["name"] == "", ("没有名册名就不许补成 M", b_node)
    assert int(b_node["depth"]) == 3, b_node
    assert str(b_node["parent_task_id"]) == ids["d"], b_node
    v_node = _node(face, ids["v"])
    assert str(v_node["parent_task_id"]) == ids["b"], v_node
    # "名册漏了它"仍然要看得见（换位置不是抹掉这件事）。
    assert ids["b"] in [str(u.get("task_id")) for u in face.get("unplaced") or []], \
        face.get("unplaced")
