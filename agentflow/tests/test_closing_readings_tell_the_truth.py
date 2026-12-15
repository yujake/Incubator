# -*- coding: utf-8 -*-
"""五条「读数与真值不符」的修法判据（2026-11-28，`temp/fixreadings/`）。

## 这一份守什么

五条都不是"门不够严"，而是「读数说的是不是真话」。所以每一条都配一条反真空：
把修法摘掉（退回改前那种读法）⇒ 同一条断言必须红。

| # | 读数说谎的形态 | 修法 | 判据 | 反真空 |
|---|---|---|---|---|
| ① | 零承重断言 ⇒ `not_applicable` ⇒ pass | 记 `na` + `why` 逐字（`na` 不进八格分母；`unknown` 只留给"有对象但查不成"） | `test_zero_load_bearing_*` | 打桩回 `pass` / `unknown` 各一条 ⇒ 断言红 |
| ② | 验收行只数总数（min=2 由引理 + T1 满足，T2 没有） | 「用户点名的目标」逐条核：论文断言 → 台账行 → 稿+签 | `test_targets_*` | 只数总数（打桩回计数）⇒ 断言红 |
| ③ | 上报串把「余额」印成「花销」 | 余额 / 上限 / 已用 三个数各自带名字；上限读寄存器 | `test_budget_*` | 把标签换回旧串 ⇒ 断言红 |
| ④ | 同一份论文两个 doc 行（accepted / in_review），门读旧行、M 报新行 | 读数点名「两行各是什么、门读哪一行」 | `test_two_document_rows_*` | 两份不同标题的稿不许被并成一组 |
| ⑤ | 4 份签 `statement_id` 空、第 5 份挂在 concept 上 | 读数 `sign_without_statement` 逐份列出 | `test_signs_*` | 把号补对 ⇒ 断言红 |

纪律（与其它收工门判据一致）：不碰 `DEFAULT_CHECKS` 的格数与内容；四条新读数只落
`readings`，不改 `status` / `machine_pass` / 退出码（② 那一条是 `acceptance` 行自己的
判定，它本来就在八格之内）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow import closing as CL
from agentflow import proofregistry as PR
from agentflow import sessions as SS
from agentflow import vsigns as VS
from agentflow.llmseam import LlmSeam, SeamSpend
from agentflow.store import Store

TS = "2026-01-01T00:00:00+00:00"

#: 一份 64 位小写十六进制的 sha（签文件的名字；内容与 `verify` 无关，只要求形状）。
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


# ============================================================ 夹具

def _store(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init(force=True)
    return st


def _claim(claim_id: str, cites: list[str], *, kind: str = "heuristic") -> dict:
    one = {"claim_id": claim_id, "text": f"断言 {claim_id}", "citations": list(cites),
           "evidence_kind": kind, "section": "1"}
    if kind == "proof_review":
        one["disclaimer"] = "逐行审阅过的证明，未经机器检查"
    return one


def _add_doc(st: Store, doc_id: str, *, status: str = "draft",
             title: str = "一篇论文", claims: list[dict] | None = None,
             created_at: str = TS, sha: str = "", reviewed: bool = False) -> None:
    row = {"doc_id": doc_id, "kind": "paper", "title": title, "status": status,
           "created_at": created_at, "claims": claims or [_claim("c1", ["lit:0001"])]}
    if sha:
        row["content_sha256"] = sha
    if reviewed:
        # 2026-12-15：「G↔H 同型于 F↔V」之后，交付的 paper 行没有当前版 H 审校记录
        # 会拦收工门（`review_verdict` 与 `acceptance`）。这一份夹具里没有 `main.tex`，
        # 所以按老行形态给判词（`hreviews.review_standing` 读成 current/unpinned）。
        row["review_verdict"] = "成立"
        row["reviewed_at"] = TS
        row["reviewed_by"] = "agent-H"
    with st.tx("documents", actor="test") as tx:
        tx.upsert("documents", row)


def _add_statement(st: Store, stmt_id: str, *, proof: str = "P",
                   manuscript: str = "") -> dict:
    row = {
        "stmt_id": stmt_id, "origin": "own_result", "kind": "theorem",
        "statement_full": f"命题 {stmt_id}", "proof_text": proof,
        "created_at": TS, "created_by": "test",
        "quote_reason": "我方自产命题，没有外部引文要比对",
        "bits": {"proof": True, "reviewed": True,
                 "evidence": {"proof_source": "own", "proof_process": proof,
                              "reviewed_by": {"verification_id": "v-000001",
                                              "round": "V-0001",
                                              "verdict": "no_defect"}}},
    }
    if manuscript:
        row["manuscripts"] = {"1": manuscript}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    return row


def _write_manuscript_and_sign(root: pathlib.Path, rel: str, proof: str,
                               statement_id: str = "") -> str:
    """在盘上落一份稿 + 它的签侧文件（认签看（稿路径, 正文 sha））。"""
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# 稿\n" + proof + "\n", encoding="utf-8")
    sha = PR.proof_sha(proof)
    d = root / "out" / "vsigns"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{sha}.json").write_text(json.dumps({
        "artifact_path": rel, "artifact_sha": sha, "statement_id": statement_id,
        "verdict": "成立", "streak": 3, "need": 3, "at": TS, "passes": [],
    }, ensure_ascii=False), encoding="utf-8")
    return sha


def _write_targets(root: pathlib.Path, rows: list[dict]) -> None:
    p = root / CL.ACCEPTANCE_TARGETS_NAME
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"checks": rows}, ensure_ascii=False), encoding="utf-8")


# ============================================================ ① 零承重 ⇒ na

def _zero_bearing_workspace(tmp_path: pathlib.Path) -> Store:
    """有稿、有命题、有 `proof_review` 断言 —— 就是没有一条 `grade=theorem` 的断言。"""
    st = _store(tmp_path / "ws")
    _add_statement(st, "0001")
    _add_doc(st, "0001", claims=[_claim("c1", ["lit:0001"], kind="proof_review")])
    return st


def _zero_bearing_problems(st: Store) -> list[str]:
    """① 的断言本体：这一格必须是 `na` + `why` 逐字，且不是 fail / unknown。"""
    rep = CL.ClosingReport()
    CL._check_load_bearing(rep, st)
    lb = dict(rep.readings.get("load_bearing") or {})
    problems: list[str] = []
    if rep.status.get("load_bearing") != "na":
        problems.append(f"status 是 {rep.status.get('load_bearing')!r}，不是 na")
    if lb.get("state") != "not_applicable":
        problems.append(f"读数 state 是 {lb.get('state')!r}，不是 not_applicable")
    if lb.get("na") is not True:
        problems.append(f"读数没有 na=True：{lb!r}")
    if "本文没有声明任何承重断言 ⇒ 这一格没有可判对象" not in str(lb.get("why") or ""):
        problems.append(f"why 没有逐字说清「没有可判对象」：{lb.get('why')!r}")
    if rep.status.get("load_bearing") == "fail":
        problems.append("记成了 fail —— 业主口径：不是让闸去要求")
    if rep.status.get("load_bearing") == "unknown":
        problems.append("记成了 unknown —— `unknown` 只留给「有对象、却查不成」")
    return problems


def test_zero_load_bearing_claims_are_na_not_pass(tmp_path: pathlib.Path) -> None:
    """① 零承重断言 ⇒ `na` + `why` 逐字（改前是 `pass` + `not_applicable`，
    R4 第一版是 `unknown`）。

    真机 ode-cdc 的 `7/8 pass` 里，"T2 没证住"在八格里 0 次出现 —— 因为整篇稿一条
    承重断言都没写，这一格直接绿了。`pass` 要求判过；这里连判决对象都没有 ⇒ `na`。
    """
    st = _zero_bearing_workspace(tmp_path)
    assert _zero_bearing_problems(st) == [], _zero_bearing_problems(st)
    # 反真空：这一格不是"空台账"那一条（三张表里真的有稿有命题）。
    rep = CL.ClosingReport()
    CL._check_load_bearing(rep, st)
    assert CL._no_judgeable_rows(st, CL.LOAD_BEARING_TABLES)[0] is False


def test_antivacuum_folding_zero_load_bearing_back_to_pass_turns_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 反真空：把这一格打桩回改前那种读法（pass + not_applicable）⇒ 断言必须红。"""
    st = _zero_bearing_workspace(tmp_path)

    def _old(rep: CL.ClosingReport, store: object) -> None:  # noqa: ARG001
        rep.status["load_bearing"] = "pass"
        rep.readings["load_bearing"] = {"state": "not_applicable"}

    monkeypatch.setattr(CL, "_check_load_bearing", _old)
    problems = _zero_bearing_problems(st)
    assert problems, "打桩回 pass 之后断言居然还是绿的 —— 这条判据没有接线"
    assert any("pass" in p for p in problems), problems


def test_antivacuum_folding_zero_load_bearing_back_to_unknown_turns_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 反真空（另一半）：打桩回 R4 第一版的 `unknown` ⇒ 断言同样必须红。

    这一半防的是"把 `unknown` 当成万能第四态"：零承重断言没有可判对象，记
    `unknown` 会让 `closing_machine_gate` 把这一格当"没查成"，于是零承重论文
    永远收不了工（本路要解的那个撞车）。
    """
    st = _zero_bearing_workspace(tmp_path)

    def _r4(rep: CL.ClosingReport, store: object) -> None:  # noqa: ARG001
        rep.status["load_bearing"] = "unknown"
        rep.readings["load_bearing"] = {"state": "unknown", "why": "本文没有声明任何承重断言 ⇒ 这一格没查成"}

    monkeypatch.setattr(CL, "_check_load_bearing", _r4)
    problems = _zero_bearing_problems(st)
    assert problems, "打桩回 unknown 之后断言居然还是绿的 —— 这条判据没有接线"
    assert any("unknown" in p for p in problems), problems


# ============================================================ ② 目标逐条计

def _targets_workspace(tmp_path: pathlib.Path, *, targets: list[dict] | None,
                       min_n: int = 2) -> Store:
    """两条走到审阅档的命题（T1 + 一条引理），论文里 T2 只有文献重述（无台账行）。"""
    st = _store(tmp_path / "ws")
    root = st.root
    # T1：稿 + 签（认签看（稿路径, 正文 sha））。签走仓库里的唯一夹具写法
    # `_credential_fixture.issue_credential`（三行 v-review + 一份签文件）——不然
    # `content_leg_unmet` 的「造」那一支会另报一条"没有一份签过的稿"，把本路要测的
    # 那一条盖掉。
    proof = "T1 的证明"
    rel = "manuscripts/F/f-proof-000001.md"
    _add_statement(st, "0001", proof=proof, manuscript=rel)
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("## 证明\n" + proof + "\n", encoding="utf-8")
    from _credential_fixture import issue_credential

    issued = issue_credential(root, proof_text=proof, statement_id="0001",
                              manuscript=rel, artifact_path=rel)
    assert issued.get("written") is True or issued.get("idempotent") is True, issued
    # 引理：只在册、有审过的位记录（凑够"总数 2"，对应真机的 stmt:000037）
    _add_statement(st, "0002", proof="引理的证明")
    _add_doc(st, "0001", claims=[
        _claim("c1", ["stmt:0001"], kind="proof_review"),   # T1
        _claim("c2", ["lit:0004"], kind="heuristic"),       # T2 只有文献重述
    ], reviewed=True)
    row = {"id": "L3", "name": "造（我方命题走到逐行审阅档）",
           "kind": "reviewed_proof_rows", "min": min_n}
    if targets is not None:
        row["targets"] = targets
    _write_targets(root, [row])
    return st


def _acceptance_row(rep: CL.ClosingReport) -> dict:
    return next(r for r in rep.readings["acceptance"]["rows"]
                if str(r.get("kind")) == "reviewed_proof_rows")


def _target_problems(rep: CL.ClosingReport) -> list[str]:
    """② 的断言本体：got 只数逐条满足的、该行不 pass、why 点名缺的那条。"""
    row = _acceptance_row(rep)
    problems: list[str] = []
    if row.get("got") != 1:
        problems.append(f"got={row.get('got')!r}，而两个目标只满足一个")
    if row.get("ok") is not False:
        problems.append(f"ok={row.get('ok')!r}，逐条核没满足时不许 pass")
    if rep.status.get("acceptance") == "pass":
        problems.append("整格 acceptance 仍记 pass —— 逐条缺的那一条没有进判定")
    why = str(row.get("reason") or "")
    if "T2" not in why:
        problems.append(f"why 没有点名缺的那条 T2：{why!r}")
    if "c2" not in why:
        problems.append(f"why 没有点名论文里承载它的断言（c2）：{why!r}")
    targets = list((row.get("detail") or {}).get("targets") or [])
    if [t.get("id") for t in targets] != ["T1", "T2"]:
        problems.append(f"detail.targets 不是逐条读数：{targets!r}")
    if not any(t.get("id") == "T2" and t.get("met") is False for t in targets):
        problems.append("detail.targets 里 T2 没有记成未满足")
    return problems


def test_targets_are_counted_one_by_one_not_by_the_total(
        tmp_path: pathlib.Path) -> None:
    """② 两次验收目标只满足一条 ⇒ 这一行不是 pass，且 why 点名缺的那条（T2）。

    真机现场：`min=2` 由 `stmt:000037`（引理）+ `stmt:000038`（T1）满足，而用户点名
    的 T2 一条都没有；改前这一行照样 pass。现在按业主 2026-11-28 口径：一条目标算满足，
    必须论文里承载它的断言能指到一条「台账行」，且那一行有稿+签。
    """
    st = _targets_workspace(tmp_path, targets=[
        {"id": "T1", "name": "连续依赖性", "paper_claims": ["c1"]},
        {"id": "T2", "name": "连续可微依赖性", "paper_claims": ["c2"]},
    ])
    rep = CL.ClosingReport()
    CL._check_acceptance(rep, st, ".")
    assert _target_problems(rep) == [], _target_problems(rep)
    # 论文↔台账的三格映射（与 `fix-g-bearing` 同名同义）在同一份读数里：
    mapping = _acceptance_row(rep)["detail"]["paper_ledger"]
    assert mapping["in_paper_not_in_ledger"], mapping
    assert any(x["claim_id"] == "c2" for x in mapping["in_paper_not_in_ledger"]), mapping


def test_antivacuum_counting_the_total_only_turns_the_target_row_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 反真空：把逐条核摘掉（退回"只看计数"）⇒ 同一夹具这一行变 pass、断言红。

    这正是改前的行为：`got=2 ≥ min=2` ⇒ pass。判据必须抓得住它，否则"逐条核"只是
    一句注释。
    """
    st = _targets_workspace(tmp_path, targets=[
        {"id": "T1", "name": "连续依赖性", "paper_claims": ["c1"]},
        {"id": "T2", "name": "连续可微依赖性", "paper_claims": ["c2"]},
    ])
    monkeypatch.setattr(CL, "_reviewed_targets_reading",
                        lambda *a, **k: (2, {}, []))  # noqa: ARG005 —— 只看计数
    rep = CL.ClosingReport()
    CL._check_acceptance(rep, st, ".")
    row = _acceptance_row(rep)
    assert row.get("got") == 2 and row.get("ok") is True, row
    assert rep.status.get("acceptance") == "pass", rep.status
    problems = _target_problems(rep)
    assert problems, "退回只看计数之后断言还是绿的 —— 这条判据没有接线"


def test_a_multi_target_row_without_targets_is_unknown(
        tmp_path: pathlib.Path) -> None:
    """② 多目标却只报总数、又没写 `targets` ⇒ 这一行 `unknown`（不是 pass）。"""
    st = _targets_workspace(tmp_path, targets=None, min_n=2)
    rep = CL.ClosingReport()
    CL._check_acceptance(rep, st, ".")
    row = _acceptance_row(rep)
    assert row.get("state") == "unknown", row
    assert row.get("ok") is False, row
    assert rep.status.get("acceptance") != "pass", rep.status
    assert "targets" in str(row.get("reason") or ""), row.get("reason")
    assert any(f.code == "acceptance_targets_undeclared" for f in rep.findings), \
        [f.code for f in rep.findings]


# ============================================================ ③ 余额 / 已用 / 上限

def _budget_run(tmp_path: pathlib.Path, *, limit: float | None = 20.0,
                spent: float = 3.41):
    """真跑一拍：seam 的静态上限是 None，上限从「寄存器」读（20.0）；已用 3.41。"""
    import test_agent_loop as TA

    st, cond, registry, gw, root = TA._wired(
        tmp_path, {"M": [json.dumps({"final": "收工"})]}, max_steps=1)
    seam = LlmSeam(role="M", session_root=root, gateway=gw["M"], price=(0.0, 0.0),
                   usd_budget=None, budget_of=lambda: limit,
                   spend=SeamSpend(usd=spent), sid="t-budget-report")
    from agentflow.agent_loop import run_role

    run = run_role("M", "看预算", store=st, registry=registry, conductor=cond, seam=seam,
                   workspace_root=str(root), sid="t-budget-report", from_env=False,
                   max_steps=1)
    assert run.stop_reason == "final", run.to_dict()
    events, problems = SS.read_session(root, sid="t-budget-report")
    assert not problems, problems
    notes = [str(e.get("note") or "") for e in events
             if e.get("kind") == "agent_note" and str(e.get("note") or "").startswith("步数报告")]
    assert notes, "这一拍没有落步数报告 ⇒ 夹具没跑到那条上报"
    return notes[-1], gw["M"].prompts[-1]


def _budget_problems(note: str, prompt: str = "") -> list[str]:
    """③ 的断言本体：三个数各自带名字、各自等于真值，且「花销」不许装余额。"""
    problems: list[str] = []
    if "余额 16.590000 美元" not in note:
        problems.append(f"上报串里没有「余额 16.590000」：{note!r}")
    if "上限 20.000000" not in note:
        problems.append(f"上报串里没有「上限 20.000000」：{note!r}")
    if "已用 3.410000" not in note:
        problems.append(f"上报串里没有「已用 3.410000」：{note!r}")
    if "花销 16.590000" in note:
        problems.append(f"把余额印成了「花销」：{note!r}")
    if "未设置上限" in note:
        problems.append(f"有寄存器（20.0）却说「未设置上限」：{note!r}")
    if prompt and "余额 16.590000 美元" not in prompt:
        problems.append(f"每步 user 消息里那一行不是同一份读数：{prompt[-300:]!r}")
    return problems


def test_the_step_report_keeps_left_spent_and_limit_apart(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 已知预算夹具 ⇒ 上报串里余额 / 上限 / 已用 三个数各自等于真值。

    真机：M 在信箱里读到 G 的「花销 16.591480（已用 3.408520）」，以为 G 花了 16.59、
    实际只花 3.41 —— 两个数都为真，被标签读反了。上限还必须读寄存器（`budget.json`），
    不能因为静态 `usd_budget` 是 None 就说「未设置上限」。
    """
    note, prompt = _budget_run(tmp_path)
    assert _budget_problems(note, prompt) == [], _budget_problems(note, prompt)


def test_antivacuum_swapping_left_and_spent_turns_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：把 `_budget_text` 打桩回改前那个串（余额当「花销」印）⇒ 断言红。"""
    monkeypatch.setattr(
        AL.AgentLoop, "_budget_text",
        lambda self: "16.590000 美元（上限 20.000000，已用 3.410000，读数来自 per_seam）")
    note, _prompt = _budget_run(tmp_path)
    assert "余额 16.590000" not in note, "打桩没生效（上报串还是新形状）"
    problems = _budget_problems(note)
    assert problems, "余额被印成「花销」之后断言还是绿的 —— 这条判据没有接线"


# ============================================================ ④ 同一份论文两行

def _two_version_store(tmp_path: pathlib.Path) -> Store:
    st = _store(tmp_path / "ws")
    _add_doc(st, "000000", status="in_review", created_at="2026-01-01T00:00:00+00:00",
             sha=SHA_A, claims=[_claim("claim-1", ["stmt:0001"], kind="proof_review")])
    _add_doc(st, "000001", status="accepted", created_at="2026-01-02T00:00:00+00:00",
             sha=SHA_B, claims=[_claim("claim-1", ["stmt:0001"], kind="proof_review")])
    with st.tx("review_findings", actor="test") as tx:
        tx.upsert("review_findings", {
            "finding_id": "000001", "doc_id": "000000", "kind": "overclaim",
            "level": "error", "target": "section:3", "evidence": "夹具：H 读出来的",
            "message": "这一条说得比证据多", "status": "open", "created_at": TS})
    return st


def _document_problems(reading: dict) -> list[str]:
    """④ 的断言本体：必须点名"同一份论文两行、各是什么状态、门读哪一行"。"""
    problems: list[str] = []
    groups = list(reading.get("groups") or [])
    if len(groups) != 1:
        return [f"没有把两行归成一组：{groups!r}"]
    g = groups[0]
    if g.get("doc_ids") != ["000000", "000001"]:
        problems.append(f"doc_ids 不对：{g.get('doc_ids')!r}")
    if g.get("statuses") != {"000000": "in_review", "000001": "accepted"}:
        problems.append(f"没把两行各自的状态写出来：{g.get('statuses')!r}")
    if g.get("statuses_consistent") is not False:
        problems.append("两行状态不同却记成一致")
    if (g.get("current") or {}).get("doc_id") != "000001":
        problems.append(f"「这篇论文算哪一行」没点名最新的那一行：{g.get('current')!r}")
    if [x.get("doc_id") for x in (g.get("gate_reads") or [])] != ["000000"]:
        problems.append(f"没点名门读的是挂 open findings 的那一行：{g.get('gate_reads')!r}")
    why = str(g.get("why") or "")
    for needle in ("同一份论文", "in_review", "accepted", "门读的是 000000"):
        if needle not in why:
            problems.append(f"why 少了「{needle}」：{why!r}")
    return problems


def test_two_document_rows_for_one_paper_name_both_statuses(
        tmp_path: pathlib.Path) -> None:
    """④ 同一份论文两个 doc 行 ⇒ 读数点名两行各是什么、门读哪一行。"""
    st = _two_version_store(tmp_path)
    reading = CL.document_versions_reading(st)
    assert reading.get("checked") is True, reading
    assert _document_problems(reading) == [], _document_problems(reading)
    # 接线：收工报告里真的有这一格读数（不是只写了函数）。
    rep = CL.check_closing(st, sid=None)
    assert "document_versions" in rep.readings, list(rep.readings)


def test_antivacuum_two_different_papers_are_not_merged_into_one_group(
        tmp_path: pathlib.Path) -> None:
    """④ 反真空：标题不同的两份稿不许被并成"同一份论文两行"。"""
    st = _store(tmp_path / "ws")
    _add_doc(st, "000000", status="in_review", sha=SHA_A, title="论文甲")
    _add_doc(st, "000001", status="accepted", sha=SHA_B, title="论文乙")
    reading = CL.document_versions_reading(st)
    assert reading.get("checked") is True, reading
    assert reading.get("groups") == [], reading
    # 把两份并成同一个标题 ⇒ 同一个判据立刻报出两行（证明它比的是标题，不是恒绿）。
    _add_doc(st, "000002", status="revised", title="论文甲")
    again = CL.document_versions_reading(st)
    assert again.get("count") == 1, again
    assert again["groups"][0]["doc_ids"] == ["000000", "000002"], again["groups"][0]


# ============================================================ ⑤ 签缺 statement_id

def _signs_workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    """两种异常签各一份：空 `statement_id` / 指向 concept（而稿归另一条命题）。"""
    st = _store(tmp_path / "ws")
    root = st.root
    p1 = "manuscripts/F/f-proof-000001.md"
    p2 = "manuscripts/F/f-proof-000002.md"
    _add_statement(st, "000001", proof="T1 的证明", manuscript=p1)
    _add_statement(st, "000070", proof="T2 的证明", manuscript=p2)
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            "stmt_id": "000002", "kind": "concept", "origin": "own_result",
            "statement_full": "概念", "created_at": TS, "created_by": "test",
            "quote_reason": "概念行，没有外部引文要比对"})
    _write_manuscript_and_sign(root, p1, "T1 的证明", "")       # 空号
    _write_manuscript_and_sign(root, p2, "T2 的证明", "000002")  # 挂到 concept 上
    return root


def _sign_problems(reading: dict) -> list[str]:
    """⑤ 的断言本体：空号与指向别条各报一条，并点名持有者。"""
    problems: list[str] = []
    if reading.get("checked") is not True:
        return [f"读数没查成：{reading!r}"]
    empty = list(reading.get("statement_id_empty") or [])
    elsewhere = list(reading.get("points_elsewhere") or [])
    if len(empty) != 1:
        problems.append(f"空 statement_id 的签报了 {len(empty)} 条（应 1 条）：{empty!r}")
    elif empty[0].get("holders") != ["000001"]:
        problems.append(f"空号签没点名持有者：{empty[0]!r}")
    if len(elsewhere) != 1:
        problems.append(f"指向别条的签报了 {len(elsewhere)} 条（应 1 条）：{elsewhere!r}")
    else:
        one = elsewhere[0]
        if one.get("statement_id") != "000002" or one.get("holders") != ["000070"]:
            problems.append(f"指向别条那条没点名「自称谁 / 归谁」：{one!r}")
        if "concept" not in str(one.get("why") or ""):
            problems.append(f"why 没说清它挂在概念行上：{one.get('why')!r}")
    return problems


def test_signs_without_a_statement_id_are_listed(tmp_path: pathlib.Path) -> None:
    """⑤ 空 `statement_id` / 指向别条各一条 ⇒ 读数各报一条（只读，不改任何判定）。"""
    root = _signs_workspace(tmp_path)
    st = Store(root)
    reading = VS.sign_without_statement_reading(root, list(st.rows("statements")), store=st)
    assert _sign_problems(reading) == [], _sign_problems(reading)
    # 接线：收工报告里真的有这一格读数，且它不改 status（只落 readings）。
    rep = CL.check_closing(st, sid=None)
    assert "sign_without_statement" in rep.readings, list(rep.readings)


def test_antivacuum_fixing_the_statement_ids_turns_the_reading_green(
        tmp_path: pathlib.Path) -> None:
    """⑤ 反真空：把两个号补对（空号补 000001、错号改 000070）⇒ 断言红。

    这一条同时证明该读数是"逐份核过的"，不是写死的两条。
    """
    root = _signs_workspace(tmp_path)
    st = Store(root)
    # 把两份签的号补对
    (root / "out" / "vsigns").mkdir(exist_ok=True)
    for p, sid in (("manuscripts/F/f-proof-000001.md", "000001"),
                   ("manuscripts/F/f-proof-000002.md", "000070")):
        proof = ("T1 的证明" if "000001" in p else "T2 的证明")
        doc = json.loads((root / "out" / "vsigns" / f"{PR.proof_sha(proof)}.json")
                         .read_text(encoding="utf-8"))
        doc["statement_id"] = sid
        (root / "out" / "vsigns" / f"{PR.proof_sha(proof)}.json").write_text(
            json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    reading = VS.sign_without_statement_reading(root, list(st.rows("statements")), store=st)
    problems = _sign_problems(reading)
    assert problems, "把号补对之后断言还是绿的 —— 这条判据没有接线"
    assert len(reading.get("ok") or []) == 2, reading


# ============================================================ 八格未变

def test_the_gate_still_has_exactly_the_same_eight_cells() -> None:
    """本路的改动一格都没动 `DEFAULT_CHECKS`（格数与内容逐字相同）。"""
    assert CL.DEFAULT_CHECKS == (
        "contradictions", "load_bearing", "delivery", "user_pending", "substance",
        "acceptance", "artifact_ledger", "literature_pending")
    assert len(CL.DEFAULT_CHECKS) == 8
