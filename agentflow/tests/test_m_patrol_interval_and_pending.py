"""M 的定时轮查（轮询）：间隔三档可调（20/30/50 分钟）+ 每个子带 pending 项读数。

2026-12-19 业主：
- 「给 M 的定时轮询机制的间隔时间做成可调的参数（就像之前把 V 的三轮发签的 3
  做成可调的一样），设 3 档：20 分钟、30 分钟、50 分钟」；
- 「M 轮询工具需在轮到每个子时显示与之有关的 pending 项，将这个读数补进工具。
  请注意这些工具和读数都是已有实现的，你只需做接线」。

间隔：`settings.patrol.interval_min`（环境变量 `AGENTFLOW_PATROL_INTERVAL_MIN`
优先），缺省 20；`clockpatrol.start_patrol_timer` / `patrol_sop_text` 现读，
M 提示词渲染时把写死的 20 分钟 / 1200 秒换成现读值（specs/m.py 在禁改区不动）。
pending：`conductor.patrol` 每一项新增 `pending = {checked,count,items,reason}`，
是既有读数 `open_items_of(code)` 与 `open_items_for(role, instance)` 的并集。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import clockpatrol as CP  # noqa: E402
from agentflow import settings as ST  # noqa: E402
from agentflow.conductor import Conductor, LocalBackend  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import conductor_tools as CT  # noqa: E402


# ====================================================================== 间隔：设置三档

def test_a_patrol_interval_defaults_to_twenty_and_accepts_three_choices(
        tmp_path: pathlib.Path) -> None:
    assert ST.patrol_interval_reading(env={})["value"] == 20
    assert ST.patrol_interval_min(env={}) == 20
    for raw, want in (("20", 20), ("30", 30), ("50", 50)):
        got = ST.patrol_interval_reading(env={"AGENTFLOW_PATROL_INTERVAL_MIN": raw})
        assert (got["value"], got["source"], got["source_env"]) == (
            want, "env", "AGENTFLOW_PATROL_INTERVAL_MIN"), got
        assert got["problem"] == "", got
    path = tmp_path / "settings.json"
    path.write_text('{"patrol": {"interval_min": "50"}}', encoding="utf-8")
    assert ST.patrol_interval_min(path, env={}) == 50
    got = ST.patrol_interval_reading(path, env={})
    assert (got["source"], got["value"]) == ("settings", 50), got


def test_b_invalid_patrol_interval_is_refused_by_reading_and_writer() -> None:
    got = ST.patrol_interval_reading(env={"AGENTFLOW_PATROL_INTERVAL_MIN": "25"})
    assert got["problem"] and got["value"] == 20, got
    with pytest.raises(ValueError):
        ST.patrol_interval_min(env={"AGENTFLOW_PATROL_INTERVAL_MIN": "25"})
    for bad in ("25", "10", "0", "abc"):
        seg, why = ST._clean_flat(ST.PATROL_SECTION, "", {"interval_min": bad},
                                  ST.PATROL_KEYS)
        assert seg == {} and "20" in why and "50" in why, (bad, seg, why)
    for good in ST.PATROL_INTERVAL_CHOICES:
        seg, why = ST._clean_flat(ST.PATROL_SECTION, "", {"interval_min": good},
                                  ST.PATROL_KEYS)
        assert seg == {"interval_min": good} and why == "", (good, seg, why)


# ====================================================================== 间隔：时钟与教法现读

def test_c_thirty_minute_setting_mounts_thirty_minute_patrol_and_says_so(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENTFLOW_PATROL_INTERVAL_MIN", "30")
    root = tmp_path / "ws"
    root.mkdir()
    got = CP.start_patrol_timer(root, task_id="t-000001", role="M")
    assert got.get("checked") is True and got.get("mounted") is True, got
    assert float(got.get("interval_sec") or 0) == 1800.0, got
    assert "30 分钟" in str(got.get("reason") or ""), got
    sop = CP.patrol_sop_text()
    assert "每 30 分钟一次" in sop, sop[:120]
    assert CP.patrol_interval_sec() == 1800.0


def test_d_m_prompt_follows_the_configured_interval(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from agentflow import agent_prompts as AP
    from agentflow.tools import build_registry

    reg = build_registry().registry
    monkeypatch.delenv("AGENTFLOW_PATROL_INTERVAL_MIN", raising=False)
    default = AP.system_prompt("M", registry=reg)
    assert "等 20 分钟 + 周期性巡查" in default
    assert "every_sec=1200" in default

    monkeypatch.setenv("AGENTFLOW_PATROL_INTERVAL_MIN", "50")
    got = AP.system_prompt("M", registry=reg)
    assert "等 50 分钟 + 周期性巡查" in got, got[:200]
    assert "下一个 50 分钟轮查计时器" in got
    assert "every_sec=3000" in got
    assert "等 20 分钟 + 周期性巡查" not in got
    assert "every_sec=1200" not in got
    # 其他角色的提示词不跟着 M 的轮查间隔变（同一渲染口只改 M）。
    other = AP.system_prompt("D", registry=reg)
    assert "every_sec=1200" in other or "轮查" not in other


# ====================================================================== 每个子的 pending 项

def _agent(box: Conductor, *, role: str, parent: str | None, depth: int,
           detail: str) -> str:
    return box._write_new_row({
        "role": role, "action": "run", "called_by": "M" if parent else "user",
        "parent_task_id": parent, "depth": depth, "input_key": "patroltest:" + detail,
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": "", "detail": detail, "error": None,
        "started_at": "2026-12-19T23:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": "", "expects": "", "item_state": "", "item_close": "",
        "seen_by": "", "seen_step": None, "keep_alive": False,
    }, note="patroltest:agent")


def test_e_patrol_shows_each_childs_related_pending_items_only(
        tmp_path: pathlib.Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    st = Store(root)
    st.init()
    box = Conductor(st, policy=None, backend=LocalBackend({}))
    m = _agent(box, role="M", parent=None, depth=1, detail="top")
    f = _agent(box, role="F", parent=m, depth=2, detail="F1")
    b = _agent(box, role="B", parent=m, depth=2, detail="B1")
    owned = box.open_item(kind="notice", role="F", expects="work", action="notice",
                          summary="owned-by-F", called_by="clock",
                          parent_task_id=f, depth=3, input_key="owned:F")
    addressed = box.open_item(kind="notice", role="F", expects="ack", action="notice",
                              summary="role-addressed-F", called_by="clock",
                              parent_task_id=None, depth=1, input_key="addr:F")
    other = box.open_item(kind="notice", role="B", expects="work", action="notice",
                          summary="role-addressed-B", called_by="clock",
                          parent_task_id=None, depth=1, input_key="addr:B")

    got = CT._patrol_reading(box, here=m)
    assert got["checked"] is True, got
    by = {str(i["code"]): i for i in got["items"]}
    assert set(by) == {f, b}, by
    fp = by[f]["pending"]
    assert fp["checked"] is True, fp
    assert {x["id"] for x in fp["items"]} == {owned, addressed}, fp
    assert {x["via"] for x in fp["items"]} == {"owned", "addressed"}, fp
    assert all(x["id"] != other for x in fp["items"]), fp
    bp = by[b]["pending"]
    assert {x["id"] for x in bp["items"]} == {other}, bp
    assert fp["count"] == len(fp["items"]) == 2 and bp["count"] == 1

    # 读即收口：owned 是 work 项，读进提示词（seen）后交付收口（completed）⇒
    # F 的 pending 立刻少它一条（不是静态快照）。
    assert box.mark_item_seen(owned, by_task_id=f, step=1)[0] == "seen"
    closed, why = box.close_item(owned, close="completed", by_task_id=f)
    assert closed == "done", (closed, why)
    again = {str(i["code"]): i for i in CT._patrol_reading(box, here=m)["items"]}
    assert {x["id"] for x in again[f]["pending"]["items"]} == {addressed}, again[f]["pending"]
