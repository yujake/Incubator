# -*- coding: utf-8 -*-
"""F 能读到「有良定性证明（已签）的概念」，并把它写进依赖面（cites + ## 依赖）。

## 口径（2026-12-01 业主：「明确：概念是合法依赖」；2026-11-11 已签概念可读）

F 读台账的命题门槛是 `pre_theorem`（`depsection.citable_pool`）。概念没有等级轴
（`grade=not_applicable`），**不进可引池、不能当命题依据**；但这不是「F 读不到它」：
- `agent_f/manuscript.citable_statements()` 有一条已签概念分支：`reviewed=true` 的概念
  逐条列进 F 的提示词（号 + label + 正文），并明说「可读，可作定义类依赖写进 `cites`，
  不可当命题引」；未签的只报条数；
- 提示词 §4 的「命题依据 only」列（`citable_ids`）仍只放命题；§4.1 明说已签概念可作
  定义类依赖写进 `cites` / `## 依赖`，不作命题依据；无命题可引时也不许再写「这一轮
  不许引 `stmt:`」而把已签概念一起吓掉；
- `preview_dependencies` / `gate_rows` / `dependency_review` 对概念依赖走
  `non_proposition_dependency_ok`（在册 ∧ active ∧ 类判得出来），不拿 pre_theorem 拦；
- F 的 `_foreign_cite_hits` 只判存在性（概念在册 ⇒ 不在 foreign），B 的 `ingest_manuscript`
  收录依赖时把概念行落成 `dependencies.kind=definition`。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | 只有已签概念（无命题）⇒ F 读数逐条列出概念号/label/正文 + 「可作定义类依赖写进 cites」；note 不再说「不许引 stmt:」；`_attack_prompt` 有概念 id 与可作依赖句、没有旧「只读不可引」 | 未签概念 ⇒ 不列 id/正文，只报条数 |
| b | 已签概念 + 已签命题：命题在 `ids`，概念不在命题依据列；F 预览 / gate_rows / V dependency_review / F `_foreign_cite_hits` 全放行概念引用 | 把概念去掉 active/改成不存在 ⇒ 拒 |
| c | B 收录 F 稿的依赖格：概念引用落 `dependencies.kind=definition`（不是 theorem），`used_by` 指向被证命题 | 概念不在册 ⇒ B 不收 |
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
_TESTS = pathlib.Path(__file__).resolve().parent
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

import conftest  # noqa: E402
from agentflow import conceptrows as CR  # noqa: E402
from agentflow import depsection as DS  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import manuscriptform as PROOF_FORM  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_f import AgentF  # noqa: E402
from agentflow.agent_f import core as FC  # noqa: E402
from agentflow.agent_f import manuscript as MF  # noqa: E402
from agentflow.store import Store  # noqa: E402

CONCEPT_ID = "000000"
CONCEPT_LABEL = "全局三角定向"
CONCEPT_BODY = ("定义（全局三角定向）：给定有限简单图 G；给 G 的每条边恰指定一个方向；"
                "若 G 的每个顶点都落在某个有向 3-圈里，则称这个定向为 G 的一个全局三角定向。")
CONCEPT_WELLDEF = ("良定义性证明：\n1. 存在：有限简单图的每条边两个方向可选，有限次选择给出定向。\n"
                   "2. 与选择无关：只依赖边方向与有向 3-圈。\n3. 范围与类型：G 取有限简单图。\n"
                   "4. 无循环：只用到已给概念，不引用被定义项。")
THEOREM_ID = "000001"
THEOREM_LABEL = "夹指定理"
THEOREM_BODY = "结论（夹具）：每个有限简单图都有一个顶点数为偶数的子图。"
THEOREM_PROOF = "1. 取空图即得。\n2. 结论成立。"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _concept_bits() -> dict:
    return CR.concept_bits(
        origin="own_result", proof_text=CONCEPT_WELLDEF,
        sign={"state": "signed", "proof_no": 1,
              "credential": {"verification_id": "v-000001",
                             "path": "verifications/pending/fake.jsonl#v-000001"}})


def _seed_concept(st: Store, *, signed: bool, sid: str = CONCEPT_ID) -> str:
    conftest.seed_statement_row(
        st, stmt_id=sid, kind="concept", label=CONCEPT_LABEL,
        statement_text=CONCEPT_BODY, statement_full=CONCEPT_BODY,
        proof_text=(CONCEPT_WELLDEF if signed else ""),
        bits=(_concept_bits() if signed else {}))
    return sid


def _seed_theorem(st: Store) -> str:
    bits = EB.bits_of(origin="own_result", proof=True, proof_process=THEOREM_PROOF,
                      reviewed=True, reviewed_by={"by": "agent-V"}, kind="theorem")
    conftest.seed_statement_row(
        st, stmt_id=THEOREM_ID, kind="theorem", label=THEOREM_LABEL,
        statement_text=THEOREM_BODY, statement_full=THEOREM_BODY,
        proof_text=THEOREM_PROOF, proof_no=1, bits=bits)
    return THEOREM_ID


def _f(st: Store) -> AgentF:
    return AgentF(st, config={}, e=None, actor="agent-F")


def _manuscript(body: str, concept_id: str, *, with_row: bool = True) -> str:
    rows = [{"quote": "全局三角定向的定义", "stmt_id": concept_id, "step": "第 1 步"}] if with_row else []
    return PROOF_FORM.render_proof_manuscript(
        "F", proposition="命题（夹具）：任一有限简单图的结论。", proof_text=body,
        label="夹具", dependency_rows=rows)


def test_a_signed_concept_only_is_read_and_told_it_can_be_cited_but_not_as_theorem(
        tmp_path: pathlib.Path) -> None:
    if True:
        st = _ws(tmp_path)
        cid = _seed_concept(st, signed=True)
        f = _f(st)
        lines, ids, note = f.citable_statements()
        reading = "\n".join([*lines, note])
        assert f"stmt:{cid}" in reading, reading
        assert CONCEPT_LABEL in reading and CONCEPT_BODY in reading, reading
        assert "可读，可作定义类依赖写进 `cites`" in reading, reading
        assert "不可当命题引" in reading, reading
        assert ids == [], f"概念不该进命题依据列：{ids}"
        # 没有命题可引时，不能再说「这一轮不许引 stmt:」把已签概念一起吓掉
        assert "不许引 `stmt:`" not in note, note
        assert "没有可当命题依据的" in note and "已签概念可作定义类依赖" in note, note

        prompt = FC._attack_prompt(
            plan={"problem": "夹具", "problem_key": "k", "rounds": 0,
                  "budget": {"max_rounds": 3}, "subgoals": []},
            sg={"sid": "s1", "text": "夹具子目标", "testable": "testable"},
            owner="agent-F", tried=[], statements=lines,
            citable_ids=ids, statements_note=note)
        assert f"stmt:{cid}" in prompt, prompt[:500]
        assert "可作定义类依赖" in prompt and "只读不可引" not in prompt, prompt[-1500:]


def test_b_unsigned_concept_is_not_listed_by_id_or_body(tmp_path: pathlib.Path) -> None:
    if True:
        st = _ws(tmp_path)
        cid = _seed_concept(st, signed=False)
        lines, ids, note = _f(st).citable_statements()
        reading = "\n".join([*lines, note])
        assert f"stmt:{cid}" not in reading and CONCEPT_BODY not in reading, reading
        assert "未签" in note and "不列 id 也不列正文" in note, note


def test_c_signed_concept_passes_f_preview_v_gate_and_b_dependency_write(
        tmp_path: pathlib.Path) -> None:
    if True:
        st = _ws(tmp_path)
        cid = _seed_concept(st, signed=True)
        tid = _seed_theorem(st)
        f = _f(st)
        lines, ids, _note = f.citable_statements()
        assert ids == [f"stmt:{tid}"], ids
        assert any(f"stmt:{cid}" in line and CONCEPT_BODY in line for line in lines), lines

        body = f"1. 由 stmt:{cid} 的定义直接得到。\n2. 按定义即得结论。"
        text = _manuscript(body, cid)
        assert MF._Manuscript.preview_dependencies(f, text).get("ok") is True
        rows = [dict(r) for r in st.rows("statements")]
        assert DS.gate_rows([{"stmt_id": cid, "line": 17, "step": "第 1 步"}], rows).get("ok") is True
        assert DS.dependency_review(text, rows).get("ok") is True
        prod = {"steps": [{"n": 1, "claim": "由定义得到", "justification": "定义",
                           "cites": [f"stmt:{cid}"], "assumption": False}]}
        assert f._foreign_cite_hits(prod) == [], "概念在册 ⇒ 不是 foreign cite"

        # B 收录依赖格：概念引用落 kind=definition，used_by 指向被证命题
        path = pathlib.Path(st.root) / "manuscripts" / "B" / "b-proof-000000.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        btext = PROOF_FORM.render_proof_manuscript(
            "B", proposition="命题（夹具）：任一有限简单图的结论。", proof_text=body,
            label="夹具", dependency_rows=[{"quote": "全局三角定向的定义",
                                             "stmt_id": cid, "step": "第 1 步"}])
        path.write_text(btext, encoding="utf-8")
        b = conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))
        got = b.ingest_manuscript(
            manuscript="manuscripts/B/b-proof-000000.md", target_stmt_id=tid,
            cells=["dependencies"], mode="apply", path_group=1, reason="判据夹具")
        assert got.get("ok") is True, got
        face = [dict(x) for x in st.rows("dependencies")
                if str(x.get("used_by") or "").split("#", 1)[0] == f"stmt:{tid}"]
        assert [(str(x.get("source_stmt_id")), str(x.get("kind"))) for x in face] == [
            (cid, "definition")], face
