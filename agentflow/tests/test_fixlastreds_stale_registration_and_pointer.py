# -*- coding: utf-8 -*-
"""两条「登记 / 指针过期」的收口判据（2026-11-28，fixlastreds）。

## 守的两件事

| # | 判据 | 反真空 / 负控 |
|---|---|---|
| a | `B.run` 的登记面 == 实现面：`_KNOWN_TOOL_ONLY_PARAMS` 里没有它、`_KNOWN_UNMATCHED_ACTIONS` 里有它、`_candidates` 读到 0 个工具、`_KNOWN_ACTION_ONLY_PARAMS` 的集合 == 动作面集合 | a2：把旧登记塞回 `_KNOWN_TOOL_ONLY_PARAMS` ⇒ `stale_missing_in_action_entries()` 当场报 `B.run` |
| b | `B` 空动作派活真能跑一次：`own.run` 被注入，`scoped.call("own.run")` 真的落到 `AgentB.run`，空库回 `no_unprocessed_literature` | c：从 `_KNOWN_UNMATCHED_ACTIONS` 摘掉 `B.run` ⇒ 同一段派活读不到 `own.run`、b 的条件不再成立 |
| d | `tests/test_m_d_vsign_and_retire_policy_are_deduped.py` 里那句点名指向现存的 `agent_prompts.ROLE_BRIEFS`，`measured_dangling_refs` 现算为空，且没有给它加 `DANGLING_ALLOWED` 豁免 | d2：把旧指针（`agent_prompts` 的 `ROLE_POLICY` 那种点法）写进临时文件 ⇒ 扫描器必须读到；同一个名字确认已不在模块上 |

## 为什么是这两条

清扫报告 `temp/sweep/REPORT.md` §3.3 把它们列为「别人的红」：
- `B.run` 在 `capabilities` 侧的 `_KNOWN_TOOL_ONLY_PARAMS` 登记随 B-2（`fix-bef-text`）
  摘掉 `ocr` 组而失去对象 —— 产品没坏，坏的是"登记说的 != 代码做的"；
- `fix-m-dedup` 新判据文件的 docstring 点名 `agent_prompts` 的 `ROLE_POLICY`，而
  `agent_prompts` 上从来没有这个模块级符号（它一直是段名 `ROLE_POLICY`，
  由 `agent_prompts.brief_sections` 渲染、顺序在 `promptkit.SECTION_ORDERS`）。

两条都不是产品缺陷，所以修法只能是"让登记 / 指针指向现算的真身"，不许放宽断言。

## 口径

零模型调用；`B.run` 那条用临时工作区（空库）真跑一次 `AgentB.run`。
`d` 直接复用 `tests/test_deprecated_forms_are_gone.py` 的扫描器本体（同一把尺），
不另抄一份点号正则。
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys
from typing import Any

import pytest

from agentflow import agent_prompts as AP
from agentflow import capabilities as C
from agentflow.agent_b import AgentB
from agentflow.agent_loop import LlmBackend
from agentflow.conductor import LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

PROJ = pathlib.Path(__file__).resolve().parents[1]
POINTER_TEST = PROJ / "tests" / "test_m_d_vsign_and_retire_policy_are_deduped.py"
_DEP_FILE = PROJ / "tests" / "test_deprecated_forms_are_gone.py"


# ---------------------------------------------------------------- 共用夹具

def _b_run_spec() -> Any:
    return next(s for s in C.CAPABILITIES["B"] if s.action == "run")


def _backend_with_b(ws: pathlib.Path, store: Store):
    """与生产同一条缝：内层 `LocalBackend` 拿着 `AgentB` 实例，外层是 `LlmBackend`。"""
    b = AgentB(store, extractor=lambda *a, **k: None,
               extract_text=lambda *a, **k: "")
    inner = LocalBackend({"B": ("object", b)})
    inner.store = store
    base = build_registry(store=store, workspace_root=ws).registry
    backend = LlmBackend(
        inner=inner, loops={}, session_root=ws, store=store, sid="t",
        workspace_root=str(ws), registry=base,
        seam_factory=lambda role: LlmSeam(
            role=role, session_root=ws, gateway=None, price=(0.0, 0.0), sid="t"))
    return backend, base


def _dispatch_reading(ws: pathlib.Path, store: Store) -> dict[str, Any]:
    """跑一次「B 空动作派活」的注入与真调，返回逐格读数。"""
    backend, base = _backend_with_b(ws, store)
    exposed = backend._own_actions_to_expose("B", action="")
    scoped = backend._registry_with_own_action(base, role="B", action="")
    names = list(scoped.names())
    out: dict[str, Any] = {"exposed": list(exposed), "names": names,
                           "ok": False, "data": {}}
    if "own.run" in names:
        res = scoped.call("own.run", {"max_docs": 1}, role="B")
        out.update(ok=bool(res.ok), data=dict(res.data or {}), error=res.error)
    return out


def _load_dep_module():
    """按文件路径加载 `test_deprecated_forms_are_gone`（复用它的扫描器本体）。"""
    name = "_fixlastreds_dep_forms"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _DEP_FILE)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    sys.modules[name] = module
    return module


# ---------------------------------------------------------------- a：登记 == 实现

def test_a_b_run_registration_matches_the_implementation() -> None:
    """`B.run` 的登记面必须与代码里的现状逐格一致（现算，不读快照）。"""
    spec = _b_run_spec()
    props = sorted((spec.params or {}).get("properties") or {})

    # 代码侧：B 的组表没有 ocr ⇒ B.run 一个工具都对不上。
    assert "ocr" not in C._TOOL_GROUPS_BY_ROLE["B"], C._TOOL_GROUPS_BY_ROLE["B"]
    assert C._candidates(spec, C._tool_side_effects()) == [], (
        "`B.run` 又对上了某个工具 ⇒ 它不再属于「没有同名工具」那一档，"
        "登记（`_KNOWN_UNMATCHED_ACTIONS` / `_KNOWN_ACTION_ONLY_PARAMS`）要跟着重判")
    assert ("B", "run") in C.unmapped_actions(), C.unmapped_actions()
    assert "B.run" in C._KNOWN_UNMATCHED_ACTIONS, "空动作派活靠这张表注入 `own.run`"

    # 登记侧 1：反向缺口那一族（工具面有、动作面没有）必须没有它 —— 它今天没有工具面。
    assert ("B", "run") not in C._KNOWN_TOOL_ONLY_PARAMS, (
        "`B.run` 没有工具面了，这一族登记失去对象；留着就是过期登记")

    # 登记侧 2：动作面独有那一族的第二栏（没有工具面）——集合必须等于动作面集合。
    assert ("B", "run") in C._KNOWN_ACTION_ONLY_PARAMS
    registered = sorted(C._KNOWN_ACTION_ONLY_PARAMS[("B", "run")][0])
    assert registered == props, (
        f"`_KNOWN_ACTION_ONLY_PARAMS[('B','run')]` 登记 {registered}，动作面声明 {props}")

    # 两条"过期检测"与两条"未登记检测"都必须是零 —— 这就是登记 == 实现的现算读数。
    assert C.stale_missing_in_action_entries() == []
    assert C.stale_action_only_entries() == []
    assert C.unregistered_missing_in_actions() == []
    assert C.unregistered_missing_in_tools() == []
    assert ("B", "run") not in C.param_missing_in_actions()
    assert ("B", "run") not in C.param_missing_in_tools()


def test_a2_the_stale_detector_still_catches_the_old_registration(monkeypatch) -> None:
    """反真空：把 2026-11-28 之前那条登记塞回去 ⇒ 过期检测必须当场报 `B.run`。"""
    old = {("B", "run"): (
        frozenset({"backend", "dpi", "languages", "lit_id", "max_pages", "pages", "path"}),
        "负控：这就是 B-2 之前那条登记",
    )}
    monkeypatch.setattr(C, "_KNOWN_TOOL_ONLY_PARAMS", {**C._KNOWN_TOOL_ONLY_PARAMS, **old})
    stale = C.stale_missing_in_action_entries()
    assert any("B.run" in s for s in stale), stale


# ---------------------------------------------------------------- b / c：真跑 + 反真空

def test_b_b_empty_action_dispatch_really_runs(tmp_path: pathlib.Path) -> None:
    """`B` 空动作派活：`own.run` 被注入，并且真的落到 `AgentB.run`（空库）。"""
    st = Store(tmp_path)
    reading = _dispatch_reading(tmp_path, st)

    assert "run" in reading["exposed"], (
        f"空动作派活没有注入 B.run —— 手册说得到、工具面调不到：{reading['exposed']}")
    assert "own.run" in reading["names"], reading["names"]
    assert reading["ok"], reading.get("error")
    assert reading["data"].get("skipped_reason") == "no_unprocessed_literature", (
        reading["data"])


def test_c_c_without_the_injection_b_is_red(monkeypatch, tmp_path: pathlib.Path) -> None:
    """反真空：从 `_KNOWN_UNMATCHED_ACTIONS` 摘掉 `B.run` ⇒ 同一段派活读不到 `own.run`。"""
    without = frozenset(n for n in C._KNOWN_UNMATCHED_ACTIONS if n != "B.run")
    assert "B.run" not in without, "夹具前提：摘掉的是 `B.run`"
    monkeypatch.setattr(C, "_KNOWN_UNMATCHED_ACTIONS", without)

    st = Store(tmp_path)
    reading = _dispatch_reading(tmp_path, st)
    assert "run" not in reading["exposed"], reading["exposed"]
    assert "own.run" not in reading["names"], reading["names"]
    assert reading["ok"] is False, "注入摘掉之后居然还能调 `own.run`"


# ---------------------------------------------------------------- d：点名指向现存符号

def test_d_the_stale_pointer_points_at_a_live_symbol_now() -> None:
    """`fix-m-dedup` 判据文件里那句点名：旧符号已不在，新指向的符号现算存在。"""
    text = POINTER_TEST.read_text(encoding="utf-8")
    assert "agent_prompts.ROLE_POLICY" not in text, (
        "旧指针还在；`agent_prompts.ROLE_POLICY` 从来不是模块级符号（它是段名）")
    assert not hasattr(AP, "ROLE_POLICY"), (
        "`agent_prompts` 上真有 ROLE_POLICY 了 ⇒ 这条判据要按现状重判，别照抄旧结论")
    assert "agent_prompts.ROLE_BRIEFS" in text, "点名没有换成现存符号"
    assert hasattr(AP, "ROLE_BRIEFS"), "`agent_prompts.ROLE_BRIEFS` 不在模块上 ⇒ 指针又悬空了"

    dep = _load_dep_module()
    measured = dep.measured_dangling_refs([POINTER_TEST])
    assert measured == {}, f"扫描器仍读到悬空引用：{measured}"

    rel = str(POINTER_TEST.relative_to(PROJ)).replace("\\", "/")
    assert rel not in dep.DANGLING_ALLOWED, (
        "不许用 `DANGLING_ALLOWED` 把这一条豁免掉 —— 那是放宽断言，不是修指针")
    # 断言强度未降：本笔只改 docstring。改前（2026-11-28 20:3x）读数 =
    # 30 个 `assert ` 行 / 11 个 `test_` 函数；这里钉下限，删断言就红。
    lines = text.splitlines()
    assert sum(1 for ln in lines if ln.lstrip().startswith("assert ")) >= 30, (
        "assert 行数比改前少 ⇒ 有人删了断言")
    assert sum(1 for ln in lines if ln.lstrip().startswith("def test_")) >= 11, (
        "test_ 函数比改前少 ⇒ 有人删了用例")


def test_d2_the_scan_still_catches_the_old_pointer(tmp_path: pathlib.Path) -> None:
    """反真空：旧指针写进一个临时文件 ⇒ 扫描器必须读到（修的是点名，不是把尺子改宽）。"""
    bad = tmp_path / "bad.py"
    bad.write_text(
        '"""复用 `agent_prompts.ROLE_POLICY` 那一段。"""\nX = 1\n', encoding="utf-8")
    dep = _load_dep_module()
    measured = dep.measured_dangling_refs([bad])
    hits = [h for hs in measured.values() for h in hs]
    assert any("agent_prompts.ROLE_POLICY" in h for h in hits), measured
