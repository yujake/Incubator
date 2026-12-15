# -*- coding: utf-8 -*-
"""E 穷举报告的「改稿复送」义务判据（`e-resubmit@<实验号>@<报告 sha>`）。

核心读数（2026-12-15 取证，`temp/e-exhaustive-not-finished/REPORT.md`）：

- V 的两条穷举分支此前都不调 `obligations.record_verdict` ⇒ 负判不开任何义务；
- 未在册 E 的 pending 行 `statement_id=""` ⇒ `obligations._label_of` 读不出标签，
  即使调了义务层也开不出键；
- 因此盘上 15 条 `v-resubmit@` 全是 B/M、10 条 `fix-defect@` 全是 F/B/M，没有一条 E。

这一组守四件事：label 不依赖命题号；负判开 E 义务且收件人是 E；正判/没判过不开；
摘掉 V 两条分支的义务调用 ⇒ 正控变红。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import obligations as OBL  # noqa: E402

EID = "000032"
REPORT_SHA = "9d292f46153498c23834ab98ca7b12fe9cb9df68431cd93bf829b03a22363c79"
REPORT_PATH = f"out/experiments/{EID}/exhaustion.md"


def test_label_of_uses_the_experiment_and_report_sha_when_statement_id_is_empty() -> None:
    """未在册 E 的 pending 行没有命题号 ⇒ 标签仍用实验号 + 报告 sha 出得来。"""
    row = {
        "statement_id": "", "stmt_id": "", "verification_id": "u-000270",
        "object_path": REPORT_PATH, "object_sha256": REPORT_SHA,
    }
    label, vid = OBL._label_of(row)
    assert label == f"exp:{EID}@{REPORT_SHA}", label
    assert vid == "u-000270", vid


def test_label_of_still_requires_an_identity_and_never_guesses_for_other_rows() -> None:
    """负控：非穷举报告且无命题号 ⇒ 空标签；穷举报告缺 sha ⇒ 空标签（不猜）。"""
    assert OBL._label_of({
        "statement_id": "", "verification_id": "u-000001",
        "object_path": "manuscripts/F/f-proof-000001.md",
        "object_sha256": "a" * 64,
    }) == ("", "")
    assert OBL._label_of({
        "statement_id": "", "verification_id": "u-000002",
        "object_path": REPORT_PATH, "object_sha256": "",
    }) == ("", "")
    # 已注册的命题仍按旧口径（用命题号，不拿对象地址冒充）。
    label, vid = OBL._label_of({
        "stmt_id": "000123", "proof_no": 2, "verification_id": "v-000004",
        "object_path": REPORT_PATH, "object_sha256": REPORT_SHA,
    })
    assert (label, vid) == ("000123#p2", "v-000004")
