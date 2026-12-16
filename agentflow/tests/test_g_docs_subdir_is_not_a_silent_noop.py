# -*- coding: utf-8 -*-
"""判据：G 的正文落点不可配置 —— `docs_subdir` 死配置已删、docstring 不再承诺。

## 这一条钉什么

`AgentG` 曾经收下 `config={"docs_subdir": ...}` 并存进 `self.docs_subdir`，
`build_document` 的 docstring 也承诺它决定落点；但调用工具时从不传它，实际
永远落 `manuscripts/G/<doc_id>.md`（旧 `test_agent_g.py` 的夹具正用 `"documents"`
配置而断言 `manuscripts/G` 钉出了这个矛盾）。按「声明必须等于真身」：

- `AgentG` 不再有 `docs_subdir` 属性；
- `__init__` 与 `build_document` 的源码都不再提这个配置 / 承诺；
- 真身落点仍是 `manuscripts/G`（工具层 `default_subdir`）。

## 反真空

判据本体抽成 `_docs_subdir_problems`：喂一份"又把属性/承诺加回来"的源码，
它必须报问题（否则上面的空列表就是空断言）。
"""
from __future__ import annotations

import inspect
import pathlib

from agentflow.agent_g import AgentG
from agentflow.store import Store
from agentflow.tools import doc_tools as DT


def _docs_subdir_problems(*, init_source: str, build_source: str,
                          has_attr: bool) -> list[str]:
    """把「死配置/假承诺是否被删干净」做成可喂合成输入的纯函数（反真空可跑）。"""
    problems: list[str] = []
    if has_attr:
        problems.append("AgentG 还挂着 docs_subdir 属性（配置被收下却没人读）")
    if "docs_subdir" in init_source:
        problems.append("AgentG.__init__ 的源码还提到 docs_subdir")
    if "docs_subdir" in build_source:
        problems.append("build_document 的源码还在承诺 docs_subdir")
    return problems


def _new_store(tmp_path: pathlib.Path) -> Store:
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()
    return st


def test_g_declares_no_configurable_docs_subdir(tmp_path: pathlib.Path) -> None:
    """正控：配了 `docs_subdir` 也拿不到那个属性；声明面已不提它；真身落点仍钉着。"""
    st = _new_store(tmp_path)
    g = AgentG(st, config={"docs_subdir": "elsewhere"})
    assert not hasattr(g, "docs_subdir"), (
        "AgentG 仍收着 docs_subdir 属性：它从不被 build_document 消费 ⇒ 一个静默 no-op 配置")
    init_source = inspect.getsource(AgentG.__init__)
    build_source = inspect.getsource(AgentG.build_document)
    problems = _docs_subdir_problems(
        init_source=init_source, build_source=build_source,
        has_attr=hasattr(g, "docs_subdir"))
    assert problems == [], problems
    # 正控（落点真身）：缺省落点仍由工具层定在 manuscripts/G，docstring 也写它。
    assert "manuscripts/G" in build_source, build_source
    default = inspect.signature(DT.build_document).parameters["default_subdir"].default
    assert default == "manuscripts/G", default


def test_g_docs_subdir_checker_catches_a_regression() -> None:
    """反真空：把属性/承诺加回一份合成源码 ⇒ 同一个检查函数必须报出来。"""
    ok = _docs_subdir_problems(init_source="self.docs = None", build_source="manuscripts/G",
                               has_attr=False)
    assert ok == [], ok
    bad_attr = _docs_subdir_problems(init_source="x", build_source="manuscripts/G",
                                     has_attr=True)
    assert any("属性" in p for p in bad_attr), bad_attr
    bad_init = _docs_subdir_problems(
        init_source='self.docs_subdir = str(self.cfg.get("docs_subdir", "manuscripts/G"))',
        build_source="manuscripts/G", has_attr=False)
    assert any("__init__" in p for p in bad_init), bad_init
    bad_doc = _docs_subdir_problems(
        init_source="x", build_source="`out_path=None` 时用 <docs_subdir>/<doc_id>.md",
        has_attr=False)
    assert any("承诺" in p for p in bad_doc), bad_doc
