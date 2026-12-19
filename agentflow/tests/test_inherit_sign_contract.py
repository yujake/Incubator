# -*- coding: utf-8 -*-
"""经验继承判据 ④：签形统一、闭包补全、documents/论文包三态、干跑读数。

口径来自 2026-12-02 的继承取证（`temp/forensic-inherit/REPORT.md`）与业主的
「最后一次真机」裁定。三处已钉死的继承缺陷：

- 签形认漏：旧 `inherit_closure` 只把 `verifications/pending/<sha>.jsonl` 认成
  签凭据，9 条记 `verifications/<命题号>.jsonl#v-xxxx` 的命题 ⇒ 侧文件被丢
  （p3 实测：28 份侧文件 vs 38 行索引、10 条 `proof_sign_file_missing`、
  `manuscript_assets.signed` 31 vs 真值 21）；
- 闭包漏稿：`manuscripts/D/RESEARCH.md` 被 11 条命题提 19 次，却因为引用写在
  `line_range.label` 的自由文本里，整份没进闭包；
- documents 假绿：继承来的 `paper accepted` 与不存在的 `out/package` 并存，
  `paper_package` 读成 `ok`。

本文件按 a–h 八条判据逐条钉；每一条都带反真空（把判据改回去 ⇒ 当场红）。
"""
from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_closure as IC
from agentflow import inherit_land as IL
from agentflow import schema as S
from agentflow import vsigns as VS
from agentflow.wellformed import check_kind

REPO = pathlib.Path(__file__).resolve().parents[2]
P2 = REPO / "projects" / "paper-rewrite-2"
P3 = REPO / "projects" / "paper-rewrite-3"


def _require(project: pathlib.Path) -> pathlib.Path:
    if not project.is_dir():
        pytest.skip(f"{project.name} 不在盘上")
    return project


# ---------------------------------------------------------------- 夹具


@pytest.fixture(scope="module")
def inherited_p2(tmp_path_factory):
    """p2 ⇒ 一个新目录的真继承（只写临时工作区，p2 只读）。"""
    source = _require(P2)
    target = tmp_path_factory.mktemp("inherit-sign-contract") / "ws"
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got["problems"]
    return target, got


def _write_tables(root: pathlib.Path, statements: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    for table in INH.INHERIT_TABLES:
        rows = statements if table == "statements" else []
        (root / "data" / f"{table}.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                       ensure_ascii=False),
            encoding="utf-8")


def _sha(letter: str = "a") -> str:
    return letter * 64


def _sign_side_files(root: pathlib.Path) -> set[str]:
    return {path.stem for path in (root / "out" / "vsigns").glob("*.json")
            if path.name != "issued.json"}


# ============================================================ a 签侧文件数 == issued 行数


def test_a_after_inherit_side_files_equal_issued_rows(inherited_p2):
    """a 继承 p2 ⇒ 25 份侧文件 / 25 行索引（不许有幽灵行）。

    2026-12-02 的筛选：p2 的 29 条命题里只继承 23 条（13 条有真 V 签 + 10 条概念），
    被拒命题自己的稿与签不跟来 ⇒ 侧文件从 31 降到 25。两种签形仍然各认过至少 1 条，
    9 条 `verifications/<命题号>.jsonl#v-xxxx` 的 sha 全部解析成功、无一未决。
    """
    target, got = inherited_p2
    sides = _sign_side_files(target)
    issued = json.loads((target / "out/vsigns/issued.json").read_text(encoding="utf-8"))
    rows = issued["signs"]
    assert len(sides) == 25, sorted(sides)
    assert len(rows) == 25, [row.get("artifact_sha") for row in rows]
    assert {str(row.get("artifact_sha") or "") for row in rows} == sides
    readings = got["readings"]["closure"]["sign_credentials"]
    assert readings["forms"]["statement"] >= 9, readings
    assert readings["forms"]["pending"] >= 1, readings
    assert readings["unresolved"] == [], readings
    assert readings["side_files"] == 25, readings


def test_a_p3_ghosts_are_dropped_instead_of_kept():
    """a（存量对照）p3 的 38 行索引里 10 行没有侧文件 ⇒ 新继承只留 28 行（28/28）。

    这是"不许 10 行幽灵"的另一端：存量 p3 的册子补不齐那 10 份签（源 p3 里没有），
    那就把索引里的幽灵行丢掉 —— 28/28 与 38/38 都是自洽，28/38 不是。
    """
    source = _require(P3)
    closure = INH.cited_closure(source)
    assert closure["checked"], closure["problems"]
    side_rels = {rel for rel in closure["files"]
                 if rel.startswith("out/vsigns/") and rel != "out/vsigns/issued.json"}
    assert len(side_rels) == 28
    copied = {rel: pathlib.Path(rel).stem for rel in closure["files"]}
    out = json.loads(IL._issued_bytes(source / "out/vsigns/issued.json", {}, {}, copied, []))
    assert len(out["signs"]) == 28, [row.get("artifact_sha") for row in out["signs"]]
    seen = {str(row.get("artifact_sha") or "") for row in out["signs"]}
    assert seen == {pathlib.Path(rel).stem for rel in side_rels}
    # 源 p3 是只读样本：这一条一个字节都没写。
    raw = json.loads((source / "out/vsigns/issued.json").read_text(encoding="utf-8"))
    assert len(raw["signs"]) == 38


# ============================================================ b 10 份丢签的稿不再报 error


def test_b_every_header_signed_manuscript_has_its_side_file(inherited_p2):
    """b 稿头写"已签"的每一份稿，盘上都有同名侧文件（`proof_sign_file_missing` 0 条）。

    这一条是签形统一那笔的落点：稿头签块是渲染视图，侧文件才是凭据。2026-12-02 的
    筛选之后只有 23 条命题、25 份稿进来（被拒命题的稿不在目标里），这里按
    「目标盘上现有的稿」逐份核，不钉源里的绝对份数。
    """
    target, _got = inherited_p2
    result = check_kind("proof_reports", target)
    missing = [f for f in result.findings if f.code == "proof_sign_file_missing"]
    assert missing == [], [f.as_dict() for f in missing]
    assert result.state == "ok", (result.state, result.reasons)
    sides = _sign_side_files(target)
    signed_headers = 0
    wanted: set[str] = set()
    for path in sorted((target / "manuscripts").rglob("*.md")):
        rel = path.relative_to(target).as_posix()
        reading = VS.manuscript_sign_reading(path.read_text(encoding="utf-8"),
                                             manuscript_path=rel)
        if not reading.get("signed"):
            continue
        signed_headers += 1
        wanted.add(str(reading["proof_sha256"]))
        assert reading["proof_sha256"] in sides, (rel, reading["proof_sha256"])
    # 2026-12-19 证明路径过滤：只搬自己已签的路径；一份只靠别的副本签
    # （signed_other_copy）的历史稿不进目标 ⇒ 稿头自称已签的份数 25 → 24。
    # 侧文件仍按正文 sha 收（同一正文的签仍被已签路径用到），仍是 25。
    assert signed_headers == 24, signed_headers
    # 反真空：删掉这些侧文件 ⇒ 同一份稿立刻报 error（不是这条判据的空话）
    scratch = target.parent / "no-sides"
    if scratch.exists():
        shutil.rmtree(scratch)
    shutil.copytree(target, scratch)
    for sha in sorted(wanted):
        (scratch / "out/vsigns" / f"{sha}.json").unlink()
    bad = check_kind("proof_reports", scratch)
    assert len([f for f in bad.findings if f.code == "proof_sign_file_missing"]) \
        == len(wanted)
    shutil.rmtree(scratch)


# ============================================================ c 开局 signed == 侧文件份数


def test_c_manuscript_assets_signed_counts_only_side_file_backed(inherited_p2, tmp_path):
    """c M 开局 `manuscript_assets.signed` 数的是「侧文件」，不是稿头自称的那一行。

    复现方式：拿继承后的稿与表，只放一部分侧文件 ⇒ 稿头仍 25 份写"已签"，读数必须是
    放进去的份数；再把缺的补回去 ⇒ 读数变 25（两边都钉，证明它数的是侧文件）。
    """
    target, _got = inherited_p2
    sides = sorted(_sign_side_files(target))
    assert len(sides) == 25, sides

    root = tmp_path / "m-opening"
    shutil.copytree(target / "data", root / "data")
    shutil.copytree(target / "manuscripts", root / "manuscripts")
    (root / "out" / "vsigns").mkdir(parents=True)
    for sha in sides[:17]:
        shutil.copy2(target / "out/vsigns" / f"{sha}.json",
                     root / "out/vsigns" / f"{sha}.json")

    header_signed = 0
    for path in (root / "manuscripts").rglob("*.md"):
        rel = path.relative_to(root).as_posix()
        reading = VS.manuscript_sign_reading(path.read_text(encoding="utf-8"),
                                             manuscript_path=rel)
        if reading.get("signed"):
            header_signed += 1
    assert header_signed == 24, "夹具前提：稿头自称 24 份已签"

    assets = INH.manuscript_assets(root)
    assert assets["checked"], assets["why"]
    # 2026-12-19 证明路径过滤后目标盘上 24 份稿；25 份侧文件里有 1 份只挂在
    # 被剔除的借用签副本上（盘上没有对应稿）。先放前 17 份侧文件 ⇒ 16 份有稿可对；
    # 补回其余侧文件 ⇒ 24（同一把尺：数侧文件且对得上盘上的稿，不数稿头）。
    assert assets["totals"]["signed"] == 16, assets["totals"]
    for sha in sides:
        shutil.copy2(target / "out" / "vsigns" / f"{sha}.json",
                     root / "out" / "vsigns" / f"{sha}.json")
    assert INH.manuscript_assets(root)["totals"]["signed"] == 24


# ============================================================ d RESEARCH.md 进闭包


def test_d_line_range_path_enters_closure_and_missing_is_named(tmp_path, monkeypatch):
    """d `manuscripts/D/RESEARCH.md` 这类被引稿进闭包；缺了逐条点名（不静默）。"""
    source = _require(P2)
    closure = INH.cited_closure(source)
    assert "manuscripts/D/RESEARCH.md" in closure["files"], "被 10 条 line_range 引的稿没进闭包"
    assert "line_range.label" in closure["files"]["manuscripts/D/RESEARCH.md"]
    assert closure["readings"]["missing"] == [], closure["readings"]["missing"]

    root = tmp_path / "mini"
    _write_tables(root, [{
        "stmt_id": "000001",
        "manuscripts": {"1": "manuscripts/C/c-analysis-000001.md"},
        "line_range": {"label": "manuscripts/D/RESEARCH.md 第1.1 节 33 行（这是叙述）"},
    }])
    (root / "manuscripts/C").mkdir(parents=True)
    (root / "manuscripts/C/c-analysis-000001.md").write_text("正文\n", encoding="utf-8")
    (root / "manuscripts/D").mkdir(parents=True)
    (root / "manuscripts/D/RESEARCH.md").write_text("研究稿\n", encoding="utf-8")
    got = INH.cited_closure(root)
    assert "manuscripts/D/RESEARCH.md" in got["files"]
    assert "manuscripts/C/c-analysis-000001.md" in got["files"]

    # 反真空：只认 `manuscripts{}` 指针 ⇒ RESEARCH.md 不在闭包里（d 当场红）。
    def _only_manuscripts(row):
        for key, rel in (row.get("manuscripts") or {}).items():
            yield rel, f"statements[{row.get('stmt_id')}].manuscripts[{key}]"

    monkeypatch.setitem(IC.PATH_CELLS, "statements", _only_manuscripts)
    narrowed = INH.cited_closure(root)
    assert "manuscripts/C/c-analysis-000001.md" in narrowed["files"]
    assert "manuscripts/D/RESEARCH.md" not in narrowed["files"], (
        "只认 manuscripts 指针时 RESEARCH.md 仍在闭包里 ⇒ 这条判据是真空的")

    # 三态 g：被引但盘上没有 ⇒ 逐条点名（path 是真实路径，不是整句 label）。
    (root / "manuscripts/D/RESEARCH.md").unlink()
    monkeypatch.undo()
    missing = INH.cited_closure(root)
    assert missing["checked"], missing["problems"]
    assert {"path": "manuscripts/D/RESEARCH.md",
            "why": "statements[000001].line_range.label"} in missing["readings"]["missing"]
    unreadable = [one for one in missing["skipped"] if one["reason"] == "unreadable"]
    assert {"path": "manuscripts/D/RESEARCH.md", "reason": "unreadable",
            "detail": "被引用但盘上没有（statements[000001].line_range.label）"} in unreadable
    assert "manuscripts/D/RESEARCH.md" not in missing["files"]


# ============================================================ e documents 降级 / 包三态


def test_e_inherit_downgrades_the_paper_and_paperpackage_refuses_ok(inherited_p2, monkeypatch):
    """e 继承后 `documents.paper` 是 draft；缺包时 `paperpackage` 报 unknown（不是 ok）。"""
    target, _got = inherited_p2
    rows = json.loads((target / "data/documents.json").read_text(encoding="utf-8"))["rows"]
    # 2026-12-06 业主裁定：documents 不是继承资产 ⇒ 目标里没有 paper 行可降级
    # （改前这里断言"继承来的 paper accepted 被降成 draft"；那一整档现在不存在了）。
    assert rows == [], rows
    assert not [row for row in rows if row.get("kind") == "paper"], rows
    after = check_kind("paper_package", target)
    assert after.state == "ok", (after.state, after.reasons, after.findings)

    # 存量 p3：documents 仍是继承来的 `paper accepted`、out/package 不存在 ⇒ 不许 ok。
    source = _require(P3)
    p3 = check_kind("paper_package", source)
    assert p3.state == "unchecked", (p3.state, p3.findings)
    assert any("status=accepted" in reason for reason in p3.reasons), p3.reasons
    assert any("out/package" in reason for reason in p3.reasons), p3.reasons

    # 反真空：把这一条规则打桩成"永远返回空" ⇒ p3 立刻退回假绿 `ok`。
    from agentflow.wellformed import RULES
    monkeypatch.setitem(RULES["paper_package"], "documents", lambda ctx: [])
    assert check_kind("paper_package", source).state == "ok"


# ============================================================ f 签形反真空


def test_f_reverting_to_pending_only_loses_the_statement_form(tmp_path, monkeypatch):
    """f 把签形认定改回"只认 pending/" ⇒ 依赖第二种形的侧文件当场掉（a/b 红）。"""
    root = tmp_path / "mini"
    _write_tables(root, [{
        "stmt_id": "000001",
        "manuscripts": {"1": "manuscripts/F/f-proof-000001.md"},
        "manuscript_id": "000001",
        "bits": {"evidence": {"reviewed_by": {
            "evidence": "verifications/000001.jsonl#v-000009"}}},
    }])
    (root / "manuscripts/F").mkdir(parents=True)
    # 稿头没有签块：这一签只能从 statement 那一格认出来。
    (root / "manuscripts/F/f-proof-000001.md").write_text("# 稿\n\n## 证明\n\n正文。\n",
                                                           encoding="utf-8")
    (root / "verifications").mkdir()
    (root / "verifications/000001.jsonl").write_text(
        json.dumps({"verification_id": "v-000009", "proof_sha256": _sha()},
                   ensure_ascii=False) + "\n", encoding="utf-8")
    (root / "out/vsigns").mkdir(parents=True)
    (root / "out/vsigns" / f"{_sha()}.json").write_text("{}\n", encoding="utf-8")
    (root / "out/vsigns/issued.json").write_text(
        json.dumps({"signs": [{"artifact_sha": _sha(),
                               "artifact_path": "manuscripts/F/f-proof-000001.md"}]}),
        encoding="utf-8")

    got = INH.cited_closure(root)
    assert got["readings"]["sign_credentials"]["forms"]["statement"] == 1, got["readings"]
    assert f"out/vsigns/{_sha()}.json" in got["files"]

    # 真机 p2 上把签来源改回旧行为（只认 pending）⇒ 侧文件掉回 21（不是 31）。
    source = _require(P2)
    monkeypatch.setattr(IC, "SIGN_SOURCES", ("pending",))
    old = INH.cited_closure(source)
    old_readings = old["readings"]["sign_credentials"]
    assert old_readings["forms"]["statement"] == 0, old_readings
    assert old_readings["manuscript_headers"] == 0, old_readings
    assert old_readings["side_files"] == 21, old_readings
    monkeypatch.undo()

    # 第二种形本身也是承重的：稿头没有签块时，只有它能带进侧文件。
    real = IC._sign_pointer

    def _pending_only(raw):
        form, rel, anchor = real(raw)
        return ("", "", "") if form == "statement" else (form, rel, anchor)

    monkeypatch.setattr(IC, "_sign_pointer", _pending_only)
    narrowed = INH.cited_closure(root)
    assert narrowed["readings"]["sign_credentials"]["forms"]["statement"] == 0
    assert f"out/vsigns/{_sha()}.json" not in narrowed["files"], (
        "只认 pending/ 时第二种形仍能带进侧文件 ⇒ 这条反真空是假的")


# ============================================================ g 缺稿三态：unknown + 点名


def test_g_missing_manuscript_is_unknown_and_named_not_folded_to_absent(tmp_path):
    """g 闭包里某份稿找不到 ⇒ `unknown`（missing + skipped 点名），不折成"没有"。

    三态纪律：`checked=True` 说的是"闭包算完了"，不是"所有引用都在盘上"；
    找不到的那一份必须同时出现在 `readings.missing` 与 `skipped[unreadable]`，
    且不许出现在 `files`（否则拷贝阶段会静默少一份）。
    """
    root = tmp_path / "mini"
    _write_tables(root, [{
        "stmt_id": "000001",
        "manuscripts": {"1": "manuscripts/D/RESEARCH.md"},
        "manuscript_id": "000001",
    }])
    got = INH.cited_closure(root)
    assert got["checked"], got["problems"]
    assert {"path": "manuscripts/D/RESEARCH.md",
            "why": "statements[000001].manuscripts[1]"} in got["readings"]["missing"]
    unreadable = [one for one in got["skipped"] if one["reason"] == "unreadable"]
    assert {"path": "manuscripts/D/RESEARCH.md", "reason": "unreadable",
            "detail": "被引用但盘上没有（statements[000001].manuscripts[1]）"} in unreadable
    assert "manuscripts/D/RESEARCH.md" not in got["files"]
    assert got["readings"]["manuscripts_total"]["cited"] == 0


# ============================================================ h p2 ⇒ 新工作区干跑


def test_h_p2_dry_run_reports_zero_inheritance_errors(tmp_path):
    """h p2 ⇒ 新工作区的继承干跑：0 条继承引入的 error、0 条 proof_sign_file_missing。

    源 p2 自己有 6 条 `naming_c_bad_pattern`（C/D 报告稿的旧名，继承前就在盘上）——
    那不是继承的锅；判据钉的是"目标没有源里没有的 error code"。
    """
    source = _require(P2)
    target = tmp_path / "ws"
    got = INH.inherit_workspace(source, target, dry_run=True)
    assert got["checked"], got["problems"]
    assert got["problems"] == []
    preview = got["readings"]["wellformed_preview"]
    assert preview["proof_sign_file_missing"] == 0, preview
    assert preview["new_error_codes"] == {}, preview
    assert preview["errors_introduced"] == 0, preview
    assert preview["kinds"]["vsigns"] == "ok", preview
    assert preview["kinds"]["paper_package"] == "ok", preview
    assert got["readings"]["closure"]["missing"] == []
    assert not target.exists(), "干跑写了盘"
    # 源 p2 没有被写：documents 里那行仍是 accepted、它自己的论文包仍在。
    rows = json.loads((source / "data/documents.json").read_text(encoding="utf-8"))["rows"]
    assert next(row for row in rows if row.get("kind") == "paper")["status"] == "accepted"
    assert (source / "out/package/main.tex").is_file()


# ============================================================ i 每条签凭据都能落到侧文件


def test_i_every_inherited_credential_resolves_to_an_existing_side_file(inherited_p2):
    """i 目标里每条命题的签凭据（两种形）都解析得到正文 sha，且侧文件在目标里存在。

    2026-12-02：被拒命题不进目标，所以这里扫的是「目标在册的命题」（23 条），
    不是源里的 29 条 —— 后者里 6 条的签本来就不该跟过来（猜想 / 被拒 / 无签）。
    """
    target, _got = inherited_p2
    sides = _sign_side_files(target)
    store_rows = json.loads((target / "data/statements.json").read_text(
        encoding="utf-8"))["rows"]
    seen: set[str] = set()
    for row in store_rows:
        for cell, raw in IC._sign_cells(row):
            form, rel, anchor = IC._sign_pointer(raw)
            if not form:
                continue
            if form == "pending":
                sha = rel.rsplit("/", 1)[-1][:-len(".jsonl")]
            else:
                sha, why = IC._sha_from_verification(target / rel, anchor)
                assert sha, (row.get("stmt_id"), cell, rel, anchor, why)
            seen.add(sha)
            assert sha in sides, (row.get("stmt_id"), cell, sha)
    assert len(seen) >= 13  # 13 条有真 V 签的命题；同一 sha 可被多条命题复用
