# -*- coding: utf-8 -*-
"""判据：召唤出来的子行必须落名册；写口受控拒是唯一例外，例外必须可读、可补。

## 口径（取证得到的，不是拍的）

一次召唤的登记漏斗只有一处：`Conductor._register_roster`（子行落盘之后、子代理起跑之前）。
它有两种结局，两种都必须留下可复核的痕迹：

1. 写成：`out/roster/<父>.jsonl` 有一条 `kind="add"`、`<父>-index.jsonl` 有一条
   `kind="bind"`，两条的 `task_id` 都是这一行的绝对编号。此时网页那一栏
   （`webui.readers.roster_face` 的 `nodes[].children_in_ledger` /
   `roster_child_count` / `unrostered_children`）必须读成「子数 = 名册项数、未落名册为空」。
2. 写口受控拒（本组用内容闸那一档：简介与任务原文都空）：名册正文与对照表一个字节
   都不写，但拒绝那一刻必须落 `out/roster/refusals/<父>.jsonl` 一行（`Secretary.roster_add`
   的包装层，同一个 per-owner 临界区）；网页必须把它单列成 `unrostered_children`，
   且 `ran` 为真（`status` 是终态、`outcome != refused`、`ended_at` 非空）。
   这种行不是永久无名：收口兜底（`Secretary.retire` → `roster_repair`）会给它补一个
   从未用过的新名字，`add` 行带 `named_after_run` / `requested_name` / `refusal_code` 三格。
   点名撞名今天不在这一档：业主 2026-12-08 起由秘书就地更名、这一笔照常登记
   （判据见 `tests/test_a_taken_name_is_renamed_in_place_and_reported.py`）。

为什么这一组要盯"网页"那一栏：业主看到的正是那一栏（父节点的「子 N（其中 M 个未落名册）」），
而它只数名册时，漏一行不会有任何东西变红 —— 名册少一行、树也照画，只有对账那一栏看得见。

## 反真空（三条，不只一条）

- 把登记漏斗摘掉（`_register_roster` 打桩成"没写成"）⇒ 第 1 条必须红；
- 把收口兜底摘掉（`roster_repair` 打桩成 no-op）⇒ 补名那一条必须红；
- 把网页那一栏的列表打桩成恒空 ⇒ `children_in_ledger` 与 `roster_child_count` 仍然对不上，
  所以"列表空了"不等于"漏洞被补上"（两个数不许被一个空数组顺手带绿）。

## 不测什么

不测"点名撞名之后名册必须立刻有一行"：那一档已经不由受控拒承担（2026-12-08 起
由秘书就地更名并报告，见 `test_a_taken_name_is_renamed_in_place_and_reported.py`）。
本组测的是"这一次没有名字"与"永久没有名字"分得开 —— 用内容闸那档真拒绝造出同一形态。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import secretary as SEC
from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.webui import readers as R

BR = "2026-12-08T20:00:00+08:00"


def _env(tmp_path: pathlib.Path) -> tuple[Conductor, str, pathlib.Path]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    cond.secretary = Secretary("M", root=ws, store=st, enable_model=False)
    cond.roster_sink = cond.secretary
    top = cond.open_top_level_run("M", "顶趟：一条会审支线")
    return cond, str(top), ws


def _child(cond: Conductor, parent: str, *, tag: str) -> str:
    """一条已经收口的子行（`done/ok` + `ended_at` ⇒ 真跑过）。"""
    return str(cond._write_new_row({
        "role": "V", "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": f"judge:{tag}",
        "status": "done", "outcome": "ok", "refusal_reason": None, "instance": "",
        "detail": "判据夹具：一条已经收口的子行", "error": None,
        "started_at": BR, "ended_at": BR,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"judge:child:{tag}"))


def _register(cond: Conductor, parent: str, task_id: str, *, name: str = "",
              brief: str = "七项机械会审") -> dict:
    return cond._register_roster(task_id=task_id, role="V", owner=parent,
                                 meta={"brief": brief, "task": "逐项核这份证明稿",
                                       "name": name})


def _register_nobrief(cond: Conductor, parent: str, task_id: str) -> dict:
    """内容闸的受控拒：简介与任务原文都空（撞名今天已经就地更名，造不出这一形态）。"""
    return cond._register_roster(task_id=task_id, role="V", owner=parent,
                                 meta={"brief": "", "task": ""})


def _roster_rows(ws: pathlib.Path, owner: str) -> list[dict]:
    path = SEC.roster_path(ws, owner)
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _index_rows(ws: pathlib.Path, owner: str) -> list[dict]:
    path = SEC.roster_index_path(ws, owner)
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _refusals(ws: pathlib.Path, owner: str) -> list[dict]:
    path = SEC.refusals_path(ws, owner)
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _node(face: dict, task_id: str) -> dict:
    got = next((n for n in face.get("nodes") or [] if str(n.get("task_id")) == task_id), None)
    assert got is not None, (task_id, [n.get("task_id") for n in face.get("nodes") or []])
    return got


def _assert_one_to_one(face: dict, parent: str, ledger_count: int) -> None:
    """判据本体：这个父名下「台账里的子」与「名册项」必须一一对应。

    网页那一栏是业主看到的那一份，所以用它的读数做断言，而不是另读一遍盘：
    `children_in_ledger`（台账子数） == `roster_child_count`（名册项数），
    且 `unrostered_children` 为空。三个量任一不对，这一支就还有没落名册的子。
    """
    node = _node(face, parent)
    assert node["children_in_ledger"] == ledger_count, node
    assert node["roster_child_count"] == ledger_count, (
        "名册项数与台账子数对不上：这一支还有没落名册的子", node)
    assert node["unrostered_children"] == [], (
        "台账里有、名册里没有的子必须让这一格看得见（不是靠别处顺手补）", node)


def test_a_summoned_child_lands_in_both_roster_files(tmp_path: pathlib.Path) -> None:
    """正题：召唤即登记 —— 名册正文与对照表各一行，网页读成 1 : 1。"""
    cond, parent, ws = _env(tmp_path)
    t1 = _child(cond, parent, tag="only")
    got = _register(cond, parent, t1)
    assert not str(got.get("problem") or ""), got
    name = str(got.get("name") or "")
    assert name, got
    adds = [r for r in _roster_rows(ws, parent) if str(r.get("task_id")) == t1]
    binds = [r for r in _index_rows(ws, parent) if str(r.get("task_id")) == t1]
    assert len(adds) == 1 and str(adds[0].get("name")) == name, adds
    assert len(binds) == 1 and str(binds[0].get("name")) == name, binds
    face = R.roster_face(ws)
    assert face.get("tasks_tri") == "computed", face.get("reason")
    _assert_one_to_one(face, parent, 1)


def test_a_refused_registration_is_visible_and_named_at_close(
        tmp_path: pathlib.Path) -> None:
    """正题（内容闸那一支）：真拒 ⇒ 名册不写、拒绝流水一行、网页点名、收口补名。"""
    cond, parent, ws = _env(tmp_path)
    sec = cond.secretary
    t1 = _child(cond, parent, tag="first")
    first = _register(cond, parent, t1)
    assert not str(first.get("problem") or ""), first
    taken = str(first.get("name") or "")
    assert taken, first

    t2 = _child(cond, parent, tag="second")
    rec = _register_nobrief(cond, parent, t2)
    assert str(rec.get("problem") or ""), rec
    # 名册正文与对照表都没有 t2（受控拒 = 一个字节都不写）
    assert [r for r in _roster_rows(ws, parent) if str(r.get("task_id")) == t2] == []
    assert [r for r in _index_rows(ws, parent) if str(r.get("task_id")) == t2] == []
    # 拒绝那一刻落了流水（拒绝是一次有记录的决定）
    refused = _refusals(ws, parent)
    assert [str(r.get("task_id")) for r in refused] == [t2], refused
    assert str(refused[0].get("refusal_code") or "") == "", refused
    assert str(refused[0].get("requested_name") or "") == "", refused

    # 网页那一栏必须把它单列出来，且 `ran=True`（真跑过、只是名字没落）
    face = R.roster_face(ws)
    node = _node(face, parent)
    assert node["children_in_ledger"] == 2, node
    assert node["roster_child_count"] == 1, node
    kids = node["unrostered_children"]
    assert [k.get("task_id") for k in kids] == [t2], kids
    assert kids[0].get("ran") is True, kids
    assert face.get("coverage", {}).get("unrostered") == 1, face.get("coverage")
    assert [u.get("task_id") for u in face.get("unplaced") or []] == [t2], face.get("unplaced")

    # 收口：补一个从未用过的新名，三格留痕齐、且幂等
    out = sec.retire(owner=parent, name=taken, by_task_id=parent, reason="判据：收口兜底")
    assert out.get("ok") is True, out
    new_rows = [r for r in _roster_rows(ws, parent) if str(r.get("task_id")) == t2]
    assert len(new_rows) == 1, new_rows
    new_name = str(new_rows[0].get("name") or "")
    assert new_name and new_name != taken, new_rows[0]
    assert new_rows[0].get("named_after_run") is True, new_rows[0]
    assert str(new_rows[0].get("requested_name") or "") == "", new_rows[0]
    assert str(new_rows[0].get("refusal_code") or "") == "", new_rows[0]
    assert sec.roster_repair(owner=parent) == (0, "", [])
    face2 = R.roster_face(ws)
    _assert_one_to_one(face2, parent, 2)


def test_removing_the_registration_funnel_makes_the_criterion_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：把登记漏斗摘掉 ⇒ 「名册与台账 1:1」这条判据必须红。"""
    cond, parent, ws = _env(tmp_path)
    t1 = _child(cond, parent, tag="first")
    assert not str(_register(cond, parent, t1).get("problem") or "")
    t2 = _child(cond, parent, tag="second")

    def _no_write(**_kw):
        return {"name": "", "considered": True, "state": "missing",
                "problem": "判据：登记漏斗被摘掉"}

    monkeypatch.setattr(cond, "_register_roster", _no_write)
    rec = _register(cond, parent, t2)
    assert str(rec.get("problem") or ""), rec
    face = R.roster_face(ws)
    node = _node(face, parent)
    assert [k.get("task_id") for k in node["unrostered_children"]] == [t2], node
    with pytest.raises(AssertionError):
        _assert_one_to_one(face, parent, 2)


def test_removing_the_close_time_repair_makes_the_criterion_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把收口兜底摘掉 ⇒ 被拒的子行一直无名，「1:1」必须红。"""
    cond, parent, ws = _env(tmp_path)
    sec = cond.secretary
    t1 = _child(cond, parent, tag="first")
    taken = str(_register(cond, parent, t1).get("name") or "")
    t2 = _child(cond, parent, tag="second")
    assert str(_register_nobrief(cond, parent, t2).get("problem") or "")

    monkeypatch.setattr(sec, "roster_repair", lambda **_kw: (0, "", []))
    out = sec.retire(owner=parent, name=taken, by_task_id=parent, reason="判据：摘掉兜底")
    assert out.get("ok") is True, out
    face = R.roster_face(ws)
    node = _node(face, parent)
    assert [k.get("task_id") for k in node["unrostered_children"]] == [t2], node
    with pytest.raises(AssertionError):
        _assert_one_to_one(face, parent, 2)


def test_an_empty_unrostered_list_does_not_hide_a_count_mismatch(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空③：把「未落名册」列表打桩成恒空 ⇒ 两个计数仍然对不上，判据仍红。"""
    cond, parent, ws = _env(tmp_path)
    t1 = _child(cond, parent, tag="first")
    taken = str(_register(cond, parent, t1).get("name") or "")
    assert taken, t1
    t2 = _child(cond, parent, tag="second")
    assert str(_register_nobrief(cond, parent, t2).get("problem") or "")

    monkeypatch.setattr(R, "_roster_unrostered_children", lambda *_a, **_k: [])
    face = R.roster_face(ws)
    node = _node(face, parent)
    assert node["unrostered_children"] == [], "打桩生效（这一格被摘空）"
    assert node["children_in_ledger"] == 2 and node["roster_child_count"] == 1, node
    with pytest.raises(AssertionError):
        _assert_one_to_one(face, parent, 2)
