# -*- coding: utf-8 -*-
"""DEPSEM：概念 / 定义是合法依赖（业主 2026-12-01 逐字：「明确：概念是合法依赖」）。

## 这一份守什么

R1（取证报告 `temp/forensic-deps/REPORT.md`）：概念行的等级被
`evidencebits.derive_grade` 短路成 `not_applicable`，而洗稿闸用命题的等级门
（`citation_level_allowed`）拦它 ⇒ 概念引用结构上永远过不了，模型唯一能过的动作是
删引用（真机 2026-12-01 03:34–03:49 五次打回、随后六次 0 引过闸）。
R2：渲染器在 `rows == 0` 时无条件断言"这一份证明没有引用任何在册命题"，而它只拿到 `rows`。

## 判据（每条都标两端）

| # | 判据 | 正端 | 反端 |
|---|---|---|---|
| a | 概念依赖真跑：洗稿过、台账有 `kind=definition` 的边、收工门算 `present` | 过闸 | 摘掉概念类 ⇒ 红 |
| b | 定义类（`kind=definition`）同理 | 过闸 | 同一支 |
| c | 命题引用但等级不够 ⇒ 仍拒（且拒信点明"这是一条命题"） | 拒 | 把门槛摘掉 ⇒ 红 |
| d | 正文引了概念而依赖面空 ⇒ 受控拒 | 拒 | 把概念从 refs 里滤掉 ⇒ 红（改前就是这个漏） |
| e | 渲染器三态：核过无引用才写"空表是合法声明"，否则"未核对 / 对不上" | 三态 | 塞回旧那句恒真断言 ⇒ 红 |
| f | 教法只剩一套口径（0 处"自足证明不适用这一条"） | 齐 | 塞回那句 ⇒ 红 |
| g | 反真空：概念类从允许集合里摘掉 ⇒ a / b 红 | —— | 两端 |
| h | `dependencies.kind` 的类型表示：概念 / 定义落 `definition`，命题落 `theorem` | 类型显式 | —— |
"""
from __future__ import annotations

import inspect
import pathlib

import conftest
import pytest
from agentflow import agent_prompts as AP
from agentflow import closing
from agentflow import depsection as DS
from agentflow import manuscriptform as MF
from agentflow.agent_b import AgentB
from agentflow.store import Store
from agentflow.tools import build_registry

STATEMENT = "凸体的极端点集非空，且其闭凸包就是该凸体。"
LABEL = "extreme point spans the body"
PROOF = (
    "1. 由极端点的定义，每条支撑超平面上的面都含一个极端点。\n"
    "2. 取遍所有支撑超平面 ⇒ 极端点集的闭凸包与凸体相同。"
)
CONCEPT = ("000000", "极端点",
           "概念（极端点）：凸体中不能写成另外两点的严格凸组合的点。")
DEFINITION = ("000002", "支撑超平面",
              "定义（支撑超平面）：与凸体相交且使凸体整体位于其一侧的超平面。")
REL = "manuscripts/B/b-proof-000000.md"


# ------------------------------------------------------------------ 夹具

def _ws(tmp_path: pathlib.Path):
    st = Store(tmp_path / "ws")
    st.init()
    return st, conftest.b_form_gate_ok(
        AgentB(st, extractor=None, extract_text=None, config={}))


def _seed(st: Store) -> None:
    """一条在册命题（有正文）+ 一条概念 + 一条定义 + 一条等级不够的命题。"""
    conftest.seed_statement_row(
        st, stmt_id="000001", kind="theorem", label=LABEL,
        statement_full=STATEMENT, proof_text=PROOF, proof_no=1)
    for sid, label, body in (CONCEPT, DEFINITION):
        conftest.seed_statement_row(
            st, stmt_id=sid, kind=("concept" if sid == CONCEPT[0] else "definition"),
            label=label, statement_full=body, status="active")
    conftest.seed_statement_row(
        st, stmt_id="000003", kind="conjecture", label="还没签的猜想",
        statement_full="猜想：每个凸体都含一个内接正三角形。", status="active")


def _ledger(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("statements")]


def _manuscript(proof: str, rows=(), *, family: str = "F") -> str:
    return MF.render_proof_manuscript(
        family, proposition=STATEMENT, proof_text=proof, label=LABEL,
        dependency_rows=[{"quote": q, "stmt_id": sid, "step": f"第 {n} 步"}
                         for n, (sid, q) in enumerate(rows, 1)])


def _rows(*pairs) -> list[dict]:
    return [{"stmt_id": sid, "quote": quote, "step": "第 1 步"} for sid, quote in pairs]


# ==================================================== a / b / h：概念与定义都是合法依赖
def test_a_a_concept_row_passes_the_wash_ingest_and_the_closing_reading(tmp_path):
    """a 正控：概念依赖一路过 —— 洗稿 ok、台账落 `kind=definition` 的边、收工门 `present`。"""
    st, b = _ws(tmp_path)
    _seed(st)
    text = _manuscript(PROOF, [(CONCEPT[0], CONCEPT[1])])
    wash = DS.wash_dependency_section(text, statement_rows=_ledger(st))
    assert wash.get("deps_refused") in ("", None), wash
    assert [str(r["stmt_id"]) for r in wash["rows"]] == [CONCEPT[0]], wash["rows"]
    #: 放行不是静默的：依赖类逐条留在读数里（类型是显式的，不是"看起来像"）。
    assert dict(wash.get("dep_classes") or {}) == {CONCEPT[0]: DS.DEP_CLASS_CONCEPT}, wash

    pathlib.Path(st.root, REL).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(st.root, REL).write_text(
        _manuscript(PROOF, [(CONCEPT[0], CONCEPT[1])], family="B"), encoding="utf-8")
    got = b.ingest_manuscript(manuscript=REL, target_stmt_id="000001",
                             cells=["dependencies"], mode="apply", path_group=1,
                             reason="DEPSEM 判据夹具")
    assert got.get("ok") is True, got
    face = [dict(r) for r in st.rows("dependencies")
            if str(r.get("used_by") or "").split("#", 1)[0] == "stmt:000001"]
    assert [(str(r["source_stmt_id"]), str(r["kind"])) for r in face] == [
        (CONCEPT[0], "definition")], face
    #: 收工门那一格：有依赖边 ⇒ `present`（不是"依赖为零"）。
    reading = closing.dependency_face_reading(st, st.root)
    assert reading.get("checked") is True, reading
    assert int(reading.get("present") or 0) >= 1, reading
    row = next((x for x in reading["rows"] if str(x.get("stmt_id")) == "000001"), {})
    assert int(row.get("edges") or 0) == 1, row


def test_b_a_definition_row_is_the_same_legal_class(tmp_path):
    """b 正控：`kind=definition` 走同一条合法路（不是第二条特例）。"""
    st, _b = _ws(tmp_path)
    _seed(st)
    wash = DS.wash_dependency_section(
        _manuscript(PROOF, [(DEFINITION[0], DEFINITION[1])]),
        statement_rows=_ledger(st))
    assert wash.get("deps_refused") in ("", None), wash
    assert dict(wash.get("dep_classes") or {}) == {DEFINITION[0]: DS.DEP_CLASS_DEFINITION}
    gate = DS.gate_rows(_rows((DEFINITION[0], DEFINITION[1])), _ledger(st))
    assert gate.get("ok") is True, gate
    assert gate.get("dep_classes") == {DEFINITION[0]: DS.DEP_CLASS_DEFINITION}, gate


# ==================================================== c：命题等级不够仍拒
def test_c_a_below_level_proposition_is_still_refused_and_named_as_a_proposition(tmp_path):
    """c 负控：命题引用但等级不够 ⇒ 仍拒；拒信点明"这是一条命题"，不是概念。"""
    st, _b = _ws(tmp_path)
    _seed(st)
    wash = DS.wash_dependency_section(
        _manuscript(PROOF, [("000003", "每个凸体都含内接正三角形")]),
        statement_rows=_ledger(st))
    assert str(wash.get("deps_refused")) == DS.WASH_REFUSED_ROW, wash
    first = dict((wash.get("deps_refused_findings") or [{}])[0])
    assert str(first.get("kind")) == DS.REFUSED_LEVEL_TOO_LOW, first
    assert str(first.get("stmt_id")) == "000003", first
    assert "命题" in str(first.get("detail")), first
    #: 门槛本身没动：`citation_level_allowed` 仍然只放 pre_theorem 及以上。
    assert DS.citation_level_allowed("conjecture") is False
    assert DS.citation_level_allowed("pre_theorem") is True


# ==================================================== d：正文引了概念而表空 ⇒ 拒
def test_d_citing_a_concept_in_the_body_with_an_empty_table_is_refused(tmp_path):
    """d 负控：正文点了在册概念、而依赖表 0 行 ⇒ 受控拒（改前这条是漏的）。"""
    st, _b = _ws(tmp_path)
    _seed(st)
    body = PROOF + f"\n3. 由 stmt:{CONCEPT[0]} 的定义直接可得。"
    text = _manuscript(body)                      # 表 0 行
    code, why = DS.dependency_consistency_problem(
        text, known_ids=DS.citable_pool(_ledger(st)), statement_rows=_ledger(st))
    assert code == DS.REFUSED_TABLE_DISAGREES, (code, why)
    assert f"stmt:{CONCEPT[0]}" in why, why
    #: 秘书写口那一道同一个判据（空表三态）：正文点了号 ⇒ 不 ok。
    empty = DS.empty_table_reading(refs=[CONCEPT[0]], dependency_rows=[],
                                   proof_state=DS.PROOF_PRESENT)
    assert empty.get("ok") is False, empty


# ==================================================== e：渲染器三态
#: 旧那句（恒真断言）。反真空用它：把它塞回渲染器 ⇒ 同一个读法必须红。
_OLD_SENTENCE = "（这一份证明没有引用任何在册命题 —— 空表就是声明。）"


def _note_problems(note: str, *, expect: str) -> list[str]:
    """这一句 `note` 在该档下算不算"说得对"：空列表 = 对。纯函数（反真空拿旧句子喂它）。"""
    out: list[str] = []
    if expect == "declared":
        if not any(x in note for x in ("空表是合法声明", "空表就是声明")):
            out.append("该写「空表是合法声明」的那一档没写")
        if any(x in note for x in ("未核对", "对不上")):
            out.append("核过的无引用档里混进了「未核对 / 对不上」")
    elif expect == "unchecked":
        if "未核对" not in note and "读不到" not in note:
            out.append("没核过正文的那一档没写「未核对 / 读不到」")
        if "空表是合法声明" in note or "空表就是声明" in note:
            out.append("没核过正文的那一档替作者下了「声明自足」的结论")
    else:                                        # refs
        if "对不上" not in note:
            out.append("正文有引用而表空的那一档没写「表与正文对不上」")
        if "空表是合法声明" in note:
            out.append("正文有引用而表空的那一档却说「合法声明」")
    return out


def _three_branch_notes() -> dict[str, str]:
    empty_body = "## 证明\n\n1. 设 a = b + c。\n2. 移项即得。\n"
    cited_body = "## 证明\n\n1. 由 stmt:000001 得。\n"
    return {
        "declared": DS.empty_section_note(empty_body),
        "unchecked": DS.empty_section_note(None),
        "refs": DS.empty_section_note(cited_body),
    }


def test_e_the_empty_table_note_has_three_states() -> None:
    """e 正控：核过无引用 ⇒ 「空表是合法声明」；没交正文 ⇒ 「未核对」；有引用 ⇒ 「对不上」。"""
    notes = _three_branch_notes()
    for expect, note in notes.items():
        assert _note_problems(note, expect=expect) == [], (expect, note)
    #: 渲染面走同一处（不是只在那个纯函数里对）。
    rendered = DS.render_dependency_section(
        [], proof_text="## 证明\n\n1. 设 a = b。\n")
    assert "空表是合法声明" in rendered, rendered
    blank = DS.render_dependency_section([])
    assert "未核对" in blank and "空表是合法声明" not in blank, blank


def test_e_putting_the_old_unconditional_sentence_back_turns_it_red(monkeypatch) -> None:
    """e 反真空：把渲染器打桩回旧那句（`rows==0` 恒断言）⇒ 同一个读法必红。"""
    monkeypatch.setattr(DS, "empty_section_note", lambda *a, **k: _OLD_SENTENCE)
    notes = _three_branch_notes()
    assert _note_problems(notes["unchecked"], expect="unchecked"), notes["unchecked"]
    assert _note_problems(notes["refs"], expect="refs"), notes["refs"]
    # 而"核过、确实是空"那一档仍应绿（旧句子在那一档是真的）—— 反真空只该打红错的那两档。
    assert _note_problems(notes["declared"], expect="declared") == [], notes["declared"]


# ==================================================== f：教法只剩一套口径
_BAD_READING = "一条在册引用都没有的自足证明不适用这一条"
_LAW = "每一次「根据 / 由 … 可得」都要在依赖面上落一行"
_LEGAL = "合法依赖"


@pytest.fixture(scope="module")
def f_prompt() -> str:
    return AP.system_prompt("F", registry=build_registry().registry,
                            task="走一遍依赖面", workspace_root="D:/x")


def test_f_the_two_teachings_no_longer_cancel_each_other(f_prompt: str) -> None:
    """f：F 的渲染面上 0 处"自足 ⇒ 不用写"，且"每一次根据/由都要落一行"+"合法依赖"都在。"""
    assert _BAD_READING not in f_prompt, "F 的渲染面上还留着「自足证明不适用这一条」这个读法"
    assert _LAW in f_prompt, "F 的渲染面读不到" + _LAW
    assert _LEGAL in f_prompt, "F 的渲染面读不到「合法依赖」"
    #: 同一句"空表只在正文无 `stmt:` 时成立"只准有一套口径，且不许再出现"不拒收"那种许可。
    assert "空表只在正文无 `stmt:` 时成立" in f_prompt
    assert "B 不拒收" not in f_prompt


def test_f_planting_the_old_reading_back_is_detectable(f_prompt: str) -> None:
    """f 反真空：把那句许可塞回渲染面 ⇒ 同一个读法必红（不是"本来就查不到"）。"""
    broken = f_prompt.replace(_LAW, _LAW + _BAD_READING)
    assert _BAD_READING in broken
    assert _BAD_READING not in f_prompt


# ==================================================== g：反真空（摘掉概念类）
def test_g_removing_the_concept_class_turns_a_and_b_red(tmp_path, monkeypatch) -> None:
    """g 反真空：把概念 / 定义从允许集合里摘掉 ⇒ a / b 必须红（回到 R1 的形态）。"""
    st, _b = _ws(tmp_path)
    _seed(st)
    assert DS.wash_dependency_section(
        _manuscript(PROOF, [(CONCEPT[0], CONCEPT[1])]),
        statement_rows=_ledger(st)).get("deps_refused") in ("", None)
    monkeypatch.setattr(DS, "DEP_CLASSES_NOT_PROPOSITION", ())
    for sid, quote in ((CONCEPT[0], CONCEPT[1]), (DEFINITION[0], DEFINITION[1])):
        wash = DS.wash_dependency_section(
            _manuscript(PROOF, [(sid, quote)]), statement_rows=_ledger(st))
        assert str(wash.get("deps_refused")) == DS.WASH_REFUSED_ROW, (sid, wash)
        gate = DS.gate_rows(_rows((sid, quote)), _ledger(st))
        assert gate.get("ok") is False, (sid, gate)
        assert str(gate.get("refused")) == DS.REFUSED_LEVEL_TOO_LOW, gate


# ==================================================== 收表：公开面就在这一层
def test_the_public_surface_is_where_it_says_it_is() -> None:
    """收表：依赖类判据是公开函数（读数面与判据面读的是同一个），空表三态也有名字。"""
    assert inspect.signature(DS.dependency_entry_class).parameters
    for name in ("dependency_entry_class", "non_proposition_dependency_ok",
                 "empty_section_note", "render_dependency_section"):
        assert callable(getattr(DS, name)), name
    assert set(DS.DEP_CLASSES) == {DS.DEP_CLASS_PROPOSITION, DS.DEP_CLASS_DEFINITION,
                                   DS.DEP_CLASS_CONCEPT}
