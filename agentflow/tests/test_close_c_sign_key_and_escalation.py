# -*- coding: utf-8 -*-
"""收口修路 C 的判据：认签键（稿路径, 正文 sha）、逐路径受控码、escalate 上行。

## 为什么有这一份（R1 现场）

全量 #80 的 6 条红落在三个行为口径上（`temp/closure/fails80.txt`）：

1. 认签键改成（稿路径, 正文 sha）之后，`f-proof-<命题号>` 上那一签不再覆盖
   `b-proof-<命题号>` 那一份稿 —— 三处「第二遍改写」的夹具签错了稿；
2. 签之前的稿文件匹配闸（`statement_manuscript_mismatch`）排在「逐路径记录读不出来」
   那道闸之前 ⇒ `test_manuscripts_are_per_path` 的 d 格换了受控码；
3. 循环多了一条「自己那一行已是终态 ⇒ `stop_file`」的判据 ⇒ 两个 escalate 夹具
   在第 0 步就停（一个的行是阻塞式 `summon` 跑完的 `done`，另一个把同角色的第二条
   顶趟行开出来，第一条被扫成 `failed`）—— 产品没有挡住上行。

## 这一份钉什么（每一格都带反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a1 | 第二遍改写的那一签盖在 `f-proof-<号>` 上（同一命题、同一份正文 sha） | 认不到 ⇒ 受控拒 `proof_without_v_sign`，正文不换（认签键里的「路径」在承重） |
| a2 | 同一笔，签盖在第二遍将要落的 `b-proof-<号>` 上 | 过闸；正文换成优化版，第一遍的引文四栏沿用 |
| a3 | 同一命题的第二份证明：签盖在它自己那一份 `f-proof-<号>` 上 | 收录成功，证明清单是 `[1, 2]`，`sign_reading` 对 #2 说 `signed` |
| a4 | 逐路径记录（`manuscripts`）写成读不出来的形状 | 受控拒 `statement_manuscript_mismatch`（V 的码表里的取值），零发签 |
| b1 | 反真空（认签键）：把唯一的键换成「只比正文 sha」 | a1 那一条拒消失（签错稿也收）⇒ 路径那一半真的在承重 |
| b2 | 反真空（逐路径）：把签之前的稿文件匹配闸打桩成恒放行 | a4 的受控码退回 `bad_manuscript_name` ⇒ 这个码不是白给的 |
| b3 | 反真空（上行）：不开回第 7 层那一行（它已经是 `done`） | 循环第 0 步以 `stop_file` 收工、一条上行都不写 ⇒ d 的绿不是"闸没工作" |
| d | 第 7 层（台账 depth 6）真跑一趟：派子被拒 ⇒ `conductor.escalate` | `stop_reason=escalated`（不是 `stop_file`）、父的收件箱多一条、自己不多出子任务 |

夹具复用同批已修的用例模块（本仓既有的做法：`tests/test_manuscripts_are_per_path.py`
就从别的用例模块 import 夹具）；这一份不重新铺一遍现场，只把"这一格为什么承重"
钉在反真空那一侧。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
_TESTS = pathlib.Path(__file__).resolve().parent
for _path in (_SRC, _TESTS):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import conftest  # noqa: E402

import test_b_optimized_pass_is_not_verbatim_gated as OPT  # noqa: E402
import test_depth_exceeded_says_escalate_to_parent as DEP  # noqa: E402
import test_manuscripts_are_per_path as PP  # noqa: E402
import test_numeric_evidence_is_same_statement as NUM  # noqa: E402

from agentflow import verifications as VR  # noqa: E402
from agentflow import vsigns as VS  # noqa: E402
from agentflow.agent_loop import AgentLoop  # noqa: E402
from agentflow.agent_v import AgentV  # noqa: E402
from agentflow.agent_v import core as VC  # noqa: E402
from agentflow.llmseam import LlmSeam  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402

#: 认签键里"路径"那一半的反例：同一命题、同一份正文，签盖在 F 那一份稿上。
def _f_path(sid: str) -> str:
    return f"manuscripts/F/f-proof-{sid}.md"


def _second_pass(tmp_path: pathlib.Path, sign_on) -> dict:
    """第一遍摘录 + 第二遍改写（签盖在 `sign_on(命题号)` 给出的那一份稿上）。"""
    st = OPT._store(tmp_path)
    first = OPT._first(st)
    assert first.get("ok") is True, first
    sid = str(first.get("stmt_id") or "")
    before = OPT._row(st)
    conftest.sign_for_the_gate(st.root, statement_id=sid, proof_text=OPT.OPT,
                               store=st, manuscript=sign_on(sid))
    got = OPT._b(st).register_statement(
        statement_full=OPT.FULL, statement_text="", kind="theorem", label="主定理",
        origin="external_lit", source_lit_id=OPT.LIT, page_range={"start": 1},
        proof_text=OPT.OPT)
    return {"sid": sid, "before": before, "got": got, "row": OPT._row(st)}


def _unreadable_per_path(tmp_path: pathlib.Path) -> tuple:
    """逐路径记录写成读不出来的形状（`manuscripts` 不是映射）的那个现场。"""
    st, sid = PP._scene(tmp_path)
    PP._write(st, PP.REL1, PP._manuscript(sid, PP.P1_REWRITE))
    with st.tx("statements", actor="close-c") as tx:
        one = tx.find("statements", stmt_id=sid)
        one["manuscripts"] = "不是映射（坏形状）"
        tx.upsert("statements", one)
    return st, sid


# ====================================================================== a1 签错稿 ⇒ 认不到
def test_a1_a_sign_on_another_manuscript_does_not_cover_this_one(
        tmp_path: pathlib.Path) -> None:
    """a1：签盖在 `f-proof-<号>` 上（同号、同 sha）⇒ 第二遍那一笔受控拒。"""
    wrong = _second_pass(tmp_path / "wrong", _f_path)
    assert wrong["got"].get("ok") is False, wrong["got"]
    assert wrong["got"].get("kind") == "proof_without_v_sign", wrong["got"]
    assert str(wrong["row"].get("proof_text") or "") == str(
        wrong["before"].get("proof_text") or ""), "被拒的第二遍却把正文换了"
    gate = dict(wrong["got"].get("proof_gate") or {})
    assert gate.get("applicable") is True and gate.get("missing") == [1], gate


# ====================================================================== a2 签对稿 ⇒ 过闸且沿用
def test_a2_the_same_sign_on_the_landing_manuscript_covers_it(
        tmp_path: pathlib.Path) -> None:
    """a2：签盖在第二遍将要落的那一份 `b-proof-<号>` 上 ⇒ 过闸、引文四栏沿用。"""
    right = _second_pass(tmp_path / "right", OPT._rewrite_path)
    assert right["got"].get("ok") is True, right["got"]
    assert str(right["row"].get("proof_text") or "") == OPT.OPT, right["row"]
    assert right["row"].get("quote_verified") is True, right["row"]
    assert str(right["row"].get("quote_span") or "") == str(
        right["before"].get("quote_span") or ""), right["row"]
    read = dict(right["got"].get("quote_second_pass") or {})
    assert read.get("action") == "kept_from_first_pass", read


# ====================================================================== a3 第二份证明各签各的稿
def test_a3_a_second_proof_path_is_signed_on_its_own_manuscript(
        tmp_path: pathlib.Path) -> None:
    """a3：同一命题的第二份证明，签盖在它自己那一份稿上 ⇒ 收录成功、清单 [1, 2]。"""
    store = NUM._store(tmp_path)
    sid = NUM._first_proof(store)
    rel = NUM._proof_manuscript(store, sid=sid, proof_text=NUM.P2, proposition=NUM.S1)
    NUM._sign_proof(store, sid=sid, proof_no=2, proof_text=NUM.P2, manuscript=rel)
    got = NUM._register_proof(store, NUM.Seam(keywords=["弦长函数"], found=sid),
                              NUM.S2, rel)
    assert got.get("ok") is True, got
    row = NUM._rows(store)[0]
    assert [int(no) for no, _text in VR.proof_list(row)] == [1, 2], row
    read = VS.sign_reading(store.root, statement_id=sid, proof_text=NUM.P2,
                           proof_no=2, store=store)
    assert str(read.get("state") or "") == "signed", read
    assert str((read.get("credential") or {}).get("manuscript", {}).get("effective_path")
               or "") == rel, read.get("credential")


# ====================================================================== a4 逐路径记录读不出来
def test_a4_an_unreadable_per_path_record_is_a_controlled_refusal(
        tmp_path: pathlib.Path) -> None:
    """a4：`manuscripts` 读不出来 ⇒ `statement_manuscript_mismatch`、零发签。"""
    st, sid = _unreadable_per_path(tmp_path)
    with PP._submitted_by_f("t-close-c-a4"):
        got = PP._v(st).verify_proof(sid, proof_manuscript=PP.REL1)
    assert got.get("checked") is False, got
    assert got.get("kind") == "statement_manuscript_mismatch", got
    assert got.get("reason") == "statement_manuscript_mismatch", got
    assert got.get("kind") in VC.V_VERIFY_PROOF_KINDS, got.get("kind")
    detail = str(got.get("detail") or "")
    assert PP.REL1 in detail and PP.REL2 in detail, detail
    assert got.get("verification_id") == "" and got.get("proof_sha256") == "", got
    assert PP._signed(st, PP.REL1, PP.P1_REWRITE)["signed"] is False, (
        "被拒之后稿上还落了签 ⇒ 这一格没在挡")


# ====================================================================== b1 反真空：丢路径那一半
def test_b1_a_path_blind_key_accepts_the_wrong_manuscript(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b1（反真空）：认签键只剩「正文 sha」⇒ a1 的那条拒消失（签错稿也能收）。"""
    real = VS.sign_manuscript_matches

    def _sha_only(sign, *, target_path, target_sha="", ledger_path=""):
        out = dict(real(sign, target_path=target_path, target_sha=target_sha,
                        ledger_path=ledger_path))
        sha_ok = bool(out.get("sha_matched"))
        out.update(matched=sha_ok, path_matched=True, sha_matched=sha_ok,
                   code=("" if sha_ok else VS.SIGN_MANUSCRIPT_MISMATCH),
                   why="打桩：只比正文 sha（认签键里路径那一半被摘掉）")
        return out

    monkeypatch.setattr(VS, "sign_manuscript_matches", _sha_only)
    wrong = _second_pass(tmp_path, _f_path)
    # 2026-12-06（依赖面/载体必做之后）：摘掉路径那一半，拦住它的换成"签的载体不在盘上"
    # 这一道（写回稿/载体验证）。这条判据的语义于是变成：a1 的拒不是载体验证给的
    # —— 拒的理由换了来源，而不是"这一笔本来就不该被拒"。
    got = wrong["got"]
    assert got.get("kind") == "proof_text_needs_a_manuscript_sign", (
        "把路径那一半摘掉之后，这一笔该被载体验证拦住（而不是路径不匹配）", got)
    assert "载体" in str(got.get("error") or ""), got
    # 被载体验证拦住 => 正文没换（与 before 逐字相同；不许"拒了却换了正文"）
    assert str(wrong["row"].get("proof_text") or "") == str(
        wrong["before"].get("proof_text") or ""), wrong["row"]


# ====================================================================== b2 反真空：摘掉稿文件匹配闸
def test_b2_dropping_the_manuscript_mismatch_gate_brings_the_old_code_back(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b2（反真空）：把签之前的稿文件匹配闸打桩成恒放行 ⇒ a4 的受控码退回旧的那个。"""
    monkeypatch.setattr(AgentV, "_statement_manuscript_gate",
                        lambda self, **_kw: None)
    st, sid = _unreadable_per_path(tmp_path)
    with PP._submitted_by_f("t-close-c-b2"):
        got = PP._v(st).verify_proof(sid, proof_manuscript=PP.REL1)
    assert got.get("checked") is False, got
    assert got.get("kind") == "bad_manuscript_name", (
        "摘掉稿文件匹配闸之后 a4 的码没变 ⇒ 那个码不是这道闸给的", got)


# ====================================================================== b3 反真空：终态行必停
def _seventh_layer(tmp_path: pathlib.Path) -> dict:
    """第 7 层那张现场（`_seventh` 用阻塞式 summon 造行 ⇒ 那一行回来就是 `done`）。"""
    env = DEP._workspace(tmp_path)
    DEP._fifth(env)
    DEP._sixth(env)
    seventh = DEP._seventh(env)
    refused = DEP._over_the_depth(env)
    assert refused.outcome == "refused" and refused.refusal_reason == "depth_exceeded", refused
    gateway = DEP._Gateway([
        DEP._summon_reply("H", "列 findings"),
        DEP._escalate_reply("我把这件列 findings 的活交给你：第 7 层派不出去了")])
    seam = LlmSeam(role="B", session_root=env["root"], gateway=gateway,
                   price=(0.0, 0.0), sid=DEP.SID)
    loop = AgentLoop(role="B", session_root=env["root"],
                     registry=build_registry(store=env["store"],
                                             conductor=env["cond"]).registry,
                     seam=seam, conductor=env["cond"], store=env["store"],
                     sid=DEP.SID, auto_secretary=False)
    run = loop.run("把这件列 findings 的活派出去（第 7 层）", summoned_by="A",
                   my_task_id=seventh, parent_task_id=str(env["rows"]["A6"]), depth=6)
    return {"env": env, "seventh": seventh, "run": run}


def test_b3_without_reopening_the_own_row_the_loop_stops_at_step_zero(
        tmp_path: pathlib.Path) -> None:
    """b3（反真空）：那一行还是 `done` ⇒ 第 0 步 `stop_file`、一条上行都不写。

    证明 d 的绿来自"夹具先把那一行开回 running"，不是"产品把上行关掉了"：
    同一份现场只要不开回，就仍然按那条现行判据停在 `stop_file`。
    """
    ctx = _seventh_layer(tmp_path)
    run = ctx["run"]
    assert run.stop_reason == "stop_file", (run.stop_reason, run.final)
    assert list(getattr(run, "steps", []) or []) == [], run.steps
    assert DEP._inbox_escalations(ctx["env"]["root"], "A") == [], (
        "第 0 步就停的那一趟竟然写了一条上行")
    assert any("终态" in str(note) for note in (run.notes or [])), run.notes


# ====================================================================== d 真跑一次上行
def test_d_escalating_from_the_seventh_layer_really_lands_in_the_parent(
        tmp_path: pathlib.Path) -> None:
    """d：第 7 层先派子（被拒）→ 上行交给父 ⇒ `escalated`、父的收件箱多一条、零子任务。"""
    env = DEP._workspace(tmp_path)
    DEP._fifth(env)
    DEP._sixth(env)
    seventh = DEP._seventh(env)
    parent_id = str(env["rows"]["A6"])
    DEP._over_the_depth(env)
    DEP._reopen_row(env, seventh)      # 夹具前提：这一趟循环就是 B7 在跑这一行
    gateway = DEP._Gateway([
        DEP._summon_reply("H", "列 findings"),
        DEP._escalate_reply("我把这件列 findings 的活交给你：第 7 层派不出去了")])
    seam = LlmSeam(role="B", session_root=env["root"], gateway=gateway,
                   price=(0.0, 0.0), sid=DEP.SID)
    loop = AgentLoop(role="B", session_root=env["root"],
                     registry=build_registry(store=env["store"],
                                             conductor=env["cond"]).registry,
                     seam=seam, conductor=env["cond"], store=env["store"],
                     sid=DEP.SID, auto_secretary=False)
    run = loop.run("把这件列 findings 的活派出去（第 7 层）", summoned_by="A",
                   my_task_id=seventh, parent_task_id=parent_id, depth=6)

    assert run.stop_reason == "escalated", (run.stop_reason, run.final)
    assert run.stop_reason != "stop_file", "上行被那条「自己那一行」的判据挡掉了"
    assert len(getattr(run, "steps", []) or []) == 2, [s.shape for s in run.steps]
    got = DEP._inbox_escalations(env["root"], "A")
    assert len(got) == 1, [m.get("subject") for m in got]
    assert str(got[0]["escalation"].get("to_task_id") or "") == parent_id, got[0]
    assert str(got[0]["escalation"].get("kind") or "") == "reroute", got[0]
    assert DEP._in_flight_children_of(env, seventh) == [], "上行之后还在飞着子任务"
    assert [k for k in DEP._children_of(env, seventh)
            if str(k.get("outcome") or "") == "ok"] == [], DEP._children_of(env, seventh)

