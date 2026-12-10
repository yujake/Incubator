# -*- coding: utf-8 -*-
"""判据：`manuscript-claims.json` 的归属格认「实例级绝对编码」（2026-12-10 业主口径）。

业主口径（逐字）：「口径中所有说绝对编码的地方都不是任务号，而应该是实例级绝对编码」。

## 2026-12-10 更正（这一条判据改前的期望值被业主口径取代）

改前（2026-12-09 口径）这一组断言的是「`instance` 格 = 台账号」—— 那一版把动作号
当成了绝对编码。2026-12-10 的业主口径把它换成实例级编码（名册项出生号，同一实例跨
summon 不变），并明确「不是任务号」。所以两格现在分工是：

| 格 | 是什么 |
|---|---|
| `instance_code`（判据键） | 实例级绝对编码：名册项出生号，同一实例跨 summon 不变 |
| `instance` | 与 `instance_code` 同值（兼容既有读者的格名） |
| `task_id` | 记录格：这一份登记是哪一趟写的（不参与归属判定） |
| `roster_name` | 展示格：名册名 / 召唤标签（不参与归属判定） |

判据这一侧改的是喂进去的值（给实例码而不是台账号）与读的格（读 `instance_code`）；
断言强度没有放宽：仍然要求「实例格是码、名字只进展示格」，并且加了「记录格与身份格
分开」这一条（旧版量不到它，因为两格同值）。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 写者登记给了实例码与名册名 | holder 的 `instance_code` = 码、`instance` = 码、`task_id` = 记录、`roster_name` = 名册名 |
| b | 第二笔只有名册名、没有实例码 | `unknown`（判不了），不拿名字兜底；holder 仍是第一条实例的码 |
| c | 身份冲突读数（同名 actor、两个实例各登记一份） | 行上 `instance` 是各自的码，`roster_name` 是同一个名册名 |
"""
from __future__ import annotations

import pathlib

from agentflow import manuscriptids as MID
from agentflow.store import Store

NAME = "F2"
#: 两个实例的出生号（身份）。刻意与下面的动作号不同值 —— 两格同值时，
#: 「读到的是码还是记录」这一条断言量不出来。
CODE_A = "t-000101"
CODE_B = "t-000102"
TASK_A = "t-000271"
TASK_B = "t-000272"
REL = "manuscripts/F/f-proof-000001.md"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def test_a_the_claim_instance_cell_is_the_code(tmp_path: pathlib.Path) -> None:
    """`manuscript-claims.json` 的 `instance_code` 放实例码，名册名进 `roster_name`。"""
    st = _ws(tmp_path)
    got = MID.claim_for_write(st.root, REL, owner="agent-F-" + NAME, task_id=TASK_A,
                              instance=NAME, instance_code=CODE_A,
                              identity={"instance": NAME, "attributed": True,
                                        "conflict": ""})
    assert got["state"] == "free", got
    holder = MID.write_claim_reading(st.root, REL)["holder"]
    assert holder["instance_code"] == CODE_A, holder
    assert holder["instance"] == CODE_A, holder
    # 记录格与身份格分开：台账号只答"哪一趟写的"，不冒充身份。
    assert holder["task_id"] == TASK_A, holder
    assert holder["instance_code"] != holder["task_id"], holder
    assert holder["roster_name"] == NAME, holder


def test_b_a_name_in_the_instance_cell_is_not_a_code(tmp_path: pathlib.Path) -> None:
    """只有名册名、没有实例码 ⇒ 判不了；旧形态（名字当编号）会把这一格写成 `F2`。

    2026-12-10 更正：要量「名字不当码」，登记那一笔必须自己带码（生产写侧的形态）；
    两边都没有码时判据走的是写明了的兼容层（直调 / 老盘），那一档不属于本条。
    """
    st = _ws(tmp_path)
    MID.claim_for_write(st.root, REL, owner="agent-F-" + NAME, task_id=TASK_A,
                        instance=NAME, instance_code=CODE_A)
    got = MID.claim_for_write(st.root, REL, owner="agent-F-" + NAME,
                              instance=NAME,
                              identity={"instance": NAME, "attributed": True,
                                        "conflict": ""})
    assert got["state"] == "unknown", got
    holder = MID.write_claim_reading(st.root, REL)["holder"]
    assert holder["instance_code"] == CODE_A, holder
    assert holder["instance"] != NAME, holder
    assert holder["roster_name"] == NAME, holder


def test_c_the_conflict_reading_keeps_code_and_name_apart(
        tmp_path: pathlib.Path) -> None:
    """冲突读数的两格：`instance` = 实例码，`roster_name` = 名册名。"""
    st = _ws(tmp_path)
    for rel, code, tid in ((REL, CODE_A, TASK_A),
                           ("manuscripts/F/f-proof-000002.md", CODE_B, TASK_B)):
        MID.claim_for_write(st.root, rel, owner="agent-F-" + NAME, task_id=tid,
                            instance=NAME, instance_code=code,
                            identity={"instance": NAME, "attributed": True,
                                      "conflict": "召唤标签='F2' 与名册名='F2' 不一致"})
    reading = MID.write_claim_conflicts(st.root)
    assert reading["count"] == 2, reading
    assert {r["instance"] for r in reading["rows"]} == {CODE_A, CODE_B}, reading
    assert {r["instance_code"] for r in reading["rows"]} == {CODE_A, CODE_B}, reading
    assert {r["task_id"] for r in reading["rows"]} == {TASK_A, TASK_B}, reading
    assert {r["roster_name"] for r in reading["rows"]} == {NAME}, reading
