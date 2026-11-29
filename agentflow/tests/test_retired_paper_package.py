# -*- coding: utf-8 -*-
"""RETIRED-PAPER-NOTE 路的判据（`draft/197` §十四 ② 的同族）。

## 缺口（改前实证）

`agent_loop.closing_gate_requirement` 对验收表留了 `retired_acceptance_checks` 读数：
旧目录 `out/paper/ACCEPTANCE-TARGETS.json` 在盘上时，读数点名"旧目录有验收表"并明说
"旧布局不再支持"。但论文包那一格没有同形读数 —— 旧 `out/paper/main.tex` 在盘上时
只给 `paper_package=False`，读的人分不清：

- "这一趟没写论文"（新落点 `out/package/` 里没有），与
- "论文写在退役目录 `out/paper/` 里"（门看不见它）。

## 判据（先红后绿 + 反真空）

- a：只有 `out/paper/main.tex` ⇒ `retired_paper_package=True` 且读数点名
  `out/paper/main.tex`；`paper_package=False`、`required` 不变（改前：无该键）。
- b：只有 `out/package/main.tex` ⇒ `retired_paper_package` 为空、`paper_package=True`
  （旧目录读数不许反过来污染新落点）。
- c（反真空）：把产生新读数的唯一探针改成"没命中" ⇒ a 的断言必红。
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from agentflow import agent_loop as AL
from agentflow import papercompile as PC
from agentflow.store import Store


def _ws(root: Path) -> Path:
    (root / "data").mkdir(parents=True, exist_ok=True)
    Store(root).init()
    return root


def _loop(ws: Path) -> SimpleNamespace:
    return SimpleNamespace(store=Store(ws))


def _assert_a(got: dict) -> None:
    """a 的核心断言（单独成函数：反真空要证明"读数没了 ⇒ 这几条红"）。"""
    assert got["paper_package"] is False, got
    assert got["retired_paper_package"] is True, got
    assert got["retired_paper_package_files"] == ["out/paper/main.tex"], got
    assert got["retired_paper_package_count"] == 1, got
    assert "out/paper/main.tex" in got["retired_note"], got
    assert "旧布局不再支持" in got["retired_note"], got
    assert got["required"] is False, got


# ------------------------------------------------------------------ a 退役目录


def test_a_a_package_only_in_the_retired_dir_is_named_not_silently_ignored(
        tmp_path: Path) -> None:
    """a：只有 `out/paper/main.tex` ⇒ 不算有论文包，但读数必须点名它。

    改前这一条必红（`KeyError: 'retired_paper_package'`）：旧目录里的包只落成
    `paper_package=False`，与"没写论文"同形。
    """
    ws = _ws(tmp_path / "ws")
    (ws / "out" / "paper").mkdir(parents=True)
    (ws / "out" / "paper" / PC.TEX_NAME).write_text("\\section{旧}\n", encoding="utf-8")

    got = AL.closing_gate_requirement(_loop(ws))
    _assert_a(got)
    # `required` 不因旧目录变真（旧布局不再支持）：显式再钉一次，防止将来被顺手放宽。
    assert got["acceptance_checks"] is False, got
    assert got["retired_acceptance_checks"] is False, got

    # 两个旧文件都在 ⇒ 读数把文件名与个数都点出来（同形读数的"个数"那一半）。
    (ws / "out" / "paper" / PC.PDF_NAME).write_bytes(b"%PDF-1.4\n")
    got2 = AL.closing_gate_requirement(_loop(ws))
    assert got2["retired_paper_package"] is True, got2
    assert got2["retired_paper_package_files"] == [
        "out/paper/main.tex", "out/paper/main.pdf"], got2
    assert got2["retired_paper_package_count"] == 2, got2
    assert "共 2 个文件" in got2["retired_note"], got2["retired_note"]


# ------------------------------------------------------------------ b 新落点


def test_b_a_package_at_the_new_landing_leaves_the_retired_reading_empty(
        tmp_path: Path) -> None:
    """b：只有 `out/package/main.tex` ⇒ 有论文包，且退役读数为空。"""
    ws = _ws(tmp_path / "ws")
    pkg = PC.package_dir(ws)
    pkg.mkdir(parents=True)
    (pkg / PC.TEX_NAME).write_text("\\section{新}\n", encoding="utf-8")

    got = AL.closing_gate_requirement(_loop(ws))
    assert got["paper_package"] is True, got
    assert got["required"] is True, got
    assert got["retired_paper_package"] is False, got
    assert got["retired_paper_package_files"] == [], got
    assert got["retired_paper_package_count"] == 0, got
    assert got["retired_note"] == "", got


# ------------------------------------------------------------------ c 反真空


def test_c_without_the_new_reading_a_would_be_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把产生新读数的唯一探针改成"没命中" ⇒ a 必红。

    探针是 `agent_loop._retired_paper_package_files`：`retired_paper_package`、
    `retired_paper_package_files` / `_count` 与 `retired_note` 都从它派生。
    如果它被删掉而读数照样出现（例如实现里另写了一份文件名），这条会绿 ——
    反真空当场失败。
    """
    ws = _ws(tmp_path / "ws")
    (ws / "out" / "paper").mkdir(parents=True)
    (ws / "out" / "paper" / PC.TEX_NAME).write_text("\\section{旧}\n", encoding="utf-8")

    monkeypatch.setattr(AL, "_retired_paper_package_files", lambda _base: [])
    got = AL.closing_gate_requirement(_loop(ws))
    assert got["retired_paper_package"] is False, got
    assert got["retired_paper_package_files"] == [], got
    assert got["retired_note"] == "", got
    with pytest.raises(AssertionError):
        _assert_a(got)
