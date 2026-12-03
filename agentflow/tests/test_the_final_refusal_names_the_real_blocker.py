# -*- coding: utf-8 -*-
"""收不了工的拒信要按"挡路的是哪一类东西"给动作，而不是一律 ack + retire_child。

## 现场（2026-12-04 真机 `projects/task-hw-loc-1`）

```text
台账 t-000073（顶趟 M）：status=done / outcome=no_result
detail：收工没做成：final_refused；闭环提醒：在跑的子代理 2 个（t-000034、t-000040）…
```

- final 被拒的原因里有两类节点：「在飞」的（retire 写口拒「它还在干活」）与
  「待机 + 挂着 timer」 的（拒「它还会醒过来」）；
- 改前拒信的"下一步"只有 `conductor.ack` 与 `conductor.retire_child` —— 这两条对上面
  两类都不成立，模型照着做也解不开，只会反复交 final，直到 `final_refused`；
- 操作者现场真解开它的动作是 `clock.timer_cancel tm-000349`（停掉待机计时器），
  而这条口一直在工具面上，只是拒信没提。

## 判据

a 待机 + timer ⇒ 拒信点名那些 task_id 与 timer 号，并给出 `clock.timer_cancel`；
b 在飞的子代理 ⇒ 拒信说"等它（时钟）或让它停"，并明说「别」对它调 `retire_child`；
c 程序在跑 ⇒ 拒信给 `program.stop`；
d 三类都没有 ⇒ 回落到既有的 ack + retire_child 那两句（不放宽销号闸）；
e 任何一档都不许丢掉"整棵树都销号…之前不记 final（结构完整性闸）"这句尾巴。
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import agent_loop as AL  # noqa: E402


def _reading(*, kept=(), flying=0, stalled=(), programs_running=()):
    return {
        "auto_retire": {"kept": [dict(x) for x in kept]},
        "states": {"flying": int(flying)},
        "stalled": list(stalled),
        "programs": {"running": [dict(x) for x in programs_running]},
    }


def test_a_a_standby_child_with_a_timer_is_told_to_cancel_that_timer():
    got = AL._retire_refusal_advice(_reading(
        kept=[{"task_id": "t-000306",
               "why": "t-000306现在是待机：tm-000349（timer）：对稿件行做一次只读复审；"
                      "它还会醒过来 —— 要么让那些计时器等的事先发生，要么显式让它停"}],
        flying=0))
    assert "clock.timer_cancel" in got, got
    assert "tm-000349" in got and "t-000306" in got, got
    assert "停止≠销号" in got, got


def test_b_a_flying_child_is_wait_or_stop_not_retire():
    got = AL._retire_refusal_advice(_reading(flying=2, stalled=["t-000034"]))
    assert "在飞" in got, got
    assert "clock.wait_any" in got or "clock.start_timer" in got, got
    assert "program.stop" in got, got
    assert "别对它调" in got and "retire_child" in got, got


def test_c_a_running_program_is_told_to_stop_it():
    got = AL._retire_refusal_advice(_reading(
        programs_running=[{"program": "python.exe", "pid": 1234, "task_id": "t-000009"}]))
    assert "program.stop" in got, got


def test_d_nothing_named_falls_back_to_the_old_two_steps():
    got = AL._retire_refusal_advice(_reading())
    assert "conductor.ack" in got and "conductor.retire_child" in got, got


def test_e_the_structural_gate_sentence_is_always_kept():
    for one in (_reading(), _reading(flying=1),
                _reading(kept=[{"task_id": "t-1", "why": "tm-000001（timer）它还会醒过来"}])):
        got = AL._retire_refusal_advice(one)
        assert "结构完整性闸" in got, got
        assert got.startswith(" ⇒ "), got


if __name__ == "__main__":
    raise SystemExit(__import__("pytest").main([__file__, "-q"]))
