# -*- coding: utf-8 -*-
"""会话号缺省必须跟"正在跑的那一场"，不能跟"今天"（跨天真机的教训）。

2026-12-03 现场（`projects/paper-rewrite-4`）：一趟真机 22:13 起跑、08:51 收工，会话号一直
是 `2026-12-02`；00:11 我在 `--sid` 缺省的情况下发插话，CLI 按"当天"写进了
`sessions/2026-12-03.jsonl` —— 命令回"已写入 i-000001"，而「正在跑的 M 一个字都没看到」。
没有任何东西会报错：写成功、文件合法、就是没人读。

判据：

a 有且只有一场在跑（`runs/*-<sid>.pid` 里的 pid 活着）⇒ 缺省解析成那一场；
b `send_interjection` 不给 `sid` ⇒ 事件落进那一场的会话文件（不是当天的）；
c 两场同时在跑 ⇒ 解析成空串 + 点名清单（不许自己挑一场）；
d 没有在跑的 ⇒ 回落当天（旧行为，不许把"没有"变成"写不进去"）；
e 死进程的 pid 文件不算"在跑"；
f 反真空：把"按正在跑解析"摘掉（直接调 `session_id()`）⇒ a/b 红。
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agentflow import agent_loop as AL  # noqa: E402
from agentflow import sessions as SS  # noqa: E402
from agentflow import userio as U  # noqa: E402


def _workspace(tmp_path: pathlib.Path) -> pathlib.Path:
    (tmp_path / "sessions").mkdir(parents=True)
    (tmp_path / "runs").mkdir(parents=True)
    return tmp_path


def _pid_file(root: pathlib.Path, sid: str, pid: int) -> pathlib.Path:
    p = root / "runs" / f"M-{sid}.pid"
    p.write_text(str(pid), encoding="utf-8")
    return p


def test_a_a_single_live_run_wins_over_today(tmp_path):
    root = _workspace(tmp_path)
    _pid_file(root, "2025-01-01", os.getpid())
    sid, problem = SS.resolve_sid(root)
    assert problem == "", problem
    assert sid == "2025-01-01", sid
    assert sid != SS.session_id()


def test_b_the_interjection_lands_in_the_running_session(tmp_path):
    root = _workspace(tmp_path)
    _pid_file(root, "2025-01-01", os.getpid())
    iid, problem = AL.send_interjection(root, sender=U.USER, subject="s", body="b")
    assert problem == "", problem
    assert iid
    landed = json.loads((root / "sessions" / "2025-01-01.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert landed["kind"] == "agent_interjection", landed
    assert not (root / "sessions" / f"{SS.session_id()}.jsonl").exists()


def test_c_two_live_runs_refuse_to_guess(tmp_path):
    root = _workspace(tmp_path)
    _pid_file(root, "2025-01-01", os.getpid())
    _pid_file(root, "2025-01-02", os.getpid())
    sid, problem = SS.resolve_sid(root)
    assert sid == "", sid
    assert "2025-01-01" in problem and "2025-01-02" in problem, problem


def test_d_no_live_run_falls_back_to_today(tmp_path):
    root = _workspace(tmp_path)
    sid, problem = SS.resolve_sid(root)
    assert problem == "", problem
    assert sid == SS.session_id()


def test_e_a_dead_pid_is_not_a_running_run(tmp_path):
    root = _workspace(tmp_path)
    # 999999 这个 pid 在本机不存在（不是"活着"）；写进去也不该被当成在跑。
    _pid_file(root, "2025-01-01", 999999)
    sid, _problem = SS.resolve_sid(root)
    assert sid == SS.session_id(), sid


def test_f_without_the_resolver_the_old_default_is_today(tmp_path, monkeypatch):
    root = _workspace(tmp_path)
    _pid_file(root, "2025-01-01", os.getpid())
    monkeypatch.setattr(SS, "running_sids", lambda _root: ([], ""))
    sid, _problem = SS.resolve_sid(root)
    assert sid == SS.session_id(), sid


def test_g_a_json_pid_record_is_read_like_the_product_writes_it(tmp_path):
    """真机形态：`stopctl` 写的 pid 文件是 JSON 记录，不是一行裸数字。"""
    import json as _json

    root = _workspace(tmp_path)
    path = root / "runs" / "M-2026-12-03.pid"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json.dumps({"pid": os.getpid(), "role": "M", "sid": "2026-12-03",
                                 "instance": "", "started_at": "x", "ppid": 0}),
                    encoding="utf-8")
    sids, why = SS.running_sids(root)
    assert sids == ["2026-12-03"], (sids, why)
    assert SS.resolve_sid(root)[0] == "2026-12-03"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
