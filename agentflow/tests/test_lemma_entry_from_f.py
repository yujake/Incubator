# -*- coding: utf-8 -*-
"""R9-ENTRY：F 的产物入口真能声明 lemma，且 `proof_path` 不再"一边读一边没人写"。

## 现场（`temp/audit-surface/REPORT.md` S4 / S7，2026-12-01）

- `attack.step(product=…)` 的 `product.kind` 是产物类别（`enum ["proof","reduction"]`，
  `required=["kind"]`、`additionalProperties=false`）；而 `specs/f.py` 教 F「在 `product`
  里写 `kind` 声明引理」。两条同时成立 ⇒ F 照教法写 `"kind":"lemma"` 必被参数门拒，
  写 `"kind":"proof"` 又没有一格声明引理 ⇒ 整条链的入口没接上，真机 lemma 仍是 0。
- `papermapping.PROOF_CHAIN_REPORT_KINDS` 把 `proof_path` 当合法证明链报告收，而
  `schema.REPORT_KINDS` / `analysis.register_report` 的 enum / C 的动作表都没有
  `proof_path` ⇒ 一张历史行能让"派 C 核链"的读数变绿。

## 修法（唯一改法，两条都选"钉住写侧真能产出的那一档"）

1. 入口：`kind` 保持产物类别，命题种类另开一格 `proposition_kind`
   （`enum = schema.STATEMENT_PROPOSITION_KINDS`）。一个键只有一种意思。
   `parse_round` / `parse_handed_product` / `product_kind` 三处读同一格、同一判据。
2. `proof_path`：删掉读侧的别名 —— 它没有写者，不该被读（见 e 的灰绿两端）。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | F 按教法声明引理 ⇒ 参数门放行、`parse_handed_product` 收下 `proposition_kind=lemma` | f：把入口的命题种类词表改回产物类别 ⇒ a 红 |
| b | 入口那一份真落成手稿 `- 命题类型：lemma` ⇒ B 收录成 `statements.kind=lemma`，证据重放仍是 lemma | —— |
| c | G 按 kind→环境映射写出 `\\newtheorem{lemma}` / `\\begin{lemma}` | —— |
| d | MAPPING 那一行 `kind=lemma`、`ledger_kind=lemma`、`stmt_id` 由框架现读现填 | —— |
| e | 读侧只认写侧真能产出的档（`proof_chain`），历史 `proof_path` 行不算数 | g：把 `proof_path` 塞回读侧而写者不给 ⇒ e 红 |
| h | 三态：文件读不成 ⇒ `unreadable`（不是"没有"）；读得到而没有那一行 ⇒ `absent` | —— |

零模型调用：F 的秘书用替身（只判形态、只洗依赖面），落稿 / V 的 pending 签 / B 收录
都走产品真实现。
"""
from __future__ import annotations

import json
import pathlib

import pytest
from conftest import sign_before_registration

from agentflow import attackround as AR
from agentflow import depsection as DS
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.agent_f.core import AgentF, parse_handed_product, product_kind
from agentflow.store import Store
from agentflow.tools.analysis_tools import REPORT_KINDS as TOOL_REPORT_KINDS
from agentflow.tools.base import ParamError, validate_params

PLAN = "0000"
SID = "s1"
PROP = "设 G 是有限 p-群，则 G 的中心非平凡。"
STEPS = [{"text": "由类方程 |G| = |Z(G)| + Σ|G:C_G(g)|，非中心共轭类大小是 p 的幂。",
          "cites": [], "assumption": True}]
TS = "2026-12-01T00:00:00+08:00"


class _FormStub:
    """F 的秘书替身：只实现两问（形态判定、依赖面洗稿），零模型调用。"""

    role = "F"
    seam = object()

    def judge_proposition_form(self, **kw):
        return {"checked": True, "well_formed": True,
                "conditions": "设 G 是有限 p-群", "conclusion": "则 G 的中心非平凡",
                "problems": [], "decision": "夹具：形态判定",
                "refused": "", "reason": "夹具：形态判定", "cached": False}

    def wash_dependency_face(self, text, **_kw):
        return {"checked": True, "text": str(text), "actor": "stub",
                "washed": False, "deps_refused": "", "deps_refused_findings": [],
                "deps_section_filled": "", "deps_washing": [],
                "reason": "夹具：依赖面本来就合规"}


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _plan() -> dict:
    sg = {"sid": SID, "text": PROP, "owner": "F", "status": "in_progress",
          "evidence_ids": [], "experiment_ids": [], "blocked_reason": "",
          "attempts": 0, "negation_kind": None}
    return {"plan_id": PLAN, "problem": "p-群的中心", "problem_key": "PK",
            "rounds": 0, "history": [], "status": "open", "depth": 0,
            "best_partial": "", "created_at": TS, "updated_at": TS,
            "budget": {"max_rounds": 4, "max_parallel_subgoals": 2,
                       "max_persist_attempts": 2, "max_depth": 1},
            "subgoals": [sg]}


def _handed(**over) -> dict:
    """F 照教法写的那一份：`kind` 是产物类别，命题种类另写 `proposition_kind`。"""
    data = {"kind": "proof", "proposition_kind": "lemma", "proposition": PROP,
            "steps": STEPS, "label": "引理一"}
    data.update(over)
    return data


def _agent(st: Store) -> AgentF:
    f = AgentF(st, config={"workspace_root": str(st.root), "plan_id": PLAN})
    f.f_secretary = _FormStub()
    return f


def _manuscripts(st: Store) -> list[pathlib.Path]:
    base = pathlib.Path(st.root) / "manuscripts" / "F"
    return sorted(base.glob("f-proof-*.md")) if base.is_dir() else []


# ============================================================ a 入口收下 lemma

def test_a_the_entry_takes_a_declared_lemma_without_hitting_the_param_gate() -> None:
    """a：F 按教法写 `proposition_kind=lemma` ⇒ 参数门放行、解析器收下这一格。

    同时钉住"一个键一种意思"：把 `lemma` 写进产物类别那一格（`kind`）仍然被拒 ——
    入口不是把两个意思塞进同一个键，而是另外声明了一格。
    """
    # ① 入口的声明面：命题种类那一格存在，词表是 schema 的命题种类词表。
    props = dict(AR.HANDED_PRODUCT_SCHEMA.get("properties") or {})
    assert AR.HANDED_PROPOSITION_KIND_KEY == "proposition_kind"
    assert AR.HANDED_PROPOSITION_KIND_KEY in props, sorted(props)
    assert props[AR.HANDED_PROPOSITION_KIND_KEY]["type"] == "string"
    assert (tuple(props[AR.HANDED_PROPOSITION_KIND_KEY]["enum"])
            == tuple(S.STATEMENT_PROPOSITION_KINDS)), props[AR.HANDED_PROPOSITION_KIND_KEY]
    assert "lemma" in props[AR.HANDED_PROPOSITION_KIND_KEY]["enum"]
    # `kind` 仍是产物类别，没有被混成命题种类（反方向也判）。
    assert tuple(props["kind"]["enum"]) == tuple(AR.HANDED_PRODUCT_KINDS)

    # ② 真跑工具参数门（`ToolRegistry.call` 的第一步就是它）：不抛 = 过门。
    handed = _handed()
    validate_params(AR.HANDED_PRODUCT_SCHEMA, handed)

    # ③ 真跑解析器：这一格落在产物上，产物类别仍是 proof。
    got = parse_handed_product(handed)
    assert got["ok"] is True, got
    assert got["product"]["product"] == "proof", got
    assert got["product"][AR.HANDED_PROPOSITION_KIND_KEY] == "lemma", got
    assert product_kind(got["product"]) == "lemma", got
    # 入口读得到 → 手稿头那一格也读得到（同一格，不是第二份）。
    assert product_kind({"proposition_kind": "Theorem"}) == "theorem"

    # ④ 反方向：把命题种类写进 `kind` 仍然被参数门拒（旧教法那种写法不许复活）。
    with pytest.raises(ParamError) as exc:
        validate_params(AR.HANDED_PRODUCT_SCHEMA, _handed(kind="lemma"))
    assert "proof" in str(exc.value) and "reduction" in str(exc.value), str(exc.value)
    stale = parse_handed_product(_handed(kind="lemma"))
    assert stale["ok"] is False and stale["problems"], stale


def test_a2_a_kind_outside_the_vocabulary_is_a_controlled_refusal() -> None:
    """a2：词表外的命题种类受控拒（不静默吞掉，也不拿作者写的字节去落 kind）。"""
    got = parse_handed_product(_handed(proposition_kind="whatever"))
    assert got["ok"] is False, got
    assert any(AR.HANDED_PROPOSITION_KIND_KEY in p for p in got["problems"]), got
    assert product_kind({"proposition_kind": "whatever"}) == ""


# ============================================================ b 台账那一行 kind=lemma

def test_b_the_entry_lands_a_lemma_in_the_ledger_and_replay_keeps_it(
        tmp_path: pathlib.Path) -> None:
    """b：入口那一份 ⇒ 手稿 `- 命题类型：lemma` ⇒ B 收录 `statements.kind=lemma`；
    证据重放不把它升成 theorem。"""
    st = _ws(tmp_path)
    f = _agent(st)
    plan = _plan()
    out = f._handed_product_round(_handed(), plan["subgoals"][0], plan=plan, owner="F")
    assert out.get("proof_registered") is True, out
    files = _manuscripts(st)
    assert [p.name for p in files] == ["f-proof-000000.md"], [p.name for p in files]
    text = files[0].read_text(encoding="utf-8")
    assert "- 命题类型：lemma" in text, text[:600]
    assert "- 命题类型：theorem" not in text, text[:600]

    body = DS.proof_body(text).strip("\n")
    sign_before_registration(st.root, proof_text=body)
    b = AgentB(st, extractor=None, extract_text=None)
    filed = b.register_statement(
        statement_full=PROP, statement_text=PROP, origin="own_result",
        kind="conjecture", label=f"F 攻坚 {PLAN} 子目标 {SID}",
        proof_text=body, proof_manuscript=text,
        line_range={"label": str(out.get("manuscript_path"))},
        quote_reason="夹具：V 的 pending 签在盘上，B 按 sha 认领")
    assert filed.get("ok") is True, filed
    row = next(r for r in st.rows("statements")
               if str(r.get("stmt_id")) == str(filed.get("stmt_id")))
    assert row["kind"] == "lemma", row
    # 登记那一笔的升档回执写的是 lemma（不是 theorem）
    assert (filed.get("kind_upgraded_from_manuscript") or {}).get("to") == "lemma", filed

    # 证据重放（B 的 `_kind_after_evidence_replay`）：同一份证据面不得把 lemma 改叫 theorem。
    replay, upgraded, downgraded = b._kind_after_evidence_replay(
        row, {"kind": row["kind"], "bits": dict(row.get("bits") or {})})
    assert replay["kind"] == "lemma", replay
    assert upgraded == {} and downgraded == {}, (upgraded, downgraded)


# ============================================================ c G 写出 lemma 环境

def test_c_g_writes_a_lemma_environment_from_the_ledger_kind() -> None:
    """c：G 的 kind→环境生成侧按台账 `kind=lemma` 写出 `\\newtheorem{lemma}` / `\\begin{lemma}`。"""
    preamble = "\n".join(PM.newtheorem_lines(("theorem", "lemma")))
    assert "\\newtheorem{lemma}{Lemma}" in preamble, preamble
    block = PM.environment_block(
        "lemma", label="lem:l1",
        body="设 $G$ 是有限 $p$-群，则 $Z(G)\\neq\\{1\\}$。")
    assert block.startswith("\\begin{lemma}"), block
    assert "\\label{lem:l1}" in block and block.rstrip().endswith("\\end{lemma}"), block
    tex = ("\\documentclass{article}\n" + preamble + "\n\\begin{document}\n"
           + block + "\n\\begin{proof}\n由类方程直接得到。\n\\end{proof}\n"
           "\\end{document}\n")
    row = PM.Row(kind="lemma", label="lem:l1", env_no=1,
                 ledger_id="stmt:000010", proof_no=1, file="main.tex")
    reading = PM.environment_titles([row], tex=tex)
    got = reading["rows"][0]
    assert got["env_title"] == "Lemma", got
    assert got["declared"] == "lemma" and got["ok"] is True, got
    assert reading["undeclared"] == [], reading


# ============================================================ d MAPPING 行 kind=lemma + stmt_id

def _write_json(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _seed_statement(root: pathlib.Path, sid: str, kind: str, label: str) -> None:
    _write_json(pathlib.Path(root) / "data" / str(S.TABLES["statements"]["file"]),
                {"rows": [{
                    "stmt_id": sid, "origin": "own_result", "kind": kind,
                    "label": label, "statement_text": f"{label}（短版）",
                    "statement_full": f"{label} 的完整陈述",
                    "proof_text": f"{label} 的证明", "evidence_kind": "proof",
                    "status": "active", "created_at": TS}]})


def test_d_the_mapping_row_carries_kind_lemma_and_a_stmt_id(tmp_path: pathlib.Path) -> None:
    """d：MAPPING 那一行 `kind=lemma`；`ledger_kind` 与 `stmt_id` 由 `write_mapping` 现读现填。"""
    root = tmp_path / "ws"
    root.mkdir()
    _seed_statement(root, "000010", "lemma", "lem:l1")
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / "main.tex").write_text(
        "\\documentclass{article}\n"
        "\\newtheorem{theorem}{Theorem}\n\\newtheorem{lemma}{Lemma}\n"
        "\\begin{document}\n"
        "\\begin{lemma}\\label{lem:l1}\n设 $G$ 是有限 $p$-群，则 $Z(G)\\neq\\{1\\}$。\n\\end{lemma}\n"
        "\\begin{proof}\n由类方程直接得到。\n\\end{proof}\n"
        "\\end{document}\n", encoding="utf-8")
    # 交进来的行只带 G 自己的那一格：`ledger_kind` / `stmt_id` 不手填（填了也会被盖）。
    row = PM.Row(kind="lemma", label="lem:l1", env_no=1,
                 ledger_id="stmt:000010", proof_no=1, file="main.tex")
    json_path, _md = PM.write_mapping(root, [row])
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert [r["kind"] for r in payload["rows"]] == ["lemma"], payload["rows"]
    assert [r.get("ledger_kind") for r in payload["rows"]] == ["lemma"], payload["rows"]
    assert [r.get("stmt_id") for r in payload["rows"]] == ["000010"], payload["rows"]
    reading = PM.mapping_reading(root)
    assert reading["layer_stmt"]["state"] == "ok", reading["layer_stmt"]
    assert reading["environments"]["undeclared"] == [], reading["environments"]


# ============================================================ e / g proof_path 读侧只认写者

def _report_kind_drift() -> list[str]:
    """读侧（`PROOF_CHAIN_REPORT_KINDS`）与写侧词汇表逐档对账；空清单 = 一致。

    这是一个现算的判据，不读注释、不读教法：读侧收的每一个名字都必须在
    写侧真能产出（`schema.REPORT_KINDS` 与工具 enum 两处都收）。
    """
    problems: list[str] = []
    for kind in PM.PROOF_CHAIN_REPORT_KINDS:
        if kind not in S.REPORT_KINDS:
            problems.append(f"读侧收 {kind!r}，但 schema.REPORT_KINDS 不收（没有写者）")
        if kind not in TOOL_REPORT_KINDS:
            problems.append(f"读侧收 {kind!r}，但 analysis.register_report 的 enum 不收")
    if not PM.PROOF_CHAIN_REPORT_KINDS:
        problems.append("读侧一个档都不认 ⇒ 永远 absent（真空通过）")
    return problems


def test_e_the_reader_only_accepts_a_kind_the_writer_can_produce(
        tmp_path: pathlib.Path) -> None:
    """e：读侧只剩 `proof_chain`；写侧真能产出它，历史 `proof_path` 行不再算数。"""
    assert tuple(PM.PROOF_CHAIN_REPORT_KINDS) == ("proof_chain",), PM.PROOF_CHAIN_REPORT_KINDS
    assert _report_kind_drift() == [], _report_kind_drift()

    # 写者那一端真跑：C 落库的唯一实现（`AnalysisReport.persist`，工具 handler 也走它）
    # 登记一条 proof_chain 报告 ⇒ 读数 present。
    st = _ws(tmp_path)
    from agentflow.agent_c._support import AnalysisReport
    settled = AnalysisReport(kind="proof_chain", request="夹具",
                             params={}, summary="L1→主定理 3 跳、无循环",
                             markdown="# 证明链\n\n- 无循环\n", payload={},
                             warnings=[]).persist(st, actor="agent-C")
    assert settled.get("report_id"), settled
    reading = PM.proof_chain_report_reading(st.root)
    assert reading["checked"] is True and reading["state"] == "present", reading
    assert reading["report_ids"] == [str(settled["report_id"])], reading

    # 历史 `proof_path` 行（没有写者能登记出它）读得到、但不算证明链报告。
    root2 = tmp_path / "legacy"
    root2.mkdir()
    _write_json(root2 / "data" / "analysis_reports.json",
                {"rows": [{"report_id": "000001", "kind": "proof_path",
                           "summary": "历史别名档", "markdown": "# 历史\n",
                           "created_at": "2026-11-01T00:00:00+08:00"}]})
    legacy = PM.proof_chain_report_reading(root2)
    assert legacy["checked"] is True, legacy
    assert legacy["state"] == "absent", legacy
    assert legacy["proof_chain"] == 0, legacy
    assert "proof_path" in str(legacy["why"]), legacy


def test_e2_the_alias_is_gone_from_the_source_not_just_from_the_constant() -> None:
    """e2：`PROOF_CHAIN_REPORT_KINDS` 的现算是 `("proof_chain",)`（照源码 AST 读，不读注释）。"""
    import ast

    source = pathlib.Path(PM.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    values: list = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "PROOF_CHAIN_REPORT_KINDS":
                    values.append(ast.literal_eval(node.value))
        elif (isinstance(node, ast.AnnAssign)
              and isinstance(node.target, ast.Name)
              and node.target.id == "PROOF_CHAIN_REPORT_KINDS"):
            values.append(ast.literal_eval(node.value))
    assert values == [("proof_chain",)], (
        f"现算的读侧词表不是单档（{values}）—— 历史别名 `proof_path` 又被塞回来了")


def test_g_negative_control_putting_the_alias_back_without_a_writer_turns_e_red(
        monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    """g：把 `proof_path` 塞回读侧而写者不给 ⇒ 同一个对账函数必须红；放回 ⇒ 又绿。"""
    monkeypatch.setattr(PM, "PROOF_CHAIN_REPORT_KINDS",
                        ("proof_chain", "proof_path"), raising=True)
    drift = _report_kind_drift()
    assert drift and any("proof_path" in p for p in drift), drift
    # 同一张历史行在别名还在时会让读数变绿 —— 这正是要防的假绿。
    root = tmp_path / "alias"
    root.mkdir()
    _write_json(root / "data" / "analysis_reports.json",
                {"rows": [{"report_id": "000001", "kind": "proof_path",
                           "summary": "历史别名档", "markdown": "# 历史\n"}]})
    assert PM.proof_chain_report_reading(root)["state"] == "present"
    monkeypatch.undo()
    assert _report_kind_drift() == [], _report_kind_drift()
    assert PM.proof_chain_report_reading(root)["state"] == "absent"


# ============================================================ f 反真空：入口词表改回产物类别

def test_f_negative_control_collapsing_the_entry_vocabulary_back_to_products_turns_a_red(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """f：把入口的命题种类词表改回产物类别（proof / reduction）⇒ a 的同一份断言必红。"""
    props = AR.HANDED_PRODUCT_SCHEMA.get("properties") or {}
    old_prop = props[AR.HANDED_PROPOSITION_KIND_KEY]
    monkeypatch.setattr(AR, "HANDED_PROPOSITION_KINDS",
                        tuple(AR.HANDED_PRODUCT_KINDS), raising=True)
    monkeypatch.setitem(props, AR.HANDED_PROPOSITION_KIND_KEY,
                        {**old_prop, "enum": list(AR.HANDED_PRODUCT_KINDS)})
    # ① 参数门先红：lemma 不在新的 enum 里。
    with pytest.raises(ParamError):
        validate_params(AR.HANDED_PRODUCT_SCHEMA, _handed())
    # ② 解析器也红：同一份词表（不是两处各一份）。
    got = parse_handed_product(_handed())
    assert got["ok"] is False and got["problems"], got
    assert product_kind({"proposition_kind": "lemma"}) == ""
    # ③ 放回现场那一档 ⇒ 又绿（红只能是这一处造成的）。
    monkeypatch.undo()
    validate_params(AR.HANDED_PRODUCT_SCHEMA, _handed())
    assert parse_handed_product(_handed())["ok"] is True


# ============================================================ h 三态：读不成 ≠ 没有

def test_h_unreadable_report_ledger_is_unknown_not_absent(tmp_path: pathlib.Path) -> None:
    """h：`analysis_reports.json` 读不成 ⇒ `unreadable`（没查成），不许折成 `absent`。

    只有"文件不在盘上"与"读得到、确实没有那一行"才是 `absent`。
    """
    # ① 文件不在盘上：查过了、确实没有。
    empty = tmp_path / "empty"
    empty.mkdir()
    absent = PM.proof_chain_report_reading(empty)
    assert absent["checked"] is True and absent["state"] == "absent", absent
    # ② 坏 JSON：没查成 ⇒ unknown（`unreadable`），不是"没有"。
    broken = tmp_path / "broken"
    (broken / "data").mkdir(parents=True)
    (broken / "data" / "analysis_reports.json").write_text("{not json", encoding="utf-8")
    unknown = PM.proof_chain_report_reading(broken)
    assert unknown["checked"] is False, unknown
    assert unknown["state"] == "unreadable", unknown
    assert unknown["state"] != "absent", unknown
    assert "读不成" in str(unknown["why"]), unknown
    # ③ 读得到、有 proof_chain 那一行：present（三态的另一端）。
    present = tmp_path / "present"
    _write_json(present / "data" / "analysis_reports.json",
                {"rows": [{"report_id": "000001", "kind": "proof_chain",
                           "summary": "链", "markdown": "# 链\n"}]})
    got = PM.proof_chain_report_reading(present)
    assert got["checked"] is True and got["state"] == "present", got


pytestmark = pytest.mark.usefixtures("manuscript_path_form")
