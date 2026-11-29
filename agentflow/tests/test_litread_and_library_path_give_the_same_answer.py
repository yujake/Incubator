# -*- coding: utf-8 -*-
"""`literature.path` 的两条读路必须给同一个结论（业主 2026-11-22「旧工作区不必兼容」）。

## 改前的不一致（B2a 实测 / SEARCH-OFFLINE-FIX）

`store.library_path`（写侧落地闸、工具面、D 的读口）已经是严格的：旧形态
（`library/<lit_id>/<名>`、带 `library/` 前缀）⇒ `StoreError`「旧布局（不再支持）」。
可 `litread.resolve_literature_path`（B 的抽取入口、引文回验、审计 `verify_all`、
`litavail.tier_of_literature`）当时仍是双基准：先 `library/`、再为以 `library/`
开头的串回退 workspace ⇒ 旧形态照样解析得出来。

后果不是"多读了一篇"：同一份 `literature.path`，写侧拒、读侧收，于是

* 写侧说"这个路径不合法"，读侧却把那篇文献抽成了概念；
* 5 个测试文件用旧分目录夹具仍然"绿"（夹具走了宽容的那条路，判据没在测它声称的东西）。

## 本文件钉的三条

a. 逐形态对拍：任何一条 path，两条读路给同一个结论 —— 收 ⇒ 同一个绝对路径；
   旧形态 ⇒ 都拒，且 `litread` 的理由逐字带「旧布局（不再支持）」、`candidates` 为空
   （为空才能让审计回落到 `store.library_path` 自己那句拒信）；越界 ⇒ 都拒。
b. workspace 基准不再产出：`path_base=workspace` 这条读数只服务过旧前缀形态，
   现在任何输入都不许得到 `base=workspace`（三态：拒就得说"旧布局"，不许折成
   "文件不在"）。
c. 反真空：把 `litread` 换回双基准，或把 `store.library_path` 的严格判据摘掉
   ⇒ a 当场红。判据不是"碰巧两个实现一样"，是这四条负控钉着的。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import litread as LR
from agentflow import store as ST
from agentflow.agent_b import AgentB
from agentflow.store import Store, StoreError
from agentflow.verify import verify_all

from conftest import add_literature, write_library_file

#: 扁平落点（`locallib.library_landing_name` 的形态：`<sha256[:12]>-<名>`）。
FLAT = "9f86d081884c-paper.txt"
#: 裸扁平名（库里顶层、不含 `/`）也是合法落点。
BARE = "paper.txt"
#: 旧形态一：分目录 `<lit_id>/<名>`。
NESTED = "000000/paper.txt"
#: 旧形态二：多带一层库根 `library/<名>`（`table.update` 事故的写法）。
PREFIXED = "library/paper.txt"
#: 旧形态一 + 二叠在一起。
NESTED_PREFIXED = "library/000000/paper.txt"
#: 带 `./` 前缀的分目录形态（`store.library_path` 先剥 `./` 再判）。
DOT = "./000000/paper.txt"
#: 反斜杠写法：`store.library_path` 先把 `\` 归一成 `/` 再判。
WIN = "000000\\paper.txt"
#: 合法但非扁平顶层：首段不是数字 ⇒ 不是旧形态（`downloads/x.pdf` 是另一个坐标系）。
OTHER_DIR = "downloads/x.pdf"
#: 扁平但盘上没有那一份。
MISSING_FLAT = "missing-paper.pdf"
#: 越界写法（两种）。
ESCAPE_UP = "../../etc/passwd"
ESCAPE_ABS = "/abs/x.pdf"

#: 旧形态（两条读路都必须拒）。顺序即报告里的输出顺序。
OLD_LAYOUT = (NESTED, PREFIXED, NESTED_PREFIXED, DOT, WIN)
#: 形状非法但 `schema` 的写入闸允许的写法（多一层目录：`<号>/<子目录>/<名>`）——
#: 用它造一行"历史遗留的坏 path"，而不是 `library/` 前缀（后者连 `Literature.validate` 都过不了）。
DEEP = "000000/sub/paper.txt"

#: 全表（对拍用）。
ALL_PATHS = (FLAT, BARE, NESTED, PREFIXED, NESTED_PREFIXED, DOT, WIN,
             OTHER_DIR, MISSING_FLAT, ESCAPE_UP, ESCAPE_ABS)
#: 旧布局的判词（逐字；与 `store.library_path` 的拒信同一句）。
OLD_LAYOUT_NOTE = "扁平落点已退役"


# --------------------------------------------------------------------- 夹具


@pytest.fixture
def ws(store: Store) -> Store:
    """每一条 path 的"盘上目标"都真的写出来（好让"读得到"与"读不到"分得开）。

    * `library/000000/paper.txt` —— 旧分目录形态真的有一份文件；
      拒它不是"文件不在"，是"这个写法不再支持"（这正是三态要分开的两件事）；
    * `library/paper.txt` —— 旧前缀形态按 workspace 基准解得出的那一份；
    * `library/library/…` 不写 —— 按 `library/` 基准再多拼一层的那条候选不存在。
    """
    write_library_file(store, FLAT, "扁平落点的正文")
    write_library_file(store, BARE, "裸扁平名的正文")
    write_library_file(store, NESTED, "旧分目录里的正文")
    write_library_file(store, OTHER_DIR, "另一个坐标系的正文")
    return store


# --------------------------------------------------------- a 两条读路的结论


def _store_verdict(store: Store, rel: str) -> tuple[str, pathlib.Path | None, str]:
    """`store.library_path` 对这条 path 的结论：`(档, 绝对路径, 拒信)`。"""
    try:
        got = store.library_path(rel)
    except StoreError as e:
        kind = "legacy" if OLD_LAYOUT_NOTE in str(e) else "escape"
        return kind, None, str(e)
    return "path", got, ""


def _disagreements(store: Store, resolver) -> list[str]:
    """两条读路对同一批 path 的结论不一致之处（空 = 一致）。

    `resolver` 可注入：反真空那两条负控就是靠它把"改前的 litread"放回来跑同一段判据。
    """
    problems: list[str] = []
    for rel in ALL_PATHS:
        kind, got, msg = _store_verdict(store, rel)
        res = resolver(store.root, store.library, rel)
        if kind == "legacy":
            if res.found:
                problems.append(f"{rel}: store.library_path 拒（形状非法），"
                                f"litread 却解析到 {res.path}")
            if res.base:
                problems.append(f"{rel}: 非法形状读出了 base={res.base!r}"
                                f"（基准读数只该在解析成功时出现）")
            if OLD_LAYOUT_NOTE not in res.reason:
                problems.append(f"{rel}: litread 的理由没说「{OLD_LAYOUT_NOTE}」：{res.reason!r}")
            if res.candidates:
                problems.append(f"{rel}: 非法形状还给出了候选 {res.candidates}"
                                "（审计会因此报 file_missing，而不是把非法形状点名）")
        elif kind == "escape":
            if res.found:
                problems.append(f"{rel}: store 拒（越界），litread 却解析到 {res.path}")
            if res.candidates:
                problems.append(f"{rel}: 越界写法还给出了候选 {res.candidates}")
            if "越出" not in res.reason:
                problems.append(f"{rel}: litread 的理由没说是越界：{res.reason!r}")
        else:
            if got is None:
                problems.append(f"{rel}: store 没给出路径，litread 却给了一条结论")
                continue
            if got.is_file():
                if not res.found:
                    problems.append(f"{rel}: store 解析到 {got}，litread 说找不到（{res.reason}）")
                elif res.path != got:
                    problems.append(f"{rel}: 两条读路解析到不同文件：{res.path} != {got}")
                elif res.base != LR.BASE_LIBRARY:
                    problems.append(f"{rel}: 基准读数 {res.base!r}，不是 {LR.BASE_LIBRARY!r}")
            else:
                if res.found:
                    problems.append(f"{rel}: 盘上没有这一份，litread 却说找到了 {res.path}")
                elif res.candidates != (got,):
                    problems.append(f"{rel}: 候选 {res.candidates} 不等于 store 拼出的 {got}")
                elif "file_missing" not in res.reason:
                    problems.append(f"{rel}: 缺少文件时的理由不是 file_missing：{res.reason!r}")
    return problems


def test_a_both_read_paths_give_the_same_answer(ws: Store):
    """a：11 条形态（扁平 / 旧分目录 / 旧前缀 / `./` / 反斜杠 / 另一坐标系 / 越界）逐条对拍。"""
    problems = _disagreements(ws, LR.resolve_literature_path)
    assert not problems, "两条读路对同一份 literature.path 给了不同结论：\n" + "\n".join(problems)


def test_a_the_entry_file_really_is_on_disk_and_both_read_it(ws: Store):
    """a（前提）：`<6位号>/<名>` 那份文件真的在盘上 —— 两条读路都读到它（2026-11-25 规范形态）。"""
    assert (ws.library / NESTED).is_file(), "夹具没把规范目录那份文件写出来"
    got = ws.library_path(NESTED)
    assert got is not None and got.is_file(), got
    res = LR.resolve_literature_path(ws.root, ws.library, NESTED)
    assert res.found and res.path == got, res
    assert res.base == LR.BASE_LIBRARY, res
    assert "." not in res.reason, res.reason


def test_a_an_empty_path_is_unresolved_in_both(ws: Store):
    """a（边界）：空串 / None 在两条读路上都是"没有路径"，不是"找不到文件"。"""
    assert ws.library_path("") is None
    for rel in ("", None):
        res = LR.resolve_literature_path(ws.root, ws.library, rel)
        assert not res.found and res.base == "" and res.reason == "", res


# ------------------------------------------------- b workspace 基准不再产出


def test_b_the_workspace_base_is_never_produced(ws: Store):
    """b：`path_base=workspace` 只服务过旧前缀形态；现在任何输入都不许产出它。

    `LR.BASE_WORKSPACE` 这个名字留着（`verify.py` 仍拿它比一次；那次比较现在恒假 ——
    拒绝发生在解析之前），但本模块不得再把它填进 `base`。
    """
    for rel in ALL_PATHS:
        res = LR.resolve_literature_path(ws.root, ws.library, rel)
        assert res.base != LR.BASE_WORKSPACE, f"{rel!r} 又按工作区基准读回来了：{res}"
    # 旧前缀形态按 workspace 基准解得出的那份文件确实在盘上（证明"不产出"不是"没有文件"）
    assert (ws.root / PREFIXED).is_file(), "夹具没写出 workspace 基准下的那一份"


# ------------------------------------- 三态：审计与 B 都不许折成 file_missing


def test_c_verify_names_the_illegal_shape_instead_of_file_missing(ws: Store):
    """审计（第三条读路，读同一个 litread）必须点名「扁平落点已退役」，不是 `file_missing`。"""
    add_literature(ws, "000000", title="A", path=DEEP,
                   download={"status": "ok", "bytes": 8})
    issues = [i for i in verify_all(ws).issues
              if i.table == "literature" and i.row_id == "000000"]
    assert issues, "审计对一行非法形状 literature.path 什么都没说"
    text = "；".join(f"{i.level}/{i.code}: {i.message}" for i in issues)
    assert OLD_LAYOUT_NOTE in text, f"审计没说「{OLD_LAYOUT_NOTE}」：{text}"
    assert "file_missing" not in {i.code for i in issues}, (
        f"非法形状被审计读成 file_missing（两种处置相反）：{text}")


def test_c_b_marks_it_unreadable_with_the_retired_layout_reason(ws: Store):
    """B 的抽取入口：形状非法 ⇒ `unreadable` 且 `last_mine_error` 逐字带「扁平落点已退役」。"""
    add_literature(ws, "000000", title="A", path=DEEP,
                   download={"status": "ok", "bytes": 8})
    b = AgentB(ws, extractor=None, extract_text=lambda p, **k: None,
               config={"lease_seconds": 900, "max_attempts": 3})
    res = b.run_once()
    row = next(dict(r) for r in ws.rows("literature") if r.get("lit_id") == "000000")
    assert res.unreadable == 1, res.to_dict()
    assert OLD_LAYOUT_NOTE in str(row.get("last_mine_error")), row
    assert "file_missing" not in str(row.get("last_mine_error")), (
        f"非法形状被 B 折成 file_missing：{row.get('last_mine_error')}")


# ------------------------------------------------------------- c 反真空


def _two_base_resolver(root, library, rel):
    """改前的 `litread.resolve_literature_path`（双基准，逐字复刻）—— 反真空用。

    它就是本轮删掉的那段：先 `library/`，不存在且串以 `library/` 开头时再按
    workspace 解析。把它放回来跑同一段判据，a 必须红。
    """
    rel_text = str(rel or "").strip()
    if not rel_text:
        return LR.ResolvedLiteraturePath(path=None, base="", candidates=(), reason="")
    library_dir = pathlib.Path(library)
    tried: list[pathlib.Path] = []
    lib_cand: pathlib.Path | None = None
    try:
        cand = (library_dir / rel_text).resolve()
        cand.relative_to(library_dir.resolve())
        lib_cand = cand
    except (OSError, ValueError):
        lib_cand = None
    if lib_cand is not None:
        tried.append(lib_cand)
        if lib_cand.is_file():
            return LR.ResolvedLiteraturePath(path=lib_cand, base=LR.BASE_LIBRARY,
                                             candidates=tuple(tried), reason="")
    if rel_text.replace("\\", "/").startswith(LR.WORKSPACE_PREFIX):
        base = pathlib.Path(root).resolve()
        ws_cand: pathlib.Path | None = None
        try:
            cand = (base / rel_text).resolve()
            cand.relative_to(base)
            ws_cand = cand
        except (OSError, ValueError):
            ws_cand = None
        if ws_cand is not None:
            tried.append(ws_cand)
            if ws_cand.is_file():
                return LR.ResolvedLiteraturePath(path=ws_cand, base=LR.BASE_WORKSPACE,
                                                 candidates=tuple(tried), reason="")
    return LR.ResolvedLiteraturePath(
        path=None, base="", candidates=tuple(tried),
        reason=LR._missing_reason(rel_text, tried))


def test_c_negative_control_the_old_two_base_resolver_makes_a_red(ws: Store):
    """c（反真空一）：把 `litread` 换回双基准 ⇒ a 当场红（不是"碰巧一致"）。"""
    problems = _disagreements(ws, _two_base_resolver)
    assert problems, ("把 litread 换回双基准之后两条读路仍然'一致' ⇒ a 不是靠"
                      "『统一到 store.library_path 的严格口径』成立的")
    assert any(OLD_LAYOUT_NOTE in p for p in problems), (
        "红的原因不是旧形态被宽容地收下：\n" + "\n".join(problems))


def test_c_negative_control_removing_the_store_gate_makes_a_red(
        ws: Store, monkeypatch: pytest.MonkeyPatch):
    """c（反真空二）：把 `store.library_path` 的旧形态判据摘掉 ⇒ a 也红。

    这一条证明 a 是双向的：它不只盯 litread，也盯 store —— 哪一侧松动都会让它红。
    """
    monkeypatch.setattr(
        ST.Store, "library_path",
        lambda self, rel: ((self.library / str(rel)).resolve() if rel else None))
    problems = _disagreements(ws, LR.resolve_literature_path)
    assert problems, ("摘掉 store 的旧形态判据之后 a 仍然全绿 ⇒ 它只在测 litread 一侧")
