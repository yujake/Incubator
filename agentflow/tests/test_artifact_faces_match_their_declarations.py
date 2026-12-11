# -*- coding: utf-8 -*-
"""判据：产物面的默认档（compact）必须与声明面逐格对齐（2026-12-11 白名单审计 §4.2）。

| # | 读哪一栏 | 这一条钉什么 |
|---|---|---|
| ① | `checks` | compact 的格集合 == `AcceptanceCheck` 的声明（双向相等，多一格少一格都红） |
| ② | `ledger` | `identity_conflict`（争议唯一出口）/ `roster_name` / `instance` / `family` / `by_role` / `by_role_source` 在默认档里读得到；反真空摘掉 `identity_conflict` ⇒ 默认档读不到，而全字段档仍在 |
| ③ | `handoffs` | `path` 在默认档里（页面点得进原稿）；反真空摘掉它 ⇒ 默认档读不到，而全字段档仍在 |
| ④ | 全部有声明的那几栏 | compact 的每一格都在声明里（"多放行"的通用门） |

夹具走 `artifacts_ws`（`tests/conftest.py` 的 `make_artifacts_sample`）：台账 / 交接 /
验收表 / 秘书决定都在盘上，于是默认档与全字段档能对同一行比。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow.webui import readers as R

#: 有行级类型声明的那几栏（`experiment_spots` / `code_exp` 没有声明，不在这一条的范围）。
DECLARED_ROWS = {
    "ledger": "ArtifactRow",
    "ledger_verify": "LedgerVerifyRow",
    "handoffs": "HandoffRow",
    "checks": "AcceptanceCheck",
    "secretary": "SecretaryDecision",
    "products": "RunProduct",
    "tasks": "TaskRow",
}


def _checks_cells_mismatch() -> list[str]:
    """`checks` 那一栏声明与 compact 的对称差（空 = 两边一致）。"""
    declared = set(R.ts_fields()["AcceptanceCheck"])
    compact = set(R._ARTIFACTS_COMPACT_FIELDS["checks"])
    return sorted(compact ^ declared)


def _compact_face(root: pathlib.Path) -> dict:
    return R.artifacts_face(root, compact=True)


def test_the_checks_band_has_exactly_the_declared_cells(
        artifacts_ws: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """正控：两边相等；反真空：把改前多放的那七格之一塞回去 ⇒ 当场点名。"""
    assert _checks_cells_mismatch() == [], _checks_cells_mismatch()
    face = _compact_face(artifacts_ws)
    declared = set(R.ts_fields()["AcceptanceCheck"])
    for row in face["checks"]:
        assert set(row) <= declared, sorted(set(row) - declared)
    # 反真空：`got` 正是改前多放行、而声明里没有的那一格。
    monkeypatch.setitem(R._ARTIFACTS_COMPACT_FIELDS, "checks",
                        R._ARTIFACTS_COMPACT_FIELDS["checks"] + ("got",))
    assert _checks_cells_mismatch() == ["got"], _checks_cells_mismatch()


def test_the_raw_ledger_row_keeps_the_dispute_exit_and_the_role_cells(
        artifacts_ws: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """默认档读得到那六格；摘掉 `identity_conflict` 就只剩全字段档读得到。"""
    led = _compact_face(artifacts_ws)["ledger"][0]
    declared = set(R.ts_fields()["ArtifactRow"])
    for cell in ("identity_conflict", "roster_name", "instance", "family",
                 "by_role", "by_role_source"):
        assert cell in led, (cell, sorted(led))
        assert cell in declared, cell
    assert led["by_role_source"], led
    # 反真空：`identity_conflict` 从默认档白名单里摘掉（改前的状态）。
    monkeypatch.setitem(R._ARTIFACTS_COMPACT_FIELDS, "ledger", tuple(
        key for key in R._ARTIFACTS_COMPACT_FIELDS["ledger"]
        if key != "identity_conflict"))
    bare = _compact_face(artifacts_ws)
    assert "identity_conflict" not in bare["ledger"][0], bare["ledger"][0]
    assert "identity_conflict" in (bare["rows_omitted"].get("ledger") or []), (
        bare["rows_omitted"])
    full = R.artifacts_face(artifacts_ws, compact=False)["ledger"][0]
    assert "identity_conflict" in full, full


def test_a_handoff_keeps_the_manuscript_path_in_the_default_face(
        artifacts_ws: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`path` 是"点进原稿"的唯一落点：默认档必须有；摘掉它则只有全字段档有。"""
    hand = _compact_face(artifacts_ws)["handoffs"][0]
    assert hand["path"], hand
    assert "path" in set(R.ts_fields()["HandoffRow"])
    monkeypatch.setitem(R._ARTIFACTS_COMPACT_FIELDS, "handoffs", tuple(
        key for key in R._ARTIFACTS_COMPACT_FIELDS["handoffs"] if key != "path"))
    bare = _compact_face(artifacts_ws)
    assert "path" not in bare["handoffs"][0], bare["handoffs"][0]
    full = R.artifacts_face(artifacts_ws, compact=False)["handoffs"][0]
    assert full["path"] == hand["path"], (full, hand)


@pytest.mark.parametrize("column", sorted(DECLARED_ROWS))
def test_every_compact_column_declares_exactly_what_it_keeps(
        column: str) -> None:
    """通用门：compact 保留的每一格都能在对应的行接口里找到声明（"多放行"必红）。"""
    declared = set(R.ts_fields()[DECLARED_ROWS[column]])
    kept = set(R._ARTIFACTS_COMPACT_FIELDS[column])
    assert kept <= declared, (column, sorted(kept - declared))
