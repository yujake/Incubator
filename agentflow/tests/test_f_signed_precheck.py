# -*- coding: utf-8 -*-
"""判据：F 的出手闸在提交 `attack.step(product=…)` 之前先读「已签」三态。

## 现场（2026-12-02 业主裁定）

`temp/audit-burn/REPORT.md` §Q5：真机 `projects/paper-rewrite-2` 的 `attack.step`
132 次里 29 次被拒（$0.399），其中 3 次交的是已经拿签的稿。签落通知那一笔
（`d93dbcd3`）补的是"签落"事件；这一条补的是另一半：F 明明读得到 `signed=True`，
却仍然把同一份正文再送一遍。

## 判据

| # | 判据 | 红/绿端 |
|---|---|---|
| a | 已签 + 正文 sha 未变 ⇒ 受控拒 `already_signed`；拒信给签 id / 签于何时 / 无须再送审；稿一个字节不动；预检在命题形态闸之前（零新判） | 绿 |
| b | 已签 + 这一轮交的正文 sha 变了 ⇒ 预检放行（不报 `already_signed`；已签稿只读仍由 `manuscript_frozen` 管） | 绿 |
| c | `signed=False`（查过了、没签）⇒ 放行，照常落稿 | 绿 |
| d | `signed=None`（读不到）⇒ 不许拒；放行，且读数里记 `checked=False / state=unknown / 没查成` | 绿 |
| e | 反真空：把预检打成恒放行 ⇒ a 红（同一份已签稿不再被 `already_signed` 拒） | 红 |

零真机、零模型：命题形态闸与 `create_plan` 都走夹具（与
`test_a_signed_manuscript_is_frozen.py` 同一手法）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import vsigns as VS
from agentflow.agent_f import AgentF
from agentflow.agent_f import signedprecheck as SP

import test_a_signed_manuscript_is_frozen as FZT
from _credential_fixture import issue_credential


# ------------------------------------------------------------------ 夹具

def _gate(monkeypatch) -> dict:
    """命题形态闸打桩成"判过、合格"，并数它被调用了几次（"零新判"的读数）。"""
    seen = {"gate": 0}

    def fake_gate(self, *, full, kind, body, label, task_id=""):  # noqa: ANN001, ARG001
        seen["gate"] += 1
        return {"checked": True, "well_formed": True, "submittable": True,
                "conditions": "夹具：设…", "conclusion": "夹具：则…",
                "problems": [], "decision": "夹具：形态合规",
                "refused": "", "reason": "夹具：形态合规"}

    monkeypatch.setattr(AgentF, "_proposition_form_gate", fake_gate)
    return seen


def _setup(tmp_path: pathlib.Path, monkeypatch) -> tuple[object, AgentF, str, dict]:
    seen = _gate(monkeypatch)
    st = FZT._ws(tmp_path, seed=False)
    dep = FZT._citable(st)
    f = AgentF(st, config={"workspace_root": str(st.root)})
    made = f.create_plan(
        FZT.PROBLEM, "SIGNED-PRECHECK-FIXTURE",
        subgoals=[{"sid": "S1", "text": FZT.SUBGOAL, "owner": "F",
                   "testable": FZT.TESTABLE}],
        budget=dict(FZT.BUDGET))
    assert made.get("created") is True, made
    return st, f, str(made["plan_id"]), {"seen": seen, "dep": dep}


def _first(f: AgentF, plan_id: str, product: dict) -> dict:
    first = dict(f.tools.call("attack.step", plan_id=plan_id, product=product).data or {})
    assert first.get("action") == "proof", first
    assert first.get("manuscript_path"), first
    return first


def _sign(st, rel: str) -> dict:
    """把盘上那一份稿签住（签文件 + 三行台账都真；与冻结判据同一个夹具）。"""
    body = VS.manuscript_proof_body(
        (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")).strip("\n")
    issue_credential(st.root, proof_text=body, statement_id="",
                     manuscript=rel, artifact_path=rel)
    return {"body": body, "sha": VS._sign_sha(body)}


# ------------------------------------------------------------------ a

def test_a_a_signed_body_is_refused_as_already_signed(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """a：已签 + sha 未变 ⇒ `already_signed`，拒信给签 id / 时刻 / 无须再送审。"""
    st, f, plan_id, box = _setup(tmp_path, monkeypatch)
    product = FZT._proof_product(box["dep"])
    first = _first(f, plan_id, product)
    rel = str(first["manuscript_path"])
    signed = _sign(st, rel)
    before = (pathlib.Path(st.root) / rel).read_bytes()
    gate_before = box["seen"]["gate"]

    again = dict(f.tools.call("attack.step", plan_id=plan_id,
                              product=FZT._proof_product(box["dep"])).data or {})
    # `refusal` 不在 `attack.step` 的顶层返回里（既有形状：它随 history 落盘）。
    plan_row = next(dict(r) for r in st.rows("attack_plans")
                    if str(r.get("plan_id")) == plan_id)
    hist = dict((plan_row.get("history") or [])[-1])
    refusal = dict(hist.get("refusal") or {})
    pre = dict(hist.get("signed_precheck") or {})
    reason = str(again.get("reason") or "")

    assert again.get("action") == "no_change", again
    assert refusal.get("kind") == SP.ALREADY_SIGNED == "already_signed", refusal
    # 拒信三样：签 id / 签于何时 / 无须再送审（外加"已经拿签"这句人读的结论）
    assert str(refusal.get("sign_id") or ""), refusal
    assert str(refusal.get("sign_at") or ""), refusal
    assert "签 id" in reason and "签于" in reason, reason
    assert "无须再送审" in reason and "已经拿签" in reason, reason
    assert str(refusal.get("manuscript_path")) == rel, refusal
    # 读数三态：signed + refuse + 签 sha 与这一轮正文 sha 逐字相同
    assert pre.get("checked") is True and pre.get("state") == "signed", pre
    assert pre.get("verdict") == "refuse", pre
    assert pre.get("signed_sha") == signed["sha"] == pre.get("body_sha"), pre
    # 稿一个字节没动；命题形态闸没有再被问一次（预检在它之前）
    assert (pathlib.Path(st.root) / rel).read_bytes() == before
    assert box["seen"]["gate"] == gate_before, (
        "已签预检排在命题形态闸之后：这一轮又花了秘书那一次判断",
        box["seen"])
    # 受控拒进 history（不许无声）
    assert dict(hist.get("refusal") or {}).get("kind") == "already_signed", hist
    assert dict(hist.get("signed_precheck") or {}).get("state") == "signed", hist


# ------------------------------------------------------------------ b

def test_b_a_changed_body_is_not_refused_as_already_signed(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """b：已签 + 这一轮交的正文 sha 变了 ⇒ 预检放行（不报 already_signed）。"""
    st, f, plan_id, box = _setup(tmp_path, monkeypatch)
    product = FZT._proof_product(box["dep"])
    first = _first(f, plan_id, product)
    rel = str(first["manuscript_path"])
    signed = _sign(st, rel)

    changed = FZT._proof_product(box["dep"])
    changed["steps"] = [dict(s) for s in changed["steps"]]
    changed["steps"][-1]["text"] = str(changed["steps"][-1]["text"]) + "（修订版）"
    from agentflow.agent_f.manuscript import proof_body_text
    from agentflow import proofregistry as PR

    changed_sha = PR.proof_sha(proof_body_text(changed))
    assert changed_sha != signed["sha"], "夹具前提：改过的那一份正文 sha 必须变"

    again = dict(f.tools.call("attack.step", plan_id=plan_id,
                              product=changed).data or {})
    plan_row = next(dict(r) for r in st.rows("attack_plans")
                    if str(r.get("plan_id")) == plan_id)
    hist = dict((plan_row.get("history") or [])[-1])
    refusal = dict(hist.get("refusal") or {})
    pre = dict(hist.get("signed_precheck") or {})
    assert refusal.get("kind") != SP.ALREADY_SIGNED, again
    assert pre.get("checked") is True and pre.get("state") == "signed", pre
    assert pre.get("verdict") == "allow", pre
    assert pre.get("body_sha") == changed_sha, pre
    assert pre.get("signed_sha") == signed["sha"], pre
    # 放行到既有闸：已签稿本身仍然只读（`manuscript_frozen`），这不是预检拒的
    assert refusal.get("kind") == "manuscript_frozen", refusal


# ------------------------------------------------------------------ c

def test_c_an_unsigned_body_is_allowed(tmp_path: pathlib.Path, monkeypatch) -> None:
    """c：`signed=False`（查过了、没签）⇒ 放行，照常落稿。"""
    st, f, plan_id, box = _setup(tmp_path, monkeypatch)
    product = FZT._proof_product(box["dep"])
    _first(f, plan_id, product)

    again = dict(f.tools.call("attack.step", plan_id=plan_id,
                              product=FZT._proof_product(box["dep"])).data or {})
    plan_row = next(dict(r) for r in st.rows("attack_plans")
                    if str(r.get("plan_id")) == plan_id)
    pre = dict(((plan_row.get("history") or [])[-1].get("signed_precheck")) or {})
    assert again.get("action") == "proof", again
    assert pre.get("checked") is True and pre.get("state") == "unsigned", pre
    assert pre.get("verdict") == "allow", pre
    assert "没有签" in str(pre.get("why") or ""), pre


# ------------------------------------------------------------------ d

def test_d_an_unreadable_sign_is_allowed_and_recorded(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d：`signed=None`（读不到）⇒ 不许拒；放行，且读数记"没查成"。"""
    st, f, plan_id, box = _setup(tmp_path, monkeypatch)
    product = FZT._proof_product(box["dep"])
    _first(f, plan_id, product)

    from agentflow import manuscriptsubmission as MS

    monkeypatch.setattr(
        MS, "submission_reading",
        lambda *a, **kw: {"checked": False, "signed": None, "state": "unknown",
                          "problems": ["夹具：签表读不出来"], "why": "夹具：签表读不出来"})
    again = dict(f.tools.call("attack.step", plan_id=plan_id,
                              product=FZT._proof_product(box["dep"])).data or {})
    plan_row = next(dict(r) for r in st.rows("attack_plans")
                    if str(r.get("plan_id")) == plan_id)
    hist = dict((plan_row.get("history") or [])[-1])
    pre = dict(hist.get("signed_precheck") or {})
    assert dict(hist.get("refusal") or {}).get("kind") != SP.ALREADY_SIGNED, again
    assert again.get("action") == "proof", again
    assert pre.get("checked") is False, pre
    assert pre.get("state") == "unknown", pre
    assert pre.get("verdict") == "allow", pre
    assert "没查成" in str(pre.get("why") or ""), pre
    assert "读不到 ≠ 已签" in str(pre.get("why") or ""), pre


# ------------------------------------------------------------------ e 反真空

def test_e_without_the_precheck_a_signed_resubmit_is_not_already_signed(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """e（反真空）：把预检打成恒放行 ⇒ a 红（同一份已签稿不再被 already_signed 拒）。"""
    st, f, plan_id, box = _setup(tmp_path, monkeypatch)
    product = FZT._proof_product(box["dep"])
    first = _first(f, plan_id, product)
    _sign(st, str(first["manuscript_path"]))

    monkeypatch.setattr(
        SP, "precheck",
        lambda **kw: {"checked": True, "state": "unsigned", "verdict": "allow",
                      "why": "打桩：预检恒放行"})
    again = dict(f.tools.call("attack.step", plan_id=plan_id,
                              product=FZT._proof_product(box["dep"])).data or {})
    plan_row = next(dict(r) for r in st.rows("attack_plans")
                    if str(r.get("plan_id")) == plan_id)
    refusal = dict(((plan_row.get("history") or [])[-1].get("refusal")) or {})
    assert refusal.get("kind") != SP.ALREADY_SIGNED, (
        "打桩之后仍然报 already_signed —— 打桩没生效，反真空不成立", again)
    # 摘掉预检之后接着拒的是冻结闸（a 的绿确实来自预检那一步）
    assert refusal.get("kind") == "manuscript_frozen", refusal
