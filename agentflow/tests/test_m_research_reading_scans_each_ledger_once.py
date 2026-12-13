# -*- coding: utf-8 -*-
"""判据：一次"研究未尽"读数里，全工作区台账只扫一遍（2026-12-09 真机平方级重读）。

## 现场（`projects/my-research-1`）

M 每一拍都读一次「研究还没做完」（`_park_gate` → `researchpending.pending_reading`）。
那一格逐份稿问「已登记、V 签还没到」，而 `v_pending_read.pending_rows` 与
`vsigns.signed_table` 都是全工作区扫描：230 份稿 × 86 份 pending 台账（外加每份签一次
`verifications/` 指纹重算）。于是一拍 = 数万次文件读取/`stat`，实测 > 5 分钟
（CPU 800 秒、5 分钟无会话写入），循环锁一直被占着。

## 这一份钉两件事

- 正控：`readscope.scope()` 里同一份 pending 台账只真扫一次（读 12 次 = 扫 1 次）；
- 反真空：没有快照 ⇒ 读 12 次就真扫 12 次（这就是改前的放大形态）；
  并且 `researchpending.pending_reading` 确实开了一个快照（否则上面那条正控与生产无关）。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from agentflow import readscope as RS
from agentflow import researchpending as RP
from agentflow import v_pending_read as VPR
from agentflow.store import Store


def _pending_ledger(base: pathlib.Path, n: int) -> None:
    base.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        key = f"{i:064x}"
        row = {"verification_id": f"u-{i:06d}", "proof_sha256": key,
               "verdict": "成立", "at": "2026-12-09T19:00:00+08:00"}
        (base / f"{key}.jsonl").write_text(
            json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


@pytest.fixture()
def counted(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """数一数真扫发生了几次（`_scan_pending_ledgers` 是唯一真扫口）。"""
    counter = {"n": 0}
    original = VPR._scan_pending_ledgers

    def wrapper(root: Any):
        counter["n"] += 1
        return original(root)

    monkeypatch.setattr(VPR, "_scan_pending_ledgers", wrapper)
    return counter


def test_one_read_snapshot_scans_the_pending_ledgers_once(
        tmp_path: pathlib.Path, counted: dict[str, int]) -> None:
    ws = tmp_path / "ws"
    _pending_ledger(ws / "verifications" / "pending", 4)

    with RS.scope():
        for _ in range(12):
            rows, problems = VPR.pending_rows(ws)
            assert not problems, problems
            assert len(rows) == 4, rows

    assert counted["n"] == 1, f"一次快照里真扫了 {counted['n']} 次（应当是 1）"


def test_without_a_snapshot_the_same_reads_scan_every_time(
        tmp_path: pathlib.Path, counted: dict[str, int]) -> None:
    ws = tmp_path / "ws"
    _pending_ledger(ws / "verifications" / "pending", 4)

    for _ in range(12):
        VPR.pending_rows(ws)

    assert counted["n"] == 12, f"没有快照时只扫了 {counted['n']} 次（改前是每次重扫）"


def test_the_research_reading_opens_a_snapshot(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    _pending_ledger(ws / "verifications" / "pending", 2)
    seen: dict[str, bool] = {}
    original = RP._pending_reading_uncached

    def probe(*a: Any, **k: Any) -> Any:
        seen["scope"] = RS.current() is not None
        return original(*a, **k)

    monkeypatch.setattr(RP, "_pending_reading_uncached", probe)
    RP.pending_reading(st)
    assert seen.get("scope") is True, "pending_reading 没有开读快照 ⇒ 生产路径不受这一层保护"
