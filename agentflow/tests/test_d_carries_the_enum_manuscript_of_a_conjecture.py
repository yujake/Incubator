# -*- coding: utf-8 -*-
"""d-handoff@ 的中间腿：D 的携带单要带 E 的 `e-num` 稿，收录成功那一刻要收口义务。

## 现场（审计 `temp/audit-de/REPORT.md` §三③，2026-12-11）

E 落了 `supported_not_proved` 的猜想之后，框架会开一条 `d-handoff@<猜想号>` 义务
（`agent_e/run_experiment.py` 的 [6b] → `obligations.ensure_handoff`）；义务的对象
正是「数值实验支持、还没证明」的猜想，它的证据是 E 的普通数值手稿
`manuscripts/E/e-num-<稿号>.md`（绿色通道、不过 V、没有 `## 证明`）。

改前 `AgentD._carried_manuscripts` 的 E 那一圈只收 `evidence_kind="proof"`
（`e-proof`，要 V 签），`e-num` 一条都上不了携带单，也不读 `conjectures` ——
于是「E 开义务 → D 携带 → B 收录 → 义务收口」这条链的中间腿只剩模型自己想起来
`summon` B。而 D 的携带腿是代码行为（`_deliver_carried_to_b`），不是模型记性。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | E 真入口跑一条 `supports` 数值实验（落 `e-num` + `supported_not_proved` + `d-handoff@`） | 携带单有一行 `exp:<实验号>` 指向那份 `e-num` 稿；地址 + 文件字节 sha256 对；渲染出来的携带单能被 `depsection.carried_manuscripts` 读回 |
| b | 走 D 的携带腿（`_deliver_carried_to_b`） | B 收下（`delivered=1`）、`statements` 一行 `kind=conjecture`、正文逐字等于猜想的 `statement`；且 D 传给 B 的参数只有 `proof_manuscript` + `line_range`（不传 `kind`） |
| b2 | 同一笔显式传 `kind="conjecture"`（诊断里提示词教的那一句） | 受控拒 `d_gives_manuscript_pointers_only`，拒信逐字说「只递指针」；`statements` 零新增 —— 这就是提示词两句不能同时为真的那一处（产品侧判据） |
| c | B 收录成功（D 只递指针） | 同一次调用里 `d_handoff_settled.closed` 点名那条板项，板上 `item_state=done` / `item_close=completed`，`d_handoff_reading.open=0` |
| d | 反真空（①）：把「从猜想行取那份稿」这一格摘掉（`obligations.manuscript_of_conjecture` → 空串） | 携带单 0 行 —— a 必红；而义务仍然欠着（`handoff_gap.gap=True`），证明"没带"不是"没有义务" |
| e | 反真空（③）：把 `settle_handoff` 打桩成 no-op | 收录照样成功，而板项仍开着、`d_handoff_settled.closed=[]` —— c 的绿真的来自那一笔收口 |
| f | 负控：同一条猜想被下一次实验 `refutes` | 携带单里不出现这条猜想的 `e-num` 稿（`refuted` 的稿不递，只有 `supported_not_proved` 才是义务对象） |

边界：全部 `tmp_path` 工作区、零真实模型调用（E 的形态闸用 conftest 的替身；
`e-num` 在 B 侧本来就放行、不问模型），不读写 `projects/`。
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from conftest import e_form_gate_ok  # noqa: E402
from agentflow import depsection as DS  # noqa: E402
from agentflow import obligations as OBL  # noqa: E402
from agentflow.agent_b import AgentB  # noqa: E402
from agentflow.agent_d import AgentD  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.conductor import Conductor, calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools.conductor_tools import conductor_for  # noqa: E402

TS = "2026-12-11T09:00:00+08:00"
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


def _agent_row(st: Store, *, role: str, instance: str, parent: str = "t-root") -> str:
    """落一条在飞代理行（递交义务的负责人与收件地址都读它）。"""
    return Conductor._write_new_row(conductor_for(st), {
        "task_id": "", "role": role, "action": "", "called_by": "M",
        "parent_task_id": parent, "depth": 2,
        "input_key": f"@t:{role}:{instance}:{TS}",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": instance, "detail": "夹具", "error": None,
        "started_at": TS, "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:agent")


def _run_e(store: Store, *, d_task: str, e_task: str, body: str = SUPPORTS) -> dict:
    """走 E 的真入口（`run_experiment`）：这一趟的父是那个 D 台账号。"""
    path = pathlib.Path(store.root) / SCRIPT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    e = e_form_gate_ok(AgentE(store, config={}, workspace_root=store.root))
    with calling_as(e_task, "E", parent_task_id=d_task, parent_role="D", instance="E1"):
        return e.run_experiment(CLAIM, "scan=100", SCRIPT, method="numeric")


def _env(tmp_path: pathlib.Path) -> dict:
    """E 真跑一条 `supports` ⇒ 猜想 / `e-num` 稿 / `d-handoff@` 三件都在盘上。"""
    st = _ws(tmp_path)
    d_task = _agent_row(st, role="D", instance="D1")
    e_task = _agent_row(st, role="E", instance="E1", parent=d_task)
    out = _run_e(st, d_task=d_task, e_task=e_task)
    return {"store": st, "out": out, "d_task": d_task, "e_task": e_task,
            "eid": str(out.get("experiment_id") or ""),
            "rel": str(out.get("numeric_manuscript") or ""),
            "cid": str((out.get("conjecture_ledger") or {}).get("conjecture_id") or "")}


def _d(store: Store, b: AgentB | None = None) -> AgentD:
    return AgentD(store, config={"workspace_root": store.root}, b=b)


def _b(store: Store) -> AgentB:
    return AgentB(store, extractor=None, extract_text=None)


def _handoff_items(store: Store) -> list[dict]:
    return [dict(r) for r in store.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.HANDOFF_PREFIX)]


def _board_row(store: Store, task_id: str) -> dict:
    return next(dict(r) for r in store.rows("tasks")
                if str(r.get("task_id") or "") == str(task_id))


def _as_d(env: dict):
    return calling_as(env["d_task"], "D", parent_task_id="t-root",
                      parent_role="M", instance="D1")


# ====================================================================== a 携带单收 e-num
def test_a_the_carry_sheet_lists_the_enum_manuscript(tmp_path: pathlib.Path) -> None:
    """a：`supported_not_proved` 的猜想 ⇒ 携带单有一行 `exp:<实验号>` 指着它的 `e-num` 稿。"""
    env = _env(tmp_path)
    assert env["eid"] and env["rel"].startswith("manuscripts/E/e-num-"), env

    rows, _note = _d(env["store"])._carried_manuscripts()
    mine = [dict(r) for r in rows if str(r.get("experiment_id") or "") == env["eid"]]
    assert len(mine) == 1, rows
    one = mine[0]
    assert one["statement_id"] == "", one
    assert one["path"] == env["rel"], one
    blob = (pathlib.Path(env["store"].root) / env["rel"]).read_bytes()
    assert one["sha256"] == hashlib.sha256(blob).hexdigest(), one

    section = DS.render_carried_section(rows)
    assert f"| exp:{env['eid']} | {env['rel']} |" in section, section
    parsed = DS.carried_manuscripts(section)
    assert parsed["refused"] == "" and parsed["problems"] == [], parsed
    assert [r["experiment_id"] for r in parsed["rows"]] == [env["eid"]], parsed


# ====================================================================== b 携带腿真递
def test_b_d_delivers_the_enum_pointer_and_no_body_fields(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：D 的携带腿把这一行递给 B；参数只有 `proof_manuscript` + `line_range`（不传 kind）。"""
    env = _env(tmp_path)
    rows, _note = _d(env["store"])._carried_manuscripts()

    calls: list[dict] = []
    real = AgentB.register_statement

    def spy(self, **kwargs):
        calls.append(dict(kwargs))
        return real(self, **kwargs)

    monkeypatch.setattr(AgentB, "register_statement", spy)
    with _as_d(env):
        delivery = _d(env["store"], _b(env["store"]))._deliver_carried_to_b(rows)

    assert delivery.get("checked") is True, delivery
    assert int(delivery.get("rows") or 0) == 1, delivery
    assert int(delivery.get("delivered") or 0) == 1, delivery
    assert calls == [{"proof_manuscript": env["rel"],
                      "line_range": {"label": f"exp:{env['eid']}"}}], calls

    rec = dict((delivery.get("results") or [{}])[0])
    assert rec["ok"] is True, rec
    assert rec["stmt_id"], rec
    filed = [dict(r) for r in env["store"].rows("statements")]
    assert len(filed) == 1, filed
    assert filed[0]["statement_full"] == CLAIM, filed[0]
    assert filed[0]["kind"] == "conjecture", filed[0]


# ====================================================================== b2 传 kind 被拒
def test_b2_passing_kind_is_refused_and_the_text_says_pointer_only(
        tmp_path: pathlib.Path) -> None:
    """b2：显式传 `kind` ⇒ 受控拒 `d_gives_manuscript_pointers_only`，拒信说「只递指针」。

    这一条钉的是产品行为（不是提示词）：`specs/d.py` 里那两句不能同时为真的事实
    在直调这一腿上由 B 的闸判；提示词那一半的修法要抬 `PROMPT_VERSION`，另行处置。
    """
    env = _env(tmp_path)
    with _as_d(env):
        got = _b(env["store"]).register_statement(
            proof_manuscript=env["rel"],
            line_range={"label": f"exp:{env['eid']}"},
            kind="conjecture")
    assert got.get("ok") is False, got
    assert str(got.get("kind")) == "d_gives_manuscript_pointers_only", got
    assert "只递指针" in str(got.get("error") or ""), got
    assert "kind" in str(got.get("error") or ""), got
    assert [dict(r) for r in env["store"].rows("statements")] == [], env["store"].rows("statements")
    one = _handoff_items(env["store"])[0]
    assert str(_board_row(env["store"], one["task_id"]).get("item_state")) != "done"


# ====================================================================== c 收录成功收口
def test_c_a_successful_registration_closes_the_d_handoff(tmp_path: pathlib.Path) -> None:
    """c：B 收录成功那一刻把 `d-handoff@<猜想号>` 收口（不留给收工对账）。"""
    env = _env(tmp_path)
    one = _handoff_items(env["store"])[0]
    assert str(one["input_key"]) == OBL.handoff_key(env["cid"]), one

    with _as_d(env):
        got = _b(env["store"]).register_statement(
            proof_manuscript=env["rel"],
            line_range={"label": f"exp:{env['eid']}"})
    assert got.get("ok") is True, got
    settled = dict(got.get("d_handoff_settled") or {})
    assert settled.get("checked") is True, settled
    assert str(one["task_id"]) in (settled.get("closed") or []), settled

    closed = _board_row(env["store"], one["task_id"])
    assert str(closed.get("item_state")) == "done", closed
    assert str(closed.get("item_close")) == "completed", closed
    reading = OBL.d_handoff_reading(env["store"])
    assert reading["checked"] is True and reading["open"] == 0, reading
    # 收口之后这份稿不再上携带单（`registered_stmt_id` 已写下）：否则每一轮
    # `write_report` 都会把同一份 e-num 重新递一次。
    again, _note = _d(env["store"])._carried_manuscripts()
    assert [r for r in again if "e-num" in str(r.get("path") or "")] == [], again


# ====================================================================== c2 正文支也收口
def test_c2_the_body_registration_exit_also_closes_it(tmp_path: pathlib.Path) -> None:
    """c2：`register_statement` 的另一条成功出口（正文登记）也收口同一条义务。

    两个出口都过 `_settle_registration_duty`（指针支在 `ingest_manuscript` 的收录
    落成那一刻、正文支在 `register_statement` 收尾），所以这里不再给第二个落点，
    只把"两条出口都收"钉在判据里。
    """
    env = _env(tmp_path)
    one = _handoff_items(env["store"])[0]
    got = _b(env["store"]).register_statement(
        origin="own_result", kind="conjecture", statement_full=CLAIM,
        statement_text="扫描全部点满足 P(n)", proof_text="",
        evidence_kind="cross_check", quote_verified=False,
        line_range={"label": "probe:body"}, quote_reason="判据：自产命题")
    assert got.get("ok") is True, got
    settled = dict(got.get("d_handoff_settled") or {})
    assert str(one["task_id"]) in (settled.get("closed") or []), settled
    closed = _board_row(env["store"], one["task_id"])
    assert str(closed.get("item_state")) == "done", closed
    assert str(closed.get("item_close")) == "completed", closed


# ====================================================================== d 反真空 ①
def test_d_without_the_conjecture_source_the_sheet_is_empty(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把「从猜想行取那份 `e-num` 稿」这一格摘掉 ⇒ a 必红；而义务仍然欠着。"""
    env = _env(tmp_path)
    monkeypatch.setattr(OBL, "_conjecture_manuscript",
                        lambda store, row: "", raising=True)
    rows, _note = _d(env["store"])._carried_manuscripts()
    assert [r for r in rows if str(r.get("experiment_id") or "") == env["eid"]] == [], rows
    gap = OBL.handoff_gap(store=env["store"], conjecture_id=env["cid"])
    assert gap["checked"] is True and gap["gap"] is True, gap
    assert gap["eligible"] is True, gap


# ====================================================================== e 反真空 ③
def test_e_without_settle_handoff_the_duty_stays_open(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把 `settle_handoff` 打桩成 no-op ⇒ 收录照样成功，而板项仍开着。"""
    env = _env(tmp_path)
    one = _handoff_items(env["store"])[0]

    def _no_settle(*, store, stmt_id=""):
        return {"checked": True, "stmt_id": str(stmt_id), "closed": [], "expired": [],
                "left": [], "problems": [], "reason": "反真空：收口那一步被摘掉了"}

    monkeypatch.setattr(OBL, "settle_handoff", _no_settle, raising=True)
    with _as_d(env):
        got = _b(env["store"]).register_statement(
            proof_manuscript=env["rel"],
            line_range={"label": f"exp:{env['eid']}"})
    assert got.get("ok") is True, got
    settled = dict(got.get("d_handoff_settled") or {})
    assert settled.get("closed") == [], settled
    still = _board_row(env["store"], one["task_id"])
    assert str(still.get("item_state")) != "done", still
    assert OBL.d_handoff_reading(env["store"])["open"] == 1, OBL.d_handoff_reading(env["store"])


# ====================================================================== f 负控
def test_f_a_refuted_conjecture_is_not_carried(tmp_path: pathlib.Path) -> None:
    """f：同一条猜想被 `refutes` ⇒ 它不是「该递交」的对象，携带单里不出现它的 `e-num` 稿。"""
    env = _env(tmp_path)
    again = _run_e(env["store"], d_task=env["d_task"], e_task=env["e_task"], body=REFUTES)
    assert str((again.get("conjecture_ledger") or {}).get("conjecture_id")) == env["cid"], again
    assert str(OBL.handoff_gap(store=env["store"], conjecture_id=env["cid"])["conjecture_status"]) \
        == "refuted", OBL.handoff_gap(store=env["store"], conjecture_id=env["cid"])

    rows, _note = _d(env["store"])._carried_manuscripts()
    assert [r for r in rows if "e-num" in str(r.get("path") or "")] == [], rows


if __name__ == "__main__":          # pragma: no cover - 手动跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
