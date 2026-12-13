# -*- coding: utf-8 -*-
"""`charge` 回写合并：同一段负载下 `charge:writeback` 的写次数下降（判据 ④）。

## 现场（`temp/myres3-failures/REPORT.md` §1.4，只读取证）

真机 `my-research-3` 那两个 30 秒窗口里，窗口 A 共 13 次 `tasks` 行提交、其中
8 次是 `tokenmeter:* charge:writeback`：每一笔账都在自己的事务里顺手改写一次
`tasks.tokens/usd`，于是它是 `tasks` 这把锁上最热的写者。

## 这一条判据钉什么

同一段负载（同一张任务行、同样的 12 笔账）跑两遍：
合并关掉时每笔记一次（12 行），合并打开时攒批（首笔立刻写、其余攒到读/结算前刷）。
两条断言成对：

- 写回行数必须下降（合并真的减少了 `tasks` 上的写）；
- 跑完读一次 `tasks`，`tasks.usd` 必须等于账本上该号的汇总（合并挪动的是
  "什么时候写"，不是"写什么"—— 两处分家不许借合并之名发生）。
"""
from __future__ import annotations

from pathlib import Path

from agentflow import chargebatch as CB
from agentflow import locktrace as LT
from agentflow import schema as S
from agentflow import tokenmeter as TM
from agentflow.store import Store

#: 两遍各记几笔账（与真机那 8 次同量级，再多几笔让攒批看得出来）。
CHARGES = 12


def _seed_running_task(store: Store, task_id: str) -> None:
    """造一行 running 的 `tasks`（`_sync_task_usage` 要它才回写）。"""
    row = S.Task(task_id=task_id, role="E", action="run_experiment", called_by="judge",
                 parent_task_id=None, depth=1, input_key=f"merge-{task_id}",
                 status="running", outcome=None, refusal_reason=None, instance="",
                 detail="还没跑完", error=None, started_at=S.now_iso(), ended_at=None,
                 tokens=0, usd=0.0, artifacts=[], inputs=[])
    with store.tx("tasks", actor="judge", note="running 行") as tx:
        tx.upsert("tasks", row.to_dict(), note="running 行")


def _charge_many(store: Store, task_id: str, n: int) -> None:
    """同一张任务行上连记 `n` 笔账（与真机 `tokenmeter:<角色> charge:reason` 同形）。"""
    meter = TM.TokenMeter(store)
    for i in range(n):
        meter.charge(TM.Charge(role="E", scope="reason", tokens_in=100 + i,
                               tokens_out=10, usd=0.001, task_id=task_id,
                               note=f"第 {i} 笔模型调用"))


def _writeback_rows(store: Store) -> int:
    """`charge:writeback` 真的写了几行（事件流口径：一行就是一次 `tasks` 写）。"""
    return len([e for e in store.read_events()
                if str(e.get("table") or "") == "tasks"
                and str(e.get("note") or "") == "charge:writeback"])


def _ledger_usd(store: Store, task_id: str) -> float:
    return round(sum(float(r.get("usd") or 0.0)
                     for r in store.rows("usage_ledger")
                     if str(r.get("task_id")) == task_id), 6)


def _task_usd(store: Store, task_id: str) -> float:
    for row in store.rows("tasks"):
        if str(row.get("task_id")) == task_id:
            return float(row.get("usd") or 0.0)
    raise AssertionError(f"tasks 里没有 {task_id}")


def test_the_charge_writeback_is_coalesced(tmp_path: Path, monkeypatch) -> None:
    """④ 同一段负载下 `charge:writeback` 的写次数下降（合并前 / 合并后各跑一遍）。"""
    def _run(tag: str, merge: bool) -> dict:
        st = Store(tmp_path / tag)
        st.init()
        _seed_running_task(st, "t-000001")
        CB.reset_merge_stats()
        LT.reset()
        if merge:
            monkeypatch.delenv(CB.ENV_MERGE, raising=False)
        else:
            monkeypatch.setenv(CB.ENV_MERGE, "off")
        assert CB.merge_enabled() is merge, (
            f"{tag}：合并开关没有钉住（merge_enabled()={CB.merge_enabled()}）")
        _charge_many(st, "t-000001", CHARGES)
        before_read = _writeback_rows(st)
        task_usd = _task_usd(st, "t-000001")   # 这一次读会先把攒着的刷掉
        return {"rows": _writeback_rows(st), "before_read": before_read,
                "task_usd": task_usd, "ledger_usd": _ledger_usd(st, "t-000001"),
                "stats": CB.merge_stats()}

    separate = _run("separate", merge=False)
    merged = _run("merged", merge=True)

    assert separate["rows"] == CHARGES, (
        f"合并关掉时应当一笔一行（{CHARGES} 行）：{separate}")
    assert merged["rows"] < separate["rows"], (
        f"合并之后写回行数没有下降：合并前 {separate['rows']} / 合并后 {merged['rows']}")
    assert merged["before_read"] <= 2, (
        f"攒批期间不该写出这么多行（读之前）：{merged['before_read']}")
    for one in (separate, merged):
        assert one["task_usd"] == one["ledger_usd"] > 0, (
            f"两处分家了：tasks.usd={one['task_usd']} / ledger={one['ledger_usd']}（{one}）")
    assert int(merged["stats"]["deferred"]) >= CHARGES - 2, merged["stats"]
    assert int(merged["stats"]["rows_written"]) >= 1, merged["stats"]
