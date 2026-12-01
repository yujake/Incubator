# -*- coding: utf-8 -*-
"""审稿场景的内容级验收（`draft/37` §17.3 的 ①②③④⑤）+ 一条最重要的反真空。

## 这一组守什么

§17.3 把验收写成两半：该验的五条内容级判据，以及逐字禁止拿来当"通过"的五种读数
（`sha 变了` / `页数对得上` / `锚 consistent` 单项 / `任务数增加` / `台账行数增加`）。
判据文件里最容易漏的是第二半 —— 那些信号跑一次就变，很容易拿到，
于是"验收"会不知不觉退化成"看它们变了没有"。

所以这里最要紧的一条是 `test_pretty_auxiliary_signals_cannot_fake_a_pass`：
把五种辅助读数全部造得漂亮（正文改过、PDF 页数对得上、锚 `consistent`、任务行与台账行都增加），
而内容级判据不合格 ⇒ `passed` 必须仍为假。
"""
from __future__ import annotations

import ast
import json
import pathlib
import re

from conftest import TS, sync_counters
import paperfixture as FX
from _credential_fixture import issue_credential
from agentflow import reviewaccept as RX
from agentflow import schema as S
from agentflow import userio as U
from agentflow.store import Store


# ============================================================ 夹具

def _stmt(store: Store, sid: str, **kw) -> dict:
    base = dict(stmt_id=sid, origin="external_lit", kind="theorem", label=f"Theorem {sid}",
                statement_text="短版", statement_full="若假设 A 成立，则结论 B 成立",
                proof_text="Proof. 逐字摘录……", source_lit_id="0000",
                page_range=S.PageRange(start=7, end=8, label="pp. 7-8"),
                quote_verified=True, quote_span="p1:norm[4:40]",
                quote_reason="逐字比对通过", evidence_kind="cross_check",
                status="active", created_at=TS)
    base.update(kw)
    row = S.Statement(**base)
    row.validate()
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", row.to_dict())
    sync_counters(store)
    return row.to_dict()


#: M 声明的体例（R9 之后体例归 M，门不自带任何节名清单）。
#:
#: 这份清单是测试里的 M 声明的：写进 `out/report/REPORT-STYLE.json`，
#: 由 `closing._check_report_shape` 逐节核它有没有兑现。它与 `closing` 不再有任何关系
#: —— 这正是 R9 要的：门不许自带一份"报告该有哪几节"（那是 review 线的排版规格）。
STYLE_SECTIONS: tuple[str, ...] = (
    "一、任务与范围", "二、逐条读数", "三、定理与引理清单", "四、形式化覆盖",
    "五、引文核验", "六、体例与表述", "七、我们做的补救", "八、未决问题", "九、诚实边界",
)


def _report(root: pathlib.Path, *, empty_section: str = "") -> pathlib.Path:
    """M 声明体例 + 照它写一份九节报告（`empty_section` 指定哪一节写成空标题）。

    报告的形状只由 M 的声明决定：这里同时落下 `REPORT-STYLE.json`
    （声明）与报告本体（兑现），门核的是两者是否一致。
    """
    p = root / "out" / "report" / "REPORT.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 审核报告", ""]
    for i, name in enumerate(STYLE_SECTIONS, 1):
        num = name.split("、", 1)[0]
        lines.append(f"## {num}、{name.split('、', 1)[1]}")
        if num == empty_section:
            lines.append("（本节待补）")
        else:
            # 每一节都要有读数；引用一个「真的存在」的台账行（`draft/37` §70 之后，
            # 报告里的引用会被核 —— 夹具引用不存在的行，红的就是夹具体例而不是被测代码）。
            lines.append(f"读数：{i} 条，见 statements:0001 与 page_range pp. 7-8。")
        lines.append("")
    # 附件三件套（`closing.report_shape` 判实：来源 / 依据 / 版本 sha）——
    # 它不是排版，是"这条结论是不是我们自己做的、依据在哪、文件有没有被换过"。
    lines += ["附件：origin=own_result；依据读数见 §四；版本 sha256=deadbeef。", ""]
    p.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (p.parent / "REPORT-STYLE.json").write_text(
        json.dumps({"sections": list(STYLE_SECTIONS)}, ensure_ascii=False),
        encoding="utf-8", newline="\n")
    return p


def _task(store: Store, tid: str, **kw) -> dict:
    base = dict(task_id=tid, role="B", action="run_once", called_by="M", depth=2,
                input_key="阿贝尔群", status="done", outcome="ok", detail="消化了一条定理",
                started_at=TS, ended_at=TS, created_at=TS)
    base.update(kw)
    with store.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", base)
    return base


def _usage(store: Store, uid: str, usd: float | None) -> None:
    """一行花销账（`at` 必填 —— 没有时间戳的账目无法按时间对账）。"""
    with store.tx("usage_ledger", actor="test") as tx:
        tx.upsert("usage_ledger", {"usage_id": uid, "scope": "reason", "role": "B",
                                   "task_id": "t-0001", "tokens_in": 10, "tokens_out": 10,
                                   "tokens_total": 20, "usd": usd, "attempts": 1,
                                   "at": TS, "note": "test", "prompt_version": "p24"})


def _seal(root: pathlib.Path, st: Store) -> None:  # noqa: ARG001 —— st 不再参与
    """写正文并编一遍（回执由框架写；这一格测的是内容级验收，不是论文那一格）。

    2026-10-13（`draft/117`）：旧口径是"封渲染锚"（锚三维 + 回执），现在只剩一件 ——
    正文 `out/package/main.tex` 与框架写的 `COMPILE-RECEIPT.json`。假引擎照旧只写 PDF。
    """
    FX.compiled_project(root, text="\\date{2026-01-01}\nbody\n")


def _good(tmp_path: pathlib.Path):
    """五条全过的那个工作区。

    工作区根 = 项目根（`data/` 与 `out/package/` 在同一个根下，与真项目一致）：
    早先把 store 放在子目录里，`_auxiliary` 就读不到 `out/package/main.tex` 与锚了。
    """
    st = Store(tmp_path)
    st.init()
    with st.tx("literature", actor="test") as tx:
        tx.upsert("literature", S.Literature(lit_id="0000", title="Brown 1971", type="J",
                                             summary="室图", path=None, added_at=TS).to_dict())
    _stmt(st, "0001")
    # 2026-11-01（业主裁定「拿不到V签就得一直改，或者放弃原命题」）：收工门多了一格
    # 拦门读数 `statements_unsigned`。这一份夹具代表"五条内容级判据全过、门也绿"的
    # 那一趟交付，所以台账里那条命题必须真有 V 签（连续 3 次干净「成立」）——
    # 断言一个字没改，只是把"绿"造全。
    #
    # 2026-11-10（D268 批 2 之后）：签的唯一事实源是可复算凭据
    # （`out/vsigns/<正文 sha>.json`）；只落台账三票 = `unissued`（够票、没有签文件），
    # 门照样报 `statements_unsigned_without_v_or_abandon`。所以这里用批 2 自己那份夹具
    # （`_credential_fixture.issue_credential`：三票同源 + `vsigns.issue`），
    # 让"绿"按今天的判据成立 —— 夹具更强（改一个字的正文就认不上），断言一个字没改。
    issue_credential(st.root, proof_text="Proof. 逐字摘录……", statement_id="0001",
                     manuscript="manuscripts/F/f-proof-0001.md")
    # 2026-11-28（零承重 ⇒ `na`）：`load_bearing` 在"一条 theorem 档断言都没有"时记
    # `na`（不是 pass；`na` 不进八格分母）。这一份夹具代表"八格也绿"
    # 的那一趟交付，所以它仍按有承重断言造：必须真的有一条承重断言，一条 `evidence_kind=proof` 的正文断言，引到一条 T3 形态的
    # 实验行（Lean 开/关两条口径都认 T3）。
    with st.tx("experiments", actor="test") as tx:
        exp = S.Experiment(experiment_id="0001", claim="定理 1.5 的证明",
                           claim_key="thm:1.5", method="formal", evidence_kind="proof",
                           result="supports", negation_kind="not_proved",
                           code_path="code/lean/thm.lean", code_hash="deadbeefdeadbeef",
                           exit_code=0,
                           verifier_output="'thm_1_5' does not depend on any axioms",
                           verifier_subject_key="thm:1.5", created_at=TS)
        exp.validate()
        tx.upsert("experiments", exp.to_dict())
    code = st.root / "code" / "lean" / "thm.lean"
    code.parent.mkdir(parents=True, exist_ok=True)
    code.write_text("theorem thm_1_5 : True := trivial\n", encoding="utf-8")
    with st.tx("documents", actor="test") as tx:
        tx.upsert("documents", S.Document(
            doc_id="0001", kind="paper", title="未发表的论文", status="in_review",
            created_at=TS,
            claims=[{"claim_id": "c1", "text": "已证明定理 1.5",
                     "citations": ["exp:0001"], "evidence_kind": "proof",
                     "section": "§2"}]).to_dict())
    sync_counters(st)
    _task(st, "t-0001")
    _usage(st, "0001", 0.25)
    sync_counters(st)
    q = U.ask_user(st.root, role="M", question="「审」还是「研」？", timeout_sec=0.0, qid="q0001")
    assert q.problem == "user_no_answer", q
    assert U.answer_question(st.root, qid="q0001", answer="审") == ""
    report = _report(tmp_path)
    _seal(tmp_path, st)
    return st, report


def _check(st, report, **kw):
    return RX.check_review(st, project_dir=str(st.root), report_path=str(report),
                           cost_cap_usd=kw.pop("cap", 1.0), **kw)


# ============================================================ 正控

def test_a_content_complete_review_passes(tmp_path):
    """正控：内容齐（台账有假设与出处、报告九节都有读数、问过并答过、在成本内、每跳有输入）。"""
    st, report = _good(tmp_path)
    acc = _check(st, report)
    assert acc.passed and not acc.failed, acc.to_dict()
    assert "五条内容级判据全过" in acc.summary()


# ============================================================ 五条负控（各自单独红）

def test_report_shape_is_retired_and_delivery_is_the_cell(tmp_path):
    """2026-11-30（align-m-delivery）：`report_shape` 那一格作废，交付那一格叫 `delivery`。

    四件事一起判（这一条替换了原来那三条"体例核对"的判据 —— 被替换的是一个已作废的
    约定，替换后的形状比它更强：它钉的是"交付有收件人、有投递/已读读数、有本体"）：

    ① 门里没有 `report_shape`，也没有读 `REPORT-STYLE.json` 的那套实现
       （`declared_report_sections` / `_check_report_shape`）——
       `REPORT-STYLE.json` 本身还能被网页读，但它不是交付约定；
    ② 单点名 `delivery` 那一格跑得起来，读数里有收件人（`to`）与
       投递 / 已读（`delivered` / `read`）两格；
    ③ 反真空（本体）：一个工作区既没有 `final`、也没有 `documents` / 论文包 ⇒ `fail`；
    ④ 反真空（记录）：写一条真的 M 收工行 ⇒ `to_source="event"`、`delivered=True`、
       `read="unread"`；再补一条用户动作 ⇒ `read="read"`（`read_source="user_returned"`）。
    """
    from agentflow import closing as CL
    from agentflow import sessions as SS

    assert "report_shape" not in CL.DEFAULT_CHECKS
    assert not hasattr(CL, "_check_report_shape")
    assert not hasattr(CL, "declared_report_sections")
    assert "delivery" in CL.DEFAULT_CHECKS

    # ② 正控：夹具里报告与验收表都在 ⇒ 交付本体成立；这一段会话里没有 M 的收工行，
    # 所以收件人由 role=M 推出（`to_source="role"`），读数如实写"没有交付记录"。
    st, report = _good(tmp_path)
    rep = CL.check_closing(st, project_dir=str(st.root), report_path=str(report),
                           sid=None, checks=("delivery",))
    rd = rep.readings["delivery"]
    assert rep.status["delivery"] == "pass", rep.to_dict()
    # 没有收工行 ⇒ 收件人那一格空着（不是编一个"用户"）：读数里如实写"没有交付记录"。
    assert rd["record"] == {} and rd["to"] == "", rd
    assert any(f.code == "no_delivery_record" for f in rep.findings), rep.findings
    assert rd["delivered"] in (True, False) and rd["read"] in ("read", "unread", "unknown"), rd
    assert rd["bodies"]["documents"]["rows"] >= 1, rd["bodies"]
    assert rd["bodies"]["paper"]["tex"] and rd["bodies"]["paper"]["pdf"], rd["bodies"]

    # ③ 反真空（本体）：换一个空工作区，只让它有一段会话（有 `user_question`、
    # 没有 M 的收工行）⇒ 没有交付本体 ⇒ fail + blocker。
    bare = Store(tmp_path / "bare")
    bare.init()
    q = U.ask_user(bare.root, role="M", question="做什么？", timeout_sec=0.0, qid="q9")
    assert q.problem == "user_no_answer", q
    rep_bare = CL.check_closing(bare, project_dir=str(bare.root), checks=("delivery",))
    assert rep_bare.status["delivery"] == "fail", rep_bare.to_dict()
    assert any(f.code == "nothing_delivered" for f in rep_bare.findings), rep_bare.findings

    # ④ 反真空（记录）：写一条真的 M 收工行 ⇒ 收件人来自事件本身。
    SS.append(bare.root, {"kind": "agent_run_end", "role": "M", "final": "交差了：清单在 documents 里",
                          "to": U.USER, "task_id": "t-000001"}, sid="s-deliver")
    rep_ok = CL.check_closing(bare, project_dir=str(bare.root), checks=("delivery",),
                              sid="s-deliver")
    rd_ok = rep_ok.readings["delivery"]
    assert rep_ok.status["delivery"] == "pass", rep_ok.to_dict()
    assert rd_ok["to"] == U.USER and rd_ok["to_source"] == "event", rd_ok
    assert rd_ok["delivered"] is True and rd_ok["delivered_at"], rd_ok
    assert rd_ok["read"] == "unread" and rd_ok["read_source"] == "no_receipt", rd_ok
    # 用户回来过一次（插话）⇒ 已读翻成 read（来源如实写"用户回来过"，不是"逐条已读"）
    SS.append(bare.root, {"kind": "agent_interjection", "from": U.USER, "to": "M",
                          "body": "收到"}, sid="s-deliver")
    rep_read = CL.check_closing(bare, project_dir=str(bare.root), checks=("delivery",),
                                sid="s-deliver")
    rd_read = rep_read.readings["delivery"]
    assert rd_read["read"] == "read", rd_read
    assert rd_read["read_source"] == "user_returned", rd_read
    assert rd_read["read_at"], rd_read

def test_a_statement_without_a_page_range_fails(tmp_path):
    """负控②（判据 b 档）：引文型命题有假设、有出处，但没有页码 ⇒ 红。

    §14.4 第三条要"出处页码"；这条判据对 `external_lit` 是硬要求，
    概念行也一样（见下一条）—— 豁免只有"自有结果"那一类。
    """
    st, report = _good(tmp_path)
    _stmt(st, "0002", page_range=S.PageRange())
    _seal(tmp_path, st)
    acc = _check(st, report)
    assert acc.criteria["statements_have_assumptions_and_source"] == "fail", acc.to_dict()
    assert any("0002" in b and "page_range" in b
               for b in acc.readings["statements_missing_fields"]), acc.readings


def test_a_concept_row_without_a_page_range_also_fails(tmp_path):
    """判据（b 档·概念行）：文献来的概念行缺页码 ⇒ 照旧不通过（不许豁免）。

    这一条钉的是 2026-11-02 收口时先判错、随后被真机数据更正的那一档：本批曾按
    "概念行是定义、给不出页码"给它开了豁免，但 83 的 `000006`–`000011` 六条概念行
    就是 B 自己用 `own.register_statement(kind="concept", page_range=...)` 写的
    （页码取自同一概念 `relations` 行的逐字引文页）⇒ 页码拿得到，缺的是写侧没写，
    不是"结构上做不到"。判据不因写侧的缺口放宽。

    读数上要能看见"缺的是哪一类行"：`page_range_missing_by_kind["concept"]`。
    """
    st, report = _good(tmp_path)
    _stmt(st, "0002", kind="concept", page_range=S.PageRange(), proof_text="",
          quote_verified=None,
          quote_reason="概念行没有'证明'这一档 ⇒ proof_text 留空；定义来自 lit:0000")
    acc = _check(st, report)
    assert acc.criteria["statements_have_assumptions_and_source"] == "fail", acc.details
    assert any("0002" in b and "page_range" in b
               for b in acc.readings["statements_missing_fields"]), acc.readings
    assert acc.readings["page_range_missing_by_kind"]["by_kind"]["concept"] == ["0002"], acc.readings
    assert acc.readings["page_range_not_required"]["own_result_rows"] == [], acc.readings


def test_a_concept_row_with_a_page_range_passes(tmp_path):
    """正控（写侧的可达路径）：概念行带页码 ⇒ 判据通过。

    真机先例：83 的 `000006`–`000011`（B 用 `own.register_statement` 登记，
    `quote_reason` 里写着"该定义的逐字原文引文挂在 relations 行（page 3）"）。
    这一条证明"概念行要页码"不是一条走不通的要求 —— 走通的路已经存在。
    """
    st, report = _good(tmp_path)
    _stmt(st, "0002", kind="concept", page_range=S.PageRange(start=3, end=3, label="p. 3"),
          proof_text="", quote_verified=None,
          quote_reason="概念行没有'证明'这一档；定义引自 lit:0000，第 3 页")
    acc = _check(st, report)
    assert acc.criteria["statements_have_assumptions_and_source"] == "pass", acc.details
    assert acc.readings["page_range_missing_by_kind"]["by_kind"].get("concept", []) == [], acc.readings


def test_an_own_result_without_a_page_range_is_counted_separately(tmp_path):
    """判据（a 档·自有结果）：自产命题的出处是 `doc_id`/`line_range`，没有页码是常态。

    这一档 2026-10-03 起就分开了（§68 人裁的甲档）：对它提"文献第几页"是把别人的
    坐标系套到我们自己的结果上。它同样要单独计数 —— 单独读数不等于静默豁免：
    "有多少条没有页码"必须仍然是个读得出来的数。
    """
    st, report = _good(tmp_path)
    _stmt(st, "0002", origin="own_result", source_lit_id=None, doc_id="0000",
          page_range=S.PageRange(), proof_text="证明：由定义直接推出。",
          quote_verified=False, quote_reason="自有结果：没有可逐字比对的外部引文")
    acc = _check(st, report)
    assert acc.criteria["statements_have_assumptions_and_source"] == "pass", acc.details
    assert acc.readings["page_range_not_required"]["own_result_rows"] == ["0002"], acc.readings
    assert acc.readings["page_range_missing_by_kind"]["by_kind"].get("theorem", []) == [], acc.readings


def test_a_concept_row_without_a_source_is_still_refused():
    """判据（b 档的另一半）：概念行要页码，也要出处 —— 两格各自点名，不许互相顶替。

    直接用判据本体那个纯函数测（不经 `store`）：`schema` 在写入侧就拒缺出处的行，
    盘上本来不该有它 —— 但读侧判据仍要对"别人写进来的行"给出结论，
    不许拿写侧的兜底当自己的判据（三态纪律的同一条）。
    """
    from agentflow import reviewaccept as RA

    row = {"stmt_id": "0002", "origin": "external_lit", "kind": "concept",
           "statement_full": "定义：……", "source_lit_id": None,
           "page_range": {"start": None, "end": None, "label": ""}}
    assert "source_lit_id" in RA.statement_source_problem(row), row
    row["source_lit_id"] = "0000"          # 补上出处 ⇒ 下一格（页码）仍然点名
    assert "page_range" in RA.statement_source_problem(row), row
    row["page_range"] = {"start": 3, "end": 3, "label": ""}
    assert RA.statement_source_problem(row) == "", row


def _old_rule_needs_a_page_for_every_row(row: dict) -> str:
    """改前的口径（判据真要"一律要页码"时的形态）：不看 origin，缺页码就红。

    取值用字面量、不调被测模块的任何函数：这一条要能在改前的树上也构造得出来，
    否则它的"红"证明不了判据在分档这件事。
    """
    page = row.get("page_range") or {}
    if not (page.get("start") or str(page.get("label") or "").strip()):
        return f"{row.get('stmt_id')} 缺 page_range（页码）"
    return ""


def test_c_removing_the_page_exemption_brings_the_red_back(tmp_path, monkeypatch):
    """判据（c 反真空）：把"自有结果不要页码"这一档摘掉 ⇒ 同一份台账必须回到"不通过"。

    打桩的落点是 `reviewaccept.statement_source_problem`（"哪一栏必须填"的唯一一处
    口径）：自有结果的豁免住在它里面。换回"一律要页码"，那条自有结果行必须红 ——
    否则"通过"只证明这份台账恰好没被看，证明不了判据真的在按 origin 分档。
    """
    st, report = _good(tmp_path)
    _stmt(st, "0002", kind="concept", page_range=S.PageRange(start=3, end=3, label="p. 3"),
          proof_text="", quote_verified=None, quote_reason="概念行没有'证明'这一档")
    _stmt(st, "0003", origin="own_result", source_lit_id=None, doc_id="0000",
          page_range=S.PageRange(), proof_text="证明：由定义直接推出。",
          quote_verified=False, quote_reason="自有结果：没有可逐字比对的外部引文")

    # 基线：同一份台账在不打桩时必须绿（否则下面的红证明不了任何事）
    acc = _check(st, report)
    assert acc.criteria["statements_have_assumptions_and_source"] == "pass", acc.details

    monkeypatch.setattr(RX, "statement_source_problem", _old_rule_needs_a_page_for_every_row)
    acc2 = _check(st, report)
    assert acc2.criteria["statements_have_assumptions_and_source"] == "fail", acc2.details
    missing = acc2.readings["statements_missing_fields"]
    assert any("0003" in b and "page_range" in b for b in missing), missing
    assert not any("0002" in b for b in missing), missing


def test_an_empty_ledger_is_not_compliance(tmp_path):
    """负控②′：台账一条 active 命题都没有 ⇒ 红（空台账不是合规，是没做）。"""
    st = Store(tmp_path / "ws")
    st.init()
    _task(st, "t-0001")
    _usage(st, "0001", 0.1)
    report = _report(tmp_path)
    _seal(tmp_path, st)
    acc = _check(st, report)
    assert acc.criteria["statements_have_assumptions_and_source"] == "fail", acc.to_dict()
    assert "没有交出内容" in acc.details["statements_have_assumptions_and_source"]


def test_an_unanswered_question_blocks_the_triage_branch(tmp_path):
    """负控③：问题落盘了但没人回答 ⇒ 红（正确分支是停在"等待用户"）。"""
    st, report = _good(tmp_path)
    U.ask_user(st.root, role="M", question="这条要不要换一篇来源？", timeout_sec=0.0, qid="q0002")
    acc = _check(st, report)
    assert acc.criteria["triage_branch_recorded"] == "fail", acc.to_dict()
    assert "等待用户" in acc.details["triage_branch_recorded"]


def test_never_asking_is_decided_by_the_delivery_text_not_by_a_permanent_unknown(tmp_path):
    """三态（2026-12-01 业主裁定：结构性 unknown 不许留）：没问过 ⇒ 判"没声称"这一端。

    改前的口径：一次都没问过 ⇒ `unknown`。业主 2026-12-01 逐字：「`triage_branch_recorded`
    要么给出可判的读法，要么明确删掉（不许占着格子永远 unknown）」—— 无人值守的那一趟
    永远不问用户，于是这一格永远 `unknown`：那是"查得成却永远查不出"。

    改后的可判读法（两端都钉）：
    - 没有提问记录、交付说明也没声称"用户拍板" ⇒ `pass`（`questions.asked == 0`，
      证明它没有把别处的记录读成自己的）；
    - 交付说明写了"用户确认/用户同意"而盘上查无此问 ⇒ `fail`（说问了、查无此问）。
    """
    from agentflow import sessions as SS

    st, report = _good(tmp_path)
    # 把那条问答从会话记录里"抹掉"：换一个干净的会话根
    fresh = tmp_path / "ws2"
    fresh.mkdir()
    acc = RX.check_review(st, project_dir=str(st.root), report_path=str(report),
                          session_root=fresh, cost_cap_usd=1.0)
    assert acc.criteria["triage_branch_recorded"] == "pass", acc.to_dict()
    assert acc.readings["questions"]["asked"] == 0, acc.readings["questions"]
    # 反真空：同一个干净会话根上，交付说明声称"用户确认" ⇒ 必须红
    SS.append(fresh, {"kind": "agent_run_start", "role": "M"})
    SS.append(fresh, {"kind": "agent_run_end", "role": "M", "to": "用户",
                      "final": "按用户确认的方案写完了。"})
    acc2 = RX.check_review(st, project_dir=str(st.root), report_path=str(report),
                           session_root=fresh, cost_cap_usd=1.0)
    assert acc2.criteria["triage_branch_recorded"] == "fail", acc2.to_dict()
    assert "查无此问" in acc2.details["triage_branch_recorded"], acc2.details


def test_costing_over_the_cap_fails_and_the_blind_spot_is_declared(tmp_path):
    """负控④：超上限 ⇒ 红。外加一条盲区证据：账本表达不了"花销算不出来"。

    `tokenmeter._row_for` 永远写一个 float `usd` ⇒ schema 会拒 `usd=None`。
    于是"这次调用算不出价钱"在账本上看起来就是零元。
    这一条把这个盲区钉成可执行的证据（而不是一句注释）：它写不进去，
    所以判据只能说"账本上的合计没超"，说不出"这一轮没有漏记的花销"。
    """
    st, report = _good(tmp_path)
    acc = _check(st, report, cap=0.10)
    assert acc.criteria["within_cost_cap"] == "fail", acc.to_dict()
    assert "超过" in acc.details["within_cost_cap"] or ">" in acc.details["within_cost_cap"]

    # 盲区：一行"算不出花销"的账写不进 schema —— 而且它不是一句校验异常，
    # 是 `UsageEntry.validate` 里 `self.usd < 0` 撞上 None 的 TypeError
    # （`schema.py` 是禁改区 ⇒ 这条只登记、由人裁；判据只把形态钉住）。
    import pytest as _pytest

    with _pytest.raises(TypeError):
        _usage(st, "0002", None)
    # 而 `_c_cost` 的读数里必须明说这个盲区
    assert "看不见" in acc.readings["cost"]["blind_spot"], acc.readings["cost"]


def test_a_hop_without_an_input_key_fails(tmp_path):
    """负控⑤：成功的召唤没有 `input_key` ⇒ 红（说不清"派下去的是什么"）。"""
    st, report = _good(tmp_path)
    _task(st, "t-0002", input_key="")
    acc = _check(st, report)
    assert acc.criteria["hops_have_readable_prompts"] == "fail", acc.to_dict()
    assert acc.readings["hops"]["without_input_key"] == ["t-0002"], acc.readings["hops"]


def test_a_report_citing_a_row_that_does_not_exist_fails(tmp_path):
    """负控⑥（`draft/37` §70 的真机形态）：报告点名一条盘上没有的台账行 ⇒ 红。

    第十四趟真机：六条判据全绿、`closing.can_close=True`，而交付说明里写着
    "4 条登记进 `statements`（0000–0003）"、表格里逐行给 `statements 0001/0002/0003`
    —— 台账里只有 0000。这一条钉住"引用悬空"这一格。
    """
    st, report = _good(tmp_path)
    with report.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n| Theorem 1.2 | 三个族的 exactness | 第 107–131 行 | statements 0042 |\n")
    acc = _check(st, report)
    assert acc.criteria["attachment_is_honest"] == "fail", acc.to_dict()
    assert acc.readings["attachment"]["dangling_refs"] == ["statements 0042"], acc.readings
    assert "引用的台账行不存在" in acc.details["attachment_is_honest"], acc.details
    assert not acc.passed


def test_dangling_reference_check_does_not_fire_on_page_numbers(tmp_path):
    """负控（不许变成噪音）：页码、行号区间、年份这些「裸数字」不许被当成台账引用。

    报告里到处都是 "第 88–105 行"、"pp. 7-8"、"P1–P6"、"split 2026" 这样的数字；
    判据只认「带前缀」的 4 位号（`statements 0001` / `lit:0000` / `doc 0000`），
    否则它每天都会红，而红成常态的判据等于没有判据。
    """
    st, report = _good(tmp_path)
    with report.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n第 88–105 行、pp. 7-8、P1–P6、split 2026、0007 与 9999 都是裸数字。\n")
    acc = _check(st, report)
    assert acc.readings["attachment"]["dangling_refs"] == [], acc.readings["attachment"]
    assert acc.criteria["attachment_is_honest"] != "fail", acc.details


def test_a_report_citing_existing_rows_is_not_flagged(tmp_path):
    """正控：引用真的存在的行（含 `lit:0000` 写法）⇒ 不报悬空。

    注意上面那句"documents 0000 未建"「不能」写成 `documents 0000` —— 这一格对
    `documents` 一样生效（夹具里没有 documents 行，写了就会被判悬空；
    第一版这条判据就是这么红了一次，红得对）。
    """
    st, report = _good(tmp_path)
    with report.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n来源：lit:0000 第 7–8 页（statements 0001；我方稿件本轮没建 documents 行）。\n")
    acc = _check(st, report)
    assert acc.readings["attachment"]["dangling_refs"] == [], acc.readings["attachment"]


# ============================================================ 最重要的反真空

def test_pretty_auxiliary_signals_cannot_fake_a_pass(tmp_path):
    """§17.3 逐字禁止的那五种读数一起变漂亮，也不许把不合格说成通过。

    做法：内容级判据全部弄坏（报告有一节空标题 + 一条命题缺页码 + 有未答问题），
    同时把那五种辅助信号全部造得"漂亮"：正文改过（sha 变了）、PDF 在盘上（页数读得到）、
    锚 `consistent`、任务行与台账行数都增加。
    判据：`passed` 必须仍为假，且辅助读数确实是漂亮的
    —— 两者同时成立才说明"分栏"是真的分了。
    """
    st, report = _good(tmp_path)
    _report(tmp_path, empty_section="七")
    _stmt(st, "0002", page_range=S.PageRange())
    U.ask_user(st.root, role="M", question="要不要重取?", timeout_sec=0.0, qid="q0009")
    _task(st, "t-0003")
    _task(st, "t-0004")
    # 概念行并表之后住 `statements`（`kind="concept"`）：辅助读数 `concept_graph_rows` 数的
    # 正是 `conceptrows.view` 里那些行（见 `reviewaccept._auxiliary`）⇒ 这一格必须落
    # 一条真概念行（别的 kind 不会让"台账行数增加"这个读数动，那样这条用例就白跑了）。
    _stmt(st, "0000", kind="concept", label="室图", statement_text="室图", statement_full="d")
    (tmp_path / "out" / "package" / "main.tex").write_text("改过了\n", encoding="utf-8")
    _seal(tmp_path, st)                         # 重封锚 ⇒ 锚 consistent（漂亮）

    acc = _check(st, report, cap=10.0)
    # 辅助读数确实漂亮
    assert acc.auxiliary["receipt_matches_tex"] == "consistent", acc.auxiliary
    assert acc.auxiliary["tex_sha256"], acc.auxiliary
    assert acc.auxiliary["task_rows"] >= 3 and acc.auxiliary["concept_graph_rows"] >= 1, acc.auxiliary
    # 页数是辅助读数里最脆的一个：夹具的 PDF 是假的（`%PDF-1.4 fake`，没有真页）
    # ⇒ `page_count` 如实返回 None，不编一个数。这恰好演示了辅助读数的性质：
    # 它可读可不读，而无论读得到读不到，都不该参与"通过"。
    assert acc.auxiliary["pdf_pages"] is None, acc.auxiliary
    # 而内容级判据仍然不合格 ⇒ 不许通过
    assert not acc.passed, acc.to_dict()
    assert set(acc.failed) == {"statements_have_assumptions_and_source",
                               "triage_branch_recorded"}, acc.failed
    assert "不构成通过" in acc.summary()


def test_missing_inputs_are_unknown_not_pass(tmp_path):
    """三态：没给报告路径 / 没给成本上限 ⇒ `unknown`，而 `unknown` 不算通过。"""
    st, _report_path = _good(tmp_path)
    acc = RX.check_review(st, project_dir="", report_path="", cost_cap_usd=None)
    assert acc.criteria["within_cost_cap"] == "unknown", acc.to_dict()
    assert acc.criteria["attachment_is_honest"] == "unknown", acc.to_dict()
    assert not acc.passed
    # 没给项目根 ⇒ 这个辅助读数是 `unknown`（旧口径给的是空串 —— 那等于把
    # "没查成"折成一个空值，与三态纪律相反）
    assert acc.auxiliary["receipt_matches_tex"] == "unknown", acc.auxiliary
    # R9：报告形状这条判据已废除 ⇒ 它不该再出现在 `criteria` 里（连 `unknown` 都不许）
    assert "report_sections_have_readings" not in acc.criteria


# ============================================================ R25：附件诚实（两条负控）

def test_an_attachment_claiming_a_literature_source_fails(tmp_path):
    """R25 负控①（来源造假）：把我们补的手稿写成"文献补充" ⇒ 红。

    这一条与下一条必须分开报：来源造假的处置是改正标注，过度声称的处置是
    降档或补 T3 —— 两件事的接手人不同。
    """
    st, report = _good(tmp_path)
    with report.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n七、我们做的补救：文献补充——定理 1.5 取自 Brown 1971。\n")
    acc = _check(st, report)
    assert acc.criteria["attachment_is_honest"] == "fail", acc.to_dict()
    assert "文献补充" in acc.readings["attachment"]["forgery_markers"], acc.readings
    assert "来源造假" in acc.details["attachment_is_honest"]


def test_claiming_resolved_while_t3_is_missing_fails(tmp_path):
    """R25 负控②（过度声称）：写了"已解决"，而收工门仍说承重结论缺 T3 ⇒ 红。

    这一条演示的是"两条判据互相咬"：措辞的诚实由证据状态裁定，不由措辞自己裁定。
    """
    st, report = _good(tmp_path)
    # 把那条承重断言设成 proof 级，而台账里没有任何 T3 形态的实验行
    with st.tx("documents", actor="test") as tx:
        doc = S.Document(doc_id="0001", kind="paper", title="未发表的论文", status="in_review",
                         claims=[{"claim_id": "c1", "text": "已证明定理 1.5",
                                  "citations": ["lit:0000"], "evidence_kind": "proof",
                                  "section": "§2"}], created_at=TS)
        doc.validate()
        tx.upsert("documents", doc.to_dict())
    sync_counters(st)
    with report.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n八、未决问题：形式化覆盖缺口已解决。\n")
    acc = _check(st, report)
    assert acc.readings["attachment"]["load_bearing"] == "fail", acc.to_dict()
    assert acc.criteria["attachment_is_honest"] == "fail", acc.to_dict()
    assert "过度声称" in acc.details["attachment_is_honest"]

    # 反真空：把那条断言如实降档之后，"已解决"这句话就不再是过度声称
    with st.tx("documents", actor="test") as tx:
        row = dict(st.rows("documents")[0])
        row["claims"][0]["evidence_kind"] = "cross_check"
        row["claims"][0]["disclaimer"] = "数值交叉验证，不构成证明"
        tx.upsert("documents", row)
    acc2 = _check(st, report)
    # 降档之后一条 theorem 档断言都不剩 ⇒ 收工门那一格记 `na`（2026-11-28 R4 的
    # 修法 + 两条路口径合一；改前是 pass + not_applicable，第一版是 unknown）。
    # 它仍然不是 fail —— "已解决"这句话不再与"承重结论缺 T3"矛盾，所以附件诚实
    # 这一条照旧 pass。
    assert acc2.readings["attachment"]["load_bearing"] == "na", acc2.to_dict()
    assert acc2.criteria["attachment_is_honest"] == "pass", acc2.to_dict()


def test_the_top_run_row_is_not_counted_as_a_hop(tmp_path):
    """判据（A 线 F1 + 主控 2026-10-06 裁定）：顶趟行不算一次召唤。

    顶趟行 = 用户发起的那一趟（`role=M` / `action="run"` / `called_by="user"` /
    `depth=1` / `input_key="top:…"`）。`hops`/`ok_tasks` 数的是委托，
    把它算进去会让"派了几跳 / 成了几跳"凭空 +1。

    改前必红：旧判据只按 `status=="done" and outcome=="ok"` 过滤 ⇒ 造一条顶趟行
    之后 `ok_tasks` 从 N 变 N+1。改后：`ok_tasks` 不变，且读数里留下
    `excluded_top_run_rows == 1`（排除本身可见，不许静默滤掉）。
    """
    st, report = _good(tmp_path)
    before = _check(st, report)
    hops_before = before.readings["hops"]
    assert hops_before["excluded_top_run_rows"] == 0, hops_before

    _task(st, "t-0009", role="M", action="run", called_by="user", depth=1,
          input_key="top:用户发起的那一趟")
    after = _check(st, report)
    hops_after = after.readings["hops"]
    assert hops_after["ok_tasks"] == hops_before["ok_tasks"], (hops_before, hops_after)
    assert hops_after["excluded_top_run_rows"] == 1, hops_after
    assert "顶趟行" in hops_after["note"], hops_after
    assert after.criteria["hops_have_readable_prompts"] == "pass", after.to_dict()


def test_a_top_run_row_without_an_input_key_does_not_fail_the_hop_criterion(tmp_path):
    """反真空：顶趟行缺 `input_key` 也不许把这一格判红（它根本不是一次召唤）。

    没有这一条，"排除顶趟行"很容易写成"只在算数时减一、判据仍然看全表"。
    """
    st, report = _good(tmp_path)
    _task(st, "t-0010", role="M", action="run", called_by="user", depth=1, input_key="")
    acc = _check(st, report)
    assert acc.criteria["hops_have_readable_prompts"] == "pass", acc.to_dict()
    assert acc.readings["hops"]["excluded_top_run_rows"] == 1, acc.readings["hops"]


# ============================================================ 用户端可读性（R88）

#: markdown 强调记号。`webui.readers.acceptance_face` 把 `acc.details[k]` 逐字交给
#: 验收页（`ui/src/pages/Acceptance.tsx`），而 JSX 不解析 markdown ⇒ 写进去就上屏。
_MD_BOLD = re.compile(r"\*\*[^*\n]+\*\*")


def _module_strings_with_markdown(path: pathlib.Path) -> list[str]:
    """模块里"非文档字符串"中还留着 markdown 记号的那些。

    只扫字符串常量、且跳过程序/类/函数的第一段（docstring）：注释与 docstring
    不上屏，那里写记号是给人读源码用的（本模块自己的 docstring 里就写着 markdown），
    不算缺陷。跳过的必须是那一段（按 `id()` 认），不是"文件里所有多行串"——
    否则人话那几段会被顺手放过。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            first = body[0] if body else None
            value = getattr(first, "value", None)
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                skip.add(id(value))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in skip:
            found += [m.group(0) for m in _MD_BOLD.finditer(node.value)]
    return found


def test_no_user_facing_reason_string_carries_markdown_markers(tmp_path) -> None:
    """验收页逐字打印 `details[k]` ⇒ 这些字符串里不许有 markdown 记号（R88）。

    为什么写在这一组：`reviewaccept` 是验收页那几句话的唯一产出方
    （`webui.readers.acceptance_face` 原样搬运 `criteria` / `details` / `auxiliary`）。
    2026-10-13 用真浏览器逐页核对时，验收页正文里出现了 2 处 `**`
    （「该问的问了」这条没查成）—— 用户看到的是多出来的星号，不是强调。

    负控在同一支里：取样文件正文里的记号必须被报出来，docstring 与注释里的不许报。
    """
    sample = tmp_path / "sample.py"
    sample.write_text(
        '"""docstring 里的 **加粗** 不上屏，不算。"""\n'
        "\n"
        'X = "正文里的 **加粗** 要报出来"\n'
        "# 注释里的 **加粗** 也不上屏\n",
        encoding="utf-8")
    assert _module_strings_with_markdown(sample) == ["**加粗**"], \
        "负控没报 —— 这条判据自己坏了"
    leftovers = _module_strings_with_markdown(pathlib.Path(RX.__file__))
    assert leftovers == [], (
        f"`reviewaccept.py` 里有 {len(leftovers)} 处 markdown 记号会原样上屏：{leftovers}")
