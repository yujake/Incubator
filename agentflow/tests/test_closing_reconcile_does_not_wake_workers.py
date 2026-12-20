# -*- coding: utf-8 -*-
"""收工对账不唤醒新 worker（O7 t-000008 根因）。

`closing` 的 obligations.reconcile 会跑 `sweep_registrations` 补开漏掉的收录义务。
旧实现默认 `wake=True`：收尾时若扫到一份未入库的带签稿，会在 `conductor.closing`
里新召一个 B 并开 b-register，而 retire 读数已经按旧名册算过 —— run 结束后留下一条
running 的 B 行（O7 的 t-000008）。收工对账不是"叫醒 B 去干活"的时机：补开只要
让义务可见；叫醒归签落地/下一次开跑。
"""
from __future__ import annotations

import pathlib

from agentflow import obligations as OBL
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for


def test_reconcile_sweeps_registrations_without_waking(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = Store(tmp_path / "ws")
    st.init()
    conductor_for(st)  # 这一趟有 M（closing 的形态）
    calls: list[dict] = []

    def _fake(**kw):
        calls.append(dict(kw))
        return {"checked": True, "scanned": 0, "signed": 0, "opened": [],
                "existing": [], "closed": [], "cleared": [], "expired": [],
                "skipped": [], "wake": [], "problems": [], "reason": "夹具"}

    monkeypatch.setattr(OBL, "sweep_registrations", _fake, raising=True)
    got = OBL.reconcile(store=st, root=st.root)
    assert got["checked"] is True, got
    assert calls, "reconcile 没有调 sweep_registrations ⇒ 这条反真空没钉到写口"
    assert calls[0].get("wake") is False, (
        "收工对账仍在 wake=True：会在 closing 里新召 worker、留下名册外的 running 行", calls[0])
