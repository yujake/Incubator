# -*- coding: utf-8 -*-
"""判据：`repair --fix-void-sha` —— 旧写口落的撤销 sha 修成 64 位整串。

## 为什么要有这条命令（2026-12-09，`temp/inherit-myresearch/REPORT.md`）

读兼容（`schema.is_legacy_void_trail`）让历史行不再堵住整表写盘，但台账里两种长度并存
仍然是事实：`my-research-1` 的 `experiments` 里 24 行是 16 位截断、1 行是路径。
本命令按 `code/` 下脚本的内容 sha256 把能修的行修成 64 位整串，并把 `void_reason`
重拼成 canonical 串（左半边取行上原来的 `code_hash` —— 那是这一行的历史指纹，
读侧按前缀认）。

三条纪律（判据钉的就是它们）：

1. 缺省 dry-run：盘上一个字节都不动；
2. 写入前快照：整份 `data/experiments.json` 原字节拷到 `data/repairs/void-sha/`；
3. 修不动的行如实记 `unrepairable`（不猜、不拿"最像的那一份"顶替）；修完仍过不了
   整表校验 ⇒ 整趟一个字节都不写。

## 判据

| 判据 | 它钉的事 | 红的样子 |
|---|---|---|
| b1 | dry-run：列出待修行与 from→to，盘上零变化（没有快照、没有账） | dry-run 顺手写盘 |
| b2 | `--apply`：行修成 64 位 + 理由重拼；快照与账都在；整表校验过 | 没快照 / 账没落 / 写后不自洽 |
| b3 | 幂等：修完再跑一次 `changes` 为 0 | 再写一次 |
| b4 | 盘上找不到目标脚本 ⇒ `unrepairable` 且不猜；整表仍可写（靠读兼容放行） | 拿"最像的那一份"顶替 / 整表读不成 |
| b5 | 今天写的 16 位行不归本命令改（`skipped`），表若因此仍非法 ⇒ 整趟一个字节都不写 | 悄悄改掉新写坏的行 |

夹具全在 `tmp_path`；`projects/` 下的工作区一个字节都不碰。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import cli
from agentflow import schema as S
from agentflow.agent_e import void_experiment as VE
from agentflow.store import Store

#: 旧写口最后一批撤销行的落盘时刻。
LEGACY_AT = "2026-12-08T22:13:55+08:00"
#: 换代之后（今天）写下的同一形态。
TODAY_AT = "2026-12-09T18:00:00+08:00"

#: 夹具脚本（内容即 sha 的来源）。
SCRIPT_TEXT = "print('mini experiment')\n"
#: 行上记的旧指纹（16 位；真机同形）。
OLD_16 = "a1b2c3d4e5f60718"
#: 一个盘上不存在的 16 位指纹（没有脚本与它对上）。
GHOST_16 = "ffffffffffffffff"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write(root: pathlib.Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _exp(eid: str, *, at: str = LEGACY_AT, code_hash: str = OLD_16,
         to: str = "") -> dict:
    """一行已撤销的实验（默认是旧写口形态：16 位右边 + 旧模板理由）。"""
    to = to or _sha(SCRIPT_TEXT)[:16]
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


def _ws(tmp_path: pathlib.Path, rows: list[dict]) -> Store:
    """建工作区 + 落 `code/exp/exp-000019.py` + 写 `experiments` 行。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    _write(root, "code/exp/exp-000019.py", SCRIPT_TEXT)
    (root / "data" / "experiments.json").write_text(
        json.dumps({"schema_version": S.SCHEMA_VERSION, "rows": rows},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")
    return st


def _disk(root: pathlib.Path) -> dict[str, str]:
    """整份工作区的逐文件 sha，用来判"一个字节都没写"。"""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _row(st: Store, eid: str) -> dict:
    for row in st.rows("experiments"):
        if str(row.get("experiment_id") or "") == eid:
            return row
    raise AssertionError(f"盘上没有 exp:{eid}")


# ============================================================ b 修复


def test_b1_a_dry_run_lists_the_plan_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """b1：dry-run 列出 2 行待修（16 位 + 路径），盘上零变化。"""
    st = _ws(tmp_path, [_exp("000019"),
                        _exp("000050", to="code/exp/exp-000019.py")])
    before = _disk(st.root)

    out = VE.repair_legacy_void_shas(st.root, st)
    assert out["checked"] is True, out
    assert out["applied"] is False
    assert out["changes"] == 2, out["repaired"]
    assert [one["from"] for one in out["repaired"]] == [
        _sha(SCRIPT_TEXT)[:16], "code/exp/exp-000019.py"]
    assert all(one["to"] == _sha(SCRIPT_TEXT) for one in out["repaired"])
    assert _disk(st.root) == before, "dry-run 动了盘"


def test_b2_apply_repairs_snapshots_and_leaves_a_ledger(tmp_path: pathlib.Path) -> None:
    """b2：`--apply` ⇒ 行修成 64 位整串 + 理由重拼；快照与账都在；整表校验过。"""
    st = _ws(tmp_path, [_exp("000019"),
                        _exp("000050", to="code/exp/exp-000019.py")])
    before_bytes = (st.root / "data" / "experiments.json").read_bytes()

    out = VE.repair_legacy_void_shas(st.root, st, apply=True)
    assert out["checked"] is True and out["applied"] is True, out
    full = _sha(SCRIPT_TEXT)
    row = _row(st, "000019")
    assert row["voided_code_to"] == full
    assert row["void_reason"] == f"脚本 {OLD_16} → {full}"
    assert S.void_code_to_form(row["voided_code_to"]) == S.VOID_CODE_FORM_FULL
    S.validate_table("experiments", {"schema_version": S.SCHEMA_VERSION,
                                     "rows": st.rows("experiments")})

    snapshot = st.root / out["snapshot"]
    assert snapshot.is_file() and snapshot.read_bytes() == before_bytes, (
        "写入前快照不在，或不是写入前那一份字节")
    ledger = st.root / out["ledger"]
    assert ledger.is_file(), "修复账没落盘"
    entry = json.loads(ledger.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert sorted(entry["repaired"]) == ["000019", "000050"], entry
    assert entry["snapshot_sha256"] == hashlib.sha256(before_bytes).hexdigest()
    assert entry["after_sha256"] == hashlib.sha256(
        (st.root / "data" / "experiments.json").read_bytes()).hexdigest()


def test_b3_apply_is_idempotent(tmp_path: pathlib.Path) -> None:
    """b3：修完再跑一次 ⇒ `changes` 为 0（幂等），`experiments.json` 逐字节不变。"""
    st = _ws(tmp_path, [_exp("000019")])
    assert VE.repair_legacy_void_shas(st.root, st, apply=True)["applied"] is True
    after = (st.root / "data" / "experiments.json").read_bytes()

    again = VE.repair_legacy_void_shas(st.root, st, apply=True)
    assert again["changes"] == 0, again["repaired"]
    assert again["applied"] is False
    assert (st.root / "data" / "experiments.json").read_bytes() == after


def test_b4_a_row_without_its_script_is_reported_not_guessed(tmp_path: pathlib.Path) -> None:
    """b4：盘上找不到目标脚本 ⇒ `unrepairable` 且不猜；整表仍可写（读兼容放行那一行）。"""
    st = _ws(tmp_path, [_exp("000019", to=GHOST_16)])

    out = VE.repair_legacy_void_shas(st.root, st)
    assert out["checked"] is True, out
    assert out["changes"] == 0
    assert [one["id"] for one in out["unrepairable"]] == ["000019"], out
    assert "没有任何脚本" in out["unrepairable"][0]["why"], out["unrepairable"]
    assert _row(st, "000019")["voided_code_to"] == GHOST_16, "dry-run 改了行"


def test_b5_a_today_write_is_left_alone_and_nothing_is_written(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """b5：今天写的 16 位不归本命令改（`skipped`）；表因此仍非法 ⇒ 整趟一个字节都不写。

    这一条同时守两件事：本命令不替新写坏的行下结论；"修完仍过不了整表校验"时
    不许交半成品（快照与账都不留）。
    """
    st = _ws(tmp_path, [_exp("000019", at=TODAY_AT)])
    before = _disk(st.root)

    code = cli.main(["--root", str(st.root), "repair", "--fix-void-sha", "--apply", "--json"])
    assert code == 2, capsys.readouterr().out
    out = VE.repair_legacy_void_shas(st.root, st, apply=True)
    assert out["checked"] is False, out
    assert out["applied"] is False
    assert [one["id"] for one in out["skipped"]] == ["000019"], out
    assert _disk(st.root) == before, "拒绝了却照样写了盘"
