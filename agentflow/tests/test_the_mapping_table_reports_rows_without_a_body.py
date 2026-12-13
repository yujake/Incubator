# -*- coding: utf-8 -*-
"""没有正文时，对应表的逐行问题也必须被报出来（problems 不许被早退吞掉）。

## 这条判据守的是什么（真机读数）

projects/task-flt-2（2026-12-05/06）收工时：论文包里有 MAPPING.json（5 行）、
没有 main.tex，而表里第二行的 file 逐字就是 "main.tex"，
第一行与三条实验行的 file 是 code/exp/exp-00000N.py（包里也没有）。

当时读侧（papermapping.mapping_reading）返回：

    state=unknown · checked=true · rows=5 · problems=[]

—— 一条 mapping_file_missing 都没有。单独调 papermapping._row_checks(那一行) 却能报出
「表里 label='lem:p3-mod9-divisibility'（lemma 第 2 个）的 file 读不到：main.tex 在论文包里不存在」。

根因（papermapping.py 的 if not has_paper: 分支）：没有正文就提前 return，
逐行校验（_row_checks）根本没跑 ⇒ 表里的错被静默吞掉，读者只看到一句
unknown + problems: []。这正是本项目反复踩的那类坑：把「没查成」写成「没问题」。

## 判据的形状（正控 / 负控 / 反真空）

* 正控①：无正文 + 表里 file 指向不存在的 main.tex ⇒ problems 必须含
  mapping_file_missing 且点名那一行；state 仍是 unknown（fail-closed，不许变 pass）。
* 正控②：同一份工作区里，覆盖读数 in_ledger_not_in_paper.checked 必须是 False
  且 why 非空（没有正文就没法对照，不许报 checked=true + "台账里有而正文没印 N 条"）。
* 负控：有正文、表齐、文件都在 ⇒ problems 为空（不许因为这一改误伤正常包）。
"""
from __future__ import annotations

import json
import pathlib

from agentflow import papercompile as PC
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow.store import Store

TEX = (
    "\\documentclass{article}\n"
    "\\begin{document}\n"
    "\\section{Main}\n"
    "\\begin{lemma}\\label{lem:main}\n"
    "一条引理。\n"
    "\\end{lemma}\n"
    "\\end{document}\n"
)

LEDGER = {
    "statements": [
        {"stmt_id": "000004", "origin": "own_result", "proof_text": "引理的证明",
         "statement_text": "一条引理"},
    ],
    "experiments": [],
    "relations": [],
}


def _dump(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _workspace(root: pathlib.Path, *, with_tex: bool, file_rel: str) -> pathlib.Path:
    """造工作区：台账 + 论文包；`with_tex` 决定 `main.tex` 在不在。"""
    store = Store(root)
    store.init()
    for table, rows in LEDGER.items():
        path = root / "data" / str(S.TABLES[table]["file"])
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["rows"] = [dict(r) for r in rows]
        _dump(path, doc)
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    if with_tex:
        (package / PC.TEX_NAME).write_bytes(TEX.encode("utf-8"))
    row = {
        "kind": "lemma", "label": "lem:main", "env_no": 1,
        "ledger_id": "stmt:000004#p1", "proof_no": 1,
        "file": file_rel,
    }
    _dump(package / "MAPPING.json", {"rows": [row]})
    return root


def test_positive_a_missing_body_does_not_swallow_the_row_level_file_problem(
    tmp_path: pathlib.Path,
) -> None:
    """正控①：无正文 + `file` 指向不存在的 main.tex ⇒ problems 必须点名这一行。"""
    root = _workspace(tmp_path / "ws", with_tex=False, file_rel="main.tex")

    reading = PM.mapping_reading(root)

    kinds = [str(p.get("kind")) for p in reading.get("problems") or []]
    assert "mapping_file_missing" in kinds, (
        "没有正文时表里的 `file` 读不到，必须落一条 mapping_file_missing；"
        f"实际 problems={reading.get('problems')!r} · reason={reading.get('reason')!r}"
    )
    detail = " ".join(str(p.get("detail") or "") for p in reading["problems"]
                      if str(p.get("kind")) == "mapping_file_missing")
    assert "lem:main" in detail, detail
    assert "main.tex" in detail, detail
    # fail-closed：没有正文仍是 unknown，绝不因为"报了问题"就变 pass
    assert reading.get("state") == "unknown", reading.get("state")


def test_positive_the_coverage_reading_does_not_pretend_it_checked(tmp_path: pathlib.Path) -> None:
    """正控②：无正文时覆盖读数必须 `checked=False` 且写明为什么。"""
    root = _workspace(tmp_path / "ws", with_tex=False, file_rel="main.tex")

    reading = PM.mapping_reading(root)

    cell = reading.get("in_ledger_not_in_paper") or {}
    assert cell.get("checked") is False, (
        "没有正文就没有可对照的对象，覆盖读数不许写 checked=true："
        + repr(cell)
    )
    assert str(cell.get("why") or "").strip(), (
        "checked=False 必须写明为什么（没查成不是「没有缺口」）：" + repr(cell)
    )


def test_negative_control_a_clean_package_still_has_no_problems(tmp_path: pathlib.Path) -> None:
    """负控：正文在、`file` 也在 ⇒ problems 为空（不许误伤正常包）。"""
    root = _workspace(tmp_path / "ws", with_tex=True, file_rel="proofs/lem-main.tex")
    target = PM.package_dir(root) / "proofs" / "lem-main.tex"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"fixture\n")

    reading = PM.mapping_reading(root)

    assert [p for p in reading.get("problems") or [] if
            str(p.get("kind")) in ("mapping_file_missing", "mapping_unresolvable")] == [], (
        "干净包不许报 file/unresolvable：" + repr(reading.get("problems"))
    )
