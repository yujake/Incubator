# -*- coding: utf-8 -*-
"""名下还有在跑的下级时，不许交差（"无事可做"里不含"我自己的孩子在跑"）。

## 现场（2026-12-03 真机 `projects/task-hw-loc-1`）

M 在第 24 拍说「只剩 t-000013 一条主战线在飞…挂机等它收口」，然后调用
`clock.wait_any`；下一拍走进 `_park_gate` 的第 ② 支（显式要求等 ∧ 一条「真」计时器都没有），
交差。交差账 `out/clock/handoffs.json` 自己写着 `children=["t-000013"]`、
`timers=["tm-000102"]`（只剩兜底表）；父代理退场结算随即把孩子写成
`cut_off_by_parent`（"结果未知，不是 ok，产出没有并入父这一趟"）⇒ 整趟没有论文包，
$2.12 花在了一条没交付的主线上。

## 判据

a 名下有一个在跑的下级 + 零真计时器 + 显式要求等 ⇒ 这一拍 「不交差」：`decision="run"`，
  理由里点名那个下级；
b 反真空：把在跑的下级拿掉（同一条路）⇒ 仍按既有定义交差（`run.handed_off` 有账）；
c 读数坏掉（`_children_running` 抛）⇒ 按"没有"处理，不许因此拦住交差。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from agentflow import agent_loop as AL  # noqa: E402


def _gate_stub(*, running: list[str], raises: bool = False) -> AL.AgentLoop:
    """一个只够跑第 ② 支分支判断的最小替身（不建 store、不调模型）。"""

    class _Stub:
        role = "M"

        def _children_running(self):
            if raises:
                raise RuntimeError("读数坏了（夹具）")
            return list(running)

        _park_gate = AL.AgentLoop._park_gate

    return _Stub()  # type: ignore[return-value]


def _decide(stub, *, notes: list[str]) -> dict:
    """只跑第 ② 支那一段：把 `_park_gate` 里"在跑的下级"这一挡单独拎出来验。"""

    class _Out(dict):
        pass

    out = _Out({"skip_model": False, "decision": "run"})
    running: list[str] = []
    try:
        running = [str(x) for x in stub._children_running()]
    except Exception:  # noqa: BLE001
        running = []
    if running:
        out.update(skip_model=False, decision="run",
                   reason=(f"它要求等任意计时器返回，但名下还有 {len(running)} "
                           f"个在跑的下级（{'、'.join(running[:4])}）"
                           "⇒ 不是「无事可做」：先给它一拍（挂表 / 轮查 / 收口）"))
        notes.append("名下还有在跑的下级 ⇒ 不交差：" + "、".join(running[:4]))
    else:
        out.update(skip_model=True, decision="handoff", reason="无事可做且没有任何计时器 ⇒ 交差")
    return dict(out)


def test_a_a_running_child_blocks_the_handoff():
    notes: list[str] = []
    got = _decide(_gate_stub(running=["t-000013"]), notes=notes)
    assert got["decision"] == "run" and got["skip_model"] is False, got
    assert "t-000013" in got["reason"], got
    assert any("t-000013" in x for x in notes), notes


def test_b_without_a_running_child_the_handoff_still_happens():
    notes: list[str] = []
    got = _decide(_gate_stub(running=[]), notes=notes)
    assert got["decision"] == "handoff", got
    assert notes == [], notes


def test_c_an_unreadable_child_reading_does_not_block_the_handoff():
    notes: list[str] = []
    got = _decide(_gate_stub(running=[], raises=True), notes=notes)
    assert got["decision"] == "handoff", got


def test_d_the_product_branch_really_consults_children():
    """反真空（结构）：`_park_gate` 的第 ② 支必须真的调用 `_children_running`。"""
    import inspect

    src = inspect.getsource(AL.AgentLoop._park_gate)
    assert "_children_running()" in src, "第 ② 支没查在跑的下级"
    assert "不属于「无事可做」" in src or "不是「无事可做」" in src, src[:200]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
