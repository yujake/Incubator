# -*- coding: utf-8 -*-
"""V.list_verifications(limit=…)：`total` / `truncated` 必须按全量台账算。

`v_rowread.list_verifications` 在给了 limit 时会把行截好（`out[-limit:]`）；动作层
若拿截断后的 rows 去算 `total` / `truncated`，`total` 会变成截断后条数、
`truncated` 恒假（len(rows) 永远 ≤ lim）。这里钉：

- a) limit=n ⇒ items=末 n 行、total=全量、truncated=全量>n；
- b) limit=None ⇒ 全量、truncated=False；
- c) limit=0 ⇒ items=[]（零条），total 仍是全量、truncated 按全量>0；
- d) 反真空：动作层必须向读口要 `limit=None`（把 limit 原样传回旧路径这条就红）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow.agent_v import AgentV
from agentflow.agent_v import core as VC


def _rows(n: int = 7) -> list[dict]:
    return [{"statement_id": "000001", "verification_id": f"v-{i:06d}",
             "proof_sha256": "x", "verdict": "成立", "review_call": "c1",
             "review_pass": i, "reviewer": "V",
             "at": "2026-01-01T00:00:00+00:00"} for i in range(1, n + 1)]


def _ws(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    root = tmp_path / "ws"
    d = root / "verifications"
    d.mkdir(parents=True)
    (d / "000001.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8")
    return root


def _ids(items: list[dict]) -> list[str]:
    return [str(r.get("verification_id")) for r in items]


def test_limit_reports_the_full_total_and_truncated(tmp_path: pathlib.Path) -> None:
    root = _ws(tmp_path, _rows(7))
    got = AgentV(None, workspace_root=root).list_verifications("000001", limit=3)
    assert got["total"] == 7, got
    assert got["truncated"] is True, got
    assert _ids(got["items"]) == ["v-000005", "v-000006", "v-000007"], got["items"]
    assert "共 7 行验证台账" in got["reason"], got["reason"]


def test_limit_none_is_the_whole_ledger(tmp_path: pathlib.Path) -> None:
    root = _ws(tmp_path, _rows(7))
    got = AgentV(None, workspace_root=root).list_verifications("000001")
    assert got["total"] == 7, got
    assert got["truncated"] is False, got
    assert len(got["items"]) == 7, got


def test_limit_covering_everything_is_not_truncated(tmp_path: pathlib.Path) -> None:
    root = _ws(tmp_path, _rows(7))
    got = AgentV(None, workspace_root=root).list_verifications("000001", limit=10)
    assert got["total"] == 7, got
    assert got["truncated"] is False, got
    assert len(got["items"]) == 7, got


def test_limit_zero_returns_no_items_but_keeps_the_true_total(tmp_path: pathlib.Path) -> None:
    root = _ws(tmp_path, _rows(7))
    got = AgentV(None, workspace_root=root).list_verifications("000001", limit=0)
    assert got["items"] == [], got
    assert got["total"] == 7, got
    assert got["truncated"] is True, got


def test_the_action_asks_the_reader_for_the_full_ledger(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：动作层必须把 `limit=None` 交给读口，自己再截。

    这个桩故意照着旧截断行为（给 limit 就只回末 limit 行）：如果动作层改回
    「把 limit 原样传给 VR.list_verifications」，`total` 这一条立刻从 7 变 3。
    """
    rows = _rows(7)
    calls: list[object] = []

    def fake(root, *, statement_id="", limit=50):
        calls.append(limit)
        if limit is None:
            return [dict(r) for r in rows], []
        n = max(0, int(limit))
        return [dict(r) for r in (rows[-n:] if n > 0 else [])], []

    monkeypatch.setattr(VC.VR, "list_verifications", fake)
    got = AgentV(None, workspace_root=tmp_path).list_verifications("000001", limit=3)
    assert calls == [None], calls
    assert got["total"] == 7, got
    assert got["truncated"] is True, got
    assert len(got["items"]) == 3, got
