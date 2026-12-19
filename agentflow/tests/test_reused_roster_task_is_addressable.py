# -*- coding: utf-8 -*-
"""复用的子代理（reuse=）接的新任务必须在可通话名册里认得出（2026-12-19 真机）。

现场：M 的 t-000001 名册里 D1 先绑 t-000002，后 `reuse=D1` 接 t-000742；
按设计 `reuse` 只写对照表 index 的 bind（名册正文 add 不动）。`roster_rows`
只折名册正文 ⇒ 可通话成员 D1 的 task_id 还是 t-000002；M 用 t-000742 或 D1
发 guide 都得到 `not_in_roster`（错误串里的可通话清单却明明列着 D1（t-000742））。

修法：roster_rows 在折叠名册正文后，把对照表的「当前 task_id」只读覆盖进
未退役项。名册文件一个字节不改，一项仍是一名；历史任务仍在 face 的 tasks 里。
"""
from __future__ import annotations

import json
import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import secretary as SEC  # noqa: E402
from agentflow.agent_loop import _callable_members  # noqa: E402
from agentflow.conductor import Conductor, LocalBackend  # noqa: E402
from agentflow.secretary import Secretary  # noqa: E402
from agentflow.store import Store  # noqa: E402

TS = "2026-01-01T00:00:00+00:00"


def _env(tmp_path: pathlib.Path) -> dict:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    cond = Conductor(st, policy=None, backend=LocalBackend({}))
    sec = Secretary("M", root=ws, store=st, enable_model=False)
    cond.secretary = sec
    cond.roster_sink = sec
    parent = str(cond.open_top_level_run("M", "顶趟这一趟"))
    return {"ws": ws, "st": st, "cond": cond, "sec": sec, "owner": parent}


def _child(cond: Conductor, parent: str, *, tag: str) -> str:
    return str(cond._write_new_row({
        "role": "D", "action": "run", "called_by": "M",
        "parent_task_id": parent, "depth": 2, "input_key": f"fixture:{tag}",
        "status": "done", "outcome": "ok", "refusal_reason": None, "instance": "",
        "detail": "夹具子代理", "error": None, "started_at": TS, "ended_at": TS,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="fixture:child"))


def test_a_reused_task_is_visible_to_callable_members(tmp_path) -> None:
    env = _env(tmp_path)
    sec, cond, owner = env["sec"], env["cond"], env["owner"]
    t1 = _child(cond, owner, tag="reuse-a")
    t2 = _child(cond, owner, tag="reuse-b")
    first = sec.roster_add(owner=owner, role="D", task_id=t1, brief="第一件活")
    assert first.get("problem") == "", first
    name = str(first.get("name") or "")
    second = sec.roster_add(owner=owner, role="D", task_id=t2,
                            brief="第二件活", reuse=name)
    assert second.get("problem") == "", second

    # 写侧设计不变：名册正文仍只有 add（t1）；reuse 的 bind 只在对照表。
    roster_path = SEC.roster_path(env["ws"], owner)
    raw = [json.loads(x) for x in
           pathlib.Path(roster_path).read_text(encoding="utf-8").splitlines() if x.strip()]
    assert [r.get("task_id") for r in raw] == [t1], raw

    rows, bad = sec.roster_rows(owner)
    assert not bad, bad
    item = next(r for r in rows if r.get("name") == name)
    assert item.get("task_id") == t2, item

    members, problem = _callable_members(sec, owner=owner)
    assert problem == "", problem
    child = next(m for m in members if m.get("name") == name)
    assert child.get("task_id") == t2, child
    assert t2 in {str(m.get("task_id")) for m in members}
