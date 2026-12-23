# -*- coding: utf-8 -*-
"""判据（2026-12-23 审计 S-4，业主裁定为真缺陷）：命题类的 `no_longer_needed`
不能由主人自述一句「不再需要」就通过 —— 要一次独立于主人的语义判定。

- 改前：任意 kind（含 theorem / lemma / proposition）只要 `abandon_basis` 非空就
  `checked=True`；实测 `theorem + abandon_basis="x"` 就能清 `statements_unsigned`。
- 改后：concept / definition 保留既有挡板（有有效 V 签拒 / MAPPING 引用拒），
  basis 非空即可；其余一切 kind（含词表外、先改 concept 再放弃的两步走）还要过
  `Secretary.judge_abandon_necessity` 的独立性判定：
    * 没判定面 / 没判成 / 判「是」却读不出 why ⇒ `abandon_necessity_not_judged`
    * 判否 ⇒ `abandon_necessity_not_genuine`
    * 判定声称的替代命题不存在 / 不是 active / 指回自己 ⇒
      `abandon_necessity_replacement_invalid`
  两个写口（`table.update` → `amend_statement_meta` 与直调 `apply_abandonment`）
  都受同一道闸管；不传判定面不是旁路。
- 其它档不受这一问影响：`math_error` 仍只认 `defect_ref`，`difficulty` /
  `counterexample` / `space_too_large` 照旧走自己的证据。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import conductor as CND
from agentflow import secretary as SEC
from agentflow import statementabandon as SA
from agentflow import verifications as VR
from agentflow.store import Store

from conftest import seed_statement_row

SID = "000001"
OTHER = "000002"
FULL = "设 X 为有限群，若 H 是 X 的正规子群，则商群 X/H 存在。"
BASIS = "x"
GOOD_WHERE = "它原先只服务于已放弃的旧路线；现行论文与证明链都不再使用，且对主结论无贡献。"


def _ws(tmp_path: pathlib.Path, *, sid: str = SID, kind: str = "theorem",
        full: str = FULL, proof: str = "", label: str = "thm:quoted") -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    seed_statement_row(st, stmt_id=sid, kind=kind, statement_full=full,
                       statement_text=full[:60], label=label, proof_text=proof)
    return st


def _row(st: Store, sid: str = SID) -> dict:
    return next(dict(r) for r in st.rows("statements") if str(r.get("stmt_id")) == sid)


def _put_active(st: Store, sid: str = OTHER, *, kind: str = "theorem",
                full: str = "设 G 为有限群，则 |G| 整除 |G| 的阶乘。") -> dict:
    return seed_statement_row(st, stmt_id=sid, kind=kind, statement_full=full,
                              statement_text=full[:60], label=f"thm:{sid}")


def _registry(st: Store):
    from agentflow.tools import table_tools
    from agentflow.tools.base import ToolRegistry

    reg = ToolRegistry(name="tables")
    reg.bound_role = "B"
    table_tools.register(reg, store=st)
    return reg


def _table_update(st: Store, sid: str = SID, **kw):
    reg = _registry(st)
    with CND.calling_as("t-s4", "B"):
        return reg.call("table.update", table="statements", id=sid, **kw)


class _Call:
    def __init__(self, *, ok: bool = True, problem: str = "", detail: str = ""):
        self.ok, self.problem, self.detail = ok, problem, detail
        self.text = ""
        self.model = "fake"
        self.prompt_version = "t"
        self.prompt_sha256 = "0" * 64
        self.cost = {}


class _Seam:
    """模型缝的替身（只实现 `ask_json`；形状与 `LlmSeam` 一致到本文件用到的程度）。"""

    def __init__(self, data: dict | None = None, *, raises: BaseException | None = None,
                 ok: bool = True):
        self.data, self.raises, self.ok = dict(data or {}), raises, ok
        self.prompts: list[str] = []
        self.systems: list[str] = []

    def ask_json(self, prompt: str, *, system: str = "", task_id: str = "",
                 note: str = ""):
        self.prompts.append(str(prompt))
        self.systems.append(str(system))
        if self.raises is not None:
            raise self.raises
        return dict(self.data), _Call(ok=self.ok,
                                      problem="" if self.ok else "bad_json",
                                      detail="" if self.ok else "不是 JSON")


def _yes(**over) -> dict:
    out = {"genuinely_unneeded": True, "where": GOOD_WHERE, "replacement": "",
           "problems": [], "decision": "确实不再需要"}
    out.update(over)
    return out


def _no(**over) -> dict:
    out = {"genuinely_unneeded": False, "where": "", "replacement": "",
           "problems": ["abandon_basis 只有一句「x」，说不出它原先做什么、为什么现在不需要"],
           "decision": "仍需要"}
    out.update(over)
    return out


def _sec(st: Store, seam: _Seam | None) -> SEC.Secretary:
    return SEC.Secretary("B", root=st.root, store=st, seam=seam,
                         enable_model=seam is not None)


def _check(st: Store, *, judge=None, basis: str = BASIS, kind: str = "no_longer_needed",
           **kw) -> dict:
    return SA.check_abandon_reason(
        st, kind=kind, basis=basis, statement_id=SID, statement=_row(st),
        root=str(st.root), necessity_judge=judge, **kw)


# ---------------------------------------------------------------- a 无判定面 / 空泛理由 ⇒ 拒
def test_a_a_theorem_with_a_bare_basis_is_refused_in_both_write_paths(tmp_path):
    st = _ws(tmp_path)
    before = _row(st)
    # ① 判据直调：没有独立判定面 ⇒ 受控拒（不是「没查成就算了」）
    got = _check(st)
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, got
    assert "necessity_judge" in str(got.get("why") or ""), got
    # signed-proof 挡板仍先读数：这一条没有签，所以拒因不是 signed-proof
    assert (got.get("detail") or {}).get("signed_proofs", {}).get("signed") is False, got
    # ② 低层写口直调：不传判定面不是旁路，一个字节不写
    low = SA.apply_abandonment(st, statement_id=SID, reason="边角", at="2026-12-23T10:00:00+08:00",
                               abandon_kind="no_longer_needed", abandon_basis=BASIS)
    assert low.get("checked") is False, low
    assert low.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, low
    assert _row(st) == before, "受控拒必须一个字节都不写"
    # ③ 秘书写口（table.update 的正路）：没有缝 ⇒ 同样受控拒
    sec = _sec(st, None)
    wrote = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": BASIS}, role="B")
    assert wrote.get("checked") is False and wrote.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, wrote
    assert _row(st) == before, _row(st)
    # ④ 通用写口：生产接线（for_role_wired）造出来的秘书没有判断面 ⇒ 同一拒码
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(SEC, "for_role_wired",
                       lambda role, *, root=None, store=None, **kw: SEC.Secretary(
                           str(role), root=root, store=store, enable_model=False))
        res = _table_update(st, patch={"status": "abandoned"},
                            abandon_kind="no_longer_needed", abandon_basis=BASIS)
    finally:
        monkey.undo()
    assert res.ok is False, res
    assert dict(res.meta or {}).get("kind") == SA.ABANDON_NECESSITY_NOT_JUDGED, res.meta
    assert _row(st) == before, _row(st)


# ---------------------------------------------------------------- b 独立判定说「是」⇒ 过
def test_b_independent_judgement_yes_allows_the_abandonment(tmp_path):
    st = _ws(tmp_path)
    seam = _Seam(_yes())
    sec = _sec(st, seam)
    got = _check(st, judge=sec.judge_abandon_necessity)
    assert got.get("checked") is True, got
    assert (got.get("detail") or {}).get("necessity", {}).get("genuinely_unneeded") is True, got
    assert (got.get("detail") or {}).get("necessity", {}).get("where") == GOOD_WHERE, got
    # 真走到了模型缝：一次调用；题面稳定、材料里有这条命题与主人写的理由
    assert len(seam.prompts) == 1 and len(seam.systems) == 1, (seam.prompts, seam.systems)
    assert "必要性" in seam.systems[0], seam.systems[0]
    assert FULL in seam.prompts[0] and BASIS in seam.prompts[0], seam.prompts[0]
    # 走秘书写口落盘：行变成 abandoned，理由仍是结构化 no_longer_needed
    wrote = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": BASIS}, role="B")
    assert wrote.get("checked") is True and wrote.get("amended") is True, wrote
    row = _row(st)
    assert row["status"] == "abandoned", row
    parsed = SA.parse_abandon_reason(row["quote_reason"])
    assert parsed["complete"] is True and parsed["abandon_kind"] == "no_longer_needed", parsed
    assert parsed["abandon_basis"] == BASIS, parsed
    assert len(seam.prompts) == 2, seam.prompts  # 判据直调一次 + 写口一次


def test_b2_direct_apply_accepts_an_explicit_necessity_judge(tmp_path):
    st = _ws(tmp_path)
    sec = _sec(st, _Seam(_yes()))
    got = SA.apply_abandonment(st, statement_id=SID, reason="边角",
                               at="2026-12-23T10:00:00+08:00",
                               abandon_kind="no_longer_needed", abandon_basis=BASIS,
                               necessity_judge=sec.judge_abandon_necessity)
    assert got.get("checked") is True and got.get("abandoned") is True, got
    assert _row(st)["status"] == "abandoned", _row(st)


# ---------------------------------------------------------------- c 独立判定说「否」⇒ 拒
def test_c_independent_judgement_no_refuses_and_writes_nothing(tmp_path):
    st = _ws(tmp_path)
    before = _row(st)
    seam = _Seam(_no())
    sec = _sec(st, seam)
    got = _check(st, judge=sec.judge_abandon_necessity)
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_NECESSITY_NOT_GENUINE, got
    assert "abandon_basis" in str(got.get("why") or ""), got
    wrote = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": BASIS}, role="B")
    assert wrote.get("checked") is False and wrote.get("refused") == SA.ABANDON_NECESSITY_NOT_GENUINE, wrote
    assert _row(st) == before, _row(st)


def test_c2_table_update_route_reaches_the_independent_judge(tmp_path):
    """生产接线：`table.update` → 真秘书 → `judge_abandon_necessity` → 模型缝，一次。"""
    cases = [(_yes(), True, ""), (_no(), False, SA.ABANDON_NECESSITY_NOT_GENUINE)]
    for i, (verdict, expect_ok, expect_code) in enumerate(cases):
        st = _ws(tmp_path / f"c{i}")
        seam = _Seam(verdict)
        monkey = pytest.MonkeyPatch()
        try:
            monkey.setattr(SEC, "for_role_wired",
                           lambda role, *, root=None, store=None, **kw: SEC.Secretary(
                               str(role), root=root, store=store, seam=seam,
                               enable_model=True))
            res = _table_update(st, patch={"status": "abandoned"},
                                abandon_kind="no_longer_needed", abandon_basis=BASIS)
        finally:
            monkey.undo()
        assert bool(res.ok) is expect_ok, (res.error, res.data)
        if expect_code:
            assert dict(res.meta or {}).get("kind") == expect_code, res.meta
            assert _row(st)["status"] == "active", _row(st)
        else:
            assert _row(st)["status"] == "abandoned", _row(st)
        assert len(seam.prompts) == 1, f"{i}: seam called {len(seam.prompts)} times"
        assert "必要性" in seam.systems[0], seam.systems[0]


# ---------------------------------------------------------------- d 判定自身 fail-closed
def test_d_the_judge_itself_is_fail_closed_on_bad_replies(tmp_path):
    st = _ws(tmp_path)
    no_seam = _sec(st, None).judge_abandon_necessity(statement=_row(st), basis=BASIS)
    assert no_seam["checked"] is False and no_seam["refused"] == SA.ABANDON_NECESSITY_NOT_JUDGED, no_seam
    timeout = _sec(st, _Seam({"x": 1}, raises=TimeoutError("模型超时"))).judge_abandon_necessity(
        statement=_row(st), basis=BASIS)
    assert timeout["checked"] is False and "没判成" in timeout["reason"], timeout
    bad_json = _sec(st, _Seam({}, ok=False)).judge_abandon_necessity(
        statement=_row(st), basis=BASIS)
    assert bad_json["checked"] is False, bad_json
    not_bool = _sec(st, _Seam(_yes(genuinely_unneeded="yes"))).judge_abandon_necessity(
        statement=_row(st), basis=BASIS)
    assert not_bool["checked"] is False, not_bool
    no_where = _sec(st, _Seam(_yes(where="   "))).judge_abandon_necessity(
        statement=_row(st), basis=BASIS)
    assert no_where["checked"] is False and "where" in no_where["reason"], no_where
    no_problems = _sec(st, _Seam(_no(problems=[]))).judge_abandon_necessity(
        statement=_row(st), basis=BASIS)
    assert no_problems["checked"] is False, no_problems
    yes = _sec(st, _Seam(_yes())).judge_abandon_necessity(statement=_row(st), basis=BASIS)
    assert yes["checked"] is True and yes["genuinely_unneeded"] is True, yes
    no = _sec(st, _Seam(_no())).judge_abandon_necessity(statement=_row(st), basis=BASIS)
    assert no["checked"] is True and no["genuinely_unneeded"] is False, no
    assert no["refused"] == SA.ABANDON_NECESSITY_NOT_GENUINE, no
    # 没有 basis 时连调用都不发；空判定面同样受控拒
    st2 = _ws(tmp_path / "blank")
    seam = _Seam(_yes())
    empty = _sec(st2, seam).judge_abandon_necessity(statement=_row(st2), basis="   ")
    assert empty["checked"] is False and empty["refused"] == "abandon_reason_missing", empty
    assert seam.prompts == [], seam.prompts


# ---------------------------------------------------------------- e 概念/定义保留低风险出口
@pytest.mark.parametrize("kind", ["concept", "definition"])
def test_e_concept_and_definition_need_no_necessity_judge(tmp_path, kind):
    st = _ws(tmp_path, kind=kind, full="设 X 为带单位元的环，X 的素理想集记为 Spec X。",
             label=f"{kind}:spec")
    got = _check(st)
    assert got.get("checked") is True, got
    assert (got.get("detail") or {}).get("necessity") is None, got
    low = SA.apply_abandonment(st, statement_id=SID, reason="边角", at="2026-12-23T10:00:00+08:00",
                               abandon_kind="no_longer_needed", abandon_basis=BASIS)
    assert low.get("checked") is True and low.get("abandoned") is True, low
    row = _row(st)
    assert row["status"] == "abandoned", row
    # 低层直调对 concept/definition 保留旧形状：标记可解析（理由正文进自由文本）；
    # 经 Secretary 的结构化写口（table.update）才会把 no_longer_needed 编成结构化理由。
    assert SA.parse_abandon(row["quote_reason"]).get("checked") is True, row["quote_reason"]


# ---------------------------------------------------------------- f 两步走 / 未知 kind 不绕
def test_f_a_two_step_kind_change_does_not_bypass_the_necessity_gate(tmp_path):
    st = _ws(tmp_path)  # 原本是 theorem
    sec = _sec(st, None)
    first = sec.amend_statement_meta(SID, {"kind": "concept"}, role="B")
    assert first.get("checked") is True and first.get("amended") is True, first
    assert _row(st)["kind"] == "concept", _row(st)
    assert SA.abandon_effective_kind(_row(st)) == "theorem", SA.abandon_effective_kind(_row(st))
    before = _row(st)
    second = sec.amend_statement_meta(
        SID, {"status": "abandoned", "abandon_kind": "no_longer_needed",
              "abandon_basis": BASIS}, role="B")
    assert second.get("checked") is False, second
    assert second.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, second
    assert _row(st) == before, _row(st)
    low = SA.apply_abandonment(st, statement_id=SID, reason="边角",
                               at="2026-12-23T10:00:00+08:00",
                               abandon_kind="no_longer_needed", abandon_basis=BASIS)
    assert low.get("checked") is False and low.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, low
    assert _row(st) == before, _row(st)


@pytest.mark.parametrize("kind", ["example", "remark", ""])
def test_f2_an_unknown_kind_is_not_treated_as_exempt(tmp_path, kind):
    # 词表外的 kind 写不进新行（schema 拒）；这里的命题形状是直接交给判据的读法：
    # ``is_abandon_exempt`` 只认 concept/definition，其余一律按命题要求必要性判定。
    st = _ws(tmp_path)
    got = SA.check_abandon_reason(
        st, kind="no_longer_needed", basis=BASIS, statement_id=SID,
        statement={**_row(st), "kind": kind}, root=str(st.root))
    assert got.get("checked") is False and got.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, got


# ---------------------------------------------------------------- g 替代命题指针要立得住
def test_g_a_real_active_replacement_is_reported_and_allowed(tmp_path):
    st = _ws(tmp_path)
    _put_active(st, OTHER)
    seam = _Seam(_yes(replacement="stmt:000002"))
    sec = _sec(st, seam)
    got = _check(st, judge=sec.judge_abandon_necessity)
    assert got.get("checked") is True, got
    nec = (got.get("detail") or {}).get("necessity") or {}
    assert nec.get("replacement") == "stmt:000002", nec
    assert "000002" in seam.prompts[0], seam.prompts[0]  # 活性候选进了材料
    assert f'"stmt_id": "{OTHER}"' in seam.prompts[0], seam.prompts[0]


@pytest.mark.parametrize("replacement, needle", [
    ("stmt:000099", "不在册"),
    ("stmt:000001", "自己"),
    ("not-a-stmt", "stmt:NNNNNN"),
    ("stmt:000003", "不是 active"),
])
def test_g2_a_bogus_replacement_pointer_invalidates_the_verdict(tmp_path, replacement, needle):
    st = _ws(tmp_path)
    _put_active(st, OTHER)
    seed_statement_row(st, stmt_id="000003", kind="theorem",
                       statement_full="一条已废弃的命题。", statement_text="已废弃",
                       status="superseded", quote_reason="夹具：已被取代")
    seam = _Seam(_yes(replacement=replacement))
    before = _row(st)
    got = _check(st, judge=_sec(st, seam).judge_abandon_necessity)
    assert got.get("checked") is False, got
    assert got.get("refused") == SA.ABANDON_NECESSITY_REPLACEMENT_INVALID, got
    assert needle in str(got.get("why") or ""), got
    assert _row(st) == before, _row(st)


# ---------------------------------------------------------------- h 其它档不受这一问影响
def test_h_math_error_with_a_real_defect_ref_still_passes_without_any_judge(tmp_path):
    proof = "第 5 步直接用了结论；其余步骤可逐点验证。"
    st = _ws(tmp_path, proof=proof)
    missing = _check(st, kind="math_error", basis="第 5 步的界对不上",
                     defect_ref="verifications/000001.jsonl#v-000001")
    assert str(missing.get("refused") or "").startswith("abandon_defect"), missing
    assert missing.get("refused") != SA.ABANDON_NECESSITY_NOT_JUDGED, missing
    made = VR.record_verification(
        st.root, statement_id=SID, proof_text=proof,
        verdict={"verdict": "有毛病", "defect_step": 5,
                 "findings": [{"detail": "夹具：第 5 步的断言不成立", "level": "error",
                               "step": 5}]},
        secretary_judge={"axis": "fault", "checked": True, "reason": "夹具：秘书判定"},
        flip=False)
    assert bool(made), made
    got = _check(st, kind="math_error", basis="第 5 步的界对不上，第 5 步直接用了结论",
                 defect_ref="verifications/000001.jsonl#v-000001")
    assert got.get("checked") is True, got
    assert got.get("refused") == "", got
    # 没有判定面也不影响 math_error：它自己那一档的证据已经齐了
    applied = SA.apply_abandonment(st, statement_id=SID, reason="有错",
                                   at="2026-12-23T10:00:00+08:00",
                                   abandon_kind="math_error",
                                   abandon_basis="第 5 步的界对不上，第 5 步直接用了结论",
                                   defect_ref="verifications/000001.jsonl#v-000001")
    assert applied.get("checked") is True and applied.get("abandoned") is True, applied


def test_h2_other_tiers_still_refuse_with_their_own_codes(tmp_path):
    st = _ws(tmp_path)
    cases = [
        (dict(kind="math_error", defect_ref=""), "abandon_defect_ref_required"),
        (dict(kind="difficulty", difficulty=""), "abandon_difficulty_required"),
        (dict(kind="counterexample", experiment_id=""), "abandon_counterexample_required"),
        (dict(kind="space_too_large", space=None), "abandon_space_required"),
    ]
    for kw, expect in cases:
        got = _check(st, **kw)
        assert got.get("checked") is False, got
        assert got.get("refused") == expect, got
        assert got.get("refused") != SA.ABANDON_NECESSITY_NOT_JUDGED, got


# ---------------------------------------------------------------- i 其它写法不旁路
def test_i_a_structured_quote_reason_does_not_bypass_the_necessity_judge(tmp_path):
    """不交 `abandon_kind`/`abandon_basis` 参数、直接把结构化标记塞进 `quote_reason`：
    判据照样走到必要性判定，没有缝 ⇒ 受控拒，行不动。"""
    st = _ws(tmp_path)
    before = _row(st)
    marker = SA.abandon_marker(
        at="2026-12-23T10:00:00+08:00",
        reason=SA.structured_reason(kind="no_longer_needed", basis="m"))
    sec = _sec(st, None)
    wrote = sec.amend_statement_meta(
        SID, {"status": "abandoned", "quote_reason": marker}, role="B")
    assert wrote.get("checked") is False, wrote
    assert wrote.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, wrote
    assert _row(st) == before, _row(st)
    # 反真空：把判定面接上（判定说确实不再需要）⇒ 同一种写法能过
    ok = SEC.Secretary("B", root=st.root, store=st, seam=_Seam(_yes()),
                       enable_model=True).amend_statement_meta(
        SID, {"status": "abandoned", "quote_reason": marker}, role="B")
    assert ok.get("checked") is True and ok.get("amended") is True, ok
    assert _row(st)["status"] == "abandoned", _row(st)


def test_i2_an_already_abandoned_row_cannot_rewrite_its_reason_without_the_judge(tmp_path):
    """已 abandoned 不是免检通行证：把旧理由改写成 no_longer_needed 也要过必要性判定。"""
    st = _ws(tmp_path)
    legacy = SA.abandon_marker(at="2026-12-23T09:00:00+08:00", reason="历史自由文本理由")
    with st.tx("statements", actor="test") as tx:
        row = _row(st)
        row.update(status="abandoned", quote_reason=legacy)
        tx.upsert("statements", row, note="fixture:legacy-abandoned")
    new_marker = SA.abandon_marker(
        at="2026-12-23T09:00:00+08:00",
        reason=SA.structured_reason(kind="no_longer_needed", basis="m"))
    sec = _sec(st, None)
    wrote = sec.amend_statement_meta(SID, {"quote_reason": new_marker}, role="B")
    assert wrote.get("checked") is False, wrote
    assert wrote.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, wrote
    assert _row(st)["quote_reason"] == legacy, _row(st)


def test_i3_the_gate_validates_the_verdict_shape_even_for_a_custom_callable(tmp_path):
    """自定义判定面返回坏形状时，闸自己也不采信（不把 checked=True 当结论）。"""
    st = _ws(tmp_path)
    no_bool = _check(st, judge=lambda **_: {"checked": True, "where": "x"})
    assert no_bool.get("checked") is False, no_bool
    assert no_bool.get("refused") == SA.ABANDON_NECESSITY_NOT_GENUINE, no_bool
    no_where = _check(st, judge=lambda **_: {
        "checked": True, "genuinely_unneeded": True, "where": "   ",
        "replacement": "", "problems": []})
    assert no_where.get("checked") is False, no_where
    assert no_where.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, no_where
    # 判定面炸了 ⇒ 没判成，不是「有理由」
    boom = _check(st, judge=lambda **_: (_ for _ in ()).throw(TimeoutError("超时")))
    assert boom.get("checked") is False, boom
    assert boom.get("refused") == SA.ABANDON_NECESSITY_NOT_JUDGED, boom
