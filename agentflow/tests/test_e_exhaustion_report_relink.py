# -*- coding: utf-8 -*-
"""判据：E 改报告后的「重落行」正路（repair --relink-exhaustion-report）。

2026-12-15 真机现场：E 改 `out/experiments/<号>/exhaustion.md` 后，旧行没有
`owner_instance_code` ⇒ E 的 `table.update` / `void_experiment` 一律受控拒；
`exhaustion_backing` 又严格比行上记录 sha 与盘上 sha ⇒ 报告一改，旧签就变 stale。
这一组守：重落只碰「E 穷举族 + 记在册报告 sha 上有 V 负判 + 盘上已换版」的行；
重落不改签名（没有新 V 成立签仍不 signed）；没有 V 负判 / 已判成立的行受控拒；
写前快照、写后回读、留痕、幂等。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import defectiveexhaustionrepair as DER
from agentflow import numericproof as NP
from agentflow import settings as SET
from agentflow import verifications as VR

from test_repair_restore_misjudged_exhaustion import FP_PROBE  # noqa: E402
from test_t3_backing_requires_a_third_party_signature import (  # noqa: E402
    EXHAUSTIVE_PROBE,
    _e_manuscript,
    _v,
    _world,
)

pytestmark = pytest.mark.usefixtures("signed_v_handoffs")


@pytest.fixture(autouse=True)
def _lean_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")


def _row(st, eid: str) -> dict:
    return [dict(r) for r in st.rows("experiments")
            if str(r.get("experiment_id") or "") == eid][0]


def _report_path(st, row) -> pathlib.Path:
    return pathlib.Path(st.root) / row["observations"]["exhaustion_report"]["path"]


def _append_comment(st, row) -> None:
    path = _report_path(st, row)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n<!-- E 改过：补了一段读数 -->\n")


def _negative_row(st, row, *, manuscript: str, column: str) -> dict:
    facts = row["observations"]["exhaustion_report"]
    return VR.record_pending_sign(
        st.root, proof_text=column,
        verdict={"verdict": "有毛病", "defect_step": 3,
                 "why": "旧机械会审的假阳性"},
        manuscript=manuscript, object_sha256=str(facts["sha256"]),
        object_path=str(facts["path"]),
        secretary_judge={"checked": True, "axis": "fault", "decision": "有毛病",
                         "reason": "夹具：旧负判", "basis": ["exhaustion_report=有毛病"],
                         "source": "exhaustion_report", "defect_step": 3})


def test_relink_updates_the_binding_and_keeps_signing_state_honest(tmp_path) -> None:
    """① 正控：E 改报告 + V 旧负判 ⇒ 重落 sha/bytes；没有新签仍是 stale。"""
    st, row = _world(tmp_path, probe=FP_PROBE)
    eid = str(row.get("experiment_id"))
    column = NP.proof_column(row)
    manuscript = _e_manuscript(st, row, column)
    _negative_row(st, row, manuscript=manuscript, column=column)
    _append_comment(st, row)
    disk_sha = hashlib.sha256(_report_path(st, row).read_bytes()).hexdigest()

    dry = DER.repair_relink_exhaustion_report(st.root, st, apply=False)
    assert dry.get("checked") is True and dry.get("changes") == 1, dry
    assert [x["id"] for x in dry.get("relink") or []] == [eid], dry
    assert _row(st, eid)["observations"]["exhaustion_report"]["sha256"] != disk_sha

    done = DER.repair_relink_exhaustion_report(st.root, st, apply=True)
    assert done.get("applied") is True and done.get("problems") == [], done
    assert done.get("written") == [eid], done
    fresh = _row(st, eid)
    facts = fresh["observations"]["exhaustion_report"]
    assert facts["sha256"] == disk_sha, facts
    assert int(facts["bytes"]) == _report_path(st, fresh).stat().st_size, facts
    trail = fresh["observations"].get("exhaustion_report_relink") or {}
    assert trail.get("command") == DER._RELINK_COMMAND, trail
    assert trail.get("verification"), trail
    got = NP.exhaustion_backing(fresh, root=st.root, statements=st.rows("statements"))
    assert got["state"] == NP.EXHAUSTION_BACKING_STALE, got
    entry = json.loads((pathlib.Path(st.root) / done["ledger"]).read_text(
        encoding="utf-8").splitlines()[-1])
    assert entry["relinked"][0]["id"] == eid, entry

    # 重落之后 V 对当前报告判「成立」⇒ 才变 signed（重落本身不补签）。
    signed = _v(st).verify_proof("", proof_text=column, proof_manuscript=manuscript)
    assert signed.get("verdict") == "成立", signed
    got2 = NP.exhaustion_backing(_row(st, eid), root=st.root,
                                 statements=st.rows("statements"))
    assert got2["state"] == NP.EXHAUSTION_BACKING_SIGNED, got2


def test_relink_is_idempotent(tmp_path) -> None:
    """① 幂等：再跑一次不重落、不写盘。"""
    st, row = _world(tmp_path, probe=FP_PROBE)
    eid = str(row.get("experiment_id"))
    column = NP.proof_column(row)
    manuscript = _e_manuscript(st, row, column)
    _negative_row(st, row, manuscript=manuscript, column=column)
    _append_comment(st, row)
    assert DER.repair_relink_exhaustion_report(st.root, st, apply=True).get("applied")
    settled = (pathlib.Path(st.root) / "data" / "experiments.json").read_bytes()
    again = DER.repair_relink_exhaustion_report(st.root, st, apply=True)
    assert again.get("applied") is False and again.get("changes") == 0, again
    assert [x["id"] for x in again.get("already") or []] == [eid], again
    assert (pathlib.Path(st.root) / "data" / "experiments.json").read_bytes() == settled


def test_relink_refuses_a_row_without_a_v_negative_verdict(tmp_path) -> None:
    """② 负控：没有 V 负判（从没审过）⇒ 受控拒、不重落、一个字节不写。"""
    st, row = _world(tmp_path, probe=EXHAUSTIVE_PROBE)
    eid = str(row.get("experiment_id"))
    _append_comment(st, row)
    before = (pathlib.Path(st.root) / "data" / "experiments.json").read_bytes()
    dry = DER.repair_relink_exhaustion_report(st.root, st, apply=False)
    assert dry.get("checked") is True and dry.get("changes") == 0, dry
    refused = {str(x.get("id")): x for x in dry.get("refused") or []}
    assert refused[eid].get("code") == "no_v_defect_verdict", refused
    applied = DER.repair_relink_exhaustion_report(st.root, st, apply=True)
    assert applied.get("applied") is False, applied
    assert (pathlib.Path(st.root) / "data" / "experiments.json").read_bytes() == before


def test_relink_refuses_a_row_whose_verdict_is_clean(tmp_path) -> None:
    """② 负控：V 判的是「成立」⇒ 不是负判，不重落（不许拿它绕开 stale 检查）。"""
    st, row = _world(tmp_path, probe=EXHAUSTIVE_PROBE)
    eid = str(row.get("experiment_id"))
    column = NP.proof_column(row)
    manuscript = _e_manuscript(st, row, column)
    facts = row["observations"]["exhaustion_report"]
    VR.record_pending_sign(
        st.root, proof_text=column, verdict={"verdict": "成立", "findings": []},
        manuscript=manuscript, object_sha256=str(facts["sha256"]),
        object_path=str(facts["path"]),
        secretary_judge={"checked": True, "axis": "clean", "decision": "成立",
                         "reason": "夹具：正判", "basis": ["exhaustion_report=成立"],
                         "source": "exhaustion_report"})
    _append_comment(st, row)
    out = DER.repair_relink_exhaustion_report(st.root, st, apply=True)
    assert out.get("applied") is False and out.get("changes") == 0, out
    refused = {str(x.get("id")): x for x in out.get("refused") or []}
    assert refused[eid].get("code") == "no_v_defect_verdict", refused
