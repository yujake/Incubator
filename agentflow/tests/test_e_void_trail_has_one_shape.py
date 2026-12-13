# -*- coding: utf-8 -*-
"""判据：E 的两条撤销路只写一种形状，且 code_changed 档的人话不静默丢。

## 现场（`temp/audit-de/REPORT.md` §2.3 / §三②，2026-12-11）

- `void_trail_for` 现算 `voided_by_instance_code` / `voided_by_task`，但
  `schema.Experiment` 没有这两格、`row_from_dict` 按 `__dataclass_fields__` 过滤
  ⇒「算了却落不了」，全仓也没有读侧；而「改脚本即撤销」的自动那一支只写五格。
- `why` 是必填，但 `code_changed` 档 `void_reason` 被 canonical 串替换后
  那句人话不落任何格（`void_experiment.py` 的 if/else 两处），工具说明还写着
  「仍要你说清这一改是什么」—— 说了没地方落。

## 这一组判据（正控 + 反真空）

| # | 判据 | 反真空 / 负控 |
|---|---|---|
| a | 专用写口：撤销者身份两格落库，展示名照旧 | 摘掉现算里的身份两格 ⇒ 两格空、读模型点名（legacy / not_recorded） |
| b | 自动撤销：同一份现算、同样两格落库 | 同上（同一个打桩点，两条路一起看） |
| c | `code_changed`：canonical 串在 `void_reason`，人话原文在 `void_reason_note` | 摘掉人话格 ⇒ 专用写口必须拒、行不许动（不静默丢） |
| d | 老行（没有这三格）读得进、`SCHEMA_VERSION` 不抬；`table.list` 能投影出这三格 | 投影到不存在的键仍受控拒（不是"什么都收"） |
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from conftest import e_form_gate_ok  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.agent_e import void_experiment as VX  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402
from agentflow.webui import readers as R  # noqa: E402

SCRIPT_REL = "code/exp/void_shape_probe.py"
SCRIPT_V1 = "print('v1')\n"
SCRIPT_V2 = "print('v2')\n# 界从 n<=3 推到 n<=4\n"
TS = "2026-12-11T00:00:00+08:00"

#: 自动撤销那条路的脚本：报一条带界的支持性结论（与真机同一形状）。
PROBE_V1 = """
import json
print("REPRO_RESULT: " + json.dumps({
    "result": "supports",
    "evidence_kind": "cross_check",
    "observations": {"points": 3},
    "counterexample": None,
    "negation_kind": "not_proved",
    "bound": {"n": 3},
}))
"""
PROBE_V2 = PROBE_V1 + "\n# 2026-12-11：脚本改过（判据：改脚本要撤销老登记）\n"
CLAIM = "网格 n<=3 上 Spec K(m)=[-m,m]"
CLAIM_KEY = "SpecK(m)=[-m,m]"


def _store(root: pathlib.Path) -> Store:
    st = Store(root)
    st.init()
    return st


def _write_script(st: Store, body: str = SCRIPT_V1) -> str:
    path = pathlib.Path(st.root) / SCRIPT_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _add_row(st: Store, *, eid: str = "000001", code_hash: str) -> None:
    row = S.Experiment(
        experiment_id=eid, claim="夹具命题", claim_key="void-shape-fixture",
        method="numeric", result="inconclusive", evidence_kind="heuristic",
        negation_kind="not_proved", code_path=SCRIPT_REL, code_hash=code_hash,
        created_at=TS, created_by="agent-E",
    )
    with st.tx("experiments", actor="agent-E", note="fixture") as tx:
        tx.upsert("experiments", row.to_dict())


def _rows(st: Store) -> dict[str, dict]:
    return {str(r.get("experiment_id")): dict(r) for r in st.rows("experiments")}


def _agent(st: Store) -> AgentE:
    return AgentE(st, workspace_root=st.root)


def _reading_row(root: pathlib.Path, eid: str) -> dict:
    face = R.evidence_chain(root)
    assert face["experiments_tri"] == R.TRI_COMPUTED, face
    rows = {str(r.get("experiment_id")): r for r in face["experiments"]}
    return rows[eid]


def _assert_identity_cells(row: dict, *, code: str, task: str) -> None:
    """正控的本体：展示名照旧，身份两格 = 本趟的实例级绝对编码与台账号。"""
    assert row["voided_by"] == "agent-E", row
    assert row["voided_by_instance_code"] == code, row
    assert row["voided_by_task"] == task, row


# ---------------------------------------------------------------- a：专用写口
def test_a_the_dedicated_write_path_lands_the_voiders_identity(
        tmp_path: pathlib.Path) -> None:
    """a：专用写口一次落身份两格，读模型给出 recorded 与上屏词。"""
    st = _store(tmp_path / "ws")
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)

    with calling_as("t-void-a", "E"):
        got = _agent(st).void_experiment(
            "000001", "重复登记：同一脚本同一命题已重复登记")

    row = _rows(st)["000001"]
    _assert_identity_cells(row, code="t-void-a", task="t-void-a")
    assert got["voided_by_instance_code"] == "t-void-a", got
    assert got["voided_by_task"] == "t-void-a", got
    reading = _reading_row(st.root, "000001")
    assert reading["voided_by_instance_code_tri"] == "recorded", reading
    assert reading["voided_by_instance_code_word"] == "t-void-a", reading
    assert reading["voided_by_task_tri"] == "recorded", reading


# ---------------------------------------------------------------- b：自动撤销
def _run_twice(st: Store) -> tuple[dict, dict]:
    _write_script(st, PROBE_V1)
    first = e_form_gate_ok(AgentE(st, config={}, workspace_root=st.root)).run_experiment(
        CLAIM, CLAIM_KEY, SCRIPT_REL, method="numeric")
    _write_script(st, PROBE_V2)
    second = e_form_gate_ok(AgentE(st, config={}, workspace_root=st.root)).run_experiment(
        CLAIM, CLAIM_KEY, SCRIPT_REL, method="numeric")
    return first, second


def test_b_the_automatic_revocation_writes_the_same_two_cells(
        tmp_path: pathlib.Path) -> None:
    """b：改脚本自动撤销走同一份现算 ⇒ 身份两格与专用写口同形。"""
    st = _store(tmp_path / "ws")
    with calling_as("t-auto-b", "E"):
        first, _second = _run_twice(st)
    old = _rows(st)[str(first["experiment_id"])]
    assert old["status"] == S.EXPERIMENT_VOIDED == "voided", old
    _assert_identity_cells(old, code="t-auto-b", task="t-auto-b")
    reading = _reading_row(st.root, str(first["experiment_id"]))
    assert reading["voided_by_instance_code_tri"] == "recorded", reading


# ---------------------------------------------------------------- a2 / b2：反真空
def _patched_trail(drop: tuple[str, ...]):
    original = VX.void_trail_for

    def _patched(**kwargs) -> dict:
        trail = original(**kwargs)
        for name in drop:
            trail.pop(name, None)
        return trail

    return _patched


def test_a2_anti_vacuum_without_the_identity_cells_the_reading_names_it(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a2：摘掉身份两格 ⇒ 两格空；读模型必须点名（不许静默显示空串）。"""
    st = _store(tmp_path / "ws")
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)
    monkeypatch.setattr(VX, "void_trail_for",
                        _patched_trail(("voided_by_instance_code", "voided_by_task")))

    with calling_as("t-void-a2", "E"):
        _agent(st).void_experiment("000001", "重复登记：同一脚本同一命题已重复登记")

    row = _rows(st)["000001"]
    assert row.get("voided_by_instance_code", "") == "", row
    assert row.get("voided_by_task", "") == "", row
    with pytest.raises(AssertionError):
        _assert_identity_cells(row, code="t-void-a2", task="t-void-a2")
    # 读数点名：三态不是 recorded，且上屏词非空（页面写得出「未记」，不是空串）。
    reading = _reading_row(st.root, "000001")
    assert reading["voided_by_instance_code_tri"] in ("legacy", "not_recorded"), reading
    assert reading["voided_by_instance_code_word"], reading
    assert reading["voided_by_instance_code_word"] != "t-void-a2", reading


def test_b2_anti_vacuum_the_automatic_path_is_not_silent_either(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b2：自动撤销同样受这条判据约束（不是只钉专用写口）。"""
    st = _store(tmp_path / "ws")
    monkeypatch.setattr(VX, "void_trail_for",
                        _patched_trail(("voided_by_instance_code", "voided_by_task")))
    with calling_as("t-auto-b2", "E"):
        first, _second = _run_twice(st)
    old = _rows(st)[str(first["experiment_id"])]
    assert old["status"] == "voided", old
    assert old.get("voided_by_instance_code", "") == "", old
    with pytest.raises(AssertionError):
        _assert_identity_cells(old, code="t-auto-b2", task="t-auto-b2")
    reading = _reading_row(st.root, str(first["experiment_id"]))
    assert reading["voided_by_task_tri"] in ("legacy", "not_recorded"), reading
    assert reading["voided_by_task_word"], reading


# ---------------------------------------------------------------- c：人话格
def test_c_code_changed_keeps_the_human_sentence_in_its_own_cell(
        tmp_path: pathlib.Path) -> None:
    """c：canonical 串进 `void_reason`，模型那句人话进 `void_reason_note`。"""
    st = _store(tmp_path / "ws")
    old_hash = _write_script(st)
    _add_row(st, code_hash=old_hash)
    new_hash = _write_script(st, SCRIPT_V2)
    why = "脚本改了：界从 n<=3 推到 n<=4（原判据的 n<=3 已不成立）"

    with calling_as("t-void-c", "E"):
        got = _agent(st).void_experiment("000001", why)

    row = _rows(st)["000001"]
    assert row["void_reason"] == S.experiment_void_reason(
        code_hash_from=old_hash, code_hash_to=new_hash), row
    # 人话确实不在 canonical 串里：否则这一条分不清「另给一格」与「本来就一样」。
    assert why not in row["void_reason"], row
    assert row["void_reason_note"] == why, row
    assert got["void_reason_note"] == why, got


def test_c2_anti_vacuum_dropping_the_human_cell_refuses_the_write(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c2：人话格被摘掉 ⇒ 专用写口必须拒、行一格不动（不是静默丢）。"""
    st = _store(tmp_path / "ws")
    old_hash = _write_script(st)
    _add_row(st, code_hash=old_hash)
    _write_script(st, SCRIPT_V2)
    monkeypatch.setattr(VX, "void_trail_for",
                        _patched_trail(("void_reason_note",)))

    with calling_as("t-void-c2", "E"):
        with pytest.raises(VX.ExperimentError) as caught:
            _agent(st).void_experiment("000001", "脚本改了：界从 n<=3 推到 n<=4")
    assert "void_reason_note" in str(caught.value), caught.value
    row = _rows(st)["000001"]
    assert row["status"] == "active", row
    assert row["void_reason_note"] == "", row


# ---------------------------------------------------------------- d：老行与投影
def test_d_old_rows_read_in_and_the_projection_sees_the_three_cells(
        tmp_path: pathlib.Path) -> None:
    """d：没有这三格的老行读得进；`table.list` 字段投影看得见它们；错键仍拒。"""
    # 老行：盘上根本没有这三格（加列之前撤销的）。
    old_raw = {
        "experiment_id": "000009", "claim": "老命题", "claim_key": "old-key",
        "method": "numeric", "result": "inconclusive",
        "negation_kind": "not_proved", "status": "voided",
        "voided_by": "agent-E", "voided_at": TS,
        "void_reason": S.experiment_void_reason(code_hash_from="a" * 64,
                                                code_hash_to="b" * 64),
        "void_reason_code": S.VOID_REASON_CODE_CHANGED,
        "voided_code_to": "b" * 64, "code_hash": "a" * 64,
    }
    old = S.row_from_dict("experiments", old_raw)
    old.validate()
    assert old.void_reason_note == "" and old.voided_by_instance_code == "", old
    assert old.voided_by_task == "", old
    assert S.SCHEMA_VERSION == 2, "这一批只加可空列，不许抬 schema 版本"

    # 正控：新写的两行 —— 专用写口落的行，投影能看见身份两格与人话格。
    st = _store(tmp_path / "ws")
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)
    with calling_as("t-void-d", "E"):
        _agent(st).void_experiment("000001", "重复登记：同一脚本已重复登记")
    reg = build_registry(store=st, workspace_root=st.root).registry
    with calling_as("t-void-d", "E"):
        got = reg.call("table.list", role="E", table="experiments",
                       fields=["experiment_id", "voided_by",
                               "voided_by_instance_code", "voided_by_task",
                               "void_reason_note"])
        bad = reg.call("table.list", role="E", table="experiments",
                       fields=["voided_by_instance_code_nope"])
    assert got.ok, got.error
    assert got.data["returned"] == 1, got.data
    row = got.data["rows"][0]
    assert set(row) == {"experiment_id", "voided_by", "voided_by_instance_code",
                        "voided_by_task", "void_reason_note"}, row
    assert row["voided_by_instance_code"] == "t-void-d", row
    assert row["voided_by_task"] == "t-void-d", row
    assert row["void_reason_note"] == "重复登记：同一脚本已重复登记", row
    # 负控：投影名字判据仍会拒（不是"什么都收"）。
    assert not bad.ok, bad
    assert "voided_by_instance_code_nope" in str(bad.error), bad.error
