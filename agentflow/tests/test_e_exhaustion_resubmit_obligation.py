# -*- coding: utf-8 -*-
"""E 穷举报告的「改稿复送」义务判据（`e-resubmit@<实验号>@<报告 sha>`）。

核心读数（2026-12-15 取证，`temp/e-exhaustive-not-finished/REPORT.md`）：

- V 的两条穷举分支此前都不调 `obligations.record_verdict` ⇒ 负判不开任何义务；
- 未在册 E 的 pending 行 `statement_id=""` ⇒ `obligations._label_of` 读不出标签，
  即使调了义务层也开不出键；
- 因此盘上 15 条 `v-resubmit@` 全是 B/M、10 条 `fix-defect@` 全是 F/B/M，没有一条 E。

这一组守四件事：label 不依赖命题号；负判开 E 义务且收件人是 E；正判/没判过不开；
摘掉 V 两条分支的义务调用 ⇒ 正控变红。
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from test_t3_backing_requires_a_third_party_signature import (  # noqa: E402
    DEFECTIVE_PROBE,
    EXHAUSTIVE_PROBE,
    _e_manuscript,
    _file_conjecture,
    _v,
    _world,
)
from agentflow import exhaustionreport as ER  # noqa: E402
from agentflow import numericproof as NP  # noqa: E402
from agentflow import obligations as OBL  # noqa: E402
from agentflow import settings as SET  # noqa: E402
from agentflow.conductor import Conductor  # noqa: E402
from agentflow.tools.conductor_tools import conductor_for, reset_cache  # noqa: E402

pytestmark = pytest.mark.usefixtures("signed_v_handoffs")

EID = "000032"
REPORT_SHA = "9d292f46153498c23834ab98ca7b12fe9cb9df68431cd93bf829b03a22363c79"
REPORT_PATH = f"out/experiments/{EID}/exhaustion.md"
TS = "2026-12-15T20:00:00+08:00"


@pytest.fixture(autouse=True)
def _lean_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """真 E 跑穷举 → 真 V 会审：显式钉 Lean 档，退出时还原。"""
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")


def _e_task(cond, *, instance: str = "E1") -> str:
    return Conductor._write_new_row(cond, {
        "task_id": "", "role": "E", "action": "", "called_by": "M",
        "parent_task_id": None, "depth": 1,
        "input_key": f"@t:E:{instance}:{TS}",
        "status": "running", "outcome": None, "refusal_reason": None,
        "instance": instance, "detail": "夹具：E 台账号",
        "error": None, "started_at": TS, "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:e-resubmit")


def _world_with_e(tmp_path: pathlib.Path, *, probe: str, registered: bool) -> dict:
    """真 E 跑一行（负判样本 / 正判样本），再挂一个在飞的 E1 台账号。"""
    reset_cache()
    st, row = _world(tmp_path, probe=probe)
    eid = str(row.get("experiment_id") or "")
    column = NP.proof_column(row)
    filed = _file_conjecture(st, column) if registered else {}
    sid = str(filed.get("stmt_id") or "")
    manuscript = _e_manuscript(st, row, column)
    cond = conductor_for(st)
    task_id = _e_task(cond)
    fresh = [dict(r) for r in st.rows("experiments")
             if str(r.get("experiment_id") or "") == eid][0]
    fresh["owner_instance"] = "E1"
    fresh["owner_task"] = task_id
    with st.tx("experiments", actor="test", note="probe:e-resubmit") as tx:
        tx.upsert("experiments", fresh, note="fixture: E1 owner")
    return {"store": st, "row": fresh, "eid": eid, "column": column,
            "sid": sid, "manuscript": manuscript, "task_id": task_id,
            "v": _v(st), "cond": cond}


def _duties(st) -> list[dict]:
    return [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.EXHAUSTION_RESUBMIT_PREFIX)]


def _assert_negative_opens(env: dict) -> dict:
    """① 正控：V 判「有毛病」⇒ 开一条给 E 的复送义务（收件人 = E）。"""
    got = env["v"].verify_proof(env["sid"], proof_text=env["column"],
                                proof_manuscript=env["manuscript"])
    assert got.get("verdict") == ER.VERDICT_BAD, got
    items = _duties(env["store"])
    assert len(items) == 1, items
    item = items[0]
    sha = env["row"]["observations"]["exhaustion_report"]["sha256"]
    assert item["input_key"] == OBL.exhaustion_resubmit_key(env["eid"], sha), item
    assert item["role"] == "E", item
    assert item["expects"] == "work", item
    assert item["item_state"] == "queued", item
    assert item["instance"] == "E1", item
    assert item["parent_task_id"] == env["task_id"], item
    return item


def _relink_fixed_report(env: dict) -> None:
    """E 改完报告后的盘上事实：报告换 sha，行上重落 sha/bytes（模拟合法重落）。"""
    path = pathlib.Path(env["store"].root) / (
        env["row"]["observations"]["exhaustion_report"]["path"])
    text = path.read_text(encoding="utf-8")
    fixed = text.replace(
        "边界：n=9 是上界侧的全部",
        "边界：n=9 是上界侧的全部；代码里的 visited 访问集用于去重："
        "每个分支只处理一次，不丢解")
    assert fixed != text
    path.write_text(fixed, encoding="utf-8")
    payload = path.read_bytes()
    facts = dict(env["row"]["observations"]["exhaustion_report"])
    blocks, missing = ER.blocks_of(fixed)
    facts.update(bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
                 blocks=blocks, missing=missing, ok=True, problems=[])
    fresh = [dict(r) for r in env["store"].rows("experiments")
             if str(r.get("experiment_id") or "") == env["eid"]][0]
    obs = dict(fresh.get("observations") or {})
    obs["exhaustion_report"] = facts
    fresh["observations"] = obs
    with env["store"].tx("experiments", actor="test", note="probe:relink") as tx:
        tx.upsert("experiments", fresh, note="fixture: relink report")
    env["row"] = fresh


# ---------------------------------------------------------------- label


def test_label_of_uses_the_experiment_and_report_sha_when_statement_id_is_empty() -> None:
    """未在册 E 的 pending 行没有命题号 ⇒ 标签仍用实验号 + 报告 sha 出得来。"""
    row = {
        "statement_id": "", "stmt_id": "", "verification_id": "u-000270",
        "object_path": REPORT_PATH, "object_sha256": REPORT_SHA,
    }
    label, vid = OBL._label_of(row)
    assert label == f"exp:{EID}@{REPORT_SHA}", label
    assert vid == "u-000270", vid


def test_label_of_still_requires_an_identity_and_never_guesses_for_other_rows() -> None:
    """负控：非穷举报告且无命题号 ⇒ 空标签；穷举报告缺 sha ⇒ 空标签（不猜）。"""
    assert OBL._label_of({
        "statement_id": "", "verification_id": "u-000001",
        "object_path": "manuscripts/F/f-proof-000001.md",
        "object_sha256": "a" * 64,
    }) == ("", "")
    assert OBL._label_of({
        "statement_id": "", "verification_id": "u-000002",
        "object_path": REPORT_PATH, "object_sha256": "",
    }) == ("", "")
    # 已注册的命题仍按旧口径（用命题号，不拿对象地址冒充）。
    label, vid = OBL._label_of({
        "stmt_id": "000123", "proof_no": 2, "verification_id": "v-000004",
        "object_path": REPORT_PATH, "object_sha256": REPORT_SHA,
    })
    assert (label, vid) == ("000123#p2", "v-000004")


# ---------------------------------------------------------------- ① 正控


@pytest.mark.parametrize("registered", [True, False])
def test_a_negative_verdict_opens_an_e_resubmit_duty(tmp_path, registered: bool) -> None:
    """① 两条穷举分支（在册 / 未在册）判「有毛病」都开 E 的改稿复送义务。"""
    env = _world_with_e(tmp_path, probe=DEFECTIVE_PROBE, registered=registered)
    _assert_negative_opens(env)


@pytest.mark.parametrize("registered", [True, False])
def test_a_clean_verdict_after_the_fix_closes_the_duty(tmp_path, registered: bool) -> None:
    """① 后半：E 改完报告（行重落）后 V 复审判「成立」⇒ 义务自动收口。"""
    env = _world_with_e(tmp_path, probe=DEFECTIVE_PROBE, registered=registered)
    _assert_negative_opens(env)
    _relink_fixed_report(env)
    got = env["v"].verify_proof(env["sid"], proof_text=env["column"],
                                proof_manuscript=env["manuscript"])
    assert got.get("verdict") == ER.VERDICT_OK, got
    items = _duties(env["store"])
    assert items and all(str(i.get("item_state") or "") == "done" for i in items), items
    assert all(str(i.get("item_close") or "") == "completed" for i in items), items
    assert NP.exhaustion_backing(env["row"], root=env["store"].root,
                                 statements=env["store"].rows("statements")
                                 )["state"] == NP.EXHAUSTION_BACKING_SIGNED


# ---------------------------------------------------------------- ② 负控


@pytest.mark.parametrize("registered", [True, False])
def test_a_clean_verdict_opens_no_duty(tmp_path, registered: bool) -> None:
    """② 负控：V 判「成立」⇒ 不开义务。"""
    env = _world_with_e(tmp_path, probe=EXHAUSTIVE_PROBE, registered=registered)
    got = env["v"].verify_proof(env["sid"], proof_text=env["column"],
                                proof_manuscript=env["manuscript"])
    assert got.get("verdict") == ER.VERDICT_OK, got
    assert _duties(env["store"]) == []


def test_never_reviewed_opens_no_duty_even_after_the_sweep(tmp_path) -> None:
    """② 负控：没判过 ⇒ sweep 也不开（不是「读不出来」就开一条）。"""
    env = _world_with_e(tmp_path, probe=EXHAUSTIVE_PROBE, registered=False)
    out = OBL.sweep_exhaustion_resubmits(store=env["store"], root=env["store"].root)
    assert out.get("checked") is True, out
    assert out.get("opened") == [], out
    assert _duties(env["store"]) == []


def test_sweep_opens_a_missing_duty_for_a_negative_verdict(tmp_path,
                                                           monkeypatch) -> None:
    """sweep（收工对账）：负判已经落在台账上、板上却没有义务 ⇒ 补开。"""
    from agentflow.agent_v import AgentV

    env = _world_with_e(tmp_path, probe=DEFECTIVE_PROBE, registered=False)
    monkeypatch.setattr(AgentV, "_record_obligations",
                        lambda self, row: {"checked": True, "state": "",
                                           "reason": "打桩：这趟不落义务"})
    got = env["v"].verify_proof(env["sid"], proof_text=env["column"],
                                proof_manuscript=env["manuscript"])
    assert got.get("verdict") == ER.VERDICT_BAD, got
    assert _duties(env["store"]) == []
    out = OBL.sweep_exhaustion_resubmits(store=env["store"], root=env["store"].root)
    assert out.get("checked") is True, out
    assert len(out.get("opened") or []) == 1, out
    assert len(_duties(env["store"])) == 1


# ---------------------------------------------------------------- ③ 反真空


@pytest.mark.parametrize("registered", [True, False])
def test_dropping_record_obligations_makes_the_negative_control_red(
        tmp_path, monkeypatch: pytest.MonkeyPatch, registered: bool) -> None:
    """③ 反真空：把 `_record_obligations` 打桩成空转 ⇒ ① 必须变红（两条分支）。"""
    from agentflow.agent_v import AgentV

    monkeypatch.setattr(
        AgentV, "_record_obligations",
        lambda self, row: {"checked": True, "state": "", "reason": "打桩：摘掉义务"})
    env = _world_with_e(tmp_path, probe=DEFECTIVE_PROBE, registered=registered)
    with pytest.raises(AssertionError):
        _assert_negative_opens(env)

