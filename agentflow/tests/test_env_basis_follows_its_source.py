# -*- coding: utf-8 -*-
"""判据：每个 `corollary` / `proposition` / `lemma` 要交代依据（2026-12-15 业主裁定）。

业主裁定（逐字）：

    「G 在撰写论文时可根据行文逻辑自行决定选择引理、定理、命题、推论、例子等环境，
      不然你看当前产出论文中"推论 3.1"都不知道是根据什么推的」

于是两件事分开：

- 环境档位由 G 按行文逻辑在 theorem / lemma / proposition / corollary 里选（见
  `specs/g.py` 的环境那一段），对应表的 `kind` 跟着正文环境走；
- 但每个承重环境都要让读者顺着找到来源：`corollary` / `proposition` / `lemma`
  必须在陈述或它的证明里 `\\ref{…}` 到一个严格更早的环境（或同一环境的某一款），
  或者明写「首次给出」；自己的 `stmt:` 号不算来源。

判据产出的问题类别是 `mapping_env_basis_missing`（进 `mapping_reading.problems`）。

这一组守：

| # | 判据 | 红端 / 绿端造法 |
|---|---|---|
| 正控 1 | 推论 `\\ref` 到更早的定理 ⇒ 不报、整表 `state=pass` | 推论证明 `\\ref{thm:main}` |
| 正控 2 | 引理明写「首次给出」⇒ 不报 | 引理本体 `This lemma is first given here.` |
| 正控 3 | 命题的母依据是更早的定义 ⇒ 不报 | 命题证明 `\\ref{def:kreg}` |
| 正控 4 | 引更早定理的某一款（子 label）⇒ 不报 | 定理内 `\\label{thm:main-i}`，推论 `\\ref{thm:main-i}` |
| 正控 5 | 引理 `\\ref` 到更早的定理 ⇒ 不报 | 引理证明 `\\ref{thm:main}` |
| 负控 1 | 推论无 `\\ref`、无首次给出，只写自己的 stmt 号 ⇒ 报 | 形态同现场「推论不知据什么推」 |
| 负控 2 | 推论 `\\ref` 到后面才出现的定理 ⇒ 报 | 更早条件不满足 |
| 负控 3 | 推论 `\\ref` 自己的 label ⇒ 报 | 自己的 label 不是来源 |
| 负控 4 | 引理无 `\\ref`、无首次给出，且有独立证明 ⇒ 报 | 独立证明不等于交代来源 |
| 负控 5 | 推论只 `\\ref` 更早的定义 ⇒ 报 | definition 不能当推论的母定理 |
| 反真空 1 | 把 `env_basis_reading` 摘掉 ⇒ 负控 1 变绿 | 证明红来自这条判据 |
| 反真空 2 | 删掉目标环境 ⇒ 不再报 | 证明红来自目标环境，不是全局恒红 |
| 反真空 3 | `main.tex` 读不到 ⇒ `checked=False`（不是 pass） | 「没查成」不许读成「有来源」 |
| 反真空 4 | 正文其它地方有普通 `first` 字样 ⇒ 仍报 | 首次给出的词表必须窄 |
| 反真空 5 | 正文有目标环境 ⇒ `targets` 与目标数一致 | 扫不到不许静默绿 |

全部用例都在 `tmp_path` 下自建工作区，一个模型调用都不发。
"""
from __future__ import annotations

import json
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pytest  # noqa: E402

from agentflow import papercompile as PC  # noqa: E402
from agentflow import papermapping as PM  # noqa: E402
from agentflow.store import Store  # noqa: E402
import test_bearingdef_load_bearing_evidence as BD  # noqa: E402

KIND = PM.ENV_BASIS_MISSING


def _dump(path: pathlib.Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
                     .encode("utf-8"))


def _concept(sid: str) -> dict:
    return {
        "stmt_id": sid, "origin": "own_result", "kind": "concept",
        "statement_text": "记号约定。", "statement_full": "记号约定。",
        "proof_text": "",
        "bits": {"numeric": "na", "proof": False, "reviewed": False,
                 "formal": "na", "audited": False, "origin": "own_result",
                 "evidence": {}},
    }


def _row(kind: str, label: str, sid: str, env_no: int = 1) -> dict:
    row = {"kind": kind, "label": label, "env_no": env_no,
           "ledger_id": f"stmt:{sid}", "proof_no": 1,
           "citation_loc": {"file": "main.tex", "line_range": [1, 5]}}
    if kind not in ("definition",):
        row["file"] = "main.tex"
    else:
        row.pop("citation_loc")
        row["citation_loc_reason"] = "自产定义，无外部引文"
    return row


def _worked(sid: str, kind: str, manuscript: str) -> dict:
    """一条有稿有签的定理类命题（证、稿、签三件都齐）。"""
    return BD._statement(sid=sid, kind=kind, manuscript=manuscript, signed=True)


def _workspace(root: pathlib.Path, *, tex: str, rows: list[dict],
               statements: list[dict], works: list[tuple[str, str]]) -> pathlib.Path:
    root = pathlib.Path(root)
    store = Store(root)
    store.init()
    data = root / "data" / "statements.json"
    doc = json.loads(data.read_text(encoding="utf-8"))
    doc["rows"] = [dict(r) for r in statements]
    _dump(data, doc)
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / PC.TEX_NAME).write_bytes(tex.encode("utf-8"))
    for _sid, rel in works:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(BD.MANUSCRIPT_TEMPLATE.format(body=BD.BODY).encode("utf-8"))
    PM.write_package(root, [PM.Row(**dict(r)) for r in rows])
    return root


def _reading(root: pathlib.Path) -> dict:
    return PM.mapping_reading(root, workspace_root=root)


def _basis(reading: dict) -> list[dict]:
    return [p for p in reading.get("problems") or () if p.get("kind") == KIND]


def _tex(*blocks: str) -> str:
    return ("\\documentclass{article}\n"
            "\\begin{document}\n"
            + "\n".join(blocks) + "\n"
            "\\end{document}\n")


THEOREM = (
    "\\begin{theorem}\\label{thm:main}\n"
    "A statement.\n"
    "\\end{theorem}\n"
)

COROLLARY = (
    "\\begin{corollary}\\label{cor:lower}\n"
    "A consequence.\n"
    "\\end{corollary}\n"
)

LEMMA = (
    "\\begin{lemma}\\label{lem:aux}\n"
    "An auxiliary statement.\n"
    "\\end{lemma}\n"
)

PROPOSITION = (
    "\\begin{proposition}\\label{prop:main}\n"
    "A proposition.\n"
    "\\end{proposition}\n"
)

DEFINITION = (
    "\\begin{definition}\\label{def:kreg}\n"
    "A definition.\n"
    "\\end{definition}\n"
)

PROOF = "\\begin{proof}\n%s\n\\end{proof}\n"


def _one_kind_ws(root: pathlib.Path, *, kind: str, label: str,
                 body: str = "", tex: str | None = None) -> pathlib.Path:
    """一个目标环境（单条命题、有稿有签）的最小工作区。"""
    sid = "000010"
    manuscript = "manuscripts/B/b-proof-000010.md"
    rows = [_row(kind, label, sid)]
    text = tex if tex is not None else body
    return _workspace(root, tex=text, rows=rows,
                      statements=[_worked(sid, kind, manuscript)],
                      works=[(sid, manuscript)])


# ============================================================ 正控 1
def test_a_corollary_refers_to_an_earlier_theorem_and_the_table_passes(
        tmp_path: pathlib.Path) -> None:
    """正控 1：更早定理 → 推论 `\\ref` ⇒ 不报、整表 pass。"""
    tex = _tex(THEOREM, COROLLARY, PROOF % "By Theorem~\\ref{thm:main}.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("theorem", "thm:main", "000010", 1),
                            _row("corollary", "cor:lower", "000011", 1)],
                      statements=[_worked("000010", "theorem",
                                          "manuscripts/B/b-proof-000010.md"),
                                  _worked("000011", "corollary",
                                          "manuscripts/B/b-proof-000011.md")],
                      works=[("000010", "manuscripts/B/b-proof-000010.md"),
                             ("000011", "manuscripts/B/b-proof-000011.md")])
    reading = _reading(root)
    assert _basis(reading) == [], reading["problems"]
    assert reading["env_basis"]["checked"] is True, reading["env_basis"]
    assert reading["env_basis"]["targets"] == 1, reading["env_basis"]
    assert reading["state"] == "pass", (reading["reason"], reading["problems"])


# ============================================================ 正控 2
def test_a_lemma_marked_as_first_given_here_is_accepted(
        tmp_path: pathlib.Path) -> None:
    """正控 2：明写「首次给出」⇒ 不报（独立证明也一样）。"""
    lemma = ("\\begin{lemma}\\label{lem:aux}\n"
             "This lemma is first given here; its proof is below.\n"
             "\\end{lemma}\n")
    root = _one_kind_ws(tmp_path / "ws", kind="lemma", label="lem:aux",
                        body=_tex(lemma, PROOF % "Direct calculation."))
    reading = _reading(root)
    assert _basis(reading) == [], reading["problems"]
    assert reading["state"] == "pass", (reading["reason"], reading["problems"])


# ============================================================ 正控 3
def test_a_proposition_may_rest_on_an_earlier_definition(
        tmp_path: pathlib.Path) -> None:
    """正控 3：lemma / proposition 允许把更早的定义当依据（corollary 不允许）。"""
    tex = _tex(DEFINITION, PROPOSITION, PROOF % "By \\ref{def:kreg}.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("definition", "def:kreg", "000001", 1),
                            _row("proposition", "prop:main", "000011", 1)],
                      statements=[_concept("000001"),
                                  _worked("000011", "proposition",
                                          "manuscripts/B/b-proof-000011.md")],
                      works=[("000011", "manuscripts/B/b-proof-000011.md")])
    reading = _reading(root)
    assert _basis(reading) == [], reading["problems"]


# ============================================================ 正控 4
def test_a_corollary_may_refer_to_an_earlier_theorems_sub_label(
        tmp_path: pathlib.Path) -> None:
    """正控 4：引更早定理的某一款（子 label）也算交代来源。"""
    theorem = ("\\begin{theorem}\\label{thm:main}\n"
               "A statement.\\label{thm:main-i}\n"
               "\\end{theorem}\n")
    tex = _tex(theorem, COROLLARY, PROOF % "By \\ref{thm:main-i}.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("theorem", "thm:main", "000010", 1),
                            _row("corollary", "cor:lower", "000011", 1)],
                      statements=[_worked("000010", "theorem",
                                          "manuscripts/B/b-proof-000010.md"),
                                  _worked("000011", "corollary",
                                          "manuscripts/B/b-proof-000011.md")],
                      works=[("000010", "manuscripts/B/b-proof-000010.md"),
                             ("000011", "manuscripts/B/b-proof-000011.md")])
    reading = _reading(root)
    assert _basis(reading) == [], reading["problems"]


# ============================================================ 正控 5
def test_a_lemma_may_rest_on_an_earlier_theorem(tmp_path: pathlib.Path) -> None:
    """正控 5：引理 `\\ref` 到更早的定理 ⇒ 不报。"""
    tex = _tex(THEOREM, LEMMA, PROOF % "By \\ref{thm:main}.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("theorem", "thm:main", "000010", 1),
                            _row("lemma", "lem:aux", "000011", 1)],
                      statements=[_worked("000010", "theorem",
                                          "manuscripts/B/b-proof-000010.md"),
                                  _worked("000011", "lemma",
                                          "manuscripts/B/b-proof-000011.md")],
                      works=[("000010", "manuscripts/B/b-proof-000010.md"),
                             ("000011", "manuscripts/B/b-proof-000011.md")])
    reading = _reading(root)
    assert _basis(reading) == [], reading["problems"]


# ============================================================ 负控 1
def test_a_corollary_with_only_its_own_ledger_number_is_red(
        tmp_path: pathlib.Path) -> None:
    """负控 1：无 `\\ref`、无首次给出，只有自己的 `stmt:` 号 ⇒ 报，且整表 fail。"""
    cor = ("\\begin{corollary}\\label{cor:lower}\n"
           "A consequence. (Ledger entry \\texttt{stmt:000010}.)\n"
           "\\end{corollary}\n")
    root = _one_kind_ws(tmp_path / "ws", kind="corollary", label="cor:lower",
                        body=_tex(cor, PROOF % "A direct construction."))
    reading = _reading(root)
    bad = _basis(reading)
    assert len(bad) == 1, reading["problems"]
    assert bad[0]["label"] == "cor:lower", bad[0]
    assert reading["env_basis"]["targets"] == 1, reading["env_basis"]
    assert reading["env_basis"]["problematic"] == ["cor:lower"], reading["env_basis"]
    assert reading["state"] == "fail", reading["reason"]


# ============================================================ 负控 2
def test_a_corollary_that_refers_to_a_later_theorem_is_red(
        tmp_path: pathlib.Path) -> None:
    """负控 2：`\\ref` 到后面才出现的定理 ⇒ 更早条件不满足，仍报。"""
    tex = _tex(COROLLARY, THEOREM, PROOF % "By \\ref{thm:main}.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("theorem", "thm:main", "000010", 1),
                            _row("corollary", "cor:lower", "000011", 1)],
                      statements=[_worked("000010", "theorem",
                                          "manuscripts/B/b-proof-000010.md"),
                                  _worked("000011", "corollary",
                                          "manuscripts/B/b-proof-000011.md")],
                      works=[("000010", "manuscripts/B/b-proof-000010.md"),
                             ("000011", "manuscripts/B/b-proof-000011.md")])
    reading = _reading(root)
    assert [p["label"] for p in _basis(reading)] == ["cor:lower"], reading["problems"]


# ============================================================ 负控 3
def test_a_corollary_that_refers_to_its_own_label_is_red(
        tmp_path: pathlib.Path) -> None:
    """负控 3：`\\ref{自己的 label}` 不是来源 ⇒ 报。"""
    tex = _tex(COROLLARY, PROOF % "By \\ref{cor:lower}.")
    root = _one_kind_ws(tmp_path / "ws", kind="corollary", label="cor:lower",
                        body=tex)
    reading = _reading(root)
    assert [p["label"] for p in _basis(reading)] == ["cor:lower"], reading["problems"]


# ============================================================ 负控 4
def test_a_self_contained_lemma_without_a_basis_is_red(
        tmp_path: pathlib.Path) -> None:
    """负控 4：独立证明不等于交代来源 ⇒ 无 `\\ref`、无首次给出就报。"""
    root = _one_kind_ws(tmp_path / "ws", kind="lemma", label="lem:aux",
                        body=_tex(LEMMA, PROOF % "An independent proof."))
    reading = _reading(root)
    assert [p["label"] for p in _basis(reading)] == ["lem:aux"], reading["problems"]


# ============================================================ 负控 5
def test_a_corollary_may_not_rest_on_a_definition(tmp_path: pathlib.Path) -> None:
    """负控 5：推论只 `\\ref` 更早的定义 ⇒ definition 不能当母定理 ⇒ 报。"""
    tex = _tex(DEFINITION, COROLLARY, PROOF % "By \\ref{def:kreg}.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("definition", "def:kreg", "000001", 1),
                            _row("corollary", "cor:lower", "000011", 1)],
                      statements=[_concept("000001"),
                                  _worked("000011", "corollary",
                                          "manuscripts/B/b-proof-000011.md")],
                      works=[("000011", "manuscripts/B/b-proof-000011.md")])
    reading = _reading(root)
    assert [p["label"] for p in _basis(reading)] == ["cor:lower"], reading["problems"]


# ============================================================ 反真空 1
def test_removing_the_basis_check_makes_the_negative_control_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空 1：把这条检查摘掉 ⇒ 负控 1 必须变绿（否则红不是它给的）。"""
    cor = ("\\begin{corollary}\\label{cor:lower}\n"
           "A consequence. (Ledger entry \\texttt{stmt:000010}.)\n"
           "\\end{corollary}\n")
    root = _one_kind_ws(tmp_path / "ws", kind="corollary", label="cor:lower",
                        body=_tex(cor, PROOF % "A direct construction."))
    monkeypatch.setattr(PM, "env_basis_reading",
                        lambda *a, **k: ({"checked": True, "targets": 0,
                                          "problematic": [], "why": ""}, []))
    reading = _reading(root)
    assert _basis(reading) == [], reading["problems"]
    assert reading["state"] == "pass", (reading["reason"], reading["problems"])


# ============================================================ 反真空 2
def test_deleting_the_target_environment_removes_the_finding(
        tmp_path: pathlib.Path) -> None:
    """反真空 2：删掉目标环境（连同它的行）⇒ 不再报这一条。"""
    root = _one_kind_ws(tmp_path / "ws", kind="corollary", label="cor:lower",
                        body=_tex(COROLLARY, PROOF % "A direct construction."))
    assert [p["label"] for p in _basis(_reading(root))] == ["cor:lower"]
    tex = _tex(PROOF % "A direct construction.")
    rows = [_row("theorem", "thm:main", "000010", 1)]
    root2 = _workspace(tmp_path / "ws2", tex=tex, rows=rows,
                       statements=[_worked("000010", "theorem",
                                           "manuscripts/B/b-proof-000010.md")],
                       works=[("000010", "manuscripts/B/b-proof-000010.md")])
    reading = _reading(root2)
    assert _basis(reading) == [], reading["problems"]
    assert reading["env_basis"]["targets"] == 0, reading["env_basis"]


# ============================================================ 反真空 3
def test_a_missing_main_tex_is_unchecked_not_pass(tmp_path: pathlib.Path) -> None:
    """反真空 3：`main.tex` 不在 ⇒ `checked=False`（不是「都有来源」）。"""
    root = _one_kind_ws(tmp_path / "ws", kind="corollary", label="cor:lower",
                        body=_tex(COROLLARY, PROOF % "A direct construction."))
    (PM.package_dir(root) / PC.TEX_NAME).unlink()
    reading, problems = PM.env_basis_reading(root)
    assert reading["checked"] is False, reading
    assert reading["targets"] == 0, reading
    assert problems == [], problems
    assert reading["why"].strip()
    # 整表这一格也必须显形（不是只靠状态 unknown 的沉默）：
    table = _reading(root)
    assert table["env_basis"]["checked"] is False, table["env_basis"]
    assert table["state"] == "unknown", table["reason"]


# ============================================================ 反真空 4
def test_an_ordinary_word_first_elsewhere_is_not_a_basis(
        tmp_path: pathlib.Path) -> None:
    """反真空 4：正文别处有普通 “first” 字样，目标环境仍无来源 ⇒ 仍报。"""
    cor = ("\\begin{corollary}\\label{cor:lower}\n"
           "A consequence.\n"
           "\\end{corollary}\n")
    tex = _tex("This is the first theorem in the paper.", cor,
               PROOF % "A direct construction.")
    root = _one_kind_ws(tmp_path / "ws", kind="corollary", label="cor:lower",
                        body=tex)
    reading = _reading(root)
    assert [p["label"] for p in _basis(reading)] == ["cor:lower"], reading["problems"]


# ============================================================ 反真空 5
def test_the_target_count_matches_the_environments_in_the_body(
        tmp_path: pathlib.Path) -> None:
    """反真空 5：`targets` 与正文里目标环境的条数一致（扫不到不许静默绿）。"""
    tex = _tex(COROLLARY, LEMMA, PROPOSITION,
               PROOF % "Direct.")
    root = _workspace(tmp_path / "ws", tex=tex,
                      rows=[_row("corollary", "cor:lower", "000011", 1),
                            _row("lemma", "lem:aux", "000012", 1),
                            _row("proposition", "prop:main", "000013", 1)],
                      statements=[_worked("000011", "corollary",
                                          "manuscripts/B/b-proof-000011.md"),
                                  _worked("000012", "lemma",
                                          "manuscripts/B/b-proof-000012.md"),
                                  _worked("000013", "proposition",
                                          "manuscripts/B/b-proof-000013.md")],
                      works=[("000011", "manuscripts/B/b-proof-000011.md"),
                             ("000012", "manuscripts/B/b-proof-000012.md"),
                             ("000013", "manuscripts/B/b-proof-000013.md")])
    reading = _reading(root)
    assert reading["env_basis"]["checked"] is True, reading["env_basis"]
    assert reading["env_basis"]["targets"] == 3, reading["env_basis"]
    # 三个都没来源 ⇒ 三个都被点名（不是只报第一个就停）。
    assert sorted(p["label"] for p in _basis(reading)) == [
        "cor:lower", "lem:aux", "prop:main"], reading["problems"]


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
