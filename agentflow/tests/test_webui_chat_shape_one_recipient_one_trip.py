# -*- coding: utf-8 -*-
"""CHAT-SHAPE：对话页那两处"读者答不上来"的显示缺陷（本地判据，不入库）。

## 现场（真机 `projects/web-mini-3`，会话 `2026-11-25y`）

   你   插话 → M  M（收件人） · i-000001           2026-11-25T11:55:06+08:00
   主控 主控交付 M · t-000001                       2026-11-25T11:59:46+08:00
   主控 主控交付 M · t-000001                       2026-11-25T11:59:46+08:00   ← 5 步 / 0 步

第一条把收件人印了两遍（标题一处、角色格一处）；后两条同秒、同名、同编号，页面上
分不开是哪一趟。

## 四条判据（全部断言 `readers.chat_face` 的对话行结构，不抓 HTML）

1. 插话行里收件人 `M` 只出现一次（标题只说"插话"，收件人在角色格）；
2. 反真空：把标题改回「插话 → M」（去重改回去）⇒ 同一条判据必红；
3. 两趟夹具（两条 `agent_run_end`，同 `role` / 同 `task_id` / 同 `ts`，一条 5 步一条
   0 步）⇒ 两条交付行的趟次标识不同（`run_seq` 1 / 2，渲染出来的「第 N 趟」也不同）；
4. 0 步那一趟必须带「空跑 / 没有落任何一步」这种如实标注，且与 5 步那趟不同形
   （标题不同、`run_empty` 不同、正文前缀不同），还要证明 5 步那趟配的是"证明"那句
   起跑任务、0 步那趟配的是空跑那句 —— 不是两条都挂同一个趟次。

另有一条护栏：收工行配不上起跑事件时不许猜趟次（`run_seq is None` + 正文说"读不出来"）。
"""

from __future__ import annotations

import pathlib
from typing import Any

from agentflow import sessions as SS
from agentflow.store import Store
from agentflow.webui import readers as R

SID = "shape"


def _workspace(tmp_path: pathlib.Path, events: list[dict[str, Any]]) -> pathlib.Path:
    """一份只有会话事件的工作区（`chat_face` 只读这一份盘）。"""
    root = tmp_path / "ws"
    Store(root).init()
    for ev in events:
        SS.append(root, ev, sid=SID)
    return root


def _face(root: pathlib.Path) -> dict[str, Any]:
    return R.chat_face(root, SID)


def _one(face: dict[str, Any], kind: str) -> dict[str, Any]:
    rows = [line for line in face["lines"] if str(line.get("kind")) == kind]
    assert len(rows) == 1, f"夹具应当恰好一条 {kind}：{face['lines']}"
    return rows[0]


#: 真机那两条 M 的 `agent_run_end` 的形状：同 `role` / 同 `task_id` / 同 `ts`。
_M_TASK = "证明：若有限群 G 的阶为 p^2（p 为素数），则 G 是交换群。"
_M_EMPTY_TASK = "M：这一趟**没有点动作、也没写清是什么活**（调用方要你按职责自己判断）。"
_SAME_TS = "2026-11-25T11:59:46+08:00"


def _two_deliveries() -> list[dict[str, Any]]:
    """两趟 M，收尾落在同一秒：一条 5 步、一条 0 步（与真机同形）。"""
    events: list[dict[str, Any]] = [
        {"kind": "agent_run_start", "role": "M", "task": _M_TASK,
         "task_id": "t-000001", "ts": "2026-11-25T11:53:54+08:00", "summoned_by": "M"},
    ]
    for step in range(5):
        events.append({"kind": "agent_step", "role": "M", "task_id": "t-000001",
                       "index": step, "shape": "tool",
                       "ts": "2026-11-25T11:54:00+08:00"})
    # 空跑那一条起跑：与真趟同号、`summoned_by=user`（对话页不把它印成"起一趟"），
    # 排在两条收工行之前。只看 role / task_id / ts 的话它就是真趟的影子。
    events.append({"kind": "agent_run_start", "role": "M", "task": _M_EMPTY_TASK,
                   "task_id": "t-000001", "ts": _SAME_TS, "summoned_by": "user"})
    events.append({"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                   "steps": 5, "stop_reason": "stop_file", "ts": _SAME_TS,
                   "final": "M 这一趟：主控 M 自己叫停：第 5 步之后收工。"})
    events.append({"kind": "agent_run_end", "role": "M", "task_id": "t-000001",
                   "steps": 0, "stop_reason": "stop_file", "ts": _SAME_TS,
                   "final": "M 这一趟：主控 M 自己叫停：第 0 步之后收工。"})
    return events


def _interjection() -> list[dict[str, Any]]:
    """用户插话那一条事件的真实形状（`agent_loop.interject` 的 payload）。"""
    return [{"kind": "agent_run_start", "role": "M", "task": _M_TASK,
             "task_id": "t-000001", "ts": "2026-11-25T11:53:54+08:00"},
            {"kind": "agent_interjection", "interjection_id": "i-000001",
             "from": "用户", "to": "M", "subject": "派活",
             "body": "派活：这题不需要文献检索，别派 A 去搜。",
             "ts": "2026-11-25T11:55:06+08:00"}]


# ====================================================================== ① 收件人只一次
def _recipient_occurrences(line: dict[str, Any]) -> int:
    """页面上那条线的"头一行"里，收件人出现了几次。

    只拼页面上那几格（`who` / 标题 / 角色格 / 编号格），不抓 HTML：角色格与编号格
    的写法照 `Home.tsx` 的 `roleCell` / `idCell`（`to` 那一支带「（收件人）」、
    `interjection` 那一支带「（插话编号）」），拼出来数一遍 —— 这正是业主截图里
    「插话 → M  M（收件人）」那种重复的读法。
    """
    who = {"user": "你", "conductor": "主控"}.get(str(line["who"]), "团队")
    role = str(line["role"])
    if str(line["role_source"]) == "to":
        role_cell = role if role else "（未记录角色）"
    elif str(line["role_source"]) == "from":
        role_cell = f"{role}（承自发件人）" if role else "（未记录角色）"
    else:
        role_cell = role or "（未记录角色）"
    task_id = str(line["task_id"])
    source = str(line["task_id_source"])
    if source == "interjection":
        id_cell = f"{task_id}（插话编号）" if task_id else "（未记录编号）"
    elif source == "inherited":
        id_cell = f"{task_id}（承自本趟起跑）" if task_id else "（未记录编号）"
    elif source == "event":
        id_cell = task_id or "（未记录编号）"
    else:
        id_cell = "（未记录编号）"
    return f"{who} {line['title']} {role_cell} · {id_cell} {line['ts']}".count("M")


def _assert_recipient_once(face: dict[str, Any]) -> None:
    line = _one(face, "agent_interjection")
    # 结构那一半：收件人只在角色格那一个字段里（标题不许再写一遍）。
    assert line["role"] == "M" and line["role_source"] == "to", line
    assert line["title"] == "插话", f"标题里又写了收件人：{line['title']!r}"
    assert "M" not in str(line["title"]), line["title"]
    assert _recipient_occurrences(line) == 1, (
        f"这一行里收件人出现了 {_recipient_occurrences(line)} 次：{line}")
    # 正控（夹具不是空转）：事件里 `to` 真的写着 M。
    assert line["kind"] == "agent_interjection" and line["task_id"] == "i-000001", line


def test_the_interjection_line_names_the_recipient_exactly_once(tmp_path: pathlib.Path) -> None:
    """判据 ①：插话行里 `M` 只出现一次（标题说"插话"，收件人在角色格）。"""
    _assert_recipient_once(_face(_workspace(tmp_path, _interjection())))


def test_reverse_vacuum_the_old_title_makes_the_same_check_red(
        tmp_path: pathlib.Path, monkeypatch: Any) -> None:
    """判据 ②（反真空）：把去重改回去（标题恢复「插话 → M」，角色格仍写 M（收件人））
    ⇒ 判据 ① 那条检查必须红。

    这一条是"判据 ① 真的钉着去重"的唯一证据：只做正控时，判据写坏了（例如只断言
    `role == "M"`）也照样绿。这里把后端那一句改回改前的写法，检查函数原样再跑一遍。
    """
    root = _workspace(tmp_path, _interjection())
    real = R._chat_line

    def doctored(index: int, event: dict[str, Any]) -> dict[str, Any] | None:
        line = real(index, event)
        if line is not None and str(line.get("kind")) == "agent_interjection":
            line["title"] = f"插话 → {line['role']}"      # ← 改前那一版
        return line

    monkeypatch.setattr(R, "_chat_line", doctored)
    face = _face(root)
    line = _one(face, "agent_interjection")
    assert _recipient_occurrences(line) == 2, "夹具没回到改前的形态（M 应当出现两次）"
    try:
        _assert_recipient_once(face)
    except AssertionError:
        return
    raise AssertionError("把去重改回去了，判据 ① 却仍然绿 ⇒ 它没有钉住这件事")


# ====================================================================== ③ 两趟分得开
def _deliveries(face: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [line for line in face["lines"] if str(line.get("kind")) == "agent_run_end"]
    assert len(rows) == 2, f"夹具应当恰好两条交付：{face['lines']}"
    return rows


def test_two_same_named_deliveries_are_told_apart_by_their_trip(
        tmp_path: pathlib.Path) -> None:
    """判据 ③：同秒、同角色、同编号的两条交付 ⇒ 趟次标识不同（第 1 趟 / 第 2 趟）。

    先钉"这两条在旧读数上真的分不开"（`role` / `task_id` / `ts` 逐字相同）——否则这条
    判据会因为夹具自己就不同而假绿；再钉新那两格。
    """
    face = _face(_workspace(tmp_path, _two_deliveries()))
    first, second = _deliveries(face)
    assert (first["role"], first["task_id"], first["ts"]) == (
        second["role"], second["task_id"], second["ts"]) == ("M", "t-000001", _SAME_TS)
    assert first["run_seq"] == 1, first
    assert second["run_seq"] == 2, second
    # 渲染出来的标识（页面印「第 N 趟」）也不同。
    assert f"第 {first['run_seq']} 趟" != f"第 {second['run_seq']} 趟"
    # 两条都真的带了"哪一趟"的读数，而不是只差一个数。
    assert first["run_task"] and second["run_task"], (first, second)


# ====================================================================== ④ 空跑如实标
def test_the_zero_step_delivery_is_labelled_as_an_empty_run(
        tmp_path: pathlib.Path) -> None:
    """判据 ④：0 步那一趟必须标"空跑 / 没有落任何一步"，且不许与 5 步那趟同形。

    四条一起钉：`run_empty` 分档、标题分档、`run_note` 里那句话、以及配对正确性（5 步
    那趟引的是"证明…"那句起跑任务，0 步那趟引的是空跑那句 —— 不能两条都挂同一个
    趟次、也不能把 5 步记到空跑那一条上）。
    """
    face = _face(_workspace(tmp_path, _two_deliveries()))
    empty = next(line for line in _deliveries(face) if line["run_steps"] == 0)
    normal = next(line for line in _deliveries(face) if line["run_steps"] == 5)

    # 结构分档
    assert empty["run_empty"] is True, empty
    assert normal["run_empty"] is False, normal
    assert empty["run_seq"] == 2 and normal["run_seq"] == 1, (empty, normal)
    # 标题分档：0 步那条不是"交付"
    assert normal["title"] == "主控交付", normal["title"]
    assert empty["title"] != normal["title"], (empty["title"], normal["title"])
    assert "空跑" in empty["title"], empty["title"]
    # 注解（`run_note`）：0 步那条带如实标注，5 步那条不带。
    assert "空跑" in empty["run_note"] and "没有落任何一步" in empty["run_note"], empty["run_note"]
    assert "空跑" not in normal["run_note"], normal["run_note"]
    assert "不是交付" in empty["run_note"], empty["run_note"]
    # 配对正确性：5 步那趟从"证明…"开始；0 步那趟从空跑那句开始。
    assert "这一趟从「证明：若有限群" in normal["run_note"], normal["run_note"]
    assert "没有点动作" not in normal["run_note"], normal["run_note"]
    assert "这一趟从「M：这一趟**没有点动作" in empty["run_note"], empty["run_note"]
    assert "第 1 趟" in normal["run_note"] and "第 2 趟" in empty["run_note"], (normal, empty)
    # 注解不掺进交付原文：`text` 仍是那一趟自己写的那句话。
    assert normal["text"] == "M 这一趟：主控 M 自己叫停：第 5 步之后收工。", normal["text"]
    assert empty["text"] == "M 这一趟：主控 M 自己叫停：第 0 步之后收工。", empty["text"]


# ====================================================================== 护栏：配不上不猜
def test_the_step_counts_pair_each_delivery_with_its_own_start(
        tmp_path: pathlib.Path) -> None:
    """配对按"收工行自报的步数"核，不按两条 end 的出现顺序。

    真机那一段的两条 end 恰好是"5 步在前、0 步在后"，所以只按出现顺序配也配得对 ——
    那会让"步骤核对"这一层没有判据守着。这里把两条 end 的顺序调过来（0 步在前）：
    - 按步数核 ⇒ 0 步那条仍配空跑那条起跑（第 2 趟）、5 步那条仍配真趟（第 1 趟）；
    - 只按出现顺序 ⇒ 0 步会配到真趟（第 1 趟、正文引"证明…"），5 步配到空跑那条
      （第 2 趟、正文引"没有点动作"）—— 下面两条断言正是钉这个的。
    """
    events = _two_deliveries()
    # 把两条收工行调换顺序（其余逐字不动）：0 步那条现在先落盘。
    end5, end0 = events[-2], events[-1]
    events[-2], events[-1] = end0, end5
    face = _face(_workspace(tmp_path, events))
    empty = next(line for line in _deliveries(face) if line["run_steps"] == 0)
    normal = next(line for line in _deliveries(face) if line["run_steps"] == 5)
    assert (normal["run_seq"], empty["run_seq"]) == (1, 2), (normal, empty)
    assert "没有点动作" not in normal["run_note"], normal["run_note"]
    assert "这一趟从「证明：若有限群" in normal["run_note"], normal["run_note"]
    assert "这一趟从「M：这一趟**没有点动作" in empty["run_note"], empty["run_note"]


def test_a_delivery_without_its_start_does_not_guess_a_trip(tmp_path: pathlib.Path) -> None:
    """收工行配不上起跑事件（老数据 / 编号缺失）⇒ 趟次留空，正文说读不出来，不猜。

    这一条守的是"不许为了满分自己编一个趟次"：两条起跑（M，各自有号）、一条没有编号的
    收工行 —— 盘上没有任何证据说它属于哪一趟（与 `task_id_source=missing` 同一条纪律）。
    """
    events = [
        {"kind": "agent_run_start", "role": "M", "task": "第一趟", "task_id": "t-000001"},
        {"kind": "agent_run_start", "role": "M", "task": "第二趟", "task_id": "t-000009"},
        {"kind": "agent_run_end", "role": "M", "final": "不知道属于哪一趟的交付"},
    ]
    face = _face(_workspace(tmp_path, events))
    rows = [line for line in face["lines"] if str(line.get("kind")) == "agent_run_end"]
    assert len(rows) == 1, face["lines"]
    line = rows[0]
    assert line["run_seq"] is None, line
    assert "起跑记录不在盘上" in line["run_note"], line["run_note"]
