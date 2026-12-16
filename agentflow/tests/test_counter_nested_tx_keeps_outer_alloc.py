# -*- coding: utf-8 -*-
"""同线程重入失败的事务不许清掉外层事务的计数器推进（真机 2026-12-16 现场）。

## 现场

`projects/my-research-6` 的 L `formal.record`：外层 `store.tx("experiments")` 里
`alloc_id("experiment", segment="L")` 拿到 `500000`、缓存推进到 `500001`；同一线程上
charge 写回起了一笔 `store.tx`，它取 `counters` 锁就因为**同线程重入**失败（locktrace
`event=reentrant`、`actor=tokenmeter:writeback`、`thread=agentflow-summon-t-000164`）。
`Store.tx` 的 `finally` 无条件把 `self._dirty_counters = None`，于是外层提交时
`_merge_counters_for_commit` 退回盘上的旧值（0）⇒ 合并结果 0（audit 事件
`counters_commit_merged` disk/cache/merged=0、baseline=500000）⇒ `experiment:L` 没前进，
`verify` 报 `counter_behind`。

## 判据

- 正控：外层事务 alloc 之后，一笔同线程重入的 `store.tx` 失败；外层照常提交 ⇒ 计数器
  **必须前进到 已发号 + 1**（本文件的主断言）；
- 反真空：把 `store.py` 的守卫改回"无条件清"（`finally` 里直接赋值）之后，同一条断言
  必须变红（调 `_naive_clear` 的副本做负控）；
- 常态对照：事务体里 alloc 之后抛错（事务真的取过号）⇒ 计数器必须清掉
  （`test_failed_tx_does_not_leak_id_allocation` 已经钉着这一格，这里只顺手再钉一次
  "取过号失败 ⇒ 清"）。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentflow import schema as S
from agentflow.store import Store, StoreError


def _counters(store: Store) -> dict:
    return dict((store.read("counters") or {}).get("counters") or {})


def test_reentrant_failed_tx_does_not_wipe_the_outer_alloc(store: Store) -> None:
    seg = S.segment_for_role("experiment", "L")
    before = _counters(store).get("experiment:L", 0)
    with store.tx("experiments", actor="probe", note="outer") as tx:
        eid = tx.alloc_id("experiment", segment=seg)
        assert int(eid) >= 500000, eid
        with pytest.raises(StoreError):
            with store.tx("tasks", actor="probe", note="inner-reentrant") as _tx2:
                pass          # 取锁就失败（同线程重入）⇒ 从未碰过计数器缓存
        # 反真空：内层失败时，外层那份缓存必须还在（否则下面的终值断言无从谈起）
        dirty = (store._dirty_counters or {}).get("counters") or {}
        assert dirty.get("experiment:L") == int(eid) + 1, (dirty, eid)
    after = _counters(store).get("experiment:L")
    assert after == int(eid) + 1, (
        f"计数器没有前进：发号 {eid}，重入失败之后提交的终值是 {after}（before={before}）。"
        " 这就是真机 counter_behind 的形态：外层 alloc 的推进被一笔取锁就失败的事务清掉了。"
    )


def test_allocated_tx_that_fails_does_clear_the_stash(store: Store) -> None:
    """取过号的失败事务必须清掉缓存：下一次 alloc 从盘上回滚值重新发号，不留空洞。"""
    with pytest.raises(ValueError):
        with store.tx("statements", actor="probe") as tx:
            tx.alloc_id("stmt")
            raise ValueError("事务体失败（夹具）")
    assert store._dirty_counters is None
    assert _counters(store).get("stmt", 0) == 0
    with store.tx("statements", actor="probe") as tx:
        sid = tx.alloc_id("stmt")
    assert sid == S.format_id(0), sid


def _naive_clear_probe(tmp_path: Path, src: Path) -> dict:
    """负控：把 `finally` 改回"无条件清"的盘外副本，跑同一个场景。"""
    import subprocess
    import sys

    pkg = tmp_path / "pkg"
    (pkg / "agentflow").mkdir(parents=True)
    for p in sorted(src.glob("*.py")):
        (pkg / "agentflow" / p.name).write_bytes(p.read_bytes())
    code = (pkg / "agentflow" / "store.py").read_text(encoding="utf-8")
    needle = "            if tx_obj is not None and getattr(tx_obj, \"_alloc_kinds\", None):\n" \
             "                self._dirty_counters = None\n"
    if needle not in code:
        raise AssertionError("负控打不中当前 store.py 的守卫那一行（判据可能是假绿）")
    code = code.replace(needle, "            self._dirty_counters = None\n")
    (pkg / "agentflow" / "store.py").write_text(code, encoding="utf-8")
    ws = tmp_path / "ws"
    script = (
        "import sys, json\n"
        f"sys.path.insert(0, r'{pkg}')\n"
        "from agentflow import schema as S\n"
        "from agentflow.store import Store, StoreError\n"
        f"st = Store(r'{ws}')\n"
        "st.init()\n"
        "with st.tx('experiments', actor='probe') as tx:\n"
        "    eid = tx.alloc_id('experiment', segment=S.segment_for_role('experiment', 'L'))\n"
        "    try:\n"
        "        with st.tx('tasks', actor='probe') as t2:\n"
        "            pass\n"
        "    except StoreError:\n"
        "        pass\n"
        "print(json.dumps({'eid': eid, 'after': (st.read('counters') or {}).get('counters', {}).get('experiment:L')}))\n"
    )
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                         encoding="utf-8", errors="ignore", timeout=120)
    assert out.returncode == 0, out.stderr[-400:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_negative_control_naive_clear_runs_red(tmp_path: Path) -> None:
    """反真空：把守卫撤掉之后同一个场景再现"计数器没前进"。"""
    src = Path(__file__).resolve().parents[1] / "src" / "agentflow"
    got = _naive_clear_probe(tmp_path, src)
    assert got["after"] in (0, None), (
        "负控没跑出现场形态（无条件清之后计数器仍前进了）⇒ 这份判据没有打中缺陷："
        + json.dumps(got, ensure_ascii=False)
    )
