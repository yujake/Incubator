# -*- coding: utf-8 -*-
"""收工门（`draft/37` §16 P3）：八格各自能造红，`unknown` 不算通过。

## 这一组守什么

P3 的收工门是"把纪律变成门"，所以判据的重点不是"门能不能跑"，而是每一条都能单独造红：
把某一条弄坏之后，红的必须正好是它，其余几条仍然绿。只测"全好 ⇒ 全绿"是不够的 ——
那样的门完全可能是一条恒真的判据。

2026-11-22（`draft/197` §十四 ③）：可选 `paper` 格退役（它读的正文 / 验收表已由
`doc.paper_compile` 与 `acceptance` 覆盖）—— 缺省八格不再有 `readings["paper"]`；
显式 `checks=("paper",)` 的调用拿到受控拒绝（`retired_check`），判据在
`tests/test_gate_source_fix.py`。这一格此前（2026-11-14）只是退出 `status` 与
`machine_pass`，读数照旧算。

七条与它们的负控（`draft/37` §16 P3 逐字要求"每一条都能单独造红（五条负控）"）：

| 检查 | 负控（本文件里各一条） |
|---|---|
| `contradictions` | 挂一条 `status="disputed"` 的依赖 |
| `load_bearing` | 一条 `evidence_kind="proof"` 的正文断言没有 T3 背书 |
| `report_shape` | 报告抽掉一节 + 抽掉分栏标记 |
| `user_pending` | 问了一个还没被回答的问题 |

外加两条反向判据（§10.2 的负控②、"没查成"那一档）：已降档的结论不许因为没上 T3 而判失败
（省下来的钱要看得见）；没给项目根 / 没给报告路径 ⇒ `unknown`，而 `unknown` 不许算通过。"""
from __future__ import annotations

import json
import pathlib

import paperfixture as FX
from conftest import TS, entry_name, sync_counters, seed_writing_material
from agentflow import closing as CL
from agentflow import papercompile as PC
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import userio as U
from agentflow.store import Store

# ============================================================ 夹具


def _seal(root: pathlib.Path, st: Store) -> None:
    """把盘上这份正文编一遍（回执由框架写）—— 封完之后改 `main.tex` 就会让 PDF 过期。

    旧口径（2026-10-13 之前）是"封渲染锚"，那时锚把 `store` 的行也算进一个维度 ⇒
    写完台账必须重新封锚，否则锚一出生就是 `drifted`。现在回执只认 `main.tex`：
    写台账不再让 PDF 过期，所以下面那些"写完台账再封一次"的调用留着无害，
    但它们守的东西已经变了（退场面见 `draft/117`）。`st` 参数保留只为不改调用点。
    """
    engine = FX.fake_engine(root / "_engine")
    with FX.use_engine(engine):
        PC.compile_paper(root)


def _project(root: pathlib.Path, *, seed=None) -> Store:
    """造一个项目：写台账行（seed）→ 写正文并把它编一遍（`_seal`）。

    正文之后、编译之前还要写一次论文对应表（业主 2026-10-22）：夹具里那份正文
    没有定理类环境，所以表是 0 行 —— 但三份（json / md / 正文附录）必须由
    `papermapping.write_package` 生成，且必须在 `_seal` 之前写（附录那一行
    `\\input{mapping-appendix}` 会让 `main.tex` 变长；先封后写 = 回执过期）。
    """
    out = root / "out" / "package"
    out.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init(force=True)
    (out / "main.tex").write_text("\\date{2026-01-01}\nbody\n", encoding="utf-8")
    PM.write_package(root, [])
    (out / "main.pdf").write_bytes(b"%PDF-1.4 fake")
    if seed is not None:
        seed(st)
    _seal(root, st)
    return st


#: M 声明的体例（R9 之后体例归 M，门不自带节名清单）。
#:
#: 测试里的"这一趟的 M"声明这些节，写进 `out/report/REPORT-STYLE.json`；
#: 门只核对声明有没有兑现。它与 `closing` 无关 —— 这正是 R9 的判据：
#: 门不再自带一份"报告该有哪几节"（那是 review 线的排版规格）。
STYLE_SECTIONS: tuple[str, ...] = (
    "一、任务与范围", "二、逐条读数", "三、定理与引理清单", "四、形式化覆盖",
    "五、引文核验", "六、体例与表述", "七、我们做的补救", "八、未决问题", "九、诚实边界",
)


def _write_report(root: pathlib.Path, *, drop_section: str = "",
                  drop_attachment: bool = False,
                  declare_style: tuple[str, ...] | None = STYLE_SECTIONS) -> pathlib.Path:
    """按 M 声明的体例写一份报告（可注入两处缺陷：缺一节 / 缺附件三件套）。

    `drop_section` 按声明的节名的首字（如 `"七"`）抽掉一节；
    `declare_style=None` ⇒ 不落体例声明（门就不判体例，只判附件）。
    """
    p = root / "out" / "report" / "REPORT.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    sections = STYLE_SECTIONS if declare_style is None else declare_style
    lines = ["# 审核报告", ""]
    for name in sections:
        num = name.split("、", 1)[0]
        if num == drop_section:
            continue
        lines.append(f"## {name}")
        lines.append(f"{name.split('、', 1)[1]}的读数：逐条见台账。")
        lines.append("")
    if not drop_attachment:
        lines += ["附件：origin=own_result；依据读数见 §四；版本 sha256=deadbeef。", ""]
    p.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    style = p.parent / "REPORT-STYLE.json"
    if declare_style is None:
        if style.exists():
            style.unlink()
    else:
        style.write_text(json.dumps({"sections": list(sections)}, ensure_ascii=False),
                         encoding="utf-8", newline="\n")
    return p


def _t3_experiment(store: Store, eid: str = "0001", **kw) -> dict:
    """一条 T3 形态的实验行（formal + proof + 检查器原话）。

 想做"没有 T3 背书"的负控，不能用这条然后把 `verifier_output` 清空 ——
    `schema.Experiment.validate`（FC-22 的机械落地）会当场拒：
    `evidence_kind='proof'` 必须有检查器原话。真实的缺陷形态是
    "数值支持被当成证明"，所以负控走 `_numeric_experiment`（见下）。
    """
    base = dict(experiment_id=eid, claim="Theorem 1.5 的证明", claim_key="thm:1.5",
                method="formal", evidence_kind="proof", result="supports",
                negation_kind="not_proved", code_path="code/lean/thm.lean",
                code_hash="deadbeefdeadbeef", exit_code=0,
                verifier_output="'thm_1_5' does not depend on any axioms",
                verifier_subject_key="thm:1.5", created_at=TS)
    base.update(kw)
    row = S.Experiment(**base)
    row.validate()
    with store.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", row.to_dict())
    sync_counters(store)
    return row.to_dict()


def _numeric_experiment(store: Store, eid: str = "0001", **patch) -> dict:
    """一条只有数值支持的实验行（`cross_check`）：不是 T3。

    这是"承重结论缺 T3"最真实的形态：数值跑出来支持，但没有任何检查器说过话。
    `patch` 用来把这行改成"有界记录的搜索"形态（`claim` / `search_bound` 等），
    D61 的判据要看这些特征。
    """
    base = dict(experiment_id=eid, claim="Theorem 1.5 的数值检查", claim_key="thm:1.5",
                method="numeric", evidence_kind="cross_check", result="supports",
                negation_kind="not_proved", code_path="code/exp.py",
                code_hash="deadbeefdeadbeef", exit_code=0, created_at=TS)
    base.update(patch)
    row = S.Experiment(**base)
    row.validate()
    with store.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", row.to_dict())
    sync_counters(store)
    return row.to_dict()


def _paper_with_claim(store: Store, *, evidence_kind: str = "proof",
                      citations: list[str] | None = None, doc_id: str = "0001") -> dict:
    """一份带一条断言的稿件（默认 proof 级、引到 T3 实验）。

    `cross_check` 的那一档必须自带 `disclaimer` —— 那是 `schema.Document.validate`
    的结构强制（FC-22："数值交叉验证，不构成证明"这句话不靠人记得写）。
    """
    claim: dict = {"claim_id": "c1", "text": "已证明定理 1.5",
                   "citations": citations if citations is not None else ["exp:0001"],
                   "evidence_kind": evidence_kind, "section": "§2"}
    if evidence_kind == "cross_check":
        claim["disclaimer"] = "数值交叉验证，不构成证明"
    row = S.Document(doc_id=doc_id, kind="paper", title="未发表的论文", status="in_review",
                     claims=[claim], created_at=TS)
    # 2026-12-15：「G↔H 同型于 F↔V」之后，交付的 paper 行没有当前版 H 审校记录
    # 会拦收工门。这一组判据测的是八格 / 验收读数，不是"未审"本身 —— 夹具把这一份
    # 标成 H 已审当前版（`reviewed_paper_sha256` 钉盘上那份 `main.tex`）。
    row.review_verdict = "成立"
    row.reviewed_at = TS
    row.reviewed_by = "agent-H"
    row.validate()
    with store.tx("documents", actor="test") as tx:
        tx.upsert("documents", row.to_dict())
    sync_counters(store)
    return row.to_dict()


def _seed_gate_subjects(root: pathlib.Path) -> None:
    """把三格"没有可判对象"的东西补上（2026-11-20 EMPTYCELL 四态之后的正控前提）。

    八格现在分四态：表 / 文件整个不存在（或零行）的那几格记 `na`（不适用），不是
    `pass`。正控要求"每条都过"，所以这三格必须真的有东西可判：

    - `user_pending`：一份会话记录（`sessions/<today>.jsonl`，`sid=None` 读的就是它）；
    - `acceptance`：验收表里两行真的按台账现算的口径（`document_rows` 与
      `manuscript_rows`，后者写 `min: 0`）。为什么 `manuscript_rows` 也要有一行：
      它在 `computed_kinds` 里时，验收表那一条"交接账本被模板灌满"的自动分支才会退场
      （C12 的彩排那一趟自己会派生一条模板交接，只写 `document_rows` 会让它撞上那条
      分支 ⇒ acceptance 红，而这不是本路要改的东西）；这一趟不用交接手稿 ⇒ 0 行是
      读数、不是缺，所以 `min: 0` 是如实声明的门槛，不是"写一行把它关掉"；
    - `literature_pending`：一份收过工的文献委托归档（清表 + 归档的留痕）。

    验收表那一行的读数由真台账撑着：`documents` 一行（`_paper_with_claim`）。

    这不是为了让判据变绿：`na` 本身就会让"每格都判过"不成立，而这三格原本正是空工作区
    上真空通过的那几格。
    """
    SS.append(root, {"kind": "agent_run_start", "role": "M"}, sid=None)
    out = root / "out" / "package"
    out.mkdir(parents=True, exist_ok=True)
    (out / "ACCEPTANCE-TARGETS.json").write_text(json.dumps(
        {"checks": [
            {"id": "R1", "kind": "document_rows", "min": 1,
             "note": "夹具：交付稿件至少一份（按 documents 台账现算）"},
            {"id": "R2", "kind": "manuscript_rows", "min": 0,
             "note": "夹具：这一趟不用交接手稿 ⇒ 0 行是读数；写这一行只为让自动分支退场"},
        ]}, ensure_ascii=False), encoding="utf-8")
    arch = root / "data" / "lit_candidates"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "archive-r-000001.jsonl").write_text(
        json.dumps({"request_id": "r-000001", "slot": "001", "status": "admitted",
                    "cleared_at": TS}, ensure_ascii=False) + "\n", encoding="utf-8")


def _good(tmp_path: pathlib.Path):
    """各格全过的那个工作区（正控的底座）：先写台账，再写正文并编一遍，最后写报告。

    `_seed_gate_subjects` 补的是"四态里没有可判对象那三格"的对象（见它的 docstring）：
    不补的话正控会变成"五格 pass、三格 na"，而它要证的是"每格都判过且过"。
    """
    def seed(st: Store) -> None:
        """台账里的两条行：一条 T3 实验 + 一条引到它的 proof 级断言。"""
        _t3_experiment(st)
        _paper_with_claim(st)

    st = _project(tmp_path, seed=seed)
    seed_writing_material(st)
    _seed_gate_subjects(tmp_path)
    report = _write_report(tmp_path)
    return st, report


def _gate(st: Store, report: pathlib.Path | None, *, project_dir: pathlib.Path | None = None):
    # 2026-11-19（ROOTGATE-①）：完整的八格门要给机器读数两个喂参才不会落 unknown；
    # 这一份夹具的"好工作区"本来就没有在跑的树与程序，所以喂"已清 / 已停"。
    return CL.check_closing(
        st,
        project_dir=str(project_dir if project_dir is not None else st.root),
        report_path=str(report) if report is not None else "",
        retire={"checked": True, "complete": True, "reason": "夹具：名册树已清"},
        programs={"checked": True, "running_count": 0, "reason": "夹具：没有在跑的程序"},
    )


# ============================================================ 正控

def test_a_ready_workspace_passes_every_check(tmp_path: pathlib.Path):
    """正控：每条都过 ⇒ `machine_pass` 为真、没有 blocker；`can_close` 由 M 判。

    业主 2026-10-09 的两句（逐字）：「是否收工不要用机械判据，由 M 制定的目标是否达成为准」＋
    「所有智能体是否能停都是看自己被派的活有没有做完，M 也不例外，只是 M 需要根据用户指令给
    自己设计任务列表」⇒ 八格全过只说明"机器没意见"；能不能停要 M 按它自己列的任务列表说一句。
    所以这一条钉两半：① 没有 M 的判据 ⇒ `can_close=false`、退出码 2（"没人判过"，不是"可以交"）；
    ② M 交了判据（任务列表全 done + `goal_met=True`）⇒ `can_close=true`、退出码 0。

    这一条本身不足以证明门有效（一条恒真的判据也能过），所以后面每一条都配一条"只把它弄坏"的
    负控 —— 合起来才是这组判据的全部。"""
    st, report = _good(tmp_path)
    rep = _gate(st, report)
    assert rep.status == {name: "pass" for name in CL.DEFAULT_CHECKS}, rep.to_dict()
    assert rep.machine_pass and not rep.blockers, rep.to_dict()
    # ① 没人判过 ⇒ 不算能交（三态：unknown 不是 pass）
    assert not rep.m_says_done, rep.to_dict()
    assert CL.tri_state_exit_code(rep) == 2, rep.to_dict()
    assert "没有提交自己的判据" in rep.summary(), rep.summary()

    # ② M 判了（它按自己列的任务列表说"活做完了"）⇒ 能停
    # 2026-12-11（「闸没查成要进制裁」）：内容级验收是门的一格，直接调门时也要给它
    # 一份"查过了"的读数，否则这一格 unknown ⇒ 整份结论 unknown（那正是新口径）。
    judged = CL.check_closing(st, project_dir=".", report_path=str(report),
                              goal="把论文包审完并交付修订稿",
                              goal_met=True, basis="P2/P7/P8/P9 全绿",
                              retire={"checked": True, "complete": True, "reason": "夹具"},
                              programs={"checked": True, "running_count": 0, "reason": "夹具"},
                              review_acceptance={"passed": True,
                                                 "criteria": {"fixture": "pass"}},
                              task_list=[{"what": "逐条核引文", "state": "done"},
                                         {"what": "形式化核两条定理", "state": "done"}])
    assert judged.m_says_done and CL.tri_state_exit_code(judged) == 0, judged.to_dict()
    assert judged.verdict_conflicts == [], judged.to_dict()
    assert "任务列表 2/2 done" in judged.summary(), judged.summary()


# ============================================================ 各条负控（各自单独红）

def _acceptance_checks(root: pathlib.Path, rows: list[dict], *, st: Store | None = None) -> pathlib.Path:
    """把机器可判的验收行写进项目（`out/package/ACCEPTANCE-TARGETS.json`）。

    给了 `st` 就顺手再编一次：这一行现在不是必需的（回执只认 `main.tex`，
    写 `out/package/ACCEPTANCE-TARGETS.json` 不会再让 PDF 过期）—— 留着是因为它在旧口径
    （锚的 `files` 维度覆盖整个 `out/package`）下是必需的，调用点因此保持原样。
    """
    path = root / "out" / "package" / CL.ACCEPTANCE_TARGETS_NAME.split("/", 2)[-1]
    path.write_text(json.dumps({"checks": rows}, ensure_ascii=False), encoding="utf-8")
    if st is not None:
        _seal(root, st)
    return path


def test_the_acceptance_cell_goes_red_alone_when_a_named_leg_has_no_ledger_row(
        tmp_path: pathlib.Path):
    """负控（`draft/37` §94 的真机读数）：任务点名的腿在台账里没凭据 ⇒ 这一格单独红。

    T1 第 7、8 趟：逐字核验引文与形式化验证都没落台账（`statements`/`literature` 0 行），
    而收工门六格全过、`can_close=true` —— `substance` 只问"五张表里有没有非空的"，
    于是"缺了两条腿"被读成"可交付"。这一条判据就是那次假绿的反面。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P7", "name": "引文逐条核过", "kind": "quote_verified_rows", "min": 1},
        {"id": "P8", "name": "形式化", "kind": "proof_experiment_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["acceptance_unmet"], rep.to_dict()
    assert rep.status["substance"] == "pass", rep.to_dict()
    detail = rep.blockers[0].detail
    # 夹具里本来就有一条 formal+proof 实验（`_t3_experiment`）⇒ P8 满足、只有 P7 缺。
    # 这一格必须逐行判（不许一票通吃），所以缺的那一行要点名、满足的那一行不进 detail。
    assert "P7" in detail and "P8" not in detail, detail
    rows = rep.readings["acceptance"]["rows"]
    assert [r["id"] for r in rows] == ["P7", "P8"], rows
    assert [r["ok"] for r in rows] == [False, True], rows
    assert rows[0]["got"] == 0 and rows[1]["got"] >= 1, rows


def test_the_acceptance_cell_passes_once_each_leg_has_a_ledger_row(tmp_path: pathlib.Path):
    """正控（反真空）：把凭据真的落进台账 ⇒ 这一格转 `pass`。

    三条腿各造一条：`quote_verified` 非 null 的命题、`method=formal` + `evidence_kind=proof`
    的实验、`review_rounds >= 1` 的稿件。判据不是"文件在不在"，而是台账里真的有没有。
    """
    def seed(s: Store) -> None:
        _t3_experiment(s, "0002", method="formal", evidence_kind="proof")
        _paper_with_claim(s, doc_id="0002", citations=["exp:0002"])
        with s.tx("documents", actor="test") as tx:
            row = dict(tx.rows("documents")[0])
            row["review_rounds"] = 1
            # 2026-10-17（业主：「审过和通过是不同的状态」）：审过由审核轴决定
            row["review_verdict"] = "成立"
            row["reviewed_at"] = TS
            row["reviewed_by"] = "agent-H"
            tx.upsert("documents", row)
        with s.tx("statements", actor="test") as tx:
            tx.upsert("statements", {
                "stmt_id": "0000", "origin": "external_lit", "kind": "theorem",
                "statement_full": "设 G 是任意有限群；则 c(G) ≤ 1。",
                "proof_text": "Proof. 见第 3 节（逐字摘录）。",
                "source_lit_id": "0000", "page_range": {"start": 1, "end": 2},
                "quote_verified": True, "quote_span": "p1:norm[4:40]",
                "quote_reason": "逐字比对通过（第 1 页）",
                "evidence_kind": "cross_check", "status": "active",
                "created_at": TS, "created_by": "test"})

    st = _project(tmp_path, seed=seed)
    report = _write_report(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P7", "name": "引文逐条核过", "kind": "quote_verified_rows", "min": 1},
        {"id": "P8", "name": "形式化", "kind": "proof_experiment_rows", "min": 1},
        {"id": "P9", "name": "审校", "kind": "reviewed_documents", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "pass", rep.to_dict()
    assert all(r["ok"] for r in rep.readings["acceptance"]["rows"]), rep.readings["acceptance"]


def test_the_acceptance_cell_only_excuses_the_row_that_is_really_met(tmp_path: pathlib.Path):
    """负控（阈值逐行、不许一票通吃）：只满足 P7/P8 时，缺的 P9 必须被点名。"""
    def seed(s: Store) -> None:
        _t3_experiment(s, "0003", method="formal", evidence_kind="proof")
        with s.tx("statements", actor="test") as tx:
            tx.upsert("statements", {
                "stmt_id": "0000", "origin": "external_lit", "kind": "theorem",
                "statement_full": "设 G 是任意有限群；则 c(G) ≤ 1。",
                "proof_text": "Proof. 见第 3 节（逐字摘录）。",
                "source_lit_id": "0000", "page_range": {"start": 1, "end": 2},
                "quote_verified": True, "quote_span": "p1:norm[4:40]",
                "quote_reason": "逐字比对通过（第 1 页）",
                "evidence_kind": "cross_check", "status": "active",
                "created_at": TS, "created_by": "test"})

    st = _project(tmp_path, seed=seed)
    report = _write_report(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P7", "name": "引文逐条核过", "kind": "quote_verified_rows", "min": 1},
        {"id": "P8", "name": "形式化", "kind": "proof_experiment_rows", "min": 1},
        {"id": "P9", "name": "审校", "kind": "reviewed_documents", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    rows = rep.readings["acceptance"]["rows"]
    assert [r["id"] for r in rows if r["ok"]] == ["P7", "P8"], rows
    assert [r["id"] for r in rows if not r["ok"]] == ["P9"], rows


def test_the_reviewed_documents_leg_counts_hs_verdict_not_only_revision_rounds(
        tmp_path: pathlib.Path):
    """判据（业主 2026-10-17：「H 审过和通过是完全不同的状态，通过标准和 V 一样」）。

    旧版把 `status='accepted'` 当"审过"——那正是被折平的地方。现在判三件事：
    ① `review_verdict='成立'` ⇒ 审过 ≥1 且 通过 ≥1；
    ② `review_verdict='有毛病'` ⇒ 审过 ≥1 而 通过 = 0（审过 ≠ 通过）；
    ③ 负控：`status='accepted'` 但 `review_verdict=''`（没审过）⇒ 两条都不算。
    """
    def _seed_with(verdict: str):
        def seed(s: Store) -> None:
            _paper_with_claim(s, doc_id="0009")
            with s.tx("documents", actor="test") as tx:
                row = dict(tx.rows("documents")[0])
                row["status"] = "accepted"
                row["review_verdict"] = verdict
                row["review_rounds"] = 0
                if verdict:
                    row["reviewed_at"] = TS
                    row["reviewed_by"] = "agent-H"
                # 审批必须钉住"审的是哪一版"（`schema.Document.validate` 的结构强制）
                from agentflow import signatures as SIG

                row["content_sha256"] = SIG.content_sha256_of(row)
                tx.upsert("documents", row)
        return seed

    def _count(verdict: str, kind: str, tag: str) -> int:
        home = tmp_path / tag
        home.mkdir(parents=True, exist_ok=True)
        st = _project(home, seed=_seed_with(verdict))
        _acceptance_checks(home, [
            {"id": "P9", "name": "这一档", "kind": kind, "min": 1},
        ], st=st)
        rep = _gate(st, _write_report(home))
        row = rep.readings["acceptance"]["rows"][0]
        return len((row.get("detail") or {}).get("documents") or [])

    # ① 成立 ⇒ 审过 ≥1、通过 ≥1
    assert _count("成立", "reviewed_documents", "ok1") >= 1
    assert _count("成立", "accepted_documents", "ok2") >= 1
    # ② 有毛病 ⇒ 审过 ≥1、通过 = 0
    assert _count("有毛病", "reviewed_documents", "bad1") >= 1
    assert _count("有毛病", "accepted_documents", "bad2") == 0
    # ③ 负控：status=accepted 但没审过 ⇒ 都不算
    assert _count("", "reviewed_documents", "none1") == 0
    assert _count("", "accepted_documents", "none2") == 0


def test_the_manuscript_edited_leg_is_gone_and_naming_it_is_unreadable(
        tmp_path: pathlib.Path):
    """D3a（2026-12-01，拆「审阅型项目」特化）：`manuscript_edited` 这一档不存在了。

    它原来的定义是「`out/package/main.tex` 与只读基线 `source/main.tex` 去空白后是否仍不同」
    —— 只对"盘上有一份别人给的稿子"那一类工作区成立，是照着一次任务（「改掉正文里的问题」）
    的题面造的判据。题面这件事由任务说、由 M/G 判，不该是一种档位。

    两端：
    - 正端：受控词表里没有它；
    - 反端（反真空）：验收表里写它 ⇒ 那一行 `unreadable`（不是"满足了"、也不是"不满足"），
      整格 `unknown`（绝不 `pass`）。这一半保证"删了档"不会被静默读成"这一行过了"。
    """
    from agentflow import closing as CL

    assert "manuscript_edited" not in CL.LEG_CHECK_KINDS, sorted(CL.LEG_CHECK_KINDS)

    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P2", "name": "正文实质改动", "kind": "manuscript_edited", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    reading = rep.readings["acceptance"]
    assert reading["rows_unreadable"] == 1, reading
    assert reading["rows"][0]["state"] == "unreadable", reading["rows"][0]
    codes = [f.code for f in rep.findings if f.code.startswith("acceptance")]
    assert codes[0] == "acceptance_unknown_kind", codes


def test_the_per_citation_leg_counts_against_the_ledger_not_a_baseline(
        tmp_path: pathlib.Path):
    """D3b（2026-12-01，C7 改口径）：引文那一档的分母取台账，不再取「只读基线」。

    改前的分母是盘上那份 `source/main.tex` 里 `\\bibitem` 的条数。那个理由（"分母不许由
    可改的主稿自己给"）成立，但代价是：「没有基线的工作区永远 `not_applicable`」，
    而它要防的事（"引文一条都没逐条核"）与有没有基线无关。

    现在：分母 = 我们自称引自外部文献的条数（`statements` 里 `origin=external_lit` 的行
    + `relations` 行）；分子 = 其中有「比对结论」的行（逐字命中 / 语义相同 / 不一致）。
    分子不收「未查 + 理由」：`schema` 强制非 `True` 的行必须写理由 ⇒ 把理由算进来这一档恒成立。

    四条读数一起钉：
    - 3 条外部断言、0 条结论 ⇒ `min == 3` / `got == 0` ⇒ 不成立；
    - 只落一条「未查 + 理由」的 ⇒ 仍 `got == 0`（理由不顶数，但读数里看得见 1 条）；
    - 落一条真的比对结论（`quote_verified=False` 也算结论）⇒ `got == 1`，仍不够 3；
    - 反真空：盘上放一份带 99 条 `\\bibitem` 的 `source/main.tex` ⇒ 三个读数一个字不变
      （分母不再读它；旧口径会读出 99）。
    """
    def seed(s: Store) -> None:
        _t3_experiment(s)
        _paper_with_claim(s)

    ws = tmp_path / "ws-bib"
    ws.mkdir()
    st = _project(ws, seed=seed)
    report = _write_report(ws)
    # 台账：3 条自称引自外部文献的断言（分母的真源）
    for i in range(3):
        _valid_statement(st, f"{i:04d}", origin="external_lit", source_lit_id="0000",
                         quote_reason="原文不在盘上 ⇒ 未查")
    (ws / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text(
        json.dumps({"checks": [{"id": "P7", "name": "引文逐条核过",
                                "kind": "citation_records_vs_bibitems"}]}, ensure_ascii=False),
        encoding="utf-8")
    _seal(ws, st)

    empty = _gate(st, report)
    row = empty.readings["acceptance"]["rows"][0]
    assert empty.status["acceptance"] == "fail" and row["min"] == 3, row
    assert row["detail"]["denominator_from"].startswith("statements"), row["detail"]
    assert row["detail"]["external_lit_rows"] == 3, row["detail"]
    # 旧分母的两个读数键退场（它们读的是那份基线稿）
    assert "bibitems" not in row["detail"] and "draft_bibitems" not in row["detail"], row["detail"]
    # 三条都只有「未查 + 理由」⇒ 一条都不顶数，但读数里看得见
    assert row["got"] == 0, row
    assert row["detail"]["unchecked_with_reason"] == 3, row["detail"]

    # 一条真的比对结论（不一致也是结论）⇒ got 1，仍不够 3
    _valid_statement(st, "0000", origin="external_lit", source_lit_id="0000",
                     quote_verified=False,
                     quote_reason="与原文不一致（英文转述 vs 中文原文）")
    _seal(ws, st)
    one = _gate(st, report)
    assert one.status["acceptance"] == "fail", one.to_dict()
    assert one.readings["acceptance"]["rows"][0]["got"] == 1, one.readings["acceptance"]

    # 反真空：塞一份 99 条 `\bibitem` 的基线稿 —— 分母不再读它，读数必须一个字不变
    (ws / "source").mkdir(parents=True, exist_ok=True)
    (ws / "source" / "main.tex").write_text(
        "\\documentclass{article}\n" + "".join(f"\\bibitem{{K{i}}}\nX\n" for i in range(99)),
        encoding="utf-8")
    _seal(ws, st)
    with_base = _gate(st, report)
    assert with_base.readings["acceptance"]["rows"][0]["min"] == 3, with_base.readings
    assert with_base.readings["acceptance"]["rows"][0]["got"] == 1, with_base.readings

    # 逐条都给出比对结论 ⇒ 3 条结论 ≥ 3 条外部断言 ⇒ 成立
    _valid_statement(st, "0001", origin="external_lit", source_lit_id="0000",
                     quote_verified=False, quote_reason="与原文不一致（英文转述 vs 中文原文）")
    # 核到的那一条必须带区间（D1，2026-10-22）：只说"通过"而给不出区间的行落
    # `no_evidence`，在 `quote_state` 里不算有结论 ⇒ 这一档的 `true` 计数会掉到 0。
    _valid_statement(st, "0002", origin="external_lit", source_lit_id="0000",
                     quote_verified=True, quote_span="p1:norm[4:40]",
                     quote_reason="逐字比对通过（第 1 页）")
    _seal(ws, st)
    full = _gate(st, report)
    row_full = full.readings["acceptance"]["rows"][0]
    assert full.status["acceptance"] == "pass", full.to_dict()      # 3 条结论 = 3 条外部断言
    assert row_full["got"] == 3 and row_full["min"] == 3, row_full
    assert row_full["detail"]["true"] == 1 and row_full["detail"]["false"] == 2, row_full["detail"]

    # 反真空（第二半）：把那份基线稿从盘上删掉 ⇒ 读数一个字不变（分母不再读它）
    (ws / "source" / "main.tex").unlink()
    _seal(ws, st)
    gone = _gate(st, report)
    assert gone.status["acceptance"] == "pass", gone.to_dict()
    row_gone = gone.readings["acceptance"]["rows"][0]
    assert row_gone["got"] == row_full["got"] and row_gone["min"] == row_full["min"], row_gone
    assert row_gone.get("not_applicable") is not True, row_gone


def test_the_retrieval_leg_requires_a_search_that_actually_ran(
        tmp_path: pathlib.Path, monkeypatch):
    """判据（`draft/37` §105）：「盘外引文先检索」这一档要的是"真的查过"。

    用户一句话点破了此前口径的漏洞："盘上没有就 false？A 不会去查吗"。
    实测（离线探针）：`A.search_literature("An overview of periodic elliptic operators")`
    一次就登记了 9 行文献、含 Kuchment 那篇（DOI `10.1090/bull/1528`），
    而 A 的工具面里还有 `search.download` —— 所以"原文不在工作区"只是"还没去取"。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P7b", "name": "盘外引文先检索", "kind": "retrieval_attempts", "min": 1},
    ], st=st)
    none = _gate(st, report)
    assert none.status["acceptance"] == "fail", none.to_dict()
    assert none.readings["acceptance"]["rows"][0]["got"] == 0, none.readings["acceptance"]

    # 用替身喂一行"查过的检索请求"：这一档判的是读法（真跑过的检索请求数），
    # 不必为它造一行过 schema 的完整行（那会把判据变成 schema 的复制品）。
    real_rows = st.rows
    monkeypatch.setattr(st, "rows", lambda table: (
        [{"request_id": "r-0001", "topic": "An overview of periodic operators",
          "done": True, "outcome": "ok"}] if table == "search_requests" else real_rows(table)))
    some = _gate(st, report)
    assert some.status["acceptance"] == "pass", some.to_dict()
    detail = some.readings["acceptance"]["rows"][0]["detail"]
    assert detail["done"] == 1 and "overview" in detail["topics"][0], detail


def test_the_research_kinds_count_their_own_tables(tmp_path: pathlib.Path, monkeypatch):
    """判据（`draft/38` 的 T2）：研究类那四档各数自己那张表（不是互相替代）。

    从零做一轮研究要看的四件事各有落点：立起问题（`research_questions`）、检索取回
    （`search_requests`）、算一遍（`experiments` 的 numeric 行）、分析报告与攻坚计划（D 与 F 的
    交付物）—— 四档混着数，一门绿就会掩盖另一门空。

    2026-10-19 改口径（根因在 `closing.RESEARCH_CHAIN_GROUPS` 的「攻」那一格）：`attack_plan_rows`
    从"那一格的成员"降为立项计数（informational）—— 它照旧数 `attack_plans` 的行数（读数 `got=1`），
    但 `ok` 是 `None`：立过项不判推进，也不再让「攻」那一环算覆盖（那一环只认 `plan_progress_rows`）。
    改前这一行断言的是 `(1, True)` —— 那正是"只凭立过项就能让「攻」变绿"的读数，事实变了，断言
    跟着变（不是放宽：见下面那条 `test_a_planned_but_unadvanced_attack_can_never_pass_the_attack_cell`）。"""
    st, report = _good(tmp_path)
    fake = {
        "research_questions": [{"question_id": "q-0001", "status": "open"}],
        "analysis_reports": [{"report_id": "ar-0001", "status": "done"}],
        "attack_plans": [{"plan_id": "ap-0001", "status": "active"}],
    }
    real_rows = st.rows

    def rows(table):
        return fake[table] if table in fake else real_rows(table)

    monkeypatch.setattr(st, "rows", rows)
    _acceptance_checks(tmp_path, [
        {"id": "R1", "name": "立起研究问题", "kind": "research_question_rows", "min": 1},
        {"id": "R5", "name": "分析报告", "kind": "analysis_report_rows", "min": 1},
        {"id": "R6", "name": "攻坚计划（立项数）", "kind": "attack_plan_rows", "min": 1},
        {"id": "R3", "name": "数值实验", "kind": "numeric_experiment_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    rows_read = rep.readings["acceptance"]["rows"]
    got = {r["id"]: (r["got"], r["ok"]) for r in rows_read}
    assert got["R1"] == (1, True) and got["R5"] == (1, True), got
    # 立项计数照样数得出来（读数照给人看），但它不判（`ok=None`）。
    assert got["R6"] == (1, None), got
    assert {r["id"]: r["state"] for r in rows_read}["R6"] == "informational", rows_read
    # 夹具里的那条 T3 实验是 formal ⇒ numeric 那一档必须是 0（各数各的表）
    assert got["R3"] == (0, False), got
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    # 「攻」那一环没有被这一行覆盖（informational 不进覆盖面）—— 这是整格红的一部分。
    chain = rep.readings["acceptance"]["research_chain"]
    assert any("攻（攻坚推进）" in m for m in chain["missing"]), chain


def test_supported_claims_needs_an_experiment_that_actually_supports(tmp_path: pathlib.Path):
    """判据（`draft/37` §126）：手稿里有多少条断言「真被实验支持」（`result=supports`）。

    为什么与"断言不许夸大"是一对：第 4 趟真机为了满足那一档，把「正面断言也标成」
    `is_negative`（「K4 每条边恰在两个三角形里」被标成「没得出结论」）—— 那一档过了，
    而稿子里一条有实验支持的断言都没有。这一档逼的是"本轮真的跑出了结论"。
    """
    from agentflow.tools.doc_tools import build_document

    st, _report = _good(tmp_path)                      # 夹具里那条 T3 实验 result=supports
    got, detail = CL._leg_reading(st, "supported_claims", tmp_path)
    assert got == 1, detail                             # 夹具那份稿子引的正是它
    assert detail["experiments_with_result_supports"] == ["0001"], detail

    # 把那条实验改成 inconclusive ⇒ 同一条断言不再算"被支持"
    exp = dict(st.rows("experiments")[0])
    exp["result"] = "inconclusive"
    exp["negation_kind"] = "no_local_evidence"
    exp["evidence_kind"] = "heuristic"
    with st.tx("experiments", actor="test", note="supported_claims probe") as tx:
        tx.upsert("experiments", exp, note="supported_claims probe")
    got2, detail2 = CL._leg_reading(st, "supported_claims", tmp_path)
    assert got2 == 0, detail2
    assert detail2["experiments_with_result_supports"] == [], detail2

    # 再换回来 ⇒ 又算一条；另写一份引它的稿件 ⇒ 两条
    exp["result"] = "supports"
    exp["negation_kind"] = "not_proved"
    exp["evidence_kind"] = "cross_check"
    with st.tx("experiments", actor="test", note="supported_claims probe") as tx:
        tx.upsert("experiments", exp, note="supported_claims probe")
    build_document(store=st, kind="paper", title="有实验支持的稿",
                   claims=[{"claim_id": "c1", "section": "§1", "text": "数值支持该断言",
                            "evidence_kind": "cross_check",
                            "disclaimer": "数值交叉验证，不构成证明",
                            "citations": ["exp:0001"]}],
                   workspace_root=str(tmp_path), actor="test")
    got3, detail3 = CL._leg_reading(st, "supported_claims", tmp_path)
    assert got3 == 2, detail3                           # 夹具那份 + 新写这份


def test_a_claim_may_not_outstate_the_experiment_it_cites(tmp_path: pathlib.Path):
    """判据（`draft/37` §122）：断言与它所引实验的 `result` 必须一致。

    真机读数（T2 第 3 趟）：稿子写着「Heawood 图围长 6」，而它引的那条实验行 stdout 逐字是
    `"girth": 4` 且 `result=inconclusive` —— 三条断言全是这种形态，门却全绿。

    三态都钉住：① 引 `supports` 的实验 ⇒ 这份稿子算「有据」；② 引 `inconclusive` 的实验、
    但断言本身标成「没得出结论」（`is_negative` + `negation_kind`）⇒ 也算有据（那是诚实的形态）；
    ③ 引 `inconclusive` 却写成正面结论 ⇒ 这份稿子「不算」，读数里点名是哪条断言、哪个实验、什么 result。
    """
    st, report = _good(tmp_path)                      # 夹具里有一条 supports 的 T3 实验 exp:0001
    _acceptance_checks(tmp_path, [
        {"id": "R7", "name": "断言与证据一致", "kind": "claims_supported_by_their_evidence", "min": 1},
    ], st=st)

    exp = st.rows("experiments")[0]
    assert exp["result"] == "supports", exp          # 前提：夹具那条实验是支持的
    got, detail = CL._leg_reading(st, "claims_supported_by_their_evidence", tmp_path)
    assert got == 1, detail                          # 夹具那份稿子引的正是它 ⇒ 有据

    # ② 换一条 inconclusive 的实验 + 一条标成「没得出结论」的断言 ⇒ 仍然有据
    incon = S.Experiment(experiment_id="0002", claim_key="rmk", claim="Heawood 图的逐边圈数核验",
                         method="numeric", evidence_kind="heuristic", result="inconclusive",
                         negation_kind="no_local_evidence", code_path="scripts/heawood_check.py",
                         code_hash="deadbeefdeadbeef", exit_code=0, created_at=TS)
    incon.validate()
    with st.tx("experiments", actor="test", note="overstate probe") as tx:
        tx.upsert("experiments", incon.to_dict(), note="overstate probe")
    sync_counters(st)
    lit = st.rows("documents")
    assert lit, "夹具里应当有稿件"
    with st.tx("documents", actor="test", note="overstate probe") as tx:
        row = dict(lit[0])
        row["claims"] = [{"claim_id": "c9", "section": "§1", "text": "没得出结论：搜索超时",
                          "citations": ["exp:0002"], "evidence_kind": "heuristic",
                          "is_negative": True, "negation_kind": "no_local_evidence"}]
        tx.upsert("documents", row, note="overstate probe")
    got2, detail2 = CL._leg_reading(st, "claims_supported_by_their_evidence", tmp_path)
    assert got2 == 1, detail2                        # 诚实标注 ⇒ 仍然算有据

    # ③ 同一份稿子改成正面语气（去掉 is_negative）⇒ 掉出「有据」
    with st.tx("documents", actor="test", note="overstate probe") as tx:
        row = dict(lit[0])
        row["claims"] = [{"claim_id": "c9", "section": "§1", "text": "搜索表明不存在这样的图",
                          "citations": ["exp:0002"], "evidence_kind": "heuristic"}]
        tx.upsert("documents", row, note="overstate probe")
    got3, detail3 = CL._leg_reading(st, "claims_supported_by_their_evidence", tmp_path)
    assert got3 == 0, detail3
    bad = detail3["documents_with_overstated_claims"]
    assert "0001" in bad and bad["0001"][0]["experiment"] == "exp:0002", bad
    assert bad["0001"][0]["result"] == "inconclusive", bad

    rep = _gate(st, report)
    row7 = next(r for r in rep.readings["acceptance"]["rows"] if r["id"] == "R7")
    assert row7["got"] == 0 and row7["ok"] is False, row7
    assert rep.status["acceptance"] == "fail", rep.to_dict()


def test_the_workspace_relative_resolution_rule_is_pinned(tmp_path: pathlib.Path, monkeypatch):
    """直接判 `closing.resolve_under_workspace`（工具层的「相对谁解析」那条规则）。

    为什么单列（`tools/coverage_zero_test.py` 的等级 2 判据 + 它的来历）：这条规则是
    `draft/37` §96 那次真机读数的修法 —— 主控报「报告不在盘上」「锚文件读不到」，
    而两个文件都在盘上，病因是 `Path(given)` 按进程当前目录解析、工具的契约却是
    「相对工作区」。三个口径：① 相对 → 按 `store.root` 解析成绝对；② 绝对 → 原样放过
    （调用方给的是绝对路径就不再改它）；③ 空串/纯空白 → 空串（「没给」不许被解析成
    工作区根，那会让「没查成」看起来像「查了、目录就在那儿」）。
    """
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True)
    st = Store(ws)
    st.init()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)          # 进程 cwd 故意不是工作区

    assert CL.resolve_under_workspace(st, "out/report/REPORT.md") == \
        str((ws / "out" / "report" / "REPORT.md").resolve())
    ab = str(elsewhere / "abs.md")
    assert CL.resolve_under_workspace(st, ab) == ab
    assert CL.resolve_under_workspace(st, "") == ""
    assert CL.resolve_under_workspace(st, "   ") == ""


def test_the_manuscript_must_cite_the_literature_it_retrieved(tmp_path: pathlib.Path, monkeypatch):
    """判据（`draft/37` §120）：手稿引用了多少「文献来源」（`lit:` / `rel:` 代号）。

    为什么单列这一档（T2 第 2 趟真机）：那一趟 A 取回 35 条文献、B 整理出 32 条关系，
    而手稿的三条断言「全部只引 `exp:`」 —— 一条文献都没引，门却全绿（没有一行问过它）。
    研究手稿的第一条要求就是"知道别人做过什么"。

    口径逐条钉住：只算 `lit:` / `rel:`（`exp:` 是自家实验）；`lit:0003#p.4` 按同一篇算一次；
    多份稿件取并集去重；读数里同时给出"库里有几条可引"（让"引了 0 条"与"库里本来就没有"分得开）。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "R6", "name": "手稿引用文献", "kind": "document_literature_citations", "min": 2},
    ], st=st)

    # 先往库里放一条可引的文献（三态纪律：读数要能区分"引了 0 条"与"库里本来没有"）
    lit = S.Literature(lit_id="0000", title="一篇外部论文", type="J",
                       summary="外部文献的一句话摘要", path=entry_name("x.pdf", "外部文献的一句话摘要"))
    lit.validate()
    with st.tx("literature", actor="test", note="lit-cite probe") as tx:
        tx.upsert("literature", lit.to_dict(), note="lit-cite probe")

    # 夹具里那份稿件（`_good` 造的 documents 行）先看基线读数：它只引 `exp:` ⇒ 0
    got, detail = CL._leg_reading(st, "document_literature_citations", tmp_path)
    assert got == 0 and detail["available"]["literature"] == 1, detail

    # 再放一行稿件：claims 引同一篇文献的两种写法 + 一条自家实验。
    # 走「真实写入口」（`doc.build_document`）而不是手拼一行：手拼那一路会绕开
    # `content_sha256`/`citations` 存在性之类的结构判据（实测被 `schema` 与
    # `check_citations` 当场拒），而"这一档够得着"必须由真实写入路径来证明。
    from agentflow.tools.doc_tools import build_document

    build_document(
        store=st, kind="paper", title="引用文献的稿",
        claims=[{"claim_id": "c1", "section": "Related", "text": "甲（引自文献）",
                 "evidence_kind": "heuristic",
                 "citations": ["lit:0000", "lit:0000#p.4", "exp:0001"]}],
        workspace_root=str(tmp_path), actor="test")
    got2, detail2 = CL._leg_reading(st, "document_literature_citations", tmp_path)
    assert detail2["lit_ids"] == ["lit:0000"], detail2       # 两种写法算一篇
    assert got2 == got + 1, (got, got2, detail2)

    # `rel:` 那一半单独判（`documents` 行里的 claim 引到关系代号）：这一档只解析
    # 代号、不核存在性（存在性由 `build_document` 的 `check_citations` 管），
    # 所以这里用一份替身 reads 把口径钉住，而不必先造一条完整的 relations 行。
    real_docs = st.rows("documents")

    def fake_rows(table):
        if table != "documents":
            return []
        return [*real_docs, {"doc_id": "0009", "claims": [
            {"claim_id": "c9", "citations": ["rel:0007", "rel:0007", "lit:0000"]}]}]

    monkeypatch.setattr(st, "rows", fake_rows)
    got3, detail3 = CL._leg_reading(st, "document_literature_citations", tmp_path)
    assert detail3["rel_ids"] == ["rel:0007"], detail3
    assert got3 == got2 + 1, (got2, got3, detail3)           # 多了一条关系、文献不重算
    monkeypatch.undo()

    rep = _gate(st, report)
    row = next(r for r in rep.readings["acceptance"]["rows"] if r["id"] == "R6")
    assert row["got"] == got2 and row["ok"] is (got2 >= 2), row


def test_the_review_files_row_counts_review_reports_not_the_agents_own_report(
        tmp_path: pathlib.Path):
    """判据（业主 2026-10-13：「review 只是任务的一种，咋产出中稳定产出 review 文件夹呢？」）：
    `review_files` 数的是 `out/report/` 里的审校报告，且必须减掉 M 自己那两份。

    为什么必须单列：`out/report/` 同时住着 M 的交付说明（`REPORT.md`）与状态报告
    （`STATUS-*.md`）⇒ 只 glob `*.md` 会让「M 写了一份说明」冒充「审过了」。
    三态：那个目录不在盘上 ⇒ 0 条（盘上有没有目录是确定的，不是「没查成」）。
    """
    st, report = _good(tmp_path)                 # `_good` 会写 out/report/REPORT.md
    rows = [{"id": "R1", "name": "审校报告", "kind": "review_files", "min": 1}]
    _acceptance_checks(tmp_path, rows, st=st)
    only_m = _gate(st, report)
    row = only_m.readings["acceptance"]["rows"][0]
    assert row["got"] == 0, row
    assert "REPORT.md" in row["detail"]["excluded"], row["detail"]
    assert only_m.status["acceptance"] == "fail", only_m.to_dict()

    # H 的报告落进同一个目录（`review_report` 的框架缺省落点）⇒ 这一行成立
    (tmp_path / "out" / "report" / "0000-review.md").write_text("# 审校报告\n", encoding="utf-8")
    _acceptance_checks(tmp_path, rows, st=st)
    with_review = _gate(st, report)
    assert with_review.readings["acceptance"]["rows"][0]["got"] == 1, \
        with_review.readings["acceptance"]
    assert with_review.status["acceptance"] == "pass", with_review.to_dict()


def test_the_acceptance_cell_separates_no_rows_from_not_checked(tmp_path: pathlib.Path):
    """四态（这一格最容易做错的地方）：没有这一栏 ⇒ `na`；读不懂 ⇒ `unknown`。

    "这个项目没有机器可判的验收行（没有可判对象）"与"有、但我没查成"必须分得开 ——
    把后者读成 `na` 或 `pass` 就是本项目最忌的形态（把"没查"折成"没问题"）。
    2026-11-20（EMPTYCELL）：改前第一档记 `pass`，那是空工作区上的真空通过。
    """
    st, report = _good(tmp_path)
    # 先把正控夹具补的那份验收表删掉：这一条问的正是"没有这一栏"那一档。
    (tmp_path / "out" / "package" / "ACCEPTANCE-TARGETS.json").unlink()
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "na", rep.to_dict()
    assert "没有可判对象" in rep.readings["acceptance"]["reason"], rep.readings["acceptance"]

    (tmp_path / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text("{坏 JSON", encoding="utf-8")
    bad = _gate(st, report)
    assert bad.status["acceptance"] == "unknown", bad.to_dict()
    assert [f.code for f in bad.findings if f.check == "acceptance"] == ["acceptance_unreadable"]

    _acceptance_checks(tmp_path, [{"id": "P7", "kind": "no_such_leg_kind", "min": 1}])
    unknown = _gate(st, report)
    assert unknown.status["acceptance"] == "unknown", unknown.to_dict()
    codes = [f.code for f in unknown.findings if f.check == "acceptance"]
    # CC-02：词表外 `kind` 只废这一行（`acceptance_unknown_kind`），
    # 整格仍 `unknown`（绝不 `pass`），并附一条汇总 warning。
    assert codes == ["acceptance_unknown_kind", "acceptance_rows_unreadable"], codes
    assert unknown.readings["acceptance"]["rows_unreadable"] == 1, unknown.readings["acceptance"]


def test_the_contradiction_check_goes_red_alone(tmp_path: pathlib.Path):
    """负控②（未裁决矛盾）：挂一条 disputed 依赖 ⇒ 只这一条红。"""
    st, report = _good(tmp_path)
    row = S.Dependency(dep_id="0001", used_by="doc:0001#c1", kind="theorem",
                       label="有争议的定理", status="disputed",
                       status_reason="两篇文献给出不同常数", created_at=TS)
    row.validate()
    with st.tx("dependencies", actor="test") as tx:
        tx.upsert("dependencies", row.to_dict())
    sync_counters(st)
    # 写台账不再让 PDF 过期（回执只认 `main.tex`）⇒ 这里不必再编一次
    rep = _gate(st, report)
    assert rep.status["contradictions"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["contradiction_disputed_source"], \
        [f.code for f in rep.blockers]
    assert {k: v for k, v in rep.status.items() if k != "contradictions"} == {
        name: "pass" for name in CL.DEFAULT_CHECKS if name != "contradictions"}


def test_the_load_bearing_check_goes_red_alone(tmp_path: pathlib.Path):
    """负控③（承重结论）：proof 级正文断言没有 T3 背书 ⇒ 只这一条红。"""
    st, report = _good(tmp_path)
    # 把那条 T3 实验换成只有数值支持的一条（同一实验号，形态不再是 T3）
    _numeric_experiment(st, eid="0001")
    # 稿件引着那条数值实验（`code/exp.py`，exit 0）⇒ G8 那一档直接被台账背书；
    # 这条用例仍然只测「承重结论」这一件事
    rep = _gate(st, report)
    assert rep.status["load_bearing"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["load_bearing_without_t3"]
    assert rep.readings["load_bearing"]["claims_without_t3"] == 1
    assert {k: v for k, v in rep.status.items() if k != "load_bearing"} == {
        name: "pass" for name in CL.DEFAULT_CHECKS if name != "load_bearing"}


def test_a_downgraded_claim_does_not_fail_the_gate(tmp_path: pathlib.Path):
    """反真空（§10.2 负控②）：已降档的断言不许因为没有 T3 而判失败。

    这一条与上一条是一对：上一条证明"缺 T3 会红"，这一条证明"降档是允许的出路"。
    只有上一条时，门会把"如实降档"与"过度声称"报成同一件事 —— 那是本末倒置。

    2026-11-28（R4 的修法 + 两条路口径合一）：降档之后一条承重断言都不剩 ⇒ 这一格记
    `na`（没有可判对象，不适用）；它仍然不是 fail —— 这一条要守的「降档允许」
    一个字没变。`na` 不进八格分母、不产生 blocker，也不把 `closing_machine_gate`
    拖成"不许 final"（`unknown` 只留给有对象但查不成那一档）。
    """
    st, report = _good(tmp_path)
    _numeric_experiment(st, eid="0001")
    _paper_with_claim(st, evidence_kind="cross_check")
    # 降档之后稿件引的是那条数值实验（`code/exp.py`，exit 0）⇒ 台账直接背书 G8；
    # 这一条只测「降档允许」
    _seal(tmp_path, st)
    rep = _gate(st, report)
    assert rep.status["load_bearing"] == "na", rep.to_dict()
    assert rep.status["load_bearing"] != "fail", "降档是允许的出路，不许判失败"
    assert rep.readings["load_bearing"]["claims_with_proof"] == 0, rep.readings
    assert not [f for f in rep.blockers if f.check == "load_bearing"], \
        [f.to_dict() for f in rep.blockers]


def test_the_delivery_cell_reads_the_final_and_the_bodies(tmp_path: pathlib.Path):
    """交付那一格（2026-11-30 align-m-delivery）：收件人 / 投递 / 已读 + 交付本体。

    改前这里测的是 `report_shape` 的三件事（存在性 / 附件三件套 / 体例声明）；
    「M 每趟写一份 out/report/REPORT.md」那个约定作废后，这一格改问两件事：
    ① 交付记录（`to` / `delivered` / `read`）；② 交付本体（`final` / `documents` 行 /
    `main.tex`+`main.pdf` / 可选工作报告）。这一条测 ① 的读数形状与 ② 的"论文包算本体"。
    """
    st, report = _good(tmp_path)
    rep = _gate(st, report)
    assert rep.status["delivery"] == "pass", rep.to_dict()
    assert rep.blockers == [], [f.to_dict() for f in rep.blockers]
    rd = rep.readings["delivery"]
    # ② 本体：论文包（main.tex + main.pdf）在盘上 ⇒ 成立；给了的报告路径也算一件。
    assert rd["bodies"]["paper"]["tex"] and rd["bodies"]["paper"]["pdf"], rd["bodies"]
    assert rd["bodies"]["optional_report"]["given"] is True, rd["bodies"]
    # ① 记录：这一段会话里没有 M 带 `final` 的收工行 ⇒ 三格如实为空（不编一个收件人）。
    assert rd["record"] == {} and rd["to"] == "", rd
    assert rd["read"] in ("read", "unread", "unknown"), rd
    assert any(f.code == "no_delivery_record" for f in rep.findings), \
        [f.to_dict() for f in rep.findings]
    # 其余各格照旧（这一格不把别人带红）
    assert {k: v for k, v in rep.status.items() if k != "delivery"} == {
        name: "pass" for name in CL.DEFAULT_CHECKS if name != "delivery"}


def test_a_delivery_record_is_written_by_the_loop_and_read_by_the_gate(tmp_path: pathlib.Path):
    """同一个合成点：写侧（`userio.delivery_record`）落的记录，读侧（门）现算得出来。

    反真空两半：写一条真的 M 收工行 ⇒ 收件人来自事件（`to_source="event"`）、投递
    成立、已读 `unread`；再补一条用户插话 ⇒ 已读翻 `read`。没有这条记录时三格是空的
    （上一条测的正是那一半）。
    """
    st, report = _good(tmp_path)
    SS.append(st.root, {"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                        "final": "交差了：论文包与验收表都在盘上",
                        "to": U.USER}, sid=None)
    rep = _gate(st, report)
    rd = rep.readings["delivery"]
    assert rep.status["delivery"] == "pass", rep.to_dict()
    assert rd["to"] == U.USER and rd["to_source"] == "event", rd
    assert rd["delivered"] is True and rd["delivered_at"], rd
    assert rd["read"] == "unread" and rd["read_source"] == "no_receipt", rd
    SS.append(st.root, {"kind": "agent_interjection", "from": U.USER, "to": "M",
                        "body": "收到"}, sid=None)
    rep2 = _gate(st, report)
    rd2 = rep2.readings["delivery"]
    assert rd2["read"] == "read" and rd2["read_source"] == "user_returned", rd2
    assert rd2["later_user_events"] if "later_user_events" in rd2 else True


def test_the_user_pending_check_goes_red_alone(tmp_path: pathlib.Path):
    """负控⑤（等用户）：问了一个没被回答的问题 ⇒ 必须停在"等待用户"。

    三段读数（R26 的形态）：问过 1 个 → 答过 0 个 → 待答 1 个 ⇒ 门红；
    用户答完之后（`agentflow answer` 走的就是 `U.answer_question`）⇒ 门绿。
    """
    st, report = _good(tmp_path)
    outcome = U.ask_user(st.root, role="M", question="「审」还是「研」？", timeout_sec=0.0)
    assert not outcome.answered and outcome.problem == "user_no_answer", outcome
    rep = _gate(st, report)
    assert rep.status["user_pending"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["waiting_for_user"]
    assert rep.readings["user_pending"]["asked"] == 1
    assert rep.readings["user_pending"]["answered"] == 0
    assert "等待用户" in rep.blockers[0].detail
    assert {k: v for k, v in rep.status.items() if k != "user_pending"} == {
        name: "pass" for name in CL.DEFAULT_CHECKS if name != "user_pending"}

    # 用户回答之后：三段读数变成 1/1/0，机器那一格放行；
    # 而"能不能停"仍由 M 判（业主 2026-10-09）⇒ 这里把两半分开核。
    assert U.answer_question(st.root, qid=outcome.qid, answer="审") == ""
    rep2 = _gate(st, report)
    assert rep2.status["user_pending"] == "pass", rep2.to_dict()
    assert rep2.readings["user_pending"]["answered"] == 1
    assert rep2.readings["user_pending"]["pending"] == []
    assert rep2.machine_pass and not rep2.m_says_done, rep2.to_dict()
    assert CL.tri_state_exit_code(rep2) == 2, "没人判过 ⇒ 没查成（不是可以交）"
    judged = CL.check_closing(st, project_dir=str(st.root), report_path=str(report),
                              goal="审完交付", goal_met=True,
                              retire={"checked": True, "complete": True, "reason": "夹具"},
                              programs={"checked": True, "running_count": 0, "reason": "夹具"},
                              review_acceptance={"passed": True,
                                                 "criteria": {"fixture": "pass"}},
                              task_list=[{"what": "审完", "state": "done"}])
    assert judged.m_says_done and CL.tri_state_exit_code(judged) == 0, judged.to_dict()


# ============================================================ 三态：没查成 ≠ 通过

def test_missing_readings_are_unknown_and_unknown_is_not_a_pass(tmp_path: pathlib.Path):
    """反真空（三态）：不给项目根 / 不给报告路径 ⇒ `unknown`，而 `unknown` 不算通过。

    这一条守的是这门最容易退化的形态：把"我没查成"悄悄算成"可以交"。
    """
    st, _report = _good(tmp_path)
    rep = CL.check_closing(st, project_dir="", report_path="")
    assert "paper" not in rep.readings, sorted(rep.readings)
    # 交付那一格：这一段工作区没有会话记录，但交付本体在盘上（`documents` 行）⇒ 记
    # `pass` + 一条「没有交付记录」的 warning；报告路径不再是它的输入（2026-11-30 起
    # 报告不是交付约定）。
    assert rep.status["delivery"] == "pass", rep.to_dict()
    assert rep.readings["delivery"]["record"] == {}, rep.readings["delivery"]
    assert not rep.m_says_done, "没查成却报告可交付 —— 这正是这门要防的形态"
    # 要项目根的格都要在名单里：验收表 / 产物台账（交付那一格要的是会话，不是项目根）
    assert rep.unknowns == ["acceptance", "artifact_ledger"], rep.unknowns
    assert rep.failed == []
    assert CL.tri_state_exit_code(rep) == 2, "没查成 ⇒ 退出码 2（不是 1，也不是 0）"
    codes = sorted(f.code for f in rep.findings)
    assert codes == ["acceptance_not_checked", "no_delivery_record",
                     "no_project_dir"], codes


def test_a_missing_delivery_body_and_no_record_is_a_failure(tmp_path: pathlib.Path):
    """交付本体与交付记录都没有 ⇒ `fail` + blocker（"没交"不是"没查成"）。

    改前这一条钉的是"给了报告路径而文件不在 ⇒ fail"。现在报告不再是交付约定，
    "没交"的判据是两样都没有：会话里没有 M 的收工行、盘上也没有一件本体
    （`documents` 0 行 / 没有论文包 / 没给可选工作报告）。
    """
    bare = Store(tmp_path / "bare")
    bare.init()
    # 造一段会话（有 user_question、没有 M 的收工行）⇒ 这一格有可判对象（不是 na）。
    outcome = U.ask_user(bare.root, role="M", question="做什么？", timeout_sec=0.0, qid="q7")
    assert outcome.problem == "user_no_answer", outcome
    rep = CL.check_closing(bare, project_dir=str(bare.root), checks=("delivery",))
    assert rep.status["delivery"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["nothing_delivered"], rep.to_dict()
    assert rep.readings["delivery"]["has_body"] is False, rep.readings["delivery"]
    assert CL.tri_state_exit_code(rep) == 2, "没人判过 ⇒ 仍是 2（不是「可以交」）"


def test_the_substance_check_goes_red_alone(tmp_path: pathlib.Path):
    """负控⑥（实质产出，`draft/37` §86）：台账全空 ⇒ 只有这一条红。

    这一条挡的正是 T1 那一趟的形态：退出码 0、报告九节齐全、锚一致、没有矛盾、
    没有待答问题 —— 而 `documents`/`statements`/`relations`/`experiments`/
    `review_findings` 全是 0，报告写着"可交付"。
    """
    report = _write_report(tmp_path)
    st = _project(tmp_path)          # 不写任何台账行（seed 不给）
    rep = _gate(st, report)
    assert rep.status["substance"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["no_substantive_output"], rep.to_dict()
    assert "实质产出" in next(f.detail for f in rep.findings if f.check == "substance"), \
        [f.to_dict() for f in rep.findings]
    # 其余各条不被这一条带红（除了锚：没有台账就没有渲染锚 ⇒ 那是另一条自己的红）
    # 2026-11-20（EMPTYCELL）：这个夹具一张台账行都没有 ⇒ contradictions 没有可判对象，
    # 记 `na`（不是 pass）；交付那一格有论文包本体、照旧 pass。
    assert rep.status["contradictions"] == "na", rep.to_dict()
    assert "没有可判对象" in rep.readings["contradictions"]["reason"], rep.readings["contradictions"]
    assert rep.status["delivery"] == "pass", rep.to_dict()


# ============================================================ 研究链覆盖面（§137）

#: 研究链八环节各一行的"全覆盖表"（`min=0`：`0` 也是读数，写清为什么是 0 就合规）。
_FULL_COVER: list[dict] = [
    {"id": "R1", "name": "立题", "kind": "research_question_rows", "min": 0,
     "note": "本轮没立新问题：接着上一轮的问题做"},
    # 「检索（真的取回）」那一环（`draft/39` §6.47 的 D60）：这一档数的是 `outcome=ok` 的
    # 检索条数，缺省阈值 = 研究问题条数 ⇒ 夹具里研究问题 1 行、成功检索 0 条 ⇒ 0 < 1，
    # 这一行特意写成会红的形态（这一组用例要的正是"覆盖面齐了、读数是 0"）。
    {"id": "R2", "name": "检索（真的取回）", "kind": "retrieval_ok_rows", "min": 0,
     "note": "本轮一条检索都没成功取回"},
    {"id": "R3", "name": "算并留下界", "kind": "search_frontier_rows", "min": 0,
     "note": "本轮一条实验都没记下界（脚本没报 bound）"},
    {"id": "R4", "name": "想", "kind": "conjecture_rows", "min": 0,
     "note": "读数不足以提出可检验的猜想"},
    # 「看（关系分析）」那一环节（D52）：要么跑过 C，要么如实标 na 说清为什么不用它。
    {"id": "R5", "name": "看（关系分析）", "kind": "c_analysis_runs", "min": 0,
     "note": "本轮没派 C 的关系分析"},
    # 「攻（攻坚推进）」那一环（D59）：从「交」里分出来的 F 那条腿。
    {"id": "R6", "name": "攻（攻坚推进）", "kind": "plan_progress_rows", "min": 0,
     "note": "本轮没有立过攻坚计划"},
    # 「交（手稿落盘）」那一环（D59）：现在只认"盘上真的有一份交付物"的读数。
    # 夹具里 `documents` 1 行 ⇒ 这一行成立（这一组用例要的不是它红）。
    {"id": "R7", "name": "交（手稿落盘）", "kind": "document_rows", "min": 1,
     "note": "本轮交付了一份稿件"},
    # 「闭（请求闭环）」那一环节（D56）：这一档的缺省判据是
    # 上限 0（队列里没做完的请求应为 0）—— 夹具里一条请求都没有 ⇒ 0 条达标。
    {"id": "R8", "name": "闭（请求闭环）", "kind": "unfinished_request_rows", "min": 0,
     "note": "本轮没有提交过检索/重抽取请求"},
]


def _as_research(st: Store, monkeypatch) -> None:
    """把工作区伪装成"研究型项目"（`research_questions` 有一行）。"""
    real_rows = st.rows
    monkeypatch.setattr(st, "rows", lambda table: (
        [{"question_id": "q-0001", "question": "为什么？", "status": "open"}]
        if table == "research_questions" else real_rows(table)))


def test_a_research_project_must_leave_an_acceptance_checks_file(
        tmp_path: pathlib.Path, monkeypatch):
    """负控（`draft/37` §137）：研究型项目没有那份机器可判的验收表 ⇒ 这一格红。

    改前这里是 `pass` + 一句"这个项目没有 `ACCEPTANCE-TARGETS.json`" ——
    于是"没写验收表"与"写了且全过"在收工门上长得一模一样（三态被折平的那种形态）。
    """
    st, report = _good(tmp_path)
    # 这一条问的是"研究型项目没有这份表"那一档：先把正控夹具补的那份删掉。
    (tmp_path / "out" / "package" / "ACCEPTANCE-TARGETS.json").unlink()
    _as_research(st, monkeypatch)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "fail", rep.to_dict()
    codes = [f.code for f in rep.blockers]
    assert "acceptance_missing_for_research" in codes, rep.to_dict()
    chain = rep.readings["acceptance"]["research_chain"]
    assert chain["researched"] is True and len(chain["missing"]) == 8, chain


def test_a_thin_acceptance_table_is_named_by_the_missing_stage(
        tmp_path: pathlib.Path, monkeypatch):
    """负控（这一条判据的正面用例）：只写"最容易满足的那几行" ⇒ 点名缺哪个环节。

    T2 四趟的验收表就是这个形态：立题、检索、数值、报告都有行，而猜想 / 计划推进 /
    文献进稿 / 留下界一行都没有 —— 七格全绿、`can_close=true`，而研究链一步没走。
    """
    st, report = _good(tmp_path)
    _as_research(st, monkeypatch)
    _acceptance_checks(tmp_path, [
        {"id": "R1", "name": "立起研究问题", "kind": "research_question_rows", "min": 0},
        {"id": "R2", "name": "检索过", "kind": "retrieval_attempts", "min": 0},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "fail", rep.to_dict()
    chain = rep.readings["acceptance"]["research_chain"]
    assert chain["groups"]["立题"], chain
    assert len(chain["missing"]) == 7, chain
    detail = "；".join(f.detail for f in rep.blockers)
    assert "研究链覆盖面" in detail and "想（猜想或判决性证据）" in detail, detail


def test_a_full_coverage_table_still_judges_each_row_on_its_own_reading(
        tmp_path: pathlib.Path, monkeypatch):
    """三态：六环节各一行、但读数都是 0 ⇒ 覆盖面满足了，红的必须是那些行。

    这一条把两件事分开（这正是本判据存在的意义）：
    - `research_chain.missing == []` ⇒ "六个环节都看过"这件事确实做到了；
    - `acceptance == fail` ⇒ 那几行的读数一个都没成立（0 条 < 该档阈值）。
    两者都如实报出来：只报"红"会让 M 不知道是"表薄"还是"活没干"。
    """
    st, report = _good(tmp_path)
    _as_research(st, monkeypatch)
    _acceptance_checks(tmp_path, list(_FULL_COVER), st=st)
    rep = _gate(st, report)

    chain = rep.readings["acceptance"]["research_chain"]
    assert chain["missing"] == [], chain
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    detail = "；".join(f.detail for f in rep.blockers)
    assert "研究链覆盖面" not in detail, detail
    assert "0 条，要求 ≥ 1 条" in detail, detail


def test_a_review_project_is_not_touched_by_the_coverage_rule(tmp_path: pathlib.Path):
    """边界：没有 `research_questions` 行的项目（T1 那种 review）不受这一条约束。

    为什么这条边界必须显式测：T1 的验收表是任务书给的 P1–P11，与"研究链六环节"
    无关 —— 把这条判据撒到它头上会让 T1 那一线当场变红（而它已经通过了 15 趟）。
    改前"没有验收表 ⇒ pass + 一句读数"；2026-11-20（EMPTYCELL）之后这一档记 `na`
    （没有可判的验收口径 = 没有可判对象，不是"抽查过了"）—— 对 review 项目仍然不判红、
    不增加 blocker，差别只在状态词与 why。
    """
    st, report = _good(tmp_path)
    (tmp_path / "out" / "package" / "ACCEPTANCE-TARGETS.json").unlink()  # 不给验收表
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "na", rep.to_dict()
    assert rep.readings["acceptance"]["research_chain"]["researched"] is False, \
        rep.readings["acceptance"]["research_chain"]
    assert "没有可判对象" in rep.readings["acceptance"]["reason"], rep.readings["acceptance"]
    assert not [f for f in rep.blockers if f.check == "acceptance"], rep.to_dict()


# ============================================================ 交接手稿那一档（§140）

def test_the_manuscript_leg_counts_rows_in_the_ledger_not_files(tmp_path: pathlib.Path):
    """判据（`draft/39` §C1）：`manuscript_rows` 数账本行（一行一份交接）。

    为什么单列这一档：用户点名"传信息就传手稿编号"，而 T2 第 5 趟这一类一次也没用
    （M 写了 26 条 `note`，只活在会话里）。为什么从"数文件"改成"数行"（用户 2026-10-05 裁）：
    旧口径要求文件名能被 `<编号>-<谁>to<谁>.md` 认出来 ⇒ 改个名、少个字段就读成 0，
    读数被文件名的形状绑住。

    2026-11-22（B2b-2）：正文按角色分目录（`manuscripts/<角色>/<kind>-<编号>.md`），
    交接账本的新家是 `work/handoffs.jsonl`；旧的扁平交接 `.md`（`manuscripts/<编号>-<谁>to<谁>.md`）
    按业主裁定「旧工作区不必兼容」不再读、不再计入 —— 门必须逐字报「旧布局（不再支持）」
    并点名那一份，不许折成"没有交接"（这一条比旧的"另列一栏"更强）。
    """
    from agentflow import manuscripts as MS

    st, report = _good(tmp_path)
    assert "manuscript_rows" in CL.LEG_CHECK_KINDS, sorted(CL.LEG_CHECK_KINDS)
    _acceptance_checks(tmp_path, [{"id": "M1", "name": "交接手稿", "kind": "manuscript_rows",
                                   "min": 2}], st=st)
    # 旧布局：逐文件格式的交接 `.md` 落在 `manuscripts/` 根（B2b-2 之前的落点）。
    # 它必须被明确报成「旧布局（不再支持）」，并且一份都不算（got 仍是 0）。
    (tmp_path / "manuscripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "manuscripts" / "0009-DtoF.md").write_text(
        "# 0009｜D → F\n\n- 标题：旧的\n\n## 正文\n\n旧格式。\n", encoding="utf-8")

    before = _gate(st, report)
    before_row = before.readings["acceptance"]["rows"][0]
    assert before_row["got"] == 0, before_row
    before_note = str(before_row["detail"].get("note") or "")
    assert "旧布局（不再支持）" in before_note, before_row["detail"]
    assert "0009-DtoF.md" in before_note, before_row["detail"]

    MS.write(tmp_path, sender="D", recipient="F", summary="族证据",
             body="实验 0002 的族证据在 out/experiments/0002.log。\n")
    MS.write(tmp_path, sender="M", recipient="ALL", summary="本轮结论", body="见报告。\n")

    after = _gate(st, report)
    row = after.readings["acceptance"]["rows"][0]
    assert row["got"] == 2, row
    assert after.status["acceptance"] == "pass", after.to_dict()
    assert row["detail"]["authored_rows"] == [S.format_id(0), S.format_id(1)], row["detail"]
    # 账本的新家：读数只数 `work/handoffs.jsonl` 的行（`detail["rows"]` 就是账本行数）
    assert row["detail"]["ledger"] == "work/handoffs.jsonl", row["detail"]
    assert row["detail"]["rows"] == 2, row["detail"]
    # 旧布局那一份仍在盘上，但一行也不算：读数 2 不是 3；新账本在 ⇒ 门不再报旧布局
    assert (tmp_path / "manuscripts" / "0009-DtoF.md").is_file()
    assert "note" not in row["detail"], row["detail"]


def test_framework_derived_template_rows_do_not_count_as_handoffs(tmp_path: pathlib.Path):
    """判据（`draft/39` §6.49 的 D64，用户 2026-10-06 裁）：模板行不算交接。

    真机读数：T1–T5 五趟的账本 92 / 96 / 118 / 62 / 94 行里 100% 是框架派生的模板
    （`note` 写着「框架据动作结果派生」/「框架据派活派生」），`refs` 逐行全空 ——
    用户原话「handoffs 里面没有几条有效信息全在强调纪律」。读数不许再替噪声背书：
    自写的才计入，派生的另列一栏，而且一份自写的都没有时门要自己报。
    """
    from agentflow import manuscripts as MS

    st, report = _good(tmp_path)
    MS.write(tmp_path, sender="E", recipient="M", summary="list_experiments：ok",
             body="从 E 到 M 的模板行。\n",
             note="留痕来源：框架据动作结果派生（动作驱动的一趟没有 final 可填）")
    MS.write(tmp_path, sender="M", recipient="F", summary="派活留痕",
             body="从 M 到 F 的模板行。\n", note="留痕来源：框架据派活派生（模型这一句没填 notify）")
    # ①验收表里没写这一档 ⇒ 门自己报（这是"一份自写的都没有"的兜底读数）
    _acceptance_checks(tmp_path, [{"id": "P1", "name": "有稿件", "kind": "document_rows",
                                   "min": 1}], st=st)
    rep_auto = _gate(st, report)
    auto_detail = "；".join(f.detail for f in rep_auto.blockers if f.check == "acceptance")
    assert "全是框架派生的模板" in auto_detail and "refs" in auto_detail, auto_detail

    # ②写进验收表时由它自己那一行判：0 条 ⇒ 红，明细里派生的另列一栏
    _acceptance_checks(tmp_path, [{"id": "M1", "name": "交接手稿", "kind": "manuscript_rows",
                                   "min": 1}], st=st)
    rep = _gate(st, report)
    row = rep.readings["acceptance"]["rows"][0]
    assert row["got"] == 0 and row["ok"] is False, row
    assert row["detail"]["derived_rows"] == 2, row["detail"]

    # ③一份自写的（带编号）就够把这一档立起来
    MS.write(tmp_path, sender="D", recipient="F", summary="族证据在 exp:0001",
             body="实验 0001 的族证据在 out/experiments/0001.log。\n", refs=["exp:0001"])
    rep2 = _gate(st, report)
    row2 = rep2.readings["acceptance"]["rows"][0]
    assert row2["got"] == 1 and row2["ok"] is True, row2
    assert row2["detail"]["refs_ok"] == [S.format_id(2)], row2["detail"]


def test_a_row_missing_a_required_field_does_not_count(tmp_path: pathlib.Path):
    """负控（三态）：账本里有一行、但缺 `summary`（那一句话要进留言）⇒ 不算数并点名。"""
    import json as _json

    from agentflow import manuscripts as MS

    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [{"id": "M1", "name": "交接手稿", "kind": "manuscript_rows",
                                   "min": 1}], st=st)
    MS.write(tmp_path, sender="D", recipient="F", summary="完整的一份", body="正文。\n")
    # 手工追加一行"缺字段"的（模拟旧账本 / 手改过的账本）
    with MS.handoffs_path(tmp_path).open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(_json.dumps({"id": "0001", "sender": "D", "to": "F", "body": "没有一句话"},
                             ensure_ascii=False) + "\n")

    rep = _gate(st, report)
    row = rep.readings["acceptance"]["rows"][0]
    assert row["got"] == 1 and row["ok"] is True, row
    assert row["detail"]["rows"] == 2, row["detail"]
    assert row["detail"]["rows_missing_fields"] == [{"id": "0001", "missing": ["summary"]}], \
        row["detail"]


def test_a_broken_ledger_line_makes_the_reading_low_and_says_so(tmp_path: pathlib.Path):
    """负控（三态）：账本里有读不出来的行 ⇒ 读数偏低且明细里报出来（读不出不等于没有）。"""
    from agentflow import manuscripts as MS

    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [{"id": "M1", "name": "交接手稿", "kind": "manuscript_rows",
                                   "min": 1}], st=st)
    MS.write(tmp_path, sender="D", recipient="F", summary="好的一份", body="正文。\n")
    with MS.handoffs_path(tmp_path).open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("{这行不是 JSON\n")

    rep = _gate(st, report)
    row = rep.readings["acceptance"]["rows"][0]
    assert row["got"] == 1, row
    assert row["detail"]["unparsable_lines"], row["detail"]
    assert "读不出" in str(row["detail"].get("note") or ""), row["detail"]


# ============================================================ 「算或造」那一档（draft/39 §3.17）

def _statement(store: Store, stmt_id: str, **kw) -> None:
    """往 `statements` 里写一行（`bits` 是五元位记录，见 `draft/39` §3.14）。"""
    row = {"stmt_id": stmt_id, "origin": "own_result", "kind": "theorem",
           "statement_full": "设 G 是 m-正则图；则……", "created_at": TS, "created_by": "test",
           # `quote_verified=None` 时必须写 `quote_reason`（`Statement.validate` 的硬约束：
           # "没查"也要说清为什么还没查）—— 我方自产命题就是"没有外部引文要比对"。
           "quote_reason": "我方自产命题，没有外部引文要比对",
           # `origin=own_result` 必须有 `proof_text`（`Statement.validate`：自产命题没证明就入库
           # 等于把猜测抬成事实）—— 注意：它只是"这一行写了证明文字"这条老约束，
           # 五位里的第 2 位不看它（看 `bits.proof` + 证明过程的凭据）。
           "proof_text": "（逐步论证）"}
    row.update(kw)
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    sync_counters(store)


def test_the_reviewed_proof_leg_counts_our_own_proved_and_reviewed_statements(
        tmp_path: pathlib.Path):
    """`reviewed_proof_rows`：五位派生出「预备定理级 / 正式定理」的我方命题才算。

    非数值方向（分析/拓扑）的项目永远不会有数值实验那一行，`draft/39` §3.17 A5 把
    第二环节从「算并留下界」扩成「算或造」—— 这一档就是"造"那条腿的读数。

    声明了这一档（`reviewed_proof_rows`）之后，`draft/39` §6.49 八 第二条（D66 造半边）
    也跟着生效：「造」那一环要有一条台账里有稿/签关联的自产命题（业主 2026-11-17 语义
    纠正 —— 不再是 `derived_from` / `source_lit_id` 非空，见
    `test_the_construct_stage_needs_a_signed_manuscript_in_the_ledger`）。所以夹具里被
    计入的那条（`0001`）要在台账里真签一份（`issue_credential`：三行 v-review + 一份签
    文件），否则门会报「「造」那一环没有一份签过的稿」—— 那会把这一条要测的读数
    （`counted == 1`）盖掉。
    """
    def seed(s: Store) -> None:
        # ① 只有证明过程、没审过 ⇒ 还是"猜想"（第 2 位真、第 3 位空）
        _statement(s, "0000", proof_text="（逐步论证）",
                   bits={"proof": True, "evidence": {"proof_source": "own",
                                                     "proof_process": "（逐步论证）"}})
        # ② 有证明过程 + 审过 ⇒ 预备定理级 ⇒ 算一档（签在下面的台账里真写一份）
        _statement(s, "0001",
                   bits={"proof": True, "reviewed": True,
                         "evidence": {"proof_source": "own",
                                      "proof_process": "（逐步论证）",
                                      "reviewed_by": {"verification_id": "v-000001", "round": "V-0001",
                                                      "verdict": "no_defect"}}})
        # ③ 引用命题：凭文献代号进第 2+3 位 ⇒ 等级一样是预备定理级，但不算我方产出。
        #    D1（2026-10-22）：引用命题要拿到学分，必须带得出区间（空区间落
        #    `no_evidence`，等级就只剩"猜想"）—— 这里给一个真形状的区间。
        _statement(s, "0002", origin="external_lit", source_lit_id="0042",
                   quote_verified=True, quote_span="p1:norm[4:40]")
        # ④ 只有老字段（`evidence_kind=proof` + `proof_text`，schema 本来就逼着 `own_result`
        #    写证明文字），没有位记录 ⇒ 按五位全空算（自报不算凭据）—— 这正是这个模型
        #    要防的那一类假绿
        _statement(s, "0003", evidence_kind="proof")

    st = _project(tmp_path, seed=seed)
    # 「造」那一环的证据：`0001` 在台账里有一份签过的稿（真写口，不是行上自报）。
    from _credential_fixture import issue_credential

    issue_credential(tmp_path, proof_text="（逐步论证）", statement_id="0001")
    report = _write_report(tmp_path)
    _acceptance_checks(tmp_path, [{"id": "B2", "name": "造判决性证据",
                                   "kind": "reviewed_proof_rows", "min": 1}], st=st)
    rep = _gate(st, report)

    row = rep.readings["acceptance"]["rows"][0]
    assert row["got"] == 1, row
    assert rep.status["acceptance"] == "pass", rep.to_dict()
    assert row["detail"]["counted"][0]["stmt_id"] == "0001", row["detail"]
    assert row["detail"]["cited_skipped"] == 1, row["detail"]
    # 0000（只有证明过程、没审过）、0002（引用）与 0003（只有老字段）都停在"猜想"；
    # 0001（我方，算一档）是"预备定理级"。
    #
    # 2026-11-02（两阶段录入）改了这一格：引用命题的第 3 位降成占位签
    # （凭据是文献编号），于是 0002 不再到预备定理级 —— 它被跳过靠的是 `origin`，
    # 不再是等级（见 `closing._leg_reading` 里那一段注释）。
    assert row["detail"]["grades"] == {"conjecture": 3, "pre_theorem": 1}, row["detail"]


def test_the_grade_reading_comes_from_bits_from_row(tmp_path: pathlib.Path):
    """R3 读侧（`draft/57` 组 9）：等级只许来自 `bits_from_row` / `derive_grade` / 唯一读口。

    判据（AST）：`closing.py` 里读 `bits.get("grade")`（或 `x["grade"]`）的那个名字必须由
    `EB.bits_from_row(...)`（或 `derive_grade(...)`）赋值 —— 也就是说盘上那份
    `bits["grade"]` 只当缓存，读侧现算。

    2026-11-13：`errorstate.statement_refuted(...)` 也是合格来源 —— 它内部就是
    `bits_from_row` + `derive_grade` 现算，而且是"这条命题错没错"的唯一读口
    （业主：单一访问口）。这条判据仍然点名"直接读盘上 dict 的 grade"那种形态。

    负控（两份，缺一不可）：
    1. 「合成」：把一段"直接读盘上 dict 的 grade"的源码喂给同一个判据 ⇒ 必须报违规
       （这段判据自己也要能被证伪，不能只对真文件恒真）；
    2. 「真文件注入」（另做、见交付说明）：把 `closing.py` 那一行临时换成
       `str((r.get("bits") or {}).get("grade") or "")` ⇒ 本用例红，然后还原。
    """
    import ast
    import inspect

    src = inspect.getsource(CL)

    def _grade_reads(text: str) -> tuple[list[int], list[int]]:
        tree = ast.parse(text)
        ok_names: set[str] = set()
        ok_sources = ("bits_from_row", "derive_grade", "statement_refuted")
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                fn = node.value.func
                fname = (fn.attr if isinstance(fn, ast.Attribute)
                         else (fn.id if isinstance(fn, ast.Name) else ""))
                if fname in ok_sources:
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            ok_names.add(t.id)
        good: list[int] = []
        bad: list[int] = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get" and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "grade"):
                recv = node.func.value
                if isinstance(recv, ast.Name) and recv.id in ok_names:
                    good.append(node.lineno)
                else:
                    bad.append(node.lineno)
            if (isinstance(node, ast.Subscript)
                    and isinstance(getattr(node, "slice", None), ast.Constant)
                    and node.slice.value == "grade"):
                recv = node.value
                if isinstance(recv, ast.Name) and recv.id in ok_names:
                    good.append(node.lineno)
                else:
                    bad.append(node.lineno)
        return good, bad

    good, bad = _grade_reads(src)
    assert good, "没找到任何来自 bits_from_row 的 grade 读取 —— 判据自己接错了（不是通过）"
    assert bad == [], (
        f"closing.py 里有 {len(bad)} 处 grade 读取不是来自 bits_from_row/derive_grade："
        f"第 {bad} 行 —— 盘上存的等级只当缓存，读侧必须现算"
    )

    # 负控（合成）：直接读盘上 dict 的 grade ⇒ 判据必须报违规
    _good2, bad2 = _grade_reads(
        'def f(r):\n    grade = str((r.get("bits") or {}).get("grade") or "")\n    return grade\n')
    assert bad2, "判据对『直接读盘上的 grade』不报 —— 它是一条恒真判据"
    _good3, bad3 = _grade_reads('def f(r):\n    g = r["bits"]["grade"]\n    return g\n')
    assert bad3, "判据对下标式读 grade 不报 —— 漏了另一条入口"


def test_the_reviewed_proof_leg_separates_never_computed_from_low_grade(
        tmp_path: pathlib.Path):
    """R3 三态：`没有位记录`与`算了、只到 conjecture`必须分得开（都要有读数）。

    旧读数的病：两件事同形（都表现为"没被计入 `counted`"），于是"这一趟根本没算过
    五位"会被读成"算了、就是低档"。这一条要求逐档分母并列：
    `statements_without_bits` / `grades_with_bits` / `counted`。
    """
    def seed(s: Store) -> None:
        # ① 没有任何位记录（老数据 / 产出方这一趟没走过）
        _statement(s, "0000", bits=None)
        # ② 有位记录，但只到 conjecture（算了、就是低档）
        _statement(s, "0001", bits={"proof": True,
                                    "evidence": {"proof_source": "own",
                                                 "proof_process": "（逐步论证）"}})
        # ③ 有位记录，且我方到预备定理级（这一档要数的）
        _statement(s, "0002", bits={"proof": True, "reviewed": True,
                                    "evidence": {"proof_source": "own",
                                                 "proof_process": "（逐步论证）",
                                                 "reviewed_by": {"verification_id": "v-000001", "round": "V-0001",
                                                                 "verdict": "no_defect"}}})

    st = _project(tmp_path, seed=seed)
    report = _write_report(tmp_path)
    _acceptance_checks(tmp_path, [{"id": "B2", "name": "造判决性证据",
                                   "kind": "reviewed_proof_rows", "min": 1}], st=st)
    rep = _gate(st, report)

    d = rep.readings["acceptance"]["rows"][0]["detail"]
    assert d["statements"] == 3, d
    assert d["statements_without_bits"] == 1 and d["without_bits_ids"] == ["0000"], d
    assert d["statements_with_bits"] == 2, d
    # 负控：没有位记录的那一行「不许」被算进"算了之后落在哪一档"
    assert d["grades_with_bits"] == {"conjecture": 1, "pre_theorem": 1}, d
    # 兼容读数（全行，按"五位全空 ⇒ conjecture"）：无记录那一行确实落在 conjecture 里 ——
    # 这正是它必须与 `grades_with_bits` 并列给出的原因
    assert d["grades"] == {"conjecture": 2, "pre_theorem": 1}, d
    assert d["counted"] and d["counted"][0]["stmt_id"] == "0002", d
    note = str(d["note"])
    assert "没有位记录" in note and "算了、不够档" in note, note
    assert rep.readings["acceptance"]["rows"][0]["got"] == 1


def test_the_external_lit_grade_carries_a_readable_reason(tmp_path: pathlib.Path):
    """R3 第三条：`external_lit` 被跳过时要有「可读理由串」（不只是计数）。

    口径确认：这一档数的是"我方造出的判决性证据"；引用外部文献得来的高档
    「不算」（否则"引一篇别人的定理"就满足了"我们自己造"）。引用命题的承重
    归 `load_bearing` 那一格 —— 理由串必须把这两件事说清。
    """
    def seed(s: Store) -> None:
        # D1（2026-10-22）：引用命题要真的到「预备定理级」（这一档要跳过它），
        # 就得带得出区间 —— 空区间落 `no_evidence`，等级只剩"猜想"，于是它连
        # 「被跳过的引用命题」都算不上（那是另一种绿）。
        _statement(s, "0000", origin="external_lit", source_lit_id="0042",
                   quote_verified=True, quote_span="p1:norm[4:40]", proof_text="")
        _statement(s, "0001", bits={"proof": True, "reviewed": True,
                                    "evidence": {"proof_source": "own",
                                                 "proof_process": "（逐步论证）",
                                                 "reviewed_by": {"verification_id": "v-000001", "round": "V-0001",
                                                                 "verdict": "no_defect"}}})

    st = _project(tmp_path, seed=seed)
    report = _write_report(tmp_path)
    _acceptance_checks(tmp_path, [{"id": "B2", "name": "造判决性证据",
                                   "kind": "reviewed_proof_rows", "min": 1}], st=st)
    rep = _gate(st, report)

    d = rep.readings["acceptance"]["rows"][0]["detail"]
    assert d["cited_skipped"] == 1, d
    assert [r["stmt_id"] for r in d["cited_skipped_rows"]] == ["0000"], d
    reason = str(d["cited_skipped_reason"])
    assert "external_lit" in reason and "load_bearing" in reason, reason
    assert "我们自己造" in reason or "我方" in reason, reason
    # 被跳过的那一条「不许」进 `counted`（它进了 counted 就等于把别人的定理算成我们的）
    assert [c["stmt_id"] for c in d["counted"]] == ["0001"], d


def test_the_reviewed_proof_leg_goes_red_on_self_declared_proofs_alone(tmp_path: pathlib.Path):
    """负控：只有老字段（`evidence_kind=proof` + `proof_text`）而五位全空 ⇒ 这一档 0 条。

    没有这一条，`reviewed_proof_rows` 就退化成"台账里有没有写着 `evidence_kind=proof` 的行" ——
    而历史上正是那些老字段把"数值支持"读成了"已证明"。
    """
    def seed(s: Store) -> None:
        _statement(s, "0000", evidence_kind="proof")
        _statement(s, "0001", evidence_kind="cross_check")

    st = _project(tmp_path, seed=seed)
    report = _write_report(tmp_path)
    _acceptance_checks(tmp_path, [{"id": "B2", "name": "造判决性证据",
                                   "kind": "reviewed_proof_rows", "min": 1}], st=st)
    rep = _gate(st, report)

    row = rep.readings["acceptance"]["rows"][0]
    assert row["got"] == 0 and row["ok"] is False, row
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    assert "自报" in row["detail"]["note"], row["detail"]


def test_the_non_numeric_leg_satisfies_the_calculate_or_construct_stage(
        tmp_path: pathlib.Path, monkeypatch):
    """覆盖面：只写 `reviewed_proof_rows` 一行 ⇒ 「算或造」这一环节满足（非数值方向不被卡死）。

    改前那一组的成员只有数值/界三档 ⇒ 分析方向的项目那一格结构性恒空，
    无论做得多好都收不了工 —— 那是拿数值口径去卡一个不该用数值的方向（`draft/39` §3.17）。
    """
    def seed(s: Store) -> None:
        _statement(s, "0000", bits={"proof": True, "reviewed": True,
                                    "evidence": {"proof_source": "own",
                                                 "proof_process": "（逐步论证）",
                                                 "reviewed_by": {"verification_id": "v-000001", "round": "V-0001"}}})

    st = _project(tmp_path, seed=seed)
    report = _write_report(tmp_path)
    _as_research(st, monkeypatch)
    _acceptance_checks(tmp_path, [
        {"id": "R1", "name": "立题与检索", "kind": "research_question_rows", "min": 0},
        # 「检索（真的取回）」那一环（D60）：这一趟的结论来自证明过程，不依赖新检索。
        {"id": "R9", "name": "检索（真的取回）", "kind": "retrieval_ok_rows", "min": 1,
         "na": True, "note": "这一趟的结论由证明过程给出，不依赖新检索"},
        {"id": "R2", "name": "算或造", "kind": "reviewed_proof_rows", "min": 1},
        {"id": "R3", "name": "想", "kind": "conjecture_rows", "min": 0},
        {"id": "R4", "name": "交", "kind": "document_literature_citations", "min": 0},
        # 「看（关系分析）」那一环（D53）：这一趟走的是"造"那条腿，明说不用关系分析。
        {"id": "R5", "name": "看（关系分析）", "kind": "c_analysis_runs", "min": 1,
         "na": True, "note": "这一趟用证明过程收尾，不需要关系分析"},
        # 「攻（攻坚推进）」那一环（D59）：这一趟没有攻坚计划 ⇒ na + 理由。
        {"id": "R6", "name": "攻（攻坚推进）", "kind": "plan_progress_rows", "min": 1,
         "na": True, "note": "这一趟没有立过攻坚计划（结论由形式化给出）"},
        # 「交（手稿落盘）」那一环（D59）：夹具里 `documents` 1 行 ⇒ 真读数。
        {"id": "R7", "name": "交（手稿落盘）", "kind": "document_rows", "min": 1,
         "note": "夹具里有一份稿件"},
        # 「闭（请求闭环）」那一环（D56）：这一趟没提交过请求 ⇒ 上限 0 达标。
        {"id": "R8", "name": "闭（请求闭环）", "kind": "unfinished_request_rows", "min": 0,
         "note": "这一趟没有提交过检索请求"},
    ], st=st)
    rep = _gate(st, report)

    chain = rep.readings["acceptance"]["research_chain"]
    assert chain["groups"]["算或造"] == ["reviewed_proof_rows"], chain
    assert chain["missing"] == [], chain


def test_a_leg_that_has_no_object_on_disk_is_not_applicable_not_the_whole_cell(
        tmp_path: pathlib.Path):
    """CC-05（`draft/44` J-21）：这一档要的对象盘上没有 ⇒ 该行不适用，不是整格没查成。

    真机读数（T2 第 7 趟 `projects/p6i-research-from-zero`）：验收表里有一行在当时
    算不出来，旧口径下那一行抛 `ValueError` ⇒ 整格 `unknown`、`rows=0` —— 表里另外
    10 行本来算得出数，却连读数都没留下（改前实测：`acceptance=unknown`、
    `code=acceptance_leg_unreadable`、`rows=0`）。

    现在分成两件事：
    - 对象不在盘上（`LegNotApplicable`）⇒ 该行 `not_applicable`（既不是通过也不是失败），
      其余行照常判；
    - 台账读不到 / JSON 坏 / 词表外 ⇒ 仍然是"没查成"（整格 `unknown`，见下一条）。

    2026-12-01（C7）：原夹具用 `manuscript_edited` 造这一档，而那一档已删 ⇒ 改用
    `run_evidence_backed_rows`（这份底座成稿没引到数值/穷举实验 ⇒ `LegNotApplicable`）；
    "对象不在盘上"这条口径本身一个字没动。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "成稿的实验有台账背书", "kind": "run_evidence_backed_rows",
         "min": 1},
        {"id": "P2", "name": "交付物在不在", "kind": "document_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)

    reading = rep.readings["acceptance"]
    assert isinstance(reading, dict) and reading.get("rows"), reading
    assert [r["id"] for r in reading["rows"]] == ["P1", "P2"], reading["rows"]
    na_row = reading["rows"][0]
    assert na_row["not_applicable"] is True and na_row["ok"] is None, na_row
    assert "数值" in na_row["reason"] or "穷举" in na_row["reason"], na_row
    assert reading["rows_not_applicable"] == 1 and reading["rows_read"] == 1, reading
    assert reading["not_applicable_rows"] == ["P1"], reading
    # 其余行照常判 ⇒ 这一格由它们决定（不再因为一行算不出来就整格没查成）
    assert rep.status["acceptance"] == "pass", rep.to_dict()


def test_a_broken_ledger_still_makes_the_whole_cell_unknown(tmp_path: pathlib.Path):
    """三态分界（CC-05 的另一半）：读不到台账 ⇒ 整格 `unknown`（"没查成"）。

    "对象不在盘上 ⇒ 不适用"与"读不到 ⇒ 没查成"必须分得开：把后者也折成 `not_applicable`
    等于把"我们没读到"读成"这一档用不上"（最贵的方向）。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "引文逐条核过", "kind": "citation_records_vs_bibitems", "min": 1},
    ], st=st)

    class _Boom:
        root = st.root

        def rows(self, name):
            if name == "research_questions":       # 覆盖面那一格照常读（它不参与本条判据）
                return []
            raise OSError("表读不到（注入）")

    rep = CL.check_closing(_Boom(), project_dir=str(tmp_path), report_path=str(report),
                           checks=("acceptance",))
    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    reading = rep.readings["acceptance"]
    # CC-02：这一行落 `unreadable`（好行的读数照留），整格仍 `unknown`
    # （"读不到台账"不许折成 `not_applicable`，也不许折成 `pass`）。
    assert reading["rows_unreadable"] == 1, reading
    assert reading["unreadable_rows"][0]["code"] == "acceptance_leg_unreadable", reading
    detail = reading["unreadable_rows"][0]["reason"]
    assert "OSError" in detail, detail
    codes = [f.code for f in rep.findings if f.code.startswith("acceptance")]
    assert codes == ["acceptance_leg_unreadable", "acceptance_rows_unreadable"], codes
    # 反真空：它不是 `not_applicable`（那是"这一档要的对象盘上没有"那一档）
    assert reading["rows_not_applicable"] == 0, reading
    assert reading["rows"][0]["state"] == "unreadable", reading["rows"][0]


def test_the_row_state_judge_has_exactly_one_definition():
    """CC-02：行状态判据只有一处定义，四种状态各自可判，老读数行也读得对。

    为什么单列（主控裁定边界 5："一处定义、两处用，改一次两处同时正确"）：
    行循环产出 `state`，四条自动分支的守卫（E-04a）与覆盖率消费它 ——
    分别写两份就是"各修一半"。这条测试既钉住四种状态的语义，也把这两个入口
    直接调一次。
    """
    rows = [
        {"kind": "a", "state": "computed", "got": 1, "ok": True},
        {"kind": "b", "na": True, "state": "na", "got": None, "ok": True},
        {"kind": "c", "state": "unreadable", "ok": None},
        {"kind": "d", "state": "not_applicable", "ok": None},
        {"kind": "a", "na": True, "state": "na", "got": None, "ok": True},
    ]
    assert CL.acceptance_row_state(rows[0]) == "computed"
    assert CL.acceptance_row_state(rows[1]) == "na"
    assert CL.acceptance_row_state(rows[2]) == "unreadable"
    assert CL.acceptance_row_state(rows[3]) == "not_applicable"
    # 老读数行（没有 `state` 键）按旧语义推 —— 204 行历史读数与手写的行对象都读得对
    assert CL.acceptance_row_state({"kind": "x", "got": 1, "ok": True}) == "computed"
    assert CL.acceptance_row_state({"kind": "x", "na": True}) == "na"
    assert CL.acceptance_row_state({"kind": "x", "not_applicable": True}) == "not_applicable"
    # 只有 `computed` 算"这一档被算过"（`na`/`not_applicable`/`unreadable` 都不算）
    assert CL.acceptance_kinds_with_state(rows, "computed") == {"a"}
    assert CL.acceptance_kinds_with_state(rows, "na") == {"a", "b"}
    assert CL.acceptance_kinds_with_state(rows, "unreadable") == {"c"}
    assert CL.acceptance_kinds_with_state(rows, "not_applicable") == {"d"}
    # 一处定义：定义点各只有一个（分叉会让守卫与行循环各读一套）
    import inspect

    src = inspect.getsource(CL)
    assert src.count("def acceptance_row_state(") == 1, "行状态判据被定义了不止一处"
    assert src.count("def acceptance_kinds_with_state(") == 1, "状态到 kind 的取值被定义了不止一处"


def test_a_row_level_defect_does_not_take_the_whole_table_down(tmp_path: pathlib.Path):
    """CC-02（`draft/52` 裁定 (a)）：行级读不懂只废那一行，好行的读数照留。

    三种形态一起钉（都是"顶层读得出来、行里坏了"）：

    - 一行不是对象；② 词表外 `kind`；③ `na` 无理由。
    改前它们都让整格 `unknown` 且 `rows=0`（好行的读数一起丢 —— 那正是 CC-05
    刚修掉的反向错误）。改后：好行 `state="computed"` 且 `got/ok` 真实、
    坏行 `state="unreadable"`、整格 `unknown`（绝不 `pass`）。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "交付物在不在", "kind": "document_rows", "min": 1},
        {"id": "P2", "name": "我编的档", "kind": "render_anchor_consistent", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    acc = rep.readings["acceptance"]
    assert [r["state"] for r in acc["rows"]] == ["computed", "unreadable"], acc["rows"]
    good = acc["rows"][0]
    assert good["got"] == 1 and good["ok"] is True, good
    # 好行的读数与"表里只有它"时逐字相同（坏行不许影响它）
    only_good = CL.check_closing(Store(tmp_path), project_dir=str(tmp_path),
                                 checks=("acceptance",))
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "交付物在不在", "kind": "document_rows", "min": 1},
    ], st=st)
    rep2 = _gate(st, report)
    assert rep2.status["acceptance"] == "pass", rep2.to_dict()
    row_only = rep2.readings["acceptance"]["rows"][0]
    assert {k: good[k] for k in ("id", "kind", "got", "ok", "min", "max")} == \
        {k: row_only[k] for k in ("id", "kind", "got", "ok", "min", "max")}, (good, row_only)
    assert good["detail"] == row_only["detail"], (good["detail"], row_only["detail"])
    assert only_good is not None


def test_a_bad_threshold_type_does_not_crash_the_gate(tmp_path: pathlib.Path):
    """CC-02：`min`/`max` 不是整数 ⇒ 那一行 `unreadable`，门不许崩。

    改前必红（门崩）：`int(row.get("min") or 0)` 对 `"abc"` 抛 `ValueError`、
    对 `{}` 抛 `TypeError`，异常直接穿出 `check_closing` —— 整个收工门报不出来。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "交付物在不在", "kind": "document_rows", "min": 1},
        {"id": "P2", "name": "坏阈值", "kind": "document_rows", "min": "abc"},
    ], st=st)
    rep = _gate(st, report)                      # 不抛就是这一条的一半
    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    acc = rep.readings["acceptance"]
    assert acc["rows_unreadable"] == 1, acc
    assert "不是整数" in acc["unreadable_rows"][0]["reason"], acc["unreadable_rows"]
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "交付物在不在", "kind": "document_rows", "min": 1},
        {"id": "P2", "name": "坏上限", "kind": "document_rows", "min": 1, "max": {}},
    ], st=st)
    rep2 = _gate(st, report)
    assert rep2.status["acceptance"] == "unknown", rep2.to_dict()
    assert rep2.readings["acceptance"]["rows_unreadable"] == 1, rep2.readings["acceptance"]


def test_a_non_boolean_na_is_not_silently_judged_as_a_normal_row(tmp_path: pathlib.Path):
    """CC-02：`"na": "true"`（非布尔）⇒ 该行 `unreadable`、整格 `unknown`。

    改前必红（假绿方向，最值钱的一条）：旧口径只认 `is True`，于是
    `"na": "true"` 被当普通行判 —— `na` 的语义被静默丢掉（既不生效也不报错），
    整格还能读成 `pass`。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "交付物在不在", "kind": "document_rows", "min": 1},
        {"id": "P2", "name": "想写 na 但写错了类型", "kind": "document_rows", "na": "true"},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    acc = rep.readings["acceptance"]
    assert acc["rows_unreadable"] == 1, acc
    assert "na" in acc["unreadable_rows"][0]["reason"], acc["unreadable_rows"]
    assert "布尔" in acc["unreadable_rows"][0]["reason"], acc["unreadable_rows"]


def test_a_missing_or_duplicate_id_is_reported(tmp_path: pathlib.Path):
    """CC-02：`id` 缺失 / 重复 ⇒ 该行 `unreadable` + 读数 `duplicate_ids`。

    为什么这条重要：`id` 是人与表对上那一行的唯一把手。改前 `id` 缺失的读数在
    报告里显示成空串、重复 id 一个字都不报 —— 读数与人对不上，而门照样绿。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"name": "没有 id", "kind": "document_rows", "min": 1},
        {"id": "P1", "name": "交付物在不在", "kind": "document_rows", "min": 1},
        {"id": "P1", "name": "重复 id", "kind": "document_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    acc = rep.readings["acceptance"]
    assert acc["rows_unreadable"] == 2, acc
    assert acc["duplicate_ids"] == ["P1"], acc
    assert [r["state"] for r in acc["rows"]] == ["unreadable", "computed", "unreadable"], \
        acc["rows"]


def test_a_leg_unreadable_row_does_not_silence_an_automatic_branch(tmp_path: pathlib.Path):
    """CC-02 × E-04a（一处定义，两处用）：`unreadable` 行不算 `computed_kinds`。

    形态：表里给 `reviewed_current_rows` 写一行坏行（非布尔 `na`），
    而那一档的自动分支（"现行版没有被审校记录钉住"）必须照旧报出来 ——
    如果守卫用"表里有没有这个 kind"或把 `unreadable` 也算 `computed`，
    一行坏行就能关掉分支（那正是 E-04a 治的洞换了入口）。
    """
    st, report = _good(tmp_path)
    _accepted_doc(st)
    _revise_after_signoff(st)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "稿件有裁决", "kind": "reviewed_documents", "min": 1},
        {"id": "P2", "name": "坏行", "kind": "reviewed_current_rows", "na": "true"},
    ], st=st)
    rep = _gate(st, report)
    acc = rep.readings["acceptance"]
    assert acc["na_only_branch_kinds"] == [], acc
    detail = "；".join(f.detail for f in rep.blockers if f.check == "acceptance")
    assert "现行版本没有被审校记录钉住的稿件" in detail, detail
    assert rep.status["acceptance"] == "fail", rep.to_dict()

    # 同一份表里把坏行改成合法的 `na` + 理由 ⇒ 分支仍然报（E-04a 的语义不变）
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "稿件有裁决", "kind": "reviewed_documents", "min": 1},
        {"id": "P2", "name": "现行版复核", "kind": "reviewed_current_rows",
         "na": True, "note": "同事说这一版不用复核"},
    ], st=st)
    rep2 = _gate(st, report)
    assert rep2.readings["acceptance"]["na_only_branch_kinds"] == ["reviewed_current_rows"], \
        rep2.readings["acceptance"]
    detail2 = "；".join(f.detail for f in rep2.blockers if f.check == "acceptance")
    assert "现行版本没有被审校记录钉住的稿件" in detail2, detail2


def test_a_self_invented_kind_says_it_takes_the_whole_table_down(tmp_path: pathlib.Path):
    """判据（D35 的另一半 + CC-02）：自造 `kind` 让整格不通过，但读数逐行留下。

    口径沿革：旧措辞是"一个 kind 不认识 ⇒ 整张表都判没查成"（读数一起没了）。
    CC-02（`draft/52` 裁定 (a)）之后：这一行 `unreadable`、其余行照常判、
    整格 `unknown`（绝不 `pass`）—— 威慑不变（门照样过不去），连坐去掉。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "我编的档", "kind": "render_anchor_consistent", "min": 1},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    acc = rep.readings["acceptance"]
    assert acc["rows_unreadable"] == 1, acc
    assert "受控词表" in acc["unreadable_rows"][0]["reason"], acc["unreadable_rows"]
    assert "整张表" not in "".join(f.detail for f in rep.findings), \
        "读数里不该再出现『整张表都没查成』那句旧措辞（口径已改成行级）"


# ============================================================ `na` 行（D49）


def test_an_na_row_counts_as_marked_and_leaves_a_reading(tmp_path: pathlib.Path, monkeypatch):
    """判据（`draft/39` §6.39 的 D49）：某一档对这个项目天然不适用时，`na` 要能写成读数。

    真机读数（T4 第 1 趟 `projects/p7-open-questions`）：那是一趟调查任务
    （"调查…开放问题，交付一份清单"），它天然没有"算或造"那一步 —— M 按纪律如实写了 0
    （红得精确），可那份诚实没有出口：政策里提过 `na` 这个词，实现里只认 `got >= min`，
    于是"这一档不适用"只能被读成"没做"。
    三态：`na` ≠ 通过 ≠ 失败 —— 读数里要能看见这一行是 `na`、理由是什么。
    """
    st, report = _good(tmp_path)
    _as_research(st, monkeypatch)
    _acceptance_checks(tmp_path, [
        {"id": "A1", "name": "立题与检索", "kind": "research_question_rows", "min": 1},
        {"id": "A2", "name": "算或造", "kind": "numeric_experiment_rows", "min": 1,
         "na": True, "note": "这是调查型任务（交付清单），没有数值/构造那一步"},
        {"id": "A3", "name": "想", "kind": "conjecture_rows", "min": 1,
         "na": True, "note": "同上：调查不产出猜想"},
        # 「检索（真的取回）」与「攻（攻坚推进）」两环（D59/D60）在这一趟不适用 ⇒ na + 理由。
        {"id": "A7", "name": "检索（真的取回）", "kind": "retrieval_ok_rows", "min": 1,
         "na": True, "note": "这一趟的结论由夹具给出，不依赖新检索"},
        {"id": "A8", "name": "攻（攻坚推进）", "kind": "plan_progress_rows", "min": 1,
         "na": True, "note": "这一趟没有立过攻坚计划"},
        # 「交」那一档要有真读数（覆盖面要求八环节各有其行；`na` 只用来标不适用，
        # 不许把整张表都变成 na）
        {"id": "A4", "name": "交（有证据支撑的断言）", "kind": "supported_claims", "min": 1},
        {"id": "A5", "name": "看（关系分析）", "kind": "c_analysis_runs", "min": 1,
         "na": True, "note": "这条腿用证明过程收尾，不需要关系分析"},
        # 「闭（请求闭环）」（D56）：这一趟没提交过请求 ⇒ 上限 0 达标（真读数，不是 na）。
        {"id": "A6", "name": "闭（请求闭环）", "kind": "unfinished_request_rows", "min": 0,
         "note": "这一趟没有提交过检索请求"},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "pass", rep.to_dict()
    rows = {r["id"]: r for r in rep.readings["acceptance"]["rows"]}
    assert rows["A2"]["na"] is True and rows["A2"]["got"] is None, rows["A2"]
    assert "调查型任务" in rows["A2"]["note"], rows["A2"]
    chain = rep.readings["acceptance"]["research_chain"]
    assert chain["na_groups"]["算或造"], chain
    assert chain["missing"] == [], chain


def test_an_na_row_without_a_reason_is_not_checked(tmp_path: pathlib.Path):
    """负控：`na` 不写理由 ⇒ 这一行读不懂（`na` 不是"跳过"的快捷键）。

    CC-02 之后它是行级的：该行 `unreadable`、整格 `unknown`（绝不 `pass`）。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "某档", "kind": "numeric_experiment_rows", "min": 1, "na": True},
        {"id": "P2", "name": "交付物在不在", "kind": "document_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "unknown", rep.to_dict()
    acc = rep.readings["acceptance"]
    assert acc["rows_unreadable"] == 1, acc
    row = acc["unreadable_rows"][0]
    assert row["code"] == "acceptance_na_without_reason", row
    assert "理由" in row["reason"], row
    # 好行的读数照留（不是整格没读数）
    assert [r["state"] for r in acc["rows"]] == ["unreadable", "computed"], acc["rows"]


def test_a_table_of_nothing_but_na_is_refused(tmp_path: pathlib.Path):
    """负控：整张表全是 `na` ⇒ 红（一张全 na 的验收表等于没有验收表）。"""
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "某档", "kind": "numeric_experiment_rows", "min": 1,
         "na": True, "note": "不适用"},
        {"id": "P2", "name": "另一档", "kind": "conjecture_rows", "min": 1,
         "na": True, "note": "也不适用"},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "fail", rep.to_dict()
    assert [f.code for f in rep.blockers] == ["acceptance_all_na"], rep.to_dict()


def test_the_c_analysis_kind_counts_the_reports_c_really_landed(
        tmp_path: pathlib.Path, monkeypatch):
    """判据（审计 `temp/audit-mabc/REPORT.md` §4.4 的 C-5）：`c_analysis_runs` 数的是
    `analysis_reports` 的行（与 C 的 `persist()` 同源），不是 `tasks` 里 role=C 的行。

    为什么改（2026-12-11）：改前这一档数任务行，而它自己的 note 还写着「C 的动作产物
    是它的返回值、不落台账」—— 两处都与实现相反：C 的每个 ok 动作都会 `persist()`
    一行（`agent_c/core.py` 的 `_report` → `agent_c/_support.py` 的 `persist`）。
    两条口径分叉的现场就是 `pipeline` 的 replay：它按 `report_id` 直接读
    `analysis_reports` 交给 D，不召唤 C、不写 role=C 的 tasks 行 ⇒ 报告有、
    这一档读 0（`pipeline.py`）。

    两端：
    - 正控：3 份报告 + 2 行跑过的 C 任务 ⇒ 读数 3（任务行不许把它撑大；把它抬到 6 行
      仍是 3 —— 读数不是 tasks）；
    - 反真空：只有 2 行跑过的 C 任务、0 份报告 ⇒ 读数 0（把读口换回 `tasks`，
      这里会得到 2 ⇒ 这一条红）。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    real_rows = st.rows
    reports = [{"report_id": f"report-{i:04d}", "kind": kind}
               for i, kind in enumerate(("hottest", "gaps", "proof_chain"))]
    tasks = [
        {"task_id": "t-1", "role": "C", "action": "hottest", "status": "done"},
        {"task_id": "t-2", "role": "C", "action": "gaps", "status": "failed"},
        {"task_id": "t-3", "role": "D", "action": "propose_question", "status": "done"},
    ]

    def _rows(table):
        if table == "analysis_reports":
            return reports
        return tasks if table == "tasks" else real_rows(table)

    monkeypatch.setattr(st, "rows", _rows)
    got, detail = CL._leg_reading(st, "c_analysis_runs", tmp_path)
    assert got == 3, detail
    assert detail["analysis_reports"] == 3, detail
    assert detail["report_kinds"] == ["gaps", "hottest", "proof_chain"], detail
    # 另一个问题（派没派 C）的读数在 detail 里，且不进这一档的数。
    assert detail["c_tasks_ran"] == 2, detail
    assert [t["action"] for t in detail["c_tasks"]] == ["hottest", "gaps"], detail

    # 任务行多一行跑过的 C ⇒ 这一档仍是 3：读数不是 tasks。
    many = tasks + [{"task_id": "t-4", "role": "C", "action": "cold",
                     "status": "done"}]
    monkeypatch.setattr(
        st, "rows",
        lambda table: (many if table == "tasks"
                       else (reports if table == "analysis_reports"
                             else real_rows(table))))
    got2, detail2 = CL._leg_reading(st, "c_analysis_runs", tmp_path)
    assert got2 == 3, detail2
    assert detail2["c_tasks_ran"] == 3, detail2

    # 反真空：派过 C、而一份报告都没落 ⇒ 0（读口换回 tasks 时这里是 3）。
    monkeypatch.setattr(
        st, "rows",
        lambda table: (tasks if table == "tasks"
                       else ([] if table == "analysis_reports"
                             else real_rows(table))))
    got3, detail3 = CL._leg_reading(st, "c_analysis_runs", tmp_path)
    assert got3 == 0, detail3
    assert "0 只表示" in detail3["note"], detail3


# ============================================================ 手稿成体与引文对得上（D61/D62/D63）


def _doc_with(store: Store, *, doc_id: str, claims: list[dict],
              sections: list[dict] | None):
    """落一份稿件（`sections` 给了就带上；`None` = 清单型交付，不带 sections）。"""
    row: dict = {"doc_id": doc_id, "kind": "survey", "title": "稿", "status": "draft",
                 "claims": claims, "created_at": TS}
    if sections is not None:
        row["sections"] = sections
    with store.tx("documents", actor="test") as tx:
        tx.upsert("documents", row)
    sync_counters(store)
    return row


def test_the_citation_fit_check_catches_swapped_and_irrelevant_citations(tmp_path: pathlib.Path):
    """判据（`draft/39` §6.48 的 D61/D62）：断言与它引的证据说的是不是同一件事（确定性）。

    真机读数（T5 第 7 趟 `p8g-fermat-shorter-proof`）——三条断言，三处都躲过了旧读数：
    claim-2（n=3，界 2000）引 `exp:0000`（n=4，界 1000）、claim-3（n=4，界 1000）引
    `exp:0001`（n=3，界 2000）两条互换；claim-1（Wiles 证明的三条承重腿）引的
    `lit:0000` 是「PRIMES is in P」（AKS 素性检验）。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    # 两条实验：exp:0000 = n=4/界 1000、exp:0001 = n=3/界 2000（与真机同形的穷举行）
    _numeric_experiment(st, eid="0000",
                        claim="No solution to a^4+b^4=c^4 with a,b,c <= 1000",
                        search_bound={"exponents": [4], "n": 1000})
    _numeric_experiment(st, eid="0001",
                        claim="No solution to a^3+b^3=c^3 with a,b,c <= 2000",
                        search_bound={"exponents": [3], "n": 2000})
    with st.tx("literature", actor="test") as tx:
        tx.upsert("literature", S.Literature(lit_id="0000", title="PRIMES is in P", type="J",
                                             path=entry_name("a.pdf", "AKS primality test."),
                                             summary="AKS primality test.").to_dict())
    with st.tx("literature", actor="test") as tx:
        tx.upsert("literature", S.Literature(
            lit_id="0001", title="Fermat's Last Theorem for regular primes", type="J",
            path=entry_name("b.pdf", "Kummer's approach via regular primes."),
            summary="Kummer's approach via regular primes.").to_dict())
    _doc_with(st, doc_id="0009", sections=None, claims=[
        {"claim_id": "c1", "evidence_kind": "heuristic", "section": "s",
         "text": "The Wiles-Taylor proof of Fermat's Last Theorem proceeds through the Frey "
                 "curve construction and Ribet's level-lowering theorem.",
         "citations": ["lit:0000"]},                    # 跑题：AKS 素性检验
        {"claim_id": "c2", "evidence_kind": "cross_check", "section": "s",
         "disclaimer": "数值交叉验证，不构成证明",
         "text": "No solution to a^3+b^3=c^3 with a,b,c <= 2000.",
         "citations": ["exp:0000"]},                    # 互换：0000 是 n=4/界 1000
        {"claim_id": "c3", "evidence_kind": "cross_check", "section": "s",
         "disclaimer": "数值交叉验证，不构成证明",
         "text": "No solution to a^3+b^3=c^3 with a,b,c <= 2000.",
         "citations": ["exp:0001"]},                    # 这一条对得上
    ])

    fit = CL.citation_fit(st)
    verdicts = {(c["doc_id"], c["claim_id"]): c["verdict"] for c in fit["claims"]}
    assert verdicts[("0009", "c2")] == "mismatch", fit
    assert verdicts[("0009", "c3")] == "fit", fit
    assert verdicts[("0009", "c1")] == "mismatch", fit
    # 三态：判不了的那一条记 unjudged（不冒充通过）
    got, detail = CL._leg_reading(st, "claim_evidence_fit_rows", tmp_path)
    assert detail["implicit_min"] == fit["judged"], detail
    assert got == fit["fit"], detail


def test_a_hollow_manuscript_is_not_a_manuscript(tmp_path: pathlib.Path):
    """判据（`draft/39` §6.48 的 D63）：有 sections 却每节都空的稿件是骨架，不是手稿。

    真机读数（T5 第 7 趟 `p8g`）：那份 survey 的三节 body 全是空串，
    而 `document_rows` 与 `document_literature_citations` 都绿。
    """
    from agentflow import closing as CL

    st, report = _good(tmp_path)
    _doc_with(st, doc_id="0009", claims=[
        {"claim_id": "c1", "evidence_kind": "heuristic", "section": "s",
         "text": "一份只有标题的稿子", "citations": ["exp:0001"]}],
        sections=[{"heading": "1. Intro", "body": ""}, {"heading": "2. Open", "body": "   "}])
    got, detail = CL._leg_reading(st, "document_body_rows", tmp_path)
    assert got == 0, detail
    assert detail["empty_section_docs"], detail
    assert detail["implicit_min"] == 1, detail

    # 有正文之后这一档成立
    with st.tx("documents", actor="test") as tx:
        row = dict(tx.rows("documents")[-1])
        row["sections"] = [{"heading": "1. Intro", "body": "这一段是正文。"}]
        tx.upsert("documents", row)
    got2, _ = CL._leg_reading(st, "document_body_rows", tmp_path)
    assert got2 == 1, "每节都有正文 ⇒ 这一档成立"

    # 门在自己报：验收表里没写这一档时，空壳稿件让 acceptance 红
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "有稿件", "kind": "document_rows", "min": 1},
    ], st=st)
    with st.tx("documents", actor="test") as tx:
        row = dict(tx.rows("documents")[-1])
        row["sections"] = [{"heading": "1. Intro", "body": ""}]
        tx.upsert("documents", row)
    rep = _gate(st, report)
    detail_txt = "；".join(f.detail for f in rep.blockers if f.check == "acceptance")
    assert "只有骨架、没有正文" in detail_txt, detail_txt


def test_the_document_claim_kind_needs_one_claim_per_question(tmp_path: pathlib.Path,
                                                              monkeypatch):
    """判据（D63）：手稿里带引文的断言条数不少于研究问题条数（阈值随台账走）。

    `document_rows` 问"那份东西在不在"，这一档问"它有没有把立起来的问题说进去"。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    _as_research(st, monkeypatch)          # 1 条研究问题
    got, detail = CL._leg_reading(st, "document_claim_rows", tmp_path)
    assert got == 1 and detail["implicit_min"] == 1, detail

    real_rows = st.rows
    questions = [{"question_id": f"q-{i}", "question": "why?", "status": "open"}
                 for i in range(3)]
    monkeypatch.setattr(st, "rows", lambda table: (
        questions if table == "research_questions" else real_rows(table)))
    got2, detail2 = CL._leg_reading(st, "document_claim_rows", tmp_path)
    assert got2 == 1 and detail2["implicit_min"] == 3, detail2


# ============================================================ 交付物与检索那一腿（D59/D60）


def test_the_document_rows_kind_counts_the_deliverable_itself(tmp_path: pathlib.Path):
    """判据（`draft/39` §6.47 的 D59）：这一档数的是"任务说要交的那份东西在不在"。

    真机读数（T5 第 6 趟 `p8f-fermat-shorter-proof`）：任务原话是「交付进展手稿与说明」，
    而盘上 `documents` 0 行；`substance` 那一格照样绿（它只看五张表里有没有非空的，
    `relations` 47 行就够），于是"没有稿子"这件事只有这一档能说。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    got, detail = CL._leg_reading(st, "document_rows", tmp_path)
    assert got == 1 and detail["with_claims"] == 1, detail
    assert detail["ids"] == ["0001"], detail

    # 负控：一份稿件都没有 ⇒ 0（这一档就是"交付物本身在不在"）
    real_rows = st.rows
    st.rows = lambda table: ([] if table == "documents" else real_rows(table))  # type: ignore[method-assign]
    got2, detail2 = CL._leg_reading(st, "document_rows", tmp_path)
    assert got2 == 0, detail2
    assert "交付物本身在不在" in detail2["note"], detail2


def test_the_retrieval_ok_kind_needs_one_success_per_question(
        tmp_path: pathlib.Path, monkeypatch):
    """判据（`draft/39` §6.47 的 D60）：这一档数的是真的取回的次数，阈值由问题数算出来。

    真机读数（T5 第 6 趟 `p8f`）：4 次检索 2 次 `no_results`（题面式说法、没换规范术语重查），
    `literature` 8 行；M 自己在报告的「未决问题」第 6 条里写着「未按纪律用规范术语再查一轮」。
    「查过」与「查到了」必须分开：`retrieval_attempts` 把 `no_results` 也算进去。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    real_rows = st.rows
    reqs = [
        {"request_id": "r-1", "topic": "short proof of Fermat's Last Theorem",
         "done": True, "outcome": "all_rejected"},
        {"request_id": "r-2", "topic": "Kummer regular primes Fermat", "done": True,
         "outcome": "ok", "result_lit_ids": ["0000"]},
    ]
    questions = [{"question_id": f"q-{i}", "question": "why?", "status": "open"}
                 for i in range(3)]
    monkeypatch.setattr(st, "rows", lambda table: (
        reqs if table == "search_requests"
        else questions if table == "research_questions" else real_rows(table)))
    got, detail = CL._leg_reading(st, "retrieval_ok_rows", tmp_path)
    assert got == 1, detail
    # 3 个问题 ⇒ 至少 3 次成功取回；`all_rejected` 的那条进明细、不进这一档的分子
    assert detail["implicit_min"] == 3, detail
    assert detail["all_rejected"] == 1 and detail["all_rejected_topics"], detail

    # 负控：把问题减到 1 条 ⇒ 同一个读数就成立了（阈值随台账长，不是我拍的数）
    monkeypatch.setattr(st, "rows", lambda table: (
        reqs if table == "search_requests"
        else questions[:1] if table == "research_questions" else real_rows(table)))
    got2, detail2 = CL._leg_reading(st, "retrieval_ok_rows", tmp_path)
    assert got2 == 1 and detail2["implicit_min"] == 1, detail2


def test_a_stage_cannot_be_covered_by_a_reading_about_something_else(
        tmp_path: pathlib.Path, monkeypatch):
    """判据（D59 的核心）：用 `plan_progress_rows`（F 的计划推进）顶不了「交」那一环。

    改前「交」那一环的成员里有 `plan_progress_rows` ⇒ 一份稿子都没有的交付照样"覆盖"了
    「交」，而任务原文说的正是"交付进展手稿"。现在 F 的推进归「攻」，「交」只认
    必须在稿件里才成立的档。
    """
    from agentflow import closing as CL

    st, report = _good(tmp_path)
    _as_research(st, monkeypatch)
    _acceptance_checks(tmp_path, [
        {"id": "R1", "name": "立题", "kind": "research_question_rows", "min": 1},
        {"id": "R2", "name": "检索", "kind": "retrieval_ok_rows", "na": True,
         "note": "这一趟的结论不依赖新检索（探针用夹具）"},
        {"id": "R3", "name": "算或造", "kind": "search_frontier_rows", "min": 1},
        {"id": "R4", "name": "想", "kind": "conjecture_rows", "na": True,
         "note": "夹具不产出猜想"},
        {"id": "R5", "name": "看", "kind": "c_analysis_runs", "na": True,
         "note": "夹具不跑关系分析"},
        # 就是这一行：M 在真机上把 F 的计划推进填进了「交」。
        {"id": "R6", "name": "交（计划推进）", "kind": "plan_progress_rows", "min": 1},
        {"id": "R8", "name": "闭", "kind": "unfinished_request_rows", "max": 0},
    ], st=st)
    rep = _gate(st, report)

    chain = rep.readings["acceptance"]["research_chain"]
    assert any("交（手稿落盘）" in m for m in chain["missing"]), chain
    assert chain["groups"]["攻（攻坚推进）"] == ["plan_progress_rows"], chain
    detail = "；".join(f.detail for f in rep.blockers if f.check == "acceptance")
    assert "交（手稿落盘）" in detail, detail


# ==================================================== 「攻」只认真推进（2026-10-19）
def test_a_planned_but_unadvanced_attack_can_never_pass_the_attack_cell(
        tmp_path: pathlib.Path):
    """负控（2026-10-19）：「立过项」不许让「攻（攻坚推进）」那一格变绿。

    改前的缺陷（根因在 `closing.RESEARCH_CHAIN_GROUPS`）：`attack_plan_rows`（立项计数）与
    `plan_progress_rows`（真推进计数）此前同属「攻」那一格的成员 ⇒ 验收表写一行
    `attack_plan_rows: min 1` 就够了：只要立过项，那一格就 pass —— 而盘上的计划可以一步没动
    （`history` 空 / 全 `no_change`；真机 `projects/mp1` 的 `000000` 就是 1 轮 `no_change`）。

    现在：① `attack_plan_rows` 是 informational：读数照出（`got` = 立项数）、`ok=None`、
    `state="informational"`，不进研究链覆盖面；② 「攻」那一环只认 `plan_progress_rows` ⇒ 只写立项
    那一行 ⇒ 那一环算「一行都没有」⇒ 整格 `fail`（不是 `unknown`，也不是 `pass`）；③ 两侧都测：
    同一张表把那一行换成 `plan_progress_rows`（底座里那份计划真的推进过一轮）⇒ `pass` ——
    判据不是"恒红"。"""
    from agentflow import closing as CL

    st, report, root = _research_ready(tmp_path)
    # 0) 底座本来是通过的（这一条是"改一行就红"的负控，不是"什么都过不了"）
    base = _gate(st, report)
    assert base.status["acceptance"] == "pass", _acc_detail(base)

    # 1) 把「攻」那一行换成立项计数（改前那一条绕过法）⇒ 那一格不再能 pass
    cover = [dict(r) for r in _RESEARCH_COVER]
    for r in cover:
        if r["id"] == "R6":
            r.update({"kind": "attack_plan_rows", "min": 1,
                      "name": "攻（攻坚推进）· 立项数"})
    _acceptance_checks(root, cover, st=st)
    bad = _gate(st, report)
    assert bad.status["acceptance"] == "fail", bad.to_dict()
    chain = bad.readings["acceptance"]["research_chain"]
    assert any("攻（攻坚推进）" in m for m in chain["missing"]), chain
    r6 = _acc_row(bad, "R6")
    # 立项数照样读得出来（1 份计划），但它不判 —— 这正是"读数留下、结论不给"。
    assert r6["got"] == 1 and r6["ok"] is None and r6["state"] == "informational", r6
    assert "informational" in CL.ROW_STATES
    # 读数里也如实列出这一档
    assert bad.readings["acceptance"]["rows_informational"] == 1, \
        bad.readings["acceptance"]["informational_rows"]

    # 2) 换回「真推进」那一档 ⇒ 才 pass（同一份工作区、同一份计划）
    _acceptance_checks(root, [dict(r) for r in _RESEARCH_COVER], st=st)
    good = _gate(st, report)
    assert good.status["acceptance"] == "pass", _acc_detail(good)
    assert _acc_row(good, "R6")["got"] == 1, _acc_row(good, "R6")


def test_saying_na_on_the_plan_count_still_marks_the_attack_stage(
        tmp_path: pathlib.Path):
    """兼容面（2026-10-19）：`attack_plan_rows` 写成 `na` + 理由 仍算「这一环标注过」。

    为什么不许把它一并读成"缺一行"：存量里有 12 份调查型项目的表就是这么写的
    （`{"kind": "attack_plan_rows", "na": true, "note": "调查型任务无攻坚计划，F 未派"}`）——
    D49 的第三态出口对任何档都成立，`na` ≠ 通过 ≠ 失败。这一档降为 informational
    只针对非 `na` 的行（那种行"立过项就算覆盖"才是要堵的洞）。

    两侧：
    - `na: true` + 理由 ⇒ 「攻」那一环被如实标注（`missing` 里没有它），整格 `pass`；
    - 同一行去掉 `na`（只留 `min: 1`）⇒ informational ⇒ 「攻」那一环算「一行都没有」⇒ `fail`。
    """
    st, report, root = _research_ready(tmp_path)

    na_cover = [dict(r) for r in _RESEARCH_COVER]
    for r in na_cover:
        if r["id"] == "R6":
            r.update({"kind": "attack_plan_rows", "min": 0, "na": True,
                      "note": "这一趟没有攻坚计划（调查型任务）"})
    _acceptance_checks(root, na_cover, st=st)
    marked = _gate(st, report)
    assert marked.status["acceptance"] == "pass", _acc_detail(marked)
    chain = marked.readings["acceptance"]["research_chain"]
    assert not any("攻（攻坚推进）" in m for m in chain["missing"]), chain
    assert chain["na_groups"]["攻（攻坚推进）"] == ["attack_plan_rows"], chain
    assert _acc_row(marked, "R6")["state"] == "na", _acc_row(marked, "R6")

    plain_cover = [dict(r) for r in _RESEARCH_COVER]
    for r in plain_cover:
        if r["id"] == "R6":
            r.update({"kind": "attack_plan_rows", "min": 1, "name": "立项数"})
    _acceptance_checks(root, plain_cover, st=st)
    unmarked = _gate(st, report)
    assert unmarked.status["acceptance"] == "fail", _acc_detail(unmarked)
    chain2 = unmarked.readings["acceptance"]["research_chain"]
    assert any("攻（攻坚推进）" in m for m in chain2["missing"]), chain2


# ============================================================ 「闭（请求闭环）」那一档（D56）
def test_the_unfinished_request_kind_counts_queued_but_undone_requests(
        tmp_path: pathlib.Path, monkeypatch):
    """判据（`draft/39` §6.45 的 D56）：这一档数的是「提交了、没人做」的请求。

    真机读数（T5 第 5 趟 `projects/p8e-fermat-shorter-proof`）：F 的攻坚子目标用
    `submit_search_request` 提了 `r-0004`（`done=false` / `claimed_by=null` /
    `attempts=0`），计划那一行写着「等 A 完成检索请求 r-0004」，而七格全绿、
    `can_close=true` —— 一件被提交的活整趟没发生，收工门上一个读数都没有。
    这一档就是那件事的读数：它数没做的（`retrieval_attempts` 数的是做过的）。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    real_rows = st.rows
    rows = [
        {"request_id": "r-0001", "topic": "a", "done": True, "outcome": "ok",
         "submitted_by": "agent-A", "attempts": 1},
        {"request_id": "r-0004", "topic": "核验 1995 年后是否有初等证明", "done": False,
         "outcome": None, "submitted_by": "agent-F", "claimed_by": None, "attempts": 0},
    ]
    monkeypatch.setattr(st, "rows", lambda table: (
        rows if table == "search_requests" else real_rows(table)))
    got, detail = CL._leg_reading(st, "unfinished_request_rows", tmp_path)
    assert got == 1, detail
    assert [r["id"] for r in detail["unfinished"]] == ["r-0004"], detail
    assert detail["unfinished"][0]["submitted_by"] == "agent-F", detail
    # 这一档的方向是「上限」：0 才是达标，别让调用方把它读成 `got >= min`
    assert detail["implicit_max"] == 0 and detail["implicit_min"] == 0, detail
    # 负控：都做完了 ⇒ 0
    rows[1]["done"] = True
    got2, _ = CL._leg_reading(st, "unfinished_request_rows", tmp_path)
    assert got2 == 0, "全部 done=true 时这一档必须是 0"


def test_a_queued_request_that_nobody_did_fails_its_row(tmp_path: pathlib.Path,
                                                        monkeypatch):
    """负控（D56 的核心）：队列里躺着一条没人做的请求 ⇒ 第六环那一行不成立（上限 0）。

    这是"请求提交了没人做"在收工门上的读数。改前它是静默的：T5 第 5 趟七格全绿。
    """
    st, report = _good(tmp_path)
    real_rows = st.rows
    rows = [{"request_id": "r-0004", "topic": "FLT 短证明文献", "done": False,
             "submitted_by": "agent-F", "claimed_by": None, "attempts": 0}]
    monkeypatch.setattr(st, "rows", lambda table: (
        rows if table == "search_requests" else real_rows(table)))
    _as_research(st, monkeypatch)
    _acceptance_checks(tmp_path, list(_FULL_COVER), st=st)
    rep = _gate(st, report)

    row = next(r for r in rep.readings["acceptance"]["rows"] if r["id"] == "R8")
    assert row["got"] == 1 and row["ok"] is False, row
    assert row["max"] == 0 and row["min"] == 0, row
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    detail = "；".join(f.detail for f in rep.blockers)
    assert "上限 0 条" in detail and "r-0004" in detail, detail    # 点名那条请求

    # 派 A 认领跑完之后（`done=true`）这一行就成立 —— 这一档不是"永远红"
    rows[0]["done"] = True
    rows[0]["outcome"] = "ok"
    rep2 = _gate(st, report)
    row2 = next(r for r in rep2.readings["acceptance"]["rows"] if r["id"] == "R8")
    assert row2["got"] == 0 and row2["ok"] is True, row2
    assert "R8" not in "；".join(f.detail for f in rep2.blockers), rep2.to_dict()


def test_an_na_row_is_the_way_to_leave_a_request_open_on_purpose(
        tmp_path: pathlib.Path, monkeypatch):
    """三态：确实要把某条请求留着（预算用尽 / 优先级更低）⇒ 标 `na` + 理由也算数。

    与其它五环同一条口径：`na` ≠ 通过 ≠ 失败。这一档存在的意义不是"一条都不许剩"，
    而是"剩了几条"这件事必须被看见、被写下来。
    """
    st, report = _good(tmp_path)
    real_rows = st.rows
    rows = [{"request_id": "r-0009", "topic": "低优先级的旁支检索", "done": False,
             "submitted_by": "agent-F", "attempts": 0}]
    monkeypatch.setattr(st, "rows", lambda table: (
        rows if table == "search_requests" else real_rows(table)))
    _as_research(st, monkeypatch)
    cover = [dict(r) for r in _FULL_COVER]
    cover[-1] = {"id": "R8", "name": "闭（请求闭环）", "kind": "unfinished_request_rows",
                 "na": True, "note": "预算用尽，r-0009 这条旁支检索留着不做了（如实记账）"}
    _acceptance_checks(tmp_path, cover, st=st)
    rep = _gate(st, report)

    row = next(r for r in rep.readings["acceptance"]["rows"] if r["id"] == "R8")
    assert row["na"] is True and row["got"] is None, row
    assert "预算用尽" in row["note"], row
    assert "R8" not in "；".join(f.detail for f in rep.blockers), rep.to_dict()


def test_a_reprocess_request_that_is_still_pending_counts_too(tmp_path: pathlib.Path,
                                                              monkeypatch):
    """两条队列一起数：`reprocess_requests` 里 `status=pending` 的行也算没做完。

    为什么必须一起数（`draft/39` §6.45 的 D56）：请求队列有两条 —— A 的检索与 B 的
    重抽取；两条的"没做完"字段名还不一样（`done` 是布尔、另一张是 `status`）。
    判据写在同一个地方，免得调用方各判一套（那正是"D 与 C 各持一套判据"的同一种病）。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    real_rows = st.rows
    rows = [{"reprocess_id": "p-0001", "reason": "need_context", "status": "pending",
             "submitted_by": "agent-D", "attempts": 0}]
    monkeypatch.setattr(st, "rows", lambda table: (
        rows if table == "reprocess_requests" else real_rows(table)))
    got, detail = CL._leg_reading(st, "unfinished_request_rows", tmp_path)
    assert got == 1 and detail["reprocess_unfinished"] == 1, detail
    rows[0]["status"] = "done"
    got2, _ = CL._leg_reading(st, "unfinished_request_rows", tmp_path)
    assert got2 == 0, "status=done 不该还算没做完"


# ============================================================ 「改完之后有没有再复核」（D57）


def _sign_doc(st: Store, doc_row: dict, **patch) -> dict:
    """给一行稿件签一条合法签名（照 `test_doc_signatures._sign` 的口径）。"""
    from agentflow import signatures as SIG

    cur = SIG.content_sha256_of(doc_row)
    rec = {"doc_id": str(doc_row["doc_id"]), "content_sha256": cur, "name": SIG.SIGNER_NAME,
           "at": "2026-10-06T00:00:00+08:00", "scope": "document", "verdict": "accepted",
           "instance_id": "test", "inputs": {"doc_sha256": cur, "evidence_hashes": []},
           "basis": {"codes_checked": [], "finding_ids": [], "rounds": 1, "dimensions": []}}
    rec.update(patch)
    return SIG.append_signature(st.root, rec)


def _accepted_doc(st: Store) -> dict:
    """把夹具里那份稿件推成"H 审过"的形态，并给它签一条钉在现行版的签名。"""
    from agentflow import signatures as SIG

    with st.tx("documents", actor="test") as tx:
        row = dict(tx.rows("documents")[0])
        row["status"] = "accepted"
        # 2026-10-17（业主：「审过和通过是不同的状态」）：审过由审核轴记，
        # `status` 只表生命周期。夹具要同时给两样，才代表"H 审过且通过"。
        row["review_verdict"] = "成立"
        row["reviewed_at"] = TS
        row["reviewed_by"] = "agent-H"
        row["content_sha256"] = SIG.content_sha256_of(row)
        tx.upsert("documents", row)
    _sign_doc(st, row)
    return row


def _revise_after_signoff(st: Store) -> dict:
    """模拟 `G.revise`：追加一条断言并把状态推成 `revised` —— 签名仍钉着改之前那一版。"""
    from agentflow import signatures as SIG

    with st.tx("documents", actor="test") as tx:
        row = dict(tx.rows("documents")[0])
        row["claims"] = list(row.get("claims") or []) + [{
            "claim_id": "claim-4", "text": "检索到的 7 篇文献（含 Wiles 模形式路线）构成立论依据。",
            "citations": ["lit:0000"], "evidence_kind": "heuristic", "section": "Open routes"}]
        row["status"] = "revised"
        row["review_rounds"] = 1
        row["revision"] = int(row.get("revision") or 1) + 1
        row["content_sha256"] = SIG.content_sha256_of(row)
        # 2026-12-15：G.revise 改稿会清掉旧 H 判词（`agent_g/revise.py` 同一口径）
        row["review_verdict"] = ""
        row["reviewed_at"] = ""
        row["reviewed_by"] = ""
        tx.upsert("documents", row)
    return row


def test_the_reviewed_current_kind_reads_whether_the_signature_covers_this_version(
        tmp_path: pathlib.Path):
    """判据（`draft/39` §6.46 的 D57）：这一档数的是"现行版有没有被审校记录钉住"。

    真机读数（T5 第 5 趟 `p8e-fermat-shorter-proof`）：H 判的是三条断言的旧版
    （签名钉 `e7346eb7…`），随后 G.revise 追加了第 4 条断言（现行版 `68bfc4c7…`）——
    收工门读的是 `status=revised`，于是那一条断言从未被任何一次审校看过，
    而七格全绿、`review_findings` 0 条。
    """
    from agentflow import closing as CL

    st, _report = _good(tmp_path)
    _accepted_doc(st)
    got, detail = CL._leg_reading(st, "reviewed_current_rows", tmp_path)
    assert got == 1, detail
    assert detail["claimed_reviewed"] == 1 and not detail["stale_signoffs"], detail
    assert detail["implicit_min"] == 1, detail

    _revise_after_signoff(st)
    got2, detail2 = CL._leg_reading(st, "reviewed_current_rows", tmp_path)
    assert got2 == 0, detail2
    assert detail2["stale_signoffs"], detail2
    stale = detail2["stale_signoffs"][0]
    assert stale["status"] == "revised" and stale["revision"] == 2, stale
    assert stale["current"] != (stale["signed"] or [""])[0], stale


def test_a_revision_after_the_signoff_turns_the_gate_red(tmp_path: pathlib.Path):
    """负控（D57 的核心）：改完之后没复核 ⇒ 收工门红，并点名两份哈希。

    改前这是静默的：状态是 `revised` ⇒ `reviewed_documents` 算"审过"、
    `verify_all` 的签名判据只对 `accepted` 成立（`SIGNABLE_STATUS`）⇒ 两处都看不见。
    """
    st, report = _good(tmp_path)
    _accepted_doc(st)
    _revise_after_signoff(st)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "稿件有裁决", "kind": "reviewed_documents", "min": 1},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "fail", rep.to_dict()
    detail = "；".join(f.detail for f in rep.blockers if f.check == "acceptance")
    assert "现行版本没有被审校记录钉住的稿件" in detail, detail
    assert "改完之后没再复核" in detail, detail
    assert "H.verify_fixes" in detail, detail
    # `G.revise` 会清掉旧判词 ⇒ `reviewed_documents` 也不再把旧版算成「审过」；
    # 这里同时钉住「新这一档（reviewed_current_rows）单独红」的那一条。
    row = rep.readings["acceptance"]["rows"][0]
    assert row["id"] == "P1" and row["ok"] is False, row

    # 复核之后（H 重新给出裁决 + 签名钉到现行版上）门放行
    from agentflow import signatures as SIG

    with st.tx("documents", actor="test") as tx:
        row = dict(tx.rows("documents")[0])
        row["review_verdict"] = "成立"
        row["reviewed_at"] = TS
        row["reviewed_by"] = "agent-H"
        row["content_sha256"] = SIG.content_sha256_of(row)
        tx.upsert("documents", row)
    _sign_doc(st, row, verdict="accepted_with_warnings")
    rep2 = _gate(st, report)
    assert rep2.status["acceptance"] == "pass", rep2.to_dict()


def test_an_na_row_cannot_silence_an_automatic_branch(tmp_path: pathlib.Path):
    """E-04a（`draft/44` J-17）：给那四档写一行 `na` 不许关掉门的自动分支。

    真机形态（`draft/46-04` §2.1 的内存复算）：`p7b` +6 行、`p5-review-t17`/`p8g`
    各 +3 行 `na` ⇒ 旧门从 `fail` 读成 `pass`。

    这一条守的是"`na` 的语义边界"：`na` 是"这一行对这个项目天然不适用"（D49），
    不是"门不许问这件事"。所以本用例给 `reviewed_current_rows` 写一行 `na`，
    而那一档的自动分支（"现行版没有被审校记录钉住"）必须照旧报出来。
    """
    st, report = _good(tmp_path)
    _accepted_doc(st)
    _revise_after_signoff(st)          # 改完之后没复核 —— 缺陷是真的
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "稿件有裁决", "kind": "reviewed_documents", "min": 1},
        {"id": "P2", "name": "现行版复核", "kind": "reviewed_current_rows",
         "na": True, "note": "同事说这一版不用复核"},
    ], st=st)
    rep = _gate(st, report)

    assert rep.status["acceptance"] == "fail", rep.to_dict()
    detail = "；".join(f.detail for f in rep.blockers if f.check == "acceptance")
    assert "现行版本没有被审校记录钉住的稿件" in detail, detail
    assert "改完之后没再复核" in detail, detail
    # 那一行 `na` 自己仍然是"不适用"（三态没被改），读数里也如实留痕
    rows = {r["id"]: r for r in rep.readings["acceptance"]["rows"]}
    assert rows["P2"]["na"] is True and rows["P2"]["got"] is None, rows["P2"]
    assert rep.readings["acceptance"]["na_only_branch_kinds"] == ["reviewed_current_rows"], \
        rep.readings["acceptance"]


def test_the_four_auto_branches_read_the_ledger_not_the_table(tmp_path: pathlib.Path):
    """E-04a（`draft/46-04` §6.2 负控二）：四条自动分支统一从台账读，键名固定。

    四条分支各自认一个"键"：`stale_signoffs`（改完没复核）/ `empty_section_docs`（骨架稿）
    / `mismatches`（引文对不上）/ `derived_rows`（账本被模板灌满）。表里不写这四档时，
    门必须自己把它们从台账读出来（旧实现只在"表里没有该 kind"时跑，没有统一的四键）。
    """
    st, report = _good(tmp_path)
    _accepted_doc(st)
    _revise_after_signoff(st)
    _acceptance_checks(tmp_path, [
        {"id": "P1", "name": "稿件有裁决", "kind": "reviewed_documents", "min": 1},
    ], st=st)
    rep = _gate(st, report)

    detail = "；".join(f.detail for f in rep.blockers if f.check == "acceptance")
    # 门的自动分支真的从台账读到了缺陷（而不是只看"表里有没有这个 kind"）
    got, cur = CL._leg_reading(st, "reviewed_current_rows", tmp_path)
    assert cur["stale_signoffs"], cur
    assert got == 0, cur
    assert "现行版本没有被审校记录钉住的稿件" in detail, detail
    assert rep.readings["acceptance"]["na_only_branch_kinds"] == [], rep.readings["acceptance"]
    # 另三条分支的键由各自的档提供（同一份台账读法）：门对每一档都能说出"读到了什么"
    _g, body = CL._leg_reading(st, "document_body_rows", tmp_path)
    assert "empty_section_docs" in body, body
    fit = CL.citation_fit(st)
    assert "mismatches" in fit, fit
    _g2, ms = CL._leg_reading(st, "manuscript_rows", tmp_path)
    assert "derived_rows" in ms, ms


# ============================================================ E-04b / E-05 / EE-05 / EE-10 / C6


def test_a_group_covered_only_by_na_rows_is_reported_not_judged(tmp_path: pathlib.Path):
    """E-04b（`draft/52` C1）：整环只有 `na` 行 ⇒ 机器如实报出来，判断归 M/秘书。

    真机形态（`draft/49-03` 决策 1 逐格）：`p7b` 的 `B1`（`numeric_experiment_rows` + `na`）
    把「算或造」整个环节撑起来了 —— 那一环的成员一行都不在别处出现。

    判据有三条，缺一不可：
    1. 这一环不在 `missing` 里（读数级，不改覆盖面算法）；
    2. 它出现在 `na_only_groups` 里（看得见）；
    3. 门不因此判 `unknown`/`fail`（"算不算覆盖"是语义判断，归 M/秘书）。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "R1", "name": "立题", "kind": "research_question_rows", "min": 0,
         "note": "夹具里没有研究问题行，如实记 0"},
        {"id": "R2", "name": "算或造", "kind": "numeric_experiment_rows", "min": 0,
         "na": True, "note": "调查型任务，不做数值实验（如实标注）"},
    ], st=st)
    # 让覆盖面判据真的开火：这个项目要"是研究型"（有 research_questions 行）
    with st.tx("research_questions", actor="test") as tx:
        tx.upsert("research_questions", {"question_id": "0000", "question": "问题",
                                         "status": "open", "created_at": TS,
                                         "created_by": "test"})
    rep = _gate(st, report)

    chain = rep.readings["acceptance"]["research_chain"]
    assert chain["researched"] is True, chain
    assert "算或造" in chain["na_only_groups"], chain
    assert not any("算或造" in m for m in chain["missing"]), chain
    # 判断归 M/秘书：机器不因为"整环只有 na"就把这一格判成 unknown/fail
    assert rep.status["acceptance"] in ("pass", "fail"), rep.to_dict()
    assert "acceptance_chain_unreadable" not in [f.code for f in rep.findings]


def test_a_smaller_min_cannot_lower_the_kinds_own_threshold(tmp_path: pathlib.Path):
    """E-05 ①：阈值取大 —— 表里写 `min: 1` 而这一档自己算出来 3 ⇒ 生效的是 3。

    改前是"显式优先"（`closing.py` 旧第 1213 行的注释逐字 `0 = 让这一档自己定阈值`）⇒
    写表的人可以把门槛压低（`draft/43-C` C-05）。真机 33 份表里
    `min` 与 `implicit_min` 不一致的行 = 0 ⇒ 这一改 0 处翻转。
    """
    st, report = _good(tmp_path)
    # `retrieval_ok_rows` 的缺省阈值 = `research_questions` 的行数
    with st.tx("research_questions", actor="test") as tx:
        for i in range(3):
            tx.upsert("research_questions", {"question_id": f"{i:04d}", "question": f"问题{i}",
                                             "status": "open", "created_at": TS,
                                             "created_by": "test"})
    with st.tx("search_requests", actor="test") as tx:
        tx.upsert("search_requests", {"request_id": "r-0001", "topic": "q", "mode": "broad",
                                      "timestamp": TS, "done": True,
                                      "outcome": "ok", "attempts": 1,
                                      "result_lit_ids": ["0000"],
                                      "submitted_by": "test"})
    _acceptance_checks(tmp_path, [
        {"id": "C2", "name": "检索真的取回", "kind": "retrieval_ok_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)

    row = rep.readings["acceptance"]["rows"][0]
    assert row["min"] == 3, row
    assert row["ok"] is False, row
    assert row["detail"]["min_overridden"] == {"declared": 1, "kind_min": 3, "effective": 3}, \
        row["detail"]
    assert rep.status["acceptance"] == "fail", rep.to_dict()


def test_the_acceptance_readings_carry_a_reading_version(tmp_path: pathlib.Path):
    """C6（`draft/52`）：口径必须可追溯 —— 读数里要有 `reading_version`。

    为什么（`draft/46-04` §6.4 第 1 条）：33 份表 / 204 行今天读出的 `got` 是
    旧口径下的数。每改一次口径（E-05 的分母、CC-05 的第四态、E-04a 的守卫）
    都必须说清"从哪一趟起口径变了" —— 没有版本号，两趟读数不同时无从判断差异
    来自"研究对象变了"还是"门的口径变了"。
    """
    st, report = _good(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "P2", "name": "交付物在不在", "kind": "document_rows", "min": 1},
    ], st=st)
    rep = _gate(st, report)
    acc = rep.readings["acceptance"]
    assert acc["reading_version"] == CL.ACCEPTANCE_READING_VERSION, acc
    assert acc["reading_version"], "口径版本号不许是空串"
    assert acc["rows_read"] == 1 and acc["rows_na"] == 0 and acc["rows_not_applicable"] == 0, acc


def test_the_two_ledgers_share_one_reader(tmp_path: pathlib.Path):
    """EE-10（`draft/44` J-24）：两条台账只合并读法 —— `reviewed_current_rows` 如实标出它读哪一条。

    两条台账钉的是不同哈希空间（真机：`ARTIFACTS.jsonl` 的 `49404e4d…` vs
    `DOC-SIGNATURES.jsonl` 的 `dc8a062c…`）⇒ 本体不许合并；合并的是"怎么读 JSONL"
    那一层（`jsonlfile.read_jsonl`，`draft/36` T-6）。
    """
    from agentflow import artifacts as A
    from agentflow import jsonlfile as JF
    from agentflow import signatures as SIG

    assert SIG.read_jsonl is JF.read_jsonl and A.read_ledger.__module__ == "agentflow.artifacts"
    st, report = _good(tmp_path)
    _accepted_doc(st)
    _g, detail = CL._leg_reading(st, "reviewed_current_rows", tmp_path)
    assert detail["ledger_module"] == "signatures", detail
    assert detail["signature_ledger"].endswith(SIG.LEDGER_NAME), detail


def test_the_artifact_ledger_must_match_the_disk(tmp_path: pathlib.Path):
    """EE-05 第八格（`draft/52` C4）：产物台账与盘上不一致 ⇒ 这一格说得出是哪一种不一致。

    三档分开、强度不同（这是 C4 的核心，避免把正常产物读成坏）：

    - `missing`（登记过、盘上没了）/ `unreadable` ⇒ `fail`；
    - 只有 `changed`（登记之后又被正常改写）⇒ `pass` + warning（D9 收窄）;
    - 全 `ok` ⇒ `pass`；台账不在盘上 ⇒ `na` + 读数 `absent: true`（"没有这一栏" ——
      2026-11-20 EMPTYCELL：没有可对的东西，不是"判过且一致"，也不是"没查成"）。
    """
    from agentflow import artifacts as A

    st, report = _good(tmp_path)

    def _ledger(path: str, sha: str) -> None:
        with open(tmp_path / "ARTIFACTS.jsonl", "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"path": path, "sha256": sha, "producer": "test",
                                 "at": TS}, ensure_ascii=False) + "\n")

    # ① 登记一条真的产物（sha 与盘上一致）⇒ pass
    #
    # 基线条数从盘上取（`_good` 自己也会落产物：编出来的 `out/package/main.pdf` 由
    # `papercompile` 登记 —— 那是这一格该看见的，不是夹具噪声）。判据仍是"这一条
    # 登记让台账多了一行"，不是"台账恰好只有这一行"。
    _base = len(A.read_ledger(tmp_path)[0])
    good = tmp_path / "out" / "package" / "main.tex"
    _ledger("out/package/main.tex", A.sha256_of(good))
    rep = CL.check_closing(st, project_dir=str(tmp_path), report_path=str(report),
                           checks=("artifact_ledger",))
    assert rep.status["artifact_ledger"] == "pass", rep.to_dict()
    assert rep.readings["artifact_ledger"]["entries"] == _base + 1, rep.readings

    # ② 同一条被改写（sha 变了）⇒ changed ⇒ pass + warning（D9，2026-10-09 裁"收窄"）
    #
    # 改前这一条断言的是 `unknown`（旧口径）——而真机 t1u 的 23 条 changed 全是框架自己
    # 幂等重写的 `out/tasks/*.json` ⇒ 任何有派活的跑批都收不了工。裁定之后：
    # 比对改成按路径取最后一条登记，而"最后一次登记之后又被改写"这一格记 pass，
    # 但这件事仍然以 warning + 阅读数可见（可见性一格不减）。
    good.write_text("改过了\n", encoding="utf-8")
    rep = CL.check_closing(st, project_dir=str(tmp_path), report_path=str(report),
                           checks=("artifact_ledger",))
    assert rep.status["artifact_ledger"] == "pass", rep.to_dict()
    assert rep.readings["artifact_ledger"]["changed"] == 1, rep.readings
    assert rep.blockers == [], [f.to_dict() for f in rep.blockers]
    assert [f.code for f in rep.findings] == ["artifact_ledger_changed_only"], rep.to_dict()
    assert rep.findings[0].level == "warning", rep.findings[0]

    # ③ 登记过、盘上没了 ⇒ missing ⇒ fail（同一个格，强度不同）
    _ledger("out/package/NOPE.tex", "deadbeef")
    rep = CL.check_closing(st, project_dir=str(tmp_path), report_path=str(report),
                           checks=("artifact_ledger",))
    assert rep.status["artifact_ledger"] == "fail", rep.to_dict()
    assert rep.readings["artifact_ledger"]["missing"] == 1, rep.readings
    assert [f.code for f in rep.findings] == ["artifact_ledger_bad_rows"], rep.to_dict()

    # ④ 台账不在盘上 ⇒ na + 读数写明"没有这一栏"（2026-11-20 EMPTYCELL：
    #    没有可对的东西，既不是"判过且一致"，也不是"没查成"）
    (tmp_path / "ARTIFACTS.jsonl").unlink()
    rep = CL.check_closing(st, project_dir=str(tmp_path), report_path=str(report),
                           checks=("artifact_ledger",))
    assert rep.status["artifact_ledger"] == "na", rep.to_dict()
    assert rep.readings["artifact_ledger"]["absent"] is True, rep.readings
    assert "没有可判对象" in rep.readings["artifact_ledger"]["reason"], rep.readings


def test_the_ledger_compares_against_the_last_registration_per_path(tmp_path: pathlib.Path):
    """D9 正控（真机 t1u 的形态）：同一个路径登记两次（框架幂等重写 ⇒ 再登记一次）⇒
    按最后一条登记比 ⇒ `pass`，且不是 `changed`。

    改前的口径是"逐行比"：同一条 append-only 历史里的旧行永远对不上，
    于是 t1u 那 23 条框架自己重写的 `out/tasks/*.json` 把这一格读成 `unknown`
    （八格全 pass 因此不可能，任何有派活的跑批都收不了工）。
    """
    st, report = _good(tmp_path)
    p = tmp_path / "out" / "tasks" / "t-0002.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('{"n": 1}', encoding="utf-8")
    A = __import__("agentflow.artifacts", fromlist=["x"])
    led = tmp_path / "ARTIFACTS.jsonl"
    # 反真空的基线：夹具自己落的那几行（`_good` 会编一份 PDF）不算"这一条的历史"。
    _base_lines = len(led.read_text(encoding="utf-8").splitlines())
    for body in ('{"n": 1}', '{"n": 2}'):
        p.write_text(body, encoding="utf-8")
        with led.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"path": "out/tasks/t-0002.json",
                                 "sha256": A.sha256_of(p), "producer": "framework",
                                 "at": TS}, ensure_ascii=False) + "\n")
    rep = CL.check_closing(st, project_dir=str(tmp_path), report_path=str(report),
                           checks=("artifact_ledger",))
    assert rep.status["artifact_ledger"] == "pass", rep.to_dict()
    rd = rep.readings["artifact_ledger"]
    assert rd["changed"] == 0 and rd["missing"] == 0, rd
    # 反真空：这个路径的台账里确实是两行（append-only 历史还在），只是比对取最后一条
    assert sum(1 for _ in led.read_text(encoding="utf-8").splitlines()) == _base_lines + 2, rd


# ============================================================ 内容判据（D66 / D67 / T1 / T3）
#
# `draft/39` §6.49 八（用户 2026-10-06 裁「产出太保守」，行 3134-3140）之后，门多了五条
# 内容判据（`closing.content_leg_unmet`）：①「算」那一环要结论（D66 算半边）；
# ②「造」那一环要我方派生的命题（D66 造半边）；③ C 的产物要进交付面（D67）；
# ④ 逐字引文一条都没核到不算交付（T1 口径）；⑤ 论文要承载本轮结果（T3 口径）。
# 读数统一落在 `rep.readings["acceptance"]["content_branches"]`，句子落在 blocker 正文里。
#
# 下面六条与本文件开头那五条负控同一套纪律：每条都能单独造红，而且红绿两侧都测 ——
# 只测一侧的判据可能是一条恒真的判据。底座见 `_research_ready`。


def _acc_row(rep, row_id: str) -> dict:
    """验收读数里点名的那一行（找不到 ⇒ 判据自己接错了，不是"通过"）。"""
    return next(r for r in rep.readings["acceptance"]["rows"] if r["id"] == row_id)


def _acc_detail(rep) -> str:
    """`acceptance` 那一格的 blocker 正文（五条内容判据的句子都落在这里）。"""
    return "；".join(f.detail for f in rep.blockers if f.check == "acceptance")


def _valid_statement(store: Store, stmt_id: str, **kw) -> dict:
    """一条先过 `schema.Statement.validate` 再落库的命题行（内容判据的夹具用它）。

    为什么单列（而不是直接用 `_statement`）：内容判据读的正是 `origin` / `derived_from` /
    `quote_verified` 这几个字段，而"字段写在盘上"与"这一行合法"是两件事 ——
    先 validate 再落库，夹具就不会拿一行 schema 本来就拒收的形态去测判据。
    """
    row = {"stmt_id": stmt_id, "origin": "own_result", "kind": "theorem",
           "statement_full": "设 G 是 m-正则图；则……", "proof_text": "（逐步论证）",
           # `quote_verified is not True` 时 `Statement.validate` 要求非空理由。
           "quote_reason": "我方自产命题，没有外部引文要比对",
           "evidence_kind": "heuristic", "status": "active",
           "created_at": TS, "created_by": "test"}
    row.update(kw)
    S.Statement(**row).validate()
    with store.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    sync_counters(store)
    return row


def _write_article(root: pathlib.Path, *, bibitems: int, cite_in: str) -> pathlib.Path:
    """写一份"像论文"的 `out/package/main.tex`（T3 口径的判据对象）。

    `looks_like_article` 的口径是"含 `\\documentclass` 或 `\\begin{document}`"，
    所以这里必须真的像一篇论文（不是占位稿）：
    `cite_in="mapping"` ⇒ 正文干净，`exp:0001` 只在 `mapping-appendix.tex`（2026-12-21 统一口径）；
    `cite_in="check"` / `"result"` ⇒ 正文（含核查章节）出现 `exp:0001`，应判红。
    """
    lines = ["\\documentclass{article}", "\\begin{document}",
             "\\section{Introduction}", "本轮研究周期算子的谱隙与围长的关系。"]
    if cite_in == "mapping":
        lines += ["\\section{Results}", "本轮数值结果给出了界 B 内的结论（台账引用见 MAPPING）。",
                  "\\appendix", "\\input{mapping-appendix}"]
    elif cite_in == "result":
        lines += ["\\section{Results}", "本轮数值结果 exp:0001 给出了界 B 内的结论。"]
    else:
        lines += ["\\section{Evidence and status}", "核查读数：exp:0001 已登记，逐条见台账。"]
    lines.append("\\begin{thebibliography}{9}")
    lines += [f"\\bibitem{{K{i}}} 文献 {i}。" for i in range(bibitems)]
    lines += ["\\end{thebibliography}", "\\end{document}"]
    p = root / "out" / "package" / "main.tex"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if cite_in == "mapping":
        (root / "out" / "package" / "mapping-appendix.tex").write_text(
            "% MAPPING appendix\n\\section{Mapping}\nstmt:0001 exp:0001\n",
            encoding="utf-8")
    return p


#: 研究型项目"五条内容判据全过"的那份验收表：八环节各一行，而且读数都成立。
#:
#: 为什么不复用 `_FULL_COVER`：那一份是"覆盖面齐了、读数都是 0"（守的是"0 也是读数"）；
#: 这一份要的是一片本来就合规的工作区 —— 内容判据的负控只有在"别的都过"的底座上
#: 才能证明"红的是这一条"（与文件开头那五条负控同一条纪律）。
_RESEARCH_COVER: list[dict] = [
    {"id": "R1", "name": "立题", "kind": "research_question_rows", "min": 1,
     "note": "本轮立起了一个研究问题"},
    {"id": "R2", "name": "检索（真的取回）", "kind": "retrieval_ok_rows", "min": 1,
     "note": "一次检索成功取回了文献"},
    {"id": "R3", "name": "算（数值结论）", "kind": "numeric_experiment_rows", "min": 1,
     "note": "数值实验给出了带界的结论（D66：跑出结论才算）"},
    {"id": "R4", "name": "想", "kind": "conjecture_rows", "min": 1,
     "note": "登记了一条可检验的猜想"},
    {"id": "R5", "name": "看（关系分析）", "kind": "c_analysis_runs", "min": 1,
     "note": "派过 C 的关系分析"},
    # 「攻（攻坚推进）」那一环（2026-10-19 收窄）：只认 `plan_progress_rows`（真推进）。
    # 底座里那份计划因此必须真的推进过一轮（见 `seed` 的 `attack_plans` 注释）。
    # 改前这一行写的是 `attack_plan_rows`（立项计数）—— 它现在只是 informational，
    # 写它不会让这一环变绿（那一格只由 `plan_progress_rows` 决定）。
    {"id": "R6", "name": "攻（攻坚推进）", "kind": "plan_progress_rows", "min": 1,
     "note": "攻坚计划真的推进过一轮（有 cites 的 progress 轮）"},
    {"id": "R7", "name": "交（手稿落盘）", "kind": "document_rows", "min": 1,
     "note": "交付了一份稿件"},
    {"id": "R8", "name": "闭（请求闭环）", "kind": "unfinished_request_rows", "min": 0,
     "note": "队列里没有没做完的请求"},
]


def _research_ready(root: pathlib.Path, *, cover: list[dict] | None = None,
                    c_delivery: bool = True):
    """研究型工作区：`draft/39` §6.49 八 的五条内容判据本来就全过的底座。

    返回 `(store, report, root)`。底座里每一件东西都在回答"五条里有一条为什么需要它"
    （逐条写在 `seed` 的注释里）。`cover` 换掉 R3 那一档（构造腿那一组用
    `reviewed_proof_rows` 顶「算或造」）；`c_delivery=False` 抽掉 C 的产物（D67 的负控）。
    """
    def seed(s: Store) -> None:
        # ---- ①②：算那一环要结论 + 造那一环的派生目标。
        # `_t3_experiment` 是 formal + proof + 检查器原话 ⇒ `experiment_concludes` 为真
        # （它同时是 `load_bearing` 那一格要的 T3 背书）；`0002` 是被测的数值那一档：
        # `supports` + `search_bound` 才算"跑出结论"。
        _t3_experiment(s)
        _numeric_experiment(s, "0002", result="supports", search_bound={"n": 20})
        _valid_statement(s, "0000")
        # 交（手稿落盘）：一份带 proof 级断言的稿件，它引 exp:0001（那一条有 T3 背书）。
        _paper_with_claim(s)
        # ---- 研究链其余几环各一行的读数（覆盖面要八环节各一行、且每一行的读数都成立）。
        # 这几行都按 `schema` 那一行的形状写（`store.tx` 退出时 `validate_table` 会当场校验，
        # 写一行 schema 本来就拒收的形态是写不进去的）。
        with s.tx("research_questions", actor="test") as tx:
            tx.upsert("research_questions", {
                "question_id": "0000", "question": "这一族在界 B 内有没有反例？",
                "kind": "gap", "priority": "medium", "status": "open",
                "created_at": TS, "created_by": "test"})
        with s.tx("search_requests", actor="test") as tx:
            tx.upsert("search_requests", {
                "request_id": "r-0001", "topic": "上界族的最新进展", "mode": "broad",
                "timestamp": TS, "done": True, "outcome": "ok", "attempts": 1,
                "result_lit_ids": ["0000"], "submitted_by": "test"})
        with s.tx("conjectures", actor="test") as tx:
            tx.upsert("conjectures", {
                "conjecture_id": "0000", "statement": "对每个 n≥3 都有 c(G) ≤ 1。",
                "form": "universal", "testable": {"bounds": {"n": 20}},
                "status": "proposed", "origin": "gap",
                "created_at": TS, "created_by": "test"})
        with s.tx("attack_plans", actor="test") as tx:
            # 「攻（攻坚推进）」那一环只认 `plan_progress_rows`（2026-10-19），
            # 所以这份计划必须真的推进过一轮：一轮 `outcome=progress`、且那一轮的
            # 产物里 `cites` 指到在册的 id（口径见 `closing._round_advanced`）。
            # 写成"立过项、`history` 空"的形态 ⇒ 那一环读 0 ⇒ 整张表红。
            tx.upsert("attack_plans", {
                "plan_id": "0000", "problem": "把界推到 n ≤ 20 需要新的构造",
                "problem_key": "bound-n20", "status": "open",
                "budget": {"max_rounds": 2, "max_parallel_subgoals": 2,
                           "max_persist_attempts": 2, "max_depth": 1},
                "subgoals": [], "created_at": TS, "created_by": "test",
                "rounds": 1,
                "history": [{
                    "round": 1, "sid": "s1", "action": "step", "outcome": "progress",
                    "at": TS, "detail": "把界从 n ≤ 12 推到 n ≤ 20（引用已有命题）",
                    "evidence": [], "product": "proof",
                    "statement_id": "",   # 没有具体命题 ⇒ 收工门不查 `verifications`
                    "product_detail": {"product": "proof", "strategy": "reuse",
                                       "steps": [{"n": 1, "text": "由已登记的引理直接得到",
                                                  "cites": ["stmt:0000"]}]},
                }]})
        # ---- ③ 看（关系分析）：C 跑过一次（`tasks` 里 role=C 且跑过的行）。
        # 这一行同时会让 D67 那条判据生效 ⇒ 底座默认把产物也送进交付面。
        with s.tx("tasks", actor="test") as tx:
            tx.upsert("tasks", {
                "task_id": "t-0001", "role": "C", "action": "hottest", "called_by": "M",
                "status": "done", "outcome": "ok", "detail": "跑了一次最热关系分析",
                "started_at": TS, "ended_at": TS})
        with s.tx("relations", actor="test") as tx:
            tx.upsert("relations", {
                "relation_id": "0000", "concept_ids": ["0000", "0001"],
                "description": "c(G) 与谱隙同向", "lit_id": "0000",
                "page_range": {"start": 1, "end": 2}, "created_at": TS})
        if c_delivery:
            # ---- ③（续）C 的产物进交付面：手稿引一条 `rel:` 编号（D67 的两条出口之一）。
            from agentflow import manuscripts as MS

            MS.write(root, sender="M", recipient="ALL", summary="C 的关系读数进交付面",
                     body="本轮 C 跑出 rel:0000（hottest 关系），据此交接。",
                     refs=["rel:0000"])
            # ---- R5 那一行（`c_analysis_runs`）2026-12-11 起读 `analysis_reports`
            # （与 C 的 `persist()` 同源）；底座若只有任务行，R5 会读 0 ⇒ 验收表红。
            # 这一行就是"C 真的交了一份报告"的夹具（`AnalysisReport.validate` 先过一遍）。
            row = S.AnalysisReport(
                report_id="000001", kind="hottest", request="找出关系图上的热点对",
                summary="热点对：0000 ↔ 0001（度数中心性）",
                payload={"pairs": [["0000", "0001"]]},
                markdown_path="manuscripts/C/c-analysis-000001.md",
                created_at=TS, created_by="agent-C")
            row.validate()
            with s.tx("analysis_reports", actor="test") as tx:
                tx.upsert("analysis_reports", row.to_dict())

    st = _project(root, seed=seed)
    _acceptance_checks(root, list(cover or _RESEARCH_COVER), st=st)
    report = _write_report(root)
    return st, report, root


def test_numeric_experiment_rows_needs_a_conclusion_not_just_a_run(tmp_path: pathlib.Path):
    """D66 算半边（`draft/39` §6.49 八 第一条）：这一档数「跑出结论」而不是「跑过」。

    旧口径只数 `method="numeric"` 的行 —— 真机 T2 `p6q` 是 10 条实验全 `inconclusive`，
    读数照样是 10 ⇒「算」那一环变绿。新口径 = `experiment_concludes`：`result` 是
    `supports` / `refutes`，且（`search_bound` 或 `certificate` 非空；
    形式化那一支看 `verifier_output`）。

    两侧（先红后绿，改的是同一行）：
    - 红：那条数值实验改成 `inconclusive`（跑过、没结论）⇒ 这一档 `got == 0`、该行不成立；
    - 绿：改回 `supports` + `search_bound` ⇒ `got == 1`，整格 `pass`。
    """
    st, report, ws = _research_ready(tmp_path)
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", green.to_dict()
    assert _acc_row(green, "R3")["got"] == 1, _acc_row(green, "R3")

    _numeric_experiment(st, "0002", result="inconclusive")   # 跑过、没结论
    _seal(ws, st)
    red = _gate(st, report)
    row = _acc_row(red, "R3")
    assert red.status["acceptance"] == "fail", red.to_dict()
    assert row["got"] == 0 and row["ok"] is False, row
    assert row["detail"]["numeric_rows"] == 1 and row["detail"]["conclusive"] == 0, row["detail"]
    assert row["detail"]["inconclusive_ids"] == ["0002"], row["detail"]
    # 这一格不是"没查成"：读数在（分母 `numeric_rows` 照留），只是结论没了
    assert "R3" in _acc_detail(red), _acc_detail(red)

    _numeric_experiment(st, "0002", result="supports", search_bound={"n": 20})
    _seal(ws, st)
    back = _gate(st, report)
    assert back.status["acceptance"] == "pass", back.to_dict()
    assert _acc_row(back, "R3")["got"] == 1, _acc_row(back, "R3")


def test_the_calculate_stage_reports_when_no_experiment_concludes(tmp_path: pathlib.Path):
    """D66 算半边：整环没有结论时，门自己把话说出来（不是等着人写进验收表）。

    与上一条的分工：上一条测 `numeric_experiment_rows` 这一档的读数换口径；
    这一条测 `content_leg_unmet` 的第 ① 条判据本身。触发条件三条同时成立：项目是研究型
    （有 `research_questions` 行）+ 验收表里真的声明了「算或造」那一组的档 + `experiments`
    有行 —— 缺任何一条都不判（调查型项目 T4 的清单不声明算/造，`na` 也关不掉它）。

    两侧：
    - 红：两条实验都改成 `inconclusive` ⇒ blocker 正文含「「算」那一环没有结论」；
    - 绿：让其中一条带界地支持 ⇒ 那句话消失，整格回到 `pass`。
    """
    st, report, ws = _research_ready(tmp_path)
    _t3_experiment(st, "0001", result="inconclusive")
    _numeric_experiment(st, "0002", result="inconclusive")
    _seal(ws, st)
    red = _gate(st, report)

    detail = _acc_detail(red)
    assert red.status["acceptance"] == "fail", red.to_dict()
    assert "「算」那一环没有结论" in detail, detail
    leg = red.readings["acceptance"]["content_branches"]["compute_leg"]
    assert leg["experiments"] == 2 and leg["conclusive"] == 0, leg
    assert leg["inconclusive"] == 2 and sorted(leg["inconclusive_ids"]) == ["0001", "0002"], leg
    assert leg["researched"] is True and leg["declared"] is True, leg

    # 绿：补一条"界内的支持" ⇒ 这一环有结论（两条实验都回到 base 的形态）
    _t3_experiment(st, "0001")
    _numeric_experiment(st, "0002", result="supports", search_bound={"n": 20})
    _seal(ws, st)
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", green.to_dict()
    assert "「算」那一环没有结论" not in _acc_detail(green), _acc_detail(green)
    leg2 = green.readings["acceptance"]["content_branches"]["compute_leg"]
    assert leg2["conclusive"] == 2 and leg2["inconclusive"] == 0, leg2


def _construct_cover() -> list[dict]:
    """把 R3 换成 `reviewed_proof_rows`（「造」那一环真的被声明了）。"""
    cover = [dict(r) for r in _RESEARCH_COVER]
    cover[2] = {"id": "R3", "name": "造（我方判决性证据）", "kind": "reviewed_proof_rows",
                "min": 1, "note": "我方命题走到了预备定理级"}
    return cover


#: `0003` 的五元位（有证明过程 + 审过 ⇒ 等级现算是 `pre_theorem`，R3 数得到它）。
_CONSTRUCT_BITS: dict = {
    "proof": True, "reviewed": True,
    "evidence": {"proof_source": "own", "proof_process": "（逐步论证）",
                 "reviewed_by": {"verification_id": "v-000001", "round": "V-0001",
                                 "verdict": "no_defect"}}}


def _construct_ready(tmp_path: pathlib.Path):
    """「造」那一环的底座 + 一条没有稿/签关联的自产命题 `0003`。"""
    st, report, ws = _research_ready(tmp_path, cover=_construct_cover())
    _valid_statement(st, "0003", bits=dict(_CONSTRUCT_BITS))
    _seal(ws, st)
    return st, report, ws


def _assert_construct_leg_red(rep) -> None:
    """「造」那一环的 fail 档（两侧共用：正控用它断言红，反真空用它断言"打桩后必须红"）。"""
    detail = _acc_detail(rep)
    assert rep.status["acceptance"] == "fail", rep.to_dict()
    assert "「造」那一环没有一份签过的稿" in detail, detail
    leg = rep.readings["acceptance"]["content_branches"]["construct_leg"]
    assert leg["checked"] is True, leg
    assert leg["own_result"] == 2 and leg["with_signed_manuscript"] == 0, leg
    assert sorted(leg["unlinked_ids"]) == ["0000", "0003"], leg


def test_the_construct_stage_needs_a_signed_manuscript_in_the_ledger(tmp_path: pathlib.Path):
    """D66 造半边（业主 2026-11-17 语义纠正）：这一环看台账里那份签过的稿，不看 `derived_from`。

    业主逐字：「own_result 还有什么来路？"来路"这种陈述是过时的，以前设计这种语义就是为了
    指到证明手稿，现在已经在台账里体现了。所以只是一个状态：自产/引用」。

    所以「造」= 我方自己提出并证明的命题（`origin="own_result"`），而"自产"这件事的证据是
    「台账里有一份与它关联的稿/签」（`verifications/<号>.jsonl` 的 v-review、
    `out/vsigns/<正文 sha>.json` 的签、稿上的签块）—— 不是调用方在载荷里写了一个
    `derived_from`。只在 `computed_kinds` 含 `reviewed_proof_rows` /
    `counterexample_or_proof_rows` 时判（只走数值那一腿的项目不受这一条约束）。

    两侧：
    - 红：两条自产命题（`0000` / `0003`）在台账里都没有稿/签关联 ⇒ blocker 含「「造」那一环
      没有一份签过的稿」，读数 `own_result == 2` / `with_signed_manuscript == 0`、
      `unlinked_ids` 逐条点名；而 R3（`reviewed_proof_rows`）照样成立 ⇒ 红的是内容判据这一条，
      不是那一行的读数；
    - 绿：给 `0003` 在台账里真签一份（`issue_credential`：三行 v-review + 一份签文件）
      ⇒ 那句话消失、`with_signed_manuscript == 1`、`linked` 点名 `0003`，整格 `pass`。
    """
    st, report, ws = _construct_ready(tmp_path)
    _assert_construct_leg_red(_gate(st, report))
    assert _acc_row(_gate(st, report), "R3")["got"] == 1, _acc_row(_gate(st, report), "R3")

    # 绿：给 `0003` 一份签过的稿（真写口：三票同源的 v-review + `out/vsigns/` 那份签）。
    from _credential_fixture import issue_credential

    issue_credential(ws, proof_text="（逐步论证）", statement_id="0003")
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", green.to_dict()
    assert "「造」那一环没有一份签过的稿" not in _acc_detail(green), _acc_detail(green)
    leg2 = green.readings["acceptance"]["content_branches"]["construct_leg"]
    assert leg2["own_result"] == 2 and leg2["with_signed_manuscript"] == 1, leg2
    assert [e["stmt_id"] for e in leg2["linked"]] == ["0003"], leg2
    assert leg2["unlinked_ids"] == ["0000"], leg2


def test_c_stubbing_the_manuscript_link_probe_turns_the_fail_case_green(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把"查台账稿关联"打桩成恒真 ⇒ 「造」那一环的 fail 档必红。

    守的是"这一格的绿不是真空"：如果判据其实是恒真的（或者被换成一个不读台账的东西），
    那么 `_assert_construct_leg_red` 在打桩之后仍然成立 —— 那条断言一红，就说明
    "有没有签过的稿"这件事根本没有参与判定。打桩只换这一处读数口
    （`closing.own_result_manuscript_links`），不碰台账、不碰别的格。
    """
    st, report, _ws = _construct_ready(tmp_path)
    monkeypatch.setattr(
        CL, "own_result_manuscript_links",
        lambda *a, **k: {"checked": True, "own_result": 2,
                         "with_signed_manuscript": 2, "linked": [],
                         "unlinked_ids": [], "why": ""})
    stubbed = _gate(st, report)
    try:
        _assert_construct_leg_red(stubbed)
    except AssertionError:
        pass
    else:
        raise AssertionError(
            "把「查台账稿关联」打桩成恒真之后，fail 档竟然还成立 —— "
            "那一档不是这个判据在判（反真空失败）")


def test_a_rel_ref_carries_c_analysis_into_the_delivery(tmp_path: pathlib.Path):
    """D67（`draft/39` §6.49 八 第三条）：C 的关系分析跑过 ⇒ 产物至少要能被交付物引到。

    真机读数（T5 第 7 趟 `p8g-fermat-shorter-proof`）：`tasks` 里 role=C 四行 `done`（`hottest` /
    `contradictions` / `gaps` / `cold`）、`relations` 107 行，而 `analysis_reports` 0 行、手稿 `refs`
    里一条 `rel:` 都没有 —— C 是那几趟里唯一产出真知识的角色，产物却被扔掉了。两条出口（任一成立
    就算进交付面）：手稿/文档断言里引一条 `rel:`，或 `analysis_reports` 有行。

    两侧：红：C 跑过而交付面一条 `rel:` 都没有 ⇒ blocker 含「产物一条都没进交付面」，读数
    `c_delivery.c_task_runs == 1`（"跑过"那一侧仍是任务行）/ `manuscript_rel_refs == []` /
    `analysis_reports == 0` / `c_analysis_runs == 0`（报告那一侧读 `analysis_reports`，
    2026-12-11 起与 `persist()` 同源）；绿：手稿引一条 `rel:0000`（那条关系行在册）⇒
    那句话消失，整格 `pass`。"""
    st, report, ws = _research_ready(tmp_path, c_delivery=False)
    # 这一条判的是 D67（C 的产物有没有进交付面），而 R5 那一行判的是另一件事
    # （2026-12-11 起它读 `analysis_reports`，见 `c_analysis_runs` 那一档）。把两条
    # 分开测：R5 写成验收表允许的 `na` 那一档。不删行 —— 删掉会触发
    # 「研究链八个环节缺一环」那条红，那是另一条判据的对象。
    cover = [dict(row) for row in _RESEARCH_COVER]
    for row in cover:
        if row["kind"] == "c_analysis_runs":
            row.clear()
            row.update({"id": "R5", "name": "看（关系分析）", "kind": "c_analysis_runs",
                        "na": True,
                        "note": "这一条测 D67；R5 的报告读数另有判据，见同文件"})
    _acceptance_checks(ws, cover, st=st)
    red = _gate(st, report)

    detail = _acc_detail(red)
    assert red.status["acceptance"] == "fail", red.to_dict()
    assert "产物一条都没进交付面" in detail, detail
    face = red.readings["acceptance"]["content_branches"]["c_delivery"]
    # D67 的前提是「派过 C」（任务行），结论是「产物进交付面」——两半不许读同一张表，
    # 否则报告行既当前提又当结论，这一条永远成立（见 `_c_task_rows` 的 docstring）。
    assert face["c_task_runs"] == 1, face
    assert face["c_analysis_runs"] == 0, face
    assert face["manuscript_rel_refs"] == [] and face["document_rel_refs"] == [], face
    assert face["analysis_reports"] == 0, face

    from agentflow import manuscripts as MS

    MS.write(ws, sender="M", recipient="ALL", summary="C 的关系读数进交付面",
             body="本轮 C 跑出 rel:0000（hottest 关系），据此交接。", refs=["rel:0000"])
    _seal(ws, st)
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", green.to_dict()
    assert "产物一条都没进交付面" not in _acc_detail(green), _acc_detail(green)
    face2 = green.readings["acceptance"]["content_branches"]["c_delivery"]
    assert any(str(r).endswith(":rel:0000") for r in face2["manuscript_rel_refs"]), face2


def test_unretrieved_quotes_alone_do_not_satisfy_the_citation_leg(tmp_path: pathlib.Path):
    """T1 口径（`draft/39` §6.49 八 第四条）：「哪几条没查到」本身不是交付。

    触发条件两条：台账里 `origin="external_lit"` 且「行上真的带着原文片段」
    （`quote_span` / `quote` 非空）的行数 > 0、而这些行里一条 `quote_verified=True`
    都没有。只看 `external_lit`：我方自产命题（`own_result`）本来就没有外部原文可比对，
    算进来会把"自己证的定理"读成"没核到的引文"。

    2026-12-01（C7）：改前触发条件里还有一条「只读基线 `source/main.tex` 存在且含
    `\\bibitem`」—— 于是"引文一条都没核"这件事在没有基线的工作区里永远不报。现在这一格
    只看台账（读数里也没有 `baseline` / `baseline_bibitems` 两格了）。

    2026-12-14：分母再收窄到「带引文片段的行」（真机 `my-research-4` 的 376 条
    `external_lit` 里 0 条带 `quote_span` ⇒ 旧分母让这一格永远不可能 pass）。所以这条
    负控的三行都带 `quote_span` —— 它们才是"作了逐字引文断言、却一条都没核到"的形态；
    没有片段的 concept 行另有一条判据（`test_external_lit_rows_without_a_quote_fragment_are_na`）。

    两侧：红：三条带片段 `external_lit` 记录全停在"未查 / 不一致" ⇒ blocker 含
    「逐字引文一条都没核到」，读数 `quote_verification.citation_rows == 3` / `verified == 0`；
    绿：其中一条改成 `quote_verified=True` + 逐字理由 ⇒ 那句话消失、`verified == 1`，
    整格 `pass`。
    """
    st, report, ws = _research_ready(tmp_path)
    _valid_statement(st, "0001", origin="external_lit", source_lit_id="0000",
                     quote_span="p1:norm[4:40]",
                     quote_verified=False,
                     quote_reason="与原文不一致（英文转述 vs 中文原文）")
    for i in (2, 3):
        _valid_statement(st, f"{i:04d}", origin="external_lit", source_lit_id="0000",
                         quote_span=f"p1:norm[{i}:{i + 12}]",
                         quote_reason="原文不在盘上 ⇒ 未查")
    _seal(ws, st)
    red = _gate(st, report)

    detail = _acc_detail(red)
    assert red.status["acceptance"] == "fail", red.to_dict()
    assert "逐字引文一条都没核到" in detail, detail
    quote = red.readings["acceptance"]["content_branches"]["quote_verification"]
    assert quote["citation_rows"] == 3 and quote["verified"] == 0, quote
    assert quote["unverified_ids"] == ["0001", "0002", "0003"], quote
    # 反真空（D3c）：读数里不再有「基线」那两格 —— 没有基线也算得出这一条
    assert "baseline" not in quote and "baseline_bibitems" not in quote, quote
    # T3 那一档与基线无关：这个工作区有 own_result、而 main.tex 是占位稿
    # （`looks_like_article` 为假）⇒ 门留一句"为什么不判"，不判它
    assert "paper_leg" not in red.readings["acceptance"]["content_branches"], \
        red.readings["acceptance"]["content_branches"]

    # 绿：留一条真的核到的（逐字比对通过）。D1（2026-10-22）：核到的那一条必须带
    # 区间 —— 只说"通过"而给不出区间的行落 `no_evidence`，这一档的 `verified` 仍是 0。
    _valid_statement(st, "0003", origin="external_lit", source_lit_id="0000",
                     quote_verified=True, quote_span="p1:norm[4:40]",
                     quote_reason="逐字比对通过（第 1 页）")
    _seal(ws, st)
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", green.to_dict()
    assert "逐字引文一条都没核到" not in _acc_detail(green), _acc_detail(green)
    quote2 = green.readings["acceptance"]["content_branches"]["quote_verification"]
    assert quote2["verified"] == 1 and quote2["citation_rows"] == 3, quote2


def test_the_paper_must_carry_this_rounds_results(tmp_path: pathlib.Path):
    """T3 口径（`draft/39` §6.49 八 第五条）：论文要承载本轮结果。

    2026-12-21 业主裁定「统一口径：台账引用只在 MAPPING」：正文（含 `%` 注释与
    核查章节）出现任何 `stmt:/exp:/rel:/lit:/eval:/doc:` 判红；MAPPING 之外不允许；
    正文只写结果散文。旧口径要求"结果章节就地引台账"，与 H 的 B①「正文内部编号
    数 == 0」冲突，已废。

    两侧：红：1 条 `\\bibitem` + `exp:0001` 落在 `Evidence and status` 节 ⇒ blocker 同时含
    「论文的参考文献只有」与「台账引用只在 MAPPING」；绿：2 条 `\\bibitem` + 正文无编号 +
    `exp:0001` 只在 `mapping-appendix.tex` ⇒ 两句话都消失，整格 `pass`。

    反真空（D3d 的换谓词那一半）：盘上放一份 `source/main.tex` 之后读数一个字不变 ——
    改前它会让整档跳过（`has_baseline`），现在它什么也不影响。
    """
    st, report, ws = _research_ready(tmp_path)
    _write_article(ws, bibitems=1, cite_in="check")
    _seal(ws, st)
    red = _gate(st, report)

    detail = _acc_detail(red)
    assert red.status["acceptance"] == "fail", red.to_dict()
    assert "参考文献只有" in detail and "台账引用只在 MAPPING" in detail, detail
    paper = red.readings["acceptance"]["content_branches"]["paper_leg"]
    assert paper["looks_like_article"] is True and paper["bibitems"] == 1, paper
    assert paper["result_sections"] == [], paper
    assert paper["check_citations"] == ["exp:0001"], paper
    body_leg = red.readings["acceptance"]["content_branches"]["paper_body_ledger"]
    assert body_leg["body_citations"] == ["exp:0001"], body_leg

    _write_article(ws, bibitems=2, cite_in="mapping")
    _seal(ws, st)
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", green.to_dict()
    detail2 = _acc_detail(green)
    assert "参考文献只有" not in detail2 and "MAPPING" not in detail2, detail2
    body2 = green.readings["acceptance"]["content_branches"]["paper_body_ledger"]
    assert body2["body_citations"] == [], body2
    assert body2["mapping_citations"] == ["stmt:0001", "exp:0001"], body2
    assert "mapping-appendix.tex" in body2["mapping_files"], body2

    # 反真空：盘上有 `source/main.tex` 也不许让这一档跳过（改前它会）
    (ws / "source").mkdir(parents=True, exist_ok=True)
    (ws / "source" / "main.tex").write_text(
        "\\documentclass{article}\n" + "".join(f"\\bibitem{{K{i}}}\nX\n" for i in range(5)),
        encoding="utf-8")
    _seal(ws, st)
    with_base = _gate(st, report)
    assert with_base.status["acceptance"] == "pass", with_base.to_dict()
    assert "paper_leg" in with_base.readings["acceptance"]["content_branches"], \
        with_base.readings["acceptance"]["content_branches"]


def test_without_own_results_the_paper_leg_does_not_judge(tmp_path: pathlib.Path):
    """T3 口径的另一端（D3d）：本轮没有自己的结果 ⇒ 这一档不判（与有没有基线无关）。

    这一条是"换谓词"的负控：把台账里的 `own_result` 行拿掉，`paper_leg` 就不该出现 ——
    否则"论文要承载本轮结果"会去判一篇不属于本轮结果的稿子。
    """
    st, report, ws = _research_ready(tmp_path)
    _write_article(ws, bibitems=1, cite_in="check")     # 一份"不合格"的论文照旧在盘上
    with st.tx("statements", actor="test") as tx:
        tx.delete("statements", "0000")                  # 唯一一条 own_result 没了
    _seal(ws, st)
    rep = _gate(st, report)

    branches = rep.readings["acceptance"]["content_branches"]
    assert "paper_leg" not in branches, branches
    assert "参考文献只有" not in _acc_detail(rep), _acc_detail(rep)


# ============================== 接 V 的回路的收工侧（计划 history 里的 statement_id）
def test_a_statement_named_by_a_plan_must_be_signed_before_the_attack_cell_passes(
        tmp_path: pathlib.Path, monkeypatch):
    """判据（2026-10-19，接 V 的回路的收工侧）：`history` 里的 `statement_id` 要有那一签。

    这一条补什么：`F.step` 把那一轮的论证落成 `statements` 的一行之后，`statement_id` 会进 `attack_plans.history`
    （`agent_f/step.py` 的 P3-6）—— M 在 `attack.status` 里看得见它。但收工门此前只问"计划推进了没有"，
    不问"交出来的那一条后来有没有人签"，于是「F 交了、没人签」与「F 交了、V 签了」在那一格里同形。

    判据：`plan_progress_rows` 那行算出 `pass` 的前提下，若 `history` 里有 `statement_id` 而 `verifications/<命题号>.jsonl`
    没有对应行 ⇒ 这一行记 `unknown`（不是 `pass`），整格跟着 `unknown`；`checked=False`（读不到账本）也只是 `unknown`。
    两侧 + 两个负控：红：历史里点名 `stmt:0000` 而没有 `verifications/000000.jsonl` ⇒ `unknown`；负控①
    （证明红的是这一条闸）：把闸拿掉（`unverified_statement_refs` 返回空）⇒ 回到 `pass`；绿：派 V 走查
    （`verifications.record_verification` 落那一行）⇒ `pass`；负控②：V 的结论是「有毛病」也算有对应行
    （只管"有没有人看"，过没过归审计期那一档 `proof_review_without_verification`）。"""
    from agentflow import closing as CL
    from agentflow import verifications as VR

    st, report, ws = _research_ready(tmp_path)
    base = _gate(st, report)
    assert base.status["acceptance"] == "pass", _acc_detail(base)

    # 把 `statement_id` 写进那份计划第 1 轮的 history（真机形态：F 交了论证）
    plan = dict(st.rows("attack_plans")[0])
    plan["history"] = [dict(h) for h in plan["history"]]
    plan["history"][0]["statement_id"] = "0000"
    with st.tx("attack_plans", actor="test", note="closing:statement_id") as tx:
        tx.upsert("attack_plans", plan)
    _seal(ws, st)

    red = _gate(st, report)
    assert red.status["acceptance"] == "unknown", red.to_dict()
    r6 = _acc_row(red, "R6")
    assert r6["state"] == "unknown" and r6["ok"] is False, r6
    assert "verifications" in r6["reason"], r6["reason"]
    backlog = r6["detail"]["verifications_backlog"]
    assert backlog["missing"] == ["0000"], backlog
    assert red.readings["acceptance"]["rows_unknown"] == 1, \
        red.readings["acceptance"]["unknown_rows"]

    # ---- 负控①：把这条闸拿掉 ⇒ 同一份工作区必须回到 pass（证明红的是这一条）
    monkeypatch.setattr(VR, "unverified_statement_refs",
                        lambda root, plans: {"checked": True, "problems": [], "refs": [],
                                             "missing": [], "total": 0, "note": ""})
    off = _gate(st, report)
    assert off.status["acceptance"] == "pass", _acc_detail(off)
    monkeypatch.undo()

    # ---- 绿：派 V 走查那一趟该做的事（`verify_proof` 的产物就是这一行）
    stmt = next(r for r in st.rows("statements") if str(r.get("stmt_id")) == "0000")
    VR.record_verification(ws, statement_id="0000",
                           proof_text=str(stmt.get("proof_text") or ""),
                           verdict={"verdict": "成立"}, verifier="agent-V", secretary_judge={"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"})
    _seal(ws, st)
    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", _acc_detail(green)
    assert _acc_row(green, "R6")["detail"]["verifications_backlog"]["missing"] == [], \
        _acc_row(green, "R6")["detail"]["verifications_backlog"]

    # ---- 负控②：签的是「有毛病」也算"有对应行"（这一档只问有没有人看）
    VR.record_verification(ws, statement_id="0000",
                           proof_text=str(stmt.get("proof_text") or ""),
                           verdict={"verdict": "有毛病", "defect_step": 1,
                                    "why": "第 1 步没有依据"}, verifier="agent-V", secretary_judge={"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"})
    _seal(ws, st)
    again = _gate(st, report)
    assert again.status["acceptance"] == "pass", _acc_detail(again)
    r6b = _acc_row(again, "R6")
    assert r6b["state"] == "computed", r6b
    # 但"有行 ≠ 签住了"这件事必须在审计期看得见（这一条只管有没有人看）
    from agentflow import verify as VY

    rep_v = VY.verify_all(st)
    # 这条命题是 `heuristic` ⇒ 不归 `proof_review` 那条审计判据管（反真空）
    assert [i for i in rep_v.issues if i.code == VR.CODE_AUDIT] == [], rep_v.issues


# ============================== V2FIX：签住在 pending 的那一签也算「有人签过」
#
# 本仓的主路是「先签后收录」：V 在命题还没号时审、签落
# `verifications/pending/<载体 sha>.jsonl`（`record_pending_sign`），B 收录拿到号之后
# 只在那一行上回写 `statement_id`（`vsigns.bind_pending_claim`，不搬文件）。
# 而 `unverified_statement_refs` 改前只问 `verifications/<号>.jsonl` 这个文件在不在
# ⇒ 只要某计划 `history` 带 `statement_id` 而签住在 pending，P6 就掉 `unknown`
# （lp-ball-10 / lp-ball-12 的现场）。下面三条钉的就是这个形态：
# ① 已认领的 pending 签算在（正控）+ 把 pending 那一路打桩掉必回红（反真空）；
# ② 已认领、但尾行签不住（`verdict=有毛病`）⇒ 仍 missing（负控）；
# ③ 未认领的 pending（行上还没有号）⇒ 仍 missing（负控）。


def _plan_naming_statement(st: Store, statement_id: str = "0000") -> list[dict]:
    """把 `statement_id` 写进那份计划第 1 轮的 history（真机形态：F 交了论证）。"""
    plan = dict(st.rows("attack_plans")[0])
    plan["history"] = [dict(h) for h in plan["history"]]
    plan["history"][0]["statement_id"] = statement_id
    with st.tx("attack_plans", actor="test", note="closing:statement_id") as tx:
        tx.upsert("attack_plans", plan)
    return [plan]


def _sign_in_pending(ws: pathlib.Path, *, verdict: dict, secretary_judge: dict) -> dict:
    """按生产写口把一签落进 pending（不手写台账）；返回那一行。"""
    from agentflow import verifications as VR

    return VR.record_pending_sign(
        ws, proof_text="（逐步论证）", verdict=dict(verdict),
        object_path="manuscripts/F/f-proof-000000.md",
        secretary_judge=dict(secretary_judge), manuscript="", legacy_inline=True)


def _claim_pending(ws: pathlib.Path, row: dict, statement_id: str) -> dict:
    """按生产认领口把那一签认给 `statement_id`（只回写号，文件不搬）。"""
    from agentflow import verifications as VR
    from agentflow import vsigns as VS

    key = str(row.get("object_sha256") or row.get("proof_sha256") or "")
    got = VS.bind_pending_claim(
        ws, claim={"ledger": (f"{VR.VERIFICATIONS_DIR}/{VR.PENDING_DIR_NAME}/{key}.jsonl"
                              f"#{row.get('verification_id')}"),
                   "verification_id": str(row.get("verification_id") or ""),
                   "proof_sha256": str(row.get("proof_sha256") or "")},
        statement_id=statement_id)
    assert got.get("bound") is True, got
    return got


def test_a_plan_statement_signed_in_pending_is_not_unknown(
        tmp_path: pathlib.Path, monkeypatch):
    """③a（lp-ball-12 现场）：签只在 pending、且已认领给那条命题 ⇒ P6 不再是 `unknown`。

    底座是 `_research_ready`（八环节本来就全过）。把某个计划的 `history` 造上
    `statement_id="0000"`、再让那一签只住在 `verifications/pending/<载体 sha>.jsonl`
    （收录时只回写号、不搬文件）—— 改前这一格读成 `unknown`（理由逐字：
    「`verifications` 里没有它们对应的行」），改后必须读成「有人审过它」。

    ④ 反真空（同一个用例里）：把 `_claimed_pending_rows` 打桩成恒空 ⇒ 同一份盘必须
    回红。没有这一条，"绿"可能只是那一格恒真。
    """
    from agentflow import verifications as VR

    st, report, ws = _research_ready(tmp_path)
    plans = _plan_naming_statement(st)
    _claim_pending(ws, _sign_in_pending(
        ws, verdict={"verdict": "成立", "findings": []},
        secretary_judge={"checked": True, "axis": "clean",
                         "decision": "没问题", "reason": "夹具：秘书判 clean"}),
        "0000")

    refs = VR.unverified_statement_refs(ws, plans)
    assert refs["checked"] is True, refs["problems"]
    assert refs["total"] == 1, refs
    assert refs["missing"] == [], (
        "签住在 `verifications/pending/` 且已认领给这一条命题，却仍被读成"
        f"『没有对应的行』⇒ P6 会掉 unknown：{refs['refs']}")
    one = refs["refs"][0]
    assert one["pending_rows"] == 1 and one["pending_signable"] is True, one

    green = _gate(st, report)
    assert green.status["acceptance"] == "pass", _acc_detail(green) or green.to_dict()
    assert _acc_row(green, "R6")["detail"]["verifications_backlog"]["missing"] == [], \
        _acc_row(green, "R6")

    # ---- ④ 反真空：把 pending 那一路打桩掉 ⇒ 同一份盘必须回红（绿的是那一路）
    monkeypatch.setattr(VR, "_claimed_pending_rows",
                        lambda root, statement_id="": ([], []))
    off = VR.unverified_statement_refs(ws, plans)
    assert [r["statement_id"] for r in off["missing"]] == ["0000"], off
    red = _gate(st, report)
    assert red.status["acceptance"] == "unknown", red.to_dict()
    assert _acc_row(red, "R6")["detail"]["verifications_backlog"]["missing"] == ["0000"], \
        _acc_row(red, "R6")


def test_negative_control_a_claimed_pending_sign_that_does_not_sign_is_still_missing(
        tmp_path: pathlib.Path):
    """③b 负控：认领了、但尾行签不住（`verdict=有毛病` 且秘书轴 fault）⇒ 仍 missing。

    认领只回写 `statement_id`、不改判词 ⇒ "行上有号"不等于"这一条被签过"。这一条钉的是
    三态不许折平：把"认领了但判定有毛病"读成"有人签过"，等于让一条被否决的证明混过 P6。
    """
    from agentflow import verifications as VR

    st, report, ws = _research_ready(tmp_path)
    plans = _plan_naming_statement(st)
    _claim_pending(ws, _sign_in_pending(
        ws, verdict={"verdict": "有毛病", "defect_step": 1, "why": "第 1 步没有依据"},
        secretary_judge={"checked": True, "axis": "fault",
                         "decision": "有毛病", "reason": "夹具：秘书判 fault"}),
        "0000")

    refs = VR.unverified_statement_refs(ws, plans)
    assert refs["checked"] is True, refs["problems"]
    assert [r["statement_id"] for r in refs["missing"]] == ["0000"], refs
    one = refs["refs"][0]
    assert one["pending_rows"] == 1 and one["pending_signable"] is False, one
    assert "签不住" in one["why"], one
    red = _gate(st, report)
    # 2026-12-13：这一格从 `unknown` 变 `blocked_pending_fix` —— 判词行是「有毛病」、
    # 秘书轴也是 fault（盘上就有一条站得住的缺陷），而板上没有任何修复义务 ⇒ 交付门
    # 按"缺陷没人被派去修"读（`readings.pending_fix.unopened`）。这是"确定的坏压过
    # 没查成"（与 `closing_verdict` 的判序同一条纪律），不是放宽：P6 那一半仍然
    # missing（上面两行断言逐字未动），门仍然不绿。
    assert red.status["acceptance"] == CL.BLOCKED_PENDING_FIX, red.to_dict()
    assert dict(red.readings.get("pending_fix") or {}).get("unopened"), red.readings


def test_negative_control_an_unclaimed_pending_sign_is_still_missing(
        tmp_path: pathlib.Path):
    """③c 负控：pending 里那一签没有认领（行上还没有号）⇒ 仍 missing。

    未认领的行不属于任何命题（`_claimed_pending_rows` 的口径）：它只说明"V 审过某一份
    还没号的载体"，不能替这条命题背书 —— 否则任何 pending 签都能让任意命题的 P6 变绿。
    """
    from agentflow import verifications as VR

    st, report, ws = _research_ready(tmp_path)
    plans = _plan_naming_statement(st)
    _sign_in_pending(
        ws, verdict={"verdict": "成立", "findings": []},
        secretary_judge={"checked": True, "axis": "clean",
                         "decision": "没问题", "reason": "夹具：秘书判 clean"})

    refs = VR.unverified_statement_refs(ws, plans)
    assert refs["checked"] is True, refs["problems"]
    assert [r["statement_id"] for r in refs["missing"]] == ["0000"], refs
    one = refs["refs"][0]
    assert one["pending_rows"] == 0 and one["pending_signable"] is False, one
    red = _gate(st, report)
    assert red.status["acceptance"] == "unknown", red.to_dict()


def test_pending_ledger_corruption_matters_only_when_the_fallback_decides(
        tmp_path: pathlib.Path):
    """第二路的坏行只在"答案由它给"时承重（读数精度，不折平）。

    两侧：① 已认领的那一签签得住 ⇒ 答案已经成立，另一本 pending 台账里读不出来的行
    不该把整格「攻」连坐成 `unknown`；② 没有认领到任何行（答案正是第二路给的"没有"）
    ⇒ 那一行坏行可能藏着一份签住的签，必须记"没查成"（`checked=False`），
    既不折成"确实没有"、也不折成"有"。
    """
    from agentflow import verifications as VR

    st, report, ws = _research_ready(tmp_path)
    plans = _plan_naming_statement(st)
    row = _sign_in_pending(
        ws, verdict={"verdict": "成立", "findings": []},
        secretary_judge={"checked": True, "axis": "clean",
                         "decision": "没问题", "reason": "夹具：秘书判 clean"})
    _claim_pending(ws, row, "0000")
    #: 一本与这条命题无关、读不动的 pending 台账（模拟盘上坏行）：
    bad_ledger = ws / "verifications" / "pending" / f"{'f' * 64}.jsonl"
    bad_ledger.write_text('{"verification_id": "u-999999"\n', encoding="utf-8")

    ok = VR.unverified_statement_refs(ws, plans)
    assert ok["checked"] is True and ok["missing"] == [], ok

    # ---- ② 把那一签的认领撤掉（行上不再有号）⇒ 答案由第二路的"没有"给出 ⇒ 必须没查成。
    pending_file = VR.pending_ledger_path(
        ws, str(row.get("object_sha256") or row.get("proof_sha256") or ""))
    cleared = [{**dict(r), "statement_id": "", "stmt_id": "", "claimed_at": ""}
               for r in (VR.pending_rows(ws)[0])]
    pending_file.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in cleared),
                            encoding="utf-8")
    unknown = VR.unverified_statement_refs(ws, plans)
    assert unknown["checked"] is False, unknown
    assert unknown["problems"], unknown
    red = _gate(st, report)
    assert red.status["acceptance"] == "unknown", red.to_dict()


# ============================================================ 论文对应表那一格（业主 2026-10-22）
#
# 这一格是一格读数（不进 `DEFAULT_CHECKS`：八格的语义与退出码一个都不动），
# 但它的三态必须能单独造红，而且"没交表"必须是 blocker —— 否则上面那些
# "就绪工作区"的夹具顺手把这条闸门废掉了也没人知道。

def test_the_mapping_cell_is_green_only_when_the_table_travels_with_the_paper(
        tmp_path: pathlib.Path):
    """正控：夹具写出合法三份 ⇒ `readings["mapping"]["state"]=="pass"`、无 mapping 发现。"""
    st, report = _good(tmp_path)
    rep = _gate(st, report)
    got = rep.readings["mapping"]
    assert got["state"] == "pass", got
    assert got["rows"] == 0 and got["envs"] == 0, got
    assert [f for f in rep.findings if f.check == "mapping"] == []
    assert "mapping" not in rep.status, "这一格是读数，不是第九格"


def test_a_paper_without_a_mapping_table_blocks_the_gate(tmp_path: pathlib.Path):
    """负控：有正文、论文包里没有对应表 ⇒ `fail` + `mapping_package_missing`（blocker）。"""
    st, report = _good(tmp_path)
    for name in (PM.MAPPING_JSON_NAME, PM.MAPPING_MD_NAME, PM.APPENDIX_FILE_NAME):
        (st.root / "out" / "package" / name).unlink()
    rep = _gate(st, report)
    got = rep.readings["mapping"]
    assert got["state"] == "fail", got
    assert [p["kind"] for p in got["problems"]] == ["mapping_package_missing"], got["problems"]
    mine = [f for f in rep.findings if f.check == "mapping"]
    assert [f.code for f in mine] == ["mapping_package_missing"], mine
    assert mine[0].level == "blocker", mine[0]
    assert rep.machine_pass is False


def test_no_paper_and_no_table_is_unknown_not_a_pass(tmp_path: pathlib.Path):
    """三态：没有正文也没有表 ⇒ `unknown`（不适用），不是 pass，也不产生 blocker。"""
    root = tmp_path / "empty-project"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init(force=True)
    rep = _gate(st, None, project_dir=root)
    got = rep.readings["mapping"]
    assert got["state"] == "unknown", got
    assert got["reason"].strip(), "没查成的那一档必须说明为什么"
    assert [f for f in rep.findings if f.check == "mapping"] == []
