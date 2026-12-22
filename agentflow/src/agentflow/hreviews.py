"""H 的论文审校：被审正文的版本身份与现行裁决读数。

H 审的是 `out/package/main.tex`（退 `main.pdf` 的文本层），而 `documents` 行的
`content_sha256` 只覆盖 `kind/title/sections/claims/open_problems` —— 不含论文正文的字节。
所以「H 审过哪一版」必须另有一把尺：论文正文本体的 sha256。本模块是这把尺的唯一读口
（写侧由 `review_tools._set_doc_status` / `agent_loop` 的回写把 sha 落到
`documents.reviewed_paper_sha256`）。

三态：

- `unreviewed`：这一行还没有 H 裁决（`review_verdict=""`）。
- `current`：有 H 裁决，而且钉住的正文 sha 与盘上现行论文正文一致；老行没有
  `reviewed_paper_sha256` 时按旧口径读，但显式标 `unpinned=True`（不假装钉过）。
- `stale`：裁决钉的是另一版正文（G 改过正文却没重送 H），或正文此刻读不出来。
- `unknown`：裁决读不懂（历史值「看不出来」/ 词表外的值）。

三态不许折平：`unknown` 与 `unreviewed` 都不是通过。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import schema as S

#: H 的逐轮审校台账（文件正本，与 V 的 `verifications/<号>.jsonl` 同形）。
#: 每审一轮落一行：`doc_id` / `round` / `verdict` / 被审论文正文的 sha 与路径 / 来源。
#: 放在 `out/report/` 下、只写 jsonl —— `review_files` 数的 `*.md` 不会把它算进报告数。
H_LEDGER_REL = "out/report/h-review-ledger.jsonl"


def ledger_path(root: Any) -> Path:
    return Path(str(root)) / H_LEDGER_REL


def record_round(root: Any, *, doc_id: str, round_no: int, verdict: str,
                 paper_sha256: str, paper_path: str = "", source: str = "",
                 at: str = "", actor: str = "agent-H",
                 findings: Sequence[str] | None = None) -> dict[str, Any]:
    """追加一轮 H 审校台账（落盘一行；不碰任何数据表）。

    为什么要逐轮：`documents.review_verdict` 只有一个最新值，clean 轮留不下行，
    「第几轮、以哪一轮为准、那一版论文的 sha 是什么」就答不出来。这一行就是 H 的
    `verifications/<号>.jsonl` 同型台账。
    """
    row = {
        "schema": "h-review-round/1",
        "doc_id": str(doc_id or ""),
        "round": int(round_no or 0),
        "verdict": str(verdict or ""),
        "paper_sha256": str(paper_sha256 or "").strip().lower(),
        "paper_path": str(paper_path or ""),
        "source": str(source or ""),
        "actor": str(actor or "agent-H"),
        "at": str(at or time.strftime("%Y-%m-%dT%H:%M:%S%z")),
        "findings": [str(x) for x in (findings or []) if str(x)],
    }
    p = ledger_path(root)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    except OSError as exc:
        return {"checked": False, "path": H_LEDGER_REL, "row": row,
                "reason": f"H 审校台账没写进去（{type(exc).__name__}: {exc}）"}
    return {"checked": True, "path": H_LEDGER_REL, "row": row, "reason": ""}


#: H 判词自动送达的板项键前缀（与 h-resubmit 义务分开：这一条是通知，不是义务）。
H_REVIEW_NOTICE_PREFIX = "h-review@"


def _child_depth(conductor: Any, parent_task_id: Any, *, fallback: Any = 1) -> int:
    """通知类板项的深度 = 父任务 depth + 1（2026-12-22 O10 task_depth 根因）。"""
    pid = str(parent_task_id or "").strip()
    base = max(1, int(fallback or 1))
    if not pid or conductor is None:
        return base
    try:
        rows = conductor._tasks()
    except Exception:  # noqa: BLE001
        return base
    for row in rows or ():
        if str((row or {}).get("task_id") or "") == pid:
            try:
                return max(1, int((row or {}).get("depth") or 1)) + 1
            except (TypeError, ValueError):
                return base
    return base


def deliver_verdict(store: Any, *, doc_id: str, verdict: str, paper_sha256: str,
                    paper_path: str = "", round_no: int = 0,
                    report_path: str = "", findings: Sequence[str] | None = None,
                    actor: str = "agent-H") -> dict[str, Any]:
    """把 H 这一轮的判词作为 notice 交给被审论文的产出实例 G（同型于 V 的 V 稿送达）。

    收件人优先取召唤这一趟 H 的父（正常就是 G）；读不到父时按这份 `documents` 行的
    产出实例地址交付。幂等键带轮次：同一轮只投一次，下一轮（重审）照投。
    """
    out: dict[str, Any] = {"checked": False, "state": "not_delivered", "item_id": "",
                           "key": "", "role": "", "parent_task_id": "", "reason": "",
                           "existing": False, "detail_path": ""}
    verdict = str(verdict or "")
    if verdict not in ("成立", "有毛病"):
        out["reason"] = "这一轮没有写出两态裁决 ⇒ 不投判词"
        return out
    doc_id = str(doc_id or "")
    if not doc_id:
        out["reason"] = "没有 doc_id ⇒ 不投判词"
        return out
    try:
        from .tools.conductor_tools import cached_conductor
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"主控读不出来（{type(exc).__name__}: {exc}）"
        return out
    conductor = cached_conductor(store)
    if conductor is None:
        out["checked"] = False
        out["reason"] = "这一趟没有已装配的主控 ⇒ 板项开不了（不是「已送到」）"
        return out
    from . import conductor as _CND

    parent_id, parent_role = _CND.current_parent()
    row = {}
    try:
        row = next((dict(r) for r in store.rows("documents")
                    if str(r.get("doc_id") or "") == doc_id), {})
    except Exception:  # noqa: BLE001 —— 读不到归属仍可按父地址投
        row = {}
    inst = str(row.get("owner_instance_code") or row.get("owner_instance") or "")
    owner_task = str(row.get("owner_task") or "")
    parent_id = str(parent_id or "")
    role = str(parent_role or ("G" if (parent_id or owner_task or inst) else ""))
    if not parent_id and role == "G":
        parent_id = owner_task
    out.update(role=role, parent_task_id=parent_id)
    key = (f"{H_REVIEW_NOTICE_PREFIX}{doc_id}@{str(paper_sha256 or '')[:64]}"
           f"@r{int(round_no or 0)}@{verdict}")
    out["key"] = key
    try:
        board = [dict(r) for r in conductor._board_rows()]
    except Exception:  # noqa: BLE001 —— 读不成不去重，宁可多一条也不静默丢
        board = []
    have = next((r for r in board if str(r.get("input_key") or "") == key), None)
    if have is not None:
        out.update(checked=True, state="dispatched", existing=True,
                   item_id=str(have.get("task_id") or ""),
                   reason=f"这一轮判词已在板上（{have.get('task_id') or '没读到编号'}）")
        return out
    detail = (
        f"H 的审校判词：`doc:{doc_id}` → **{verdict}**（第 {int(round_no or 0)} 轮）\n"
        f"- 被审论文正文：`{paper_path or 'out/package/main.tex'}`"
        f"（sha256={str(paper_sha256 or '')[:16]}…）\n"
        f"- findings：{'、'.join(str(x) for x in (findings or []) if str(x)) or '（这一轮没有条目号）'}\n"
        + (f"- 审校报告：`{report_path}`\n" if report_path else "")
        + ("- 下一步：G 按 findings 改 `out/package/main.tex`，改完自己派 `H.review` / "
           "`H.verify_fixes` 复审现行版；未复审不许交 final。\n"
           if verdict == "有毛病" else
           "- 下一步：H 已审过这一版；G 可以按收工门读数发 final"
           "（有 open findings 时由收工门另拦）。\n")
    )
    try:
        item_id = conductor.open_item(
            kind="notice", role=role or "G", expects="ack", action="notice",
            summary=f"H 的审校判词（{verdict}）：doc:{doc_id} 第 {int(round_no or 0)} 轮",
            called_by=str(actor or "agent-H"), parent_task_id=(parent_id or None),
            depth=_child_depth(conductor, parent_id, fallback=1),
            input_key=key, recipient_instance=inst)
        _got, _problem = conductor.set_item_detail(item_id, detail)
    except Exception as exc:  # noqa: BLE001
        out.update(checked=False, state="error",
                   reason=f"板项没开成（{type(exc).__name__}: {exc}）")
        return out
    out.update(checked=True, state="dispatched", item_id=str(item_id),
               detail_path=detail, reason=f"已投给 doc:{doc_id} 的产出实例 / 父代理")
    return out


def read_rounds(root: Any) -> dict[str, Any]:
    """读 H 的逐轮台账（三态：读不成 `checked=False`，不是「没有轮次」）。"""
    p = ledger_path(root)
    out: dict[str, Any] = {"checked": True, "rows": [], "bad_lines": [], "path": H_LEDGER_REL}
    if not p.is_file():
        return out
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        out.update(checked=False, reason=f"台账读不出来（{type(exc).__name__}: {exc}）")
        return out
    for i, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            got = json.loads(line)
        except (ValueError, TypeError):
            out["bad_lines"].append({"line": i, "why": "不是 JSON"})
            continue
        if isinstance(got, dict):
            out["rows"].append(got)
        else:
            out["bad_lines"].append({"line": i, "why": "不是对象"})
    return out


def current_paper(root: Any) -> dict[str, Any]:
    """盘上现行论文正文的读数（tex 优先、pdf 退路；与 H 读的是同一份文件）。

    返回 `{checked, source, path, sha256, reason}`。`sha256` 是文件字节摘要，口径与
    `papercompile.paper_digest` / `review_tools.read_paper_body` 一致（不做规范化）。
    """
    out: dict[str, Any] = {
        "checked": False, "source": "", "path": "out/package/main.tex",
        "sha256": "", "reason": "",
    }
    if not str(root or "").strip():
        out["reason"] = "没有工作区根 ⇒ 读不到现行论文正文"
        return out
    try:
        from . import papercompile as PC
    except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」，不是「没有这一版」
        out["reason"] = f"论文包路径模块读不出来（{type(exc).__name__}: {exc}）"
        return out
    try:
        package = PC.package_dir(Path(str(root)))
        rel_dir = "/".join(PC.PACKAGE_REL)
        tex = package / PC.TEX_NAME
        pdf = package / PC.PDF_NAME
    except Exception as exc:  # noqa: BLE001
        out["reason"] = f"论文包路径读不出来（{type(exc).__name__}: {exc}）"
        return out
    if tex.is_file():
        out["path"] = f"{rel_dir}/{PC.TEX_NAME}"
        try:
            raw = tex.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            out["reason"] = (f"论文正文 {out['path']} 读不出来（{type(exc).__name__}: {exc}）"
                             " ⇒ 判不了判词钉的是不是现行版")
            return out
        if not text.strip():
            out["reason"] = f"论文正文 {out['path']} 是空的 ⇒ 没有可审的正文"
            return out
        try:
            sha = PC.file_digest(tex)
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"论文正文 sha256 算不出来（{type(exc).__name__}: {exc}）"
            return out
        out.update(checked=True, source="tex", sha256=sha)
        return out
    if pdf.is_file():
        out["path"] = f"{rel_dir}/{PC.PDF_NAME}"
        try:
            sha = PC.file_digest(pdf)
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"论文 PDF sha256 算不出来（{type(exc).__name__}: {exc}）"
            return out
        out.update(checked=True, source="pdf", sha256=sha)
        return out
    out["reason"] = (f"{rel_dir}/{PC.TEX_NAME} 与 {rel_dir}/{PC.PDF_NAME} 都不在盘上 ⇒ "
                     "没有现行论文正文可对")
    return out


def review_standing(store: Any, row: Mapping[str, Any], *, root: Any = "") -> dict[str, Any]:
    """一行稿件的 H 审校对「现行论文正文」站不站得住。

    返回 `{state, checked, raw, verdict, reviewed_paper_sha256, current_paper_sha256,
    current_paper_path, unpinned, reason}`；`state` ∈ `unreviewed` / `current` /
    `stale` / `unknown`。
    """
    out: dict[str, Any] = {
        "state": "unreviewed", "checked": False, "raw": "", "verdict": "",
        "reviewed_paper_sha256": "", "current_paper_sha256": "",
        "current_paper_path": "", "unpinned": False, "reason": "",
    }
    axis = S.read_review_verdict(row)
    out["raw"] = str(axis.get("raw") or "")
    out["verdict"] = str(axis.get("verdict") or "")
    out["checked"] = bool(axis.get("checked"))
    if axis.get("legacy") or (out["raw"] and not axis.get("checked")):
        out.update(state="unknown", reason=str(axis.get("reason") or "裁决读不懂"))
        return out
    base = str(root or getattr(store, "root", "") or "")
    paper = current_paper(base) if base else {"checked": False, "path": "", "sha256": "",
                                              "reason": "没有工作区根"}
    out["current_paper_sha256"] = str(paper.get("sha256") or "")
    out["current_paper_path"] = str(paper.get("path") or "")
    if not out["checked"]:
        out["state"] = "unreviewed"
        out["reason"] = str(axis.get("reason") or "这一行还没有 H 的审校裁决")
        return out
    reviewed = str(row.get("reviewed_paper_sha256") or "").strip().lower()
    out["reviewed_paper_sha256"] = reviewed
    if not reviewed:
        # 老行：有裁决、没有论文正文 sha。按旧口径读成现行，但要能看出「没钉过」。
        out["unpinned"] = True
        out["state"] = "current"
        out["reason"] = ("这一行有 H 裁决，但没有 `reviewed_paper_sha256`（老行 / 未钉正文 sha）"
                         " ⇒ 按旧口径读成现行版，无法核对正文是否改过")
        return out
    if not paper.get("checked"):
        out["state"] = "stale"
        out["reason"] = (f"判词钉在论文正文 sha={reviewed[:12]}…，而现行正文读不出来"
                         f"（{paper.get('reason') or '没读到'}）⇒ 判不了这一版")
        return out
    current = str(paper.get("sha256") or "").strip().lower()
    if reviewed != current:
        out["state"] = "stale"
        out["reason"] = (f"判词钉的是另一版论文正文（sha={reviewed[:12]}…），"
                         f"盘上现行版是 {current[:12]}… ⇒ 改过正文而没重送 H 复审")
        return out
    out["state"] = "current"
    out["reason"] = "判词钉住的就是盘上现行论文正文"
    return out
