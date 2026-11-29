# -*- coding: utf-8 -*-
"""判据：空依赖表不是默认合法的收尾 —— 正文点了 `stmt:` 就必须把那一行补上。

## 现场（2026-11-28 真机 `projects/ode-cdc`，只读复算）

`statements` 71 条、`derived_from` 0 条；`dependencies` 7 行全是文献引用
（`source_lit_id` 7、`source_stmt_id` 0）。稿那一侧：`## 依赖` 表是空的
（或者表里只写了两行、正文却点了十几处 `stmt:`），而稿的 `## 证明` 正文里明明写着
`stmt:NNNNNN`。改前「稿里的依赖表是空表 ⇒ 没有要写的行」是无条件放行：空表被读成
「这一份证明没有引用任何在册命题」的合法声明，命题→命题的边一条都不会有。

## 这一份守什么（每条都标端）

| 判据 | 它要证明的事 | 改前红在哪 |
|---|---|---|
| a | 正文有 `stmt:` + 依赖表空 ⇒ 受控拒，拒信点名那个号 + 表空 + 三列补法 | 改前 `ok=True`（静默放行） |
| a2 | 引用多于 5 条时只列前 5 个、总数收口 | 改前没有拒信 |
| b | 正文有 `stmt:` + 依赖表非空 ⇒ 放行（不误伤正路） | —— |
| c | 正文无 `stmt:` + 依赖表空 ⇒ 放行（合法声明） | —— |
| d | 正文读不出来 ⇒ 不许折成「没有引用」（三态） | 改前折成自足 |
| e | 反真空：把闸摘掉 ⇒ a 变绿（a 的红来自这道闸） | —— |
| f | 秘书写口同一个判据（`record_manuscript_dependency_face`） | 改前 `checked=True` |
| g | `own.ingest_manuscript` 真跑：拒在写之前，盘上零依赖行 | 改前整笔 `ok=True` |

不扩大：自足证明（正文一条 `stmt:` 都没有）仍然放行 —— 空表是声明，不是缺陷。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402
import pytest  # noqa: E402

from agentflow import depsection as DS  # noqa: E402
from agentflow import manuscriptform as MF  # noqa: E402
from agentflow import manuscriptintake as MI  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.secretary import Secretary  # noqa: E402
from agentflow.store import Store  # noqa: E402

PROP = "对任意整数 n，n^2 - n 是偶数。"
BODY_CITES = ("1. 由 stmt:000037 的结论直接得到。\n"
              "2. 再由 stmt:000038 同理。\n"
              "3. 结论。")
BODY_SELF = "1. n^2 - n = n(n-1)。\n2. 相邻两整数一奇一偶 ⇒ 乘积是偶数。"
REL = "manuscripts/F/f-proof-000001.md"


# ------------------------------------------------------------------ 夹具

def _manuscript(body: str, *, rows=(), family: str = "F") -> str:
    return MF.render_proof_manuscript(
        family, proposition=PROP, proof_text=body, label="n^2-n 是偶数",
        dependency_rows=list(rows))


def _row() -> dict:
    return {"stmt_id": "000001", "kind": "theorem", "label": "n^2-n 是偶数",
            "statement_full": PROP, "statement_text": PROP, "proof_text": "",
            "status": "active", "origin": "own_result", "bits": {}}


def _plan(text: str, *, definition_supplement: int = 0) -> dict:
    got = MI.extract_cells(text, "f-proof", ["dependencies"])
    return MI.plan_cells(_row(), got, "refuse", family="f-proof",
                         definition_supplement=definition_supplement)


def _dep_cell(plan: dict) -> dict:
    return dict((plan.get("cells") or {}).get("dependencies") or {})


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    conftest.seed_statement_row(st, stmt_id="000001", statement_full=PROP,
                                kind="theorem", label="n^2-n 是偶数")
    return st


def _write(st: Store, text: str) -> str:
    path = pathlib.Path(st.root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return REL


# ============================================================ a 正控：受控拒
def test_a_a_cited_statement_with_an_empty_table_is_refused() -> None:
    """a：正文点了 `stmt:000037` / `000038` 而表 0 行 ⇒ 受控拒，拒信点名这几个号。

    改前红：计划给 `ok=True`（`unchanged`，理由是「空表 ⇒ 没有要写的行」）。
    """
    plan = _plan(_manuscript(BODY_CITES))
    cell = _dep_cell(plan)
    assert plan.get("ok") is False, plan
    assert cell.get("outcome") == "refused", cell
    assert cell.get("code") == DS.REFUSED_TABLE_DISAGREES, cell
    why = str(cell.get("reason") or "")
    # ① 点名正文引用了哪几个号
    assert "stmt:000037" in why and "stmt:000038" in why, why
    # ② 说清依赖表是空的（0 行）
    assert "依赖表是空的（0 行）" in why, why
    # ③ 要求每一行按三列补上再交
    assert "引用原话 / 命题号 / 用在哪一步" in why, why
    assert "补上再交" in why, why
    # 空表只有在正文一条 `stmt:` 都没点时才是合法声明
    assert "空表只有在正文一条 `stmt:` 都没点时才是合法声明" in why, why


def test_a2_more_than_five_refs_list_only_the_first_five() -> None:
    """a2：引用多于 5 条 ⇒ 拒信只列前 5 个，其余用总数收口（不把 16 条全铺开）。"""
    body = "\n".join(f"{i + 1}. 由 stmt:00003{i} 得证。" for i in range(7))
    plan = _plan(_manuscript(body))
    why = str(_dep_cell(plan).get("reason") or "")
    for code in ("000030", "000031", "000032", "000033", "000034"):
        assert f"stmt:{code}" in why, why
    assert "stmt:000035" not in why, why
    assert "等 7 条" in why, why


# ============================================================ b 正控：不误伤
def test_b_a_cited_statement_with_a_nonempty_table_passes() -> None:
    """b：正文有引用、依赖表也写了那一行 ⇒ 放行（别把对的也拒了）。"""
    rows = [{"quote": "由 stmt:000037 的结论", "stmt_id": "000037", "step": "第 1 步"},
            {"quote": "由 stmt:000038 同理", "stmt_id": "000038", "step": "第 2 步"}]
    plan = _plan(_manuscript(BODY_CITES, rows=rows))
    cell = _dep_cell(plan)
    assert plan.get("ok") is True, plan
    assert cell.get("outcome") == "filled", cell
    assert cell.get("code") == "", cell


# ============================================================ c 正控：合法声明
def test_c_a_self_sufficient_empty_table_passes() -> None:
    """c：正文一条 `stmt:` 都没点、表空 ⇒ 自足，放行（空表是声明）。"""
    plan = _plan(_manuscript(BODY_SELF))
    cell = _dep_cell(plan)
    assert plan.get("ok") is True, plan
    assert cell.get("outcome") in ("unchanged", "filled"), cell
    assert cell.get("code") == "", cell
    assert "合法声明" in str(cell.get("reason") or ""), cell


# ============================================================ d 三态
def test_d_a_missing_proof_section_is_not_read_as_no_citations() -> None:
    """d：正文读不出来（稿里没有 `## 证明` 那一节）⇒ 不许折成「没有引用」。

    `## 依赖` 在、表 0 行，而 `## 证明` 缺节：改前 `refs=[]` ⇒ 被读成自足并放行。
    三态纪律：没读到 ≠ 空表声明 ⇒ 受控拒（`dependency_empty_table_body_unreadable`）。
    """
    text = ("## 命题\n\n" + PROP + "\n\n## 依赖\n\n"
            "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
            "|---|---|---|\n")
    got = MI.extract_cells(text, "f-proof", ["dependencies"])
    reading = got["dependencies"]
    assert reading.get("outcome") == MI.EXTRACT_PRESENT, reading
    assert reading.get("proof_state") == MI.EXTRACT_ABSENT, reading
    plan = MI.plan_cells(_row(), got, "refuse", family="f-proof")
    cell = _dep_cell(plan)
    assert plan.get("ok") is False, plan
    assert cell.get("code") == DS.REFUSED_EMPTY_TABLE_UNREADABLE, cell
    why = str(cell.get("reason") or "")
    assert "读不出来" in why, why
    assert "没有引用" in why, why
    # 判据本体也把这一档分在 `body_unreadable`，不是 `no_cites`
    gate = DS.empty_table_problem(proof_text=text, dependency_rows=[])
    assert gate.get("state") == "body_unreadable", gate
    assert gate.get("state") != "no_cites", gate
    assert gate.get("checked") is False, gate


# ============================================================ e 反真空
def test_e_without_the_gate_a_turns_green(monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把这道闸摘掉 ⇒ a 必须退化成「静默放行」。

    这证明 a 的红来自 `depsection.empty_table_reading`，而不是某句碰巧出现的文案。
    """
    def _no_gate(*, refs=(), dependency_rows=(), proof_state=""):
        ids = list(refs or ())
        return {"checked": True, "ok": True, "state": "no_cites", "refused": "",
                "reason": "打桩：闸摘掉了", "refs": ids, "shown": [],
                "total": len(ids)}

    monkeypatch.setattr(DS, "empty_table_reading", _no_gate)
    plan = _plan(_manuscript(BODY_CITES))
    assert plan.get("ok") is True, (
        f"摘掉闸之后 a 居然仍然被拒 ⇒ a 的红不是这道闸给的：{plan}")


# ============================================================ f 秘书写口
def test_f_the_secretary_write_point_refuses_the_same_shape(
        tmp_path: pathlib.Path) -> None:
    """f：秘书「收方读稿登记」那一格走同一个判据（不靠计划层挡）。"""
    st = _store(tmp_path)
    sec = Secretary("B", root=st.root, store=st)
    out = dict(sec.record_manuscript_dependency_face(
        "000001", [], note="判据：空表", proof_text="## 证明\n\n" + BODY_CITES + "\n"))
    assert out.get("checked") is False, out
    assert out.get("refused") == DS.REFUSED_TABLE_DISAGREES, out
    why = str(out.get("reason") or "")
    assert "stmt:000037" in why and "stmt:000038" in why, why
    assert "依赖表是空的（0 行）" in why, why
    assert "引用原话 / 命题号 / 用在哪一步" in why, why
    # 一个字节都没写
    assert st.rows("dependencies") == [], st.rows("dependencies")


def test_g_the_secretary_write_point_still_passes_a_self_sufficient_empty_table(
        tmp_path: pathlib.Path) -> None:
    """g：秘书写口的另一半 —— 正文无引用、表空 ⇒ 照旧放行（不误伤自足证明）。"""
    st = _store(tmp_path)
    sec = Secretary("B", root=st.root, store=st)
    out = dict(sec.record_manuscript_dependency_face(
        "000001", [], note="判据：自足", proof_text="## 证明\n\n" + BODY_SELF + "\n"))
    assert out.get("checked") is True, out
    assert out.get("refused") == "", out
    assert st.rows("dependencies") == [], st.rows("dependencies")


def test_h_the_secretary_write_point_does_not_fold_unreadable_into_no_cites(
        tmp_path: pathlib.Path) -> None:
    """h：正文读不出来（没交正文）⇒ `checked=False` + 专门受控码，不是「没有引用」。"""
    st = _store(tmp_path)
    sec = Secretary("B", root=st.root, store=st)
    out = dict(sec.record_manuscript_dependency_face(
        "000001", [], note="判据：正文读不出来", proof_text=""))
    assert out.get("checked") is False, out
    assert out.get("refused") == DS.REFUSED_EMPTY_TABLE_UNREADABLE, out
    assert "读不出来" in str(out.get("reason") or ""), out
    assert st.rows("dependencies") == [], st.rows("dependencies")


# ============================================================ i 真跑入口
def test_i_ingest_manuscript_refuses_before_writing(tmp_path: pathlib.Path) -> None:
    """i：`own.ingest_manuscript` 真跑 —— 拒在写之前，盘上零依赖行、零半笔。

    这一格走的是真接线（`_ingest_plan` → `_plan_dependencies`），不是直接调纯函数：
    改前 apply 会给 `ok=True`（`dependencies` 格 `unchanged`，一条边都不写）。
    """
    st = _store(tmp_path)
    b = conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))
    rel = _write(st, _manuscript(BODY_CITES))
    got = dict(b.ingest_manuscript(
        manuscript=rel, target_stmt_id="000001", cells=["dependencies"],
        mode="apply", reason="判据：空表那道闸"))
    assert got.get("ok") is False, got
    assert got.get("refused") == DS.REFUSED_TABLE_DISAGREES, got
    cell = dict((got.get("cells") or {}).get("dependencies") or {})
    assert cell.get("outcome") == "refused", cell
    assert "stmt:000037" in str(cell.get("reason") or ""), cell
    assert st.rows("dependencies") == [], st.rows("dependencies")
