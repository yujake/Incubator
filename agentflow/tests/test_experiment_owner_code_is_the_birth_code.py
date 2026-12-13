# -*- coding: utf-8 -*-
"""判据：落 `experiments` 行时，身份格写名册项出生号，不写本趟台账号。

## 现场（2026-12-12，`temp/void-ownership/REPORT.md`）

真机 `projects/my-research-3` 整趟 `verify.void_experiment` 17 次调用、0 次落库，其中
11 次 `row_not_yours`。取证把这件事拆成两处：

1. 撤销写口没把调用方自己的实例级绝对编码交给归属判据（判据键是
   `owner_instance_code`，见 `rowscope.OWNER_CODE`）—— 那一支在
   `agent_e.void_experiment` 里修，判据在
   `tests/test_void_uses_the_callers_own_instance_code.py`；
2. 写侧那一格只在「第一次 summon」的行上与台账号同值，于是没有任何一条判据钉住
   「同一实例的第二趟仍然写首趟那个出生号」。一旦它退回台账号，同一实例的两趟
   就成了两支笔：自己的实验行撤不掉、复用 / 比对读不到自己那一行。

本文件钉第 2 处。反真空（b）真跑一次「把写侧的码换回本趟台账号」，a 的断言当场红。
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import conductor as CON                  # noqa: E402
from agentflow import identity as ID                    # noqa: E402
from agentflow import schema as S                       # noqa: E402
from agentflow import secretary as SEC                  # noqa: E402
from agentflow.agent_e import AgentE                    # noqa: E402
from agentflow.agent_e import run_experiment as RE      # noqa: E402
from agentflow.store import Store                       # noqa: E402

PARENT = "t-000001"
BIRTH = "t-000010"
LATER = "t-000020"
SCRIPT = """\
import json
print("REPRO_RESULT: " + json.dumps({"result": "supports", "evidence_kind": "cross_check",
                                     "observations": {"checked": 3}}))
"""


def _task(st: Store, task_id: str, role: str, parent: str | None) -> None:
    with st.tx("tasks", actor="test") as tx:
        tx.upsert("tasks", {
            "task_id": task_id, "role": role, "action": "",
            "called_by": "M" if parent is None else "D",
            "parent_task_id": parent, "depth": 1 if parent is None else 2,
            "input_key": task_id, "status": "running", "outcome": None,
            "started_at": S.now_iso(), "ended_at": None, "detail": "跑着",
            "instance": "",
        })


def _ws(tmp_path: pathlib.Path) -> tuple[Store, pathlib.Path]:
    """父 + 同一名册项的两趟（`BIRTH` 出生、`LATER` 复用）。"""
    root = tmp_path / "ws"
    st = Store(root)
    st.init()
    _task(st, PARENT, "D", None)
    _task(st, BIRTH, "E", PARENT)
    _task(st, LATER, "E", PARENT)
    sec = SEC.Secretary("D", root=st.root, store=st)
    first = sec.roster_add(owner=PARENT, role="E", task_id=BIRTH, brief="第一件活",
                           want_name="E1")
    assert first.get("problem") == "", first
    again = sec.roster_add(owner=PARENT, role="E", task_id=LATER, brief="第二件活",
                           reuse="E1")
    assert str(again.get("name") or "") == "E1", again
    (root / "code").mkdir(parents=True, exist_ok=True)
    (root / "code" / "probe.py").write_text(SCRIPT, encoding="utf-8", newline="\n")
    return st, root


def _run(st: Store, root: pathlib.Path) -> dict:
    """在第二趟（`LATER`）的上下文里跑一次实验，返回它落的那一行。"""
    with CON.calling_as(LATER, "E", instance="E1"):
        agent = AgentE(st, workspace_root=root, actor="agent-E-E1",
                       config={"max_downloads_per_request": 1})
        agent.run_experiment("落行的身份格要写名册项出生号", "KEY-OWNER-BIRTH-CODE",
                             "code/probe.py")
    return dict(st.rows("experiments")[-1])


def _assert_birth_code(st: Store, row: dict) -> None:
    """这一行的身份格是出生号；台账号只在记录格。"""
    assert str(ID.absolute_identity(st, "E", task_id=LATER)["code"]) == BIRTH
    assert row["owner_instance_code"] == BIRTH, row
    assert row["owner_task"] == LATER, row
    assert row["owner_instance"] == "E1", row
    # 两格不许互换：身份格不是本趟台账号，记录格不是出生号。
    assert row["owner_instance_code"] != LATER, row
    assert row["owner_task"] != BIRTH, row


# ---------------------------------------------------------------- a：正控
def test_a_the_second_summon_writes_the_birth_code(tmp_path: pathlib.Path) -> None:
    """a：同一名册项第二趟落行 ⇒ 身份格是出生号（不是这一趟的台账号）。"""
    st, root = _ws(tmp_path)
    row = _run(st, root)
    _assert_birth_code(st, row)


# ---------------------------------------------------------------- b：反真空
def test_b_anti_vacuum_writing_the_task_id_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """b：把写侧的码换回本趟台账号 ⇒ 同一行读成"另一支笔"，a 的断言当场红。"""
    st, root = _ws(tmp_path)
    original = RE._RunExperiment._writer

    def _as_task(self: Any) -> dict[str, str]:
        got = dict(original(self))
        got["code"] = str(got.get("task_id") or "")          # 写侧退回台账号
        got["instance_code"] = str(got.get("task_id") or "")
        return got

    monkeypatch.setattr(RE._RunExperiment, "_writer", _as_task)
    row = _run(st, root)
    assert row["owner_instance_code"] == LATER, row
    assert row["owner_instance_code"] != BIRTH, row
    with pytest.raises(AssertionError):
        _assert_birth_code(st, row)
