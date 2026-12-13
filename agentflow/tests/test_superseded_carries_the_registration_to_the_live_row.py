# -*- coding: utf-8 -*-
"""判据：`superseded` 不是「载体作废」—— 已登记的路径要能搬到活行，并留痕。

## 病根（2026-12-13，真机 `projects/my-research-4`，只读取证）

`statements:000171` 的 `manuscripts` 已经同时含 `F/f-proof-000012.md` 与
`B/b-proof-000045.md`（`#1` 与 `#2`），正文 + `reviewed` 都在；它 2026-12-12T22:23:35
被判重、标成 `superseded`（`quote_reason` 写着「与 stmt:000172 同一引理…重复登记」）。
`obligations.registration_gap` 把 `superseded` 与 `refuted` 一起塞进
`_RETIRED_CARRIER_STATUSES` ⇒ 那两条义务永远 `gap=True`、理由写「不许拿它当收口对象」
——「这一份稿已经收下了」这件事被读成「载体坏了」，而 B 又没有任何入口把登记搬到
活行 `000172`（t-000143 / t-000145 就是这样卡住的）。

## 判据（每条两向）

| # | 造什么 | 期望 |
|---|---|---|
| a | 000171（superseded，`#1` 是 F/f-proof-000012.md）+ 000172（active），那份稿的正文与 reviewed 都在 `#1` | `gap=False`、`matched_by="carried_superseded"`、`resolved=000172`，并给出 `carried_from=000171` / `carried_to=000172` / `carried_proof_no=1` |
| b | 同一行的 `#2` 是 B/b-proof-000045.md，而义务键里写的是 `#p1`（稿自己的号段） | 按稿定位到 `#2`（`carried_proof_no=2`）—— 不拿 `#p1` 去读 `#1` 的另一份稿 |
| c | 活行还没有这一份正文（`#1` 是空的） | `gap=True`，但收口对象改成活行（`resolved=000172`、`matched_by="manuscript_owner_merged"`），理由里不再有「不许拿它当收口对象」 |
| d | `refuted`（被证否） | 仍然按「载体已作废」读（`manuscript_owner_retired`、`resolved=""`）—— 证否的命题没有收口对象 |
| e | 反真空：把「读出并进到哪一条活行」那一格摘掉 | a 回到改前读数（`gap=True` + `manuscript_owner_retired` + `resolved=""`） |
| f | 收工对账（`reconcile_registrations`）在 a 的现场 | 板项按证据收口成 `completed`，事件 note 里带着「并已并入活行 000172」（留痕落盘） |

零模型调用；`tmp_path` 工作区，不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import evidencebits as EB
from agentflow import obligations as OBL
from agentflow import store as ST
from agentflow.tools.conductor_tools import conductor_for

TS = "2026-12-13T07:00:00+08:00"
SHA12 = "b1" * 32
SHA45 = "b2" * 32
REL12 = "manuscripts/F/f-proof-000012.md"
REL45 = "manuscripts/B/b-proof-000045.md"
FULL = "设 G 是 n 个顶点的连通 k-正则图，2k>n，则 G 含三角形。"
PROOF12 = "1. 取一条最短奇圈；2. 由 2k>n 得相邻两顶点有公共邻点；3. 得三角形。"


def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _manuscript(st: ST.Store, rel: str, proof: str = PROOF12) -> None:
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + proof + "\n", encoding="utf-8")


def _row(st: ST.Store, sid: str) -> dict:
    return dict(next(r for r in st.rows("statements") if str(r.get("stmt_id")) == sid))


def _seed(tmp_path: pathlib.Path, *, retired_status: str = "superseded",
          first_body: str = PROOF12, merge_reason: str | None = None) -> ST.Store:
    """000171 与 000172 的现场：前者的 `#1`/`#2` 就是那两份稿，后者是活行。"""
    st = _ws(tmp_path)
    _manuscript(st, REL12)
    _manuscript(st, REL45, proof="1. 另一条证法：按度数计数。")
    reason = merge_reason if merge_reason is not None else (
        "与 stmt:000172 同一引理（陈述相似度 0.921、证明 0.471），重复登记；"
        "stmt:000205 只引 000172")
    bits = EB.bits_of(proof=True, proof_process=PROOF12, kind="lemma", reviewed=True,
                      reviewed_by={"verifier": "V", "verification_id": "v-000008",
                                   "verdict": "成立",
                                   "evidence": "verifications/000171.jsonl#v-000008",
                                   "proof_no": 1, "proof_sha256": SHA12})
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            "stmt_id": "000171", "kind": "lemma", "label": "x:000171",
            "status": retired_status, "statement_full": FULL, "statement_text": FULL,
            "origin": "own_result", "quote_verified": False, "quote_reason": reason,
            "manuscript_id": "000045",
            "manuscripts": {"1": REL12, "2": REL45},
            "manuscript_sha256": {"1": SHA12, "2": SHA45},
            "proof_text": first_body,
            "proofs": [{"proof_no": 2, "text": "1. 另一条证法：按度数计数。"}],
            "bits": bits})
        tx.upsert("statements", {
            "stmt_id": "000172", "kind": "lemma", "label": "x:000172",
            "status": "active", "statement_full": FULL, "statement_text": FULL,
            "origin": "own_result", "quote_verified": False,
            "quote_reason": "手稿收录（D 只递指针）",
            "manuscript_id": "000046",
            "manuscripts": {"1": "manuscripts/B/b-proof-000046.md"},
            "manuscript_sha256": {"1": "c" * 64},
            "proof_text": "1. 先把记号与前提列清。",
            "bits": EB.bits_of(proof=True, proof_process="x", kind="lemma")})
    #: V 台账那一行：义务是签落地那一刻开出来的，`registration_gap` 按正文 sha 认稿
    #: 走的正是这一行（`_manuscript_of_body_sha`）。没有它，对账只拿得到稿号。
    ledger = pathlib.Path(st.root) / "verifications" / "pending"
    ledger.mkdir(parents=True, exist_ok=True)
    (ledger / f"{SHA12}.jsonl").write_text(json.dumps(
        {"verification_id": "u-000219", "statement_id": "", "proof_sha256": SHA12,
         "proof_no": 1, "verdict": "成立", "manuscript": REL12,
         "object_path": REL12, "at": TS}, ensure_ascii=False) + "\n",
        encoding="utf-8")
    return st


def _gap(st: ST.Store, *, label: str, sha: str, rel: str) -> dict:
    return OBL.registration_gap(store=st, label=label, proof_sha=sha,
                                manuscript=rel, root=str(st.root))


# ============================================================ a / b 搬过去
def test_a_a_registered_path_carries_to_the_live_row(tmp_path):
    """a：`superseded` 那一行上的登记记录搬到它并入的活行，义务按「已收」读。"""
    st = _seed(tmp_path)
    got = _gap(st, label="000012#p1", sha=SHA12, rel=REL12)
    assert got["checked"] is True, got
    assert got["gap"] is False, got
    assert got["matched_by"] == "carried_superseded", got
    assert got["resolved_statement_id"] == "000172", got
    assert got["carried_from"] == "000171" and got["carried_to"] == "000172", got
    assert got["carried_proof_no"] == 1, got
    why = str(got.get("reason") or "")
    assert "000171" in why and "000172" in why and "已并入" in why, why
    assert "不许拿它当收口对象" not in why, why


def test_b_the_proof_number_comes_from_the_path_not_the_label(tmp_path):
    """b：`B/b-proof-000045.md` 在 000171 上是 `#2`，而义务键写的是 `#p1` ⇒ 按稿定位到 `#2`。"""
    st = _seed(tmp_path)
    got = _gap(st, label="000045#p1", sha=SHA45, rel=REL45)
    assert got["gap"] is False, got
    assert got["carried_proof_no"] == 2, got
    # 反真空（号段）：拿 `#p1` 去读 `#1`（F 那份稿）会把另一份稿的正文当成这一份的。
    assert _row(st, "000171")["manuscripts"]["1"] == REL12


# ============================================================ c / d 没得搬
def test_c_an_unregistered_body_is_rehomed_to_the_live_row(tmp_path):
    """c：活行还没有这一份正文 ⇒ 义务仍在，但收口对象改成活行（不再说"载体作废"）。"""
    st = _seed(tmp_path, first_body="")
    got = _gap(st, label="000012#p1", sha=SHA12, rel=REL12)
    assert got["gap"] is True, got
    assert got["matched_by"] == "manuscript_owner_merged", got
    assert got["resolved_statement_id"] == "000172", got
    why = str(got.get("reason") or "")
    assert "000172" in why, why
    assert "不许拿它当收口对象" not in why, why
    assert "要 B 把这一份正文登记进 000172" in why, why


def test_d_a_refuted_row_is_still_a_void_carrier(tmp_path):
    """d：`refuted`（被证否）仍按「载体已作废」读 —— 没有收口对象可指。"""
    st = _seed(tmp_path, retired_status="refuted")
    got = _gap(st, label="000012#p1", sha=SHA12, rel=REL12)
    assert got["gap"] is True, got
    assert got["matched_by"] == "manuscript_owner_retired", got
    assert got["resolved_statement_id"] == "", got


# ============================================================ e 反真空
def test_e_without_the_merge_target_the_old_reading_comes_back(tmp_path, monkeypatch):
    """e 反真空：把「读出并进到哪一条活行」那一格摘掉 ⇒ a 回到改前读数。"""
    st = _seed(tmp_path)
    monkeypatch.setattr(OBL, "_merge_target_of", lambda _store, _row: "")
    got = _gap(st, label="000012#p1", sha=SHA12, rel=REL12)
    assert got["gap"] is True, got
    assert got["matched_by"] == "manuscript_owner_retired", got
    assert got["resolved_statement_id"] == "", got
    assert "不许拿它当收口对象" in str(got.get("reason") or ""), got.get("reason")


# ============================================================ f 留痕
def test_f_the_carry_is_written_into_the_reconcile_trace(tmp_path):
    """f：收工对账按证据收口，事件 note 里带着「并已并入活行 000172」（盘上留痕）。"""
    st = _seed(tmp_path)
    cond = conductor_for(st)
    item_id = cond.open_item(
        kind="notice", role="B", expects="work", action="notice",
        summary="待收录：000012#p1", called_by="obligations.sweep",
        parent_task_id=None, depth=1,
        input_key=OBL.register_key("000012#p1", SHA12))
    out = OBL.reconcile_registrations(store=st, root=str(st.root))
    assert out["checked"] is True, out
    assert out["closed"] == [item_id], out
    assert out["left"] == [], out
    row = dict(next(r for r in st.rows("tasks") if str(r.get("task_id")) == item_id))
    assert str(row.get("item_state")) == "done", row
    assert str(row.get("item_close")) == "completed", row
    events = (pathlib.Path(st.root) / "data" / "events.jsonl").read_text(encoding="utf-8")
    notes = [json.loads(line) for line in events.splitlines() if line.strip()]
    mine = [n for n in notes if item_id in json.dumps(n, ensure_ascii=False)
            and "evidence" in str(n.get("note") or "")]
    assert mine, "收口那一笔没有事件 note"
    assert any("000172" in str(n.get("note") or "") for n in mine), mine[-3:]
