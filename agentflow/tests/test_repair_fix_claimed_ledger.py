# -*- coding: utf-8 -*-
"""`repair --fix-claimed-ledger`：把「已认领、但编号台账无覆盖行」那一半补齐（2026-12-10）。

## 现场（`temp/reanchor063/REPORT.md` §6 根因 2 / §7 路 B）

真机 063 的半状态：pending 三票（u-000007/8/9）在 `2026-12-10T14:33:31` 被
`fix-inherited-drift` 认领给了 000063，而 `verifications/000063.jsonl` 只有更早的两行
（v-000001/000002）—— 「认领有了、按号记账没有」。认领只说明这一签归谁，不说明它已经
记进编号台账；这个半状态让 B 的 `statement_scope_gate` 一直 blocked（闸只看编号台账里
命题层 fault 之后有没有 clean 行）。

## 判据（a / b / c / d，每条都是改前红、改后绿）

| # | 造什么 | 期望 |
|---|---|---|
| a | 正控：造「已认领 + 编号台账无覆盖行」，再补一行命题层 fault | 修复命令补齐 3 行（同一趟、轮号 1..3、`review_scope=claimed_pending`、轴 clean）；`statement_scope_gate` 由 blocked 变 not blocked；pending 行一个字节不改 |
| b | 幂等：a 之后再跑一次 apply | `state=nothing_to_do`、0 改动（编号台账与 pending 的字节逐位相同） |
| c | dry-run：造同样的半状态、只跑缺省那一档 | 一个字节都不写（`verifications/` 全树字节相同、没有快照、没有修复账），读数照实报 `would_write=3` |
| d | 没有可补的：干净工作区（pending 台账里没有已认领的行） | `checked=True` + `state=nothing_to_do`（不是失败、也不是"没查成"） |

## 这些替身量的是什么

零真机模型：V 的签由 `_ReviewSeam` 的预置回复签出（与 069 那一份判据同一套夹具），
修复命令自己不问模型。判据量的是"命令往盘上写了什么、闸开没开"，不是模型的判断质量。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.claimledgerrepair import repair_claimed_ledger

import test_v_signed_claim_and_scope_retraction as CLAIM
from test_v_signed_claim_and_scope_retraction import (
    _append_statement_scope_fault,
    _numbered_rows,
    _pending_rows,
    _signed_then_registered,
)
from test_v_claim_asks_the_numbered_ledger import _claim_without_numbering
from test_v_reviews_three_times_before_signing import SID, _ws

REPAIR_LEDGER = "data/repair-claimed-ledger.jsonl"
SNAPSHOT_DIR = "data/repairs/claimed-ledger"


# ------------------------------------------------------------------ 夹具


def _verifications_tree(ws: pathlib.Path) -> dict[str, bytes]:
    """`verifications/` 全树的字节（判"一个字节都没写"用它，不信返回值）。"""
    base = ws / "verifications"
    if not base.is_dir():
        return {}
    return {p.relative_to(ws).as_posix(): p.read_bytes()
            for p in sorted(base.rglob("*")) if p.is_file()}


def _half_state(tmp_path: pathlib.Path):
    """063 的半状态：签出 3/3（pending 三票）→ 登记命题行 → 认领给它（编号台账仍 0 行）。"""
    st, agent, review, rel = _signed_then_registered(tmp_path)
    _claim_without_numbering(st)
    assert _numbered_rows(st) == [], _numbered_rows(st)
    return st, rel


# ------------------------------------------------------------------ a 正控


def test_a_the_repair_puts_the_claimed_sign_on_the_numbered_ledger(
        tmp_path: pathlib.Path) -> None:
    """a：已认领 + 编号台账无覆盖行 ⇒ 补 3 行，命题层闸随之开（正控）。"""
    st, _rel = _half_state(tmp_path)
    _append_statement_scope_fault(st)
    blocked = VR.statement_scope_gate(st.root, statement_id=SID, store=st)
    assert blocked.get("blocked") is True, blocked
    pending_before = _pending_rows(st)

    got = repair_claimed_ledger(st.root, st, apply=True)

    assert got.get("checked") is True, got
    assert got.get("state") == "applied", got
    assert int(got.get("would_write") or 0) == int(VR.SIGN_STREAK_NEED), got
    assert int(got.get("written") or 0) == int(VR.SIGN_STREAK_NEED), got
    rows = _numbered_rows(st)
    claimed = [r for r in rows if r.get("review_scope") == "claimed_pending"]
    assert len(claimed) == int(VR.SIGN_STREAK_NEED), rows
    assert [r.get("review_pass") for r in claimed] == list(
        range(1, int(VR.SIGN_STREAK_NEED) + 1)), claimed
    assert len({str(r.get("review_call") or "") for r in claimed}) == 1, claimed
    for row in claimed:
        assert str(row.get("statement_id")) == SID, row
        assert str(row.get("proof_sha256")) == VR.text_sha(CLAIM.PROOF), row
        assert dict(row.get("secretary_judge") or {}).get("axis") == "clean", row
        assert dict(row.get("secretary_judge") or {}).get(
            "decision") == "claim_pending_sign", row
    # 正控的另一半：这道闸真的开了（063 被拒的那一道）。
    after = VR.statement_scope_gate(st.root, statement_id=SID, store=st)
    assert after.get("checked") is True, after
    assert after.get("blocked") is False, after
    # 认领那几行一个字节不改（修复不撤回认领，也不重写 pending）。
    assert _pending_rows(st) == pending_before, "修复动了 pending 台账行"
    # 写入前快照与修复账都落了。
    snap = dict(got.get("snapshot") or {})
    assert snap.get("dir"), got
    assert (st.root / snap["dir"]).is_dir(), snap
    assert str(got.get("ledger") or "") == REPAIR_LEDGER
    assert (st.root / REPAIR_LEDGER).is_file(), got


# ------------------------------------------------------------------ b 幂等


def test_b_a_second_run_changes_nothing(tmp_path: pathlib.Path) -> None:
    """b：修完再跑一次 ⇒ `nothing_to_do`、0 改动（字节级）。"""
    st, _rel = _half_state(tmp_path)
    first = repair_claimed_ledger(st.root, st, apply=True)
    assert first.get("state") == "applied", first
    numbered_before = _numbered_rows(st)
    tree_before = _verifications_tree(pathlib.Path(st.root))
    pending_before = _pending_rows(st)

    again = repair_claimed_ledger(st.root, st, apply=True)

    assert again.get("checked") is True, again
    assert again.get("state") == "nothing_to_do", again
    assert int(again.get("written") or 0) == 0, again
    assert int(again.get("would_write") or 0) == 0, again
    assert _numbered_rows(st) == numbered_before, "第二趟又记了行"
    assert _verifications_tree(pathlib.Path(st.root)) == tree_before, (
        "第二趟改了 verifications/ 下的字节")
    assert _pending_rows(st) == pending_before


# ------------------------------------------------------------------ c dry-run


def test_c_dry_run_writes_zero_bytes(tmp_path: pathlib.Path) -> None:
    """c：缺省那档只读 —— `verifications/` 字节不变、没有快照、没有修复账。"""
    st, _rel = _half_state(tmp_path)
    ws = pathlib.Path(st.root)
    tree_before = _verifications_tree(ws)
    assert tree_before, "夹具没有 verifications/ 台账 ⇒ 这条判据没有落脚点"

    got = repair_claimed_ledger(st.root, st, apply=False)

    assert got.get("checked") is True, got
    assert got.get("state") == "dry_run", got
    assert int(got.get("would_write") or 0) == int(VR.SIGN_STREAK_NEED), got
    assert int(got.get("written") or 0) == 0, got
    assert _verifications_tree(ws) == tree_before, "dry-run 改了 verifications/ 的字节"
    assert not (ws / SNAPSHOT_DIR).exists(), "dry-run 落了快照"
    assert not (ws / REPAIR_LEDGER).exists(), "dry-run 落了修复账"


# ------------------------------------------------------------------ d 没有可补的


def test_d_a_clean_workspace_reports_nothing_to_do(tmp_path: pathlib.Path) -> None:
    """d：pending 台账里没有已认领的行 ⇒ 如实报 `nothing_to_do`（不是失败）。

    抬头那一行也要钉：`nothing_to_do` 即使带 `--apply` 也是零写盘，不许印成「已写盘」。
    """
    from agentflow import claimledgerrepair as CLR

    st = _ws(tmp_path)
    got = repair_claimed_ledger(st.root, st, apply=True)
    assert got.get("checked") is True, got
    assert got.get("state") == "nothing_to_do", got
    assert int(got.get("claimed_groups") or 0) == 0, got
    assert int(got.get("would_write") or 0) == 0, got
    assert str(got.get("why") or ""), "nothing_to_do 必须带一句理由（不是空读数）"
    assert not (pathlib.Path(st.root) / REPAIR_LEDGER).exists()
    lines = CLR.repair_claimed_ledger_lines(got)
    assert "已写盘" not in lines[0], f"零写盘的那一档印成了「已写盘」：{lines[0]}"
    assert "没有可补的" in lines[0], lines[0]


# ------------------------------------------------------------------ e 命令签名


def test_e_the_cli_entry_lists_and_applies(tmp_path: pathlib.Path,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    """e：CLI 形状 `repair --fix-claimed-ledger [--stmt <号>] [--apply]` 接得上。"""
    import json

    from agentflow import cli

    st, _rel = _half_state(tmp_path)
    code = cli.main(["--root", str(st.root), "repair", "--fix-claimed-ledger",
                     "--stmt", SID, "--json"])
    printed = capsys.readouterr().out
    assert code == 0, printed
    payload = json.loads(printed)
    assert payload["state"] == "dry_run", payload
    assert payload["would_write"] == int(VR.SIGN_STREAK_NEED), payload
    assert _numbered_rows(st) == [], "dry-run 那一趟写了盘"

    code = cli.main(["--root", str(st.root), "repair", "--fix-claimed-ledger",
                     "--stmt", SID, "--apply", "--json"])
    printed = capsys.readouterr().out
    assert code == 0, printed
    assert json.loads(printed)["written"] == int(VR.SIGN_STREAK_NEED)
    assert len(_numbered_rows(st)) == int(VR.SIGN_STREAK_NEED)

    code = cli.main(["--root", str(st.root), "repair", "--fix-claimed-ledger",
                     "--apply", "--dry-run"])
    assert code == 2, "`--apply` 与 `--dry-run` 同时给必须是用法错"
    assert "互斥" in capsys.readouterr().err

    code = cli.main(["--root", str(st.root), "repair", "--fix-proof-text",
                     "--stmt", SID])
    assert code == 2, "`--stmt` 只属于 --fix-claimed-ledger（静默忽略会让点名的号看起来被用了）"
    assert "--stmt" in capsys.readouterr().err
