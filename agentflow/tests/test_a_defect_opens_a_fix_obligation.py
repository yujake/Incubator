# -*- coding: utf-8 -*-
"""判据：V 判出「有毛病」⇒ 自动开一条「谁去改」的义务（第六族 `fix-defect@`）。

## 现场（真机 `projects/my-research-4`，2026-12-13）

06:13:15 V 判 `manuscripts/B/b-proof-000043.md` 第 9 步有毛病
（`verifications/000169.jsonl#v-000003`，`defect_step=9`、`fault_kind=math`）。
之后 06:15:06 B 把决定权交给 D、06:49:15 D 判「范围外」、M 只在 06:24 / 07:32 / 07:33
重跑收工门，07:33:07 停机 —— 一小时二十分里没有任何一条"谁去改第 9 步"的活。
缺的边：缺陷 → 开修复义务 → 派给能改的角色。

## 这一族与 `v-resubmit@` 的分工（为什么不复用）

重送义务的收件人是「这份稿的产出实例」（谁送审谁重送）；修复义务的收件人是
「哪一类错归谁改」（业主口径：数学错 ⇒ F；登记/载体/文本错 ⇒ B）。本例里两者
恰好不是同一个人（稿是 B 产的、错在数学）⇒ 复用一个键会把收件人这一格丢掉。

## 成对判据

| # | 正控 | 反真空 |
|---|---|---|
| a | `fault_kind=math` ⇒ 板上出现 `fix-defect@<命题>@<sha>`，`role=F`，正文带步号 / 证据指针 / 稿（路径+sha） | 把 `ensure_fix_defect` 打桩成空转 ⇒ 板上一条都没有 |
| b | `fault_kind=style` ⇒ `role=B`（登记/文本那一档） | 把 `fix_role_of` 打桩成恒 F ⇒ b 红 |
| c | 义务真的叫醒收件人：有 F 的台账号 ⇒ 板项落在它名下、`open_items_for("F")` 读得到，唤醒读数点名它 | 把 `_wake_for_role` 打桩成空 ⇒ 唤醒读数没有那一格 |
| d | 收口凭证据：改好重签拿到干净「成立」⇒ 义务 `completed`，`fix_reading.state=pass` | 不落那条成立行 ⇒ 义务仍 `blocked_pending_fix` |

全部 tmp 工作区、零真实模型调用、不碰 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import obligations as OBL
from agentflow import proofregistry as PR
from agentflow import verifications as VR
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for

TS = "2026-12-13T06:13:15+08:00"
LATER = "2026-12-13T06:40:00+08:00"
SID = "000043"
PROOF = "1. 取 ε>0。\n2. 由第 (i) 款得 |N(u)∩N(v)| ≥ 1。\n9. 由本命题第 (i) 款得邻域交不等式。"
SHA = PR.proof_sha(PROOF)
#: 改稿之后的正文（新 sha）：重签走的是这一份，不是原 sha 的再送。
PROOF2 = "1. 取 ε>0。\n2. 由第 (i) 款得 |N(u)∩N(v)| ≥ 1。\n9. 由第 (i) 款与邻域定义逐项展开。"
NEW_SHA = PR.proof_sha(PROOF2)
REL = "manuscripts/B/b-proof-000043.md"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    path = pathlib.Path(st.root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# 稿\n\n## 命题\n\n夹具命题\n\n## 证明\n\n{PROOF}\n",
                    encoding="utf-8", newline="\n")
    return st


def _statement(st: Store) -> None:
    row = {"stmt_id": SID, "origin": "own_result", "kind": "lemma",
           "label": f"夹具 {SID}", "statement_full": "夹具命题",
           "statement_text": "夹具命题", "proof_text": PROOF,
           "proofs": [{"proof_no": 1, "proof_text": PROOF}],
           "evidence_kind": "proof", "status": "active", "quote_verified": None,
           "quote_reason": "夹具：这一条没有可比的全文 ⇒ 还没校验", "created_at": TS,
           "created_by": "secretary-B", "manuscripts": {REL: 1}}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)


def _task(st: Store, *, role: str, instance: str, started: str,
          status: str = "running") -> str:
    from agentflow.conductor import Conductor

    return Conductor._write_new_row(conductor_for(st), {
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": None, "depth": 1,
        "input_key": f"@t:{role}:{instance}:{started}",
        "status": status, "outcome": "ok" if status == "done" else None,
        "refusal_reason": None, "instance": instance, "detail": "夹具",
        "error": None, "started_at": started,
        "ended_at": started if status == "done" else None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:fix-obligation")


def _row(*, vid: str, at: str, verdict: str = "有毛病", kind: str = "math",
         step: int | None = 9, sha: str = SHA, level: str = "error") -> dict:
    fault = verdict == "有毛病"
    return {
        "verification_id": vid, "at": at, "statement_id": SID, "stmt_id": SID,
        "proof_no": 1, "proof_sha256": sha, "manuscript": REL, "object_path": REL,
        "verdict": verdict, "review_call": "c-1", "review_pass": 1, "round": 1,
        "secretary_judge": {"axis": ("fault" if fault else "clean"), "checked": True,
                            "fault_kind": (kind if fault else ""),
                            "fault_cause": "", "decision": "",
                            "reason": "夹具：第 9 步自我引用"},
        "defect_step": (step if fault else None),
        "findings": ([{"level": level, "step": step,
                       "kind": "自我引用", "detail": "第 9 步把本命题第 (i) 款当邻域交不等式"}] if fault else []),
        "unresolved_errors": 1 if fault else 0,
        "why": "夹具",
    }


def _write_ledger(st: Store, rows: list[dict]) -> None:
    path = pathlib.Path(st.root) / "verifications" / f"{SID}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")


def _fix_items(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.FIX_PREFIX)]


# ============================================================ a：数学错 ⇒ 开义务给 F
def test_a_a_math_defect_opens_a_fix_obligation_for_f(tmp_path):
    """正控：判出 math 缺陷 ⇒ 板上一条 `fix-defect@`，收件人 F，正文四样齐全。"""
    st = _ws(tmp_path)
    _statement(st)
    row = _row(vid="v-000003", at=TS)
    _write_ledger(st, [row])

    got = OBL.record_verdict(st, row)
    fix = dict(got.get("fix") or {})
    assert fix.get("state") == "opened", fix
    key = OBL.fix_key(f"{SID}#p1", SHA)
    assert fix.get("key") == key, fix
    assert fix.get("role") == "F", fix

    items = _fix_items(st)
    assert len(items) == 1, items
    item = items[0]
    assert str(item.get("input_key") or "") == key, item
    assert str(item.get("role") or "") == "F", item
    assert str(item.get("expects") or "") == "work", item

    detail = str(item.get("detail") or "")
    assert "第 9 步" in detail, detail
    assert SHA[:12] in detail, detail          # 稿的正文 sha
    assert REL in detail, detail               # 稿的路径
    assert f"verifications/{SID}.jsonl#v-000003" in detail, detail   # 证据指针
    assert "math" in detail, detail


def test_a2_without_the_obligation_step_the_board_is_empty(tmp_path, monkeypatch):
    """反真空：把 `ensure_fix_defect` 打桩成空转 ⇒ 同一次判定之后板上一条都没有。"""
    st = _ws(tmp_path)
    _statement(st)
    row = _row(vid="v-000003", at=TS)
    _write_ledger(st, [row])
    monkeypatch.setattr(OBL, "ensure_fix_defect", lambda *a, **kw: {})

    got = OBL.record_verdict(st, row)
    assert not (got.get("fix") or {}), got
    assert _fix_items(st) == [], _fix_items(st)


# ============================================================ b：登记/载体错 ⇒ 给 B
def test_b_a_contract_defect_is_addressed_to_b(tmp_path):
    """正控：`fault_kind=contract`（载体 / 引文契约）⇒ 收件人是 B。

    为什么用 `contract` 而不是 `style`：`fault_stands` 只认「站得住的 fault」
    （数学 / 契约），style / procedural 那一档"同一份正文可以原样再送"，不派谁去改稿。
    所以"文本类"里真正会开义务的是 contract（缺 `## 证明` / 引文不可核 / sha 不符）。
    """
    st = _ws(tmp_path)
    _statement(st)
    row = _row(vid="v-000004", at=TS, kind="contract", step=None)
    _write_ledger(st, [row])

    got = OBL.record_verdict(st, row)
    fix = dict(got.get("fix") or {})
    assert fix.get("state") == "opened", fix
    assert fix.get("role") == "B", fix
    items = _fix_items(st)
    assert [str(r.get("role") or "") for r in items] == ["B"], items


def test_b1_the_role_table_is_the_product_one():
    """角色表本身：math ⇒ F；contract / style ⇒ B；类别没读到 ⇒ 产出角色或默认 B。"""
    assert OBL.fix_role_of(fault_kind="math")["role"] == "F"
    assert OBL.fix_role_of(fault_kind="contract")["role"] == "B"
    assert OBL.fix_role_of(fault_kind="style")["role"] == "B"
    unknown = OBL.fix_role_of(fault_kind="")
    assert unknown["role"] == OBL.FIX_DEFAULT_ROLE, unknown
    assert unknown["known"] is False, unknown
    assert "没读到" in str(unknown.get("why") or ""), unknown


def test_b2_with_a_fixed_role_the_dispatch_is_wrong(tmp_path, monkeypatch):
    """反真空：把 `fix_role_of` 打桩成恒 F ⇒ b 的「收件人是 B」必红。"""
    st = _ws(tmp_path)
    _statement(st)
    row = _row(vid="v-000004", at=TS, kind="contract", step=None)
    _write_ledger(st, [row])
    monkeypatch.setattr(OBL, "fix_role_of",
                        lambda **kw: {"role": "F", "known": False, "why": "反真空"})

    OBL.record_verdict(st, row)
    assert [str(r.get("role") or "") for r in _fix_items(st)] == ["F"]


# ============================================================ c：真的叫醒收件人
def test_c_the_obligation_really_wakes_the_fixer(tmp_path):
    """正控：有 F 的台账号 ⇒ 板项落在它名下，`open_items_for` 读得到，唤醒点名它。"""
    st = _ws(tmp_path)
    _statement(st)
    f1 = _task(st, role="F", instance="F1", started="2026-12-13T06:00:00+08:00")
    row = _row(vid="v-000003", at=TS)
    _write_ledger(st, [row])

    got = OBL.record_verdict(st, row)
    fix = dict(got.get("fix") or {})
    assert fix.get("state") == "opened", fix
    wake = dict(fix.get("wake") or {})
    assert wake.get("state") in ("running", "role_addressed", "woken", "summoned"), wake
    item = _fix_items(st)[0]
    assert str(item.get("parent_task_id") or "") == f1, item
    board = conductor_for(st).open_items_for("F", "F1")
    assert [str(r.get("task_id") or "") for r in board], board


def test_c2_without_the_wake_step_nobody_is_woken(tmp_path, monkeypatch):
    """反真空：把 `_wake_for_role` 打桩成空 ⇒ 唤醒读数没有那一格（板项还在，人没被叫）。"""
    st = _ws(tmp_path)
    _statement(st)
    _task(st, role="F", instance="F1", started="2026-12-13T06:00:00+08:00")
    row = _row(vid="v-000003", at=TS)
    _write_ledger(st, [row])
    monkeypatch.setattr(OBL, "_wake_for_role", lambda **kw: {})

    got = OBL.record_verdict(st, row)
    fix = dict(got.get("fix") or {})
    assert fix.get("state") == "opened", fix
    assert not (fix.get("wake") or {}), fix
    assert len(_fix_items(st)) == 1, _fix_items(st)


# ============================================================ d：收口凭证据
def test_d_a_clean_resign_closes_the_obligation(tmp_path):
    """正控：改稿重签拿到干净「成立」⇒ 义务 completed，`fix_reading` 转 pass。

    重签那一版是改过的正文（新 sha）—— 这正是"改稿重签"的真实形态：同一 sha 的
    再送在 `_hold_runs` 里是作废行（打回之后又起转），不算更干净的「成立」。
    """
    st = _ws(tmp_path)
    _statement(st)
    fault = _row(vid="v-000003", at=TS)
    clean = _row(vid="v-000005", at=LATER, verdict="成立", sha=NEW_SHA, step=None)
    _write_ledger(st, [fault])

    first = OBL.record_verdict(st, fault)
    assert dict(first.get("fix") or {}).get("state") == "opened", first
    reading = OBL.fix_reading(store=st, root=st.root)
    assert reading.get("state") == "blocked_pending_fix", reading
    assert len(reading.get("open") or []) == 1, reading

    _write_ledger(st, [fault, clean])
    settled = OBL.record_verdict(st, clean)
    assert dict(settled.get("fix") or {}).get("closed"), settled
    after = OBL.fix_reading(store=st, root=st.root)
    assert after.get("state") == "pass", after
    assert after.get("open") == [], after


def test_d2_without_the_clean_resign_it_stays_pending(tmp_path):
    """反真空：不落那条「成立」⇒ 义务仍开着、门那一格仍是 `blocked_pending_fix`。"""
    st = _ws(tmp_path)
    _statement(st)
    fault = _row(vid="v-000003", at=TS)
    _write_ledger(st, [fault])
    OBL.record_verdict(st, fault)

    reading = OBL.fix_reading(store=st, root=st.root)
    assert reading.get("state") == "blocked_pending_fix", reading
    assert reading.get("open") and not reading.get("fixed"), reading


# ============================================================ e：幂等
def test_e_reopening_the_same_defect_is_idempotent(tmp_path):
    """同一条 fault 再走一次 ⇒ `existing`，板上仍只有一条（不重开、不改键）。"""
    st = _ws(tmp_path)
    _statement(st)
    row = _row(vid="v-000003", at=TS)
    _write_ledger(st, [row])
    OBL.record_verdict(st, row)
    again = OBL.record_verdict(st, row)
    assert dict(again.get("fix") or {}).get("state") == "existing", again
    assert len(_fix_items(st)) == 1, _fix_items(st)
    assert VR.read_verdict(row) == "有毛病"
