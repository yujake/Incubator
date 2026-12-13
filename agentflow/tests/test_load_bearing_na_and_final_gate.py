# -*- coding: utf-8 -*-
"""判据：零承重断言记 `na` + 收工门只拦 `fail`（`temp/fixbearingna/`）。

## 这一份守什么（一条冲突、三条业主口径）

两条路各改一半，合起来与业主口径相抵：

- `fix-readings-truth` 把「零承重断言」的 `load_bearing` 从 `pass` 改成 `unknown`
  （"没有可判对象不许记 pass"这一半对，但 `unknown` 的定义是"有对象、却查不成"）；
- `fix-final-gate` 让 `machine_pass=false`（含 `verdict=unknown`）拒 final；
- 合起来：一份没有承重断言的论文永远收不了工（rc=5）。

业主三条口径（唯一依据）：「G 写论文只能认为命题台账上有的才能写」「究竟最后写什么
由 M 判断」（不许把"目标是啥"做成机械判据）「不是闸去要求」（读数不是门）。

## 判据

| # | 判据 | 造的是什么现场 |
|---|---|---|
| a | 零承重断言 ⇒ `load_bearing=na`、`why` 逐字、不进八格分母，且闸不因此拒 final | 有稿 / 命题 / `proof_review` 断言，没有 theorem 档断言 |
| b | 反真空：打桩回 `pass` ⇒ a 红；打桩回 `unknown` ⇒ c 红 | `monkeypatch.setattr(CL, "_check_load_bearing", …)` |
| c | 有对象但台账读不到 ⇒ `unknown`，不被折成 `na` / `pass`（且零承重不许是 `unknown`） | 真 store 写入后把 `rows("statements")` 弄坏 |
| d | `machine_pass=false` 由 fail 造成 ⇒ final 被拒（保留既有行为与逐格点名） | acceptance fail + blocker |
| e | `machine_pass=false` 只由 unknown 造成 ⇒ 不被这一格单独拒，但读数逐格点名它 | 一格 unknown、无 fail / blocker |
| f | 反真空：把 e 改回"unknown 也拒" ⇒ e 红 | 打桩旧版 `closing_machine_gate` |
| g | 八格格数与内容未变（现算 `DEFAULT_CHECKS`） | —— |
| h | `in_paper_not_in_ledger` 报出来，且它不影响 `machine_pass` | 论文里一条结论型断言（`claim-1`）引不到任何台账行 |

## 为什么 `na` 与 `unknown` 必须分开

`pass` 要求"判过且合格"；`fail` 是"判过、结论是坏"（业主：不许把它变成 fail）；
`unknown` 是"有对象、却查不成"（读不到台账 / 签）。零承重断言这三个都不是 ——
它没有可判对象 ⇒ `na`（不适用）。`na` 不进分母、不进 `hard`、不产生 blocker，
所以 `closing_verdict` 的权威结论不会被它拖成 fail / unknown。

`machine_pass` 仍是旧读数（八格全 `pass` 且没有 blocker）—— 有 `na` / `unknown`
格时它是假。本路的修法不是改这个读数（那是另一条口径，会动 webui / 历史报告），
而是让闸不再把读数当门：`closing_machine_gate` 只拦 fail（fail 格 / blocker /
`verdict=fail`）；unknown / na 只逐格点名，带不带这个未知收工由 M 判。
"""
from __future__ import annotations

import pathlib
from typing import Any

import pytest

from agentflow import agent_loop as AL
from agentflow import closing as CL
from agentflow import papermapping as PM
from agentflow import settings as SET
from agentflow.conductor import Conductor, LocalBackend
from agentflow.store import Store

from test_closing_gate import _gate, _good

#: 八格基线（`closing.py::DEFAULT_CHECKS` 的逐字内容，`g` 钉的就是这一份）。
DEFAULT_CHECKS_BASELINE = (
    "contradictions", "load_bearing", "delivery", "user_pending",
    "substance", "acceptance", "artifact_ledger", "literature_pending",
)

#: 零承重那一格逐字的 why（`closing.NO_LOAD_BEARING_WHY` 的第一句）。
ZERO_BEARING_WHY = "本文没有声明任何承重断言 ⇒ 这一格没有可判对象"


# ------------------------------------------------------------------ 夹具
def _statement(st: Store, *, sid: str = "0000") -> None:
    """一条非概念命题（有可判对象；`cross_check` 档，还没送 V）。"""
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            "stmt_id": sid, "status": "active", "evidence_kind": "cross_check",
            "statement_full": "命题", "proof_text": "证明：一行",
            "quote_reason": "夹具：只为承重那一格的读数而造，不涉及外部原文",
            "origin": "own_result"})


def _claim_doc(st: Store, *, kind: str = "proof_review", doc_id: str = "0001") -> None:
    """一份论文稿 + 一条断言：`proof_review`（门槛以下）⇒ 没有 theorem 档断言。"""
    claim: dict[str, Any] = {"claim_id": "c1", "text": "重述定理",
                             "citations": ["lit:0001"],
                             "evidence_kind": kind, "section": "§2"}
    if kind in ("proof_review", "cross_check"):
        claim["disclaimer"] = "逐行审阅过的证明，未经机器检查"
    with st.tx("documents", actor="test") as tx:
        tx.upsert("documents", {
            "doc_id": doc_id, "kind": "paper", "title": "夹具论文", "status": "in_review",
            "created_at": "2026-11-28T12:00:00+08:00", "claims": [claim]})


def _starved(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> Store:
    """有稿、有命题、有 `proof_review` 断言 —— 就是没有一条 `grade=theorem` 的断言。"""
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    st = Store(tmp_path / "starved")
    st.init(force=True)
    _statement(st)
    _claim_doc(st)
    return st


def _zero_bearing_rep(st: Store) -> CL.ClosingReport:
    rep = CL.ClosingReport()
    CL._check_load_bearing(rep, st)
    return rep


def _a_problems(st: Store) -> list[str]:
    """a 的断言本体：`status=na` + `why` 逐字 + 不进分母 + 不是 fail / unknown。"""
    rep = _zero_bearing_rep(st)
    lb = dict(rep.readings.get("load_bearing") or {})
    problems: list[str] = []
    if rep.status.get("load_bearing") != "na":
        problems.append(f"status 是 {rep.status.get('load_bearing')!r}，不是 na")
    if lb.get("state") != "not_applicable":
        problems.append(f"读数 state 是 {lb.get('state')!r}，不是 not_applicable")
    if lb.get("na") is not True:
        problems.append(f"读数没有 na=True：{lb!r}")
    if ZERO_BEARING_WHY not in str(lb.get("why") or ""):
        problems.append(f"why 没有逐字说清「没有可判对象」：{lb.get('why')!r}")
    if rep.status.get("load_bearing") in ("fail", "unknown"):
        problems.append(f"记成了 {rep.status.get('load_bearing')!r} —— "
                        "零承重断言既不是 fail，也不是「有对象却查不成」")
    if [f for f in rep.findings if f.level == "blocker"]:
        problems.append("这一格产生了 blocker")
    return problems


def _broken_ledger(tmp_path: pathlib.Path) -> Store:
    """有对象（有稿 + 一条 theorem 档断言），但 `statements` 读不出来。"""
    st = Store(tmp_path / "broken")
    st.init(force=True)
    _statement(st)
    _claim_doc(st, kind="proof")      # theorem 档 ⇒ 这一格有可判对象
    orig = st.rows

    def _boom(table: str, *a: Any, **k: Any):  # noqa: ANN401
        if table == "statements":
            raise RuntimeError("statements 半截表 / 坏 JSON")
        return orig(table, *a, **k)

    st.rows = _boom  # type: ignore[method-assign]
    return st


def _c_problems(broken: Store, zero: Store) -> list[str]:
    """c 的断言本体 + 它的另一半：零承重断言不许被折成 `unknown`。

    前半：有对象而台账读不到 ⇒ `unknown`，且不折成 `na` / `pass`。
    后半：零承重断言（没有对象）⇒ 不许是 `unknown`（那是 `na` 的位置；见 b 的第二半）。
    """
    rep = CL.check_closing(broken, checks=("load_bearing",))
    problems: list[str] = []
    got = rep.status.get("load_bearing")
    if got != "unknown":
        problems.append(f"台账读不到时 status 是 {got!r}，不是 unknown")
    if got in ("na", "pass"):
        problems.append(f"台账读不到被折成了 {got!r} —— 「有对象却查不成」不许折平")
    lb = dict(rep.readings.get("load_bearing") or {})
    if lb.get("na") is True:
        problems.append("台账读不到被记了 na（na 是「没有可判对象」，这里对象在、只是读不到）")
    if not [f for f in rep.findings if f.check == "load_bearing" and "没查成" in f.detail]:
        problems.append("台账读不到没有留下「没查成」的 finding")
    rep0 = _zero_bearing_rep(zero)
    if rep0.status.get("load_bearing") == "unknown":
        problems.append("零承重断言被记成了 unknown —— 没有对象 ≠ 有对象却查不成")
    return problems


# ------------------------------------------------------------------ 收工门的夹具
def _cells(*, fail: tuple[str, ...] = (), unknown: tuple[str, ...] = (),
           na: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name in DEFAULT_CHECKS_BASELINE:
        state = ("fail" if name in fail else "unknown" if name in unknown
                 else "na" if name in na else "pass")
        out.append({"check": name, "status": state, "why": f"{name} 这一格是 {state}"})
    return out


def _verdict(state: str, **kw: Any) -> dict[str, Any]:
    cells = kw.pop("cells", _cells())
    return {"verdict": state, "machine_pass": False, "authoritative": True,
            "can_close": None, "exit_code": 2, "cells": cells,
            "blockers": list(kw.pop("blockers", [])),
            "counts": {}, "m_says_done": True, "retire": {}, "programs": {},
            "reason": "夹具：门自己的结论", **kw}


def _gate_via_loop(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
                   verdict: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """走真的 `_final_gate_reading`（不是只调 `closing_machine_gate`）。"""
    _ws, _st, _cond, loop = _env(tmp_path, monkeypatch)
    loop._closing_gate_readings = [{"verdict": dict(verdict)}]
    reading = loop._final_gate_reading()
    return reading, dict(reading.get("closing_machine") or {})


def _env(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    loop = AL.AgentLoop(role="M", session_root=ws, registry=None, seam=None,
                        conductor=cond, sid="bearingna", store=st, max_steps=1,
                        auto_secretary=False)
    loop.my_task_id = cond.open_top_level_run("M", "收口：把论文包交了")
    # 研究型项目：`required=True`（否则这一格没有对象、不拒也不读）。
    # 用 monkeypatch 钉、由它退出时还原（R9：进 / 断 / 出）。
    monkeypatch.setattr(AL, "closing_gate_requirement",
                        lambda _loop: {"required": True, "checked": True,
                                       "root": str(tmp_path), "why": "判据夹具"})
    return ws, st, cond, loop


# ------------------------------------------------------------------ a
def test_a_zero_load_bearing_is_na_not_in_the_denominator_and_does_not_block_final(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：零承重断言 ⇒ `na` + `why` 逐字 + 不进八格分母，且闸不因此拒 final。

    「不进分母」是现算的：`counts` 的四档各数各的，分母 = pass + fail + unknown，
    `na` 那格不算。同一份读数里 `verdict=pass`、`exit_code=0`；把这份 verdict 喂给
    `closing_machine_gate` ⇒ 它只点名 `na`、不拒（这正是"零承重论文能收工"）。
    """
    st = _starved(tmp_path, monkeypatch)
    assert _a_problems(st) == [], _a_problems(st)

    rep = _zero_bearing_rep(st)
    rep.full_gate = True
    rep.m_verdict = {"goal": "夹具目标", "met": True, "basis": "夹具",
                     "at": "2026-11-28T00:00:00+08:00",
                     "tasks": [{"what": "交付", "state": "done", "why": ""}]}
    rep.readings["machine_caliber"] = {
        "checked": True, "value": True,
        "retire": {"checked": True, "complete": True, "reason": "夹具：名册已清"},
        "programs": {"checked": True, "ok": True, "running_count": 0,
                     "reason": "夹具：没有在跑的程序"}}
    # 四道闸喂 pass（2026-12-11 ce994c13：读数不在 = 没查成 ⇒ 会先把结论压成 unknown）。
    for _gate_name in CL.GATE_READINGS:
        rep.readings[_gate_name] = {"gate": {"state": "pass", "why": "",
                                             "blocker": False}}
    for name in DEFAULT_CHECKS_BASELINE:
        rep.status.setdefault(name, "pass")
    rep.status["load_bearing"] = "na"      # 就是上面那一格；其余七格 pass
    got = CL.closing_verdict(rep)

    want = {state: 0 for state in CL.CELL_STATUSES}
    want.update({"pass": 7, "na": 1})
    assert got["counts"] == want, got["counts"]
    counted = {k: v for k, v in got["counts"].items()
               if k not in ("na", CL.BLOCKED_PENDING_FIX)}
    assert sum(counted.values()) == 7, got["counts"]      # na 不进分母
    assert got["verdict"] == "pass" and got["exit_code"] == 0, got
    assert "na 格" in got["reason"], got["reason"]

    machine = AL.closing_machine_gate(
        None,
        gate_req={"required": True, "checked": True, "root": ".", "why": "判据夹具"},
        consulted={"consulted": True, "calls": 1, "last": {"verdict": got}},
        exemption={"declared": False, "reason": "", "path": ""},
    )
    assert machine["refuse"] is False, machine
    assert machine["state"] == "na", machine
    assert machine["na_cells"] == ["load_bearing"], machine
    assert machine["machine_pass"] is False, machine     # 旧读数仍是假 —— 但读数不是门
    assert ZERO_BEARING_WHY in str(machine["why"]), machine["why"]


# ------------------------------------------------------------------ b 反真空
def test_b_folding_zero_load_bearing_back_to_pass_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b（第一半）：把这一格打桩回 `pass` ⇒ a 的断言必须红。"""
    st = _starved(tmp_path, monkeypatch)

    def _old_pass(rep: CL.ClosingReport, store: Any) -> None:  # noqa: ARG001
        rep.status["load_bearing"] = "pass"
        rep.readings["load_bearing"] = {"state": "not_applicable"}

    monkeypatch.setattr(CL, "_check_load_bearing", _old_pass)
    problems = _a_problems(st)
    assert problems, "打桩回 pass 之后 a 仍然绿 ⇒ 这条判据没钉住 na"
    assert any("pass" in p for p in problems), problems


def test_b2_folding_zero_load_bearing_back_to_unknown_turns_c_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b（第二半）：把这一格打桩回 `unknown` ⇒ c 的另一半必须红。

    `unknown` 只留给"有对象、却查不成"；零承重断言没有对象，记 `unknown` 会让
    `closing_machine_gate` 把整篇论文当"没查成"，于是它永远收不了工（撞车本身）。
    """
    st = _starved(tmp_path, monkeypatch)
    broken = _broken_ledger(tmp_path / "broken2")

    def _r4(rep: CL.ClosingReport, store: Any) -> None:  # noqa: ARG001
        rep.status["load_bearing"] = "unknown"
        rep.readings["load_bearing"] = {"state": "unknown", "why": ZERO_BEARING_WHY}

    monkeypatch.setattr(CL, "_check_load_bearing", _r4)
    problems = _c_problems(broken, st)
    assert problems, "打桩回 unknown 之后 c 仍然绿 ⇒ 这条判据没钉住三态的分界"
    assert any("零承重" in p for p in problems), problems


# ------------------------------------------------------------------ c
def test_c_a_ledger_that_cannot_be_read_is_unknown_not_na_or_pass(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：有对象、台账读不到 ⇒ `unknown`，不折成 `na` / `pass`；零承重则不许是 `unknown`。"""
    zero = _starved(tmp_path, monkeypatch)
    broken = _broken_ledger(tmp_path / "broken")
    assert _c_problems(broken, zero) == [], _c_problems(broken, zero)

    rep = CL.check_closing(broken, checks=("load_bearing",))
    # 反真空：不是"没有对象"那一档 —— `documents` 有行，`_no_judgeable_rows` 返回 False
    assert CL._no_judgeable_rows(broken, CL.LOAD_BEARING_TABLES)[0] is False


# ------------------------------------------------------------------ d
def test_d_machine_pass_false_caused_by_fail_is_refused(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：`machine_pass=false` 由 fail 造成 ⇒ final 被拒（保留既有行为与逐格点名）。"""
    verdict = _verdict("fail", cells=_cells(fail=("acceptance",)),
                       blockers=[{"check": "acceptance", "code": "acceptance_unmet",
                                  "why": "夹具：5 条 open findings 未复核"}])
    reading, machine = _gate_via_loop(tmp_path, monkeypatch, verdict)
    assert reading["complete"] is False, reading
    assert reading["code"] == AL.CLOSING_MACHINE_FAIL_CODE, reading["code"]
    assert machine["state"] == "fail" and machine["refuse"] is True, machine
    assert machine["fail_cells"] == ["acceptance"], machine
    why = str(reading["why"])
    assert "machine_pass=false" in why and "acceptance" in why, why
    assert "open findings" in why, why       # blocker 的理由逐字带进来


# ------------------------------------------------------------------ e
def _e_problems(reading: dict[str, Any], machine: dict[str, Any]) -> list[str]:
    """e 的断言本体（f 拿它证明"旧版 unknown 也拒 ⇒ e 必红"）。"""
    problems: list[str] = []
    if reading.get("complete") is not True:
        problems.append(f"这一道把 final 拦了：complete={reading.get('complete')!r}")
    if reading.get("code") not in ("", None):
        problems.append(f"这一道给了拒因码：{reading.get('code')!r}")
    if machine.get("state") != "unknown":
        problems.append(f"closing_machine.state 是 {machine.get('state')!r}，不是 unknown")
    if machine.get("refuse") is not False:
        problems.append(f"unknown 被这一格拒了：refuse={machine.get('refuse')!r}")
    if machine.get("code") != "":
        problems.append(f"不拒却带了 code：{machine.get('code')!r}")
    if machine.get("machine_pass") is not False:
        problems.append("夹具的前提是 machine_pass=false（旧读数），它变了")
    if machine.get("unknown_cells") != ["acceptance"]:
        problems.append(f"没有逐格点名 unknown：{machine.get('unknown_cells')!r}")
    why = str(machine.get("why") or "")
    for needle in ("acceptance", "没查成", "由 M 判"):
        if needle not in why:
            problems.append(f"读数 why 缺 {needle!r}：{why!r}")
    return problems


def test_e_machine_pass_false_caused_only_by_unknown_is_not_a_refusal(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：`machine_pass=false` 只由 unknown 造成 ⇒ 不被这一格单独拒，但读数点名它。"""
    verdict = _verdict("unknown", cells=_cells(unknown=("acceptance",)))
    reading, machine = _gate_via_loop(tmp_path, monkeypatch, verdict)
    assert _e_problems(reading, machine) == [], _e_problems(reading, machine)


# ------------------------------------------------------------------ f 反真空
def test_f_reverting_unknown_to_a_refusal_turns_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：把 e 改回"unknown 也拒" ⇒ e 的断言必须红。"""
    def _old_gate(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {"refuse": True, "checked": True, "state": "unknown",
                "machine_pass": False, "code": AL.CLOSING_MACHINE_UNCHECKED_CODE,
                "why": "旧版：门没查成 ⇒ 照样拒", "how_to_fix": "",
                "cells": [], "fail_cells": [], "unknown_cells": ["acceptance"],
                "na_cells": [], "blockers": [], "reason": "", "last": {}}

    monkeypatch.setattr(AL, "closing_machine_gate", _old_gate)
    reading, machine = _gate_via_loop(
        tmp_path, monkeypatch,
        _verdict("unknown", cells=_cells(unknown=("acceptance",))))
    problems = _e_problems(reading, machine)
    assert problems, "把 unknown 改回『也拒』之后 e 仍然绿 ⇒ e 没钉住这条口径"
    assert any("拦" in p or "拒" in p for p in problems), problems


# ------------------------------------------------------------------ g
def test_g_the_eight_cells_are_untouched() -> None:
    """g：八格的格数与内容与基线逐字一致（现算 `DEFAULT_CHECKS`）。"""
    assert tuple(CL.DEFAULT_CHECKS) == DEFAULT_CHECKS_BASELINE, (
        f"八格变了：{tuple(CL.DEFAULT_CHECKS)!r} != {DEFAULT_CHECKS_BASELINE!r}")
    assert len(CL.DEFAULT_CHECKS) == 8, CL.DEFAULT_CHECKS
    rep = CL.ClosingReport()
    rep.full_gate = True
    rep.status = {name: "pass" for name in CL.DEFAULT_CHECKS}
    got = CL.closing_verdict(rep)
    assert [c["check"] for c in got["cells"]] == list(DEFAULT_CHECKS_BASELINE), got["cells"]
    assert got["machine_pass"] is True, got


# ------------------------------------------------------------------ h
def test_h_in_paper_not_in_ledger_is_reported_and_leaves_machine_pass_alone(
        tmp_path: pathlib.Path) -> None:
    """h：论文里写了台账没有的定理 ⇒ 读数报出来；它不参与 `machine_pass`。

    夹具用 `_good`（八格全 pass）里那条真的结论型断言 `claim-1`：论文说"已证明定理
    1.5"，而它的引用只有 `exp:0001`、一条 `stmt:` 都没有 ⇒ 台账上没有这一条。
    两条读数（`closing.paper_ledger_mapping` 与 `papermapping.ledger_paper_coverage`）
    都要报它；同一份工作区前后两次 `_gate` 的 `machine_pass` / `status` / `blockers`
    必须逐字相同。
    """
    st, report = _good(tmp_path)
    before = _gate(st, report)
    assert before.machine_pass is True, before.to_dict()

    mapping = CL.paper_ledger_mapping(st)
    assert mapping["checked"] is True, mapping
    missing = list(mapping["in_paper_not_in_ledger"])
    assert missing, "论文里那条结论型断言没被报出来"
    assert any(str(one.get("claim_id")) == "c1" for one in missing), missing
    assert any("stmt:" in str(one.get("why")) or "一条 `stmt:` 都没引" in str(one.get("why"))
               for one in missing), missing

    cov = PM.ledger_paper_coverage(st.root, workspace_root=st.root)
    in_paper = dict(cov.get(PM.IN_PAPER_NOT_IN_LEDGER) or {})
    assert in_paper.get("checked") is True, in_paper
    assert int(in_paper.get("count") or 0) >= 1, in_paper
    assert any(str(one.get("claim_id")) == "c1" for one in (in_paper.get("items") or [])), \
        in_paper.get("items")

    after = _gate(st, report)
    assert after.machine_pass is True, after.to_dict()
    assert dict(after.status) == dict(before.status), (before.status, after.status)
    assert [f.to_dict() for f in after.blockers] == [f.to_dict() for f in before.blockers]
    # 它只落在读数里：`status` 里没有它（也没被做成第九格）
    assert "paper_ledger" not in after.status, after.status
    assert "in_paper_not_in_ledger" not in after.status, after.status
