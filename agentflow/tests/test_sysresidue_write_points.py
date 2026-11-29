# -*- coding: utf-8 -*-
"""SYSRESIDUE：系统自动产物剩下四个写点的判据（写点自己判 + 读数）。

## 这一份钉的是什么

`SYSGUARD` 的普查列了 20 项系统自动产物，封了 5 处写点，剩下四处只报不改
（`temp/sysguard/REPORT.md` 的 ③ 表）。本文件的四条就是那四处：

| 判据 | 写点 | 改前（静默） | 改后 |
|---|---|---|---|
| a1 | `agent_b.run_once` 跳过档 | `processed=True` 没有理由也照翻 | 受控拒（`literature_processed_without_evidence`） |
| a2 | `agent_b.run_once` 抽完档 | 没有 `mine_attempts` / `fulltext` 也照翻 | 受控拒（同上） |
| a3 | `bits_shape_problems` 的 `optimized_by_proof` | `False` 整格照落（读侧读成 `not_recorded`） | 受控拒（`optimized_by_proof_bad_table`） |
| a4 | `agent_loop` 的 `spend` 自报 | 自报多少就是多少，没人核 | 核对读数（`spend_usd_unreconciled`），自报值不改 |
| a5 | `dedup_key` 三写点 | 各算一份（一处空串、一处 `title:<norm>|*`） | 一处算 + 受控拒（`literature_dedup_key_missing`） |

每条配：b 正控（正常路径一个字节不变、不灌读数台账）、c 三态（读不到 ⇒
`unchecked`，不折成 ok）、d 反真空（把判据打桩掉 ⇒ 回到改前的静默形态）。

## 为什么断言落在"读数"上

写点拒了/补了之后，下一次读的人（人、`stats errors`、验收）要看得见它。所以每条都
断言 `out/sysguard/write-readings.jsonl` 那一行的 `state` / `code`，而不只看返回值 ——
一条"拒了但没留痕"的写点，与"没拒"在下一次盘点时长得一模一样。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import evidencebits as EB
from agentflow import locallib as LL
from agentflow import modelcost as MC
from agentflow import schema as S
from agentflow import sessions as SS
from agentflow import sysguard as SG
from agentflow import sysresidue as SR
from agentflow.agent_b import AgentB
from agentflow.agent_loop import AgentLoop, LoopRun
from agentflow.extract import extract_text
from agentflow.store import Store
from agentflow.tokenmeter import TokenMeter
from agentflow.tools import search_tools as ST
from agentflow.tools.base import ToolRegistry

from conftest import TS, add_literature, land_entry, seed_statement_row

class _NoopExtractor:
    """确定性替身：一篇文献抽不出任何概念/关系（只为让 run_once 走完）。"""

    def extract(self, doc, lit_id, meta):
        return [], []


def _agent_b(store: Store) -> AgentB:
    return AgentB(store, extractor=_NoopExtractor(), extract_text=extract_text,
                  config={"lease_seconds": 900, "max_attempts": 3,
                          "dup_strong": 0.92, "dup_review": 0.72})


def _readings(root) -> list[tuple[str, str]]:
    return [(str(r.get("state")), str(r.get("code"))) for r in SG.read_readings(root)[0]]


# ======================================================== ① literature.processed

def test_b1_a_skipped_row_carries_its_reason_and_writes_no_noise(store: Store) -> None:
    """b（正控）：跳过档照旧翻真、理由逐字是那一句，台账一行都不多。"""
    add_literature(store, "0000", title="只有题录", path=None)
    res = _agent_b(store).run_once()
    row = store.rows("literature")[0]
    assert row["processed"] is True and res.processed == 1, (row, res.details)
    assert row["last_mine_error"] == "availability=metadata_only; no_local_file", row
    assert _readings(store.root) == [], "正常路径不该往读数台账里写东西"


def test_a1_a_skipped_row_without_a_reason_is_refused(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """a（改前静默）：理由补不出来 ⇒ 这一篇不许翻 `processed`，留一条受控拒绝读数。"""
    add_literature(store, "0000", title="只有题录", path=None)
    monkeypatch.setattr(SR, "processed_reason", lambda branch, detail="": "")
    res = _agent_b(store).run_once()
    row = store.rows("literature")[0]
    assert row["processed"] is False, "没有理由的行不许翻真"
    assert row["claimed_by"] is None and row["lease_until"] is None, "要让下一轮能重领它"
    assert res.processed == 0 and res.unreadable == 0, res.details
    assert any(d.get("refused") == SR.CODE_PROCESSED_WITHOUT_EVIDENCE
               for d in res.details), res.details
    assert ("refused", SR.CODE_PROCESSED_WITHOUT_EVIDENCE) in _readings(store.root)


def test_a2_a_mined_row_without_the_machine_reading_is_refused(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """a（改前静默）：抽完档缺 `download.fulltext` 档位 ⇒ 整笔不认它处理完。"""
    landing = land_entry(store, "A group is a set with an operation.")
    add_literature(store, "0000", title="A", path=landing)
    monkeypatch.setattr("agentflow.litread.fulltext_tier", lambda **kwargs: None)
    res = _agent_b(store).run_once()
    row = store.rows("literature")[0]
    assert row["processed"] is False, row
    assert "fulltext" not in (row.get("download") or {}), row.get("download")
    assert res.processed == 0, res.details
    assert ("refused", SR.CODE_PROCESSED_WITHOUT_EVIDENCE) in _readings(store.root)


def test_d1_stubbing_the_evidence_check_brings_back_the_silent_row(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：判据被打桩掉 ⇒ 没有理由也照样翻真（= 改前的形态）。"""
    add_literature(store, "0000", title="只有题录", path=None)
    monkeypatch.setattr(SR, "processed_reason", lambda branch, detail="": "")
    monkeypatch.setattr(SR, "processed_evidence_problems", lambda row, mined: [])
    _agent_b(store).run_once()
    row = store.rows("literature")[0]
    assert row["processed"] is True, "打桩之后应当是静默翻真"
    assert (row.get("last_mine_error") or "") == "", "理由那一格仍然是空的（改前形态）"


def test_c1_the_processed_reading_is_empty_when_the_ledger_is_absent(tmp_path) -> None:
    """c：台账不存在 = 这一趟没有写点判据落过痕（`empty`，checked=True）。"""
    rows, bad, state = SG.read_readings(tmp_path)
    assert (rows, bad, state) == ([], [], "empty")
    assert SG.readings_summary(tmp_path)["checked"] is True


# ============================================ ② bits.evidence.optimized_by_proof

def test_b2_a_well_formed_optimized_table_still_lands(store: Store) -> None:
    """b（正控）：`{"1": false}` 照旧写得进去，读侧读得回同一张表。"""
    seed_statement_row(store, statement_full="命题甲", proof_text="证明甲",
                       bits={"evidence": {"optimized_by_proof": {"1": False}}})
    row = store.rows("statements")[0]
    assert EB.optimized_by_proof(row) == {1: False}, row.get("bits")


@pytest.mark.parametrize("bad", [False, "yes", ["1"], 0])
def test_a3_a_non_table_optimized_cell_is_refused(store: Store, bad) -> None:
    """a（改前静默）：整格不是对象 ⇒ 写库当场拒，码在拒信里。"""
    with pytest.raises(ValueError) as exc:
        seed_statement_row(store, statement_full="命题甲", proof_text="证明甲",
                           bits={"evidence": {"optimized_by_proof": bad}})
    assert SR.CODE_OPTIMIZED_BAD_TABLE in str(exc.value), str(exc.value)
    assert store.rows("statements") == [], "被拒的那一行一个字节都不许落"


def test_a3b_a_non_boolean_value_or_a_non_proof_key_is_refused(store: Store) -> None:
    """a（改前静默）：`"false"` / `"abc"` 这类形状照落会让读侧把没洗读成洗过。"""
    for table in ({"1": "false"}, {"abc": True}, {"0": True}):
        with pytest.raises(ValueError) as exc:
            seed_statement_row(store, statement_full="命题甲", proof_text="证明甲",
                               bits={"evidence": {"optimized_by_proof": table}})
        assert SR.CODE_OPTIMIZED_BAD_TABLE in str(exc.value), (table, str(exc.value))
    assert store.rows("statements") == []


def test_c2_a_missing_cell_is_a_legal_initial_state(store: Store) -> None:
    """c（三态）：缺格 / `{}` 是 `not_recorded` 的合法初态，不判成坏格。"""
    assert SR.optimized_cells_problems({}) == []
    assert SR.optimized_cells_problems({"evidence": {}}) == []
    assert SR.optimized_cells_problems({"evidence": {"optimized_by_proof": {}}}) == []
    seed_statement_row(store, statement_full="命题甲", proof_text="证明甲", bits={"evidence": {}})
    assert store.rows("statements")[0]["bits"] == {"evidence": {}}


def test_d2_stubbing_the_optimized_check_brings_back_the_bad_cell(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：判据被打桩掉 ⇒ `optimized_by_proof=False` 照落（= 改前）。"""
    monkeypatch.setattr(SR, "optimized_cells_problems", lambda bits: [])
    seed_statement_row(store, statement_full="命题甲", proof_text="证明甲",
                       bits={"evidence": {"optimized_by_proof": False}})
    row = store.rows("statements")[0]
    assert row["bits"]["evidence"]["optimized_by_proof"] is False
    assert EB.optimized_by_proof(row) == {}, "读侧把坏格静默读成『没记过』（改前形态）"


# ================================================== ③ runs 的 spend 自报（读数）

class _LoopShim:
    """只借 `AgentLoop._note_spend_reconcile` 这一个方法（不跑整趟循环）。"""

    _note_spend_reconcile = AgentLoop._note_spend_reconcile

    def __init__(self, *, store, root, sid, tid: str) -> None:
        self.store = store
        self.session_root = root
        self.sid = sid
        self.my_task_id = tid


def _session(root: pathlib.Path, *, sid: str, tid: str, usds: list[float]) -> None:
    """铺一趟会话：一条 `agent_run_start` + 若干条带同号的 `llm_call`。"""
    assert SS.append(root, {"kind": "agent_run_start", "role": "G", "task": "t",
                            "task_id": tid, "ts": TS}, sid=sid)[1] == ""
    for i, usd in enumerate(usds):
        assert SS.append(root, {"kind": "llm_call", "role": "G", "task_id": tid,
                                "usd": usd, "model": "m", "step": i, "ts": TS},
                         sid=sid)[1] == ""


def _ledger(store: Store, *, tid: str, calls: int) -> float:
    """记 N 笔真账，返回账本口径的合计（价格由 `modelcost` 现算，夹具不猜）。"""
    from agentflow.modelgw import ModelReply

    meter = TokenMeter(store)
    for i in range(calls):
        MC.charge_reply(meter, ModelReply(ok=True, text="ok", tokens_in=1, tokens_out=1,
                                          model="m", scope="reason"),
                        task_id=tid, call_index=i, scope="reason", now=TS)
    return round(sum(float(r.get("usd") or 0.0) for r in store.rows("usage_ledger")
                     if str(r.get("task_id") or "") == tid), 6)


def _run(*, calls: int, usd: float) -> LoopRun:
    run = LoopRun(role="G", task="t")
    run.spend = {"calls": calls, "usd": usd, "unknown_usd_calls": 0}
    return run


def test_a4_a_self_report_that_does_not_match_the_ledger_is_a_reading(
        store: Store) -> None:
    """a（改前静默）：自报与两本实际账都不合 ⇒ 一条读数说差多少，自报值一个字不改。"""
    tid = "t-000001"
    charged = _ledger(store, tid=tid, calls=1)
    events = round(charged + 0.05, 6)
    _session(store.root, sid="s1", tid=tid, usds=[events])
    run = _run(calls=2, usd=round(charged + 0.02, 6))
    before = dict(run.spend)
    _LoopShim(store=store, root=store.root, sid="s1",
              tid=tid)._note_spend_reconcile(run)
    assert run.spend == before, "自报值是模型/框架的账，写点不许改"
    assert len(run.notes) == 0, run.notes
    rows = SG.read_readings(store.root)[0]
    assert [(r["state"], r["code"]) for r in rows] == [
        ("derived", SR.CODE_SPEND_UNRECONCILED)], rows
    detail = rows[0]["detail"]
    for one in (before["usd"], charged, events):
        assert f"{one:.6f}" in detail, (one, detail)


def test_b4_a_matching_self_report_writes_no_reading(store: Store) -> None:
    """b（正控）：自报 = 账本 = 会话事件 ⇒ 一条读数都不写。"""
    tid = "t-000001"
    charged = _ledger(store, tid=tid, calls=1)
    _session(store.root, sid="s1", tid=tid, usds=[charged])
    run = _run(calls=1, usd=charged)
    _LoopShim(store=store, root=store.root, sid="s1",
              tid=tid)._note_spend_reconcile(run)
    assert SG.read_readings(store.root)[0] == []


def test_c3_an_unreadable_session_is_unchecked_not_reconciled(store: Store) -> None:
    """c（三态）：会话文件里对不上这一趟 ⇒ `unchecked`（不是"对上了"）。"""
    tid = "t-000001"
    charged = _ledger(store, tid=tid, calls=1)
    run = _run(calls=1, usd=charged)
    _LoopShim(store=store, root=store.root, sid="没有这份会话",
              tid=tid)._note_spend_reconcile(run)
    rows = SG.read_readings(store.root)[0]
    assert [(r["state"], r["code"]) for r in rows] == [
        ("unchecked", SR.CODE_SPEND_UNCHECKED)], rows


def test_c3b_no_task_id_is_unchecked_too(store: Store) -> None:
    """c（三态）：这一趟没有台账号 ⇒ 会话事件无法按号归属 ⇒ 没查成。"""
    _ledger(store, tid="t-000001", calls=1)
    run = _run(calls=1, usd=0.5)
    _LoopShim(store=store, root=store.root, sid="s1", tid="")._note_spend_reconcile(run)
    rows = SG.read_readings(store.root)[0]
    assert [(r["state"], r["code"]) for r in rows] == [
        ("unchecked", SR.CODE_SPEND_UNCHECKED)], rows


def test_d3_stubbing_the_reconcile_brings_back_the_silent_self_report(
        store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    """d（反真空）：核对被打桩成"对上了" ⇒ 差额明明在，台账一行都没有（= 改前）。"""
    tid = "t-000001"
    charged = _ledger(store, tid=tid, calls=1)
    _session(store.root, sid="s1", tid=tid, usds=[round(charged + 0.05, 6)])
    monkeypatch.setattr(SR, "spend_reconcile",
                        lambda *a, **k: {"state": "ok", "code": "", "detail": ""})
    run = _run(calls=2, usd=round(charged + 0.02, 6))
    _LoopShim(store=store, root=store.root, sid="s1",
              tid=tid)._note_spend_reconcile(run)
    assert run.spend == {"calls": 2, "usd": round(charged + 0.02, 6),
                         "unknown_usd_calls": 0}
    assert SG.read_readings(store.root)[0] == [], "打桩之后差额静默（= 改前）"


def test_the_three_reported_numbers_do_not_replace_each_other() -> None:
    """读数形状：自报 / 账本 / 会话事件三个数并排，谁也不顶替谁。"""
    one = SR.spend_reconcile({"calls": 2, "usd": 0.5}, ledger_usd=0.4, ledger_calls=1,
                             events_usd=0.6, events_calls=2)
    assert (one["self_usd"], one["ledger_usd"], one["events_usd"]) == (0.5, 0.4, 0.6)
    assert (one["delta_ledger"], one["delta_events"]) == (0.1, -0.1)
    assert one["state"] == "derived" and one["code"] == SR.CODE_SPEND_UNRECONCILED


# ============================================================= ④ literature.dedup_key

def _corpus(tmp_path: pathlib.Path, name: str, text: str = "some text\n") -> pathlib.Path:
    box = tmp_path / "box"
    box.mkdir(exist_ok=True)
    (box / name).write_text(text, encoding="utf-8")
    return box


def test_b5_the_local_ingest_writes_the_same_cells_as_the_helper(store: Store,
                                                                 tmp_path) -> None:
    """b（正控）：本地藏书那一行的 `_keys` / `dedup_key` 与 helper 逐字相同。"""
    box = _corpus(tmp_path, "A Book.txt")
    report = LL.ingest_directory(store, box, pattern="*.txt")
    assert report.counts()["ingested"] == 1, report.counts()
    row = store.rows("literature")[0]
    keys, key = SR.literature_dedup_cells(row["title"], None, None)
    assert row["dedup_key"] == key and keys, row
    assert sorted(row["_keys"]) == sorted(keys), row
    assert _readings(store.root) == []


def test_a5_a_book_without_any_dedup_key_is_refused(store: Store, tmp_path) -> None:
    """a（改前静默）：题名只有标点 ⇒ 键集空 ⇒ 不登记，留一条受控拒读数。"""
    box = _corpus(tmp_path, "!!!.txt")
    report = LL.ingest_directory(store, box, pattern="*.txt")
    assert report.counts()["no_dedup_key"] == 1, report.counts()
    assert report.books[0].status == "no_dedup_key", report.books[0]
    assert store.rows("literature") == [], "没有主键的书不许落库"
    assert ("refused", SR.CODE_DEDUP_KEY_MISSING) in _readings(store.root)


def test_d5_stubbing_the_key_check_brings_back_the_empty_key(store: Store,
                                                             tmp_path,
                                                             monkeypatch) -> None:
    """d（反真空）：判据被打桩掉 ⇒ 空 `dedup_key` 照落（= 改前 locallib 的形态）。"""
    monkeypatch.setattr(SR, "dedup_cells_problems", lambda row, keys=None: [])
    box = _corpus(tmp_path, "!!!.txt")
    LL.ingest_directory(store, box, pattern="*.txt")
    row = store.rows("literature")[0]
    assert row["dedup_key"] == "" and row["_keys"] == [], row
    assert row["title"] == "!!!", row


def test_a5b_search_register_refuses_a_row_without_a_key(store: Store) -> None:
    """a（改前静默）：`search.register` 同一道判据（同一处算的那个 helper）。"""
    reg = ToolRegistry(name="fx-sysresidue")
    ST.register(reg, store=store)
    got = reg.call("search.register", {"title": "!!!", "type_code": "J",
                                       "summary": "题录"}, role="A")
    assert got.ok is False, got
    assert got.meta.get("kind") == SR.CODE_DEDUP_KEY_MISSING, got.meta
    assert store.rows("literature") == []
    assert ("refused", SR.CODE_DEDUP_KEY_MISSING) in _readings(store.root)


def test_the_three_dedup_writers_share_one_algorithm() -> None:
    """同源判据：三个写点都调 `literature_dedup_cells`，没有一处再自己拼键。"""
    repo = pathlib.Path(__file__).resolve().parents[1]
    writers = {
        "src/agentflow/agent_a/run_once.py": "literature_dedup_cells",
        "src/agentflow/locallib.py": "literature_dedup_cells",
        "src/agentflow/tools/search_tools.py": "literature_dedup_cells",
    }
    for rel, needle in writers.items():
        text = (repo / rel).read_text(encoding="utf-8")
        assert needle in text, f"{rel} 没有走同一处算"
        assert 'f"title:{T.normalize' not in text, f"{rel} 里还有自己拼的假键"
        assert 'dedup_key=keys[0] if keys else' not in text, (
            f"{rel} 里还有第二份主键口径")
    # 主键 = 键集第一个（`dedup.literature_keys` 的降序契约），键集空 ⇒ 空串。
    keys, key = SR.literature_dedup_cells("Some Title", 2020, "10.1000/x")
    assert keys[0] == "doi:10.1000/x" and key == keys[0]
    assert SR.literature_dedup_cells("!!!", None, None) == ([], "")


def test_the_refusals_are_visible_in_errorstats(store: Store) -> None:
    """读数看得见：拒收/补值进 `write_point_guarded`（过程读数，不进错误合计）。"""
    from agentflow.errorstats import _read_aux, error_action_stats_from

    SR.note_reading(store.root, SG.refused(SR.PROCESSED_POINT,
                                           code=SR.CODE_PROCESSED_WITHOUT_EVIDENCE,
                                           where="000000"))
    SR.note_reading(store.root, SG.refused(SR.DEDUP_POINT,
                                           code=SR.CODE_DEDUP_KEY_MISSING, where="x"))
    SR.note_dedup_refusal(store.root, where="y", problems=["键集是空的"])
    stats = error_action_stats_from([], {"checked": True}, [], {"checked": True},
                                    aux=_read_aux(store.root))
    assert stats.process.get("（系统）", {}).get("write_point_guarded") == 3, stats.process
    assert stats.class_state["write_point_guarded"]["state"] == "checked"
    assert "write_point_guarded" not in stats.categories()
