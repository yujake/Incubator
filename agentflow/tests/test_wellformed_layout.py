# -*- coding: utf-8 -*-
"""读侧落点判据（B2b-1）：新布局合规范 / 旧布局"不再支持" / 目录读不到 `unchecked`。

## 这一条判据守的是什么

写侧（`test_b2b1_landing_gate.py`）管"能不能写进去"；这一条管"盘上已经有的怎么读"。
两侧共用同一份分类 `wellformed.layout.layout_of`（唯一真身），所以它们不会对同一个路径
给出两个答案。

业主 2026-11-22 裁定「旧工作区不必兼容」：`reports/` 下的一切、`documents/` 下的一切、
`manuscripts/handoffs.jsonl` 都报明确的「旧布局（不再支持）」 —— 按 `error` 落成畸形、
整份读数退出码 1。不许静默当 ok、不许折成空。早一版那一档 `legacy`
（进读数、不改三态）已按这条裁定取消。

## 判据

| 判据 | 它要证明的事 |
|---|---|
| c1 | 旧布局树（`reports/` + `manuscripts/handoffs.jsonl` + `documents/*.md`）⇒ 三档全对：`malformed`、三条 code 都点得出名字、退出码 1；不是 ok、也不是一条都没有 |
| c2 | 新布局树（`manuscripts/<角色>/` + `work/<角色>/` + `work/handoffs.jsonl`）⇒ 一条 finding 都没有（正控） |
| c3 | 新目录下不合规（`manuscripts/x.md`、`work/notes/y.md`）⇒ 畸形（新规则真的在判） |
| c3a | 树里只有 `work/handoffs.jsonl` ⇒ 这个目录 ok、`unsupported` 0（新落点不许被判反） |
| c3b | 两个位置都在 ⇒ `work/` 那一份 canonical、`manuscripts/` 那一份"不再支持"（逐条报） |
| c3c | 树里只有 `manuscripts/handoffs.jsonl` ⇒ `unsupported` / `error` / 退出码 1 |
| c4 | 目录读不到 ⇒ `unchecked` + 退出码 2（不许折成 ok） |
| d1 反真空（"不再支持"那一档） | 把 `UNSUPPORTED_SEVERITY` 降成 `info` ⇒ 旧布局树立刻读成 ok（宽容回来了） |
| d2 反真空（分类器单源） | 把 `layout_of` 打桩成 `UNRELATED` ⇒ 旧树与新目录下不合规都读不出东西 |
| d3 反真空（交接账本两处） | 把两个位置的判词都打桩成 canonical ⇒ 只有旧账本的树立刻读成 ok（c3c 的红来自那一条判词） |
| d4 反真空（新旧判反） | 把判词打桩成"`work/` 旧、`manuscripts/` 新" ⇒ c3a 与 c3c 的读数同时翻转（两条判据都必红） |

## 为什么 c1 不是"一片红=回归"

真机 55 个工作区全是旧布局。在新口径下它们都是 malformed —— 那不是回归，是"还没搬"
的读数，B2b-2 搬完之后才会变绿。读数里逐条点名（哪个文件、哪一档 code）正是为了搬的时候
有清单可依：`wellformed.layout.iter_unsupported(root)`。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
_SRC = REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import wellformed as WF  # noqa: E402
from agentflow.wellformed import layout as LAY  # noqa: E402
from test_wellformed_tool import clean_workspace  # noqa: E402

#: 一份旧布局的树（真机三种形态各一份）。
OLD_PATHS = ("reports/lit-r-000001.md",
             "manuscripts/handoffs.jsonl",
             "documents/000000.md")
#: 一份新布局的树（正文 / 草稿 / 交接账本各一份）。
NEW_PATHS = ("manuscripts/A/f-proof-000001.md",
             "work/A/lit-r-000001.md",
             "work/handoffs.jsonl")


def _touch(root: pathlib.Path, *rels: str) -> None:
    """按给定的相对路径落一份小文件（建好父目录）。"""
    for rel in rels:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# 一份产物\n", encoding="utf-8")


# ============================================================ c1：旧布局 ⇒ 不再支持


def test_c1_an_old_layout_tree_is_malformed_and_names_every_file(
        tmp_path: pathlib.Path) -> None:
    """c1：旧布局树 ⇒ `malformed`、三条 code 逐条点名、退出码 1（不是 ok、也不是空）。

    改前红在哪：`wellformed` 根本没有一类叫"落点"的判据 —— `reports/` 只在
    `manuscripts` / `proof_reports` 两类里被当"落点声明"读（`reader._SPECS`），
    而 `documents/` 与 `manuscripts/handoffs.jsonl` 一处判据都没有。
    2026-11-22 业主裁定「旧工作区不必兼容」之后，这一档从"读得通、进读数"改成"报 error"。
    """
    root = clean_workspace(tmp_path)
    _touch(root, *OLD_PATHS)

    res = WF.check_kind("layout", root)
    assert res.state == WF.MALFORMED, (res.state, res.reasons)
    assert res.findings, "旧布局一条都没报 ⇒ 折成空了"
    assert {f.code for f in res.findings} == {LAY.CODE_REPORTS_RETIRED,
                                              LAY.CODE_HANDOFFS_LEDGER,
                                              LAY.CODE_DOCUMENTS_BODY}, (
        sorted(f.code for f in res.findings))
    assert {f.where for f in res.findings} == set(OLD_PATHS), (
        sorted(f.where for f in res.findings))
    assert {f.severity for f in res.findings} == {"error"}, (
        "旧布局那一档不是 error ⇒ 要么被静默、要么被折平")
    assert all("旧布局（不再支持）" in f.detail for f in res.findings), (
        [f.detail for f in res.findings])

    report = WF.check_workspace(root)
    assert report.state == WF.MALFORMED
    assert report.exit_code == WF.EXIT_MALFORMED == 1
    reading = WF.workspace_reading(root)
    assert reading["by_severity"]["error"] == 3, reading["by_severity"]
    assert reading["state"] == WF.MALFORMED


# ============================================================ c2：新布局 ⇒ 无一档


def test_c2_a_new_layout_tree_has_no_finding_at_all(tmp_path: pathlib.Path) -> None:
    """c2：新布局树 ⇒ 一条 finding 都没有（正控：没有这一条，"永远报旧布局"也能让 c1 绿）。"""
    root = clean_workspace(tmp_path)
    _touch(root, *NEW_PATHS)

    res = WF.check_kind("layout", root)
    assert res.findings == [], [f.as_dict() for f in res.findings]
    assert res.state == WF.OK and res.reasons == []
    assert WF.check_workspace(root).exit_code == WF.EXIT_OK == 0

    counts = LAY.layout_reading(root)
    assert counts[LAY.CANONICAL] == 3, counts
    assert counts[LAY.UNSUPPORTED] == 0 and counts[LAY.MALFORMED_FORM] == 0, counts


# ============================================================ c3：新目录下不合规


def test_c3_a_new_dir_without_a_role_segment_is_malformed(tmp_path: pathlib.Path) -> None:
    """c3：`manuscripts/x.md`（缺角色段）与 `work/notes/y.md`（段不是角色）⇒ 畸形。

    这一条与 c1 成对：c1 说"旧布局报"、c3 说"新形态不合规也报" —— 只钉一头的话，
    把整条规则改成"什么都报"或"什么都不报"都能蒙过去。
    """
    root = clean_workspace(tmp_path)
    _touch(root, "manuscripts/x.md", "work/notes/y.md")

    res = WF.check_kind("layout", root)
    assert res.state == WF.MALFORMED, (res.state, [f.as_dict() for f in res.findings])
    assert {f.code for f in res.findings} == {LAY.CODE_ROLE_DIR_MISSING,
                                              LAY.CODE_ROLE_DIR_NOT_A_ROLE}, (
        sorted(f.code for f in res.findings))
    assert {f.severity for f in res.findings} == {"error"}
    assert WF.check_workspace(root).exit_code == WF.EXIT_MALFORMED == 1


def test_c3a_only_the_new_handoffs_spot_is_clean(tmp_path: pathlib.Path) -> None:
    """c3a：树里只有 `work/handoffs.jsonl` ⇒ 这个目录 ok、`unsupported` 0（判据 a）。

    c3c 的镜像：把两个位置判反（新落点当旧布局）时，这一条必红。
    """
    root = clean_workspace(tmp_path)
    _touch(root, "work/handoffs.jsonl")

    res = WF.check_kind("layout", root)
    assert res.findings == [], [f.as_dict() for f in res.findings]
    assert res.state == WF.OK, (res.state, res.reasons)
    assert WF.check_workspace(root).exit_code == WF.EXIT_OK == 0
    counts = LAY.layout_reading(root)
    assert counts[LAY.CANONICAL] == 1 and counts[LAY.UNSUPPORTED] == 0, counts


def test_c3b_the_handoffs_ledger_moved_is_the_only_canonical_spot(
        tmp_path: pathlib.Path) -> None:
    """c3b：交接账本两个位置分开判 —— `manuscripts/` 里那个"不再支持"、`work/` 里那个合规。

    两个都在时也必须逐条分开报（判据 c）：看见新的就把旧的当没在，等于把"还没搬"读成
    "搬完了"。真机 26 个工作区都还在旧位置，所以这一档是"搬没搬"最直接的那个读数。
    """
    root = clean_workspace(tmp_path)
    _touch(root, "manuscripts/handoffs.jsonl", "work/handoffs.jsonl")
    res = WF.check_kind("layout", root)
    assert res.state == WF.MALFORMED, (res.state, [f.as_dict() for f in res.findings])
    assert [(f.where, f.code) for f in res.findings] == [
        ("manuscripts/handoffs.jsonl", LAY.CODE_HANDOFFS_LEDGER)], (
        [f.as_dict() for f in res.findings])
    assert res.findings[0].detail.startswith("旧布局（不再支持）"), res.findings[0].detail
    assert LAY.layout_of("work/handoffs.jsonl").verdict == LAY.CANONICAL
    assert LAY.layout_of("manuscripts/handoffs.jsonl").verdict == LAY.UNSUPPORTED


def test_c3c_only_the_old_handoffs_spot_is_unsupported(tmp_path: pathlib.Path) -> None:
    """c3c：树里只有 `manuscripts/handoffs.jsonl` ⇒ `unsupported` / `error` / 退出码 1（判据 b）。

    旧家不能被静默当 ok：`legacy` 一档已按业主裁定删除，也不许折成"零份"。
    """
    root = clean_workspace(tmp_path)
    _touch(root, "manuscripts/handoffs.jsonl")

    res = WF.check_kind("layout", root)
    assert res.state == WF.MALFORMED, (res.state, [f.as_dict() for f in res.findings])
    assert [(f.where, f.code, f.severity) for f in res.findings] == [
        ("manuscripts/handoffs.jsonl", LAY.CODE_HANDOFFS_LEDGER, "error")], (
        [f.as_dict() for f in res.findings])
    assert res.findings[0].detail.startswith("旧布局（不再支持）"), res.findings[0].detail
    assert WF.check_workspace(root).exit_code == WF.EXIT_MALFORMED == 1
    counts = LAY.layout_reading(root)
    assert counts[LAY.UNSUPPORTED] == 1 and counts[LAY.CANONICAL] == 0, counts


# ============================================================ c4：三态（读不到）


def test_c4_an_unreadable_dir_is_unchecked_not_ok(tmp_path: pathlib.Path,
                                                 monkeypatch) -> None:
    """c4：受管目录读不到 ⇒ `unchecked`、退出码 2（不是 0，也不是"这一类没有产物"）。

    为什么用打桩模拟：Windows 上改 ACL 不可移植，而"读不到"这件事的判据点是
    `layout._walk` 里那一个 `except OSError`。打桩 `Path.rglob` 让它抛 `PermissionError`
    走的正是生产路径上同一条分支（不是另写一条测试专用的分支）。
    """
    root = clean_workspace(tmp_path)
    _touch(root, "reports/x.md")

    def _denied(self, pattern):  # noqa: ANN001 —— 与 `Path.rglob` 同签名
        raise PermissionError("模拟：这个目录读不到")

    monkeypatch.setattr(pathlib.Path, "rglob", _denied)
    res = WF.check_kind("layout", root)
    assert res.state == WF.UNCHECKED, (res.state, [f.as_dict() for f in res.findings])
    assert res.reasons, "没查成却不给理由 ⇒ 折平"
    assert "读不到" in str(res.reasons[0]), res.reasons
    assert WF.check_workspace(root).exit_code == WF.EXIT_UNCHECKED == 2


# ============================================================ d1：反真空（"不再支持"那一档）


def test_d1_lowering_the_unsupported_severity_turns_the_old_tree_ok(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d1：把"不再支持"那一档的严重度降成 `info` ⇒ 旧布局树立刻读成 ok。

    第一条先断言"没打桩时是 malformed 且三条 error"，再打桩断言"变 ok" —— 打桩之后还是
    malformed，说明把旧布局判红的不只是这一格（判据红在这一行）；打桩之前就是 ok，
    说明夹具本身没造出被报的形态。
    """
    root = clean_workspace(tmp_path)
    _touch(root, *OLD_PATHS)
    before = WF.check_kind("layout", root)
    assert before.state == WF.MALFORMED and len(before.findings) == 3

    monkeypatch.setattr(LAY, "UNSUPPORTED_SEVERITY", "info")
    after = WF.check_kind("layout", root)
    assert after.state == WF.OK, (
        "把那一档降成 info 之后旧树仍是 malformed ⇒ c1 的红不来自这一格",
        after.state, [f.as_dict() for f in after.findings])
    assert len(after.findings) == 3, "降级之后 finding 仍在（读数不许消失）"


# ============================================================ d2：反真空（分类器）


def test_d2_stubbing_the_classifier_empties_the_reading(tmp_path: pathlib.Path,
                                                        monkeypatch) -> None:
    """d2：把分类器打桩成 `UNRELATED` ⇒ 旧树与"新目录下不合规"都读不出东西。

    于是 c1 / c3 的读数来源精确地是 `layout.layout_of` 那一份分类，而不是规则里另写的
    一份目录判断 —— 第二份副本漂移时这条判据会红。
    """
    root = clean_workspace(tmp_path)
    _touch(root, *OLD_PATHS)
    _touch(root, "manuscripts/x.md")
    assert WF.check_kind("layout", root).findings, "夹具本身没有可读的东西"

    monkeypatch.setattr(LAY, "layout_of", lambda rel: LAY.Landing(LAY.UNRELATED))
    after = WF.check_kind("layout", root)
    assert after.findings == [], [f.as_dict() for f in after.findings]
    assert after.state == WF.OK, after.state


# ============================================================ d3：反真空（交接账本两处）


def test_d3_stubbing_both_handoffs_spots_canonical_turns_the_old_one_ok(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d3：把两个位置的判词都打桩成 `CANONICAL` ⇒ 只有旧账本的树立刻读成 ok（判据 d）。

    先断言没打桩时是 malformed + 一条 error，再打桩断言变 ok —— 打桩之后还是 malformed，
    说明把旧账本判红的不只是那一条判词（判据红在这一行）；打桩之前就是 ok，说明夹具本身
    没造出被报的形态。于是 c3c 的红精确地来自 `layout_of("manuscripts/handoffs.jsonl")`。
    """
    root = clean_workspace(tmp_path)
    _touch(root, "manuscripts/handoffs.jsonl")
    before = WF.check_kind("layout", root)
    assert before.state == WF.MALFORMED and len(before.findings) == 1, (
        before.state, [f.as_dict() for f in before.findings])

    real = LAY.layout_of

    def _both_canonical(rel):  # noqa: ANN001 —— 与 `layout_of` 同签名
        name = str(rel or "").replace("\\", "/").rsplit("/", 1)[-1]
        if name.casefold() == LAY.HANDOFFS_NAME.casefold():
            return LAY.Landing(LAY.CANONICAL, top="manuscripts")
        return real(rel)

    monkeypatch.setattr(LAY, "layout_of", _both_canonical)
    after = WF.check_kind("layout", root)
    assert after.findings == [], [f.as_dict() for f in after.findings]
    assert after.state == WF.OK, after.state


# ============================================================ d4：反真空（新旧判反）


def test_d4_swapping_the_two_verdicts_turns_a_and_b_red(tmp_path: pathlib.Path,
                                                       monkeypatch) -> None:
    """d4：把判词打桩成"新旧判反"（`work/` 当旧、`manuscripts/` 当新）⇒ 判据 a / b 同时翻转。

    事故形态就是这个（16:14 那次改测试把两个名字换了位）。同一棵树、同一条规则，只换
    分类器：新家树从 ok 变 malformed（c3a 的 `findings == []` 必红）、旧家树从 malformed
    变 ok（c3c 的 `state == MALFORMED` 必红）—— 两条都在这一段里逐条复算。
    """
    real = LAY.layout_of

    def _swapped(rel):  # noqa: ANN001 —— 与 `layout_of` 同签名
        text = str(rel or "").replace("\\", "/")
        if text.rsplit("/", 1)[-1].casefold() == LAY.HANDOFFS_NAME.casefold():
            if text.startswith(f"{LAY.WORK_DIR}/"):
                return LAY.Landing(LAY.UNSUPPORTED, top=LAY.WORK_DIR,
                                   role_seen=LAY.HANDOFFS_NAME,
                                   code=LAY.CODE_HANDOFFS_LEDGER,
                                   why=f"旧布局（不再支持）：`{LAY.WORK_DIR}/"
                                       f"{LAY.HANDOFFS_NAME}` 是交接账本")
            return LAY.Landing(LAY.CANONICAL, top=LAY.MANUSCRIPTS_DIR)
        return real(rel)

    monkeypatch.setattr(LAY, "layout_of", _swapped)

    new_root = clean_workspace(tmp_path / "new")
    _touch(new_root, "work/handoffs.jsonl")
    got = WF.check_kind("layout", new_root)
    assert got.state == WF.MALFORMED, "判据 a 没有翻转 ⇒ 这条负控失效"
    assert [f.code for f in got.findings] == [LAY.CODE_HANDOFFS_LEDGER], (
        [f.as_dict() for f in got.findings])

    old_root = clean_workspace(tmp_path / "old")
    _touch(old_root, "manuscripts/handoffs.jsonl")
    got = WF.check_kind("layout", old_root)
    assert got.findings == [], "判据 b 没有翻转 ⇒ 这条负控失效"
    assert got.state == WF.OK, got.state
