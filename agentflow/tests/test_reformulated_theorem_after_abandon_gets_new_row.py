# -*- coding: utf-8 -*-
"""改述版碰上 abandoned 旧行 ⇒ 另立一行，而不是 same_statement_unjudged 拒死。

2026-12-17 my-research-7：旧主定理 stmt:000368 被明确放弃（abandoned, math_error）后，
F 的改述版正确稿（(ii) 补 𝒢(n,k)≠∅ 前提）已获 V 3/3 成立签；B 两次被拒：
- 带 proof_manuscript → `manuscript_owner_mismatch`（因为 register 层先把 old 行当 redelivery）；
- 不带 → 秘书判 same 点名 000368，而 000368 已 abandoned 不可并 ⇒ `same_statement_unjudged`。
业主口径：改述后的命题是另一条命题，旧行先 refuted / abandoned、另立一行。
本判据钉 `secretary_merge.reformulated_after_abandoned` 与 `_proposition_owner` 的新口径：
旧行 abandoned + 本句与旧行不同 ⇒ 返回 None（照常新建）、记 `reformulated_from`，不 fail-closed；
旧行 active 仍并（原行为），旧行 abandoned 但本句逐字相同仍按旧口径（不可并 ⇒ fail-closed）。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import propositionkey as PK  # noqa: E402
from agentflow import secretary_merge as SM  # noqa: E402

OLD = "设 n<=10，则 P(n) 对 n=1..10 都成立。"
NEW = "对所有不超过 10 的正整数 n，P(n) 成立。"


class _Tx:
    def __init__(self, rows):
        self._rows = rows

    def rows(self, table):
        assert table == "statements"
        return list(self._rows)


class _Dummy(SM.MergeMixin):
    pass


def _row(status="abandoned", full=OLD):
    return {"stmt_id": "000368", "kind": "theorem", "status": status,
            "statement_full": full, "statement_text": full}


def _adj():
    return {"checked": True, "verdict": PK.STATE_SAME, "same_as": "000368",
            "basis": "stub: 判同一", "keywords": [], "hits_total": 1}


def test_abandoned_plus_different_statement_is_reformulated_new_row():
    out = {}
    hit = _Dummy()._proposition_owner(_Tx([_row()]), NEW, kind="theorem", adj=_adj(), out=out)
    assert hit is None, hit
    assert out.get("reformulated_from") == "000368", out
    assert out.get("proposition_state") == PK.STATE_DIFFERENT, out
    assert not out["adjudication"].get("fail_closed"), out


def test_abandoned_plus_identical_statement_is_not_a_reformulation():
    out = {}
    hit = _Dummy()._proposition_owner(_Tx([_row(full=NEW)]), NEW, kind="theorem", adj=_adj(), out=out)
    assert hit is None, hit
    assert not out.get("reformulated_from"), out
    assert out["adjudication"].get("fail_closed") is True, out


def test_active_same_statement_still_merges():
    out = {}
    hit = _Dummy()._proposition_owner(_Tx([_row(status="active")]), NEW, kind="theorem", adj=_adj(), out=out)
    assert hit is not None and hit["stmt_id"] == "000368", hit
    assert not out.get("reformulated_from"), out
    assert not out["adjudication"].get("fail_closed"), out


def test_merge_into_proposition_does_not_refuse_reformulated_after_abandon():
    """端到端（秘书这一层）：同一条被 abandoned 且本句不同 ⇒ 不 fail-closed，返回 None 让调用方新建。"""
    dummy = _Dummy()
    tx = _Tx([_row()])
    out = {}
    got = dummy._merge_into_proposition(
        tx, {"proof_text": "1. 证明。"}, full=NEW, groups=[], kind="theorem",
        force_new=False, out=out, adjudication=_adj(), proof_kind={})
    assert got is None, got
    assert not out.get("refused"), out
    assert out.get("reformulated_from") == "000368", out
