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

from pathlib import Path
from typing import Any, Mapping

from . import schema as S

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
