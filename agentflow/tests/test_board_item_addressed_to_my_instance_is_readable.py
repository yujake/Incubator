# -*- coding: utf-8 -*-
"""`tasks` 读侧：「投递式」寻址（`instance` = 收件实例）的板项，收件人必须读得到。

## 两种寻址写法（真机取证见 `agentflow/temp/boardaddr/REPORT.md`）

板项行的收件人地址有两种写法，写侧都在用，读侧改前只认第一种：

1. 「展开式」：`parent_task_id` = 收件人的台账号（D89；历史行几乎全是这一种）。
2. 「投递式」：`parent_task_id = None` + `instance` = 收件实例标签（K9）。两个写点：
   - opener 在收件人「不在飞」时写（`obligations.py` 的 `ensure_registration` /
     `ensure_resubmit` → `conductor.open_item(parent_task_id=None,
     recipient_instance=…)`）；
   - 角色地址的项被投递那一刻由 `Conductor._set_item` 领取（`state="seen"` 时把
     投递实例写进 `instance`，`conductor.py` 的 `if not row.get("instance")` 那一支）。

改前 `_is_board_item_for_me` 只比 `parent_task_id == 我` ⇒ 第二种写法的行对收件人
是「读不到」的：真机 `projects/lp-ball-10` 的 B 实例 `B1`（台账号 `t-000086`）对
自己的义务项 `t-000091` 调 `table.get` 拿到 `found=false`（该行 `instance=B1`、
`parent_task_id=None`），4 次 `table.*` 读 0 行后改道 `fs.read`。

## 判据（先红后绿）

| # | 判据 | 改前为什么红 |
|---|---|---|
| a | `parent_task_id=None` + `instance=<我>` 的板项：`table.get` 回 `found=true`，`table.list` / `table.search` 的可见面里也点得到它 | 读侧只认 `parent_task_id` ⇒ `found=false`、列表里没有它 |
| b | `instance=<别人>` 的同一形行：我读不到（`found=false`、列表里没有）；而同角色兄弟读自己那一行读得到 | 这一条钉住"改后不许放宽成谁都能看见" |
| c | 旧式 `parent_task_id=<我>` 的板项仍读得到（「不许回退」） | 改前是绿的；这一条钉住"新档没有换掉旧档" |
| d | 反真空：把 ② 那一支摘掉（`instance` 形参强制为空）⇒ a 的同一段断言必红，而 c 仍绿 | a 的绿必须真的来自实例那一格 |
| e | 近似标签不算：`b1` / `agent-B-B1` 与我的 `B1` 不相等 ⇒ 读不到（大小写与角色前缀都不折叠） | 这一条钉住判据是「逐字相等」，不是模糊匹配 |

零模型调用：`Conductor(st, policy=None, backend=LocalBackend({}))` + 真
`build_registry`；工作区在 `tmp_path` 里自建，`projects/*` 一个字节都不碰。
"""

from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
import agentflow.tools.table_tools as MT

SID = "board-item-addressed-to-my-instance"

#: 与真机 `b-register@` 义务项同形的幂等键（`obligations.register_key` 的形态）。
KEY = "b-register@000000@d36fadcb1adbd97026e52758d9fe0591affa5fbee0e2fd6c3fd1301c1b6d5a5b"
DETAIL = ("这是一条必须收录的义务，不是通知：把 manuscripts/F/f-proof-000000.md 收进 "
          "statements。收口要凭证据（`b-register@` 那一族只认落地行）。")


def _child(cond: Conductor, *, role: str, parent: str, depth: int, key: str,
           instance: str) -> str:
    """建一条子代理实例行（`kind == ""`）—— 与 `summon` 建的那种行同形。"""
    row = {"role": role, "action": "notice", "called_by": "M",
           "parent_task_id": parent, "depth": depth, "input_key": key,
           "status": "running", "outcome": None, "refusal_reason": None,
           "instance": instance, "detail": f"派给 {role} 的活（{key}）", "error": None,
           "started_at": "2026-11-22T00:00:00+08:00", "ended_at": None,
           "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": []}
    return cond._write_new_row(row, note="start:test")


def _fixture(tmp_path: pathlib.Path) -> dict[str, Any]:
    """`M -> D1 -> B1 / B2`，四条板项各占一种地址写法。"""
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    reg = build_registry(store=st, workspace_root=ws, conductor=cond).registry
    top = cond.open_top_level_run("M", "顶层那一趟的活")
    d1 = _child(cond, role="D", parent=top, depth=2, key="d1@1", instance="D1")
    b1 = _child(cond, role="B", parent=d1, depth=3, key="b1@1", instance="B1")
    b2 = _child(cond, role="B", parent=d1, depth=3, key="b2@1", instance="B2")

    # ② 投递式：opener 在收件人不在飞时写的形态（parent=None + instance=收件实例）。
    by_instance = cond.open_item(kind="notice", role="B", expects="work", action="notice",
                                 summary="待收录：000000#p1", called_by="V",
                                 parent_task_id=None, depth=1, input_key=KEY,
                                 recipient_instance="B1")
    cond.set_item_detail(by_instance, DETAIL)
    # 同一个形态、但收件实例是别人（b 条与 e 条用）。
    other_instance = cond.open_item(kind="notice", role="B", expects="work", action="notice",
                                    summary="别人的义务", called_by="V",
                                    parent_task_id=None, depth=1,
                                    input_key="b-register@other@deadbeef",
                                    recipient_instance="B2")
    # ① 展开式：旧写法，必须继续读得到（c 条）。
    by_parent = cond.open_item(kind="notice", role="B", expects="work", action="notice",
                               summary="旧式寻址的义务", called_by="V",
                               parent_task_id=b1, depth=4,
                               input_key="b-register@old@cafebabe")
    # 角色地址（两格都空）：谁都不该在 `table.*` 上看见它（不许把"没地址"折成"我的"）。
    role_address = cond.open_item(kind="notice", role="B", expects="work", action="notice",
                                  summary="按角色地址的项", called_by="V",
                                  parent_task_id=None, depth=1,
                                  input_key="b-register@role@feedface")
    # 近似标签：大小写不同 / 带 actor 前缀 —— 都不是我的实例标签（e 条）。
    near_case = cond.open_item(kind="notice", role="B", expects="work", action="notice",
                               summary="大小写不同的地址", called_by="V",
                               parent_task_id=None, depth=1,
                               input_key="b-register@near-case@11111111",
                               recipient_instance="b1")
    near_actor = cond.open_item(kind="notice", role="B", expects="work", action="notice",
                                summary="带角色前缀的地址", called_by="V",
                                parent_task_id=None, depth=1,
                                input_key="b-register@near-actor@22222222",
                                recipient_instance="agent-B-B1")
    return {"ws": ws, "st": st, "cond": cond, "reg": reg, "top": top,
            "d1": d1, "b1": b1, "b2": b2,
            "by_instance": by_instance, "other_instance": other_instance,
            "by_parent": by_parent, "role_address": role_address,
            "near_case": near_case, "near_actor": near_actor}


def _as(ws: pathlib.Path, task_id: str, role: str, parent_task_id: str = "",
        parent_role: str = "", instance: str = ""):
    """以某个实例的身份跑一段（生产路径上由 `AgentLoop._do_tool` 挂，判据里显式挂）。"""
    return calling_as(str(task_id), role, parent_task_id=str(parent_task_id),
                      parent_role=parent_role, session_root=str(ws), sid=SID,
                      instance=instance)


def _visible_ids(fx: dict[str, Any], *, task_id: str, role: str,
                 parent_task_id: str, parent_role: str = "",
                 instance: str = "") -> set[str]:
    with _as(fx["ws"], task_id, role, parent_task_id, parent_role, instance):
        listed = fx["reg"].call("table.list", role=role, table="tasks")
    assert listed.ok, listed.to_dict()
    return {str(r["task_id"]) for r in listed.data["rows"]}


def _read(fx: dict[str, Any], item: str, *, task_id: str, role: str,
          parent_task_id: str, parent_role: str = "", instance: str = "") -> Any:
    with _as(fx["ws"], task_id, role, parent_task_id, parent_role, instance):
        return fx["reg"].call("table.get", role=role, table="tasks", id=item)


def _assert_instance_address_readable(fx: dict[str, Any]) -> None:
    """a 的那一段断言（d 打桩之后必须在这里红）。"""
    got = _read(fx, fx["by_instance"], task_id=fx["b1"], role="B",
                parent_task_id=fx["d1"], parent_role="D")
    assert got.ok, got.to_dict()
    assert got.meta.get("found") is True, (
        "收件人读不到投递式寻址（instance=我 / parent=None）的板项：", got.to_dict())
    row = dict(got.data or {})
    for key in ("role", "input_key", "expects", "called_by", "detail", "item_state",
                "parent_task_id", "instance"):
        assert key in row, (f"板项行缺 {key!r}：", sorted(row))
    assert row["parent_task_id"] is None, row["parent_task_id"]
    assert row["instance"] == "B1", row["instance"]
    assert row["input_key"] == KEY, row["input_key"]
    assert DETAIL in str(row["detail"]), ("义务正文没读到：", row["detail"])
    ids = _visible_ids(fx, task_id=fx["b1"], role="B", parent_task_id=fx["d1"],
                       parent_role="D")
    assert fx["by_instance"] in ids, ("list 的可见面里没有投递式寻址的板项：", ids)
    # `table.search` 与 `table.list` 走同一个 `_rows`：它在同一处必须也看得见。
    with _as(fx["ws"], fx["b1"], "B", fx["d1"], "D"):
        found = fx["reg"].call("table.search", role="B", table="tasks", query=KEY)
    assert found.ok, found.to_dict()
    assert fx["by_instance"] in {str(r["task_id"]) for r in found.data["rows"]}, (
        "table.search 的可见面里没有投递式寻址的板项：", found.to_dict())


# ============================================================ a 收件人读得到
def test_a_the_instance_addressed_owner_can_read_the_item(tmp_path: pathlib.Path) -> None:
    """a：`parent_task_id=None` + `instance=B1` 的板项，B1 用 `get` / `list` / `search` 都读得到。

    改前红：读侧只认 `parent_task_id == 我` ⇒ `found=false`、列表里没有它
    （真机 `projects/lp-ball-10` 的 `t-000086` 对 `t-000091`）。
    """
    fx = _fixture(tmp_path)
    _assert_instance_address_readable(fx)


# ============================================================ b 别人的实例读不到
def test_b_another_instance_still_cannot_see_it(tmp_path: pathlib.Path) -> None:
    """b：`instance=B2` 的收件实例读同一行 ⇒ 仍 `found=false`；但它自己那一行读得到。

    后半句是这一条的反真空：B2 的 `found=false` 不许来自"它什么都读不到"。
    """
    fx = _fixture(tmp_path)
    sibling = _read(fx, fx["by_instance"], task_id=fx["b2"], role="B",
                    parent_task_id=fx["d1"], parent_role="D")
    assert sibling.ok, sibling.to_dict()
    assert sibling.meta.get("found") is False, ("B2 读到了开给 B1 的项：", sibling.to_dict())
    own = _read(fx, fx["other_instance"], task_id=fx["b2"], role="B",
                parent_task_id=fx["d1"], parent_role="D")
    assert own.ok and own.meta.get("found") is True, (
        "B2 连开给自己的项都读不到 ⇒ 上面那句 found=false 不说明任何事：", own.to_dict())
    ids = _visible_ids(fx, task_id=fx["b2"], role="B", parent_task_id=fx["d1"],
                       parent_role="D")
    assert fx["by_instance"] not in ids, ("B2 的 list 里出现了开给 B1 的项：", ids)
    assert ids == {fx["b2"], fx["d1"], fx["other_instance"]}, ids


# ============================================================ c 旧式寻址不许回退
def test_c_the_parent_addressed_item_is_still_readable(tmp_path: pathlib.Path) -> None:
    """c：旧式 `parent_task_id=<我>` 的板项仍读得到（新档不许换掉旧档）。"""
    fx = _fixture(tmp_path)
    got = _read(fx, fx["by_parent"], task_id=fx["b1"], role="B",
                parent_task_id=fx["d1"], parent_role="D")
    assert got.ok, got.to_dict()
    assert got.meta.get("found") is True, ("旧式寻址的板项读不到了：", got.to_dict())
    assert dict(got.data or {})["parent_task_id"] == fx["b1"], got.to_dict()
    ids = _visible_ids(fx, task_id=fx["b1"], role="B", parent_task_id=fx["d1"],
                       parent_role="D")
    assert ids == {fx["b1"], fx["d1"], fx["by_instance"], fx["by_parent"]}, ids


# ============================================================ d 反真空
def test_d_without_the_instance_reading_the_item_is_invisible(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把 ② 那一支摘掉（实例标签强制为空）⇒ a 必红，c 仍绿。

    打桩只摘 ②：`_is_board_item_for_me` 的 `instance` 形参被强制成空串，
    `parent_task_id == 我` 那一支原样保留。于是 a 的绿只可能来自实例那一格 ——
    若 a 仍然绿，说明它靠的是别的门（父档 / 角色 / 恰好可见），不是这一改。
    """
    fx = _fixture(tmp_path)
    parent_only = MT._is_board_item_for_me

    def _without_instance_branch(row: Any, **kwargs: Any) -> bool:
        kwargs["instance"] = ""
        return parent_only(row, **kwargs)

    monkeypatch.setattr(MT, "_is_board_item_for_me", _without_instance_branch)
    blind = _read(fx, fx["by_instance"], task_id=fx["b1"], role="B",
                  parent_task_id=fx["d1"], parent_role="D")
    assert blind.ok and blind.data is None and blind.meta.get("found") is False, (
        "摘掉实例那一支之后收件人仍然读得到 ⇒ 这条反真空是假的：", blind.to_dict())
    with pytest.raises(AssertionError):
        _assert_instance_address_readable(fx)
    # 旧式寻址不经过实例那一格：它必须仍然是绿的。
    old = _read(fx, fx["by_parent"], task_id=fx["b1"], role="B",
                parent_task_id=fx["d1"], parent_role="D")
    assert old.ok and old.meta.get("found") is True, (
        "反真空把父台账号那一档也打掉了（那不是这条判据该动的东西）：", old.to_dict())


# ============================================================ e 近似标签不算
def test_e_a_near_miss_instance_label_does_not_match(tmp_path: pathlib.Path) -> None:
    """e：`b1`（大小写不同）与 `agent-B-B1`（actor 形态）都不等于我的 `B1`。

    实例标签是自由文本（真机见过 `B1` / `b-reg-p12-1` / `register-ap-proof`），
    全仓的比较都是逐字 `==`（`conductor.open_items_for` / `ack_items` /
    `rowscope.visible`），没有任何大小写折叠或角色前缀剥离 ⇒ 这里同样逐字比。
    """
    fx = _fixture(tmp_path)
    for item in (fx["near_case"], fx["near_actor"]):
        got = _read(fx, item, task_id=fx["b1"], role="B",
                    parent_task_id=fx["d1"], parent_role="D")
        assert got.ok, got.to_dict()
        assert got.meta.get("found") is False, (
            f"近似标签 {item} 被当成了我的实例地址：", got.to_dict())
    ids = _visible_ids(fx, task_id=fx["b1"], role="B", parent_task_id=fx["d1"],
                       parent_role="D")
    assert fx["near_case"] not in ids and fx["near_actor"] not in ids, ids
    # 两格都空的"角色地址"项也不该被我看见（没地址 ≠ 我的地址）。
    assert fx["role_address"] not in ids, ("角色地址的项被折成了我的收件箱：", ids)


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
