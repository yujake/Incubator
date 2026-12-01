# -*- coding: utf-8 -*-
"""R7：层标签（`l1` / `thm:l1`）与台账 `stmt:` 号双向可查。

现场（`temp/forensic-deps/REPORT.md` R7）：论文里 `l1` / `l3` / `l7` 是层标签，
台账里是 `stmt:NNNNNN`，而 MAPPING 的每一行只有 `ledger_id`（行指针）与 `label`
（LaTeX 标签）—— 没有一个「层标签 → 台账号」的字段，于是两者从来没有被任何一跳
强制对应过。

这一组钉：

- 每一行 MAPPING 都带 `stmt_id`（框架按台账现读现填，G 不手填）；
- 正文里出现的每个层标签都能在 MAPPING 找到（`body_without_row` 为空）；
- MAPPING 每行都能在正文找到标签（`rows_without_body` 为空）；
- 反真空两条：删一行 MAPPING ⇒ 红；正文写一个没有对应行的标签 ⇒ 红；
- 旧表（没有 `stmt_id` 键）只读跑一遍 ⇒ 点名 `l1 / l3 / l7`「无 stmt 号」
  （存量只读，不要求它变绿；真机读数见 `temp/fix-lemma/REPORT.md`）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import papermapping as PM
from agentflow import schema as S

PREAMBLE = ("\\documentclass{article}\n"
            "\\newtheorem{theorem}{Theorem}\n"
            "\\newtheorem{lemma}{Lemma}\n"
            "\\begin{document}\n")


def _seed_statements(root: pathlib.Path, rows: list[dict]) -> None:
    path = pathlib.Path(root) / "data" / str(S.TABLES["statements"]["file"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"rows": rows}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def _statement(sid: str, kind: str, label: str) -> dict:
    return {"stmt_id": sid, "origin": "own_result", "kind": kind, "label": label,
            "statement_text": f"{label}（短版）", "statement_full": f"{label} 的完整陈述",
            "proof_text": f"{label} 的证明", "evidence_kind": "proof",
            "status": "active", "created_at": "2026-12-01T00:00:00+08:00"}


def _tex(labels: list[tuple[str, str]]) -> str:
    body = "".join(f"\\begin{{{kind}}}\\label{{{label}}}\n陈述。\n\\end{{{kind}}}\n"
                   for kind, label in labels)
    return PREAMBLE + body + "\\end{document}\n"


def _row(kind: str, label: str, no: int, sid: str) -> PM.Row:
    return PM.Row(kind=kind, label=label, env_no=no, ledger_id=f"stmt:{sid}",
                  proof_no=1, file="main.tex")


def _ws(root: pathlib.Path) -> pathlib.Path:
    root = pathlib.Path(root)
    root.mkdir(parents=True, exist_ok=True)
    _seed_statements(root, [_statement("000010", "lemma", "lem:l1"),
                            _statement("000011", "theorem", "thm:main")])
    tex = _tex([("lemma", "lem:l1"), ("theorem", "thm:main")])
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / "main.tex").write_text(tex, encoding="utf-8")
    return root


def _green_rows() -> list[PM.Row]:
    # 注意：`stmt_id` 一个都不给 —— 由 `write_mapping` 按台账现读现填。
    return [_row("lemma", "lem:l1", 1, "000010"),
            _row("theorem", "thm:main", 1, "000011")]


def _json_rows(root: pathlib.Path) -> list[dict]:
    path, _md = PM.mapping_paths(root)
    return list(json.loads(path.read_text(encoding="utf-8"))["rows"])


def _reading(root: pathlib.Path) -> dict:
    tex = (PM.package_dir(root) / "main.tex").read_text(encoding="utf-8")
    rows, problems = PM.parse_rows({"rows": _json_rows(root)})
    assert problems == [], problems
    return PM.layer_stmt_reading(rows, tex=tex)


# ============================================================ f 双向对上


def test_f_every_layer_label_and_every_mapping_row_find_each_other(
        tmp_path: pathlib.Path) -> None:
    """f 正控：表行 ↔ 正文标签双向对上，每行带 `stmt_id`（层标签 → 台账号）。"""
    root = _ws(tmp_path / "ws")
    PM.write_mapping(root, _green_rows())
    payload = _json_rows(root)
    assert [r["stmt_id"] for r in payload] == ["000010", "000011"], payload
    reading = _reading(root)
    assert reading["checked"] is True, reading
    assert reading["state"] == "ok", reading
    assert reading["rows_without_body"] == [], reading
    assert reading["body_without_row"] == [], reading
    assert reading["missing_stmt_id"] == [], reading
    assert reading["body_labels"] == ["lem:l1", "thm:main"], reading
    assert reading["row_labels"] == ["lem:l1", "thm:main"], reading


def test_f_negative_control_deleting_a_mapping_row_turns_the_reading_red(
        tmp_path: pathlib.Path) -> None:
    """f 反真空①：删掉 MAPPING 的一行 ⇒ 正文那个标签找不到行 ⇒ 红。"""
    root = _ws(tmp_path / "ws")
    PM.write_mapping(root, _green_rows())
    assert _reading(root)["state"] == "ok"
    # 只留 theorem 那一行（正文照旧有两个环境）
    PM.write_mapping(root, [_row("theorem", "thm:main", 1, "000011")])
    reading = _reading(root)
    assert reading["state"] == "mismatch", reading
    assert [x["label"] for x in reading["body_without_row"]] == ["lem:l1"], reading


def test_f_negative_control_a_body_label_without_a_mapping_row_turns_it_red(
        tmp_path: pathlib.Path) -> None:
    """f 反真空②：正文写一个没有对应行的层标签 ⇒ 红（反向也不许有孤儿）。"""
    root = _ws(tmp_path / "ws")
    PM.write_mapping(root, _green_rows())
    tex = _tex([("lemma", "lem:l1"), ("theorem", "thm:main"),
                ("lemma", "lem:l99")])
    (PM.package_dir(root) / "main.tex").write_text(tex, encoding="utf-8")
    reading = _reading(root)
    assert reading["state"] == "mismatch", reading
    assert [x["label"] for x in reading["body_without_row"]] == ["lem:l99"], reading
    # 反方向：表里多一行而正文没有 ⇒ `rows_without_body` 点名它
    PM.write_mapping(root, _green_rows() + [_row("lemma", "lem:l98", 2, "000010")])
    reading2 = _reading(root)
    assert [x["label"] for x in reading2["rows_without_body"]] == ["lem:l98"], reading2


def test_f_a_row_without_a_body_label_is_named_not_silently_dropped(
        tmp_path: pathlib.Path) -> None:
    """f 的边界：表里有一行的 label 拼法与正文不同 ⇒ 读数是"表有正文没有"，不是"对上了"。"""
    root = _ws(tmp_path / "ws")
    PM.write_mapping(root, [_row("lemma", "lemma-l1", 1, "000010"),
                            _row("theorem", "thm:main", 1, "000011")])
    reading = _reading(root)
    assert reading["state"] == "mismatch", reading
    assert [x["label"] for x in reading["rows_without_body"]] == ["lemma-l1"], reading
    assert [x["label"] for x in reading["body_without_row"]] == ["lem:l1"], reading


# ============================================================ 存量：旧表没有 stmt_id


def test_f_a_legacy_table_without_stmt_ids_names_the_layers(tmp_path: pathlib.Path) -> None:
    """存量（只读）：旧 json 没有 `stmt_id` 键 ⇒ 点名 `l1 / l3 / l7`「无 stmt 号」。

    真机 `projects/paper-rewrite-2/out/package/MAPPING.json` 的 7 行全没有这一键
    （`ledger_id` 有、`stmt_id` 没有）—— 这一条量的是"判据读得出缺的是哪几层"，
    不要求旧表变绿。
    """
    tex = _tex([("theorem", "thm:l1"), ("theorem", "thm:l3"), ("theorem", "thm:l7")])
    legacy = [{"kind": "theorem", "label": label, "env_no": i,
               "ledger_id": f"stmt:{sid}", "proof_no": 1, "file": "main.tex"}
              for i, (label, sid) in enumerate(
                  (("thm:l1", "000010"), ("thm:l3", "000011"), ("thm:l7", "000009")), 1)]
    rows, problems = PM.parse_rows({"rows": legacy})
    assert problems == [], problems
    reading = PM.layer_stmt_reading(rows, tex=tex)
    assert reading["state"] == "mismatch", reading
    assert [x["layer"] for x in reading["missing_stmt_id"]] == ["l1", "l3", "l7"], (
        reading["missing_stmt_id"])
    # 两个方向都真的对上了 —— 缺的只是"层标签 → 台账号"那一格
    assert reading["rows_without_body"] == [] and reading["body_without_row"] == [], reading
