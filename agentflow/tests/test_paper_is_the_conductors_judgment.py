# -*- coding: utf-8 -*-
"""判据：出不出 paper 由 M 判断；可选 `paper` 格已于 2026-11-22 退役。

## 业主裁定（逐字）

> 「是否出 paper 退出收工判定，由 M 自行判断是否到这个时机。」（2026-11-14）

2026-11-22（`draft/197` §十四 ③）再进一步：那一格本身退役 —— 它读的
`out/package/main.tex` 与验收表已分别由 `doc.paper_compile` 与 `acceptance` 格覆盖。
所以本文件从"读数照旧、只是不进 `status`"改成"读数不存在、点名它会被受控拒绝"。

## 四条判据

| # | 查什么 | 期望 |
|---|---|---|
| a | 门的格表 | `"paper" not in closing.DEFAULT_CHECKS`，八格，模块 docstring 那张表与它逐条同序 |
| b | 缺省八格 | 不再产生 `readings["paper"]`，`status` 里也没有它 |
| c | 显式点名 | `checks=("paper",)` ⇒ 受控拒绝（`refusal.code="retired_check"`）+ 一句「已退役」，`status` 为空 |
| d | 反真空 | 把 `paper` 从 `RETIRED_CHECKS` 拿掉 ⇒ c 必红（它退回 `unknown_check` 的静默形态） |

判据 c/d 在 `tests/test_gate_source_fix.py` 也有同题一条（从"退役登记"那一侧钉）。
"""
from __future__ import annotations

import re

from agentflow import closing as CL
from agentflow.store import Store

#: 模块 docstring 那张表的行形（第一列是反引号包住的格名）。
_ROW = re.compile(r"^\|\s*`([a-z_]+)`\s*\|", re.M)


def _ws(tmp_path):
    st = Store(tmp_path / "ws")
    st.init()
    return st, str(tmp_path / "ws")


# ------------------------------------------------------------------ a 格表
def test_a_paper_is_not_one_of_the_gate_cells() -> None:
    """a：`paper` 不在 `DEFAULT_CHECKS` 里；docstring 那张表与它逐条同序（八格）。"""
    documented = _ROW.findall(CL.__doc__ or "")
    assert documented == list(CL.DEFAULT_CHECKS), (
        f"说明书与实现分家了：docstring 表里是 {documented}，"
        f"`DEFAULT_CHECKS` 是 {list(CL.DEFAULT_CHECKS)}")
    assert "paper" not in CL.DEFAULT_CHECKS, CL.DEFAULT_CHECKS
    assert len(CL.DEFAULT_CHECKS) == 8, CL.DEFAULT_CHECKS


# ------------------------------------------------------------------ b 读数已退役
def test_b_the_paper_reading_is_gone_from_the_default_gate(tmp_path) -> None:
    """b：缺省八格不再算 `readings["paper"]`，`status` 的键集仍等于八格。"""
    st, root = _ws(tmp_path)
    rep = CL.check_closing(st, project_dir=root, report_path="",
                           checks=CL.DEFAULT_CHECKS)
    assert "paper" not in rep.readings, sorted(rep.readings)
    assert set(rep.status) == set(CL.DEFAULT_CHECKS), rep.status
    assert "paper" not in rep.status, rep.status


# ------------------------------------------------------------------ c 点名它
def test_c_asking_for_the_retired_cell_by_name_is_refused(tmp_path) -> None:
    """c：`checks=("paper",)` ⇒ 明确"已退役"（受控拒绝），不是静默跳过。"""
    st, root = _ws(tmp_path)
    rep = CL.check_closing(st, project_dir=root, report_path="", checks=("paper",))
    assert rep.status == {}, rep.to_dict()
    assert rep.refusal is not None and rep.refusal["code"] == "retired_check", \
        rep.to_dict()
    assert rep.readings["retired_checks"]["names"] == ["paper"], rep.readings
    assert "已退役" in rep.readings["retired_checks"]["why"], rep.readings
    assert [f.code for f in rep.blockers] == ["check_retired"], rep.to_dict()


# ------------------------------------------------------------------ d 反真空
def test_d_dropping_it_from_the_retirement_register_turns_c_red(
        tmp_path, monkeypatch) -> None:
    """d：把 `paper` 从 `RETIRED_CHECKS` 拿掉 ⇒ c 必红（退回静默的 `unknown_check`）。"""
    st, root = _ws(tmp_path)
    monkeypatch.setattr(CL, "RETIRED_CHECKS", ())
    rep = CL.check_closing(st, project_dir=root, report_path="", checks=("paper",))
    assert "retired_checks" not in rep.readings, rep.readings
    assert rep.refusal is None, rep.to_dict()
    assert rep.status.get("paper") == "unknown", rep.status
