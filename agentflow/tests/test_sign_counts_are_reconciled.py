# -*- coding: utf-8 -*-
"""读数审计 ③-3：四个"签数"必须互相对账（并排印四个数、不说该不该相等 = 留给读者猜）。

## 四个数与它们的量

| 键 | 量 | 出处 |
|---|---|---|
| `signs.recomputable` | 复算通过的签凭据份数（权威口） | `vsigns.credentials_reading` |
| `sign_files` | `out/vsigns/*.json` 的文件数（含 `issued.json`） | `_digest_sign_files` |
| `signs.files` | 逐份签文件数（不含 `issued.json`） | `_digest_sign_reading` |
| `signed_proofs` | 收工行自报"签住的证明位" | `agent_run_end.final_gaps_reading` |

真机现场（84）：`signed_proofs=31` 而 `sign_files=3`，四个数并排印、无一处 `problems`。
改后 `run_digest.signs_reconcile` 做四条对账，`conflict=true` 时逐条点名差在哪；
权威口是 `signs.recomputable`（不改口径）。

## 成对

正控：收工行自报 31 位、盘上 0 份可复算凭据 ⇒ `conflict=true`，点名 31 vs 0。
反真空①：收工行自报 0 位、盘上一份签文件都没有 ⇒ `conflict=false`（0 与 0 对上了）。
反真空②：同一份盘上事实改用会话作用域 ⇒ 不拿整工作区的签文件比这一趟的
`signed_proofs`（那一条检查不出现、`conflict=false`）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import sessions as SS
from agentflow.webui import readers as R

SID = "s-sign-reconcile"
TS = "2026-12-11T00:00:00+08:00"


def _write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _workspace(tmp_path: pathlib.Path, *, signed: int, total: int,
               sign_files: int) -> pathlib.Path:
    root = tmp_path / f"ws-{signed}-{total}-{sign_files}"
    SS.append(root, {"kind": "agent_run_start", "role": "B", "task_id": "t-000001",
                     "ts": TS}, sid=SID)
    SS.append(root, {"kind": "agent_run_end", "role": "B", "task_id": "t-000001",
                     "stop_reason": "final",
                     "final_gaps_reading": {"total": total,
                                            "unsigned": total - signed},
                     "ts": "2026-12-11T00:10:00+08:00"}, sid=SID)
    for i in range(sign_files):
        _write(root / "out" / "vsigns" / f"{i:064x}.json",
               json.dumps({"artifact_sha": f"{i:064x}"}, ensure_ascii=False) + "\n")
    if sign_files:
        _write(root / "out" / "vsigns" / "issued.json",
               json.dumps({"issued": []}, ensure_ascii=False) + "\n")
    return root


# ====================================================================== 正控
def test_self_reported_signed_proofs_must_not_exceed_the_disk(tmp_path: pathlib.Path) -> None:
    """正控：收工行自称签住 31 位、盘上 0 份可复算凭据 ⇒ 冲突被点名。"""
    face = R.run_digest(_workspace(tmp_path, signed=31, total=32, sign_files=3))
    rec = face["signs_reconcile"]
    assert face["signed_proofs"] == 31, face["signed_proofs"]
    assert face["sign_files"] == 4, face["sign_files"]
    assert face["signs"]["files"] == 3 and face["signs"]["ledger_present"] is True, face["signs"]
    assert rec["checked"] is True, rec
    assert rec["conflict"] is True, rec
    codes = {one["code"] for one in rec["conflicts"]}
    assert "signed_proofs_within_recomputable" in codes, rec
    one = [x for x in rec["conflicts"]
           if x["code"] == "signed_proofs_within_recomputable"][0]
    assert one["left"] == 31 and one["right"] == 0, one
    # 权威口写死（四个数不能各说各话）。
    assert "signs.recomputable" in rec["authority"], rec
    # 同一批文件的两种数法先自洽（4 = 3 + 1），所以上面的冲突不是"数错了文件"。
    identity = [x for x in rec["checks"] if x["code"] == "sign_files_identity"][0]
    assert identity["ok"] is True, identity


# ====================================================================== 反真空
def test_zero_signed_and_zero_files_is_not_a_conflict(tmp_path: pathlib.Path) -> None:
    """反真空①：0 位签住、0 份签文件 ⇒ 不许报冲突（这一格不是"永远红"）。"""
    face = R.run_digest(_workspace(tmp_path, signed=0, total=2, sign_files=0))
    rec = face["signs_reconcile"]
    assert face["signed_proofs"] == 0 and face["sign_files"] == 0, face
    assert rec["conflict"] is False, rec
    assert rec["conflicts"] == [], rec


def test_a_session_scope_does_not_compare_workspace_sign_files(
        tmp_path: pathlib.Path) -> None:
    """反真空②：会话作用域下不拿整工作区的签文件比这一趟（那一条检查不出现）。"""
    root = _workspace(tmp_path, signed=31, total=32, sign_files=3)
    face = R.run_digest(root, sid=SID)
    rec = face["signs_reconcile"]
    assert rec["scope"] == "session", rec
    assert all(x["code"] != "signed_proofs_within_recomputable"
               for x in rec["checks"]), rec
    assert rec["conflict"] is False, rec
