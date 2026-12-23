# -*- coding: utf-8 -*-
"""判据：收工门文案必须与盘上事实一致（F5 / F7，2026-12-23）。

## F5 现场（triangle，02:07:03 closing）

exp:000004 / exp:000006 已作废（status=voided、voided_by 非空），实测
`observations.e_signature.signed_by=""`、`account.repair_cell=0`；但
`load_bearing/suspect_self_signed_retired` 的 info 仍说「仍写着『穷举证明已由 V 签下』…
那一格是假背书」并叫人运行 `scripts/repair_exhaustion_self_endorsement.py` 清
`signed_by`。两句都不是事实 —— 修复脚本只该在有真假背书（仍写着 signed_by=V）时点名。

## F7 现场

`closing.statements_abandoned_reading` 的 docstring / 注释仍写「放弃理由有四档 /
四个键恒在」，而 `statementabandon.ABANDON_KINDS` 实际有五档（含
`no_longer_needed`）。行为早就按 `ABANDON_KINDS` 动态生成；这里只钉住文字不再说四档。
"""
from __future__ import annotations

import inspect
import pathlib
import sys
from typing import Any

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from test_t3_backing_requires_a_third_party_signature import _world  # noqa: E402
from agentflow import closing as CL  # noqa: E402
from agentflow import numericproof as NP  # noqa: E402
from agentflow import schema as S  # noqa: E402
from agentflow import statementabandon as SA  # noqa: E402
from agentflow.agent_e import AgentE  # noqa: E402
from agentflow.store import Store  # noqa: E402

WHY = "不再需要：旧的小 n 穷举行已被新行取代（同 claim）"


def _forge_signed_by_v(st: Store, eid: str) -> None:
    """把这一行改成旧版写侧的形态（e_signature.signed_by="V" 的自述）。"""
    row = next(dict(r) for r in st.rows("experiments")
               if str(r.get("experiment_id")) == eid)
    obs = dict(row.get("observations") or {})
    sig = dict(obs.get(NP.SIGNATURE_KEY) or {})
    sig["signed_by"] = "V"
    obs[NP.SIGNATURE_KEY] = sig
    row["observations"] = obs
    with st.tx("experiments", actor="test", note="fixture:forge-signed-by-v") as tx:
        tx.upsert("experiments", row, note="fixture:forge-signed-by-v")


def _void_and_read(tmp_path: pathlib.Path, *, claimed: str) -> tuple[Store, Any, str]:
    """真跑一趟穷举（真 E 写口）→ 按 claimed 伪造签名格 → 专用写口作废 → 跑承重格。"""
    st, row = _world(tmp_path)
    eid = str(row["experiment_id"])
    if claimed:
        _forge_signed_by_v(st, eid)
    AgentE(st, workspace_root=st.root).void_experiment(
        eid, WHY, reason_code=S.VOID_REASON_CODE_NO_LONGER_NEEDED)
    rep = CL.check_closing(st, checks=("load_bearing",), project_dir="", report_path="")
    return st, rep, eid


def _retired_finding(rep: Any) -> Any:
    hits = [f for f in rep.findings if f.code == "suspect_self_signed_retired"]
    assert len(hits) == 1, [f.code for f in rep.findings]
    return hits[0]


@pytest.mark.usefixtures("signed_v_handoffs")
def test_f5_retired_rows_without_a_v_claim_do_not_get_a_fake_endorsement_scolding(
        tmp_path: pathlib.Path) -> None:
    """F5 正控：signed_by="" 且 repair_cell=0 ⇒ info 不许说「仍写着 V 已签」/ 叫人修。"""
    st, rep, eid = _void_and_read(tmp_path, claimed="")
    reading = rep.readings["suspect_self_signed"]
    row = next(dict(r) for r in st.rows("experiments")
               if str(r.get("experiment_id")) == eid)
    assert S.experiment_is_voided(row) is True, row
    assert NP.signature_of(row).get("signed_by") == "", NP.signature_of(row)
    assert reading["account"]["repair_cell"] == 0, reading["account"]
    assert reading["account"]["retired"] == 1, reading["account"]
    assert reading["rows"][0]["claimed_signed_by"] == "", reading["rows"][0]
    assert reading["rows"][0]["disposition"] == "retired", reading["rows"][0]

    hit = _retired_finding(rep)
    text = str(hit.detail)
    assert hit.level == "info", hit.level
    assert eid in text, text
    assert "仍写着" not in text, text
    assert "repair_exhaustion_self_endorsement" not in text, text
    assert "假背书" in text and "没有" in text, text
    assert "e_signature.signed_by" in text and "空串" in text, text
    assert "repair_cell" in text and "0" in text, text


@pytest.mark.usefixtures("signed_v_handoffs")
def test_f5_a_real_stale_v_claim_still_recommends_the_repair_script(
        tmp_path: pathlib.Path) -> None:
    """F5 负控（真假背书）：作废行仍写着 signed_by="V" ⇒ 必须点名并给修复脚本。"""
    st, rep, eid = _void_and_read(tmp_path, claimed="V")
    reading = rep.readings["suspect_self_signed"]
    row = next(dict(r) for r in st.rows("experiments")
               if str(r.get("experiment_id")) == eid)
    assert S.experiment_is_voided(row) is True, row
    assert NP.signature_of(row).get("signed_by") == "V", NP.signature_of(row)
    assert reading["account"]["repair_cell"] == 1, reading["account"]
    assert reading["account"]["retired"] == 1, reading["account"]
    assert reading["rows"][0]["claimed_signed_by"] == "V", reading["rows"][0]
    assert reading["rows"][0]["disposition"] == "retired", reading["rows"][0]

    hit = _retired_finding(rep)
    text = str(hit.detail)
    assert hit.level == "info", hit.level
    assert eid in text, text
    assert "仍写着" in text and "'V'" in text, text
    assert "假背书" in text, text
    assert "repair_exhaustion_self_endorsement" in text, text
    assert "signed_by" in text and "review_state" in text, text


def test_f5_anti_vacuum_without_the_claimed_reading_the_finding_would_lie(
        tmp_path: pathlib.Path) -> None:
    """F5 反真空：把逐行 signed_by 读数摘掉 ⇒ 有假背书那一支必须红（说明判据看的是读数）。"""
    st, row = _world(tmp_path)
    eid = str(row["experiment_id"])
    _forge_signed_by_v(st, eid)
    AgentE(st, workspace_root=st.root).void_experiment(
        eid, WHY, reason_code=S.VOID_REASON_CODE_NO_LONGER_NEEDED)
    rep = CL.check_closing(st, checks=("load_bearing",), project_dir="", report_path="")
    text = str(_retired_finding(rep).detail)
    assert "repair_exhaustion_self_endorsement" in text, text

    # 把「谁还写着 V」打桩成全部空串：同一份盘上事实下，修复建议必须消失
    # （否则那条建议不是从读数来的）。
    import agentflow.numericproof as npt

    real = npt.suspect_self_signed

    def _no_claims(*args, **kwargs):
        got = real(*args, **kwargs)
        for one in got.get("suspects") or []:
            one["signed_by"] = ""
        return got

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(npt, "suspect_self_signed", _no_claims)
        rep2 = CL.check_closing(st, checks=("load_bearing",), project_dir="",
                                report_path="")
    text2 = str(_retired_finding(rep2).detail)
    assert "repair_exhaustion_self_endorsement" not in text2, text2
    assert "仍写着" not in text2, text2


def test_f7_abandon_reading_says_five_tiers_and_names_the_single_source(
        tmp_path: pathlib.Path) -> None:
    """F7：docstring / 注释说五档、引 ABANDON_KINDS；运行时键集就是那五档。"""
    assert len(SA.ABANDON_KINDS) == 5 and "no_longer_needed" in SA.ABANDON_KINDS, (
        SA.ABANDON_KINDS)
    doc = inspect.getdoc(CL.statements_abandoned_reading) or ""
    source = inspect.getsource(CL.statements_abandoned_reading)
    assert "五档" in doc and "ABANDON_KINDS" in doc, doc
    assert "四档" not in doc and "四个键" not in doc, doc
    assert "四档" not in source and "四个键" not in source, source[:400]
    assert "换号理由的五档读数" in source, source[:400]

    st = Store(tmp_path / "ws")
    st.init()
    got = CL.statements_abandoned_reading(st)
    assert got["checked"] is True, got
    assert tuple(got["abandon_kinds"]) == tuple(SA.ABANDON_KINDS), got["abandon_kinds"]
    assert len(got["abandon_kinds"]) == 5, got["abandon_kinds"]
    assert tuple(got["relabeled"]["kinds"]) == tuple(SA.ABANDON_KINDS), got["relabeled"]
