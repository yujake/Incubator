# -*- coding: utf-8 -*-
"""「M 收工写 REPORT」作废之后的对齐判据（2026-11-30，align-m-delivery）。

这一份只钉作废得干净与交付对齐到一般通道两件事：

| # | 判据 | 反真空 |
|---|---|---|
| a | 教法面与门面里 `out/report/REPORT.md` 0 次 | 扫描器打在一个塞回该字面量的合成串上 ⇒ 必中（扫描器不是恒空） |
| c | 交付记录只有一处合成点：`userio.delivery_record` / `newest_delivery`；写侧（`agent_loop`）与读侧（`closing` / `reviewaccept`）都调它 | 把 `agent_loop` 里那一次调用摘掉 ⇒ 同一读数红（源码级反真空，见 `_writer_calls`） |
| f | 教法只减不增：被删的那几句不在渲染面里；新标题在；M policy 不超过体量线 | 把那句塞回渲染面 ⇒ 红 |

其余（b 门格 / d 本体反真空 / e 存量工作区 / g 文档数字 / h 版本）由同批的
`tests/test_closing_gate.py`、`tests/test_report_shape_separates_existence_from_form.py`、
`tests/test_rehearsal_closing_eight_cells.py`、`scripts/check_doc_numbers.py` 与收口那一次抬版承担。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import closing as CL
from agentflow import userio as U

REPO = pathlib.Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "agentflow"

#: 教法面（模型读得到的那些文件）。
TEACHING_FILES = (
    SRC / "specs" / "m.py",
    SRC / "agent_prompts.py",
    SRC / "agent_skills.py",
    SRC / "budget.py",
)
#: 门面（判据本体与它的出口）。
GATE_FILES = (SRC / "closing.py",)
#: 被作废的那条路径字面量。
RETIRED = "out/report/REPORT.md"


def _hits(text: str) -> int:
    """一行扫描口径：`out/report/REPORT.md` 在这个字符串里出现几次。"""
    return str(text).count(RETIRED)


# ---------------------------------------------------------------- a 作废得干净

def test_a_the_retired_path_is_gone_from_the_teaching_and_the_gate() -> None:
    """a：教法面与门面里 0 次（现算；文件不在盘上 ⇒ 没查成，不是通过）。"""
    for path in TEACHING_FILES + GATE_FILES:
        assert path.is_file(), f"{path} 不在盘上 ⇒ 这一条没查成（不是通过）"
    offenders = []
    for path in TEACHING_FILES + GATE_FILES:
        n = _hits(path.read_text(encoding="utf-8"))
        if n:
            offenders.append(f"{path.relative_to(REPO)} × {n}")
    assert offenders == [], (
        "作废的路径还在教法/门里：" + "、".join(offenders)
        + "（2026-11-30 align-m-delivery：交付 = 这一趟的 `final` + 既有表本体）")


def test_a_the_scanner_is_not_vacuous() -> None:
    """a 的反真空：把那一句塞回一个合成串 ⇒ 同一个扫描口径必须数到它。"""
    assert _hits("随便一句 " + RETIRED + " 又说一遍") == 1
    assert _hits("", ) == 0 and _hits("REPORT.md 是另一个字符串") == 0


def test_a_the_rendered_m_prompt_does_not_name_the_retired_path() -> None:
    """a（渲染面）：M 的 system prompt 里也不出现那条路径（源文件与渲染面分开查）。"""
    from agentflow import agent_prompts as AP
    from agentflow.tools import build_registry

    registry = build_registry().registry
    text = AP.system_prompt("M", registry=registry)
    assert _hits(text) == 0, f"M 的渲染面里还有 {RETIRED}"


# ---------------------------------------------------------------- c 一处合成点

def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8")


def _writer_calls(text: str) -> int:
    """收工事件那次写：`agent_loop` 里 `U.delivery_record(` 的调用次数。"""
    return text.count("U.delivery_record(")


def test_c_the_delivery_record_has_exactly_one_synthesizer() -> None:
    """c：合成点只有一处（`userio.delivery_record`），写侧与两个读侧都调它。"""
    assert "def delivery_record(" in _source("userio.py")
    assert "def newest_delivery(" in _source("userio.py")
    # 写侧：收工事件上真的落了这一格
    loop = _source("agent_loop.py")
    assert _writer_calls(loop) == 1, "`agent_loop` 里合成交付记录的地方不是恰好一处"
    assert '"to": _delivery_to' in loop and '"delivery": _delivery' in loop
    # 读侧：门与内容级验收都从 `newest_delivery` 取（不各自筛一遍）
    assert "_U.newest_delivery(events)" in _source("closing.py")
    assert "U.newest_delivery(events)" in _source("reviewaccept.py")


def test_c_removing_the_writer_turns_that_reading_red() -> None:
    """c 的反真空：把写侧那一次调用摘掉 ⇒ 上一条的读数必须红（这里在合成串上验证口径）。"""
    loop = _source("agent_loop.py")
    broken = loop.replace("U.delivery_record(", "U._retired_delivery_call(", 1)
    assert _writer_calls(broken) == 0 and _writer_calls(loop) == 1
    assert _writer_calls(broken) != 1, "摘掉写侧之后口径还数得到 1 ⇒ 反真空失败"


def test_c_the_two_cells_exist_with_three_state_reads(tmp_path) -> None:
    """c：记录上真有「收件人」与「投递 / 已读」两格（三态，不许折成布尔）。"""
    from agentflow import sessions as SS

    SS.append(tmp_path, {"kind": "agent_run_end", "role": "M", "ts": "2026-11-30T00:00:00+08:00",
                         "final": "交差了", "to": U.DELIVERY_TO}, sid="s")
    events, _ = SS.read_session(tmp_path, sid="s")
    rec = U.newest_delivery(events)
    assert rec["to"] == U.DELIVERY_TO and rec["to_source"] == "event", rec
    assert rec["delivered"] is True and rec["delivered_at"], rec
    assert rec["read"] in (U.READ_READ, U.READ_UNREAD, U.READ_UNKNOWN), rec
    assert rec["read_source"] in ("user_returned", "no_receipt"), rec


# ---------------------------------------------------------------- f 教法只减不增

def test_f_the_deleted_sentences_did_not_come_back() -> None:
    """f：被删的那几句（"每趟都要交"、REPORT-STYLE 声明、报告落点只有一处）不许回来。"""
    from agentflow import agent_prompts as AP
    from agentflow.tools import build_registry

    registry = build_registry().registry
    teaching = "\n".join([
        AP.system_prompt("M", registry=registry),
        AP.system_prompt("G", registry=registry),
        AP.system_prompt("H", registry=registry),
    ])
    for gone in ("每趟都要交", "REPORT-STYLE.json", "报告落点只有一处"):
        assert gone not in teaching, f"作废的教法又回来了：{gone!r}"
    assert "八、交付说明（这一趟的 `final`）" in teaching, "第八节的新标题不在渲染面里"
    assert "交付按任务那句话说，落在既有表与既有落点上" in teaching


def test_f_the_m_policy_body_is_readable_and_not_empty() -> None:
    """f（读数，不是线）：M policy 正文本笔之后仍是可读的一段，且本笔是净减。

    体量线归既有判据（`test_wcdebt_word_caps_and_obligations`）—— 这里不另抄一份口径
    （那会造出第二把尺），只钉"读得到、不是空串"，并留一条本笔的净减读数给人核。
    """
    from agentflow.specs import m as MS

    policy = "\n".join(MS.SPEC.brief.policy)
    assert policy.strip(), "M policy 读不到 ⇒ 这一条没查成（不是通过）"
    # 本笔删掉的那几条（REPORT.md 相关）落在这个 body 里；它们不许回来。
    assert "out/report/REPORT.md" not in policy
    assert "每趟都要交" not in policy
