# -*- coding: utf-8 -*-
"""V.read_proof：命题号 ≠ 稿号时按 `statements.manuscript_id` 找手稿。

两号段分离（2026-11-10）之后，`statements.manuscript_id` 是命题号 → 稿号的唯一
映射；`read_proof(statement_id)` 不能把命题号当稿号拼 `manuscripts/F/f-proof-<号>.md`。
这里钉三件事：

- a) 稿号与命题号不同 ⇒ 按映射找到 f-proof / b-proof 那份稿（正控；改前恒 source=none）；
- b) 同号旧口径仍作兜底（老盘行上没有 manuscript_id / 没有 store）；
- c) 映射没查成 / 读不出稿号 ⇒ 原因进 `problems`（不静默，三态纪律）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import depsection as DS
from agentflow.agent_v import AgentV
from agentflow.store import Store

from conftest import seed_statement_row


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _manuscript(root: pathlib.Path, rel: str, proof: str) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# 证明手稿\n\n## 命题\n\nX 成立。\n\n"
        f"## 证明\n\n{proof}\n\n" + DS.render_dependency_section([]),
        encoding="utf-8")
    return rel


@pytest.mark.parametrize("rel", [
    "manuscripts/F/f-proof-000001.md",
    "manuscripts/B/b-proof-000001.md",
])
def test_read_proof_finds_the_manuscript_by_the_rows_manuscript_id(
        tmp_path: pathlib.Path, rel: str) -> None:
    """命题号 000042 的稿号是 000001：读 000042 必须读到 000001 那份稿。"""
    st = _ws(tmp_path)
    seed_statement_row(
        st, stmt_id="000042", manuscript_id="000001",
        statement_full="设 X 成立；则 X 成立。", proof_text="1. 台账里的旧证明。")
    proof = f"1. 这一份是 {rel} 的正文。\n2. 于是结论成立。"
    _manuscript(pathlib.Path(st.root), rel, proof)
    v = AgentV(st, workspace_root=st.root)
    got = v.read_proof("000042")
    assert got["source"] == "manuscript", got
    assert got["proof_text"].strip() == proof, got
    assert got["checked"] is True, got


def test_old_same_number_path_is_still_a_fallback(tmp_path: pathlib.Path) -> None:
    """老盘行上没有 manuscript_id ⇒ 仍按同号旧口径找，并且把「读不出稿号」说在 problems 里。"""
    st = _ws(tmp_path)
    seed_statement_row(
        st, stmt_id="000043", statement_full="老盘命题。",
        proof_text="1. 台账里的旧证明。")
    proof = "1. 同号旧稿的正文。\n2. 结论成立。"
    _manuscript(pathlib.Path(st.root), "manuscripts/F/f-proof-000043.md", proof)
    v = AgentV(st, workspace_root=st.root)
    got = v.read_proof("000043")
    assert got["source"] == "manuscript", got
    assert got["proof_text"].strip() == proof, got
    assert any("读不出这一条的稿号" in str(x) for x in got["problems"]), got["problems"]


def test_mapping_unchecked_is_reported_not_silent(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """映射没查成 ⇒ 仍可用同号旧口径，但原因必须进 problems（反真空：删掉这格就看不到）。"""
    st = _ws(tmp_path)
    seed_statement_row(st, stmt_id="000044", statement_full="命题。", proof_text="旧证。")
    proof = "1. 同号旧稿的正文。\n2. 结论成立。"
    _manuscript(pathlib.Path(st.root), "manuscripts/F/f-proof-000044.md", proof)

    monkeypatch.setattr(
        AgentV, "_statement_manuscript_reading",
        lambda self, sid: {"checked": False, "statement_id": sid, "found": None,
                           "manuscript_id": "", "problem": "台账这一次读不出来"})
    got = AgentV(st, workspace_root=st.root).read_proof("000044")
    assert got["source"] == "manuscript", got
    assert any("台账这一次读不出来" in str(x) for x in got["problems"]), got["problems"]


def test_read_proof_consumes_the_mapping_reading(tmp_path: pathlib.Path) -> None:
    """反真空：映射读口被消费（改回按命题号拼名，这一条会红）。"""
    st = _ws(tmp_path)
    seed_statement_row(
        st, stmt_id="000045", manuscript_id="000777",
        statement_full="命题。", proof_text="旧证。")
    proof = "1. 只存在于 000777 这份稿里的正文。\n2. 结论成立。"
    _manuscript(pathlib.Path(st.root), "manuscripts/F/f-proof-000777.md", proof)
    # 同号 000045 的旧稿也放一份：如果按旧口径拼名，就会读错成这一份。
    _manuscript(pathlib.Path(st.root), "manuscripts/F/f-proof-000045.md",
                "1. 不该被读到的同号旧稿。\n2. 结论成立。")
    got = AgentV(st, workspace_root=st.root).read_proof("000045")
    assert got["source"] == "manuscript", got
    assert "只存在于 000777" in got["proof_text"], got
    assert "不该被读到" not in got["proof_text"], got
