# -*- coding: utf-8 -*-
"""BDEP：依赖面收定义 / 概念（2026-12-01 起：概念是合法依赖）+ B 的补定义义务 + 换版整段替换。

业主 2026-11-26 的设计（逐字）：「如果第一版提交的依赖面为空、且自身不是定义，B 在
优化时应当把必要的定义类条目补进依赖面」「优化完替换时也要能更新依赖面」；
「最根源的依赖是定义 —— 引文成果与自足证明也会依赖几个定义」。
2026-12-01 的口径（逐字）：「明确：概念是合法依赖」—— 概念 / 定义与命题同级，
不再是"窄旁路"，也不再有三处各说各的（R1 的形态）。

## 这一份守什么（每一条都标了端）

| # | 判据 | 端 |
|---|---|---|
| a | 依赖面挂定义 / 概念 ⇒ 过（`gate_rows` 默认就收它们） | 正控 |
| b | 正文与依赖面都点概念 ⇒ 收，落 `dependencies.kind=definition`；等级不够的命题仍拒 | 正控 + 负控 |
| c | 依赖面空 + 非定义 ⇒ 补出正文实际用到的定义，每条带可复算证据 | 正控 |
| d | 拿不出依据 ⇒ 一条不填、逐条 `why` | 负控 |
| e | 换版 ⇒ 旧边消失 / 新边出现 / `events.jsonl` 留痕一条 | 正控 |
| f | 反真空：把非命题类从允许集合摘掉 ⇒ a 红 | 反真空 |
| g | 把"整段替换"还原成"只追加" ⇒ e 红（旧边残留） | 反真空 |
| h | F 的只读预览 / V 的依赖面审计 / B 的登记闸对概念依赖给同一个答案 | 对拍 |
| i | `definition_rows_ok` 四档各有各的 why（不在册 / 非 active / 非定义 / 无定义正文） | 三态 |
| j | 单字术语 / 泛词不算证据（不拿措辞巧合当判据） | 口径 |
| k | 依赖集变了 ⇒ 依赖指纹变、非平凡度 `needs_rejudge`（不被替换弄坏） | 联动 |
"""
from __future__ import annotations

import pathlib

import conftest
import pytest
from _credential_fixture import issue_credential
from agentflow import conceptrows as CR
from agentflow import depsection as DS
from agentflow import manuscriptform as MF
from agentflow import secretary_handoff as SH
from agentflow import secretary_tier_ledger as TL
from agentflow.agent_b import AgentB
from agentflow.agent_f.manuscript import _Manuscript
from agentflow.store import Store

STATEMENT = "对任意凸体 K，其极大超平面截面的体积不超过 K 的体积。"
LABEL = "hyperplane section bound"

#: 第一版正文：用到「极大超平面截面」与「凸体」两个在册定义。
PROOF_V1 = (
    "1. 取 K 的极大超平面截面 H。\n"
    "2. 由凸体的定义，H 落在 K 内 ⇒ H 的体积不超过 K 的体积。\n"
    "3. 结论：极大超平面截面的体积不超过 K 的体积。"
)
#: 第二版正文（换版）：不再用「极大超平面截面」，改用「外接球」。
PROOF_V2 = (
    "1. 把 K 与一个外接球 B 比较。\n"
    "2. 由凸体的定义，K 是闭凸集 ⇒ K 落在 B 内。\n"
    "3. 结论：K 的体积不超过 B 的体积。"
)
#: 两条第一版用到的定义 + 一条只有第二版用到的定义（证明"不是把全部定义都筛进来"）。
DEFS = (
    ("000000", "极大超平面截面", "概念（极大超平面截面）：凸体的超平面截面中体积最大的那一个。"),
    ("000002", "凸体", "概念（凸体）：有界闭凸集，且内部非空。"),
    ("000003", "外接球", "概念（外接球）：包含给定集合的最小闭球。"),
)
REL = "manuscripts/B/b-proof-000000.md"

#: 正文第 1 步点了在册概念 `stmt:000000`：表里那一行也写"第 1 步"，两处说同一件事。
PROOF_CONCEPT = (
    "1. 由 stmt:000000 的定义，每条支撑超平面上的面都含一个极端点。\n"
    "2. 取遍所有支撑超平面 ⇒ 极端点集的闭凸包与凸体相同。"
)
#: 正文第 1 步点了在册但等级不够的命题 `stmt:000010`（负控那一档）。
PROOF_CONJECTURE = (
    "1. 由 stmt:000010 的猜想，每个凸体都含一个内接正三角形。\n"
    "2. 取遍所有凸体 ⇒ 结论。"
)


# ------------------------------------------------------------------ 夹具

def _ws(tmp_path: pathlib.Path) -> tuple[Store, AgentB]:
    st = Store(tmp_path / "ws")
    st.init()
    return st, conftest.b_form_gate_ok(
        AgentB(st, extractor=None, extract_text=None, config={}))


def _seed(st: Store, *, proof: str = PROOF_V1) -> None:
    """一条在册命题（有正文、依赖面 0 行）+ 三条在册定义。"""
    conftest.seed_statement_row(
        st, stmt_id="000001", kind="theorem", label=LABEL,
        statement_full=STATEMENT, proof_text=proof, proof_no=1)
    for cid, label, definition in DEFS:
        # 2026-12-18：必要概念只从「已签（有良定性 V 签）」里选；夹具给这些定义
        # 一份已签的良定义证明位（`concept_bits` 只在 sign.state=signed 时翻 reviewed）。
        well = f"良定义性证明（{label}）：存在 / 与选择无关 / 范围与类型 / 无循环。"
        bits = CR.concept_bits(
            origin="own_result", proof_text=well,
            sign={"state": "signed", "proof_no": 1,
                  "credential": {"verification_id": "v-000001",
                                 "path": "verifications/pending/fake.jsonl#v-000001"}})
        conftest.seed_statement_row(
            st, stmt_id=cid, kind="concept", label=label,
            statement_full=definition, status="active",
            proof_text=well, bits=bits)


def _write_manuscript(root, proof: str, rows=()) -> str:
    """写一份 B 族手稿（用产品渲染器；依赖表按 `rows` 换掉空表）。"""
    text = MF.render_proof_manuscript("B", proposition=STATEMENT,
                                      proof_text=proof, label=LABEL)
    if rows:
        #: 渲染器现在按正文判空表那一句（三态）⇒ 换表时要把正文一起传进去才对得上。
        text = text.replace(
            DS.render_dependency_section([], proof_text=proof),
            DS.render_dependency_section(
                [{"quote": quote, "stmt_id": sid, "step": "第 1 步"}
                 for sid, quote in rows]))
    path = pathlib.Path(root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def _rows(st: Store, table: str) -> list[dict]:
    return [dict(x) for x in st.rows(table)]


def _face(st: Store, sid: str = "000001") -> list[dict]:
    return [x for x in _rows(st, "dependencies")
            if str(x.get("used_by") or "").split("#", 1)[0] == f"stmt:{sid}"]


def _ingest(b: AgentB, *, proof: str, path_group: int = 1, cells=("dependencies",)):
    return b.ingest_manuscript(
        manuscript=REL, target_stmt_id="000001", cells=list(cells), mode="apply",
        path_group=int(path_group), reason="BDEP 判据夹具")


def _cell(got) -> dict:
    return dict((got.get("cells") or {}).get("dependencies") or {})


def _concept_row(sid: str = "000000") -> dict:
    return {"stmt_id": sid, "kind": "concept", "label": "极大超平面截面",
            "statement_full": "概念（极大超平面截面）：凸体的超平面截面中体积最大的那一个。",
            "status": "active"}


# ==================================================== a + f：三类依赖对象
def test_a_a_definition_row_passes_the_dependency_face(tmp_path):
    """a 正控：依赖面挂一条定义类条目 ⇒ `gate_rows`（默认）就收它。"""
    st, _b = _ws(tmp_path)
    _seed(st)
    ledger = _rows(st, "statements")
    got = DS.gate_rows([{"stmt_id": "000000", "line": 17, "step": "第 1 步"}],
                       ledger)
    assert got["ok"] is True, got
    assert got["definition_rows"] == ["000000"], got
    assert dict(got.get("dep_classes") or {}) == {"000000": DS.DEP_CLASS_CONCEPT}, got
    #: 放行的理由必须能复算（不是"看它像定义"）：判据本体说得出它凭什么过。
    ok = DS.definition_rows_ok("000000", ledger)
    assert ok["ok"] is True and ok["dep_kind"] == "definition", ok
    legal = DS.non_proposition_dependency_ok("000000", statement_rows=ledger)
    assert legal["ok"] is True and legal["dep_class"] == DS.DEP_CLASS_CONCEPT, legal


def test_f_with_the_switch_off_the_definition_row_is_refused(tmp_path):
    """f 反真空：同一份夹具、把非命题类从允许集合里摘掉 ⇒ a 必须红。

    `definition_face=False` 与摘掉 `DEP_CLASSES_NOT_PROPOSITION` 是同一条判据的两个
    开关（生产恒用默认 `True`）；这一格证明 a 不是恒真。
    """
    st, _b = _ws(tmp_path)
    _seed(st)
    ledger = _rows(st, "statements")
    got = DS.gate_rows([{"stmt_id": "000000", "line": 17, "step": "第 1 步"}], ledger,
                       definition_face=False)
    assert got["ok"] is False, got
    assert got["refused"] == DS.REFUSED_LEVEL_TOO_LOW, got
    assert got["refused"] == "citation_below_proof_review", got


# ==================================================== b：概念是合法依赖（命题门槛仍不动）
def test_b_a_concept_cited_in_the_proof_body_is_a_legal_dependency(tmp_path):
    """b 正控：依赖面挂着概念、正文也点它 ⇒ 收，且台账那一行的类型是 `definition`。

    改前这一条是负控（整笔拒 `citation_below_proof_review`）：那条判据把"概念不能
    当定理引"写成了"拒收这一行"，可引池为空时模型只能删引用（2026-12-01 R1）。
    现在的表达是类型：概念 / 定义落 `dependencies.kind=definition`，不是 theorem；
    命题那一档的门槛（`citation_below_proof_review`）由下一条负控守着。
    """
    st, b = _ws(tmp_path)
    _seed(st)
    body = PROOF_CONCEPT
    _write_manuscript(st.root, body, rows=[("000000", "极大超平面截面")])
    got = _ingest(b, proof=body)
    assert got["ok"] is True, got
    face = _face(st)
    # 2026-12-18：命题依赖面应当含必要概念，即使表里已有别的引用 —— 正文第 2 步用了
    # 已签概念「凸体」（stmt:000002），B 应把它补进依赖面；已点名的 000000 保留。
    assert [(str(x["source_stmt_id"]), str(x["kind"])) for x in face] == [
        ("000000", "definition"), ("000002", "definition")], face


def test_b2_a_below_level_proposition_in_the_body_is_still_refused(tmp_path):
    """b 负控：等级不够的命题引用仍整笔拒（`citation_below_proof_review`）。"""
    st, b = _ws(tmp_path)
    _seed(st)
    conftest.seed_statement_row(
        st, stmt_id="000010", kind="conjecture", label="还没签的猜想",
        statement_full="猜想：每个凸体都含一个内接正三角形。", status="active")
    body = PROOF_CONJECTURE
    _write_manuscript(st.root, body, rows=[("000010", "还没签的猜想")])
    got = _ingest(b, proof=body)
    assert got["ok"] is False, got
    assert got["refused"] == "citation_below_proof_review", got
    assert _face(st) == [], _face(st)


# ==================================================== c + d：补定义义务的两端
def test_c_the_definitions_the_proof_actually_uses_are_supplied(tmp_path):
    """c 正控：依赖面空 + 非定义 ⇒ 补出正文实际用到的两条，每条带证据。"""
    st, b = _ws(tmp_path)
    _seed(st)
    _write_manuscript(st.root, PROOF_V1)
    got = _ingest(b, proof=PROOF_V1)
    assert got["ok"] is True, got
    cell = _cell(got)
    supp = dict(cell.get("definition_supplement") or {})
    assert supp.get("outcome") == "supplemented", supp
    assert [x["stmt_id"] for x in supp["rows"]] == ["000000", "000002"], supp["rows"]
    for row in supp["rows"]:
        evidence = dict(row["evidence"])
        assert evidence.get("kind") in ("stmt_ref", "term"), row
        assert evidence.get("term"), row
        assert evidence.get("where"), row
        assert evidence.get("snippet"), row
    #: 第三条没被正文用到 ⇒ 明确不进补单（不是"筛了全部定义"）。
    assert [x["stmt_id"] for x in supp["rejected"]] == ["000003"], supp["rejected"]
    face = _face(st)
    assert sorted(str(x["source_stmt_id"]) for x in face) == ["000000", "000002"], face
    assert {str(x["kind"]) for x in face} == {"definition"}, face
    assert all(int(x["path_group"]) == 1 for x in face), face


def test_d_no_evidence_means_nothing_is_filled(tmp_path):
    """d 负控：正文一条定义都没用到 ⇒ 不填、逐条 why（不许瞎填）。"""
    st, b = _ws(tmp_path)
    body = "1. 设 a = b + c。\n2. 移项即得 a - b = c。"
    _seed(st, proof=body)
    _write_manuscript(st.root, body)
    got = _ingest(b, proof=body)
    assert got["ok"] is True, got
    supp = dict(_cell(got).get("definition_supplement") or {})
    assert supp.get("outcome") == "nothing_found", supp
    assert supp.get("rows") == [], supp
    assert len(supp.get("rejected") or []) == 3, supp["rejected"]
    assert all(str(x.get("why") or "") for x in supp["rejected"]), supp["rejected"]
    assert _face(st) == [], _face(st)


def test_i_the_four_refusal_states_say_why(tmp_path):
    """i 三态：不在册 / 非 active / 非定义 / 没有定义正文，四档各有各的 why。"""
    st, _b = _ws(tmp_path)
    _seed(st)
    conftest.seed_statement_row(
        st, stmt_id="000004", kind="concept", label="退役的定义",
        statement_full="概念（退役）：曾经有用。", status="superseded")
    ledger = _rows(st, "statements")
    missing = DS.definition_rows_ok("999999", ledger)
    retired = DS.definition_rows_ok("000004", ledger)
    theorem = DS.definition_rows_ok("000001", ledger)
    #: "在册、active、却 `statement_full` 为空"这一档 `Statement.validate` 造不出来
    #: （active 必须有正文）⇒ 用 `index=` 直接喂一行畸形读数：判据必须 fail-closed。
    no_body = DS.definition_rows_ok("000009", None, index={
        "000009": {"stmt_id": "000009", "kind": "concept", "status": "active",
                   "statement_full": ""}})
    assert [x["ok"] for x in (missing, retired, theorem, no_body)] == [False] * 4
    whys = [x["why"] for x in (missing, retired, theorem, no_body)]
    assert "不在册" in whys[0], whys[0]
    assert "superseded" in whys[1], whys[1]
    assert "不是 definition" in whys[2], whys[2]
    assert "statement_full" in whys[3], whys[3]
    assert len(set(whys)) == 4, whys


def test_j_a_single_character_or_generic_term_is_not_evidence(tmp_path):
    """j 口径：单字术语 / 泛词不算"正文用到了它"（不拿措辞巧合当判据）。"""
    st, _b = _ws(tmp_path)
    conftest.seed_statement_row(
        st, stmt_id="000001", kind="theorem", label=LABEL,
        statement_full=STATEMENT, proof_text=PROOF_V1, proof_no=1)
    for sid, label, definition in (("000000", "群", "概念（群）：一种代数结构。"),
                                   ("000002", "定义", "概念（定义）：一个说明。")):
        well = f"良定义性证明（{label}）：存在 / 与选择无关 / 范围与类型 / 无循环。"
        bits = CR.concept_bits(
            origin="own_result", proof_text=well,
            sign={"state": "signed", "proof_no": 1,
                  "credential": {"verification_id": "v-000001",
                                 "path": "verifications/pending/fake.jsonl#v-000001"}})
        conftest.seed_statement_row(st, stmt_id=sid, kind="concept", label=label,
                                    statement_full=definition, status="active",
                                    proof_text=well, bits=bits)
    body = "1. 这是群的一个例子，按定义即可。"
    got = DS.definition_supplement_reading(
        proof_text=body, statement_rows=_rows(st, "statements"),
        dependency_rows=[], target_id="000001", target_kind="theorem",
        manuscript_rows=0)
    assert got["outcome"] == "nothing_found", got
    assert got["rows"] == [], got
    assert all("拼不出可用术语" in str(x["why"]) for x in got["rejected"]), got["rejected"]


# ==================================================== e + g：换版整段替换
def test_e_replacing_the_proof_replaces_the_whole_dependency_face(tmp_path, monkeypatch):
    """e 正控：换一版正文 ⇒ 旧边消失、新边出现、`events.jsonl` 留痕一条。"""
    st, b = _ws(tmp_path)
    _seed(st)
    _write_manuscript(st.root, PROOF_V1)
    first = _ingest(b, proof=PROOF_V1)
    assert first["ok"] is True, first
    before = {str(x["source_stmt_id"]) for x in _face(st)}
    assert before == {"000000", "000002"}, before

    _write_manuscript(st.root, PROOF_V2)
    sign = issue_credential(st.root, proof_text=PROOF_V2, statement_id="000001",
                            manuscript=REL, proof_no=1)
    assert sign.get("written") is True or sign.get("idempotent") is True, sign
    #: 换版这一笔同时交正文与依赖格（优化线的真实形态）：补单要读的是这一份新正文，
    #: 不是行上那一份旧的（只交依赖格时 B 拿不到新正文，只能按行上的读）。
    second = _ingest(b, proof=PROOF_V2, cells=("proof_text", "dependencies"))
    assert second["ok"] is True, second
    cell = _cell(second)
    after = {str(x["source_stmt_id"]) for x in _face(st)}
    assert after == {"000002", "000003"}, after
    assert int(cell.get("dropped") or 0) == 1, cell
    replaced = [dict(x) for x in (cell.get("replaced") or [])]
    assert len(replaced) == 1, replaced
    assert replaced[0]["source_stmt_id"] == "000000", replaced
    assert replaced[0]["path_group"] == 1, replaced
    #: 留痕要能回答"谁在什么时候换掉了哪几条"：删行经 `Tx.delete` 进 events.jsonl。
    events = [ev for ev in st.read_events()
              if str(ev.get("op") or "") == "delete"
              and str(ev.get("table") or "") == "dependencies"]
    assert len(events) == 1, events
    assert str((events[0].get("row") or {}).get("dep_id")) == str(replaced[0]["dep_id"])
    assert events[0].get("actor") == "secretary-B", events[0]
    assert events[0].get("ts"), events[0]
    assert events[0].get("note") == "record_manuscript_dependency_face:replace"


def test_g_restoring_append_only_leaves_the_old_edge(tmp_path, monkeypatch):
    """g 反真空：把"整段替换"还原成"只追加" ⇒ e 红（旧边留在依赖面上）。"""
    def _append_only(self, tx, *, steps, sid, group_no, out):
        from agentflow.secretary_deps import _stamp_path_number

        out["deps_dropped"] = 0
        return _stamp_path_number(steps, path_group=int(group_no),
                                  proof_no=int(group_no))

    monkeypatch.setattr(SH.HandoffMixin, "_stamp_and_replace_group_in_tx",
                        _append_only)
    st, b = _ws(tmp_path)
    _seed(st)
    _write_manuscript(st.root, PROOF_V1)
    assert _ingest(b, proof=PROOF_V1)["ok"] is True
    _write_manuscript(st.root, PROOF_V2)
    issue_credential(st.root, proof_text=PROOF_V2, statement_id="000001",
                     manuscript=REL, proof_no=1)
    second = _ingest(b, proof=PROOF_V2, cells=("proof_text", "dependencies"))
    assert second["ok"] is True, second
    after = {str(x["source_stmt_id"]) for x in _face(st)}
    #: 刀口这一格必须红：旧正文独有的 `stmt:000000` 残留下来（这正是改前的形态）。
    assert "000000" in after, after
    assert int(_cell(second).get("dropped") or 0) == 0, _cell(second)


def test_e2_an_empty_dependency_section_does_not_wipe_the_face(tmp_path):
    """边界：这一份稿的依赖表是空的 ⇒ 不拿空表清空依赖面（空表多半是没写完）。"""
    st, b = _ws(tmp_path)
    _seed(st)
    _write_manuscript(st.root, PROOF_V1)
    assert _ingest(b, proof=PROOF_V1)["ok"] is True
    before = {str(x["source_stmt_id"]) for x in _face(st)}
    #: 换成一份"正文什么都没用到"的稿：补单为空 ⇒ 这一格 `unchanged`、依赖面原样。
    body = "1. 设 a = b + c。\n2. 移项即得 a - b = c。"
    _write_manuscript(st.root, body)
    issue_credential(st.root, proof_text=body, statement_id="000001",
                     manuscript=REL, proof_no=1)
    second = _ingest(b, proof=body, cells=("proof_text", "dependencies"))
    assert second["ok"] is True, second
    assert str(_cell(second).get("outcome") or "") == "unchanged", _cell(second)
    assert {str(x["source_stmt_id"]) for x in _face(st)} == before, _face(st)


# ==================================================== h：三处给同一个答案
def test_h_f_outlet_v_audit_and_b_gate_agree_on_the_concept_row(tmp_path, monkeypatch):
    """h 对拍：F 的只读预览、V 的依赖面审计、B 的登记闸对"概念依赖"给同一个答案。

    改前这一格是"三处都不读新判据，F / V 仍拒"——那正是 R1 的形态（三处各说各的）。
    2026-12-01 起三处读同一个判据（`non_proposition_dependency_ok`）：摘掉它 ⇒
    三处同时红（同一个判据在承重，不是三份实现各让一步）。
    """
    st, _b = _ws(tmp_path)
    _seed(st)
    body = PROOF_CONCEPT
    text = _write_manuscript(st.root, body, rows=[("000000", "极大超平面截面")])

    class _FOutlet:            # `preview_dependencies` 只用这一格
        store = st

    f_reading = _Manuscript.preview_dependencies(_FOutlet(), text)
    assert f_reading.get("ok") is True, f_reading
    v_reading = DS.dependency_review(text, _rows(st, "statements"))
    assert v_reading.get("ok") is True, v_reading
    row = {"stmt_id": "000000", "line": 17, "step": "第 4 步"}
    assert DS.gate_rows([row], _rows(st, "statements")).get("ok") is True

    #: 反真空：把非命题类从允许集合里摘掉 ⇒ 三处同时拒（否则这条对拍是橡皮图章）。
    monkeypatch.setattr(DS, "DEP_CLASSES_NOT_PROPOSITION", ())
    assert _Manuscript.preview_dependencies(_FOutlet(), text).get("ok") is False
    assert DS.dependency_review(text, _rows(st, "statements")).get("ok") is False
    assert DS.gate_rows([row], _rows(st, "statements")).get("ok") is False


def test_h2_the_non_proposition_class_is_on_by_default(tmp_path):
    """h 的第二半：`gate_rows` 默认就收概念 / 定义（生产调用点不必传开关）。

    `definition_face` 只剩"反真空开关"这一个身份：默认 `True`，且 keyword-only。
    """
    import inspect

    params = inspect.signature(DS.gate_rows).parameters
    assert params["definition_face"].default is True, params["definition_face"]
    assert params["definition_face"].kind is inspect.Parameter.KEYWORD_ONLY, params
    st, _b = _ws(tmp_path)
    _seed(st)
    assert DS.gate_rows([{"stmt_id": "000002", "line": 17, "step": "第 1 步"}],
                        _rows(st, "statements")).get("ok") is True


# ==================================================== k：与非平凡度的既有口径
def test_k_the_dependency_change_asks_for_a_re_judge(tmp_path):
    """k 联动：替换依赖面之后依赖指纹变、非平凡度读成 `needs_rejudge`（不沿用旧档）。

    这一条不改非平凡度那一格（`secretary_tier_ledger`）：它本来就把依赖身份算进
    指纹、对"依赖集变了"给 `needs_rejudge`。这里钉的是"替换没有把它弄坏"。
    """
    st, b = _ws(tmp_path)
    _seed(st)
    _write_manuscript(st.root, PROOF_V1)
    assert _ingest(b, proof=PROOF_V1)["ok"] is True
    row = next(x for x in _rows(st, "statements") if x["stmt_id"] == "000001")
    sha_v1 = TL.deps_sha256(derived_from=row.get("derived_from"),
                            dependency_rows=_rows(st, "dependencies"),
                            stmt_id="000001")
    sec = b._statement_secretary()
    recorded = sec.record_nontriviality(
        {"nontriviality": 2, "nontriviality_tri": "computed", "applicable": True,
         "proof_text": PROOF_V1},
        stmt_id="000001", path_group=1, statement_full=STATEMENT)
    assert recorded.get("recorded") is True, recorded

    _write_manuscript(st.root, PROOF_V2)
    issue_credential(st.root, proof_text=PROOF_V2, statement_id="000001",
                     manuscript=REL, proof_no=1)
    assert _ingest(b, proof=PROOF_V2, cells=("proof_text", "dependencies"))["ok"] is True
    deps_now = _rows(st, "dependencies")
    sha_v2 = TL.deps_sha256(derived_from=row.get("derived_from"),
                            dependency_rows=deps_now, stmt_id="000001")
    assert sha_v2 != sha_v1, (sha_v1, sha_v2)
    reading = TL.nontriviality_of(
        str(st.root), STATEMENT, stmt_id="000001", path_group=1, path_groups=[1],
        current_deps_sha=sha_v2)
    assert reading.get("deps_state") == "changed", reading
    assert reading.get("paths_needs_rejudge") == [1], reading
