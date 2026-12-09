# -*- coding: utf-8 -*-
"""经验继承判据 ⑥：复核台账按命题号搬 —— 文件名与行里的裸命题号一起改。

2026-12-09 从盘上取的读数（真机继承之后）::

    verifications/000069.jsonl 里装的是「源 069」的行，而目标 069 是另一个命题
    （源 069 的真身是目标 063）；目标 stmt:000069 读到 2 行「有毛病」，
    源 069 的真身 stmt:000063 读到 0 行、unsigned。

根因两条，都在落盘那一段：

1. 台账文件名按旧号落盘（`verifications/<源号>.jsonl`），而目标是按号读文件的
   （`verifications/<目标号>.jsonl`）⇒ 号一漂，读到的是别人的判词；
2. 行里的裸命题号（`statement_id` / `stmt_id` / `citation_checks[].stmt_id`）一个都
   没改 —— `rewrite_text` 只认 `stmt:000069` 这种带前缀的记号，裸号格它认不到。

本文件钉三件事：

| 格 | 判据 |
|---|---|
| a | 正控：目标 `verifications/<新号>.jsonl` 的行数 == 源里该命题的行数（同一读口两侧现算），且行里的裸命题号都换成新号 |
| b | 反真空：未继承命题（被筛掉的猜想）的台账一份都不落盘；目标每一本台账的文件名都是目标 statements 的号 |
| c | 判据本身：把 statements 映射摘掉再重写同一行 ⇒ 行里仍是旧号（a 的正控会红） |

b 的第二句同时是「台账按号搬、但文件名没改」这条回退的常驻判据：只改文件名不改
行号 ⇒ 文件名与行分家，a 红；只改行号不改文件名 ⇒ 文件名不是目标号，b 红。
"""
from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from agentflow import inherit as INH
from agentflow import inherit_land as LAND
from agentflow import schema as S
from agentflow import verifications as VR
from agentflow.store import Store
from inherit_signs import make_signed_row

TABLES = ("statements", "literature", "relations", "experiments",
          "dependencies", "documents", "analysis_reports")


# ---------------------------------------------------------------- 夹具


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / f"{table}.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8", newline="\n")


def _workspace(root: pathlib.Path) -> pathlib.Path:
    if root.exists():
        shutil.rmtree(root)
    Store(root).init()
    (root / "data/events.jsonl").write_text("", encoding="utf-8", newline="\n")
    (root / "ARTIFACTS.jsonl").write_text("", encoding="utf-8", newline="\n")
    return root


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n"
                            for row in rows),
                    encoding="utf-8", newline="\n")


def _ledger_row(stmt_id: str, *, vid: str, manuscript: str,
                cites: tuple[str, ...], with_stmt_key: bool) -> dict:
    """一条在册复核台账行。

    `with_stmt_key=False` 造的是老行：只有 `statement_id`、没有 `stmt_id`
    （`v_rowread._statement_id_of` 读的是 `stmt_id or statement_id`，两种行都见过）。
    """
    row = {
        "at": "2026-01-01T00:00:00+08:00", "verification_id": vid,
        "statement_id": stmt_id, "proof_no": 1, "path_group": 1,
        "manuscript": manuscript, "object_path": manuscript,
        "verdict": "成立", "unresolved_errors": 0, "findings": [],
        "citation_checks": [{"stmt_id": cite, "verdict": "consistent",
                             "quote_verbatim": True, "in_material": True,
                             "note": "夹具：引用核实"} for cite in cites],
        "secretary_judge": {"axis": "clean", "checked": True},
        "why": "夹具：这一行是这一条命题的复核判词。",
    }
    if with_stmt_key:
        row["stmt_id"] = stmt_id
    return row


def _misaligned_source(root: pathlib.Path) -> dict:
    """两条真签命题 + 一条被筛掉的猜想；台账号与目标号刻意错位。

    源号 000500 / 000700 在空目标里必然被发成 000000 / 000001（分配器从 0 起），
    所以"文件名按旧号落盘"在目标里一定读不到主：旧号 000500 不是目标的任何一条命题。
    """
    root = _workspace(root)
    a = make_signed_row(root, stmt_id="000500", ms_id="000500",
                        label="夹具 A", statement_text="夹具 A：结论甲。",
                        body="夹具正文：000500。\n")
    b = make_signed_row(root, stmt_id="000700", ms_id="000700",
                        label="夹具 B", statement_text="夹具 B：承 A。",
                        body="夹具正文：000700。\n")
    # 被业主口径筛掉的猜想：它也有自己的复核台账与签 —— 一份都不许落盘
    conj = make_signed_row(root, stmt_id="000900", ms_id="000900", kind="conjecture",
                           label="夹具 C（猜想）", statement_text="夹具 C：猜。",
                           body="夹具正文：000900。\n")
    for table in TABLES:
        rows = [a, b, conj] if table == "statements" else []
        _dump(root, table, rows)
    # 在册复核台账：文件名用源号（这就是改前落盘的样子），行号也还是源号
    _write_jsonl(root / "verifications/000500.jsonl", [
        _ledger_row("000500", vid="v-000001", manuscript=a["manuscripts"]["1"],
                    cites=("000700",), with_stmt_key=False),
        _ledger_row("000500", vid="v-000002", manuscript=a["manuscripts"]["1"],
                    cites=("000700",), with_stmt_key=False),
    ])
    _write_jsonl(root / "verifications/000700.jsonl", [
        _ledger_row("000700", vid="v-000001", manuscript=b["manuscripts"]["1"],
                    cites=("000500",), with_stmt_key=True),
    ])
    _write_jsonl(root / "verifications/000900.jsonl", [
        _ledger_row("000900", vid="v-000001", manuscript=conj["manuscripts"]["1"],
                    cites=(), with_stmt_key=True),
    ])
    return {"root": root, "a": a, "b": b, "conj": conj,
            "conj_sha": str(conj.get("proof_sha256") or ""),
            "counts": {"000500": 2, "000700": 1, "000900": 1}}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("inherit-ledger-ids")
    src = _misaligned_source(base / "SRC")
    target = base / "T"
    got = INH.inherit_workspace(src["root"], target)
    assert got.get("checked"), got.get("problems")
    return {"src": src, "target": target, "got": got}


def _target_ids(target: pathlib.Path) -> set[str]:
    field = S.TABLES["statements"]["id_field"]
    return {str(row.get(field) or "") for row in Store(target).rows("statements")}


def _statement_id_of(row: dict) -> str:
    """与 `v_rowread._statement_id_of` 同一条口径（正名 `stmt_id`，老行读 `statement_id`）。"""
    return str(row.get("stmt_id") or row.get("statement_id") or "")


# ---------------------------------------------------------------- a 正控


def test_a_ledger_follows_the_new_number_in_name_and_rows(built):
    """a 正控：每一条进了目标的命题，它的台账行数与源一致、行里的号是它的新号。"""
    src, target, got = built["src"], built["target"], built["got"]
    mapping = (got["plan"].get("by_table") or {}).get("statements") or {}
    assert mapping.get("000500") == "000000" and mapping.get("000700") == "000001", mapping
    for old, new in (("000500", "000000"), ("000700", "000001")):
        # 行数：同一个读口在两侧现算（都含已认领的 pending 行，口径不各算一套）
        src_rows, src_bad = VR.list_verifications(src["root"], statement_id=old, limit=None)
        tgt_rows, tgt_bad = VR.list_verifications(target, statement_id=new, limit=None)
        assert src_bad == [] and tgt_bad == [], (src_bad, tgt_bad)
        assert len(tgt_rows) == len(src_rows) > 0, (old, new, len(src_rows), len(tgt_rows))
        # 在册台账（`v-` 那几行）逐行核：行的 `statement_id` 必须是新号
        ledger = [row for row in tgt_rows
                  if str(row.get("verification_id") or "").startswith("v-")]
        assert len(ledger) == src["counts"][old], (new, ledger)
        for row in ledger:
            assert _statement_id_of(row) == new, (new, row.get("statement_id"),
                                                  row.get("stmt_id"))
        # pending 行（`u-` 那几行）也属于这一条命题 ⇒ 行上的号也要跟着改
        pending = [row for row in tgt_rows
                   if str(row.get("verification_id") or "").startswith("u-")]
        assert pending, new
        for row in pending:
            assert _statement_id_of(row) == new, (new, row.get("statement_id"))
    # 台账文件名：新号的那一本真的存在（不是"读得到行、打不开文件"）
    assert (target / "verifications/000000.jsonl").is_file()
    assert (target / "verifications/000001.jsonl").is_file()


def test_a2_citations_inside_the_ledger_are_remapped(built):
    """a2 台账行里的别的命题号（`citation_checks[].stmt_id`）一并按映射改。"""
    target, got = built["target"], built["got"]
    mapping = (got["plan"].get("by_table") or {}).get("statements") or {}

    def _checks(name: str) -> list[str]:
        rows = [json.loads(line) for line in
                (target / f"verifications/{name}.jsonl").read_text(
                    encoding="utf-8").splitlines() if line.strip()]
        return [str(one.get("stmt_id") or "")
                for row in rows for one in (row.get("citation_checks") or [])]

    assert _checks("000000") == [mapping["000700"], mapping["000700"]]
    assert _checks("000001") == [mapping["000500"]]
    # 反真空：源号一个都不该留在这一格里（留了就说明映射没接上）
    flat = _checks("000000") + _checks("000001")
    assert "000500" not in flat and "000700" not in flat, flat


# ---------------------------------------------------------------- b 反真空


def test_b_uninherited_ledgers_never_land(built):
    """b 反真空：被筛掉的猜想的台账不落盘；目标每一本台账都按目标号命名。"""
    src, target = built["src"], built["target"]
    # 源里确实有这一本（否则这条反真空是空的）
    assert (src["root"] / "verifications/000900.jsonl").is_file()
    names = {path.name for path in (target / "verifications").glob("*.jsonl")}
    assert names == {"000000.jsonl", "000001.jsonl"}, names
    assert not (target / "verifications/000900.jsonl").exists()
    # 它的 pending 签凭据也不跟来（筛选之后文件集只从留下的行走）
    assert not (target / "verifications/pending" /
                f"{src['conj_sha']}.jsonl").exists()
    # 每一本台账的文件名都是目标 statements 的号：文件名与"它是谁的账"不许分家
    ids = _target_ids(target)
    for name in names:
        stem = name[:-len(".jsonl")]
        assert stem in ids, (name, sorted(ids))
        rows = [json.loads(line) for line in
                (target / "verifications" / name).read_text(encoding="utf-8").splitlines()
                if line.strip()]
        assert rows, name
        for row in rows:
            assert _statement_id_of(row) == stem, (name, row.get("statement_id"))


def test_b2_the_copy_set_drops_an_uninherited_ledger(tmp_path):
    """b2 第二道（直接判据）：拷贝集里若混进未继承命题的台账，它被摘掉并点名。"""
    files = {"verifications/000900.jsonl": "旧号",
             "verifications/000500.jsonl": "旧号",
             "verifications/pending/" + "a" * 64 + ".jsonl": "按正文 sha"}
    audits: list[dict] = []
    dropped = LAND._drop_uninherited_ledgers(files, {"000500": "000000"}, audits)
    assert dropped == [{"path": "verifications/000900.jsonl", "stmt_id": "000900"}]
    assert sorted(files) == ["verifications/000500.jsonl",
                             "verifications/pending/" + "a" * 64 + ".jsonl"]
    assert audits and audits[0]["field"] == "file" and audits[0]["to"] == ""


def test_b3_a_ledger_moved_by_number_is_also_renamed(built):
    """b3 常驻判据：「台账按号搬」= 文件名也按号改（防回退）。

    回退形态（改前就是这一种）：内容按号搬过去了，文件名还叫源号 —— 于是
    `verifications/<源号>.jsonl` 在目标里是一本读不到主人的台账，而
    `verifications/<目标号>.jsonl` 根本不存在。这条判据同时钉两端：
    新号那一本必须在、源号那一本必须不在；哪一端破了都红。
    """
    target, got = built["target"], built["got"]
    mapping = (got["plan"].get("by_table") or {}).get("statements") or {}
    for old in ("000500", "000700"):
        new = str(mapping[old])
        assert new != old, (old, new)      # 夹具的前提：号真的错了位
        assert (target / f"verifications/{new}.jsonl").is_file(), new
        assert not (target / f"verifications/{old}.jsonl").exists(), old


# ---------------------------------------------------------------- c 判据本身


def test_c_without_the_statement_map_the_rows_keep_the_old_id(built):
    """c 摘掉 statements 映射再重写同一行 ⇒ 行里还是旧号（a 的正控会红）。

    这是"重写 `statement_id` 这一格承重"的直接证据：它不依赖落盘，单独调
    `_rewrite_verification` 就能看出差别。
    """
    src = built["src"]["root"]
    bare = LAND._rewrite_verification(
        src / "verifications/000500.jsonl", {}, {}, {},
        [])
    assert [_statement_id_of(row) for row in bare] == ["000500", "000500"]
    moved = LAND._rewrite_verification(
        src / "verifications/000500.jsonl", {}, {"stmt": {"000500": "000000"}},
        {}, [])
    assert [_statement_id_of(row) for row in moved] == ["000000", "000000"]
    # 摘掉的是"这一格"而不是映射表：只给别的表映射 ⇒ 仍是旧号
    other = LAND._rewrite_verification(
        src / "verifications/000500.jsonl", {}, {"doc": {"000500": "000000"}},
        {}, [])
    assert [_statement_id_of(row) for row in other] == ["000500", "000500"]
