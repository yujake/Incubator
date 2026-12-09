# -*- coding: utf-8 -*-
"""判据：继承先逐表校验源，脏源在建目标之前受控拒（`source_table_invalid`）。

## 现场（2026-12-09，`temp/inherit-myresearch/REPORT.md`）

`init --inherit-from` 改前是「先 `store.init` 建出目标十九张空表 → 再在 `store.tx`
整表校验」。真机源里 25 行旧写口落的撤销行（`voided_code_to` 是 16 位截断或路径）
让那笔事务整笔失败，而失败发生在建表之后 —— 目标盘上留下半成品
（`temp/inherit-myresearch/target-probe` 的 19 张空表），CLI 也没有把这一档折成受控拒
（是 Python traceback，不是 `checked=false` + 拒信）。

修法只有一处（`inherit_guard.source_tables_reading`）：读源的五张表、用「写盘时会用的
同一套判据」（`row_from_dict` + `validate` + `check_array_invariants`，再整表
`validate_table`）逐行查一遍；`preflight` 在建表之前调它，`inherit._inherit_into`
在最前面调同一个 `preflight`（防御深度：直接调 API 也不许先建再炸）。

## 判据

| 判据 | 它钉的事 | 红的样子 |
|---|---|---|
| a | 脏源（今天写下的 16 位 `voided_code_to`）⇒ 受控拒 + 目标目录不存在 + 逐行点名（表 / 行号 / 字段 / 收到值） | 先建后炸 / 目标留下空表 / 拒信不点名 |
| a2 | 反真空：把源表校验打桩成"永远通过"⇒ 同一份源真的把目标建出来再炸（拒不是恒真） | 打桩之后仍然被拒（说明拒来自别处） |
| b | 历史行（2026-12-08 的 16 位 / 路径形态）⇒ 放行、搬进目标、形态与理由串原样 | 历史行把继承挡住 / 搬进来时被改写 |
| c | 摘掉兼容（换代时刻推到 2020）⇒ 同一份历史源也变红 | 兼容不生效 / 兼容恒真 |

`b` 与 `c` 是同一个夹具的两端：`b` 绿而 `c` 红，才说明"历史行能过"是兼容给的，
不是"这条判据压根没查这一格"。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import cli
from agentflow import inherit as INH
from agentflow import inherit_guard as GUARD
from agentflow import schema as S
from agentflow.store import Store

#: 旧写口最后一批撤销行的落盘时刻（真机 2026-12-08 22:13–23:5x）。
LEGACY_AT = "2026-12-08T22:13:55+08:00"
#: 今天（`voided_code_to` 已收成 64 位整串之后）写下的同一形态：新写口被绕开那一档。
TODAY_AT = "2026-12-09T18:00:00+08:00"

#: 真机行上的两个 16 位指纹（`exp:000019` 那一族）。
OLD_16 = "1290a445d38e2784"
NEW_16 = "0c59c9bebc963d77"


def _dump(root: pathlib.Path, table: str, rows: list[dict]) -> None:
    """写一张表的快照（只给行；`schema_version` 按当前版）。"""
    path = root / "data" / f"{table}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")


def _exp(eid: str = "000019", *, at: str = LEGACY_AT, code_hash: str = OLD_16,
         to: str = NEW_16) -> dict:
    """一行已撤销的实验（旧写口形态：`void_reason` 是两边各截 16 的旧模板）。"""
    return {
        "experiment_id": eid,
        "claim": "mini 夹具",
        "claim_key": f"mini-{eid}",
        "method": "numeric",
        "evidence_kind": "cross_check",
        "result": "supports",
        "negation_kind": "not_proved",
        "code_path": "code/exp/exp-000019.py",
        "code_hash": code_hash,
        "status": S.EXPERIMENT_VOIDED,
        "voided_by": "agent-E",
        "voided_at": at,
        "void_reason": f"脚本 {code_hash[:16]} → {to[:16]}",
        "void_reason_code": S.VOID_REASON_CODE_CHANGED,
        "voided_code_to": to,
    }


def _source(tmp_path: pathlib.Path, rows: list[dict]) -> pathlib.Path:
    """一个最小源工作区：五张表都建出来（其余为空），`experiments` 用给定的行。"""
    root = tmp_path / "src"
    Store(root).init()
    _dump(root, "experiments", rows)
    return root


# ============================================================ a 脏源 ⇒ 受控拒、零写入


def test_a_a_bad_source_is_refused_before_anything_is_built(
        tmp_path: pathlib.Path) -> None:
    """a：今天写下的 16 位 `voided_code_to` ⇒ 受控拒，目标目录不存在，逐行点名。

    这一档是"新写口被绕开"：`is_legacy_void_trail` 的时刻判据把它挡在兼容之外，
    所以它和真机上那 25 行同形、但不该被读兼容放行。
    """
    src = _source(tmp_path, [_exp(at=TODAY_AT)])
    target = tmp_path / "target"

    pre = INH.preflight(src, target)
    assert pre.get("checked") is False, pre
    assert pre.get("refusal") == GUARD.REFUSAL_SOURCE_TABLE == "source_table_invalid"
    text = "\n".join(pre.get("problems") or [])
    assert "experiments.rows[0]" in text, text
    assert f"（{_exp()['experiment_id']}）" in text, text
    assert "voided_code_to" in text, text
    assert f"收到 '{NEW_16}'" in text, text

    got = INH.inherit_workspace(src, target)
    assert got.get("checked") is False, got
    assert "source_table_invalid" in "\n".join(got.get("problems") or [])
    assert not target.exists(), (
        "受控拒之后目标目录被建出来了 —— 那就不是「一个字节都没写」")


def test_a1_the_cli_refuses_with_exit_2_and_leaves_no_target(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """a1：同一个夹具走真入口（`init --inherit-from`）⇒ 退出码 2、目标目录不存在。

    改前的入口是"先 `init_workspace`、再 `inherit_workspace`"：traceback 退出码 1，
    目标已经建好。这一条钉的是"拒必须发生在 `init_workspace` 之前"。
    """
    src = _source(tmp_path, [_exp(at=TODAY_AT)])
    target = tmp_path / "target"

    code = cli.main(["--root", str(target), "init", "--inherit-from", str(src), "--json"])
    err = capsys.readouterr().err
    assert code == 2, err
    assert "source_table_invalid" in err, err
    assert not target.exists(), "CLI 受控拒之后目标目录还在"


def test_a2_anti_vacuum_without_the_source_check_the_target_gets_built(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """a2：把源表校验打桩成"永远通过"⇒ 同一份源把目标建出来、然后在 `store.tx` 里炸。

    没有这一条，a 的绿可能只是"这条源被别的判据挡住了"。打桩之后必须能看见
    「先建后炸」这个原始形态，才证明 a 的绿是这道校验给的。
    """
    src = _source(tmp_path, [_exp(at=TODAY_AT)])
    target = tmp_path / "target"
    monkeypatch.setattr(
        GUARD, "source_tables_reading",
        lambda *a, **k: {"checked": True, "problems": [], "bad_rows": [],
                         "bad_count": 0, "tables": {}})

    with pytest.raises(ValueError) as got:
        INH.inherit_workspace(src, target)
    assert "voided_code_to" in str(got.value), str(got.value)
    assert (target / "data" / "experiments.json").is_file(), (
        "反真空没成立：打桩之后这一支没走到建表那一步，a 的绿就说明了别的事")


# ============================================================ b/c 历史行：兼容给的那一档


def test_b_a_legacy_source_is_inherited_and_the_rows_keep_their_form(
        tmp_path: pathlib.Path) -> None:
    """b：历史行（16 位 / 路径形态）⇒ 正常继承，目标里的行原样（不偷偷改写）。

    "继承没有签发的权力"：搬进来的行格是源的事实，不是本命令可以顺手"现代化"的东西。
    """
    src = _source(tmp_path, [
        _exp(),
        _exp(eid="000050", code_hash="99ba746fba76d1b3",
             to="code/exp/exp-000057.py"),
    ])
    target = tmp_path / "target"

    got = INH.inherit_workspace(src, target)
    assert got.get("checked") is True, got.get("problems")
    rows = Store(target).rows("experiments")
    assert [str(row.get("voided_code_to")) for row in rows] == [
        NEW_16, "code/exp/exp-000057.py"], rows
    assert S.void_code_to_form(rows[0]["voided_code_to"]) == "legacy_16"
    assert S.void_code_to_form(rows[1]["voided_code_to"]) == "legacy_path"
    assert rows[0]["void_reason"] == f"脚本 {OLD_16} → {NEW_16}"


def test_c_without_the_compatibility_the_same_source_is_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c：把换代时刻推到 2020 ⇒ 同一份历史源也被受控拒（兼容不是恒真）。

    反真空的另一半：b 绿 + c 红，说明"历史行能过"确实是 `LEGACY_VOID_CODE_BEFORE`
    那一条兼容给的。
    """
    src = _source(tmp_path, [_exp()])
    target = tmp_path / "target"
    monkeypatch.setattr(S, "LEGACY_VOID_CODE_BEFORE", "2020-01-01T00:00:00+08:00")

    pre = INH.preflight(src, target)
    assert pre.get("checked") is False, pre
    assert pre.get("refusal") == GUARD.REFUSAL_SOURCE_TABLE
    assert "experiments.rows[0]" in "\n".join(pre.get("problems") or [])
    assert not target.exists(), "摘掉兼容之后目标被建了出来"
