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
| g | 同一句话只换标点 / 空白再登记 | 仍按"同文"收口；把 `_norm_text` 换成"只去首尾空白" ⇒ 同一构造不匹配（这一档的绿真的来自那一次归一） |
| h | 真机形态：B 收了同一条命题的第二笔数值实验，在册正文一个字没改 ⇒ 义务还开着 | 按去重键（那份证据指着的实验号）收口；把 `_statement_carrying_experiment` 摘掉 ⇒ 同一条构造重新开着 |
| i | 负控：在册正文不同，而证据指的是另一条实验 | 不收口（去重键只认这条猜想名下的实验，不是"有实验就算"） |

## 2026-12-11（`temp/vh-settle/REPORT.md` 的那次取证）

真机 `projects/my-research-1` 上有 23 条开着的 `d-handoff@`，其中两条是"活干完了、
单子还开着"：`t-001034`（`d-handoff@000096`）与 `t-000987`（`d-handoff@000090`）。
两条都不是"归一化丢了字"——`handoff_gap` 两边本来就都过
`conjectureledger.norm_statement`；漏的原因是 B 收下新一笔数值实验时不改在册正文
（`_update_numeric_evidence`：「措辞差异只进读数」），于是"同文"这把尺永远量不上，
而盘上其实留着结构性事实：那一行的数值证据指着这条猜想的实验号。g/h/i 三条钉的就是
"归一化那一档仍然有效 / 去重键那一档补上它 / 两者都不许放宽成啥都算匹配"。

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
#: g 用的同一句话：只差标点与空白（归一之后相等）。
CLAIM_VARIANT = "设 n<=10 则扫描全部 100 个点都满足 P(n)"
#: h/i 用的一对：措辞不同（归一之后仍不同）而同一条命题，与真机 t-001034 同形。
CLAIM_OLD = "设 n<=10，则扫描全部 100 个点都满足 P(n)。"
CLAIM_NEW = "设 n<=10；扫描全部 100 个点，每一点都满足 P(n)。"
SCRIPT_NEW = "code/scan_b.py"
SCRIPT_OTHER = "code/scan_c.py"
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
         claim: str = CLAIM, script: str = SCRIPT,
         claim_key: str = "scan=100") -> dict:
    """走 E 的真入口（`run_experiment`）：这一趟的父是那个 D 台账号。"""
    path = pathlib.Path(store.root) / script
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    with calling_as(e_task, "E", parent_task_id=d_task, parent_role="D", instance="E1"):
        return _e(store).run_experiment(claim, claim_key, script, method="numeric")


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


def _attach_numeric_evidence(store: Store, *, manuscript: str,
                             statement_id: str) -> dict:
    """B 收下同一条命题的第二笔数值实验：`mode=apply` 只回填证据格，在册正文不动。

    这正是真机 `t-001034` 那个形态的写口（`_update_numeric_evidence` 的 docstring：
    「在册正文一个字都不改：措辞差异只进读数」）。
    """
    return AgentB(store, extractor=None, extract_text=None).ingest_manuscript(
        manuscript=manuscript, target_stmt_id=statement_id, mode="apply",
        cells=["numeric_evidence"], conflict="refuse",
        reason="B 收录同一条命题的第二笔数值实验（在册正文不动）")


def _duty_of(store: Store, conjecture_id: str) -> dict:
    key = OBL.handoff_key(conjecture_id)
    return next(dict(r) for r in _handoff_items(store)
                if str(r.get("input_key")) == key)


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


# ====================================================================== g 正控
def _seed_statement(store: Store, *, statement_full: str,
                    stmt_id: str = "000001") -> str:
    """夹具直接落一行 `statements`（只为钉匹配键；真写口由 b 条与 h 条的绿色通道覆盖）。

    为什么不用 `register_statement`：那条路会顺手把猜想行的 `statement` 改成这一版正文
    （`_note_conjecture_landing` → `conjectureledger.register`），于是两栏变成同一段
    字节，"换标点还认不认得出"这件事就被抹掉了 —— 这里要的恰恰是"两栏不同、
    只在归一之后相同"。
    """
    with store.tx("statements") as tx:
        tx.upsert("statements", {
            "stmt_id": stmt_id, "statement_full": statement_full,
            "statement_text": statement_full, "kind": "conjecture",
            "status": "active", "origin": "own_result",
            "evidence_kind": "cross_check",
            "quote_reason": "夹具：构造样本（只为钉匹配键）",
        }, note="probe:handoff-normalised-key")
    return stmt_id


def test_g_another_punctuation_closes_through_the_normalised_key(tmp_path):
    """g（正控）：同一句话只换标点 / 空白 ⇒ 仍按"同文"收口。

    `handoff_gap` 两边都过 `conjectureledger.norm_statement`（去空白 + 中英标点），
    所以这一档不该因为排版差异就收不了口。
    """
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    out = _run(st, d_task=d_task, e_task=e_task)
    cid = str(out["conjecture_ledger"]["conjecture_id"])
    duty = _duty_of(st, cid)
    _seed_statement(st, statement_full=CLAIM_VARIANT)

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True, gap
    assert gap["gap"] is False and gap["matched_by"] == "statement", gap
    settled = OBL.settle_handoff(store=st)
    assert str(duty["task_id"]) in settled["closed"], settled
    assert str(_board_row(st, duty["task_id"])["item_state"]) == "done"


def test_g2_without_the_normalisation_that_punctuation_variant_misses(
        tmp_path, monkeypatch):
    """g2（反真空）：把归一化摘成"只去首尾空白"⇒ 同一构造当场不匹配。

    证明 g 的绿真的来自 `_norm_text` 那一次归一，不是"反正都能对上"。
    """
    monkeypatch.setattr(
        OBL, "_norm_text",
        lambda value: str(value or "").strip(),
        raising=True)
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    out = _run(st, d_task=d_task, e_task=e_task)
    cid = str(out["conjecture_ledger"]["conjecture_id"])
    duty = _duty_of(st, cid)
    _seed_statement(st, statement_full=CLAIM_VARIANT)

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["gap"] is True, gap
    settled = OBL.settle_handoff(store=st)
    assert settled["closed"] == [], settled
    assert str(_board_row(st, duty["task_id"])["item_state"]) != "done"


# ====================================================================== h 去重键
def _second_experiment_fixture(tmp_path) -> dict:
    """造真机 `t-001034` 的形态：在册正文是旧措辞 + 证据指着同一条命题的新实验。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    old = _run(st, d_task=d_task, e_task=e_task, claim=CLAIM_OLD)
    reg = _register_numeric(st, str(old["numeric_manuscript"]), claim=CLAIM_OLD)
    assert reg.get("ok") is True, reg
    sid = str(reg.get("stmt_id") or "")
    assert sid, reg
    new = _run(st, d_task=d_task, e_task=e_task, claim=CLAIM_NEW,
               script=SCRIPT_NEW, claim_key="scan=100-new")
    cid = str(new["conjecture_ledger"]["conjecture_id"])
    assert cid != str(old["conjecture_ledger"]["conjecture_id"]), (old, new)
    duty = _duty_of(st, cid)
    # 收笔之前：正文措辞不同 ⇒ "同文"那一档量不上，义务还开着（这就是漏的现场）
    before = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert before["gap"] is True, before
    applied = _attach_numeric_evidence(
        st, manuscript=str(new["numeric_manuscript"]), statement_id=sid)
    assert applied.get("ok") is True, applied
    row = next(dict(r) for r in st.rows("statements")
               if str(r.get("stmt_id")) == sid)
    assert row["statement_full"] == CLAIM_OLD, (
        "在册正文被改写了 ⇒ 这条判据测的就不是「措辞不同」那个形态", row)
    return {"store": st, "cid": cid, "sid": sid, "duty": duty, "applied": applied}


def test_h_evidence_of_the_same_experiment_closes_a_wording_difference(tmp_path):
    """h：B 收下第二笔实验、正文一字没改 ⇒ 按去重键（那份证据指着的实验号）收口。"""
    env = _second_experiment_fixture(tmp_path)
    st, cid, sid, duty = env["store"], env["cid"], env["sid"], env["duty"]

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True, gap
    assert gap["gap"] is False, gap
    assert gap["matched_by"] == "experiment", gap
    assert gap["statement_id"] == sid, gap

    # 收口发生在"这一笔收录落成那一刻"（`_mark_ingested` → `_settle_registration_duty`）
    settled = dict((env["applied"] or {}).get("d_handoff_settled") or {})
    assert str(duty["task_id"]) in settled.get("closed", []), settled
    closed = _board_row(st, duty["task_id"])
    assert str(closed["item_state"]) == "done", closed
    assert str(closed["item_close"]) == "completed", closed


def test_h2_without_the_dedup_key_that_wording_difference_stays_open(
        tmp_path, monkeypatch):
    """h2（反真空）：把去重键那一格摘掉 ⇒ 同一条构造重新开着（h 的绿来自这一格）。"""
    monkeypatch.setattr(OBL, "_statement_carrying_experiment",
                        lambda rows, **kw: {}, raising=True)
    env = _second_experiment_fixture(tmp_path)
    st, cid, duty = env["store"], env["cid"], env["duty"]

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["gap"] is True, gap
    settled = dict((env["applied"] or {}).get("d_handoff_settled") or {})
    assert settled.get("closed") == [], settled
    assert str(_board_row(st, duty["task_id"])["item_state"]) != "done"


# ====================================================================== i 负控
def test_i_another_experiments_evidence_does_not_close_it(tmp_path):
    """i（负控）：在册正文不同，而证据指的是另一条实验 ⇒ 不收口。

    去重键只认"这条猜想名下的实验"，不是"有实验就算" —— 否则任何一条数值命题的
    新证据都会把别人的递交义务顺手关掉。
    """
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    old = _run(st, d_task=d_task, e_task=e_task, claim=CLAIM_OLD)
    reg = _register_numeric(st, str(old["numeric_manuscript"]), claim=CLAIM_OLD)
    assert reg.get("ok") is True, reg
    sid = str(reg.get("stmt_id") or "")
    new = _run(st, d_task=d_task, e_task=e_task, claim=CLAIM_NEW,
               script=SCRIPT_NEW, claim_key="scan=100-new")
    cid = str(new["conjecture_ledger"]["conjecture_id"])
    duty = _duty_of(st, cid)
    # 另一条命题的实验：它的证据被并进 S，而 S 的正文与它、与 cid 都不同
    other = _run(st, d_task=d_task, e_task=e_task,
                 claim="设 G 是有限群，则 G 的中心非平凡。",
                 script=SCRIPT_OTHER, claim_key="scan=100-group")
    applied = _attach_numeric_evidence(
        st, manuscript=str(other["numeric_manuscript"]), statement_id=sid)
    assert applied.get("ok") is True, applied
    # 再来一条"真不同的一句话"：正文那一档也不许放宽成"有行就算"
    _seed_statement(st, statement_full="设 G 是交换群，则 G 的每个子群都正规。",
                    stmt_id="000002")

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True, gap
    assert gap["gap"] is True, gap
    settled = OBL.settle_handoff(store=st)
    assert str(duty["task_id"]) not in settled["closed"], settled
    assert str(_board_row(st, duty["task_id"])["item_state"]) != "done"


# ====================================================================== j 源实验全撤销
def _void_experiment_row(store: Store, eid: str) -> dict:
    """夹具：把一条实验行写成合法撤销行（五格齐；读侧唯一判据 `schema.experiment_is_voided`）。

    为什么不用 `AgentE.void_experiment`：那一条要实例级绝对编码（`owner_instance_code`），
    本文件的 `_agent_row` 夹具不登记名册码；撤与读的判据是同一个 `status="voided"`
    五格形状，这里按 `schema.Experiment.validate` 的留痕要求补齐即可。
    """
    with store.tx("experiments", actor="probe", note="fixture:void") as tx:
        row = next(dict(r) for r in tx.rows("experiments")
                   if str(r.get("experiment_id") or "") == str(eid))
        row["status"] = S.EXPERIMENT_VOIDED
        row["void_reason_code"] = S.VOID_REASON_CODE_NO_LONGER_NEEDED
        row["void_reason"] = "旧实验不再需要（夹具）"
        row["voided_by"] = "agent-E-probe"
        row["voided_at"] = TS
        row["voided_code_to"] = str(row.get("code_hash") or "")
        tx.upsert("experiments", row, note="fixture:void")
        return dict(row)


def _block_item(store: Store, task_id: str) -> None:
    """夹具：模拟 `stopctl.block_remaining_tasks` 把这个板项压成 `block`。"""
    with store.tx("tasks", actor="probe", note="fixture:block") as tx:
        row = next(dict(r) for r in tx.rows("tasks")
                   if str(r.get("task_id") or "") == str(task_id))
        row["item_state"] = "block"
        row["status"] = "block"
        tx.upsert("tasks", row, note="fixture:block")


def _two_supports(tmp_path) -> dict:
    """造一条猜想被两条 supports 实验支持过的真机 c000007 形态（`experiment_ids` 两条都在）。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    first = _run(st, d_task=d_task, e_task=e_task)
    second = _run(st, d_task=d_task, e_task=e_task,
                  script="code/scan_b.py", claim_key="scan=100-b")
    cid = str(first["conjecture_ledger"]["conjecture_id"])
    assert str(second["conjecture_ledger"]["conjecture_id"]) == cid, second
    row = _conjecture(st, cid)
    assert row["origin"] == f"experiment:{second['experiment_id']}", row
    assert row["experiment_ids"] == [str(first["experiment_id"]),
                                     str(second["experiment_id"])], row
    return {"store": st, "cid": cid, "duty": _duty_of(st, cid),
            "first": str(first["experiment_id"]), "second": str(second["experiment_id"])}


def test_j_a_partially_voided_conjecture_still_owes_the_handoff(tmp_path):
    """j（负控）：`experiment_ids=[void, active]` ⇒ gap 仍 True、不许误判 moot。

    真机 triangle c000007：exp:000004 被 no_longer_needed 撤了，取代它的 exp:000009
    仍 active（同一 claim、exhaustive_search/proof supports）—— 源证据没有全撤，
    这条义务还欠着，只有 D/B 用有效实验把 c000007 登记成 statement 才 `completed`。
    """
    env = _two_supports(tmp_path)
    st, cid, duty = env["store"], env["cid"], env["duty"]
    _void_experiment_row(st, env["first"])

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True, gap
    assert gap["gap"] is True, gap
    assert gap["eligible"] is True, gap
    assert gap["source_voided"] is False, gap
    assert gap["voided_experiments"] == [env["first"]], gap
    assert gap["active_experiments"] == [env["second"]], gap
    assert gap["missing_experiments"] == [], gap
    assert "还有有效实验支撑" in gap["reason"], gap

    settled = OBL.settle_handoff(store=st)
    assert settled["checked"] is True, settled
    assert settled["closed"] == [] and settled["expired"] == [], settled
    assert str(duty["task_id"]) not in settled["closed"], settled
    assert str(duty["task_id"]) not in settled["expired"], settled
    after = _board_row(st, duty["task_id"])
    assert str(after["item_state"]) == "queued", after
    assert str(after["item_close"]) == "", after


def test_j2_all_supporting_experiments_voided_expires_the_blocked_duty_by_evidence(
        tmp_path):
    """j2（正控）：全部源实验撤销 ⇒ gap=False + source_voided=True，block 项经
    `_close_by_evidence` 收成 `expired`（不是 `completed`）。

    现场（真机 triangle-close4）：E 在收尾轮把 exp:000004 以 no_longer_needed 撤销，
    这条义务的源证据随之全撤；old 判据只看 statements / b-register，永远 gap=True。
    """
    env = _two_supports(tmp_path)
    st, cid, duty = env["store"], env["cid"], env["duty"]
    _void_experiment_row(st, env["first"])
    _void_experiment_row(st, env["second"])
    _block_item(st, duty["task_id"])
    assert _board_row(st, duty["task_id"])["item_state"] == "block"

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True, gap
    assert gap["gap"] is False and gap["eligible"] is False, gap
    assert gap["source_voided"] is True, gap
    assert gap["refuted"] is False and gap["abandoned"] is False, gap
    assert gap["statement_id"] == "" and gap["matched_by"] == "", gap
    assert gap["active_experiments"] == [], gap
    assert gap["voided_experiments"] == sorted([env["first"], env["second"]]), gap
    assert "全部已撤销" in gap["reason"], gap

    settled = OBL.settle_handoff(store=st)
    assert settled["checked"] is True, settled
    assert settled["closed"] == [], settled
    assert settled["expired"] == [str(duty["task_id"])], settled
    assert settled["left"] == [] and settled["problems"] == [], settled
    closed = _board_row(st, duty["task_id"])
    assert str(closed["item_state"]) == "done", closed
    assert str(closed["item_close"]) == "expired", closed
    assert str(closed["status"]) == "done", closed
    assert str(closed["outcome"]) == "voided", closed
    assert OBL.d_handoff_reading(st)["open"] == 0, OBL.d_handoff_reading(st)


def test_j3_a_missing_experiment_row_is_not_read_as_voided(tmp_path):
    """j3（三态/负控）：猜想引用的实验在 `experiments` 里查不到 ⇒ 不算"全部撤销"。

    读不到不是"撤了"：这一条若折成 source_voided，任何指向不存在实验号的旧猜想
    都能被静默过期。
    """
    st = _ws(tmp_path)
    with st.tx("conjectures", actor="probe", note="fixture:missing-exp") as tx:
        tx.upsert("conjectures", {
            "conjecture_id": "000042",
            "statement": "设 n<=10，则夹具命题 Q(n) 成立。",
            "origin": "experiment:000042",
            "status": "supported_not_proved",
            "experiment_ids": ["000042"],
            "created_at": TS, "updated_at": TS,
            "created_by": "probe", "updated_by": "probe",
        }, note="fixture:missing-exp")
    cond = conductor_for(st)
    cid = "000042"
    got = cond.open_item(kind="notice", role="D", expects="work", action="notice",
                         summary="待递交：猜想 000042（夹具）", called_by="E",
                         parent_task_id=None, depth=1,
                         input_key=OBL.handoff_key(cid))
    item = got if isinstance(got, str) else str(got.get("item_id") or got.get("task_id") or "")
    assert item, got

    gap = OBL.handoff_gap(store=st, conjecture_id=cid)
    assert gap["checked"] is True, gap
    assert gap["gap"] is True, gap
    assert gap["source_voided"] is False, gap
    assert gap["missing_experiments"] == ["000042"], gap
    assert "查不到" in gap["reason"], gap
    settled = OBL.settle_handoff(store=st)
    assert settled["closed"] == [] and settled["expired"] == [], settled
    still = _board_row(st, item)
    assert str(still["item_state"]) != "done", still


if __name__ == "__main__":          # pragma: no cover - 手动跑这一份时用
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
