# -*- coding: utf-8 -*-
"""`na` 口径收口判据：`test_b` 的强度、四处旧期望、文档两处、历史段标注（`temp/fixnaleft/`）。

## 这一份守的是什么

2026-11-28 产品把「零承重断言」从 `pass`（2026-11-14 口径）经 `unknown`（R4 第一版）
收到 `na`（没有可判对象，不进八格分母）。收口后盘上留下两类尾巴：

1. 判据缺口：`test_b` 的断言一度是 `!= "unknown"` —— 它不钉「是 `na`」，把零承重
   改回 `pass` 仍然绿（`temp/fixeSign/REPORT.md` §5.2 实测）；
2. 旧期望：4 处 tests 注释 + `docs/LEAN-MODES.md` 2 处仍写「零承重 ⇒ `pass`/`unknown`
   + `not_applicable`」；历史段（2026-11-14）没有「已被 2026-11-28 取代」的标注。

## 四条判据

| # | 判据 | 现场 |
|---|---|---|
| a | `test_b` 的断言是 `== "na"`；零承重改回 `pass` ⇒ 真跑那份用例必红 | 直接调用原用例；反真空只打 `closing._record_not_applicable` 落点 |
| b | 四处旧期望写的是 `na`，不再写「记 `unknown`」 | 逐处读该行起的 3 行窗口 |
| c | `docs/LEAN-MODES.md` :83/:119 的零承重子句是 `na`、不是 `pass` | 逐处读子句（`:83` 行首的 `pass`/`fail` 是状态词表，不是零承重期望） |
| d | 历史段有「已被 2026-11-28 取代」标注，且历史断言仍在（不删历史） | 读该文件全文 |

反真空不换整格函数：换掉 `_check_load_bearing` 只能证明"夹具能红"，证明不了
"零承重这一档的口径被这条判据钉着"。
"""
from __future__ import annotations

import importlib
import pathlib

import pytest

from agentflow import closing as CL

TESTS = pathlib.Path(__file__).resolve().parent
AGENTFLOW = TESTS.parent
TARGET = TESTS / "test_the_e_signature_readings_say_who_must_sign.py"
DOC = AGENTFLOW / "docs" / "LEAN-MODES.md"
HISTORY = TESTS / "test_readouts_gates_na_is_not_unknown.py"

#: 四处漏同步的旧期望：文件 -> 该行（1-based）。
OLD_EXPECTATIONS = (
    ("test_lean_switch.py", 18),
    ("test_rehearsal_a_literature_flow.py", 375),
    ("test_release_acceptance_wiring.py", 127),
    ("test_review_acceptance.py", 142),
)


def _lines(path: pathlib.Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _zero_bearing_clause(line: str) -> str:
    """取表格/段落里「零承重断言 …」这一段（到下一个 ` | ` 或 `。` 为止）。"""
    start = line.index("零承重断言")
    rest = line[start:]
    for stop in (" | ", "。"):
        cut = rest.find(stop)
        if cut >= 0:
            return rest[:cut]
    return rest


def test_a_test_b_asks_for_na_and_a_zero_bearing_pass_turns_it_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a：断言是 `== "na"`；零承重改回 `pass` ⇒ 真跑 `test_b` 必红。"""
    text = TARGET.read_text(encoding="utf-8")
    assert 'assert rep.status.get("load_bearing") == "na", rep.status' in text, (
        "`test_b` 的断言没有恢复到 `== \"na\"`：零承重改回 `pass` 时它不会红")

    target = importlib.import_module(
        "test_the_e_signature_readings_say_who_must_sign")
    # 正端：现盘口径（零承重 ⇒ na）下，原用例真跑一遍应当绿。
    now = tmp_path / "now"
    now.mkdir()
    target.test_b_a_workspace_with_rows_still_gets_the_two_cells(now)

    # 反真空端：只把 `_record_not_applicable` 对 `load_bearing` 改回 `pass`。
    real = CL._record_not_applicable

    def _pass_for_load_bearing(rep, name, why, reading=None):
        if name == "load_bearing":
            rep.status[name] = "pass"
            got = dict(reading or {})
            got.setdefault("state", "not_applicable")
            got["reason"] = why
            rep.readings[name] = got
            return
        return real(rep, name, why, reading)

    monkeypatch.setattr(CL, "_record_not_applicable", _pass_for_load_bearing)
    reverted = tmp_path / "reverted"
    reverted.mkdir()
    with pytest.raises(AssertionError) as caught:
        target.test_b_a_workspace_with_rows_still_gets_the_two_cells(reverted)
    assert "load_bearing" in str(caught.value), (
        f"红的原因不是 load_bearing 那一格：{caught.value!r}")


def test_b_the_four_old_expectations_are_na_now() -> None:
    """b：四处旧期望已改成 `na` 口径（逐处读该行起的 3 行窗口）。"""
    problems: list[str] = []
    for name, no in OLD_EXPECTATIONS:
        window = "\n".join(_lines(TESTS / name)[no - 1:no + 2])
        if "`na`" not in window:
            problems.append(f"{name}:{no} 窗口里没有 `na`：{window!r}")
        if "unknown" in window:
            problems.append(f"{name}:{no} 窗口里仍写着 unknown：{window!r}")
    assert not problems, problems


def test_c_the_two_doc_lines_no_longer_say_zero_bearing_is_pass() -> None:
    """c：`docs/LEAN-MODES.md` 两处的零承重子句是 `na`、不再是 `pass`。"""
    lines = _lines(DOC)
    problems: list[str] = []
    for no in (83, 119):
        line = lines[no - 1]
        if "零承重断言" not in line:
            problems.append(f":{no} 这一行没有「零承重断言」：{line!r}")
            continue
        clause = _zero_bearing_clause(line)
        if "`na`" not in clause:
            problems.append(f":{no} 零承重子句里没有 `na`：{clause!r}")
        if "`pass`" in clause:
            problems.append(f":{no} 零承重子句里仍写着 `pass`：{clause!r}")
    assert not problems, problems


def test_d_the_history_section_is_marked_superseded_and_keeps_its_assertion() -> None:
    """d：历史段有「已被 2026-11-28 取代」标注，且历史断言原文仍在。"""
    text = HISTORY.read_text(encoding="utf-8")
    assert "已被 2026-11-28 取代" in text, (
        "历史段仍没有「已被 2026-11-28 取代」的标注 ⇒ 读者会把它当现行口径")
    assert '零承重断言记 `pass` + 读数 `state="not_applicable"`' in text, (
        "历史断言被删了：补标注可以，删历史不行")
