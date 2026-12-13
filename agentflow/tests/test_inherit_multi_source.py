# -*- coding: utf-8 -*-
"""经验继承判据 ⑤：「多源追加」 + 「只继承有真 V 签的」（业主 2026-12-02）。

业主逐字：「相当于继承时是在命题台账里「注册」来源的命题，这会导致命题号漂移且依赖面
号漂移等，这需要和稿号漂移一致处理，且继承命题台账时只继承有真 V 签的，不继承 refuted
和猜想或是假 V 签占位之类的」。

本文件把模拟工作区（`temp/inherit-multi/`）里逐格验过的东西钉成常驻判据：

| 格 | 判据 |
|---|---|
| a | 第二个来源是「追加」：S1 的行一条不少、内容不变；总数 = 两边应继承之和 |
| b | S2 的命题在目标里拿到新号（不撞 S1）；第三次继承不重号、不重压、counters 不动 |
| c | dependencies 两端 / 手稿路径逐条指向重编号后的号；`## 证明` 的正文 sha 逐份守恒 |
| d | S2 的 refuted / 猜想 / 假签占位（+无签）一条都不进来，拒因逐条点名并落进台账 |
| e | 进来的命题 `signed` 读数与来源真值一致；占位签那条不算 signed |
| f | 反真空：摘掉筛选 ⇒ d 红；清表再写 ⇒ a 红；摘掉依赖重映射 ⇒ c 红 |
| g | 三态：签读不出来 ⇒ `reject_sign_unknown`（不折成"没有签"） |
"""
from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_closure as IC
from agentflow import inherit_land as LAND
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import signatures as SIG
from agentflow import vsigns as VS
from agentflow.store import Store
from inherit_signs import make_concept_row, make_signed_row

TABLES = IC.INHERIT_TABLES


# ---------------------------------------------------------------- 夹具


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def _workspace(root: pathlib.Path) -> pathlib.Path:
    if root.exists():
        shutil.rmtree(root)
    Store(root).init()
    (root / "data/events.jsonl").write_text("", encoding="utf-8")
    (root / "ARTIFACTS.jsonl").write_text("", encoding="utf-8", newline="\n")
    return root


def _dep(dep_id: str, used: str, source: str | None, lit: str | None = None) -> dict:
    return {
        "dep_id": dep_id, "used_by": used, "kind": "definition",
        "label": f"夹具依赖 {dep_id}", "quote": f"夹具依赖 {dep_id}", "status": "closed",
        "status_reason": "", "source_stmt_id": source, "source_lit_id": lit,
        "source_experiment_id": None, "source_doc_id": None, "source_claim_id": None,
        "page_range": {"start": None, "end": None, "label": ""},
        "created_at": "2026-01-01T00:00:00+08:00", "created_by": "secretary-B",
    }


def _lit(lit_id: str = "000001") -> dict:
    return {"lit_id": lit_id, "title": "夹具文献", "type": "M", "summary": "",
            "path": f"{lit_id}/paper.pdf", "processed": True,
            "source_request_ids": [], "dedup_key": "doi:10.0000/fixture",
            "doi": "10.0000/fixture", "year": 2026, "authors": ["夹具"],
            "venue": "", "language": None, "added_at": "2026-01-01T00:00:00+08:00",
            "download": {"status": "ok", "http_status": 200, "bytes": 1,
                         "sha256": "0" * 64, "error": ""},
            "pages": "", "matched": "", "claimed_by": None, "lease_until": None,
            "mine_attempts": 0, "last_mine_error": None, "_keys": []}


def _base_source(root: pathlib.Path) -> pathlib.Path:
    """S1：一条真签定理 + 一条概念行 + 一本文献。"""
    _workspace(root)
    rows = [
        make_signed_row(root, stmt_id="000001", ms_id="000001",
                        label="S1 真签定理", statement_text="S1：对任意实数 x，x + 0 = x。",
                        body="S1 夹具正文：000001。\n"),
        make_concept_row("000002", label="S1 概念：加法单位元",
                         full="0 是实数加法的单位元。"),
    ]
    lit = _lit()
    (root / "library/000001").mkdir(parents=True, exist_ok=True)
    (root / "library/000001/paper.pdf").write_bytes(b"%PDF-1.4 fixture\n")
    deps = [_dep("000000", "stmt:000001", "000002")]
    for table, data in (("statements", rows), ("dependencies", deps),
                        ("literature", [lit]), ("relations", []), ("experiments", []),
                        ("documents", []), ("analysis_reports", [])):
        _dump(root, table, data)
    return root


def _mixed_source(root: pathlib.Path) -> pathlib.Path:
    """S2：四类刻意造（① 真签定理 / ② refuted / ③ conjecture / ④ 假签占位）+ 概念 + 无签。"""
    _workspace(root)
    def signed(sid, msid, **kw):
        # 每个源的正文必须不同：两份同文同 stmt_id 的稿会撞同一个正文 sha ⇒
        # 同一个侧文件名、不同的载体路径（多源追加的落点撞车，继承会受控拒）
        return make_signed_row(root, stmt_id=sid, ms_id=msid,
                               body=f"S2 夹具正文：{sid}。\n", **kw)
    rows = [
        signed("000001", "000001", label="S2① 真签定理",
               statement_text="S2①：对任意实数 x，x·1 = x。"),
        make_concept_row("000002", label="S2 概念：乘法单位元",
                         full="1 是实数乘法的单位元。"),
        signed("000003", "000002", kind="theorem", status="refuted",
               label="S2② 已被证否的定理（签是真的）",
               statement_text="S2②：对任意实数 x，x + 1 = x。"),
        signed("000004", "000003", kind="conjecture",
               label="S2③ 猜想（签是真的）",
               statement_text="S2③：对任意实数 x，x² ≥ x。"),
    ]
    placeholder = make_concept_row("000005", label="S2④ 假 V 签占位",
                                   full="S2④：结论抄自文献（V 签位是文献号）。")
    placeholder.update({"kind": "theorem", "origin": "external_lit",
                        "source_lit_id": "000001", "quote_verified": True,
                        "quote_mode": "verbatim",
                        "quote_reason": "夹具：抄自 lit:000001。",
                        "bits": {"evidence": {"proof_source": "citation",
                                              "reviewed_by": {"evidence": "lit:000001"}}}})
    unsigned = make_concept_row("000006", label="S2⑥ 无签的定理",
                                full="S2⑥：对任意实数 x，x − x = 0。")
    unsigned.update({"kind": "theorem"})
    rows += [placeholder, unsigned]
    lit = _lit()
    (root / "library/000001").mkdir(parents=True, exist_ok=True)
    (root / "library/000001/paper.pdf").write_bytes(b"%PDF-1.4 fixture\n")
    deps = [
        _dep("000000", "stmt:000001", "000002"),   # 留
        _dep("000001", "stmt:000003", "000002"),             # 丢：消费方 refuted
        _dep("000002", "stmt:000001", "000005"),             # 丢：前提是假签占位
    ]
    for table, data in (("statements", rows), ("dependencies", deps),
                        ("literature", [lit]), ("relations", []), ("experiments", []),
                        ("documents", []), ("analysis_reports", [])):
        _dump(root, table, data)
    return root


def _rows(root: pathlib.Path, table: str) -> dict[str, dict]:
    doc = json.loads((root / "data" / f"{table}.json").read_text(encoding="utf-8"))
    field = S.TABLES[table]["id_field"]
    return {str(row.get(field) or ""): row for row in doc.get("rows") or []}


def _ledger(root: pathlib.Path) -> dict:
    return json.loads((root / "data/inherit-ledger.json").read_text(encoding="utf-8"))["sources"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("inherit-multi")
    s1 = _base_source(base / "S1")
    s2 = _mixed_source(base / "S2")
    t = base / "T"
    got1 = INH.inherit_workspace(s1, t)
    assert got1.get("checked"), got1.get("problems")
    before = {sid: json.dumps(row, sort_keys=True, ensure_ascii=False)
              for sid, row in _rows(t, "statements").items()}
    got2 = INH.inherit_workspace(s2, t)
    assert got2.get("checked"), got2.get("problems")
    got3 = INH.inherit_workspace(s1, t)
    assert got3.get("checked"), got3.get("problems")
    return {"root": base, "s1": s1, "s2": s2, "t": t,
            "got1": got1, "got2": got2, "got3": got3, "before": before}


# ============================================================ a 追加不是替换


def test_a_two_sources_are_appended_not_replaced(built):
    """a：S1 的行一条不少、内容不变；总数 = 两边应继承之和。"""
    t = built["t"]
    ledger = _ledger(t)
    rows = _rows(t, "statements")
    expected = 0
    for key, view in ledger.items():
        mapping = (view.get("tables") or {}).get("statements") or {}
        expected += len(mapping)
        src = pathlib.Path(key)
        source_rows = _rows(src, "statements")
        for old, new in mapping.items():
            got = rows.get(str(new))
            assert got is not None, (src.name, old, new)
            want = source_rows[str(old)]
            for field in ("statement_full", "kind", "status", "label", "proof_sha256"):
                assert str(got.get(field) or "") == str(want.get(field) or ""), (old, field)
    assert len(rows) == expected == 4, (len(rows), expected)
    # 第二次继承没有改动 S1 已有的命题行（逐字节）
    now = {sid: json.dumps(row, sort_keys=True, ensure_ascii=False)
           for sid, row in rows.items()}
    for sid, text in built["before"].items():
        assert now[sid] == text, sid


# ============================================================ b 号漂移


def test_b_new_source_gets_new_numbers_and_third_trip_is_idempotent(built):
    """b：S2 的命题拿到新号（不撞 S1）；第三次继承不重号、不重压、counters 不动。"""
    t = built["t"]
    ledger = _ledger(t)
    s1_key = str(built["s1"].resolve())
    s2_key = str(built["s2"].resolve())
    m1 = (ledger[s1_key].get("tables") or {}).get("statements") or {}
    m2 = (ledger[s2_key].get("tables") or {}).get("statements") or {}
    assert set(m1) == {"000001", "000002"}
    assert set(m2) == {"000001", "000002"}            # 两边的旧号撞（都是 000001/2）
    assert not (set(m1.values()) & set(m2.values())), (m1, m2)
    # S2 的两条旧号都漂了（不是"恰好还是原来的号"）
    assert all(old != new for old, new in m2.items()), m2
    got3 = built["got3"]
    assert all(value == 0 for value in got3["written"]["tables"].values())
    assert got3["written"]["files"] == 0
    assert got3["plan"]["by_table"] == {} and got3["plan"]["by_family"] == {}
    assert got3["counters"] == built["got2"]["counters"]
    assert len(_rows(t, "statements")) == 4


# ============================================================ c 依赖面 / 稿号漂移


def test_c_dependency_ids_and_manuscripts_follow_the_new_numbers(built):
    """c：两端都指向重编号后的号；稿文件名/稿头是映射后的号；正文 sha 守恒。"""
    t = built["t"]
    ledger = _ledger(t)
    problems: list[str] = []
    checked = 0
    for key, view in ledger.items():
        src = pathlib.Path(key)
        stmt_map = (view.get("tables") or {}).get("statements") or {}
        dep_map = (view.get("tables") or {}).get("dependencies") or {}
        file_map = view.get("files") or {}
        src_deps = _rows(src, "dependencies")
        t_deps = _rows(t, "dependencies")
        t_stmts = _rows(t, "statements")
        for old, new in dep_map.items():
            checked += 1
            want = src_deps[str(old)]
            got = t_deps.get(str(new))
            if got is None:
                problems.append(f"dep {old}⇒{new} 不在 T")
                continue
            for field in ("used_by", "source_stmt_id"):
                old_ref = str(want.get(field) or "").replace("stmt:", "")
                if old_ref:
                    want_ref = stmt_map.get(old_ref, old_ref)
                    have = str(got.get(field) or "").replace("stmt:", "")
                    if have != want_ref:
                        problems.append(f"dep {new}.{field} 旧 {old_ref} 应→{want_ref} 实 {have}")
            for ref in sorted(INH.FILTER._deep_stmt_refs(got)):
                if ref not in t_stmts:
                    problems.append(f"dep {new} 悬挂 stmt:{ref}")
        for old, new in stmt_map.items():
            src_stmt = _rows(src, "statements")[str(old)]
            t_stmt = t_stmts[str(new)]
            for key_no, src_rel in (src_stmt.get("manuscripts") or {}).items():
                dest = file_map.get(str(src_rel)) or str(src_rel)
                if not (t / dest).is_file():
                    problems.append(f"稿 {dest} 不在 T")
                    continue
                if PR.proof_sha(VS.manuscript_proof_body((src / src_rel).read_text(
                        encoding="utf-8"))) != PR.proof_sha(VS.manuscript_proof_body(
                        (t / dest).read_text(encoding="utf-8"))):
                    problems.append(f"稿 {dest} 的 ## 证明 正文 sha 变了")
                if str(t_stmt.get("manuscript_id")) != INH._id_of_rel(dest):
                    problems.append(f"stmt {new}.manuscript_id 与稿名不同号")
    assert problems == [], problems[:8]
    assert checked == 2, checked        # S1 一条 + S2 一条（另两条依赖被拒）
    # T 全局编号闭包 0 悬挂
    tables = {name: list(_rows(t, name).values()) for name in TABLES}
    assert IC._id_closure(tables)["dangling"] == []


# ============================================================ d 筛选口径


def test_d_three_rejection_classes_are_named(built):
    """d：S2 的 ②③④（+无签）不进；拒因逐条点名；台账里存着同一份读数。"""
    t = built["t"]
    labels = " / ".join(str(row.get("label") or "")
                        for row in _rows(t, "statements").values())
    assert "S2① 真签定理" in labels
    for forbidden in ("S2② 已被证否", "S2③ 猜想", "S2④ 假 V 签占位", "S2⑥ 无签的定理"):
        assert forbidden not in labels, forbidden
    triage = (built["got2"].get("triage") or {})
    by_id = {one["stmt_id"]: one for one in triage.get("rejected") or []}
    assert by_id["000003"]["reason"] == "reject_status_refuted"
    assert by_id["000004"]["reason"] == "reject_kind_conjecture"
    assert by_id["000005"]["reason"] == "reject_sign_placeholder"
    assert by_id["000006"]["reason"] == "reject_no_real_v_sign"
    # 占位那一条的拒因说清"V 签位填的是编号 lit:000001"，不是"没签"
    assert "lit:000001" in by_id["000005"]["detail"]
    persisted = (_ledger(t)[str(built["s2"].resolve())].get("triage") or {})
    assert persisted.get("by_reason") == triage.get("by_reason")
    assert len(persisted.get("rejected") or []) == 4


# ============================================================ e 真签才算签


def test_e_signed_readings_match_the_source(built):
    """e：目标里这些命题的 `signed` 读数与来源逐条一致；占位那条不在、也不算 signed。"""
    t = built["t"]
    ledger = _ledger(t)
    compared = 0
    for key, view in ledger.items():
        src = pathlib.Path(key)
        stmt_map = (view.get("tables") or {}).get("statements") or {}
        for old, new in stmt_map.items():
            src_row = _rows(src, "statements")[str(old)]
            t_row = _rows(t, "statements")[str(new)]
            src_rel = next(iter((src_row.get("manuscripts") or {}).values()), "")
            t_rel = next(iter((t_row.get("manuscripts") or {}).values()), "")
            a = VS.sign_reading(src, statement_id=str(old), manuscript_path=src_rel)
            b = VS.sign_reading(t, statement_id=str(new), manuscript_path=t_rel)
            assert a.get("state") == b.get("state"), (old, new, a.get("state"), b.get("state"))
            compared += 1
    assert compared == 4
    signed = [sid for sid, row in _rows(t, "statements").items()
              if VS.sign_reading(t, statement_id=sid,
                                 manuscript_path=next(iter((row.get("manuscripts") or {}).values()), "")
                                 ).get("state") == "signed"]
    assert set(signed) == {"000000", "000002"}, signed      # S1 定理 + S2① 定理
    placeholders = [sid for sid, row in _rows(t, "statements").items()
                    if ((row.get("bits") or {}).get("evidence") or {})
                    .get("proof_source") == "citation"]
    assert placeholders == []


# ============================================================ f 反真空


def test_f1_dropping_the_filter_leaks_the_rejected_classes(tmp_path):
    """f-1：把筛选摘掉 ⇒ S2 的 ②③④ 与无签定理都漏进来（d 红）。"""
    s1 = _base_source(tmp_path / "S1")
    s2 = _mixed_source(tmp_path / "S2")
    t = tmp_path / "T"
    real = INH.FILTER.registrable_closure
    INH.FILTER.registrable_closure = IC.cited_closure
    try:
        assert INH.inherit_workspace(s1, t).get("checked")
        assert INH.inherit_workspace(s2, t).get("checked")
    finally:
        INH.FILTER.registrable_closure = real
    labels = " / ".join(str(row.get("label") or "")
                        for row in _rows(t, "statements").values())
    for leaked in ("S2② 已被证否", "S2③ 猜想", "S2④ 假 V 签占位", "S2⑥ 无签的定理"):
        assert leaked in labels, leaked
    assert len(_rows(t, "statements")) == 2 + 6


def test_f2_clear_then_write_loses_the_first_source(tmp_path):
    """f-2：把"追加"改成"清表再写" ⇒ S1 的命题不见了（a 红）。"""
    s1 = _base_source(tmp_path / "S1")
    s2 = _mixed_source(tmp_path / "S2")
    t = tmp_path / "T"
    assert INH.inherit_workspace(s1, t).get("checked")
    before = set(_rows(t, "statements"))
    assert before
    for table in TABLES:
        _dump(t, table, [])
    (t / "data/inherit-ledger.json").unlink()
    assert INH.inherit_workspace(s2, t).get("checked")
    after = set(_rows(t, "statements"))
    assert before - after == before, (before, after)


def test_f3_dropping_the_remap_leaves_the_old_numbers(tmp_path):
    """f-3：摘掉依赖重映射 ⇒ S2 的依赖仍写旧号（c 红）。"""
    s1 = _base_source(tmp_path / "S1")
    s2 = _mixed_source(tmp_path / "S2")
    t = tmp_path / "T"
    assert INH.inherit_workspace(s1, t).get("checked")
    real = LAND.rewrite_row
    LAND.rewrite_row = lambda table, row, ctx, audits=None: dict(row)
    try:
        assert INH.inherit_workspace(s2, t).get("checked")
    finally:
        LAND.rewrite_row = real
    src_dep = _rows(s2, "dependencies")["000000"]
    t_deps = _rows(t, "dependencies")
    assert t_deps["000000"]["used_by"] == src_dep["used_by"]       # 旧号原样留着
    assert t_deps["000000"]["used_by"] != "stmt:000002"            # 没有映射到新号


# ============================================================ g 三态


def test_g_unreadable_sign_is_unknown_not_missing(tmp_path):
    """g：手稿记在台账上、盘上没有 ⇒ `reject_sign_unknown`（不折成"没有签"）。"""
    s2 = _mixed_source(tmp_path / "S2")
    rows = _rows(s2, "statements")
    rel = str(rows["000001"]["manuscripts"]["1"])
    (s2 / rel).unlink()
    triage = INH.FILTER.statement_triage(s2, list(rows.values()))
    by_id = {one["stmt_id"]: one for one in triage["rejected"]}
    assert by_id["000001"]["reason"] == "reject_sign_unknown", by_id["000001"]
    assert by_id["000001"]["sign_checked"] is False
    assert triage["unknown"] and triage["unknown"][0]["stmt_id"] == "000001"
    assert triage["by_reason"]["reject_no_real_v_sign"] >= 1


def test_h_foreign_rows_still_refuse_multi_source(tmp_path):
    """h：目标里的行归不到任何已登记来源 ⇒ 仍 `target_not_empty`（不因为"支持多源"放宽）。"""
    s2 = _mixed_source(tmp_path / "S2")
    t = tmp_path / "T"
    Store(t).init()
    (t / "data/events.jsonl").write_text("", encoding="utf-8")
    _dump(t, "statements", [make_concept_row("000900", label="本趟自己写的")])
    got = INH.inherit_workspace(s2, t)
    assert got["checked"] is False
    assert "target_not_empty" in "\n".join(got.get("problems") or [])
    assert "`statements`" in "\n".join(got.get("problems") or [])


