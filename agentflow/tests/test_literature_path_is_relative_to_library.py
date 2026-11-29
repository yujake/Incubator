# -*- coding: utf-8 -*-
"""`literature.path` 只认扁平落点（2026-11-22 业主裁定「旧工作区不必兼容」）。

## 口径（跟代码已选，见 `store.library_path` 的 docstring）

`literature.path` 只有一种合法形态：`<内容 hash 前缀>-<名>` —— 扁平，落在
`library/` 下。两种旧形态不再读，遇到就明确报「旧布局（不再支持）」：

- `<lit_id>/<名>`（分目录，真机 lp-ball-13 的 4 行、lp-ball-15 的 1 行）；
- `library/<…>`（多带一层库根，`table.update` 事故留下的写法）。

> 旧判据（两种落点都解析得出、`library/` 前缀归一化后照收）已按这条裁定删除。
> 这里改成"旧形态 ⇒ 明确拒 + 扁平照收"；归一步（剥 `library/` 前缀）只留作
> 旧输入的第一道清洗，剥完仍落在旧形态上 ⇒ 照样拒。

## 三道闸各管一半

1. 形状（`schema.literature_path_problem`）：`library/` 前缀 = 把库根又写一遍 ⇒ 拒；
2. 落地（`table_tools._literature_path_refusal`，需要 `Store`）：旧分目录形态 ⇒
   受控拒（`store.library_path` 的唯一实现）；"文件不在"放行（存在性归审计期）；
   是目录 ⇒ 拒；
3. 归一化（`table_tools._normalize_literature_path`）：只剥一层 `library/` 前缀，
   改动记在 `meta.normalized` 上。

## 反真空

- 摘掉形状闸（`schema.literature_path_problem` 恒返回 None）⇒ (a) 变红；
- 摘掉 `Store.library_path` 的旧形态判据 ⇒ (b) 变红（旧分目录被照收）。
"""
from __future__ import annotations

import json

import pytest

from agentflow import schema as S
from agentflow import store as ST
from agentflow.tools import table_tools
from agentflow.tools.base import ToolRegistry
from agentflow.verify import verify_all

from conftest import write_library_file

#: 夹具文献号（六位契约）。
LIT = "000000"
#: 新布局：扁平名（内容 hash 前缀 + 名）。
FLAT = "9f86d081-paper.txt"
#: 旧布局一：分目录（`<lit_id>/<名>`）—— 不再支持。
OLD_NESTED = "000000/paper.txt"
#: 旧布局二：多带一层库根 —— 不再支持。
BAD = "library/000000/paper.txt"
#: 旧布局的判词（逐字；两条旧形态共用同一句口径）。
OLD_LAYOUT = "扁平落点已退役"


@pytest.fixture
def tables(store):
    """绑定了 store 的表工具注册表（非只读角色 ⇒ 拿得到写口）。"""
    # 2026-11-21 DGWIDE ③：`table.create(table="literature")` 造行也按用户声明
    # fail-closed 核。这一条判的是 `literature.path` 的坐标系/归一步，与"这一篇
    # 从哪来"无关 ⇒ 夹具把三个会出现的坐标系都点名，断言一个字没放宽。
    (store.root / "RELIABLE-REFERENCES.json").write_text(
        json.dumps({"paths": ["library/", "000000/", "downloads/",
                              "9f86d081-paper.txt", "missing-paper.pdf"],
                    "verbatim": "用户点名了这几个投放处"}, ensure_ascii=False),
        encoding="utf-8")
    reg = ToolRegistry(name="tables")
    reg.bound_role = "A"
    table_tools.register(reg, store=store)
    return reg


def _row(path):
    return {"title": "T", "type": "J", "summary": "s", "path": path}


def _lit(path):
    return S.Literature(lit_id=LIT, title="T", type="J", summary="", path=path)


def _disk(store) -> list[dict]:
    """盘上那一份 `literature`（读快照，不是工具的返回值）。"""
    return [dict(r) for r in store.rows("literature")]


def _schema_error(path: str | None) -> str | None:
    """形状闸对这条 path 的拒信（合法 ⇒ None）。"""
    try:
        _lit(path).validate()
    except ValueError as e:
        return str(e)
    return None


# ============================================================ a 形状闸：受控拒
def test_a_a_library_prefixed_path_is_refused_and_the_message_says_how_to_write_it():
    """(a) 带 `library/` 前缀 ⇒ 受控拒；拒信点名规则并给出正确写法。"""
    err = _schema_error(BAD)
    assert err is not None, "libary/ 前缀被静默放行（这就是缺陷）"
    assert "不要带 library/ 前缀" in err, err
    assert "000000/paper.txt" in err, err


def test_a_the_commit_gate_refuses_it_too_and_nothing_lands(store):
    """(a) 闸在落盘那一刻也成立：绕过工具直接拼一行 ⇒ ValueError，半个字节不落。"""
    with pytest.raises(ValueError, match="不要带 library/ 前缀"):
        with store.tx("literature", actor="test", note="形状闸负控") as tx:
            tx.upsert("literature", _lit(BAD).to_dict(), note="形状闸负控")
    assert _disk(store) == [], "被拒的行不许有半个字节落盘"


# ============================================================ b 新形态照收、旧前缀归一
def test_b_the_entry_layout_is_accepted(tables, store):
    """(b1) `000000/paper.txt`（`<6位号>/<名>`）⇒ 现行规范，照收。"""
    write_library_file(store, OLD_NESTED, "全文正文")
    res = tables.call("table.create", table="literature", row=_row(OLD_NESTED))
    assert res.ok is True, res.error
    assert res.meta.get("normalized") == [], res.meta
    assert res.meta["row"]["path"] == OLD_NESTED, res.meta["row"]["path"]
    assert _disk(store)[0]["path"] == OLD_NESTED


def test_b_the_library_prefix_is_stripped_then_accepted(tables, store):
    """(b2) 归一步只剥一层 `library/`：剩下的 `<号>/<名>` 是规范形态 ⇒ 照收。"""
    write_library_file(store, OLD_NESTED, "全文正文")
    res = tables.call("table.create", table="literature", row=_row(BAD))
    assert res.ok is True, res.error
    assert res.meta.get("normalized") == ["path"], res.meta
    assert res.meta["row"]["path"] == OLD_NESTED, res.meta["row"]["path"]
    assert _disk(store)[0]["path"] == OLD_NESTED


def test_b_the_flat_landing_passes_untouched(tables, store):
    """(b3) 扁平名 + 文件在 ⇒ 照收，且 `meta.normalized` 是空列表（不是 None）。"""
    write_library_file(store, FLAT, "全文正文")
    res = tables.call("table.create", table="literature", row=_row(FLAT))
    assert res.ok, res.error
    assert res.meta.get("normalized") == [], res.meta
    assert res.meta["row"]["path"] == FLAT, res.meta["row"]["path"]
    assert _disk(store)[0]["path"] == FLAT


# ============================================================ c 文件在不在
def test_c_a_path_to_a_missing_file_is_accepted_and_the_audit_names_it(tables, store):
    """(c) 文件不在不拒（存在性归审计期），但审计期必须点名 —— "有人管"有落点。"""
    res = tables.call("table.create", table="literature", row=_row("missing-paper.pdf"))
    assert res.ok, res.error
    assert _disk(store)[0]["path"] == "missing-paper.pdf", "不许把它悄悄置成 None"
    codes = {(i.table, i.row_id, i.code) for i in verify_all(store).issues}
    assert ("literature", LIT, "file_missing") in codes, sorted(codes)


def test_c_a_path_that_points_at_a_directory_is_refused(tables, store):
    """(c) 另一半：路径存在但不是普通文件 ⇒ 写侧就拒。"""
    (store.library / FLAT).mkdir(parents=True, exist_ok=True)
    res = tables.call("table.create", table="literature", row=_row(FLAT))
    assert res.ok is False, res
    assert "不是普通文件" in str(res.error), res.error
    assert _disk(store) == [], "被拒的行不许有半个字节落盘"


# ============================================================ d 反真空
def test_negative_control_removing_the_shape_gate_makes_a_green(monkeypatch: pytest.MonkeyPatch):
    """反真空 ①：把形状闸摘掉 ⇒ (a) 当场变红（这里演一遍那个失败）。"""
    monkeypatch.setattr(S, "literature_path_problem", lambda _p: None)
    assert _schema_error(BAD) is None, "摘掉闸之后仍被拒 ⇒ (a) 不是靠这道闸成立的"


def test_negative_control_removing_the_old_layout_check_makes_b_red(
        tables, store, monkeypatch: pytest.MonkeyPatch):
    """反真空 ②：把 `Store.library_path` 的旧形态判据摘掉 ⇒ (b1) 变红。

    打的是唯一的旧形态判据点（`Store.library_path`）：它恒返回 `None`（= 放行）时，
    旧分目录写法会被照收 —— 于是 (b1) 的"必须拒"变成红。
    """
    write_library_file(store, OLD_NESTED, "全文正文")
    monkeypatch.setattr(ST.Store, "library_path", lambda self, rel: None)
    res = tables.call("table.create", table="literature", row=_row(OLD_NESTED))
    assert res.ok is True, ("摘掉旧形态判据之后旧分目录仍被拒 ⇒ (b1) 不是靠这条判据"
                            f"成立的：{res.error}")
