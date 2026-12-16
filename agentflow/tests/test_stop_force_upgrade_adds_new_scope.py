# -*- coding: utf-8 -*-
"""`request_stop_detail(force=True, root_task_id=新支)` 不许被 `upgraded` 早退吞掉第二支。

orchestration 审计 #4：已有子树开关（force=False，作用面 [A]）时，再对 B 发
force 请求，此前走 `if force and not existing["force"]` 的升级分支后直接 return
"upgraded"；B 从未进入 `root_task_ids` / `scope_log`，于是 B 不会被停。契约写的是
"不同支追加（scoped）"与"作用面只许变宽"。
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import stopctl  # noqa: E402

A = "t-AAAAAA"
B = "t-BBBBBB"


def test_force_upgrade_to_a_new_branch_widens_the_scope(tmp_path: pathlib.Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    _payload, first = stopctl.request_stop_detail(
        root, reason="grace-A", by="user", root_task_id=A)
    assert first == "created", first
    _payload, second = stopctl.request_stop_detail(
        root, reason="force-B", by="user", force=True, root_task_id=B)
    assert second == "upgraded", second

    state = stopctl.read_stop(root)
    assert state is not None
    assert stopctl.stop_scopes(state) == [A, B], state
    log = {str(e.get("root_task_id")): e for e in (state.get("scope_log") or [])}
    assert log[B]["force"] is True and log[B]["reason"] == "force-B", log
    assert log[A]["reason"] == "grace-A", log
    assert state.get("root_task_id") == A, state


def test_without_the_widening_the_new_scope_is_swallowed(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把修复摘掉（旧 upgraded 早退）⇒ 同一断言读回只有 A；证明判据咬住这件事。"""
    real = stopctl.request_stop_detail

    def old_force_upgrade(root, *, reason=stopctl.DEFAULT_REASON, by="user",
                          force=False, sid=None, explicit=None, root_task_id=""):
        state = stopctl.read_stop(root, explicit=explicit)
        if state is None or "unreadable" in state:
            return real(root, reason=reason, by=by, force=force, sid=sid,
                        explicit=explicit, root_task_id=root_task_id)
        want = str(root_task_id or "")
        if force and not bool(state.get("force")):
            upgraded = dict(state)
            upgraded.update({"force": True, "escalated_at": stopctl._now_iso(),
                             "escalated_by": str(by or "user")})
            entries = stopctl._scope_log_entries(state)
            for entry in entries:
                if not want or entry["root_task_id"] == want:
                    entry["force"] = True
            if entries:
                upgraded[stopctl.SCOPE_LOG_KEY] = entries
            stopctl._write_stop_payload(stopctl.stop_path(root, explicit), upgraded)
            return upgraded, "upgraded"
        return state, "existing"

    root = tmp_path / "ws"
    root.mkdir()
    assert stopctl.request_stop_detail(root, reason="grace-A", by="user",
                                       root_task_id=A)[1] == "created"
    monkeypatch.setattr(stopctl, "request_stop_detail", old_force_upgrade)
    assert stopctl.request_stop_detail(root, reason="force-B", by="user",
                                       force=True, root_task_id=B)[1] == "upgraded"
    assert stopctl.stop_scopes(stopctl.read_stop(root)) == [A]
