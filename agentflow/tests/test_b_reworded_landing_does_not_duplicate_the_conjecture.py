# -*- coding: utf-8 -*-
"""B 收录一条措辞不同的命题时，不许在猜想台账上再落一行（2026-12-11）。

## 现场（`temp/dup-conj/REPORT.md` 与 `temp/vh-settle/REPORT.md` §4 末段）

`register_statement._note_conjecture_landing` 认既有猜想行用的是"正文归一后全等"。
B 收一条普通数值命题时，在册正文可以一个字都不改：`_update_numeric_evidence` 只把
新那笔实验的证据并进在册那一行（其 docstring 逐字写着「在册正文一个字都不改：措辞
差异只进读数」）。于是盘上会出现这种形态：猜想 c 的正文与收录行 S 的正文措辞不同，
但 S 的数值证据指着 c 名下的实验。同文那一档量不上 ⇒ 旧行为在
`conjecture_ledger` 里 `CL.register` 新建一行 `needs_evidence`（`origin=statements:<S>`）
⇒ 同一条猜想在盘上出现两行，而原来那一行的 `registered_stmt_id` 仍是空串。

真机 `projects/my-research-1` 的读数（只读复算，见报告）：`statements 000113` 对
`conjectures 000084`、`000103` 对 `000076`、`000117` 对 `000089`、`000119` 对
`000093 / 000094` 都是这种"措辞不同、实验号对得上"的形态；对应的原始猜想
（`000062 / 000063 / 000090 / 000096`）的 `registered_stmt_id` 全空。另一处同源的
损坏是 `conjectures 000090`：一次"正文对不上 statements"的记账把它从
`supported_not_proved` 改写成 `needs_evidence`、`origin` 从 `experiment:000097`
改写成 `statements`（`data/events.jsonl` seq=33481）。

## 判据（成对）

| # | 造什么 | 期望 |
|---|---|---|
| a（正控） | 猜想正文 T_CONJ、收录行正文 T_STMT、这一次递进来的正文 T_REG，三者互不相同；收录行的数值证据指着猜想名下的实验 | 写回 `registered_stmt_id`；猜想台账仍是一行；状态 / 来路原样 |
| a2（反真空） | 把去重键那一档摘掉（`_statement_carrying_experiment` 恒返回空） | 同一构造又新建一行（旧行为），原行仍空 |
| b（同源损坏） | 递进来的正文就是猜想自己的措辞，而收录行是另一版措辞 | 写回而不把 `supported_not_proved` 降成 `needs_evidence` |
| c（负控） | 正文不同，且收录行的证据指着另一条实验 | 仍新建（或仍不认）；不许把"有实验"放宽成"同一条" |

边界：全部 `tmp_path` 工作区，零真实模型调用，不读写 `projects/`。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import conjectureledger as CL  # noqa: E402
from agentflow import obligations as OBL  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.store import Store  # noqa: E402

#: 三个互不相同的措辞（归一之后也不同）：它们分别是猜想、收录行、这一次递进来的正文。
T_CONJ = "设 n<=10，则扫描全部 100 个点都满足 P(n)。"
T_STMT = "对 n<=10 的每个整数 n，[1,100] 的每个点都满足 P(n)。"
T_REG = "n 取 1..10 时，把 1..100 这些点逐个扫一遍，P 在这些点上都成立。"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _seed_experiment(st: Store, eid: str, claim: str) -> None:
    """落一条数值实验行（`conjectureledger.register` 会核引用的实验真的存在）。"""
    with st.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", {
            "experiment_id": eid, "claim": claim, "claim_key": f"probe:dup:{eid}",
            "method": "numeric", "code_path": f"code/probe-{eid}.py",
            "code_hash": "0" * 16, "exit_code": 0, "result": "supports",
            "negation_kind": "not_proved", "metrics": {},
            "observations": {"points": 100},
            "created_at": S.now_iso(), "created_by": "agent-E"})


def _seed_conjecture(st: Store, text: str, eid: str) -> str:
    """E 落的那条猜想（来源实验 `eid`）：状态是 `supported_not_proved`，正文与收录行不同。"""
    got = CL.register(
        store=st, statement=text, origin=f"experiment:{eid}",
        status="supported_not_proved", experiment_ids=[eid], actor="agent-E")
    return str(got["conjecture_id"])


def _seed_statement(st: Store, sid: str, text: str, eid: str) -> None:
    """在册的那一条命题：正文是另一版措辞，数值证据指着实验 `eid`。"""
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", {
            "stmt_id": sid, "statement_full": text, "statement_text": text,
            "kind": "conjecture", "status": "active", "origin": "own_result",
            "evidence_kind": "cross_check",
            "numeric_evidence": {
                "experiment_id": eid, "experiments": [eid],
                "script": f"code/probe-{eid}.py", "result": "supports"},
            "line_range": {"start": None, "end": None, "label": f"exp:{eid}"},
            "quote_reason": "判据夹具：只为钉去重键",
        }, note="probe:dup-conj")


def _rows(st: Store) -> list[dict]:
    return [dict(r) for r in st.rows("conjectures")]


def _b(st: Store) -> AgentB:
    return AgentB(st, extractor=None, extract_text=None)


# ============================================================ a 正控
def test_a_a_reworded_registration_writes_back_instead_of_adding_a_row(
        tmp_path: pathlib.Path) -> None:
    """a：三个措辞互不相同、实验号对得上 ⇒ 写回原行，不新建（这正是旧行为落两行的那一格）。"""
    st = _ws(tmp_path)
    _seed_experiment(st, "000001", T_CONJ)
    cid = _seed_conjecture(st, T_CONJ, "000001")
    _seed_statement(st, "000001", T_STMT, "000001")

    got = _b(st)._note_conjecture_landing(
        {"ok": True, "statement_id": "000001"}, statement_full=T_REG)
    rows = _rows(st)
    assert len(rows) == 1, [r.get("statement") for r in rows]
    row = rows[0]
    assert row["conjecture_id"] == cid, row
    assert row["registered_stmt_id"] == "000001", row
    # 更新语义：正文 / 状态 / 来路都不许被这一笔改掉
    assert row["statement"] == T_CONJ, row
    assert row["status"] == "supported_not_proved", row
    assert row["origin"] == "experiment:000001", row
    assert CL.norm_statement(row["statement"]) != CL.norm_statement(T_REG), row
    ledger = dict(got.get("conjecture_ledger") or {})
    assert ledger.get("ok") is True, ledger
    assert ledger.get("landed_by") == "experiment", ledger
    assert ledger.get("conjecture_ids") == [cid], ledger
    assert ledger.get("experiment_ids") == ["000001"], ledger


def test_a2_without_the_dedup_key_the_same_shape_adds_a_row_again(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """a2（反真空）：把去重键那一档摘掉 ⇒ 同一构造又新建一行（a 的绿来自这一格）。"""
    monkeypatch.setattr(OBL, "_statement_carrying_experiment",
                        lambda rows, **kw: {}, raising=True)
    st = _ws(tmp_path)
    _seed_experiment(st, "000001", T_CONJ)
    cid = _seed_conjecture(st, T_CONJ, "000001")
    _seed_statement(st, "000001", T_STMT, "000001")

    _b(st)._note_conjecture_landing(
        {"ok": True, "statement_id": "000001"}, statement_full=T_REG)
    rows = _rows(st)
    assert len(rows) == 2, [r.get("statement") for r in rows]
    original = next(r for r in rows if r["conjecture_id"] == cid)
    assert original["registered_stmt_id"] == "", original
    added = [r for r in rows if r["conjecture_id"] != cid]
    assert added and added[0]["origin"] == "statements:000001", added
    assert added[0]["status"] == "needs_evidence", added


# ============================================================ b 同源损坏
def test_b_the_same_origin_row_is_not_downgraded_to_needs_evidence(
        tmp_path: pathlib.Path) -> None:
    """b：递进来的正文是猜想自己的措辞、收录行是另一版 ⇒ 写回而不降级状态。

    这是 `projects/my-research-1` 的 `conjectures 000090` 那一笔的形态：
    旧行为先走"同文量不上"的 `needs_evidence` 新建 / 合并，把
    `supported_not_proved` + `origin=experiment:...` 覆盖成 `needs_evidence` +
    `origin=statements`，而 `registered_stmt_id` 仍是空串。
    """
    st = _ws(tmp_path)
    _seed_experiment(st, "000001", T_CONJ)
    cid = _seed_conjecture(st, T_CONJ, "000001")
    _seed_statement(st, "000001", T_STMT, "000001")

    got = _b(st)._note_conjecture_landing(
        {"ok": True, "statement_id": "000001"}, statement_full=T_CONJ)
    rows = _rows(st)
    assert len(rows) == 1, [r.get("statement") for r in rows]
    row = rows[0]
    assert row["conjecture_id"] == cid, row
    assert row["registered_stmt_id"] == "000001", row
    assert row["status"] == "supported_not_proved", row
    assert row["origin"] == "experiment:000001", row
    assert "[landed] stmt:000001" in str(row.get("notes") or ""), row
    ledger = dict(got.get("conjecture_ledger") or {})
    assert ledger.get("landed_by") == "statement", ledger


# ============================================================ c 负控
def test_c_another_experiments_evidence_does_not_land_the_conjecture(
        tmp_path: pathlib.Path) -> None:
    """c（负控）：正文不同、证据指着另一条实验 ⇒ 照旧新建；原猜想仍不认。"""
    st = _ws(tmp_path)
    _seed_experiment(st, "000001", T_CONJ)
    _seed_experiment(st, "000002", "另一条实验的完全不同的命题正文。")
    cid = _seed_conjecture(st, T_CONJ, "000001")
    _seed_statement(st, "000001", T_STMT, "000002")     # 证据指着别的实验

    _b(st)._note_conjecture_landing(
        {"ok": True, "statement_id": "000001"}, statement_full=T_REG)
    rows = _rows(st)
    assert len(rows) == 2, [r.get("statement") for r in rows]
    original = next(r for r in rows if r["conjecture_id"] == cid)
    assert original["registered_stmt_id"] == "", original
    assert original["status"] == "supported_not_proved", original
    added = [r for r in rows if r["conjecture_id"] != cid]
    assert added and added[0]["status"] == "needs_evidence", added
