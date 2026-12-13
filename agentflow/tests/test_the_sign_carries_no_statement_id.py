# -*- coding: utf-8 -*-
"""V 签不再带命题号：认签只剩（稿路径, 正文 sha）。

业主 2026-12-06 裁定：「V 签逻辑上不该和 statement_id 绑定，删掉这格」。

为什么这格本来就多余（真机 projects/task-flt-2 的现场）：

```
out/vsigns/8f9ec918….json 盖 8f9ec918（台账里那段正文）
   artifact_path = manuscripts/B/b-proof-000000.md
   statement_id  = 000139        ← 签在收录之前发，号是那时随手写的"旧号"
而这一行是 stmt:000137。号与行不一致，于是旧读侧把一份"正文 sha 逐字相同"的
真签判成 borrowed（借光）—— 同一段正文，因为一个和身份无关的号被打成"别人的签"。
```

签的身份只有两样：它签的那段正文的 sha，以及那段正文在哪份稿里。命题号是
收录时才有的编号，签得比收录早，写进去只会在换号 / 换行时变成噪音。

判据形状：
* 正控：新发的签文件里不许出现 `statement_id` 这一格；
* 负控（老盘兼容）：历史签文件里有这一格、而且写着别的号 ⇒ 照样按（路径, sha）认签，
  不许因此判 borrowed；
* 反真空：`proof_no` 那一格的老口径不受影响（这一改只删号，不动别的身份格）。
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
CALL = "call-noid"
BODY = "1. 由定义直接得到。\n2. 由 1 得结论。"
SID = "000137"
LEGACY_SID = "000139"


def _row(sid: str, sha: str, *, pass_no: int, manuscript: str) -> dict[str, Any]:
    return {"verification_id": f"v-{pass_no:06d}", "statement_id": sid, "stmt_id": sid,
            "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
            "secretary_judge": {"checked": True, "axis": "clean"},
            "findings": [], "defect_step": None, "unresolved_errors": 0, "at": TS,
            "review_call": CALL, "review_pass": pass_no, "manuscript": manuscript}


def _ws(root: pathlib.Path, *, rel: str) -> str:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "verifications").mkdir(parents=True, exist_ok=True)
    (root / "data" / "statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": [
            {"stmt_id": SID, "kind": "lemma", "status": "active", "label": "夹具",
             "statement_full": "夹具命题。", "manuscripts": {"1": rel}}]},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    text = ("# 证明手稿（夹具）\n\n## 命题\n\n夹具命题。\n\n"
            f"## 证明\n\n{BODY}\n\n## 依赖\n\n| 引用 | 命题号 | 用在哪一步 |\n|---|---|---|\n")
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text, encoding="utf-8")
    return VS._sign_sha(VS.manuscript_proof_body(text))


def _issue(root: pathlib.Path, rel: str, sha: str) -> dict[str, Any]:
    need = VR.SIGN_STREAK_NEED
    rows = [_row(SID, sha, pass_no=n, manuscript=rel) for n in (1, 2, 3)]
    (root / "verifications" / f"{SID}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    passes = [{"verification_id": r["verification_id"], "at": r["at"],
               "proof_sha256": sha, "review_call": CALL, "review_pass": r["review_pass"]}
              for r in rows]
    got = VS.issue(root, artifact_sha=sha, streak=need, need=need, artifact_path=rel,
                   ledger=f"verifications/{SID}.jsonl#{rows[-1]['verification_id']}",
                   statement_id=SID, proof_no=1, passes=passes, at=TS, by="secretary:B")
    assert got.get("written") is True, got
    return got


def test_positive_the_issued_sign_file_carries_no_statement_id(tmp_path: pathlib.Path) -> None:
    """正控：新发的签文件里不许有 `statement_id` 这一格。"""
    rel = f"manuscripts/B/b-proof-{SID}.md"
    sha = _ws(tmp_path, rel=rel)
    _issue(tmp_path, rel, sha)

    doc = json.loads((tmp_path / "out" / "vsigns" / f"{sha}.json").read_text(encoding="utf-8"))

    assert "statement_id" not in doc, sorted(doc)
    assert doc["artifact_sha"] == sha and doc["artifact_path"] == rel, doc


def test_negative_control_a_legacy_sign_naming_another_statement_still_counts(
        tmp_path: pathlib.Path) -> None:
    """负控（老盘兼容）：历史签里写着别的号，仍按（路径, sha）认签，不许判借光。"""
    rel = f"manuscripts/B/b-proof-{SID}.md"
    sha = _ws(tmp_path, rel=rel)
    _issue(tmp_path, rel, sha)
    path = tmp_path / "out" / "vsigns" / f"{sha}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["statement_id"] = LEGACY_SID          # 模拟历史签：号写在收录之前、是旧号
    path.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                    encoding="utf-8")

    got = VS.sign_reading(tmp_path, statement_id=SID, manuscript_path=rel)

    assert got["state"] == "signed", got
    assert got["votes"] == got["need"] == VR.SIGN_STREAK_NEED, got


def test_anti_vacuum_proof_no_is_still_read_from_legacy_files(
        tmp_path: pathlib.Path) -> None:
    """反真空：这一改只删号 —— 老的 `proof_no` 兼容读法不受影响。"""
    rel = f"manuscripts/B/b-proof-{SID}.md"
    sha = _ws(tmp_path, rel=rel)
    _issue(tmp_path, rel, sha)

    got = VS.sign_reading(tmp_path, statement_id=SID, manuscript_path=rel, proof_no=1)

    assert got["state"] == "signed", got
