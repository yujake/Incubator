# -*- coding: utf-8 -*-
"""判据：背书匹配要拿盘上现在这一份报告去认，不拿行上的历史 sha 定生死。

2026-12-14 真机 `my-research-4`：000027 的报告被改成 52af、行上仍是 94ca，
V 台账盖的是 94ca；旧 `exhaustion_backing` 读行上 94ca 去问旧台账，照样读成
`defective`，23:28 的降档把 000027 按旧判词降成了 cross_check。

这一组钉：

- 正控：行上 sha == 盘上 sha == V 台账 object_sha ⇒ `signed`（V 落台账的对象 sha 就是盘上 sha）；
- 负控：行上 sha != 盘上 sha（盘上被改过 / 行没重落）⇒ `stale`，不许 signed/defective；
- 反真空：把"读盘 sha"这一步打桩成读行上旧 sha ⇒ 负控那句「材料不一致」当场不成立；
- 会审读的就是盘上那份：`exhaustionreport.review` 的 `report_sha256` 取盘上字节 sha，
  行上记录另放 `report_recorded_sha256`。
"""
from __future__ import annotations

import hashlib
import pathlib

import pytest

from agentflow import exhaustionreport as ER
from agentflow import numericproof as NP
from agentflow import settings as SET
from agentflow import verifications as VR

from test_t3_backing_requires_a_third_party_signature import (
    _e_manuscript,
    _file_conjecture,
    _v,
    _world,
)

pytestmark = pytest.mark.usefixtures("signed_v_handoffs")


@pytest.fixture(autouse=True)
def _lean_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """夹具走真 E → 真 V 会审，显式钉 Lean 档并还原。"""
    monkeypatch.setenv(SET.ENV_LEAN_ENABLED, "1")


def _signed(tmp_path: pathlib.Path) -> tuple[object, dict, str, dict]:
    st, row = _world(tmp_path)
    column = NP.proof_column(row)
    filed = _file_conjecture(st, column)
    assert filed.get("ok") is True, filed
    got = _v(st).verify_proof(str(filed["stmt_id"]), proof_text=column,
                              proof_manuscript=_e_manuscript(st, row, column))
    assert got.get("checked") is True and got.get("verdict") == "成立", got
    fresh = [r for r in st.rows("experiments")
             if r["experiment_id"] == row["experiment_id"]][0]
    return st, fresh, column, filed


def test_a_signed_row_matches_the_disk_bytes(tmp_path: pathlib.Path) -> None:
    """正控：行上、盘上、V 台账三处是同一份字节 sha。"""
    st, row, _column, filed = _signed(tmp_path)
    root = pathlib.Path(st.root)
    rel = str((row.get("observations") or {})["exhaustion_report"]["path"])
    disk_sha = hashlib.sha256((root / rel).read_bytes()).hexdigest()
    reading = NP.exhaustion_backing(row, root=st.root, statements=st.rows("statements"))
    assert reading["state"] == NP.EXHAUSTION_BACKING_SIGNED, reading
    assert reading["backed"] is True, reading
    assert reading["report_sha256"] == disk_sha, reading
    assert reading["recorded_report_sha256"] == disk_sha, reading
    lrows, bad = VR.list_verifications(st.root, statement_id=str(filed["stmt_id"]),
                                       limit=None)
    assert bad == [] and lrows, (bad, lrows)
    assert str(lrows[-1].get("object_sha256") or "") == disk_sha, lrows[-1]


def test_b_row_and_disk_mismatch_is_material_mismatch_not_an_old_verdict(
        tmp_path: pathlib.Path) -> None:
    """负控：报告在盘上被改、行上仍是旧 sha ⇒ stale（不拿旧判词定生死）。"""
    st, row, _column, _filed = _signed(tmp_path)
    root = pathlib.Path(st.root)
    facts = (row.get("observations") or {})["exhaustion_report"]
    rel = str(facts["path"])
    recorded = str(facts["sha256"])
    path = root / rel
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n<!-- 2026-12-14 21:57 改过：行上没有重落 -->\n")
    current = hashlib.sha256(path.read_bytes()).hexdigest()
    assert current != recorded
    reading = NP.exhaustion_backing(row, root=st.root, statements=st.rows("statements"))
    assert reading["state"] == NP.EXHAUSTION_BACKING_STALE, reading
    assert reading["backed"] is False and reading["problems"], reading
    assert reading["report_sha256"] == current, reading
    assert reading["recorded_report_sha256"] == recorded, reading
    text = str(reading["why"])
    assert "不一致" in text and "材料" in text, text


def test_c_the_disk_sha_check_is_not_vacuous(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把读盘打桩成读行上旧 sha ⇒ 负控的 stale 当场消失（说明它靠的是读盘）。"""
    st, row, _column, _filed = _signed(tmp_path)
    root = pathlib.Path(st.root)
    facts = (row.get("observations") or {})["exhaustion_report"]
    path = root / str(facts["path"])
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n<!-- changed -->\n")
    recorded = str(facts["sha256"])

    def _fake_read_report(_root: object, _rel: object) -> dict:
        return {"ok": True, "sha256": recorded, "bytes": int(facts.get("bytes") or 0),
                "problems": []}

    monkeypatch.setattr(ER, "read_report", _fake_read_report, raising=True)
    reading = NP.exhaustion_backing(row, root=st.root, statements=st.rows("statements"))
    assert reading["state"] != NP.EXHAUSTION_BACKING_STALE, reading
    assert reading["state"] == NP.EXHAUSTION_BACKING_SIGNED, reading


def test_d_review_records_the_disk_sha_and_keeps_the_row_sha_separate(
        tmp_path: pathlib.Path) -> None:
    """会审读盘：`report_sha256` 是盘上字节 sha，行上历史 sha 另记一格。"""
    from _exhaustion_review_fixture import write_workspace
    env = write_workspace(
        tmp_path,
        code=('import json\nN = 9\nCOUNT = 1547\nSPACE = 2 ** 36\n'
              'print("REPRO_RESULT: " + json.dumps({"result": "supports"}))\n'),
        enumeration="搜索空间 = 1547 个对象；枚举全部 2^36 个染色，无一遗漏；边界 n=9。")
    root = env["root"]
    facts = env["row"]["observations"]["exhaustion_report"]
    recorded = facts["sha256"]
    with open(root / facts["path"], "a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n<!-- 行上还是旧版 -->\n")
    current = hashlib.sha256((root / facts["path"]).read_bytes()).hexdigest()
    got = ER.review(workspace_root=root,
                    statement={"proof_text": env["body"]},
                    experiments=[env["row"]], experiment_row=env["row"])
    assert got["checked"] is False, got
    assert got["report_sha256"] == current, got
    assert got["report_recorded_sha256"] == recorded, got
    assert got["report_sha256"] != got["report_recorded_sha256"], got
