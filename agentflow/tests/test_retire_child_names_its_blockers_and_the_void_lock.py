# -*- coding: utf-8 -*-
"""销号拒信必须点名挡路的东西 + 作废/ack 互锁要解得开（2026-11-28 真机 ode-cdc）。

## 现场（唯一证据面 `projects/ode-cdc`，复算探针 `temp/fixretire/r1_*.py`）

- `conductor.retire_child` 22 次里 16 次 `data.retired is False`，其中 7 条
  `missing=[]` 且 `blocking=[]`（`sessions/2026-11-28.jsonl` L6958 / L7041 / L7056 /
  L7064 / L7094 / L7096 / L7101）。逐字拒信只有一句
  「D1（t-000002）现在是待机：它在待机（还在等）；销号只针对静默子代理」——
  挡路的是它挂着的「等任意计时器返回」（真机意图 `wa-000005`，L5428），而
  `activity_snapshot.by_task` 那一格「没有 `wait_any` 键」 ⇒ `retire_state_of` 读到
  `standby` 而四个等待格全空 ⇒ `retire_blocking()` 返回 `[]`。
- 另一条互锁（L7131 / L7143）：M 已把挡住 B1 的通知 `t-000442` 撤销
  （`item_close="expired"` + 六格留痕，14:20:34），再销 B1 时仍逐字报
  「通知项 t-000442：item_close='expired'、ack 落痕=没有 ⇒ 不许消边」——
  `note_edge_release` 只认 `acked`，而 `conductor.ack` 又不许父代 ack。

## 这一份钉住的 5 条

| 判据 | 守的是 |
|---|---|
| a | 待机的目标（等待意图在账、自己名下没有计时器）⇒ 拒信「点名」 `wait_any` 与"还有哪几条没回来"，`blocking` / `missing` 都不为空 |
| b | 同一批板项已作废（六格留痕）⇒ `note_edge_release` 放行；`conductor.ack` 对同一件事用「同一个判据」（回了结、不写盘、不报 `not_yours`） |
| b2 | `item_close="expired"` 而作废留痕读不到 ⇒ 仍是受控拒，且说清"读不到完整的作废留痕"（三态不折平） |
| c | 待机而四格全空 ⇒ 拒信说"读不到它在等什么"并给读数来源，「不许」返回空表 |
| d | 反真空：把"点名挡路项"摘掉（`retire_blocking` 打桩成空表）⇒ a / c 必红 |

判据读「拒信原文/读数原文」的关键短语，不只断言 `ok is False`。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import clock as CLK
from agentflow import conductor as CO
from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.secretary import Secretary
from agentflow.store import Store
from agentflow.tools import conductor_tools as CT
from agentflow.tools.base import ToolRegistry

TOOL = "conductor.retire_child"
TS = "2026-01-01T00:00:00+00:00"


# ====================================================================== 夹具
def _workspace(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一个工作区 ＋ 一个主控 ＋ 父那一趟的秘书（与生产同一条取法）。"""
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    cond = Conductor(store, registry={}, backend=LocalBackend({}))
    sec = Secretary("M", root=root, store=store)
    cond.roster_sink = sec
    owner = str(cond.open_top_level_run("M", "夹具：销号拒信点名"))
    CLK.reset_books()
    return {"root": root, "store": store, "cond": cond, "sec": sec, "owner": owner}


def _child(cond: Conductor, parent: str, *, role: str = "D",
           status: str = "done") -> str:
    row = {
        "role": role, "action": "write_report", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": f"fix:{role}:{status}",
        "status": status,
        "outcome": ("ok" if status == "done" else None),
        "refusal_reason": None, "instance": "", "detail": "夹具子代理",
        "error": None, "started_at": TS,
        "ended_at": (TS if status in ("done", "cancelled") else None),
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }
    return cond._write_new_row(row, note="fixture:child")


def _register(env: dict[str, Any], owner: str, task_id: str, *,
              role: str = "D", brief: str = "写研究报告") -> str:
    got = env["sec"].roster_add(owner=str(owner), role=role, task_id=task_id, brief=brief)
    assert got.get("problem") == "", got
    return str(got["name"])


def _timer(env: dict[str, Any], task_id: str, *, reason: str = "等实验结果",
           after_sec: float = 600.0, role: str = "D") -> Any:
    return CLK.start_timer(str(env["root"]), reason=reason, after_sec=after_sec,
                           task_id=str(task_id), role=role)


def _call(env: dict[str, Any], **kwargs: Any) -> Any:
    reg = ToolRegistry(name="fix-retire")
    CT.register(reg, store=env["store"], conductor=env["cond"])
    with calling_as(str(env["owner"]), "M"):
        return reg.call(TOOL, dict(kwargs), role="M")


def _data(res: Any) -> dict[str, Any]:
    assert getattr(res, "ok", False), getattr(res, "error", res)
    return dict(res.data or {})


def _blob(data: dict[str, Any]) -> str:
    """拒信原文 + 逐条 blocking + missing —— 判据读它们的关键短语。"""
    return "；".join([
        str(data.get("reason") or ""),
        "；".join(str(b.get("detail") or "") for b in (data.get("blocking") or [])),
        "；".join(str(x) for x in (data.get("missing") or [])),
    ])


# ====================================================================== a) 点名等待意图
def _a_env(tmp_path: pathlib.Path) -> dict[str, Any]:
    """待机目标：`wait_any` 在账、自己名下没有计时器（真机 D1 的形态）。

    `request_wait_any` 的前置是"名下现存计时器 ≥ 1"，所以先起一条、起完就撤：
    撤掉之后 `waiters=[]`，只剩意图账那一行 —— 这正是真机那 7 条读到的形状。
    """
    env = _workspace(tmp_path)
    owner = str(env["owner"])
    child = _child(env["cond"], owner, role="D", status="done")
    env["child"] = {"task_id": child, "name": _register(env, owner, child)}
    # 另一条不属于它的计时器（真机上就是 B1 的 tm-000321/323/331）：意图是"等任意
    # 一条回来"，所以这一条也算"还没回来的东西"，必须被点名。
    other = _timer(env, owner, reason="等 D2 收口", after_sec=900.0, role="M")
    mine = _timer(env, child, reason="等 V 的签", after_sec=600.0, role="D")
    asked = CLK.request_wait_any(str(env["root"]), task_id=child, role="D",
                                 purpose="等任一计时器回来再收口")
    CLK.cancel_timer(str(env["root"]), str(mine.timer_id))
    CLK.reset_books()
    env["child"].update({"wait_id": str(asked.get("wait_id") or ""),
                         "other_timer": str(other.timer_id)})
    return env


def _a_problems(env: dict[str, Any]) -> list[str]:
    """(a) 的判据本体：拒信必须点名"它在等什么（意图 id）"与"还有哪几条没回来"。"""
    ctx = dict(env["child"])
    problems: list[str] = []
    res = _call(env, child_name=str(ctx["name"]))
    if not getattr(res, "ok", False):
        return [f"销号工具自己失败了：{getattr(res, 'error', res)}"]
    data = _data(res)
    if data.get("state") != "refused":
        problems.append(f"待机的目标 ⇒ 该受控拒绝，实际 state={data.get('state')!r}")
    blob = _blob(data)
    if str(ctx["wait_id"]) not in blob:
        problems.append(f"拒信没有点名等待意图 {ctx['wait_id']!r}：{blob}")
    if str(ctx["other_timer"]) not in blob:
        problems.append(f"拒信没有点名「还有哪一条没回来」（{ctx['other_timer']!r}）：{blob}")
    if "等任意计时器" not in blob:
        problems.append(f"拒信没有说清它在等什么：{blob}")
    if data.get("target_state") != "standby":
        problems.append(f"目标该读成待机（standby），实际 {data.get('target_state')!r}")
    if not (data.get("blocking") or []):
        problems.append("blocking 是空表（没说它卡在哪）—— 正是真机那 7 条的形态")
    if not (data.get("missing") or []):
        problems.append("missing 是空表（拒信一个挡路的都没点名）—— 正是真机那 7 条的形态")
    return problems


def test_a_a_standby_target_names_the_wait_intent_and_the_pending_timers(
        tmp_path: pathlib.Path) -> None:
    """a) 待机（等待意图在账、自己名下没有计时器）⇒ 拒信点名意图与"还有哪几条没回来"。

    改前红：`activity_snapshot.by_task` 丢了 `wait_any` ⇒ `retire_blocking()` 返回
    `[]`、`missing=[]`，拒信只剩「它在待机（还在等）」（真机 7 条逐字如此）。
    """
    env = _a_env(tmp_path)
    problems = _a_problems(env)
    assert problems == [], problems


# ====================================================================== 板项那一半（同一族）
def test_a2_an_open_board_item_is_named_with_its_state(tmp_path: pathlib.Path) -> None:
    """a 附：板项没清那一档也逐条点名（板项号 + 它的状态）——既有闸不许退化。"""
    env = _workspace(tmp_path)
    owner = str(env["owner"])
    child = _child(env["cond"], owner, role="E", status="done")
    name = _register(env, owner, child, role="E")
    item = env["cond"].open_item(kind="notice", role="E", expects="ack", action="notice",
                                 summary="一条没消的通知", called_by="M",
                                 parent_task_id=child, depth=3)
    res = _call(env, child_name=name)
    data = _data(res)
    assert data.get("state") == "refused", data
    blob = _blob(data)
    assert item in blob, blob
    assert "seen" in blob or "queued" in blob, blob
    assert item in [str(x.get("task_id") or "") for x in (data.get("open_items") or [])], data


# ====================================================================== b) 作废 ⇒ 放行
def _edge_env(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一条"沿边下发过停止通知"的边：父 → 子，通知项挂在子名下。"""
    env = _workspace(tmp_path)
    owner = str(env["owner"])
    parent = _child(env["cond"], owner, role="A", status="done")
    child = _child(env["cond"], parent, role="B", status="done")
    item = env["cond"].open_item(kind="notice", role="B", expects="ack", action="notice",
                                 summary="停止通知（stop）沿边下发", called_by="M",
                                 parent_task_id=child, depth=3)
    marks = env["cond"]._mark_stop_notified_many(parent, [(child, TS, item)])
    assert marks and marks[0][0], marks
    env["edge"] = {"parent": parent, "child": child, "item": item}
    return env


def _b_problems(env: dict[str, Any]) -> list[str]:
    """(b) 的判据本体：作废（六格留痕）之后这条边必须能认掉；ack 用同一个判据。"""
    ctx = dict(env["edge"])
    cond = env["cond"]
    problems: list[str] = []
    voided = cond.void_items([ctx["item"]], by_task_id=ctx["parent"],
                             why="收件人已收工，这条通知只剩挡住销号", revoke=True)
    if voided.get("voided") != [ctx["item"]]:
        return [f"夹具没作废成功：{voided}"]
    trace = CO.void_trace_of(cond._task(ctx["item"]) or {})
    if not (trace.get("by") and trace.get("at") and trace.get("mode")):
        return [f"夹具的作废留痕不齐：{trace}"]
    mark, why = cond.note_edge_release(ctx["parent"], child_task_id=ctx["child"])
    if not mark:
        problems.append(f"作废之后这条边仍然不许认（拒信：{why}）—— 互锁还没解开")
    if "expired" in str(why) and "ack" in str(why):
        problems.append(f"拒信仍按「只认 acked」判（{why}）")
    # 同一件事只在同一个判据下：ack 一条已作废的项 = 了结、不代任何人做决定。
    before = dict(cond._task(ctx["item"]) or {})
    ack = cond.ack_items([ctx["item"]], by_task_id=ctx["parent"])
    if ack.get("state") != "acked":
        problems.append(f"ack 一条已作废的项该回了结，实际 state={ack.get('state')!r}"
                        f"（refused={ack.get('refused')!r}）")
    codes = [str(x.get("code") or "") for x in (ack.get("results") or [])]
    if "already_settled_by_void" not in codes:
        problems.append(f"ack 没说清「靠作废了结」：{codes} / {ack.get('not_yours')!r}")
    if "not_yours" in (ack.get("refusal_codes") or []):
        problems.append("ack 又按「不是你的」拒了（两个口径还在各说各的）")
    after = dict(cond._task(ctx["item"]) or {})
    if (after.get("item_state"), after.get("item_close")) != (
            before.get("item_state"), before.get("item_close")):
        problems.append(f"ack 一个字节都不该写：{before} → {after}")
    return problems


def test_b_a_voided_stop_notice_no_longer_blocks_the_release(
        tmp_path: pathlib.Path) -> None:
    """b) 同一批板项已作废 ⇒ 允许认边 / 不许再卡；ack 与它同一判据。

    改前红：逐字重现真机 L7131/L7143「item_close='expired'、ack 落痕=没有 ⇒ 不许消边」。
    """
    env = _edge_env(tmp_path)
    problems = _b_problems(env)
    assert problems == [], problems


def _b2_problems(env: dict[str, Any]) -> list[str]:
    """(b2) 的判据本体：`expired` 而没有作废留痕 ⇒ 仍拒，且说"读不到完整的作废留痕"。"""
    ctx = dict(env["edge"])
    cond = env["cond"]
    row = dict(cond._task(ctx["item"]) or {})
    row["item_state"] = "done"
    row["item_close"] = "expired"
    row["inputs"] = [x for x in (row.get("inputs") or [])
                     if not str(x).startswith(("void-trace|", "revoke:expired:"))]
    with env["store"].tx("tasks", actor="fixture", note="fixture:expired") as tx:
        tx.upsert("tasks", row, note="fixture:expired")
    problems: list[str] = []
    mark, why = cond.note_edge_release(ctx["parent"], child_task_id=ctx["child"])
    if mark:
        problems.append(f"没有作废留痕的 expired 不该被认作已了结（mark={mark!r}）")
    if "作废留痕" not in str(why):
        problems.append(f"拒信没说清「读不到完整的作废留痕」：{why}")
    ack = cond.ack_items([ctx["item"]], by_task_id=ctx["parent"])
    if ack.get("state") != "refused":
        problems.append(f"ack 一条留痕不齐的 expired 项该受控拒绝，实际 {ack.get('state')!r}")
    if "作废留痕" not in str(ack.get("reason") or "") and not any(
            "作废留痕" in str(x.get("reason") or "") for x in (ack.get("refused") or [])):
        problems.append(f"ack 的拒信没说清读不到什么：{ack.get('refused')!r}")
    return problems


def test_b2_an_expired_item_without_a_void_trace_is_still_refused(
        tmp_path: pathlib.Path) -> None:
    """b2) `item_close="expired"` 而作废留痕读不到 ⇒ 受控拒（三态，不折成"已了结"）。"""
    env = _edge_env(tmp_path)
    problems = _b2_problems(env)
    assert problems == [], problems


# ====================================================================== c) 读不到
def _hollow_reading() -> dict[str, Any]:
    """待机而四个等待格全空的那一份读数（真机 7 条的形状；`wait_any` 那一格丢了）。"""
    return {"checked": True, "task_id": "t-000002", "state": "standby",
            "state_label": "待机", "status": "cancelled", "role": "D",
            "state_reason": "它挂着等任意计时器返回（wait_any=wa-000005）",
            "silent": False, "blocking": [], "waiters": [], "waiting_for": [],
            "busy_roots": [], "wait_any": {}, "deferred": False, "reason": ""}


def _c_problems(reading: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    blocking = CO.retire_blocking(reading)
    ref = CO.retire_refusal(reading, tid="t-000002", name="D1")
    if not blocking:
        problems.append("blocking 是空表（待机而四格全空，读数说不出它在等什么）")
    elif "unknown" not in [str(b.get("kind") or "") for b in blocking]:
        problems.append(f"读不到那一档该是 kind=unknown，实际 {blocking!r}")
    detail = "；".join(str(b.get("detail") or "") for b in blocking)
    if "读不到" not in detail:
        problems.append(f"blocking 没有说「读不到」：{detail}")
    if "activity_snapshot.by_task" not in detail:
        problems.append(f"blocking 没给读数来源：{detail}")
    if not (ref.get("missing") or []):
        problems.append("拒信的 missing 是空表（一个挡路的都没点名）")
    if "读不到" not in str(ref.get("why") or ""):
        problems.append(f"拒信原文没说「读不到」：{ref.get('why')!r}")
    return problems


def test_c_an_unreadable_wait_state_is_named_as_unreadable_not_as_no_blocker() -> None:
    """c) 待机而四格全空 ⇒ 拒信说"读不到"并给读数来源；空表不许再出现。

    三态纪律：「读不到」既不折成「没有挡路的」，也不折成「静默」。
    """
    problems = _c_problems(_hollow_reading())
    assert problems == [], problems


# ====================================================================== d) 反真空
def test_d_removing_the_naming_makes_a_and_c_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d) 反真空：把"点名挡路项"摘掉（`retire_blocking` 打桩成空表）⇒ a / c 必红。

    两端都要有：先证明真读数上 a / c 是安静的，再打桩证明它们真的在看那一格。
    """
    assert callable(CO.retire_blocking)
    env = _a_env(tmp_path)
    reading = _hollow_reading()
    assert _a_problems(env) == [], _a_problems(env)
    assert _c_problems(reading) == [], _c_problems(reading)

    monkeypatch.setattr(CO, "retire_blocking", lambda *a, **k: [])
    assert _a_problems(env), "把点名摘掉，a 却一声不吭（说明它没在看 blocking）"
    assert _c_problems(reading), "把点名摘掉，c 却一声不吭"
