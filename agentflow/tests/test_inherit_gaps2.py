# -*- coding: utf-8 -*-
"""经验继承的四个缺口（2026-11-30，inherit-gaps2）：P1 守卫 / P2 写口 / P2 不变量 / P3 号与读数。

## 这一份判的是什么（来源：`agentflow/temp/verify-inherit/REPORT.md` 的缺口清单）

| 缺口 | 现场 | 本文件的判据 |
|---|---|---|
| P1 | 允许向非空目标继承：异源/异版时 statements 385→770、counters 翻倍 | a（异源受控拒）/ b（版本不同受控拒）/ c（空目标与同源幂等是正控） |
| P2 写口 | `land_manuscript` 只写 `manuscript_id`，不写 `manuscripts` 路径 ⇒ 再继承丢稿、悬挂号、撞号 | d（落稿后两格都在）/ e（再继承：稿被复制、号被映射、不撞号） |
| P2 不变量 | `verify` 不查 `manuscript_id` 对应的稿在不在盘上 | f（悬挂 error；反真空：稿在 ⇒ 绿） |
| P3 | 受控拒烧号（11→14）；重放报 `written=True` | g（拒三次 counters 不动）/ h（重放 `already=True`、不报 written） |

## 为什么夹具不全用真机源

真机源 `projects/ode-cdc-p346` 是只读的，而且它的字节数会随别的路合法写它而漂移
（`test_inherit_closure` 那条"钉总字节"的判据就是因此红的，见 REPORT §5）。这里要判的
是"守卫/写口/不变量/号"的行为，与源有几百条命题无关 ⇒ 用小源（行从真机行取模板、
逐格改成稀疏号），每个用例 0.2–1 秒。

## 反真空（每条判据都要能红）

- a2：把守卫打桩成"永远放行" ⇒ 异源继承真的把行插两遍（a 的绿不是恒真）；
- b：版本差是造出来的（把目标 statements 的 schema_version 改成 1），不是碰运气；
- d/e：落稿前后都读盘上的行，不以返回值当证据；
- f：把稿放回盘上 ⇒ 那条 error 消失；再把判据本体打桩成"永远 present" ⇒ 也消失；
- g：三步受控拒各读一次 counters；
- h：重放前后逐字节比那份稿。
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_guard as GUARD  # noqa: F401  （a2 的打桩点）
from agentflow import manuscriptids as MID
from agentflow import schema as S
from agentflow import signatures as SIG
from agentflow import verify as V
from agentflow.agent_b import AgentB
from agentflow.store import Store
from inherit_signs import make_signed

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"

pytestmark = pytest.mark.skipif(
    not SRC.is_dir(),
    reason="本地夹具 projects/ode-cdc-p346 不在盘上（projects/ 为本地、不入库；继承判据依赖该真机项目），本文件跳过（不计 pass）。",
)


GOOD_PROOF = ("f 在 0 处连续：对任意 ε>0 取 δ=ε^{3/2}，则 |x-0|<δ ⇒ "
              "|f(x)-f(0)|=3|x|^{2/3}<ε。\n故 f 在 x=0 处连续。\n")
BAD_PROOF = ("## 证明\n\n这段正文里自带一个 `## 证明` 节，渲染后成了两节。\n")


# ---------------------------------------------------------------- 夹具


def _tpl(table: str, ident: str) -> dict:
    """从真机源取一行当模板（只读；字段齐全、过校验）。"""
    doc = json.loads((SRC / "data" / f"{table}.json").read_text(encoding="utf-8"))
    field = S.TABLES[table]["id_field"]
    for row in doc["rows"]:
        if str(row.get(field)) == ident:
            return copy.deepcopy(row)
    raise AssertionError(f"模板行不存在：{table}[{ident}]")


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows}, ensure_ascii=False),
        encoding="utf-8")


def _write(root: pathlib.Path, rel: str, data: bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _source(root: pathlib.Path, *, stmt_num: str = "000100",
            other_num: str = "000200") -> pathlib.Path:
    """一份小源：1 篇文献 + 2 条命题（一条「真签过」的定理、一条无稿的概念）+ 其余五表各一行。

    2026-12-02 起继承只搬"有真 V 签的命题"与非命题行（`concept` / `definition`）：
    第一条要`make_signed`造出真签才会被搬；第二条是概念行（按设计没有 V 签）——
    落稿判据（d/e/g/h）要的就是"在册、还没有证明稿"的那一行，概念行正好是它。
    """
    root.mkdir(parents=True, exist_ok=True)
    lit_id = "000010"
    stmt_a = _tpl("statements", "000000")
    stmt_a.update({"stmt_id": stmt_num, "source_lit_id": lit_id,
                   "statement_full": "定义见 lit:000010。", "statement_text": "mini-a",
                   "label": "mini-a", "proof_text": "", "quote": "", "quote_span": "",
                   "quote_verified": None, "quote_reason": "mini 夹具 A", "derived_from": [],
                      "manuscripts": {"1": "manuscripts/F/f-proof-000010.md"},
                      "manuscript_id": "000010", "manuscript_family": "f-proof",
                      "proof_no": 1, "manuscript_sha256": {},
                      "bits": {"reviewed": True,
                               "evidence": {"reviewed_by": {"evidence": "fixture:好概念"}}}})
    stmt_b = _tpl("statements", "000001")
    stmt_b.update({"stmt_id": other_num, "origin": "own_result", "source_lit_id": None,
                   "statement_full": "一条还没有证明稿的概念（落稿判据用它）。",
                   "statement_text": "mini-b", "label": "mini-b", "kind": "concept",
                   "status": "active", "proof_text": "", "quote": "", "quote_span": "",
                   "quote_verified": None, "quote_reason": "mini 夹具 B", "derived_from": [],
                   "manuscripts": None, "manuscript_id": None,
                   "manuscript_family": None, "manuscript_sha256": None,
                      "evidence_kind": "heuristic", "grade": None,
                      "bits": {"reviewed": True,
                               "evidence": {"reviewed_by": {"evidence": "fixture:好概念"}}}})
    lit = _tpl("literature", "000000")
    lit.update({"lit_id": lit_id, "path": f"{lit_id}/paper.pdf",
                "source_request_ids": [], "title": "Mini paper"})
    rel = _tpl("relations", "000000")
    rel.update({"relation_id": "000100", "lit_id": lit_id, "supporting_lit_ids": [],
                "duplicate_of": None, "description": "mini relation",
                "concept_ids": [stmt_num, other_num],
                "concept_group_key": "|".join(sorted([stmt_num, other_num])),
                "dedup_key": "|".join(sorted([stmt_num, other_num])) + "::0000000000000000",
                "quote": "mini quote", "quote_normalized": "mini quote"})
    dep = _tpl("dependencies", "000000")
    dep.update({"dep_id": "000100", "used_by": f"stmt:{stmt_num}", "label": f"lit:{lit_id}",
                "source_lit_id": lit_id, "source_stmt_id": None})
    doc = _tpl("documents", "000000")
    claim = copy.deepcopy(doc["claims"][0])
    claim.update({"citations": [f"stmt:{stmt_num}", f"lit:{lit_id}"], "claim_id": "claim-1"})
    doc.update({"doc_id": "000100", "markdown_path": "manuscripts/G/000100.md",
                "claims": [claim]})
    doc["content_sha256"] = SIG.content_sha256_of(doc)
    rep = _tpl("analysis_reports", "000000")
    rep.update({"report_id": "000100", "request": f"stmt:{stmt_num}",
                "params": {"targets": [f"stmt:{stmt_num}"]},
                "summary": f"从 stmt:{stmt_num} 展开；根 lit:{lit_id}。",
                "payload": {"targets": [{"stmt_id": stmt_num}],
                            "node": {"stmt_id": stmt_num},
                            "chains": {f"stmt:{stmt_num}": {"dep_ids": ["000100"]}}},
                "markdown_path": "manuscripts/C/c-analysis-000100.md"})
    exp = _tpl("experiments", "000000")
    exp.update({"experiment_id": "000100", "code_path": "code/exp/e-000100.py",
                "code_hash": "0" * 16, "artifact_paths": [], "manuscript": "",
                "observations": {}})
    for table, rows in (("literature", [lit]),
                        ("relations", [rel]), ("dependencies", [dep]),
                        ("documents", [doc]), ("analysis_reports", [rep]),
                        ("experiments", [exp])):
        _dump(root, table, rows)
    _write(root, "manuscripts/F/f-proof-000010.md",
           ("# F 的证明手稿：mini\n\n- 稿族：f-proof\n- 命题号：stmt:" + stmt_num
            + "\n- 手稿号=000010\n\n## 命题\n\n定义见 lit:000010。\n\n## 证明\n\nmini 正文："
            + stmt_num + "。\n").encode("utf-8"))
    make_signed(root, stmt_a)          # 真签（否则这条命题不会进目标）
    _dump(root, "statements", [stmt_a, stmt_b])
    _write(root, f"library/{lit_id}/paper.pdf", b"%PDF-1.4 mini")
    _write(root, "manuscripts/G/000100.md",
           f"成文 stmt:{stmt_num} / lit:{lit_id}\n".encode("utf-8"))
    _write(root, "manuscripts/C/c-analysis-000100.md", f"报告 stmt:{stmt_num}\n".encode("utf-8"))
    _write(root, "code/exp/e-000100.py", b"print('mini')\n")
    return root


def _inherit(source: pathlib.Path, target: pathlib.Path, **kw) -> dict:
    got = INH.inherit_workspace(source, target, **kw)
    assert got.get("checked"), got.get("problems")
    return got


def _rows(target: pathlib.Path, table: str) -> list[dict]:
    return Store(target).rows(table)


def _snap(root: pathlib.Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _counters(root: pathlib.Path) -> dict:
    doc = json.loads((root / "data" / "counters.json").read_text(encoding="utf-8"))
    return dict(doc.get("counters") or {})


def _b(st: Store) -> AgentB:
    return AgentB(st, extractor=None, extract_text=None)


# ============================================================ a 异源/非空目标 ⇒ 受控拒


def test_a_an_inherit_into_rows_from_no_registered_source_is_refused(
        tmp_path: pathlib.Path) -> None:
    """a：目标里的行归不到任何「已登记来源」（没有继承台账）⇒ 受控拒，拒信点名哪张表。

    2026-12-02 业主口径：继承 = 在台账里注册来源的命题 ⇒ 从另一个「已登记」来源接着
    继承是追加、放行（见 `test_inherit_multi_source.py` 的 a）；反过来，目标里的行
    既没有台账、也归不到任何来源（本趟自己写的 / 历史残留）⇒ 仍受控拒：对它们做
    "追加注册"就是在册两套事实。
    """
    source1 = _source(tmp_path / "src1")
    target = tmp_path / "ws"
    Store(target).init()
    for table in INH.INHERIT_TABLES:                       # 有行、但没有继承台账
        rows = json.loads((source1 / "data" / f"{table}.json").read_text(encoding="utf-8"))["rows"]
        _dump(target, table, rows)
    (target / "data" / "events.jsonl").write_text("", encoding="utf-8")
    before = _snap(target)
    source2 = _source(tmp_path / "src2", stmt_num="000300", other_num="000400")

    got = INH.inherit_workspace(source2, target)

    assert got["checked"] is False, got
    problems = "\n".join(got.get("problems") or [])
    assert "target_not_empty" in problems, problems
    assert "`statements`" in problems, problems
    assert "`relations`" in problems, problems
    # 一个字节都没写（受控拒的承诺）
    assert _snap(target) == before, "受控拒之后目标盘上有文件变了"
    # 两条正路都写在拒信里
    assert "换一个空目标" in problems and "清空" in problems, problems


def test_a2_anti_vacuum_without_the_guard_the_rows_really_double(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a2 反真空：把守卫打桩成"永远放行" ⇒ 异源继承真的把命题插两遍（a 的绿不是恒真）。"""
    source1 = _source(tmp_path / "src1")
    target = tmp_path / "ws"
    _inherit(source1, target)
    assert len(_rows(target, "statements")) == 2
    probe = tmp_path / "probe"
    shutil.copytree(target, probe)

    monkeypatch.setattr(INH.GUARD, "preflight",
                        lambda *a, **k: {"checked": True, "problems": [], "refusal": "",
                                         "empty": {}, "same_source": {}, "versions": {},
                                         "counts": {}})
    source2 = _source(tmp_path / "src2", stmt_num="000300", other_num="000400")
    got = INH.inherit_workspace(source2, probe)

    assert got["checked"] is True, got.get("problems")
    assert len(_rows(probe, "statements")) == 4, "没有守卫时行没有翻倍 ⇒ a 量不到东西"
    assert len(_rows(probe, "relations")) == 2


# ============================================================ b 版本不同 ⇒ 受控拒


def test_b_a_schema_version_mismatch_between_source_and_target_is_refused(
        tmp_path: pathlib.Path) -> None:
    """b：源与目标的 schema 版本不同 ⇒ 受控拒，拒信点名哪张表、两边各是哪一版。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"
    Store(target).init()
    path = target / "data" / "statements.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["schema_version"] = 1
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    before = _snap(target)

    got = INH.inherit_workspace(source, target)

    assert got["checked"] is False, got
    problems = "\n".join(got.get("problems") or [])
    assert "schema_version_mismatch" in problems, problems
    assert "`statements`" in problems and "源 2 / 目标 1" in problems, problems
    assert _snap(target) == before, "版本不符受控拒之后目标盘上有文件变了"


# ============================================================ c 空目标 / 同源二次 = 正控


def test_c_an_empty_target_and_a_same_source_second_trip_are_ok_and_idempotent(
        tmp_path: pathlib.Path) -> None:
    """c 正控：空目标照旧成功（贴拷/跳/领号读数）；同源再来一次逐字节幂等。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"

    got = _inherit(source, target)
    closure = (got.get("closure") or {}).get("readings") or {}
    # F 稿 / pdf / G 文 / C 报告 / E 脚本 + 真签的侧文件与复核台账（2 份）
    # 2026-12-06：documents / analysis_reports 不再是继承资产 ⇒ 这两个夹具各少 2 份
    assert closure["copied"] == 5, closure
    assert closure["skipped"] == closure["total_files"] - 5, closure
    assert (got.get("written") or {}).get("files") == 5, got.get("written")
    assert got["readings"]["allocated"]["tables"] == {
        # 2026-12-06：documents / analysis_reports 不再是继承资产
        "statements": 2, "literature": 1, "relations": 1, "dependencies": 1,
        "experiments": 1}, got["readings"]["allocated"]
    # 2026-12-06：C 的分析报告不继承 ⇒ 它引用的稿不再参与重编号
    assert got["readings"]["allocated"]["manuscripts"] == {"f-proof": 1}
    counters_once = _counters(target)
    assert counters_once["stmt"] == 2 and counters_once["manuscript"] == 1
    # 2026-12-06：C 的分析报告不继承 ⇒ 没有 c-analysis 稿参与重编号

    before = _snap(target)
    again = _inherit(source, target)
    assert all(v == 0 for v in (again.get("written") or {}).get("tables", {}).values())
    assert (again.get("written") or {}).get("files") == 0
    assert _counters(target) == counters_once
    assert _snap(target) == before, "同源第二次继承把目标写变了"


def test_c2_a_same_source_second_trip_after_work_is_still_the_idempotent_path(
        tmp_path: pathlib.Path) -> None:
    """c2：继承之后就地干过活（落了一份稿）再继承同一个源 ⇒ 仍走"同源"这一档，不拒。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"
    _inherit(source, target)
    sid = str(_rows(target, "statements")[1]["stmt_id"])       # 无稿的那条（000001）
    ban = _b(Store(target))
    assert ban.land_manuscript(statement_id=sid, proof_text=GOOD_PROOF)["ok"] is True

    got = _inherit(source, target)                             # 不抛断言 = 守卫放行了
    assert (got.get("written") or {}).get("files") == 0


# ============================================================ d 落稿同时写两格


def test_d_landing_writes_both_the_id_and_the_per_path_record(
        tmp_path: pathlib.Path) -> None:
    """d：落稿之后同一行既有 `manuscript_id`，又有 `manuscripts[proof_no]`（真读盘）。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"
    _inherit(source, target)
    sid = str(_rows(target, "statements")[1]["stmt_id"])
    got = _b(Store(target)).land_manuscript(statement_id=sid, proof_text=GOOD_PROOF)
    assert got.get("ok") is True, got
    rel = str(got.get("path") or "")
    assert rel == "manuscripts/B/b-proof-000000.md", rel
    assert (target / rel).is_file()

    row = next(r for r in _rows(target, "statements") if str(r.get("stmt_id")) == sid)
    mid = str(row.get("manuscript_id") or "")
    assert mid == "000000", row
    assert row.get("manuscript_family") == "b-proof", row
    assert row.get("manuscripts") == {"1": rel}, row
    assert row.get("manuscript_sha256", {}).get("1"), row


# ============================================================ e 再继承不丢稿、不撞号


def test_e_re_inheriting_copies_the_landed_manuscript_and_maps_its_number(
        tmp_path: pathlib.Path) -> None:
    """e：再继承 ⇒ 那份稿被复制、号被正确映射；再发号不与任何 `manuscript_id` 撞。"""
    source = _source(tmp_path / "src")
    middle = tmp_path / "middle"
    _inherit(source, middle)
    sid = str(_rows(middle, "statements")[1]["stmt_id"])
    landed = _b(Store(middle)).land_manuscript(statement_id=sid, proof_text=GOOD_PROOF)
    assert landed.get("ok") is True, landed
    mid_middle = str(next(r for r in _rows(middle, "statements")
                          if str(r.get("stmt_id")) == sid).get("manuscript_id") or "")
    assert mid_middle == "000000" and (middle / "manuscripts/B/b-proof-000000.md").is_file()

    target = tmp_path / "ws2"
    got = _inherit(middle, target)
    closure = (got.get("closure") or {}).get("readings") or {}
    # 5 件源资产 + 真签的侧文件 / 复核台账（2 份）+ 落下的那份 B 稿
    assert closure["copied"] == 6, closure
    assert (got.get("written") or {}).get("files") == 6, got.get("written")
    # 号被映射：源（middle）的 B 稿 000000 在目标里仍是 000000，但走的是分配器
    assert (target / "manuscripts/B/b-proof-000000.md").is_file()
    row = next(r for r in _rows(target, "statements") if str(r.get("stmt_id")) == sid)
    assert str(row.get("manuscript_id") or "") == "000000", row
    assert row.get("manuscripts") == {"1": "manuscripts/B/b-proof-000000.md"}, row
    # 不撞号：同一族内 manuscript_id 互不相同（跨族同号合法，K6②），且下一个 B 号不在其中
    per_family: dict[str, list[str]] = {}
    for one in _rows(target, "statements"):
        if one.get("manuscript_id"):
            per_family.setdefault(str(one.get("manuscript_family") or ""), []).append(
                str(one["manuscript_id"]))
    for family, mids in per_family.items():
        assert len(mids) == len(set(mids)), (family, mids)
    fresh = MID.next_manuscript_id(target, family="b-proof")
    assert fresh not in per_family.get("b-proof", []), (fresh, per_family)


# ============================================================ f verify 查悬挂号


def test_f_verify_reports_a_dangling_manuscript_id_and_stays_green_when_present(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """f：`manuscript_id` 指向的稿不在盘上 ⇒ error（点名 stmt 与号）；稿在 ⇒ 绿。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"
    _inherit(source, target)
    row = next(r for r in _rows(target, "statements") if r.get("manuscript_id"))
    sid = str(row["stmt_id"])
    mid = str(row["manuscript_id"])
    rel = str(row["manuscripts"]["1"])
    assert (target / rel).is_file()

    # 正控：稿在盘上 ⇒ 没有这条 error（判据不是恒红）
    def _codes() -> list[str]:
        return [issue.code for issue in V.verify_all(Store(target)).issues]
    assert "statement_manuscript_missing" not in _codes()

    # 悬挂：删掉那份稿 ⇒ error，点名 stmt 与号
    (target / rel).unlink()
    report = V.verify_all(Store(target))
    hits = [i for i in report.issues if i.code == "statement_manuscript_missing"]
    assert hits, [i.code for i in report.issues]
    assert hits[0].table == "statements" and hits[0].row_id == sid, hits[0]
    assert mid in hits[0].message, hits[0].message

    # 反真空：把判据本体打桩成"永远 present" ⇒ 那条 error 消失（红来自这一处）
    monkeypatch.setattr(V, "_statement_manuscript_carrier", lambda root, row: {
        "applicable": bool(row.get("manuscript_id")), "checked": True,
        "manuscript_id": str(row.get("manuscript_id") or ""), "family": "",
        "rel": rel, "present": True, "why": "打桩：永远 present"})
    assert "statement_manuscript_missing" not in [i.code for i in V.verify_all(Store(target)).issues]


# ============================================================ g 受控拒不烧号


def test_g_a_controlled_refusal_does_not_burn_a_manuscript_id(
        tmp_path: pathlib.Path) -> None:
    """g：同一笔形态不合格的落稿连交三次 ⇒ 三次受控拒，`bmanuscript` counters 一格不动。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"
    _inherit(source, target)
    sid = str(_rows(target, "statements")[1]["stmt_id"])
    before = _counters(target)
    b = _b(Store(target))
    for i in range(3):
        got = b.land_manuscript(statement_id=sid, proof_text=BAD_PROOF)
        assert got.get("ok") is False, got
        assert (got.get("problem") or {}).get("kind") == "multiple_proof_sections", got
        assert _counters(target) == before, f"第 {i + 1} 次受控拒烧了号：{_counters(target)}"


# ============================================================ h 重放不报 written


def test_h_replaying_the_same_landing_does_not_report_written(
        tmp_path: pathlib.Path) -> None:
    """h：同一笔重放 ⇒ `written=False` / `preserved=True` / `already=True`，字节不变。"""
    source = _source(tmp_path / "src")
    target = tmp_path / "ws"
    _inherit(source, target)
    sid = str(_rows(target, "statements")[1]["stmt_id"])
    b = _b(Store(target))
    first = b.land_manuscript(statement_id=sid, proof_text=GOOD_PROOF)
    assert first.get("written") is True, first
    rel = str(first.get("path") or "")
    raw = (target / rel).read_bytes()

    for _ in range(2):
        again = b.land_manuscript(statement_id=sid, proof_text=GOOD_PROOF)
        assert again.get("ok") is True, again
        assert again.get("written") is False, again
        assert again.get("preserved") is True, again
        assert again.get("already") is True, again
        assert (target / rel).read_bytes() == raw, "重放改了那份稿的字节"
    assert _counters(target)["bmanuscript"] == 1
