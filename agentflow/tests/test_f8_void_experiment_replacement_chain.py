# -*- coding: utf-8 -*-
"""判据：E 撤销实验时给了替代行，就要落一条结构化「被谁取代」链（F8，2026-12-23）。

## 现场（triangle，02:05）

E 走 `verify.void_experiment(no_longer_needed, replaced_by_experiment_id=000009/000008)`
作废 exp:000004/000006：五格与 `void_reason` 人话都在，但行上没有机器可读的「被谁取代」——
`schema.Experiment` 没有这一列，`void_experiment` 只用替代行算 `voided_code_to`。
于是任何审计 / 读侧都只能从一句人话里猜。

## 修法

`void_experiment` 在给出 `replaced_by_experiment_id` 时往
`observations.evidence_supersession` 落
`{replaced_by_experiment_id, at, by, reason_code, why[, by_instance_code, by_task]}`，
与五格同一笔事务（不新开 schema 列，旧行没有这一格照样合法）。
`verify.list_experiments` 把链读出来（`replaced_by_experiment_id` + `evidence_supersession`）。

## 这一组（正控 + 负控）

| # | 判据 | 负控 / 反真空 |
|---|---|---|
| a | 给替代行 ⇒ 链落库、at/by 与撤销留痕同源、`voided_code_to` 取替代行 sha；重开 Store 仍在、schema 过；读侧看得到 | 旧 `observations` 键不许被覆盖 |
| b | 不给替代行 ⇒ 不写链、读侧空串 + `{}` | 旧行没有这一格读得进 |
| c | 未知 / 自己 / 无 code_hash 的目标受控拒，行一格不动 | 工具面折成 `void_refused` |
| d | 反真空：把链的现算摘空 ⇒ 专用写口必须拒、行不许动 | 正控在同一夹具上是绿的 |
"""
from __future__ import annotations

import hashlib
import pathlib
import sys
from typing import Any

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import schema as S  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.agent_e import void_experiment as VX  # noqa: E402
from agentflow.conductor import calling_as  # noqa: E402
from agentflow.store import Store  # noqa: E402
from agentflow.tools import build_registry  # noqa: E402
from agentflow.tools import verify_tools as VT  # noqa: E402

OLD_REL = "code/exp/void_chain_old.py"
NEW_REL = "code/exp/void_chain_new.py"
TS = "2026-12-23T00:00:00+08:00"
KEY = "void-chain-fixture"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _write_script(st: Store, rel: str, body: str) -> str:
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _add_row(st: Store, eid: str, code_path: str | None, code_hash: str) -> None:
    row = S.Experiment(
        experiment_id=eid, claim="夹具命题", claim_key=KEY,
        method="numeric", result="inconclusive", evidence_kind="heuristic",
        negation_kind="not_proved", code_path=code_path, code_hash=code_hash,
        created_at=TS, created_by="agent-E",
    )
    with st.tx("experiments", actor="agent-E", note="fixture") as tx:
        tx.upsert("experiments", row.to_dict())


def _rows(st: Store) -> dict[str, dict]:
    return {str(r.get("experiment_id")): dict(r) for r in st.rows("experiments")}


def _agent(st: Store) -> AgentE:
    return AgentE(st, workspace_root=st.root)


def _registry(st: Store):
    return build_registry(store=st, workspace_root=st.root).registry


def _call(reg, name: str, **params: Any):
    with calling_as("t-f8", "E"):
        return reg.call(name, role="E", **params)


def _sentinel(st: Store, eid: str) -> None:
    """在旧行上放一个已有观测键：写链必须是合并不是覆盖。"""
    row = _rows(st)[eid]
    obs = dict(row.get("observations") or {})
    obs["sentinel"] = {"keep": True}
    row["observations"] = obs
    with st.tx("experiments", actor="test", note="fixture:sentinel") as tx:
        tx.upsert("experiments", row, note="fixture:sentinel")


def _fixture(tmp_path: pathlib.Path) -> tuple[Store, str, str]:
    st = _store(tmp_path)
    old_hash = _write_script(st, OLD_REL, "print('old')\n")
    new_hash = _write_script(st, NEW_REL, "print('new')\n")
    _add_row(st, "000001", OLD_REL, old_hash)
    _add_row(st, "000002", NEW_REL, new_hash)
    return st, old_hash, new_hash


# ---------------------------------------------------------------- a：给替代行
def test_a_void_with_replacement_writes_the_chain_and_survives_reload(
        tmp_path: pathlib.Path) -> None:
    """a：给替代行 ⇒ 链落库（at/by 与撤销五格同源）、重开 Store 仍在、读侧看得到。"""
    st, _old_hash, new_hash = _fixture(tmp_path)
    _sentinel(st, "000001")
    reg = _registry(st)
    why = "被 exp:000002 取代：同一 claim 的新行已签"
    got = _call(reg, "verify.void_experiment", experiment_id="000001", why=why,
                reason_code=S.VOID_REASON_CODE_SUPERSEDED,
                replaced_by_experiment_id="000002")
    assert got.ok, got.error

    saved = _rows(st)["000001"]
    assert saved["status"] == S.EXPERIMENT_VOIDED, saved
    assert saved["voided_code_to"] == new_hash, saved
    chain = saved["observations"][VX.SUPERSESSION_KEY]
    assert chain["replaced_by_experiment_id"] == "000002", chain
    assert chain["at"] == saved["voided_at"] and str(chain["at"]).strip(), chain
    assert chain["by"] == saved["voided_by"] and str(chain["by"]).strip(), chain
    assert chain["reason_code"] == S.VOID_REASON_CODE_SUPERSEDED, chain
    assert chain["why"] == why, chain
    assert chain["by_instance_code"] == "t-f8", chain
    assert chain["by_task"] == "t-f8", chain
    # 既有 observations 原样保留（写链是合并）
    assert saved["observations"]["sentinel"] == {"keep": True}, saved["observations"]
    # 写口回执仍是原来的键集（这一改不扩 `returns=`，不牵动工具面快照）；
    # 链从读侧（`verify.list_experiments`）与行上读回来。
    assert "evidence_supersession" not in got.data, sorted(got.data)
    # 落盘事实：重开 Store 仍在，整表仍过 schema（没有新列、旧行照读）
    fresh = Store(st.root)
    again = _rows(fresh)["000001"]
    assert again["observations"][VX.SUPERSESSION_KEY] == chain, again["observations"]
    S.validate_table("experiments", {"schema_version": S.SCHEMA_VERSION,
                                     "rows": fresh.rows("experiments")})

    # 读侧：verify.list_experiments 给出链；没被取代的那一行是空链（不是借来的）
    listed = _call(reg, "verify.list_experiments")
    assert listed.ok, listed.error
    by_id = {e["experiment_id"]: e for e in listed.data["experiments"]}
    assert by_id["000001"]["replaced_by_experiment_id"] == "000002", by_id["000001"]
    assert by_id["000001"]["evidence_supersession"] == chain, by_id["000001"]
    assert by_id["000002"]["replaced_by_experiment_id"] == "", by_id["000002"]
    assert by_id["000002"]["evidence_supersession"] == {}, by_id["000002"]


# ---------------------------------------------------------------- b：不给替代行
def test_b_without_replacement_no_chain_is_fabricated(tmp_path: pathlib.Path) -> None:
    """b：没给替代行 ⇒ 不写链；读侧给空串 + `{}`；旧行读得进。"""
    st = _store(tmp_path)
    old_hash = _write_script(st, OLD_REL, "print('old')\n")
    _add_row(st, "000001", OLD_REL, old_hash)
    _sentinel(st, "000001")
    got = _agent(st).void_experiment(
        "000001", "结果没错但不再需要", reason_code=S.VOID_REASON_CODE_NO_LONGER_NEEDED)
    assert got["status"] == S.EXPERIMENT_VOIDED, got
    saved = _rows(st)["000001"]
    assert VX.SUPERSESSION_KEY not in saved["observations"], saved["observations"]
    assert VX.supersession_of(saved) == {}, saved
    assert saved["observations"]["sentinel"] == {"keep": True}, saved["observations"]
    assert saved["voided_code_to"] == old_hash, saved

    listed = VT.list_experiments(st, all_instances=True)
    row = listed["experiments"][0]
    assert row["replaced_by_experiment_id"] == "", row
    assert row["evidence_supersession"] == {}, row


# ---------------------------------------------------------------- c：非法目标
def test_c_invalid_replacement_targets_are_refused_and_the_row_is_untouched(
        tmp_path: pathlib.Path) -> None:
    """c：未知 / 自己 / 无 code_hash 的目标按既有契约受控拒；行一格不动。"""
    st, _old_hash, _new_hash = _fixture(tmp_path)
    # 第三条：有这一行，但没有 code_hash（非 code_changed 档取不到 64 位 sha）
    _add_row(st, "000003", None, "")
    before = _rows(st)["000001"]

    with pytest.raises(VX.ExperimentError) as caught:
        _agent(st).void_experiment("000001", "被替代", reason_code="superseded",
                                   replaced_by_experiment_id="999999")
    assert "在 experiments 里找不到" in str(caught.value), caught.value

    with pytest.raises(VX.ExperimentError) as caught2:
        _agent(st).void_experiment("000001", "被替代", reason_code="superseded",
                                   replaced_by_experiment_id="000001")
    assert "自己" in str(caught2.value), caught2.value

    with pytest.raises(VX.ExperimentError) as caught3:
        _agent(st).void_experiment("000001", "被替代", reason_code="superseded",
                                   replaced_by_experiment_id="000003")
    assert "code_hash" in str(caught3.value), caught3.value

    after = _rows(st)["000001"]
    assert after == before, (after, before)
    assert after["status"] == S.EXPERIMENT_ACTIVE, after
    assert after["voided_by"] == "" and after["voided_at"] == "", after
    assert VX.SUPERSESSION_KEY not in (after.get("observations") or {}), after

    # 工具面：同一条受控拒折成 void_refused（不是 unexpected），行仍不动
    reg = _registry(st)
    bad = _call(reg, "verify.void_experiment", experiment_id="000001",
                why="被替代", reason_code="superseded",
                replaced_by_experiment_id="999999")
    assert not bad.ok, bad
    assert "找不到" in str(bad.error), bad.error
    assert _rows(st)["000001"] == before, _rows(st)["000001"]


# ---------------------------------------------------------------- d：反真空
def test_d_anti_vacuum_without_the_computed_chain_the_write_must_refuse(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """d：把链的现算摘成空 ⇒ 专用写口必须拒、行一格不动（正控是绿的）。"""
    # 正控：不打桩时，同一夹具落链
    st0, _old0, _new0 = _fixture(tmp_path / "ok")
    _agent(st0).void_experiment("000001", "被替代", reason_code="superseded",
                                replaced_by_experiment_id="000002")
    assert VX.supersession_of(_rows(st0)["000001"])["replaced_by_experiment_id"] == "000002"

    st, _old, _new = _fixture(tmp_path / "stub")
    monkeypatch.setattr(VX, "supersession_for", lambda **_kw: {})
    with pytest.raises(VX.ExperimentError) as caught:
        _agent(st).void_experiment("000001", "被替代", reason_code="superseded",
                                   replaced_by_experiment_id="000002")
    assert "取代" in str(caught.value) and "不落库" in str(caught.value), caught.value
    row = _rows(st)["000001"]
    assert row["status"] == S.EXPERIMENT_ACTIVE, row
    assert row["voided_by"] == "" and row["voided_at"] == "", row
    assert VX.SUPERSESSION_KEY not in (row.get("observations") or {}), row
