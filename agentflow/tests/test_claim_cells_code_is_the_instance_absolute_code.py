# -*- coding: utf-8 -*-
"""判据：`ownership.claim_cells` 读出的是一份稿的写者的实例级绝对编码。

业主口径（2026-12-10，逐字）：「口径中所有说绝对编码的地方都不是任务号，而应该是
实例级绝对编码」。`proof_author_codes` 走 `claim_cells`，所以它的值也必须是实例级
编码（名册项出生号，`identity.INSTANCE_CODE_SOURCE`；同一实例跨 summon / 两个动作
不变），`task_id` 只作「这一份登记是哪一趟写的」记录格。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 同一实例跨两个动作各登记一份稿（码相同、台账号不同） | 两格的 `code` 相同、`task_id` 不同；`code` 不等于任何动作号 |
| b | 同名不同实例（名册名都叫 F2，码不同）各登记一份稿 | 两格的 `code` 不同（名字不参与判定） |
| c | 老行：holder 只有 `task_id` / 名册名、没有 `instance_code` | `checked=True` + `code=""`（unknown），`task_id` 只作记录；不拿动作号兜底 |
| d | 反真空：把码那一格换回动作号（读侧只剩 `task_id`） | a / b 的断言变红（代码读回动作号 ⇒ 判据量得出来） |
"""
from __future__ import annotations

import json
import pathlib

from agentflow import manuscriptids as MID
from agentflow import ownership as OWN
from agentflow.store import Store

#: 两个实例的出生号（身份），刻意与动作号不同值 —— 两格同值时
#: 「读到的是码还是记录」这一条断言量不出来。
CODE_A = "t-000101"
CODE_B = "t-000102"
NAME = "F2"
TASK_A = "t-000271"
TASK_B = "t-000272"
REL_A = "manuscripts/F/f-proof-000001.md"
REL_B = "manuscripts/F/f-proof-000002.md"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _claim(root: pathlib.Path, rel: str, *, task_id: str, code: str) -> dict:
    return MID.claim_for_write(root, rel, owner="agent-F-" + NAME, task_id=task_id,
                               instance=NAME, instance_code=code,
                               identity={"instance": NAME, "attributed": True,
                                         "conflict": ""})


def test_a_same_instance_across_two_actions_keeps_one_code(
        tmp_path: pathlib.Path) -> None:
    """同一实例两个动作 ⇒ `claim_cells` 的码相同、记录格（任务号）不同。"""
    st = _ws(tmp_path)
    assert _claim(st.root, REL_A, task_id=TASK_A, code=CODE_A)["state"] == "free"
    assert _claim(st.root, REL_B, task_id=TASK_B, code=CODE_A)["state"] == "free"
    one = OWN.claim_cells(st.root, REL_A)
    two = OWN.claim_cells(st.root, REL_B)
    assert one["checked"] and two["checked"], (one, two)
    assert one["code"] == two["code"] == CODE_A, (one, two)
    assert one["task_id"] == TASK_A and two["task_id"] == TASK_B, (one, two)
    # 码是身份、任务号只是记录：两格不同值，别把记录读成身份。
    assert {one["code"], two["code"]} != {one["task_id"], two["task_id"]}, (one, two)


def test_b_same_name_two_instances_have_different_codes(
        tmp_path: pathlib.Path) -> None:
    """同名不同实例（名册名都叫 F2）⇒ `claim_cells` 的码不同。"""
    st = _ws(tmp_path)
    assert _claim(st.root, REL_A, task_id=TASK_A, code=CODE_A)["state"] == "free"
    assert _claim(st.root, REL_B, task_id=TASK_B, code=CODE_B)["state"] == "free"
    one = OWN.claim_cells(st.root, REL_A)
    two = OWN.claim_cells(st.root, REL_B)
    assert one["code"] == CODE_A and two["code"] == CODE_B, (one, two)
    assert one["code"] != two["code"], (one, two)
    # 名字只进展示格，并且不是码。
    assert one["roster_name"] == two["roster_name"] == NAME, (one, two)


def test_c_an_old_row_without_the_code_is_unknown(tmp_path: pathlib.Path) -> None:
    """老行只带 `task_id` / 名册名 ⇒ `code=""`（unknown），不拿动作号兜底。"""
    st = _ws(tmp_path)
    claims = MID.claims_path(st.root)
    claims.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": 1,
               "claims": {REL_A: {"owner": "agent-F-" + NAME, "task_id": TASK_A,
                                  "instance": NAME,
                                  "at": "2026-12-01T09:00:00+08:00"}}}
    with open(claims, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    got = OWN.claim_cells(st.root, REL_A)
    assert got["checked"] is True, got
    assert got["code"] == "", got
    assert got["source"] == "", got
    # 记录格照读（"哪一趟写的"仍可查），但它不是身份。
    assert got["task_id"] == TASK_A, got
    assert got["code"] != TASK_A, got
    assert got["why"], got


def test_d_anti_vacuum_swapping_the_code_back_to_the_task_id_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空（真跑）：读侧把码那一格换回 `task_id` ⇒ a / b 的断言变红。"""
    st = _ws(tmp_path)
    assert _claim(st.root, REL_A, task_id=TASK_A, code=CODE_A)["state"] == "free"
    real = MID.write_claim_reading

    def _by_task(root, rel):
        got = dict(real(root, rel))
        holder = dict(got.get("holder") or {})
        if str(holder.get("instance_code") or "").strip():
            holder["task_id"] = str(holder["instance_code"])
            holder.pop("instance_code", None)
        got["holder"] = holder
        return got

    monkeypatch.setattr(MID, "write_claim_reading", _by_task)
    got = OWN.claim_cells(st.root, REL_A)
    # 旧口径（拿 task_id 当码）会读回 t-000101 —— 第一条断言就红。
    assert got["code"] != CODE_A, got
    assert got["code"] == "", got
    # 记录格仍在，证明"不兜底"不是把记录格扔了。
    assert got["task_id"] == CODE_A, got
