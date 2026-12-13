# -*- coding: utf-8 -*-
"""判据：产出侧的责任面（认领 / 转交）—— 合法、真实、同族、无活主，缺一不可。

## 钉什么

| # | 判据 | 反真空 |
|---|---|---|
| a | 角色⇒族表与既有产出方表互为反向（B/F/E 三行逐字） | 改一行 ⇒ 表反向断言红 |
| b | B 接 b-proof、F 接 f-proof、E 接 e-proof / e-num ⇒ 成功；`claim_for_write` 读 mine；条目带 `adopted_from` / `chain`；审计 1 行 | 摘掉活主判定 ⇒ `adopt_held_by_live_owner` 红 |
| c | B 接 f-proof、F 接 b-proof、E 接 b-proof ⇒ 受控拒，拒信点名角色 / 家族 / 允许族 / 下一步；一字节不写 | 摘掉族检查 ⇒ 三条负控红 |
| d | 活主 ⇒ 受控拒，点名实例出生号 + 名册名 + 状态 + 下一步；一字节不写 | 打桩 `live=False` ⇒ 拒信变成功（反真空红） |
| e | 稿不存在 / 号不合法 / 正文不可读 ⇒ `adopt_manuscript_not_real`，点名是哪一种 + 路径 + 下一步；一字节不写 | 三种各一条 |
| f | 判据本体在写口里：直接调 `manuscriptids.adopt_claim`（不经过工具包装）也拒 | 族检查不许放工具层 |

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
from typing import Any

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptfamily as MFAM  # noqa: E402
from agentflow import manuscriptids as MID  # noqa: E402
from agentflow import manuscriptopen as MOPEN  # noqa: E402
from agentflow import manuscriptown as MOWN  # noqa: E402
from agentflow import manuscriptproducers as MP  # noqa: E402
from agentflow import manuscriptresponsibility as MR  # noqa: E402
from agentflow import manuscripthandover as MH  # noqa: E402
from agentflow import proofoutcomes as PO  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.store import Store  # noqa: E402

FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = "1. 取 delta=epsilon；逐点验证。"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _task(st: Store, task_id: str, *, role: str, status: str = "running",
          instance: str = "", parent: str = "", called_by: str = "M") -> None:
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(
            task_id=task_id, role=role, action="run", called_by=called_by,
            parent_task_id=(parent or None), depth=3, status=status,
            outcome=("ok" if status == "done" else None),
            ended_at=("2026-12-13T02:00:00+08:00" if status == "done" else None),
            instance=instance, started_at="2026-12-13T01:00:00+08:00",
            artifacts=[], inputs=[], detail="fixture").to_dict()
        tx.upsert("tasks", row, note="fixture")


def _manuscript(st: Store, rel: str) -> pathlib.Path:
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + PROOF + "\n", encoding="utf-8", newline="\n")
    return path


def _claim(st: Store, rel: str, *, role: str, task: str, instance: str,
           owner: str) -> None:
    got = MID.claim_for_write(
        st.root, rel, owner=owner, role=role, task_id=task,
        instance=instance, instance_code=task, store=st)
    assert got.get("checked") and got.get("state") in ("free", "mine"), got


def _read_claims(st: Store) -> dict[str, Any]:
    path = pathlib.Path(st.root) / MID.CLAIMS_REL
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _bytes_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def _no_write(st: Store, before_claims: str, before_audit: str) -> None:
    assert _bytes_of(pathlib.Path(st.root) / MID.CLAIMS_REL) == before_claims, "拒时写了 claims"
    assert _bytes_of(pathlib.Path(st.root) / MID.ADOPTIONS_REL) == before_audit, "拒时写了审计"


# ---------------------------------------------------------------- a 映射表
def test_a_role_families_is_the_inverse_of_the_producer_table() -> None:
    inverse = {family: role for role, families in MP.ROLE_FAMILIES.items()
               for family in families}
    assert inverse == MP.PRODUCER_OF_FAMILY, (inverse, MP.PRODUCER_OF_FAMILY)
    assert set(MP.PRODUCER_OF_FAMILY) == set(MFAM.FAMILY_ORDER), MP.PRODUCER_OF_FAMILY
    assert MP.ROLE_FAMILIES["B"] == ("b-proof",)
    assert MP.ROLE_FAMILIES["F"] == ("f-proof",)
    assert MP.ROLE_FAMILIES["E"] == ("e-proof", "e-num")
    # 开稿口的投影必须与真身一致（不是第二张表）。
    for role in ("B", "E", "F"):
        assert MOPEN.ROLE_FAMILIES[role] == MP.ROLE_FAMILIES[role]
    assert set(MOPEN.ROLE_FAMILIES) == {"B", "E", "F"}


# ---------------------------------------------------------------- b 正控
@pytest.mark.parametrize(("role", "rel"), [
    ("B", "manuscripts/B/b-proof-000043.md"),
    ("F", "manuscripts/F/f-proof-000010.md"),
    ("E", "manuscripts/E/e-proof-000001.md"),
    ("E", "manuscripts/E/e-num-000002.md"),
])
def test_b_the_same_family_can_adopt_and_the_entry_carries_the_chain(
        tmp_path: pathlib.Path, role: str, rel: str) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", role=role, status="done", instance=f"{role}1")
    _task(st, "t-000004", role=role, status="running", instance=f"{role}2")
    _manuscript(st, rel)
    _claim(st, rel, role=role, task="t-000002", instance=f"{role}1",
           owner=f"agent-{role}-{role}1")
    got = MID.adopt_claim(
        st.root, rel, owner=f"agent-{role}-{role}2", task_id="t-000004",
        role=role, why="原主已收工，父派我接手", instance_code="t-000004", store=st)
    assert got.get("ok") is True, got
    holder = dict(got.get("holder") or {})
    assert holder.get("owner") == f"agent-{role}-{role}2", holder
    assert holder.get("instance_code") == "t-000004", holder
    assert (holder.get("adopted_from") or {}).get("instance_code") == "t-000002", holder
    chain = list(holder.get("chain") or [])
    assert chain and chain[-1]["kind"] == "adopt", chain
    assert chain[-1]["from"]["instance_code"] == "t-000002", chain
    assert chain[-1]["to"]["instance_code"] == "t-000004", chain
    mine = MID.claim_for_write(
        st.root, rel, owner=f"agent-{role}-{role}2", role=role,
        task_id="t-000004", instance_code="t-000004", store=st)
    assert mine.get("state") == "mine", mine
    audit = (pathlib.Path(st.root) / MID.ADOPTIONS_REL).read_text(encoding="utf-8")
    rows = [json.loads(x) for x in audit.splitlines() if x.strip()]
    assert len(rows) == 1 and rows[0]["rel"] == rel and rows[0]["family"], rows


# ---------------------------------------------------------------- c 跨族
@pytest.mark.parametrize(("role", "rel", "family"), [
    ("B", "manuscripts/F/f-proof-000010.md", "f-proof"),
    ("F", "manuscripts/B/b-proof-000043.md", "b-proof"),
    ("E", "manuscripts/B/b-proof-000043.md", "b-proof"),
])
def test_c_cross_family_is_refused_with_the_four_part_message_and_writes_nothing(
        tmp_path: pathlib.Path, role: str, rel: str, family: str) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", role="B", status="done", instance="B1")
    _task(st, "t-000009", role=role, status="running", instance=f"{role}9")
    _manuscript(st, rel)
    # 一份谁都能看出没有活主的稿（不写 claim：空登记也是可接手的一档）。
    before_claims = _bytes_of(pathlib.Path(st.root) / MID.CLAIMS_REL)
    before_audit = _bytes_of(pathlib.Path(st.root) / MID.ADOPTIONS_REL)
    got = MID.adopt_claim(
        st.root, rel, owner=f"agent-{role}-{role}9", task_id="t-000009",
        role=role, why="想顺手多拿一份", instance_code="t-000009", store=st)
    assert got.get("ok") is False and got.get("refused") == "adopt_family_forbidden", got
    text = str(got.get("why") or "")
    assert f"你是 {role}" in text, text
    assert f"这份稿是 {family}" in text, text
    assert f"{role} 只能接" in text, text
    assert "下一步" in text, text
    _no_write(st, before_claims, before_audit)


def test_c_anti_vacuum_removing_the_family_check_makes_the_cross_family_case_pass(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000009", role="B", status="running", instance="B9")
    _manuscript(st, "manuscripts/F/f-proof-000010.md")
    monkeypatch.setattr(MR, "_role_families", lambda role: tuple(MFAM.FAMILY_ORDER))
    got = MID.adopt_claim(
        st.root, "manuscripts/F/f-proof-000010.md", owner="agent-B-B9",
        task_id="t-000009", role="B", why="x", instance_code="t-000009", store=st)
    assert got.get("ok") is True, "摘掉族检查后跨族仍被拒 ⇒ 这条反真空没打中"


# ---------------------------------------------------------------- d 活主
def test_d_a_live_owner_is_refused_and_named(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", role="B", status="running", instance="B1")
    _task(st, "t-000004", role="B", status="running", instance="B2")
    rel = "manuscripts/B/b-proof-000043.md"
    _manuscript(st, rel)
    _claim(st, rel, role="B", task="t-000002", instance="B1", owner="agent-B-B1")
    before_claims = _bytes_of(pathlib.Path(st.root) / MID.CLAIMS_REL)
    before_audit = _bytes_of(pathlib.Path(st.root) / MID.ADOPTIONS_REL)
    got = MID.adopt_claim(st.root, rel, owner="agent-B-B2", task_id="t-000004",
                          role="B", why="x", instance_code="t-000004", store=st)
    assert got.get("ok") is False and got.get("refused") == "adopt_held_by_live_owner", got
    text = str(got.get("why") or "")
    for needle in ("t-000002", "B1", "flying", "下一步"):
        assert needle in text, (needle, text)
    _no_write(st, before_claims, before_audit)


def test_d_anti_vacuum_patching_live_false_lets_the_live_owner_case_pass(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000002", role="B", status="running", instance="B1")
    rel = "manuscripts/B/b-proof-000043.md"
    _manuscript(st, rel)
    _claim(st, rel, role="B", task="t-000002", instance="B1", owner="agent-B-B1")
    real = MR._holder_state
    monkeypatch.setattr(MR, "_holder_state", lambda store, holder: {
        **real(store, holder), "live": False, "state": "terminal"})
    got = MID.adopt_claim(st.root, rel, owner="agent-B-B9", task_id="t-000009",
                          role="B", why="x", instance_code="t-000009", store=st)
    assert got.get("ok") is True, "摘掉活主判定后仍被拒 ⇒ 这条反真空没打中"


# ---------------------------------------------------------------- e 稿不真实
@pytest.mark.parametrize(("rel", "needle"), [
    ("manuscripts/B/b-proof-000043.md", "不在盘上"),
    ("manuscripts/B/b-proof-0001.md", "稿号字段"),
])
def test_e_missing_or_bad_number_is_refused_and_names_the_case(
        tmp_path: pathlib.Path, rel: str, needle: str) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000004", role="B", status="running", instance="B2")
    before_claims = _bytes_of(pathlib.Path(st.root) / MID.CLAIMS_REL)
    before_audit = _bytes_of(pathlib.Path(st.root) / MID.ADOPTIONS_REL)
    got = MID.adopt_claim(st.root, rel, owner="agent-B-B2", task_id="t-000004",
                          role="B", why="x", instance_code="t-000004", store=st)
    assert got.get("ok") is False and got.get("refused") == "adopt_manuscript_not_real", got
    text = str(got.get("why") or "")
    assert needle in text and rel in text and "下一步" in text, text
    _no_write(st, before_claims, before_audit)


def test_e_unreadable_body_is_refused_and_named(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st, "t-000004", role="B", status="running", instance="B2")
    rel = "manuscripts/B/b-proof-000043.md"
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\xff\xff\xff\xff")
    got = MID.adopt_claim(st.root, rel, owner="agent-B-B2", task_id="t-000004",
                          role="B", why="x", instance_code="t-000004", store=st)
    assert got.get("ok") is False and got.get("refused") == "adopt_manuscript_not_real", got
    text = str(got.get("why") or "")
    assert "正文读不出来" in text and rel in text and "下一步" in text, text


# ---------------------------------------------------------------- g B 收录前置闸
def test_g_the_b_ingest_pre_gate_opens_after_adoption(tmp_path: pathlib.Path) -> None:
    """认领之后，B 的收录链前置归属闸与写口守卫都放行。

    `own.ingest_manuscript` 本体按「目标命题 + 格」读稿，不读写权登记；它前面唯一读
    写者登记的闸是派 V 审这一份稿的归属闸（`manuscriptown.review_dispatch_reading`），
    另加 B 改写这一份稿时的写口守卫（`proofoutcomes.claim_guard`）。两条都从
    `runs/manuscript-claims.json` 读同一个键。
    """
    st = _ws(tmp_path)
    _task(st, "t-000002", role="B", status="done", instance="B1")
    _task(st, "t-000004", role="B", status="running", instance="B2")
    rel = "manuscripts/B/b-proof-000043.md"
    _manuscript(st, rel)
    _claim(st, rel, role="B", task="t-000002", instance="B1", owner="agent-B-B1")
    before = MOWN.review_dispatch_reading(
        st.root, caller="B", target="V", params={"proof_manuscript": rel},
        task_id="t-000004", instance_code="t-000004")
    assert before.get("allowed") is False and before.get("refused") == "manuscript_not_mine", before
    got = MID.adopt_claim(st.root, rel, owner="agent-B-B2", task_id="t-000004",
                          role="B", why="原主已收工，父派我收录这一份",
                          instance_code="t-000004", store=st)
    assert got.get("ok") is True, got
    after = MOWN.review_dispatch_reading(
        st.root, caller="B", target="V", params={"proof_manuscript": rel},
        task_id="t-000004", instance_code="t-000004")
    assert after.get("allowed") is True, after
    guard = PO.claim_guard(st.root, rel, owner="agent-B-B2", role="B",
                           task_id="t-000004", instance_code="t-000004", store=st)
    assert guard.get("ok") is True, guard


# ---------------------------------------------------------------- h 转交复用认领
def _handover_ws(tmp_path: pathlib.Path) -> Store:
    st = _ws(tmp_path)
    _task(st, "t-000002", role="B", status="done", instance="B1")
    _task(st, "t-000004", role="B", status="running", instance="B2")
    rel = "manuscripts/B/b-proof-000043.md"
    _manuscript(st, rel)
    _claim(st, rel, role="B", task="t-000002", instance="B1", owner="agent-B-B1")
    return st


def test_h_handover_is_the_same_write_port_as_adopt(tmp_path: pathlib.Path,
                                                    monkeypatch) -> None:
    """转交不是第二套写口：它与直接 adopt 的条目逐字段一致（时间钉住后比）。"""
    monkeypatch.setattr(MID, "_now_iso", lambda: "2026-12-13T00:00:00+08:00")
    rel = "manuscripts/B/b-proof-000043.md"
    st_h = _handover_ws(tmp_path / "hand")
    got = MID.handover_claim(st_h.root, rel, from_owner={"owner": "agent-B-B1",
                                                         "instance_code": "t-000002",
                                                         "task_id": "t-000002"},
                             why="selfheal:terminal-holder",
                             evidence="selfheal S2；原持有 t-000002",
                             store=st_h, apply=True, open_obligation=False)
    assert got.get("state") == "handed_over" and got.get("to") == "t-000004", got
    holder_h = dict((got.get("reading") or {}).get("holder") or {})

    st_a = _handover_ws(tmp_path / "adopt")
    got_a = MID.adopt_claim(
        st_a.root, rel, owner="agent-B-B2", task_id="t-000004", role="B",
        why="selfheal:terminal-holder",
        evidence="selfheal S2；原持有 t-000002；由 selfheal 转交：from_owner=agent-B-B1"
                 "（实例出生号 t-000002，台账号 t-000002）",
        instance_code="t-000004", instance="B2", store=st_a,
        identity={"actor": "agent-B-B2", "instance": "B2", "instance_code": "t-000004",
                  "attributed": True})
    assert got_a.get("ok") is True, got_a
    holder_a = dict(got_a.get("holder") or {})
    assert holder_h == holder_a, (holder_h, holder_a)


def test_h_anti_vacuum_a_bypassing_handover_is_caught_by_the_field_compare(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """把转交改成自己写 claims（绕过 adopt）⇒ 上面的逐字段一致必红。"""
    rel = "manuscripts/B/b-proof-000043.md"
    st = _handover_ws(tmp_path)

    def _bypass(*_a: Any, **_k: Any) -> dict[str, Any]:
        claims, _ok = MID._read_claims(st.root)
        holder = dict(claims.get(rel) or {})
        holder["owner"] = "bypass-owner"
        claims[rel] = holder
        MID._write_claims(st.root, claims)
        return {"ok": True, "holder": holder, "adopted_from": {}, "chain": []}

    monkeypatch.setattr(MH, "adopt_claim", _bypass)
    got = MID.handover_claim(st.root, rel, from_owner={"instance_code": "t-000002"},
                             why="selfheal:terminal-holder", store=st, apply=True)
    holder = dict((got.get("reading") or {}).get("holder") or {})
    assert holder.get("owner") == "bypass-owner", got


def test_h_anti_vacuum_removing_the_family_check_allows_cross_family_handover(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """族检查是承重的：摘掉它之后，F 也能被当成 B 稿的接盘者。"""
    rel = "manuscripts/B/b-proof-000043.md"
    st = _handover_ws(tmp_path)
    _task(st, "t-000009", role="F", status="running", instance="F1")

    def _cross(*_a: Any, **_k: Any) -> dict[str, Any]:
        return {"found": True, "code": "t-000009", "task_id": "t-000009",
                "role": "F", "instance": "F1", "actor": "agent-F-F1",
                "kind": "same_family", "candidates": [], "why": "夹具：跨族候选"}

    monkeypatch.setattr(MH, "_same_family_peer", _cross)
    normal = MID.handover_claim(st.root, rel, why="selfheal:terminal-holder",
                                store=st, apply=True)
    assert normal.get("state") != "handed_over", normal
    assert normal.get("code") == "adopt_family_forbidden", normal
    monkeypatch.setattr(MR, "_role_families", lambda role: tuple(MFAM.FAMILY_ORDER))
    bad = MID.handover_claim(st.root, rel, why="selfheal:terminal-holder",
                             store=st, apply=True)
    assert bad.get("state") == "handed_over", bad
    holder = _read_claims(st)["claims"][rel]
    assert holder.get("role") == "F", f"摘掉族检查后跨族转交没发生 ⇒ 反真空没打中：{holder}"


# ---------------------------------------------------------------- f 写口而非包装
def test_f_the_gate_is_in_the_port_not_the_tool_wrapper(tmp_path: pathlib.Path) -> None:
    """直接调 `manuscriptids.adopt_claim`（绕过工具面）也受同一族界。"""
    st = _ws(tmp_path)
    _task(st, "t-000009", role="F", status="running", instance="F9")
    rel = "manuscripts/B/b-proof-000043.md"
    _manuscript(st, rel)
    got = MID.adopt_claim(st.root, rel, owner="agent-F-F9", task_id="t-000009",
                          role="F", why="x", instance_code="t-000009", store=st)
    assert got.get("refused") == "adopt_family_forbidden", got
