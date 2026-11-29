# -*- coding: utf-8 -*-
"""ADDR：收件人必须是实例 —— `notify.to` 与 `message` / `handoff` 共用同一处寻址真身。

## 现场（只读取证，真机 `projects/lp-ball-13/14/15`）

提示词教的是「`notify.to` 写名册名 / 绝对编号 / 角色名」（`agent_prompts.py::HANDOFF_PROTOCOL`），
而 `agent_loop.notify_shape_problem` 改前只认 `_known_recipient`（A–H / M / ALL）。
真机上 7 次照教法写下的收件人被同一句拒信打回：

- lp-ball-14：`A` t-000002 → `t-000001`；`B` t-000047 → `t-000041`；`B` t-000142 → `t-000042`
- lp-ball-15：`A` t-000002 → `t-000001`；`A` t-000054 → `D3`；`B` t-000006 → `t-000002`；
  `F` t-000071 → `t-000047`

拒信逐字：``notify.to='t-000001' 不是角色（['A', …]）、也不是主控 M、也不是公共频道 ALL``
⇒ 这一趟没有交接手稿。改的实现面与文案面都在这一份里钉。

## 判据（对应施工单 ④）

- a 名册名 / 绝对编号 ⇒ `notify_reading` 通过、且真的落成手稿；`ALL` ⇒ 拒 + `broadcast_retired`
  + 出路（改前：名册名 / 编号被拒；`ALL` 被形状闸放行，直到写入口才拒 —— 教法与读数两处不符）；
- b 渲染面 / 拒信不再教「给所有人写 ALL」（逐处锚点：`notify_shape_problem`、`handoff` 解码拒信、
  `llmseam` 三张 schema、`manuscripts.write` 的 `ValueError`、`manuscript_tools` 的两处说明）；
- c 三处寻址共用同一处判据：真跑时三条通道都调 `roster_addresses`；静态上只有它一个函数
  同时做「按名 / 按号」的匹配；
- d 反真空：把名册接受分支（`_decode_roster_outcome`）打桩成恒拒 ⇒ a 的前两条当场红。

## 这条判据不测什么

不测真机（不起循环、不花钱）；不测 `message` / `handoff` 的既有寻址判据（它们各有自己的文件）；
不重冻 golden（`tools/manuscript_tools.py` 的说明改动会让 `test_tool_surface_snapshot.py` 红
一档 —— 那是声明面重冻的事，按施工单由合稿路统一做，本文件不碰 `tests/golden/*`）。
"""
from __future__ import annotations

import ast
import pathlib
from typing import Any

import pytest

import test_addressing_is_by_roster_name_not_by_role as A

from agentflow import agent_loop as AL
from agentflow import llmseam as L
from agentflow import manuscripts as MS
from agentflow.tools import manuscript_tools as MT


def _notify(to: str) -> dict[str, str]:
    """一张形状合规的 notify 表（只换收件人那一格）。"""
    return {"to": to, "summary": "交给那一个实例", "body": "## 正文\n一行。"}


def _board(cond: Any, task_id: str) -> list[dict[str, Any]]:
    return [dict(r) for r in cond.open_items_of(task_id)]


# ====================================================================== a 收件人写法

def test_a_a_roster_name_and_an_absolute_id_pass_and_land_on_that_instance(
        tmp_path: pathlib.Path) -> None:
    """判据 a 的前两条：名册名 / 绝对编号 ⇒ 通过，且通知投到写的那一个实例。

    改前红（逐字）：`notify.to='D2' 不是角色（['A', …]）、也不是主控 M、也不是公共频道 ALL`
    —— `notify_reading` 非空 ⇒ 没有 `_do_handoff`、`MS.rows` 为空。
    """
    env = A._env(tmp_path, same_role_children=2)
    loop, cond = env["loop"], env["cond"]
    d1, d2 = env["kids"]
    (name,) = [env["names"][1]]                     # 名册名 `D2`
    for token, by in ((name, "roster_name"), (d2, "task_id")):
        problem = loop.notify_reading({"notify": _notify(token)})
        assert problem == "", (token, problem)
        hand = loop._do_handoff(AL.clean_notify(_notify(token),
                                               address_of=loop._address_of))
        assert hand.get("ok") is True, (token, hand)
        addr = hand.get("addressing") or {}
        assert str(addr.get("addressed_by") or "") == by, (token, addr)
        assert str(addr.get("manuscript_to") or "") == "D", ("手稿台账的收件人面是角色", addr)
    # 两次都只投给 D2 那一个实例（D1 的板必须空）
    assert len(_board(cond, d2)) == 2, _board(cond, d2)
    assert _board(cond, d1) == [], ("只投给写的那一个实例", _board(cond, d1))
    # 角色名那一档照旧通过（不是"只收了新写法"）
    assert loop.notify_reading({"notify": _notify("D")}) == ""


def test_a2_all_is_refused_as_broadcast_retired_with_a_way_out(
        tmp_path: pathlib.Path) -> None:
    """判据 a 的第三条：`ALL` ⇒ 拒 + `broadcast_retired` + 出路；零写入。

    改前：形状闸放行 `ALL`，拒发生在写入口 —— 读数与教法两处不符。
    现在形状闸就拒（同一份 `_BROADCAST_RETIRED_HOW_TO_FIX`），而且一个字节不落。
    """
    env = A._env(tmp_path, same_role_children=2)
    loop = env["loop"]
    for spelled in ("ALL", "all", "#public"):
        problem = loop.notify_reading({"notify": _notify(spelled)})
        assert AL.BROADCAST_RETIRED in problem, (spelled, problem)
        assert _TEXT_FIX in problem, ("拒信必须给出路", spelled, problem)
    assert MS.rows(env["ws"]) == [], ("形状拒不许落手稿", MS.rows(env["ws"]))


def test_a3_an_unknown_name_is_still_refused(tmp_path: pathlib.Path) -> None:
    """负控：收件人不是"什么都收"—— 名册上没有的名字仍受控拒绝，并给可通话名单。"""
    env = A._env(tmp_path, same_role_children=1)
    problem = env["loop"].notify_reading({"notify": _notify("Z9")})
    assert problem, "名册上没有的写法居然通过了"
    assert "名册" in problem or "收件人" in problem, problem


# ====================================================================== b 文案锚点

#: 拒信里"那我该怎么办"那一句（与 `_BROADCAST_RETIRED_HOW_TO_FIX` 同一份真身）。
_TEXT_FIX = "改点具体的人（收件人必须是实例）"


def test_b_no_surface_teaches_writing_all() -> None:
    """判据 b：逐处锚点 —— 渲染面 / 拒信里不再出现「给所有人写 ALL」。

    每一条都按"锚点唯一"取：既有短语消失，也有新短语出现（删掉整句也算破）。
    """
    # ① `notify_shape_problem`：空收件人 / 广播 / 未知写法三档
    empty = AL.notify_shape_problem({"to": "", "summary": "s", "body": "b"})
    assert "给所有人写" not in empty and "名册名" in empty and "绝对编号" in empty, empty
    retired = AL.notify_shape_problem({"to": "ALL", "summary": "s", "body": "b"})
    assert "给所有人写" not in retired and AL.BROADCAST_RETIRED in retired, retired
    assert _TEXT_FIX in retired, retired

    # ② `handoff` 解码拒信（无上下文那一档 —— 模块级单测直接调 `_decode_shape`）
    _key, _payload, problem = AL._decode_shape(
        {"handoff": {"to": "Z9", "summary": "s", "body": "b"}})
    assert problem and "给所有人写" not in problem, problem
    assert "名册" in problem, ("拒信要指到名册名 / 绝对编号", problem)

    # ③ `llmseam` 的三张 schema（收工 / 派活 / 手稿）
    schemas = {name: schema for name, _shape, schema in L.META_FUNCTIONS}
    for schema in (L.NOTIFY_JSON_SCHEMA, L.DISPATCH_NOTIFY_JSON_SCHEMA,
                   schemas["framework_handoff"], schemas["framework_message"]):
        desc = str(schema["properties"]["to"]["description"])
        assert "给所有人写" not in desc and "多目标写" not in desc, desc
        assert "名册名" in desc and "绝对编号" in desc, ("要教三种写法", desc)
        assert f"`{AL.ALL}` 已退场" in desc or "已退场" in desc, desc
        assert AL.BROADCAST_RETIRED in desc, desc

    # ④ `manuscripts.write` 的收件人拒信
    with pytest.raises(ValueError) as caught:
        MS.write(pathlib.Path.cwd() / "temp" / "addr" / "_never_written",
                 sender="B", recipient="Z9", summary="s", body="b")
    text = str(caught.value)
    assert "给所有人写" not in text, text
    assert "退场" in text and AL.BROADCAST_RETIRED in text, text

    # ⑤ `manuscripts.list` 的两处说明（模块 docstring + 参数说明；summary 只讲能力）
    # 2026-11-22（TOOLFACE-CLEAN）：summary 改成三段口径，只讲「列最近的交接手稿」，
    # 「老数据仍可读 / 写入已退场」这一档跟到 `to` 的参数说明（进工具声明）与模块说明里。
    # 判据按语义读整件工具的可见面：summary 不许教 ALL 广播；`to` 的参数说明与模块
    # 说明都必须保留「老数据 + 写入已退场」这两句（删掉整句也算破）。
    adoc = str(MT.__doc__ or "")
    assert "`to=ALL` 表示广播" not in adoc, ("模块说明还在教 ALL 广播", adoc[-500:])
    assert "老数据" in adoc and "写入已退场" in adoc, adoc[-500:]
    spec = MT.manuscripts_list.__tool_spec__
    summary = str(spec.summary)
    param = str(spec.params["properties"]["to"]["description"])
    assert "`ALL` 广播" not in summary and "给所有人写" not in summary, summary
    assert "`ALL`" in param, ("参数说明不再提 ALL ⇒ 老数据那一路没人教", param)
    assert "老数据" in param and "写入已退场" in param, param
    assert "A–H/M/ALL" not in param, param


# ====================================================================== c 一处真身

def test_c_all_three_channels_call_the_same_roster_resolver(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """判据 c（动的一面）：notify / handoff / message 三条通道都真的调 `roster_addresses`。

    `roster_addresses` 是"名册名 / 绝对编号 / 角色名"的唯一解析实现；三条通道各走一次，
    它就必须被调到三次（同一个写法）。任何一条自己另写一份解析，这一条会数不到。
    """
    env = A._env(tmp_path, same_role_children=2)
    loop = env["loop"]
    name = env["names"][1]
    real = AL.roster_addresses
    seen: list[str] = []

    def spy(*args: Any, **kwargs: Any) -> dict[str, Any]:
        seen.append(str(kwargs.get("to") or ""))
        return real(*args, **kwargs)

    monkeypatch.setattr(AL, "roster_addresses", spy)
    assert loop.notify_reading({"notify": _notify(name)}) == ""
    hand = loop._do_handoff(AL.clean_notify(_notify(name), address_of=loop._address_of))
    assert hand.get("ok") is True, hand
    msg = loop._do_message({"to": name, "subject": "s", "body": "b"})
    assert msg.get("ok") is True, msg
    assert seen.count(name) >= 3, ("三条通道没有都走同一处解析", seen)


def test_c2_only_one_body_matches_by_name_or_by_id() -> None:
    """判据 c（静的一面）：`agent_loop.py` 里只有 `roster_addresses` 同时做"按名 / 按号"匹配。

    这是"不许第二份寻址实现"的静态读数：谁再写一个 `by_name` + `by_id` 的函数，
    名单里就会多一个名字。
    """
    src = pathlib.Path(AL.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    owners: list[str] = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        segment = ast.get_source_segment(src, node) or ""
        if "by_name" in segment and "by_id" in segment:
            owners.append(node.name)
    assert owners == ["roster_addresses"], ("寻址判据不止一处实现", owners)

    # 三条通道的收件人那一格都点名同一个解码落点（不是各写一份）
    for fn in (AL.notify_shape_problem, AL.clean_notify, AL._decode_roster_outcome):
        assert "_decode_roster_outcome" in (fn.__doc__ or "") or fn is AL._decode_roster_outcome


# ====================================================================== d 反真空

def test_d_stubbing_the_accepting_branch_makes_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """判据 d：把名册接受分支打桩成恒拒 ⇒ a 的前两条当场红。

    打的是 `_decode_roster_outcome`（三条通道共用的那一个解码落点），不是复制一份旧判据：
    打桩之后角色名那一档照旧通过 —— 说明 a 量的正是"名册写法能不能解析"这条分支。
    """
    env = A._env(tmp_path, same_role_children=2)
    loop = env["loop"]

    def refuse(written: str, _address_of: Any) -> tuple[dict[str, Any], dict[str, Any], str]:
        return ({"to": str(written), "refused": "unknown_roster_name",
                 "candidates": [], "callable": "", "error": "stub：名册解析被摘掉"},
                {}, "stub：名册解析被摘掉")

    monkeypatch.setattr(AL, "_decode_roster_outcome", refuse)
    for token in (env["names"][1], env["kids"][1]):
        problem = loop.notify_reading({"notify": _notify(token)})
        assert problem, ("接受分支被打桩掉之后仍然通过 ⇒ a 量的不是这条分支", token)
    assert loop.notify_reading({"notify": _notify("D")}) == "", \
        "角色名那一档不该被这个桩影响（它不经名册解析）"


if __name__ == "__main__":                                        # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
