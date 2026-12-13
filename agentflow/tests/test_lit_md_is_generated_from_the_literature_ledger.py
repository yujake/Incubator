# -*- coding: utf-8 -*-
"""判据（R2，2026-12-02）：`LIT.md` 有真生产者 —— 从 `literature` 台账逐行现算。

## 缺口（audit-readings R2）

改前全仓没有生产者：`specs/m.py` 只教 M“你自己写”，真机旧包 7 份
`out/paper/LIT.md` 逐行是 `sha256=` / `status=None`（94/94 行全空）。一份没人生成
却被要求交付的文件，最后一定由模型手抄，抄错没有任何判据会红。

## 判据

（a）`litmd.write_lit_md` 从台账渲染：题名/年份/作者/DOI/path/`download.{sha256,status,bytes}`
      都只在台账有值时印；缺哈希的行印"没有落盘哈希"，绝不印空串 `sha256=`。
（b）反陈旧：台账改一个 sha ⇒ `lit_md_reading.state == "drifted"`；再落盘 ⇒ `present`。
（c）三态：`literature` 读不出来 ⇒ `checked=False`、一个字节不写（不是"没有文献"）。
（d）教法：M 的渲染面必须说"框架在 `doc.write_mapping` 落论文包时从 `literature`
      逐行现算、不要手写"；把"没有生产者、由你自己写"塞回去 ⇒ 红。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from agentflow import agent_prompts as AP
from agentflow import litmd as L
from agentflow.store import Store
from agentflow.tools import build_registry

_TASK = "把这一趟的研究收成一份可交付的论文包"
_ROOT = "D:/x"
_REG = build_registry().registry


def _ws(tmp_path: Path) -> Store:
    st = Store(tmp_path)
    st.init()
    (tmp_path / "out" / "package").mkdir(parents=True, exist_ok=True)
    with st.tx("literature", actor="fixture") as tx:
        tx.upsert("literature", {
            "lit_id": "000000", "title": "A Real Paper", "type": "J",
            "summary": "夹具", "path": "000000/a.pdf", "processed": True,
            "year": 2001, "authors": ["Ada"], "doi": "10.1/x",
            "download": {"sha256": "a" * 64, "status": "ok", "bytes": 1234},
            "pages": "1-10"})
        tx.upsert("literature", {
            "lit_id": "000001", "title": "No Download", "type": "J",
            "summary": "夹具", "path": None, "processed": False,
            "download": {}, "pages": ""})
    return st


def _lit_text(tmp_path: Path) -> str:
    return (tmp_path / L.LIT_MD_REL).read_text(encoding="utf-8")


def test_a_the_lit_file_is_rendered_from_the_literature_ledger(tmp_path: Path) -> None:
    """（a）真生成：从台账逐行渲染，字段只取 `download.*`，缺的不印空串。"""
    st = _ws(tmp_path)
    got = L.write_lit_md(st, tmp_path)
    assert got["checked"] is True and got["written"] is True, got
    text = _lit_text(tmp_path)
    assert "# 文献清单（框架从 `literature` 台账逐行现算）" in text, text
    assert "`lit:000000`" in text and "A Real Paper" in text, text
    assert "`" + "a" * 64 + "`" in text, "台账里的 download.sha256 没被渲染"
    assert "status `ok`" in text and "bytes 1234" in text, text
    assert "DOI `10.1/x`" in text, text
    # 缺下载的那一行：印"没有落盘哈希"，绝不印空串/None（真机旧包的病）
    assert "没有落盘哈希" in text, text
    assert "sha256=`" not in text and "provider=" not in text, text
    assert "status=None" not in text and "status ``" not in text, text
    # 标题只承诺它真装的东西：这一份 2 行里 1 行有哈希、1 行有 DOI
    assert "落盘哈希 1 行" in text and "有 DOI 1 行" in text, text
    assert L.lit_md_reading(st, tmp_path)["state"] == "present"


def test_b_the_file_follows_the_ledger_and_is_not_stale(tmp_path: Path) -> None:
    """（b）反陈旧：台账改 sha ⇒ drifted；再落盘 ⇒ present。"""
    st = _ws(tmp_path)
    assert L.write_lit_md(st, tmp_path)["written"] is True
    assert L.lit_md_reading(st, tmp_path)["state"] == "present"
    with st.tx("literature", actor="fixture") as tx:
        row = dict(next(r for r in st.rows("literature")
                        if str(r.get("lit_id")) == "000000"))
        row["download"] = {**dict(row.get("download") or {}), "sha256": "b" * 64}
        tx.upsert("literature", row)
    read = L.lit_md_reading(st, tmp_path)
    assert read["state"] == "drifted", read
    assert "a" * 64 in _lit_text(tmp_path)
    again = L.write_lit_md(st, tmp_path)
    assert again["changed"] is True, again
    assert "b" * 64 in _lit_text(tmp_path)
    assert L.lit_md_reading(st, tmp_path)["state"] == "present"


def test_c_an_unreadable_ledger_writes_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """（c）三态：`literature` 读不出来 ⇒ checked=False，盘上一个字节都不写。"""
    st = _ws(tmp_path)
    assert L.write_lit_md(st, tmp_path)["written"] is True
    before = _lit_text(tmp_path)
    real_rows = st.rows

    def _rows(table: str):
        if table == "literature":
            raise RuntimeError("夹具：文献表读不出来")
        return real_rows(table)

    monkeypatch.setattr(st, "rows", _rows)
    got = L.write_lit_md(st, tmp_path)
    assert got["checked"] is False and got["written"] is False, got
    assert "读不出来" in got["why"], got
    assert _lit_text(tmp_path) == before, "台账读不到却把旧清单改坏了（或写了空清单）"


def _m_prompt() -> str:
    return AP.system_prompt("M", registry=_REG, task=_TASK, workspace_root=_ROOT)


def _lit_item(prompt: str) -> str:
    for item in AP.ROLE_BRIEFS["M"].policy:
        text = str(item)
        if "LIT.md" in text and text in prompt:
            return text
    return ""


def test_d_the_teaching_names_the_real_producer() -> None:
    """（d）教法：生产者是框架（`doc.write_mapping` + `literature`），不是 M 手抄。"""
    prompt = _m_prompt()
    assert len(prompt) > 20_000, "M 的渲染面是空壳 ⇒ 判据没有对象"
    item = _lit_item(prompt)
    assert item, "M 的渲染面里没有一条写着 LIT.md 的政策"
    for need in ("doc.write_mapping", "literature", "不要手写"):
        assert need in item, f"LIT.md 的教法缺「{need}」：{item}"
    assert "不产" not in item, "旧形态（没有生产者、由你写）还在教法里"
