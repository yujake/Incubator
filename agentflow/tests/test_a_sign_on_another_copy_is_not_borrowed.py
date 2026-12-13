# -*- coding: utf-8 -*-
"""同一段正文的另一份稿：不许读成 borrowed（借光），要读成 signed_other_copy。

## 病态现场（真机 projects/task-flt-2，2026-12-06 继承时暴露）

同一命题存在两份正文、两份签：


stmt:000137.proof_text     1277 字 · sha 8f9ec918…  ← 洗稿后收录进台账的正文
manuscripts/B/b-proof-000000.md 正文 1131 字 · sha 58bc84b6…  ← 盘上那份（还是洗前正文）
out/vsigns/8f9ec918….json  盖 8f9ec918、artifact_path=manuscripts/B/b-proof-000000.md
out/vsigns/58bc84b6….json  盖 58bc84b6、artifact_path=manuscripts/F/f-proof-000000.md


按"稿路径 + 正文 sha"认签：问台账正文 ⇒ 签归本行（signed 3/3）；
问盘上那份稿 ⇒ 找到 58bc84b6 那一签，它盖的是 F 的稿，而本行记的是 B 的稿


⇒ 旧读数：state=borrowed，why「签盖的是 F/…，而要认的稿是 B/… ⇒ 稿路径对不上 ⇒ 借光不算签」


"借光"是错的：这一签盖的正文 sha 与本行逐字相同，它不是别人的签；差别只在
"这份稿没有它自己的签"。真借光（签是另一条命题的、号与稿都对不上）另有其形态。
两者混在一个档里，继承过滤器就把最底两条地基（000137 归约 / 000138 n=4）当成
"借来的签"拒收。

## 判据形状

* 正控：签的 artifact_sha 与目标逐字相同、artifact_path 是另一份稿 ⇒
  state == "signed_other_copy"，why 里两份路径都点名，且不许是 borrowed；
* 负控①（真借光仍在）：签盖的是另一段正文（sha 不同）⇒ 仍是 borrowed；
* 负控②（同一份稿的签仍是 signed）：路径与 sha 都对上 ⇒ signed（这一改不许误伤）；
* 反真空：signed_other_copy 必须在受控词表 SIGN_READING_WORDS 里（不是随手写的字符串）。
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import verifications as VR  # noqa: E402
from agentflow import vsigns as VS  # noqa: E402

TS = "2026-12-06T00:00:00+08:00"
CALL = "call-copy"
BODY = "1. 由定义直接得到。\n2. 由 1 得结论。"
OTHER = "1. 另一段正文（不同的 sha）。\n2. 结论。"
SID = "000137"


def _row(sid: str, sha: str, *, pass_no: int, manuscript: str) -> dict[str, Any]:
    return {"verification_id": f"v-{pass_no:06d}", "statement_id": sid, "stmt_id": sid,
            "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
            "secretary_judge": {"checked": True, "axis": "clean"},
            "findings": [], "defect_step": None, "unresolved_errors": 0, "at": TS,
            "review_call": CALL, "review_pass": pass_no, "manuscript": manuscript}


def _ws(root: pathlib.Path, *, statements: list[dict[str, Any]]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "verifications").mkdir(parents=True, exist_ok=True)
    (root / "data" / "statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": statements}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")


def _manuscript(root: pathlib.Path, rel: str, body: str) -> str:
    text = ("# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n"
            f"## 证明\n\n{body}\n\n## 依赖\n\n| 引用 | 命题号 | 用在哪一步 |\n|---|---|---|\n")
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return VS._sign_sha(VS.manuscript_proof_body(text))


def _issue_signed_copy(root: pathlib.Path, *, signed_rel: str, sha: str) -> None:
    """在 `signed_rel` 上发一份 3/3 的签（签文件里的 artifact_path 就是它）。"""
    need = VR.SIGN_STREAK_NEED
    ledger_rows = [_row(SID, sha, pass_no=n, manuscript=signed_rel) for n in (1, 2, 3)]
    path = root / "verifications" / f"{SID}.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ledger_rows),
                    encoding="utf-8")
    passes = [{"verification_id": r["verification_id"], "at": r["at"],
               "proof_sha256": sha, "review_call": CALL,
               "review_pass": r["review_pass"]} for r in ledger_rows]
    got = VS.issue(root, artifact_sha=sha, streak=need, need=need,
                   artifact_path=signed_rel,
                   ledger=f"verifications/{SID}.jsonl#{ledger_rows[-1]['verification_id']}",
                   statement_id=SID, proof_no=1, passes=passes, at=TS, by="secretary:B")
    assert got.get("written") is True, got


def test_positive_a_sign_on_another_copy_is_not_borrowed(tmp_path: pathlib.Path) -> None:
    """正控：正文 sha 相同、稿路径是另一份 ⇒ `signed_other_copy`（不是借光）。"""
    signed_rel = f"manuscripts/F/f-proof-{SID}.md"
    asked_rel = f"manuscripts/B/b-proof-{SID}.md"
    sha = _manuscript(tmp_path, signed_rel, BODY)
    _manuscript(tmp_path, asked_rel, BODY)  # 同一段正文的另一份稿
    _ws(tmp_path, statements=[{"stmt_id": SID, "kind": "lemma", "status": "active",
                               "label": "夹具", "statement_full": "夹具命题。",
                               "manuscripts": {"1": asked_rel}}])
    _issue_signed_copy(tmp_path, signed_rel=signed_rel, sha=sha)

    got = VS.sign_reading(tmp_path, statement_id=SID, manuscript_path=asked_rel)

    assert got["state"] == "signed_other_copy", got
    assert got["state"] != "borrowed", got["why"]
    assert got["votes"] == 0 and got["need"] == VR.SIGN_STREAK_NEED, got
    why = str(got.get("why") or "")
    assert signed_rel in why and asked_rel in why, why
    assert "借光不算签" not in why, why


def test_negative_control_a_sign_for_another_body_is_not_this_state(
        tmp_path: pathlib.Path) -> None:
    """负控①：签盖的是另一段正文（sha 不同） ⇒ 不许读成 `signed_other_copy`。

    这一档的产品读数是 `stale`（同号别的版本审过、这一版没有覆盖行）—— 名称由
    `sign_reading` 的既有口径定；本判据只钉「新档不许越界到这里」。
    """
    signed_rel = f"manuscripts/F/f-proof-{SID}.md"
    asked_rel = f"manuscripts/B/b-proof-{SID}.md"
    other_sha = _manuscript(tmp_path, signed_rel, OTHER)
    _manuscript(tmp_path, asked_rel, BODY)
    _ws(tmp_path, statements=[{"stmt_id": SID, "kind": "lemma", "status": "active",
                               "label": "夹具", "statement_full": "夹具命题。",
                               "manuscripts": {"1": asked_rel}}])
    _issue_signed_copy(tmp_path, signed_rel=signed_rel, sha=other_sha)

    got = VS.sign_reading(tmp_path, statement_id=SID, manuscript_path=asked_rel)

    assert got["state"] != "signed_other_copy", got
    assert got["state"] == "stale", got
    assert got["votes"] == 0, got


def test_negative_control_the_same_manuscript_still_reads_signed(tmp_path: pathlib.Path) -> None:
    """负控②：路径与 sha 都对得上 ⇒ 仍是 `signed`（这一改不许误伤）。"""
    rel = f"manuscripts/B/b-proof-{SID}.md"
    sha = _manuscript(tmp_path, rel, BODY)
    _ws(tmp_path, statements=[{"stmt_id": SID, "kind": "lemma", "status": "active",
                               "label": "夹具", "statement_full": "夹具命题。",
                               "manuscripts": {"1": rel}}])
    _issue_signed_copy(tmp_path, signed_rel=rel, sha=sha)

    got = VS.sign_reading(tmp_path, statement_id=SID, manuscript_path=rel)

    assert got["state"] == "signed", got
    assert got["votes"] == got["need"] == VR.SIGN_STREAK_NEED, got


def test_anti_vacuum_the_new_state_is_in_the_controlled_vocabulary() -> None:
    """反真空：新档必须在受控词表里（不是随手写的字符串）。"""
    assert VS.SIGNED_OTHER_COPY in VS.SIGN_READING_WORDS
    assert VS.SIGNED_OTHER_COPY != "borrowed"
