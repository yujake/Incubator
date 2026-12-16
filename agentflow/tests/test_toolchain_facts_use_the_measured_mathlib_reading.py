# -*- coding: utf-8 -*-
"""开关开着时 TOOLCHAIN_FACTS / TOOLCHAIN_FORMAL 的 Mathlib 一格要用自检第 ⑤ 步的实测读数。

## 现场（2026-12-16 projects/my-research-6，stmt:000165 的出现化）

`TC.mathlib_state()` 不带 `reading` 时只读盘面（纯读、不起进程）⇒ 它回 `unknown`
（"第⑤步没给出结论"）。L 的提示词按这行读数办事：「Mathlib：没查成 …… ⇒ 按不 import
任何库的自足文件写」，于是它放弃了本机可用的 Mathlib（`doctor` 实测 usable、import 图论
13.8s 过），写了 10,892 字节自足文件。可同一进程里 L 的 `check_formal` / `formalize` 自己
会跑那五步自检、拿到 `usable` —— 两处读数打架，模型信了提示词那一行。

## 判据

- 正控：开关开着时 `_toolchain_readings` 把 `lean_selfcheck_reading()["mathlib"]` 交给
  `TC.mathlib_state(reading=…)`，`Mathlib：` 那一行出 `usable` 档的话；
- 反真空：开关关着时不跑自检、`mathlib_state` 不带 `reading`（背景读数仍是盘面投影）；
- 负控：把 `reading=` 那一步摘掉（替身 `mathlib_state` 只认无参调用）⇒ 文本会回到"没查成"。
"""

from __future__ import annotations

import pytest

from agentflow import agent_prompts as AP
from agentflow import leantoolchain as LT
from agentflow import settings as SET
from agentflow import toolchain as TC

_ML_USABLE = {"state": "usable", "checked": True, "root": "R",
              "version": "leanprover/lean4:v4.7.0", "reason": "实测可用"}


def test_lean_on_facts_call_mathlib_state_with_the_measured_reading(monkeypatch) -> None:
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")
    calls = {"selfcheck": 0, "mathlib": []}

    def _selfcheck(**kw):
        calls["selfcheck"] += 1
        return {"state": "usable", "mathlib": dict(_ML_USABLE)}

    def _mathlib_state(*args, **kw):
        calls["mathlib"].append(dict(kw))
        if "reading" in kw and kw["reading"]:
            return dict(_ML_USABLE)
        return {"checked": True, "state": "unknown", "root": "",
                "reason": "没查成（盘面投影）"}

    monkeypatch.setattr(LT, "lean_selfcheck_reading", _selfcheck)
    monkeypatch.setattr(TC, "probe_checkers",
                        lambda **kw: {"checked": True, "available": [{"name": "lean", "version": "4.7.0"}],
                                      "available_names": ["lean"], "probe_errors": [],
                                      "reason": "探测到 1 个", "looked_in": [], "sources": {}})
    monkeypatch.setattr(TC, "mathlib_state", _mathlib_state)
    AP.reset_toolchain_readings()
    facts = AP.toolchain_facts_text()
    assert calls["selfcheck"] >= 1, "开关开着时没取实测读数（仍只用盘面投影）"
    assert any(c.get("reading") for c in calls["mathlib"]), calls["mathlib"]
    line = [ln for ln in facts.splitlines() if ln.startswith("- Mathlib：")]
    assert line and "可用" in line[0], line


def test_lean_off_does_not_run_the_selfcheck(monkeypatch) -> None:
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "0")
    calls = {"selfcheck": 0, "mathlib": 0}

    def _selfcheck(**kw):
        calls["selfcheck"] += 1
        raise AssertionError("开关关着还跑自检 —— 首屏/读数的成本纪律被破坏")

    def _mathlib_state(*args, **kw):
        calls["mathlib"] += 1
        assert "reading" not in kw, kw
        return {"checked": True, "state": "unknown", "root": "", "reason": "没查成"}

    monkeypatch.setattr(LT, "lean_selfcheck_reading", _selfcheck)
    monkeypatch.setattr(TC, "probe_checkers",
                        lambda **kw: {"checked": True, "available": [], "available_names": [],
                                      "probe_errors": [], "reason": "没探测", "looked_in": [],
                                      "sources": {}})
    monkeypatch.setattr(TC, "mathlib_state", _mathlib_state)
    AP.reset_toolchain_readings()
    facts = AP.toolchain_facts_text()
    assert calls["selfcheck"] == 0
    assert "已关闭" in facts and calls["mathlib"] >= 1
    # R9 出：把 Lean 档与提示词层的读数显式放回套件基线（monkeypatch 的 undo 在夹具之后才跑）
    from conftest import restore_lean_baseline
    restore_lean_baseline(monkeypatch)
