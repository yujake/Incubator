# -*- coding: utf-8 -*-
"""判据：同一篇论文两行时，读「这篇论文说了什么」只读现行那一行。

## 现场（2026-12-14，projects/my-research-4）

`documents` 里 `000001`、`000002` 两行都是 `kind=paper`、标题逐字相同：
G4（t-000487，11:11）先落一行，G8（t-000562，13:59）按它自己的实例归属另起一行
（新 `doc_id`，`revision=1`）。两份都是同一篇论文的稿，现行是 `000002`。

改前读数各自取一份：

- `closing.document_versions_reading` 已点名两行、且 `current=000002`；
- `papermapping.current_paper_documents` 也按时间取最新；
- 但 `closing.paper_claims_reading` 把两行并集起来（20 条断言 = 10 + 10），
  旧行里已经删掉的断言会被当成「论文里写了」；
- `papermapping.paper_citations` 同样并集两行，旧行的声明号会回流到对应表核对；
- `writemenu._documents_paper_row` 取 `papers[0]`，却把那一行叫「最近一条」。

## 判据

| # | 判据 |
|---|---|
| a | 两行并存时 `paper_claims_reading` 只读现行行（`doc_ids` 只含现行、旧行进 `superseded_doc_ids`） |
| b | `paper_ledger_mapping` 的断言数只数现行行（旧行不回流） |
| c | `papermapping.paper_citations` 的 `documents` 侧只取现行行的声明号 |
| d | `writemenu._documents_paper_row` 的 `paper_row` 是现行行（不是 `papers[0]`），`count` 仍是总行数 |
| e | 反真空：现行由时间决定，不由号大决定（把晚创建的号给旧行 ⇒ 现行为另一行） |

`document_versions_reading` 仍须把两行都点名（那是「同一篇两行」的专用读数，不改）。
"""
from __future__ import annotations

import pathlib

from agentflow import closing as CL
from agentflow import papermapping as PM
from agentflow import writemenu as WM
from agentflow.store import Store

TS1 = "2026-01-01T00:00:00+00:00"
TS2 = "2026-01-02T00:00:00+00:00"
TITLE = "同一篇论文"


def _doc(doc_id: str, created_at: str, cite: str) -> dict:
    return {
        "doc_id": doc_id, "kind": "paper", "title": TITLE, "status": "draft",
        "created_at": created_at, "updated_at": created_at,
        "claims": [{"claim_id": "claim-1", "text": "一条断言", "citations": [cite],
                    "evidence_kind": "heuristic", "section": "1"}],
    }


def _store(tmp_path: pathlib.Path, rows: list[dict]) -> Store:
    st = Store(tmp_path / "ws")
    st.init(force=True)
    with st.tx("documents", actor="test") as tx:
        for row in rows:
            tx.upsert("documents", row)
    return st


def _problems(st: Store, older: str, newer: str) -> list[str]:
    root = st.root
    problems: list[str] = []
    claims = CL.paper_claims_reading(st)
    seen_docs = {str(c.get("doc_id") or "") for c in (claims.get("claims") or [])}
    if seen_docs != {newer}:
        problems.append(f"paper_claims_reading 读了 {seen_docs!r}，应当只读现行 {newer!r}")
    if list(claims.get("doc_ids") or []) != [newer]:
        problems.append(f"paper_claims_reading.doc_ids={claims.get('doc_ids')!r}")
    if older not in list(claims.get("superseded_doc_ids") or []):
        problems.append(f"旧行没有进 superseded_doc_ids：{claims.get('superseded_doc_ids')!r}")
    mapping = CL.paper_ledger_mapping(st)
    if int(mapping.get("claims") or 0) != 1:
        problems.append(f"paper_ledger_mapping 把旧行也数进来了：claims={mapping.get('claims')!r}")
    cites = [c for c in PM.paper_citations(root)
             if str(c.get("source") or "").startswith("documents#")]
    if [c.get("code") for c in cites] != ["000002"]:
        problems.append(f"papermapping.paper_citations 的 documents 侧={cites!r}")
    row = WM._documents_paper_row(st)
    if (row.get("paper_row") or {}).get("doc_id") != newer:
        problems.append(f"writemenu 的 paper_row 不是现行行：{row!r}")
    if row.get("count") != 2:
        problems.append(f"writemenu.count 不是总行数：{row.get('count')!r}")
    versions = CL.document_versions_reading(st)
    groups = list(versions.get("groups") or [])
    if len(groups) != 1 or groups[0].get("doc_ids") != [older, newer]:
        problems.append(f"document_versions 读数没有点名两行：{groups!r}")
    elif (groups[0].get("current") or {}).get("doc_id") != newer:
        problems.append(f"document_versions.current 不是现行行：{groups[0].get('current')!r}")
    return problems


def test_two_paper_rows_only_the_current_one_is_read(tmp_path: pathlib.Path) -> None:
    """a-d：同一篇两行 ⇒ 断言 / 对应表 / 菜单三处只读现行那一行。"""
    st = _store(tmp_path, [
        _doc("000001", TS1, "lit:000001"),
        _doc("000002", TS2, "lit:000002"),
    ])
    # `paper_ledger_mapping` 要读 statements：这一份夹具里没有，但 claims 计数仍照数。
    problems = _problems(st, "000001", "000002")
    assert not problems, "\n  - ".join(["两行没按现行行读："] + problems)


def test_the_current_row_is_chosen_by_time_not_by_id(tmp_path: pathlib.Path) -> None:
    """e（反真空）：现行由 created_at 决定 —— 晚创建的号小，现行为 `000001`。"""
    st = _store(tmp_path, [
        _doc("000002", TS1, "lit:000001"),
        _doc("000001", TS2, "lit:000002"),
    ])
    problems = _problems(st, "000002", "000001")
    assert not problems, "\n  - ".join(["现行行判错了（按时间、不按号）："] + problems)
