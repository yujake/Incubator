# -*- coding: utf-8 -*-
"""判据：`repair --restore-defective-exhaustion` 按修复后的会审恢复被误降的行。

2026-12-14 真机 `my-research-4`：23:28 按旧机械会审的判词把 28 行降成了
cross_check，其中 25 行是假阳（截断 / 英文 marker 对中文报告 / 推导量当字面量 /
只读包装脚本），3 行不是（000027 版本错位、000116/000122 真程序不在盘）。

这一组钉四件事：

| # | 夹具 | 判据 |
|---|---|---|
| ① 正控 | 带降档留痕的老行，修复后会审判「成立」 | dry-run 只报；apply 后 evidence_kind=proof，留痕标"已复审恢复"；再跑幂等 |
| ② 负控 | 同一形态，但修复后会审仍判「有毛病」 | 保持 cross_check，进 keep，apply 一个字节都不写 |
| ③ 负控 | 同一形态，但行上 sha 与盘上报告不一致 | 保持 cross_check（材料不一致），不拿旧判词定生死 |
| ④ 反真空 | 把修复后的会审打桩成恒「成立」 | ② 的 keep 必须变成 restore（否则 keep 可能来自会审根本没跑） |

夹具全部在 tmp_path：真 Store / 真 AgentE / 真 AgentV；一个模型调用都不发。
"""
from __future__ import annotations

import hashlib
import pathlib

import pytest

from agentflow import defectiveexhaustionrepair as DER
from agentflow import exhaustionreport as ER
from agentflow import settings as SET

from test_t3_backing_requires_a_third_party_signature import _world

pytestmark = pytest.mark.usefixtures("signed_v_handoffs")


@pytest.fixture(autouse=True)
def _lean_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")


#: 修复后会审判「成立」的假阳样本：docstring 里有 REPRO_RESULT，真计算段里有 1547。
FP_PROBE = '''#!/usr/bin/env python3
"""穷举脚本：最后一行 REPRO_RESULT（行首）是报数。"""
import json
N = 9
COUNT = 1547
SPACE = 2 ** 36
TOTAL = 68719476736
print("REPRO_RESULT: " + json.dumps({
    "result": "supports", "evidence_kind": "cross_check",
    "observations": {
        "exhaustive": True,
        "design": "把 R(3,4)=9 的上界归约成 K_9 的二染色穷举：逐点检查",
        "enumeration": "搜索空间 = 1547 个对象；枚举全部 2^36 = 68719476736 个染色，每个染色都落在枚举里，无一遗漏；边界 n=9",
        "search_space": {"graph": "K_9", "colourings": 68719476736},
    },
    "counterexample": None, "negation_kind": "not_proved",
    "bound": {"n": 9}, "strategy": "全量枚举",
}))
'''

#: 修复后会审仍判「有毛病」的样本：报告报了一个代码里既无字面、也无推导支撑的数。
BAD_PROBE = '''#!/usr/bin/env python3
"""穷举脚本：报告里的总数是凭空报的（代码里没有它、也没有聚合）。"""
import json
N = 9
SPACE = 2 ** 36
TOTAL = 68719476736
print("REPRO_RESULT: " + json.dumps({
    "result": "supports", "evidence_kind": "cross_check",
    "observations": {
        "exhaustive": True,
        "design": "把 R(3,4)=9 的上界归约成 K_9 的二染色穷举：逐点检查",
        "enumeration": "搜索空间 = 1971 个对象；枚举全部 2^36 = 68719476736 个染色，每个染色都落在枚举里，无一遗漏；边界 n=9",
        "search_space": {"graph": "K_9", "colourings": 68719476736},
    },
    "counterexample": None, "negation_kind": "not_proved",
    "bound": {"n": 9}, "strategy": "全量枚举",
}))
'''


def _downgraded(tmp_path: pathlib.Path, *, probe: str) -> tuple[object, dict]:
    """真 E 跑出一行 proof，再按 23:28 那次的形态手工降档（带 judged_by=V 留痕）。"""
    st, row = _world(tmp_path, probe=probe)
    eid = str(row["experiment_id"])
    facts = (row.get("observations") or {})["exhaustion_report"]
    obs = dict(row.get("observations") or {})
    obs["evidence_downgrade"] = {
        "by": "framework",
        "command": "repair --downgrade-defective-exhaustion",
        "at": "2026-12-14T23:28:19+08:00",
        "from": "proof", "to": "cross_check", "judged_by": "V",
        "verdict": "有毛病", "defect_step": 3,
        "verification": "verifications/pending/" + "0" * 64 + ".jsonl#u-000001",
        "report_path": str(facts.get("path") or ""),
        "report_sha256": str(facts.get("sha256") or ""),
        "why": "旧机械会审判第 3 项",
    }
    new = dict(row, evidence_kind="cross_check", observations=obs)
    with st.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", new, note="fixture: old downgrade")
    fresh = [r for r in st.rows("experiments")
             if str(r.get("experiment_id") or "") == eid][0]
    return st, fresh


def _row(st: object, eid: str) -> dict:
    return [dict(r) for r in st.rows("experiments")
            if str(r.get("experiment_id") or "") == eid][0]


def _data_bytes(st: object) -> bytes:
    return (pathlib.Path(st.root) / "data" / "experiments.json").read_bytes()


def test_a_a_false_positive_is_restored_with_trail_and_is_idempotent(
        tmp_path: pathlib.Path) -> None:
    """① 正控：修复后会审成立 ⇒ 恢复 proof、留痕标已复审恢复、快照与账都落。"""
    st, row = _downgraded(tmp_path, probe=FP_PROBE)
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)
    before = _data_bytes(st)

    dry = DER.repair_restore_defective_exhaustion(root, st, apply=False)
    assert dry.get("checked") is True, dry
    assert dry.get("applied") is False and dry.get("changes") == 1, dry
    assert [one["id"] for one in dry["restore"]] == [eid], dry["restore"]
    assert dry["restore"][0]["review_verdict"] == ER.VERDICT_OK, dry["restore"][0]
    assert _data_bytes(st) == before and _row(st, eid)["evidence_kind"] == "cross_check"
    assert not (root / DER._RESTORE_LEDGER_REL).exists()
    assert not (root / DER._RESTORE_SNAPSHOT_DIR).exists()

    done = DER.repair_restore_defective_exhaustion(root, st, apply=True)
    assert done.get("checked") is True and done.get("applied") is True, done
    assert done.get("written") == [eid], done
    assert done.get("unmoved") == [] and done.get("unexpected") == [], done
    assert done.get("problems") == [], done
    fresh = _row(st, eid)
    assert fresh.get("evidence_kind") == "proof", fresh
    trail = (fresh.get("observations") or {}).get("evidence_downgrade") or {}
    restored = trail.get("restored") or {}
    assert restored.get("command") == "repair --restore-defective-exhaustion", trail
    assert restored.get("from") == "cross_check" and restored.get("to") == "proof", trail
    assert restored.get("review_verdict") == ER.VERDICT_OK, trail
    snapshot = root / done["snapshot"]
    assert snapshot.is_file() and snapshot.read_bytes() == before
    entry = [line for line in (root / done["ledger"]).read_text(
        encoding="utf-8").splitlines() if line.strip()][-1]
    import json
    payload = json.loads(entry)
    assert payload["restored"][0]["id"] == eid, payload
    assert payload["restored"][0]["review_verdict"] == ER.VERDICT_OK, payload

    settled = _data_bytes(st)
    again = DER.repair_restore_defective_exhaustion(root, st, apply=True)
    assert again.get("checked") is True and again.get("applied") is False, again
    assert again.get("changes") == 0, again
    assert [one["id"] for one in again.get("already") or []] == [eid], again
    assert _data_bytes(st) == settled, "第二次 apply 又动了 data/"


def test_b_a_true_defect_is_kept_downgraded(tmp_path: pathlib.Path) -> None:
    """② 负控：修复后会审仍判有毛病 ⇒ 保持 cross_check，不恢复。"""
    st, row = _downgraded(tmp_path, probe=BAD_PROBE)
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)
    before = _data_bytes(st)
    dry = DER.repair_restore_defective_exhaustion(root, st, apply=False)
    assert dry.get("checked") is True and dry.get("changes") == 0, dry
    keep = {str(one["id"]): one for one in dry.get("keep") or []}
    assert set(keep) == {eid}, dry.get("keep")
    assert keep[eid].get("code") == "review_still_defective", keep[eid]
    assert keep[eid].get("review_step") == 3, keep[eid]
    assert "1971" in str(keep[eid].get("why")), keep[eid]
    done = DER.repair_restore_defective_exhaustion(root, st, apply=True)
    assert done.get("checked") is True and done.get("applied") is False, done
    assert _data_bytes(st) == before and _row(st, eid)["evidence_kind"] == "cross_check"


def test_c_material_mismatch_is_kept_downgraded(tmp_path: pathlib.Path) -> None:
    """③ 负控：报告在盘上被改、行上还是旧 sha ⇒ 材料不一致，不恢复。"""
    st, row = _downgraded(tmp_path, probe=FP_PROBE)
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)
    facts = (row.get("observations") or {})["exhaustion_report"]
    path = root / str(facts["path"])
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n<!-- 行上没有重落 -->\n")
    before = _data_bytes(st)
    dry = DER.repair_restore_defective_exhaustion(root, st, apply=False)
    assert dry.get("checked") is True and dry.get("changes") == 0, dry
    keep = {str(one["id"]): one for one in dry.get("keep") or []}
    assert set(keep) == {eid}, dry.get("keep")
    assert keep[eid].get("code") == "review_material_mismatch", keep[eid]
    done = DER.repair_restore_defective_exhaustion(root, st, apply=True)
    assert done.get("checked") is True and done.get("applied") is False, done
    assert _data_bytes(st) == before and _row(st, eid)["evidence_kind"] == "cross_check"


def test_d_dropping_the_review_gate_makes_b_restore(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """④ 反真空：把修复后的会审打桩成恒「成立」⇒ ② 的真缺陷也必须进 restore。"""
    st, row = _downgraded(tmp_path, probe=BAD_PROBE)
    eid = str(row["experiment_id"])
    root = pathlib.Path(st.root)

    def _fake_review(*_args: object, **_kwargs: object) -> dict:
        return {"checked": True, "verdict": ER.VERDICT_OK, "defect_step": None,
                "why": "（打桩：恒成立）", "findings": [], "checks": []}

    monkeypatch.setattr(ER, "review", _fake_review, raising=True)
    out = DER.repair_restore_defective_exhaustion(root, st, apply=False)
    assert out.get("changes") == 1, out
    assert [one["id"] for one in out["restore"]] == [eid], out["restore"]
    assert not out.get("keep"), out.get("keep")
    # 打桩只影响读数，不留痕/不写盘（dry-run）。
    assert _row(st, eid)["evidence_kind"] == "cross_check"
