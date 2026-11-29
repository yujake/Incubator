# -*- coding: utf-8 -*-
"""同型写口：每个会写稿的角色，写口都只许动「本实例登记过的稿号」（2026-11-27）。

业主口径（逐字）：
- 「A 侧的写口同型，同理其它 B、E、F、D、V 这类会写稿的角色的写口同型（这些都要做到稿号
  政策和只动自己工作面里的稿，各自可能存在的额外约束保留）」
- 「至少已有 8 成有已有实现，你所有要改的点就是将 fs 工具里加拦截并接到实例注册的稿号列表」
- 纠正：「每个实例记录自己拿的稿号列表」（判据是清单，不是稿头上的字符串）

本文件判的是同一道判据在五个稿族上的行为（清单可读 / 自己的号放行 / 别人的号拒且
点名清单），外加一条反真空。各角色原有的额外约束（F 的渲染链、E 的穷举证据、B 的签…）
不在本文件里判 —— 它们各有一套既有判据。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow.store import Store
from agentflow import manuscriptids as MI
from agentflow.tools import fs_tools as FT
from agentflow.tools.fs_tools import FsContext

#: 五个"一个角色一套稿号"的正文族（e-num 是 E 的草稿面，不在这一档）。
FAMILIES: tuple[str, ...] = ("f-proof", "b-proof", "e-proof", "a-report",
                             "c-analysis", "d-research")


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_has_a_per_instance_number_list(tmp_path, family):
    """清单可读：同一族里两个实例各拿各的号，谁的清单里只有谁的号。"""
    st = _ws(tmp_path)
    one = MI.next_manuscript_id(st.root, family=family, owner="agent-X-X1")
    two = MI.next_manuscript_id(st.root, family=family, owner="agent-X-X2")
    assert one != two, (one, two)
    assert MI.instance_numbers(st.root, owner="agent-X-X1", family=family) == [one]
    assert MI.instance_numbers(st.root, owner="agent-X-X2", family=family) == [two]
    # 别的族里看不到这两个号（族是身份的一半）
    other = "c-analysis" if family != "c-analysis" else "a-report"
    assert MI.instance_numbers(st.root, owner="agent-X-X1", family=other) == []


@pytest.mark.parametrize("family", FAMILIES)
def test_the_write_gate_allows_my_number_and_names_my_list(tmp_path, family):
    """自己的号放行；别人的号受控拒，拒信里点名"本实例登记过的稿号"。"""
    st = _ws(tmp_path)
    mine = MI.next_manuscript_id(st.root, family=family, owner="agent-C-C1")
    theirs = MI.next_manuscript_id(st.root, family=family, owner="agent-C-C2")
    ctx = FsContext(root=st.root, actor="agent-C-C1", store=st)
    my_rel = MI.canonical_rel(mine, family=family)
    their_rel = MI.canonical_rel(theirs, family=family)
    assert FT.manuscript_write_refusal(ctx, my_rel) is None, my_rel
    got = FT.manuscript_write_refusal(ctx, their_rel)
    assert got is not None and got.ok is False
    assert mine in str(got.error), got.error
    assert "不在你的登记清单里" in str(got.error), got.error


def test_a_script_call_without_an_instance_is_not_intercepted(tmp_path):
    """三态：没有实例身份（脚本 / 夹具直调）⇒ 这一道不拦（判不出"是不是你的"）。

    拦下来会让所有直调路径都写不了；这一档由各写口自己的额外约束兜。
    """
    st = _ws(tmp_path)
    num = MI.next_manuscript_id(st.root, family="f-proof", owner="agent-F-F1")
    rel = MI.canonical_rel(num, family="f-proof")
    ctx = FsContext(root=st.root, actor="", store=st)
    assert FT.manuscript_write_refusal(ctx, rel) is None


def test_the_list_reader_is_what_blocks_a_stranger(tmp_path, monkeypatch):
    """反真空：把清单读口打桩成"恒返回全号" ⇒ 陌生实例也能过闸 ⇒ 上面那条当场红。"""
    st = _ws(tmp_path)
    mine = MI.next_manuscript_id(st.root, family="f-proof", owner="agent-C-C1")
    theirs = MI.next_manuscript_id(st.root, family="f-proof", owner="agent-C-C2")
    their_rel = MI.canonical_rel(theirs, family="f-proof")
    ctx = FsContext(root=st.root, actor="agent-C-C1", store=st)
    assert FT.manuscript_write_refusal(ctx, their_rel) is not None

    real = MI.instance_numbers
    monkeypatch.setattr(MI, "instance_numbers",
                        lambda root, owner="", family="": [mine, theirs])
    try:
        assert FT.manuscript_write_refusal(ctx, their_rel) is None
    finally:
        monkeypatch.setattr(MI, "instance_numbers", real)
    assert FT.manuscript_write_refusal(ctx, their_rel) is not None
