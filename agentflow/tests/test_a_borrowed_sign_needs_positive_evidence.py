# -*- coding: utf-8 -*-
"""判据：判 `borrowed` 要有正面证据；"认不出目标稿"是没查成，不是借光。

## 病态现场（triage-38 的 F24 / F26，2026-12-09）

`vsigns._reading_with_credential` 在认签那一格没查成时（`sign_manuscript_matches`
返回 `checked=False`：目标稿路径取不到 —— 调用方没点名、这一行也没记稿、又没有 store）
落进下面 `not matched` 那一支，判成 `borrowed`（借光）。于是 F 侧读到的是

    checked=False · state=borrowed
    why「…复算通过，但目标稿路径 / 目标正文 sha 认不出 ⇒ 这一格没查成（不是「不匹配」）
        ⇒ 借光不算签」

一句话里同时说"没查成"与"借光"——三态纪律上这是把"没查成"写成了"对不上"。
F 的交差读数据此报"已签 0/1"，而那一份其实是签了的（只是这一趟没把已知的稿路径传下来）。

## 判据形状（先红后绿）

| # | 造什么 | 期望 | 改前 |
|---|---|---|---|
| a | 正控：目标稿认得出（调用方点名），而这一签的台账锚点审的是别条命题的稿 | `state=borrowed`、`checked=True`、why 点名两份稿 | 红：`checked=False` |
| b | 三态：签能复算，但目标稿路径认不出 | `state=borrowed_unknown`、`checked=False`、why 说没查成、不说借光 | 红：`state=borrowed` |
| c | 反真空：把"认不出 ⇒ borrowed_unknown"那一条摘掉（让 match 恒 `checked=True`） | b 的核心断言必须不成立 | — |
| d | 读侧（F 的交差读数）：同 b 的现场 | 四档是"没查成"，why 不许出现"借光" | 红：why 带"借光不算签" |
| e | 受控词表 | `borrowed_unknown` 在 `SIGN_READING_WORDS` 里，且不是 `borrowed` | 红：词表里没有 |

## 为什么 a 的"正面证据"是那条台账锚点

认签的唯一键是（稿路径, 正文 sha）。签文件自己记的路径是"它说它盖在哪"，不构成
证据（2026-12-09 已删掉"拿签自己的路径当目标稿"那条自洽比较）。a 里那一签的
`passes` 三票落在 `verifications/000002.jsonl`，锚点行上的 `manuscript` 是
`manuscripts/F/f-proof-000002.md`（另一条命题的稿），而签文件把自己记成
`manuscripts/F/f-proof-000001.md`（这一行要认的稿）⇒ 这一签的正文与路径不同源，
本行不能认它（`sign_manuscript_matches` 的 `ledger_ok=False` 那一支）。

全部 tmp 工作区、零模型调用、不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from agentflow import vsigns as VS

CALL = "call-borrowed"
AT = "2026-12-09T00:00:00+08:00"
BODY = "1. 由定义直接得到。\n2. 由 1 与假设得结论。"
SID_ASKS = "000001"
SID_SIGNED = "000002"
REL_ASKS = f"manuscripts/F/f-proof-{SID_ASKS}.md"
REL_SIGNED = f"manuscripts/F/f-proof-{SID_SIGNED}.md"

#: 三态那一档的结论词（先写成字面量：改前这一档根本不存在，用常量会在 import 期
#: AttributeError，量不到"旧读数是什么"；词表那一条 e 再钉产品常量）。
BORROWED_UNKNOWN = "borrowed_unknown"


# ---------------------------------------------------------------- 夹具

def _write_text(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _write_json(path: pathlib.Path, doc: object) -> None:
    _write_text(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def _manuscript(root: pathlib.Path, rel: str, body: str) -> str:
    text = ("# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n"
            f"## 证明\n\n{body}\n\n## 依赖\n\n"
            "| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
            "|---|---|---|\n")
    _write_text(root / rel, text)
    return VS._sign_sha(VS.manuscript_proof_body(text))


def _row(sid: str, sha: str, *, pass_no: int, manuscript: str) -> dict[str, Any]:
    return {"verification_id": f"v-{pass_no:06d}", "statement_id": sid, "stmt_id": sid,
            "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
            "secretary_judge": {"checked": True, "axis": "clean"},
            "findings": [], "defect_step": None, "unresolved_errors": 0, "at": AT,
            "review_call": CALL, "review_pass": pass_no, "manuscript": manuscript}


def _ledger(root: pathlib.Path, sid: str, sha: str, manuscript: str) -> None:
    rows = [_row(sid, sha, pass_no=n, manuscript=manuscript) for n in (1, 2, 3)]
    _write_text(root / "verifications" / f"{sid}.jsonl",
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def _sign_file(root: pathlib.Path, sha: str, *, artifact_path: str,
               statement_id: str, ledger_sid: str) -> None:
    """手写一份可复算的签（三票同源、锚在 `verifications/<ledger_sid>.jsonl`）。"""
    doc = {
        "schema": VS.SIGN_SCHEMA, "artifact_sha": sha, "artifact_path": artifact_path,
        "ledger": f"verifications/{ledger_sid}.jsonl#v-000003",
        "statement_id": statement_id, "proof_no": 1,
        "verdict": "成立", "streak": 3, "need": 3,
        "passes": [{"verification_id": f"v-{n:06d}", "at": AT, "proof_sha256": sha,
                    "review_call": CALL, "review_pass": n} for n in (1, 2, 3)],
        "objections": [], "at": AT, "written_by": "handwritten",
    }
    _write_json(root / "out" / "vsigns" / f"{sha}.json", doc)


def _workspace(root: pathlib.Path) -> tuple[str, str, str]:
    """两张命题行 + 两份同正文的稿 + SID_SIGNED 的签。

    签自己记的稿是 `REL_ASKS`（这一行要认的稿），而它的台账锚点审的是
    `REL_SIGNED`（另一条命题的稿）—— 正控 a 要的"签其实在别条命题的稿上"。
    返回 `(正控用的 sha, 两份稿路径, 目标行)`。
    """
    sha = _manuscript(root, REL_ASKS, BODY)
    _manuscript(root, REL_SIGNED, BODY)  # 同一段正文，另一条命题的稿
    _write_json(root / "data" / "statements.json", {
        "schema_version": 2,
        "rows": [
            {"stmt_id": SID_ASKS, "kind": "conjecture", "status": "active",
             "label": "问的那一行", "statement_full": "夹具命题。",
             "manuscripts": {"1": REL_ASKS}, "manuscript_id": SID_ASKS,
             "manuscript_family": "f-proof"},
            {"stmt_id": SID_SIGNED, "kind": "conjecture", "status": "active",
             "label": "签的归属那一行", "statement_full": "夹具命题。",
             "manuscripts": {"1": REL_SIGNED}, "manuscript_id": SID_SIGNED,
             "manuscript_family": "f-proof"},
        ]})
    _ledger(root, SID_SIGNED, sha, REL_SIGNED)
    _sign_file(root, sha, artifact_path=REL_ASKS, statement_id=SID_SIGNED,
               ledger_sid=SID_SIGNED)
    return sha, REL_ASKS, SID_ASKS


# ---------------------------------------------------------------- a 正面证据
def test_a_a_sign_whose_evidence_is_another_statement_s_manuscript_is_borrowed(
        tmp_path: pathlib.Path) -> None:
    """a（正控）：目标稿认得出、签的台账锚点在别条命题的稿上 ⇒ `borrowed`、`checked=True`。

    改前红：同一现场判出来是 `state=borrowed` + `checked=False` —— 结论对了，
    但"查成了"这一格没翻；读侧于是把它当"没查成"。
    """
    sha, rel, sid = _workspace(tmp_path)

    got = VS.sign_reading(tmp_path, statement_id=sid, proof_text=BODY,
                          manuscript_path=rel)

    assert got["state"] == "borrowed", got
    assert got["checked"] is True, got
    assert int(got["votes"]) == 0 and int(got["need"]) == 3, got
    match = dict((got.get("credential") or {}).get("manuscript") or {})
    assert match.get("checked") is True, match
    assert match.get("matched") is False, match
    assert match.get("path_matched") is True, match          # 签记的正是这一行要认的稿
    assert match.get("ledger_path") == REL_SIGNED, match      # 证据在别条命题的稿上
    assert match.get("effective_path") == rel, match
    why = str(got.get("why") or "")
    assert "借光不算签" in why, why
    assert REL_SIGNED in why, why
    assert str(got.get("sha") or "") == sha, got


# ---------------------------------------------------------------- b 三态
def test_b_an_unrecognized_target_manuscript_is_not_borrowed(
        tmp_path: pathlib.Path) -> None:
    """b（三态）：签可复算，但目标稿路径认不出 ⇒ `borrowed_unknown`，不许判 `borrowed`。

    改前红（这是 triage-38 F26 的读数）：`state=borrowed` + `checked=False`，
    why 里同时写着"没查成"与"借光不算签"。这一档不是"对不上"，是"没查成"。
    """
    sha, rel, _sid = _workspace(tmp_path)

    # 不点名稿、不给 store：目标稿路径取不到（调用方没给、这一行也没记）。
    got = VS.sign_reading(tmp_path, statement_id=SID_ASKS, proof_text=BODY)

    assert str(got.get("sha") or "") == sha, got
    assert (got.get("credential") or {}).get("recomputable") is True, got
    assert got["state"] == BORROWED_UNKNOWN, got
    assert got["checked"] is False, got
    match = dict((got.get("credential") or {}).get("manuscript") or {})
    assert match.get("checked") is False, match
    assert match.get("matched") is False, match
    why = str(got.get("why") or "")
    assert "没查成" in why, why
    # 旧读数的那句结论（"⇒ 借光不算签"）一个字都不许再出现；写明"不是借光"是允许的。
    assert "⇒ 借光不算签" not in why, why
    assert "不是「借光」" in why, why


# ---------------------------------------------------------------- c 反真空
def test_c_removing_the_guard_turns_the_tristate_criterion_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把"认不出 ⇒ borrowed_unknown"那一条摘掉 ⇒ b 的核心断言必须不成立。

    摘法：让 `sign_manuscript_matches` 无论目标稿认不认得出都回 `checked=True`
    （"没查成"这一档被并进"查成了对不上"）。b 量的 `state == borrowed_unknown`
    在这一档下不成立 —— 它就是改前的形态。
    """
    _sha, _rel, _sid = _workspace(tmp_path)
    real = VS.sign_manuscript_matches

    def _no_unchecked(*args: Any, **kwargs: Any) -> dict[str, Any]:
        one = dict(real(*args, **kwargs) or {})
        one["checked"] = True       # 摘掉"认不出"这一档
        return one

    monkeypatch.setattr(VS, "sign_manuscript_matches", _no_unchecked)
    got = VS.sign_reading(tmp_path, statement_id=SID_ASKS, proof_text=BODY)

    # b 的核心断言在这一档下必须不成立（否则 b 判的不是这条分支）
    assert got["state"] != BORROWED_UNKNOWN, got
    assert got["state"] == "borrowed", got
    assert "借光" in str(got.get("why") or ""), got


# ---------------------------------------------------------------- d 读侧
def test_d_the_facing_readout_says_not_checked_not_borrowed(
        tmp_path: pathlib.Path) -> None:
    """d（读侧）：同一现场，F 的交差读数必须是"没查成"，why 不许出现"借光"。

    改前红：`delivery_reading` 的 why 逐字带着 `state=borrowed` 的"借光不算签"
    —— F 侧读到的是一句"对不上"，而事实是这一格没查成。
    """
    from agentflow.agent_f import vsign as FVS

    _sha, _rel, _sid = _workspace(tmp_path)

    reading = FVS.delivery_reading(tmp_path, statement_id=SID_ASKS, proof_text=BODY)

    assert reading["state"] == FVS.STATE_UNKNOWN, reading
    assert reading["delivered"] is False, reading
    why = str(reading.get("why") or "")
    assert "没查成" in why, why
    # 读侧不许把旧结论原样转述出来（"⇒ 借光不算签"）；"不是借光"的澄清可以有。
    assert "⇒ 借光不算签" not in why, why
    assert "待签" in why or "不算交差" in why, why


# ---------------------------------------------------------------- e 受控词表
def test_e_the_new_state_is_in_the_controlled_vocabulary() -> None:
    """e（反真空）：`borrowed_unknown` 必须是受控词表里的词，且不许与 `borrowed` 同值。"""
    assert getattr(VS, "BORROWED_UNKNOWN", "") == BORROWED_UNKNOWN, (
        "产品常量没有落到这个词上")
    assert BORROWED_UNKNOWN in VS.SIGN_READING_WORDS, VS.SIGN_READING_WORDS
    assert BORROWED_UNKNOWN != "borrowed"
