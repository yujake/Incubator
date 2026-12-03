# -*- coding: utf-8 -*-
"""V 拿正文审出来的签，载体由框架现算（`signed_unregistered` / 零收录的根因）。

## 现场（2026-12-03 真机 `paper-rewrite-4`）

B 报「已签未收录 9 条、零收录」，收工门 `v_sign_obligations` 因此恒开着、`final` 被拒到
`final_refused`。B 的原文：`own.register_statement` 被受控拒
`proof_text_needs_a_manuscript_sign` —— 因为 V 那一签是「拿正文审的」（行上没有
`manuscript`），而登记闸只认"有手稿载体的签"。

## 口径（业主 2026-12-02「能现算就系统维护 + 告知」）

"这一份正文是哪份手稿的"是能现算的事实：拿 `## 证明` 那一节的正文 sha 去
`manuscripts/` 里对一遍。唯一命中 ⇒ 补上载体；多份命中 ⇒ 用稿头命题号消歧；
仍然消不了 ⇒ 不猜（三态，`state` 说清是哪一档）。

判据：

a 唯一命中 ⇒ `state="found"` 且给出那份稿的完整相对路径；
b 多份命中、其中一份稿头命题号等于这一条 ⇒ 取它（`state="found"`，`why` 说明按号消歧）；
c 多份命中且消不了 ⇒ `state="ambiguous"`，不给路径（不许猜一份）；
d 一份都不命中 ⇒ `state="none"`；
e 稿目录读不成 ⇒ `state="unreadable"`（没查成，不是"没有稿"）；
f 接进写侧：`record_verification` 不传 `manuscript` 时，行上补出载体并留 `manuscript_derived=true`；
g 反真空：把推导摘掉 ⇒ f 红。
"""

from __future__ import annotations

import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import proofregistry as PR  # noqa: E402
from agentflow import signcarrier as SC  # noqa: E402
from agentflow import store as ST  # noqa: E402
from agentflow import v_ledger_write as VLW  # noqa: E402

_BODY = "设 $f$ 满足条件（H），则结论成立。\\begin{aligned} a &= b \\end{aligned}"


def _manuscript(root: pathlib.Path, rel: str, *, stmt: str = "", body: str = _BODY) -> pathlib.Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        f"# 手稿\n\n- 命题号：{stmt}\n\n## 命题\n\n某命题\n\n## 证明\n\n{body}\n\n## 依赖\n\n",
        encoding="utf-8")
    return p


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    (tmp_path / "ws" / "data").mkdir(parents=True)
    (tmp_path / "ws" / "manuscripts").mkdir(parents=True)
    return tmp_path / "ws"


def test_a_a_unique_match_is_found(tmp_path):
    root = _ws(tmp_path)
    _manuscript(root, "manuscripts/F/f-proof-000001.md")
    got = SC.derive_manuscript_carrier(root, statement_id="000001", proof_text=_BODY)
    assert got["state"] == "found", got
    assert got["manuscript"] == "manuscripts/F/f-proof-000001.md", got


def test_b_a_second_match_is_disambiguated_by_the_header_statement_id(tmp_path):
    root = _ws(tmp_path)
    _manuscript(root, "manuscripts/F/f-proof-000001.md", stmt="000999")
    _manuscript(root, "manuscripts/B/b-proof-000002.md", stmt="000001")
    got = SC.derive_manuscript_carrier(root, statement_id="000001", proof_text=_BODY)
    assert got["state"] == "found", got
    assert got["manuscript"] == "manuscripts/B/b-proof-000002.md", got
    assert "命题号" in got["why"] or "按号" in got["why"], got


def test_c_an_ambiguous_match_is_not_guessed(tmp_path):
    root = _ws(tmp_path)
    _manuscript(root, "manuscripts/F/f-proof-000001.md", stmt="000998")
    _manuscript(root, "manuscripts/B/b-proof-000002.md", stmt="000999")
    got = SC.derive_manuscript_carrier(root, statement_id="000001", proof_text=_BODY)
    assert got["state"] == "ambiguous", got
    assert got["manuscript"] == "", got
    assert "manuscripts/F/f-proof-000001.md" in got["why"], got


def test_d_no_match_is_none(tmp_path):
    root = _ws(tmp_path)
    _manuscript(root, "manuscripts/F/f-proof-000001.md", body="完全不同的正文")
    got = SC.derive_manuscript_carrier(root, statement_id="000001", proof_text=_BODY)
    assert got["state"] == "none", got
    assert got["manuscript"] == ""


def test_e_an_unreadable_tree_is_not_none(tmp_path):
    root = _ws(tmp_path)
    got = SC.derive_manuscript_carrier(root / "nope", statement_id="000001", proof_text=_BODY)
    assert got["state"] == "unreadable", got


def test_f_the_ledger_row_gets_the_derived_carrier(tmp_path):
    root = _ws(tmp_path)
    st = ST.Store(root)
    st.init()
    _manuscript(root, "manuscripts/F/f-proof-000001.md")
    row = VLW.record_verification(
        root, statement_id="000001", proof_text=_BODY,
        verdict={"verdict": "成立", "why": "夹具"}, verifier="V", store=None)
    assert row.get("manuscript") == "manuscripts/F/f-proof-000001.md", row
    assert row.get("manuscript_derived") is True, row


def test_g_without_the_derivation_the_row_has_no_carrier(tmp_path, monkeypatch):
    root = _ws(tmp_path)
    st = ST.Store(root)
    st.init()
    _manuscript(root, "manuscripts/F/f-proof-000001.md")
    monkeypatch.setattr(SC, "derive_manuscript_carrier",
                        lambda *a, **k: {"state": "none", "manuscript": "", "why": "反真空"})
    row = VLW.record_verification(
        root, statement_id="000001", proof_text=_BODY,
        verdict={"verdict": "成立", "why": "夹具"}, verifier="V", store=None)
    assert not row.get("manuscript"), row


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
