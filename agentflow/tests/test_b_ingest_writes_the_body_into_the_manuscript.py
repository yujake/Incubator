# -*- coding: utf-8 -*-
"""B 收录正文时，必须把这一份正文写进它签上记的那份稿（对稿做 edit）。

业主 2026-12-06 裁定：「B 需要写进稿」「V 审接收稿文件而非文本」。

## 现场（projects/task-flt-2）

```
out/vsigns/8f9ec918….json  盖 8f9ec918 · artifact_path = manuscripts/B/b-proof-000000.md
verifications/000139.jsonl 三票成立 · manuscript = manuscripts/B/b-proof-000000.md
statements[000137]         proof_text = 8f9ec918 那一段 · manuscripts = {1: B/b-proof-000000.md}
manuscripts/B/b-proof-000000.md 正文 = 58bc84b6（洗前）· mtime 比那三票更早，从未被重写
```

`proof_text_manuscript_sign_gate` 改前只查"有没有一条覆盖这段正文的成立签、且 manuscript 非空"，
从不打开那个文件 ⇒ B 把文字写进台账、稿文件却停在上一次的内容，此后按稿读签只能看到
`signed_other_copy` / `borrowed`。

## 判据形状

* 正控：签记的那份稿正文是旧的 ⇒ 闸放行并且把新正文写进该稿的 `## 证明` 节，
  写完文件正文 sha == 这一份正文的 sha；稿头与 `## 依赖` 一个字不动；
* 负控（缺文件）：签记的稿不在盘上 ⇒ 拒收（不许只把文字写进台账）；
* 负控（没有 `## 证明` 这一节）：写不进去 ⇒ 拒收；
* 反真空：稿里本来就是这一份正文 ⇒ 放行但不写盘（`written=False`，mtime 不变）。
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import proofregistry as PR  # noqa: E402
from agentflow import secretary_evidence as SE  # noqa: E402
from agentflow import vsigns as VS  # noqa: E402
from agentflow.store import Store  # noqa: E402

SID = "000137"
REL = "manuscripts/B/b-proof-000137.md"
NEW = "新正文：\n1. 由定义直接得到。\n2. 由 1 得结论。"
OLD = "旧正文一段（洗前）。"
TS = "2026-12-06T00:00:00+08:00"


def _manuscript(root: pathlib.Path, body: str, *, with_section: bool = True) -> str:
    text = ("# 证明手稿（夹具）\n\n- 计划：夹具\n\n## 命题\n\n夹具命题。\n\n")
    if with_section:
        text += f"## 证明\n\n{body}\n\n"
    text += "## 依赖\n\n| 引用 | 命题号 | 用在哪一步 |\n|---|---|---|\n"
    path = root / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def _ws(root: pathlib.Path) -> tuple[Store, str]:
    store = Store(root)
    store.init()
    return store, PR.proof_sha(NEW)


def _cover_with_sign(root: pathlib.Path, *, sha: str) -> None:
    """三票成立 + 发一份签（`artifact_path` = 这份稿的路径）。"""
    need = 3
    rows = [{"verification_id": f"v-{n:06d}", "statement_id": SID, "stmt_id": SID,
             "proof_no": 1, "proof_sha256": sha, "verdict": "成立",
             "secretary_judge": {"checked": True, "axis": "clean"},
             "findings": [], "defect_step": None, "unresolved_errors": 0, "at": TS,
             "review_call": "call-1", "review_pass": n, "manuscript": REL}
            for n in (1, 2, 3)]
    (root / "verifications").mkdir(parents=True, exist_ok=True)
    (root / "verifications" / f"{SID}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    passes = [{"verification_id": r["verification_id"], "at": r["at"],
               "proof_sha256": sha, "review_call": "call-1", "review_pass": r["review_pass"]}
              for r in rows]
    got = VS.issue(root, artifact_sha=sha, streak=need, need=need, artifact_path=REL,
                   ledger=f"verifications/{SID}.jsonl#v-000003",
                   statement_id=SID, proof_no=1, passes=passes, at=TS, by="secretary:B")
    assert got.get("written") is True, got
    # 行要在册（闸按号定位）
    (root / "data" / "statements.json").write_text(
        json.dumps({"schema_version": 2, "rows": [
            {"stmt_id": SID, "kind": "lemma", "status": "active", "label": "夹具",
             "statement_full": "夹具命题。", "manuscripts": {"1": REL}}]},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_positive_the_body_is_written_into_the_signed_manuscript(
        tmp_path: pathlib.Path) -> None:
    """正控：稿里是旧正文 ⇒ 闸放行并把新正文写进 `## 证明`，稿头与依赖节不动。"""
    store, sha = _ws(tmp_path)
    _manuscript(tmp_path, OLD)
    _cover_with_sign(tmp_path, sha=sha)
    before = (tmp_path / REL).read_text(encoding="utf-8")

    got = SE.proof_text_manuscript_sign_gate(
        store, proof_text=NEW, statement_id=SID, manuscript_path=REL)

    assert got["ok"] is True, got
    carrier = got.get("carrier") or {}
    assert carrier.get("written") is True, carrier
    after = (tmp_path / REL).read_text(encoding="utf-8")
    assert OLD not in after, after
    assert "## 依赖" in after and "## 命题" in after, after
    assert after.split("## 证明")[0] == before.split("## 证明")[0], "稿头被改动了"
    body = VS.manuscript_proof_body(after)
    assert PR.proof_sha(body) == PR.proof_sha(VS.manuscript_proof_body(NEW) or NEW), after


def test_negative_control_a_missing_carrier_refuses(tmp_path: pathlib.Path) -> None:
    """负控：签记的稿不在盘上 ⇒ 拒收（不许只把文字写进台账）。"""
    store, sha = _ws(tmp_path)
    _cover_with_sign(tmp_path, sha=sha)          # 刻意不写那份稿

    got = SE.proof_text_manuscript_sign_gate(
        store, proof_text=NEW, statement_id=SID, manuscript_path=REL)

    assert got["ok"] is False, got
    assert "载体" in str(got.get("reason") or ""), got.get("reason")


def test_negative_control_a_manuscript_without_the_section_refuses(
        tmp_path: pathlib.Path) -> None:
    """负控：稿里没有 `## 证明` 这一节 ⇒ 写不进去 ⇒ 拒收。"""
    store, sha = _ws(tmp_path)
    _manuscript(tmp_path, OLD, with_section=False)
    _cover_with_sign(tmp_path, sha=sha)

    got = SE.proof_text_manuscript_sign_gate(
        store, proof_text=NEW, statement_id=SID, manuscript_path=REL)

    assert got["ok"] is False, got
    assert "## 证明" in str(got.get("reason") or ""), got.get("reason")


def test_anti_vacuum_an_already_matching_body_is_not_rewritten(
        tmp_path: pathlib.Path) -> None:
    """反真空：稿里本来就是这一份正文 ⇒ 放行但不写盘（mtime 不变）。"""
    store, sha = _ws(tmp_path)
    _manuscript(tmp_path, NEW)
    _cover_with_sign(tmp_path, sha=sha)
    path = tmp_path / REL
    mtime = path.stat().st_mtime_ns

    got = SE.proof_text_manuscript_sign_gate(
        store, proof_text=NEW, statement_id=SID, manuscript_path=REL)

    assert got["ok"] is True, got
    assert (got.get("carrier") or {}).get("written") is False, got.get("carrier")
    assert path.stat().st_mtime_ns == mtime, "稿没变却重写了"
