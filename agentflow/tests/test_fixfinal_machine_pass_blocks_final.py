# -*- coding: utf-8 -*-
"""判据：收工通道① —— 门说 `machine_pass=false` 且由 fail 造成 ⇒ final 受控拒。

现场（`temp/fmc/REPORT.md` R2 / 建议 3）：`_final_gate_reading` 此前只问"有没有把门
问过"（22B），门那八格说了什么被丢掉（改前的注释逐字写着「跑过门之后，"门说了什么"
不影响这道闸」）。真机 `projects/ode-cdc` 三次读数一致 `machine_pass=false`
（`acceptance` fail + 3 条 blocker），4 次 `final_refused` 的 `why` 里一次都没提到它 ——
`machine_pass=false` 只改了退出码，`final` 照样会被记下。

四条判据（2026-11-28 口径合一之后的版本）：

- a `machine_pass=false` 由 fail 造成 ⇒ final 受控拒，拒信逐格点名（哪几格 fail、各自为什么）；
- b 拿不到可判的 `machine_pass`（没回 `readings.verdict` / 那一格不是布尔 / 老版本
  没这一格）⇒ 照样拒，但码与措辞单列"没查成"（不折成"可以 final"，也不折成"门说 fail"）；
  只由 unknown 格造成的 `machine_pass=false` 不在这里拒 —— 它只点名，判断权归 M
  （`tests/test_load_bearing_na_and_final_gate.py` 的 e/f 钉那一条）；
- c 反真空：把①接回去（只打桩成"只看问过没有"）⇒ a 必须红；
- h 不改八格：`DEFAULT_CHECKS` 的格数与内容与基线逐字一致。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import agent_loop as AL
from agentflow.closing import DEFAULT_CHECKS, ClosingReport, closing_verdict
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

SID = "fixfinal"

#: 八格的基线（`closing.py::DEFAULT_CHECKS`）。判据 h 钉的就是这份名单不许动。
DEFAULT_CHECKS_BASELINE = (
    "contradictions", "load_bearing", "delivery", "user_pending",
    "substance", "acceptance", "artifact_ledger", "literature_pending",
)


def _cells(*, fail: tuple[str, ...] = (), unknown: tuple[str, ...] = ()) -> list[dict]:
    """按八格基线造一份逐格读数（只有点名的格是 fail / unknown，其余 pass）。"""
    out: list[dict] = []
    for name in DEFAULT_CHECKS_BASELINE:
        if name in fail:
            out.append({"check": name, "status": "fail",
                        "why": "L11：文献还有 3 条没消化（`literature.unprocessed=3`）"
                               if name == "acceptance" else f"{name} 这一格判 fail"})
        elif name in unknown:
            out.append({"check": name, "status": "unknown",
                        "why": f"{name} 这一格没查成（门没给读数）"})
        else:
            out.append({"check": name, "status": "pass", "why": ""})
    return out


#: 真机那一次的形状：`acceptance` fail（blocker 里三条病），其余七格 pass。
VERDICT_FAIL = {
    "verdict": "fail", "machine_pass": False, "authoritative": True,
    "can_close": False, "exit_code": 1,
    "cells": _cells(fail=("acceptance",)),
    "blockers": [{
        "check": "acceptance", "code": "acceptance_unmet",
        "why": ("documents 000000 的 5 条 open findings 未复核；"
                "000000/claim-1 引 lit:000002 实词无交集；正文出现台账引用（只在 MAPPING）"),
    }],
    "counts": {"pass": 7, "fail": 1, "unknown": 0, "na": 0},
    "m_says_done": True, "retire": {}, "programs": {},
    "reason": "格 fail：acceptance；blocker：acceptance",
}

#: 门没查成：有一格 unknown（`machine_pass` 也是 false，但门自己的结论是 unknown）。
VERDICT_UNKNOWN = {
    "verdict": "unknown", "machine_pass": False, "authoritative": True,
    "can_close": None, "exit_code": 2,
    "cells": _cells(unknown=("acceptance",)),
    "blockers": [],
    "counts": {"pass": 7, "fail": 0, "unknown": 1, "na": 0},
    "m_says_done": True, "retire": {}, "programs": {},
    "reason": "这些格没查成：acceptance（L11 文献未消化、门没判 pass 也没判 fail）",
}


# ------------------------------------------------------------------ 夹具
class _FakeLoop:
    """只带这道闸要读的那几格（与 `closing_final_authority` 的替身同一形态）。"""

    def __init__(self, last: dict[str, Any] | None, *, consulted: bool = True) -> None:
        self._closing_gate_readings = ([{"verdict": dict(last)}] if last is not None else [])
        self._consulted = consulted


def _env(tmp_path: pathlib.Path):
    """一个真的 M 循环（真 Conductor、真台账），final 闸只差"门读数"这一格。"""
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    loop = AL.AgentLoop(role="M", session_root=ws, registry=None, seam=None,
                        conductor=cond, sid=SID, store=st, max_steps=1,
                        auto_secretary=False)
    loop.my_task_id = cond.open_top_level_run("M", "收口：把论文包交了")
    return ws, st, cond, loop


def _final_problems(loop: AL.AgentLoop) -> list[str]:
    """判据 a 的本体：final 闸必须把 `machine_pass=false` 拒掉，并在拒信里点名。

    写成"返回问题清单"是为了让反真空（c）能直接断言"摘掉①之后这一条必须红"。
    """
    reading = loop._final_gate_reading()
    problems: list[str] = []
    if reading.get("complete"):
        problems.append("门说 machine_pass=false，final 闸却放行（complete=True）")
    if str(reading.get("code") or "") != AL.CLOSING_MACHINE_FAIL_CODE:
        problems.append(f"拒因码不是门那一档：{reading.get('code')!r}")
    why = str(reading.get("why") or "")
    if "machine_pass=false" not in why:
        problems.append("拒信没有点名 `machine_pass=false`")
    if "acceptance" not in why:
        problems.append("拒信没有点名 false 的那一格（acceptance）")
    for needle in ("open findings", "实词", "只在 MAPPING"):
        if needle not in why:
            problems.append(f"拒信没有带上门给的理由（缺 {needle!r}）")
    machine = dict(reading.get("closing_machine") or {})
    if machine.get("state") != "fail":
        problems.append(f"`closing_machine.state` 不是 fail：{machine.get('state')!r}")
    return problems


# ------------------------------------------------------------------ a
def test_a_machine_pass_false_refuses_final_and_names_every_false_cell(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：`machine_pass=false` ⇒ final 受控拒，拒信点名是哪几格 false 与各自为什么。"""
    _ws, _st, _cond, loop = _env(tmp_path)
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": True, "checked": True,
                                       "root": str(pathlib.Path(".")),
                                       "why": "判据夹具：研究型项目"})
    loop._closing_gate_readings = [{"verdict": dict(VERDICT_FAIL)}]
    assert _final_problems(loop) == [], "\n".join(_final_problems(loop))

    # 拒信原文（人读的那一句）也要能看见"这一格是门拦的、不是名册拦的"
    reading = loop._final_gate_reading()
    assert reading["applicable"] is True and reading["checked"] is True
    assert "收工门自己的机器口径" in reading["why"], reading["why"]
    assert reading["how_to_fix"], "拒信必须给改法（否则模型只知道被拒、不知道怎么办）"
    # 这一格是读数：`machine_pass` / 逐格 / blocker 都在里面，事后可复核
    machine = reading["closing_machine"]
    assert machine["machine_pass"] is False
    assert machine["fail_cells"] == ["acceptance"], machine
    assert machine["blockers"] and machine["blockers"][0]["code"] == "acceptance_unmet"


def test_a_the_gate_says_pass_is_not_refused(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a 的另一端：门说 pass ⇒ 这一格不拒（否则它会把每一趟都拦住）。"""
    _ws, _st, _cond, loop = _env(tmp_path)
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": True, "checked": True,
                                       "root": str(pathlib.Path(".")),
                                       "why": "判据夹具：研究型项目"})
    ok = dict(VERDICT_FAIL, verdict="pass", machine_pass=True, can_close=True,
              exit_code=0, cells=_cells(), blockers=[], reason="八格没有 fail / unknown")
    loop._closing_gate_readings = [{"verdict": ok}]
    reading = loop._final_gate_reading()
    assert reading["closing_machine"]["state"] == "pass", reading["closing_machine"]
    # 门说 pass ⇒ 这一道不拦（销号那一格由 `retire_integrity` 自己判，这里没有子行）
    assert reading.get("code") in ("", None), reading.get("code")
    assert reading["complete"] is True, reading


# ------------------------------------------------------------------ b
@pytest.mark.parametrize("last, want_state, want_code", [
    # 权威读数、但那一格不是布尔（回执形状变了）：没查成，不是"门说不行"
    ({"authoritative": True, "verdict": "", "machine_pass": None},
     "unchecked", AL.CLOSING_MACHINE_UNCHECKED_CODE),
    # 权威、且门压根没回 `readings.verdict`（老版本 / 回执缺格）
    ({"authoritative": True}, "unchecked", AL.CLOSING_MACHINE_UNCHECKED_CODE),
])
def test_b_a_gate_that_did_not_check_is_neither_pass_nor_fail(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
        last: dict[str, Any], want_state: str, want_code: str) -> None:
    """b：门没查成 ⇒ 行为明确：照样拒，但单列"没查成"（不折 pass、也不折 fail）。"""
    _ws, _st, _cond, loop = _env(tmp_path)
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": True, "checked": True,
                                       "root": str(pathlib.Path(".")),
                                       "why": "判据夹具：研究型项目"})
    loop._closing_gate_readings = ([{"verdict": dict(last)}] if last else [{"verdict": {}}])
    reading = loop._final_gate_reading()
    machine = reading["closing_machine"]
    assert machine["state"] == want_state, machine
    assert machine["code"] == want_code, machine
    assert reading["code"] == want_code, reading["code"]
    assert reading["complete"] is False, "没查成不许折成『可以 final』"
    why = str(reading["why"])
    assert "没查成" in why, why
    # 三态：不许把"没查成"说成"门说 fail"
    assert "收工门自己的机器口径" not in why, "把没查成写成了『门说 fail』"
    # 读得出来：读的人能分清是"门说不行"还是"没查成"
    assert machine["verdict"] in ("", "unknown"), machine


def test_b2_an_unknown_cell_only_does_not_block_final_but_is_named(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b2：`machine_pass=false` 只由 unknown 格造成 ⇒ 不拒 final，但读数点名它。

    2026-11-28 口径合一：unknown 是"没查成"，不是"门说不行"。带不带着这个未知
    收工是 M 的判断权（业主：「不是闸去要求」「究竟最后写什么由 M 判断」）；
    闸只拦确定的坏（fail / blocker）。反真空在
    `tests/test_load_bearing_na_and_final_gate.py::test_f_reverting_unknown_to_a_refusal_turns_red`。
    """
    _ws, _st, _cond, loop = _env(tmp_path)
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": True, "checked": True,
                                       "root": str(pathlib.Path(".")),
                                       "why": "判据夹具：研究型项目"})
    loop._closing_gate_readings = [{"verdict": dict(VERDICT_UNKNOWN)}]
    reading = loop._final_gate_reading()
    machine = dict(reading["closing_machine"])
    assert machine["state"] == "unknown", machine
    assert machine["refuse"] is False and machine["code"] == "", machine
    assert machine["machine_pass"] is False, machine
    assert machine["unknown_cells"] == ["acceptance"], machine
    assert "acceptance" in str(machine["why"]) and "没查成" in str(machine["why"]), machine
    # 这一道不拦；它会走到后面的闸（这一份夹具里名册是干净的）
    assert reading["complete"] is True, reading
    assert reading.get("code") in ("", None), reading.get("code")


def test_b_no_gate_required_has_no_object(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 的另一端：非研究型（门没有对象）⇒ 这一格不拒、也不假装查过。"""
    _ws, _st, _cond, loop = _env(tmp_path)
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": False, "checked": True,
                                       "root": str(pathlib.Path(".")), "why": ""})
    loop._closing_gate_readings = [{"verdict": dict(VERDICT_FAIL)}]
    reading = loop._final_gate_reading()
    assert reading["closing_machine"]["state"] == "no_object", reading["closing_machine"]
    assert reading.get("code") != AL.CLOSING_MACHINE_FAIL_CODE
    # 读数仍在（这一格不是"没接线"，是"没有对象"）
    assert reading["closing_machine"]["checked"] is False


# ------------------------------------------------------------------ c 反真空
def test_c_anti_vacuum_consulted_only_lets_the_false_gate_through(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把①接回去（只判"问过没有"）⇒ a 必须红。"""
    _ws, _st, _cond, loop = _env(tmp_path)
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": True, "checked": True,
                                       "root": str(pathlib.Path(".")),
                                       "why": "判据夹具：研究型项目"})
    loop._closing_gate_readings = [{"verdict": dict(VERDICT_FAIL)}]
    assert _final_problems(loop) == [], "\n".join(_final_problems(loop))

    # 摘掉①：等价于改前那句「门说了什么不影响这道闸」——问过就放行。
    monkeypatch.setattr(AL, "closing_machine_gate",
                        lambda *a, **k: {"refuse": False, "checked": False,
                                         "state": "pass", "machine_pass": None,
                                         "code": "", "why": "只看问过没有",
                                         "how_to_fix": "", "cells": [],
                                         "fail_cells": [], "unknown_cells": [],
                                         "na_cells": [], "blockers": [], "reason": "",
                                         "last": {}})
    problems = _final_problems(loop)
    assert problems, "摘掉①之后 a 仍然绿 ⇒ 这条判据没钉住 machine_pass"
    assert any("放行" in p for p in problems), problems


# ------------------------------------------------------------------ h 不改八格
def test_h_the_eight_cells_are_untouched() -> None:
    """h：这一改不许动八格的格数与内容（现算 `DEFAULT_CHECKS` 与基线逐字一致）。"""
    assert tuple(DEFAULT_CHECKS) == DEFAULT_CHECKS_BASELINE, (
        f"八格变了：{tuple(DEFAULT_CHECKS)!r} != {DEFAULT_CHECKS_BASELINE!r}")
    assert len(DEFAULT_CHECKS) == 8, DEFAULT_CHECKS
    # 现算一份真报告：八格逐格都在，且 machine_pass 仍由这八格算（口径没被搬走）
    rep = ClosingReport()
    rep.full_gate = True
    rep.status = {name: "pass" for name in DEFAULT_CHECKS}
    got = closing_verdict(rep)
    assert [c["check"] for c in got["cells"]] == list(DEFAULT_CHECKS_BASELINE), got["cells"]
    assert got["machine_pass"] is True, got
