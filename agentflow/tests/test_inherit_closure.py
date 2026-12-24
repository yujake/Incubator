# -*- coding: utf-8 -*-
"""经验继承判据 ①：引用闭包、未引稿剔除、族内压实映射（真机 `ode-cdc-p346`）。

口径（与本仓 `temp/inherit-survey/REPORT.md` 一致，判据按实数逐条断言）：

- 源工作区全量 907 个文件（去掉 `.miktex` / `__pycache__` / `.pytest_cache`）；
- 被台账引用（含伴随件）57 个，跳过 850 个；
- 手稿 B 8/14、F 10/15、C 3/3、D 2/2、A 0/15、`RESEARCH.md` 0/1、E 旧落点 3/3；
- 重编号 B 3 次 + F 6 次（共 9 次），C/D/E 全等。

反真空：自由文本（`quote_reason` / `tasks.detail`）里的路径不算引用；把它当引用
会少跳（多拷）文件 ⇒ 判据红。

## 源工作区 pin 钉的是哪三格（2026-11-30 BASE-FIX-2）

`readings.total_files` / `readings.total_bytes` 的口径是 `cited_closure` 现算的
:func:`agentflow.inherit_closure._walk_files`：源工作区里除 `IGNORE_DIRS`
（`.miktex` / `__pycache__` / `.pytest_cache` / `.git` / `.inherit-staging`）以外的
全部文件的个数与 `st_size` 求和 —— 不是"被引用那 57 份"的字节。

本判据把这三格一起钉死（`CLOSURE_PIN`）：文件数 / 总字节 / 源 manifest 的 sha256
（:func:`agentflow.inherit_closure.source_manifest_digest`，逐文件 `路径\\0字节数\\0
内容 sha256` 的累积，见该函数的口径）。比只钉总字节更强：改一个字节而长度不变时，
总字节不动、manifest 摘要当场变。

这个值会随源工作区的合法修复而变；改的人必须写明是哪几笔。 本轮的变更逐笔可复算：

- 2026-11-30 `stmt:000039` 两处脏值修复（repairdirty 路）：
  `data/statements.json` 944,408 → 944,814（+406）；
  `data/events.jsonl` 22,932,578 → 22,966,785（+34,207，一笔 upsert + 一笔 commit）。
  合计 +34,613（102,803,552 → 102,838,165）。
- 2026-11-30 程序命名迁移（prog6 路，3 份程序 + 3 份日志改名不改内容）：
  `data/experiments.json` 36,973 → 36,937（-36）、
  `data/statements.json` 944,814 → 944,788（-26）、
  `ARTIFACTS.jsonl` 139,890 → 140,037（+147）、
  `data/events.jsonl` 22,966,785 → 23,060,259（+93,474，三笔迁移事务各 5 upsert + 1 commit）。
  改名本身 0 字节；合计 +93,559（102,838,165 → 102,931,724）。
- 2026-12-02 签形统一（本笔，只改判据口径、不动源工作区一个字节）：
  `out/vsigns/015e6b9a….json` 与 `verifications/pending/015e6b9a….jsonl` 现在按
  被继承稿的稿头签块进闭包（旧实现只认签凭据格，这两份被判"运行时态"）。
  ⇒ 拷贝集 57 → 59、跳过 850 → 848、拷贝字节 5,289,193 → 5,307,727。
  源 manifest 三格（`total_files` / `total_bytes` / `manifest_sha256`）一个数都不变。
- 2026-12-02 多源追加（本笔，同样不动源工作区）：`out/vsigns/issued.json` 不再进拷贝集
  —— 它是派生归档，继承之后由目标从搬过去的侧文件重建（`vsigns.rebuild_index`）；
  按文件复制会在多源追加时让后一个来源的索引覆盖前一个。⇒ 拷贝集 59 → 58、
  跳过 848 → 849、拷贝字节 5,307,727 → 5,303,741（= 减去 issued.json 的 3,986 字节）。
  源 manifest 三格仍一个数都不变。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import inherit as INH
from agentflow import inherit_closure as IC
from agentflow import schema as S

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"

pytestmark = pytest.mark.skipif(
    not SRC.is_dir(),
    reason="本地夹具 projects/ode-cdc-p346 不在盘上（projects/ 为本地、不入库；继承判据依赖该真机项目），本文件跳过（不计 pass）。",
)


#: 源工作区 manifest 的三格 pin（口径见模块 docstring）。改它必须写明是哪几笔修复。
CLOSURE_PIN: dict[str, object] = {
    "total_files": 907,
    "total_bytes": 102_931_724,
    "manifest_sha256": ("3789e1860d8a88591a41bcf7be931d2fda4240ce76a0aa9819b206c5651b47ef"),
}


def _closure():
    return INH.cited_closure(SRC)


def closure_pin_reading(closure: dict, root: pathlib.Path = SRC) -> dict[str, object]:
    """把一条闭包读数折成 pin 的三格（文件数 / 总字节 / manifest 摘要）。"""
    readings = closure["readings"]
    return {
        "total_files": readings["total_files"],
        "total_bytes": readings["total_bytes"],
        "manifest_sha256": IC._source_manifest_digest(root),
    }


def closure_pin_problems(got: dict[str, object],
                         pin: dict[str, object] = CLOSURE_PIN) -> list[str]:
    """三格与 pin 不一致的那些（空列表 = 三格逐格相等；不设容差）。"""
    return [f"{key}: 判据钉 {pin[key]!r}、现值 {got.get(key)!r}"
            for key in pin if got.get(key) != pin[key]]


def _write_mini_workspace(root: pathlib.Path, statements: list[dict]) -> None:
    """只造引用判定要读的七张表（`data/` 之外的东西一个都不需要）。"""
    (root / "data").mkdir(parents=True, exist_ok=True)
    for table in INH.INHERIT_TABLES:
        rows = statements if table == "statements" else []
        (root / "data" / f"{table}.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                       ensure_ascii=False),
            encoding="utf-8")


def test_real_machine_closure_is_59_copied_and_848_skipped():
    """a 真机闭包：拷 59 / 跳 848（±0），逐族实数与勘察报告一致。"""
    closure = _closure()
    assert closure["checked"], closure["problems"]
    r = closure["readings"]
    # 三格 pin：文件数 / 总字节 / 源 manifest 摘要（逐笔变更理由见模块 docstring）。
    assert not closure_pin_problems(closure_pin_reading(closure))
    # 2026-12-06：documents 不再是继承资产 ⇒ 少拷 3 份（D 族 2、G 族 1）
    assert r["copied"] == 52
    assert r["skipped"] == 855
    assert len(closure["files"]) == 52
    assert len(closure["skipped"]) == 855
    assert r["copied_bytes"] == 5_249_746
    by_family = r["by_family"]
    assert (by_family["b-proof"]["on_disk"], by_family["b-proof"]["cited"]) == (14, 8)
    assert (by_family["f-proof"]["on_disk"], by_family["f-proof"]["cited"]) == (15, 10)
    assert (by_family["a-report"]["on_disk"], by_family["a-report"]["cited"]) == (15, 0)
    # analysis_reports 也不继承 ⇒ C 的分析报告不再被引用（仍在盘上，记 uncited）
    assert (by_family["c-analysis"]["on_disk"], by_family["c-analysis"]["cited"]) == (3, 0)
    # documents 不继承 ⇒ D 的研究报告不再被引用（它们仍在盘上，记 uncited）
    assert (by_family["d-research"]["on_disk"], by_family["d-research"]["cited"]) == (2, 0)
    assert len(r["e_num_old_landing"]) == 3
    # 编号闭包在真机上零悬挂（所有 `前缀:号` 都解析到七张表里的行）
    assert r["closure"]["dangling"] == []
    assert r["missing"] == []


def test_real_machine_closure_pin_is_not_vacuous_when_one_byte_changes(tmp_path):
    """a 反真空：同一个字节数下改一个字节 ⇒ 总字节不动、manifest 摘要变 ⇒ pin 红。

    这条钉的正是"把 pin 从单钉总字节改成三格"换来的那一点强度：只钉
    `total_bytes` 时，改一个字符、文件长度不变，判据一声不吭；加上内容摘要之后
    这一种也必须红。两边都核：① 摘要真的变了；② `closure_pin_problems` 真的报它。
    """
    root = tmp_path / "mini"
    _write_mini_workspace(root, [{"stmt_id": "000001", "proof_text": "正文\n"}])
    note = root / "notes" / "probe.txt"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("AAAA\n", encoding="utf-8")
    before_closure = INH.cited_closure(root)
    before = closure_pin_reading(before_closure, root)
    assert not closure_pin_problems(before, before), "夹具前提：三格自己跟自己必须一致"
    # 同长度、改一个字节（最后一个 A → B）
    note.write_text("AAAB\n", encoding="utf-8")
    after_closure = INH.cited_closure(root)
    after = closure_pin_reading(after_closure, root)
    assert after["total_files"] == before["total_files"]
    assert after["total_bytes"] == before["total_bytes"], "夹具前提：长度没变"
    assert after["manifest_sha256"] != before["manifest_sha256"], (
        "改了一个字节而 manifest 摘要没变 ⇒ 摘要只覆盖了路径/长度，反真空是假的")
    problems = closure_pin_problems(after, before)
    assert any("manifest_sha256" in one for one in problems), problems


def test_free_text_paths_are_not_citations(tmp_path):
    """a 反真空：自由文本里的路径不算引用；把它当引用 ⇒ 那份稿会进拷贝集。

    正控：同一份稿写进路径格（`line_range.label`）时确实被拷。
    """
    root = tmp_path / "mini"
    _write_mini_workspace(root, [{
        "stmt_id": "000001",
        "manuscripts": {"1": "manuscripts/F/f-proof-000000.md"},
        "quote_reason": "引文取自 manuscripts/F/f-proof-000001.md（这是叙述，不是引用）",
        "line_range": {"label": "manuscripts/F/f-proof-000002.md"},
    }])
    for rel in ("manuscripts/F/f-proof-000000.md",
                "manuscripts/F/f-proof-000001.md",
                "manuscripts/F/f-proof-000002.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("正文\n", encoding="utf-8")
    closure = INH.cited_closure(root)
    assert closure["checked"], closure["problems"]
    assert "manuscripts/F/f-proof-000000.md" in closure["files"]   # 路径格
    assert "manuscripts/F/f-proof-000002.md" in closure["files"]   # 路径格
    assert "manuscripts/F/f-proof-000001.md" not in closure["files"]  # 自由文本
    skipped = {one["path"]: one for one in closure["skipped"]}
    assert skipped["manuscripts/F/f-proof-000001.md"]["reason"] == "uncited"
    # 反真空：若把自由文本当引用，这一份会从 skipped 里消失 ⇒ 上面两条当场红。
    assert closure["readings"]["copied"] == 2
    assert sum(1 for one in closure["skipped"] if one["reason"] == "uncited") == 1
    assert closure["readings"]["skipped"] == len(closure["skipped"])


def test_uncited_manuscripts_never_enter_the_copy_set():
    """b 未引稿一律不进：B 6 / F 5 / A 30 / RESEARCH.md 1 逐份断言。"""
    closure = _closure()
    files = set(closure["files"])
    skipped = {one["path"] for one in closure["skipped"]}
    b_missing = [f"manuscripts/B/b-proof-{n:06d}.md"
                 for n in (5, 6, 8, 10, 12, 13)]
    f_missing = [f"manuscripts/F/f-proof-{n:06d}.md"
                 for n in (4, 6, 11, 12, 14)]
    a_missing = []
    for n in range(15):
        a_missing.append(f"manuscripts/A/a-report-{n:06d}.md")
        a_missing.append(f"manuscripts/A/a-report-{n:06d}.submitted.md")
    for rel in b_missing + f_missing + a_missing + ["manuscripts/D/RESEARCH.md"]:
        assert rel not in files, f"未引稿进了拷贝集：{rel}"
        assert rel in skipped, f"未引稿没有出现在 skip 清单里：{rel}"
    assert len(b_missing) == 6 and len(f_missing) == 5 and len(a_missing) == 30


def test_allocation_order_is_ascending_per_family_and_per_table():
    """c 领号顺序：同族 / 同表按旧号升序（确定性顺序的唯一来源），跨族互不影响。"""
    closure = _closure()
    order = INH.allocation_order(closure)
    assert order["checked"]
    assert order["families"]["b-proof"] == [
        "000000", "000001", "000002", "000003", "000004",
        "000007", "000009", "000011"]
    assert order["families"]["f-proof"] == [
        "000000", "000001", "000002", "000003", "000005",
        "000007", "000008", "000009", "000010", "000013"]
    assert order["families"]["e-num"] == ["000000", "000001", "000002"]
    assert order["tables"]["statements"][0][0] == "000000"
    assert [old for old, _row in order["tables"]["statements"]] == [
        f"{n:06d}" for n in range(385)]
    # 反真空：B 的顺序不因 F 的存在而改（同一族内与其它族无关）
    assert order["families"]["b-proof"][-1] == "000011"


def test_allocation_order_covers_every_numbered_entity():
    """a/f 七类带号实体都在顺序表里（不是只排手稿）。"""
    order = INH.allocation_order(_closure())
    assert set(order["tables"]) == set(INH.ID_TABLES)
    assert set(INH.ID_TABLES) == set(INH.INHERIT_TABLES)
    for table in INH.ID_TABLES:
        olds = [old for old, _row in order["tables"][table]]
        assert olds == sorted(olds), table
    # 文献两篇（源编号 000000/000001）；E 的旧落点落在 e-num 族里
    assert [old for old, _row in order["tables"]["literature"]] == ["000000", "000001"]
    assert (order["manuscripts"]["e-num"]["000000"]
            == "work/E/e-num-000000.md")
