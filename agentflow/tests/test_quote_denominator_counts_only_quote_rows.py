# -*- coding: utf-8 -*-
"""收工门「逐字引文一条都没核到」那一格的分母（2026-12-14 口径修正）。

现场（`projects/my-research-4`）：`statements` 里 `origin=external_lit` 376 行
（concept 375 + theorem 1），`quote_span` 非空 0 行、`quote` 非空 0 行，
`quote_verified` = None 375 / False 1 ⇒ 旧分母 376、分子恒为 0，这一格永远不可能 pass。
B 逐行写 376 条 `quote_reason`（"无逐字引文可核"）也没用：判据只看 verified。

口径（不是放宽）：分母只数"真的作了逐字引文断言"的行 = `origin=external_lit` 且
`quote_span` / `quote` 任一非空。三种结局分开：

- 分母 0 ⇒ `na`（不是「没核」、也不是「核过」），不进 blocker、不进八格分母；
- 分母 > 0 且 verified 0 ⇒ 仍 `fail`（一个字不放宽）；
- verified > 0 ⇒ `pass`。

判据四条（成对，真跑）：

① 正控：`external_lit` 有行、无一带片段 ⇒ `na`，acceptance 不被它拦、can_close=true；
② 正控：3 条带片段、0 条 verified ⇒ 仍 fail；
③ 正控：3 条带片段、1 条 verified ⇒ pass；
④ 反真空：把「带片段」这个筛选摘掉（回到旧分母）⇒ ① 变红。

真机只读复核（⑤）落在 `temp/quote-denominator/REPORT.md`（副本在 temp，`projects/`
只读），不在这里造第二份"真机数据"。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import closing as CL
from agentflow.store import Store

from test_closing_gate import _good, _seal, _valid_statement


def _store(root: pathlib.Path) -> Store:
    """一个只装被测行的工作区（`content_leg_unmet` 只读它的表）。"""
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init(force=True)
    return st


def _row(st: Store, stmt_id: str, *, quote_span: str = "",
         quote_verified: bool | None = None, quote_reason: str = "夹具",
         kind: str = "concept") -> dict:
    """一条合法的 `external_lit` 命题行；片段 / 结论由调用方给（三态原样透传）。"""
    return _valid_statement(
        st, stmt_id, origin="external_lit", source_lit_id="0000", kind=kind,
        quote_span=quote_span, quote_verified=quote_verified,
        quote_reason=quote_reason)


def _reading(st: Store) -> tuple[list[str], dict]:
    """只跑内容判据那五条（不碰八格）—— 这一格是 `content_branches` 的一支。"""
    return CL.content_leg_unmet(st, pathlib.Path(st.root), researched=False,
                                computed_kinds=())


# ============================================================ ① 分母 0 ⇒ na
def test_external_lit_rows_without_a_quote_fragment_are_na(tmp_path: pathlib.Path):
    """正控①：有 `external_lit` 行、但一条都没带引文片段 ⇒ 这一格 `na`、不进 blocker。

    读数三格必须同时给：`rows=3` / `has_quote=0` / `verified=0`。
    `why` 要把"这不是没核、也不是核过"说清 —— 三种状态不许折叠成一个"没查"。
    """
    st = _store(tmp_path / "ws")
    for i in range(3):
        _row(st, f"{i:04d}", kind="concept",
             quote_reason="文献概念行，没有逐字引文可核")
    unmet, readings = _reading(st)
    q = readings["quote_verification"]
    assert (q["rows"], q["has_quote"], q["verified"]) == (3, 0, 0), q
    assert q["state"] == "na", q
    assert "0 行带引文片段" in q["why"], q["why"]
    assert "不是「没核」" in q["why"] and "不是「核过」" in q["why"], q["why"]
    # 分母 0 不是"不满足"：不进 blocker（也所以不进八格分母）。
    assert not unmet, unmet


def test_a_zero_quote_denominator_does_not_block_can_close(tmp_path: pathlib.Path):
    """正控①（门面）：同一形态在完整八格门上 ⇒ acceptance `pass`、`can_close=True`。

    这一条防的是"读数写成 na、但门照样红"：判据只有真的接在 `content_leg_unmet`
    的 unmet 那一侧才成立。底座用 `_good`（八格全过的那个工作区）—— 这样
    `acceptance` 仍 pass、blocker 为 0 才是这一格"没拦"的证据（若这一格仍报
    "一条都没核到"，acceptance 会 fail、blocker 会出现、`can_close` 变 False）。

    门面夹具把与本笔无关的两路也喂成"查过了"：`retire` / `programs` 与
    `review_acceptance`（运行外那一路拿不到运行内 sid，不喂就整份 unknown）。
    喂齐之后 `can_close=True` 才是这一格"没拦"的完整证据 —— 否则 unknown 会被
    误读成"这一格在拦"。
    """
    st, report = _good(tmp_path)
    for i in range(3):
        _row(st, f"001{i}", kind="concept",
             quote_reason="文献概念行，没有逐字引文可核")
    _seal(tmp_path, st)
    rep = CL.check_closing(
        st, project_dir=str(tmp_path), report_path=str(report),
        goal="把这一轮做完并收工", goal_met=True, basis="夹具：任务列表全 done",
        task_list=[{"what": "把这一轮做完", "state": "done", "why": ""}],
        retire={"checked": True, "complete": True, "reason": "夹具：名册树已清"},
        programs={"checked": True, "running_count": 0, "reason": "夹具：没有在跑的程序"},
        review_acceptance={"passed": True, "criteria": {"content": "pass"}})
    q = rep.readings["acceptance"]["content_branches"]["quote_verification"]
    assert (q["rows"], q["has_quote"], q["verified"]) == (3, 0, 0), q
    assert q["state"] == "na", q
    assert rep.status == {name: "pass" for name in CL.DEFAULT_CHECKS}, rep.to_dict()
    assert not rep.blockers, rep.to_dict()
    verdict = CL.closing_verdict(rep)
    assert verdict["can_close"] is True, verdict
    assert "逐字引文一条都没核到" not in json.dumps(verdict, ensure_ascii=False), verdict


# ============================================================ ② 分母 > 0、0 verified ⇒ fail
def test_quote_rows_without_a_verified_one_still_fail(tmp_path: pathlib.Path):
    """正控②：3 条带片段、0 条 verified ⇒ 仍 `fail`，且文案点名下一步。

    文案的三件（这一笔最要紧的一件）：判据原话「至少核到一条就算过」、谁来核
    （B 的 `own.register_statement`）＋ 用哪个回验通道（`quoteevidence.enforce_quote_evidence`
    → `quoteverify.check_quote`；语义档是 `H.judge_quote_semantics`）、
    以及"没有引文片段的 concept 行不算分母"。
    """
    st = _store(tmp_path / "ws")
    _row(st, "0001", quote_span="p1:norm[4:40]", quote_verified=False,
         quote_reason="与原文不一致（英文转述 vs 中文原文）")
    for i in (2, 3):
        _row(st, f"{i:04d}", quote_span=f"p1:norm[{i}:{i + 12}]",
             quote_reason="原文不在盘上 ⇒ 未查")
    unmet, readings = _reading(st)
    q = readings["quote_verification"]
    assert (q["rows"], q["has_quote"], q["verified"]) == (3, 3, 0), q
    assert q["state"] == "fail", q
    assert q["unverified_ids"] == ["0001", "0002", "0003"], q
    detail = "；".join(unmet)
    assert "逐字引文一条都没核到" in detail, detail
    assert "至少核到一条就算过" in detail, detail
    assert "own.register_statement" in detail, detail
    assert "quoteverify.check_quote" in detail, detail
    assert "H.judge_quote_semantics" in detail, detail
    assert "没有引文片段的 concept 行" in detail and "不算分母" in detail, detail
    assert "3 行带了可核对的原文片段" in detail, detail


# ============================================================ ③ 有 verified ⇒ pass
def test_one_verified_quote_is_enough(tmp_path: pathlib.Path):
    """正控③：3 条带片段、1 条 `quote_verified=True` ⇒ `pass`（至少一条就过）。"""
    st = _store(tmp_path / "ws")
    _row(st, "0001", quote_span="p1:norm[4:40]", quote_verified=True,
         quote_reason="逐字比对通过（第 1 页）")
    for i in (2, 3):
        _row(st, f"{i:04d}", quote_span=f"p1:norm[{i}:{i + 12}]",
             quote_reason="原文不在盘上 ⇒ 未查")
    unmet, readings = _reading(st)
    q = readings["quote_verification"]
    assert (q["rows"], q["has_quote"], q["verified"]) == (3, 3, 1), q
    assert q["state"] == "pass", q
    assert "至少核到一条就算过" in q["why"], q["why"]
    assert not unmet, unmet


# ============================================================ ④ 反真空：摘掉筛选 ⇒ ① 变红
def test_removing_the_quote_fragment_filter_turns_the_na_case_red(
        tmp_path: pathlib.Path, monkeypatch):
    """反真空④：把「带引文片段」这个筛选摘掉（= 回到旧分母）⇒ ① 的同一份盘变红。

    摘掉筛选的落点是 `_quote_fragment_of`：把它打桩成"每行都有片段"，分母就回到
    所有 `external_lit` 行。这一条与 ① 共用同一份夹具（这是反真空的要害 ——
    换一份夹具证明不了"是那一行代码在起作用"）。
    """
    st = _store(tmp_path / "ws")
    for i in range(3):
        _row(st, f"{i:04d}", kind="concept",
             quote_reason="文献概念行，没有逐字引文可核")
    monkeypatch.setattr(CL, "_quote_fragment_of", lambda row: "旧分母：所有行都算")
    unmet, readings = _reading(st)
    q = readings["quote_verification"]
    assert (q["rows"], q["has_quote"], q["verified"]) == (3, 3, 0), q
    assert q["state"] == "fail", q
    assert any("逐字引文一条都没核到" in u for u in unmet), unmet
