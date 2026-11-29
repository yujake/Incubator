"""PROGRESS-SID 判据（2026-11-24 真机 lp-ball-22）：进度事件必须落在「这一趟 run」的会话里。

## 现场（可复算）

跑的是 sid `2026-11-22n` 的一趟（命令行 `--sid 2026-11-22n`）。`sessions/` 下：

- `2026-11-22n.jsonl`（5.9 MB，这一趟的真会话）；
- `2026-11-24.jsonl`（20 行，全是 `agent_tool_progress`，每条都带
  `task_id=t-000004`、`role=B`、`payload.tool=own.run_once`）。

`out/steps/t-000004.jsonl` 里同一批 20 行心跳的 `sid` 也是 `2026-11-24`（同一支
`extractbudget.task_identity()`）。网页端 `/api/state` 把那份 20 行的文件读成
「轮次之外的零散事件」（`orphan_summary` 里一组：`sid=2026-11-24`、
`kinds=["agent_tool_progress"]`）。

根因：`task_identity()` 的会话号读 `sessions.session_id()`（环境变量
`AGENTFLOW_SESSION` 优先、否则当天日期），而台账号读 `conductor.current_task_id()`
（run 上下文）。`--sid` 是命令行参数，真机进程里没有这个环境变量 ⇒ 日期那一档。

## 五条读数（施工单 a–e 逐条对应用例名）

- a 在跑的一趟里写进度 ⇒ 落在该趟 sid 的会话文件里（且不在任何别的会话文件里）；
- b 不许产生 `sessions/<今天日期>.jsonl`（跑完一趟后断言它不存在）；
- c 反真空：把 sid 传递摘掉 ⇒ a 必红（且不是"改道日期档"——那一份也不许出现）；
- d 负控：离线工具（没有 run）仍写自己的会话 —— 不许把兜底一刀切死；
- e `webui` 的 `orphans` 里不再出现 `agent_tool_progress`（构造一场小 run：run 两端 + 真进度）。

## 夹具复用

`_pages` / `_workspace` / `_agent` / `_Clock` / `_Client` 是
`test_b_run_once_stops_at_its_budget.py` 里那一套（同一个 `AgentB` + 真
`LLMExtractor` + 假钟 + 假模型客户端）。这里不复制第二份：两份夹具一旦分家，
"哪一份才是生产那一趟"就说不清了。
"""

from __future__ import annotations

import pathlib

import pytest

from agentflow import conductor as COND
from agentflow import extractbudget as EB
from agentflow import sessions as SS
from agentflow.webui import state as STATE

# 同目录夹具（pytest 的 prepend 导入模式把 `tests/` 放进 sys.path）。
from test_b_run_once_stops_at_its_budget import (  # noqa: E402
    _Client, _Clock, _agent, _pages, _workspace)

#: 这一趟 run 的会话号（不许写成日期形状：那样 b 就分不清"对的号"与"兜底的号"）。
SID = "progress-sid-run"
#: 这一趟的台账号（与 `calling_as` 挂的是同一个号 —— 真机里由台账分配）。
TID = "t-000901"


def _root_path(root) -> pathlib.Path:
    """夹具里 `root` 可能是 `Store`，也可能是路径（`Path` 自己有 `.root`，不能靠它）。"""
    if isinstance(root, pathlib.PurePath):
        return pathlib.Path(root)
    return pathlib.Path(str(getattr(root, "root", root)))


def _progress(root, sid: str) -> list[dict]:
    """某一场会话里的进度事件（读口与网页端同一个：`sessions.read_session`）。"""
    events, _problems = SS.read_session(_root_path(root), sid)
    return [e for e in events if e.get("kind") == EB.PROGRESS_KIND]


def _all_progress_sids(root) -> dict[str, int]:
    """盘上每一场会话各有几条进度事件（用来判"没有写到别处"）。"""
    folder = _root_path(root) / "sessions"
    if not folder.is_dir():
        return {}
    out: dict[str, int] = {}
    for p in sorted(folder.glob("*.jsonl")):
        got = _progress(root, p.stem)
        if got:
            out[p.stem] = len(got)
    return out


def _run_budgeted(store, *, sid: str | None, tid: str = TID, pages: int = 6,
                  wrapped: bool = True):
    """跑一趟真的 `AgentB.run_once()`（预算到点）；`sid=None` = 故意摘掉会话号传递。

    `wrapped=False`：完全不在 run 上下文里（离线工具那一档，判据 d）。
    """
    text_pages = _pages(pages)
    _workspace(store, text_pages)
    clock = _Clock()
    client = _Client(clock)
    b = _agent(store, text_pages, clock=clock, client=client, budget_sec=150.0, tick_sec=60.0)
    if not wrapped:
        return b.run_once()
    kw = {"session_root": str(store.root)}
    if sid is not None:
        kw["sid"] = sid
    with COND.calling_as(tid, "B", **kw):
        return b.run_once()


# ------------------------------------------------------------------ a 落在本趟会话


def test_a_progress_lands_in_the_session_of_the_running_trip(store, monkeypatch):
    """a. 在跑的一趟里写进度 ⇒ 落在该趟 sid 的会话文件里，且不在任何别的会话文件里。

    真机没有设置 `AGENTFLOW_SESSION`（`--sid` 只是命令行参数），所以这里显式摘掉它：
    这一条判的正是"会话号从 run 上下文来，不从环境来"。
    """
    monkeypatch.delenv("AGENTFLOW_SESSION", raising=False)
    res = _run_budgeted(store, sid=SID)

    # 正控：这一趟真的跑到了预算点（否则"没有进度"可以靠"根本没跑"骗过去）
    assert res.stopped_budget is True, res.to_dict()

    events = _progress(store, SID)
    assert events, (f"这一趟的进度一条都没落进 sessions/{SID}.jsonl —— "
                    f"盘上的进度分布：{_all_progress_sids(store.root)}")
    assert all(e.get("task_id") == TID for e in events), events[:2]
    assert all(e.get("role") == "B" for e in events), events[:2]
    payload = events[-1]["payload"]
    assert payload["tool"] == "own.run_once", payload
    assert payload["used_sec"] is not None and payload["remaining_sec"] is not None, payload
    assert payload["limit_sec"] == 150.0, payload

    # 只落在这一场（没有第二份副本）
    assert _all_progress_sids(store.root) == {SID: len(events)}, _all_progress_sids(store.root)

    # ④ `out/steps/<台账号>.jsonl` 的心跳用同一套 sid：那一格必须是这一趟的号
    beats = COND.step_beats(str(store.root))
    assert beats["checked"] is True, beats
    row = beats["by_task"].get(TID) or {}
    assert row.get("sid") == SID, (f"步心跳的 sid 是 {row.get('sid')!r}，"
                                   f"不是这一趟的 {SID!r}（同一支 task_identity）")
    assert row.get("step") == 0, row      # 进度不算"多走一步"


# ------------------------------------------------------------------ b 不许出现日期档


def test_b_the_default_date_session_file_is_never_created(store, monkeypatch):
    """b. 跑完一趟后 `sessions/<今天日期>.jsonl` 不存在（或存在且 0 行）。

    反真空两半：这一趟的会话文件必须有进度（否则"没有日期文件"可以靠
    "什么都没写"骗过去）；日期文件必须没有内容。
    """
    monkeypatch.delenv("AGENTFLOW_SESSION", raising=False)
    fallback = SS.session_id()          # 摘掉 run 之后 `append` 会退到的那一份的名字
    res = _run_budgeted(store, sid=SID)
    assert res.stopped_budget is True, res.to_dict()

    fallback_path = store.root / "sessions" / f"{fallback}.jsonl"
    size = fallback_path.stat().st_size if fallback_path.exists() else 0
    assert size == 0, (f"sessions/{fallback}.jsonl 有 {size} 字节 —— 这就是日期兜底档；"
                       f"内容前两行：{fallback_path.read_text('utf-8')[:300]!r}")
    # 目录里只该有这一趟那一份
    names = sorted(p.name for p in (store.root / "sessions").glob("*.jsonl"))
    assert names == [f"{SID}.jsonl"], names
    # 正控：这一份真的是进度（不是空文件）
    assert _progress(store, SID), "这一趟一份进度都没写 ⇒ b 的『没有日期档』是真空的"


# ------------------------------------------------------------------ c 反真空


def test_c_removing_the_sid_propagation_turns_a_red(store, monkeypatch):
    """c. 反真空：把 sid 传递摘掉（`calling_as` 只挂台账号）⇒ a 必红。

    摘法用的是真机那一种：run 上下文里没有会话号（改前的
    `task_identity()` 读环境变量/日期，正好在这一档误报成"今天"）。
    两头都判：
    1. a 那句断言在摘掉时必须不成立；
    2. 不是"改道到日期档"—— `sessions/<今天日期>.jsonl` 也不许出现（写错会话
       与丢一条事件不是同一档，但都不能靠"反正也读得到"糊过去）；
    3. 不静默：`progress_problem()` 说清了为什么没写。
    """
    monkeypatch.delenv("AGENTFLOW_SESSION", raising=False)
    fallback = SS.session_id()
    res = _run_budgeted(store, sid=None)          # 摘掉 sid= 这一格
    # 正控：这一趟照样跑完了预算（不是"没跑所以没写"）
    assert res.stopped_budget is True, res.to_dict()

    with pytest.raises(AssertionError):
        assert _progress(store, SID), "摘掉 sid 后进度仍落在本趟会话里 ⇒ a 那条判据是真空的"

    assert not (store.root / "sessions" / f"{fallback}.jsonl").exists(), \
        "摘掉 sid 后进度改道到了日期兜底档 ⇒ 缺陷只是换了个文件"
    assert EB.progress_problem(), "进度没写却什么也没说 ⇒ 静默丢事件"
    assert "会话号没传下来" in EB.progress_problem(), EB.progress_problem()


# ------------------------------------------------------------------ d 离线负控


def test_d_an_offline_tool_still_writes_its_own_session(store, monkeypatch):
    """d. 负控：离线工具（没有 run）仍写自己的会话 —— 不许把兜底一刀切死。

    离线工具（直调 `run_once`，没有 `calling_as`）的合法落点就是
    `sessions.session_id()`：环境变量若给了就用它。这一条守的是"把日期兜底
    从「在跑的」写路径上摘掉"不等于"把它从产品里摘掉"。
    """
    monkeypatch.setenv("AGENTFLOW_SESSION", "progress-sid-offline")
    res = _run_budgeted(store, sid=None, wrapped=False)    # 没有 run（不在 calling_as 里）
    assert res.stopped_budget is True, res.to_dict()

    events = _progress(store, "progress-sid-offline")
    assert events, (f"离线工具自己的会话里没有进度 ⇒ 兜底被一刀切死了；"
                    f"盘上分布：{_all_progress_sids(store.root)}")
    assert all(not e.get("task_id") for e in events), events[:2]   # 没有台账号（离线）
    assert EB.progress_problem() == "", EB.progress_problem()
    # 离线契约只认环境变量：日期档照样不该被写
    assert _all_progress_sids(store.root) == {"progress-sid-offline": len(events)}, \
        _all_progress_sids(store.root)
    # 没有台账号 ⇒ 步轨迹不写（`stamp_step_beat` 的既有契约：不编一个号）
    steps_dir = store.root / "out" / "steps"
    assert not steps_dir.is_dir() or not list(steps_dir.glob("*.jsonl"))


# ------------------------------------------------------------------ e orphans 清零


def test_e_orphans_do_not_show_agent_tool_progress(store, monkeypatch):
    """e. 网页端 `snapshot()` 的 `orphans` 里不再出现 `agent_tool_progress`。

    构造一场小 run：一条 `agent_run_start`、真进度（预算到点那条路）、一条
    `agent_run_end`，三段落在同一个 sid 上 —— 这正是真机里 `AgentLoop` 围出来的形状。
    改前那些进度在「另一个文件」（日期档）里、且那个文件里没有任何 run 起点，于是
    整份被读成「轮次之外的零散事件」；改后它们在本场会话的 run 跨度之内。
    """
    monkeypatch.delenv("AGENTFLOW_SESSION", raising=False)
    # run 的两端（真机由 `AgentLoop` 写；形状与 `agent_loop` 的收工事件同构）
    SS.append(store.root, {"kind": "agent_run_start", "role": "B", "task": "probe",
                           "task_id": TID}, sid=SID)
    res = _run_budgeted(store, sid=SID)
    assert res.stopped_budget is True, res.to_dict()
    SS.append(store.root, {"kind": "agent_run_end", "role": "B", "task_id": TID,
                           "stop_reason": "no_progress_limit", "steps": 1,
                           "spend": {"calls": 0, "usd": 0.0}}, sid=SID)

    snap = STATE.snapshot(store.root, sid=SID)

    # 正控：快照真的读到了这一场、这一趟（否则"没有 orphans"可以是"什么都没读到"）
    assert snap["tri"] == "computed", snap["problems"]
    rows = {str(s["sid"]): s for s in snap["sessions"]}
    assert SID in rows, sorted(rows)
    assert rows[SID]["events_seen"] >= 3, rows[SID]
    assert rows[SID]["runs"] == 1, rows[SID]

    # e 的读数：`orphans` 里没有这一种事件（任何一场会话都不许有）
    kinds = {str(o.get("kind")) for o in snap["orphans"]}
    assert EB.PROGRESS_KIND not in kinds, (
        f"orphans 里还有 {EB.PROGRESS_KIND}："
        f"{[o for o in snap['orphans'] if o.get('kind') == EB.PROGRESS_KIND][:3]}")
    assert snap["orphans"] == [], snap["orphans"]
    # `orphan_summary` 若按组给（webui 这一格在改），组里也不许有这一种
    for group in (snap.get("orphan_summary") or {}).get("groups") or []:
        assert EB.PROGRESS_KIND not in (group.get("kinds") or []), group
    # 也不许冒出"日期兜底会话"（那是这批事件改前的落点）
    assert not [s for s in snap["sessions"] if str(s["sid"]) == SS.session_id()], \
        [s["sid"] for s in snap["sessions"]]
