# -*- coding: utf-8 -*-
"""B 那条腿的依赖面：落稿带得过去、补得进去、幂等（2026-12-01，R4/R5）。

## 现场（`agentflow/temp/forensic-deps/REPORT.md` Q3 / R5）

B 的落稿点把 `source_manuscript` 当正文解析，而它在线上是路径
（`specs/b.py` 的 ActionSpec；真机 `projects/paper-rewrite-2` 28 次
`own.land_manuscript` 里 19 次填的是路径）⇒ `_dependency_rows` 拿到的是一个路径串、
`parse_dependency_section` 说"没有那一节" ⇒ B 稿的 `## 依赖` 恒为空表（真机 29 份
B 稿里 28 份是空表 + 那一句渲染兜底）。而 `land_manuscript` 的形参面上根本没有
`dependencies` 这一格 ⇒ 业主写进框架的"优化时补充依赖面"这条义务（
`optimize_prompts.py:141-149`）在 B 这一侧发不出去。

## 这一份钉什么（a / b / e / f / h，含反真空）

| # | 判据 | 反真空 |
|---|---|---|
| a | 一份"依赖面非空"的 F 稿（给路径）落成 B 稿 ⇒ B 稿的 `## 依赖` 与源稿逐条一致 | 把解析改回"当正文"（`looks_like_manuscript_path` 恒假）⇒ B 稿空表 ⇒ a 红 |
| b | `land_manuscript` 与 `ingest_manuscript` 都能把依赖面带过去：台账 `dependencies` 真长行（回执里有 `rows` / `written`） | —— |
| e | 收工门不要求"必须是某角色的稿"：台账行上挂着哪一份稿就读哪一份（B 稿的号不等于命题号也算） | 把绑定改成"只认 F 原稿" ⇒ e 的那条读数红（掉回「未读」） |
| f | （上一条的反真空） | 见 e 的第二段 |
| h | 同一次收录重放不重复写依赖行 | 重放两次台账行数必须不变 |

c / d（收工门 `fail` 与 `unknown` 两端）在
`tests/test_the_dependency_face_is_visible_in_the_closing_gate.py`：那一份是这一格的
既有判据文件（a–d + 三态），这里不重复。
"""
from __future__ import annotations

import pathlib

from agentflow import bmanuscript as BM
from agentflow import closing as CL
from agentflow import depsection as DS
from agentflow import manuscriptids as MID
from agentflow import manuscriptpaths as MP
from agentflow import schema as S
from agentflow.agent_b import AgentB
from agentflow.store import Store

import conftest

PROP = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
BODY_F = ("任取 ε>0。由定义（一致连续性）取 δ>0；由定义（一致有界性），"
          "余项被 sup|f| 控住。合计 <ε，故 f 在 [0,1] 上一致连续。")
BODY_B = ("任取 ε>0。按一致连续性的定义取 δ>0；再按一致有界性的定义同取该 δ。"
          "两步合计 <ε，故 f 在 [0,1] 上一致连续。")
DEF1 = "定义（一致连续性）：称 f 在 [0,1] 上一致连续，当且仅当对任意 ε>0 存在 δ>0……"
DEF2 = "定义（一致有界性）：称 f 在 [0,1] 上一致有界，当且仅当 sup|f| < ∞。"

TABLE_HEAD = ("| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
              "|---|---|---|\n")
ROW1 = "| 按定义 000001 的连续性取 δ | stmt:000001 | 第 2 步 |\n"
ROW2 = "| 按定义 000002 的一致有界性 | stmt:000002 | 第 3 步 |\n"
EMPTY_LINE = "（这一份证明没有引用任何在册命题 —— 空表就是声明。）\n"


def _manuscript(*, body: str, rows: list[str], family: str = "F") -> str:
    lines = [f"# {family} 的证明手稿：夹具命题", "",
             f"- 依赖面洗稿：已洗=true；洗的人=secretary:{family}；补写=无", "",
             "## 命题", "", PROP, "", "## 证明", "", body, "", "## 依赖", ""]
    text = "\n".join(lines) + "\n" + TABLE_HEAD
    return text + ("".join(rows) if rows else EMPTY_LINE)


def _rows_of(text: str) -> list[tuple[str, str]]:
    got = DS.parse_dependency_section(text)
    return [(str(r.get("stmt_id")), str(r.get("step"))) for r in (got.get("rows") or [])]


def _dep_rows(st: Store, sid: str) -> list[dict]:
    return [dict(r) for r in st.rows("dependencies")
            if str(r.get("used_by") or "").split("#", 1)[0] == f"stmt:{sid}"]


def _agent(st: Store) -> AgentB:
    return conftest.b_form_gate_ok(AgentB(
        st, extractor=None, extract_text=None, config={}, actor="agent-B"))


def _workspace(tmp_path: pathlib.Path, *, f_rows: list[str] | None = None,
               f_body: str = BODY_F, proof_text: str = BODY_F):
    """一条在册命题 + 两条在册定义 + 磁盘上一份 F 稿（依赖段由 `f_rows` 决定）。"""
    ws = pathlib.Path(tmp_path) / "ws"
    st = Store(ws)
    st.init()
    conftest.seed_statement_row(st, proof_text=proof_text, statement_full=PROP,
                               kind="theorem")
    conftest.seed_statement_row(st, kind="definition", statement_full=DEF1,
                                label="一致连续性")
    conftest.seed_statement_row(st, kind="definition", statement_full=DEF2,
                                label="一致有界性")
    rel = "manuscripts/F/f-proof-000000.md"
    (ws / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    (ws / rel).write_text(_manuscript(body=f_body, rows=list(f_rows or [])),
                          encoding="utf-8")
    return ws, st, rel


SID = "000000"


# ============================================================ a 落稿带过去（含反真空）
def test_a_a_landed_b_manuscript_keeps_the_source_dependency_rows(tmp_path) -> None:
    """a：F 稿带 2 条依赖（路径），落成 B 稿 ⇒ B 稿那两行逐条一致。"""
    ws, st, f_rel = _workspace(tmp_path, f_rows=[ROW1, ROW2])
    want = _rows_of((ws / f_rel).read_text(encoding="utf-8"))
    assert want == [("000001", "第 2 步"), ("000002", "第 3 步")], want

    got = _agent(st).land_manuscript(statement_id=SID, proof_text=BODY_B,
                                     source_manuscript=f_rel)
    assert got.get("ok") is True, got
    # 来源稿按"路径"解析（不是当正文）
    assert str((got.get("source_manuscript_reading") or {}).get("kind")) == BM.SOURCE_PATH, got
    face = dict(got.get("dependencies") or {})
    assert int(face.get("rows") or 0) == 2, face

    b_text = (ws / str(got["path"])).read_text(encoding="utf-8")
    assert _rows_of(b_text) == want, (got["path"], _rows_of(b_text))
    # 台账也真长行（b 的前半，同一笔里读）
    assert len(_dep_rows(st, SID)) == 2, _dep_rows(st, SID)


def test_a2_reverse_vacuum_reading_the_path_as_a_body_loses_the_rows(tmp_path,
                                                                    monkeypatch) -> None:
    """a 的反真空：把"这串字是不是路径"判成假（=改回当正文解析）⇒ B 稿空表 ⇒ a 红。"""
    ws, st, f_rel = _workspace(tmp_path, f_rows=[ROW1, ROW2])
    want = _rows_of((ws / f_rel).read_text(encoding="utf-8"))
    monkeypatch.setattr(BM, "looks_like_manuscript_path", lambda _value: False)
    got = _agent(st).land_manuscript(statement_id=SID, proof_text=BODY_B,
                                     source_manuscript=f_rel)
    assert got.get("ok") is True, got        # 它不会报错 —— 这正是"静默"那一半
    assert str((got.get("source_manuscript_reading") or {}).get("kind")) == BM.SOURCE_BODY, got
    b_text = (ws / str(got["path"])).read_text(encoding="utf-8")
    got_rows = _rows_of(b_text)
    assert got_rows == [], got_rows
    assert got_rows != want, "反真空没生效：改回当正文解析竟然还带着那两行"


# ============================================================ b 两条口都能落台账
def test_b_land_manuscript_writes_the_dependency_ledger(tmp_path) -> None:
    """b（land）：`land_manuscript` 带 `source_manuscript`（路径）⇒ 台账真长行 + 回执读数。"""
    ws, st, f_rel = _workspace(tmp_path, f_rows=[ROW1, ROW2])
    got = _agent(st).land_manuscript(statement_id=SID, proof_text=BODY_B,
                                     source_manuscript=f_rel)
    assert got.get("ok") is True, got
    rows = _dep_rows(st, SID)
    assert len(rows) == 2, rows
    assert sorted(str(r.get("source_stmt_id")) for r in rows) == ["000001", "000002"], rows
    face = dict(got.get("dependencies") or {})
    assert int(face.get("written") or 0) == 2, face
    assert "来源稿" in str(face.get("source") or ""), face


def test_b2_land_manuscript_can_take_an_explicit_dependencies_cell(tmp_path) -> None:
    """b（参数格）：来源稿没有那一节，而 `dependencies` 形参给了两行 ⇒ 稿与台账都有。"""
    ws, st, _f_rel = _workspace(tmp_path, f_rows=[])
    got = _agent(st).land_manuscript(
        statement_id=SID, proof_text=BODY_B,
        dependencies=[{"stmt_id": "000001", "quote": "按定义取 δ", "step": "第 2 步"},
                      {"stmt_id": "000002", "quote": "按定义控余项", "step": "第 3 步"}])
    assert got.get("ok") is True, got
    b_text = (ws / str(got["path"])).read_text(encoding="utf-8")
    assert _rows_of(b_text) == [("000001", "第 2 步"), ("000002", "第 3 步")], _rows_of(b_text)
    rows = _dep_rows(st, SID)
    assert sorted(str(r.get("source_stmt_id")) for r in rows) == ["000001", "000002"], rows
    face = dict(got.get("dependencies") or {})
    assert "dependencies 形参" in str(face.get("source") or ""), face


def test_b3_ingest_manuscript_writes_the_dependency_ledger(tmp_path) -> None:
    """b（ingest）：`cells` 允许含 `dependencies` ⇒ 台账真长行（回执逐格读数）。"""
    ws, st, _f = _workspace(tmp_path, f_rows=[], proof_text=BODY_B)
    b_rel = MID.canonical_rel("000000", family="b-proof")
    (ws / b_rel).parent.mkdir(parents=True, exist_ok=True)
    (ws / b_rel).write_text(_manuscript(body=BODY_B, rows=[ROW1, ROW2], family="B"),
                            encoding="utf-8")
    got = _agent(st).ingest_manuscript(
        manuscript=b_rel, target_stmt_id=SID, mode="apply",
        cells=["proof_text", "dependencies"])
    assert got.get("ok") is True, got
    cell = dict((got.get("cells") or {}).get("dependencies") or {})
    assert cell.get("outcome") == "filled", cell
    assert int(cell.get("rows_written") or 0) == 2, cell
    assert len(_dep_rows(st, SID)) == 2, _dep_rows(st, SID)


# ============================================================ h 重放不重复写
def test_h_replaying_the_same_ingest_does_not_duplicate_dependency_rows(tmp_path) -> None:
    """h：同一次收录重放 ⇒ 台账行数不变（`deps_written=0` / 那些行进 duplicates）。"""
    ws, st, _f = _workspace(tmp_path, f_rows=[], proof_text=BODY_B)
    b_rel = MID.canonical_rel("000000", family="b-proof")
    (ws / b_rel).parent.mkdir(parents=True, exist_ok=True)
    (ws / b_rel).write_text(_manuscript(body=BODY_B, rows=[ROW1, ROW2], family="B"),
                            encoding="utf-8")
    b = _agent(st)
    first = b.ingest_manuscript(manuscript=b_rel, target_stmt_id=SID, mode="apply",
                                cells=["proof_text", "dependencies"])
    assert first.get("ok") is True, first
    n1 = len(_dep_rows(st, SID))
    assert n1 == 2, _dep_rows(st, SID)
    again = b.ingest_manuscript(manuscript=b_rel, target_stmt_id=SID, mode="apply",
                                cells=["proof_text", "dependencies"])
    assert again.get("ok") is True, again
    cell = dict((again.get("cells") or {}).get("dependencies") or {})
    assert int(cell.get("rows_written") or 0) == 0, cell
    assert len(_dep_rows(st, SID)) == n1, _dep_rows(st, SID)


# ============================================================ e / f 不区分谁的稿
def _attach_b_manuscript(ws: pathlib.Path, st: Store, *, sid: str,
                         body: str, rows: list[str], mid: str = "000000") -> str:
    """把一份 B 稿挂到台账行上（`statements.manuscripts` 的逐路径记录）。

    `mid` 是 B 稿号 —— 故意不等于命题号（`000000` 对 `000001`）：改前这一格只按
    "稿名里的号 == 命题号"认稿，号一对不上就掉进「未读」。
    """
    rel = MID.canonical_rel(mid, family="b-proof")
    (ws / rel).parent.mkdir(parents=True, exist_ok=True)
    (ws / rel).write_text(_manuscript(body=body, rows=rows, family="B"), encoding="utf-8")
    with st.tx("statements", actor="test") as tx:
        row = dict(next(r for r in tx.rows("statements")
                        if str(r.get("stmt_id")) == sid))
        MP.record_manuscript(row, 1, rel, root=str(ws))
        row["manuscript_id"] = mid
        row["manuscript_family"] = "b-proof"
        tx.upsert("statements", row)
    return rel


def _write_ledger_edge(st: Store, sid: str, *, source: str) -> None:
    with st.tx("dependencies", actor="secretary-B") as tx:
        tx.upsert("dependencies", S.Dependency(
            dep_id=tx.alloc_id(S.TABLES["dependencies"]["id_kind"]),
            used_by=f"stmt:{sid}", kind="definition",
            label="夹具：B 稿的依赖段第 1 行", source_stmt_id=source,
            quote="按定义取 δ", status="closed", page_range=S.PageRange(),
            path_group=1, created_at=S.now_iso(), created_by="secretary-B").to_dict())


def test_e_a_b_manuscript_on_a_different_number_still_counts(tmp_path) -> None:
    """e：台账行上挂着 B 稿（稿号 ≠ 命题号）⇒ 收工门读的就是它，不要求"F 原稿"。"""
    ws, st, _f = _workspace(tmp_path, f_rows=[])
    # 把夹具那份 F 稿移走：这一条要量的是"行上挂着 B 稿时，这一格读不读它"。
    (ws / "manuscripts" / "F" / "f-proof-000000.md").unlink()
    # 把命题号做成 000000（`_workspace` 发号从 000000 起）；B 稿号用 000004
    rel = _attach_b_manuscript(ws, st, sid=SID, body=BODY_F, rows=[ROW1], mid="000004")
    got = CL.dependency_face_reading(st, ws)
    assert got["checked"] is True, got
    one = got["rows"][0]
    assert one["manuscript_rel"] == rel, one
    assert one["manuscript_basis"] == "manuscripts", one      # 按台账行记录认的稿
    # 表里 1 行、台账 0 条边 ⇒ 这一格确实读到了 B 稿（不是「未读」）
    assert one["bucket"] == "inconsistent", one
    assert one["table_rows"] == 1 and one["edges"] == 0, one

    # 把那条边落进台账 ⇒ 同一格读成 present（这一格"通过"了）
    _write_ledger_edge(st, SID, source="000001")
    got2 = CL.dependency_face_reading(st, ws)
    assert got2["rows"][0]["bucket"] == "present", got2["rows"][0]
    assert str((got2.get("gate") or {}).get("state")) == "pass", got2.get("gate")


def test_f_reverse_vacuum_requiring_an_f_original_loses_the_b_manuscript(tmp_path,
                                                                        monkeypatch) -> None:
    """f（e 的反真空）：把绑定改成"只认 F 原稿" ⇒ 同一份现场掉回「未读」⇒ e 红。"""
    ws, st, _f = _workspace(tmp_path, f_rows=[])
    # 把夹具那份 F 稿移走：这一条的现场里"台账行上挂的"只有那份 B 稿（否则 F 稿会以
    # "稿名里的号 == 命题号"这条退路顶上来，反真空就量不到"B 稿算不算"这件事）。
    (ws / "manuscripts" / "F" / "f-proof-000000.md").unlink()
    _attach_b_manuscript(ws, st, sid=SID, body=BODY_F, rows=[ROW1], mid="000004")
    real = CL._row_manuscript_files

    def only_f(root, row, same_number=()):        # 反真空：只许 F 的稿
        return [cand for cand in real(root, row, same_number)
                if "/F/" in str(cand.get("rel") or "")]

    monkeypatch.setattr(CL, "_row_manuscript_files", only_f)
    got = CL.dependency_face_reading(st, ws)
    one = got["rows"][0]
    assert one["bucket"] == "unread", one          # e 的三条断言在 this 形态下都红
    assert one["manuscript_rel"] == "", one
    assert one["manuscript_basis"] == "", one
