# -*- coding: utf-8 -*-
"""判据：`analysis.edit_report` 的修订号在留痕截断后仍唯一、文件名不再叠 `.rN`。

## 这一条钉什么（DECISIONS 7）

- 旧实现 `rev = len(history) + 1`，而 `history` 被 `MAX_AMENDMENTS` 截到 20 ⇒
  第 21 次起反复是 21；`_revision_path` 又在上一次修订名后追加 `.r<rev>` ⇒
  `.r1.r2…r21.r21`，修订号与文件名都失去唯一性。
- 现在：`revision = max(_report_amendments_dropped + len(history), 留痕最大 revision)`
  当前值 + 1；文件名以「剥掉尾部 `.r<数字>` 链后的原始基名」为基、落 `<base>.r<rev>.md`；
  旧正文文件、旧留痕指针原样保留（不迁移、不删）。
- 无改动（幂等）分支返回同一个单调 `revision`（截断后不能回落到 20）。

## 反真空

- 把 `_current_revision` 打回 `len(history)` ⇒ 第 3/21 次起重号（必红）；
- 把 `_revision_path` 打回首版（直接叠在上一次名后）⇒ 第二个修订名出现 `.r1.r2`（必红）。
"""
from __future__ import annotations

import pathlib
import re

import pytest

from agentflow.agent_c._support import AnalysisReport
from agentflow.store import Store
from agentflow.tools import analysis_tools as AT


def _make_report(tmp_path: pathlib.Path):
    """用真实登记路（`AnalysisReport.persist`）铺一份 C 报告；返回 (store, rid, 原路径)。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    st = Store(root)
    st.init()
    rep = AnalysisReport(kind="hottest", summary="旧结论", markdown="# body 0\n", payload={})
    settled = rep.persist(st, actor="agent-C")
    return st, str(settled["report_id"]), str(settled["markdown_path"])


def _file_of(st: Store, rel: str) -> pathlib.Path:
    return pathlib.Path(str(st.root)) / str(rel)


def _edit(st: Store, rid: str, i: int) -> dict:
    return AT.edit_report(
        st, actor="agent-C", report_id=rid, reason=f"修订探针 {i}",
        markdown=f"# body {i}\n")


def _expected_name(orig_rel: str, rev: int) -> str:
    p = pathlib.PurePosixPath(str(orig_rel).replace("\\", "/"))
    return str(p.with_name(f"{p.stem}.r{int(rev)}{p.suffix}"))


def _row(st: Store, rid: str) -> dict:
    return next(r for r in st.rows("analysis_reports") if str(r.get("report_id")) == rid)


# ============================================================ 截断下号唯一 + 基名不叠


def test_revision_numbers_stay_unique_when_the_trail_is_truncated(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """正控（短夹具）：`MAX_AMENDMENTS=2` 连改 4 次 ⇒ revision 1..4、名字 .r1..r4。"""
    monkeypatch.setattr(AT, "MAX_AMENDMENTS", 2, raising=True)
    st, rid, orig = _make_report(tmp_path)
    revisions: list[int] = []
    paths: list[str] = []
    for i in range(1, 5):
        got = _edit(st, rid, i)
        assert got["checked"] is True and got["edited"] is True, got
        revisions.append(int(got["revision"]))
        paths.append(str(got["markdown_path"]))
    assert revisions == [1, 2, 3, 4], revisions
    assert paths == [_expected_name(orig, r) for r in range(1, 5)], paths
    for rel in paths:
        assert _file_of(st, rel).is_file(), f"修订文件没落盘：{rel}"
    # 旧文件仍在（追加式，不覆盖原稿）
    assert _file_of(st, orig).is_file(), "原稿被覆盖/删掉了"
    row = _row(st, rid)
    assert int(row.get("_report_amendments_dropped") or 0) == 2, row.get("_report_amendments_dropped")
    trail = list(row.get("_report_amendments") or [])
    # MAX=2：第 4 次改完后留痕只留最近 2 条（3、4），丢掉的 2 条记在 dropped 上。
    assert [int(e["revision"]) for e in trail] == [3, 4], trail
    # 每条留痕的 before/after 指针都指向仍存在的文件（截断后第一条的 before 是 r2，
    # 它指向的旧文件仍在；之后逐条接上）。
    old = str(trail[0]["markdown_path_before"])
    assert old == _expected_name(orig, 2), old
    assert _file_of(st, old).is_file(), old
    for entry in trail:
        assert entry["markdown_path_before"] == old, (entry, old)
        assert _file_of(st, entry["markdown_path_before"]).is_file()
        assert _file_of(st, entry["markdown_path_after"]).is_file()
        old = entry["markdown_path_after"]


def test_twenty_two_edits_never_repeat_a_revision_or_nest_r_suffixes(
        tmp_path: pathlib.Path) -> None:
    """默认 `MAX_AMENDMENTS=20` 的真形态：22 次改正文 ⇒ revision 1..22、无 `.r21.r21`。"""
    st, rid, orig = _make_report(tmp_path)
    revisions: list[int] = []
    paths: list[str] = []
    for i in range(1, 23):
        got = _edit(st, rid, i)
        assert got["checked"] is True and got["edited"] is True, got
        revisions.append(int(got["revision"]))
        paths.append(str(got["markdown_path"]))
    assert revisions == list(range(1, 23)), revisions
    assert paths[18:] == [_expected_name(orig, r) for r in (19, 20, 21, 22)], paths[18:]
    for rel in paths:
        name = pathlib.PurePosixPath(rel).name
        assert ".r21.r21" not in name, name
        assert not re.search(r"\.r\d+\.r\d+", name), name
        assert _file_of(st, rel).is_file(), rel
    row = _row(st, rid)
    assert int(row.get("_report_amendments_dropped") or 0) == 2, row.get("_report_amendments_dropped")
    trail = list(row.get("_report_amendments") or [])
    assert [int(e["revision"]) for e in trail] == list(range(3, 23)), trail
    assert _file_of(st, orig).is_file(), "原稿必须仍在盘上"


# ============================================================ 旧盘：剥链收敛，旧文件/旧指针不动


def test_a_legacy_nested_chain_converges_without_touching_old_files(
        tmp_path: pathlib.Path) -> None:
    """旧盘 `.r1.r2.r21.r21.md` + 重复 21 的留痕 ⇒ 下一次落 `.r23.md`；旧文件不动。"""
    st, rid, orig = _make_report(tmp_path)
    p = pathlib.PurePosixPath(orig)
    nested = str(p.with_name(f"{p.stem}.r1.r2.r21.r21{p.suffix}"))
    nested_abs = _file_of(st, nested)
    nested_abs.parent.mkdir(parents=True, exist_ok=True)
    nested_abs.write_text("# legacy body\n", encoding="utf-8")
    row = _row(st, rid)
    row["markdown_path"] = nested
    row["_report_amendments"] = [{"revision": r} for r in list(range(3, 21)) + [21, 21]]
    row["_report_amendments_dropped"] = 2
    with st.tx("analysis_reports", actor="agent-C", note="fixture:legacy") as tx:
        tx.upsert("analysis_reports", row, note="fixture:legacy")

    got = _edit(st, rid, 23)
    assert got["checked"] is True and got["edited"] is True, got
    assert int(got["revision"]) == 23, got
    assert got["markdown_path"] == _expected_name(orig, 23), got["markdown_path"]
    assert _file_of(st, got["markdown_path"]).is_file()
    # 旧嵌套文件原样保留（不是被改名/删除）
    assert nested_abs.is_file() and nested_abs.read_text(encoding="utf-8") == "# legacy body\n"
    # 新留痕记的是「从旧嵌套路径改过来」
    trail = list(_row(st, rid).get("_report_amendments") or [])
    assert trail[-1]["markdown_path_before"] == nested, trail[-1]
    assert int(trail[-1]["revision"]) == 23, trail[-1]


# ============================================================ 无改动分支也返回单调号


def test_no_change_returns_the_same_monotonic_revision(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """截断后同值再调：`revision` 是最后一次实际修订号（3），不是 `len(history)`（2）。"""
    monkeypatch.setattr(AT, "MAX_AMENDMENTS", 2, raising=True)
    st, rid, _orig = _make_report(tmp_path)
    for i in range(1, 4):
        assert _edit(st, rid, i)["checked"] is True
    same = AT.edit_report(st, actor="agent-C", report_id=rid,
                          reason="重复提交同一份内容", markdown="# body 3\n")
    assert same["checked"] is True and same["edited"] is False, same
    assert int(same["revision"]) == 3, same
    assert int(same["amendments"]) == 2, same


# ============================================================ 反真空


def test_the_old_revision_count_reproduces_the_duplicate(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空①：把 `_current_revision` 打回 `len(history)` ⇒ 第 3 次起重号。"""
    monkeypatch.setattr(AT, "MAX_AMENDMENTS", 2, raising=True)
    monkeypatch.setattr(AT, "_current_revision", lambda _row, history: len(history))
    st, rid, _orig = _make_report(tmp_path)
    revisions = [int(_edit(st, rid, i)["revision"]) for i in range(1, 5)]
    assert revisions == [1, 2, 3, 3], revisions
    assert len(set(revisions)) < len(revisions), "反真空失效：旧公式竟然没有重号"


def test_the_old_revision_path_reproduces_the_nested_name(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空②：把 `_revision_path` 打回首版（直接追加）⇒ 第二个修订名叠成 `.r1.r2`。"""
    def _old_revision_path(current_rel: str, rev: int) -> str:
        rel = str(current_rel or "").replace("\\", "/")
        head, _, name = rel.rpartition("/")
        stem, dot, suffix = name.rpartition(".")
        if not dot:
            stem, suffix = name, ""
        new_name = f"{stem}.r{int(rev)}{('.' + suffix) if suffix else ''}"
        return f"{head}/{new_name}" if head else new_name

    monkeypatch.setattr(AT, "_revision_path", _old_revision_path)
    st, rid, orig = _make_report(tmp_path)
    first = str(_edit(st, rid, 1)["markdown_path"])
    second = str(_edit(st, rid, 2)["markdown_path"])
    p = pathlib.PurePosixPath(orig)
    assert first == str(p.with_name(f"{p.stem}.r1{p.suffix}")), first
    assert second == str(p.with_name(f"{p.stem}.r1.r2{p.suffix}")), second
    assert ".r1.r2" in pathlib.PurePosixPath(second).name
