# -*- coding: utf-8 -*-
"""读数审计 ②-8：闸没查成必须进制裁 —— 读数不在 / 没有 `gate` 键不许被 `continue` 跳过。

## 现场

`closing.gate_unknown_readings` 改前只认 `readings[name]["gate"]["state"] == "unknown"`。
而 `_run_reading` 抛异常时返回 `{"checked": False, "reason": …}` —— 没有 `gate` 键；
`review_acceptance` 没喂时整格不落。两种都让 `continue` 直接跳过 ⇒ 闸没查成静默消失，
`closing_verdict` 仍可给 `pass`（退出码 0）。这四格包括"交付行被审校判有毛病"
（`review_verdict`）与"V 签收尾欠账"（`v_sign_obligations`）。

## 改后

`gate_unknown_readings` 把三种"没查成"都收进来（`missing` / `no_gate` / `unknown`），
`closing_verdict` 折成 `unknown`（不是 `fail`：没查成不是查过了、结论是坏），
返回体带 `gate_unknown` 逐条点名。运行外那一路没有可审内容记 `unknown`（不是 `na`：
没跑这一格就是没查成），由 `check_closing` 显式写出来 —— 不许用"整格不落"表达。

## 成对

正控 a：四闸全 pass 的权威报告 ⇒ `verdict=pass`、`gate_unknown=[]`。
正控 b：把 `dependency_face` 换成"读数炸了"的形状（`checked=False`、无 `gate`）
        ⇒ `verdict=unknown`（exit 2）、`gate_unknown` 点名它。
正控 c：整格拿掉 `v_sign_obligations` ⇒ 同样 `unknown`，`kind="missing"`。
正控 d：真跑 `check_closing`，打桩让 `dependency_face_reading` 抛异常 ⇒ 那一格
        `checked=False`，且结论的 `gate_unknown` 里有它（证明 `_run_reading` 的
        崩溃路径确实进了制裁，不是只在手工构造的报告上成立）。
正控 e：运行外那一路（没传内容级验收）⇒ `review_acceptance.gate.state="unknown"`，
        把它放进一份四闸全 pass 的报告里 ⇒ `verdict=unknown`、exit 2、`can_close=None`
        （"没有可审内容"要进制裁，不许当不适用放行）。
反真空：同一份门、调用方给了内容 ⇒ 正常判（判据全 pass ⇒ `gate.state="pass"`，
        不进 `gate_unknown`）；给了空壳（一条判据都没有）⇒ 仍算没查成。
"""
from __future__ import annotations

import pathlib

from agentflow import closing as CL
from agentflow.store import Store

TS = "2026-12-11T00:00:00+08:00"


def _pass_report() -> CL.ClosingReport:
    """一份四闸全 pass 的权威报告（只构造读数，不读盘 —— 判据只测折判）。"""
    rep = CL.ClosingReport()
    rep.full_gate = True
    rep.status = {name: "pass" for name in CL.DEFAULT_CHECKS}
    rep.m_verdict = {"goal": "夹具", "met": True, "basis": "夹具",
                     "tasks": [], "counts": {}, "at": TS}
    rep.readings["machine_caliber"] = {
        "checked": True, "value": True,
        "retire": {"checked": True, "complete": True},
        "programs": {"checked": True, "ok": True, "running_count": 0}}
    for name in CL.GATE_READINGS:
        rep.readings[name] = {"checked": True, "gate": {"state": "pass", "why": ""}}
    return rep


def _gate(rep: CL.ClosingReport) -> dict:
    return {one["name"]: one for one in CL.closing_verdict(rep)["gate_unknown"]}


# ====================================================================== 正控 a
def test_all_four_gates_pass_is_still_a_pass() -> None:
    """正控 a：四闸都查成、都 pass ⇒ 结论仍可 pass（这一格不是"永远 unknown"）。"""
    got = CL.closing_verdict(_pass_report())
    assert got["verdict"] == "pass", got
    assert got["gate_unknown"] == [], got
    assert got["exit_code"] == 0, got


# ====================================================================== 正控 b
def test_a_crashed_gate_reading_is_not_a_pass() -> None:
    """正控 b：读数炸了（`checked=False`、无 `gate`）⇒ 结论 unknown、逐条点名。"""
    rep = _pass_report()
    rep.readings["dependency_face"] = {"checked": False, "reason": "judge: 读数炸了"}
    got = CL.closing_verdict(rep)
    assert got["verdict"] == "unknown", got
    assert got["exit_code"] == 2, got
    assert got["can_close"] is None, got
    one = _gate(rep)["dependency_face"]
    assert one["kind"] == "no_gate", one
    assert "judge: 读数炸了" in one["why"], one


# ====================================================================== 正控 c
def test_a_missing_gate_reading_is_not_a_pass() -> None:
    """正控 c：整格读数不在 ⇒ 结论 unknown（`kind="missing"`），不是"没有闸"。"""
    rep = _pass_report()
    rep.readings.pop("v_sign_obligations")
    got = CL.closing_verdict(rep)
    assert got["verdict"] == "unknown", got
    one = _gate(rep)["v_sign_obligations"]
    assert one["kind"] == "missing", one


# ====================================================================== 正控 d
def test_a_reading_that_raises_in_check_closing_reaches_the_verdict(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """正控 d：真跑门、让依赖面读数抛异常 ⇒ 崩溃路径也进 `gate_unknown`。"""
    store = Store(tmp_path / "ws")
    store.init()

    def _boom(*_a, **_k):
        raise AttributeError("judge: 坏表")

    monkeypatch.setattr(CL, "dependency_face_reading", _boom)
    rep = CL.check_closing(
        store, project_dir=".", goal="夹具", goal_met=True, basis="夹具",
        task_list=[{"what": "夹具", "state": "done"}])
    assert rep.readings["dependency_face"]["checked"] is False, rep.readings
    got = CL.closing_verdict(rep)
    assert "dependency_face" in {one["name"] for one in got["gate_unknown"]}, got
    assert got["verdict"] != "pass", got


# ====================================================================== 正控 e
def test_no_reviewable_content_is_unknown_not_na(tmp_path: pathlib.Path) -> None:
    """正控 e：运行外这一路没有可审内容 ⇒ `unknown`，且结论折 unknown（不许当 na 放行）。"""
    store = Store(tmp_path / "ws")
    store.init()
    out = CL.check_closing(
        store, project_dir=".", goal="夹具", goal_met=True, basis="夹具",
        task_list=[{"what": "夹具", "state": "done"}])
    ra = out.readings["review_acceptance"]
    assert ra["gate"]["state"] == "unknown", ra
    assert "没有可审内容" in ra["gate"]["why"], ra
    # 把它放进一份四闸全 pass 的报告：缺的正是这一格 ⇒ 结论必须折 unknown。
    rep = _pass_report()
    rep.readings["review_acceptance"] = ra
    got = CL.closing_verdict(rep)
    assert got["verdict"] == "unknown", got
    assert got["exit_code"] == 2, got
    assert got["can_close"] is None, got
    one = _gate(rep)["review_acceptance"]
    assert one["kind"] == "unknown", one
    assert "没有可审内容" in one["why"], one


# ====================================================================== 反真空
def test_reviewable_content_is_judged_normally(tmp_path: pathlib.Path) -> None:
    """反真空：有内容 ⇒ 正常判（pass 不进 gate_unknown；空壳仍算没查成）。"""
    store = Store(tmp_path / "ws")
    store.init()
    rep = CL.check_closing(
        store, project_dir=".", goal="夹具", goal_met=True, basis="夹具",
        task_list=[{"what": "夹具", "state": "done"}],
        review_acceptance={"passed": True, "criteria": {"c1": "pass"}})
    ra = rep.readings["review_acceptance"]
    assert ra["gate"]["state"] == "pass", ra
    assert "review_acceptance" not in _gate(rep), _gate(rep)
    # 但"给了这一格却一条判据都没有"仍是没查成（空壳不许折成 pass）。
    rep2 = CL.check_closing(
        store, project_dir=".", goal="夹具", goal_met=True, basis="夹具",
        task_list=[{"what": "夹具", "state": "done"}], review_acceptance={})
    ra2 = rep2.readings["review_acceptance"]
    assert ra2["gate"]["state"] == "unknown", ra2
    assert "review_acceptance" in _gate(rep2), _gate(rep2)
