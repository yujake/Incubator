"""TRACE-L3-FIX 判据：D 的 L3 溯源不得把成功的 trace 读成"没找到"。

缺陷（改前）：``agent_d/trace_l3.py`` 的 ``traces[].found`` 读 ``data.get("found")``，
而 ``trace.literature`` 声明/实现的 16 个键里没有 ``found``（``trace_tools.py`` 的
``returns=`` 与每条 ok 分支都不给）⇒ 工具成功时也恒 ``False``。

本文件钉三件事：

a. 真夹具（``clean_store`` 里 ``0000`` 有本地正文）⇒ ``traces[].found is True``；
b. 正文为空（``path`` 为空 ⇒ ``status=no_path``）与"文献表里没有"⇒ ``False`` 且带 ``why``；
c. 反真空：把判定打桩回 ``data.get("found")`` ⇒ a 的同一份夹具读成 ``False``（a 必红）。

另加一条：``trace.literature`` 自己仍然没有 ``found`` 键 —— 本修只改消费方，
不许靠给工具加未声明的键来"修"。
"""

from __future__ import annotations

import agentflow.agent_d.trace_l3 as TL
from agentflow.agent_d import AgentD

from conftest import add_literature


def _l3_found(agent: AgentD, *lit_ids: str) -> dict[str, dict]:
    """跑一次 ``trace_l3``，按 lit_id 收回 ``traces[]`` 里 L3 那几条。"""
    ev = agent.trace_l3({}, lit_ids=list(lit_ids))
    got = {
        str(t.get("lit_id")): dict(t)
        for t in (ev.get("traces") or [])
        if isinstance(t, dict) and str(t.get("level")) == "L3"
    }
    assert set(got) == set(lit_ids), f"L3 trace 的条数/代号对不上：{got}"
    return got


def test_a_a_literature_with_real_text_is_found(clean_store) -> None:
    """a：正文真的读到了 ⇒ ``found=True``（改前恒 False）。"""
    agent = AgentD(clean_store)
    got = _l3_found(agent, "0000")
    assert got["0000"]["found"] is True, (
        f"trace.literature 读到了正文，traces[].found 却是 {got['0000']['found']!r}"
    )
    assert got["0000"]["why"] == "", "找到了就不该再写理由"

    # 夹具前提：正文确实在盘上、真的被工具读出来了（否则 a 的绿不来自它该来自的东西）。
    entries = agent.trace_l3({}, lit_ids=["0000"])["l3"]
    assert entries and entries[0]["status"] == "ok"
    assert "commutative law" in entries[0]["text"]


def test_b_empty_or_missing_literature_is_false_with_why(clean_store) -> None:
    """b：正文为空 / 文献表里没有 ⇒ ``found=False``，且 ``why`` 说清是哪一档。"""
    add_literature(clean_store, "0001", title="没下载", path=None)
    agent = AgentD(clean_store)
    got = _l3_found(agent, "0001", "9999")

    empty = got["0001"]
    assert empty["found"] is False
    assert "未下载" in empty["why"], f"空正文那一档的 why 没说清：{empty['why']!r}"

    missing = got["9999"]
    assert missing["found"] is False
    assert "文献表里没有" in missing["why"], f"找不到那一档的 why 没说清：{missing['why']!r}"


def test_c_anti_vacuum_the_old_judgement_reads_real_text_as_not_found(
    clean_store, monkeypatch
) -> None:
    """c：把判定打桩回 ``data.get("found")`` ⇒ 同一份真夹具读成 False（a 必红）。

    这条是反真空：若 ``trace.literature`` 哪天真的多出一个 ``found`` 键，本用例会
    读到 True 而变红 —— 那时才说明"旧判定"不再必然失败，a 的绿也就失去了对照。
    """

    def _old_judgement(data):  # 改前那一行：bool(data.get("found"))
        return bool(data.get("found")), ""

    monkeypatch.setattr(TL, "_l3_found", _old_judgement)
    got = _l3_found(AgentD(clean_store), "0000")
    assert got["0000"]["found"] is False, (
        "旧判定在这份真夹具上居然不是 False ⇒ 反真空没打中（a 的绿不能证明修好了）"
    )


def test_trace_literature_still_has_no_found_key(clean_store) -> None:
    """本修只改消费方：``trace.literature`` 的 16 键里仍然没有 ``found``。"""
    agent = AgentD(clean_store)
    data = agent._trace_one("trace.literature", lit_id="0000")
    assert isinstance(data, dict), "夹具前提：外部 trace_tools 已装配且能返回 data"
    assert "found" not in data, "给 trace.literature 加未声明的 found 键不是这次修的形态"
    assert "text" in data, "判据要用的 text 键必须在真身返回里"
