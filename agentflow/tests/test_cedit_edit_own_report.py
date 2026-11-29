# -*- coding: utf-8 -*-
"""判据：C 改自己交过的那一份报告的入口（`analysis.edit_report`）—— a–f 六条。

业主口径（2026-11-27，逐字）：「口径A错误，口径B不准确。C 需要对自己的分析报告负责，
需要核实证明链走通且逻辑自然，如遇不合理的地方需要 edit 这个报告。」

## 这一笔之前缺的是什么（不是"模型不守纪律"）

C 的工具面 35 件里写口只有 `analysis.register_report`（一次性登记），
`schema.AnalysisReport` 九个字段里没有修订位 ⇒「我发现自己的报告写错了」在工具面上
没有出口：它只能写进回复，而回复不进台账 —— 报告照旧错着躺在 `analysis_reports`
里等 D 去读。所以这一笔加的是「通道」，不是"再教一遍纪律"。

## 六条判据（每条只钉一件事，全部是结构性边界，不是"写得好不好"）

| 条 | 钉什么 | 反真空 |
|---|---|---|
| a | 正控：改自己刚交的那份 ⇒ 成功、留痕一条、读回看得到改后与改前（`rebuild()` 之后仍读得回） | —— |
| b | 负控：改别人的报告 / 别的表 ⇒ 受控拒，一个字节都不写 | d |
| c | 负控：不带理由 ⇒ 受控拒 | —— |
| d | 反真空：把"只许改自己的"那条判据打桩成恒真 ⇒ b 必红（而 a 仍绿） | 本行即反真空 |
| e | 反真空：把留痕摘掉 ⇒ 读回看不到改前 ⇒ 必红 | 本行即反真空 |
| f | 三态：报告读不到（正文文件不在）⇒ 受控拒，不许折成"改好了" | —— |

"逐节点读正文 / 判逻辑通顺 / 四条敲定理由 / 建议补充项"不在本文件里：那些是提示词
激励（`specs/c.py` 的 policy 与 `agent_skills.py` 的 C 手册），按业主 2026-11-27 口径
不配判据。本文件只钉「谁能改、凭什么改、改过之后读得回什么」。
"""
from __future__ import annotations

import pathlib

from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools import analysis_tools as AT
from agentflow.tools import build_registry

from conftest import TS

#: 夹具里"别人的报告"的号（不走 `register_report` —— 那一件的 actor 是装配期的 C）。
FOREIGN_ID = "000900"


def _store(tmp_path: pathlib.Path) -> Store:
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()
    return st


def _registry(store: Store):
    return build_registry(store=store, workspace_root=str(store.root)).registry


def _register(reg, *, summary: str = "旧结论", markdown: str = "# 旧正文\n\n- A → B\n") -> str:
    """C 交一份报告（正控的起点）。返回它的号。"""
    res = reg.call("analysis.register_report", role="C", kind="paths",
                   summary=summary, markdown=markdown, request="判据夹具",
                   payload={"chain": "A → B"})
    assert res.ok, res.error
    return str(res.data["report_id"])


def _seed_foreign_report(store: Store, report_id: str = FOREIGN_ID,
                         owner: str = "agent-D") -> str:
    """铺一份别人的报告（`created_by` 不是 C）。返回它的 `markdown_path`。"""
    (store.root / "work" / "C").mkdir(parents=True, exist_ok=True)
    rel = f"work/C/{report_id}-paths.md"
    (store.root / rel).write_text("# 别人的正文\n\n- 不该被 C 改到\n", encoding="utf-8")
    row = S.AnalysisReport(report_id=report_id, kind="paths", summary="别人的结论",
                           payload={"owner": owner}, markdown_path=rel,
                           created_at=TS, created_by=owner)
    row.validate()
    with store.tx("analysis_reports", actor=owner, note="fixture:foreign-report") as tx:
        tx.upsert("analysis_reports", row.to_dict(), note="fixture")
    return rel


def _row(store: Store, report_id: str) -> dict:
    for row in store.rows("analysis_reports"):
        if str(row.get("report_id")) == report_id:
            return row
    raise AssertionError(f"analysis_reports 里没有 {report_id}")


# ============================================================ a 正控


def test_a_c_edits_its_own_report_and_the_change_is_readable_back(
        tmp_path: pathlib.Path) -> None:
    """a 正控：改自己刚交的那份 ⇒ 成功、留痕一条、读回看得到改后与改前。

    「读回」走两条独立的路：① 行上那一格（键名取 `analysis_tools.AMENDMENTS_KEY`，谁 / 何时 / 为什么 /
    改前 / 改后）；② 两份正文文件都还在盘上（改前那一份没被覆盖）。
    然后 `rebuild()` 一次，再读一遍 —— 留痕必须在事件日志里，不是只在内存里。
    """
    store = _store(tmp_path)
    reg = _registry(store)
    rid = _register(reg)
    before_body = (store.root / _row(store, rid)["markdown_path"]).read_text(encoding="utf-8")

    res = reg.call("analysis.edit_report", role="C", report_id=rid,
                   reason="payload.chain 与 ledger.expand 读到的不一致：B 不是 A 的直接后继",
                   summary="改后结论", markdown="# 改后正文\n\n- A → C → B\n",
                   payload={"chain": "A → C → B"})
    assert res.ok, res.error
    data = res.data
    # 三态位：真的写了才 edited=True
    assert data["checked"] is True and data["edited"] is True, data
    assert data["changed"] == ["markdown", "payload", "summary"], data["changed"]
    assert data["report_id"] == rid
    assert data["revision"] == 1 and data["amendments"] == 1, data

    row = _row(store, rid)
    assert row["summary"] == "改后结论"
    assert row["payload"] == {"chain": "A → C → B"}
    trail = row["_report_amendments"]
    assert len(trail) == 1, trail
    one = trail[0]
    assert one["by"] and one["at"] and one["reason"], one
    assert "B 不是 A 的直接后继" in one["reason"]
    # 改前 / 改后都读得到
    assert one["changes"]["summary"] == {"from": "旧结论", "to": "改后结论"}
    assert one["changes"]["markdown"]["from"] == before_body
    assert one["changes"]["markdown"]["to"] == "# 改后正文\n\n- A → C → B\n"
    assert one["changes"]["payload"] == {"from": {"chain": "A → B"},
                                         "to": {"chain": "A → C → B"}}
    # 旧正文文件仍在盘上（追加式：不是覆盖掉原样）
    old_rel = one["markdown_path_before"]
    assert (store.root / old_rel).read_text(encoding="utf-8") == before_body
    # 新正文在 `markdown_path` 指的那一份上
    new_rel = row["markdown_path"]
    assert new_rel != old_rel
    assert (store.root / new_rel).read_text(encoding="utf-8") == "# 改后正文\n\n- A → C → B\n"

    # ---- rebuild 之后仍读得回来（留痕在事件日志里）
    store.rebuild()
    again = _row(store, rid)
    assert again["summary"] == "改后结论"
    assert len(again["_report_amendments"]) == 1
    assert again["_report_amendments"][0]["changes"]["markdown"]["from"] == before_body
    assert again["_report_amendments"][0]["changes"]["summary"] == {
        "from": "旧结论", "to": "改后结论"}


# ============================================================ b 负控


def test_b_editing_someone_elses_report_or_another_table_is_refused(
        tmp_path: pathlib.Path) -> None:
    """b 负控：改别人的报告 ⇒ 受控拒；带 `table=` 去改别的表 ⇒ 受控拒（一个字节都不写）。"""
    store = _store(tmp_path)
    reg = _registry(store)
    rel = _seed_foreign_report(store)
    body_before = (store.root / rel).read_text(encoding="utf-8")
    counts_before = {t: len(store.rows(t)) for t in S.TABLES}

    res = reg.call("analysis.edit_report", role="C", report_id=FOREIGN_ID,
                   reason="我想改它", summary="改成我的结论")
    assert res.ok is False, res.data
    assert res.meta.get("refused") == "not_report_owner", res.meta
    assert "只许改自己交的报告" in str(res.error), res.error
    row = _row(store, FOREIGN_ID)
    assert row["summary"] == "别人的结论"
    assert not row.get("_report_amendments")
    assert (store.root / rel).read_text(encoding="utf-8") == body_before
    assert {t: len(store.rows(t)) for t in S.TABLES} == counts_before

    # 别的表：参数面里根本没有 `table` 这一格 ⇒ 受控拒（不是"静默忽略")
    rid = _register(reg)
    res2 = reg.call("analysis.edit_report", role="C", report_id=rid,
                    reason="顺手改一条命题", summary="x", table="statements")
    assert res2.ok is False, res2.data
    assert "table" in str(res2.error), res2.error
    assert _row(store, rid)["summary"] == "旧结论"
    # 直接调 handler 也一样（工具层 schema 之外的那一条路）
    out = AT.edit_report(store, actor="agent-C", report_id=FOREIGN_ID,
                         reason="绕一层", summary="改成我的结论")
    assert out["checked"] is False and out["refused"] == "not_report_owner", out


# ============================================================ c 负控


def test_c_an_edit_without_a_reason_is_refused(tmp_path: pathlib.Path) -> None:
    """c 负控：不带理由 ⇒ 受控拒（"空理由不是一种理由"）。"""
    store = _store(tmp_path)
    reg = _registry(store)
    rid = _register(reg)

    # ① 工具层：`reason` 是必填参数
    res = reg.call("analysis.edit_report", role="C", report_id=rid, summary="改后")
    assert res.ok is False, res.data
    assert "reason" in str(res.error), res.error
    # ② handler 层：空白理由同样拒（逐字判据，不是"有没有这个键"）
    for blank in ("", "   ", "\n\t "):
        out = AT.edit_report(store, actor="agent-C", report_id=rid, reason=blank,
                             summary="改后")
        assert out["checked"] is False and out["refused"] == "missing_reason", (blank, out)
    assert _row(store, rid)["summary"] == "旧结论"
    assert not _row(store, rid).get("_report_amendments")


# ============================================================ d 反真空


def test_d_removing_the_owner_check_makes_b_red(tmp_path: pathlib.Path,
                                                monkeypatch) -> None:
    """d 反真空：把"只许改自己"那条判据打桩成恒真 ⇒ b 必红，而 a 仍绿。

    这是"b 抓得住越权"的唯一证据：同一条读法喂一个去掉判据的实现，它必须放行。
    """
    store = _store(tmp_path)
    reg = _registry(store)
    _seed_foreign_report(store)
    rid = _register(reg)

    # 打桩：身份归一恒等 ⇒ 任何人都"是自己的报告"
    monkeypatch.setattr(AT, "_owner_key", lambda name: "", raising=True)
    res = reg.call("analysis.edit_report", role="C", report_id=FOREIGN_ID,
                   reason="判据探针：去掉所有权判据", summary="被改掉了")
    assert res.ok is True, "反真空失效：去掉所有权判据之后 b 仍然拒 ⇒ b 抓的不是那一条"
    assert res.data["edited"] is True, res.data
    assert _row(store, FOREIGN_ID)["summary"] == "被改掉了"
    # a 仍绿：自己的报告照旧能改
    okay = reg.call("analysis.edit_report", role="C", report_id=rid,
                    reason="判据探针：自己的报告", summary="改后结论")
    assert okay.ok is True and okay.data["edited"] is True, okay.data


# ============================================================ e 反真空


def test_e_dropping_the_trace_makes_the_read_back_red(tmp_path: pathlib.Path,
                                                      monkeypatch) -> None:
    """e 反真空：把留痕摘掉（`MAX_AMENDMENTS = 0`）⇒ 读回看不到"改前" ⇒ 必红。

    它证明 a 里"读回看得到改前"那一句不是摆设：没有那一格，同一份读法立刻红。
    """
    store = _store(tmp_path)
    reg = _registry(store)
    rid = _register(reg)
    monkeypatch.setattr(AT, "MAX_AMENDMENTS", 0, raising=True)
    res = reg.call("analysis.edit_report", role="C", report_id=rid,
                   reason="判据探针：摘掉留痕", summary="改后结论")
    assert res.ok is True, res.error
    row = _row(store, rid)
    trail = row.get("_report_amendments") or []
    assert trail == [], f"反真空失效：留痕被摘掉了，读回却还看得到改前：{trail}"
    # 读数说真：丢了几条要看得见（不静默）
    assert int(row.get("_report_amendments_dropped") or 0) >= 1, row


# ============================================================ f 三态


def test_f_an_unreadable_report_is_refused_not_reported_as_edited(
        tmp_path: pathlib.Path) -> None:
    """f 三态：报告读不到（正文文件不在）⇒ 受控拒，不许折成"改好了"；行一个字节没动。

    两张形态分开：① 主键不在表里（`not_found`）；② 行在、正文文件不在（`body_unreadable`）。
    两者都必须 `ok=False`（模型看到的是拒绝，不是一次成功的工具回执）。
    """
    store = _store(tmp_path)
    reg = _registry(store)
    rid = _register(reg)

    # ① 主键不在表里
    missing = reg.call("analysis.edit_report", role="C", report_id="000777",
                       reason="判据探针：不存在的号", summary="改成我的结论")
    assert missing.ok is False, missing.data
    assert missing.meta.get("refused") == "not_found", missing.meta

    # ② 行在、正文文件被拿掉（读不到"改前是什么"）
    rel = _row(store, rid)["markdown_path"]
    (store.root / rel).unlink()
    gone = reg.call("analysis.edit_report", role="C", report_id=rid,
                    reason="判据探针：正文读不到", summary="改成我的结论")
    assert gone.ok is False, gone.data
    assert gone.meta.get("refused") == "body_unreadable", gone.meta
    assert "读不出来" in str(gone.error) or "读不到" in str(gone.error), gone.error
    row = _row(store, rid)
    assert row["summary"] == "旧结论", "受控拒之后那一行不许变（整笔不写）"
    assert not row.get("_report_amendments")
