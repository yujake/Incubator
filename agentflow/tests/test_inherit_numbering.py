# -*- coding: utf-8 -*-
"""经验继承判据 ④：编号申领（不是算出来的）。

业主 2026-11-30 裁定逐字：「为了统一设计，文献号、稿号等可让系统现场注册计算。
例如第一次继承拿到 10 篇文献，第二次继承文献号应该从 000011 开始编，但我们可以
不去计算出这个值，而是走申请下一个文献号恰好得到 000011，同时走编号申领
可完美规避编号跳跃或重复的问题」。

所以本文件判的不是"号等于几"，而是三件事：

1. 号从分配器来：空目标拿到的是"该族分配器的前 N 个号"；同一个源的后续一趟
   （源里新增实体）从当前计数器接着发（`test_a` / `test_b2`）。异源继承进非空目标
   现在受控拒（`target_not_empty`，2026-11-30 P1 守卫；判据在 `test_inherit_gaps2.py`）；
2. 同源二次继承不再领号（`test_b`）：已继承的行不重压、不重搬、`counters` 不动；
3. 引用全链跟着新号：六个前缀逐条可解析、正文里的号也改了、漏改一处就红
   （`test_c` / `test_d`）。

反真空两条：把某个族的分配改回"抄 max+1"⇒ a/b 红（`test_f`）；继承路径里真的
`max(...)+1` 写法 = 0（`test_g`，并对正则本身做正控）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re

import pytest

from agentflow import inherit as INH
from agentflow import inherit_land as LAND
from agentflow import inherit_renumber as REN
from agentflow import manuscriptfamily as MF
from agentflow import manuscriptids as MIDS
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import signatures as SIG
from agentflow.inherit_closure import _iter_strings
from agentflow.store import Store
from inherit_signs import make_signed, make_signed_row

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC = REPO / "projects" / "ode-cdc-p346"

pytestmark = pytest.mark.skipif(
    not SRC.is_dir(),
    reason="本地夹具 projects/ode-cdc-p346 不在盘上（projects/ 为本地、不入库；继承判据依赖该真机项目），本文件跳过（不计 pass）。",
)

HALVES = ("inherit.py", "inherit_closure.py", "inherit_renumber.py",
          "inherit_land.py", "inherit_assets.py")


# ---------------------------------------------------------------- 夹具


def _rows(table: str) -> list[dict]:
    doc = json.loads((SRC / "data" / f"{table}.json").read_text(encoding="utf-8"))
    return doc["rows"]


def _tpl(table: str, ident: str) -> dict:
    """从真机源取一行当模板（字段齐全，能过 `validate_table`）。"""
    field = S.TABLES[table]["id_field"]
    for row in _rows(table):
        if str(row.get(field)) == ident:
            return copy.deepcopy(row)
    raise AssertionError(f"模板行不存在：{table}[{ident}]")


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows}, ensure_ascii=False),
        encoding="utf-8")


def _mini_source(root: pathlib.Path) -> pathlib.Path:
    """一份小源：号故意稀疏（000500 / 000700 / 000011 …），好让"领号"与"抄号"分家。

    行都是真机行当模板再逐格改（字段齐全、过校验）；sparse 的意思是：这份源里的号在
    目标里必然要变号 —— 变了号才能判"引用有没有全链跟上"。
    """
    root.mkdir(parents=True, exist_ok=True)
    stmt_a = _tpl("statements", "000000")
    stmt_b = _tpl("statements", "000001")
    stmt_a.update({"stmt_id": "000500", "source_lit_id": "000011",
                   "statement_full": "定义见 lit:000011。", "statement_text": "mini-a", "label": "mini-a",
                   "proof_text": "", "quote": "", "quote_span": "", "quote_verified": None,
                   "quote_reason": "mini 夹具 A", "derived_from": []})
    stmt_b.update({"stmt_id": "000700", "source_lit_id": "000011",
                   "statement_full": "承 stmt:000500；另有 exp:000033、doc:000007、rel:000042。",
                   "statement_text": "mini-b", "label": "mini-b",
                   "proof_text": "", "quote": "", "quote_span": "", "quote_verified": None,
                   "quote_reason": "mini 夹具 B", "derived_from": ["000500"]})
    lit = _tpl("literature", "000000")
    lit.update({"lit_id": "000011", "path": "000011/paper.pdf",
                "source_request_ids": [], "title": "Mini paper"})
    dep = _tpl("dependencies", "000000")
    dep.update({"dep_id": "000002", "used_by": "stmt:000500", "label": "lit:000011",
                "source_lit_id": "000011", "source_stmt_id": None})
    doc = _tpl("documents", "000000")
    claim = copy.deepcopy(doc["claims"][0])
    claim.update({"citations": ["stmt:000700", "lit:000011"], "claim_id": "claim-1"})
    doc.update({"doc_id": "000007", "markdown_path": "manuscripts/G/000007.md",
                "claims": [claim]})
    rep = _tpl("analysis_reports", "000000")
    rep.update({"report_id": "000005", "request": "stmt:000500",
                "params": {"targets": ["stmt:000500"]},
                "summary": "从 stmt:000700 展开；根 lit:000011。",
                "payload": {"targets": [{"stmt_id": "000700"}],
                            "node": {"stmt_id": "000500"},
                            "chains": {"stmt:000700": {"dep_ids": ["000002"]}}},
                "markdown_path": "manuscripts/C/c-analysis-000005.md"})
    rel = _tpl("relations", "000000")
    rel.update({"relation_id": "000042", "lit_id": "000011",
                "supporting_lit_ids": [], "duplicate_of": None,
                "concept_ids": ["000500", "000700"],
                "concept_group_key": "000500|000700",
                "dedup_key": "000500|000700::0000000000000000",
                "description": "mini relation",
                "quote": "mini quote for relation 000042",
                "quote_normalized": "mini quote for relation 000042"})
    exp = _tpl("experiments", "000000")
    exp.update({"experiment_id": "000033", "code_path": "code/exp/e-mini.py",
                "code_hash": "0" * 16, "artifact_paths": [], "manuscript": "",
                "observations": {}})
    for table, rows in (("statements", [stmt_a, stmt_b]), ("literature", [lit]),
                        ("dependencies", [dep]), ("documents", [doc]),
                        ("analysis_reports", [rep]), ("relations", [rel]),
                        ("experiments", [exp])):
        _dump(root, table, rows)
    # 文件：文献一篇（装进它自己的目录）、两份 F 稿、成文两份、E 的脚本
    doc_text = "成文 stmt:000700 / lit:000011\n".encode("utf-8")
    for rel, data in (
            ("library/000011/paper.pdf", b"%PDF-1.4 mini"),
            ("manuscripts/G/000007.md", doc_text),
            ("manuscripts/C/c-analysis-000005.md", "报告 stmt:000500\n".encode("utf-8")),
            ("code/exp/e-mini.py", b"print('mini')\n")):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for old, new in (("000005", "000014"), ("000010", "000015")):
        text = (SRC / f"manuscripts/F/f-proof-{old}.md").read_text(encoding="utf-8")
        text = re.sub(r"手稿号=\d{6}", f"手稿号={new}", text)
        if "## 证明" not in text:
            text = text.rstrip("\n") + "\n\n## 证明\n\nmini-" + new + "\n"
        path = root / f"manuscripts/F/f-proof-{new}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    # 两份稿各自挂到一条命题上（`manuscripts` 是唯一真相）
    for row, new in ((stmt_a, "000014"), (stmt_b, "000015")):
        rel = f"manuscripts/F/f-proof-{new}.md"
        sha = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        row.update({"manuscripts": {"1": rel}, "manuscript_id": new,
                    "manuscript_family": "f-proof", "proof_no": 1,
                    "manuscript_sha256": {"1": sha}, "proof_sha256": None,
                    "quote_carrier": {"manuscript": rel, "manuscript_id": new},
                    "line_range": rel, "bits": {}})
        make_signed(root, row)         # 真签（2026-12-02 起只搬有真 V 签的命题）
        row["bits"]["reviewed"] = True  # 这两条是"审过的好概念"（2026-12-19 概念同一把尺）
    doc["content_sha256"] = SIG.content_sha256_of(doc)
    _dump(root, "statements", [stmt_a, stmt_b])
    _dump(root, "documents", [doc])
    return root


def _snap(root: pathlib.Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()
            and p.relative_to(root).as_posix() != _LOCK_TRACE_REL}


#: 目标工作区里唯一允许"同源第二趟之后字节变了"的那一份东西：表锁埋点流水。
#:
#: 为什么它是例外（2026-12-12，`locktrace` 落地之后的读数）：
#:
#:   * 它是 append-only 的诊断流水，不是被继承的状态 —— 落点在 `data/.locks/`（锁文件
#:     本来也住那里，`wellformed/naming` 把这个目录整条当管道），与 `data/*.json` 那
#:     几张表、`manuscripts/` 那几份稿不是同一类东西；
#:   * 它按「值得看才落一行」的口径写盘：等锁 >= 5ms 或持锁 >= 50ms 才留一条。第二趟
#:     继承要拿 `experiments` / `relations` / `literature` 三把锁去比对整份盘，实测持锁
#:     51.9 / 53.1 / 59.6ms ⇒ 正好越过 50ms 那条线，于是多三行 release 记录；
#:   * 把它当成"继承写了东西"会指错方向：这一趟 `allocated` 两张都是空、`written.files`
#:     是 0、`counters` 与每张表的行数都没动（下面那几条断言仍然全在，一条没放宽）；
#:   * 反过来把阈值抬高来让它不写，会让这条判据变成"看这一趟跑多快"的运气题。
#:
#: 所以这里只放行这一个路径，且仍逐条比对：除它以外任何一个字节变了都算红（下面那条
#: 断言把"变了哪些"整份列出来）。
_LOCK_TRACE_REL = "data/.locks/locktrace.jsonl"


def _append_rows(root: pathlib.Path, table: str, extra: list[dict]) -> None:
    """往小源的某张表追加行（同源第二趟：源里新增实体，不是换一个源）。"""
    path = root / "data" / f"{table}.json"
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    rows.extend(extra)
    _dump(root, table, rows)


def _extend_mini_source(root: pathlib.Path) -> None:
    """同源第二趟：往同一份源（同一绝对路径）里加一批新实体。

    2026-11-30（P1 守卫）：继承只往空目标里搬；"目标已有资产 ⇒ 接着发号"这条语义
    现在只对同一个源成立（源里新增的实体才领号）。所以这里不换源，只在原来那份
    小源上追加：七张表各加一行（新行引旧行，用来判"跨批次的引用也改了号"）＋
    三份新文件＋一份新 F 稿（挂在新命题上）。
    """
    stmt_c = _tpl("statements", "000002")
    stmt_c.update({"stmt_id": "000800", "source_lit_id": "000012",
                   "statement_full": "承 stmt:000500；另有 exp:000033、doc:000007、rel:000042。",
                   "statement_text": "mini-c", "label": "mini-c",
                   "proof_text": "", "quote": "", "quote_span": "", "quote_verified": None,
                   "quote_reason": "mini 夹具 C", "derived_from": ["000500"],
                   "manuscripts": {"1": "manuscripts/F/f-proof-000016.md"},
                   "manuscript_id": "000016", "manuscript_family": "f-proof",
                   "proof_no": 1, "manuscript_sha256": {}})
    lit2 = _tpl("literature", "000001")
    lit2.update({"lit_id": "000012", "path": "000012/paper2.pdf",
                 "source_request_ids": [], "title": "Mini paper 2"})
    dep2 = _tpl("dependencies", "000003")
    dep2.update({"dep_id": "000003", "used_by": "stmt:000800", "label": "lit:000012",
                 "source_lit_id": "000012", "source_stmt_id": None})
    doc2 = _tpl("documents", "000000")
    claim2 = copy.deepcopy(doc2["claims"][0])
    claim2.update({"citations": ["stmt:000800", "lit:000012"], "claim_id": "claim-2"})
    doc2.update({"doc_id": "000008", "markdown_path": "manuscripts/G/000008.md",
                 "claims": [claim2]})
    doc2["content_sha256"] = SIG.content_sha256_of(doc2)
    rep2 = _tpl("analysis_reports", "000000")
    rep2.update({"report_id": "000006", "request": "stmt:000800",
                 "params": {"targets": ["stmt:000800"]},
                 "summary": "从 stmt:000800 展开；根 lit:000012。",
                 "payload": {"targets": [{"stmt_id": "000800"}],
                             "node": {"stmt_id": "000500"},
                             "chains": {"stmt:000800": {"dep_ids": ["000003"]}}},
                 "markdown_path": "manuscripts/C/c-analysis-000006.md"})
    rel2 = _tpl("relations", "000001")
    rel2.update({"relation_id": "000043", "lit_id": "000012",
                 "supporting_lit_ids": [], "duplicate_of": None,
                 "concept_ids": ["000500", "000800"],
                 "concept_group_key": "000500|000800",
                 "dedup_key": "000500|000800::0000000000000000",
                 "description": "mini relation 2",
                 "quote": "mini quote for relation 000043",
                 "quote_normalized": "mini quote for relation 000043"})
    exp2 = _tpl("experiments", "000001")
    exp2.update({"experiment_id": "000034", "code_path": "code/exp/e-mini2.py",
                 "code_hash": "0" * 16, "artifact_paths": [], "manuscript": "",
                 "observations": {}})
    for table, extra in (("statements", [stmt_c]), ("literature", [lit2]),
                        ("dependencies", [dep2]), ("documents", [doc2]),
                        ("analysis_reports", [rep2]), ("relations", [rel2]),
                        ("experiments", [exp2])):
        _append_rows(root, table, extra)
    for rel, data in (
            ("library/000012/paper2.pdf", b"%PDF-1.4 mini2"),
            ("manuscripts/G/000008.md", "成文 stmt:000800 / lit:000012\n".encode("utf-8")),
            ("manuscripts/C/c-analysis-000006.md", "报告 stmt:000800\n".encode("utf-8")),
            ("code/exp/e-mini2.py", b"print('mini2')\n")):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    text = (root / "manuscripts/F/f-proof-000014.md").read_text(encoding="utf-8")
    text = re.sub(r"手稿号=\d{6}", "手稿号=000016", text)
    (root / "manuscripts/F/f-proof-000016.md").write_text(text, encoding="utf-8")
    # 新命题也要真签（否则第二趟一条都不搬，"跨批次引用也改号"就量不到）
    rows = json.loads((root / "data" / "statements.json").read_text(encoding="utf-8"))["rows"]
    fresh = next(row for row in rows if str(row.get("stmt_id")) == "000800")
    make_signed(root, fresh)
    fresh["bits"]["reviewed"] = True
    _dump(root, "statements", rows)


def _row_ids(root: pathlib.Path, table: str) -> list[str]:
    store = Store(root)
    field = S.TABLES[table]["id_field"]
    return [str(row.get(field)) for row in store.rows(table)]


@pytest.fixture(scope="module")
def first(tmp_path_factory) -> dict:
    """空目标 + 真机源：一次继承（这一份只给 a 用，别的判据另建目标，互不踩）。"""
    target = tmp_path_factory.mktemp("num-first") / "ws"
    got = INH.inherit_workspace(SRC, target)
    assert got["checked"], got["problems"]
    return {"target": target, "got": got}


@pytest.fixture(scope="module")
def second_batch(tmp_path_factory) -> dict:
    """同一个源继承两次：小源 v1 ⇒ 空目标；小源 v2（同一路径、新增实体）⇒ 同一目标。

    2026-11-30（P1 守卫）以前这一格是"先继承真机源、再把一份小源继承进非空目标"；
    那种异源合并现在受控拒（`target_not_empty`）。业主保住的那条语义是
    "同一个源再继承到同一目标"，所以这里改成同一份小源的增量第二趟：
    目标里每一行都在这个源的台账映射里 ⇒ 守卫放行，新实体接着当前计数器发号。
    """
    source = _mini_source(tmp_path_factory.mktemp("num-mini") / "src")
    target = tmp_path_factory.mktemp("num-second") / "ws"
    assert INH.inherit_workspace(source, target)["checked"]
    _extend_mini_source(source)
    before = _snap(target)
    ids_before = {table: set(_row_ids(target, table)) for table in REN.ID_TABLES}
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got["problems"]
    return {"target": target, "source": source, "got": got,
            "before": before, "ids_before": ids_before}


# ---------------------------------------------------------------- a：空目标 = 分配器前 N 个


def test_a_empty_target_gets_the_allocators_first_n_per_family(first):
    """a 空目标：每族手稿号 = 该族分配器的前 N 个（0..N-1），逐族贴读数。"""
    target, got = first["target"], first["got"]
    for family in MF.FAMILY_ORDER:
        files = [rel for rel in _row_paths(target)
                 if MF.classify_manuscript(rel).get("family") == family]
        cited = sorted(int(MF.classify_manuscript(rel)["id"]) for rel in files)
        if not cited:
            continue
        assert cited == list(range(len(cited))), (family, cited)
        key = MIDS.FAMILY_COUNTERS[family]
        assert got["counters"][key] == len(cited), (family, got["counters"])
    # 七类台账号同样是"前 N 个"
    for table in REN.ID_TABLES:
        ids = sorted(int(one) for one in _row_ids(target, table))
        assert ids == list(range(len(ids))), (table, ids[:5], len(ids))
        key = S.TABLES[table]["id_kind"]
        if ids:
            assert got["counters"].get(key) == len(ids), (table, got["counters"])
        else:
            # 2026-12-19 概念按审核尺筛过之后，纯未签概念撑起来的表可能整表为空；
            # 空表不该凭空有一条计数器（与上面"空族"同一条）。
            assert int(got["counters"].get(key) or 0) == 0, (table, got["counters"])
    # 真机 ode-cdc-p346：概念按审核尺筛后只进好概念/依赖面概念；stmt 按实进条数核。
    assert got["counters"]["stmt"] == len(_row_ids(target, "statements"))
    assert got["counters"]["lit"] == 2


def _row_paths(root: pathlib.Path) -> list[str]:
    base = root / "manuscripts"
    return [p.relative_to(root).as_posix() for p in base.rglob("*.md")] if base.exists() else []


# ---------------------------------------------------------------- b：同源二次继承不领号


def test_b_same_source_second_time_allocates_nothing(tmp_path):
    """b 同源再继承：不领号、不重压、不重搬、counters 不动、目标逐字节不变。"""
    target = tmp_path / "ws"
    assert INH.inherit_workspace(SRC, target)["checked"]
    before = _snap(target)
    counters_before = json.loads((target / "data/counters.json").read_text(encoding="utf-8"))
    rows_before = {table: len(_row_ids(target, table)) for table in REN.ID_TABLES}
    got = INH.inherit_workspace(SRC, target)
    assert got["checked"], got["problems"]
    assert got["readings"]["allocated"]["manuscripts"] == {}
    assert got["readings"]["allocated"]["tables"] == {}
    assert all(value == 0 for value in got["written"]["tables"].values())
    assert got["written"]["files"] == 0 and got["written"]["renamed"] == 0
    assert got["plan"]["by_family"] == {} and got["plan"]["by_table"] == {}
    counters_after = json.loads((target / "data/counters.json").read_text(encoding="utf-8"))
    assert counters_before == counters_after
    assert {table: len(_row_ids(target, table)) for table in REN.ID_TABLES} == rows_before
    after = _snap(target)
    changed = sorted(key for key in (set(before) | set(after))
                     if before.get(key) != after.get(key))
    # 逐字节比对照旧，只多一个例外（锁埋点流水，理由见 `_LOCK_TRACE_REL` 的注释）：
    # 除它以外改名 / 多一份 / 少一份 / 内容变了都算红，且把整份清单列出来。
    assert [key for key in changed if key != _LOCK_TRACE_REL] == [], changed


# --------------------------------------- b2：同源第二趟（源里新增实体）⇒ 接着发号


def test_b2_same_source_increment_continues_from_the_current_counter(second_batch):
    """b2 同一个源的第二趟：新实体从当前计数器接着发（业主的"000011 → 下一个"形状）。"""
    target, got = second_batch["target"], second_batch["got"]
    # 文献：目标原有 1 篇（000000）⇒ 源里新增的 000012 领到 000001
    assert got["plan"]["by_table"]["literature"] == {"000012": "000001"}
    assert got["counters"]["lit"] == 2
    # 命题：目标原有 2 条 ⇒ 源里新增的 000800 领到 000002（不跳号、不撞号）
    assert got["plan"]["by_table"]["statements"] == {"000800": "000002"}
    assert got["counters"]["stmt"] == 3
    # 手稿：F 族原有 2 份 ⇒ 新增的 000016 领到 000002
    assert got["plan"]["by_family"]["f-proof"] == {"000016": "000002"}
    assert got["counters"]["manuscript"] == 3
    # 其它族各自接着发
    assert got["plan"]["by_table"]["dependencies"] == {"000003": "000001"}
    # 2026-12-06：documents / analysis_reports 不是继承资产 ⇒ 它们不参与重编号
    assert "documents" not in got["plan"]["by_table"], got["plan"]["by_table"]
    assert "analysis_reports" not in got["plan"]["by_table"], got["plan"]["by_table"]
    assert got["plan"]["by_table"]["relations"] == {"000043": "000001"}
    assert got["plan"]["by_table"]["experiments"] == {"000034": "000001"}
    # 没有撞号：新号一个都不在"目标原有号"里（原有号是继承前那一刻的快照）
    for table, mapping in got["plan"]["by_table"].items():
        clash = second_batch["ids_before"][table] & set(mapping.values())
        assert not clash, (table, clash)
    # 老文件没被重压（快照里只多出新引入的那几份）
    after = _snap(target)
    changed = [key for key in second_batch["before"]
               if not key.startswith("data/")          # 表快照按定义会变（新行进来了）
               and second_batch["before"][key] != after.get(key)]
    assert changed == [], changed


def test_b2_literature_path_and_library_directory_follow_the_new_number(second_batch):
    """b2 文献：`literature.path` 与 `library/<号>/` 目录名都跟着新号。"""
    target = second_batch["target"]
    rows = Store(target).rows("literature")
    row = next(one for one in rows if one["lit_id"] == "000001")
    assert row["path"] == "000001/paper2.pdf", row["path"]
    assert (target / "library/000001/paper2.pdf").is_file()
    assert not (target / "library/000012").exists()


# ---------------------------------------------------------------- c：六前缀全链一致


def _prefix_tokens(root: pathlib.Path, prefixes: tuple[str, ...],
                   *,
                   override: dict[str, list[dict]] | None = None) -> dict[str, list[str]]:
    """扫七张表的全部字符串，按前缀收 `前缀:号`（与继承用的正则同一处 `REN.CITATION_RE`）。"""
    out: dict[str, list[str]] = {}
    store = Store(root)
    for table in INH.INHERIT_TABLES:
        rows = (override or {}).get(table)
        if rows is None:
            rows = store.rows(table)
        for row in rows:
            for text in _iter_strings(row):
                for match in REN.CITATION_RE.finditer(str(text)):
                    if match.group(1) in prefixes:
                        out.setdefault(match.group(1), []).append(match.group(2))
    return out


def _dangling(root: pathlib.Path, prefixes: tuple[str, ...],
              *, override: dict[str, list[dict]] | None = None) -> dict[str, list[str]]:
    """每个前缀的悬挂号（目标里解析不到行的号）。"""
    known: dict[str, set[str]] = {}
    for prefix, table in S.CITATION_PREFIXES.items():
        if table in INH.INHERIT_TABLES:
            field = S.TABLES[table]["id_field"]
            known[prefix] = {str(row.get(field)) for row in Store(root).rows(table)}
    bad: dict[str, list[str]] = {}
    for prefix, codes in _prefix_tokens(root, prefixes, override=override).items():
        missing = sorted({code for code in codes if code not in known.get(prefix, set())})
        if missing:
            bad[prefix] = missing
    return bad


def test_c_every_prefix_resolves_to_a_row_in_the_new_workspace(second_batch):
    """c 六前缀（`eval` 已退役，其余五个有实物）：逐条解析到新行，零悬挂。"""
    target = second_batch["target"]
    live = tuple(prefix for prefix, table in S.CITATION_PREFIXES.items()
                 if table in INH.INHERIT_TABLES)
    # documents 不继承 ⇒ `doc` 前缀不再有实物（`live` 由 INHERIT_TABLES 现算）
    assert set(live) == {"rel", "lit", "exp", "stmt"}, live
    assert S.CITATION_PREFIXES["eval"] == "eval_results"
    tokens = _prefix_tokens(target, live)
    assert set(tokens) == set(live), tokens          # 五个前缀都有实物（反真空的第一半）
    assert _dangling(target, live) == {}
    # 改过的号真的落地了：小源里的旧号一个都不该剩在这两处
    # documents 整表不继承 ⇒ 目标里它是空的（连旧号都不会出现）
    assert Store(target).rows("documents") == []
    assert "000012/" not in json.dumps(Store(target).rows("literature"), ensure_ascii=False)


def test_c_anti_vacuum_one_unjumped_reference_is_reported(second_batch):
    """c 反真空：漏改一处引用（号还是旧的）⇒ 那个前缀当场悬挂。"""
    target = second_batch["target"]
    live = tuple(prefix for prefix, table in S.CITATION_PREFIXES.items()
                 if table in INH.INHERIT_TABLES)
    assert _dangling(target, live) == {}
    # 2026-12-06：documents 不再继承 ⇒ 这一条改用继承进来的表就地造一行来模拟漏改
    # （判据本身「_dangling 认不认旧号」一个字没变；这里用 statements，它是继承表）。
    rows = [{"stmt_id": "000001", "kind": "lemma", "status": "active",
             "statement_full": "承 stmt:000800；另有 lit:000012。",
             "proof_text": "夹具"}]
    bad = _dangling(target, live, override={"statements": rows})
    assert bad.get("stmt") == ["000800"], bad
    assert bad.get("lit") == ["000012"], bad


# ---------------------------------------------------------------- d：正文里的号也改了


def test_d_body_references_move_with_the_new_numbers(second_batch):
    """d 正文里的编号引用也改了：贴改前/改后（只用继承进来的表）。

    2026-12-06：`documents` / `analysis_reports` 不再是继承资产 ⇒ 那两张表在目标里是空的，
    这一条只对继承表断言"号跟着搬"（判据口径没变：改前是旧号、改后是新号）。
    """
    target = second_batch["target"]
    stmts = {row["stmt_id"]: row for row in Store(target).rows("statements")}
    dep = next(row for row in Store(target).rows("dependencies") if row["dep_id"] == "000001")
    before_after = [
        ("statements[000002].statement_full",
         stmts["000002"]["statement_full"],
         # 2026-12-06: documents is not inherited, so `doc:` numbers stay as-is
         "承 stmt:000000；另有 exp:000000、doc:000007、rel:000000。"),
        ("dependencies[000001].used_by", dep["used_by"], "stmt:000002"),
    ]
    for where, after, expected in before_after:
        assert after == expected, (where, after)
    assert stmts["000002"]["derived_from"] == ["000000"]
    assert stmts["000002"]["source_lit_id"] == "000001"
    # 两张不继承的表在目标里是空的（新口径的负控）
    assert Store(target).rows("documents") == []
    assert Store(target).rows("analysis_reports") == []
def test_d_manuscript_header_cells_rewritten_and_signed_body_untouched(second_batch):
    """d 稿头：`手稿号=` 跟着新号；`## 证明` 正文一个字节不碰。"""
    target, source = second_batch["target"], second_batch["source"]
    text = (target / "manuscripts/F/f-proof-000002.md").read_text(encoding="utf-8")
    assert "手稿号=000002" in text and "手稿号=000016" not in text
    head, _sep, body = text.partition("## 证明")
    assert "手稿号=000002" in head
    origin = (source / "manuscripts/F/f-proof-000016.md").read_text(encoding="utf-8")
    assert body == origin.partition("## 证明")[2]     # 正文逐字保留
    assert "手稿号=000016" in origin.partition("## 证明")[0]
    other = (target / "manuscripts/F/f-proof-000000.md").read_text(encoding="utf-8")
    assert "手稿号=000000" in other and "手稿号=000014" not in other


def test_d_signed_proof_text_is_kept_and_recorded():
    """d 反真空：被签的 `proof_text` 不重写，但"本来会改"逐格记读数（不静默跳过）。"""
    row = {"stmt_id": "000000", "proof_text": "见 stmt:000005。", "proof_sha256": "a" * 64,
           "manuscripts": {}, "manuscript_id": "", "bits": {}}
    audits: list[dict[str, str]] = []
    got = REN.rewrite_row("statements", row, {
        "rel_map": {}, "id_maps": {"stmt": {"000005": "000001"}},
        "by_table": {"statements": {"000000": "000000"}}, "ms_maps": {},
        "lit_maps": {}, "copied_sha": {}}, audits)
    assert got["proof_text"] == "见 stmt:000005。"          # 原字节
    assert any(one.get("field") == "proof_text" and one.get("to") == "见 stmt:000001。"
               for one in audits)
    # 正控：同一行去掉 `proof_sha256`（没签）⇒ 正文照改
    plain = {key: value for key, value in row.items() if key != "proof_sha256"}
    got2 = REN.rewrite_row("statements", plain, {
        "rel_map": {}, "id_maps": {"stmt": {"000005": "000001"}},
        "by_table": {"statements": {"000000": "000000"}}, "ms_maps": {},
        "lit_maps": {}, "copied_sha": {}}, [])
    assert got2["proof_text"] == "见 stmt:000001。"


def _history_row() -> dict:
    """一条"被签 + 带两条历史"的命题行（历史正文里各引一个旧命题号）。"""
    old_a = "旧版甲：本步承 stmt:000005 的记号。"
    old_b = "旧版乙：合并稿沿用 stmt:000005 的写法。"
    history = [
        {"text": old_a, "sha": PR.proof_sha(old_a), "at": "2026-01-01T00:00:00+08:00",
         "replaced_by": "b" * 64, "proof_no": 1},
        {"text": old_b, "sha": PR.proof_sha(old_b), "at": "2026-01-02T00:00:00+08:00",
         "replaced_by": "c" * 64},
    ]
    return {
        "stmt_id": "000000",
        "statement_full": "陈述；承 stmt:000005。",
        "proof_text": "现行正文，承 stmt:000005。",
        "proof_sha256": PR.proof_sha("现行正文，承 stmt:000005。"),
        "manuscripts": {"1": "manuscripts/F/f-proof-000016.md"},
        "proof_history": history,
        "bits": {},
    }


def _history_ctx() -> dict:
    return {"rel_map": {"manuscripts/F/f-proof-000016.md":
                        "manuscripts/F/f-proof-000002.md"},
            "id_maps": {"stmt": {"000005": "000001"}},
            "by_table": {"statements": {"000000": "000000"}}, "ms_maps": {},
            "lit_maps": {}, "copied_sha": {}}


def test_d_signed_proof_history_text_is_kept_and_recorded(monkeypatch):
    """d 判据 ①/②/③：`proof_history[*].text` 是被签的那一版正文，继承不改它。

    ① 正控：两条历史正文里的 `stmt:000005` 本来会被映射成 `stmt:000001`，继承后文本
       逐字节不变、现算 sha 与条目记的 `sha` 一致；
    ② 反真空：把 `proof_history[].text` 从 `SIGNED_TEXT_CELLS` 摘掉 ⇒ 同一条正文被改写、
       sha 当场对不上（同一支判据变红）；
    ③ 号映射仍生效：同一行的 `statement_full` / `manuscripts` 路径照常按映射改；
       历史条目里除 `text` 外的格（`sha` / `replaced_by` / `at` / `proof_no`）原样 ——
       `proof_no` 是命题内"第几份证明"，不是会重编号的全局号。
    """
    row = _history_row()
    audits: list[dict[str, str]] = []
    got = REN.rewrite_row("statements", row, _history_ctx(), audits)
    # ③ 号映射仍生效（同一行的其它格）
    assert got["statement_full"] == "陈述；承 stmt:000001。"
    assert got["manuscripts"]["1"] == "manuscripts/F/f-proof-000002.md"
    assert got["proof_text"] == row["proof_text"]          # 现行正文也被同一行签绑着
    # ① 历史正文原字节 + 现算 sha 与条目一致
    assert [entry["text"] for entry in got["proof_history"]] \
        == [entry["text"] for entry in row["proof_history"]]
    for before, after in zip(row["proof_history"], got["proof_history"]):
        assert PR.proof_sha(after["text"]) == after["sha"]
        assert after["sha"] == before["sha"]
        assert after["at"] == before["at"]
        assert after["replaced_by"] == before["replaced_by"]
    assert got["proof_history"][0]["proof_no"] == 1
    # 读数：逐格记下"本来会改"（不是静默跳过）
    kept = {one.get("field"): one for one in audits
            if str(one.get("field") or "").startswith("proof_history[")}
    assert kept["proof_history[0].text"]["to"] == "旧版甲：本步承 stmt:000001 的记号。"
    assert kept["proof_history[1].text"]["to"] == "旧版乙：合并稿沿用 stmt:000001 的写法。"
    # ② 反真空：摘掉这条保护 ⇒ 同一条正文被改写、sha 对不上
    monkeypatch.setattr(
        REN, "SIGNED_TEXT_CELLS",
        tuple(cell for cell in REN.SIGNED_TEXT_CELLS if cell != "proof_history[].text"))
    broken = REN.rewrite_row("statements", row, _history_ctx(), [])
    assert broken["proof_history"][0]["text"] == "旧版甲：本步承 stmt:000001 的记号。"
    assert PR.proof_sha(broken["proof_history"][0]["text"]) \
        != broken["proof_history"][0]["sha"], "摘掉保护后 sha 仍对得上 ⇒ 这条判据是真空的"


def test_d_inherited_proof_history_keeps_the_signed_text_end_to_end(tmp_path):
    """d 正控（真继承）：带 history 的源 ⇒ 目标里 `proof_history` 每条文本 sha 与条目一致。

    源里那一条命题自己引自己（`stmt:000005`）；继承后目标号是 `stmt:000000` ⇒
    行上的 `statement_full` 改号，历史正文一个字节不动（它绑的是条目自己的 `sha`）。
    """
    source = tmp_path / "source"
    source.mkdir(parents=True)
    old = "旧版：本步承 stmt:000005 的记号。"
    row = make_signed_row(source, stmt_id="000005", ms_id="000005",
                          statement_text="夹具命题：承 stmt:000005 的记号。",
                          body="夹具正文：承 stmt:000005 的记号。\n")
    row["statement_full"] = "夹具命题：承 stmt:000005 的记号。"
    row["proof_history"] = [{
        "text": old, "sha": PR.proof_sha(old), "at": "2026-01-01T00:00:00+08:00",
        "replaced_by": row["proof_sha256"], "proof_no": 1}]
    for table in INH.INHERIT_TABLES:
        (source / "data").mkdir(parents=True, exist_ok=True)
        rows = [row] if table == "statements" else []
        (source / "data" / f"{table}.json").write_text(
            json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                       ensure_ascii=False), encoding="utf-8")
    target = tmp_path / "target"
    got = INH.inherit_workspace(source, target)
    assert got["checked"], got["problems"]
    rows = Store(target).rows("statements")
    assert [r.get("stmt_id") for r in rows] == ["000000"], rows
    kept = rows[0]
    # ③ 号映射仍生效：同一行的命题正文与稿路径都改了
    assert kept["statement_full"] == "夹具命题：承 stmt:000000 的记号。"
    assert kept["manuscripts"]["1"] == "manuscripts/F/f-proof-000000.md"
    # ① 历史条目文本原字节，现算 sha 与条目记的 sha 一致
    entry = kept["proof_history"][0]
    assert entry["text"] == old
    assert PR.proof_sha(entry["text"]) == entry["sha"]
    # 读数逐格记下"本来会改"
    kept_notes = [one for one in got["readings"]["other_audits"]
                  if one.get("field") == "proof_history[0].text"]
    assert kept_notes, got["readings"]["other_audits"]
    assert kept_notes[0]["to"] == "旧版：本步承 stmt:000000 的记号。"


# ---------------------------------------------------------------- e：counters 自洽


def test_e_counters_are_self_consistent_per_kind_and_family(second_batch):
    """e `counters` 与已用号逐族/逐类自洽：每格 = 最大号 + 1，空族没有键。"""
    target = second_batch["target"]
    counters = json.loads((target / "data/counters.json").read_text(encoding="utf-8"))["counters"]
    from agentflow import manuscriptids as MIDS
    for family in MF.FAMILY_ORDER:
        key = MIDS.FAMILY_COUNTERS[family]
        used = [int(MF.classify_manuscript(rel)["id"])
                for rel in _row_paths(target)
                if MF.classify_manuscript(rel).get("family") == family]
        assert counters.get(key, 0) == (max(used) + 1 if used else 0), (family, counters)
        assert (key in counters) == bool(used), (family, "空族的计数器键不该凭空出现")
    for table in REN.ID_TABLES:
        kind = S.TABLES[table]["id_kind"]
        ids = [int(one) for one in _row_ids(target, table)]
        assert counters.get(kind, 0) == max(ids) + 1, (table, counters)
    # 分配器自己也不认为有洞
    from agentflow.verify import verify_all
    report = verify_all(Store(target))
    assert not [issue for issue in report.issues if issue.code in ("counter_behind", "id_gap")]


# ---------------------------------------------------------------- f：反真空（改回抄 max+1）


def _first_n_problems(plan: dict, alloc: dict) -> list[str]:
    """a 的口径抽成一段可复用的判据（反真空要拿它去判"红"）。"""
    problems: list[str] = []
    for table, mapping in (plan.get("by_table") or {}).items():
        values = list(mapping.values())
        if len(set(values)) != len(values):
            problems.append(f"{table} 有重复号：{values}")
    for family, mapping in (plan.get("by_family") or {}).items():
        values = list(mapping.values())
        if len(set(values)) != len(values):
            problems.append(f"{family} 有重复号：{values}")
    return problems


def test_f_reverting_one_family_to_max_plus_one_turns_a_b_red(monkeypatch, tmp_path):
    """f 反真空：把 F 族的分配改回"抄 max+1" ⇒ 号重复（a/b 的判据当场红）。"""
    target = tmp_path / "ws"
    assert INH.inherit_workspace(SRC, target)["checked"]

    def _max_plus_one(order, *, root, known):
        """旧实现：抄"目标里已用最大号 + 1"（不领号、每份都同一个数）。"""
        out: dict[str, dict[str, str]] = {}
        for family in MF.FAMILY_ORDER:
            held = (order.get("families") or {}).get(family) or []
            used = [int(MF.classify_manuscript(rel)["id"])
                    for rel in _row_paths(root)
                    if MF.classify_manuscript(rel).get("family") == family]
            for old in held:
                out.setdefault(family, {})[old] = f"{max(used) + 1:06d}"
        return out

    monkeypatch.setattr(INH, "allocate_manuscripts", _max_plus_one)
    # 同一个源再继承一次（目标里每一行都来自它 ⇒ 守卫放行；已继承的行不重写，
    # 但被打了桩的分配器仍会给全部 F 稿算出同一个号 ⇒ 反真空要的那条红）。
    got = INH.inherit_workspace(SRC, target)
    # 红：同族两份稿拿到同一个号（文件互相覆盖）—— a/b 两条判据都以"号唯一"为前提
    problems = _first_n_problems({"by_family": got["plan"]["by_family"]}, {})
    assert problems, got["plan"]["by_family"]
    assert len(set(got["plan"]["by_family"]["f-proof"].values())) == 1


# ---------------------------------------------------------------- g：继承路径里没有 max+1


_MAX_PLUS_ONE = re.compile(r"max\s*\([^)]*\)\s*\+\s*1")


def test_g_no_max_plus_one_anywhere_in_the_inherit_path():
    """g 全仓搜继承路径里 `max(...)+1` 类写法 = 0（现算），并对正则本身做正控。"""
    assert _MAX_PLUS_ONE.search("lit = max(used) + 1")          # 正控：正则认得出
    pkg = REPO / "agentflow" / "src" / "agentflow"
    hits = {}
    for name in HALVES:
        text = (pkg / name).read_text(encoding="utf-8")
        found = _MAX_PLUS_ONE.findall(text)
        if found:
            hits[name] = found
    assert hits == {}, hits


# ---------------------------------------------------------------- h：逐字节可复现


def test_h_two_fresh_runs_are_byte_identical(tmp_path, monkeypatch):
    """h 同一份源、两个空目标 ⇒ 结果逐字节相同（时钟钉住之后）。

    2026-12-12 业主裁定给继承来的签加了 `inherit_origin.at`（继承时刻）：它是墙钟
    读数，两次独立继承本来就该不同。所以这一条按 R5 的做法把时钟钉住，其余每一个
    字节仍然逐字节相同 —— 判据没有被放宽成"大概一样"。反真空照旧：少拷一份稿 ⇒
    快照当场不等。
    """
    from agentflow import schema as S

    monkeypatch.setattr(S, "now_iso", lambda: "2026-12-12T00:00:00+08:00")
    source = _mini_source(tmp_path / "src")
    left, right = tmp_path / "left", tmp_path / "right"
    assert INH.inherit_workspace(source, left)["checked"]
    assert INH.inherit_workspace(source, right)["checked"]
    assert _snap(left) == _snap(right)
    # 反真空：少拷一份稿 ⇒ 快照当场不等
    (right / "manuscripts/F/f-proof-000001.md").unlink()
    assert _snap(left) != _snap(right)


# ---------------------------------------------------------------- 试运行不写盘

def test_dry_run_uses_the_same_allocator_without_writing(tmp_path):
    """`--dry-run` 也走同一个分配器（在临时工作区里算），目标逐字节不变。"""
    source = _mini_source(tmp_path / "src")
    target = tmp_path / "ws"
    assert INH.inherit_workspace(source, target)["checked"]
    _extend_mini_source(source)
    before = _snap(target)
    got = INH.inherit_workspace(source, target, dry_run=True)
    assert got["checked"], got["problems"]
    assert got["plan"]["by_table"]["literature"] == {"000012": "000001"}
    assert _snap(target) == before
    assert got["readings"]["closure"]
