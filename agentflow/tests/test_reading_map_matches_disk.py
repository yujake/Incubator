# -*- coding: utf-8 -*-
"""MOVEENUM 的 h 判据：文档/读图与现盘一致。

## 为什么单独一份文件

h 读的是 `src/` 的行数与 `docs/` 的读数：并行路一改源码，它就会漂。把它放进
`-k "enum or numeric or manuscript or experiment or retire"` 的行为门，量到的会是
"别的路有没有在写"，不是本批行为。所以行为判据（a–g）在
`tests/test_moveenum_landing.py`，文档一致性（h / h2）在这里，收工后按现盘单独跑。

## 判据

| # | 判据 |
|---|---|
| h | `READING-MAP` 开头四格 == `recompute_map_headline.read_now()`（`--write` 跑过） |
| h2 | 当前态文档不教旧落点；`ROLE-GUIDE` 必须写着 canonical（反真空：不能删光了事） |
"""
from __future__ import annotations

import importlib.util
import pathlib
import re

PROJ = pathlib.Path(__file__).resolve().parents[1]


def test_h_reading_map_headline_matches_the_source_tree() -> None:
    """h：`READING-MAP` 开头四格与现盘一致（`recompute_map_headline.py --write` 跑过）。"""
    path = PROJ / "scripts" / "recompute_map_headline.py"
    spec = importlib.util.spec_from_file_location("recompute_map_headline", path)
    assert spec and spec.loader, f"读不到 {path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    now = mod.read_now()
    text = (PROJ / "docs" / "READING-MAP.md").read_text(encoding="utf-8")
    head = re.search(r"\*\*(\d+) 个 `\.py`、([\d,]+) 行\*\*", text)
    assert head, "READING-MAP 开头那句四格读不到"
    assert int(head.group(1)) == now["files"], (head.group(1), now["files"])
    assert int(head.group(2).replace(",", "")) == now["total"], (head.group(2), now["total"])
    big = re.search(r"(\d+)\s*个文件超过\s*800\s*行", text)
    assert big and int(big.group(1)) == now["big"], (big.group(1) if big else None, now["big"])
    loop = re.search(r"`agent_loop\.py`，([\d,]+) 行", text)
    assert loop and int(loop.group(1).replace(",", "")) == now["loop"]


def test_h2_current_docs_do_not_teach_the_old_e_num_landing() -> None:
    """h2：当前态文档不教旧落点（`PROMPT-HISTORY` 是历史账，不在此列）。"""
    current = ("WORKSPACE-LAYOUT.md", "ROLE-GUIDE.md", "CHAIN-D-E-F.md",
               "ROLE-B.md", "ROLE-D.md", "ROLE-E.md", "SYSTEM-INTRO.md")
    hits: list[str] = []
    for name in current:
        text = (PROJ / "docs" / name).read_text(encoding="utf-8")
        for token in ("work/E/e-num-", "reports/e-num"):
            if token in text:
                hits.append(f"{name}: {token}")
    assert hits == [], "当前态文档仍在教旧落点：\n" + "\n".join(hits)
    # 反真空：当前态文档必须真的写着 canonical（不是删光了事）。
    guide = (PROJ / "docs" / "ROLE-GUIDE.md").read_text(encoding="utf-8")
    assert "manuscripts/E/e-num-" in guide, "ROLE-GUIDE 没写 canonical 落点"
