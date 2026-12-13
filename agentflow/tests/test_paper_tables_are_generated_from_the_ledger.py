# -*- coding: utf-8 -*-
"""图1 / 图2 两张论文附录表：图2 剔到六列、图1 由台账一键生成。

## 业主裁定（逐字）

> 「图1中 manuscript 没给出完整文件名；图2与图1表职能有重叠且图2表更杂乱，考虑剔除几个
> 用户基本不关心的列」

> 「G 手写的那张附录表格式上很清爽，建议按口径完善好后做成 G 一键调用的工具」

## 现场（`projects/paper-rewrite-2`，只读复算）

- 图1 = G 手写的「Proof manuscripts」三列表（`main.tex:702-727`），第三列只写 `000006`
  这种证明号 —— 读者拿不到完整文件名；
- 图2 = `papermapping.render_appendix` 渲染的 `mapping-appendix.tex`，十二列，其中
  `Ledger kind` / `Lean (file / declaration)` / `Citation location` / `E reading` /
  `Exhaustion note` / `Experiment log / result` 与图1 职能重叠、且单列只有一两个字。

## 判据（十条，含反真空与三态）

| # | 判据 | 反真空 / 三态 |
|---|---|---|
| a | 图2 渲染出六列，列名逐字 `Env / Label / Ledger row / V sign-off / Proof / File`，定宽合计不越 `\\textwidth` | 塞回一列 ⇒ 红 |
| b | G 的渲染面教「完整相对路径」并点名 `doc.proof_manuscripts_table` | 把「完整相对路径」改回「只写号」⇒ 红 |
| c | `MAPPING.json` 的字段集一个不少（列数变化不动机器面） | — |
| d | `MAPPING.md` 仍是全列（它是 json 的人读镜像） | — |
| e | 反真空 a/b 两端各自真的会红 | — |
| f | 附录说明段只描述剩下的六列，仍保留「空着≠验过」与「(unread) 不折平」 | 描述里若还提已剔列 ⇒ 红 |
| g | 给 run-1 的台账 ⇒ 生成 12 行，与 `main.tex` 现有表逐行对上，第三列是完整相对路径 | 读死文件 ⇒ 红（h） |
| h | 台账改一条稿路径 ⇒ 表跟着改（证明它真的在读台账） | — |
| i | 三态：台账缺表 ⇒ `unreadable`；某条结果无稿 / 稿不在盘上 ⇒ 逐条点名，行数不少 | 不许静默少一行 |
| j | 教法里 G 不再被要求手写那张表（正文只写 `\\input{proof-manuscripts}`） | — |

夹具全部在 `tmp_path` 下自建；g/h/i 读的是 run-1 的只读副本（拷到 `tmp_path` 再写）。
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import sys

import pytest

from agentflow import agent_prompts as AP
from agentflow import numericproof as NP
from agentflow import papermapping as PM
from agentflow.specs import g as G
from agentflow.tools import build_registry

REPO = pathlib.Path(__file__).resolve().parents[1]
ROOT = REPO.parent
RUN1 = ROOT / "projects" / "paper-rewrite-2"

#: run-1 那张手写表的一行（第三列是裸证明号）。
_ORIG_ROW_RE = re.compile(
    r"(Theorem|Lemma|Proposition)~\\ref\{([^}]+)\} & \\texttt\{stmt:(\d+)\} & (\d+)")

#: 渲染出来的图1 的一行（`Result` 那一格）。
_NEW_REF_RE = re.compile(r"(Theorem|Lemma|Proposition)~\\ref\{([^}]+)\}")


def _row(**kw) -> PM.Row:
    base = dict(kind="theorem", label="thm:main", env_no=1, ledger_id="stmt:000001",
                proof_no=1, file="main.tex")
    base.update(kw)
    return PM.Row(**base)


def _appendix_table(text: str) -> tuple[list[str], list[str], str]:
    """（表头格、数据行、列格式串）——只看 `\\begin{tabular}` 到 `\\end{tabular}`。"""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("\\begin{tabular}"))
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("\\end{tabular}"))
    inside = [line for line in lines[start + 1:end]
              if line.strip() and not line.lstrip().startswith("%")]
    header_line = next(line for line in inside if not line.startswith("\\hline"))
    rows = [line for line in inside if " & " in line and line != header_line]
    header_line = header_line.removesuffix(" \\\\")
    return [cell.strip() for cell in header_line.split(" & ")], rows, lines[start]


def _teaching_text() -> str:
    """G 的声明正文（渲染面读的就是这一份；判据不另抄一段）。"""
    return "\n".join(str(part) for part in G.SPEC.brief.policy)


def _teaching_problems(text: str) -> list[str]:
    """b 的本体：教法里必须有工具名、`\\input` 与「完整相对路径」。空 = 都过。"""
    problems: list[str] = []
    paragraph = "\n".join(line for line in text.splitlines()
                          if "Proof manuscripts" in line or "proof-manuscripts" in line)
    if "doc.proof_manuscripts_table" not in paragraph:
        problems.append("教法里没有点名 `doc.proof_manuscripts_table`")
    if "\\input{proof-manuscripts}" not in paragraph:
        problems.append("教法里没有「正文只写 `\\input{proof-manuscripts}`」")
    if "完整相对路径" not in paragraph:
        problems.append("教法里没有「完整相对路径」这一要求")
    if "不许手写" not in paragraph and "手抄" not in paragraph:
        problems.append("教法里没有禁止手写那张表")
    return problems


#: 一条"所有可选格都填了"的行：用来对拍 json 的字段集。
_FULL = _row(
    label="thm:full", file="proofs/main.md", lean_file="formal/main.lean",
    lean_target="Main.thm", page_or_section="p. 3",
    citation_loc={"file": "sources/paper.txt", "page_range": [1, 2]},
    citation_loc_reason="external", numeric_evidence="exp:000001",
    exhaustion_note="out/experiments/000001/exhaustion.md",
    evidence_kind="proof", evidence_path="manuscripts/F/f-proof-000001.md",
    evidence_sha256="a" * 64, evidence_file_sha256="b" * 64,
    v_signature={"verdict": "成立", "sha256": "a" * 64},
    ledger_kind="theorem", reviewed="已签（判决：成立）", optimized="已优化",
    proof_source="own", stmt_id="000001",
)


#: 图2 剩下的那六列（逐字）。
_APPENDIX_COLUMNS = ["Env", "Label", "Ledger row", "V sign-off", "Proof", "File"]


# ------------------------------------------------------------------ a 六列
def test_a_the_appendix_has_exactly_six_named_columns() -> None:
    """a) 图2 渲染出六列，列名逐字相符，定宽合计不越 `\\textwidth`。"""
    text = PM.render_appendix([_FULL], language=PM.PAPER_LANGUAGE_EN)
    header, rows, spec = _appendix_table(text)
    assert header == _APPENDIX_COLUMNS, header
    assert rows, "渲染产物里读不到数据行"
    assert spec.count("p{") == len(PM.APPENDIX_COLUMN_WIDTHS) == 6, spec
    # 六列合计 0.90：`\tabcolsep` 2pt × (2×6-2) 还有余量，不越 `\textwidth`。
    assert sum(PM.APPENDIX_COLUMN_WIDTHS) <= 0.94, PM.APPENDIX_COLUMN_WIDTHS
    for row in rows:
        assert len(row.split(" & ")) == 6, row


# ------------------------------------------------------------------ b 教法
def test_b_the_teaching_demands_the_full_relative_path_and_the_tool() -> None:
    """b) 教法要求「完整相对路径」，并点名一键工具（G 不再自己拼）。"""
    assert _teaching_problems(_teaching_text()) == [], _teaching_problems(_teaching_text())
    rendered = AP.system_prompt("G", registry=build_registry().registry)
    assert "doc.proof_manuscripts_table" in rendered
    assert "\\input{proof-manuscripts}" in rendered
    assert "完整相对路径" in rendered


# ------------------------------------------------------------------ c json 字段
def test_c_the_json_keeps_every_field() -> None:
    """c) `MAPPING.json` 的字段集一个不少：剔列只动正文那张表。"""
    expected = {
        "kind", "label", "env_no", "ledger_id", "proof_no", "file",
        PM.LEDGER_KIND_FIELD, PM.REVIEWED_FIELD, PM.OPTIMIZED_FIELD, PM.PROOF_SOURCE_FIELD,
        "lean_file", "lean_target", "page_or_section", "citation_loc",
        "citation_loc_reason", "numeric_evidence", "exhaustion_note",
        NP.INDEX_KIND_FIELD, NP.INDEX_PATH_FIELD, NP.INDEX_SHA_FIELD,
        PM.PROOF_FILE_SHA_FIELD, NP.INDEX_SIGN_FIELD, "stmt_id",
    }
    got = set(_FULL.to_dict())
    assert got == expected, (sorted(expected - got), sorted(got - expected))


# ------------------------------------------------------------------ d md 全列
def test_d_the_markdown_keeps_all_columns() -> None:
    """d) `MAPPING.md` 仍是全列（json 的人读镜像，不是论文里那张表）。"""
    md = PM.render_mapping_markdown([_FULL])
    header = next(line for line in md.splitlines() if line.startswith("| # |"))
    for column in ("lean_file", "lean_target", "citation_loc", "citation_loc_reason",
                   "numeric_evidence", "exhaustion_note", "ledger_kind", "reviewed",
                   "optimized", "proof_source"):
        assert f"| {column} " in header, (column, header)


# ------------------------------------------------------------------ f 说明段
def test_f_the_note_describes_only_the_remaining_columns() -> None:
    """f) 说明段只描述剩下的六列；仍保留「空着≠验过」与「(unread) 不折平」。"""
    en = str(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_EN]["note"])
    for dropped in ("Lean (file / declaration)", "Citation location", "E reading",
                    "Exhaustion note", "Experiment log / result", "Ledger kind"):
        assert dropped not in en, (dropped, en)
    assert "rendered from \\texttt{MAPPING.json}" in en
    assert "no second copy to keep" in en
    assert "empty cell never means" in en
    assert "``(unread)'' is never folded" in en
    assert "V sign-off" in en and "Proof" in en and "File" in en

    zh = str(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_ZH]["note"])
    for dropped in ("Lean（文件 / 声明）", "引文位置", "E 读数", "两块读数", "台账 kind"):
        assert dropped not in zh, (dropped, zh)
    assert "不许手抄第二份" in zh
    assert "空着" in zh and "绝不等于" in zh and "验过" in zh
    assert "绝不折成" in zh


# ------------------------------------------------------------------ e 反真空
def test_e_putting_a_column_back_turns_a_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """e) 反真空：塞回一列 ⇒ a 红；把「完整相对路径」改回「只写号」⇒ b 红。"""
    text = PM.render_appendix([_FULL], language=PM.PAPER_LANGUAGE_EN)
    header, _rows, spec = _appendix_table(text)
    assert header == _APPENDIX_COLUMNS and spec.count("p{") == 6
    columns = tuple(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_EN]["columns"]) + ("Ledger kind",)
    monkeypatch.setitem(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_EN], "columns", columns)
    text = PM.render_appendix([_FULL], language=PM.PAPER_LANGUAGE_EN)
    header, _rows, _spec = _appendix_table(text)
    assert header != _APPENDIX_COLUMNS, "塞回一列之后表头仍是六列 ⇒ a 没在判列名"
    assert len(header) == 7
    bad = _teaching_text().replace("完整相对路径", "只写号")
    assert _teaching_problems(bad) != [], "把「完整相对路径」改回「只写号」之后 b 仍绿 ⇒ 没牙"


# ------------------------------------------------------------------ run-1 夹具
def _copy_run1(dst: pathlib.Path) -> pathlib.Path:
    """把 run-1 的台账 / 稿件 / 论文包拷进 `tmp_path`（源目录只读，一个字节都不碰）。"""
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copytree(RUN1 / "data", dst / "data")
    shutil.copytree(RUN1 / "manuscripts", dst / "manuscripts")
    shutil.copytree(RUN1 / "out" / "package", dst / "out" / "package")
    return dst


def _original_rows(root: pathlib.Path) -> list[tuple[str, str, str, str]]:
    text = (root / "out" / "package" / "main.tex").read_text(encoding="utf-8")
    seg = text[text.index("\\section{Proof manuscripts}"):
               text.index("\\input{mapping-appendix}")]
    return _ORIG_ROW_RE.findall(seg)


def _mono_plain(cell: str) -> str:
    body = cell.strip().removesuffix("\\\\").strip()
    body = body.removeprefix("{\\raggedright ").removesuffix("\\par}")
    body = body.replace("\\allowbreak{}", "").replace("\\-", "")
    body = body.removeprefix("\\texttt{").removesuffix("}")
    return body


def _generated_rows(path: pathlib.Path) -> list[tuple[str, str]]:
    text = path.read_text(encoding="utf-8")
    return _NEW_REF_RE.findall(text)


# ------------------------------------------------------------------ g run-1
def test_g_run1_produces_the_twelve_rows_with_full_paths(tmp_path: pathlib.Path) -> None:
    """g) 真跑 run-1：12 行、与 `main.tex` 现有表逐行对上、第三列是完整相对路径。"""
    root = _copy_run1(tmp_path / "run1")
    original = _original_rows(root)
    assert len(original) == 12, original
    out = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    assert (out["state"], out["written"], out["body_action"]) == ("pass", True, "replaced"), out
    assert len(out["rows"]) == 12, out["rows"]
    generated = _generated_rows(root / "out" / "package" / "proof-manuscripts.tex")
    assert generated == [(kind, label) for kind, label, _sid, _no in original], generated
    ledger = {str(row["stmt_id"]): row
              for row in json.loads((root / "data" / "statements.json")
                                    .read_text(encoding="utf-8"))["rows"]}
    for (kind, label, sid, _number), row in zip(original, out["rows"]):
        statement = ledger[sid]
        want = (statement.get("manuscripts") or {}).get("1")
        assert want, (sid, statement.get("manuscripts"))
        assert row["label"] == label and row["ledger_id"] == f"stmt:{sid}", row
        assert row["manuscripts"] == [want], row
        assert (root / want).is_file(), want
        # 第三列真的是完整路径，不是裸证明号。
        assert want.startswith("manuscripts/") and want.endswith(".md"), want
    # 正文只剩 `\input`，手写那张表整块没了；`mapping-appendix` 那一行原样保留。
    tex = (root / "out" / "package" / "main.tex").read_text(encoding="utf-8")
    assert tex.count(PM.PROOF_MANUSCRIPTS_INPUT) == 1, tex[-500:]
    assert "\\section{Proof manuscripts}" not in tex
    assert PM.APPENDIX_INPUT in tex
    # 渲染出来的第三列确实是路径（去断点之后逐字相等）。
    lines = (root / "out" / "package" / "proof-manuscripts.tex").read_text(
        encoding="utf-8").splitlines()
    data = [line for line in lines if " & " in line and "\\\\" in line
            and "Result of Section" not in line]
    assert len(data) == 12, data
    for line, row in zip(data, out["rows"]):
        assert _mono_plain(line.split(" & ")[2]) == row["manuscripts"][0], line


# ------------------------------------------------------------------ h 反真空
def test_h_changing_the_ledger_moves_the_table(tmp_path: pathlib.Path) -> None:
    """h) 反真空：改台账里那一条稿路径 ⇒ 表跟着改（不是读死文件）。"""
    root = _copy_run1(tmp_path / "live")
    first = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    before = next(row for row in first["rows"] if row["label"] == "thm:arealength")
    assert before["manuscripts"] == ["manuscripts/B/b-proof-000006.md"], before
    ledger_path = root / "data" / "statements.json"
    payload = json.loads(ledger_path.read_text(encoding="utf-8"))
    for row in payload["rows"]:
        if str(row.get("stmt_id")) == "000017":
            row["manuscripts"] = {"1": "manuscripts/B/b-proof-000009.md"}
    ledger_path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
                            .encode("utf-8"))
    second = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    assert second["state"] == "pass", second["problems"]
    after = next(row for row in second["rows"] if row["label"] == "thm:arealength")
    assert after["manuscripts"] == ["manuscripts/B/b-proof-000009.md"], after
    assert before["manuscripts"] != after["manuscripts"], "表没有跟着台账变 ⇒ 读的是死文件"


# ------------------------------------------------------------------ i 三态
def test_i1_a_missing_ledger_is_unreadable_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """i) 台账缺表 ⇒ `unreadable`，且一个字节都不写（空表不许读成「没有结果」）。"""
    root = _copy_run1(tmp_path / "noledger")
    (root / "data" / "statements.json").unlink()
    out = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    assert out["state"] == "unreadable", out
    assert out["written"] is False
    assert "不在盘上" in out["why"], out["why"]
    assert not (root / "out" / "package" / "proof-manuscripts.tex").exists()


def test_i2_a_missing_manuscript_is_named_not_silently_dropped(
        tmp_path: pathlib.Path) -> None:
    """i) 某条结果在台账里没有稿 ⇒ 逐条点名，但那一行仍在（不许静默少一行）。"""
    root = _copy_run1(tmp_path / "nomanuscript")
    ledger_path = root / "data" / "statements.json"
    payload = json.loads(ledger_path.read_text(encoding="utf-8"))
    for row in payload["rows"]:
        if str(row.get("stmt_id")) == "000017":
            row["manuscripts"] = {}
    ledger_path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
                            .encode("utf-8"))
    out = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    assert out["state"] == "incomplete", out
    named = [(p.get("label"), p.get("kind")) for p in out["problems"]]
    assert ("thm:arealength", "proof_table_manuscript_missing") in named, named
    assert len(out["rows"]) == 12, out["rows"]
    generated = _generated_rows(root / "out" / "package" / "proof-manuscripts.tex")
    assert len(generated) == 12, generated


def test_i3_a_missing_file_on_disk_is_named(tmp_path: pathlib.Path) -> None:
    """i) 台账有路径而盘上没有那份稿 ⇒ 点名 `proof_table_file_missing`，行不少。"""
    root = _copy_run1(tmp_path / "offsdisk")
    (root / "manuscripts" / "B" / "b-proof-000006.md").unlink()
    out = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    assert out["state"] == "incomplete", out
    named = [(p.get("label"), p.get("kind")) for p in out["problems"]]
    assert ("thm:arealength", "proof_table_file_missing") in named, named
    assert len(out["rows"]) == 12
    # 路径仍写进表里（读者能按它去找），只是问题清单点名它不在盘上。
    assert out["rows"][0]["manuscripts"] == ["manuscripts/B/b-proof-000006.md"]


def test_j2_a_body_that_only_inputs_the_generated_file_still_works(
        tmp_path: pathlib.Path) -> None:
    """j) 的启动档：正文一开始就只写 `\\input{proof-manuscripts}`（文件还不存在）也能生成。

    这是工具的自锁点：G 按教法先写 `\\input`、再调工具；若扫描正文时把这条
    `\\input` 当成"有一段读不到"，工具就永远拒绝生成 —— 没有表不生成、不生成没有表。
    """
    root = _copy_run1(tmp_path / "bootstrap")
    tex_path = root / "out" / "package" / "main.tex"
    tex, action = PM.proof_manuscripts_input_patch(
        tex_path.read_text(encoding="utf-8"))
    assert action == "replaced", action
    assert not (root / "out" / "package" / PM.PROOF_MANUSCRIPTS_FILE_NAME).exists()
    tex_path.write_bytes(tex.encode("utf-8"))
    # 读侧（`doc.write_mapping` 落盘后走的那一条）也不许把「生成物还没生成」读成
    # 「正文有一段读不到」：那会让 write_mapping 先红、生成工具永远走不到。
    reading = PM.mapping_reading(root, workspace_root=root)
    assert not any(str(p.get("kind")) == "mapping_unresolvable"
                   for p in (reading.get("problems") or [])), reading.get("problems")
    out = PM.write_proof_manuscripts(root, workspace_root=root, language="en")
    assert out["state"] == "pass", out
    assert out["body_action"] == "present", out["body_action"]
    assert len(out["rows"]) == 12
    assert (root / "out" / "package" / PM.PROOF_MANUSCRIPTS_FILE_NAME).is_file()


# ------------------------------------------------------------------ j 教法
def test_j_the_teaching_no_longer_asks_g_to_hand_write_that_table() -> None:
    """j) 教法里 G 不再被要求手写那张表：正文只写 `\\input`、表由工具生成。"""
    text = _teaching_text()
    paragraph = "\n".join(line for line in text.splitlines()
                          if "Proof manuscripts" in line)
    assert "doc.proof_manuscripts_table" in paragraph, paragraph
    assert "\\input{proof-manuscripts}" in paragraph, paragraph
    assert "台账" in paragraph, paragraph
    assert "手写那张表" not in text, "教法里还在要求 G 手写那张表"
