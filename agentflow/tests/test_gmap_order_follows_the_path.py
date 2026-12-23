# -*- coding: utf-8 -*-
"""GMAP 判据（2026-11-26 业主设计）：编号由 C 的路径驱动，正文先后必须是依赖 DAG 的拓扑序。

## 这一组守什么

业主原话：「G 按 C 给的路径行文；进入正文后重新标号（如 概念1.1 / 引理3.1 / 定理3.3）；
并维护对应表：文中条目依次 → 库中编号 → 具体文件的相对路径。允许 G 相对自由：不必把
概念都堆到开头、长篇可按语义分章。」

于是这一组只核两件结构事实（都不设阈值、都不读模型）：

| # | 判据 | 红端造法 |
|---|---|---|
| a | 依赖 DAG 的拓扑序：前提使用之前出现（`order.dag`） | 把被依赖的定义挪到使用它的定理之后 |
| b | 编号按 C 的路径：章内先后 == 路径位次、`章.序` 编号随正文递增（`order.path`） | 同一章里把两条独立条目的先后对调（不重编号） |
| c | C 说这条路径自足 ⇒ 路径上的每个节点都要有一行 | 删掉一个被依赖的定义（连同它在正文里的那一段） |
| d | 三态：C 的报告读不到 / 表里没声明 `path_order` ⇒ `checked=False`（不是"顺序没问题"） | 不给 `analysis_reports` |
| e | 声明必须与台账报告逐字相同 | 把 `path_order` 改一个节点 |
| f | 定义行（`kind="definition"`）：没有证明稿 ⇒ `file` 不是必填格；但 `ledger_id` 仍必填 | 定义行不给 `ledger_id` / 定理行不给 `file` |
| g | 产品路径：`doc.write_mapping` 收 `path_order` 并把它写进 `MAPPING.json`；读侧同一判据 | 走工具层写一张反序的表 ⇒ `state=fail` + `mapping_order_off_path` |

## 为什么这一组不是"再写一遍孤儿判据"

`_orphan_problems` 判的是"正文里的环境 ↔ 表里的行"这一一对应（谁在、谁不在）；
这里判的是先后（谁该在谁前面）与编号（那个先后有没有被如实编号）。两件事分开：
环境齐了而顺序颠倒，是这一组独有的红。

全部用例在 `tmp_path` 下自建工作区，一个模型调用都不发。
"""
from __future__ import annotations

import hashlib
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

#: 两条定义与两条定理（定义是 concept 行，定理是自产 + 有稿 + 已签）。
D1, D2, T1, T2 = "000001", "000002", "000003", "000004"

PROOF_BODY = {
    T1: "由定义一与定义二直接可得。",
    T2: "由定理一推出。",
}

MANUSCRIPT = {
    T1: "manuscripts/B/b-proof-000003.md",
    T2: "manuscripts/B/b-proof-000004.md",
}

MANUSCRIPT_TEMPLATE = (
    "# B 的证明手稿\n"
    "\n"
    "## 命题\n"
    "\n"
    "命题正文。\n"
    "\n"
    "## 证明\n"
    "\n"
    "{body}\n"
)


def _proof_sha(body: str) -> str:
    return hashlib.sha256(body.strip().encode("utf-8")).hexdigest()


def _concept(sid: str, text: str) -> dict:
    return {
        "stmt_id": sid, "origin": "own_result", "kind": "concept",
        "statement_text": text, "statement_full": text, "proof_text": "",
        "bits": {"numeric": "na", "proof": False, "reviewed": False,
                 "formal": "na", "audited": False, "origin": "own_result",
                 "evidence": {}},
    }


def _theorem(sid: str) -> dict:
    body = PROOF_BODY[sid]
    sha = _proof_sha(body)
    return {
        "stmt_id": sid, "origin": "own_result", "kind": "theorem",
        "statement_text": "承重命题", "statement_full": "承重命题的完整陈述。",
        "proof_text": body, "proof_no": 1, "proof_sha256": sha,
        "manuscript_id": sid,
        "manuscripts": {"1": MANUSCRIPT[sid]},
        "bits": {"numeric": "na", "proof": True, "reviewed": True,
                 "formal": "na", "audited": False, "origin": "own_result",
                 "evidence": {"proof_source": "own",
                              "reviewed_by_proof": {"1": True},
                              "reviewed_sha_by_proof": {"1": sha},
                              "reviewed_by": {"verifier": "V", "verdict": "成立",
                                              "proof_no": 1, "proof_sha256": sha}}},
    }


#: 正文：§1 两条定义，§2 两条定理。定义是 concept 行，定理各自带稿与签。
TEX_CLEAN = (
    "\\documentclass{article}\n"
    "\\newtheorem{theorem}{Theorem}\n"
    "\\newtheorem{definition}{Definition}\n"
    "\\begin{document}\n"
    "\\section{Preliminaries}\n"
    "\\begin{definition}\\label{definition:1.1}\n"
    "定义一。\n"
    "\\end{definition}\n"
    "\\begin{definition}\\label{definition:1.2}\n"
    "定义二。\n"
    "\\end{definition}\n"
    "\\section{Main results}\n"
    "\\begin{theorem}\\label{theorem:2.1}\n"
    "定理一。\n"
    "\\end{theorem}\n"
    "\\begin{theorem}\\label{theorem:2.2}\n"
    "定理二。\n"
    "\\end{theorem}\n"
    "\\end{document}\n"
)

#: 红端 a 的正文：定义一被挪到 §2、排在用到它的定理一之后（其余不动）。
TEX_DEFINITION_AFTER_ITS_USER = (
    "\\documentclass{article}\n"
    "\\newtheorem{theorem}{Theorem}\n"
    "\\newtheorem{definition}{Definition}\n"
    "\\begin{document}\n"
    "\\section{Preliminaries}\n"
    "\\begin{theorem}\\label{theorem:1.1}\n"
    "定理一。\n"
    "\\end{theorem}\n"
    "\\section{Main results}\n"
    "\\begin{definition}\\label{definition:2.1}\n"
    "定义一。\n"
    "\\end{definition}\n"
    "\\begin{definition}\\label{definition:2.2}\n"
    "定义二。\n"
    "\\end{definition}\n"
    "\\begin{theorem}\\label{theorem:2.3}\n"
    "定理二。\n"
    "\\end{theorem}\n"
    "\\end{document}\n"
)

#: 红端 b 的正文：同一章里两条独立定义对调（路径上定义二在后、定义一在前）。
TEX_SWAPPED_IN_CHAPTER = TEX_CLEAN.replace(
    "\\begin{definition}\\label{definition:1.1}\n定义一。\n\\end{definition}\n"
    "\\begin{definition}\\label{definition:1.2}\n定义二。\n\\end{definition}\n",
    "\\begin{definition}\\label{definition:1.1}\n定义二。\n\\end{definition}\n"
    "\\begin{definition}\\label{definition:1.2}\n定义一。\n\\end{definition}\n",
)

#: C 的路径（`proof_path.plan_path` 的 `order`）：定义一 → 定义二 → 定理一 → 定理二。
PATH_ORDER: list[str] = [f"stmt:{D1}", f"stmt:{D2}", f"stmt:{T1}", f"stmt:{T2}"]

#: 台账里那一份 C 报告的 `payload.order`（与 `path_order` 逐字相同）。
REPORT_ORDER = [{"node": node, "kind": "x", "label": node} for node in PATH_ORDER]


def _rows(*, swapped: bool = False, drop_d2: bool = False) -> list[dict]:
    """对应表四行（`kind=definition` 的定义行没有 `file` —— 它没有证明稿）。"""
    defs = [
        {"kind": "definition", "label": "definition:1.1", "env_no": 1,
         "ledger_id": f"stmt:{D1}", "proof_no": 1,
         "citation_loc_reason": "自产定义，无外部引文"},
        {"kind": "definition", "label": "definition:1.2", "env_no": 2,
         "ledger_id": f"stmt:{D2}", "proof_no": 1,
         "citation_loc_reason": "自产定义，无外部引文"},
    ]
    if swapped:
        # 正文里先印定义二、后印定义一 ⇒ 两行的 env_no / label 跟着换。
        defs = [
            {"kind": "definition", "label": "definition:1.1", "env_no": 1,
             "ledger_id": f"stmt:{D2}", "proof_no": 1,
             "citation_loc_reason": "自产定义，无外部引文"},
            {"kind": "definition", "label": "definition:1.2", "env_no": 2,
             "ledger_id": f"stmt:{D1}", "proof_no": 1,
             "citation_loc_reason": "自产定义，无外部引文"},
        ]
    if drop_d2:
        defs = [dict(defs[0])]
    theorems = [
        {"kind": "theorem", "label": "theorem:2.1", "env_no": 1,
         "ledger_id": f"stmt:{T1}", "proof_no": 1, "file": "main.tex",
         "citation_loc_reason": "自产定理，无外部引文"},
        {"kind": "theorem", "label": "theorem:2.2", "env_no": 2,
         "ledger_id": f"stmt:{T2}", "proof_no": 1, "file": "main.tex",
         "citation_loc_reason": "自产定理，无外部引文"},
    ]
    return defs + theorems


#: 依赖：定义一 → 定理一、定义二 → 定理一、定理一 → 定理二（前提 → 使用它的人）。
DEPENDENCIES: list[dict] = [
    {"dep_id": "000000", "used_by": f"stmt:{T1}#p1", "kind": "definition",
     "label": f"stmt:{D1}", "source_stmt_id": D1, "status": "closed"},
    {"dep_id": "000001", "used_by": f"stmt:{T1}#p1", "kind": "definition",
     "label": f"stmt:{D2}", "source_stmt_id": D2, "status": "closed"},
    {"dep_id": "000002", "used_by": f"stmt:{T2}#p1", "kind": "theorem",
     "label": f"stmt:{T1}", "source_stmt_id": T1, "status": "closed"},
]

#: 台账里那一份 C 报告（`analysis.register_report(kind="proof_chain")` 的落点形状）。
REPORTS: list[dict] = [
    {"report_id": "000000", "kind": "proof_chain", "request": "两个目标的最短路径",
     "summary": "一条去重自足路径，4 个条目", "created_at": "2026-11-26T10:00:00+08:00",
     "payload": {"checked": True, "order": REPORT_ORDER}},
]


def _dump_table(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    path = root / "data" / str(table)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"] = [dict(row) for row in rows]
    path.write_bytes((json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _workspace(root: pathlib.Path, *, tex: str = TEX_CLEAN,
               rows: list[dict] | None = None,
               path_order: list[str] | None = None,
               reports: list[dict] | None = None,
               dependencies: list[dict] | None = None,
               write: bool = True) -> pathlib.Path:
    """造一个工作区：台账（命题 / 依赖 / C 报告）+ 正文 + 包里那行 + 手稿。

    `write=True` 时走产品写口（`write_package`，会按台账现读现填那几格）；
    `write=False` 时什么都不写（测"表都没有"那一档）。
    """
    root = pathlib.Path(root)
    store = Store(root)
    store.init()
    _dump_table(root, "statements.json",
                [_concept(D1, "定义一。"), _concept(D2, "定义二。"),
                 _theorem(T1), _theorem(T2)])
    _dump_table(root, "dependencies.json",
                DEPENDENCIES if dependencies is None else dependencies)
    _dump_table(root, "analysis_reports.json", REPORTS if reports is None else reports)
    package = PM.package_dir(root)
    package.mkdir(parents=True, exist_ok=True)
    (package / PC.TEX_NAME).write_bytes(tex.encode("utf-8"))
    for sid, rel in MANUSCRIPT.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            MANUSCRIPT_TEMPLATE.format(body=PROOF_BODY[sid]).encode("utf-8"))
    if write:
        PM.write_package(root, [PM.Row(**dict(r)) for r in (rows or _rows())],
                         workspace_root=root,
                         path_order=PATH_ORDER if path_order is None else path_order)
    return root


def _kinds(reading: dict) -> list[str]:
    return [str(p.get("kind")) for p in reading.get("problems") or ()]


def _reading(root: pathlib.Path) -> dict:
    return PM.mapping_reading(root, workspace_root=root)


# ============================================================ 0 绿端：真彩排那一档的结构
def test_the_clean_paper_passes_and_the_order_axis_is_checked(
        tmp_path: pathlib.Path) -> None:
    """绿端：干净的一篇 ⇒ `state=pass`，且顺序两问都真的判了（`checked=True`）。"""
    root = _workspace(tmp_path / "ws")
    reading = _reading(root)
    assert reading["state"] == "pass", (reading["reason"], reading["problems"])
    order = reading["order"]
    assert order["checked"] is True, order
    assert order["dag"]["checked"] is True, order["dag"]
    assert order["dag"]["checked_edges"] == 3, order["dag"]
    assert order["path"]["checked"] is True, order["path"]
    assert order["path"]["source_report"] == "000000", order["path"]
    assert order["path"]["nodes"] == 4, order["path"]
    assert order["path"]["chapters"] == 2, order["path"]
    assert order["path"]["numbering"]["numbered"] == 4, order["path"]
    assert _kinds(reading) == [], reading["problems"]


# ============================================================ a 红端：依赖被颠倒
def test_a_definition_moved_after_its_user_turns_the_dag_axis_red(
        tmp_path: pathlib.Path) -> None:
    """红端 a：把被依赖的定义挪到使用它的定理之后 ⇒ `mapping_order_not_topological`。

    章内顺序这一问在这一份现场里是绿的（§1 只有定理一、§2 里定义一/定义二/定理二 的
    路径位次递增）—— 所以红只能是"依赖被颠倒"这一条造成的，不是两条判据一起响。
    """
    rows = [
        # 定义一挪到 §2 之后，两条定义的正文次序变了：定义一仍是第 1 个 definition。
        {"kind": "definition", "label": "definition:2.1", "env_no": 1,
         "ledger_id": f"stmt:{D1}", "proof_no": 1,
         "citation_loc_reason": "自产定义，无外部引文"},
        {"kind": "definition", "label": "definition:2.2", "env_no": 2,
         "ledger_id": f"stmt:{D2}", "proof_no": 1,
         "citation_loc_reason": "自产定义，无外部引文"},
        {"kind": "theorem", "label": "theorem:1.1", "env_no": 1,
         "ledger_id": f"stmt:{T1}", "proof_no": 1, "file": "main.tex",
         "citation_loc_reason": "自产定理，无外部引文"},
        {"kind": "theorem", "label": "theorem:2.3", "env_no": 2,
         "ledger_id": f"stmt:{T2}", "proof_no": 1, "file": "main.tex",
         "citation_loc_reason": "自产定理，无外部引文"},
    ]
    root = _workspace(tmp_path / "ws", tex=TEX_DEFINITION_AFTER_ITS_USER, rows=rows)
    reading = _reading(root)
    kinds = _kinds(reading)
    assert "mapping_order_not_topological" in kinds, reading["problems"]
    assert "mapping_order_off_path" not in kinds, (
        "章内顺序这一问不该跟着红 —— 否则这一条分不清是拓扑序坏了还是编号坏了",
        reading["problems"])
    assert reading["state"] == "fail", reading["reason"]


# ============================================================ b 红端：章内顺序
def test_swapping_two_rows_inside_a_chapter_turns_the_path_axis_red(
        tmp_path: pathlib.Path) -> None:
    """红端 b：同一章里两条没有依赖关系的条目对调 ⇒ 只有 `mapping_order_off_path`。

    依赖 DAG 那一问在这份现场里是绿的（三条边都没被颠倒，定义→定理一 的先后仍对）。
    所以这一条守的是"章内顺序 == 路径位次"，不会被拓扑序那条判据代劳。
    """
    root = _workspace(tmp_path / "ws", tex=TEX_SWAPPED_IN_CHAPTER,
                      rows=_rows(swapped=True))
    reading = _reading(root)
    kinds = _kinds(reading)
    assert "mapping_order_off_path" in kinds, reading["problems"]
    assert "mapping_order_not_topological" not in kinds, reading["problems"]
    assert reading["order"]["dag"]["checked"] is True, reading["order"]["dag"]


# ============================================================ c 红端：路径上的节点没有行
def test_a_path_node_without_a_row_is_red(tmp_path: pathlib.Path) -> None:
    """红端 c：C 说这条路径自足，而表里少了一个被依赖的定义 ⇒ `mapping_order_missing_node`。"""
    tex = TEX_CLEAN.replace(
        "\\begin{definition}\\label{definition:1.2}\n定义二。\n\\end{definition}\n", "")
    rows = []
    for row in _rows(drop_d2=True):
        # 定义一之后那条定义不再存在 ⇒ 定理行不动（它们不占定义编号）。
        rows.append(row)
    root = _workspace(tmp_path / "ws", tex=tex, rows=rows)
    reading = _reading(root)
    kinds = _kinds(reading)
    assert "mapping_order_missing_node" in kinds, reading["problems"]
    assert f"stmt:{D2}" in " ".join(str(p.get("detail")) for p in reading["problems"]), (
        "拒信要点名缺的是哪一个节点", reading["problems"])


# ============================================================ d 三态：没查成不是没问题
def test_no_c_report_is_unchecked_and_never_reads_as_order_ok(
        tmp_path: pathlib.Path) -> None:
    """三态 d：台账里没有 C 的报告 ⇒ `order.path.checked=False`（不是"顺序没问题"）。"""
    root = _workspace(tmp_path / "ws", reports=[])
    reading = _reading(root)
    order = reading["order"]
    assert order["path"]["checked"] is False, order["path"]
    assert order["checked"] is False, order
    assert order["why"], "没查成必须说清缺什么（空 why 会被读成「查过了没问题」）"
    assert "没查成" in order["why"], order["why"]
    assert "没查成" in reading["reason"], reading["reason"]
    # 依赖 DAG 那一问的材料在盘上 ⇒ 它照样判了（两问各自的三态，不互相顶替）。
    assert order["dag"]["checked"] is True, order["dag"]


def test_no_declared_path_is_unchecked_too(tmp_path: pathlib.Path) -> None:
    """三态 d 的另一半：G 没在表里给 `path_order` ⇒ 同样 `checked=False`。"""
    root = _workspace(tmp_path / "ws", path_order=[])
    reading = _reading(root)
    assert reading["order"]["path"]["checked"] is False, reading["order"]["path"]
    assert "path_order" in reading["order"]["why"], reading["order"]["why"]


def test_a_declared_path_that_matches_no_report_is_red(tmp_path: pathlib.Path) -> None:
    """红端 e：台账读得到、而声明的路径对不上任何一份报告 ⇒ 这不是"没查成"，是声明是假的。"""
    declared = [f"stmt:{D2}", f"stmt:{D1}", f"stmt:{T1}", f"stmt:{T2}"]
    root = _workspace(tmp_path / "ws",
                      rows=_rows(swapped=True), path_order=declared)
    reading = _reading(root)
    assert "mapping_order_off_path" in _kinds(reading), reading["problems"]


# ============================================================ f 定义行的必填格
def test_a_definition_row_may_omit_the_manuscript_but_not_the_ledger_id(
        tmp_path: pathlib.Path) -> None:
    """f：定义行免 `file`、不免 `ledger_id`；定理行仍要 `file`（kind 条件必填的边界两侧）。"""
    definition = {"kind": "definition", "label": "definition:1.1", "env_no": 1,
                  "ledger_id": f"stmt:{D1}", "proof_no": 1}
    parsed, problems = PM.parse_rows({"rows": [definition]})
    assert not problems, problems
    assert parsed[0].file == "", parsed[0]

    without_ledger = {k: v for k, v in definition.items() if k != "ledger_id"}
    _parsed, problems = PM.parse_rows({"rows": [without_ledger]})
    assert problems and "ledger_id" in str(problems[0]["detail"]), problems

    theorem = {"kind": "theorem", "label": "theorem:2.1", "env_no": 1,
               "ledger_id": f"stmt:{T1}", "proof_no": 1}
    _parsed, problems = PM.parse_rows({"rows": [theorem]})
    assert problems and "file" in str(problems[0]["detail"]), (
        "定理行没有证明稿必须被拒 —— 免 file 只对定义行成立", problems)

    # 定义行给了 `file` 就照样核：指到包内不存在的文件仍是红的。
    root = _workspace(tmp_path / "ws")
    rows = _rows()
    rows[0] = dict(rows[0], file="proofs/not-there.md")
    PM.write_package(root, [PM.Row(**dict(r)) for r in rows], workspace_root=root,
                     path_order=PATH_ORDER)
    reading = _reading(root)
    assert "mapping_file_missing" in _kinds(reading), reading["problems"]


# ============================================================ g 产品路径（工具层）
def _registry(root: pathlib.Path):
    """G 的工具面（装配期钉住工作区根：`doc.write_mapping` 只写 `<项目根>/out/package/`）。"""
    from agentflow.store import Store
    from agentflow.tools import build_registry
    return build_registry(store=Store(root), workspace_root=root,
                          roles=("G",)).registry


def test_the_product_tool_takes_the_path_and_writes_it_into_the_table(
        tmp_path: pathlib.Path) -> None:
    """g：`doc.write_mapping(path_order=…)` 把路径写进 `MAPPING.json`，读侧同一判据判成绿。"""
    root = _workspace(tmp_path / "ws", write=False)
    res = _registry(root).call("doc.write_mapping", role="G", project=".",
                               rows=_rows(), path_order=PATH_ORDER)
    assert res.ok is True, (res.error, res.meta)
    data = res.data or {}
    assert data.get("state") == "pass", (data.get("reason"), data.get("problems"))
    assert (data.get("order") or {}).get("checked") is True, data.get("order")
    payload = json.loads(PM.mapping_paths(root)[0].read_text(encoding="utf-8"))
    assert payload.get(PM.PATH_ORDER_FIELD) == PATH_ORDER, payload.keys()


def test_the_product_tool_reports_the_reversed_chapter_as_red(
        tmp_path: pathlib.Path) -> None:
    """g 的红端：走工具层写一张"章内反序"的表 ⇒ `state=fail` + `mapping_order_off_path`。"""
    root = _workspace(tmp_path / "ws", tex=TEX_SWAPPED_IN_CHAPTER, write=False)
    res = _registry(root).call("doc.write_mapping", role="G", project=".",
                               rows=_rows(swapped=True), path_order=PATH_ORDER)
    assert res.ok is False, (res.error, res.meta)
    assert res.meta.get("kind") == "mapping_not_clean", res.meta
    kinds = [str(p.get("kind")) for p in res.meta.get("problems") or ()]
    assert "mapping_order_off_path" in kinds, res.meta.get("problems")
    order = res.meta.get("order") or {}
    assert (order.get("path") or {}).get("checked") is True, order


# ============================================================ g 定义行的 File（2026-12-23）
def test_g_definition_rows_get_the_stating_tex_file(tmp_path: pathlib.Path) -> None:
    """业主 2026-12-23「概念类的 File 没有写」：定义行 `file` 不再留空，填定义所在正文。

    写侧（`write_mapping`）把空 `file` 补成 `main.tex`；`mapping_cells` 按正文环境给
    `file` 与来源；附录 File 列对定义行印出 `main.tex`（旧表空值也回落）。
    """
    root = _workspace(tmp_path)
    rows, problems = PM.parse_rows(
        json.loads(PM.mapping_paths(root)[0].read_text(encoding="utf-8")))
    assert not problems, problems
    defs = [row for row in rows if row.kind == "definition"]
    assert defs, [row.kind for row in rows]
    assert all(row.file == "main.tex" for row in defs), [(row.label, row.file) for row in defs]

    cells = PM.mapping_cells(root, statement_id=defs[0].ledger_id)
    got = cells.get("cells") or {}
    assert got.get("file") == "main.tex", (got.get("file"), cells.get("problems"))
    assert "定义环境" in str((cells.get("sources") or {}).get("file") or "")

    appendix = PM.render_appendix(rows, project_root=root, language="en")
    definition_lines = [line for line in appendix.splitlines()
                        if line.lstrip().startswith("{\\raggedright definit")]
    assert definition_lines and all(
        "main." in line and "tex" in line for line in definition_lines), definition_lines

    # 旧表里定义行 `file` 还是空：附录这一格也回落 main.tex，不再印空白。
    legacy = PM.Row(kind="definition", label=defs[0].label, env_no=1,
                    ledger_id=defs[0].ledger_id, proof_no=1, file="")
    assert PM._appendix_file_cell(legacy, {}) == "main.tex"


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
