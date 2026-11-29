# -*- coding: utf-8 -*-
"""工作区目录与文件名的三级规范（DIR-SPEC）：A 系统固定 / B 系统生成名 / C 有限自由。

## 这一条守的是什么

业主口径（2026-11-25）：「你要看这些文件夹命名是不是系统定好的，还是随便起的，要钉住一套
规范，只允许少量自由发挥。」

`wellformed/naming.py` 把盘上那些名字分成三档，`docs/WORKSPACE-LAYOUT.md` 是规范正文。
本文件守四件事：

- 「分得开」：系统固定的那一格被改名 ⇒ `error`；系统不认识的自由发挥 ⇒ `warning`；
  干净的树 ⇒ 一条都没有。三档不许折平（`warning` 也翻 `malformed`，但与 `error` 分列）；
- 「自由档要真的自由」：`code/exp/<任意名>.py` 必须 `ok` —— 只钉目录与层级，不钉题目；
- 「自由不许越层」：`code/<目录>/<目录>/<目录>/x.py` 必须报 —— 否则"规范"退化成"随便建树"；
- 「反真空」：把检查器摘掉，②③ 必须变回 `ok` —— 否则"红"来自别的规则顺手抓的，
  不是来自这一档分类。

## 判据表

| 判据 | 它要证明的事 |
|---|---|
| c1 干净树 | 一份规规矩矩的工作区 ⇒ `ok`、0 warning、0 error（正控） |
| c2 `out/foo/` | 未知 `out/` 子目录 ⇒ `warning`（不是 `error`：它是"没归属"，不是"顶替了固定格"） |
| c3 `REPORT.md` 改名 | A 类固定文件被改名 ⇒ `error`、整类 `malformed`、退出码 1 |
| c4 `code/exp/<任意名>.py` | C 类自由档真的自由（钉的是目录与层级，不是题目） |
| c5 `code/a/b/c.py` | C 类越层 ⇒ `error`（自由不许新建层级） |
| c6 反真空（规则） | 把 `workspace_layout.names` 打桩掉 ⇒ c2 的 warning 与 c3 的 error 同时变 `ok` |
| c7 反真空（分类器） | 把 `naming_of` 打桩成恒 `OK` ⇒ 整棵树一条都不报 |
| c8 B 类名字 | `out/vsigns/not-a-sha.json` ⇒ `error`（B 类不许换成别的名字） |
| c9 草稿本 | `notes/<角色>[-<实例>].md` 合规、`notes/probe.md` 不合规（C 类里最窄的一档） |
| c10 草稿区层级 | `work/A/sub/x.md` ⇒ `error`（`work/<角色>/` 只一层） |
| c11 历史名 | `-vN` 后缀 ⇒ `legacy` 读数、不翻 `malformed`（读得通、新写不产出） |
| c12 文档与表一致 | `docs/WORKSPACE-LAYOUT.md` 里必须逐字出现 A 类的每个顶层目录与 `out/` 子系统 |
| c13 与 init 白名单一致 | `store._WORKSPACE_ROOT_ENTRIES` 的每一项都必须在本规范的 A 类里 |
| c14 手稿形态跟族名同源 | `MANUSCRIPT_PATTERNS` 与 `manuscriptfamily.relpath` 对同一族/号给同一个名字 |
| c15 真机（两个 demo） | `demo/lp-ball-22` 与 `demo/sylow-4` 上没有一条 `error`；`library/<6位号>/` 新形态 `ok` |

## 为什么 c3 与 c4/c5 必须成对

只钉 c3（"固定格不许动"）的话，一个"什么名字都报"的检查器也能绿；只钉 c4（"自由档要自由"）
的话，一个"什么都不报"的检查器也能绿。两条一起才把"钉住固定的、放开自由的、卡住层级"这
三件事同时钉住。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
#: 两个 demo 工作区在仓库根的 `demo/` 下（交付物在 `agentflow/` 子目录里）。
DEMO_ROOT = REPO.parent / "demo"
_SRC = REPO / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import wellformed as WF  # noqa: E402
from agentflow import manuscriptfamily as MFAM  # noqa: E402
from agentflow import store as ST  # noqa: E402
from agentflow.wellformed import naming as NAM  # noqa: E402

#: 一份合法的 sha256（`out/vsigns/<sha>.json` 用）。
SHA = "a" * 64

#: 干净树：每个子系统各一份合法产物（覆盖 A/B 两档的常见形态）。
CLEAN_PATHS: tuple[str, ...] = (
    "data/statements.json",
    "data/events.jsonl",
    "library/000001/paper.pdf",
    "manuscripts/F/f-proof-000001.md",
    "work/A/lit-r-000001.md",
    "work/handoffs.jsonl",
    "notes/F.md",
    "code/exp/check.py",
    "out/clock/state.json",
    "out/report/REPORT.md",
    "out/package/main.tex",
    "out/steps/t-000001.jsonl",
    "out/secretary/B-t-000001.jsonl",
    "out/roster/t-000001-retired.jsonl",
    f"out/vsigns/{SHA}.json",
    "verifications/000001.jsonl",
    "verifications/reviews/v-review-000001.md",
    "doc-signatures/000001-aaaaaaaaaaaaaaaa-001.json",
    "sessions/2026-11-25.jsonl",
    "runs/V-20261125-000001-001.json",
    "index/run-index.json",
    "reference/SEED-README.md",
    "ARTIFACTS.jsonl",
    "budget.json",
    "AGENT-PROFILES.md",
)


def _touch(root: pathlib.Path, *rels: str) -> None:
    """按给定的相对路径落一份小文件（建好父目录）。"""
    for rel in rels:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# 一份产物\n", encoding="utf-8")


def _clean_ws(tmp_path: pathlib.Path) -> pathlib.Path:
    """一份每个子系统都合规范的极小工作区。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    _touch(root, *CLEAN_PATHS)
    return root


def _codes(result: WF.CheckResult) -> list[tuple[str, str]]:
    """`(severity, code)` 逐条（给断言里的失败信息用）。"""
    return [(f.severity, f.code) for f in result.findings]


# ============================================================ c1：干净树

def test_c1_a_clean_tree_is_ok_with_no_finding(tmp_path: pathlib.Path) -> None:
    """c1：干净工作区 ⇒ `ok`、0 warning、0 error（正控）。"""
    root = _clean_ws(tmp_path)
    res = WF.check_kind(NAM.KIND, root)
    assert res.state == WF.OK, _codes(res)
    assert res.findings == [], [f.as_dict() for f in res.findings]
    counts = NAM._counts_of(root)
    assert counts["ok"] > 0, counts
    assert counts["warning"] == 0 and counts["error"] == 0, counts
    # 顺带读数：整棵树各档多少条也要出现在 `notes` 里（否则"查过多少条"要另算一份）。
    assert any("warning=0" in one and "error=0" in one for one in res.notes), res.notes


# ============================================================ c2：未知 out/ 子目录

def test_c2_an_unknown_out_subdir_is_a_warning_not_an_error(
        tmp_path: pathlib.Path) -> None:
    """c2：`out/foo/` ⇒ `warning`（系统不认识，但不是"顶替了固定格"）。

    为什么必须是 `warning` 而不是 `error`：`out/foo/` 是"多了一样东西"，而 `error` 留给
    "系统按固定的名字找它、找不到"（c3）。两者折平之后，读者分不出"该删"与"该登记"。
    """
    root = _clean_ws(tmp_path)
    _touch(root, "out/foo/x.json")
    res = WF.check_kind(NAM.KIND, root)
    assert res.state == WF.MALFORMED
    assert [(f.severity, f.code, f.where) for f in res.findings] == [
        ("warning", "naming_unknown_out_dir", "out/foo")], _codes(res)
    assert WF.check_workspace(root, [NAM.KIND]).exit_code == WF.EXIT_MALFORMED == 1


# ============================================================ c3：A 类被改名

def test_c3_renaming_the_fixed_report_file_is_an_error(tmp_path: pathlib.Path) -> None:
    """c3：把 `out/report/REPORT.md` 改成 `REPORT-1.md` ⇒ `error`（A 类被顶替）。"""
    root = _clean_ws(tmp_path)
    (root / "out" / "report" / "REPORT.md").unlink()
    _touch(root, "out/report/REPORT-1.md")
    res = WF.check_kind(NAM.KIND, root)
    assert res.state == WF.MALFORMED
    assert [(f.severity, f.code, f.where) for f in res.findings] == [
        ("error", "naming_unknown_name", "out/report/REPORT-1.md")], _codes(res)
    assert "REPORT.md" in res.findings[0].detail, res.findings[0].detail


# ============================================================ c4：自由档真的自由

def test_c4_any_basename_under_code_exp_is_fine(tmp_path: pathlib.Path) -> None:
    """c4：`code/exp/<任意名>.py` ⇒ `ok`（C 类只钉目录与层级，不钉题目）。

    用中文名与奇怪但合法的字符各来一份：自由档不许变成"只能叫那几种名字"。
    """
    root = _clean_ws(tmp_path)
    _touch(root, "code/exp/任意名.py", "code/exp/lpsec_validate_v2.py",
           "code/formal/000004.lean", "code/formal/000004.steps.jsonl",
           "code/top_level.py")
    res = WF.check_kind(NAM.KIND, root)
    assert res.state == WF.OK, _codes(res)


# ============================================================ c5：自由不许越层

def test_c5_a_deeper_code_tree_is_an_error(tmp_path: pathlib.Path) -> None:
    """c5：`code/随便/深/层.py` ⇒ `error`（自由不许新建层级）。"""
    root = _clean_ws(tmp_path)
    _touch(root, "code/a/b/c.py")
    res = WF.check_kind(NAM.KIND, root)
    assert res.state == WF.MALFORMED
    assert [(f.severity, f.code) for f in res.findings] == [
        ("error", "naming_c_too_deep")], _codes(res)


# ============================================================ c6/c7：反真空

def test_c6_stubbing_the_rule_turns_both_warning_and_error_ok(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """c6：把 `workspace_layout.names` 打桩掉 ⇒ c2 的 warning 与 c3 的 error 一起变 `ok`。

    先断言没打桩时两种档位都在，再打桩断言全空 —— 这样"红"的来源精确地是这一条规则。
    """
    root = _clean_ws(tmp_path)
    (root / "out" / "report" / "REPORT.md").unlink()
    _touch(root, "out/foo/x.json", "out/report/REPORT-1.md")
    before = WF.check_kind(NAM.KIND, root)
    assert {f.severity for f in before.findings} == {"warning", "error"}, _codes(before)

    monkeypatch.setitem(WF.RULES[NAM.KIND], "names", lambda ctx: [])
    after = WF.check_kind(NAM.KIND, root)
    assert after.findings == [], [f.as_dict() for f in after.findings]
    assert after.state == WF.OK, after.state


def test_c7_stubbing_the_classifier_empties_the_reading(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """c7：把分类器打桩成恒 `OK` ⇒ 整棵树一条都不报（红的来源是 `naming_of` 那张表）。"""
    root = _clean_ws(tmp_path)
    _touch(root, "out/foo/x.json", "datas/x.json")
    assert WF.check_kind(NAM.KIND, root).findings, "夹具本身没有可报的形态"

    monkeypatch.setattr(NAM, "naming_of", lambda rel, **kw: NAM.OK)
    after = WF.check_kind(NAM.KIND, root)
    assert after.findings == [], [f.as_dict() for f in after.findings]
    assert after.state == WF.OK


# ============================================================ c8：B 类名字

def test_c8_a_wrong_name_in_a_generated_dir_is_an_error(tmp_path: pathlib.Path) -> None:
    """c8：`out/vsigns/not-a-sha.json` ⇒ `error`（B 类只认 `<64位 sha>.json`）。"""
    root = _clean_ws(tmp_path)
    _touch(root, "out/vsigns/not-a-sha.json")
    res = WF.check_kind(NAM.KIND, root)
    assert [(f.severity, f.code, f.where) for f in res.findings] == [
        ("error", "naming_unknown_name", "out/vsigns/not-a-sha.json")], _codes(res)


# ============================================================ c9：草稿本

def test_c9_notes_are_role_prefixed_but_the_label_is_free(tmp_path: pathlib.Path) -> None:
    """c9：`notes/<角色>[-<实例>].md` 合规；`notes/probe.md` 不合规（前缀必须是角色）。"""
    root = _clean_ws(tmp_path)
    _touch(root, "notes/A-A1.md", "notes/A-probe-a-1.md", "notes/B-B-digest1.md")
    assert WF.check_kind(NAM.KIND, root).findings == []

    _touch(root, "notes/probe.md")
    res = WF.check_kind(NAM.KIND, root)
    assert [(f.severity, f.code, f.where) for f in res.findings] == [
        ("error", "naming_c_bad_pattern", "notes/probe.md")], _codes(res)


# ============================================================ c10：草稿区层级

def test_c10_the_work_dir_takes_one_level_only(tmp_path: pathlib.Path) -> None:
    """c10：`work/A/sub/x.md` ⇒ `error`（`work/<角色>/` 只一层，草稿摊平放）。"""
    root = _clean_ws(tmp_path)
    _touch(root, "work/A/sub/x.md")
    res = WF.check_kind(NAM.KIND, root)
    assert [(f.severity, f.code, f.where) for f in res.findings] == [
        ("error", "naming_c_too_deep", "work/A/sub")], _codes(res)


# ============================================================ c11：历史名

def test_c11_the_legacy_suffix_is_a_reading_not_a_malformation(
        tmp_path: pathlib.Path) -> None:
    """c11：`manuscripts/F/f-proof-000001-v2.md` ⇒ `legacy` 读数、不翻 `malformed`。

    `manuscriptfamily` 认 `-vN` 是历史名：读得通、可列出、不可签。把它判 `error` 会让
    真实老盘整片变红；判 `ok` 又看不出"新写不产出"。所以它是 `legacy` 一档。
    """
    root = _clean_ws(tmp_path)
    _touch(root, "manuscripts/F/f-proof-000001-v2.md")
    res = WF.check_kind(NAM.KIND, root)
    assert [(f.severity, f.code) for f in res.findings] == [
        ("legacy", "naming_legacy_suffix")], _codes(res)
    assert res.state == WF.OK, "legacy 不该翻 malformed"
    assert "不可签" in res.findings[0].detail, res.findings[0].detail


# ============================================================ c12：文档与表一致

def test_c12_the_doc_names_every_fixed_dir(tmp_path: pathlib.Path) -> None:
    """c12：规范正文必须逐字出现 A 类的每个顶层目录与 `out/` 子系统。

    "表在代码里、文档在别处"时，两份早晚漂；漂了没有人会红。所以文档里认不出的名字，
    这一条就红 —— 处置是补文档或改表，不是放宽这一条。
    """
    doc = REPO / "docs" / "WORKSPACE-LAYOUT.md"
    assert doc.is_file(), f"规范正文不在盘上：{doc}"
    text = doc.read_text(encoding="utf-8")
    missing = [name for name in NAM.A_TOP_DIRS if f"`{name}/`" not in text]
    missing += [f"out/{name}/" for name in NAM.OUT_DIRS
                if f"`out/{name}/`" not in text]
    missing += [name for name in NAM.ROOT_FILES if f"`{name}`" not in text]
    assert not missing, f"规范正文里认不出这些 A 类名字：{missing}"


# ============================================================ c13：与 init 白名单一致

def test_c13_the_root_table_covers_the_init_whitelist() -> None:
    """c13：`store._WORKSPACE_ROOT_ENTRIES` 的每一项都必须在 A 类里。

    两处不是同一件事（init 守卫 vs 命名规范），但"init 认为是框架自己的目录"而"命名规范
    认为它不归我们"是直接矛盾 —— 这一条把矛盾挡在提交前。
    """
    missing = sorted(name for name in ST._WORKSPACE_ROOT_ENTRIES
                     if name not in NAM.A_TOP_DIRS and name not in NAM.ROOT_FILES)
    assert not missing, f"init 白名单里有、命名规范里没有：{missing}"


# ============================================================ c14：与族名同源

def test_c14_the_manuscript_patterns_follow_the_primary_source() -> None:
    """c14：`MANUSCRIPT_PATTERNS` 与 `manuscriptfamily.relpath` 对同一族/号给同一个名字。

    手稿名的真身在 `manuscriptfamily`（写侧拼名、读侧认名都读它）；本模块的是它的读侧
    镜像。镜像漂了（例如族目录改名）这一条就红 —— 不许两份各说各话。
    """
    for family, role in (("b-proof", "B"), ("f-proof", "F"), ("e-proof", "E")):
        for mid in ("000001", "000042", "999999"):
            rel = MFAM.relpath(family, mid)
            name = rel.rsplit("/", 1)[-1]
            assert NAM.MANUSCRIPT_PATTERNS[role].fullmatch(name), (family, rel)
    # D 的两种名字（跨趟 `RESEARCH.md` 与逐问题 `<问题号>-research.md`）各认一份。
    assert NAM.MANUSCRIPT_PATTERNS["D"].fullmatch("RESEARCH.md")
    assert NAM.MANUSCRIPT_PATTERNS["D"].fullmatch("000000-research.md")
    assert NAM.MANUSCRIPT_PATTERNS["G"].fullmatch("000001.md")


# ============================================================ c15：真机两个 demo

@pytest.mark.parametrize("demo", ["demo/lp-ball-22", "demo/sylow-4"])
def test_c15_a_real_demo_has_no_naming_error(demo: str) -> None:
    """c15：两个 demo 上一条 `error` 都没有（warning 允许：工具链缓存）。

    `demo/lp-ball-22` 的 `library/` 是 2026-11-25 重打包后的 `<6位号>/<名>` 二十五份 ——
    新形态必须判 `ok`；`demo/sylow-4` 的 `library/` 还是扁平落点（历史形态），也必须
    `ok`（那一档的宽严归 `wellformed/literature.py`，不归本层）。
    """
    root = DEMO_ROOT / demo.rsplit("/", 1)[-1]
    if not root.is_dir():
        pytest.skip(f"{demo} 不在盘上")
    res = WF.check_kind(NAM.KIND, root)
    errors = [f.as_dict() for f in res.findings if f.severity == "error"]
    assert errors == [], errors
    counts = NAM._counts_of(root)
    assert counts["ok"] > 100, counts
