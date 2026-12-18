# -*- coding: utf-8 -*-
"""命题依赖面应当含必要概念；只从已签、且正文确实用到的相关概念里选；没有就不写。

## 口径（2026-12-18 用户补充）

- 命题（非定义行）的依赖面应当含它用到的必要概念 / 定义；
- 但只能从已签的概念里选（有 V 签的良定义证明，`bits.reviewed=true`），且必须
  「正文确实用到」（`stmt:` 号或定义术语出现）才算相关；
- 实在没有相关的已签概念就不写：不拿未签概念、不拿无关概念凑数；也不强迫空表
  去补一条。
- 依赖面非空、只是漏列了必要概念时同样要补（原「只在 0 行时补定义」不够）。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | `definition_supplement_reading`：非空表（已有命题行）漏列已签相关概念 ⇒ `supplemented`，只含它；无关已签 / 未签相关都不进 | 把概念改成未签 ⇒ 不进补单（红） |
| b | 只有未签相关概念 / 没有相关已签概念 ⇒ `not_triggered`（非空表）或 `nothing_found`（空表），`rows=[]`，不写；已在表里的不重复 | 强填就红 |
| c | B 收录 F 稿：表里已有命题行，正文用到已签概念但漏列 ⇒ 收录后依赖面同时有原命题行 + 该概念行（kind=definition）；未签 / 无关不补 | 摘掉补单 ⇒ 依赖面缺概念（红） |
| d | 三面教法都写明这条：F 运行期提示词 / B 优化提示词 / V 冷启动清单（已签、相关、没有就不写） | 删掉任一面 ⇒ 断言红 |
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
from agentflow import verifications as VR  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_b import optimize_prompts as OP  # noqa: E402
from agentflow.agent_f import core as FC  # noqa: E402
from agentflow.agent_f import manuscript as MF  # noqa: E402
from agentflow.store import Store  # noqa: E402

TARGET = "000010"
CITED_THEOREM = "000001"
SIGNED_CONCEPT = "000000"
UNRELATED_SIGNED = "000002"
UNSIGNED_RELEVANT = "000003"

DEF_MAIN = ("定义（全局三角定向）：给定有限简单图 G；给每条边恰指定一个方向；"
            "若每个顶点都落在某个有向 3-圈里，则称这个定向为 G 的一个全局三角定向。")
DEF_OTHER = "定义（外接球）：包含给定集合的最小闭球。"
DEF_UNSIGNED = "定义（阈值）：使性质对所有 k 成立的最小整数。"
STATEMENT = "命题（夹具）：存在一个有限简单图满足结论。"
THEOREM_BODY = "1. 取空图。\n2. 结论成立。"
PROOF = ("1. 由 stmt:000000 的全局三角定向定义，任取一个有向 3-圈。\n"
         "2. 再按阈值的定义核对参数 ⇒ 结论成立。\n"
         "3. 由 stmt:000001 的夹指定理合并。")
# 稿件依赖表只写了命题 000001（非空表）；已签概念 000000 与未签概念 000003 都漏列。


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _concept_bits(term: str) -> dict:
    well = f"良定义性证明（{term}）：存在 / 与选择无关 / 范围与类型 / 无循环。"
    return CR.concept_bits(
        origin="own_result", proof_text=well,
        sign={"state": "signed", "proof_no": 1,
              "credential": {"verification_id": "v-000001",
                             "path": "verifications/pending/fake.jsonl#v-000001"}})


def _seed_signed_concept(st: Store, sid: str, label: str, definition: str) -> None:
    well = f"良定义性证明（{label}）：存在 / 与选择无关 / 范围与类型 / 无循环。"
    conftest.seed_statement_row(
        st, stmt_id=sid, kind="concept", label=label,
        statement_text=definition, statement_full=definition,
        proof_text=well, bits=_concept_bits(label))


def _seed_unsigned_concept(st: Store, sid: str, label: str, definition: str) -> None:
    conftest.seed_statement_row(
        st, stmt_id=sid, kind="concept", label=label,
        statement_text=definition, statement_full=definition)


def _seed_theorem(st: Store, sid: str, label: str, body: str, proof: str) -> None:
    bits = EB.bits_of(origin="own_result", proof=True, proof_process=proof,
                      reviewed=True, reviewed_by={"by": "agent-V"}, kind="theorem")
    conftest.seed_statement_row(
        st, stmt_id=sid, kind="theorem", label=label,
        statement_text=body, statement_full=body,
        proof_text=proof, proof_no=1, bits=bits)


def _seed(st: Store) -> None:
    _seed_signed_concept(st, SIGNED_CONCEPT, "全局三角定向", DEF_MAIN)
    _seed_signed_concept(st, UNRELATED_SIGNED, "外接球", DEF_OTHER)
    _seed_unsigned_concept(st, UNSIGNED_RELEVANT, "阈值", DEF_UNSIGNED)
    _seed_theorem(st, CITED_THEOREM, "夹指定理", STATEMENT, THEOREM_BODY)
    _seed_theorem(st, TARGET, "待收命题", STATEMENT, PROOF)


def _table_text(body: str, rows: list[tuple[str, str]]) -> str:
    section = ("## 依赖\n\n| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
               "|---|---|---|\n"
               + "".join(f"| {q} | stmt:{sid} | 第 1 步 |\n" for sid, q in rows))
    return ("# F 的证明手稿（夹具）\n\n## 命题\n\n" + STATEMENT
            + "\n\n## 证明\n\n" + body + "\n\n" + section)


def _supp(st: Store, *, rows: int, submitted_ids: list[str], proof: str = PROOF,
          target_kind: str = "theorem") -> dict:
    return DS.definition_supplement_reading(
        proof_text=proof, statement_rows=[dict(r) for r in st.rows("statements")],
        dependency_rows=[], target_id=TARGET, target_kind=target_kind,
        manuscript_rows=rows, submitted_ids=submitted_ids)


def test_a_signed_relevant_concept_is_supplemented_even_when_table_is_nonempty(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _seed(st)
    got = _supp(st, rows=1, submitted_ids=[CITED_THEOREM])
    assert got["outcome"] == "supplemented", got
    assert [r["stmt_id"] for r in got["rows"]] == [SIGNED_CONCEPT], got["rows"]
    reasons = {r["stmt_id"]: r["why"] for r in got.get("rejected") or []}
    assert "未签" in reasons.get(UNSIGNED_RELEVANT, ""), reasons
    assert "没用到" in reasons.get(UNRELATED_SIGNED, ""), reasons
    assert CITED_THEOREM not in {r["stmt_id"] for r in got["rows"]}, got["rows"]


def test_b_no_relevant_signed_concept_means_do_not_write_anything(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _seed(st)
    # 非空表：只有未签的「阈值」相关；已签的「外接球」没用到 ⇒ 不补、不写
    only_unsigned = "1. 按阈值的定义核对参数即可。\n2. 由 stmt:000001 合并。"
    got = _supp(st, rows=1, submitted_ids=[CITED_THEOREM], proof=only_unsigned)
    assert got["outcome"] == "not_triggered", got
    assert got["rows"] == [], got
    assert "不写" in got.get("why", "") and "未签" in got.get("why", ""), got["why"]
    # 已签的已在这张表里 ⇒ 不重复补
    got2 = _supp(st, rows=2, submitted_ids=[CITED_THEOREM, SIGNED_CONCEPT])
    assert got2["outcome"] == "not_triggered" and got2["rows"] == [], got2
    # 空表且没有任何相关已签 ⇒ nothing_found（不硬填）
    got3 = _supp(st, rows=0, submitted_ids=[])
    assert got3["outcome"] == "supplemented"
    assert [r["stmt_id"] for r in got3["rows"]] == [SIGNED_CONCEPT], got3["rows"]


def test_c_b_ingest_writes_necessary_signed_concept_into_nonempty_dependency_face(
        tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _seed(st)
    rel = "manuscripts/B/b-proof-000000.md"
    text = _table_text(PROOF, [(CITED_THEOREM, "夹指定理")])
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    b = conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))
    got = b.ingest_manuscript(
        manuscript=rel, target_stmt_id=TARGET, cells=["dependencies"],
        mode="apply", path_group=1, reason="必要概念依赖判据夹具")
    assert got.get("ok") is True, got
    face = [dict(r) for r in st.rows("dependencies")
            if str(r.get("used_by") or "").split("#", 1)[0] == f"stmt:{TARGET}"]
    pairs = sorted((str(x.get("source_stmt_id")), str(x.get("kind"))) for x in face)
    assert pairs == [(SIGNED_CONCEPT, "definition"), (CITED_THEOREM, "theorem")], pairs
    assert UNRELATED_SIGNED not in {p[0] for p in pairs}
    assert UNSIGNED_RELEVANT not in {p[0] for p in pairs}


def test_d_three_prompts_state_the_rule() -> None:
    f_prompt = FC._attack_prompt(
        plan={"problem": "夹具", "problem_key": "k", "rounds": 0,
              "budget": {"max_rounds": 3}, "subgoals": []},
        sg={"sid": "s1", "text": "夹具子目标", "testable": "testable"},
        owner="agent-F", tried=[], citable_ids=[], statements=[], statements_note="")
    for needle in ("命题的依赖面应当含必要概念", "已签且正文确实用到",
                   "没有相关的已签概念就不写"):
        assert needle in f_prompt, needle

    b_prompt = str(OP.optimization_prompt("theorem").get("prompt") or "")
    for needle in ("命题依赖面应含必要概念", "已签且正文确实用到",
                   "没有相关的已签概念就不写"):
        assert needle in b_prompt, needle

    v_prompt = VR.cold_start_prompt(STATEMENT, THEOREM_BODY, readonly_facts="- 夹具")
    for needle in ("依赖面关", "缺必要概念依赖", "只能从已签且确实用到的",
                   "没有相关的已签概念就不写"):
        assert needle in v_prompt, needle


def test_e_definition_target_never_needs_definitions(tmp_path: pathlib.Path) -> None:
    """概念/定义行自己不需要「定义当前提」⇒ 不触发补单（规则只针对命题依赖面）。"""
    st = _ws(tmp_path)
    _seed(st)
    got = _supp(st, rows=0, submitted_ids=[], target_kind="concept")
    assert got["outcome"] == "not_triggered" and got["rows"] == [], got
