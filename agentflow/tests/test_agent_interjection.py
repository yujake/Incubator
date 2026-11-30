# -*- coding: utf-8 -*-
"""插话（`draft/39` §3.11 二 D07，用户 2026-10-05 裁定；2026-10-08 晚收窄）—— 也是 E7 的演练。

历史口径（逐字，2026-10-05）：「D07 没听懂，优雅停不是广播 message 吗？……D07 是"广播"动作没做好，
应该是集体插话发送。」现行口径（所有者 2026-10-08 晚，`draft/84` T18 逐字）：「插话只有 M 可能受到
用户的插话，处理学 dsh。」⇒ 通道收窄成 用户 → 主控 M 一条（"人在中途说话、在最近步边界被 steer"
那一档，对齐 DSH 的 `send_message` 语义）；同伴之间的传话走留言/交接手稿。送达方式一个字没改：
仍然是"下一步开头单列一段【插话】、不打断当前步"。

这一组把四件事钉住（全部离线可复跑）：插话是一次事件、编号由脚本发，只有用户能发、只有 M 收得到
（被拒时零写入）；读者只拿到"自己没读过的那些"；循环在下一步才看到它（当步不被打断）且确实出现
在那一步的提示词里；而框架不分类（2026-11-30 业主裁定：「用词表触发是错误的！！去除这个设计！！
应该 M 自己分析用户语义做这些」）—— 写入侧没有"是不是叫停"那一格，读数也不再按类分叉，
【插话】块对所有插话同一形状。"""
from __future__ import annotations

import json
import os
import pathlib
from typing import Any

from agentflow import schema as S
from agentflow import sessions as SS
from agentflow.agent_loop import (
    LlmBackend, read_interjections, run_role, send_interjection,
)
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry


class _Scripted:
    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies = replies
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        got = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": json.dumps(got, ensure_ascii=False),
                                  "tokens_in": 10, "tokens_out": 10,
                                  "error_detail": "", "error_kind": ""})()


def _world(tmp_path, replies, *, role: str = "D", max_steps: int = 4, on_call=None):
    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    gw = _Scripted(replies)
    if on_call is not None:
        original = gw.complete

        def wrapped(prompt, **kw):
            on_call(len(gw.prompts))
            return original(prompt, **kw)

        gw.complete = wrapped  # type: ignore[assignment]
    backend = LlmBackend(inner=LocalBackend({}), loops={}, session_root=ws,
                         seam_factory=lambda r: LlmSeam(role=r, session_root=ws, gateway=gw,
                                                        price=(0.0, 0.0), sid="ij"),
                         max_steps=max_steps, store=st, sid="ij")
    cond = Conductor(st, backend=backend)
    backend.conductor = cond
    reg = build_registry(store=st, conductor=cond, workspace_root=str(ws)).registry
    backend.registry = reg
    run = run_role(role, "插话演练", store=st, registry=reg, conductor=cond,
                   seam=LlmSeam(role=role, session_root=ws, gateway=gw, price=(0.0, 0.0), sid="ij"),
                   session_root=ws, workspace_root=str(ws), sid="ij",
                   max_steps=max_steps, from_env=False)
    return ws, run, gw


def _final(text: str = "收工") -> dict[str, Any]:
    return {"final": text, "notify": {"to": "M", "summary": text, "body": "完。\n"}}


# ============================================================ 插话本身

def test_an_interjection_is_an_event_with_a_script_allocated_id(tmp_path):
    """插话是一条 `agent_interjection` 事件，编号由脚本顺次发（模型不许自己编号）。"""
    ws = tmp_path / "ws"
    ws.mkdir()
    first, problem = send_interjection(ws, sender="用户", subject="口径变了",
                                       body="只在 n<=5 时成立。", sid="s")
    second, problem2 = send_interjection(ws, sender="用户", subject="叫停",
                                         body="请各自收工。", sid="s")
    assert not problem and not problem2, (problem, problem2)
    assert (first, second) == (f"i-{S.format_id(1)}", f"i-{S.format_id(2)}"), (first, second)
    events, bad = SS.read_session(ws, sid="s")
    assert not bad, bad
    got = [e for e in events if e.get("kind") == "agent_interjection"]
    assert len(got) == 2, got
    # 收件人一律是主控：缺省就是 M（写侧没有 `ALL` 缺省了，显式 `to="ALL"` 也会被拒）
    assert got[0]["to"] == "M" and got[0]["from"] == "用户", got[0]
    # 写入侧不分类（2026-11-30 业主裁定：词表触发是错误的）：第二条的标题就写着「叫停」，
    # 但事件里不许出现"框架判出来这是不是叫停"的那一格 —— 键集两条相同，且都在白名单里，
    # 塞回任何一个分类键都会红。判断权在 M。
    allowed = {"kind", "interjection_id", "from", "to", "subject", "body", "ts",
               "inbox_item_id", "inbox_state", "inbox_note"}
    assert set(got[0]) == set(got[1]), (sorted(got[0]), sorted(got[1]))
    assert set(got[1]) <= allowed, sorted(set(got[1]) - allowed)
    assert got[1]["subject"] == "叫停" and got[1]["body"] == "请各自收工。", got[1]


def test_only_the_user_may_interject_and_only_the_conductor_receives(tmp_path):
    """T18 的权限判据：`sender` 必须是用户、收件人必须是 M；被拒时零写入。

    两条负控各挡一件事：① 主控（或任何角色）不能发插话 —— 那是"同伴传话"，
    它有留言/手稿两条有收件人的落点；② 不能指名别的角色 —— 只有 M 会收到用户的插话。
    """
    ws = tmp_path / "ws"
    ws.mkdir()
    iid, problem = send_interjection(ws, sender="用户", subject="口径变了",
                                     body="正文", sid="s")
    assert iid == f"i-{S.format_id(1)}" and not problem, (iid, problem)
    bad_id, bad = send_interjection(ws, sender="M", subject="叫停",
                                    body="请各自收工。", sid="s")
    assert bad_id == "" and "只有用户能发" in bad, (bad_id, bad)
    bad_id2, bad2 = send_interjection(ws, sender="用户", subject="只给 F",
                                      body="F 的事", to="F", sid="s")
    assert bad_id2 == "" and "只送给主控" in bad2, (bad_id2, bad2)
    events, _bad = SS.read_session(ws, sid="s")
    got = [e for e in events if e.get("kind") == "agent_interjection"]
    assert len(got) == 1, got      # 两次被拒的都没有落盘


def test_only_the_conductor_reads_them_and_only_once(tmp_path):
    """读取侧收口：只有 M 拿得到；读过的再读不给第二次（"念第二遍"与"又来一条"要分得开）。"""
    from agentflow.agent_loop import mark_interjections_seen

    ws = tmp_path / "ws"
    ws.mkdir()
    send_interjection(ws, sender="用户", subject="口径变了", body="正文", sid="s")
    send_interjection(ws, sender="用户", subject="叫停", body="正文", sid="s")
    got_m, bad = read_interjections(ws, "M", sid="s")
    assert not bad and [i["interjection_id"] for i in got_m] == [f"i-{S.format_id(1)}", f"i-{S.format_id(2)}"], got_m
    for role in ("A", "D", "F"):
        got, _problems = read_interjections(ws, role, sid="s")
        assert got == [], f"{role} 不该有这条通道（只有 M 会收到用户的插话）：{got}"
    mark_interjections_seen(ws, "M", [f"i-{S.format_id(1)}"], sid="s", step=3)
    again, _ = read_interjections(ws, "M", sid="s")
    assert [i["interjection_id"] for i in again] == [f"i-{S.format_id(2)}"], again
    events, _bad = SS.read_session(ws, sid="s")
    seen = [e for e in events if e.get("kind") == "agent_interjection_seen"]
    assert seen and seen[0]["step"] == 3 and seen[0]["role"] == "M", seen


# ============================================================ E7：插话在下一步生效

def test_e7_an_interjection_arrives_at_the_next_step_not_mid_step(tmp_path):
    """E7：插话出现在下一步的提示词里（当步不被打断），并落"谁在第几步收到"。

    演练角色是主控 M（T18 之后只有它收得到用户的插话）。
    """
    ws_holder: dict[str, Any] = {}

    def on_call(n: int) -> None:
        # 第一步之后（模型被问第二次之前）发一条插话
        if n == 1:
            send_interjection(ws_holder["ws"], sender="用户", subject="叫停",
                              body="请收工，别再开新的一轮。", sid="ij")

    ws_holder["ws"] = tmp_path / "ws"      # `_world` 用的就是它；on_call 在跑的过程中就会读
    ws, run, gw = _world(tmp_path, [
        {"tool": "table.list", "args": {"table": "tasks"}, "why": "先看一眼"},
        {"tool": "table.list", "args": {"table": "documents"}, "why": "换一件事做"},
        _final("照插话收工"),
    ], on_call=on_call, role="M")
    assert run.stop_reason == "final", run.to_dict()
    # 提示词层面：第一条提示词里没有插话，第二条里有（这就是"下一步开头"）
    prompts = gw.prompts
    assert "【插话】" not in prompts[0] and "【插话】" not in prompts[1], [p[-200:] for p in prompts[:2]]
    assert "【插话】" in prompts[2] and "优先于你自己的计划" in prompts[2], prompts[2][-400:]
    # 事件层面：消费登记带步号 ⇒ "谁在第几步收到"可查
    events, bad = SS.read_session(ws, sid="ij")
    assert not bad, bad
    seen = [e for e in events if e.get("kind") == "agent_interjection_seen"]
    assert seen and seen[0]["step"] == 2 and seen[0]["ids"] == [f"i-{S.format_id(1)}"], seen
    # 读数统一：那条"叫停类才落"的专档已经删掉（2026-11-30：框架不判类型），任何一类插话
    # 都不再落它 —— 这里一条都不许有。
    assert [e for e in events if e.get("kind") == "agent_interjection_effect"] == [], (
        [e.get("kind") for e in events])
    # 反真空：标题里明写「叫停」，块里也不许冒出"（叫停类）"或那段"你必须做的动作"——
    # 旧实现正是靠它们把"停"讲成一句指令，而判断权本该在 M。
    block = prompts[2][prompts[2].index("【插话】"):]
    assert "（叫停类）" not in block, block[-600:]
    assert "这一条是叫停" not in block, block[-600:]
    assert "conductor.stop" not in block, block[-600:]


def test_the_block_is_the_same_whether_the_step_changed_or_not(tmp_path):
    """反真空：删掉分类之后，"插话有没有改变做法"不再是框架的读数 —— 两个方向形状相同。

    旧实现按"框架判成叫停类"才落 `agent_interjection_effect`，`changed_action` 分真/假两向。
    业主 2026-11-30 裁定删掉这套（「用词表触发是错误的！！去除这个设计！！应该 M 自己分析用户
    语义做这些」）。所以同一个问题反过来问：插话之后 M 换不换做法，事件流与【插话】块
    都不许跟着变 —— 一变就说明框架又在替 M 分类/打分。两个方向都造：① 换了一张表；② 照旧
    同一张表。夹具用真机那一趟的形状：subject 恒为「用户插话」，停意写在 body 里。
    """
    def run_case(tmp_path_, *, second_table: str, name: str):
        holder: dict[str, Any] = {}

        def on_call(n: int) -> None:
            if n == 1:
                send_interjection(holder["ws"], sender="用户", subject="用户插话",
                                  body="停止真机", sid="ij")

        holder["ws"] = tmp_path_ / name / "ws"
        # 三步工具 + 收工：插话在第 1 步的 ask 期间落下 ⇒ 它影响的是第 2 步
        # （那一步的回复就是这里第三条），于是"改没改做法"比较的正是第 1 步与第 2 步。
        ws, run, gw = _world(tmp_path_ / name, [
            {"tool": "table.list", "args": {"table": "tasks"}, "why": "先看一眼"},
            {"tool": "table.list", "args": {"table": "tasks"}, "why": "照旧做同一件事"},
            {"tool": "table.list", "args": {"table": second_table}, "why": "接着做"},
            _final(),
        ], on_call=on_call, role="M")
        events, _bad = SS.read_session(ws, sid="ij")
        prompt = next(p for p in gw.prompts if "【插话】" in p)
        return events, prompt[prompt.index("【插话】"):]

    changed_events, changed_block = run_case(tmp_path, second_table="documents", name="changed")
    same_events, same_block = run_case(tmp_path, second_table="tasks", name="same")
    # ① 事件流：两个方向都没有那份专档（一条都不许有）。
    assert [e for e in changed_events if e.get("kind") == "agent_interjection_effect"] == []
    assert [e for e in same_events if e.get("kind") == "agent_interjection_effect"] == []
    # ② 渲染面：两个方向的块逐字相同（同一句插话 ⇒ 同一个块，框架不按"M 做没做"改口）。
    assert changed_block == same_block, (changed_block, same_block)
    # ③ 块里只有用户的原话，没有框架推出来的结论（判断权在 M）。
    assert "停止真机" in changed_block, changed_block
    assert "（叫停类）" not in changed_block, changed_block


def test_a_stop_broadcast_is_a_message_not_an_interjection(tmp_path):
    """接线（2026-11-25 改）：`conductor.stop` 不再广播 —— 叫停只落停机开关。

    旧口径（2026-10-08 晚 T18）是"`notify=True` 时在公共频道发一条留言"；2026-11-16
    工具面退场、2026-11-20 通道面退场（`message`/`handoff` 对 `to=ALL` 受控拒绝
    `broadcast_retired`），而 `conductor.stop` 当时还在绕底层 `send_message` 直接发
    公共留言 —— 那是一条绕过退场的旧形状。现在：开关是唯一机制，通知沿边逐层下发
    （`Conductor.notify_children_of_stop`，各代理在自己的步边界做）。

    为什么改回留言：插话收窄成"只有用户 → M"之后，主控发的叫停不能再走插话
    （`sender="M"` 会被那条权限判据拒掉）；而 D07 当年"留言打断不了在跑的同伴"
    那句已经不成立 —— 步边界的 `_hear()` 会把新留言并进这一步的结果。

    判据：`notified` 是那句「已退役」、公共频道里零 `agent_message`、且没有新的插话。
    """
    from agentflow.tools import ToolError  # noqa: F401  （只为断言类型可用性）

    ws = tmp_path / "ws"
    (ws / "data").mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    cond = Conductor(st, backend=LocalBackend({}))
    reg = build_registry(store=st, conductor=cond, workspace_root=str(ws)).registry
    tool = reg.get("conductor.stop")
    result = tool.handler(reason="user", notify=True)
    data = result.data if hasattr(result, "data") else result
    assert str(data.get("notified") or "").startswith("已退役"), data
    # 零公共留言：这一趟不再产出 `channel="public"` 的代理留言（退场的通道不许被工具绕开）
    # 这一段会话没有显式 sid ⇒ 读"全部会话"再筛公共留言（不允许拿一个假 sid 去读）
    everything: list[dict] = []
    for one in sorted((ws / "sessions").glob("*.jsonl")):
        events, _bad = SS.read_session(ws, sid=one.stem)
        everything.extend(events)
    public = [e for e in everything
              if e.get("kind") == "agent_message" and str(e.get("channel") or "") == "public"]
    assert public == [], public
    # 一句留言都不该有（不管发去哪）：叫停不是"发消息"，是开关 + 沿边通知。
    assert [e for e in everything if e.get("kind") == "agent_message"] == [], (
        "conductor.stop 还在发留言 —— 广播通道 2026-11-20 已退场，工具不许绕开它")
    # 叫停也不许走插话（那条通道只有用户 → M）
    assert [e for e in everything if e.get("kind") == "agent_interjection"] == []
    # 开关必须落了（这才是"让在飞工作停下"的那一件）
    assert (ws / ".agentflow-stop").exists(), "停机开关没落盘"


# ============================================================ 词表没了（业主 2026-11-30 裁定）
#
# 逐字：「用词表触发是错误的！！去除这个设计！！应该 M 自己分析用户语义做这些」
# 同日第二句定了这一笔的边界（只删机制、不加教法）：「不必再教 M 了，它明显是会的」
# ⇒ 这一组守三件事，每件都带反真空：产品面没有那两个已删除的名字；【插话】块逐字等于
# 去掉叫停支之后的既有文本（多加一行"判断指南"也红）；读数侧没有按类分叉的专档。

#: 已删除的两个名字。拼接成串，不写字面量：产品面那条判据要求 0 次，而本文件（判据）
#: 也会被全仓 grep 扫到 —— 写字面量等于让那条判据永远红（自指）。要守的对象不变：
#: 谁把它们塞回产品，判据就红。
_REMOVED_CONSTANT = "INTERJECTION_STOP" + "_MARKERS"
_REMOVED_KEY = "is" + "_stop"

#: 已删除的读数：事件 kind 与它带的"改没改做法"那一格。
_REMOVED_KINDS = ("agent_interjection_effect", "changed_action")

#: 产品面 = 会被交付的目录。`agentflow/tests/` 按 `.gitignore` §16 不随仓库交付，
#: 且判据为了守"它不在"必须写出名字（本仓 `DANGLING_ALLOWED` 已登记同一先例）。
_PRODUCT_DIRS = ("src", "docs", "ui")
_PRODUCT_SUFFIXES = {".py", ".md", ".json", ".jsonl", ".ts", ".tsx", ".html"}
_SKIP_DIRS = {"node_modules", "dist", "__pycache__", ".pytest_cache", ".git", "build"}


def _product_files() -> list[pathlib.Path]:
    root = pathlib.Path(__file__).resolve().parents[1]
    out: list[pathlib.Path] = []
    for top in _PRODUCT_DIRS:
        base = root / top
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for name in filenames:
                path = pathlib.Path(dirpath) / name
                if path.suffix in _PRODUCT_SUFFIXES:
                    out.append(path)
    return out


def test_no_word_list_anywhere_in_the_product():
    """产品面 0 次：写入侧的分类键与驱动它的常量都不在了（反真空：塞回一处 ⇒ 红）。"""
    root = pathlib.Path(__file__).resolve().parents[1]
    files = _product_files()
    # 反真空（测量面）：扫不到文件时"0 次"是假的 —— 先钉住测量面本身够大。
    assert len(files) > 300, f"扫描面只有 {len(files)} 个文件，这条判据会退化成真空"
    hits: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for needle in (_REMOVED_CONSTANT, _REMOVED_KEY):
            if needle in text:
                hits.append(f"{path.relative_to(root)}:{needle}")
    assert hits == [], hits


def test_the_reading_kind_and_its_verdict_key_are_gone_from_the_source():
    """读数侧：src 里没有"叫停类才落"的那个事件 kind，也没有它带的读数键。"""
    root = pathlib.Path(__file__).resolve().parents[1]
    hits = [f"{path.relative_to(root)}:{needle}"
            for path in (root / "src").rglob("*.py")
            for needle in _REMOVED_KINDS
            if needle in path.read_text(encoding="utf-8", errors="replace")]
    assert hits == [], hits


#: 去掉叫停支之后的既有文本（既有 = 删那一支之前就在的三行：抬头、优先级那一句、
#: 每条插话一行）。逐字钉住 —— 不是"包含这些字"。
_EXPECTED_BLOCK = (
    "\n" + "=" * 60 + "\n"
    "【插话】以下是用户/主控发给你的插话，**优先于你自己的计划**（收到它不代表"
    "当前这一步被中断：这一步照常做完，但做之前先按它调整做法）：\n"
    "- [i-000001] 来自 用户：用户插话 —— 优雅停止\n"
    + "=" * 60 + "\n"
)


def _item(body: str = "优雅停止") -> dict[str, str]:
    # 真机形状：web 端的 subject 恒为「用户插话」，停意写在 body 里。
    return {"interjection_id": "i-000001", "from": "用户", "subject": "用户插话", "body": body}


def test_the_block_is_exactly_the_pre_existing_text():
    """逐字相等：删掉那一支之后没有多一行、也没有少一行（加了教法也红）。"""
    from agentflow.agent_loop import _interjection_block

    got = _interjection_block([_item()])
    assert got == _EXPECTED_BLOCK, got
    # 形状复核（反真空的真跑在 temp/rmstop/REPORT.md）：补一句"若正文含「停止」则…"
    # 或补一段"三档语义指南"，都会让上面那句逐字相等变红 —— 相等是整段比，不是子串比。
    with_guide = got.replace(
        "调整做法）：\n",
        "调整做法）：\n【判断】若正文含「停止」则调 conductor.stop；否则按语义分三档。\n")
    assert with_guide != _EXPECTED_BLOCK, "逐字相等没有咬住'多加一段指南'这一档"


def test_the_block_carries_no_framework_verdict_for_a_stop_worded_body():
    """反真空：正文就是「优雅停止」，块里也不许冒出面相（不标类、不指工具）。"""
    from agentflow.agent_loop import _interjection_block

    got = _interjection_block([_item("优雅停止")])
    for banned in ("叫停类", "conductor", "你必须", "这一条是叫停"):
        assert banned not in got, (banned, got)


def test_the_block_is_the_same_shape_for_a_neutral_body():
    """同一段插话换成中性正文：块除正文那一处外同形（框架不按语义打分）。"""
    from agentflow.agent_loop import _interjection_block

    stop = _interjection_block([_item("优雅停止")])
    neutral = _interjection_block([_item("继续，但更多依赖自足证明")])
    assert stop != neutral, "两段正文不同，块却一模一样 —— 夹具或渲染有问题"
    assert stop.replace("优雅停止", "继续，但更多依赖自足证明") == neutral, (stop, neutral)
