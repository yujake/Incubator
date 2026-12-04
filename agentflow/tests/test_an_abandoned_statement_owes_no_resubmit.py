# -*- coding: utf-8 -*-
"""放弃的命题不再欠任何人一次重送（业主 2026-12-04 口径）。

现场（`projects/task-hw-loc-1`，收工门读数）：

```text
v-resubmit 板项 24 条，按命题行状态分组：
  item_state=done, close=expired,   stmt=abandoned  ×9   ← 放弃那一步作废（正确）
  item_state=done, close=completed, stmt=abandoned  ×5   ← 放弃前已被更新的「成立」收口
  item_state=done, close=completed, stmt=active     ×4
  item_state=seen, close=—,         stmt=active     ×7   ← 只有这 7 条是真的欠账
```

⇒「放弃后应不再有重送义务」在「放弃那一刻」是对的（`close_resubmits_for` 作了 9 条）。
留下的是另一条路：放弃之后若再有人拿旧稿送审，V 判「有毛病」时
`obligations.ensure_resubmit` 会照旧开一条新的 `v-resubmit@` —— 放弃的命题重新被
绑上义务，而这条义务再也没有收件人（收工门会把它读成欠账）。

## 判据

a 终态命题（abandoned / refuted / superseded）⇒ `ensure_resubmit` 回 `skipped`，不开项；
b 在册且 active ⇒ 不被这条判据跳过；
c 三态：命题台账读不出来 ⇒ `checked=False`（不是「终态」也不是「活着」）；
d 反真空：把命题行改成 active 之后，同一条判据不再拦（同一份夹具两种结论）。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import obligations as OBL  # noqa: E402
from agentflow import store as ST  # noqa: E402

_SID = "000571"
_SHA = "09dd872468d3137c" * 4


def _ws(tmp_path: pathlib.Path, *, status: str) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    with st.tx("statements", actor="test", note="fixture") as tx:
        tx.upsert("statements", {
            "stmt_id": _SID, "kind": "conjecture", "label": "c:x", "status": status,
            "statement_full": "夹具命题", "origin": "own_result",
            "quote_verified": False,
            "quote_reason": ("夹具" if status != "abandoned"
                             else "abandoned@2026-12-04T12:00:00+08:00@夹具：前提面有洞")})
    return st


def test_a_a_terminal_statement_opens_no_new_resubmit(tmp_path):
    st = _ws(tmp_path, status="abandoned")
    got = OBL.ensure_resubmit(store=st, root=str(st.root), label=f"{_SID}#p1",
                              verification_id="v-000011",
                              detail={"proof_sha256": _SHA}, recipient="B",
                              role="B", depth=1, at="2026-12-04T12:10:00+08:00")
    assert got["state"] == "skipped", got
    assert "不开重送义务" in str(got.get("reason") or ""), got
    opened = [r for r in st.rows("tasks")
              if OBL.RESUBMIT_PREFIX in str(r.get("input_key") or "")]
    assert opened == [], opened


def test_b_an_active_statement_is_not_skipped_by_this_rule(tmp_path):
    st = _ws(tmp_path, status="active")
    term = OBL.statement_terminal(st, _SID)
    assert term["checked"] is True, term
    assert term["terminal"] is False, term
    assert term["status"] == "active", term


def test_c_an_unreadable_ledger_is_not_a_verdict(tmp_path, monkeypatch):
    st = _ws(tmp_path, status="abandoned")
    # 台账读不成 ⇒ 三态里的「没查成」：既不是终态，也不是活着（不许折平）
    monkeypatch.setattr(OBL, "_statements_reading",
                        lambda _store: ([], False, "夹具：statements 读不出来"))
    term = OBL.statement_terminal(st, _SID)
    assert term["checked"] is False, term
    assert term["terminal"] is False, term
    assert "读不出来" in str(term.get("why") or ""), term


def test_d_the_same_fixture_flips_when_the_statement_is_alive(tmp_path):
    dead = OBL.statement_terminal(_ws(tmp_path / "a", status="abandoned"), _SID)
    alive = OBL.statement_terminal(_ws(tmp_path / "b", status="active"), _SID)
    assert dead["terminal"] is True and alive["terminal"] is False, (dead, alive)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
