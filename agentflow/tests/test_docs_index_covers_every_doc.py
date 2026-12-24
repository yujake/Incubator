# -*- coding: utf-8 -*-
"""`docs/` 下每一份文档都要在 `docs/INDEX.md` 里有落点。

这是 `docs/` 全部改写为手写凝练文档之后保留的「文档覆盖」判据：新增一份
`docs/*.md` 而不登记，`docs/` 里就多出一份没人知道该不该读的文件，而没有任何
东西会响。旧版按「入册 / §6 不入册 / §3.1 取代表」三档读；新 INDEX 没有那两张
旧表（文档全部按当前源码手写，历史件也直接列入），所以判据收成一条：

- 盘上每一份 `docs/*.md`（INDEX 自己除外）的文件名都要在 INDEX 正文里出现；
- INDEX 正文里真点到的份数 ≥ `MIN_DOCS`（反真空：INDEX 被清空或盘上只剩几份都红）；
- 负控：喂一个盘上不存在的文档名必须报出来；真在 INDEX 里的必须不报。
"""
from __future__ import annotations

import pathlib

REPO = pathlib.Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
INDEX = DOCS / "INDEX.md"

#: 反真空下限：当前盘上除 INDEX 外 49 份文档；门槛跟着现盘走，不为凑数留过时文件，
#: 也不为压门槛归档现行文档。"每一份盘上文档都要在 INDEX 有落点"这条硬判据本身没动。
MIN_DOCS = 45


def _disk_docs() -> list[str]:
    """盘上的文档名（INDEX 自己不算"要被索引的文档"）。"""
    return sorted(p.name for p in DOCS.glob("*.md") if p.name != INDEX.name)


def _index_text() -> str:
    assert INDEX.is_file(), f"{INDEX} 不在盘上 ⇒ 索引覆盖判据失去对象（不是通过）"
    return INDEX.read_text(encoding="utf-8")


def unregistered_docs(names: list[str], text: str) -> list[str]:
    """`names` 里没在 INDEX 正文出现过的那些（纯函数，负控喂它）。"""
    return [name for name in names if name not in text]


def unregistered_problems(names: list[str], text: str) -> list[str]:
    """`unregistered_docs` 的人话版。"""
    return [f"{name} 不在 docs/INDEX.md 里（漏登记）" for name in unregistered_docs(names, text)]


def test_every_doc_is_registered() -> None:
    """盘上每一份 `docs/*.md` 都在 INDEX 里有落点。"""
    names = _disk_docs()
    assert len(names) >= MIN_DOCS, f"盘上只认出 {len(names)} 份文档 ⇒ 扫描可能失配"
    text = _index_text()
    problems = unregistered_problems(names, text)
    assert not problems, "漏登记的文档：\n" + "\n".join(problems)


def test_the_index_really_names_most_of_them() -> None:
    """反真空：INDEX 正文里真点到了 ≥ MIN_DOCS 份（不是空壳索引）。"""
    text = _index_text()
    named = {name for name in _disk_docs() if name in text}
    assert len(named) >= MIN_DOCS, (
        f"INDEX 正文里只点到 {len(named)} 份文档 ⇒ 索引可能被清空过")


def test_the_index_states_its_own_coverage_rule() -> None:
    """INDEX 自己写明「每份 docs/*.md 都要登记」这条维护规则（读者知道改了要同步）。"""
    text = _index_text()
    assert "新增、改名或删除" in text and "INDEX" in text, (
        "INDEX 里读不到「新增/改名/删除文档要同步索引」的维护规则")


# ====================================================================== 负控
def test_a_new_unregistered_doc_turns_this_red() -> None:
    """负控：喂一份"盘上多出来、INDEX 里没有"的文档 ⇒ 必须报出来。"""
    text = _index_text()
    assert unregistered_problems(["A-DOC-THAT-DOES-NOT-EXIST.md"], text) == [
        "A-DOC-THAT-DOES-NOT-EXIST.md 不在 docs/INDEX.md 里（漏登记）"]
    # 反向：真在 INDEX 里的一份必须不报（否则"报出来"证明不了任何事）。
    assert unregistered_problems(["CLI-CONTRACT.md"], text) == []
