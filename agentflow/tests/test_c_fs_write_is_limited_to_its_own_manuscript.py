# -*- coding: utf-8 -*-
"""C 的 fs 写口：只写「自己登记过的稿号对应的稿」（MSOWN-2，2026-11-27）。

业主口径（逐字）：「给 C 配 fs 写工具，但是写的对象必须是实例自己注册的稿号对应的稿，
其余拒，拒信需明确」。

判据只覆盖结构性三样（路径形状 / 登记关系 / 产出者），外加反真空；
"写得好不好"不在这里判。
"""
from __future__ import annotations

import pathlib

from agentflow.store import Store
from agentflow.agent_c._support import AnalysisReport
from agentflow.tools import build_for_role
from agentflow.tools import fs_tools as FT


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _registry(st: Store, actor: str):
    return build_for_role("C", store=st, workspace_root=st.root, actor=actor).registry


def test_c_can_write_the_manuscript_it_registered(tmp_path):
    """正控：C 读一次自己登记过的那份稿，再整份写回去 —— 允许。"""
    st = _ws(tmp_path)
    info = AnalysisReport(kind="proof_chain", summary="一次分析", markdown="# 路径\n- 000024",
                          payload={}).persist(st, actor="agent-C-C1")
    rel = info["markdown_path"]
    reg = _registry(st, "agent-C-C1")
    reg.call("fs.read", {"path": rel}, role="C")
    got = reg.call("fs.write", {"path": rel, "content": "# 改后的正文\n", "overwrite": True}, role="C")
    assert got.ok is True, got.error
    assert (st.root / rel).read_text(encoding="utf-8").startswith("# 改后的正文")


def test_c_cannot_write_a_path_outside_its_own_family(tmp_path):
    """负控：路径不是 `manuscripts/C/c-analysis-<号>.md` ⇒ 受控拒，拒信点名族与档。"""
    st = _ws(tmp_path)
    reg = _registry(st, "agent-C-C1")
    got = reg.call("fs.write", {"path": "work/C/notes.md", "content": "x"}, role="C")
    assert got.ok is False
    assert "只能写自己的分析稿" in str(got.error), got.error
    assert (got.meta or {}).get("kind") in (FT.C_OWN_MANUSCRIPT_KIND, "reserved_framework_artifact"), got.meta


def test_c_cannot_write_a_number_it_never_registered(tmp_path):
    """负控：号形对、但那个号没有登记行 ⇒ 受控拒，拒信点名那个号。"""
    st = _ws(tmp_path)
    reg = _registry(st, "agent-C-C1")
    got = reg.call("fs.write",
                   {"path": "manuscripts/C/c-analysis-000099.md", "content": "x"}, role="C")
    assert got.ok is False
    assert "000099" in str(got.error) and "不在你的登记清单里" in str(got.error), got.error


def test_c_cannot_write_another_instances_manuscript(tmp_path):
    """负控：同一份稿，另一个 C 实例来写 ⇒ 受控拒（归属按实例判）。"""
    st = _ws(tmp_path)
    info = AnalysisReport(kind="proof_chain", summary="一次分析", markdown="# 路径",
                          payload={}).persist(st, actor="agent-C-C1")
    rel = info["markdown_path"]
    other = _registry(st, "agent-C-C2")
    other.call("fs.read", {"path": rel}, role="C")
    got = other.call("fs.write", {"path": rel, "content": "抢写", "overwrite": True}, role="C")
    assert got.ok is False
    assert "不在你的登记清单里" in str(got.error), got.error
    assert "000000" in str(got.error), got.error


def test_the_gate_is_what_blocks_a_stranger(tmp_path, monkeypatch):
    """反真空：把闸打成"一律放行" ⇒ 陌生实例也能写 ⇒ 上面那条当场红。

    打桩之后必须真的写成功 —— 否则"绿"不是这条判据给的。
    """
    st = _ws(tmp_path)
    info = AnalysisReport(kind="proof_chain", summary="一次分析", markdown="# 路径",
                          payload={}).persist(st, actor="agent-C-C1")
    rel = info["markdown_path"]
    monkeypatch.setattr(FT, "manuscript_write_refusal", lambda ctx, p: None)
    monkeypatch.setattr(FT, "c_manuscript_refusal", lambda ctx, p: None)
    other = _registry(st, "agent-C-C2")
    other.call("fs.read", {"path": rel}, role="C")
    got = other.call("fs.write", {"path": rel, "content": "抢写成功了", "overwrite": True}, role="C")
    assert got.ok is True, got.error
    assert "抢写成功了" in (st.root / rel).read_text(encoding="utf-8")


def test_a_manuscript_without_a_registration_row_is_not_writable(tmp_path):
    """三态：盘上有稿、台账没有对应的行 ⇒ 不是"没查成"，是"登记关系不成立" ⇒ 拒。"""
    st = _ws(tmp_path)
    rel = "manuscripts/C/c-analysis-000007.md"
    target = st.root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n- 产出者：agent-C-C1\n\n正文\n", encoding="utf-8")
    reg = _registry(st, "agent-C-C1")
    reg.call("fs.read", {"path": rel}, role="C")
    got = reg.call("fs.write", {"path": rel, "content": "改", "overwrite": True}, role="C")
    assert got.ok is False
    assert "不在你的登记清单里" in str(got.error), got.error
