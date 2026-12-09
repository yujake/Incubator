# -*- coding: utf-8 -*-
"""判据：`manuscript-claims.json` 的归属格也认绝对编码（2026-12-09 业主口径）。

业主口径（逐字）：「凡是要识别产物归属哪个实例的地方都要用绝对编码」。

| # | 造什么 | 期望 |
|---|---|---|
| a | 写者登记给了台账号与名册名 | holder 的 `instance` = 台账号，`roster_name` = 名册名 |
| b | 第二笔只有名册名、没有台账号 | `unknown`（判不了），不拿名字兜底；holder 仍是第一条 task 的 |
| c | 身份冲突读数 | 行上 `instance` 是绝对编码，`roster_name` 是名册名 |
"""
from __future__ import annotations

import pathlib

from agentflow import manuscriptids as MID
from agentflow.store import Store

NAME = "F2"
TASK_A = "t-000271"
TASK_B = "t-000272"
REL = "manuscripts/F/f-proof-000001.md"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def test_a_the_claim_instance_cell_is_the_code(tmp_path: pathlib.Path) -> None:
    """`manuscript-claims.json` 的 `instance` 放绝对编码，名册名进 `roster_name`。"""
    st = _ws(tmp_path)
    got = MID.claim_for_write(st.root, REL, owner="agent-F-" + NAME, task_id=TASK_A,
                              instance=NAME,
                              identity={"instance": NAME, "attributed": True,
                                        "conflict": ""})
    assert got["state"] == "free", got
    holder = MID.write_claim_reading(st.root, REL)["holder"]
    assert holder["task_id"] == TASK_A, holder
    assert holder["instance"] == TASK_A, holder
    assert holder["roster_name"] == NAME, holder


def test_b_a_name_in_the_instance_cell_is_not_a_code(tmp_path: pathlib.Path) -> None:
    """只有名册名、没有台账号 ⇒ 判不了；旧形态（名字当编号）会把这一格写成 `F2`。"""
    st = _ws(tmp_path)
    MID.claim_for_write(st.root, REL, owner="agent-F-" + NAME, task_id=TASK_A,
                        instance=NAME)
    got = MID.claim_for_write(st.root, REL, owner="agent-F-" + NAME,
                              instance=NAME,
                              identity={"instance": NAME, "attributed": True,
                                        "conflict": ""})
    assert got["state"] == "unknown", got
    holder = MID.write_claim_reading(st.root, REL)["holder"]
    assert holder["instance"] == TASK_A, holder
    assert holder["instance"] != NAME, holder


def test_c_the_conflict_reading_keeps_code_and_name_apart(
        tmp_path: pathlib.Path) -> None:
    """冲突读数的两格：`instance` = 绝对编码，`roster_name` = 名册名。"""
    st = _ws(tmp_path)
    for rel, tid in ((REL, TASK_A), ("manuscripts/F/f-proof-000002.md", TASK_B)):
        MID.claim_for_write(st.root, rel, owner="agent-F-" + NAME, task_id=tid,
                            instance=NAME,
                            identity={"instance": NAME, "attributed": True,
                                      "conflict": "召唤标签='F2' 与名册名='F2' 不一致"})
    reading = MID.write_claim_conflicts(st.root)
    assert reading["count"] == 2, reading
    assert {r["instance"] for r in reading["rows"]} == {TASK_A, TASK_B}, reading
    assert {r["roster_name"] for r in reading["rows"]} == {NAME}, reading
