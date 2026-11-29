# -*- coding: utf-8 -*-
"""D-DIR 的 J6 判据：D 的研究稿落点 == `manuscripts/D/`（教法 == 实现）。

## 现场（2026-11-22 DOCALIGN-APPLY）

业主裁定：D 的研究稿（`RESEARCH.md`、`<qid>-research.md`）是交付正文（G 的论文要
引它）⇒ `manuscripts/D/`；过程笔记才是 `work/D/`。写侧先改对了
（`agent_d.REPORTS_SUBDIR_DEFAULT == "manuscripts/D"`），但族表的映射
（`manuscriptfamily.RESEARCH_DIR`）与读侧（`depsection.D_REPORT_DIR` /
`d_report_paths` / `read_carried_manuscript`）仍写 `manuscripts/G/`：
"文档说 D、产出函数写 G"，J6 不成立。

## 判据（先绿 + 反真空）

- a：族表的映射就是 `manuscripts/D`，读侧常量跟着它（一处真身，不各写一份）。
- b：写侧缺省（`agent_d`）与族表同一值 —— 写者、读侧、族表三者同口径。
- c：把真函数喂进真工作区 —— 写者 `AgentD.write_report` 的产出入径在
  `manuscripts/D/`；读侧 `d_report_paths` 产出 `manuscripts/D/<...>`，
  `read_carried_manuscript` 从 `manuscripts/D/` 读到 D 的携带单。
- d：旧布局 `manuscripts/G/RESEARCH.md` 不会被读（不回退），但读数必须点名它
  （`legacy_reports` + `why` 说「旧布局不再支持」）—— 静默读成"没有报告"比报错坏。
- e（反真空）：把写者缺省 / 读侧目录常量改回 `manuscripts/G` ⇒ c 的断言各自必红。
"""
from __future__ import annotations

import hashlib
import pathlib

import pytest

from agentflow import depsection as DS
from agentflow import manuscriptfamily as MF

F_REL = "manuscripts/F/f-proof-000000.md"
F_TEXT = "# F 的证明手稿：甲\n\n## 命题\n\n甲。\n\n## 证明\n\n1. 由定义，甲。\n"


def _ws(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "ws"
    root.mkdir(parents=True)
    return root


def _write(root: pathlib.Path, rel: str, text: str) -> pathlib.Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _carried_body(root: pathlib.Path) -> str:
    """一份带携带单的 D 研究报告（F 的稿是真文件，sha 现算）。"""
    f = _write(root, F_REL, F_TEXT)
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    rows = [{"statement_id": "000000", "path": F_REL, "sha256": sha}]
    return "# D 的研究报告\n\n" + DS.render_carried_section(rows)


# ------------------------------------------------------------------ a 族表 / 读侧
def test_a_the_table_mapping_is_manuscripts_d() -> None:
    """a：族表那格就是 `manuscripts/D`；读侧常量跟着它（不是第二份字面量）。"""
    assert MF.RESEARCH_DIR == "manuscripts/D", MF.RESEARCH_DIR
    assert MF.LEGACY_RESEARCH_DIR == "manuscripts/G", MF.LEGACY_RESEARCH_DIR
    assert DS.D_REPORT_DIR == MF.RESEARCH_DIR, DS.D_REPORT_DIR
    assert DS.D_REPORT_DIR_LEGACY == MF.LEGACY_RESEARCH_DIR, DS.D_REPORT_DIR_LEGACY
    assert DS.D_REPORT_DIRS_LEGACY == ("manuscripts/G", "reports"), DS.D_REPORT_DIRS_LEGACY


def test_b_the_writer_default_and_the_table_agree() -> None:
    """b：写者缺省与族表同一值（写者、读侧、族表三者同口径）。"""
    from agentflow.agent_d import REPORTS_SUBDIR_DEFAULT

    assert REPORTS_SUBDIR_DEFAULT == MF.RESEARCH_DIR, REPORTS_SUBDIR_DEFAULT


# ------------------------------------------------------------------ c 真函数
def test_c1_the_real_writer_lands_under_manuscripts_d(tmp_path: pathlib.Path) -> None:
    """c1：写者 `AgentD.write_report` 的产出路径在 `manuscripts/D/`（不是 G）。"""
    from agentflow.agent_d import AgentD
    from agentflow.store import Store

    st = Store(tmp_path / "w")
    st.init()
    written = pathlib.Path(str(AgentD(st).write_report())).resolve()
    rel = written.relative_to(pathlib.Path(st.root).resolve()).as_posix()
    assert rel.startswith("manuscripts/D/"), rel
    assert written.is_file(), written


def test_c2_the_reader_produces_paths_under_manuscripts_d(
        tmp_path: pathlib.Path) -> None:
    """c2：`d_report_paths` 的产出表与 `read_carried_manuscript` 的读入都在 D。"""
    root = _ws(tmp_path)
    _write(root, "manuscripts/D/RESEARCH.md", "# D 的研究报告\n")
    _write(root, "manuscripts/D/000001-research.md", "# 问题 1 的工作稿\n")
    # 同一份名字也在旧目录里放一份：它不许进产出表（旧布局不读）。
    _write(root, "manuscripts/G/RESEARCH.md", "# 旧布局\n")

    assert DS.d_report_paths(root) == [
        "manuscripts/D/RESEARCH.md", "manuscripts/D/000001-research.md"]

    _write(root, "manuscripts/D/000002-research.md", _carried_body(root))
    got = DS.read_carried_manuscript(root, statement_ids=["000000"])
    assert got.get("source") == DS.SOURCE_CARRIED, got
    assert got.get("carried_by") == "manuscripts/D/000002-research.md", got
    assert got.get("path") == F_REL, got
    assert str(got.get("text") or "") == (root / F_REL).read_bytes().decode("utf-8"), got


# ------------------------------------------------------------------ d 旧布局：只报不读
def test_d_the_old_layout_is_reported_not_read(tmp_path: pathlib.Path) -> None:
    """d：只有两代旧落点 `manuscripts/G/` 与 `reports/` ⇒ 不回退去读，但读数点名它们。"""
    root = _ws(tmp_path)
    _write(root, "manuscripts/G/RESEARCH.md", _carried_body(root))
    _write(root, "reports/000007-research.md", "# 更早布局的工作稿\n")

    assert DS.d_report_paths(root) == [], "旧布局的文件进了新落点的产出表"
    got = DS.read_carried_manuscript(root, statement_ids=["000000"])
    assert got.get("source") == DS.SOURCE_NONE, got
    assert got.get("legacy_reports") == [
        "manuscripts/G/RESEARCH.md", "reports/000007-research.md"], got
    why = str(got.get("why") or "")
    assert "旧布局不再支持" in why, why
    assert "manuscripts/G/RESEARCH.md" in why, why
    assert "reports/000007-research.md" in why, why


# ------------------------------------------------------------------ e 反真空
def test_e1_flipping_the_writer_default_back_to_g_turns_c1_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e1（对 c1）：写者缺省改回 `manuscripts/G` ⇒ 产出路径不再是 D。"""
    from agentflow.agent_d import AgentD
    from agentflow.agent_d import core as D_CORE
    from agentflow.store import Store

    std = Store(tmp_path / "d")
    std.init()
    rel = pathlib.Path(str(AgentD(std).write_report())).resolve().relative_to(
        pathlib.Path(std.root).resolve()).as_posix()
    assert rel.startswith("manuscripts/D/"), rel          # 先绿

    monkeypatch.setattr(D_CORE, "REPORTS_SUBDIR_DEFAULT", "manuscripts/G")
    stg = Store(tmp_path / "g")
    stg.init()
    rel_g = pathlib.Path(str(AgentD(stg).write_report())).resolve().relative_to(
        pathlib.Path(stg.root).resolve()).as_posix()
    assert not rel_g.startswith("manuscripts/D/"), rel_g  # 必红（旧值真的会落回 G）
    assert rel_g.startswith("manuscripts/G/"), rel_g


def test_e2_flipping_the_reader_dir_back_to_g_turns_c2_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e2（对 c2）：读侧目录常量改回 `manuscripts/G` ⇒ D 的报告看不见（产出表为空）。"""
    root = _ws(tmp_path)
    _write(root, "manuscripts/D/RESEARCH.md", "# D 的研究报告\n")
    assert "manuscripts/D/RESEARCH.md" in DS.d_report_paths(root)   # 先绿

    monkeypatch.setattr(DS, "D_REPORT_DIR", "manuscripts/G")
    assert DS.d_report_paths(root) == []                            # 必红
    assert "manuscripts/D/RESEARCH.md" not in DS.d_report_paths(root)
