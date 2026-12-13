# -*- coding: utf-8 -*-
"""判据：写权占用随任务结束释放（D2 治本，2026-12-13）。

## 现场（`agentflow/temp/sign-then-fault/REPORT.md` §6 D2）

`runs/manuscript-claims.json` 里 `manuscripts/B/b-proof-000043.md` 的 holder 是
`task_id=t-000230 / instance_code=t-000230`；t-000230 已于 06:15:06 以 `escalated`
收工。改前 `manuscriptids` 全模块没有 release，于是：

- 同一实例的下一次 summon 仍判 `mine`（没问题），但别的实例一律判 `other`
  ⇒ 唯一能改稿的实例已不存在，改稿重签这条路被永久封死；
- t-000230 名下那条 `v-resubmit@` 板项也跟着挂在一个终态号上（③ 的另一半）。

## 四条判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 释放前 | 别的实例 `claim_for_write` = `other`（改前形态，证明占用真的在挡） |
| b | 释放后（正控） | 同一实例 = `mine`；别的实例 = `free` |
| c | 释放留痕 | `runs/manuscript-claims.json` 有 `released_at/by/why`；审计台账追加一行 |
| d | 反真空 | 摘掉释放那一步 ⇒ b 必红（别的实例仍是 `other`） |

## 另有退场钩子

`AgentLoop._settle_items_at_exit` 是生产里唯一每个出口都经过的地方；e 直接调它，
断言它按实例码释放、并把读数写进 `run.notes`。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from agentflow import agent_loop as AL
from agentflow import manuscriptids as MID
from agentflow import schema as S
from agentflow.store import Store
from agentflow.tools.conductor_tools import conductor_for, reset_cache

REL = "manuscripts/B/b-proof-000043.md"
CODE = "t-000230"


def _ws(tmp_path: pathlib.Path) -> Store:
    reset_cache()
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _claim(st: Store, *, owner: str = "agent-B-B1", task: str = CODE,
           code: str = CODE) -> dict[str, Any]:
    return MID.claim_for_write(
        st.root, REL, owner=owner, role="B", task_id=task,
        instance="B1", instance_code=code, store=st)


def _manuscript(st: Store) -> None:
    path = pathlib.Path(st.root) / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 手稿（夹具）\n\n## 命题\n\n设 f 连续。\n\n## 证明\n\n取 delta=epsilon。\n",
                    encoding="utf-8", newline="\n")


def _row(st: Store, task_id: str, *, parent: str = "", role: str = "B",
         instance: str = "B1", status: str = "running") -> None:
    with st.tx("tasks", actor="test", note="fixture") as tx:
        row = S.Task(task_id=task_id, role=role, action="", called_by="D",
                     parent_task_id=(parent or None), depth=3, status=status,
                     instance=instance, started_at="2026-12-13T06:07:17+08:00",
                     artifacts=[], inputs=[]).to_dict()
        tx.upsert("tasks", row, note="fixture")


def test_a_before_release_another_instance_is_blocked(tmp_path: pathlib.Path) -> None:
    """a：释放前，别的实例被占用挡住（改前形态；证明 b 的绿不是空转）。"""
    st = _ws(tmp_path)
    _claim(st)
    got = MID.claim_for_write(st.root, REL, owner="agent-B-B1", role="B",
                              task_id="t-000003", instance="B1",
                              instance_code="t-000003", store=st)
    assert got.get("state") == "other", got


def test_b_after_release_same_is_mine_and_other_is_free(tmp_path: pathlib.Path) -> None:
    """b（正控）：释放后同一实例 `mine`、别的实例 `free`（两个面各用一份干净盘）。"""
    st_same = _ws(tmp_path / "same")
    _claim(st_same)
    rel = MID.release_claims_for(st_same.root, instance_code=CODE, task_id=CODE,
                                 role="B", store=st_same, by="task_exit:B",
                                 reason="收尾")
    assert rel.get("checked") is True and rel.get("count") == 1, rel
    same = MID.claim_for_write(st_same.root, REL, owner="agent-B-B1", role="B",
                               task_id="t-000231", instance="B1",
                               instance_code=CODE, store=st_same)
    assert same.get("state") == "mine", same

    st_other = _ws(tmp_path / "other")
    _claim(st_other)
    MID.release_claims_for(st_other.root, instance_code=CODE, task_id=CODE,
                           role="B", store=st_other, by="task_exit:B",
                           reason="收尾")
    other = MID.claim_for_write(st_other.root, REL, owner="agent-B-B1", role="B",
                                task_id="t-000003", instance="B1",
                                instance_code="t-000003", store=st_other)
    assert other.get("state") == "free", other
    assert str((other.get("holder") or {}).get("instance_code")) == "t-000003", other


def test_c_release_leaves_a_tombstone_and_an_audit_line(tmp_path: pathlib.Path) -> None:
    """c：释放不回退成"删掉"—— 墓碑四格 + 审计台账各一行。"""
    st = _ws(tmp_path)
    _claim(st)
    MID.release_claims_for(st.root, instance_code=CODE, task_id=CODE,
                           role="B", store=st, by="task_exit:B", reason="收尾")

    claims = json.loads((pathlib.Path(st.root) / MID.CLAIMS_REL).read_text(encoding="utf-8"))
    holder = dict(claims["claims"][REL])
    for key in ("released_at", "released_by", "released_why", "released_task_id"):
        assert str(holder.get(key) or "").strip(), holder
    assert holder.get("released_task_id") == CODE, holder

    audit = (pathlib.Path(st.root) / MID.RELEASES_REL).read_text(encoding="utf-8")
    rows = [json.loads(x) for x in audit.splitlines() if x.strip()]
    assert len(rows) == 1, rows
    assert rows[0]["rel"] == REL and rows[0]["instance_code"] == CODE, rows[0]


def test_d_without_the_release_the_other_instance_stays_blocked(tmp_path: pathlib.Path) -> None:
    """d（反真空）：摘掉释放那一步 ⇒ b 的"别的实例 free"必红。"""
    st = _ws(tmp_path)
    _claim(st)
    # 只做"读"不做"释放"——这就是改前那条路（`manuscriptids` 没有 release）。
    other = MID.claim_for_write(st.root, REL, owner="agent-B-B1", role="B",
                                task_id="t-000003", instance="B1",
                                instance_code="t-000003", store=st)
    assert other.get("state") == "other", (
        "摘掉释放之后别的实例仍应被挡住；若这里是 free，b 的绿证明不了释放承重", other)


class _Run:
    def __init__(self) -> None:
        self.notes: list[str] = []


class _Shell:
    """把 `AgentLoop._settle_items_at_exit` 挂到一个只有它要的那几格的壳上。"""

    role = "B"

    def __init__(self, st: Store, task_id: str) -> None:
        self.store = st
        self.my_task_id = task_id
        self.conductor = conductor_for(st)
        self.session_root = pathlib.Path(st.root)
        self.sid = "release-fixture"

    def settle(self, run: _Run) -> None:
        AL.AgentLoop._settle_items_at_exit(self, run=run)


def _holder(st: Store) -> dict[str, Any]:
    return dict(json.loads(
        (pathlib.Path(st.root) / MID.CLAIMS_REL).read_text(encoding="utf-8")
    )["claims"][REL])


def test_e_the_exit_hook_hands_the_claim_to_a_same_family_peer(
        tmp_path: pathlib.Path) -> None:
    """e：退场不释放成无主 —— 同族活实例接手，owner / instance_code 换成它。"""
    st = _ws(tmp_path)
    _row(st, CODE)
    _row(st, "t-000003", instance="B2")
    _claim(st)
    _manuscript(st)
    run = _Run()
    _Shell(st, CODE).settle(run)

    holder = _holder(st)
    assert holder.get("instance_code") == "t-000003", holder
    assert (holder.get("adopted_from") or {}).get("instance_code") == CODE, holder
    assert not holder.get("released_at"), f"收工不许落成 released：{holder}"
    assert any("退场转交写权占用" in n for n in run.notes), run.notes


def test_e2_without_a_same_family_peer_the_exit_marks_orphaned_and_opens_an_obligation(
        tmp_path: pathlib.Path) -> None:
    """e2：真没有同族活实例 ⇒ orphaned + 义务，不是 owner=None 且没有任何读数。"""
    st = _ws(tmp_path)
    _row(st, CODE)
    _claim(st)
    run = _Run()
    _Shell(st, CODE).settle(run)

    holder = _holder(st)
    assert not holder.get("orphaned_at"), f"无主不写 claims：{holder}"
    assert not holder.get("released_at"), holder
    assert holder.get("instance_code") == CODE, holder
    ob = [r for r in st.rows("tasks")
          if str(r.get("input_key") or "").startswith("manuscript-orphan@")]
    assert len(ob) == 1 and ob[0].get("expects") == "work", ob
    assert any("无主 1 条" in n for n in run.notes), run.notes
