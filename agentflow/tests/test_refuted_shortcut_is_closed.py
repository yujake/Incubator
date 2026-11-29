# -*- coding: utf-8 -*-
"""判据：`refuted` 的短路口关掉，只剩证伪通道（业主 2026-11-29 裁定）。

## 业主口径（逐字，唯一依据）

> 「refuted 类需要有证伪的证据，所以仍然需要证伪稿和证伪形态 V 签，不准封。」

"不准封"指终态行仍能挂证伪稿（那是证据；见 e），不是指表外入口可以留。本文件钉两件事：

1. `table.update(patch={"status": "refuted"})`（以及只给 `construction` /
   `counterexample_valid` 的旧形状）⇒ 受控拒 + 指路，盘上一个字节都不写；
2. `statementrefute.refute_statement` 收成内部实现：唯一生产调用方是
   `refutation.refute_by_sign`（AST 现算调用图，不是靠自觉）。

## 判据（a–f，含反真空）

| # | 它钉什么 | 反真空 |
|---|---|---|
| a | `table.update(status=refuted)` ⇒ 受控拒 `refute_requires_refutation_channel` + 三步正路指路；行不动 | c 摘掉闸 ⇒ a 红 |
| b | 正控：证伪稿 + 证伪形态 V 签 ⇒ `status=refuted` / `grade=错误` / `refutation_sign` / `voided_by` 齐 | —— |
| c | 闸的两个触发面（显式 status / 只给证据格）都成立；`hard_to_prove` 不归它管；摘掉闸 ⇒ a 红 | 本用例即反真空 |
| d | `refute_statement` 的生产调用方 == `{refutation._write}`，且 `_write` 只被 `refute_by_sign` 调 | 多一个调用方 ⇒ 红 |
| e | 终态行仍能挂证伪稿（`written=True`）；闸一扩到终态 ⇒ 同一笔受控拒 | 本用例第三小节即反真空 |
| f |  neighbouring 终态不受牵连：`abandoned` 与 `hard_to_prove` 两条照常落盘 | —— |

零模型调用、零网络。彩排读数与两份 git 快照见 `temp/refshortcut/REPORT.md`。
"""
from __future__ import annotations

import ast
import json
import pathlib
import sys
import warnings

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from _credential_fixture import issue_credential          # noqa: E402
from conftest import mss_dir, seed_statement_row          # noqa: E402

from agentflow import conductor as CND                   # noqa: E402
from agentflow import depsection as DS                    # noqa: E402
from agentflow import errorstate as ES                    # noqa: E402
from agentflow import evidencebits as EB                  # noqa: E402
from agentflow import proofregistry as PR                 # noqa: E402
from agentflow import refutation as RF                    # noqa: E402
from agentflow import secretary_statement_meta as SSM     # noqa: E402
from agentflow import statementrefute as SR               # noqa: E402
from agentflow import v_defect as VD                      # noqa: E402
from agentflow import vsigns as VS                        # noqa: E402
from agentflow.agent_b import AgentB                      # noqa: E402
from agentflow.agent_b import register_statement as RS    # noqa: E402
from agentflow.store import Store                         # noqa: E402
from agentflow.tools import ROLES, build_registry         # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"
P = "000001"          # 被证伪的命题
Q = "000002"          # B 的证伪论证（"P 不成立"）
F_DRAFT = "000003"    # F 的反例论证稿（B 正常录入后成了在册命题）
P_FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
P_PROOF = "取 δ=ε，逐点验证：|x-y|<δ ⇒ |f(x)-f(y)|<ε。"
Q_FULL = "命题 000001 不成立：存在 [0,1] 上的连续函数 f 在一点不连续。"
REFUTE_BODY = (
    "第 1 步：由 stmt:000003（存在反例）取 f(x)=x（x<1/2），f(x)=x+1（x≥1/2），"
    "它在 1/2 处不连续。\n"
    "第 2 步：f 在 [0,1] 上有界且连续于除 1/2 外的一切点，故 000001 的「一致连续」"
    "断言在此反例下不成立。\n"
    "第 3 步：因此命题 000001 是错的。"
)
DRAFT_REL = "manuscripts/B/b-proof-000001.md"
P2 = "第 1 步：换一条路线。\n第 2 步：推出同一个结论。"

#: 拒信必须逐字读到的指路（模型读到的是 `ToolResult.error`）。
REFUSAL_ANCHORS: tuple[str, ...] = (
    "refuted",
    "证伪通道",
    "证伪论证稿",
    "证伪形态",
    "V 签",
    "own.refute_by_sign",
    "b-proof",
)


# ------------------------------------------------------------------ 夹具


def _ws(tmp_path: pathlib.Path, name: str = "ws") -> Store:
    ws = tmp_path / name
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    return st


def _put(st: Store, sid: str, *, full: str, proof: str, status: str = "active",
         **extra) -> dict:
    extra.setdefault("quote_reason", "夹具：探针")
    return seed_statement_row(
        st, stmt_id=sid, kind="conjecture", label=f"探针 {sid}", statement_full=full,
        proof_text=proof, origin="own_result", quote_verified=None, status=status, **extra)


def _draft(st: Store, *, rel: str = DRAFT_REL, body: str = REFUTE_BODY) -> tuple[str, str]:
    """在盘上落一份 b-proof 证伪论证稿，返回 `(路径, ## 证明 正文)`。"""
    if rel == DRAFT_REL:
        rel = f"{mss_dir('b-proof')}/b-proof-000001.md"
    path = pathlib.Path(str(st.root)) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    deps = DS.render_dependency_section(
        [{"quote": "存在反例", "stmt_id": F_DRAFT, "step": 1}])
    text = (f"# B 的证伪论证稿\n\n## 命题\n\n{Q_FULL}\n\n"
            f"## 证明\n\n{body}\n\n{deps}")
    path.write_text(text, encoding="utf-8")
    return rel, VS.manuscript_proof_body(text)


def _sign(st: Store, *, rel: str, body: str) -> dict:
    return issue_credential(str(st.root), proof_text=body, statement_id=Q,
                            manuscript=rel, artifact_path=rel, call="call-refute")


def _row(st: Store, sid: str = P) -> dict:
    return next(dict(r) for r in st.rows("statements") if str(r["stmt_id"]) == sid)


def _scene(tmp_path: pathlib.Path) -> tuple[Store, str, str]:
    """P（active）+ Q + F 稿 + 一份 b-proof 证伪论证稿；返回 `(store, 路径, 正文)`。"""
    st = _ws(tmp_path)
    _put(st, F_DRAFT, full="存在一个反例使 000001 不成立。", proof="取 1/2 处的跳跃函数。")
    _put(st, Q, full=Q_FULL, proof="（待写）")
    _put(st, P, full=P_FULL, proof=P_PROOF)
    rel, body = _draft(st)
    return st, rel, body


def _registry(st: Store):
    reg = build_registry(store=st, workspace_root=st.root, roles=tuple(ROLES),
                         strict=True).registry
    reg.bound_role = "B"
    return reg


def _call_update(reg, **kw):
    with CND.calling_as("t-shortcut", "B"):
        return reg.call("table.update", **kw)


def _code(got) -> str:
    return str(got.error or "").split("：", 1)[0]


def _verdict(st: Store, *, at: str, sid: str = P, proof: str = P_PROOF) -> None:
    path = pathlib.Path(str(st.root)) / "verifications" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"at": at, "defect_step": 2, "statement_id": sid, "stmt_id": sid,
           "verification_id": "v-000004", "proof_no": 1,
           "proof_sha256": PR.proof_sha(proof), "verdict": "有毛病",
           "secretary_judge": {"axis": "fault", "checked": True, "decision": "",
                               "defect_scope": "statement", "fault_cause": "",
                               "fault_kind": "math", "reason": "命题本身不成立",
                               "report_gap": ""}}
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")


def _seed_experiment(st: Store, sid: str) -> dict:
    row = {"experiment_id": sid, "claim": P_FULL, "claim_key": f"探针 {sid}",
           "method": "numeric", "evidence_kind": "cross_check", "result": "refutes",
           "negation_kind": "disproved",
           "counterexample": {"kind": "counterexample", "n": 9},
           "code_path": "code/probe.py", "code_hash": "0" * 16,
           "observations": {}, "certificate": None, "search_bound": {},
           "exit_code": 0, "runtime_sec": 0.1,
           "created_at": "2026-01-01T00:00:00+08:00", "created_by": "test"}
    with st.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", row)
    return row


# ------------------------------------------------------------------ a 短路口


def test_a_the_table_face_refuses_refuted_and_points_at_the_channel(tmp_path):
    """a：`table.update(patch={"status":"refuted"})` ⇒ 受控拒 + 三步正路指路；行不动。"""
    st = _ws(tmp_path)
    _put(st, P, full=P_FULL, proof=P_PROOF)
    reg = _registry(st)

    got = _call_update(
        reg, table="statements", id=P,
        patch={"status": "refuted", "construction": "取 n=1：1 不是偶数。"},
        abandon_basis="命题是假的：n=1 时结论不成立。")
    assert got.ok is False, got.error
    assert _code(got) == SSM.REFUTE_SHORTCUT_REFUSED, got.error
    text = str(got.error or "")
    for anchor in REFUSAL_ANCHORS:
        assert anchor in text, (anchor, text)
    # 三步正路都要在（拒信原文里逐条）：证伪稿 → V 签 → 通道。
    assert "三步正路" in text and "送 V" in text and "翻译成" in text, text
    # 不许出现"用 table.update 直接改"这种自相矛盾的指路。
    assert "table.update 直接改" not in text, text

    row = _row(st, P)
    assert row["status"] == "active", row["status"]
    assert not (row["bits"].get("voided_by") or {}), row["bits"]
    assert not ((row["bits"].get("evidence") or {}).get(EB.REFUTATION_SIGN_KEY)), row["bits"]


# ------------------------------------------------------------------ b 正控：通道仍能落


def test_b_the_refutation_channel_still_lands_every_field(tmp_path):
    """b：证伪稿 + 证伪形态 V 签 ⇒ status / grade / refutation_sign / voided_by 齐。"""
    st, rel, body = _scene(tmp_path)
    assert _sign(st, rel=rel, body=body).get("written") is True, "V 签没落成 ⇒ 夹具坏了"

    got = RF.refute_by_sign(st, statement_id=P, manuscript=rel)
    assert got.get("checked") is True and got.get("wrote") is True, got
    assert got.get("refused") == "", got

    row = _row(st, P)
    assert row["status"] == ES.ERROR_WORD == "refuted", row["status"]
    assert (row.get("bits") or {}).get("grade") == EB.GRADE_ERROR, row.get("bits")
    pocket = (row["bits"].get("evidence") or {}).get(EB.REFUTATION_SIGN_KEY) or {}
    assert pocket.get("kind") == EB.REFUTATION_SIGN_KIND, pocket
    assert pocket.get("artifact_sha") == got["sha"], (pocket, got["sha"])
    assert pocket.get("signed_statement_id") == Q, pocket
    voided = row["bits"].get("voided_by") or {}
    assert voided.get("kind") == EB.REFUTATION_SIGN_KIND, voided
    assert voided.get("artifact_sha") == got["sha"], voided
    assert row["proof_text"] == body, "proof 栏没有被替换成证伪论证"
    assert [(h.get("text")) for h in (row.get("proof_history") or [])][-1] == P_PROOF


# ------------------------------------------------------------------ c 反真空


def test_c_the_gate_has_two_faces_and_the_other_terminal_is_not_it(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """c：闸的两个触发面 + `hard_to_prove` 不归它管；摘掉闸 ⇒ a 的两条断言红。"""
    # ① 判据本体：显式 status / 只给证据格 ⇒ 都拦；hard_to_prove ⇒ 不拦。
    for wanted, given in (({"status": "refuted"}, {}),
                          ({}, {"construction": "x"}),
                          ({}, {"counterexample_valid": True}),
                          ({"status": "refuted"}, {"hard_to_prove": "x"})):
        assert SSM.refute_shortcut_refusal(wanted, given) is not None, (wanted, given)
    for wanted, given in (({"hard_to_prove": "x"}, {"hard_to_prove": "x"}),
                          ({"kind": "lemma"}, {}),
                          ({"status": "abandoned"}, {}),
                          ({"status": "active"}, {})):
        assert SSM.refute_shortcut_refusal(wanted, given) is None, (wanted, given)

    # ② 行为面：摘掉闸 ⇒ 受控码与"这里不是它的入口"那句指路都不是 a 量的那一套。
    st = _ws(tmp_path / "stub")
    _put(st, P, full=P_FULL, proof=P_PROOF)
    reg = _registry(st)
    monkeypatch.setattr(SSM, "refute_shortcut_refusal", lambda wanted, given: None)
    got = _call_update(reg, table="statements", id=P,
                       patch={"status": "refuted", "construction": "x"},
                       abandon_basis="命题是假的。")
    assert got.ok is False, got.error
    problems: list[str] = []
    if _code(got) != SSM.REFUTE_SHORTCUT_REFUSED:
        problems.append("refused_code")
    if "不是它的入口" not in str(got.error or ""):
        problems.append("guidance")
    assert problems == ["refused_code", "guidance"], (
        "闸被摘掉之后 a 的断言仍然全绿 ⇒ a 量的不是这道闸", got.error)


# ------------------------------------------------------------------ d 调用图（反真空）


#: 要找的调用名（`refute_statement` 是那个被收成内部实现的口；`_write` 是它的唯一调用方）。
_SCAN_TARGETS = ("refute_statement", "_write")


class _CallerScan(ast.NodeVisitor):
    """扫一个模块：每一次 `refute_statement(...)` / `_write(...)` 调用是谁发起的。"""

    def __init__(self, module: str) -> None:
        self.module = module
        self.stack: list[str] = []
        self.found: list[tuple[str, str, str]] = []

    def _visit_fn(self, node) -> None:
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = _visit_fn
    visit_AsyncFunctionDef = _visit_fn

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        name = ""
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name in _SCAN_TARGETS:
            self.found.append((name, self.module,
                               self.stack[-1] if self.stack else "<module>"))
        self.generic_visit(node)


def _caller_sites(roots: list[tuple[pathlib.Path, str]]) -> dict[str, set[tuple[str, str]]]:
    """`[(源码根, 包前缀)]` ⇒ `{被调名: {(module, 发起函数), ...}}`（现算，不读缓存）。"""
    sites: dict[str, set[tuple[str, str]]] = {name: set() for name in _SCAN_TARGETS}
    for root, prefix in roots:
        for path in sorted(pathlib.Path(root).rglob("*.py")):
            rel = path.relative_to(root)
            if rel.name == "__init__.py":
                parts = rel.parent.parts
            else:
                parts = rel.with_suffix("").parts
            module = ".".join((prefix, *parts)) if prefix else ".".join(parts)
            visitor = _CallerScan(module)
            with warnings.catch_warnings():
                # 只解析、不执行：源码里个别字符串字面量的转义告警与本判据无关。
                warnings.simplefilter("ignore")
                visitor.visit(ast.parse(path.read_text(encoding="utf-8")))
            for name, mod, fn in visitor.found:
                sites[name].add((mod, fn))
    return sites


def _production_caller_problems(sites: dict[str, set[tuple[str, str]]]) -> list[str]:
    """criterion d 的判据本体（输入是现算的调用点，正控 / 反真空跑同一段逻辑）。

    要的是两步链条都成立：
    1. `refute_statement` 只被 `refutation._write` 调；
    2. `refutation._write` 只被 `refutation.refute_by_sign` 调。
    ⇒ 公开入口只剩证伪通道一条。
    """
    problems: list[str] = []
    want_stmt = {("agentflow.refutation", "_write")}
    if sites["refute_statement"] != want_stmt:
        problems.append(f"refute_statement 的生产调用方该是 {sorted(want_stmt)}，"
                        f"实际 {sorted(sites['refute_statement'])}")
    got_write = {site for site in sites["_write"]
                 if site[0] == "agentflow.refutation"}
    want_write = {("agentflow.refutation", "refute_by_sign")}
    if got_write != want_write:
        problems.append(f"refutation._write 的调用方该是 {sorted(want_write)}，"
                        f"实际 {sorted(got_write)}")
    return problems


def test_d_refute_statement_has_exactly_one_production_caller(tmp_path):
    """d：AST 现算 —— `refute_statement` 的生产调用方 == {`refute_by_sign` 那条链}。"""
    sites = _caller_sites([(ROOT, "")])
    # 反真空：扫描器必须真的扫到了对象（否则"相等"在空集上成立）。
    assert len(sites["refute_statement"]) == 1, sites
    assert _production_caller_problems(sites) == [], _production_caller_problems(sites)

    # 反真空：多一个生产调用方 ⇒ 同一段判据必红。
    probe = tmp_path / "probe_pkg"
    probe.mkdir()
    (probe / "extra_caller.py").write_text(
        "from agentflow import statementrefute as SR\n"
        "\n"
        "def sneak(store):\n"
        "    return SR.refute_statement(store, statement_id='000001',\n"
        "                               reason='x', construction='y')\n",
        encoding="utf-8")
    both = _caller_sites([(ROOT, ""), (probe, "probe_pkg")])
    assert ("probe_pkg.extra_caller", "sneak") in both["refute_statement"], both
    assert _production_caller_problems(both), (
        "加了第二个生产调用方，d 的判据却仍然说「干净」⇒ 它没在量调用图")


# ------------------------------------------------------------------ e 终态不封


def test_e_a_refuted_row_can_still_carry_a_refutation_manuscript(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """e：终态行仍能挂证伪稿（"不准封"）；闸一扩到终态 ⇒ 同一笔受控拒。"""
    # 正控：同一个"未来时刻的命题层 fault"挡得住 active 行（证明闸真的在）。
    st_active = _ws(tmp_path / "active")
    _put(st_active, P, full=P_FULL, proof=P_PROOF)
    _verdict(st_active, at="2030-01-01T00:00:00+08:00")
    assert VD.statement_scope_gate(st_active.root, statement_id=P,
                                   store=st_active).get("blocked") is True
    got_active = AgentB(st_active, extractor=None, extract_text=None)._attach_proofs(
        P, [{"proof_no": 2, "text": P2}], canonical="")
    assert got_active.get("refused") == "statement_scope_fault_unamended", got_active

    # 目标：先按正路把 P 判成 refuted，再挂第二份证伪稿 ⇒ 不封。
    st, rel, body = _scene(tmp_path / "refuted")
    assert _sign(st, rel=rel, body=body).get("written") is True
    assert RF.refute_by_sign(st, statement_id=P, manuscript=rel).get("wrote") is True
    assert _row(st, P)["status"] == ES.ERROR_WORD
    _verdict(st, at="2030-01-01T00:00:00+08:00")
    assert VD.statement_scope_gate(st.root, statement_id=P, store=st).get("blocked") is True

    got = AgentB(st, extractor=None, extract_text=None)._attach_proofs(
        P, [{"proof_no": 2, "text": P2}], canonical="")
    assert got.get("refused") != "statement_scope_fault_unamended", got
    assert got.get("written") is True, got
    assert [p.get("proof_no") for p in (_row(st, P).get("proofs") or [])] == [2]
    assert _row(st, P)["status"] == ES.ERROR_WORD

    # 反真空：把闸扩到终态 ⇒ 同一笔必须受控拒（终态行就被封了）。
    st2, rel2, body2 = _scene(tmp_path / "extended")
    assert _sign(st2, rel=rel2, body=body2).get("written") is True
    assert RF.refute_by_sign(st2, statement_id=P, manuscript=rel2).get("wrote") is True
    _verdict(st2, at="2030-01-01T00:00:00+08:00")
    monkeypatch.setattr(RS, "_SCOPE_GATE_STATUSES", ("active", "refuted"))
    got2 = AgentB(st2, extractor=None, extract_text=None)._attach_proofs(
        P, [{"proof_no": 2, "text": P2}], canonical="")
    assert got2.get("refused") == "statement_scope_fault_unamended", (
        "闸扩到终态之后仍然挂得上 ⇒ 这一条量不到「封」这件事", got2)
    assert _row(st2, P).get("proofs") in (None, [])


# ------------------------------------------------------------------ f 别的终态不牵连


def test_f_the_neighbouring_terminals_still_land(tmp_path):
    """f：`abandoned` 与 `hard_to_prove` 两条照常落盘（这道闸只认 refuted）。"""
    st = _ws(tmp_path)
    _put(st, "000001", full=P_FULL, proof=P_PROOF)
    _put(st, "000002", full=P_FULL, proof=P_PROOF)
    _seed_experiment(st, "000001")
    reg = _registry(st)

    abandoned = _call_update(
        reg, table="statements", id="000001", patch={"status": "abandoned"},
        abandon_kind="counterexample", abandon_basis="n=9 那一格让它为假",
        experiment_id="000001")
    assert abandoned.ok is True, abandoned.error
    assert _row(st, "000001")["status"] == "abandoned", _row(st, "000001")["status"]

    hard = _call_update(reg, table="statements", id="000002",
                        patch={"hard_to_prove": "引文没给完整严密证明"})
    assert hard.ok is True, hard.error
    row = _row(st, "000002")
    assert row["status"] == "active", row["status"]
    assert EB.optimized_state(row, 1) == "hard_to_prove", row.get("bits")
