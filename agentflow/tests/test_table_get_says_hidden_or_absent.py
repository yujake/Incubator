# -*- coding: utf-8 -*-
"""`table.get("tasks", <号>)` 的 `found=false`：把「有但你看不见」与「没有这一行」分开。

## 残留（ROW-SCOPE 上报，本路 GET-TASKS-NOTE）

ROW-SCOPE 已给 `table.list` / `table.count` / `table.search` 补了 `meta.row_scope` 三态
与 `hidden_by_scope`（`_tasks_scope_meta`），但 `table.get` 的 `found=false` 仍是
光秃秃的一句：`data=None` / `meta={table, id, id_field, found:false}`，不带任何读数。
于是「兄弟那一行确实在盘上，只是不在我的可见面」与「这个号根本没被分配过」在读的人
那里是同一句话 —— 而这两个结论的处置相反（前者该补身份 / 请 M 深看，后者该收工）。

## 口径（`_tasks_target_row` + `_tasks_target_hidden`，与 list 同一真身）

| 读数 | 含义 |
|---|---|
| `row_scope=visible-own` + `hidden_by_scope=1` | 目标行在盘上，但不在我的可见面 |
| `row_scope=visible-own` + `hidden_by_scope=0` | 盘上没有这个号（真没有） |
| `row_scope=workspace` | 主控 M 直通整表（找不到就是真没有） |
| `row_scope=unknown` + `hidden_by_scope=null` | 判不了（没查成，不能按「没有这一行」处置） |

`why` 是这三档的一句人话（只在 `found=false` 上出现）。

## 判据（先红后绿 + 反真空）

| # | 造什么 | 期望 | 改前读数 |
|---|---|---|---|
| a | 我（D 的实例）读兄弟的台账号 | `found=false` + `row_scope=visible-own` + `hidden_by_scope=1` + why 说「存在但不在你的可见面」 | `found=false`，无这三个键 |
| b | 读一个真不存在的号 | `found=false` + `hidden_by_scope=0` + why 说「盘上没有」 | `found=false`，无这三个键 |
| c | 读自己的号 / 父的号（不改的口径） | `found=true`，行对象里 `task_id` 对得上；`hidden_by_scope=0`（这一行就在可见面里）；`found=true` 那一档不写 `why` | 绿（沿用） |
| d | 反真空：把「目标行在盘上」的判定（`_tasks_target_row`）打桩成恒 `None` | a 必红（`hidden_by_scope` 退成 0）；b 的读数不变 | —— |
| e | 没有台账号（身份判不了）读不存在的号 | `row_scope=unknown` + `hidden_by_scope is None` + why 说「判不了」 | 无这三个键 |
| f | 非 `tasks` 表（`concepts`）取不存在的号 | meta 仍是 `{table,id,id_field,found}`（不许把新读数灌到别的表） | 同 |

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

SID = "table-get-hidden-or-absent"


def _child(cond: Conductor, *, role: str, parent: str, depth: int, key: str) -> str:
    """建一条子代理实例行（`kind == ""`）—— 与 `summon` 建的那种行同形。"""
    row = {"role": role, "action": "write_report", "called_by": "M",
           "parent_task_id": parent, "depth": depth, "input_key": key,
           "status": "running", "outcome": None, "refusal_reason": None,
           "instance": "", "detail": f"派给 {role} 的活（{key}）", "error": None,
           "started_at": "2026-11-22T19:00:00+08:00", "ended_at": None,
           "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": []}
    return cond._write_new_row(row, note="start:test")


def _fixture(tmp_path: pathlib.Path) -> dict[str, Any]:
    """`M(top) -> D(我) -> B(我的直接下级)`，外加一个兄弟（我看不见的那一行）。

    可见面（我的）= 我 + 我的父(top) + 我的直接下级(kid) = 3 行；盘上 4 行 ⇒
    兄弟那一行正是「在盘上但不在我的可见面」的样本（a 条）。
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
    return {"ws": ws, "st": st, "cond": cond, "reg": reg, "top": top,
            "me": me, "kid": kid, "sibling": sibling}


def _as(ws: pathlib.Path, task_id: str, role: str, parent: str = ""):
    """以某个实例的身份跑一段（生产路径上由 `AgentLoop._do_tool` 挂，判据里显式挂）。"""
    return calling_as(str(task_id), role, parent_task_id=str(parent),
                      parent_role="M", session_root=str(ws), sid=SID)


def _read(fx: dict[str, Any], item: str, *, task_id: str, role: str,
          parent: str = "") -> Any:
    with _as(fx["ws"], task_id, role, parent):
        return fx["reg"].call("table.get", role=role, table="tasks", id=item)


def _sibling_reading(fx: dict[str, Any]) -> dict[str, Any]:
    """a 的那一段读数（d 打桩之后必须在这里红）。"""
    got = _read(fx, fx["sibling"], task_id=fx["me"], role="D", parent=fx["top"])
    assert got.ok, got.to_dict()
    assert got.data is None, ("看不见的行不许把内容递出来：", got.data)
    meta = dict(got.meta)
    assert meta.get("found") is False, got.to_dict()
    assert meta.get("row_scope") == "visible-own", (
        "非 M 读 tasks 的 found=false 必须说清这是收窄过的可见面：", meta)
    assert meta.get("hidden_by_scope") == 1, (
        "兄弟那一行在盘上却不在我的可见面 ⇒ 必须回 1（不是 0、也不是 null）：", meta)
    why = str(meta.get("why") or "")
    assert "存在但不在你的可见面" in why, (
        "found=false 必须说明「有但看不见」，否则读的人会当成「没有这一行」：", why)
    return meta


# ============================================================ a 有但看不见
def test_a_a_siblings_row_reads_as_hidden_not_absent(tmp_path: pathlib.Path) -> None:
    """a：兄弟的台账号在盘上，但不在我的可见面 ⇒ `hidden_by_scope=1` + why。

    改前红：`found=false` 的 meta 只有 `{table,id,id_field,found}` —— 与"这个号不存在"
    一字不差。
    """
    fx = _fixture(tmp_path)
    # 反真空的前半句：兄弟那一行真的在盘上（否则 1 会是夹具自己编出来的）。
    on_disk = {str(r.get("task_id") or "") for r in fx["st"].rows("tasks")}
    assert fx["sibling"] in on_disk, ("兄弟行没写进盘里 ⇒ 这条判据不成立：", sorted(on_disk))
    meta = _sibling_reading(fx)
    # 兄弟行对「我」确实不可见（同一份夹具上 list 也不该给出它）—— 否则 1 与真实可见面矛盾。
    with _as(fx["ws"], fx["me"], "D", fx["top"]):
        listed = fx["reg"].call("table.list", role="D", table="tasks")
    assert listed.ok, listed.to_dict()
    listed_ids = {str(r["task_id"]) for r in listed.data["rows"]}
    assert fx["sibling"] not in listed_ids, ("兄弟行在 list 的可见面里 ⇒ a 的前提不成立：", listed_ids)
    assert meta["row_scope"] == "visible-own", meta


# ============================================================ b 真没有
def test_b_a_really_missing_id_reads_as_zero(tmp_path: pathlib.Path) -> None:
    """b：盘上确实没有这个号 ⇒ `hidden_by_scope=0` + why 说「盘上没有」。

    与 a 的 1 必须分得开：这就是本路要修的那一对读数。
    """
    fx = _fixture(tmp_path)
    got = _read(fx, "t-999999", task_id=fx["me"], role="D", parent=fx["top"])
    assert got.ok, got.to_dict()
    assert got.data is None, got.data
    meta = dict(got.meta)
    assert meta.get("found") is False, got.to_dict()
    assert meta.get("row_scope") == "visible-own", meta
    assert meta.get("hidden_by_scope") == 0, (
        "盘上没有这个号 ⇒ 0（不是 null、也不是 1）：", meta)
    why = str(meta.get("why") or "")
    assert "盘上没有" in why, ("真没有时必须这么说，不能与「藏起来了」共用一句话：", why)
    # 同一身份、同一快照下 a 读 1 ⇒ 0 不是"读数恒 0"。
    assert _sibling_reading(fx)["hidden_by_scope"] == 1, "a 与 b 的读数没有分开"


# ============================================================ c 看得见的照旧
def test_c_own_and_parent_rows_are_still_found(tmp_path: pathlib.Path) -> None:
    """c：读自己的号 / 父的号仍是 `found=true`（这一改不许把正路弄坏）。

    `found=true` 那一档刻意不写 `why`：`why` 只解释"为什么没拿到"，正路上没有那句话
    的位置（写上去就会是一句假话）。
    """
    fx = _fixture(tmp_path)
    for item, want in ((fx["me"], fx["me"]), (fx["top"], fx["top"])):
        got = _read(fx, item, task_id=fx["me"], role="D", parent=fx["top"])
        assert got.ok, got.to_dict()
        assert got.meta.get("found") is True, ("自己/父那一行读不到了：", got.to_dict())
        assert dict(got.data or {}).get("task_id") == want, got.to_dict()
        assert "why" not in got.meta, ("found=true 不该带 why（那是缺席的解释）：", got.meta)
        assert got.meta.get("row_scope") == "visible-own", got.meta
        assert got.meta.get("hidden_by_scope") == 0, (
            "取到的那一行就在可见面里 ⇒ 0（不是「整表被藏了几行」）：", got.meta)


# ============================================================ d 反真空
def test_d_stubbing_target_presence_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把「目标行在盘上」的判定打桩成恒 `None` ⇒ a 必红，而 b 的读数不变。

    没有这一条，a 的 1 可能只是常量：打桩之后还绿，说明判据没在读存在性那一格。
    b 在打桩后仍然是 0（它本来就是"盘上没有"）—— 这正好说明 a 的红来自存在性判定，
    不是来自某个"恒红"的打桩。
    """
    fx = _fixture(tmp_path)
    assert _sibling_reading(fx)["hidden_by_scope"] == 1, "打桩前先确认夹具成立"
    monkeypatch.setattr(MT, "_tasks_target_row", lambda *a, **k: None)
    with pytest.raises(AssertionError):
        _sibling_reading(fx)
    got = _read(fx, "t-999999", task_id=fx["me"], role="D", parent=fx["top"])
    assert got.ok and got.meta.get("found") is False, got.to_dict()
    assert got.meta.get("hidden_by_scope") == 0, (
        "打桩之后 b 仍应是 0（它本来就是「盘上没有」）：", got.meta)


# ============================================================ e 判不了
def test_e_an_unknown_identity_reads_null_not_zero(tmp_path: pathlib.Path) -> None:
    """e：没有台账号（身份判不了）⇒ `row_scope=unknown` + `hidden_by_scope=null`。

    null 不是 0：「没查成」与「查过了、盘上没有」是两条处置（前者补身份重读，
    后者收工）。这一档与 `table.list` 的 b′ 同口径（同一 `_tasks_scope_meta`）。
    """
    fx = _fixture(tmp_path)
    # 故意不挂 calling_as：`_caller_task_id()` 读空 ⇒ 可见面算不出来。
    got = fx["reg"].call("table.get", role="D", table="tasks", id="t-999999")
    assert got.ok, got.to_dict()
    meta = dict(got.meta)
    assert meta.get("found") is False, got.to_dict()
    assert meta.get("row_scope") == "unknown", ("判不了 ≠ 收窄过的可见面：", meta)
    assert meta.get("hidden_by_scope") is None, (
        "判不了时那一格必须是 null（不是 0）：", meta)
    why = str(meta.get("why") or "")
    assert "判不了" in why, ("没查成必须说出来，不能冒充「没有这一行」：", why)


# ============================================================ f 别的表不带新读数
def test_f_other_tables_do_not_grow_the_scope_readings(tmp_path: pathlib.Path) -> None:
    """f：`concepts` 上取不存在的号 ⇒ meta 仍只有 `{table,id,id_field,found}`。

    `tasks` 的收窄读数不许灌到不收窄的表上：多出来的键会让读的人去猜它的意思
    （`_scope_meta` 对别的表刻意返回空）。
    """
    fx = _fixture(tmp_path)
    with _as(fx["ws"], fx["me"], "D", fx["top"]):
        got = fx["reg"].call("table.get", role="D", table="literature", id="000999")
    assert got.ok, got.to_dict()
    assert got.meta.get("found") is False, got.to_dict()
    assert set(got.meta) == {"table", "id", "id_field", "found"}, sorted(got.meta)


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
