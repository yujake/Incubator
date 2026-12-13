# -*- coding: utf-8 -*-
"""台账的身份列（实例级绝对编码）在网页端真的读得到，而且"没有"不会被折成空串。

## 业主报的那一句

「现在 web 端台账绝对编码显示读不到」。先把"读不到"分成三种（R7：盘上没记 /
记了但没被放行 / 记了但被折成另一套口径），再一条一条钉住：

1. 盘上没记：老行没有这一格（这一格 2026-12-10 才加）；或这一条写路压根没带身份；
2. 记了但没被放行：读模型给了这一格，而页面默认走的是 compact 档，白名单里没有它
   —— `_ARTIFACTS_COMPACT_FIELDS["ledger"]` 原先就没有 `instance_code`，于是
   "盘上 14 行有码、页面上一个码都没有"；
3. 记了但被折成另一套口径：拿 `task_id` / 名册名 / `producer` 顶成"身份"。

## 三条判据（成对）

| 判据 | 钉的是 | 反真空 |
|---|---|---|
| ① `test_a_row_with_a_code_shows_the_code` | 有码行 ⇒ 读到码（四张台账表都钉） | —— |
| ② `test_a_row_without_the_cell_says_which_kind_of_missing` | 无码行 ⇒ 「未记（老行）」/「未记（这一档没记）」，不是空串；且不许拿另三格顶 | ③ |
| ③ `test_folding_the_word_to_an_empty_string_turns_two_red` | 把上屏词折成空串 ⇒ ② 必红 | 反真空本体 |
| ④ `test_the_page_default_compact_keeps_the_column` | 页面默认的 compact 档不许把这一格丢掉 | 改前红：那正是"读不到"的第一现场 |
| ⑤ `test_the_pages_print_the_word_and_do_not_fall_back` | 四张表都有这一列，读的是 `*_word`，不读 `task_id` / 名册名 | 删掉列 ⇒ 必红 |

## 为什么词在后端定

判"盘上这一行有没有这一格"要读原始行（`_code_cell_fields` 拿到的 `row`），而页面
只拿到读模型：读模型会给老行补空串（`artifacts.FIELDS` 那一段）—— 补过之后"老行
没有这一格"与"这一档没记"就长得一样了，两种缺法对应两种处置。所以四档与上屏词
在后端一处折好（`readers._code_cell_fields`），页面照印，判据也照后端核。
"""
from __future__ import annotations

import json
import pathlib
import re

from agentflow import schema as S
from agentflow.webui import readers as R

REPO = pathlib.Path(__file__).resolve().parents[1]
UI = REPO / "ui" / "src"
ARTIFACTS_TSX = UI / "pages" / "Artifacts.tsx"
EVIDENCE_TSX = UI / "pages" / "Evidence.tsx"
#: 2026-12-12：验证台账的签名者两列并成一列，列定义搬到这个纯模块（判据仍按同一套
#: 口径核：`*_word` + `IdentityCell`，不许回落到任务号 / 名册名 / 演员标签）。
SIGNER_TSX = UI / "evidenceSigner.tsx"
TABLE_TSX = UI / "components" / "Table.tsx"

TS = "2026-12-10T00:00:00+08:00"


# ====================================================================== 造工作区
def _write_bytes(path: pathlib.Path, text: str) -> None:
    """按字节写一个文本文件（LF 行尾，不受 Windows 的行尾翻译影响）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _write_table(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    """直接落一张 store 表的快照（`{"schema_version": …, "rows": [...]}`）。"""
    _write_bytes(root / "data" / str(S.TABLES[table]["file"]),
                 json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                            ensure_ascii=False, indent=2) + "\n")


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    """写一个 JSONL 文件（一行一条）。"""
    _write_bytes(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def _ledger_row(path: str, **cells: object) -> dict:
    """一行产物台账（`artifacts.FIELDS` 的键；`cells` 里给的要覆盖 / 追加什么）。"""
    row = {"at": TS, "path": path, "sha256": "0" * 64, "bytes": 4, "producer": "B7",
           "kind": "task-result", "task_id": "", "exit_code": 0, "note": ""}
    row.update(cells)
    return row


def _fixture(tmp_path: pathlib.Path) -> pathlib.Path:
    """四张台账表各造若干行：有码 / 老行（没有这一格）/ 这一档没记 / 读不成。"""
    root = tmp_path / "ws"
    # 产物台账：有码 / 老行 / 这一档没记 / 读不成 各一行。
    _write_jsonl(root / "ARTIFACTS.jsonl", [
        _ledger_row("manuscripts/B/b-proof-000001.md", instance_code="t-000040",
                    roster_name="B4", producer="agent-B-B4", task_id="t-000099"),
        _ledger_row("notes/D.md", roster_name="t-000010", producer="D",
                    task_id="t-000010"),
        _ledger_row("out/tasks/t-000002.json", instance_code="", roster_name="t-000002",
                    producer="B", task_id="t-000002"),
        _ledger_row("out/report/STATUS-1.md", instance_code={"code": "t-000003"},
                    producer="M", task_id="t-000001"),
    ])
    # 稿件台账 / 实验：同一套四档（身份格是 `owner_instance_code`）。
    _write_table(root, "documents", [
        {"doc_id": "d-0001", "kind": "paper", "title": "有码的稿",
         "owner_instance_code": "t-000129", "owner_task": "t-000130",
         "created_by": "G1", "created_at": TS},
        {"doc_id": "d-0002", "kind": "paper", "title": "老行",
         "owner_task": "t-000131", "created_by": "G2", "created_at": TS},
    ])
    _write_table(root, "experiments", [
        {"experiment_id": "e-0001", "method": "numeric", "result": "通过",
         "owner_instance_code": "t-000201", "created_at": TS},
        {"experiment_id": "e-0002", "method": "numeric", "result": "通过",
         "created_at": TS},
    ])
    # 验证台账：行在 `verifications/*.jsonl`（`list_verifications` 的唯一来源）。
    _write_jsonl(root / "verifications" / "v-0001.jsonl", [
        {"verification_id": "v-0001", "statement_id": "000001", "stmt_id": "000001",
         "verifier": "V2", "verdict": "成立", "at": TS,
         "reviewer_instance_code": "t-000055"},
        {"verification_id": "v-0002", "statement_id": "000002", "stmt_id": "000002",
         "verifier": "V3", "verdict": "成立", "at": TS},
    ])
    return root


# ====================================================================== 判据本体
def _word_problems(rows: list[dict], field: str) -> list[str]:
    """① ② 的判据本体（一栏的行 × 身份格）：返回问题清单，空 = 通过。

    它被三条判据共用（正控 / 反真空），于是"判据被折平"这件事只能靠"这一份函数
    对着一份折平过的读数报红"来证明 —— 不是两张各写一遍的断言。
    """
    problems: list[str] = []
    word_key = f"{field}_word"
    tri_key = f"{field}_tri"
    for row in rows:
        what = str(row.get("path") or row.get("doc_id") or row.get("experiment_id")
                   or row.get("verification_id") or "?")
        tri = str(row.get(tri_key) or "")
        word = str(row.get(word_key) or "")
        if tri not in (R._CODE_TRI_RECORDED, R._CODE_TRI_LEGACY,
                       R._CODE_TRI_NOT_RECORDED, R._CODE_TRI_UNREADABLE):
            problems.append(f"{what}：`{tri_key}` 不在四档里（{tri!r}）")
        if word == "":
            problems.append(f"{what}：`{word_key}` 是空串 ⇒ 页面上又是「读不到」的样子")
        if tri == R._CODE_TRI_RECORDED:
            if word != str(row.get(field) or ""):
                problems.append(f"{what}：有码行没有印码（word={word!r}）")
        elif tri == R._CODE_TRI_LEGACY:
            if word != R._CODE_WORD_LEGACY:
                problems.append(f"{what}：老行没有写「{R._CODE_WORD_LEGACY}」（{word!r}）")
            # 不许拿另三格顶成身份（记录 / 展示不是身份）。
            for other in ("task_id", "roster_name", "producer", "instance"):
                value = str(row.get(other) or "").strip()
                if value and value in word:
                    problems.append(
                        f"{what}：老行的身份格拿 `{other}`={value!r} 顶了（{word!r}）")
    return problems


# ====================================================================== ① 有码 ⇒ 印码
def test_a_row_with_a_code_shows_the_code(tmp_path: pathlib.Path) -> None:
    """正控（四张台账表）：有码行逐字印码，三档读数是 `recorded`。"""
    root = _fixture(tmp_path)
    art = R.artifacts_face(root)
    ev = R.evidence_chain(root)
    pairs = (("ledger", "instance_code", art["ledger"]),
             ("documents", "owner_instance_code", ev["documents"]),
             ("experiments", "owner_instance_code", ev["experiments"]),
             ("verifications", "reviewer_instance_code", ev["verifications"]))
    seen: list[str] = []
    for name, field, rows in pairs:
        assert rows, f"{name} 一行都没有 ⇒ 这条判据没有落脚点"
        got = [r for r in rows if r[f"{field}_tri"] == R._CODE_TRI_RECORDED]
        assert got, f"{name}：夹具造了有码行，读数里却一行 recorded 都没有"
        for row in got:
            assert row[f"{field}_word"] == row[field], row
            seen.append(str(row[field]))
    assert "t-000040" in seen and "t-000129" in seen and "t-000055" in seen, seen
    # 有码行的产物台账行：任务号与产出者都在行上，而印出来的是码（码优先）。
    first = art["ledger"][0]
    assert first["task_id"] == "t-000099" and first["producer"] == "agent-B-B4", first
    assert first["instance_code_word"] == "t-000040", first
    assert _word_problems(art["ledger"], "instance_code") == [], (
        _word_problems(art["ledger"], "instance_code"))


# ====================================================================== ② 无码 ⇒ 说清哪种缺
def test_a_row_without_the_cell_says_which_kind_of_missing(
        tmp_path: pathlib.Path) -> None:
    """正控（无码）：老行 ⇒「未记（老行）」；写了但是空的 ⇒「未记（这一档没记）」。

    这一条同时是"不许拿 task_id / 名册名 / producer 顶"的判据：那几格在夹具里都
    填了值，而印出来的词里一个都不许出现。
    """
    root = _fixture(tmp_path)
    art = R.artifacts_face(root)
    ev = R.evidence_chain(root)
    ledger = {str(r["path"]): r for r in art["ledger"]}
    legacy = ledger["notes/D.md"]
    assert legacy["instance_code_tri"] == R._CODE_TRI_LEGACY, legacy
    assert legacy["instance_code_word"] == "未记（老行）", legacy
    assert legacy["task_id"] == "t-000010" and legacy["roster_name"] == "t-000010", legacy

    empty = ledger["out/tasks/t-000002.json"]
    assert empty["instance_code_tri"] == R._CODE_TRI_NOT_RECORDED, empty
    assert empty["instance_code_word"] == "未记（这一档没记）", empty

    # 证据面那两张表的老行：同一档词、同一句（口径只有一处）。
    old_doc = [r for r in ev["documents"] if r["doc_id"] == "d-0002"][0]
    assert old_doc["owner_instance_code_word"] == "未记（老行）", old_doc
    old_exp = [r for r in ev["experiments"] if r["experiment_id"] == "e-0002"][0]
    assert old_exp["owner_instance_code_word"] == "未记（老行）", old_exp
    old_ver = [r for r in ev["verifications"]
               if r["verification_id"] == "v-0002"][0]
    assert old_ver["reviewer_instance_code_word"] == "未记（老行）", old_ver

    for name, field, rows in (("ledger", "instance_code", art["ledger"]),
                              ("documents", "owner_instance_code", ev["documents"]),
                              ("experiments", "owner_instance_code", ev["experiments"]),
                              ("verifications", "reviewer_instance_code",
                               ev["verifications"])):
        assert _word_problems(rows, field) == [], (name, _word_problems(rows, field))

    # 负控（词里不许出现另三格的取值）：把一句话写成立的判据也得能红。
    bad = [dict(legacy, instance_code_word="t-000010")]
    assert _word_problems(bad, "instance_code"), "拿 task_id 顶成身份时判据仍然绿"


# ====================================================================== 读不成那一档
def test_a_cell_that_is_not_a_string_says_why(tmp_path: pathlib.Path) -> None:
    """正控（读不成）：值不成形时印「读不到（原因）」，而且码那一格仍是空串。

    为什么码那一格必须仍是字符串：`types.ts` 把 `instance_code` 声明成 `string`，
    把 dict 原样塞回去会让类型面说谎（页面 `String(dict)` 印 `[object Object]`）。
    """
    root = _fixture(tmp_path)
    art = R.artifacts_face(root)
    row = {str(r["path"]): r for r in art["ledger"]}["out/report/STATUS-1.md"]
    assert row["instance_code"] == "", row
    assert row["instance_code_tri"] == R._CODE_TRI_UNREADABLE, row
    assert row["instance_code_word"].startswith("读不到（"), row
    assert "dict" in row["instance_code_word"], row
    assert _word_problems(art["ledger"], "instance_code") == [], (
        _word_problems(art["ledger"], "instance_code"))


# ====================================================================== ③ 反真空
def test_folding_the_word_to_an_empty_string_turns_two_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把三态折成空串（词给空串）⇒ ② 的判据必须红。

    折法不是改判据，而是改「被核的那份读数」：把 `_code_cell_fields` 的词换成空串，
    再用同一个 `_word_problems` 去核。它证明的是"② 不是在核一个恒真的东西"。
    """
    root = _fixture(tmp_path)
    good = R.artifacts_face(root)["ledger"]
    assert _word_problems(good, "instance_code") == [], "正控先红 ⇒ 反真空没有意义"

    real = R._code_cell_fields

    def folded(row, field):  # noqa: ANN001 - 判据里的折法，签名跟着真身走
        got = dict(real(row, field))
        got[f"{field}_word"] = ""
        return got

    monkeypatch.setattr(R, "_code_cell_fields", folded)
    bad = R.artifacts_face(root)["ledger"]
    assert {str(r["instance_code_word"]) for r in bad} == {""}, bad
    problems = _word_problems(bad, "instance_code")
    assert problems, "把上屏词折成空串之后 ② 仍然绿 ⇒ 那条判据是橡皮图章"
    assert any("读不到" in p or "空串" in p for p in problems), problems


# ====================================================================== ④ compact 档
def test_the_page_default_compact_keeps_the_column(tmp_path: pathlib.Path) -> None:
    """页面默认档（`compact=True`）不许把身份格丢掉 —— 这是改前的第一现场。

    网页拿数据走的是 `/api/evidence` / `/api/artifacts` 的 compact 档
    （`handle_artifacts`：没有 `?full=1` 就 compact）。改前
    `_ARTIFACTS_COMPACT_FIELDS["ledger"]` 里没有 `instance_code` ⇒ 盘上 14 行有码，
    页面上一个码都读不到（这不是"老行没有"，是"记了但没被放行"）。
    """
    root = _fixture(tmp_path)
    art = R.artifacts_face(root, compact=True)
    assert art["rows_fields"] == R.ROWS_FIELDS_COMPACT, art["rows_fields"]
    row = art["ledger"][0]
    for key in ("instance_code", "instance_code_tri", "instance_code_word"):
        assert key in row, (key, sorted(row))
    assert row["instance_code_word"] == "t-000040", row

    ev = R.evidence_chain(root, compact=True)
    for col, field in (("documents", "owner_instance_code"),
                       ("experiments", "owner_instance_code"),
                       ("verifications", "reviewer_instance_code")):
        keys = set(ev[col][0])
        for key in (field, f"{field}_tri", f"{field}_word"):
            assert key in keys, (col, key, sorted(keys))


# ====================================================================== ⑤ 页面
def _page_problems(artifacts_src: str, evidence_src: str, signer_src: str,
                   table_src: str) -> list[str]:
    """四张台账表的身份列：在不在、读的是不是 `*_word`、有没有拿另三格顶。"""
    problems: list[str] = []
    wanted = {
        "产物台账": (artifacts_src, "instance_code"),
        "稿件台账": (evidence_src, "owner_instance_code"),
        "实验": (evidence_src, "owner_instance_code"),
        "验证台账": (signer_src, "reviewer_instance_code"),
    }
    for name, (source, field) in wanted.items():
        column = f'key: "{field}_word"'
        if column not in source:
            problems.append(f"{name} 没有 `{column}` 这一列")
            continue
        at = source.find(column)
        region = source[at:at + 700]
        if "IdentityCell" not in region:
            problems.append(f"{name} 的身份列没有走 `IdentityCell`（词与档要照印）")
        for other in ('r.task_id', "r.roster_name", "r.producer", "r.verifier"):
            if other in region:
                problems.append(f"{name} 的身份列回落到 `{other}`")
    if "IdentityCell" not in table_src:
        problems.append("Table.tsx 没有 `IdentityCell`（两页各写一份会漂）")
    return problems


def test_the_pages_print_the_word_and_do_not_fall_back() -> None:
    """正控（页面）：四张表都有这一列，读 `*_word`，不读任务号 / 名册名；负控必须红。"""
    art = ARTIFACTS_TSX.read_text(encoding="utf-8")
    ev = EVIDENCE_TSX.read_text(encoding="utf-8")
    signer = SIGNER_TSX.read_text(encoding="utf-8")
    table = TABLE_TSX.read_text(encoding="utf-8")
    assert _page_problems(art, ev, signer, table) == [], _page_problems(art, ev, signer, table)

    # 负控一：拿掉产物台账那一列 ⇒ 必红。
    stripped = art.replace('key: "instance_code_word"', 'key: "instance"', 1)
    assert _page_problems(stripped, ev, signer, table), "删掉身份列之后判据仍然绿"
    # 负控二：把列改成读任务号（回落到记录格）⇒ 必红。
    fallen = art.replace("tri={r.instance_code_tri} word={r.instance_code_word}",
                         "tri={r.instance_code_tri} word={r.task_id}", 1)
    assert _page_problems(fallen, ev, signer, table), "身份列回落到 task_id 之后判据仍然绿"
    # 负控三（2026-12-12）：验证台账那一列改成读演员标签 ⇒ 必红。
    fallen_signer = signer.replace("word={r.reviewer_instance_code_word}",
                                   "word={r.verifier}", 1)
    assert _page_problems(art, ev, fallen_signer, table), (
        "验证台账的身份列回落到演员标签之后判据仍然绿")


# ====================================================================== 类型面
def test_the_new_cells_are_declared_for_the_frontend() -> None:
    """类型面：四张行接口的声明里有身份格的三档（`tsc` 才读得到，契约 C 才核得动）。"""
    fields = R.ts_fields()
    for name, field in (("ArtifactRow", "instance_code"),
                        ("DocumentRow", "owner_instance_code"),
                        ("ExperimentRow", "owner_instance_code"),
                        ("VerificationRow", "reviewer_instance_code")):
        for key in (field, f"{field}_tri", f"{field}_word"):
            assert key in fields[name], (name, key)
    # 生成物那一侧：三格真的进了 types.ts（判据 C / 单一来源那条判据另有人钉）。
    text = (UI / "types.ts").read_text(encoding="utf-8")
    assert re.search(r"^\s+instance_code_word: string;$", text, re.M), "types.ts 里没有 instance_code_word"


def test_the_generated_types_are_not_hand_edited() -> None:
    """生成物与生成器逐字节一致（手改 `types.ts` 会让下一次重生成把它冲掉）。"""
    from agentflow.web import emit_types

    assert emit_types.render_types() == (UI / "types.ts").read_text(encoding="utf-8"), (
        "ui/src/types.ts 落后于 emit_types ⇒ 请跑 `python -B -m agentflow.web.emit_types`")
