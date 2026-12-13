# -*- coding: utf-8 -*-
"""判据：S2 收工不许把稿放成无主 —— 先转交同族活实例，没有才 orphaned + 义务。

## 为什么单独一份

`tests/test_selfheal_sweep.py` 正在被并行的自愈路改（`auto=` 与 S4 报告档归它）；
本路的 S2 用例放在这里，避免同文件双写被整文件重写冲掉。

## 四条

| # | 造什么 | 期望 |
|---|---|---|
| a | 终态 B 持有 + 活 B 同族实例 | S2 转交：holder 的 `instance_code` 换成接盘者、`handed_over_from` 是原主；不是 `released_at`；叫醒项在接盘者名下 |
| b | 只有活 F（跨族） | 不转给 F：标 `orphaned` + 开 `manuscript-orphan@` 义务；holder 仍是原主（不是 owner=None） |
| c | 无主 + 真实稿 | S2/S4 的 `adoptable` 列出 rel + 家族 + 正文 sha；不自动认领（holder 不变） |
| d | 持有者还在飞 | 一个字节不动（反真空：不许把正在用的占用清掉） |
"""
from __future__ import annotations

import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptids as MID  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow import selfheal as SH  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools.conductor_tools import conductor_for, reset_cache  # noqa: E402

REL = "manuscripts/B/b-proof-000043.md"
FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = "1. 取 delta=epsilon；逐点验证。"


def _ws(tmp_path: pathlib.Path) -> Store:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _task(st: Store, task_id: str, *, role: str = "B", status: str = "running",
          instance: str = "", parent: str = "", called_by: str = "user",
          action: str = "run") -> None:
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(
            task_id=task_id, role=role, action=action, called_by=called_by,
            parent_task_id=(parent or None), depth=3, status=status,
            outcome=("ok" if status == "done" else None),
            ended_at=("2026-12-13T02:00:00+08:00" if status == "done" else None),
            instance=instance, started_at="2026-12-13T01:00:00+08:00",
            artifacts=[], inputs=[], detail="fixture").to_dict()
        tx.upsert("tasks", row, note="fixture")


def _claim(st: Store, *, code: str = "t-000002") -> None:
    got = MID.claim_for_write(
        st.root, REL, owner="agent-B-B1", role="B", task_id=code,
        instance="B1", instance_code=code, store=st)
    assert got.get("state") == "free", got


def _manuscript(st: Store) -> None:
    path = pathlib.Path(st.root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + PROOF + "\n", encoding="utf-8", newline="\n")


def _holder(st: Store) -> dict:
    got = json.loads((pathlib.Path(st.root) / MID.CLAIMS_REL).read_text(encoding="utf-8"))
    return dict(got["claims"][REL])


def _s2(out: dict) -> dict:
    return next(c for c in out["classes"] if c["class"] == "S2")


# ---------------------------------------------------------------- a 同族转交
def test_a_s2_hands_the_claim_to_a_same_family_peer(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", status="done", instance="B1")
    _task(st, "t-000004", instance="B2")
    _claim(st)
    _manuscript(st)
    out = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s2 = _s2(out)
    assert s2["counts"]["healed"] == 1 and s2["counts"]["orphaned"] == 0, s2
    holder = _holder(st)
    assert holder.get("instance_code") == "t-000004", holder
    assert (holder.get("adopted_from") or {}).get("instance_code") == "t-000002", holder
    assert (holder.get("chain") or [])[-1]["kind"] == "adopt", holder
    assert not holder.get("released_at"), holder
    wake = [r for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith("manuscript-handover@")]
    assert len(wake) == 1 and wake[0]["parent_task_id"] == "t-000004", wake
    assert "转交 1 条" in str(out.get("summary") or ""), out.get("summary")


# ---------------------------------------------------------------- b 跨族不许
def test_b_only_a_live_other_family_peer_marks_orphaned_not_cross_family(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", status="done", instance="B1")
    _task(st, "t-000009", role="F", instance="F1")
    _claim(st)
    _manuscript(st)
    before = (pathlib.Path(st.root) / MID.CLAIMS_REL).read_bytes()
    out = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s2 = _s2(out)
    assert s2["counts"]["orphaned"] == 1 and s2["counts"]["healed"] == 0, s2
    holder = _holder(st)
    assert not holder.get("orphaned_at"), f"无主不写 claims：{holder}"
    assert not holder.get("released_at"), holder
    assert (pathlib.Path(st.root) / MID.CLAIMS_REL).read_bytes() == before, "无主时 claims 被写了"
    assert holder.get("instance_code") == "t-000002", f"跨族转给了 F：{holder}"
    assert holder.get("instance_code") != "t-000009", holder
    ob = [r for r in st.rows("tasks")
          if str(r.get("input_key") or "") == f"manuscript-orphan@{REL}"]
    assert len(ob) == 1 and ob[0].get("expects") == "work", ob
    row = next(r for r in s2["rows"] if r.get("rel") == REL)
    assert row.get("code") == "handover_no_same_family_peer", row
    text = str(row.get("why") or "")
    for needle in ("没有同族的活实例", "已记 orphaned", "下一步"):
        assert needle in text, (needle, text)


# ---------------------------------------------------------------- c adoptable
def test_c_adoptable_is_reported_but_not_auto_adopted(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", status="done", instance="B1")
    _task(st, "t-000009", role="F", instance="F1")
    _claim(st)
    _manuscript(st)
    out = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s2 = _s2(out)
    s4 = next(c for c in out["classes"] if c["class"] == "S4")
    for cls in (s2, s4):
        rows = cls.get("adoptable") or []
        assert rows and rows[0]["rel"] == REL, rows
        assert rows[0]["family"] == "b-proof", rows
        assert len(str(rows[0].get("proof_sha256") or "")) == 64, rows
    holder = _holder(st)
    assert holder.get("owner") == "agent-B-B1", "S2 不许自动认领（holder 变了）"


# ---------------------------------------------------------------- d 活主不动
def test_d_a_live_holder_keeps_its_claim(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", status="running", instance="B1")
    _claim(st)
    out = SH.sweep(st.root, store=st, conductor=conductor_for(st), apply=True)
    s2 = _s2(out)
    assert s2["counts"]["healed"] == 0 and s2["counts"]["orphaned"] == 0, s2
    holder = _holder(st)
    assert not holder.get("released_at") and not holder.get("orphaned_at"), holder
