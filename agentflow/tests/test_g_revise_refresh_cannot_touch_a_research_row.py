# -*- coding: utf-8 -*-
"""G-REVISE-CLOSE 判据：`kind=research` 那一行，G 的两个改稿入口都不许碰。

## 缺口（TEACH-PATCH-RESEARCH 实测，读数见 `temp/grevise/`）

`documents(kind=research)` 那一行的「建」只有一个入口
（`doc_tools.record_research_report`，写侧 `agent_d.write_report`），但「改」这一侧
从来没问过 `kind`：`revise` 按 `doc_id` 取行（`agent_g/revise.py` 的
`tx.find("documents", doc_id=…)`）就直接 `tx.upsert` + 按 `markdown_path` 重渲染；
`refresh_markdown` 也按 `doc_id` 取行（`agent_g/refresh_markdown.py` 的
`store.rows("documents")` 过滤）就直接 `render_markdown` + `write_text`。

改前实测（同一份 195 字节的 D 正文）：

```text
G.revise("000000")          ⇒ ok、status=revised、revision 1→2、正文 195 → 2965 字节、
                              「## 携带单」消失、行上的 kind 仍是 research
G.refresh_markdown("000000")⇒ ok、同样的 2965 字节
S-07 (report_landing_reading)⇒ landed=1 / landed_rows=1（照样算"D 交回的一份报告"）
```

于是读侧的判别键（`kind == schema.RESEARCH_DOC_KIND`，S-07 只数它、不看路径）
被改写而读数看不出来：行还是 research，正文已经是 G 的台账稿。

## 判据（a/b/c 三格 + 读数格）

| 判据 | 造什么 | 期望 |
|---|---|---|
| a1 | `G.revise(research_doc_id, new_claims=…)` | 受控拒 `research_row_not_g_writable`；行与盘上一个字节不动；拒信点名出处与出路 |
| a2 | `G.refresh_markdown(research_doc_id)` | 同上（第二个入口不是漏网的那一半） |
| b | `G.revise` / `G.refresh_markdown` 打在 note / survey / paper 行上 | 照旧成功（不许一刀切封死改稿） |
| c | 把 `revise_gates.ensure_not_research_row` 打桩成恒放行 | a 必红：正文真的被换成台账稿、`kind` 仍 research ⇒ 反真空 |

判据只落临时工作区，不碰 `projects/**`；D 的那一行由真的写口
（`doc_tools.record_research_report`）造，不手搓行 —— 否则这一组判的是"我编的行"。
"""
from __future__ import annotations

import pytest

from agentflow import schema as S
from agentflow.agent_g import AgentG
from agentflow.agent_g import revise_gates as RG
from agentflow.agent_g._support import DocumentError
from agentflow.store import Store
from agentflow.tools import doc_tools as DT

from conftest import add_literature, seed_writing_material, write_paper

#: 拒因码（真身是模块常量；这里再写一次是为了让"码被改名"当场红）。
CODE = "research_row_not_g_writable"

#: D 的正文里这两节 `render_markdown` 渲染不出来（`record_research_report` docstring
#: 第 2 条逐字：它带携带单与审计节）。a 格判的就是"这两节还在不在"。
CARRIED = "## 携带单"
AUDIT = "## 审计节"

#: D 的一份研究稿：195 字节量级的短正文，两节齐全。
D_BODY = (
    "# D 的研究报告\n\n"
    "## 携带单\n\n"
    "| 命题 | 路径 | sha |\n|---|---|---|\n"
    "| 000000 | `manuscripts/F/f-proof-000000.md` | abc |\n\n"
    "## 审计节\n\n"
    "这一趟一条签都没有，所以没有结论。\n"
)

#: 改稿用的新断言（引用 `lit:0000`：`revise` 的引用存在性闸要它真的在册）。
NEW_CLAIM = {
    "text": "G 想改写的一句话。",
    "citations": ["lit:0000"],
    "evidence_kind": "heuristic",
    "section": "1",
}


# ---------------------------------------------------------------- 夹具


def _ws(tmp_path) -> tuple[Store, AgentG]:
    """一个真工作区：文献一篇 + 成文门的料 + G。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    add_literature(st, "0000", title="夹具文献", processed=True)
    write_paper(st)
    seed_writing_material(st)
    return st, AgentG(st)


def _research_row(st: Store) -> tuple[str, str]:
    """用真的写口落一行 `kind=research`（D 的正文带携带单 + 审计节）。"""
    row = DT.record_research_report(
        st, rel="manuscripts/D/RESEARCH.md", text=D_BODY,
        title="初步研究报告", actor="agent-D",
        # 零断言的研究稿必须写清"为什么没有断言"（`schema.Document.validate` 的唯一例外）。
        open_problems=["这一趟一条签都没有，所以没有结论"])
    return str(row["doc_id"]), str(row["markdown_path"])


def _row(st: Store, doc_id: str) -> dict:
    return next(dict(r) for r in st.rows("documents") if str(r.get("doc_id")) == str(doc_id))


def _d_body_text(st: Store) -> str:
    """盘上那份 D 正文的全文（判"一个字节没动"用）。"""
    return (st.root / "manuscripts" / "D" / "RESEARCH.md").read_text(encoding="utf-8")


def _s07(st: Store) -> dict:
    """S-07 的读数（读侧判别键就是它数的 `kind`）。"""
    from agentflow.agent_d._support import report_landing_reading

    got = report_landing_reading(st)
    return {k: got[k] for k in ("checked", "landed", "landed_rows", "kind_writable")}


# ================================================================ a) 两个入口都拒


def test_a1_revise_of_a_research_row_is_refused_and_the_body_is_untouched(
        tmp_path) -> None:
    """a1：`G.revise` 打 `kind=research` 行 ⇒ 受控拒；行、正文、S-07 读数全不动。"""
    st, g = _ws(tmp_path)
    doc_id, rel = _research_row(st)

    with pytest.raises(DocumentError) as caught:
        g.revise(doc_id, new_claims=[dict(NEW_CLAIM)], note="probe")
    msg = str(caught.value)

    # ① 受控拒：码在前
    assert msg.startswith(CODE), msg
    # ② 拒信点名这一行是什么（不静默：模型看得到自己撞到了哪一份稿）
    assert doc_id in msg, msg
    assert str(S.RESEARCH_DOC_KIND) in msg, msg
    assert rel in msg, msg
    assert "revision=1" in msg, msg
    # ③ 出路只有一个：让 D 重写它（写口点到函数名）
    assert "D.write_report" in msg, msg
    assert "doc_tools.record_research_report" in msg, msg
    # ④ 行一个字节不动（`tx` 里抛 ⇒ 没有 upsert）
    row = _row(st, doc_id)
    assert row["kind"] == S.RESEARCH_DOC_KIND, row
    assert int(row["revision"]) == 1, row
    assert row["status"] == "draft", row
    assert list(row["claims"] or []) == [], row
    # ⑤ 盘上那份 D 正文原样（连字节都比）
    assert _d_body_text(st) == D_BODY
    assert CARRIED in _d_body_text(st) and AUDIT in _d_body_text(st)
    # ⑥ 读侧读数照旧：这一行仍是"D 交回的一份报告"
    assert _s07(st)["landed_rows"] == 1, _s07(st)


def test_a2_refresh_markdown_of_a_research_row_is_refused_too(tmp_path) -> None:
    """a2：第二个入口（`refresh_markdown`，只重渲染文件）不许是漏网的那一半。"""
    st, g = _ws(tmp_path)
    doc_id, rel = _research_row(st)

    with pytest.raises(DocumentError) as caught:
        g.refresh_markdown(doc_id)
    msg = str(caught.value)

    assert msg.startswith(CODE), msg
    assert "refresh_markdown" in msg, msg          # 拒信说的是哪个入口
    assert rel in msg and "D.write_report" in msg, msg
    assert _d_body_text(st) == D_BODY
    assert CARRIED in _d_body_text(st) and AUDIT in _d_body_text(st)


def test_a3_the_refusal_code_is_the_module_constant() -> None:
    """读数：上面那个字面量与 `revise_gates` 的常量不许漂（码的身份只有一处）。"""
    assert RG.RESEARCH_ROW_NOT_G_WRITABLE == CODE, RG.RESEARCH_ROW_NOT_G_WRITABLE
    # 出路那半句必须点名 D 的写口（模型照着它派活，不靠猜）
    assert "D.write_report" in RG.RESEARCH_ROW_OWNER_ROAD, RG.RESEARCH_ROW_OWNER_ROAD


def test_a4_the_judge_is_a_no_op_for_every_other_kind() -> None:
    """单位判据：守卫只认 `kind=research`（别的 kind 直接返回，不抛）。"""
    for kind in ("note", "survey", "paper"):
        RG.ensure_not_research_row(doc_id="000000", doc={"kind": kind}, action="revise")
    # 缺 kind（老行）也不许被误判成 research
    RG.ensure_not_research_row(doc_id="000000", doc={}, action="revise")
    with pytest.raises(DocumentError):
        RG.ensure_not_research_row(
            doc_id="000000", doc={"kind": S.RESEARCH_DOC_KIND}, action="revise")


# ================================================================ b) 正控：别的 kind 照旧


@pytest.mark.parametrize("kind", ["note", "survey", "paper"])
def test_b_revise_and_refresh_still_work_on_g_own_kinds(tmp_path, kind: str) -> None:
    """b：note / survey / paper 行上，两个入口照旧通（不许扩成"G 什么稿都改不了"）。"""
    st, g = _ws(tmp_path)
    built = g.build_document(
        kind, f"G 的 {kind} 稿",
        claims=[{**dict(NEW_CLAIM), "text": f"{kind} 的原话。"}])
    doc_id = str(built["doc_id"])
    body = st.root / str(built["markdown_path"])
    assert doc_id and body.is_file(), built

    # 同号交回（`claim-1` 是 `normalize_claims` 给的号）：替换而不是追加。
    revised = g.revise(doc_id, new_claims=[{**dict(NEW_CLAIM), "claim_id": "claim-1"}],
                       note="正控")
    assert revised["replaced_claim_ids"] == ["claim-1"], revised
    assert revised["appended_claim_ids"] == [], revised
    row = _row(st, doc_id)
    assert row["kind"] == kind, row                     # kind 没被改
    assert row["status"] == "revised", row

    rendered = g.refresh_markdown(doc_id)
    assert rendered and body.is_file(), rendered


# ================================================================ c) 反真空


def test_c_disabling_the_guard_turns_a1_red(tmp_path, monkeypatch) -> None:
    """c：把守卫打桩成恒放行 ⇒ 同一笔真的把 D 的正文换成台账稿（a1 的拒就是它给的）。

    这一条同时是缺口本身的复现：改前就是这个形态 —— 正文被换掉、`kind` 一个字
    不变、S-07 照样把它数成"D 交回的一份报告"。
    """
    st, g = _ws(tmp_path)
    doc_id, _rel = _research_row(st)
    monkeypatch.setattr(RG, "ensure_not_research_row", lambda **_kw: None)

    out = g.revise(doc_id, new_claims=[dict(NEW_CLAIM)], note="反真空")
    assert out["status"] == "revised", out

    swapped = _d_body_text(st)
    assert swapped != D_BODY, "闸关掉了却仍没换正文 ⇒ a1 的拒不是这道闸给的"
    assert CARRIED not in swapped, swapped
    assert AUDIT not in swapped, swapped
    row = _row(st, doc_id)
    assert row["kind"] == S.RESEARCH_DOC_KIND, row       # 判别键没变……
    assert int(row["revision"]) == 2, row
    assert _s07(st)["landed_rows"] == 1, _s07(st)        # ……读侧照样数它

    # 第二个入口同样：闸摘掉之后它也会换掉正文。
    doc_id2, _rel2 = _research_row(st)
    monkey = (st.root / "manuscripts" / "D" / "RESEARCH.md")
    before = monkey.read_text(encoding="utf-8")
    g.refresh_markdown(doc_id2)
    assert monkey.read_text(encoding="utf-8") != before
