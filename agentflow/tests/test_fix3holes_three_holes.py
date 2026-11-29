# -*- coding: utf-8 -*-
"""FIX3HOLES：三处洞的判据（Mathlib 三档 / 重送闸的撤回入口 / C 的手那一句）。

依据（三份，逐条）：
- `temp/audit-cross/REPORT.md` 第 3 条（L 的 Mathlib 两处口径相反，L-K2）；
- `temp/audit-ghv/REPORT.md` §6 第 2 条（「撤回形事层归类」没有带号可走的路）；
- `temp/fixconn/REPORT.md` §②.4 的 P-1（C 的 #10 在渲染面仍是旧句）。
现场复算与改动见 `temp/fix3holes/REPORT.md`。

## 七条（与施工单 a–g 一一对应）

| # | 判据 | 函数 |
|---|---|---|
| a | Mathlib 四档在 `TOOLCHAIN_FACTS`（文本 + 11 个角色的渲染面）与 `TOOLCHAIN_FORMAL`（#90）逐字一致；`unknown` 不含「可用 / 不可用」 | `test_a_mathlib_tier_line_is_verbatim_everywhere` |
| b | 反真空：把 `unknown` 档写成 `usable` 那句 ⇒ a 红 | `test_b_anti_vacuum_writing_unknown_as_usable_turns_a_red` |
| c | 带号 + `defect_scope="proof"` ⇒ 不被 `statement_scope_fault_unamended` 拒 | `test_c_numbered_verify_with_proof_scope_is_not_refused` |
| d | 带号 + `defect_scope="statement"` ⇒ 仍然被拒 | `test_d_numbered_verify_with_statement_scope_is_still_refused` |
| e | 反真空：把撤回信号摘掉（`RETRACTING_SCOPES=()`）⇒ c 红 | `test_e_anti_vacuum_removing_the_retraction_signal_turns_c_red` |
| f | C 的渲染面那一句 == 声明面那一句（现算，不手抄） | `test_f_c_hand_render_matches_the_declared_note` |
| g | 反真空：把渲染面那句改回旧句 ⇒ f 红 | `test_g_anti_vacuum_old_c_hand_line_turns_f_red` |

## R9（进程状态三件事）

a/b 会动 `agent_prompts` 的四张缓存（读数 / 开关 / 两段文案）：进时钉住
`AGENTFLOW_LEAN_ENABLED=1` 并清缓存，断时断言 `mathlib_tier()` 真的拿到那一档，
出时再清一次（否则下一组用例读到的是本组的假读数）。没有裸 `sleep`（R5）。

## 这一层机器判不了什么（写在这里，别当成判据）

Mathlib 那一档的真值来自第 ⑤ 步那一次真编译（`leantoolchain`）；本判据只钉
「同一档在三处说的是同一句话」，不重跑编译（真编译的判据在 `test_leantoolchain*`）。
重送闸的撤回信号是 V 自己的声明 —— 判据钉「声明被认」与「`statement` 不被认」，
不钉「V 声明得对不对」（那要靠审稿，不是结构判据）。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import agent_prompts as AP
from agentflow import secretary as SEC
from agentflow import specs
from agentflow import v_defect as VD
from agentflow.promptkit import Scope
from agentflow.store import Store
from agentflow.tools import build_registry

ROLES = ("M", "A", "B", "C", "D", "E", "F", "G", "H", "L", "V")
TIERS = ("usable", "unusable", "absent", "unknown")


# ------------------------------------------------------------------ 渲染夹具


@pytest.fixture(scope="module")
def registry(tmp_path_factory: pytest.TempPathFactory):
    """生产同形的装配（与 `agent_loop` 的调用点同一组参数；空工作区）。"""
    ws = tmp_path_factory.mktemp("fix3holes-ws")
    store = Store(ws)
    store.init()
    return build_registry(store=store, workspace_root=ws, strict=True).registry


def _render(role: str, reg) -> str:
    """`system_prompt` 的生产路径（`role_prompt_registry(...).assemble(...).render()`）。"""
    preg = AP.role_prompt_registry(
        role, registry=reg,
        toolchain_facts=AP.toolchain_facts_text(),
        toolchain_formal=AP.toolchain_formal_text(),
    )
    return preg.assemble(Scope(role=role)).render()


# ------------------------------------------------------------------ Mathlib 夹具


def _mathlib(state: str, *, missing: tuple[str, ...] = ()) -> dict:
    """一份 `toolchain.mathlib_state()` 形状的读数（只造本判据读的那几格）。"""
    probe = {
        "checked": state in ("usable", "unusable", "absent"),
        "verified": state == "usable",
        "status": state,
        "reason": f"夹具：{state}",
        "missing_imports": list(missing),
        "elapsed_sec": None,
        "exit_code": None,
    }
    return {
        "state": state,
        "checked": probe["checked"],
        "root": "" if state == "absent" else "D:/fixture/mathlib4",
        "reading_source": "settings",
        "reason": f"夹具：{state}",
        # 文件面读数：改前它被当成结论读（这一格今天不再进模型面；留着证明判据不吃它）。
        "import_mathlib": "夹具：文件面（不是结论）",
        "import_mathlib_probe": probe,
        "import_mathlib_measured": f"夹具：{state}",
    }


def _fake_readings(mathlib: dict):
    probe = {"checked": True, "available": [{"name": "lean", "version": "4.7.0"}],
             "reason": ""}
    return (probe, mathlib)


@pytest.fixture
def pin_toolchain(monkeypatch: pytest.MonkeyPatch):
    """钉一档 Mathlib 读数（R9：进 / 断 / 出）。"""
    def _pin(state: str, mathlib: dict | None = None) -> dict:
        got = mathlib if mathlib is not None else _mathlib(state)
        monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
        AP.toolchain_facts_text.cache_clear()
        AP.toolchain_formal_text.cache_clear()
        AP._lean_switch.cache_clear()
        monkeypatch.setattr(AP, "_toolchain_readings",
                            lambda: _fake_readings(got))
        # 断：钉完立刻断言这一档真的生效（不靠"套件基线恰好是这样"）。
        assert AP._lean_switch()[0] is True, "夹具没把 Lean 开关钉在开那一档"
        assert AP.mathlib_tier(AP._toolchain_readings()[1]) == state, (
            f"夹具没把 Mathlib 钉在 {state} 档")
        return got

    yield _pin
    # 出：清掉本组写进缓存的那几份（读数那一格由 monkeypatch 还原，别在这里碰）。
    AP.toolchain_facts_text.cache_clear()
    AP.toolchain_formal_text.cache_clear()
    AP._lean_switch.cache_clear()


# ------------------------------------------------------------------ a / b


def _assert_tier(state: str, reg, pin) -> None:
    """一条判据的两端：文本层（facts / formal）与渲染层（11 个角色 + L 的 #90）。"""
    pin(state)
    line = "- " + AP.mathlib_write_line(_mathlib(state))
    # ---- ① 文本层：两段文案的行里逐字有这一句
    facts_lines = AP.toolchain_facts_text().splitlines()
    formal_lines = AP.toolchain_formal_text().splitlines()
    assert line in facts_lines, (state, "TOOLCHAIN_FACTS 里没有这一行", line, facts_lines)
    assert line in formal_lines, (state, "TOOLCHAIN_FORMAL 里没有这一行", line, formal_lines)
    # ---- ② 渲染层：L 的提示词里恰好两处（facts + #90），其余角色各一处
    l_text = _render("L", reg)
    assert l_text.count(line) == 2, (
        state, "L 的渲染面里这一行不是 facts + #90 两处", l_text.count(line))
    # ---- ③ 三档不许互相折平
    table = dict(AP.MATHLIB_WRITE_BY_TIER)
    assert len({table[t] for t in TIERS}) == len(TIERS), ("四档里有两句一样", table)
    assert "可用" in table["usable"], table["usable"]
    assert "不可用" in table["unusable"], table["unusable"]
    assert "没查成" in table["unknown"], table["unknown"]
    assert "可用" not in table["unknown"], ("unknown 被写成了可用", table["unknown"])
    assert "没查成" in AP.mathlib_write_line(_mathlib("unknown"))
    # ---- ④ 四档逐档过一遍渲染面（只对 unknown 逐角色全量：其余三档钉 L 已够，
    #         因为 TOOLCHAIN_FACTS 是同一份文本、逐角色只可能被整段漏掉）
    if state == "unknown":
        for role in ROLES:
            text = _render(role, reg)
            assert text.count(line) >= 1, (state, role, "渲染面里没有这一行")


def test_a_mathlib_tier_line_is_verbatim_everywhere(registry, pin_toolchain) -> None:
    """a：四档在 TOOLCHAIN_FACTS / 11 个角色渲染面 / TOOLCHAIN_FORMAL（#90）逐字一致。"""
    for state in TIERS:
        _assert_tier(state, registry, pin_toolchain)


def test_b_anti_vacuum_writing_unknown_as_usable_turns_a_red(
        registry, pin_toolchain, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：把 `unknown` 档折成「可用」那句 ⇒ a 必须红（否则 a 没有牙）。"""
    monkeypatch.setitem(AP.MATHLIB_WRITE_BY_TIER, "unknown",
                        AP.MATHLIB_WRITE_BY_TIER["usable"])
    with pytest.raises(AssertionError):
        _assert_tier("unknown", registry, pin_toolchain)


# ------------------------------------------------------------------ c / d / e


def _prepare_statement_scope_fault(st):
    """造一次「V 判 fault + defect_scope=statement」的台账行（真跑，不桩）。"""
    import test_claim_integrity_statement_scope_resubmit_gate as G
    import test_v_reviews_three_times_before_signing as T3

    T3._put(st)
    agent, _review = G._agent(st, [T3.FAULT_REPLY],
                              [G._judge(SEC.V_REPLY_FAULT, scope="statement")])
    first = agent.verify_proof(statement_id=T3.SID, proof_text=T3.PROOF,
                               proof_manuscript=T3.REL, proof_no=1)
    assert first["checked"] is True, first
    rows = T3._rows(st)
    assert len(rows) == 1 and rows[0]["secretary_judge"]["defect_scope"] == "statement", rows
    G._pin_ledger_at(st)
    # 只改证明（命题一字不动）⇒ 重送本该被闸挡。
    G._revise(st)
    return G, first


def _resubmit(st, G, *, scope: str):
    import test_v_reviews_three_times_before_signing as T3

    agent, review = G._agent(st, [T3.CLEAN_REPLY] * 3,
                             [G._judge(SEC.V_REPLY_CLEAN)] * 3)
    got = agent.verify_proof(statement_id=T3.SID, proof_text=G.PROOF_B,
                             proof_manuscript=T3.REL, proof_no=1,
                             defect_scope=scope)
    return got, review


def test_c_numbered_verify_with_proof_scope_is_not_refused(
        tmp_path: pathlib.Path) -> None:
    """c：带号 + `defect_scope="proof"` ⇒ 不被 `statement_scope_fault_unamended` 拒。"""
    import test_v_reviews_three_times_before_signing as T3

    st = T3._ws(tmp_path)
    G, _first = _prepare_statement_scope_fault(st)
    got, review = _resubmit(st, G, scope="proof")
    assert got["reason"] != VD.REFUSED_STATEMENT_SCOPE, got
    gate = dict(got.get("statement_scope_gate") or {})
    assert gate.get("blocked") is False, gate
    assert gate.get("incoming_scope") == "proof", gate
    retraction = dict(gate.get("retraction") or {})
    assert retraction.get("source") == "this_submission", gate
    assert retraction.get("defect_scope") == "proof", gate
    # 真的判了（不是"放行但什么都没发生"）：模型被问、台账增长。
    assert review.asked() >= 1, "放行之后模型应该被问"
    assert len(T3._rows(st)) > 1, "放行之后台账应该增长"


def test_d_numbered_verify_with_statement_scope_is_still_refused(
        tmp_path: pathlib.Path) -> None:
    """d：带号 + `defect_scope="statement"` ⇒ 仍然被拒（`statement` 不是撤回信号）。"""
    import test_v_reviews_three_times_before_signing as T3

    st = T3._ws(tmp_path)
    G, _first = _prepare_statement_scope_fault(st)
    got, review = _resubmit(st, G, scope="statement")
    assert got["checked"] is False, got
    assert got["reason"] == VD.REFUSED_STATEMENT_SCOPE, got["reason"]
    gate = dict(got.get("statement_scope_gate") or {})
    assert gate.get("blocked") is True, gate
    assert gate.get("incoming_scope") == "statement", gate
    assert "不是撤回" in str(got.get("detail") or ""), got.get("detail")
    assert review.asked() == 0, "被拒那一趟不许再问模型（零模型调用）"


def test_e_anti_vacuum_removing_the_retraction_signal_turns_c_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把撤回信号摘掉（`RETRACTING_SCOPES=()`）⇒ c 那种送审又会被拒。"""
    import test_v_reviews_three_times_before_signing as T3

    st = T3._ws(tmp_path)
    G, _first = _prepare_statement_scope_fault(st)
    monkeypatch.setattr(VD, "RETRACTING_SCOPES", ())
    got, review = _resubmit(st, G, scope="proof")
    assert got["reason"] == VD.REFUSED_STATEMENT_SCOPE, (
        "撤回信号摘掉之后仍然放行 ⇒ c 不是由它驱动的", got)
    assert review.asked() == 0, "被拒那一趟不许再问模型"


# ------------------------------------------------------------------ f / g


def _assert_c_hand(reg) -> None:
    """f 的两端：声明面（`specs/c.py`）== 渲染面（`FACULTY_LOCAL`）== 渲染出来的那一行。"""
    declared = dict(specs.builtin_specs()["C"].local_notes)["手"]
    rendered_table = AP.FACULTY_LOCAL[("C", "手")]
    assert rendered_table == declared, (
        "渲染面与声明面不是同一句", rendered_table, declared)
    assert declared, "声明面那一格是空的（夹具/声明被删）"
    text = _render("C", reg)
    assert ("- 手：" + declared) in text, "C 的渲染面里读不到声明面那一句"


def test_f_c_hand_render_matches_the_declared_note(registry) -> None:
    """f：C 的手那一句：渲染面 == 声明面（现算，不许手抄第二份）。"""
    _assert_c_hand(registry)


def test_g_anti_vacuum_old_c_hand_line_turns_f_red(
        registry, monkeypatch: pytest.MonkeyPatch) -> None:
    """g：把渲染面那句改回旧句 ⇒ f 必须红（否则 f 量的不是这两处的相等）。"""
    old = "数据面写是结构禁止的（只读角色）；草稿本 note 照写。"
    monkeypatch.setitem(AP.FACULTY_LOCAL, ("C", "手"), old)
    with pytest.raises(AssertionError):
        _assert_c_hand(registry)
