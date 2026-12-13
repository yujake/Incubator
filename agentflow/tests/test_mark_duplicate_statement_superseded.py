# -*- coding: utf-8 -*-
"""判据：`repair --mark-duplicate` 把重复引理的一条标 `superseded`（只动两格）。

## 现场（2026-12-12，`temp/myres3-math/REPORT.md` §5）

`stmt:000171`（源 183）与 `stmt:000172`（源 184）是同一引理的两个副本（陈述相似度
0.921、证明 0.471）；`stmt:000205` 只引 `000172`。最小做法是用秘书的白名单写口
（`status` / `quote_reason` 两格）把副本标掉，不碰 schema、不加 `duplicate_of`。

## 这一组（成对：正控 + 反真空）

| # | 造什么 | 期望 |
|---|---|---|
| a | dry-run | 计划只列 mark 那一条；`statements.json` 字节一个都不动；读数里引用面是 0 / 1 |
| b | `--apply` | mark 变 `superseded` 且 `quote_reason` 是那一句；keep 一行一字未动；两表行数不变；快照与账都落 |
| c | 再跑一次 | `changes == 0`（幂等），文件字节不再变 |
| d | 反真空 | keep 不在册 ⇒ `checked=False`；mark 不是 active ⇒ `unrepairable`、一个字节不写 |
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import duplicatemarkrepair as DMR                     # noqa: E402
from agentflow import proofregistry as PR                            # noqa: E402
from agentflow import schema as S                                    # noqa: E402
from agentflow.store import Store                                    # noqa: E402

TS = "2026-12-12T00:00:00+08:00"
REASON = "与 stmt:000172 同一引理（陈述相似度 0.921、证明 0.471），重复登记；000205 只引 000172"


def _row(sid: str, *, status: str = "active", quote_reason: str = "夹具：自产结果") -> dict:
    """一行能过 `validate_table` 的最小命题行。"""
    body = "现行正文：" + sid
    return {
        "stmt_id": sid, "origin": "own_result", "kind": "lemma",
        "label": "mini-" + sid, "statement_text": "mini " + sid,
        "statement_full": "mini 命题 " + sid,
        "proof_text": body, "proof_no": 1,
        "proof_sha256": PR.proof_sha(body), "manuscripts": {},
        "proofs": [{"proof_no": 1, "text": body, "proof_sha256": PR.proof_sha(body),
                    "created_at": TS}],
        "proof_history": [], "quote_verified": None, "quote_reason": quote_reason,
        "evidence_kind": "heuristic", "bits": {}, "status": status,
        "derived_from": [], "aliases": [], "created_at": TS, "created_by": "agent-B",
    }


def _dep(dep_id: str, source_stmt_id: str) -> dict:
    return {"dep_id": dep_id, "used_by": "stmt:000205", "kind": "lemma",
            "label": "夹具依赖", "status": "closed", "path_group": 1,
            "source_stmt_id": source_stmt_id, "created_at": TS,
            "created_by": "agent-B"}


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    root = tmp_path / "ws"
    (root / "data").mkdir(parents=True, exist_ok=True)
    payloads = {
        "statements": {"schema_version": S.SCHEMA_VERSION,
                       "rows": [_row("000171"), _row("000172")]},
        "dependencies": {"schema_version": S.SCHEMA_VERSION,
                         "rows": [_dep("000001", "000172")]},
    }
    for table, payload in payloads.items():
        with open(root / "data" / f"{table}.json", "w", encoding="utf-8",
                  newline="\n") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return Store(root), root


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _row_of(st: Store, sid: str) -> dict:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id")) == sid)


# ---------------------------------------------------------------- a：dry-run
def test_a_dry_run_plans_the_mark_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """a：dry-run 只计划 mark；文件字节不变；引用面读数 0 / 1。"""
    st, root = _ws(tmp_path)
    before = _sha(root / "data" / "statements.json")
    out = DMR.mark_duplicate(root, st, mark="000171", keep="000172", reason=REASON,
                             apply=False)

    assert out["checked"] is True, out
    assert out["applied"] is False and out["status"] == DMR.PLANNED, out
    assert out["patch"]["status"] == "superseded", out
    assert out["used_by_mark"] == [] and out["used_by_keep"] == ["000001"], out
    assert out["rows"] == 2 and out["dependencies"] == 1, out
    assert _sha(root / "data" / "statements.json") == before
    assert not (root / DMR.REPAIR_LEDGER_REL).exists()


# ---------------------------------------------------------------- b：apply
def test_b_apply_supersedes_the_mark_and_leaves_the_keep_alone(
        tmp_path: pathlib.Path) -> None:
    """b：mark 两格改掉；keep 一行一字未动；两表行数不变；快照与账都落。"""
    st, root = _ws(tmp_path)
    keep_before = _row_of(st, "000172")
    stmt_before = _sha(root / "data" / "statements.json")
    out = DMR.mark_duplicate(root, st, mark="000171", keep="000172", reason=REASON,
                             apply=True)

    assert out["checked"] is True and out["applied"] is True, out
    assert out["written"] == ["000171"] and out["unmoved"] == [], out
    assert out["problems"] == [], out
    mark = _row_of(st, "000171")
    assert mark["status"] == "superseded", mark
    assert mark["quote_reason"] == REASON, mark
    assert _row_of(st, "000172") == keep_before
    assert len(st.rows("statements")) == 2, "行数不许变（不删行）"
    assert len(st.rows("dependencies")) == 1, "依赖面一个字都不该动"
    assert _sha(root / "data" / "statements.json") != stmt_before
    assert (root / out["snapshot"]).is_file(), out["snapshot"]
    assert (root / out["ledger"]).is_file(), out["ledger"]


# ---------------------------------------------------------------- c：幂等
def test_c_a_second_apply_is_a_no_op(tmp_path: pathlib.Path) -> None:
    """c：标完再跑一次 ⇒ 0 变化，文件字节不再动。"""
    st, root = _ws(tmp_path)
    first = DMR.mark_duplicate(root, st, mark="000171", keep="000172", reason=REASON,
                               apply=True)
    assert first["written"] == ["000171"], first
    after_first = _sha(root / "data" / "statements.json")

    second = DMR.mark_duplicate(root, st, mark="000171", keep="000172", reason=REASON,
                                apply=True)
    assert second["checked"] is True and second["applied"] is False, second
    assert second["status"] == DMR.SKIPPED, second
    assert _sha(root / "data" / "statements.json") == after_first


# ---------------------------------------------------------------- d：反真空
def test_d_unknown_keep_or_non_active_mark_never_writes(
        tmp_path: pathlib.Path) -> None:
    """d：keep 不在册 ⇒ 没查成；mark 已经是别的终态 ⇒ 判不了；两种都不写盘。"""
    st, root = _ws(tmp_path)
    before = _sha(root / "data" / "statements.json")

    missing = DMR.mark_duplicate(root, st, mark="000171", keep="000999", reason=REASON,
                                 apply=True)
    assert missing["checked"] is False and missing["applied"] is False, missing
    assert "000999" in missing["why"], missing

    # 把 mark 换成一个非 active 的终态（模拟「已经被别的路推成 refuted」）。
    with st.tx("statements", actor="test") as tx:
        row = dict(tx.find("statements", stmt_id="000171") or {})
        row["status"] = "refuted"
        tx.upsert("statements", row)
    after_refuted = _sha(root / "data" / "statements.json")
    blocked = DMR.mark_duplicate(root, st, mark="000171", keep="000172", reason=REASON,
                                 apply=True)
    assert blocked["checked"] is True and blocked["applied"] is False, blocked
    assert blocked["status"] == DMR.UNREPAIRABLE, blocked
    assert _sha(root / "data" / "statements.json") == after_refuted
    assert before != after_refuted  # 反真空：这一趟的前置确实动过盘（不是同一个字节）
