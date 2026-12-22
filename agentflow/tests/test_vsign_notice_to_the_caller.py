# -*- coding: utf-8 -*-
"""VSIGN-NOTIFY：签落 ⇒ 通知这一趟 V 任务的召唤者（业主 2026-12-01 裁定）。

## 业主逐字（唯一依据）

```text
「F 侧必须能看到 V 签落了，至少系统帮忙通知一声
 （毕竟发 V 签时没有 finding 报告可能 F 不知道）」
「不准确，应该是 V 发签时通知父代理，不只针对角色 F」
「幂等是没必要的，因为如果有 finding 则产出侧会改稿，
 如果 V 签落了则产出侧 final 了不会再送审」
```

## 这一条钉的是哪件事

签落在 `v_sign_flip._vsigns_write_after_flip`（`vsigns.issue` 写 `out/vsigns/<正文 sha>.json`
+ `vsigns.land` 把签块盖回稿），判定那一刻由 `AgentV._deliver_signed_manuscript` 走
`vreviews.deliver_signed` 投一条 `v-signed@` notice。收件人取 `conductor.current_parent()`
—— 与打回那两档（`vreviews.deliver_review` / `agent_loop.deliver_v_verdicts`）同一个取法，
不硬编码 "F"。

## 判据（含反真空与三态）

| # | 造什么 | 期望 |
|---|---|---|
| a' | 由 B 派 V（非 F）、三转干净 ⇒ 签落 | 板上恰好一条 `v-signed@`，`role="B"`、挂在那条 B 召唤号下（不是 F） |
| a'-body | 同上那条通知的正文 | 含 稿路径 + 正文 sha + 签 id + 签于时刻 + 「成立」+ 「无须再送审」 |
| b' | 同一个父再送同一份稿（已签） | `already_signed`：不再开第二条（状态机保证，不靠幂等键） |
| c' | 父号为空（没有 `current_parent`） | `receipt="undeliverable_named"`：稿与 sha 写进读数、不静默丢；`unknown` 另有一档 |
| c-wake | F 已完成（挂机）时签落 | 走既有 `open_item → _ensure_consumer → resume_runner` 把它叫起来（读数） |
| d | F 的读口 `submission_reading` | 已签/签于何时/签的 sha 三格都在（`signed` / `sign_at` / `signed_sha`） |
| e | 打回（有毛病）那一趟 | `v-review@` 照旧一条；`v-signed@` 零条（回归） |
| f | 反真空：摘掉 `vreviews.deliver_signed` | a' 必红（板上 0 条） |
| g | 反真空：把通知改成「无论签没签都发」 | e 必红（打回那一趟冒出 `v-signed@` —— 打回不许被签冒充） |
| h | 三态 | 读不到 ⇒ `unknown`；已签 ⇒ `signed`；无签 ⇒ `unsigned`（三者不折平） |

零模型调用（V 的三转与秘书判定都用预置回复）；不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow import conductor as CND
from agentflow import manuscriptsubmission as MSUB
from agentflow import secretary as SEC
from agentflow import verifications as VR
from agentflow import vreviews as VRV
from agentflow import vsigns as VS
from agentflow.agent_v import AgentV
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for

import test_sg1_v_review_and_auto_sign as SG

SHA = VR.text_sha(SG.PROOF)

_SEQ = {"n": 0}


def _ws(tmp_path: pathlib.Path) -> Store:
    return SG._ws(tmp_path)


def _put(st: Store) -> None:
    SG._put(st)


def _agent_row(st: Store, *, role: str = "F", status: str = "done",
               parent: str = "t-root", depth: int = 2) -> str:
    """落一条代理行（`kind` 空）：召唤者 / 收件人用它（真跑 `_ensure_consumer` 要有这一行）。"""
    from agentflow.conductor import Conductor

    _SEQ["n"] += 1
    return Conductor._write_new_row(
        conductor_for(st), {
            "task_id": "", "role": role, "action": "", "called_by": "M",
            "parent_task_id": parent, "depth": depth,
            "input_key": f"@t:{role}:{_SEQ['n']}",
            "status": status, "outcome": "ok", "refusal_reason": None,
            "instance": f"{role}#1", "detail": "夹具", "error": None,
            "started_at": SG.TS, "ended_at": SG.TS, "tokens": 0, "usd": 0.0,
            "artifacts": [], "inputs": [],
        }, note="probe:agent")


def _rows(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("tasks")]


def _sign_items(st: Store) -> list[dict]:
    return [r for r in _rows(st)
            if str(r.get("input_key") or "").startswith(VRV.SIGNED_PREFIX)]


def _review_items(st: Store) -> list[dict]:
    return [r for r in _rows(st)
            if str(r.get("input_key") or "").startswith(VRV.REVIEW_PREFIX)]


def _clean_agent(st: Store) -> AgentV:
    return SG._agent(st, SG._ReviewSeam([SG.CLEAN_REPLY]),
                     SG._Seam({"v_reply_defect": [SG._axis(SEC.V_REPLY_CLEAN)]}))


def _fault_agent(st: Store) -> AgentV:
    return SG._agent(st, SG._ReviewSeam([SG.CLEAN_REPLY, SG.FAULT_REPLY]),
                     SG._Seam({"v_reply_defect": [SG._axis(SEC.V_REPLY_CLEAN),
                                                  SG._axis(SEC.V_REPLY_FAULT,
                                                           defect_kind="math")]}))


def _submit(parent: str, role: str, *, task: str = "t-v-000001"):
    return CND.calling_as(task, "V", parent_task_id=parent, parent_role=role)


# ================================================== a'：收件人 = 召唤者（不是硬编码 F）

@pytest.mark.parametrize("caller", ["B", "E"])
def test_a_sign_landing_notifies_the_caller_not_a_hardcoded_f(tmp_path, caller):
    """非 F 的父派 V ⇒ 签落时通知那个父；板上恰好一条 `v-signed@`。

    为什么只取 B / E：签的落块者只认 `vsigns.SECRETARY_OF = (F, B, E)`（收方秘书，
    "不许自己给自己签"）——D 派 V 那一趟连签都颁发不出来（`not_a_secretary`），
    那一档测的是发签闸、不是本通知。D 那一半在下面按"收件人跟着召唤者走"单测。
    """
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role=caller)
    with _submit(parent, caller):
        got = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)

    assert got["sign_issuance"]["issued"] is True, got["sign_issuance"]
    items = _sign_items(st)
    assert len(items) == 1, [(r.get("task_id"), r.get("role"), r.get("input_key"))
                             for r in items]
    one = items[0]
    assert one["role"] == caller, one
    assert str(one.get("parent_task_id") or "") == parent, one
    assert one["kind"] == "notice" and one["expects"] == "ack", one
    # 2026-12-22（O10 task_depth_discontinuous 根因）：父行 depth=2 ⇒ 通知必须是 3，
    # 不再由 `_deliver` 写死 1。
    assert int(one.get("depth") or 0) == 3, one


def test_a_direct_delivery_follows_the_caller_role_whatever_it_is(tmp_path):
    """通知的收件人就是 `current_parent()` 那位 —— 角色是 D 也照投（不硬编码 F）。"""
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="D")
    with _submit(parent, "D"):
        got = VRV.deliver_signed(
            st, root=st.root, manuscript=SG.REL, proof_sha256=SHA,
            sign_rel=f"{VS.SIGNS_DIR}/{SHA}.json",
            ledger=f"verifications/{SG.SID}.jsonl", verification_id="u-000001",
            streak=3, need=3, by="secretary:F", review_call="9f357d8ca770",
            sign_at=SG.TS, verdict="成立")
    assert got["receipt"] == "delivered", got
    one = _sign_items(st)[0]
    assert one["role"] == "D" and one["parent_task_id"] == parent, one


def test_a_the_notice_body_carries_all_five_facts(tmp_path):
    """正文必须带齐：稿路径 / 正文 sha / 签 id 与时刻 / 「成立」/「无须再送审」。"""
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="F")
    with _submit(parent, "F"):
        got = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)

    detail = _sign_items(st)[0]["detail"]
    sign_rel = f"{VS.SIGNS_DIR}/{SHA}.json"
    sign_doc = json.loads((pathlib.Path(st.root) / sign_rel).read_text(encoding="utf-8"))
    assert SG.REL in detail, detail                     # 稿路径
    assert SHA in detail, detail                        # 正文 sha
    assert sign_rel in detail, detail                   # 签 id（签文件路径）
    assert f"签于：{sign_doc['at']}" in detail, detail  # 签于时刻
    assert "成立" in detail, detail                     # 判词
    assert "无须再送审" in detail, detail               # 结论
    assert "零 finding" in detail, detail


# ================================================== b'：再送同一份稿不多开

def test_b_resubmitting_a_signed_manuscript_opens_no_second_notice(tmp_path):
    """签落之后同一个父再送同一份稿 ⇒ `already_signed`，板上仍只有一条通知。

    业主：「幂等是没必要的」—— 不多开不是靠幂等键，而是状态机：签落了 ⇒ 产出侧
    final、不再送审；万一再送，V 侧按"稿上已有盖住同一份正文的签块"短接。
    """
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="F")
    with _submit(parent, "F"):
        first = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)
    assert first["sign_issuance"]["issued"] is True, first["sign_issuance"]
    assert len(_sign_items(st)) == 1

    with _submit(parent, "F", task="t-v-000002"):
        second = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)
    assert second.get("checked") is True, second
    assert str(second.get("reason") or "") == "already_signed", second
    assert len(_sign_items(st)) == 1, "同一份已签的稿再送，竟然又开了一条签落通知"


# ================================================== c'：父号为空 ⇒ 三态读数

def test_c_no_caller_records_the_notice_as_undeliverable_named(tmp_path):
    """父号为空 ⇒ 读数点名"本该通知谁 / 哪份稿 / 哪个 sha"，不静默丢。"""
    st = _ws(tmp_path)
    conductor_for(st)     # 有主控，但这一趟不在任何召唤里
    got = VRV.deliver_signed(
        st, root=st.root, manuscript=SG.REL, proof_sha256=SHA,
        sign_rel=f"{VS.SIGNS_DIR}/{SHA}.json", ledger="verifications/000007.jsonl",
        verification_id="u-000001", streak=3, need=3, by="secretary:F",
        review_call="9f357d8ca770", sign_at=SG.TS, verdict="成立",
        label="000007#p1")

    assert got["checked"] is False, got
    assert got["state"] == "undelivered", got
    assert got["receipt"] == "undeliverable_named", got
    assert SG.REL in got["reason"] and SHA in got["reason"], got
    assert _sign_items(st) == [], "没有收件人的通知竟然落成了一条无主板项"


def test_c_unknown_is_its_own_receipt(tmp_path):
    """没有主控 ⇒ `unknown`：既不是「送到了」，也不是「没送到」。"""
    st = _ws(tmp_path)                       # 不调 conductor_for
    got = VRV.deliver_signed(
        st, root=st.root, manuscript=SG.REL, proof_sha256=SHA,
        sign_rel="", ledger="", verification_id="", streak=3, need=3,
        review_call="x", sign_at=SG.TS, verdict="成立")
    assert got["receipt"] == "unknown", got
    assert got["receipt"] in VRV.DELIVERY_RECEIPTS


# ================================================== c-wake：F 挂机被叫醒（既有那条路）

def test_c_a_sign_notice_wakes_a_parked_f_through_the_existing_lifeline(tmp_path):
    """F 已完成（挂机）时签落 ⇒ 走既有 `open_item → _ensure_consumer` 把它按同号叫起来。

    这是"送达语义沿用既有"那一半：不新造机制，只把 `resume_runner` 的读数贴出来。
    """
    st = _ws(tmp_path)
    _put(st)
    cond = conductor_for(st)
    parent = _agent_row(st, role="F", status="done")
    woken: list[tuple[str, dict]] = []
    cond.resume_runner = lambda tid, **kw: woken.append((tid, dict(kw)))

    with _submit(parent, "F"):
        got = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)

    assert got["sign_issuance"]["issued"] is True, got["sign_issuance"]
    reading = dict(cond.last_consumer_reading or {})
    assert reading.get("recipient") == parent, reading
    assert reading.get("started") is True, reading
    assert woken and woken[0][0] == parent, woken


# ================================================== d：F 的读口三格

def test_d_the_reading_shows_signed_at_and_signed_body_sha(tmp_path):
    """`manuscripts.submission_reading` 的三格：已签 / 签于何时 / 签的正文 sha。"""
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="F")
    with _submit(parent, "F"):
        got = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)
    assert got["sign_issuance"]["issued"] is True

    read = MSUB.submission_reading(st, st.root, manuscript=SG.REL)
    assert read["signed"] is True, read
    assert MSUB.sign_state_of(read) == MSUB.SIGN_SIGNED, read
    assert read["sign_at"], read
    assert read["signed_sha"] == SHA, read
    assert read["why"].startswith("签状态 signed"), read["why"]


# ================================================== e：打回那条既有通知不受影响

def test_e_a_fault_run_still_delivers_the_review_notice_and_no_sign_notice(tmp_path):
    """有毛病 ⇒ `v-review@` 照旧一条；`v-signed@` 零条（打回不许被签冒充）。"""
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="F")
    with _submit(parent, "F"):
        got = _fault_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)

    assert got["sign_issuance"]["issue"] is False, got["sign_issuance"]
    reviews = _review_items(st)
    assert len(reviews) == 1, [_r.get("task_id") for _r in reviews]
    assert reviews[0]["role"] == "F" and reviews[0]["parent_task_id"] == parent, reviews[0]
    assert _sign_items(st) == [], "打回那一趟竟然开了一条签落通知"


def test_e_the_rejection_item_chain_is_unchanged(tmp_path):
    """`agent_loop.deliver_v_verdicts` 那条打回项照旧：`v-verdict@<label>@<vid>@<收件人>`。"""
    st = _ws(tmp_path)
    _put(st)
    cond = conductor_for(st)
    parent = _agent_row(st, role="F")
    detail = {
        "stmt_id": SG.SID, "proof_no": 1, "label": f"{SG.SID}#p1",
        "verdict": "有毛病", "unresolved_errors": 1,
        "verification_id": "v-000009", "ledger": f"verifications/{SG.SID}.jsonl",
        "steps": [2], "defect_step": 2,
        "finding": {"step": 2, "kind": "k", "detail": "第 2 步的记号没有定义"},
        "findings": [{"step": 2, "kind": "k", "detail": "第 2 步的记号没有定义"}],
        "findings_total": 1, "in_sync": True, "proof_sha256": SHA,
        "washed": "", "via": "verdict",
    }
    got = AL.deliver_v_verdicts(cond, task_id=parent, depth=1, role="F",
                                details=[detail])
    assert got["checked"] is True and len(got["opened"]) == 1, got
    key = [r for r in _rows(st) if r["task_id"] == got["opened"][0]][0]["input_key"]
    assert key == f"{AL.V_VERDICT_ITEM_PREFIX}{SG.SID}#p1@v-000009@{parent}", key


# ================================================== f：反真空（摘掉通知 ⇒ a' 红）

def test_f_anti_vacuum_without_the_notification_step_a_turns_red(tmp_path, monkeypatch):
    """把 `vreviews.deliver_signed` 摘成空转 ⇒ 签照落，但 a' 量到的那条必须消失。"""
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="F")
    monkeypatch.setattr(VRV, "deliver_signed",
                        lambda *a, **k: {"checked": True, "receipt": "delivered",
                                         "state": "dispatched", "opened": []})
    with _submit(parent, "F"):
        got = _clean_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)

    block = (pathlib.Path(st.root) / SG.REL).read_text(encoding="utf-8")
    assert "已签=true" in block, "签块没落 ⇒ 这一条反真空量的不是通知"
    assert _sign_items(st) == [], "通知那一步已经摘掉了，板上却还有一条"


# ================================================== g：反真空（无条件发 ⇒ e 红）

def test_g_anti_vacuum_sending_unconditionally_would_impersonate_the_rejection(
        tmp_path, monkeypatch):
    """把「签落才通知」那道闸摘成「无论签没签都发」⇒ 打回那一趟会冒出 `v-signed@`。

    做法：在打回那条路径的落点（`_publish_v_review`，每一趟 fault 都走）上追加一条
    无条件的 `deliver_signed`。于是 e 的 `_sign_items(st) == []` 会当场变红 ——
    这就是 e 量到的"打回不许被签冒充"。
    """
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)
    parent = _agent_row(st, role="F")

    original = AgentV._publish_v_review

    def _publish_and_misnotify(self, **kw):
        out = original(self, **kw)
        VRV.deliver_signed(
            self.store, root=self.workspace_root,
            manuscript=str(kw.get("manuscript") or ""), proof_sha256=SHA,
            sign_rel="", ledger="", verification_id="", streak=0, need=3,
            review_call="fake-call", sign_at=SG.TS, verdict="成立")
        return out

    monkeypatch.setattr(AgentV, "_publish_v_review", _publish_and_misnotify)
    with _submit(parent, "F"):
        got = _fault_agent(st).verify_proof(
            SG.SID, proof_text=SG.PROOF, proof_manuscript=SG.REL)

    assert got["sign_issuance"]["issue"] is False, got["sign_issuance"]
    assert _sign_items(st), ("反真空失效：无条件发签落通知时，打回那一趟却没有冒出 "
                             "v-signed@ —— e 的那条断言量不到「打回被签冒充」")


# ================================================== h：三态不折平

def test_h_unknown_is_not_folded_into_unsigned(tmp_path, monkeypatch):
    """读不到 ⇒ unknown、已签 ⇒ signed、无签 ⇒ unsigned；三者不许折平。"""
    st = _ws(tmp_path)
    _put(st)
    conductor_for(st)

    # ① 无签：查过了、盘上没有这一份正文的签
    unsigned = MSUB.submission_reading(st, st.root, manuscript=SG.REL)
    assert unsigned["signed"] is False, unsigned
    assert MSUB.sign_state_of(unsigned) == MSUB.SIGN_UNSIGNED, unsigned

    # ② 读不到：签表读不出来 ⇒ unknown（不是 unsigned）
    monkeypatch.setattr(
        VS, "credential_reading",
        lambda root, sha: {"checked": False, "found": False, "sign": {},
                           "path": "", "artifact_sha": "", "recomputable": False,
                           "why": "夹具：签表读不出来"})
    unknown = MSUB.submission_reading(st, st.root, manuscript=SG.REL)
    assert unknown["signed"] is None, unknown
    assert MSUB.sign_state_of(unknown) == MSUB.SIGN_UNKNOWN, unknown
    assert unsigned["signed"] is not unknown["signed"], "unknown 被折成了 unsigned"

    # ③ 已签：签文件在且复算通过
    monkeypatch.setattr(
        VS, "credential_reading",
        lambda root, sha: {"checked": True, "found": True, "recomputable": True,
                           "sign": {"at": SG.TS, "verdict": "成立"},
                           "path": f"{VS.SIGNS_DIR}/{sha}.json",
                           "artifact_sha": sha, "why": "夹具：复算通过"})
    signed = MSUB.submission_reading(st, st.root, manuscript=SG.REL)
    assert signed["signed"] is True, signed
    assert MSUB.sign_state_of(signed) == MSUB.SIGN_SIGNED, signed
    assert len({MSUB.sign_state_of(unsigned), MSUB.sign_state_of(unknown),
                MSUB.sign_state_of(signed)}) == 3
