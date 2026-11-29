# -*- coding: utf-8 -*-
"""UNSIGNFIX：论文里排成承重环境而 V 没签 ⇒ 这一档要进 `problems`，不能只是读数。

## 现场（2026-11-28 复算，`temp/unsignfix/REPORT.md` 有逐条命令）

改前 `mapping_reading` 里「论文排成 theorem / lemma / proposition / corollary、
而 V 的签是 `未审` / `未通过`」有两个落点：

1. `theorem_unsigned` 读数（逐条点名，语义不动）；
2. `mapping_load_bearing_unsigned` 问题 —— 但只由 `_proof_index_problems` 从
   `load_bearing_gaps` 的「签」缺项折出来。

而 `load_bearing_gaps` 对证明通道非空（数值 / 形式化）的承重行不产出缺口（证据义务按
设计转给凭据格那一族）。于是这类行改前只出现在 `theorem_unsigned` 里：`state` 仍
`pass`、`problems` 空、收工门一条 blocker 都没有 —— "看得见"不等于"拦得住"。

## 这一组守什么

| # | 判据 | 改前红在哪 |
|---|---|---|
| a | 有未签承重结论（`未审`）⇒ `problems` 出现 `mapping_load_bearing_unsigned`，detail 点名 `label → ledger_id`，`state=fail` | 只有读数，`state=pass`、problems 空 |
| b | 有未签承重结论（`未通过`）⇒ 同上；两档在 detail 里分得开 | 同上 |
| c | 全部签好 ⇒ 没有该 kind、`state=pass`（不许误伤） | 正控：改前改后都绿 |
| d | 签状态读不到 ⇒ 不进 `items`、不产出该 kind，但 `unreadable` 与 `why` 必须点名（没查成 ≠ 没签） | 把"读不到"折成"没签"会替 V 下它没下过的结论 |
| e | 反真空：把该 kind 从 `ALL_PROBLEM_KINDS` 摘掉 ⇒ a / b 那两条当场红 | 不摘的话判据测的是"恰好有别的路报了它" |
| f | 同一条未签行不许报两条（`_proof_index_problems` 已报过的 label 不再重复点名） | 双报让 `problem_counts` 虚高、也不再是"一件事一个落点" |
| g | 读数本身不改：`theorem_unsigned` 的 `count` / 每条的 `label` / `ledger_id` / `reviewed` 逐条还在 | 靠改读数来"让它红"就是把语义挪走 |
| h | 三态：台账 `kind` 读不到 ⇒ "承重义务"的前提没成立 ⇒ 不许折成红；读数（`load_bearing.unreadable`）照旧可见 | 把没查成的前提折成红 = 替台账下结论，也会误伤全部旧夹具 |

全部用例在 `tmp_path` 下自建最小工作区，零模型调用。
"""
from __future__ import annotations

import json
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402

from agentflow import numericproof as NP  # noqa: E402
from agentflow import papercompile as PC  # noqa: E402
from agentflow import papermapping as PM  # noqa: E402
from agentflow import verifications as VR  # noqa: E402
from agentflow.store import Store  # noqa: E402

SID = "000011"
LABEL = "thm:main"
LEDGER_ID = f"stmt:{SID}"
LEAN_REL = "code/formal/000011.lean"
LEAN_DECL = "Foo.bar"
LEAN_SOURCE = "theorem " + LEAN_DECL + " : True := trivial\n"
PROOF_TEXT = "检查器验过（形式化）。"


def _statement(*, signed: bool, kind: str | None = "theorem",
               channel: bool = True) -> dict:
    """一条命题；`channel=True` 时证明通道是形式化（台账里那条 `method=formal` 的行绑到它）。

    `kind=None` 是"台账没回答这一行算不算命题"（读不到）；它让
    `load_bearing_evidence_required` 走三态 `checked=False`，用来守 h。
    """
    evidence: dict = {"proof_source": "own"}
    if signed:
        evidence["reviewed_by_proof"] = {"1": True}
        evidence["reviewed_by"] = {"verifier": "V", "verdict": "成立", "proof_no": 1}
    row = {
        "stmt_id": SID, "origin": "own_result", "kind": kind,
        "statement_text": "一条定理", "statement_full": "一条定理的完整陈述。",
        "proof_text": PROOF_TEXT if channel else "一条自然语言证明。", "proof_no": 1,
        "bits": {"numeric": "na", "proof": True, "reviewed": signed,
                 "formal": "na", "audited": False, "origin": "own_result",
                 "evidence": evidence},
    }
    if kind is None:
        row.pop("kind")
    return row


def _dump(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _tex() -> str:
    return ("\\documentclass{article}\n\\begin{document}\n"
            f"\\begin{{theorem}}\\label{{{LABEL}}}\n"
            "一条定理。\n"
            "\\end{theorem}\n\\end{document}\n")


def _row(*, channel: bool = True) -> dict:
    row = {"kind": "theorem", "label": LABEL, "env_no": 1,
           "ledger_id": LEDGER_ID, "proof_no": 1, "file": "proofs/thm.tex",
           "citation_loc_reason": "我方自产命题（判据夹具），没有外部引文"}
    if channel:
        row.update({"lean_file": LEAN_REL, "lean_target": LEAN_DECL})
    return row


def _workspace(root: pathlib.Path, *, signed: bool = False,
               kind: str | None = "theorem", channel: bool = True) -> pathlib.Path:
    """最小工作区：一条命题、那篇论文、可选 `.lean`、一条论文行。

    `channel=True`：证明通道是形式化（台账里那条 `method=formal` 的行绑到它）——
    证据义务按设计转给凭据格，`load_bearing_gaps.gaps` 里没有它（a / b 的现场）。
    `channel=False`：空通道 ⇒ 走「手稿稿与签」那一档（f / h 的现场）。
    """
    root = pathlib.Path(root)
    store = Store(root)
    store.init()
    data = root / "data" / "statements.json"
    doc = json.loads(data.read_text(encoding="utf-8"))
    doc["rows"] = [_statement(signed=signed, kind=kind, channel=channel)]
    _dump(data, doc)
    exp = root / "data" / "experiments.json"
    edoc = json.loads(exp.read_text(encoding="utf-8"))
    edoc["rows"] = ([{"experiment_id": "000020", "method": NP.FORMAL_METHOD,
                      "evidence_kind": "proof", "code_path": LEAN_REL,
                      "claim_key": LEDGER_ID}] if channel else [])
    _dump(exp, edoc)
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / PC.TEX_NAME).write_bytes(_tex().encode("utf-8"))
    (package / "proofs").mkdir(parents=True, exist_ok=True)
    (package / "proofs" / "thm.tex").write_bytes(b"fixture\n")
    if channel:
        lean = root / LEAN_REL
        lean.parent.mkdir(parents=True, exist_ok=True)
        lean.write_bytes(LEAN_SOURCE.encode("utf-8"))
    PM.write_package(root, [PM.Row(**_row(channel=channel))])
    return root


def _mark_not_passed(root: pathlib.Path) -> None:
    """V 审过、判「不成立」（写口落台账一行，不翻位）⇒ `reviewed` 是 `未通过`。"""
    VR.record_verification(
        root, statement_id=SID, proof_text=PROOF_TEXT,
        verdict={"verdict": "不成立",
                 "findings": [{"level": "error", "step": 1,
                               "detail": "夹具：第 1 步的界对不上"}]},
        verifier="agent-V", proof_no=1)


def _corrupt_ledger(root: pathlib.Path) -> None:
    """审校台账在盘上、但读不出来（坏行）⇒ `reviewed` 是 `未读到`。"""
    ledger = VR.verification_ledger_path(root, SID)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_bytes("{ 这不是 JSON\n".encode("utf-8"))


def _kind_items(reading: dict) -> list[dict]:
    return [p for p in reading["problems"]
            if str(p.get("kind") or "") == PM.LOAD_BEARING_UNSIGNED]


def _reading(root: pathlib.Path) -> dict:
    return PM.mapping_reading(root, workspace_root=root)


# ================================================================== a：未审
def test_a_an_unreviewed_load_bearing_row_is_red_in_the_gate(
        tmp_path: pathlib.Path) -> None:
    """a：论文排成定理、V 从没送审 ⇒ 该 kind 进 problems，detail 点名 label → ledger_id。"""
    root = _workspace(tmp_path / "ws", signed=False)
    reading = _reading(root)
    unsigned = reading["theorem_unsigned"]
    assert unsigned["count"] == 1, unsigned
    assert [it["label"] for it in unsigned["items"]] == [LABEL], unsigned
    assert [it["reviewed"] for it in unsigned["items"]] == [PM.REVIEWED_UNREVIEWED], unsigned
    # 这一行的证据义务按通道转给了凭据格 ⇒ `load_bearing.gaps` 里没有它（缺口就在这）。
    assert reading["load_bearing"]["gaps"] == [], reading["load_bearing"]

    got = _kind_items(reading)
    assert got, reading["problems"]
    detail = str(got[0]["detail"])
    assert LABEL in detail and LEDGER_ID in detail, detail
    assert PM.REVIEWED_UNREVIEWED in detail, detail
    assert reading["state"] == "fail", reading["reason"]


# ================================================================== b：未通过
def test_b_a_not_passed_load_bearing_row_is_red_in_the_gate(
        tmp_path: pathlib.Path) -> None:
    """b：V 审过、判「不成立」⇒ 同一个 kind，detail 那一档写「未通过」（两档分得开）。"""
    root = _workspace(tmp_path / "ws", signed=False)
    _mark_not_passed(root)
    reading = _reading(root)
    unsigned = reading["theorem_unsigned"]
    assert [it["reviewed"] for it in unsigned["items"]] == [PM.REVIEWED_NOT_PASSED], unsigned

    got = _kind_items(reading)
    assert got, reading["problems"]
    detail = str(got[0]["detail"])
    assert LABEL in detail and LEDGER_ID in detail, detail
    assert PM.REVIEWED_NOT_PASSED in detail, detail
    assert reading["state"] == "fail", reading["reason"]


# ================================================================== c：反误伤
def test_c_a_signed_load_bearing_row_is_not_flagged(tmp_path: pathlib.Path) -> None:
    """c：全部签好 ⇒ 没有该 kind，`state=pass`（正控：不许把签好的行也拦）。"""
    root = _workspace(tmp_path / "ws", signed=True)
    reading = _reading(root)
    assert reading["theorem_unsigned"]["count"] == 0, reading["theorem_unsigned"]
    assert _kind_items(reading) == [], reading["problems"]
    assert reading["state"] == "pass", reading["reason"]


# ================================================================== d：读不到
def test_d_an_unreadable_sign_is_not_folded_into_unsigned_or_signed(
        tmp_path: pathlib.Path) -> None:
    """d：签状态读不到 ⇒ 单列 `unreadable`、不产出该 kind，但 `why` 要点名（没查成 ≠ 没签）。"""
    root = _workspace(tmp_path / "ws", signed=False)
    _corrupt_ledger(root)

    reading = _reading(root)
    unsigned = reading["theorem_unsigned"]
    assert unsigned["count"] == 0, unsigned
    assert [it["label"] for it in unsigned["items"]] == [], unsigned
    assert [it["label"] for it in unsigned["unreadable"]] == [LABEL], unsigned
    assert _kind_items(reading) == [], reading["problems"]
    # "不产出"必须带 why：`unreadable` 的读数与 `reason` 里那句都得在。
    assert "V 签没签读不到" in str(unsigned["why"]), unsigned["why"]
    assert "V 签没签读不到" in str(reading["reason"]), reading["reason"]


# ================================================================== e：反真空
@pytest.mark.parametrize("not_passed", [False, True], ids=["unreviewed", "not_passed"])
def test_e_removing_the_kind_from_the_vocabulary_turns_a_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch,
        not_passed: bool) -> None:
    """e：把该 kind 从 `ALL_PROBLEM_KINDS` 摘掉 ⇒ a / b 两条当场红（其余一切不变）。"""
    root = _workspace(tmp_path / "ws", signed=False)
    if not_passed:
        _mark_not_passed(root)

    # 先证明这一份夹具在"词表里有它"时是红的 —— 否则下面的"变绿"什么也证明不了。
    before = _reading(root)
    assert _kind_items(before), before["problems"]

    monkeypatch.setattr(
        PM, "ALL_PROBLEM_KINDS",
        tuple(k for k in PM.ALL_PROBLEM_KINDS if k != PM.LOAD_BEARING_UNSIGNED))
    after = _reading(root)
    assert _kind_items(after) == [], after["problems"]
    # 读数本身还在（摘掉的是"门"，不是"看得见"）。
    assert after["theorem_unsigned"]["count"] == 1, after["theorem_unsigned"]


# ================================================================== f：不双报
def test_f_the_same_unsigned_row_is_reported_once(tmp_path: pathlib.Path) -> None:
    """f：`_proof_index_problems` 已按行报过的 label 不再被重复点名（一个问题一个落点）。"""
    # 空通道 ⇒ 这一行走「手稿稿与签」那一档，`_proof_index_problems` 会逐行报它。
    root = _workspace(tmp_path / "ws", signed=False, channel=False)
    reading = _reading(root)
    assert reading["theorem_unsigned"]["count"] == 1, reading["theorem_unsigned"]
    got = _kind_items(reading)
    assert len(got) == 1, got
    # 这一条来自 `_proof_index_problems`（它带 label，detail 是逐行的那一句）；
    # 新增的聚合那一支只在 `load_bearing_gaps` 覆盖不到的行上出现。
    assert str(got[0].get("label") or "") == LABEL, got[0]
    assert reading["state"] == "fail", reading["reason"]


# ================================================================== g：读数不动
def test_g_the_reading_keeps_its_own_shape(tmp_path: pathlib.Path) -> None:
    """g：`theorem_unsigned` 的语义不动 —— `count` / 每条的 label / ledger_id / reviewed 都在。"""
    root = _workspace(tmp_path / "ws", signed=False)
    reading = _reading(root)
    unsigned = reading["theorem_unsigned"]
    assert unsigned["count"] == 1, unsigned
    item = unsigned["items"][0]
    assert item["label"] == LABEL, item
    assert item["ledger_id"] == LEDGER_ID, item
    assert item["reviewed"] == PM.REVIEWED_UNREVIEWED, item
    assert item["env_kind"] == "theorem", item
    # `kind_gap` 仍然只是读数（台账 kind 是 theorem，不是 conjecture）。
    assert reading["kind_gap"]["count"] == 0, reading["kind_gap"]
    assert "mapping_load_bearing_unsigned" in {
        str(p.get("kind") or "") for p in reading["problems"]}, reading["problems"]


# ================================================================== h：三态
def test_h_an_unreadable_obligation_premise_is_not_folded_into_red(
        tmp_path: pathlib.Path) -> None:
    """h：台账 `kind` 读不到 ⇒ "承重义务"的前提没成立 ⇒ 不折成红，但读数必须可见。"""
    root = _workspace(tmp_path / "ws", signed=False, kind=None, channel=False)
    reading = _reading(root)
    # 签那一格读得到（未审）⇒ 读数里点名它（不是"没有未签"）。
    assert [it["label"] for it in reading["theorem_unsigned"]["items"]] == [LABEL], \
        reading["theorem_unsigned"]
    # 但义务前提（这一行算不算命题）没查成 ⇒ 不进 problems；那一格在三态里可见。
    assert _kind_items(reading) == [], reading["problems"]
    assert [u.get("label") for u in reading["load_bearing"]["unreadable"]] == [LABEL], \
        reading["load_bearing"]
    assert "没查成" in str(reading["load_bearing"]["why"]), reading["load_bearing"]
    assert reading["state"] == "pass", reading["reason"]
