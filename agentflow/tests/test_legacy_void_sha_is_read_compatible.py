# -*- coding: utf-8 -*-
"""判据：历史撤销行的读兼容（A）—— 16 位截断 / 路径形态的 `voided_code_to` 不再让整表写盘炸。

## 现场（2026-12-09，`temp/inherit-myresearch/REPORT.md`）

`13090cd6` 把 `schema.Experiment.validate` 改成 `voided_code_to` 必须是 64 位整串；
历史工作区里 142 行（`projects/` 下 20 个工作区）是旧写口落的 16 位截断或路径
（真机 `my-research-1` 25 行）。读侧不校验形态，所以这些工作区「看起来健康」，
直到任何一次 `experiments` 整表写盘（继承就是）—— 那时 `store.tx` 整笔失败，
而失败发生在目标已经建出十九张空表之后。

`13090cd6` 自己的提交说明写的是「历史 16 位行用 `schema.same_code_hash` 按前缀读兼容」：
它只做了读侧的前缀比对，整表校验没有兼容。这一份判据补的是那一半。

## 判据

| 判据 | 它钉的事 | 红的样子 |
|---|---|---|
| a | 历史 16 位 / 路径行 ⇒ `validate` 收、`void_code_to_form` 标 `legacy_16` / `legacy_path`、整表 `validate_table` 过 | 历史行红（工作区不能整表写盘） |
| a2 | 今天写的 16 位 ⇒ 仍拒（兼容不是新写口的后门） | 新写 16 位被收下 |
| a3 | 旧模板对不上（理由串被改过）⇒ 拒（兼容要四条同时成立，不是"16 位就收"） | 任意 16 位都能过 |

`a` 与 `a2` 是同一条判据的两端：`is_legacy_void_trail` 的四条（理由码 / 形态 / 时刻 /
逐字旧模板）任意一条不成立就必须红；否则"兼容"会变成新写口的后门。
"""
from __future__ import annotations

import hashlib

import pytest

from agentflow import schema as S

#: 旧写口最后一批撤销行的落盘时刻（真机 2026-12-08 22:13–23:5x）。
LEGACY_AT = "2026-12-08T22:13:55+08:00"
#: 换代（`voided_code_to` 收成 64 位整串）之后写下的同一形态：新写口被绕开那一档。
TODAY_AT = "2026-12-09T18:00:00+08:00"

#: 夹具脚本（内容即 sha 的来源）。
SCRIPT_TEXT = "print('mini experiment')\n"
#: 行上记的旧指纹（16 位；真机同形）。
OLD_16 = "a1b2c3d4e5f60718"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _exp(eid: str, *, at: str = LEGACY_AT, code_hash: str = OLD_16,
         to: str = "", reason: str | None = None) -> dict:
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
        "void_reason": (reason if reason is not None
                        else f"脚本 {code_hash[:16]} → {to[:16]}"),
        "void_reason_code": S.VOID_REASON_CODE_CHANGED,
        "voided_code_to": to,
    }


# ============================================================ a 读兼容


def test_a_a_legacy_row_passes_and_is_labelled() -> None:
    """a：历史 16 位 / 路径行 ⇒ `validate` 收；读侧标 `legacy_16` / `legacy_path`。"""
    row = _exp("000019")
    S.row_from_dict("experiments", row).validate()
    assert S.void_code_to_form(row["voided_code_to"]) == S.VOID_CODE_FORM_LEGACY_16
    assert S.is_legacy_void_trail(
        code_hash=row["code_hash"], voided_code_to=row["voided_code_to"],
        void_reason=row["void_reason"], void_reason_code=row["void_reason_code"],
        voided_at=row["voided_at"]) is True

    path_row = _exp("000050", code_hash="99ba746fba76d1b3",
                    to="code/exp/exp-000057.py")
    S.row_from_dict("experiments", path_row).validate()
    assert S.void_code_to_form(path_row["voided_code_to"]) == S.VOID_CODE_FORM_LEGACY_PATH

    # 整表校验也要过（`store.tx` 提交时查的就是这一句）
    S.validate_table("experiments", {"schema_version": S.SCHEMA_VERSION,
                                     "rows": [row, path_row]})


def test_a2_a_today_write_with_16_hex_is_still_refused() -> None:
    """a2：换代之后写下的 16 位 ⇒ 仍拒（兼容不许变成新写口的后门）。"""
    row = _exp("000019", at=TODAY_AT)
    with pytest.raises(ValueError) as got:
        S.row_from_dict("experiments", row).validate()
    assert "64 位" in str(got.value), str(got.value)
    assert "收到" in str(got.value), str(got.value)
    assert S.is_legacy_void_trail(
        code_hash=row["code_hash"], voided_code_to=row["voided_code_to"],
        void_reason=row["void_reason"], void_reason_code=row["void_reason_code"],
        voided_at=row["voided_at"]) is False


def test_a3_the_old_template_is_part_of_the_predicate() -> None:
    """a3：理由串不是旧模板 ⇒ 拒（历史形态要四条同时成立，不是"16 位就收"）。"""
    row = _exp("000019", reason="随便一句人话")
    with pytest.raises(ValueError):
        S.row_from_dict("experiments", row).validate()
    assert S.is_legacy_void_trail(
        code_hash=row["code_hash"], voided_code_to=row["voided_code_to"],
        void_reason=row["void_reason"], void_reason_code=row["void_reason_code"],
        voided_at=row["voided_at"]) is False
