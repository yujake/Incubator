# -*- coding: utf-8 -*-
"""判据：`repair --downgrade-defective-exhaustion` 只按 V 的「有毛病」判词降档。

现场（2026-12-14，真机 `projects/my-research-4`）：28 条老穷举行，V 已逐条会审判
「有毛病」，E 的 `verify.void_experiment` 因老行没有 `owner_instance_code` 一律
受控拒（`row_owner_unknown`）。判据不放宽；由框架按 V 的真实判词把 `evidence_kind`
如实降成 cross_check。

这一组钉四件事：

| # | 夹具 | 判据 |
|---|---|---|
| ① 正控 | 老行（无 `owner_instance_code`）+ V 真判「有毛病」 | dry-run 不写；apply 后 `evidence_kind=cross_check`，行上留痕带 judged_by=V / 判词行 / 改后档位；快照与账都落；收工门的 `suspect_self_signed` 不再点到它；再跑一次 0 改动 |
| ② 负控 | 同一份穷举行，但 V 从没审过（没有「有毛病」判词） | 不许降：`refused` 说清 state=unsigned，apply 也不写一个字节 |
| ③ 负控 | 只读 / 没给 `--apply` | dry-run 一个字节都不写；文件只读时也一样 |
| ④ 反真空 | 把「必须有 V 的『有毛病』判词」摘掉（准入判据打桩成恒真） | ② 必红（否则 ② 的绿可能来自判据根本没跑） |

夹具全部在 `tmp_path`：真 Store / 真 AgentE / 真 AgentV，一个模型调用都不发。
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import stat

import pytest

from agentflow import closing as CL
from agentflow import defectiveexhaustionrepair as DER
from agentflow import numericproof as NP
from agentflow import settings as SET
from agentflow.store import Store

from test_t3_backing_requires_a_third_party_signature import (  # noqa: E402
    DEFECTIVE_PROBE,
    _e_manuscript,
    _file_conjecture,
    _v,
    _world,
)

pytestmark = pytest.mark.usefixtures("signed_v_handoffs")


@pytest.fixture(autouse=True)
def _lean_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """这一组的夹具走 E 的真穷举 → V 的真会审：显式钉住 Lean 档，退出时还原。"""
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")


def _data_sha(root: pathlib.Path) -> str:
    """`data/experiments.json` 的字节 sha（「一字节不写」按字节算，不看 mtime）。"""
    return hashlib.sha256((root / "data" / "experiments.json").read_bytes()).hexdigest()


def _data_snapshot(root: pathlib.Path) -> dict[str, str]:
    """`data/` 下每个文件的 sha（判 dry-run 没有顺手写账 / 快照）。"""
    out: dict[str, str] = {}
    for path in sorted((root / "data").rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return out


def _row_of(store: Store, eid: str) -> dict:
    return [dict(r) for r in store.rows("experiments")
            if str(r.get("experiment_id") or "") == eid][0]


def _defective_old_row(tmp_path: pathlib.Path) -> tuple[Store, dict]:
    """造一条无身份码的老行，并让真 V 逐条会审判「有毛病」。"""
    st, row = _world(tmp_path, probe=DEFECTIVE_PROBE)
    eid = str(row["experiment_id"])
    column = NP.proof_column(row)
    filed = _file_conjecture(st, column)
    assert filed.get("ok") is True, filed
    reviewed = _v(st).verify_proof(str(filed["stmt_id"]), proof_text=column,
                                   proof_manuscript=_e_manuscript(st, row, column))
    assert reviewed.get("verdict") == "有毛病", reviewed
    fresh = _row_of(st, eid)
    # 老行：身份格出现之前写的 —— 有 owner_task / 展示名，没有 owner_instance_code。
    fresh["owner_task"] = "t-000185"
    fresh["owner_instance"] = "E1"
    fresh.pop("owner_instance_code", None)
    with st.tx("experiments", actor="test", note="old-row") as tx:
        tx.upsert("experiments", fresh, note="fixture: old row")
    st = Store(st.root)
    row = _row_of(st, eid)
    assert str(row.get("owner_instance_code") or "") == ""
    return st, row


def _assert_no_verdict_is_not_downgraded(tmp_path: pathlib.Path) -> None:
    """② 的正文（④ 打桩之后必须红的那一段）。"""
    st, row = _world(tmp_path)     # 不派 V：没有「有毛病」判词（state=unsigned）
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)
    before_sha = _data_sha(root)
    before_snap = _data_snapshot(root)

    out = DER.repair_defective_exhaustion(root, st, apply=True)

    assert out.get("checked") is True, out
    assert out.get("changes") == 0 and out.get("applied") is False, out
    assert out.get("downgrade") == [], out
    refused = {str(one.get("id")): one for one in (out.get("refused") or [])}
    assert set(refused) == {eid}, out.get("refused")
    assert refused[eid].get("state") == "unsigned", refused[eid]
    assert "没有对这份报告判" in str(refused[eid].get("why") or ""), refused[eid]
    assert _row_of(st, eid).get("evidence_kind") == "proof"
    assert _data_sha(root) == before_sha, "没有「有毛病」判词的行被改了"
    assert _data_snapshot(root) == before_snap, "apply 没有目标时仍然写了 data/"
    assert not (root / DER._REPAIR_LEDGER_REL).exists()
    assert not (root / DER._REPAIR_SNAPSHOT_DIR).exists()


# ---------------------------------------------------------------- ① 正控
def test_a_positive_only_v_defect_verdict_is_downgraded_with_trail(
        tmp_path: pathlib.Path) -> None:
    """① 正控：老行 + V 判「有毛病」⇒ 降档、留痕、回读、门不再点到它、幂等。"""
    st, row = _defective_old_row(tmp_path)
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)
    before_row = _row_of(st, eid)
    before_sha = _data_sha(root)
    before_snap = _data_snapshot(root)
    before_bytes = (root / "data" / "experiments.json").read_bytes()

    before = NP.suspect_self_signed(st.rows("experiments"), root=st.root,
                                    statements=st.rows("statements"))
    assert before["total"] == 1, before["suspects"]
    assert before["account"]["owed_to_producer"] == 1, before["account"]
    gate_before = CL.check_closing(st, checks=("load_bearing",),
                                   project_dir="", report_path="")
    assert gate_before.status["load_bearing"] == "fail", gate_before.to_dict()
    assert "suspect_self_signed" in {f.code for f in gate_before.findings}

    dry = DER.repair_defective_exhaustion(root, st, apply=False)
    assert dry.get("checked") is True, dry
    assert dry.get("applied") is False and dry.get("changes") == 1, dry
    assert [one["id"] for one in dry["downgrade"]] == [eid], dry["downgrade"]
    assert dry["downgrade"][0]["verdict"] == "有毛病", dry["downgrade"][0]
    assert dry["downgrade"][0]["defect_step"] == 4, dry["downgrade"][0]
    assert dry["downgrade"][0]["to"] == "cross_check", dry["downgrade"][0]
    assert _data_sha(root) == before_sha, "dry-run 动了 experiments.json"
    assert _data_snapshot(root) == before_snap, "dry-run 写了 data/"
    assert not (root / DER._REPAIR_LEDGER_REL).exists()
    assert not (root / DER._REPAIR_SNAPSHOT_DIR).exists()

    done = DER.repair_defective_exhaustion(root, st, apply=True)
    assert done.get("checked") is True and done.get("applied") is True, done
    assert done.get("written") == [eid], done
    assert done.get("unmoved") == [] and done.get("unexpected") == [], done
    assert done.get("problems") == [], done
    fresh = _row_of(st, eid)
    assert fresh.get("evidence_kind") == "cross_check", fresh
    assert NP.is_exhaustion_proof(fresh) is False
    assert str(fresh.get("owner_instance_code") or "") == ""
    changed = {key for key in set(before_row) | set(fresh)
               if before_row.get(key) != fresh.get(key)}
    assert changed == {"evidence_kind", "observations"}, changed
    trail = (fresh.get("observations") or {}).get("evidence_downgrade") or {}
    assert trail.get("judged_by") == "V", trail
    assert trail.get("verdict") == "有毛病", trail
    assert trail.get("defect_step") == 4, trail
    assert trail.get("from") == "proof" and trail.get("to") == "cross_check", trail
    assert str(trail.get("verification") or "") == (
        done["downgrade"][0]["verification"]), trail
    assert ".jsonl#" in str(trail.get("verification") or ""), trail
    snapshot = root / done["snapshot"]
    assert snapshot.is_file() and snapshot.read_bytes() == before_bytes
    ledger = root / done["ledger"]
    assert ledger.is_file()
    entry = json.loads(ledger.read_text(encoding="utf-8").splitlines()[-1])
    assert entry["downgraded"][0]["id"] == eid, entry
    assert entry["downgraded"][0]["judged_by"] == "V", entry
    assert entry["downgraded"][0]["to"] == "cross_check", entry

    after = NP.suspect_self_signed(st.rows("experiments"), root=st.root,
                                   statements=st.rows("statements"))
    assert after["total"] == 0, after["suspects"]
    assert after["states"]["defective"] == 0, after["states"]
    gate_after = CL.check_closing(st, checks=("load_bearing",),
                                  project_dir="", report_path="")
    assert "suspect_self_signed" not in {f.code for f in gate_after.findings}
    assert gate_after.readings["suspect_self_signed"]["total"] == 0

    settled = _data_snapshot(root)
    again = DER.repair_defective_exhaustion(root, st, apply=True)
    assert again.get("checked") is True and again.get("applied") is False, again
    assert again.get("changes") == 0, again
    assert _data_snapshot(root) == settled, "第二次 apply 又动了 data/"


# ---------------------------------------------------------------- ③ 只读 / dry-run
def test_c_dry_run_and_read_only_workspace_write_nothing(
        tmp_path: pathlib.Path) -> None:
    """③ 负控：没给 --apply（以及盘上只读）⇒ 一个字节都不写。"""
    st, _row = _defective_old_row(tmp_path)
    root = pathlib.Path(st.root)
    before = _data_snapshot(root)
    path = root / "data" / "experiments.json"
    os.chmod(path, stat.S_IREAD)
    try:
        out = DER.repair_defective_exhaustion(root, st, apply=False)
        assert out.get("checked") is True and out.get("changes") == 1, out
        assert _data_snapshot(root) == before, "只读工作区上的 dry-run 写了 data/"
        assert not (root / DER._REPAIR_LEDGER_REL).exists()
        assert not (root / DER._REPAIR_SNAPSHOT_DIR).exists()
    finally:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)


# ---------------------------------------------------------------- ② 负控
def test_b_no_v_defect_verdict_is_refused_and_writes_nothing(
        tmp_path: pathlib.Path) -> None:
    """② 负控：没有 V 的「有毛病」判词 ⇒ 受控拒并说清，apply 也不写。"""
    _assert_no_verdict_is_not_downgraded(tmp_path)


# ---------------------------------------------------------------- ⑤ 盘上材料不一致
def test_e_row_sha_that_differs_from_disk_is_refused_not_downgraded(
        tmp_path: pathlib.Path) -> None:
    """⑤ 负控：报告在盘上被改、行上还是旧 sha ⇒ 受控拒（stale），不许按旧判词降档。"""
    st, row = _defective_old_row(tmp_path)
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)
    facts = (row.get("observations") or {})["exhaustion_report"]
    with open(root / str(facts["path"]), "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n<!-- 行上没有重落 -->\n")
    before = _data_sha(root)
    out = DER.repair_defective_exhaustion(root, st, apply=False)
    assert out.get("checked") is True and out.get("changes") == 0, out
    refused = {str(one.get("id")): one for one in (out.get("refused") or [])}
    assert set(refused) == {eid}, out.get("refused")
    assert refused[eid].get("state") == "stale", refused[eid]
    assert "不一致" in str(refused[eid].get("why") or ""), refused[eid]
    applied = DER.repair_defective_exhaustion(root, st, apply=True)
    assert applied.get("checked") is True and applied.get("applied") is False, applied
    assert _data_sha(root) == before
    assert _row_of(st, eid).get("evidence_kind") == "proof"


# ---------------------------------------------------------------- ④ 反真空
def test_d_anti_vacuum_dropping_the_verdict_gate_makes_b_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 反真空：把准入判据打桩成恒真 ⇒ ② 必须当场红。"""
    monkeypatch.setattr(DER, "_verdict_allows_downgrade",
                        lambda _got: True, raising=True)
    with pytest.raises(AssertionError):
        _assert_no_verdict_is_not_downgraded(tmp_path / "stub")
