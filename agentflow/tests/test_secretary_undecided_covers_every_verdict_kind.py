# -*- coding: utf-8 -*-
"""判据：每个判断类别在「没查成」时都落到'没查成'色的词，不是派活轴的「建议重排」。

2026-12-16 只读审计（prompt-efghvlm 第 4 条）：`proposition_identity` 在 `JUDGE_VERDICTS`
里、却漏在 `_JUDGE_UNDECIDED` 里 ⇒ `_record_judge` 的缺省把它写成「建议重排」（错轴），
而 `secretary_prompts` 承诺框架把它当「没判成」处理。
"""
from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import secretary_vocab as V  # noqa: E402


def test_proposition_identity_undecided_is_unchecked_not_redispatch() -> None:
    assert V._JUDGE_UNDECIDED.get("proposition_identity") == V.JUDGE_UNCHECKED


def test_every_verdict_kind_either_has_an_undecided_word_or_keeps_the_redispatch_default() -> None:
    missing = [kind for kind, verdicts in V.JUDGE_VERDICTS.items()
               if kind not in V._JUDGE_UNDECIDED and "建议重排" not in verdicts]
    assert missing == [], missing
