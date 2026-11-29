# -*- coding: utf-8 -*-
"""秘书判"该不该派 / 派给谁"只能用「工具真名」，不许把实例名当工具名（2026-11-28 真机）。

## 现场（唯一证据面 `projects/ode-cdc`，复算 `temp/fixretire/r1_recompute.py`）

`decision = 建议不派` 42 条，逐字理由都是
「'V4' 不是注册表里的真名」（`out/secretary/*.jsonl`）。而那 27 条能抽出名字的里
「24 条在会话里照样起来了」（同秒 `agent_run_start` 的 `instance` 就是那个名字）；
另外 15 条连名字都抽不出来。

根因：`secretary_outbound.optimize_outbound` 取
`tool = washed.get("name") or washed.get("tool")` —— 而 `name` 在 `summon` / `handoff` /
`message` 里是「实例名 / 复用名」（`V4` / `v-sign-000034` / `B2` …），被当成工具名送进
`prescreen` ⇒ 必然报"不是真名" ⇒ 叫模型判 ⇒ 判"建议不派"。

## 这一份钉住的 4 条

| 判据 | 守的是 |
|---|---|
| e | 实例名 / 复用名里带真工具名 ⇒ 「解析」出来、照常判断（不报警） |
| f | 抽不出工具名 ⇒ 如实报"抽不出"，「不判」"建议不派"，也不叫模型判那一问 |
| g | 抽出来的真工具名不在注册表 ⇒ 仍然报警并说清（候选并列），该判"不派"就判 |
| h | 反真空：把"只认真工具名"改回"认实例名" ⇒ e / f 必红 |

判据读「读数原文」（`tool_name` 那一格 / alarm 原文 / 台账 reason）的关键短语。
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

from agentflow import secretary_outbound as SO
from agentflow.secretary import Secretary
from agentflow.store import Store


class _Registry:
    """一份最小注册表：只给 `_tool_names()` 需要的 `names()`。"""

    def __init__(self, names: list[str]) -> None:
        self._names = list(names)

    def names(self) -> list[str]:
        return list(self._names)


class _StubSeam:
    """替身缝：不联网、不花钱；记下被问了几次、每次问的是什么。"""

    class _Call:
        def __init__(self, ok: bool = True, problem: str = "", detail: str = "") -> None:
            self.ok = ok
            self.problem = problem
            self.detail = detail

    def __init__(self, reply: dict[str, Any] | None = None) -> None:
        self.reply = dict(reply or {"decision": "建议不派", "reason": "判据夹具",
                                    "basis": ["判据夹具"]})
        self.calls: list[str] = []

    def ask_json(self, prompt, **kw):
        self.calls.append(str(kw.get("note") or ""))
        return dict(self.reply), self._Call()


def _secretary(tmp_path: pathlib.Path, *,
               reply: dict[str, Any] | None = None
               ) -> tuple[Secretary, _StubSeam, pathlib.Path]:
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    seam = _StubSeam(reply)
    sec = Secretary("M", root=root, store=store,
                    registry=_Registry(["fs.read", "fs.edit", "table.list",
                                        "verify.verify_proof"]),
                    seam=seam, enable_model=True)
    return sec, seam, root


def _summon(sec: Secretary, root: pathlib.Path, name: str, **extra: Any) -> dict[str, Any]:
    payload = {"role": "V", "action": "", "name": name,
               "task": "判据夹具：审一份稿", "params": {}}
    payload.update(extra)
    return sec.optimize_outbound("summon", payload, base=str(root))


# ====================================================================== e) 解析真名
def _e_problems(sec: Secretary, seam: _StubSeam, root: pathlib.Path) -> list[str]:
    """(e) 的判据本体：实例名里带真工具名 ⇒ 解析出来、照常判断（不报警、不判不派）。"""
    problems: list[str] = []
    got = _summon(sec, root, "fs.read#2")
    tn = dict(got.get("tool_name") or {})
    if tn.get("state") != "resolved":
        problems.append(f"实例名里的真工具名该被解析出来（state=resolved），实际 {tn!r}")
    if str(tn.get("name") or "") != "fs.read":
        problems.append(f"解析出来的工具名该是 fs.read，实际 {tn.get('name')!r}")
    alarms = [str(a) for a in (got.get("alarms") or [])]
    if [a for a in alarms if "不是注册表里的真名" in a]:
        problems.append(f"真工具名不该报「不是真名」：{alarms}")
    if seam.calls:
        problems.append(f"真名对得上 ⇒ 不该叫模型判那一问：{seam.calls}")
    decision = str((got.get("judge") or {}).get("decision") or "已优化")
    if decision == "建议不派":
        problems.append("真工具名对得上却判了「建议不派」")
    return problems


def test_e_an_instance_name_with_a_real_tool_name_is_resolved(
        tmp_path: pathlib.Path) -> None:
    """e) 实例名当输入 ⇒ 解析出真工具名并照常判断（不许判"真名错"）。"""
    sec, seam, root = _secretary(tmp_path)
    problems = _e_problems(sec, seam, root)
    assert problems == [], problems


# ====================================================================== f) 抽不出
def _f_problems(sec: Secretary, seam: _StubSeam, root: pathlib.Path) -> list[str]:
    """(f) 的判据本体：抽不出工具名 ⇒ 报"抽不出"，不判"不派"，也不叫模型判。"""
    problems: list[str] = []
    got = _summon(sec, root, "V4")
    tn = dict(got.get("tool_name") or {})
    if tn.get("state") != "missing":
        problems.append(f"纯实例名该判「抽不出工具名」（missing），实际 {tn!r}")
    if "抽不出" not in str(tn.get("why") or ""):
        problems.append(f"读数原文没说「抽不出」：{tn.get('why')!r}")
    alarms = [str(a) for a in (got.get("alarms") or [])]
    if alarms:
        problems.append(f"抽不出工具名不该产出 alarm（尤其不是「不是真名」）：{alarms}")
    if seam.calls:
        problems.append(f"抽不出工具名 ⇒ 不该叫模型判那一问：{seam.calls}")
    judge = dict(got.get("judge") or {})
    if str(judge.get("decision") or "") == "建议不派":
        problems.append(f"抽不出工具名被当成了「建议不派」：{judge!r}")
    judge_tn = dict(judge.get("tool_name") or {})
    if judge_tn.get("state") != "missing":
        problems.append(f"台账那一格也要留「抽不出」的读数：{judge!r}")
    return problems


def test_f_an_unresolvable_name_is_reported_and_not_judged_as_not_dispatch(
        tmp_path: pathlib.Path) -> None:
    """f) 抽不出名字 ⇒ 报"抽不出"而不判"不派"（真机 15 条抽不出名字的形态）。"""
    sec, seam, root = _secretary(tmp_path)
    problems = _f_problems(sec, seam, root)
    assert problems == [], problems


# ====================================================================== g) 真名不在注册表
def _g_problems(sec: Secretary, seam: _StubSeam, root: pathlib.Path) -> list[str]:
    """(g) 的判据本体：真名形态、但注册表里没有 ⇒ 仍报警、判"不派"并说清。"""
    problems: list[str] = []
    got = _summon(sec, root, "fs.raed")
    tn = dict(got.get("tool_name") or {})
    if tn.get("state") != "resolved" or str(tn.get("name") or "") != "fs.raed":
        problems.append(f"`组.动作` 形态的名字该被解析成工具名：{tn!r}")
    alarms = [str(a) for a in (got.get("alarms") or [])]
    if not [a for a in alarms if "不是注册表里的真名" in a]:
        problems.append(f"不在注册表里的真名必须报警：{alarms}")
    if not seam.calls:
        problems.append("该叫模型判的那一问没叫（这条是真缺陷，修复不许放过它）")
    decision = str((got.get("judge") or {}).get("decision") or "")
    if decision != "建议不派":
        problems.append(f"模型判「建议不派」时必须落成它，实际 {decision!r}")
    ledger = [r for r in sec.decisions() if str(r.get("decision") or "") == "建议不派"]
    text = "；".join([str(r.get("reason") or "") for r in ledger])
    for needle in ("fs.raed", "fs.read"):
        if needle not in text:
            problems.append(f"台账那一句没说清（缺 {needle!r}）：{text}")
    return problems


def test_g_a_real_tool_name_missing_from_the_registry_is_still_refused(
        tmp_path: pathlib.Path) -> None:
    """g) 真工具不在注册表 ⇒ 判"不派"并说清（报错名 + 并列候选）。"""
    sec, seam, root = _secretary(tmp_path)
    problems = _g_problems(sec, seam, root)
    assert problems == [], problems


# ====================================================================== h) 反真空
def test_h_going_back_to_instance_names_makes_e_and_f_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """h) 反真空：把"只认真工具名"改回"认实例名"⇒ e / f 必红。

    打桩点是 `secretary_outbound.tool_name_of`：换成改前那一行
    `name or tool` 的口径（任何名字都当工具名）。这不是换夹具 —— 是换判据本身，
    所以 e（真名被解析）与 f（抽不出 ⇒ 不判）都必须当场报出问题。
    """
    assert callable(SO.tool_name_of)
    real = SO.tool_name_of

    # 先证明真判据上 e / f 是安静的（否则下面的"必红"证明的是夹具坏了）
    e_sec, e_seam, e_root = _secretary(tmp_path / "e")
    f_sec, f_seam, f_root = _secretary(tmp_path / "f")
    assert _e_problems(e_sec, e_seam, e_root) == [], _e_problems(e_sec, e_seam, e_root)
    assert _f_problems(f_sec, f_seam, f_root) == [], _f_problems(f_sec, f_seam, f_root)

    def old_reading(shape: str, payload: Any) -> dict[str, Any]:
        got = dict(payload or {})
        name = str(got.get("name") or got.get("tool") or "")
        return {"state": "named" if name else "absent", "name": name,
                "source": "payload.name", "where": "旧口径：name 当工具名", "why": ""}

    monkeypatch.setattr(SO, "tool_name_of", old_reading)
    e2_sec, e2_seam, e2_root = _secretary(tmp_path / "e2")
    f2_sec, f2_seam, f2_root = _secretary(tmp_path / "f2")
    assert _e_problems(e2_sec, e2_seam, e2_root), \
        "改回旧口径（认实例名），e 却一声不吭（说明它没在看工具真名）"
    assert _f_problems(f2_sec, f2_seam, f2_root), \
        "改回旧口径（认实例名），f 却一声不吭（说明它没在分「抽不出」与「不派」）"
    assert real is not None
