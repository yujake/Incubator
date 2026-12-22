# -*- coding: utf-8 -*-
"""判据：E 的「撤销实验行」走专用写口，五格由框架现算（2026-12-09，R-1…R-5）。

## 现场（`temp/probe-e-submit/REPORT.md`）

- R-2：`voided_by` / `voided_at` 是框架事实，却只有 `run_experiment` 自动撤销那一口会写；
  走 `table.update` 手工撤销时模型自报的时刻与事务时刻差 63–1159 秒。
- R-3：`verify.code_hash` 出 16 位，而 `voided_code_to` 声明要整串 ⇒ 同一个台账两种长度。
- R-4：撤销拒信拿模型自己填的 `voided_code_to` 截断后拼期望串（自指），22/22 条全中，
  拒信等于教模型「抄一个截断路径当 sha」。
- R-5：`VOID_REASON_CODES` 只有 `code_changed` 一档，模型只能自造 `superseded` /
  `run_failed_not_exhaustive`，然后被拒。

## 这一组判据（正控 + 反真空）

| # | 判据 | 反真空 / 负控 |
|---|---|---|
| a | 专用写口一次落五格，`voided_code_to` 是 64 位整串 | 改脚本后调，`voided_at` 必须落在调用前后 2 秒内 |
| b | 模型只给「行 + 一句理由」也能成（无 `reason_code`，由理由判档） | 人话逐字落进 `void_reason`，不是 canonical 串 |
| c | 拒信给可照抄的完整 64 位期望串，不再拿截断路径当 sha | 路径 / 16 位两种输入各一次，且都不许按截断值拼期望 |
| d | 旧 `table.update` 对「缺五格」仍受控拒，并指回专用写口 | 五格齐、但 sha 形态错的旧路也受控拒（边界不是"一刀切封死"） |
| e | 反真空：把 `void_trail_for` 摘成空 ⇒ 专用写口必须拒、行不许动 | 正控在同一工作区的孪生行上是绿的 |
| f | 六档理由码同时进 schema 词表 / E 的 system_prompt / `table.schema` 读侧 | 64 位 sha 形态与可照抄例子在读侧也在 |
"""
from __future__ import annotations

import hashlib
import pathlib
import sys
from datetime import datetime

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import agent_prompts as AP          # noqa: E402
from agentflow import schema as S                  # noqa: E402
from agentflow.agent_e import AgentE               # noqa: E402
from agentflow.agent_e import void_experiment as VX  # noqa: E402
from agentflow.conductor import calling_as          # noqa: E402
from agentflow.store import Store                   # noqa: E402
from agentflow.tools import build_registry          # noqa: E402
from agentflow.tools import verify_tools as VT      # noqa: E402

SCRIPT_REL = "code/exp/void_probe.py"
SCRIPT_V1 = "print('v1')\n"
SCRIPT_V2 = "print('v2')\n# 界从 n<=3 推到 n<=4\n"
TS = "2026-12-09T00:00:00+08:00"


def _store(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _write_script(st: Store, body: str = SCRIPT_V1) -> str:
    path = pathlib.Path(st.root) / SCRIPT_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _add_row(st: Store, *, eid: str = "000001", code_hash: str,
             reason: str = "夹具") -> None:
    row = S.Experiment(
        experiment_id=eid, claim="夹具命题", claim_key="void-fixture",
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


def _registry(st: Store):
    return build_registry(store=st, workspace_root=st.root).registry


def _call(reg, name: str, **params):
    """带身份调工具（与生产路径同一个挂点：`calling_as` + `role=`）。"""
    with calling_as("t-void", "E"):
        return reg.call(name, role="E", **params)


def _assert_five(row: dict, *, code: str, sha_to: str) -> None:
    """五格的本体：谁 / 何时 / 为什么 / 码 / 换成哪一份；sha 必须是 64 位整串。"""
    assert row["status"] == S.EXPERIMENT_VOIDED == "voided", row
    assert row["voided_by"] == "agent-E", row
    assert str(row["voided_at"]).strip(), row
    assert row["void_reason_code"] == code, row
    assert str(row["void_reason"]).strip(), row
    assert row["voided_code_to"] == sha_to, row
    assert S.is_full_sha256(row["voided_code_to"]), (
        f"voided_code_to 不是 64 位整串：{row['voided_code_to']!r}")
    assert not str(row["voided_code_to"]).startswith("code/"), row


# ---------------------------------------------------------------- a：五格现算
def test_a_the_dedicated_write_path_computes_all_five_cells_with_a_64_bit_sha(
        tmp_path: pathlib.Path) -> None:
    """a：改脚本后走专用写口 ⇒ 五格一次落齐，sha 是 64 位整串。"""
    st = _store(tmp_path)
    old_hash = _write_script(st)
    _add_row(st, code_hash=old_hash)
    new_hash = _write_script(st, SCRIPT_V2)
    assert old_hash != new_hash
    before = datetime.now().astimezone()

    got = _agent(st).void_experiment(
        "000001", "脚本改了：界从 n<=3 推到 n<=4")
    after = datetime.now().astimezone()

    assert got["status"] == "voided", got
    assert got["void_reason_code"] == S.VOID_REASON_CODE_CHANGED, got
    row = _rows(st)["000001"]
    _assert_five(row, code=S.VOID_REASON_CODE_CHANGED, sha_to=new_hash)
    # 同一条 canonical 串：两边都是 64 位整串（不是 16 位/路径）
    want = S.experiment_void_reason(code_hash_from=old_hash, code_hash_to=new_hash)
    assert row["void_reason"] == want, row
    assert old_hash in want and new_hash in want and len(new_hash) == 64, want
    # 「+1 秒内的事务时刻」：框架时钟，不是模型从早先一次 clock.now 抄来的。
    # `S.now_iso()` 截到整秒 ⇒ 允许 -1…+1 秒的取整差，但绝不允许分钟级偏移。
    at = datetime.fromisoformat(str(row["voided_at"]))
    assert abs((at - before).total_seconds()) <= 2, (before, at)
    assert abs((after - at).total_seconds()) <= 2, (at, after)
    # 行仍在台账上（撤销不是删除）
    assert len(_rows(st)) == 1


# ---------------------------------------------------------------- b：只给行 + 一句理由
def test_b_a_row_plus_one_sentence_is_enough_to_land_the_trail(
        tmp_path: pathlib.Path) -> None:
    """b：模型只给「行 + 一句为什么」，不给理由码也能成（由事实/关键词判档）。"""
    st = _store(tmp_path)
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)
    why = "重复登记：同一脚本同一命题已由 exp:000002 登记"

    got = _agent(st).void_experiment("000001", why)
    assert got["void_reason_code"] == S.VOID_REASON_CODE_DUPLICATE_REGISTRATION, got
    row = _rows(st)["000001"]
    _assert_five(row, code=S.VOID_REASON_CODE_DUPLICATE_REGISTRATION,
                 sha_to=same_hash)
    # 这一档的 void_reason 是模型给的那句人话（不是 canonical 机器串）
    assert row["void_reason"] == why, row
    assert row["void_reason"] != S.experiment_void_reason(
        code_hash_from=same_hash, code_hash_to=same_hash)


# ---------------------------------------------------------------- c：拒信不自指
def _path_void_patch(old_hash: str, new_hash: str) -> dict:
    return {
        "status": "voided",
        "void_reason_code": "code_changed",
        "void_reason": f"脚本 {old_hash} → code/exp/exp-000",
        "voided_by": "agent-E",
        "voided_at": TS,
        "voided_code_to": "code/exp/exp-000035.py",
    }


def test_c_the_refusal_is_not_self_referential_and_offers_a_copyable_64_bit_value(
        tmp_path: pathlib.Path) -> None:
    """c：旧路拒信给完整 64 位期望串；路径/截断值不再被当成 sha 去拼教法。"""
    st = _store(tmp_path)
    old_hash = _write_script(st)
    _add_row(st, code_hash=old_hash)
    new_hash = _write_script(st, SCRIPT_V2)
    reg = _registry(st)

    # ① 路径当 sha：必须受控拒，并给 64 位形态与可照抄写法
    bad = _call(reg, "table.update", table="experiments", id="000001",
                patch=_path_void_patch(old_hash, new_hash))
    assert not bad.ok, bad
    err = str(bad.error)
    assert "64 位" in err and "sha" in err, err
    assert "路径或 16 位截断值" in err, err
    assert "照抄" in err, err
    # 教法里不许再出现「把截断路径当 sha」的那条期望串（R-4 的现场）
    assert "→ code/exp/exp-000'" not in err, err
    assert f"脚本 {old_hash[:16]} →" not in err, err
    assert old_hash in err, err          # 完整旧 sha 在拒信里，可照抄
    assert _rows(st)["000001"]["status"] == "active"

    # ② 64 位 sha 合法、但 void_reason 仍是截断串：拒信必须给出完整可照抄的那一串
    patch = _path_void_patch(old_hash, new_hash)
    patch["voided_code_to"] = new_hash
    patch["void_reason"] = f"脚本 {old_hash[:16]} → {new_hash[:16]}"
    bad2 = _call(reg, "table.update", table="experiments", id="000001", patch=patch)
    assert not bad2.ok, bad2
    err2 = str(bad2.error)
    want = S.experiment_void_reason(code_hash_from=old_hash, code_hash_to=new_hash)
    assert f"必须逐字是 {want!r}" in err2, err2
    assert f"必须逐字是 {patch['void_reason']!r}" not in err2, err2
    assert _rows(st)["000001"]["status"] == "active"

    # ③ 正控：同一行、五格齐且全 64 位 ⇒ 旧路仍能撤（受控拒不是"整条封死"）
    good = _path_void_patch(old_hash, new_hash)
    good["voided_code_to"] = new_hash
    good["void_reason"] = want
    ok = _call(reg, "table.update", table="experiments", id="000001", patch=good)
    assert ok.ok, ok.error
    _assert_five(_rows(st)["000001"], code=S.VOID_REASON_CODE_CHANGED,
                 sha_to=new_hash)


# ---------------------------------------------------------------- d：旧路边界
def test_d_the_old_table_update_path_still_refuses_a_half_written_void(
        tmp_path: pathlib.Path) -> None:
    """d：旧 `table.update` 对「缺五格」仍受控拒，并指回 `verify.void_experiment`。"""
    st = _store(tmp_path)
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)
    reg = _registry(st)
    patch = {
        "status": "voided",
        "void_reason_code": S.VOID_REASON_CODE_DUPLICATE_REGISTRATION,
        "void_reason": "重复登记",
        # 刻意缺 voided_by / voided_at / voided_code_to
    }
    res = _call(reg, "table.update", table="experiments", id="000001", patch=patch)
    assert not res.ok, res
    err = str(res.error)
    assert "缺留痕" in err, err
    for name in ("voided_by", "voided_at", "voided_code_to"):
        assert name in err, (name, err)
    assert "verify.void_experiment" in err, err
    assert _rows(st)["000001"]["status"] == "active"


# ---------------------------------------------------------------- e：反真空
def test_e_anti_vacuum_without_the_computed_trail_the_write_path_must_refuse(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把五格现算摘成空 ⇒ 专用写口必须拒（且行一格不动）；正控是绿的。"""
    st = _store(tmp_path)
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)

    # 正控：不打桩时这一条是绿的
    _agent(st).void_experiment("000001", "重复登记：同一脚本同一命题已重复登记")
    _assert_five(_rows(st)["000001"],
                 code=S.VOID_REASON_CODE_DUPLICATE_REGISTRATION, sha_to=same_hash)

    st2 = _store(tmp_path / "second")
    same2 = _write_script(st2)
    _add_row(st2, code_hash=same2)
    monkeypatch.setattr(VX, "void_trail_for", lambda **_kw: {})
    with pytest.raises(Exception) as caught:
        _agent(st2).void_experiment("000001", "重复登记：同一脚本同一命题已重复登记")
    assert "五格" in str(caught.value), caught.value
    row = _rows(st2)["000001"]
    assert row["status"] == "active", row
    assert row["voided_by"] == "" and row["voided_at"] == "", row
    with pytest.raises(AssertionError):
        _assert_five(row, code=S.VOID_REASON_CODE_DUPLICATE_REGISTRATION,
                     sha_to=same2)


# ---------------------------------------------------------------- f：可见面
def test_f_the_reason_codes_and_the_64_bit_sha_are_visible_on_every_face(
        tmp_path: pathlib.Path) -> None:
    """f：六档同时进 schema 词表 / E 的 system_prompt / table.schema 读侧。"""
    expected = ("code_changed", "duplicate_registration", "superseded",
                "no_longer_needed", "run_failed", "refuted_by_v")
    assert tuple(S.VOID_REASON_CODES) == expected, S.VOID_REASON_CODES

    st = _store(tmp_path)
    same_hash = _write_script(st)
    _add_row(st, code_hash=same_hash)
    reg = _registry(st)

    text = AP.system_prompt("E", registry=reg, workspace_root=str(st.root))
    for code in expected:
        assert code in text, (code, "E 的 system_prompt 里读不到这一档")
    assert "verify.void_experiment" in text, text[:200]

    schema = _call(reg, "table.schema", table="experiments")
    assert schema.ok, schema.error
    fields = {f["name"]: f
              for f in schema.data["tables"]["experiments"]["fields"]}
    assert tuple(fields["void_reason_code"]["enum"]) == expected, fields["void_reason_code"]
    assert fields["voided_code_to"]["format"] and "64 位" in fields["voided_code_to"]["format"]
    assert len(fields["voided_code_to"]["example"] or "") == 64, fields["voided_code_to"]
    assert not str(fields["voided_code_to"]["example"]).startswith("code/")

    # 读侧：`verify.list_experiments` 把 64 位整串原样回给模型（可复制）
    _agent(st).void_experiment("000001", "重复登记：同一脚本同一命题已重复登记")
    listed = _call(reg, "verify.list_experiments")
    assert listed.ok, listed.error
    got = listed.data["experiments"][0]
    assert got["voided_code_to"] == same_hash, got
    assert S.is_full_sha256(got["voided_code_to"]), got


# ---------------------------------------------------------------- g：sha 统一
def test_g_code_hash_is_the_full_64_bit_sha_and_the_canonical_uses_it(
        tmp_path: pathlib.Path) -> None:
    """g：写侧只产出 64 位整串；canonical 不再截断（R-3 的两处一并钉住）。"""
    st = _store(tmp_path)
    full = _write_script(st)
    assert VT.code_hash(pathlib.Path(st.root) / SCRIPT_REL) == full
    assert len(full) == 64 and S.is_full_sha256(full)
    other = hashlib.sha256(b"another" + SCRIPT_V2.encode("utf-8")).hexdigest()
    reason = S.experiment_void_reason(code_hash_from=full, code_hash_to=other)
    assert full in reason and other in reason, reason
    assert len(full) in (16, 64) and full[:16] != full
    assert reason != f"脚本 {full[:16]} → {other[:16]}"
