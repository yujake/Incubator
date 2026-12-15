# -*- coding: utf-8 -*-
"""判据：留存的 signed proof 实验行，V 凭据必须显式随行（不靠碰巧被命题引到）。

取证报告 `temp/inherit-halfbaked/REPORT.md` §4.2：一条 signed 的 E 报告，其判词文件
此前只在「恰好也被某条保留命题的签格 / 稿头签块指向」时才被带进闭包。修法是显式把
`exhaustion_backing.ledger` 指到的侧文件加入闭包 —— 本文件钉这一格的两端：
去掉显式随行 ⇒ 凭据不在闭包（反真空）；带上随行 ⇒ 目标仍读 signed 且文件在。
"""
from __future__ import annotations

import pathlib

import pytest

from test_inherit_proof_experiments_need_backing import _inherit, source  # noqa: F401

from agentflow import inherit_closure as IC
from agentflow import inherit_experiment_filter as EF
from agentflow import numericproof as NP
from agentflow.store import Store


def test_anti_vacuum_unreferenced_signed_report_still_carries_its_credential(
        source: dict, tmp_path: pathlib.Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 V4：signed 报告不被命题引用时，V 凭据仍须显式随行。"""
    st = Store(source["root"])
    row = next(r for r in st.rows("experiments")
               if r["experiment_id"] == source["unref"])
    ledger = str(NP.exhaustion_backing(
        row, root=source["root"], statements=st.rows("statements"))["ledger"]
    ).split("#", 1)[0]
    assert ledger.startswith("verifications/pending/"), ledger

    # 反真空前置：把"显式随行"那一格摘掉 ⇒ 这份 pending 凭据不在闭包里
    real = EF._add_experiment_credentials

    def _nothing(root, tables, files):
        return {"checked": True, "added": [], "exhaustion_rows": 0, "signed": 0,
                "ledgers": [], "missing": [], "why": ""}

    monkeypatch.setattr(EF, "_add_experiment_credentials", _nothing)
    without = IC.cited_closure(source["root"])
    assert ledger not in without["files"], "去掉显式随行后凭据仍在闭包 ⇒ 这条反真空无效"
    monkeypatch.setattr(EF, "_add_experiment_credentials", real)

    got, target = _inherit(source, tmp_path, "unreferenced")
    exp_map = (got.get("plan") or {}).get("by_table", {}).get("experiments") or {}
    new_unref = exp_map[source["unref"]]
    target_row = next(r for r in Store(target).rows("experiments")
                      if r["experiment_id"] == new_unref)
    b = NP.exhaustion_backing(target_row, root=target,
                              statements=Store(target).rows("statements"))
    assert b["state"] == NP.EXHAUSTION_BACKING_SIGNED, b
    assert (target / ledger).is_file()
