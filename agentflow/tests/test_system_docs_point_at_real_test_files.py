# -*- coding: utf-8 -*-
"""生成文档点名的每个 `tests/test_*.py` 都必须真在盘上 —— DOCGUARD（2026-11-21）。

## 缺口

`docs/ROLE-GUIDE.md` 与 `docs/SYSTEM-COMPONENTS.md` 是 `tools/write_system_docs.py`
的生成物。组件表第 6 格「守着它的判据」是一列手写的 `tests/test_*.py` 文件名 ——
它是整张表里唯一没有代码真身、此前也没有判据守着的一格。2026-11-21 DOCFIX2 在
`SYSTEM-COMPONENTS.md` 里修掉 5 个从未在盘上存在过的文件名（`tests/test_store.py` /
`tests/test_schema_vocabulary.py` / `tests/test_four_dynamic_checks_are_wired.py` /
`tests/test_llmseam.py` / `tests/test_webui_reads_nothing_else.py`；`test_store.py`
出现在两行，故按处数是 6）。这些死链能长期绿着，是因为两条既有判据都不看这一格：

- `tests/test_system_docs_are_generated.py`：钉「盘上 == 现算」（生成器写什么它就绿
  什么）、组件表的模块列在盘上、实现细节里的 `模块.符号` 可导入、穷举结局子集、
  INDEX 登记 —— 没有一条读第 6 格；
- `tests/test_doc_code_consistency.py`：钉动作数 / 子命令数 / 收工门格数 / 登记漂移 /
  四份被读文档仍在 —— 同样不扫生成文档里的 `tests/*.py` 名字；
- `tests/test_release_all.py::doc_test_reference_problems` 那把尺子本身是对的，但它只被
  `_DOC_TEST_REF_DOCS`（`DEVELOPMENT.md` / `README.md` / `docs/SYSTEM-INTRO.md`；
  2026-11-22 ARCHIVE2 按现盘重钉，退役的两份见 `docs/INDEX.md` §3.2）喂，不含这两份生成文档。

## 两道防线

- 生成侧：`tools/write_system_docs.py::assert_test_references_exist()` 在渲染两份文档时
  逐个核 `is_file()`；不存在就抛 `DocReferenceError`，`main()` 中止且两份都不写
  （不留半新半旧）。`tests/` 目录不存在时整条自检跳过 —— tests 不随仓库交付，干净
  clone 里文档照样能生成，这条自检只依赖「文件存在性」，不读 tests 的内容。
- 判据侧：本文件用独立于生成器的正则再扫一遍，生成侧那把尺子被改坏时它不许跟着绿。

## 反真空

把假文件名塞进生成器第 6 格 ⇒ `render_components()` 必须抛错；塞进产物文本 ⇒
本文件自己的扫描器必须点红。两条都不是「这次没红」，是「尺子有牙」。
"""
from __future__ import annotations

import importlib.util
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
GEN = REPO / "tools" / "write_system_docs.py"
DOCS = (REPO / "docs" / "ROLE-GUIDE.md", REPO / "docs" / "SYSTEM-COMPONENTS.md")

#: 判据文件形态。刻意与生成器里的同名正则各写一份：两边同时被改坏才可能一起绿。
TEST_REF = re.compile(r"tests/test_[A-Za-z0-9_]+\.py")

#: 反真空用的假文件名（明确不会在盘上）。
FAKE = "tests/test_docguard_this_file_does_not_exist.py"

#: 反真空下限：两份文档合计点名的判据文件数（DOCFIX2 后的基线是 1 + 46 = 47）。
MIN_REFS = 20


def _gen():
    """加载生成器模块（与 `test_system_docs_are_generated` 同形，各算一份互不依赖）。"""
    spec = importlib.util.spec_from_file_location("write_system_docs_docguard", GEN)
    assert spec and spec.loader, f"生成器不在盘上：{GEN}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def missing_test_refs(text: str) -> list[str]:
    """`text` 里点名的每个 `tests/test_*.py` 中不在盘上的那些（本判据自己的尺子）。"""
    return sorted(ref for ref in set(TEST_REF.findall(text)) if not (REPO / ref).is_file())


def test_every_test_file_named_in_the_generated_docs_exists() -> None:
    """正控：两份产物里出现的每个 `tests/test_*.py` 都真在盘上，且扫描面没有失配。"""
    total = 0
    for path in DOCS:
        assert path.is_file(), f"{path.name} 不见了（它由 tools/write_system_docs.py 生成）"
        text = path.read_text(encoding="utf-8")
        refs = sorted(set(TEST_REF.findall(text)))
        assert refs, f"docs/{path.name} 里一个 `tests/test_*.py` 都没点名 ⇒ 这条判据失去对象"
        missing = missing_test_refs(text)
        assert not missing, (
            f"docs/{path.name} 点名的判据文件不在盘上：{missing}"
            " ⇒ 把 tools/write_system_docs.py 里那一格改成现盘真实存在的 tests/*.py 再重生成")
        total += len(refs)
    assert total >= MIN_REFS, (
        f"两份文档合计只点名 {total} 个判据文件（基线 47）⇒ 扫描可能失配，"
        "不许把『扫不到』读成『没问题』")


def test_the_fresh_generation_also_names_only_files_on_disk() -> None:
    """正控（现算面）：重渲染一遍，产物里点名的判据文件也全部在盘上。

    这一条与上一条分开：上一条读的是盘上产物（生成器被改坏而产物没重生成时它看不见），
    这一条读的是生成器现算（产物被手改时它看不见）。两条都绿才算两边都干净。
    """
    mod = _gen()
    for name, rendered in (("ROLE-GUIDE.md", mod.render_role_guide()),
                           ("SYSTEM-COMPONENTS.md", mod.render_components())):
        refs = sorted(set(TEST_REF.findall(rendered)))
        assert refs, f"现算的 {name} 里一个 `tests/test_*.py` 都没点名 ⇒ 这条判据失去对象"
        missing = missing_test_refs(rendered)
        assert not missing, f"现算的 {name} 点名的判据文件不在盘上：{missing}"


def test_the_generator_refuses_to_write_a_dead_link(monkeypatch) -> None:
    """反真空（生成侧）：把假文件名塞进第 6 格 ⇒ 渲染必须抛 `DocReferenceError`。

    只断言「这次没红」证明不了任何事；这里证明的是生成器写文档时就拒，
    而不是安静地把死链写出去（DOCFIX2 之前的形态）。
    """
    mod = _gen()
    assert FAKE not in mod.render_components(), "假名字不该出现在基线渲染里"
    dirty = tuple(tuple(row[:5]) + (f"{row[5]}、{FAKE}",) for row in mod.COMPONENTS)
    monkeypatch.setattr(mod, "COMPONENTS", dirty)
    with pytest.raises(mod.DocReferenceError) as caught:
        mod.render_components()
    assert FAKE in str(caught.value), f"报错信息里没有点名假文件：{caught.value}"


def test_a_dead_link_put_into_a_product_turns_this_red() -> None:
    """反真空（判据侧）：把产物里一个真文件名换成假名 ⇒ 本文件的扫描器必须点红。"""
    text = (REPO / "docs" / "SYSTEM-COMPONENTS.md").read_text(encoding="utf-8")
    assert missing_test_refs(text) == [], "基线就有死链 ⇒ 反真空没有意义"
    live = sorted(set(TEST_REF.findall(text)))
    assert live, "产物里一个真文件名都没有 ⇒ 反真空没有对象"
    polluted = text.replace(live[0], FAKE)
    assert missing_test_refs(polluted) == [FAKE], (
        "把真文件名换成假名之后扫描器没点红 ⇒ 正控的绿不来自这条判据")


def test_the_self_check_skips_a_checkout_without_tests(tmp_path) -> None:
    """干净 clone：`tests/` 不在盘上时自检跳过，出现 tests/ 之后同一条检查立刻有牙。

    tests 不随仓库交付（业主裁定），所以文档的生成不许因为「本机判据不在」而失效；
    但「不在」与「在盘上却没有」必须是两种读数，不许折平。
    """
    mod = _gen()
    assert mod.test_reference_problems(FAKE, root=tmp_path) == [], (
        "tests/ 不在时应当跳过检查（干净 clone 里文档照样能生成）")
    (tmp_path / "tests").mkdir()
    assert mod.test_reference_problems(FAKE, root=tmp_path) == [FAKE], (
        "tests/ 在盘上而点名的文件不在 ⇒ 必须报出来")
    (tmp_path / FAKE).write_text("", encoding="utf-8", newline="")
    assert mod.test_reference_problems(FAKE, root=tmp_path) == [], (
        "点名的文件真的在盘上之后必须不报（否则正控的绿证明不了任何事）")
