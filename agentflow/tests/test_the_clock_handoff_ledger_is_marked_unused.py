# -*- coding: utf-8 -*-
"""交差账 `out/clock/handoffs.json`：显式标"未启用"，而不是"文件不在"这种沉默。

## 这一份判据为什么存在（draft/195 #49 / draft/196 B2e）

`clockwaitany.py` 里有整套交差账（`record_handoff` / `read_handoffs` / `mark_handoff_seen`
/ `reset_handoffs`），`clock.py` 的契约文档也写着"无事可做且无计时器 ⇒ 记一次交差"；
而 55 个工作区里一份都没有。取证结论（2026-11-22 B2e，命令见 `temp/b2e/`）：

| 读数 | 值 |
|---|---|
| `projects/*/out/clock/handoffs.json` | 0 份 |
| `agent_handoff` 事件（47 个 sessions、52,215 条事件） | 0 条 |
| `agent_park.decision` 分布 | `park` 888 / `woke` 687 / `handoff` 0 |
| `agent_run_end.handed_off` 非空 | 0 / 819 |
| 真实 `clock.wait_any` 调用 | 95 次：90 次带表受理、5 次别的拒、0 次"0 表" |
| `clock.cancel` / `stop_periodic` 真实调用 | 0 / 0 |

写侧唯一入口是 `agent_loop._park_gate` 第 ② 支（`wait_any` 意图在账上 + 零计时器），
而唯一写得着那条意图的 `request_wait_any` 在零计时器时受控拒绝（`no_timers_to_wait`，
2026-10-27 的 d46cdbaf 加的判据）⇒ 两个条件在真机上互斥，这一格从落地起就没打通过。
父侧读静默不靠它：`conductor.agent_state` 第 ⑩ 步（台账终态 + 零计时器 ⇒ silent，
`conductor.py:1269`）在真机 33 次 `conductor.state` 读数里给出了 137/137 次静默。

## 判决 (b) 标注未启用，所以这一份钉五条

| # | 钉什么 | 反真空（打桩掉什么 ⇒ 必红） |
|---|---|---|
| a | 标记存在且是 `"unused"`：`HANDOFF_LEDGER_STATE` + `handoff_ledger_reading()` | 把标记改成 `"enabled"` 或空串 ⇒ a 红 |
| b | 真机形态：零计时器的 `wait_any` 被拒，盘上不产交差账 | 把 0 表拒收打桩掉 ⇒ b 红（意图会被受理） |
| c | 父侧的静默读数来自 `agent_state` 第 ⑩ 步，不是这份账（`silent` 同源读数不吃它） | 把终态行改成 `running` ⇒ c 红 |
| d | 写口只剩一个调用点（`agent_loop._hand_off`），且它的门要求 `requested` + 零计时器 | 往 `src/` 里加第二个 `record_handoff` 调用点 ⇒ d 红 |
| e | 文档消歧：`docs/PART-LEDGER-AND-STORE.md` 写清两个 handoffs 各是什么 | 删掉那一节 ⇒ e 红 |

边界：全部 tmp 工作区，零模型调用、零网络；`docs/` 只读。
"""
from __future__ import annotations

import ast
import pathlib
from typing import Any

import pytest

from agentflow import clock as CLK
from agentflow import clockwaitany as CLKWA
from agentflow import conductor as COND
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

TASK = "把引理 L1 的证明写进 out/proof.md"
SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "agentflow"
DOC = pathlib.Path(__file__).resolve().parents[1] / "docs" / "PART-LEDGER-AND-STORE.md"


# ------------------------------------------------------------------ 夹具


def _ws(tmp_path: pathlib.Path, name: str) -> tuple[Store, Conductor, pathlib.Path]:
    ws = tmp_path / name
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    return st, cond, ws


def _agent(cond: Conductor, parent: str, *, status: str = "done",
           role: str = "D") -> str:
    """造一行代理（`done` = 已收工；终态行必须带 `ended_at`）。"""
    ended = None if status in ("pending", "running") else "2026-11-22T09:00:05+08:00"
    return cond._write_new_row({
        "task_id": "", "role": role, "action": "run_once", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": f"b2e@{role}",
        "status": status, "outcome": ("ok" if ended else None),
        "refusal_reason": None, "instance": "",
        "detail": "一个子代理", "error": None,
        "started_at": "2026-11-22T09:00:00+08:00",
        "ended_at": ended, "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note=f"start:{role}.run_once")


def _marker_problems(reading: dict[str, Any]) -> list[str]:
    """标记本身的自检（判据与反真空共用）：返回问题清单，空 = 这一格标对了。"""
    problems: list[str] = []
    if not reading.get("checked"):
        problems.append("标记读数没查成（checked=False）")
    if str(reading.get("state") or "") != "unused":
        problems.append(f"state={reading.get('state')!r}，应当是 'unused'（不是启用）")
    if reading.get("used") is not False:
        problems.append(f"used={reading.get('used')!r}，未启用时必须是 False")
    why = str(reading.get("why") or "")
    if "no_timers_to_wait" not in why:
        problems.append("why 没有点名堵点（no_timers_to_wait）")
    parent = str(reading.get("parent_read") or "")
    if "conductor.py:" not in parent or "agent_state" not in parent:
        problems.append(f"parent_read 没有指到父侧真正的读数（{parent!r}）")
    if "unused" not in str(reading.get("state") or ""):
        problems.append("state 里没有 unused 这个词")
    return problems


# ------------------------------------------------------------------ a 标记


def test_a_the_ledger_is_marked_unused_in_code_not_by_silence() -> None:
    """a) "未启用"必须是机器可读的一格，不是"盘上没有那个文件而已"。"""
    reading = CLK.handoff_ledger_reading()
    assert _marker_problems(reading) == [], reading
    # 常量与读数同源（页面/CLI/判据读同一份，不许各写一套）
    assert CLK.HANDOFF_LEDGER_STATE == CLKWA.HANDOFF_LEDGER_STATE == "unused"
    assert CLK.HANDOFF_LEDGER_WHY == CLKWA.HANDOFF_LEDGER_WHY
    assert CLK.HANDOFF_LEDGER_PARENT_READ == CLKWA.HANDOFF_LEDGER_PARENT_READ
    # 启用落点要点名两处之外的文件（本路没改它们，所以它们是"待改"，不是"已改"）
    enable = str(reading.get("enable_at") or "")
    assert "agent_loop" in enable and "clock_tools" in enable, enable
    # 契约文档与写口 docstring 都要写"未启用"（不许只靠常量沉默地表达）
    assert "未启用" in (CLK.handoff_ledger_reading.__doc__ or "")
    assert "未启用" in (CLK.record_handoff.__doc__ or "")
    assert "未启用" in (CLK.read_handoffs.__doc__ or "")


def test_a2_the_marker_is_load_bearing_so_its_removal_goes_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """a) 反真空：标记被改成启用/空串 ⇒ 自检必红（证明 a 真的依赖这一格）。"""
    monkeypatch.setattr(CLKWA, "HANDOFF_LEDGER_STATE", "enabled")
    assert _marker_problems(CLKWA.handoff_ledger_reading()), (
        "标记改成 enabled 之后自检仍然全绿 ⇒ a 是空判据")
    monkeypatch.setattr(CLKWA, "HANDOFF_LEDGER_STATE", "")
    assert _marker_problems(CLKWA.handoff_ledger_reading()), (
        "标记被清空之后自检仍然全绿 ⇒ 这一格可以靠沉默通过")


# ------------------------------------------------------------------ b 真机形态


def test_b_a_zero_timer_wait_any_is_refused_and_produces_no_ledger(
        tmp_path: pathlib.Path) -> None:
    """b) 真机形态：无事可做且零计时器 ⇒ `clock.wait_any` 被拒（不是交差），盘上不产账。

    `clock.wait_any` 的 handler 第一件事就是 `C.request_wait_any(...)`
    （`tools/clock_tools.py:1503`）；这里直接调那个函数，钉的就是真机读到的那一步。
    被拒 ⇒ 意图账上没有行 ⇒ `_park_gate` 第 ② 支永远等不到它要的 `requested=True`。
    """
    st, cond, ws = _ws(tmp_path, "zero-timer")
    parent = cond.open_top_level_run("M", TASK)
    child = _agent(cond, parent, status="running")
    with pytest.raises(CLK.ClockNoTimersToWait) as excinfo:
        CLK.request_wait_any(ws, task_id=child, role="D", purpose="等任意计时器返回")
    assert CLK.NO_TIMERS_TO_WAIT in str(excinfo.value), str(excinfo.value)
    # 受控拒绝不许留半条意图（既有口径，这里只借它证明"意图没进账"）
    assert CLK.read_wait_any(ws)["rows"] == [], CLK.read_wait_any(ws)
    # 于是交差账：不产、读得到"没查成/没人交差"三态里的"空了"
    assert not (ws / CLK.HANDOFF_REL).exists(), (
        f"零计时器的 wait_any 居然产出了交差账：{ws / CLK.HANDOFF_REL}")
    got = CLK.read_handoffs(ws, parent_task_id=parent)
    assert got["checked"] is True, got
    assert (got["rows"], got["count"]) == ([], 0), got
    # 父侧索引同一份事实（读口唯一实现）
    index = COND.handoff_index(ws)
    assert index["checked"] is True and index["count"] == 0, index


def test_b2_if_the_zero_timer_gate_were_removed_the_intent_would_land(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b) 反真空：把"数现存表"打桩成恒有 1 条 ⇒ 受理、意图进账（证明 b 依赖那道闸）。"""
    st, cond, ws = _ws(tmp_path, "gate-hollow")
    parent = cond.open_top_level_run("M", TASK)
    child = _agent(cond, parent, status="running")

    class _FakeTimer:
        state = "pending"
        timer_id = "tm-fake"

        def __init__(self, task_id: str) -> None:
            self.task_id = task_id
            self.to = task_id

    class _FakeBook:
        def all(self) -> list[Any]:
            return [_FakeTimer(child)]

        def all_periodics(self) -> list[Any]:
            return []

    monkeypatch.setattr(CLKWA, "book", lambda _ws: _FakeBook())
    row = CLK.request_wait_any(ws, task_id=child, role="D", purpose="等任意计时器返回")
    assert str(row.get("wait_id") or "").startswith("wa-"), row
    assert len(CLK.read_wait_any(ws)["rows"]) == 1, CLK.read_wait_any(ws)


# ------------------------------------------------------------------ c 父侧的替代读数


def test_c_the_parent_reads_silence_from_the_task_ledger_not_from_this_file(
        tmp_path: pathlib.Path) -> None:
    """c) 父侧的静默由"台账终态 + 零计时器"给出，与这份账无关（真机 137/137 那一档）。"""
    st, cond, ws = _ws(tmp_path, "parent-reads")
    parent = cond.open_top_level_run("M", TASK)
    child = _agent(cond, parent, status="done")
    rows = [dict(r) for r in st.rows("tasks") if not str(r.get("kind") or "")]
    three = COND.agent_states(rows, clock=COND.clock_waiters(ws), retired={})
    cell = dict(three[child])
    assert cell["state"] == COND.AGENT_STATE_SILENT, cell
    assert "已收工" in str(cell.get("reason") or ""), cell
    assert cell["handed_off"] is False, (
        "这一格的静默不该来自交差账（账上本来就没有行）")
    # 同一份父侧读数：silent 那一格是空的 —— 与真机一致（0 行账）
    got = cond.handoffs_reading(parent)
    assert got["checked"] is True and got["count"] == 0, got
    assert got["silent"] == [], got


# ------------------------------------------------------------------ d 没有活调用点


def _record_handoff_callers() -> list[tuple[str, str]]:
    """`src/agentflow/**/*.py` 里真正调用 `record_handoff(...)` 的地方：[(文件, 函数)]。"""
    out: list[tuple[str, str]] = []
    for p in sorted(SRC.rglob("*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:  # pragma: no cover - 语法坏掉是另一条判据的事
            continue
        stack: list[str] = []

        class _V(ast.NodeVisitor):
            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                stack.append(node.name)
                self.generic_visit(node)
                stack.pop()

            visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

            def visit_Call(self, node: ast.Call) -> None:
                fn = node.func
                name = (fn.attr if isinstance(fn, ast.Attribute)
                        else fn.id if isinstance(fn, ast.Name) else "")
                if name == "record_handoff":
                    out.append((p.name, stack[-1] if stack else "<module>"))
                self.generic_visit(node)

        _V().visit(tree)
    return out


def test_d_the_write_side_has_exactly_one_call_point_and_its_gate_is_closed() -> None:
    """d) 写口只剩一个调用点，而它的门要求"意图在账上 + 零计时器"（两条件互斥）。"""
    callers = _record_handoff_callers()
    assert callers == [("agent_loop.py", "_hand_off")], (
        "写口的调用点变了：未启用这一判决只对'唯一一处、且门是关的'成立；"
        f"现在有 {callers} —— 新增的调用点必须同时给出产文件判据与反真空")

    import inspect
    from agentflow.agent_loop import AgentLoop

    gate = inspect.getsource(AgentLoop._park_gate)
    assert 'want.get("requested")' in gate, "第 ② 支不再看 wait_any 意图了 ⇒ 判决要重做"
    assert "not pending_timers" in gate, "第 ② 支不再要求零计时器 ⇒ 判决要重做"
    hand = inspect.getsource(AgentLoop._hand_off)
    assert "record_handoff" in hand, hand[:200]
    # 零表拒收仍在：两个条件在真机上因此互斥（b 已用行为钉住它，这里是同一条的另一半）
    zero_gate = inspect.getsource(CLK.request_wait_any)
    assert "ClockNoTimersToWait" in zero_gate and "no_timers_refusal" in zero_gate


# ------------------------------------------------------------------ e 文档消歧


def test_e_the_doc_says_which_handoff_is_which() -> None:
    """e) 两个 handoffs 同名不同物，文档里必须写清（不碰 `docs/INDEX.md`）。"""
    assert DOC.is_file(), f"消歧文档不见了：{DOC}"
    text = DOC.read_text(encoding="utf-8")
    assert "out/clock/handoffs.json" in text, "文档没点交差账的路径"
    assert "work/handoffs.jsonl" in text, "文档没点交接手稿的位置"
    assert "未启用" in text, "文档没写交差账未启用"
    assert "交接手稿" in text and "静默" in text, "文档没把两件的语义说开"
    # 写侧的状态字面量也在文档里（读者按它搜代码）
    assert "HANDOFF_LEDGER_STATE" in text, "文档没指到机器可读的那一格"
