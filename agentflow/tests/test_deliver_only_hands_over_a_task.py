"""交付闸门的派活形态：父派子只交代任务（不点名动作、不留待填的 action）。

## 这一组守什么（业主 2026-12-11 两条口径）

> 「如果是父派子，我们已有口径是不点名动作和参数，只交代任务」
> 「不留 action 这个参数待填」

| # | 判据 | 反真空 |
|---|---|---|
| 1 | 工作项 schema 里没有 `action` 格，`to_dict()` 也不写它；三件必须（对象号 / 缺什么 / 为什么开它）齐 | 把 `action` 加回 schema ⇒ 同一判据红 |
| 2 | 派出去的召唤不带 `action` 形参（位置参数只有目标角色；`params` 里只有 `task`） | 把动作名塞回调用（旧的 action + note 形态）⇒ 同一判据红 |
| 3 | task 文本点名对象号 / 缺什么 / 为什么开它；有建议时含"参考：多半是 …"与"你按自己的判断定动作与参数" | —— |
| 4 | 缺对象号 / 缺描述 / 缺原因 / 缺角色 ⇒ `unexpressible` + `missing` 点名缺格、零台账行 | —— |
| 5 | 老工作项行带 `action` ⇒ 读侧忽略它，并记 `legacy_action_ignored` | —— |

为什么把"动作建议"写进 task 而不是参数：业主口径是「如果想点名要子做的动作，由于不再写动作，
可以把参考意见写在任务里」。所以建议必须是参考语气，且不经过 `summon` 的任何形参。
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import make_dataclass
from typing import Any

import pytest

from agentflow import deliver as D
from agentflow.conductor import Conductor, LocalBackend, SummonResult
from agentflow.store import Store


class RecordingConductor:
    """只记下调用形状的替身主控：`*args` / `**kwargs` 原样收，便于判"有没有传 action"。"""

    def __init__(self, result: SummonResult | None = None) -> None:
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.result = result or SummonResult(task_id="t-000001", status="done", outcome="ok")

    def summon(self, *args: Any, **kwargs: Any) -> SummonResult:
        """记下这一笔，返回一个固定结果。"""
        self.calls.append((tuple(args), dict(kwargs)))
        return self.result


def _summon_call_problems(args: tuple[Any, ...], kwargs: dict[str, Any], *,
                          role: str) -> list[str]:
    """量一次召唤的调用形状：只许 `summon(role, params={"task": …})`。"""
    problems: list[str] = []
    if list(args) != [role]:
        problems.append(f"位置参数不止目标角色：{args!r}（action 被位置传进来了？）")
    if D.LEGACY_ACTION_KEY in kwargs:
        problems.append(f"召唤带了 action 形参：{kwargs[D.LEGACY_ACTION_KEY]!r}")
    params = kwargs.get("params")
    if not isinstance(params, dict) or set(params) != {"task"}:
        problems.append(f"params 不是只有 task 一格：{params!r}")
    roster = kwargs.get("roster")
    if isinstance(params, dict) and isinstance(roster, dict):
        if roster.get("task") != params.get("task"):
            problems.append("名册那句任务与 params['task'] 不是同一句")
    return problems


def _action_slot_problems(cls: Any) -> list[str]:
    """量一个工作项 schema 有没有留 `action` 待填；`cls` 可传旧形（反真空用）。"""
    fields = getattr(cls, "__dataclass_fields__", {}) or {}
    if D.LEGACY_ACTION_KEY in fields:
        return [f"工作项 schema 里还有 {D.LEGACY_ACTION_KEY!r} 这一格（不许留待填的动作）"]
    return []


def _item(**kw: Any) -> D.WorkItem:
    """造一条三件必须齐的工作项（个别测试再覆盖一格）。"""
    base: dict[str, Any] = {
        "id": "w-000001", "source": "criterion:overview.essence", "who": "G",
        "what": "对应表与现稿对不上", "object_id": "doc:000000",
        "evidence": ["稿子里的对应表还是旧稿那一版"],
    }
    base.update(kw)
    return D.WorkItem(**base)


def _workspace(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    """一个干净工作区（台账零行）。"""
    st = Store(tmp_path / "ws")
    st.init()
    return st, st.root


# ---------------------------------------------------------------- 1：工作项不留 action


def test_a_work_item_has_no_action_slot():
    """正控：工作项 schema 与落盘形态里都没有 `action`；三件必须各有自己的格。"""
    assert _action_slot_problems(D.WorkItem) == [], (
        "工作项 schema 里还留着 action ⇒ 「不留待填的动作」这条口径没落地")
    row = _item().to_dict()
    assert D.LEGACY_ACTION_KEY not in row, row
    for key in ("object_id", "what", "source"):
        assert key in row and row[key], f"工作项少了 {key} 这一格：{row}"


def test_anti_vacuum_adding_the_action_slot_back_turns_it_red():
    """反真空：把 `action` 加回 schema ⇒ 上面那条判据当场红。

    这里用旧形的 dataclass 跑同一个判据函数。判据不是"源码里搜不到这个词"，
    而是"这个 schema 的字段集里没有它"——所以换一个带 action 的 schema 就必须报红。
    """
    legacy = make_dataclass("LegacyWorkItem", [("id", str), ("action", str)])
    assert _action_slot_problems(legacy), "把 action 加回 schema 之后判据没红 ⇒ 正控是空转"


# ---------------------------------------------------------------- 2 / 3：召唤形态与 task 文本


def test_dispatch_summons_without_any_action_argument(tmp_path: pathlib.Path):
    """正控：派出去的是"只有目标角色 + task"的一次召唤，没有 action 形参。"""
    _st, root = _workspace(tmp_path)
    rec = RecordingConductor()
    out = D.dispatch_work_items({"conductor": rec, "session_root": root},
                                [_item(suggested_action="doc.refresh_markdown（要 doc_id）")])
    assert out and out[0]["dispatch"] == "dispatched", out
    assert len(rec.calls) == 1, rec.calls
    args, kwargs = rec.calls[0]
    assert _summon_call_problems(args, kwargs, role="G") == [], (args, kwargs)


def test_task_text_carries_the_three_musts_and_the_optional_hint():
    """正控：task 文本里有对象号 / 缺什么 / 为什么开它；建议是参考语气。"""
    task, missing = D.task_text_of(
        _item(suggested_action="doc.refresh_markdown（要 doc_id）"))
    assert missing == ()
    assert "doc:000000" in task
    assert "对应表与现稿对不上" in task
    assert "criterion:overview.essence" in task
    assert "参考：多半是 doc.refresh_markdown（要 doc_id）" in task
    assert "你按自己的判断定动作与参数" in task


def test_dispatch_passes_the_composed_task_verbatim(tmp_path: pathlib.Path):
    """正控：派出去的那句 task 就是 `task_text_of` 拼出来的那一句（没有二次加工）。"""
    _st, root = _workspace(tmp_path)
    item = _item(suggested_action="doc.refresh_markdown（要 doc_id）")
    rec = RecordingConductor()
    out = D.dispatch_work_items({"conductor": rec, "session_root": root}, [item])
    assert out[0]["task"] == D.task_text_of(item)[0]
    assert rec.calls[0][1]["params"]["task"] == out[0]["task"]


def test_anti_vacuum_stuffing_the_action_back_into_the_call_turns_it_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    """反真空：把旧的"点名动作 + 只传 note"形态塞回唯一那个召唤口 ⇒ 形状判据红。"""
    _st, root = _workspace(tmp_path)

    def _old_style(conductor: Any, role: str, task: str, *,
                   budget: Any = None) -> Any:
        """改前的形态：点名动作，参数只有一句 note。"""
        return conductor.summon(role, "doc.refresh_markdown", {"note": task},
                                by="M", budget=budget)

    monkeypatch.setattr(D, "_summon_task_only", _old_style)
    rec = RecordingConductor()
    out = D.dispatch_work_items({"conductor": rec, "session_root": root}, [_item()])
    assert out[0]["dispatch"] == "dispatched", out
    args, kwargs = rec.calls[0]
    assert _summon_call_problems(args, kwargs, role="G") != [], (
        "把动作名塞回调用之后形状判据仍然绿 ⇒ 正控钉不住「不点名动作」")


# ---------------------------------------------------------------- 4：拼不出来就受控拒


@pytest.mark.parametrize("slot", ["who", "object_id", "what", "source"])
def test_a_missing_slot_is_unexpressible_and_leaves_no_ledger_row(
        tmp_path: pathlib.Path, slot: str):
    """正控（受控拒）：缺三件必须之一或缺角色 ⇒ `unexpressible` + 点名缺格 + 零台账行。"""
    st, root = _workspace(tmp_path)
    item = _item(**{slot: ""})
    cond = Conductor(st, backend=LocalBackend({}))
    out = D.dispatch_work_items({"conductor": cond, "session_root": root}, [item])
    assert out and out[0]["dispatch"] == "unexpressible", out
    assert out[0]["task_id"] is None, out
    assert slot in out[0]["missing"], out
    assert not out[0].get("task"), out
    assert st.rows("tasks") == [], f"缺 {slot} 却留下了台账行（装作派出去了）"
    assert D.read_work_items(root) == [], f"缺 {slot} 却写了已派的工作项"


def test_no_conductor_is_refused_not_dispatched(tmp_path: pathlib.Path):
    """正控：任务拼得出来但没有主控 ⇒ `refused`，不是 `dispatched`。"""
    _st, root = _workspace(tmp_path)
    out = D.dispatch_work_items({"conductor": None, "session_root": root}, [_item()])
    assert out[0]["dispatch"] == "refused", out
    assert out[0]["task_id"] is None and out[0]["task"], out


# ---------------------------------------------------------------- 5：老行读侧兼容


def test_a_legacy_work_item_action_is_ignored_on_read(tmp_path: pathlib.Path):
    """正控（读侧兼容）：历史行带 `action` ⇒ 读出来没有它，并记 `legacy_action_ignored`。"""
    _st, root = _workspace(tmp_path)
    path = root / D.WORK_ITEMS_NAME
    row = {"id": "w-000001", "source": "criterion:x", "who": "G", "what": "改稿",
           "object_id": "doc:000000", "action": "doc.refresh_markdown", "status": "open"}
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    got = D.read_work_items(root)
    assert got and D.LEGACY_ACTION_KEY not in got[0], got
    assert got[0]["legacy_action_ignored"] is True, got


# ---------------------------------------------------------------- 闸门把对象号带进工作项


def test_gate_carries_the_object_number_into_every_work_item(tmp_path: pathlib.Path):
    """正控：`gate(object_id=…)` 落下的每条工作项都带同一个对象号。"""
    _st, root = _workspace(tmp_path)
    res = D.gate("object", "没有标题的一段 TODO 文字\n", session_root=root, seam=None,
                 criteria=["overview.essence"], object_id="doc:000000")
    assert res.work_items, "夹具没有产出工作项（判据失去对象）"
    assert all(w.object_id == "doc:000000" for w in res.work_items), [
        w.to_dict() for w in res.work_items]
