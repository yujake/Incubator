# -*- coding: utf-8 -*-
"""G 的裁定面：谁承重由行文逻辑判、缺什么自己判、交付必须有据、允许大量裁剪；
以及 G 侧那三条覆盖读数（`in_paper_not_in_ledger` / `in_ledger_not_in_paper` /
`in_paper_not_backed`）。

## 业主 2026-11-28 的裁定（逐字，本文件的唯一依据）

1. 「谁承重不是由环境判的，应该是 G 自己根据行文逻辑判的」
2. 「且不该是闸去要求它派人补东西，而是它自觉认为缺东西就该去补」
3. 「要保证论文里交付的东西都有据可依」
4. 「允许大量裁剪论文中无扎实手稿支撑的形式上的章节的篇幅」

以及当天更强的一条（同日、经主控转达，逐字）：

> 「首先不是只有承重才必须有稿，而是 G 写论文只能认为命题台账上有的才能写，
>   没有的必须等到有了才能写」

## 真机现场（`projects/ode-cdc`，2026-11-28；复算读数见

`agentflow/temp/fixgbearing/REPORT.md` §1）

论文里印成定理类环境的只有 2 条（`stmt:000037` / `stmt:000038`，都有稿有签）⇒
"缺料读数"报 0 缺口；而台账里有一条已签的完整 C^1 证明（`stmt:000070`，
稿 `manuscripts/F/f-proof-000002.md`，V 判成立），G 把这条定理写成散文、没印成环境，
也没有任何机制提醒它。判断权在 G 手上时它才会发现"该印的没印 / 该裁的没裁"。

## 判据

| # | 判据 | 反真空 |
|---|---|---|
| a | 渲染面逐字可读「承重由行文逻辑判，不由环境判」 | 删掉该条 ⇒ a 红 |
| b | 逐字可读「缺什么自己判、自己补或裁掉」＋「不要等闸来告诉你缺东西」 | 删掉 ⇒ b 红 |
| c | 逐字可读「只能写台账上有的：台账没有的，等它有了再写」＋「按文献重述的定理也不行」＋「交付必须有据」 | 删掉 ⇒ c 红 |
| d | 逐字可读「允许大量裁剪没有扎实手稿支撑的形式化章节」 | 删掉 ⇒ d 红 |
| e | 把「交付前逐条过一遍」那一整节从渲染面摘掉 ⇒ a–d 同时红（→ 判据读的是这几段话本身） | 摘节 ⇒ 四条全红 |
| f | 渲染面不再有"闸会要求你派 D 补材料"这类把判断权交给闸的说法，且明说判断在你手上 | 塞回一句 ⇒ f 红 |
| g | 真机复本（`out/package` 三份只读复制）上 `in_ledger_not_in_paper` 报出 `stmt:000070` | 把 070 从台账删掉 ⇒ 不再报（不许写死号） |
| h | `in_paper_not_backed` 报出"台账有行、稿在、没签"的那一行；三条读数都不进 `closing.DEFAULT_CHECKS` | 补上签 ⇒ 0 条 |
| i | 正文里印成定理类环境、台账里没有对应行 ⇒ `in_paper_not_in_ledger` 报出它；结论型断言引不到台账行也报 | 删掉那个环境 / 补上台账行 ⇒ 0 条 |

## 为什么 a–d 量的是手册

G 的 policy 有一段 11808 字符的总量上限（	ests/test_gprompt_soft_constraints.py 的
POLICY_BYTES_CEILING，业主 p333 那一笔定下的绝对值）；四条判据写进手册（正文随提示词渲染），
policy 一个字节不动 —— 渲染面同样读得到，而总量红线没有被这一笔抬高。

## 为什么 h / i 用夹具造场景

`projects/` 被 `.gitignore` 排除（干净克隆里没有它），判据不能直接读真机工作区；
所以 g 用"真机复本的只读复制"（真机在时复制 `out/package` 三份，不在时用同形状夹具），
h / i 用同形状夹具。两条读数本身的判据（`papermapping.ledger_paper_coverage`）只有一份。
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys

import pytest

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import closing as CL                # noqa: E402
from agentflow import papercompile as PC          # noqa: E402
from agentflow import papermapping as PM          # noqa: E402
from agentflow import settings as SET              # noqa: E402
from agentflow import verifications as V           # noqa: E402
from agentflow.store import Store                  # noqa: E402
from agentflow.tools import build_registry         # noqa: E402

#: 真机工作区（只读；干净克隆里没有它 —— g 有同形状夹具兜底）。
REAL_PROJECT = PROJECT.parent / "projects" / "ode-cdc"

#: 夹具里的四个号：两条印成环境、一条只写进断言（散文那一节）、一条台账上没有。
SID_LEMMA = "000037"
SID_THM = "000038"
SID_T2 = "000070"
SID_ABSENT = "000999"

#: G 的手册里可逐字定位的四个判据词（渲染面里各出现一次；手册随提示词渲染）。
RULINGS: tuple[tuple[str, str], ...] = (
    ("a", "承重由行文逻辑判，不由环境判"),
    ("b", "缺什么自己判、自己补或裁掉"),
    ("c", "只能写台账上有的：台账没有的，等它有了再写"),
    ("d", "允许大量裁剪没有扎实手稿支撑的形式化章节"),
)

#: 把判断权交给闸的写法（负控：一条都不许出现在渲染面上）。
GATE_DISPATCH_PHRASES: tuple[str, ...] = (
    "闸会要求你派 D",
    "闸会要求你补",
    "闸会提醒你派 D",
    "缺料读数会提醒你",
    "缺口读数会提醒你",
    "收工门会要求你派 D",
)

#: 四条判据住的那一节（e 的摘节反真空靠它：整节摘掉 ⇒ a–d 同时红）。
MANUAL_SECTION_HEADER = "## 交付前逐条过一遍"

_TASK = "这一趟派给你的活是 —— 写论文。"
_FACTS = ("这台机器上的证明工具链（现算读数，不是记忆）：\n"
          "- 检查器：（判据夹具，与机器无关）")
_FORMAL = ("你这一岗怎么写形式化（由上面那份读数现算）：\n"
           "- （判据夹具：这一次按自足文件写）")


# ============================================================ 渲染面（真装配 + 真渲染）
def _render_g() -> str:
    """真的渲染一遍 G 的提示词（零模型调用；Lean 关档钉死并还原，R9）。"""
    saved = os.environ.get(SET.ENV_LEAN_ENABLED)
    os.environ[SET.ENV_LEAN_ENABLED] = "0"
    AP.reset_toolchain_readings()
    try:
        text = AP.system_prompt("G", registry=build_registry().registry, task=_TASK,
                                workspace_root="D:/x", toolchain_facts=_FACTS,
                                toolchain_formal=_FORMAL)
    finally:
        AP.reset_toolchain_readings()
        if saved is None:
            os.environ.pop(SET.ENV_LEAN_ENABLED, None)
        else:
            os.environ[SET.ENV_LEAN_ENABLED] = saved
    assert len(text) > 10000, f"渲染面只有 {len(text)} 字 ⇒ 判据没有落脚点"
    return text


def check_rulings(text: str) -> list[str]:
    """渲染面里缺了哪几条（空 = 四条都在）。"""
    return [name for name, needle in RULINGS if needle not in str(text or "")]


def check_no_gate_dispatch(text: str) -> list[str]:
    """把判断权交给闸的说法（空 = 干净）；同时要求"判断在你手上"那一句在。"""
    problems = [f"渲染面仍写着把判断权交给闸的句子：{phrase!r}"
                for phrase in GATE_DISPATCH_PHRASES if phrase in str(text or "")]
    if "不要等闸来告诉你缺东西" not in str(text or ""):
        problems.append("渲染面没有明说「不要等闸来告诉你缺东西」（判断权又回到闸手里了）")
    return problems


def test_a_the_bearing_is_judged_by_the_argument_not_the_environment() -> None:
    """a：逐字可读「承重由行文逻辑判，不由环境判」。"""
    text = _render_g()
    assert "承重由行文逻辑判，不由环境判" in text, "渲染面里读不到这一条"
    assert "不看它有没有被包成 `theorem` / `lemma` 环境" in text, (
        "只说了「由行文逻辑判」、没说不看环境 ⇒ 两句少一句就等于没判")


def test_b_the_writer_finds_the_gap_himself() -> None:
    """b：逐字可读「缺什么自己判、自己补或裁掉」＋「不要等闸来告诉你缺东西」。"""
    text = _render_g()
    assert "缺什么自己判、自己补或裁掉" in text, "渲染面里读不到这一条"
    assert "不要等闸来告诉你缺东西" in text, "缺了「判断在 G 手上」那一句 ⇒ 又变成等闸提醒"


def test_c_the_paper_may_only_write_what_the_ledger_has() -> None:
    """c：只能写台账上有的（含按文献重述的定理不许写）＋交付必须有据。"""
    text = _render_g()
    assert "只能写台账上有的：台账没有的，等它有了再写" in text
    assert "按文献重述的定理也不行" in text
    assert "交付必须有据" in text
    assert "有稿有签" in text, "没写「有稿有签」⇒ 有据这一条落不了地"


def test_d_allowed_to_cut_what_has_no_manuscript_behind_it() -> None:
    """d：逐字可读「允许大量裁剪没有扎实手稿支撑的形式化章节」。"""
    text = _render_g()
    assert "允许大量裁剪没有扎实手稿支撑的形式化章节" in text
    assert "大幅裁剪甚至整节删除" in text, "只给「允许」、不说裁到什么程度 ⇒ 模型不敢裁"


def _without_the_ruling_section(text: str) -> str:
    """把「交付前逐条过一遍」那一整节从渲染面里摘掉（标题到下一个 `## ` 之前）。"""
    lines = str(text).splitlines()
    start = next((i for i, line in enumerate(lines) if MANUAL_SECTION_HEADER in line), None)
    assert start is not None, "渲染面里找不到「交付前逐条过一遍」那一节 ⇒ e 没有落脚点"
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
               len(lines))
    return "\n".join(lines[:start] + lines[end:])


def test_e_deleting_any_ruling_turns_its_check_red() -> None:
    """e（反真空）：逐条删掉 a–d 的判据词 ⇒ 对应判据红；摘掉整节 ⇒ 四条同时红。"""
    text = _render_g()
    assert check_rulings(text) == [], check_rulings(text)
    for name, needle in RULINGS:
        broken = text.replace(needle, "", 1)
        assert broken != text, f"反真空没摘到 {name}"
        assert name in check_rulings(broken), f"删掉 {name} 的判据词之后仍然绿 ⇒ 判据不可达"
    # 四条同住手册那一节：整节摘掉 ⇒ 四条一起红
    stripped = _without_the_ruling_section(text)
    assert stripped != text
    assert set(check_rulings(stripped)) == {name for name, _ in RULINGS}, (
        "摘掉那一整节之后没有四条同时红 ⇒ 判据读的不是那一段话")


def test_f_the_gate_does_not_hand_the_judgement_back_to_itself() -> None:
    """f：渲染面不再把判断权交给闸（负控），且明说判断在 G 手上。"""
    text = _render_g()
    assert check_no_gate_dispatch(text) == [], "\n".join(check_no_gate_dispatch(text))
    # 反真空：塞回一句"闸会要求你派 D"⇒ 必红
    broken = text + "\n缺料读数报缺口，闸会要求你派 D 补材料。"
    assert check_no_gate_dispatch(broken), "塞回把判断权交给闸的句子之后 f 仍然绿 ⇒ f 不可靠"


# ============================================================ 覆盖读数（真机复本 + 夹具）
def _statement(sid: str, *, kind: str, label: str, manuscript: str,
               signed: bool = True, body: str = "") -> dict:
    """一条 statements 行（与 `test_bearingdef` 同一份夹具契约：稿与签两格）。"""
    text = body or f"命题 stmt:{sid} 的证明正文：逐行写出推理链。"
    sha = V._sign_sha(text)
    evidence: dict = {"proof_source": "own"}
    if signed:
        evidence["reviewed_by_proof"] = {"1": True}
        evidence["reviewed_sha_by_proof"] = {"1": sha}
        evidence["reviewed_by"] = {"verifier": "V", "verdict": "成立", "proof_no": 1,
                                   "proof_sha256": sha}
    return {
        "stmt_id": sid, "origin": "own_result", "kind": kind, "label": label,
        "statement_text": label, "statement_full": label,
        "proof_text": text, "proof_no": 1, "proof_sha256": sha,
        "manuscript_id": sid,
        "manuscripts": {"1": manuscript} if manuscript else {},
        "bits": {"numeric": "na", "proof": True, "reviewed": signed, "formal": "na",
                 "audited": False, "origin": "own_result", "evidence": evidence},
    }


def _tex(*, ghost: bool = False, t2_prose: bool = True) -> str:
    body = [
        "\\documentclass{article}",
        "\\newtheorem{theorem}{Theorem}",
        "\\newtheorem{lemma}[theorem]{Lemma}",
        "\\begin{document}",
        "\\section{Main results}",
        "\\begin{lemma}\\label{lem:param}",
        "Uniform parametric contraction: the fixed point is unique and continuous in the parameter.",
        "\\end{lemma}",
        "\\begin{theorem}\\label{thm:cd}",
        "The solution map is continuous in the initial value and in the parameter.",
        "\\end{theorem}",
    ]
    if t2_prose:
        body += [
            "\\section{Continuous differentiability}",
            "The solution map is continuously differentiable and its derivative solves the",
            "variational equation, following the classical route.",
        ]
    if ghost:
        body += [
            "\\begin{theorem}\\label{thm:ghost}",
            "A theorem the ledger does not have.",
            "\\end{theorem}",
        ]
    body += ["\\end{document}"]
    return "\n".join(body) + "\n"


def _row(kind: str, label: str, ledger_id: str) -> dict:
    return {"kind": kind, "label": label, "env_no": 1, "ledger_id": ledger_id,
            "proof_no": 1, "file": "main.tex",
            "citation_loc": {"file": "main.tex", "line_range": [1, 9]}}


def _dump(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _workspace(root: pathlib.Path, *, signed: bool = True, ghost: bool = False,
               lit_only_claim: bool = False) -> pathlib.Path:
    """造一个工作区：两条印成环境、一条只写进断言（散文那一节）。"""
    root = pathlib.Path(root)
    store = Store(root)
    store.init()
    manuscripts = {
        SID_LEMMA: "manuscripts/F/f-proof-000000.md",
        SID_THM: "manuscripts/F/f-proof-000001.md",
        SID_T2: "manuscripts/F/f-proof-000002.md",
    }
    statements = [
        _statement(SID_LEMMA, kind="lemma", label="lem:param",
                   manuscript=manuscripts[SID_LEMMA], signed=signed),
        _statement(SID_THM, kind="theorem", label="thm:cd",
                   manuscript=manuscripts[SID_THM], signed=True),
        _statement(SID_T2, kind="theorem", label="thm:t2",
                   manuscript=manuscripts[SID_T2], signed=True),
    ]
    data = root / "data" / "statements.json"
    doc = json.loads(data.read_text(encoding="utf-8"))
    doc["rows"] = statements
    _dump(data, doc)
    for rel in manuscripts.values():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# 夹具手稿\n\n## 证明\n\n逐行写出推理链。\n", encoding="utf-8")
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / PC.TEX_NAME).write_text(_tex(ghost=ghost), encoding="utf-8")
    claims = [
        {"claim_key": "c1", "claim_id": "claim-1", "section": "1",
         "text": "The parametric contraction lemma.", "citations": [f"stmt:{SID_LEMMA}"],
         "evidence_kind": "proof_review"},
        {"claim_key": "c2", "claim_id": "claim-2", "section": "1",
         "text": "Continuity of the solution map.",
         "citations": [f"stmt:{SID_THM}"], "evidence_kind": "proof_review"},
        # 散文那一节：写成断言、没印成环境（真机现场 T2 的形态）；它指到台账 070。
        {"claim_key": "c3", "claim_id": "claim-3", "section": "2",
         "text": "The solution map is continuously differentiable (variational equation).",
         "citations": [f"stmt:{SID_T2}"], "evidence_kind": "proof_review"},
    ]
    if lit_only_claim:
        claims.append({"claim_key": "c4", "claim_id": "claim-4", "section": "2",
                       "text": "A differentiability theorem restated from the literature.",
                       "citations": ["lit:000004"], "evidence_kind": "heuristic"})
    docs = root / "data" / "documents.json"
    ddoc = json.loads(docs.read_text(encoding="utf-8"))
    ddoc["rows"] = [{"doc_id": "000001", "kind": "paper", "title": "夹具论文",
                     "created_at": "2026-11-28T12:00:00+08:00",
                     "updated_at": "2026-11-28T12:00:00+08:00",
                     "claims": claims}]
    _dump(docs, ddoc)
    rows = [_row("lemma", "lem:param", f"stmt:{SID_LEMMA}"),
            _row("theorem", "thm:cd", f"stmt:{SID_THM}")]
    if ghost:
        # 这一行指不到台账：`in_paper_not_in_ledger` 要报的是"台账里没有这一行"。
        rows.append(_row("theorem", "thm:ghost", f"stmt:{SID_ABSENT}"))
    PM.write_package(root, [PM.Row(**dict(item)) for item in rows])
    return root


def _coverage(root: pathlib.Path) -> dict:
    return PM.ledger_paper_coverage(root, workspace_root=root)


def _labels(reading: dict) -> list[str]:
    return [str(item.get("label") or "") for item in (reading.get("items") or ())]


# ---- g：真机复本（070 有稿有签、只写进散文）必须在读数里
def _real_copy(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path] | None:
    """真机在盘上时复制 `out/package` 三份到 tmp（只读复制，绝不写回真机）。"""
    package = REAL_PROJECT / "out" / "package"
    if not (package / PC.TEX_NAME).is_file():
        return None
    copy = tmp_path / "ode-cdc-copy"
    target = copy / "out" / "package"
    target.mkdir(parents=True, exist_ok=True)
    for name in (PC.TEX_NAME, PM.MAPPING_JSON_NAME, PM.APPENDIX_FILE_NAME):
        source = package / name
        if source.is_file():
            shutil.copyfile(source, target / name)
    return copy, REAL_PROJECT


def test_g_the_signed_but_unprinted_theorem_is_visible(tmp_path: pathlib.Path) -> None:
    """g：`in_ledger_not_in_paper` 报出 `stmt:000070`（真机复本 / 同形状夹具）。"""
    scene = _real_copy(tmp_path)
    if scene is not None:
        copy, workspace = scene
        reading = PM.ledger_paper_coverage(copy, workspace_root=workspace)
        ids = [str(item.get("stmt_id") or "")
               for item in reading[PM.IN_LEDGER_NOT_IN_PAPER]["items"]]
        assert SID_T2 in ids, (
            f"真机复本上读不到 stmt:{SID_T2}（读到 {ids}）⇒ 该印的没印仍然不可见")
        assert int(reading[PM.IN_PAPER_NOT_BACKED]["count"]) == 0, (
            reading[PM.IN_PAPER_NOT_BACKED])
        # 反真空：把 070 从台账里删掉 ⇒ 这条读数不再报它（不许写死号）
        data = pathlib.Path(workspace) / "data" / "statements.json"
        payload = json.loads(data.read_text(encoding="utf-8"))
        kept = [row for row in payload["rows"] if str(row.get("stmt_id")) != SID_T2]
        stripped = copy / "data"
        stripped.mkdir(parents=True, exist_ok=True)
        _dump(stripped / "statements.json", {**payload, "rows": kept})
        again = PM.ledger_paper_coverage(copy, workspace_root=copy)
        ids2 = [str(item.get("stmt_id") or "")
                for item in again[PM.IN_LEDGER_NOT_IN_PAPER]["items"]]
        assert SID_T2 not in ids2, "删掉台账那一行之后仍然报 070 ⇒ 这一条写死了号"
        return
    # 同形状夹具：070 有稿有签、只写进断言（散文那一节），没印成环境
    root = _workspace(tmp_path / "ws")
    reading = _coverage(root)
    items = {str(item.get("stmt_id")): item
             for item in reading[PM.IN_LEDGER_NOT_IN_PAPER]["items"]}
    assert SID_T2 in items, f"夹具上读不到 stmt:{SID_T2}（读到 {sorted(items)}）"
    assert items[SID_T2]["has_proof"] is True and items[SID_T2]["signed"] is True
    assert "paper" in (items[SID_T2].get("mention") or ()), (
        "论断引了它、读数却没记下「被提及」的来路 ⇒ 读起来像一条无关的台账行")


# ---- h：台账有行、稿在、没签
def test_h_a_manuscript_without_a_sign_is_visible_and_stays_out_of_the_gate(
        tmp_path: pathlib.Path) -> None:
    """h：`in_paper_not_backed` 报出"印成环境、台账有行、没签"；三条读数不进八格。"""
    root = _workspace(tmp_path / "ws", signed=False)
    reading = _coverage(root)
    not_backed = reading[PM.IN_PAPER_NOT_BACKED]
    assert int(not_backed["count"]) == 1, not_backed
    item = (not_backed["items"] or [])[0]
    assert item["label"] == "lem:param" and item["stmt_id"] == SID_LEMMA, item
    assert item["missing"] == ["签"], item
    # 它同时出现在 `mapping_reading` 顶层（读数面两处同源）
    got = PM.mapping_reading(root, workspace_root=root)
    assert int(got[PM.IN_PAPER_NOT_BACKED]["count"]) == 1, got[PM.IN_PAPER_NOT_BACKED]
    # 三条读数都不进收工门八格（现算 DEFAULT_CHECKS）
    assert set(PM.COVERAGE_READING_NAMES).isdisjoint(set(CL.DEFAULT_CHECKS)), (
        f"覆盖读数混进了收工门八格：{sorted(CL.DEFAULT_CHECKS)}")
    assert set(CL.DEFAULT_CHECKS) == {
        "contradictions", "load_bearing", "report_shape", "user_pending",
        "substance", "acceptance", "artifact_ledger", "literature_pending",
    }, f"收工门八格被改过：{list(CL.DEFAULT_CHECKS)}"
    # 读数不是问题（不许偷偷变成拦门）：`problems` 里没有这三条 readout 的名字
    kinds = {str(one.get("kind") or "") for one in (got.get("problems") or ())}
    assert not (kinds & set(PM.COVERAGE_READING_NAMES)), kinds
    # 反真空：补上签 ⇒ 这一条不再报
    signed_root = _workspace(tmp_path / "ws-signed", signed=True)
    assert int(_coverage(signed_root)[PM.IN_PAPER_NOT_BACKED]["count"]) == 0, (
        "补上签之后仍然报「没签」⇒ 这条读数不可达")


# ---- i：正文里印成的定理、台账里没有对应行
def test_i_a_theorem_that_is_not_in_the_ledger_is_visible(tmp_path: pathlib.Path) -> None:
    """i：`in_paper_not_in_ledger` 报出"正文印了、台账没有"的定理类环境。"""
    root = _workspace(tmp_path / "ws", ghost=True)
    reading = _coverage(root)
    not_in_ledger = reading[PM.IN_PAPER_NOT_IN_LEDGER]
    labels = _labels(not_in_ledger)
    assert "thm:ghost" in labels, (labels, not_in_ledger.get("why"))
    item = next(one for one in not_in_ledger["items"] if one["label"] == "thm:ghost")
    assert item["env"] == "theorem" and item["file"].endswith(".tex"), item
    assert "台账" in item["why"], item["why"]
    # 反真空：删掉那个环境 / 补齐台账行 ⇒ 0 条
    clean = _workspace(tmp_path / "ws-clean", ghost=False)
    assert int(_coverage(clean)[PM.IN_PAPER_NOT_IN_LEDGER]["count"]) == 0, (
        "没有多出来的环境时仍报「台账上没有」⇒ 这一条读的是别的东西")


def test_i2_a_literature_only_claim_is_not_a_ledger_row(tmp_path: pathlib.Path) -> None:
    """i2：结论型断言只引 `lit:`、引不到台账行 ⇒ 同样报出来（按文献重述的定理也不行）。"""
    root = _workspace(tmp_path / "ws", lit_only_claim=True)
    reading = _coverage(root)
    items = reading[PM.IN_PAPER_NOT_IN_LEDGER]["items"]
    labels = _labels(reading[PM.IN_PAPER_NOT_IN_LEDGER])
    assert "claim-4" in labels, (labels, items)
    one = next(item for item in items if item["label"] == "claim-4")
    assert one["env"] == "claim" and one["section"] == "2", one
    # 反真空：同一份工作区、把那条断言摘掉 ⇒ 它不再出现
    clean = _workspace(tmp_path / "ws-clean", lit_only_claim=False)
    assert "claim-4" not in _labels(_coverage(clean)[PM.IN_PAPER_NOT_IN_LEDGER])


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
