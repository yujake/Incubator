"""判据：对话线必须能回答"是哪个绝对编号的哪个角色"（业主 2026-10-21「全面接入」）。

## 钉三件事

1. 每一行都有 `task_id` 与 `task_id_source` 两个键（缺键 = 页面无法显示"谁在说话"）；
2. `task_id_source` 只许是 `event` / `interjection` / `missing` 三值（编号要么来自事件；
   插话那一格印的是它自己的 `i-NNNNNN`、必须标成 `interjection` 才能与台账号分开；
   要么显式标"这条事件没记" —— 不许空着不标，那会让读的人以为"这个代理没有编号"）；
3. 事件里有 `task_id` 的那一行，`task_id_source` 必须是 `event`（负控：
   把有编号的行标成 missing 要红）；
4. 插话那一行：`task_id` 是 `interjection_id`、`task_id_source` 是 `interjection`
   （2026-11-25 CLEAN-AUDIT 接线：改前这一格写死成 `event`，于是页面 `idCell` 的
   `interjection` 那一支（「（插话编号）」）永远走不到，另有一个没人读的
   `task_id_override` 死赋值）。负控：把那一格改回 `event`，本条必红。
"""

from __future__ import annotations

import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow.webui import readers  # noqa: E402


def _lines(events: list[dict]) -> list[dict]:
    out = []
    for i, ev in enumerate(events):
        line = readers._chat_line(i, ev)
        if line is not None:
            out.append(line)
    return out


def test_every_line_carries_the_absolute_id_keys() -> None:
    lines = _lines([
        {"kind": "agent_run_start", "role": "M", "task": "干活", "task_id": "t-000001"},
        {"kind": "agent_message", "from": "M", "to": "D", "channel": "private",
         "body": "派给你", "task_id": "t-000001"},
        {"kind": "agent_run_end", "role": "A", "final": "做完了"},
        {"kind": "agent_interjection", "from": "用户", "to": "M",
         "interjection_id": "i-000001", "body": "停一下"},
    ])
    assert lines, "这四条事件应该都进对话"
    for line in lines:
        assert "task_id" in line, line
        assert "task_id_source" in line, line
        assert line["task_id_source"] in ("event", "interjection", "missing"), line


def test_an_id_from_the_event_is_marked_as_such() -> None:
    """负控：事件里真有编号，却标成 missing（或把编号丢了）⇒ 红。"""
    lines = _lines([{"kind": "agent_run_start", "role": "M", "task": "干活", "task_id": "t-000001"}])
    assert lines[0]["task_id"] == "t-000001"
    assert lines[0]["task_id_source"] == "event"


def test_an_interjection_id_is_marked_as_an_interjection() -> None:
    """插话那一格：编号是 `i-NNNNNN`，来源必须是 `interjection`（不是 `event`）。

    为什么必须分开：`i-000001` 与台账号 `t-000001` 是两个编号空间，混成同一个 `event`
    之后页面只能原样印一个 `i-000001`，读者会把它当成某一趟的台账号（`Home.tsx` 的
    `idCell` 就是按这一格决定要不要括注「（插话编号）」）。改前这一格写死 `event`，
    所以那条括注分支永远走不到 —— 本条钉住"那一格必须是 interjection"。
    """
    lines = _lines([{"kind": "agent_interjection", "from": "用户", "to": "M",
                     "interjection_id": "i-000007", "body": "换个方向"}])
    assert lines, "插话应该进对话"
    assert lines[0]["task_id"] == "i-000007", lines[0]
    assert lines[0]["task_id_source"] == "interjection", lines[0]
    # 没有 interjection_id 的那一条：不许编，也不许留 `event`（它没有编号）。
    bare = _lines([{"kind": "agent_interjection", "from": "用户", "to": "M", "body": "?"}])
    assert bare[0]["task_id"] == "", bare[0]
    assert bare[0]["task_id_source"] == "missing", bare[0]


def test_a_line_without_an_id_says_so_instead_of_pretending() -> None:
    lines = _lines([{"kind": "agent_run_end", "role": "A", "final": "做完了"}])
    assert lines[0]["task_id"] == ""
    assert lines[0]["task_id_source"] == "missing"
