# -*- coding: utf-8 -*-
"""这一签的载体（哪份手稿）由框架现算 —— "正文审出来的签"没有载体时的唯一出口。

## 为什么（2026-12-03 真机 `paper-rewrite-4`）

V 拿「正文」审（没带 `proof_manuscript`）时，台账行上没有 `manuscript`；B 的正文闸
（`secretary_evidence.proof_text_manuscript_sign_gate`）只认"有载体的签" ⇒ 那 9 条
已签正文永远收不进命题台账（B 报零收录、收工门 `v_sign_obligations` 恒开着、
`final` 被拒到 `final_refused`）。

"这一份正文是哪份手稿的"是能现算的：`## 证明` 那一节的正文 sha（`proofregistry.proof_sha`，
与 V 签同一把尺）在 `manuscripts/` 里对一遍。唯一命中就补，多份命中就用稿头命题号消歧，
仍然消不了就不猜 —— 三态：

- `found` + 完整相对路径；
- `ambiguous`（多份命中、消不了）+ 候选清单，「不给路径」；
- `none`（一份都不命中）/ `unreadable`（稿目录读不成）—— 后两档是两件事，不许折平。

本模块只读，不写盘；写侧（`v_ledger_write.record_verification`）拿到 `found` 才落载体，
并把 `manuscript_derived=true` 与推导原因写进那一行。
"""

from __future__ import annotations

import pathlib
import re
from typing import Any

from . import depsection as _DS
from . import proofregistry as _PR

#: 稿头里命题号那一行（手稿族自己的写法；读不到就当没有）。
_STMT_RE = re.compile(r"命题号\s*[：:]\s*(\d{6})")

#: 稿目录：`manuscripts/` 下按角色分的子目录（F / B / E …），只认 `.md`。
_MANUSCRIPT_GLOBS: tuple[str, ...] = ("manuscripts/*/*.md",)


def _proof_norm(text: Any) -> str:
    """`## 证明` 那一节的规范化正文（行尾空白去掉、整体去首尾空行）。

    为什么不用 sha 直接比：'整份稿' 与 '交来的那一节正文' 在首尾空白上天然不同
    （手稿里 `## 证明` 后面跟着空行与下一节标题的间距），sha 一比就全不命中。
    规范化只动「空白」，不动一个字 —— 逐字比对仍由 V 签那一把尺负责。
    """
    body, state = _DS.proof_body_text(text)
    if state != _DS.PROOF_PRESENT:
        return ""
    lines = [line.rstrip() for line in str(body or "").strip().splitlines()]
    return "\n".join(lines)


def _header_statement(path: pathlib.Path) -> str:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:2000]
    except OSError:
        return ""
    m = _STMT_RE.search(head)
    return m.group(1) if m else ""


def derive_manuscript_carrier(root: Any, *, statement_id: str = "",
                              proof_text: Any = "") -> dict[str, Any]:
    """`{"state","manuscript","why","candidates","checked"}`（三态，见模块 docstring）。"""
    out: dict[str, Any] = {"state": "none", "manuscript": "", "why": "",
                           "candidates": [], "checked": True}
    wanted = _proof_norm(proof_text)
    if not wanted:
        out["why"] = "这一份正文不是可比的 `## 证明` 正文（读不出正文）⇒ 不推导载体"
        return out
    base = pathlib.Path(str(root or "."))
    if not base.is_dir():
        return {**out, "state": "unreadable", "checked": False,
                "why": f"工作区根不在（{base}）⇒ 稿目录读不成"}
    hits: list[tuple[str, str]] = []
    seen_any_dir = False
    for pattern in _MANUSCRIPT_GLOBS:
        for path in base.glob(pattern):
            seen_any_dir = True
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if _proof_norm(text) != wanted:
                continue
            hits.append((str(path.relative_to(base)).replace("\\", "/"),
                         _header_statement(path)))
    if not hits:
        if not seen_any_dir and not (base / "manuscripts").is_dir():
            return {**out, "state": "unreadable", "checked": False,
                    "why": "`manuscripts/` 不在盘上 ⇒ 稿目录读不成（不是「没有稿」）"}
        out["why"] = "`manuscripts/` 里没有任何一份稿的 `## 证明` 与这一份正文逐字相同（规范化空白后）"
        return out
    if len(hits) == 1:
        rel, _stmt = hits[0]
        return {**out, "state": "found", "manuscript": rel,
                "why": "唯一命中：`## 证明` 正文与这一份逐字相同"}
    wanted = str(statement_id or "").strip()
    by_id = [rel for rel, stmt in hits if wanted and stmt == wanted]
    if len(by_id) == 1:
        return {**out, "state": "found", "manuscript": by_id[0],
                "why": "多份同 sha 的稿：按稿头命题号消歧（唯一命中）",
                "candidates": [rel for rel, _ in hits]}
    return {**out, "state": "ambiguous",
            "why": ("多份稿的 `## 证明` 与这一份逐字相同，且稿头命题号消不了歧："
                    + "、".join(rel for rel, _ in hits[:5])),
            "candidates": [rel for rel, _ in hits]}
