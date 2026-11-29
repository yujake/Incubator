# -*- coding: utf-8 -*-
"""COLLAB-E2D：E 的数值支持猜想落成 ⇒ 一条 `d-handoff@<猜想号>` 义务（D 必须递给 B）。

## 现场（真机 lp-ball-21，2026-11-24）

E 落了 19 条 conjecture（refuted 6 / supported_not_proved 6 / testing 7），D 的两次任务
只做了 fs.list / table.list / research.list_gaps / propose_question / assess /
submit_gaps —— 一次都没有把 conjecture 递给 B。结果 `statements` 60 条全是 concept
（文献来源）、theorem 0 条 ⇒ B 无命题可证（20 次调用即停）⇒ `documents` 0。

设计链路的原话在 `specs/d.py:214-236`：「然后把这条猜想写清交给产出侧 —— 立案与落行
不归你」「向 B 登记只递指针」「提交强猜想时引用 E 的普通数值手稿」。
缺的不是"教"，是义务：猜想落成之后没有任何东西把"这一条还没递"摆到 D 面前。

## 这一笔补什么

与 `v-resubmit@`（必须重送）/ `b-register@`（必须收录）同形的一条板项义务：
`d-handoff@<猜想号>`，`role=D`、`expects="work"`，收口只认盘上的事实（B 收录成功 /
猜想被 refuted 或 withdrawn / 命题被明确放弃），不认 ack；不新造第二套板项。

## 判据（先红后绿）

| # | 造什么 | 期望 |
|---|---|---|
| a | E 的真入口跑一条 `supports` 实验（D 派、D 在飞） | 那一刻板上出现 `d-handoff@<号>`：`role=D`、`expects=work`、未终态、挂在那个 D 的实例地址上；`detail` 点名猜想号 / 实验号 / E 的数值手稿 |
| b | B 按指针收录那一份 `e-num-*`（`statements` 出现同文命题） | 义务自动收口 `completed`（B 收录那一刻就消账，不等收工对账） |
| b2 | 只 ack（D 说"知道了"） | 不消账（`expects=work`，`bad_close`）——"知道了"≠"递交了" |
| c | 同一条猜想被下一次实验 `refutes` | 该项作废 `expired`（不是 completed；不反锁销号） |
| d | 同一条猜想重复落行（再跑一条 supports） | 只有一条义务（幂等键只带猜想号） |
| e | 反真空：把开项那一步摘掉 | a 必红（板上 0 条，而"这一条还没递"的事实仍在） |
| f | 负控：纯文献来源的 concept 落行 | 不开 `d-handoff`（不许把所有行都变成义务） |

边界：全部 `tmp_path` 工作区、零真实模型调用、不读写 `projects/`。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from conftest import add_literature, e_form_gate_ok, seed_proposition_form_ok  # noqa: E402
from agentflow import obligations as OBL  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.conductor import Conductor, calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools.conductor_tools import conductor_for  # noqa: E402

TS = "2026-11-24T14:00:00+08:00"
CLAIM = "设 n<=10，则扫描全部 100 个点都满足 P(n)。"
SCRIPT = "code/scan.py"
SUPPORTS = """
import json
print("REPRO_RESULT: " + json.dumps({
    "result": "supports", "evidence_kind": "cross_check",
    "observations": {"points": 100, "grid": 10},
    "counterexample": None, "negation_kind": "not_proved",
}))
"""
REFUTES = """
import json
print("REPRO_RESULT: " + json.dumps({
    "result": "refutes", "evidence_kind": "cross_check",
    "observations": {"points": 100, "grid": 10},
    "counterexample": {"n": 7, "why": "n=7 时 P(7) 为假"},
    "negation_kind": "disproved",
}))
"""


# ------------------------------------------------------------------ 夹具

def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    return st


def _agent_row(st: Store, *, role: str, instance: str, status: str = "running",
               parent: str = "t-root") -> str:
    """落一条代理行（`kind` 空）：递交义务的"产出来源的父"与收件地址都读它。"""
    return Conductor._write_new_row(conductor_for(st), {
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2,
        "input_key": f"@t:{role}:{instance}:{status}",
        "status": status, "outcome": "ok" if status == "done" else None,
        "refusal_reason": None, "instance": instance, "detail": "夹具",
        "error": None, "started_at": TS,
        "ended_at": TS if status == "done" else None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:agent")


def _e(store: Store) -> AgentE:
    # 形态闸本身由 `test_e_side_proposition_form_gate.py` 覆盖；这里钉"合格"。
    return e_form_gate_ok(AgentE(store, config={}, workspace_root=store.root))


def _run(store: Store, *, d_task: str, e_task: str, body: str = SUPPORTS,
         claim: str = CLAIM) -> dict:
    """走 E 的真入口（`run_experiment`）：这一趟的父是那个 D 台账号。"""
    path = pathlib.Path(store.root) / SCRIPT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    with calling_as(e_task, "E", parent_task_id=d_task, parent_role="D", instance="E1"):
        return _e(store).run_experiment(claim, "scan=100", SCRIPT, method="numeric")


def _handoff_items(store: Store) -> list[dict]:
    return [dict(r) for r in store.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.HANDOFF_PREFIX)]


def _board_row(store: Store, task_id: str) -> dict:
    return next(dict(r) for r in store.rows("tasks")
                if str(r.get("task_id") or "") == str(task_id))


def _conjecture(store: Store, cid: str) -> dict:
    return next(dict(r) for r in store.rows("conjectures")
                if str(r.get("conjecture_id") or "") == str(cid))


def _register_numeric(store: Store, manuscript: str, claim: str = CLAIM) -> dict:
    """B 按指针收录 E 的 `e-num-*`（绿色通道；D 只递路径 + kind）。"""
    seed_proposition_form_ok(store.root, claim, kind="conjecture", role="B")
    return AgentB(store, extractor=None, extract_text=None).register_statement(
        origin="own_result", kind="conjecture", label="scan", statement_full="",
        proof_text="", evidence_kind="cross_check",
        proof_manuscript=manuscript,
        quote_verified=False, quote_reason="own_result：E 的实验读数，没有第二份文本")


# ====================================================================== a 义务出现
def test_a_a_supported_conjecture_opens_the_handoff_duty(tmp_path):
    """a：E 落一条 `supported_not_proved` ⇒ 那一刻板上就有 `d-handoff@<号>`，owner=D。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)

    out = _run(st, d_task=d_task, e_task=e_task)
    cid = str(out["conjecture_ledger"]["conjecture_id"])
    assert str(out["conjecture_ledger"]["status"]) == "supported_not_proved", out
    assert str(_conjecture(st, cid)["status"]) == "supported_not_proved", cid

    # 开项那一刻的读数（不是收工时才发现）
    hand = dict(out.get("d_handoff") or {})
    assert str(hand.get("state")) == "opened", hand
    assert str(hand.get("key")) == OBL.handoff_key(cid), hand

    items = _handoff_items(st)
    assert len(items) == 1, [r.get("input_key") for r in items]
    one = items[0]
    assert str(one["input_key"]) == OBL.handoff_key(cid), one["input_key"]
    assert str(one.get("role")) == "D", one
    assert str(one.get("expects")) == "work", "递交是要交付的活，不是'知道了'"
    assert str(one.get("kind")) == "notice", one
    assert str(one.get("item_state")) != "done", one
    # owner 取"产出来源的父"（那个 D 台账号），实例地址写进板项行
    assert str(one.get("parent_task_id")) == d_task, one
    assert str(one.get("instance")) == "D1", one
    # 那个 D 的实例从收件面读得到它（开项走的是既有投递路）
    assert [r["task_id"] for r in conductor_for(st).open_items_for("D", "D1")] == [
        one["task_id"]], conductor_for(st).open_items_for("D", "D1")
    detail = str(one.get("detail") or "")
    assert cid in detail, detail
    assert "exp:" in detail and "递交" in detail, detail
    assert str(out["numeric_manuscript"]) in detail, "义务正文没有点名 E 的数值手稿"

    reading = OBL.d_handoff_reading(st)
    assert reading["checked"] is True and reading["open"] == 1, reading
    assert reading["unowned"] == 0, reading
    assert reading["rows"][0]["conjecture_id"] == cid, reading


# ====================================================================== b 自动收口
def test_b_b_registration_closes_the_duty_by_evidence(tmp_path):
    """b：B 收录成功（`statements` 出现同文命题）⇒ 义务 `completed`，不等收工对账。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    out = _run(st, d_task=d_task, e_task=e_task)
    one = _handoff_items(st)[0]

    got = _register_numeric(st, str(out["numeric_manuscript"]))
    assert got.get("ok") is True, got
    settled = dict(got.get("d_handoff_settled") or {})
    assert settled.get("checked") is True, settled
    assert str(one["task_id"]) in settled["closed"], settled

    closed = _board_row(st, one["task_id"])
    assert str(closed.get("item_state")) == "done", closed
    assert str(closed.get("item_close")) == "completed", closed
    # 收口判据是"盘上的事实"：同文命题确实在 statements 里
    rows = [dict(r) for r in st.rows("statements")]
    assert len(rows) == 1 and rows[0]["statement_full"] == CLAIM, rows
    assert rows[0]["kind"] in ("theorem", "conjecture"), rows[0]
    reading = OBL.d_handoff_reading(st)
    assert reading["checked"] is True and reading["open"] == 0, reading


# ====================================================================== b2 ack 关不掉
def test_b2_an_ack_alone_does_not_close_the_duty(tmp_path):
    """b2：只 ack 不收录 ⇒ 不消账（"知道了"≠"递交了"，与 v-resubmit 同一口径）。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    _run(st, d_task=d_task, e_task=e_task)
    one = _handoff_items(st)[0]

    acked = conductor_for(st).ack_items([str(one["task_id"])], by_task_id=d_task)
    assert not acked.get("acked"), acked
    assert "bad_close" in [str(c) for c in (acked.get("refusal_codes") or [])], acked
    after = _board_row(st, one["task_id"])
    assert str(after.get("item_state")) != "done", after
    # 而且它在收工对账之后也还开着（没有盘上的事实让它消失）
    OBL.reconcile(store=st)
    still = _board_row(st, one["task_id"])
    assert str(still.get("item_state")) != "done", still


# ====================================================================== c 作废
def test_c_a_refuted_conjecture_expires_the_duty(tmp_path):
    """c：猜想被 refuted ⇒ 该项作废 `expired`（不是 completed，也不反锁销号）。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    first = _run(st, d_task=d_task, e_task=e_task)
    one = _handoff_items(st)[0]

    out = _run(st, d_task=d_task, e_task=e_task, body=REFUTES)
    cid = str(first["conjecture_ledger"]["conjecture_id"])
    assert str(out["conjecture_ledger"]["conjecture_id"]) == cid, out
    assert str(_conjecture(st, cid)["status"]) == "refuted", _conjecture(st, cid)
    hand = dict(out.get("d_handoff") or {})
    assert str(hand.get("state")) == "expired", hand

    closed = _board_row(st, one["task_id"])
    assert str(closed.get("item_state")) == "done", closed
    assert str(closed.get("item_close")) == "expired", closed
    # 板上仍然只有这一条（没有为 refuted 那一笔再开一条）
    assert len(_handoff_items(st)) == 1, [r.get("input_key") for r in _handoff_items(st)]


# ====================================================================== d 幂等
def test_d_the_duty_is_one_row_per_conjecture(tmp_path):
    """d：同一条猜想重复落行 ⇒ 只有一条义务（幂等键只带猜想号）。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    first = _run(st, d_task=d_task, e_task=e_task)
    cid = str(first["conjecture_ledger"]["conjecture_id"])
    one = _handoff_items(st)[0]

    again = _run(st, d_task=d_task, e_task=e_task)
    assert str(again["conjecture_ledger"]["conjecture_id"]) == cid, again
    assert again["conjecture_ledger"].get("duplicate") is True, again
    hand = dict(again.get("d_handoff") or {})
    assert str(hand.get("state")) == "existing", hand
    items = _handoff_items(st)
    assert len(items) == 1, [r.get("input_key") for r in items]
    assert str(items[0]["task_id"]) == str(one["task_id"]), (items, one)

    # 收工扫盘 / 对账也不会再开一条
    OBL.reconcile(store=st)
    assert len(_handoff_items(st)) == 1, [r.get("input_key") for r in _handoff_items(st)]
    reading = OBL.d_handoff_reading(st)
    assert reading["checked"] is True and reading["open"] == 1, reading


# ====================================================================== e 反真空
def test_e_without_the_opening_step_the_duty_never_appears(tmp_path, monkeypatch):
    """e：把开项那一步摘掉 ⇒ a 必红（板上 0 条，而"这一条还没递"的事实仍在）。"""
    calls: list[dict] = []

    def _no_open(**kwargs):
        calls.append(dict(kwargs))
        return {"checked": True, "state": "skipped", "key": "",
                "reason": "反真空：开项那一步被摘掉了"}

    monkeypatch.setattr(OBL, "ensure_handoff", _no_open)
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    out = _run(st, d_task=d_task, e_task=e_task)
    assert _handoff_items(st) == [], [r.get("input_key") for r in _handoff_items(st)]
    assert calls, "连那一步都没被调到 ⇒ 这条反真空测的不是那个写口"
    # 而"这一条还没递"这个事实仍然在（否则上面那条断言只是"什么都没发生"）
    cid = str(out["conjecture_ledger"]["conjecture_id"])
    assert str(_conjecture(st, cid)["status"]) == "supported_not_proved", cid
    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True and gap["gap"] is True, gap
    assert gap["eligible"] is True, gap
    assert st.rows("statements") == [], st.rows("statements")


# ====================================================================== f 负控
def test_f_a_pure_literature_concept_opens_no_handoff(tmp_path):
    """f：纯文献来源的 concept 落行 ⇒ 不开 `d-handoff`（不许把所有行都变成义务）。"""
    st = _ws(tmp_path)
    add_literature(st, S.format_id(0))
    got = AgentB(st, extractor=None, extract_text=None).register_statement(
        origin="external_lit", kind="concept", label="有限维李代数",
        statement_text="有限维李代数",
        statement_full="概念（有限维李代数）：设 K 为特征 0 的域，g 为 K 上的 Lie 代数；"
                       "称 g 有限维，若 dim_K g < ∞。",
        source_lit_id=S.format_id(0), page_range={"start": 7},
        quote_verified=True, quote_reason="逐字比对通过",
        evidence_kind="heuristic")
    assert got.get("ok") is True, got
    rows = [dict(r) for r in st.rows("statements")]
    assert len(rows) == 1 and rows[0]["kind"] == "concept", rows
    # 这一笔确实落了行（`statements` 里一条 concept），但它不是"有数值支持、值得递交"
    # 那一档：猜想台账里没有 supported_not_proved 的行（纯文献概念也没有可检验形式，
    # B 的记账那一支按 `needs_evidence` 的判据拒收 —— 见 `conjecture_ledger` 的读数）。
    assert not [dict(r) for r in st.rows("conjectures")
                if str(r.get("status") or "") == "supported_not_proved"], \
        st.rows("conjectures")
    # 收工对账（扫盘 + 收口）也一条都不开
    OBL.reconcile(store=st)
    assert _handoff_items(st) == [], [r.get("input_key") for r in _handoff_items(st)]
    reading = OBL.d_handoff_reading(st)
    assert reading["checked"] is True and reading["open"] == 0, reading


if __name__ == "__main__":          # pragma: no cover - 手动跑这一份时用
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
