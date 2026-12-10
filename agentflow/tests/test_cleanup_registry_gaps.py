# -*- coding: utf-8 -*-
"""收口（2026-11-30）：三处登记 / 读数缺口的判据。

## 这份文件钉什么

四条（a–d），每条都带反真空 —— 它们钉的不是"今天恰好是绿的"，而是"错了会红"：

| # | 判据 |
|---|---|
| a | 盘上顶层模块集合 == 登记表；三个新模块（programmigrate / programpaths / statementrowcells）在场（删登记一行 ⇒ 红） |
| b | 读图里每一格带行数的行 == 现盘；三个新模块各有一格（改一个数 / 删一行 ⇒ 红） |
| c | r5 的扫描面不含 `temp/` 下的一次性探针；三个新模块并进扫描面之后不多报（同一段字节落在仓内 ⇒ 红） |
| d | 公开死名（早先那三个里的 `PREFIX_OF_TABLE` / `SIGNED_TEXT_CELLS` 接线后已撤行，现只剩 `merge_maps`）按 public_dead_baseline.json 登记，实测集合 == 登记集合（删一行 / 给它一个生产读者 ⇒ 红） |

## 为什么单独一份

a 的落点是 test_release_all.py 的登记表，b 是 test_reading_map.py 的表与读图，c 是
test_r5_orchestration_cost.py 的扫描面，d 是 test_clean_invariant.py 的第 5 条。
三处缺口（登记缺失 / 行数过期 / 死名未登记）各住一个文件，但它们是同一笔收口：
把"这一笔到底钉住了什么"放在一处，才能回答"下次同样的缺口谁会响"。

本文件一律调那四个文件里的同一个实现（现算函数、判据谓词、台账装载），不抄第二份
口径 —— 抄一份之后，两处对"什么算过期"就会各说各话。

## 一处工具侧依赖

test_release_all 在导入期做 `from scripts import release_check`，那要求 `agentflow/`
在 sys.path 上（平时靠"在 agentflow/ 下跑 pytest"这条约定）。本文件把 `agentflow/`
显式补进 sys.path：否则从仓库根跑这一份会以导入错失败，而"没跑成"不该被读成"没问题"。
"""
from __future__ import annotations

import pathlib
import sys

PROJ = pathlib.Path(__file__).resolve().parents[1]
if str(PROJ) not in sys.path:
    sys.path.insert(0, str(PROJ))

import test_clean_invariant as CI  # noqa: E402
import test_r5_orchestration_cost as R5  # noqa: E402
import test_reading_map as RM  # noqa: E402
import test_release_all as TRA  # noqa: E402

SRC = PROJ / "src" / "agentflow"
MAP = PROJ / "docs" / "READING-MAP.md"

#: 本批（2026-11-30）两路新落、开工时还没登记的三个顶层模块。
NEW_MODULES: tuple[str, ...] = (
    "programmigrate.py", "programpaths.py", "statementrowcells.py")

#: 本批并发 inherit 重构里出现又没被清掉的公开死名（第 5 条失败信息点名的）。
#: 2026-12-10：`PREFIX_OF_TABLE` / `SIGNED_TEXT_CELLS` 已由 `inherit_renumber` 与
#: `inherit_land` / `inherit` 的生产读者接上，按判据「处理掉就撤行」从基线与本元组
#: 同笔摘掉；这里只剩仍死的 `merge_maps`。
DEAD_NAMES: tuple[str, ...] = (
    "merge_maps",)


# ---------------------------------------------------------------- a 顶层模块登记


def test_a_the_three_new_modules_are_registered() -> None:
    """a：盘上集合 == 登记清单，且三个新模块各有一行理由。"""
    on_disk = TRA._agentflow_top_level_modules_on_disk()
    vanished = sorted(name for name in NEW_MODULES if name not in on_disk)
    assert not vanished, (
        f"盘上找不到 {vanished} ⇒ 本判据失去对象（不是'登记是对的'）")
    problems = TRA.agentflow_module_inventory_problems(on_disk)
    assert not problems, "\n".join(problems)
    assert set(on_disk) == set(TRA._AGENTFLOW_TOP_LEVEL_MODULES), (
        "盘上顶层模块与登记表不等："
        f"只在盘上 {sorted(set(on_disk) - set(TRA._AGENTFLOW_TOP_LEVEL_MODULES))} / "
        f"只在表里 {sorted(set(TRA._AGENTFLOW_TOP_LEVEL_MODULES) - set(on_disk))}")
    assert len(on_disk) == len(TRA._AGENTFLOW_TOP_LEVEL_MODULES)
    assert TRA._duplicate_inventory_keys() == [], "登记表里有重复键（字典会静默合并）"


def test_a_dropping_a_registry_row_or_adding_a_file_is_red(monkeypatch) -> None:
    """a 的反真空：三条各删一次 ⇒ 判据点名它；盘上多一个未登记文件 ⇒ 判据点名它。"""
    on_disk = TRA._agentflow_top_level_modules_on_disk()
    full = dict(TRA._AGENTFLOW_TOP_LEVEL_MODULES)
    for name in NEW_MODULES:
        short = {key: value for key, value in full.items() if key != name}
        monkeypatch.setattr(TRA, "_AGENTFLOW_TOP_LEVEL_MODULES", short)
        problems = TRA.agentflow_module_inventory_problems(on_disk)
        assert problems and any(name in one for one in problems), (
            f"删掉 {name} 那一行之后判据没报 ⇒ 这一条钉不住登记表：{problems}")
    monkeypatch.setattr(TRA, "_AGENTFLOW_TOP_LEVEL_MODULES", full)
    problems = TRA.agentflow_module_inventory_problems(list(on_disk) + ["_probe_new.py"])
    assert problems and any("_probe_new.py" in one for one in problems), (
        f"盘上多一个未登记模块没被点名：{problems}")


# ---------------------------------------------------------------- b 读图行数


def _missing_numeric_rows(text: str) -> list[str]:
    """读图里没有"带行数那一格"的新模块（§1 的补表每一行都该带现算行数）。"""
    claimed = {name for name, _lines in RM._big_file_rows(text)}
    return [name for name in NEW_MODULES if name not in claimed]


def test_b_every_numbered_row_in_the_reading_map_equals_the_disk() -> None:
    """b：读图里每一格行数 == 现盘；三个新模块各有一格（行数现算）。"""
    text = MAP.read_text(encoding="utf-8")
    rows = RM._big_file_rows(text)
    assert len(rows) >= 10, f"只解析出 {len(rows)} 行 ⇒ 判据没接上（不是'都对了'）"
    stale = RM._stale_line_counts(text)
    assert not stale, "读图行数过期（改数字，别改判据）：" + "；".join(stale)
    missing = _missing_numeric_rows(text)
    assert not missing, f"这些新模块在读图里没有带行数的一行：{missing}"
    claimed = dict(rows)
    for name in NEW_MODULES:
        actual = len((SRC / name).read_text(encoding="utf-8").splitlines())
        assert claimed[name] == actual, (
            f"{name}：读图写 {claimed[name]} 行、现盘 {actual} 行")


def test_b_a_doctored_number_or_a_missing_row_is_red() -> None:
    """b 的反真空：改坏一个数字 ⇒ 过期被点出；删掉三行里的一行 ⇒ "必须有行"那一半红。"""
    text = MAP.read_text(encoding="utf-8")
    name, claimed = RM._big_file_rows(text)[0]
    doctored = text.replace(f"| `{name}` | {claimed} |", f"| `{name}` | {claimed + 1} |", 1)
    assert doctored != text, f"负控没改到 {name} 那一行 —— 这条负控自己失效了"
    assert RM._stale_line_counts(doctored), "数字被改坏了，判据却一声不吭 ⇒ 它是真空的"

    dropped = "\n".join(
        line for line in text.splitlines()
        if not line.startswith("| `programpaths.py` |"))
    assert dropped != text, "读图里没有 programpaths.py 那一行 ⇒ 负控没有落脚点"
    assert _missing_numeric_rows(dropped) == ["programpaths.py"], (
        "删掉一个模块的行之后，'必须有行'那一半没报 ⇒ 它钉不住新模块的登记")


# ---------------------------------------------------------------- c r5 扫描面


def _surface_rels(tree: pathlib.Path) -> set[str]:
    """扫描面的工作区相对路径集合（判据自己的现算，用来回答"这个文件在不在面上"）。"""
    return {p.relative_to(tree).as_posix() for p in R5._iter_ref_scan_files(tree)}


def test_c_the_scan_surface_keeps_temp_probes_out(tmp_path: pathlib.Path) -> None:
    """c：`temp/` 下的一次性探针不进扫描面 —— 但同一段字节落在仓内必须被报。

    两向都钉：真树里 scan 面没有任何 `temp/` 路径、临时落一份探针也看不见它；
    同一段字节放进一份非 git 夹具树（判据的回退路径 = 整树扫）⇒ 必须报出来。
    """
    tree = pathlib.Path(R5.__file__).resolve().parents[1]
    ws = tree.parent
    surface = _surface_rels(tree)
    assert len(surface) > 1000, f"扫描面只有 {len(surface)} 个文件 ⇒ 判据扫空了"
    assert "src/agentflow/cli.py" in surface, "被跟踪的 src 文件不在扫描面上"
    assert "tests/test_r5_orchestration_cost.py" in surface, (
        "盘上的 tests/ 不在扫描面上（2026-11-22 那条并集口径断了）")
    temp_hits = sorted(rel for rel in surface if rel.split("/")[0] == "temp")
    assert temp_hits == [], f"扫描面里混进了 temp/ 下的文件：{temp_hits[:5]}"

    token = "_surface_probe_cleanup_zzz"
    # 用 %s 拼：本文件自己不能出现"带反引号的假引用"（那会让 r5 那条判据在本文件里红）。
    body = "见 `%s` 与 `%s`。\n" % (token, "temp/never_written_probe_cleanup.py")
    probe = tree / "temp" / "cleanup-reg" / "probe-surface.md"
    probe.parent.mkdir(parents=True, exist_ok=True)
    probe.write_text(body, encoding="utf-8")
    try:
        assert "temp/cleanup-reg/probe-surface.md" not in _surface_rels(tree), (
            "刚落的 temp/ 探针进了扫描面")
        got = R5._scan_ticked_references(tree, ws)
        assert not [x for x in got["dangling"] if token in x], (
            f"temp/ 探针里的死名被报了：{got['dangling']}")
        assert not [x for x in got["missing"] if "never_written_probe_cleanup" in x], (
            f"temp/ 探针里的 temp 引用被报了：{got['missing']}")
        audit = R5._temp_reference_audit(got["ticked_temps"], got["unresolved_temps"],
                                         R5._TEMP_REF_BASELINE, tree)
        assert audit["problems"] == [], (
            f"三档基线被撞到：{audit['problems']}")
        assert audit["unclassified"] == [] and audit["stale"] == []

        fixture = tmp_path / "tree"
        (fixture / "docs").mkdir(parents=True)
        (fixture / "temp").mkdir()
        (fixture / "docs" / "probe.md").write_text(body, encoding="utf-8")
        fallback = R5._scan_ticked_references(fixture, fixture)
        assert [x for x in fallback["dangling"] if token in x], (
            "同一段字节在整树口径下也没被报 ⇒ 本判据证明不了'是位置让它隐形'")
        assert [x for x in fallback["missing"] if "never_written_probe_cleanup" in x]
    finally:
        probe.unlink(missing_ok=True)


def test_c_the_new_modules_add_no_findings_when_they_join_the_surface(
        monkeypatch) -> None:
    """c（下一趟）：三个新模块被跟踪（入库）之后并进扫描面 ⇒ 不多出任何引用缺陷。

    为什么先钉这一条：它们今天是未跟踪文件，`git ls-files` 不列它们；提交那一刻它们会
    突然进入扫描面。若不先量一遍，红会出现在"入库"那一步而不是"写模块"那一步。
    """
    tree = pathlib.Path(R5.__file__).resolve().parents[1]
    ws = tree.parent
    tracked = R5._git_tracked_paths(tree)
    assert tracked is not None, "取不到被跟踪清单（不是 git 仓）⇒ 这条判据没有落脚点"
    extra = [f"src/agentflow/{name}" for name in NEW_MODULES]
    assert all((tree / rel).is_file() for rel in extra), "三个新模块不在盘上"
    monkeypatch.setattr(R5, "_git_tracked_paths", lambda _tree: list(tracked) + extra)
    got = R5._scan_ticked_references(tree, ws)
    assert got["dangling"] == [], (
        f"三个新模块并进扫描面之后多出悬空私有名：{got['dangling']}")
    known_missing = {ref for ref, _why in R5._REF_KNOWN_MISSING_TEST_FILES}
    assert set(got["missing_test_named"]) == known_missing, (
        "点名的 test_*.py 与登记表不符："
        f"多 {sorted(set(got['missing_test_named']) - known_missing)} / "
        f"少 {sorted(known_missing - set(got['missing_test_named']))}")


# ---------------------------------------------------------------- d 死名台账


def _public_scan() -> tuple[list[dict], dict, set[str], dict, dict]:
    """(定义, 逐项引用, 实测死名, 基线, 白名单) —— 全部取自第 5 条判据自己的实现。"""
    defs, refs = CI._real_public_scan()
    measured = CI.measured_dead_public(defs, refs)
    baseline = CI.load_public_dead_baseline(CI.public_dead_baseline_path())
    whitelist = CI.effective_public_whitelist()
    return defs, refs, measured, baseline, whitelist


def test_d_the_dead_name_ledger_equals_the_disk() -> None:
    """d：实测死名集合 == 基线 ∪ 白名单（这就是 clean_invariant 第 5 条的那条断言）。"""
    defs, refs, measured, baseline, whitelist = _public_scan()
    both = sorted(set(baseline) & set(whitelist))
    assert both == [], f"同时进了基线与白名单：{both}"
    listed = set(baseline) | set(whitelist)
    assert measured == listed, (
        "实测与台账不符："
        f"实测有、没登记 {sorted(measured - listed)} / "
        f"登记了、实测没有 {sorted(listed - measured)}")
    problems = CI.public_whitelist_problems(CI.references_by_name(defs, refs), whitelist)
    assert problems == {}, f"白名单与实测不符：{problems}"


def test_d_the_three_names_are_either_registered_or_wired() -> None:
    """d：登记表里的死名逐个查 —— 死的必须在台账里且有处置与理由；接上读者了就必须撤行。"""
    _defs, _refs, measured, baseline, _whitelist = _public_scan()
    for name in DEAD_NAMES:
        row = baseline.get(name)
        if name in measured:
            assert row is not None, (
                f"{name} 生产侧零读者却不在基线里 ⇒ clean_invariant 会红")
            assert str(row.get("action") or "").strip(), f"{name} 没写处置"
            assert str(row.get("why") or "").strip(), f"{name} 没写理由"
        else:
            assert row is None, (
                f"{name} 已经有生产读者了，基线那一行过期（处理掉就撤行）")


def test_d_the_ledger_is_live_in_both_directions() -> None:
    """d 的反真空：撤掉一行 ⇒ 实测多出它；给它一个生产读者 ⇒ 那一行变成过期登记。"""
    defs, refs, measured, baseline, whitelist = _public_scan()
    one = DEAD_NAMES[0]
    assert one in measured and one in baseline, f"{one} 今天不是'死且已登记' ⇒ 负控没有落脚点"

    without = {key: value for key, value in baseline.items() if key != one}
    listed = set(without) | set(whitelist)
    assert sorted(measured - listed) == [one], (
        f"撤掉 {one} 那一行之后判据没点名它：{sorted(measured - listed)}")

    live = {key: dict(value) for key, value in refs.items()}
    key = next(k for k in live if k.endswith("::" + one))
    live[key][CI.REF_PRODUCTION] = 1
    measured_live = CI.measured_dead_public(defs, live)
    assert one not in measured_live, "给了生产读者却仍被算成死名 ⇒ 谓词没读生产读者那一格"
    assert CI.is_public_dead(live[key]) is False
    assert sorted(set(baseline) - measured_live) == [one], (
        f"给了生产读者之后基线那一行该变成过期登记：{sorted(set(baseline) - measured_live)}")
