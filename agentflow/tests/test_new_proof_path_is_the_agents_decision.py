# -*- coding: utf-8 -*-
"""同一命题要不要新开一条证明路径，由 B 判 —— 框架不算相似度、不给分数。

## 业主口径（2026-12-03，逐字）

「相似度一直都是 llm 判的，咋又成机械判了」／「相似度不必落具体值，直接执行动作。
具体值指类似百分之多少或者多少分」。

## 现场（真机 `paper-rewrite-4`）

签行说"这份稿是第 N 条路径"，而册上 `manuscripts[N]` 已被另一份稿占着。旧实现两档都不对：
按"同一份证明"处理 ⇒ `conflict=append` 覆盖了 #1 的载体（丢掉在册证明）；
一律新开路径 ⇒ 把 B 优化后顶替掉的旧稿又放回册上（业主：「如果你为了形状把已被 B 优化并用
b 稿顶替的 F 稿再放回来反而是错的」）。

## 判据

a 占号时「不给」 `new_proof` ⇒ 受控拒，且拒信把两条出路都写出来（同一份 ⇒ keep；
  另一条路径 ⇒ `new_proof=true`）；
b 拒信里「不许」出现相似度读数（百分比 / 分数 / difflib 之类的机械判据）；
c 给 `new_proof=true` ⇒ 计划走"追加新路径"（原有各份一个字节不动由写口保证）；
d 没有占号时不改老行为（计划照旧）。
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import manuscriptintake as MI  # noqa: E402

_ROW = {"stmt_id": "000010", "proof_text": "在册的正文（B 优化后的那一份）",
        "manuscripts": {"1": "manuscripts/B/b-proof-000000.md",
                        "2": "manuscripts/B/b-proof-000001.md"}}
_READING = {"outcome": MI.EXTRACT_PRESENT, "value": "另一份正文（来源稿）",
            "source": {"sha": "a" * 64, "section": "## 证明", "lines": [3, 9]}}


def _agency():
    from agentflow.agent_b.core import AgentB

    return AgentB.__mro__[0]


def test_a_the_refusal_names_the_two_ways_out():
    got = MI.plan_cells(_ROW, {"proof_text": _READING}, "refuse",
                        family="f-proof", proof_no=1, append_new_path=False)
    cell = got["cells"]["proof_text"]
    assert got["ok"] is False and cell.get("outcome") == "refused", got
    assert "new_proof=true" in str(cell.get("reason") or ""), cell.get("reason")
    assert "keep" in str(cell.get("reason") or ""), cell.get("reason")


def test_b_the_refusal_carries_no_similarity_reading():
    got = MI.plan_cells(_ROW, {"proof_text": _READING}, "refuse",
                        family="f-proof", proof_no=1, append_new_path=False)
    text = str((got.get("cells") or {}).get("proof_text", {}).get("reason") or "")
    for mechanical in ("相似度", "difflib", "%", "0.9", "比例", "score"):
        assert mechanical not in text, (mechanical, text)


def test_c_new_proof_makes_the_plan_append_a_new_path():
    got = MI.plan_cells(_ROW, {"proof_text": _READING}, "refuse",
                        family="f-proof", proof_no=1, append_new_path=True)
    cell = got["cells"]["proof_text"]
    assert got["ok"] is True, got
    assert cell.get("outcome") == "filled", cell
    assert "新" in str(cell.get("reason") or ""), cell.get("reason")


def test_d_without_an_occupied_number_behaviour_is_unchanged():
    row = {"stmt_id": "000010", "proof_text": "", "manuscripts": {}}
    got = MI.plan_cells(row, {"proof_text": _READING}, "refuse",
                        family="f-proof", proof_no=1, append_new_path=False)
    assert got["ok"] is True, got
    assert got["cells"]["proof_text"].get("outcome") == "filled", got


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
