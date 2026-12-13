# -*- coding: utf-8 -*-
"""② 判据：`uncalled_actions_reading` 不再把"真的调过 `own.*`"读成"没被召唤过"。

## 病是什么（审计 `temp/audit-de/REPORT.md` §1.4、§5 的次优先那条）

这张读数原来只数 `tasks.action`（`conductor.uncalled_actions_reading` 的旧实现），而 M 的
派活工具今天恒写 `action=""` —— `conductor.summon` 的 `properties` 里没有 `action` 这一格，
点哪个动作由被派者自己定（`tools/conductor_tools.py` 的 `conductor.summon`）。于是子 D 那一趟
真调了 `own.write_report` / `own.run_round`，台账上仍然只是一行 `action=""` 的派活
⇒ 14 条动作在读数里全是"没被召唤过"。这不是"没人派"，是「读数瞎了」（假零）。

## 现在的口径

两处现算：① `tasks` 里 `action` 非空的行（老台账）；② `sessions/*.jsonl` 里 `agent_step`
的实际工具调用 —— `own.<动作>`，或该动作的同名工具（`verify.run_experiment` /
`search.walk_citations` 这一类，反面索引由 `capabilities.matching_tool_name` 现算）。
`action` 空不再等于"没被召唤"。

## 这一条判四件事

- a 正控（钉现状为病）：真派活（`action=""`）+ 子 D 真调 `own.write_report` ⇒ 读数非零，
  且 `called.sessions` 数到它、`called.tasks` 是 0；
- b 同名工具也算：`verify.run_experiment` 真被调过 ⇒ `E.run_experiment` 不在清单里；
- c 顶层受控拒不算"调过"：`D.ingest` 被拒过 ⇒ 它仍在 `uncalled` 里，另进 `refused`
  （"提出过"不许冒充"做过"）；
- d 反真空：把第二处来源摘掉（退回只数 `tasks.action`）⇒ 同一条正控又变回全零（红）。
"""

from __future__ import annotations

import pathlib

import pytest

from agentflow import capabilities as C
from agentflow import conductor as CD
from agentflow import sessions as SS
from agentflow.store import Store

TS = "2026-12-11T00:00:00+08:00"
SID = "s-s02"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _dispatch_row(st: Store, task_id: str = "t-000001") -> None:
    """M 的派活行：真的生产形状 —— `action=""`（动作由被派者自己选）。"""
    with st.tx("tasks", actor="test", note="s02") as tx:
        tx.upsert("tasks", {
            "task_id": task_id, "role": "D", "action": "", "called_by": "M",
            "parent_task_id": None, "depth": 2, "input_key": "own@d",
            "status": "done", "outcome": "ok", "refusal_reason": None,
            "instance": "", "detail": "派了一个子 D（没有点动作）", "error": None,
            "started_at": TS, "ended_at": TS, "tokens": 0, "usd": 0.0,
            "artifacts": [], "inputs": [],
        }, note="s02")


def _step(root: pathlib.Path, tool: str, *, role: str = "D",
          refusal: bool = False, index: int = 1) -> None:
    """一条 `agent_step`：`shape=tool`、真工具名、结果里带规范名 `tool`。

    与生产形状逐格对齐（`agent_loop` 落事件那一处）：`payload` 是模型写下的那一份，
    `result.tool` 是 `_do_tool` 换成规范名之后的那一份。顶层受控拒在 `result` 上带
    `kind=action_needs_a_summoned_child`（`capabilities.TOP_LEVEL_ACTION_REFUSAL_KIND`）。
    """
    result: dict = {"tool": tool, "ok": not refusal}
    if refusal:
        result.update({"ok": False, "kind": C.TOP_LEVEL_ACTION_REFUSAL_KIND,
                       "meta": {"kind": C.TOP_LEVEL_ACTION_REFUSAL_KIND}})
    SS.append(root, {
        "kind": "agent_step", "role": role, "task_id": "t-000001", "index": index,
        "shape": "tool",
        "payload": {"name": tool, "args": {}, "why": "判据夹具"},
        "result": result, "ts": TS,
    }, sid=SID)


def _uncalled(got: dict) -> set[tuple[str, str]]:
    return {(str(x["role"]), str(x["action"])) for x in got["uncalled"]}


def test_a_a_real_own_call_is_not_a_false_zero(tmp_path: pathlib.Path) -> None:
    """a 正控（钉现状为病）：`action=""` 的派活 + 真 `own.write_report` ⇒ 读数非零。"""
    st = _ws(tmp_path)
    _dispatch_row(st)
    _step(st.root, "own.write_report")
    got = CD.uncalled_actions_reading(st)

    assert got["checked"] is True, got
    assert got["called_total"] > 0, (
        "真调过 own.write_report 却一个调过的动作都数不出来 —— 这就是那个假零："
        f"{got}")
    assert got["called"]["sessions"] >= 1, got
    assert got["called"]["tasks"] == 0, (
        "这一趟的派活行写的是 action=\"\" ⇒ `tasks` 那一处不该数到它"
        f"（数到了说明判据不是按真形状造的）：{got}")
    assert ("D", "write_report") not in _uncalled(got), got["uncalled"]
    assert got["count"] == got["declared_total"] - got["called_total"], got


def test_b_a_same_named_tool_also_counts(tmp_path: pathlib.Path) -> None:
    """b 正控：同名工具真被调过 ⇒ 那条动作也不在清单里（`verify.run_experiment`）。"""
    st = _ws(tmp_path)
    _dispatch_row(st)
    _step(st.root, "verify.run_experiment", role="E")
    got = CD.uncalled_actions_reading(st)
    assert ("E", "run_experiment") not in _uncalled(got), (
        "E.run_experiment 有同名工具 `verify.run_experiment`，调过它就该算调过："
        f"{got['uncalled']}")
    # 反面：同名的另一条（`E.evidence_for` ↔ `verify.evidence_for`）没调过，仍在清单里。
    assert ("E", "evidence_for") in _uncalled(got), got["uncalled"]


def test_c_a_top_level_refusal_is_not_a_call(tmp_path: pathlib.Path) -> None:
    """c 三态：顶层受控拒是"提出过、没跑过" ⇒ 仍在 `uncalled`，另进 `refused`。"""
    st = _ws(tmp_path)
    _dispatch_row(st)
    _step(st.root, "D.ingest", role="D", refusal=True)
    got = CD.uncalled_actions_reading(st)
    assert ("D", "ingest") in _uncalled(got), (
        "顶层那道受控拒发生在 handler 之前（动作一次都没跑），不算调过："
        f"{got['uncalled']}")
    refused = {(str(x["role"]), str(x["action"])) for x in got["refused"]}
    assert ("D", "ingest") in refused, got["refused"]


def test_d_reverse_vacuum_counting_only_tasks_action_is_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d 反真空：把第二处来源摘掉（退回只数 `tasks.action`）⇒ 正控那条当场变全零。"""
    st = _ws(tmp_path)
    _dispatch_row(st)
    _step(st.root, "own.write_report")
    healthy = CD.uncalled_actions_reading(st)
    assert healthy["called_total"] > 0, healthy

    # 改前的读法：只数 `tasks.action` —— 会话事件那一半不存在。
    monkeypatch.setattr(
        CD, "_actions_called_in_sessions",
        lambda root, declared, by_tool: (set(), set(), {
            "checked": True, "reason": "", "files": 1, "records": 1,
            "bad_lines": 0, "unreadable_files": [], "steps": 1}))
    broken = CD.uncalled_actions_reading(st)
    assert broken["called_total"] == 0, (
        "只数 tasks.action 时 still 数到了调用 —— 反真空没成立（这份夹具没有示范旧读法）"
        f"：{broken}")
    assert broken["count"] == broken["declared_total"], broken
    assert ("D", "write_report") in _uncalled(broken), broken["uncalled"]


def test_e_unreadable_sessions_are_not_a_zero(tmp_path: pathlib.Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """三态：会话读不出来 ⇒ `checked=False` + 理由，不许折成"全都没被调用"。"""
    st = _ws(tmp_path)
    _dispatch_row(st)

    def _boom(*_a, **_k):
        raise OSError("会话读盘失败")

    monkeypatch.setattr(SS, "read_all_sessions", _boom)
    got = CD.uncalled_actions_reading(st)
    assert got["checked"] is False and "会话读盘失败" in got["reason"], got
    assert got["uncalled"] == [] and got["declared_total"] == 0, got
