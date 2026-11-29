# -*- coding: utf-8 -*-
"""`table.list("tasks")` 的收窄读数：`meta.row_scope` 三态 + `hidden_by_scope`。

## 缺口（VISIBILITY-AUDIT / BOARD-ADDR-FIX 建议）

`table.list("tasks")` 对非 M 角色会被静默收窄（`_rows` → `_visible_tasks`），
而 `meta` 里没有 `row_scope` ⇒ 调用方拿到 `rows=0 / total=0` 时无法区分
「表里真的没有行」与「行都在我的可见面之外」。改前只有 `experiments` / `documents`
（`rowscope.OWNED_TABLES`）有 `meta.row_scope`（`_row_scope_reading`）。

## 判据（先红后绿）

| # | 造什么 | 期望 | 改前读数 |
|---|---|---|---|
| a | D（有台账号）读 `tasks` | `meta.row_scope == "visible-own"`；detail 点名四档依据；`hidden_by_scope > 0` | 无该键 |
| b | M 读 `tasks` | `workspace`、`hidden_by_scope == 0` | 无该键 |
| b′ | 身份判不了（没有台账号） | `unknown`（`ok=False` 仍然 fail-closed，不折成 `workspace`）；`hidden_by_scope is None` | 无该键 |
| c | 表空（一行都没有） | `hidden_by_scope == 0`（不是 `None`、也不是 `workspace`） | 无该键 |
| d | 反真空：把三态读数打桩恒 `workspace` | a 与 b′ 必红 | —— |

边界：全部 `tmp_path` 工作区、假时钟、零真实模型调用、不碰 `projects/`。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
import agentflow.tools.table_tools as MT

SID = "tasks-row-scope-reading"


def _child(cond: Conductor, *, role: str, parent: str, depth: int, key: str) -> str:
    """建一条子代理实例行（`kind == ""`）—— 与 `summon` 建的那种行同形。"""
    row = {"role": role, "action": "write_report", "called_by": "M",
           "parent_task_id": parent, "depth": depth, "input_key": key,
           "status": "running", "outcome": None, "refusal_reason": None,
           "instance": "", "detail": f"派给 {role} 的活（{key}）", "error": None,
           "started_at": "2026-11-22T18:00:00+08:00", "ended_at": None,
           "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": []}
    return cond._write_new_row(row, note="start:test")


def _fixture(tmp_path: pathlib.Path) -> dict[str, Any]:
    """`M -> D(我) -> B(我的直接下级)`，外加一个兄弟和两条别处的板项。

    可见面（我的）= 我 + 我的父 + 我的直接下级 + 开给我的板项 = 4 行；
    盘上 6 行 ⇒ `hidden_by_scope` 必须是 2（表里确实有别人的行）。
    """
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    (ws / "reports").mkdir(parents=True, exist_ok=True)
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, workspace_root=ws, conductor=cond).registry
    top = cond.open_top_level_run("M", "顶层那一趟的活")
    me = _child(cond, role="D", parent=top, depth=2, key="me@1")
    kid = _child(cond, role="B", parent=me, depth=3, key="kid@1")
    sibling = _child(cond, role="D", parent=top, depth=2, key="sibling@1")
    mine_item = cond.open_item(kind="notice", role="D", expects="ack", action="notice",
                               summary="开给我的一项", called_by="M",
                               parent_task_id=me, depth=3, input_key="item@me")
    other_item = cond.open_item(kind="notice", role="D", expects="ack", action="notice",
                                summary="开给兄弟的一项", called_by="M",
                                parent_task_id=sibling, depth=3, input_key="item@other")
    return {"ws": ws, "st": st, "cond": cond, "reg": reg, "top": top,
            "me": me, "kid": kid, "sibling": sibling,
            "mine_item": mine_item, "other_item": other_item}


def _as(ws: pathlib.Path, task_id: str, role: str, parent: str = ""):
    """以某个实例的身份跑一段（生产路径上由 `AgentLoop._do_tool` 挂，判据里显式挂）。"""
    return calling_as(str(task_id), role, parent_task_id=str(parent),
                      parent_role="M", session_root=str(ws), sid=SID)


def _list(fx: dict[str, Any], *, task_id: str, role: str) -> Any:
    with _as(fx["ws"], task_id, role, fx["top"] if task_id != fx["top"] else ""):
        return fx["reg"].call("table.list", role=role, table="tasks")


def _assert_visible_own(fx: dict[str, Any]) -> None:
    """a 的那一段断言（d 打桩之后必须在这里红）。"""
    res = _list(fx, task_id=fx["me"], role="D")
    assert res.ok, res.to_dict()
    meta = dict(res.meta)
    assert meta.get("row_scope") == "visible-own", (
        "非 M 读 tasks 必须说清这是收窄过的可见面：", meta)
    detail = str(meta.get("row_scope_detail") or "")
    for word in ("自己", "直接下级", "父", "板项", "parent_task_id", "instance"):
        assert word in detail, (f"detail 要点名依据 {word!r}：", detail)
    hidden = meta.get("hidden_by_scope")
    assert isinstance(hidden, int) and hidden == 2, (
        "表 6 行、我的可见面 4 行 ⇒ 被收窄掉 2 行：", hidden, meta)
    assert res.data["total"] == 4, res.data


def _assert_workspace_and_unknown(fx: dict[str, Any]) -> None:
    """b 的那一段断言（d 打桩之后 b′ 必须在这里红）。"""
    # 第一件事：M 不在 `table.list` 的 `roles` 里（`TOOL_ROLES` = A–D）——
    # 生产路径上 M 读全树走 `conductor.watch`。所以"M 那一档"要在 handler 真身上读，
    # 而不是假装注册表会放行；注册表对 M 照旧是 `role_denied`（一起钉住，
    # 免得有人以后把"看不见"读成"读到了空表"）。
    denied = fx["reg"].call("table.list", role="M", table="tasks")
    assert denied.ok is False, denied.to_dict()
    assert denied.meta.get("kind") == "role_denied", denied.meta
    with _as(fx["ws"], fx["top"], "M"):
        as_top = MT.table_list(MT.TableContext(store=fx["st"]), table="tasks")
    assert as_top.ok, as_top.to_dict()
    meta = dict(as_top.meta)
    assert meta.get("row_scope") == "workspace", ("M 看得见整表：", meta)
    assert meta.get("hidden_by_scope") == 0, ("M 这一档一行都没藏：", meta)
    assert as_top.data["total"] == 6, as_top.data

    # b′：身份判不了（没有 calling_as 挂点）⇒ unknown，且仍然 fail-closed。
    anon = fx["reg"].call("table.list", role="D", table="tasks")
    anon_meta = dict(anon.meta)
    assert anon.ok is False, ("身份判不了不许折成一张看起来合法的表：", anon.data)
    assert anon_meta.get("row_scope") == "unknown", (
        "判不了 ≠ 看得见整表：", anon_meta)
    assert anon_meta.get("row_scope") != "workspace", anon_meta
    assert anon_meta.get("hidden_by_scope") is None, (
        "判不了时那一格必须是 null（不是 0）：", anon_meta)


# ============================================================ a / b：三态与隐藏条数


def test_a_non_m_list_says_the_table_was_narrowed(tmp_path: pathlib.Path) -> None:
    """a：非 M 读 tasks ⇒ `visible-own`，detail 点名依据，隐藏条数 > 0。"""
    _assert_visible_own(_fixture(tmp_path))


def test_b_m_is_workspace_and_unresolvable_identity_is_unknown(
        tmp_path: pathlib.Path) -> None:
    """b：M ⇒ `workspace`；身份判不了 ⇒ `unknown`（不许折成 `workspace`）。"""
    _assert_workspace_and_unknown(_fixture(tmp_path))


def test_c_an_empty_table_reads_zero_not_unknown(tmp_path: pathlib.Path) -> None:
    """c：表里真的一行都没有 ⇒ `hidden_by_scope == 0`，不是 `null`、也不是 `workspace`。

    为什么 0 与 null 必须分开：「表里没有」与「判不了」是两条不同的处置（前者收工，
    后者要补身份再查）。
    """
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    reg = build_registry(store=st, workspace_root=ws).registry
    with calling_as("t-empty-1", "D", parent_task_id="", parent_role="M",
                    session_root=str(ws), sid=SID):
        res = reg.call("table.list", role="D", table="tasks")
    assert res.ok, res.to_dict()
    meta = dict(res.meta)
    assert meta.get("row_scope") == "visible-own", meta
    assert meta.get("hidden_by_scope") == 0, ("空表没有任何行被藏：", meta)
    assert res.data["total"] == 0, res.data


def test_c2_count_carries_the_same_readings(tmp_path: pathlib.Path) -> None:
    """c2：`table.count` 走同一个 `_rows`，静默收窄同样必须说出来。"""
    fx = _fixture(tmp_path)
    with _as(fx["ws"], fx["me"], "D", fx["top"]):
        got = fx["reg"].call("table.count", role="D", table="tasks")
    assert got.ok, got.to_dict()
    assert got.meta.get("row_scope") == "visible-own", got.meta
    assert got.meta.get("hidden_by_scope") == 2, got.meta
    assert got.data == 4, got.data


# ============================================================ d：反真空


def test_d_stubbing_the_reading_to_workspace_turns_a_and_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把三态读数打桩恒 `workspace` ⇒ a 与 b′ 必红。

    没有这一条，a/b 可能靠"夹具里恰好没有人被藏"变绿；打桩之后还绿，说明判据
    根本没在读那一格。
    """
    fx = _fixture(tmp_path)
    monkeypatch.setattr(
        MT, "_tasks_scope_meta",
        lambda *a, **k: {"row_scope": "workspace",
                         "row_scope_detail": "打桩：恒 workspace",
                         "hidden_by_scope": 0})
    with pytest.raises(AssertionError):
        _assert_visible_own(fx)
    with pytest.raises(AssertionError):
        _assert_workspace_and_unknown(fx)
