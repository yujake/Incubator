# -*- coding: utf-8 -*-
"""REHEARSAL-FLAKE（2026-11-26）：C4 打回修订环那一次偶发的判据。

## 现场（全量 #43 唯一那条红，读的是盘上的事故现场，不是推测）

`tests/test_rehearsal_c4_revision_loop.py::test_the_revision_loop_is_the_same_in_both_lean_modes[1-on-False]`
在全量里红了一次：`rc=5`、M 那趟 `runs/agent-M-cc4-c4.json` 的 `spend.calls=6`（正常 3），
`stop_reason="final_refused"`。工作区还留在
`<TEMP>/agentflow-pytest/shard-0-b2-20261126-142456/test_the_revision_loop_is_the_0/ws`，
逐条读数（`temp/rehearsalflake/REPORT.md` 有复算命令）：

- F 的等子计时器 `tm-000009`（`wait_for="task:t-000009"`）在 `14:47:45` 被 B 的 `agent_clock`
  投成板项 `t-000014`（`item_state="queued"`、`instance=""`），F 的下一拍已经发过 `final`；
- F 的号 `t-000003` 收工了，`t-000014` 再没有任何一拍会渲染它（"渲染即 ack"），
  于是 `conductor.retire_child(D1)` 被"名下还有 1 条未消的板项（['t-000014']）"拒；
- M 的 `final` 连拒 `max_final_refused=3` 拍 ⇒ `final_refused` ⇒ rc=5；
- 同一棵树的全量 #44 里同一条表由 F 自己的步进投递、同一拍被消费（`item_state="done"`）⇒ rc=0。

## 根因（`src/agentflow/clockfire.py`）

`fire_due(workspace)` 按工作区扫全部到点项、不区分收件人，而每个代理的步进点都在推它
（`agent_loop._pump_clock` 的文档把"推在别人身上"当优点）。投递是一笔写：落一条
`expects="ack"` 的 notice + 一条唤醒标记；收件人那一拍若已经走过了 `_take_wakes`
（`_deliver_mailbox` 的顺序是"先推、再读唤醒"），这笔投递就落在它这一拍之外 ⇒ 板项停在
`queued` ⇒ 整棵树从此销不干净。

## 修法

`clockfire._deferred_to_its_owner`：`wait_for="task:<号>"` 的那一档（派活时
`arm_child_waiter` 起的那条）只由收件人自己的 `_pump_clock` 投；别人的步进点判它
`DueDeferred`（保持 pending，由收件人下一拍投 —— 那一拍紧跟着 `_take_wakes`，投与消费
在同一段里）。兜底表 / 时间类 / 闹钟 / 程序句柄一律照旧；读不到"推钟的是谁"（判据直接
调 `fire_due`、`autonomy` 的轮边界）也照旧投。

## 判据（六条，含反真空）

| # | 判据 | 红/绿 |
|---|---|---|
| ① | 同一条链连跑 13 趟（Lean 开 10 / 关 3）：每趟 rc=0、M 的 `spend.calls==3`、`唤起==['D']`、没有 `queued` 的 clock 板项 | 绿 |
| ② | 正控：把时钟冻住（`clock.use` 一个不走的假钟）+ 缓存新鲜度停在"最坏"（仓内 fixture 的 key 与彩排假 key 不同，那一行恒为"不新鲜"）⇒ 仍 3 次调用 | 绿 |
| ③ | 负控（剧本错位）：把 F 的剧本插一步错位 ⇒ `_three_call_problems` 必须报出问题 | 红 |
| ④ | 反真空：把"谁的谁投"还原（`_deferred_to_its_owner` 恒返回空）并强制"收件人自己不投、只由别人投" ⇒ ① 的判据必须红 | 红 |
| ⑤ | Lean 开/关两档：① 的读数两档逐条相同 | 绿 |
| ⑥ | 不许新增 `skip`/`xfail`：本文件与 C4 彩排文件里 `skip`/`xfail` 的字面量计数为 0 | 绿 |
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import pytest

import rehearsal_contract  # noqa: F401  （与彩排同一份契约；导入即钉住套件档）
import test_rehearsal_c4_revision_loop as T

from agentflow import cachectl as CC
from agentflow import clock as CLK
from agentflow import clockfire as CF
from agentflow import conductor as CD
from agentflow import schema as S

SID = T.SID


# ============================================================ 读数小工具


def _monkeypatch_like() -> Any:
    """`T._run` 只用到 `monkeypatch.setenv` 与 `setattr`（与探针里同一份最小替身）。"""

    class _MP:
        def __init__(self) -> None:
            self._undo: list = []

        def setenv(self, name: str, value: str) -> None:
            import os
            self._undo.append(("env", name, os.environ.get(name)))
            os.environ[name] = str(value)

        def setattr(self, obj: Any, name: str, value: Any) -> None:
            self._undo.append(("attr", obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self) -> None:
            import os
            for item in reversed(self._undo):
                if item[0] == "env":
                    _, name, old = item
                    if old is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = old
                else:
                    _, obj, name, old = item
                    setattr(obj, name, old)
            self._undo.clear()

    return _MP()


def _m_run(got: dict[str, Any]) -> dict[str, Any]:
    path = pathlib.Path(got["ws"]) / "runs" / f"agent-M-{SID}.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _clock_notices(got: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(r) for r in got["store"].rows("tasks")
            if str(r.get("called_by") or "") == "clock"]


def _three_call_problems(got: dict[str, Any]) -> list[str]:
    """这一趟必须落在"3 次调用 / rc=0 / 没有停在 queued 的到点通知"上（空 = 通）。

    为什么把 `queued` 也列进来（而不是只看 rc）：#43 那一趟 rc=5 是后果；同一个
    根因还可能以"rc=0 但板上留一条 queued 通知"的形态出现（父没被拦、可那一笔永远
    没人 ack）。只看退出码会把那一种漏掉。
    """
    problems: list[str] = []
    if int(got["rc"]) != 0:
        problems.append(f"rc={got['rc']}（应为 0）")
    run = _m_run(got)
    calls = int((run.get("spend") or {}).get("calls") or -1)
    if calls != 3:
        problems.append(f"M 的 spend.calls={calls}（应为 3）")
    if str(run.get("stop_reason") or "") != "final":
        problems.append(f"M 的 stop_reason={run.get('stop_reason')!r}（应为 'final'）")
    if "唤起：['D']" not in got["stdout"]:
        problems.append(f"stdout 里没有「唤起：['D']」：{got['stdout'][-300:]!r}")
    queued = [r for r in _clock_notices(got)
              if str(r.get("item_state") or "") != "done"]
    if queued:
        problems.append(
            "到点通知还有没被消费的："
            + ", ".join(f"{r.get('task_id')}({r.get('item_state')})" for r in queued))
    return problems


def _run_once(base: pathlib.Path, *, lean: str = "1", **kw: Any) -> dict[str, Any]:
    mp = _monkeypatch_like()
    try:
        got = T._run(base, mp, lean=lean, **kw)
    finally:
        mp.undo()
    import rehearsal_contract as RC

    # 彩排的唤醒链是 daemon 线程：下一条（或下一次循环）起跑前必须等它走完，
    # 否则 `MG.urllib_transport` 这个模块级替身会被上一条的线程抓走。
    assert RC.drain(timeout_sec=20)["quiet"], "上一条彩排的循环还没走完"
    return got


def _all_problems(got: dict[str, Any]) -> list[str]:
    """3 次调用那三条 + C4 彩排自己的四段读数（剧本错位必须在这里也红）。"""
    problems = _three_call_problems(got)
    try:
        problems += T._chain_problems(T._chain_reading(got))
    except Exception as exc:  # noqa: BLE001 —— 半程现场读不出来同样是"不在终态"
        problems.append(f"四段读数读不出来：{type(exc).__name__}: {exc}")
    return problems


# ============================================================ ① 连跑 N 次


def test_every_run_spends_exactly_three_calls(tmp_path: pathlib.Path) -> None:
    """① 同一条链连跑 13 趟（Lean 开 10 / 关 3）：每趟 3 次调用、rc=0、没有 queued 通知。"""
    runs: list[tuple[str, int, list[str]]] = []
    for i in range(13):
        lean = "1" if i < 10 else "0"
        got = _run_once(tmp_path / f"run-{i}", lean=lean)
        problems = _all_problems(got)
        runs.append((lean, i, problems))
        assert not problems, f"第 {i} 趟（lean={lean}）红：\n- " + "\n- ".join(problems)
    # 反真空的最低读数：这 13 趟真的都跑了（不是 0 趟/空循环）。
    assert len(runs) == 13
    assert all(p == [] for _, _, p in runs)


# ============================================================ ② 正控：最坏时钟/缓存


class _FrozenClock:
    """一个不走的时钟：墙钟与单调计数都钉死（R5：判"先后"不靠裸 sleep）。"""

    token = "rehearsal-flake-frozen"

    def __init__(self) -> None:
        import datetime

        self._wall = datetime.datetime(2026, 11, 26, 12, 0, 0,
                                       tzinfo=datetime.timezone.utc)
        self.calls = 0

    def read(self) -> Any:
        from agentflow.clockbase import Reading

        self.calls += 1
        return Reading(status="ok", wall=self._wall, monotonic=1000.0,
                       source="frozen", reason="")


def test_the_worst_clock_and_cache_freshness_still_three_calls(
        tmp_path: pathlib.Path) -> None:
    """② 正控：把时钟冻住 + 缓存新鲜度停在"最坏"值，仍然 3 次调用、rc=0。

    "最坏"是这一趟的真实读数（不是编的）：仓内 fixture
    `tests/fixtures/prompt_cache_warm.json` 的 key 指纹是 `6e0b9a55778aa895`，
    彩排的假 key 指纹是 `77d3ee5bd04a0699` ⇒ 起跑那一行恒为
    「缓存：这一档不新鲜（换了 key …）」。它被当成 #43 的线索过一次，这里把它钉成
    读数：恒不新鲜也不改调用次数（那一行不拦跑、不参与任何判定）。
    """
    prev = CLK.current()
    frozen = _FrozenClock()
    CLK.use(frozen)  # 进
    try:
        assert CLK.current() is frozen  # 断
        got = _run_once(tmp_path / "frozen", lean="1")
        line = CC.run_reading(write_record=False, lean=True, root=got["ws"])
        assert str(line.get("level") or "") == CC.RUN_WARNING, line
        assert "不新鲜" in str(line.get("text") or ""), line
        problems = _three_call_problems(got)
        assert not problems, problems
        assert frozen.calls > 0, "冻结的时钟一次都没被读到 ⇒ 这个正控没生效"
    finally:
        CLK.use(prev)  # 出（还回进来那一档）
    assert CLK.current() is prev


# ============================================================ ③ 负控：剧本错位


class _ShiftedWire(T._Wire):
    """把 F 的剧本整体错一步：第 2 拍直接 `final`（本该是把 v1 送 V 审）。"""

    def _f(self, index: int, prompt: str) -> str:
        if index == 2:
            return json.dumps({"final": "F 提前收工（负控：剧本错位）", "evidence": []},
                              ensure_ascii=False)
        return super()._f(index, prompt)


def _plan_id(prompt: str) -> str:
    hits = re.findall(r'"data\.plan_id":\s*"(\d{6})"', prompt)
    return hits[-1] if hits else ""


def test_a_shifted_script_is_caught_by_the_three_call_reading(
        tmp_path: pathlib.Path) -> None:
    """③ 负控：剧本错位 ⇒ 判据必须报问题（证明判据抓得住错位）。

    这一条故意把剧本改错（与 #43 的线索同一类：按步序回答，插进来一拍就整体错位），
    并断言判据真的会红。它不依赖偶发事件，是确定性的红端。
    """
    prev = T._Wire
    T._Wire = _ShiftedWire
    try:
        got = _run_once(tmp_path / "shifted", lean="1")
    finally:
        T._Wire = prev
    problems = _all_problems(got)
    assert problems, "剧本错位了，而判据一个问题都没报 ⇒ 判据抓不住错位"


# ============================================================ ④ 反真空：还原那一处
#
# 反真空落在下面两条单元级判据上（`test_a_child_waiter_is_only_delivered_by_its_owner_pump`
# 与 `test_restoring_the_owner_gate_delivers_from_another_pump`）：把
# `clockfire._deferred_to_its_owner` 还原成"谁推谁投"，第一条判据的 `fired == []` 当场红。
#
# 为什么不写成"还原之后整条彩排跑一趟、断言 rc=5"：实测过，那样不是红一下就完 ——
# 那条等待表永远 pending，父的运行期判据把它读成"还在等子"，于是每一拍都睡满
# `child_step_wait_sec=180s`（三拍起步，>9 分钟）。那正是这个死胡同本身（#43 里它是
# 被"别人替它投"提前撞破的），把它当判据会把套件拖成分钟级且读数不稳定。
# 单元级判据钉的是同一个机制（投递者是谁），1.8 秒，且红端确定。


def test_restoring_the_owner_gate_delivers_from_another_pump(
        tmp_path: pathlib.Path) -> None:
    """反真空（单元级）：把 `_deferred_to_its_owner` 还原成恒空 ⇒ 别人的步进点也投。

    还原之后同一条等待表会被 `t-other` 的步进点投出去 —— 这正是 #43 的开头那一步。
    """
    env = _delivery_ws(tmp_path)
    fired: list[str] = []
    prev_handler = CF._DUE_HANDLER
    prev_gate = CF._deferred_to_its_owner
    CF.set_due_handler(lambda timer: (fired.append(timer.timer_id) or {
        "mailbox_item_id": "", "wake_id": "", "note": "夹具：投了"}))
    CF._deferred_to_its_owner = lambda timer: ""
    try:
        with CD.calling_as("t-other"):
            report = CLK.fire_due(env["root"])
        assert fired == [env["timer"]], (fired, report)
        assert [f["timer_id"] for f in report["fired"]] == [env["timer"]], report
    finally:
        CF._deferred_to_its_owner = prev_gate
        CF.set_due_handler(prev_handler)


# ============================================================ 修法本体（单元级）


def _delivery_ws(tmp_path: pathlib.Path) -> dict[str, Any]:
    """一个最小工作区：父在册、子已收工、父挂一条等它的计时器。"""
    from agentflow.store import Store
    from agentflow.tools.conductor_tools import conductor_for, reset_cache

    root = tmp_path / "delivery"
    store = Store(root)
    store.init()
    reset_cache()
    cond = conductor_for(store)
    parent = str(cond.open_top_level_run("M", "夹具：谁的表谁投"))
    child = str(cond._write_new_row({
        "role": "D", "action": "write_report", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": "fixture:child",
        "status": "done", "outcome": "ok", "refusal_reason": None,
        "instance": "", "detail": "夹具子代理", "error": None,
        "started_at": "2026-11-26T00:00:00+00:00", "ended_at": "2026-11-26T00:00:01+00:00",
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="fixture:child"))
    armed = cond.arm_child_waiter(child, parent_task_id=parent, role="D")
    assert armed.get("armed") is True, armed
    # 让这条表"到点"：等的是 task:<child>，子收工就投一条 submit 事件
    # （与生产里 `record_handoff` / `submit` 落进观测窗同一条路）。
    #
    # 2026-11-28（R9 进/断/出）：`observe_event` 会"就地判到点"并调用当前注册的
    # `_DUE_HANDLER` —— 同分片里前面某个用例留下的 handler 若还挂着，这条计时器会被
    # 当场投掉，后面两拍看到的 `fired` / `deferred` 就都是空（偶发红：三趟里一趟）。
    # 这里把 handler 显式钉成"只记录、不投递"的空档，再把原 handler 还回去；
    # 并当场断言这条计时器确实进了到点表（断：没进就不是这个夹具要的形态）。
    _prev = CF._DUE_HANDLER
    CF.set_due_handler(lambda timer: ({"mailbox_item_id": "", "wake_id": "", "note": "夹具：不投"}))
    try:
        CLK.observe_event("submit", task_id=child, content="夹具：子代理交差")
    finally:
        CF.set_due_handler(_prev)
    assert str(armed.get("timer_id") or "") in {t.timer_id for t in CLK.due_timers(root)}, (
        "夹具没把这条计时器送到点（observe_event 没生效）⇒ 后面那两拍量的是空气")
    return {"root": root, "store": store, "cond": cond,
            "parent": parent, "child": child,
            "timer": str(armed.get("timer_id") or "")}


def test_a_child_waiter_is_only_delivered_by_its_owner_pump(
        tmp_path: pathlib.Path) -> None:
    """修法本体：别人的步进点推它 ⇒ 保持 pending；收件人自己的步进点推它 ⇒ 投出去。"""
    env = _delivery_ws(tmp_path)
    fired: list[str] = []
    prev_handler = CF._DUE_HANDLER
    CF.set_due_handler(lambda timer: (fired.append(timer.timer_id) or {
        "mailbox_item_id": "", "wake_id": "", "note": "夹具：投了"}))
    try:
        # 第一拍必做全表对账：它必须发生在"非收件人"的上下文里（#43 的形态）。
        with CD.calling_as("t-other"):
            report = CLK.fire_due(env["root"])
        assert [f["timer_id"] for f in report["fired"]] == [], report
        assert any(d.get("timer_id") == env["timer"] for d in report["deferred"]), report
        assert fired == [], "别人的步进点把它投出去了 ⇒ 修法没生效"
        # 收件人自己那一拍：投，且同一份 handler 收到它。
        with CD.calling_as(env["parent"]):
            report = CLK.fire_due(env["root"])
        assert fired == [env["timer"]], (fired, report)
        assert [f["timer_id"] for f in report["fired"]] == [env["timer"]], report
    finally:
        CF.set_due_handler(prev_handler)  # 出：还回进去那一档


# ------------------------------------------------------------------ 全扫之后的盲区
#
# 2026-11-29（全量 #82 的最后一条红）：上面那条判据只在"两拍落在同一个
# `time.monotonic()` tick"里才绿 —— 那一档 `needs_full_scan` 说"单调计数没走动 ⇒
# 照旧全扫"，于是第二拍又扫一遍、把被推迟的那一条捡回来。跨过一个 tick 就走
# "非全表"那条路：被推迟的那一条既不在热表（全扫收尾 `clear_hot`）也不在堆里
# （纯 `task:<号>` 的等待没有钟点），`can_early_exit` 便早退 ⇒ `fired=[]`、
# `deferred=[]`。真机上两拍相隔以秒计 ⇒ 这个盲区必然出现。
#
# 根因与修法在 `clockfire._rearm_deferred`（全扫里没投成的那几条，清完热表再放回去）。
# 下面两条把它钉成确定性的：把"上一次对账的单调计数"往下拨一秒（= 真实的两拍间隔），
# 并当场断言第二拍确实不是全表对账 —— 于是绿/红都不再取决于 tick 的运气。


def _owner_pumps(tmp_path: pathlib.Path, *, rearm: bool = True) -> dict[str, Any]:
    """两拍：别人的步进点（推迟）→ 收件人自己的步进点（必须投，而且走非全表那条路）。"""
    env = _delivery_ws(tmp_path)
    fired: list[str] = []
    prev_handler = CF._DUE_HANDLER
    prev_rearm = CF._rearm_deferred
    CF.set_due_handler(lambda timer: (fired.append(timer.timer_id) or {
        "mailbox_item_id": "", "wake_id": "", "note": "夹具：投了"}))
    if not rearm:
        # 反真空：把"全扫之后重新进热表"那一句摘掉。
        CF._rearm_deferred = lambda bucket, timers: None
    try:
        with CD.calling_as("t-other"):
            first = CLK.fire_due(env["root"])
        bucket = CF.book(env["root"])
        reading = CLK.now()
        # 复现真实进程里的两拍间隔：真实 monotonic 的分辨率是 15.6ms，两拍以秒计。
        bucket._last_scan_mono = float(reading.monotonic) - 1.0
        full, why_full = bucket.needs_full_scan(reading)
        # R9 的"断"：没走到非全表那条路，这条判据量的就是另一件事。
        assert full is False, ("第二拍没走到非全表那条路 ⇒ 判据失去对象",
                               why_full, reading.monotonic, bucket._last_scan_mono)
        with CD.calling_as(env["parent"]):
            second = CLK.fire_due(env["root"])
    finally:
        CF._rearm_deferred = prev_rearm
        CF.set_due_handler(prev_handler)
    return {"env": env, "fired": fired, "first": first, "second": second}


def test_a_deferred_waiter_is_delivered_on_the_next_non_full_pump(
        tmp_path: pathlib.Path) -> None:
    """修法本体（确定性）：全扫里被推迟的那一条，收件人下一拍（非全表）必须投出去。"""
    got = _owner_pumps(tmp_path)
    env, first, second = got["env"], got["first"], got["second"]
    assert [f["timer_id"] for f in first["fired"]] == [], first
    assert any(d.get("timer_id") == env["timer"] for d in first["deferred"]), first
    assert got["fired"] == [env["timer"]], (got["fired"], second)
    assert [f["timer_id"] for f in second["fired"]] == [env["timer"]], second
    assert second["deferred"] == [], second


def test_without_the_rearm_the_next_non_full_pump_loses_it(
        tmp_path: pathlib.Path) -> None:
    """反真空：把"全扫之后重新进热表"那一句摘掉 ⇒ 收件人自己那一拍投不出去（必红）。

    红端读数与全量 #82 那一趟逐字同形：`fired=[]`、`deferred=[]`（那一条还在盘上
    pending，只是没有任何一拍再看它一眼，直到下一次补偿对账）。
    """
    got = _owner_pumps(tmp_path, rearm=False)
    env, second = got["env"], got["second"]
    assert got["fired"] == [], (
        "摘掉「全扫之后重新进热表」之后仍然投出去了 ⇒ 这条判据读的不是那一处",
        got["fired"], second)
    assert second["fired"] == [] and second["deferred"] == [], second
    # 它没有被投、也没有被推迟：这一拍根本看不见它（盲区就是这个形状）。
    assert str(env["timer"]) in {
        t.timer_id for t in CLK.book(env["root"]).all()}, "夹具的计时器不见了"


# ============================================================ ⑥ 不许新增 skip/xfail


def test_the_rehearsal_files_add_no_skip_or_xfail() -> None:
    """⑥ 这两份判据里 `skip` / `xfail` 的字面量计数为 0（不许拿"跳过"当绿）。

    标记按片段拼出来：判据自己的源码里不许出现那两个完整字面量（否则这一条会
    扫到自己）。
    """
    here = pathlib.Path(__file__).resolve()
    c4 = here.parent / "test_rehearsal_c4_revision_loop.py"
    marks = (".".join(("pytest", "mark", "skip")), ".".join(("pytest", "mark", "xfail")),
             ".".join(("pytest", "skip")) + "(", ".".join(("pytest", "xfail")) + "(",
             "skip" + "if")
    for path in (here, c4):
        text = path.read_text(encoding="utf-8")
        for token in marks:
            assert token not in text, f"{path.name} 里出现了 {token!r}"

