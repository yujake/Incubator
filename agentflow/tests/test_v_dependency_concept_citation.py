# -*- coding: utf-8 -*-
"""VDSEM：V 侧承认「概念 / 定义是合法依赖」（业主 2026-12-01 逐字：「明确：概念是合法依赖」）。

## 这一份守什么

R1（取证报告 `temp/forensic-deps/REPORT.md`）：概念行的等级被
`evidencebits.derive_grade` 短路成 `not_applicable`，而 V 的两道闸都按"手上有盖签的稿"
判可引 ⇒ 概念引用结构上永远过不了 ⇒ 模型唯一能过的动作是删引用。F / B / 收工门
三面在 2026-12-01 已改判（`tests/test_dependency_concept_is_a_legal_dependency.py`），
V 这一面没改，于是同一个概念号四处判据四个答案。这一份把 V 接回同一个判据
（`depsection.dependency_entry_class` / `non_proposition_dependency_ok`）。

## 判据（每条都标两端；红 / 绿读数在 `temp/fix-vdeps/REPORT.md`）

| # | 判据 | 正端 | 反端 |
|---|---|---|---|
| a | F 稿引用一个概念 ⇒ V 的依赖面审 不报 `citation_not_in_citable_pool` | `audit.ok=True`、0 finding | 摘掉合法类 ⇒ 红（e） |
| b | 同一个概念 ⇒ `citation_gate.ok=true`、`citation_checks` 不是 `inadmissible` | ok | 摘掉合法类 ⇒ 红（e） |
| c | 定义类（`kind=definition`）同理两端 | ok | 摘掉合法类 ⇒ 红（e） |
| d | 命题引用但等级不够 ⇒ 仍拒（负控） | 拒 + 不签发 | 把门槛摘掉 ⇒ 红 |
| e | 反真空：把概念从合法类里摘掉 ⇒ a/b/c 红 | —— | 两端 |
| f | V 的 fix 文案里不再出现「不要当定理引」（现算 grep） | 0 处 | 塞回旧句 ⇒ 红 |
| g | 唯一实现：V 侧调用 `depsection` 的同一判据（现算调用图 / import） | 调用 | 各写一套 ⇒ 红 |
| h | `_rejection_stands` 不把"合法的概念引用"锁成必须改正文 | False | —— |
"""
from __future__ import annotations

import ast
import inspect
import json
import pathlib
import re
import textwrap

from _proof_manuscript_fixture import write_proof_manuscript
from agentflow import conductor as CND
from agentflow import depsection as DS
from agentflow import evidencebits as EB
from agentflow import secretary as SEC
from agentflow import v_citation as VC
from agentflow import verifications as VR
from agentflow.agent_v import AgentV
from agentflow.agent_v import core as AVC
from agentflow.store import Store

TS = "2026-12-01T10:00:00+08:00"
SID = "000007"
CONCEPT = "000030"
DEFINITION = "000031"
LOW = "000032"
FULL = "主命题：这一份手稿的依赖面要被 V 逐条核。"
CONCEPT_FULL = "ℓp 球 K_p：由范数诱导的凸体。"
DEFINITION_FULL = "支撑超平面：与凸体相交且使凸体整体位于一侧的超平面。"
LOW_FULL = "猜想：每个凸体都含一个内接正三角形。"
BAD_PHRASE = "不要当定理引"


class _Call:
    ok = True
    problem = ""
    detail = ""
    text = ""
    model = "fake"
    prompt_version = "t"
    prompt_sha256 = "0" * 64


class _ReviewSeam:
    wired = True

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def ask(self, prompt: str = "", **_kw) -> _Call:
        self.prompts.append(prompt)
        text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        call = _Call()
        call.text = text
        return call


class _Seam:
    wired = True

    def __init__(self, answers: dict[str, list] | None = None) -> None:
        self.answers = {k: list(v) for k, v in (answers or {}).items()}

    def ask_json(self, prompt: str, *, system: str = "", task_id: str = "",
                 note: str = "") -> tuple[dict | None, _Call]:
        kind = note.split(":", 1)[-1]
        queue = self.answers.get(kind) or [{}]
        doc = queue.pop(0) if len(queue) > 1 else queue[0]
        return dict(doc), _Call()


def _axis(answer: str) -> dict:
    return {"checked": True, "decision": answer, "reason": "夹具：照规则判",
            "basis": ["夹具"]}


def _ws(tmp: pathlib.Path) -> Store:
    st = Store(tmp / "ws")
    st.init()
    return st


def _put(store: Store, sid: str, *, full: str, kind: str = "theorem",
         bits: dict | None = None, status: str = "active") -> dict:
    row = {
        "stmt_id": sid, "origin": "own_result", "kind": kind,
        "label": full[:12], "statement_full": full, "statement_text": full[:24],
        "proof_text": "", "evidence_kind": "heuristic",
        "status": status, "quote_verified": None,
        "quote_reason": "夹具", "created_at": TS, "created_by": "test",
        "bits": dict(bits or {}),
    }
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    return row


def _bits(*, reviewed: bool = False) -> dict:
    return EB.bits_of(proof=True, proof_process="夹具正文", reviewed=reviewed,
                      reviewed_by=({"verification_id": "v-0001"} if reviewed else None),
                      kind="theorem")


def _row(sid: str, quote: str, step: str = "第 1 步") -> dict:
    return {"quote": quote, "stmt_id": sid, "step": step, "path_group": 1}


def _manuscript(store: Store, *, body: str, rows: list[dict]) -> str:
    return write_proof_manuscript(store.root, SID, body, statement_full=FULL,
                                  deps_rows=rows)


def _clean_with_check(sid: str) -> str:
    return json.dumps({
        "verdict": "成立", "why": "重读一遍，未发现问题。", "findings": [],
        "citation_checks": [{"stmt_id": sid, "verdict": "consistent",
                             "quote_verbatim": False, "note": "夹具：用法一致"}],
    }, ensure_ascii=False)


def _agent(store: Store, sid: str) -> AgentV:
    review = _ReviewSeam([_clean_with_check(sid)])
    seam = _Seam({"v_reply_defect": [_axis(SEC.V_REPLY_CLEAN)],
                  "sign_issuance": [_axis(SEC.SIGN_ISSUE)]})
    sec = SEC.Secretary("V", root=store.root, store=store, seam=seam,
                        enable_model=True)
    return AgentV(store, workspace_root=store.root, llm=review, secretary=sec)


def _submit():
    return CND.calling_as("t-v-000001", "V", parent_task_id="t-f-000001",
                          parent_role="F")


def _seed(tmp: pathlib.Path, *, cited: str) -> dict:
    st = _ws(tmp)
    _put(st, SID, full=FULL, bits=_bits(reviewed=True))
    _put(st, CONCEPT, full=CONCEPT_FULL, kind="concept")
    _put(st, DEFINITION, full=DEFINITION_FULL, kind="definition")
    _put(st, LOW, full=LOW_FULL, kind="conjecture", bits=_bits(reviewed=False))
    body = f"1. 由 stmt:{cited} 的定义直接展开。\n2. 于是主命题成立。"
    rel = _manuscript(st, body=body, rows=[_row(cited, "被引定义")])
    return {"st": st, "body": body, "rel": rel, "cited": cited}


def _direct_readings(scene: dict) -> dict:
    """不走模型：直接读 V 的依赖面审 + 引用材料 + 引用闸（判据 a/b/c 的机器端）。"""
    st = scene["st"]
    raw = (pathlib.Path(st.root) / scene["rel"]).read_text(encoding="utf-8")
    deps = DS.parse_dependency_section(raw)
    cited = AVC._cited_manuscripts(st.root, deps.get("rows") or [], store=st)
    agent = _agent(st, scene["cited"])
    audit = agent._dependency_audit(raw, cited)
    material, problem = AVC._citation_material(
        rel=scene["rel"], deps=deps, cited=cited, proof_no=1)
    for item in material:
        if not bool(item.get("dependency_ok")):
            item["admissible"] = bool(
                agent._citation_admissibility(item.get("grade") or ""))
    checks = VC.reconcile_citation_checks(
        [{"stmt_id": scene["cited"], "verdict": "consistent", "quote_verbatim": True,
          "note": "夹具"}], material)
    gate = VC.citation_gate(checks, problem=problem)
    return {"audit": audit, "material": material, "checks": checks, "gate": gate,
            "cited": cited}


def _errors(got: dict) -> list[dict]:
    return [f for f in (got.get("findings") or [])
            if isinstance(f, dict) and str(f.get("level")) == "error"]


# ==================================================== a / b：概念引用
def test_a_a_concept_citation_is_not_out_of_the_citable_pool(tmp_path):
    """a：F 稿引用一个在册 active 的概念 ⇒ V 的依赖面审 0 条 finding。"""
    scene = _seed(tmp_path, cited=CONCEPT)
    got = _direct_readings(scene)

    assert got["audit"].get("checked") is True, got["audit"]
    assert got["audit"].get("ok") is True, got["audit"]
    assert got["audit"].get("findings") == [], got["audit"]
    assert not any(f.get("kind") == DS.REFUSED_NOT_IN_POOL
                   for f in (got["audit"].get("findings") or [])), got["audit"]


def test_b_a_concept_citation_passes_the_citation_gate(tmp_path):
    """b：同一个概念 ⇒ `citation_gate.ok=true`，逐条结论不是 `inadmissible`。"""
    scene = _seed(tmp_path, cited=CONCEPT)
    got = _direct_readings(scene)

    assert got["gate"].get("ok") is True, got["gate"]
    assert got["gate"].get("blocking") == [], got["gate"]
    assert [c.get("verdict") for c in got["checks"]] == ["consistent"], got["checks"]
    assert got["material"][0].get("admissible") is True, got["material"]


# ==================================================== c：定义类
def test_c_a_definition_citation_is_the_same_legal_class(tmp_path):
    """c：`kind=definition` 与概念同一支：依赖面 0 finding、引用闸 ok。"""
    scene = _seed(tmp_path, cited=DEFINITION)
    got = _direct_readings(scene)

    assert got["audit"].get("ok") is True, got["audit"]
    assert got["audit"].get("findings") == [], got["audit"]
    assert got["gate"].get("ok") is True, got["gate"]
    assert got["checks"][0].get("verdict") == "consistent", got["checks"]
    assert got["material"][0].get("dependency_class") == DS.DEP_CLASS_DEFINITION


# ==================================================== d：低等级命题仍拒
def test_d_a_below_level_proposition_is_still_blocked(tmp_path):
    """d（负控）：命题引用但等级不够（conjecture、盘上无稿）⇒ 仍报、仍不签发。"""
    scene = _seed(tmp_path, cited=LOW)
    got = _direct_readings(scene)

    kinds = [f.get("kind") for f in (got["audit"].get("findings") or [])]
    assert kinds, got["audit"]
    assert kinds[0] == DS.REFUSED_LEVEL_UNREADABLE, got["audit"]
    assert got["gate"].get("ok") is False, got["gate"]
    # 端到端：这一份不会签上。
    with _submit():
        end = _agent(scene["st"], LOW).verify_proof(
            SID, proof_text=scene["body"], proof_manuscript=scene["rel"])
    assert end.get("verdict") == "有毛病", end
    assert end.get("review_write", {}).get("manuscript_signed") is not True, end


# ==================================================== e：反真空（摘掉合法类）
def test_e_removing_the_legal_class_turns_a_b_and_c_red(tmp_path, monkeypatch):
    """e（反真空）：把概念 / 定义从 `DEP_CLASSES_NOT_PROPOSITION` 摘掉 ⇒ a / b / c 红。

    摘掉之后概念引用立刻回到 `citation_not_in_citable_pool`、引用闸 false —— 证明
    a/b/c 的绿来自这条判据本身（不是"别处恰好放行"）。
    """
    scene = _seed(tmp_path, cited=CONCEPT)
    monkeypatch.setattr(DS, "DEP_CLASSES_NOT_PROPOSITION", ())
    got = _direct_readings(scene)
    assert got["audit"].get("ok") is False, got["audit"]
    assert [f.get("kind") for f in (got["audit"].get("findings") or [])] == [
        DS.REFUSED_NOT_IN_POOL], got["audit"]
    assert got["gate"].get("ok") is False, got["gate"]

    # 定义类同样红（同一支）。
    scene2 = _seed(tmp_path / "def", cited=DEFINITION)
    got2 = _direct_readings(scene2)
    assert got2["audit"].get("ok") is False, got2["audit"]
    assert got2["gate"].get("ok") is False, got2["gate"]


# ==================================================== f：fix 文案（现算 grep）
def test_f_the_fix_text_no_longer_tells_people_not_to_cite_concepts(tmp_path):
    """f：`不要当定理引` 在 V 侧的 fix 文案里 0 处（现算源码 + 现算输出两端）。"""
    src = pathlib.Path(AVC.__file__).read_text(encoding="utf-8")
    dep = pathlib.Path(DS.__file__).read_text(encoding="utf-8")
    assert BAD_PHRASE not in src, f"`agent_v/core.py` 里还有「{BAD_PHRASE}」"
    assert BAD_PHRASE not in dep, f"`depsection.py` 里还有「{BAD_PHRASE}」"
    # 现算输出那一端：把合法类摘掉、逼出 NOT_IN_POOL 的 fix，仍然不许出现旧句。
    scene = _seed(tmp_path, cited=CONCEPT)
    saved = DS.DEP_CLASSES_NOT_PROPOSITION
    DS.DEP_CLASSES_NOT_PROPOSITION = ()
    try:
        got = _direct_readings(scene)
    finally:
        DS.DEP_CLASSES_NOT_PROPOSITION = saved
    fixes = " ".join(str(f.get("fix") or "")
                     for f in (got["audit"].get("findings") or []))
    assert BAD_PHRASE not in fixes, fixes


# ==================================================== g：唯一实现（调用图 / import）
def _called_names(fn) -> set[str]:
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    return {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(
        node.func, "id", "") for node in ast.walk(tree)
        if isinstance(node, ast.Call)}


def test_g_v_uses_the_same_predicate_as_depsection_not_a_second_copy():
    """g：V 侧调用 `depsection` 的同一判据（现算调用图），且那几处没有
    自己写 "concept"/"definition" 字面量。"""
    fns = (AVC._cited_manuscripts, AVC._citation_material, AgentV._dependency_audit)
    for fn in fns:
        source = inspect.getsource(fn)
        assert not re.search(r'["\'](?:concept|definition)["\']', source), (
            f"{fn.__name__} 里又写了一套 kind 字面量：{source[:200]}")
    # V 读册的那一格：直接调 depsection 的唯一判据。
    assert "non_proposition_dependency_ok" in _called_names(AVC._cited_manuscripts), (
        "_cited_manuscripts 没有调用 depsection 的唯一判据")
    # V 的依赖面审那一格：把材料交给 depsection 的 resolver（判据在 depsection 内）。
    assert "manuscript_citation_resolver" in _called_names(AgentV._dependency_audit), (
        "_dependency_audit 没有走 depsection 的 resolver")
    assert "dependency_entry_class" in _called_names(DS.manuscript_uncitable_finding), (
        "manuscript_uncitable_finding 没有用 dependency_entry_class")
    assert "dependency_entry_class" in _called_names(DS.non_proposition_dependency_ok), (
        "non_proposition_dependency_ok 没有用 dependency_entry_class")
    assert DS.DEP_CLASS_CONCEPT in DS.DEP_CLASSES
    assert DS.DEP_CLASS_DEFINITION in DS.DEP_CLASSES


# ==================================================== h：按 sha 锁打回不锁合法概念
def test_h_rejection_stands_is_false_for_a_concept_citation_rejection(tmp_path,
                                                                     monkeypatch):
    """h：旧口径下被"概念不可引"打回的那一行，`_rejection_stands` 判 False。

    读数（本机）：`review_standing.state=holding` / `secretary_fault=False` /
    `_rejection_stands=False` —— 这一档不是"打回站住"，同一份正文再送会重新起转。
    真正会把同一 sha 锁死的是 `sign_counting` 的 fault 终止符（另一条路，不在本项射程）。
    """
    scene = _seed(tmp_path, cited=CONCEPT)
    saved = DS.DEP_CLASSES_NOT_PROPOSITION
    DS.DEP_CLASSES_NOT_PROPOSITION = ()
    try:
        with _submit():
            _agent(scene["st"], CONCEPT).verify_proof(
                SID, proof_text=scene["body"], proof_manuscript=scene["rel"])
    finally:
        DS.DEP_CLASSES_NOT_PROPOSITION = saved
    st = VR.review_standing(scene["st"].root, statement_id=SID,
                            proof_text=scene["body"], proof_no=1)
    assert st.get("state") == "holding", st
    assert st.get("secretary_fault") is False, st
    assert AVC._rejection_stands(
        st, fault_kind=AVC._rejection_fault_kind(scene["st"].root, st)) is False, st
