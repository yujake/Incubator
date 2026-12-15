# -*- coding: utf-8 -*-
"""判据：修复命令的「重审/改判」必须落在 V 台账上（不许判了但盘上没有）。

2026-12-15 真机 `projects/my-research-4`：
- `repair --restore-defective-exhaustion` 内部重审把 25 条判「成立」，但只改了
  `evidence_kind`，没写任何 V 台账行（12-15 新增 verification 行 = 0）；
- `exhaustion_backing` 仍读旧负判 ⇒ 25 条仍读 defective。

这一组钉四件事：restore 正控把重审判定落成带 provenance 的 V 行；已是 proof
但缺 V 行的行也补落；restore 仍判有毛病的不补签；downgrade 同样先跑修复后会审，
假阳不再降档并落成立行，真问题降档也落一条带 provenance 的判词行。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import defectiveexhaustionrepair as DER
from agentflow import numericproof as NP
from agentflow import settings as SET
from agentflow import verifications as VR

from test_repair_restore_misjudged_exhaustion import (  # noqa: E402
    BAD_PROBE,
    FP_PROBE,
    _downgraded,
    _row,
)
from test_repair_downgrade_defective_exhaustion import _defective_old_row  # noqa: E402
from test_t3_backing_requires_a_third_party_signature import (  # noqa: E402
    _e_manuscript,
    _world,
)

pytestmark = pytest.mark.usefixtures("signed_v_handoffs")


@pytest.fixture(autouse=True)
def _lean_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")


def _provenance_rows(root) -> list[dict]:
    rows, _problems = VR.pending_rows(root)
    return [dict(r) for r in rows if isinstance(r.get("provenance"), dict)]


def test_restore_lands_the_review_verdict_as_a_v_row_with_provenance(tmp_path) -> None:
    """① 正控：重审判成立 ⇒ V 的 pending 台账多一行，带命令 / 判据 / 原判词行。"""
    st, row = _downgraded(tmp_path, probe=FP_PROBE)
    eid = str(row.get("experiment_id"))
    out = DER.repair_restore_defective_exhaustion(st.root, st, apply=True)
    assert out.get("applied") is True and out.get("problems") == [], out
    assert out.get("landed") == [eid], out
    fresh = _row(st, eid)
    assert fresh.get("evidence_kind") == "proof", fresh
    got = NP.exhaustion_backing(fresh, root=st.root, statements=st.rows("statements"))
    assert got["state"] == NP.EXHAUSTION_BACKING_SIGNED, got
    provs = _provenance_rows(st.root)
    assert len(provs) == 1, provs
    prov = provs[0]["provenance"]
    assert prov.get("command") == DER._RESTORE_COMMAND, prov
    assert prov.get("criterion") == "exhaustionreport.review", prov
    assert str(prov.get("prior_verification") or "").endswith("#u-000001"), prov
    assert str(provs[0].get("object_sha256") or "") == str(
        fresh["observations"]["exhaustion_report"]["sha256"]), provs[0]


def test_restore_backfills_a_v_row_for_an_already_proof_row(tmp_path) -> None:
    """① 后半（对应真机 25 条）：已是 proof、复审已判成立但 V 台账上没有那一行 ⇒ 补落。"""
    st, row = _downgraded(tmp_path, probe=FP_PROBE)
    eid = str(row.get("experiment_id"))
    obs = dict(row.get("observations") or {})
    trail = dict(obs.get("evidence_downgrade") or {})
    trail["restored"] = {
        "command": DER._RESTORE_COMMAND, "from": "cross_check", "to": "proof",
        "review_verdict": "成立", "verification": trail.get("verification"),
    }
    obs["evidence_downgrade"] = trail
    new = dict(row, evidence_kind="proof", observations=obs)
    with st.tx("experiments", actor="test", note="probe:already-proof") as tx:
        tx.upsert("experiments", new, note="fixture: already proof")
    dry = DER.repair_restore_defective_exhaustion(st.root, st, apply=False)
    assert dry.get("changes") == 1 and [x["id"] for x in dry.get("land") or []] == [eid], dry
    done = DER.repair_restore_defective_exhaustion(st.root, st, apply=True)
    assert done.get("applied") is True and done.get("landed") == [eid], done
    fresh = _row(st, eid)
    got = NP.exhaustion_backing(fresh, root=st.root, statements=st.rows("statements"))
    assert got["state"] == NP.EXHAUSTION_BACKING_SIGNED, got
    again = DER.repair_restore_defective_exhaustion(st.root, st, apply=True)
    assert again.get("applied") is False and again.get("changes") == 0, again
    assert [x["id"] for x in again.get("already") or []] == [eid], again


def test_restore_keeps_still_defective_and_does_not_sign_it(tmp_path) -> None:
    """② 负控：重审仍判有毛病 ⇒ 不恢复、不落「成立」行。"""
    st, row = _downgraded(tmp_path, probe=BAD_PROBE)
    eid = str(row.get("experiment_id"))
    out = DER.repair_restore_defective_exhaustion(st.root, st, apply=True)
    assert out.get("applied") is False and out.get("changes") == 0, out
    assert not _provenance_rows(st.root), _provenance_rows(st.root)
    assert _row(st, eid).get("evidence_kind") == "cross_check"


def test_downgrade_reruns_the_review_and_does_not_downgrade_a_false_positive(tmp_path) -> None:
    """③ downgrade 同一口径：旧台账说有毛病、修复后会审说成立 ⇒ 不降档，落成立行。"""
    st, row = _world(tmp_path, probe=FP_PROBE)
    eid = str(row.get("experiment_id"))
    column = NP.proof_column(row)
    manuscript = _e_manuscript(st, row, column)
    facts = row["observations"]["exhaustion_report"]
    VR.record_pending_sign(
        st.root, proof_text=column,
        verdict={"verdict": "有毛病", "defect_step": 3,
                 "why": "旧机械会审的假阳性"},
        manuscript=manuscript, object_sha256=str(facts["sha256"]),
        object_path=str(facts["path"]),
        secretary_judge={"checked": True, "axis": "fault", "decision": "有毛病",
                         "reason": "夹具：旧负判", "basis": ["exhaustion_report=有毛病"],
                         "source": "exhaustion_report", "defect_step": 3})
    out = DER.repair_defective_exhaustion(st.root, st, apply=True)
    assert out.get("downgrade") == [], out
    assert [x["id"] for x in out.get("land") or []] == [eid], out
    assert out.get("landed") == [eid], out
    fresh = _row(st, eid)
    assert fresh.get("evidence_kind") == "proof", fresh
    got = NP.exhaustion_backing(fresh, root=st.root, statements=st.rows("statements"))
    assert got["state"] == NP.EXHAUSTION_BACKING_SIGNED, got
    provs = _provenance_rows(st.root)
    assert any(p["provenance"].get("command") == DER._DOWNGRADE_COMMAND
               and p["verdict"] == "成立" for p in provs), provs


def test_downgrade_writes_its_negative_verdict_as_a_traceable_v_row(tmp_path) -> None:
    """③ 后半：真问题（重审仍有毛病）降档也把这次判词落成带 provenance 的 V 行。"""
    st, row = _defective_old_row(tmp_path)
    eid = str(row.get("experiment_id"))
    out = DER.repair_defective_exhaustion(st.root, st, apply=True)
    assert out.get("applied") is True and out.get("problems") == [], out
    assert [x["id"] for x in out.get("downgrade") or []] == [eid], out
    assert out.get("landed") == [eid], out
    provs = _provenance_rows(st.root)
    assert any(p["provenance"].get("command") == DER._DOWNGRADE_COMMAND
               and p["provenance"].get("criterion") == "exhaustionreport.review"
               and p["verdict"] == "有毛病" for p in provs), provs
    fresh = _row(st, eid)
    trail = (fresh.get("observations") or {}).get("evidence_downgrade") or {}
    assert str(trail.get("verification") or "").endswith(
        str((out["downgrade"][0]).get("verification") or "").rsplit("#", 1)[-1]), trail
