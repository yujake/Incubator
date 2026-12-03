# -*- coding: utf-8 -*-
"""证明链报告里"依赖用了什么"的两格（`litrefs` 的唯一实现的薄转发）。

为什么单独一个模块：`proof_chain.py` 是软基线 800 行盯着的那一类文件
（`tests/test_repo_survey_does_not_get_worse.py` 的 `src_files_gt800_lines`，
业主口径「不许抬任何基线」）；这两格只是转发，搬出来就能把它拉回线内。
判据与实现都在 `litrefs.provenance_chain` / `litrefs.citation_chain`，这里不另立口径。
"""
from __future__ import annotations

from typing import Any, Iterable

from .. import litrefs as _LR


def provenance(store: Any, targets: Iterable[Any]) -> dict[str, Any]:
    """依赖闭包按类别摆出来（文献 / 数值证明 / 定义 / 命题，各带 `cited_by` / `via`）。"""
    return _LR.provenance_chain(store, targets)


def literature_citations(store: Any, targets: Iterable[Any]) -> dict[str, Any]:
    """依赖闭包里的在册文献（读不成返回 `checked=False`，不折成"没有文献"）。"""
    return _LR.citation_chain(store, targets)
