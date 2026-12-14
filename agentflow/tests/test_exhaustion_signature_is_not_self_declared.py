# -*- coding: utf-8 -*-
"""判据：穷举证明的「V 已签」不许由 E 自己写（业主 2026-12-14：「穷举证明找不到签是缺陷」）。

## 现场（真机 `projects/my-research-4`，只读复算）

收工门 `readings.suspect_self_signed` 的读数：67 条穷举证明行里 62 条写着
`observations.e_signature.signed_by = "V"`，而 `verifications/` 里拿不出盖住那一份 E 报告的签
（53 条从没审过 + 9 条 V 判了有毛病；按结局分布 `unsigned 53 / defective 9 / signed 5`）。

## 根因（逐条可复算）

1. 写侧造假背书：`numericproof.sign_experiment` 一律把 `signed_by` 写成
   `signer_of(method)` == `"V"`，而写侧手上没有 `root` / `store`，结构上不可能校验 V
   ⇒ 行上那一格是 E 写下的"该由谁签"，读侧却当成"谁签了"。
2. 同一件事三处各算一套（改前读数，同一份台账 67 条）：
   - `verify.selfreported_proof` 说 67 条全部合格（它只核穷举五格，不核签）；
   - `v_signs` 的穷举通道选择子（读 `signed_by`）对 67 条全部为真；
   - 收工门的 `exhaustion_backing` 说只有 5 条有背书。
3. 该派活没派：53 条从头到尾没有任何一趟 V 拿到过那份报告 —— 因为行上已经写着"V 已签"。

## 这一组钉什么（成对，真跑）

| # | 夹具 | 判据 |
|---|---|---|
| ① | E 真跑穷举 → 落报告 → 登记 → 真 V 会审签「成立」 | `exhaustion_backing.state=signed`、`readings.suspect_self_signed.total=0`、收工门不因它 fail |
| ② | 同上但不派 V | 那条 blocker 点名它；`account.owed_to_v=1`；`obligations.sweep_exhaustion_reviews` 开出 `v-review@` 义务 |
| ③a | 反真空：把 `exhaustion_backing` 打桩成恒「签住了」 | ② 必红（否则 ② 的绿可能来自"判据根本没跑"） |
| ③b | 反真空：把认签的"按正文 sha 匹配"改成恒真（= 只按命题号认） | 「签的是另一份正文」那条夹具必红 |
| ④ | 写侧 | `sign_experiment` 写 `signed_by=""` + `signer_required="V"` + `review_state="pending_review"` |
| ⑤ | 存量修复计划 | 按盘上真签给动作：signed→keep / defective→mark_defective / unsigned→mark_pending / 作废→mark_retired |
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import pytest

from agentflow import closing as CL
from agentflow import numericproof as NP
from agentflow import obligations as OB
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for

_REPO = pathlib.Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts import repair_exhaustion_self_endorsement as RSE  # noqa: E402
#: 夹具与读数全部复用 `test_t3_backing...` 那一组（真 Store / 真 AgentE / 真 AgentV）：
#: 抄一遍就会有两个"这一份穷举证明长什么样"，而那正是本仓反复踩的坑。
from test_t3_backing_requires_a_third_party_signature import (  # noqa: E402
    _backing_reading,
    _e_manuscript,
    _file_conjecture,
    _gate,
    _reasons,
    _v,
    _world,
)


#: 2026-11-02 准入闸默认 strict 之后，本文件的夹具一律先给"B 即将写进台账的那一份
#: 证明正文"补一签（真签：在册走台账、未在册走 pending）。见 conftest 的同名 fixture。
#: 它与"这份 E 报告的签"是两件事 —— ② 要的正是"报告没签"。
pytestmark = pytest.mark.usefixtures("signed_v_handoffs")


# ------------------------------------------------------------------ ④ 写侧

def test_4_the_write_side_never_claims_v_signed(tmp_path: pathlib.Path,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 写侧只写"该由 V 签、现在待审"：`signed_by` 不许出现 V。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    _st, row = _world(tmp_path)
    sig = NP.signature_of(row)
    assert sig.get("signed_by") == "", sig
    assert sig.get(NP.SIGNER_REQUIRED_KEY) == NP.PROOF_SIGNER == "V", sig
    assert sig.get(NP.REVIEW_STATE_KEY) == NP.REVIEW_PENDING, sig
    assert sig.get(NP.PROOF_AUTHORS_KEY) == [NP.NUMERIC_AUTHOR], sig
    # 结构判据仍然认得出"这是 E 的穷举证明行"，而"V 签过"那一问不再由它回答。
    assert NP.is_exhaustion_proof(row) is True
    assert NP.is_signed_exhaustion(row) is False


# ------------------------------------------------------------------ ① 有穷举证明 + 真 V 签

def test_1_a_real_sign_on_the_same_report_backs_and_is_not_reported(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """① 正控：真 V 签盖住同一份报告（同对象 sha）⇒ 有背书、读数里 0 条可疑。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    st, row = _world(tmp_path)
    column = NP.proof_column(row)
    filed = _file_conjecture(st, column)
    assert filed.get("ok") is True, filed
    signed = _v(st).verify_proof(str(filed["stmt_id"]), proof_text=column,
                                 proof_manuscript=_e_manuscript(st, row, column))
    assert signed.get("verdict") == "成立", signed

    fresh = [r for r in st.rows("experiments") if r["experiment_id"] == row["experiment_id"]][0]
    got = NP.exhaustion_backing(fresh, root=st.root, statements=st.rows("statements"))
    assert got["state"] == NP.EXHAUSTION_BACKING_SIGNED and got["backed"] is True, got

    reading = NP.suspect_self_signed(st.rows("experiments"), root=st.root,
                                     statements=st.rows("statements"))
    assert reading["checked"] is True, reading
    assert reading["total"] == 0, reading["suspects"]
    assert reading["states"]["signed"] == 1, reading["states"]
    assert reading["e_signature_backed"] == 0, (
        "写侧已经不写 signed_by=V ⇒ 有真签的行也是 0 条'自述假背书'：" + repr(reading))

    rep = _gate(st, row["experiment_id"])
    assert rep.status["load_bearing"] == "pass", rep.to_dict()
    assert _backing_reading(rep)["states"]["signed"] == 1, _backing_reading(rep)
    assert "suspect_self_signed" not in {f.code for f in rep.findings}, (
        "有真签的行被那条欠账 blocker 点名了：" + str([f.code for f in rep.findings]))


# ------------------------------------------------------------------ ② 有穷举证明 + 无签

def _assert_unsigned_blocks_and_owes(tmp_path: pathlib.Path) -> None:
    """② 的正文（③a 打桩之后必须红的那一段）：没签 ⇒ 报 + 进账 + 开义务。"""
    st, row = _world(tmp_path)
    # 不派 V：`verifications/` 根本不存在。
    assert not (pathlib.Path(st.root) / "verifications").exists()
    reading = NP.suspect_self_signed(st.rows("experiments"), root=st.root,
                                     statements=st.rows("statements"))
    assert reading["total"] == 1, reading["suspects"]
    assert reading["states"]["unsigned"] == 1, reading["states"]
    assert reading["account"]["owed_to_v"] == 1, reading["account"]
    assert reading["account"]["retired"] == 0, reading["account"]
    assert reading["rows"][0]["disposition"] == "owed_to_v", reading["rows"][0]

    rep = _gate(st, row["experiment_id"])
    # 这条行被正文引到了 ⇒ 承重门那一条点名它（dedup：欠账那一条不再说第二遍）。
    assert rep.status["load_bearing"] == "fail", rep.to_dict()
    assert "没审过" in _reasons(rep), _reasons(rep)
    assert _backing_reading(rep)["states"]["unsigned"] == 1, _backing_reading(rep)

    # 进账：给这条报告开一条派给 V 的会审义务（幂等键带实验号与报告 sha）。
    conductor_for(st)
    first = OB.ensure_exhaustion_review(store=st, root=st.root,
                                        experiment_id=row["experiment_id"])
    assert first.get("state") == "opened", first
    assert OB.is_exhaustion_review_key(first.get("key")), first
    again = OB.ensure_exhaustion_review(store=st, root=st.root,
                                        experiment_id=row["experiment_id"])
    assert again.get("state") == "existing", again
    items = [dict(r) for r in conductor_for(st)._board_rows()
             if OB.is_exhaustion_review_key(r.get("input_key"))]
    assert len(items) == 1, items
    assert str(items[0].get("role") or "") == "V", items[0]
    # 谁欠谁写进了板项正文（不是一句"有个问题"）。
    detail = str(items[0].get("detail") or "")
    assert "还没有 V 的会审签名" in detail, detail
    assert "成立" in detail, detail


def test_2_an_unsigned_report_is_reported_and_enters_the_account(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 正控：有穷举证明 + 无签 ⇒ 报、进账、开一条派给 V 的会审义务。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    _assert_unsigned_blocks_and_owes(tmp_path)


def test_2b_the_sweep_opens_once_and_settles_on_a_real_sign(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """② 的清扫端：`sweep_exhaustion_reviews` 幂等补开，真签落地后按证据收口。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    st, row = _world(tmp_path)
    conductor_for(st)
    first = OB.sweep_exhaustion_reviews(store=st, root=st.root)
    assert first["checked"] is True, first
    assert len(first["opened"]) == 1, first
    assert first["opened"][0]["key"].startswith(OB.EXHAUSTION_REVIEW_PREFIX), first
    second = OB.sweep_exhaustion_reviews(store=st, root=st.root)
    assert second["opened"] == [] and len(second["existing"]) == 1, second

    column = NP.proof_column(row)
    filed = _file_conjecture(st, column)
    assert filed.get("ok") is True, filed
    ok = _v(st).verify_proof(str(filed["stmt_id"]), proof_text=column,
                             proof_manuscript=_e_manuscript(st, row, column))
    assert ok.get("verdict") == "成立", ok
    settled = OB.sweep_exhaustion_reviews(store=st, root=st.root)
    assert settled["checked"] is True, settled
    closed = (settled.get("settle") or {}).get("closed") or []
    assert closed, settled
    left = [r for r in conductor_for(st)._board_rows()
            if OB.is_exhaustion_review_key(r.get("input_key"))
            and str(r.get("item_state") or "") != "done"]
    assert left == [], left


# ------------------------------------------------------------------ ③ 反真空

def test_3a_stubbing_the_backing_check_makes_2_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③a 反真空：把"V 到底签没签住"打桩成恒真 ⇒ ② 必红。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")

    def _fake(experiment: Any, *, root: Any = None, statements: Any = (),
              statement_id: str = "") -> dict[str, Any]:
        return {"checked": True, "state": NP.EXHAUSTION_BACKING_SIGNED, "backed": True,
                "experiment_id": str((experiment or {}).get("experiment_id") or ""),
                "statement_id": str(statement_id or ""), "report_path": "out/x/exhaustion.md",
                "report_sha256": "0" * 64, "verdict": "成立", "defect_step": None,
                "ledger": "verifications/000000.jsonl#v-000001",
                "why": "（打桩：恒签住了）", "problems": []}

    monkeypatch.setattr(NP, "exhaustion_backing", _fake, raising=True)
    with pytest.raises(AssertionError):
        _assert_unsigned_blocks_and_owes(tmp_path / "stub")


def test_3b_matching_by_proposition_instead_of_body_sha_makes_wrong_body_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③b 反真空：把认签的"按正文 sha 匹配"改成恒真（等于只按命题号认）⇒ 盖错正文必绿。

    夹具：V 的签盖的是这份报告的旧版（`object_sha256` 与现在这一份对不上）。
    判据（`_sign_row_pins`）必须判"不是这一份的签"（`stale`）；把那一句摘掉之后
    同一份夹具会读成"签过" ⇒ 那一条断言当场红。
    """
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    from test_t3_backing_requires_a_third_party_signature import _assert_stale_cannot_back

    # 正控：判据在的时候，盖错正文的那份夹具读成 stale（不是"签过"）。
    _assert_stale_cannot_back(tmp_path / "with-pins")

    # 反真空：认签只按命题号（不核对象 sha）⇒ 同一份夹具必须红。
    monkeypatch.setattr(NP, "_sign_row_pins",
                        lambda row, **kwargs: True, raising=True)
    with pytest.raises(AssertionError):
        _assert_stale_cannot_back(tmp_path / "no-pins")


# ------------------------------------------------------------------ ⑤ 存量修复计划

def _row(eid: str, *, signed_by: str = "V", voided: bool = False) -> dict[str, Any]:
    """一条穷举证明行（只带修复计划要读的格）。"""
    return {
        "experiment_id": eid,
        "method": "exhaustive_search",
        "evidence_kind": "proof",
        "status": "voided" if voided else "recorded",
        "voided_by": "agent-E" if voided else "",
        "observations": {"e_signature": {
            "signed_by": signed_by, NP.SIGNER_REQUIRED_KEY: "V",
            "review_state": "", NP.PROOF_AUTHORS_KEY: ["E"],
            "proof_reason": NP.PROOF_REASON_EXHAUSTION,
            "proof_text": "穷举论证：全部 2^36 个染色",
        }},
    }


def test_5_the_repair_plan_reads_the_ledger_not_the_claim(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """⑤ 修复计划按盘上真签给动作：判不了的单列 `unrepairable`，不猜一个"待审"。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    st, signed_row = _world(tmp_path / "signed")
    column = NP.proof_column(signed_row)
    filed = _file_conjecture(st, column)
    assert filed.get("ok") is True, filed
    ok = _v(st).verify_proof(str(filed["stmt_id"]), proof_text=column,
                             proof_manuscript=_e_manuscript(st, signed_row, column))
    assert ok.get("verdict") == "成立", ok

    rows = [r for r in st.rows("experiments") if r["experiment_id"] == signed_row["experiment_id"]]
    # 修复计划只处理"旧版写下了 signed_by=V"的存量行：把那一格改回旧形态再问它。
    legacy = dict(rows[0])
    legacy_obs = dict(legacy.get("observations") or {})
    legacy_sig = dict(legacy_obs.get(NP.SIGNATURE_KEY) or {})
    legacy_sig["signed_by"] = "V"
    legacy_obs[NP.SIGNATURE_KEY] = legacy_sig
    legacy["observations"] = legacy_obs
    plan = NP.plan_self_endorsement([legacy], root=st.root,
                                    statements=st.rows("statements"))
    assert len(plan) == 1, plan
    assert plan[0]["action"] == NP.PLAN_ACTION_KEEP, plan
    assert plan[0]["new_signed_by"] == "V", plan
    assert plan[0]["new_review_state"] == NP.REVIEW_SIGNED, plan

    # 没给根 ⇒ 判不了：不许把"没查成"写成"待审"。
    blind = NP.plan_self_endorsement([_row("000001")], root="")
    assert blind and blind[0]["action"] == NP.PLAN_ACTION_UNREPAIRABLE, blind
    assert blind[0]["why"], blind[0]

    # 活行没签 ⇒ 待审；作废行 ⇒ 已作废；V 判了有毛病 ⇒ defective。
    empty = tmp_path / "empty"
    empty.mkdir()
    live = NP.plan_self_endorsement([_row("000002")], root=empty)
    assert live[0]["action"] == NP.PLAN_ACTION_PENDING, live
    assert live[0]["new_signed_by"] == "" and live[0]["new_review_state"] == NP.REVIEW_PENDING
    dead = NP.plan_self_endorsement([_row("000003", voided=True)], root=empty)
    assert dead[0]["action"] == NP.PLAN_ACTION_RETIRED, dead
    assert dead[0]["new_review_state"] == NP.REVIEW_RETIRED


# ------------------------------------------------------------------ ⑥ 修复脚本

def _forge_claiming_v(st: Store) -> list[dict[str, Any]]:
    """把表里的行改成旧版写侧的形状（`signed_by="V"` 的自述），落回表文件。"""
    rows = [dict(r) for r in st.rows("experiments")]
    for row in rows:
        obs = dict(row.get("observations") or {})
        sig = dict(obs.get(NP.SIGNATURE_KEY) or {})
        sig["signed_by"] = "V"
        sig.pop(NP.REVIEW_STATE_KEY, None)
        obs[NP.SIGNATURE_KEY] = sig
        row["observations"] = obs
    with open(pathlib.Path(st.root) / "data" / "experiments.json", "w",
              encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                                ensure_ascii=False, indent=2) + "\n")
    return rows


def _snapshot(root: pathlib.Path) -> dict[str, tuple[bytes, int]]:
    out: dict[str, tuple[bytes, int]] = {}
    for path in sorted((pathlib.Path(root) / "data").rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = (
                path.read_bytes(), path.stat().st_mtime_ns)
    return out


def test_6_the_repair_script_dry_run_and_apply(tmp_path: pathlib.Path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """⑥ 存量修复脚本：dry-run 零写盘、apply 只动该动的行、回读通过、再跑 0 改动。"""
    monkeypatch.setenv("AGENTFLOW_LEAN_ENABLED", "1")
    st, row = _world(tmp_path)
    eid = str(row["experiment_id"])
    _forge_claiming_v(st)
    before = _snapshot(pathlib.Path(st.root))

    code, plan = RSE.run(pathlib.Path(st.root), apply=False, backup_dir=None)
    assert code == RSE.EXIT_REQUIRES_ACTION, plan
    assert [p["experiment_id"] for p in plan["plan"]] == [eid], plan["plan"]
    assert plan["plan"][0]["action"] == NP.PLAN_ACTION_PENDING, plan["plan"]
    assert plan["unrepairable"] == 0, plan
    assert _snapshot(pathlib.Path(st.root)) == before, "dry-run 动了盘"

    refused_code, refused = RSE.run(pathlib.Path(st.root), apply=True, backup_dir=None)
    assert refused_code == RSE.EXIT_REQUIRES_ACTION and "backup-dir" in refused["note"]
    assert _snapshot(pathlib.Path(st.root)) == before, "缺备份目录的 apply 动了盘"

    backup = tmp_path / "backup"
    code, done = RSE.run(pathlib.Path(st.root), apply=True, backup_dir=backup)
    assert code == RSE.EXIT_CLEAN, done
    assert done["readback"]["changed_ids"] == [eid], done["readback"]
    assert done["readback"]["validate_table"] == "OK", done["readback"]
    assert (backup / "experiments.json").read_bytes() == before["data/experiments.json"][0]

    fresh = [dict(r) for r in Store(st.root).rows("experiments")
             if r["experiment_id"] == eid][0]
    sig = NP.signature_of(fresh)
    assert sig["signed_by"] == "" and sig[NP.REVIEW_STATE_KEY] == NP.REVIEW_PENDING, sig
    assert NP.is_signed_exhaustion(fresh) is False

    settled = _snapshot(pathlib.Path(st.root))
    code, again = RSE.run(pathlib.Path(st.root), apply=True, backup_dir=tmp_path / "backup2")
    assert code == RSE.EXIT_CLEAN and again["planned"] == 0, again
    assert _snapshot(pathlib.Path(st.root)) == settled, "第二次 apply 动了盘"
    assert not (tmp_path / "backup2").exists()
