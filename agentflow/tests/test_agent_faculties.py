"""耳朵与草稿本：公共频道、私聊准入、运行中收信、只读角色的手。

## 为什么这几条单独成一组

`draft/28` §180 把"智能体面对的不该是一堆按钮"拆成十项官能。其中三项有结构性的一面，
不是改提示词就能有的，必须落到代码上并有判据：

- 耳朵：消息有频道（公共 / 私聊），私聊要有协作边才成立；
  而且运行中新到的消息必须在下一条 prompt 里出现（耳朵一直开着），不是"下次运行再说"。
- 手：只读角色（C / H）在数据面上被结构性禁止写，但草稿本要有（写思考不算写数据）。
- 脑子/讨论：讨论的产物必须落盘（草稿本或台账），否则"讨论过"无法事后核对。

替身模型与 `tests/test_agent_loop.py` 同款：`complete(prompt, *, scope, system)`。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from agentflow import schema as S
from agentflow import capabilities as C
from agentflow import sessions as SS
from agentflow.agent_loop import (ALL, LlmBackend, inbox_digest, message_source,
                                 note_path, notebook_digest, read_messages, run_role,
                                 send_message, write_note)
from agentflow.conductor import Conductor, LocalBackend
from agentflow.llmseam import LlmSeam
from agentflow.store import Store
from agentflow.tools import build_registry

LOOPS: dict[tuple[str, str], dict[str, Any]] = {("D", "consider"): {}}


class ScriptedGateway:
    """照剧本回答的替身模型；可以在第 n 次调用时做一件"外部事件"（模拟运行中来信）。"""

    spec = type("Spec", (), {"model": "scripted", "api_key": "fake"})()

    def __init__(self, replies: list[str], *, on_call: Any = None) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []
        self.on_call = on_call

    def complete(self, prompt: str, *, scope: str = "", system: str | None = None,
                 **kw: Any) -> Any:
        self.prompts.append(prompt)
        if self.on_call is not None:
            self.on_call(len(self.prompts))
        text = self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]
        return type("Reply", (), {"ok": True, "text": text, "tokens_in": 5, "tokens_out": 5,
                                  "error_detail": "", "error_kind": ""})()


def _ws(tmp_path: pathlib.Path) -> tuple[Store, Any, Conductor, Any]:
    """造一个工作区 + 主控 + 工具层（角色对象不接线，模型驱动的动作走循环）。"""
    st = Store(tmp_path / "ws")
    st.init()
    backend = LlmBackend(inner=LocalBackend({}), loops=LOOPS, session_root=st.root,
                         seam_factory=lambda role: LlmSeam(role=role, session_root=st.root,
                                                           gateway=None, sid="t"),
                         store=st, sid="t")
    cond = Conductor(st, backend=backend)
    backend.conductor = cond
    registry = build_registry(store=st, conductor=cond, workspace_root=str(st.root)).registry
    backend.registry = registry
    return st, registry, cond, st.root


def _run(tmp_path: pathlib.Path, role: str, replies: list[str], *, on_call: Any = None,
         task: str = "干活", max_steps: int = 4) -> Any:
    st, registry, cond, root = _ws(tmp_path)
    gw = ScriptedGateway(replies, on_call=on_call)
    return run_role(role, task, store=st, registry=registry, conductor=cond,
                    seam=LlmSeam(role=role, session_root=root, gateway=gw, price=(0.0, 0.0),
                                 sid="t"), workspace_root=str(root), sid="t",
                    max_steps=max_steps, from_env=False)


def test_the_public_channel_is_retired_and_only_legacy_rows_reach_the_team(
        tmp_path: pathlib.Path):
    """公共频道已退场：写侧只允许逐条发给具体角色；旧 public 行仍按"直接子级"可见。

    2026-11-20 / 2026-11-25 两次裁定之后，代理的写入口不再接受 `to=ALL`（受控拒绝
    `broadcast_retired`），`send_message` 也把 `channel` 写死成 `private` —— 新写入
    不再产生 `channel="public"` 的留言。要给多人就逐条写（"逐子板项 / 沿边下发"），
    不是一次全树广播。

    这一条按新形状重写（不是放宽），三面都要钉住：

    · 写入口：`to=ALL` 受控拒（`broadcast_retired`），`to="A"` 放行；
    · 新写入：逐条发给两个直接子级 ⇒ 各自收得到、都是 `private`、不是它的子级收不到、
      说话人自己不回灌；
    · 读侧兼容：一条历史 `channel="public"` 行仍按"发信人是我的直接父"可见
      （`visibility="instance"`），`message_source` 仍读成 `broadcast`。
    """
    from agentflow.agent_loop import _broadcast_retired_refusal

    st, _registry, cond, root = _ws(tmp_path)
    speaker = cond.open_top_level_run("C", "定口径")
    for role, key in (("A", "fac@a"), ("D", "fac@d")):
        cond._write_new_row({
            "task_id": "", "role": role, "action": "run_once", "called_by": "C",
            "parent_task_id": speaker, "depth": 2, "input_key": key, "status": "running",
            "outcome": None, "refusal_reason": None, "instance": "", "detail": f"{role} 这一支",
            "error": None, "started_at": "2026-10-09T00:00:00+08:00", "ended_at": None,
            "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        }, note=f"start:{role}.run_once")

    # ① 写入口：广播受控拒，具体收件人放行。
    refused = _broadcast_retired_refusal(to=ALL, shape="message")
    assert refused.get("refused") == "broadcast_retired", refused
    assert _broadcast_retired_refusal(to="A", shape="message") == {}

    # ② 新写入：逐条发给直接子级 ⇒ private、各自收得到；H/M 与 C 收不到。
    sent: dict[str, str] = {}
    for role in ("A", "D"):
        msg_id, problem = send_message(root, sender="C", to=role, subject="口径",
                                       body="我把'度数'定义成去重后的邻居数", sid="t",
                                       from_task_id=speaker)
        assert problem == "" and msg_id, (role, problem)
        sent[role] = msg_id
    for role in ("A", "D"):
        msgs, problems = read_messages(root, role, sid="t", parent_task_id=speaker)
        assert not problems, problems
        mine = [m for m in msgs if m["from"] == "C"]
        assert [m["msg_id"] for m in mine] == [sent[role]], (role, mine)
        assert all(m["channel"] == "private" for m in mine), (role, mine)
    for role in ("H", "M"):
        other, _ = read_messages(root, role, sid="t", parent_task_id="")
        assert not [m for m in other if m.get("from") == "C"], (role, "不是它的子级 ⇒ 收不到")
    own, _ = read_messages(root, "C", sid="t", parent_task_id="")
    assert not [m for m in own if m.get("from_task_id") == speaker], "自己说的话不该回灌到自己"

    # ③ 读侧兼容：历史 public 行仍按"直接子级"可见（新写不再产出它，旧行不许读丢）。
    _path, problem = SS.append(root, {
        "kind": "agent_message", "msg_id": f"m{S.format_id(99)}", "from": "C", "to": ALL,
        "subject": "口径", "body": "历史公共频道行", "reply_to": "",
        "channel": "public", "from_task_id": speaker,
    }, sid="t")
    assert problem == "", problem
    for role in ("A", "D"):
        msgs, _ = read_messages(root, role, sid="t", parent_task_id=speaker)
        legacy = [m for m in msgs if m["msg_id"] == f"m{S.format_id(99)}"]
        assert legacy and legacy[0]["visibility"] == "instance", (role, legacy)
        assert message_source(legacy[0])["kind"] == "broadcast", legacy[0]
    for role in ("H", "M"):
        msgs, _ = read_messages(root, role, sid="t", parent_task_id="")
        assert not [m for m in msgs if m["msg_id"] == f"m{S.format_id(99)}"], (
            role, "历史 public 行也只给发信人的直接子级")
    assert st is not None


def test_private_message_needs_a_collaboration_edge(tmp_path: pathlib.Path):
    """负控（结构性）：没有协作边的两个角色不许私聊，理由要能读。"""
    st, registry, cond, root = _ws(tmp_path)
    gw = ScriptedGateway([json.dumps({"message": {"to": "H", "subject": "悄悄话",
                                                  "body": "私下说"}}, ensure_ascii=False),
                          json.dumps({"final": "知道了", "evidence": [], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}}, ensure_ascii=False)])
    run = run_role("C", "试着私聊 H", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="C", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="t"), workspace_root=str(root), sid="t", from_env=False)
    step = run.steps[0]
    assert step.shape == "message" and step.result.get("ok") is False, step.result
    assert "没有协作边" in str(step.result.get("error")), step.result
    events, _ = SS.read_session(root, sid="t")
    # 判据是"被拒的那条私聊不许留下消息"（不是"这一趟不许有任何消息"）：收工时的强制
    # `notify` 会让框架给 M 发一条 `[手稿 NNNN]` 的留言 —— 那是应该留下的那条。
    leaked = [e for e in events if e.get("kind") == "agent_message"
              and "悄悄话" in str(e.get("subject") or "")]
    assert not leaked, leaked


def test_a_partner_private_message_is_refused_by_the_roster(tmp_path: pathlib.Path):
    """负控（名册先于协作边）：D 与 E 有协作边，但 E 不在 D 的名册上 ⇒ 受控拒绝，且回执照实说。

    两条事实同时成立，判据量的是"哪一条先落地"：
    - D 与 E 之间确实有协作边（`capabilities.ALLOWED_EDGES`）；
    - 业主 2026-10-19 的名册口径是"只有父与子能通话"，而这一趟 D 名下没有 E 这个实例
      （没派活 ⇒ 名册是空的）⇒ `message.to="E"` 被 `not_in_roster` 拒掉，一条都没落盘。

    改名与改期望的由来（旧名 `test_private_message_between_partners_is_allowed`）：
    旧期望是"`messages_sent == ["E"]` 且 E 读得到"。旧期望把尝试当成功（2026-10-22 查实）：
    改前它只有第一个断言"通过"，通过的原因正是那条缺陷 —— `messages_sent` 只数
    `shape == "message"` 的步，不看那一步的 `result`，于是"被拒"被读成"发成了"，而
    E 的收件箱一直是空的。现在断言真实发生的事：一条被拒、E 的收件箱仍为空、
    回执上 `messages_sent` 为空而 `messages_refused` 点名收件人与理由码。
    """
    st, registry, cond, root = _ws(tmp_path)
    assert "E" in C.ALLOWED_EDGES["D"] and "D" in C.ALLOWED_EDGES["E"]
    gw = ScriptedGateway([json.dumps({"message": {"to": "E", "subject": "约束",
                                                  "body": "只在 n<=5 时成立"}},
                                     ensure_ascii=False),
                          json.dumps({"final": "发好了", "evidence": [], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}}, ensure_ascii=False)])
    run = run_role("D", "把约束告诉 E", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="D", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="t"), workspace_root=str(root), sid="t", from_env=False)
    step = run.steps[0]
    assert step.shape == "message" and step.result.get("ok") is False, step.result
    assert step.result.get("refused") == "not_in_roster", step.result

    # 回执不许把"尝试过"读成"发成了"：没落成就一个字都不进 `messages_sent`
    assert run.messages_sent == [], run.to_dict()
    refused = run.messages_refused
    assert len(refused) == 1, refused
    assert refused[0]["to"] == "E" and refused[0]["refused"] == "not_in_roster", refused
    assert refused[0]["receipt"] == "unknown", refused

    # 现场：E 的收件箱一直是空的（改前那条断言反的是这件事真的发生了）
    msgs, problems = read_messages(root, "E", sid="t")
    assert msgs == [] and not problems, (msgs, problems)


def test_a_message_arriving_mid_run_is_heard_in_the_next_step(tmp_path: pathlib.Path):
    """正控（耳朵一直开着）：运行中到的消息，必须在下一步的 prompt 里出现。

    S6-a 之后这条改用私聊送来（`E → D`）：这一条量的是"运行中到达的消息
    在下一步被听到"这件事，与频道无关；而公聊的可见面现在是"发信人的直接子代理"
    （业主 T20/T21），拿一条公聊来测这个会把两件事混在一起。
    """
    st, registry, cond, root = _ws(tmp_path)

    def on_call(n: int) -> None:
        if n == 1:      # 第一次调用之后，别人才把消息发进来
            send_message(root, sender="E", to="D", subject="反例",
                         body="n=6 时结论不成立，别写死", sid="t")

    gw = ScriptedGateway([json.dumps({"tool": "table.list", "args": {"table": "tasks"}},
                                     ensure_ascii=False),
                          json.dumps({"final": "收到反例，改口径", "evidence": [], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}},
                                     ensure_ascii=False)], on_call=on_call)
    run = run_role("D", "被反驳后改做法", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="D", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="t"), workspace_root=str(root), sid="t", max_steps=3,
                   from_env=False)
    assert run.stop_reason == "final"
    heard = run.steps[0].result.get("新消息") or []
    assert heard and "n=6" in str(heard[0].get("body")), run.steps[0].result
    assert "n=6" in gw.prompts[1], "第二步的 prompt 里必须带上新到的消息"
    msgs, _ = read_messages(root, "D", sid="t")
    assert msgs and msgs[0]["delivered"] is True, "听过之后要登记投递"


def test_the_notebook_works_even_for_read_only_roles(tmp_path: pathlib.Path):
    """正控（手）：只读角色也能写草稿本，而且写下的思考会进下一次的 prompt。"""
    st, registry, cond, root = _ws(tmp_path)
    gw = ScriptedGateway([json.dumps({"note": "我怀疑'度数'的定义与 C 的口径不一致"},
                                     ensure_ascii=False),
                          json.dumps({"final": "先记下", "evidence": [], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}}, ensure_ascii=False)])
    run = run_role("C", "想清楚再说", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="C", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="t"), workspace_root=str(root), sid="t", from_env=False)
    assert run.steps[0].shape == "note" and run.steps[0].result.get("ok") is True
    text = note_path(root, "C").read_text(encoding="utf-8")
    assert "度数" in text, text
    assert "度数" in notebook_digest(root, "C")
    assert "度数" in gw.prompts[1], "草稿本要出现在下一步的 prompt 里"
    events, _ = SS.read_session(root, sid="t")
    assert any(e.get("kind") == "agent_note" and e.get("role") == "C" for e in events)


def test_a_read_only_role_still_cannot_write_the_data_plane(tmp_path: pathlib.Path):
    """负控（不许顺手破坏只读不变式）：C 的数据面写操作必须被工具层拒。"""
    st, registry, cond, root = _ws(tmp_path)
    gw = ScriptedGateway([json.dumps({"tool": "table.delete",
                                      "args": {"table": "relations", "id": "0000"}},
                                     ensure_ascii=False),
                          json.dumps({"final": "被拒了", "evidence": [], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}}, ensure_ascii=False)])
    run = run_role("C", "试着删一行", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="C", session_root=root, gateway=gw, price=(0.0, 0.0),
                                sid="t"), workspace_root=str(root), sid="t", from_env=False)
    assert run.steps[0].shape == "tool" and run.steps[0].result.get("ok") is False, run.steps[0]
    assert "role" in str(run.steps[0].result.get("error") or "").lower() or \
        run.steps[0].result.get("error"), run.steps[0].result


def test_the_notebook_digest_is_bounded_and_reports_an_empty_book(tmp_path: pathlib.Path):
    """负控（不许真空）：空草稿本要如实说空；写多了只取最近几条。"""
    root = tmp_path / "ws"
    root.mkdir()
    assert notebook_digest(root, "D") == "（草稿本还是空的）"
    for i in range(9):
        path, problem = write_note(root, "D", f"第 {i} 条判断")
        assert problem == "" and pathlib.Path(path).is_file()
    digest = notebook_digest(root, "D", limit=3)
    assert "第 8 条" in digest and "第 5 条" not in digest, digest
    assert len(digest.splitlines()) == 3


def test_a_child_run_leaves_its_full_output_on_disk_for_the_parent_to_read(tmp_path: pathlib.Path):
    """正控（眼睛的用武之地）：子循环的完整产出落盘，父拿到的是路径而不是被截断的摘要。

    真机实测（2026-09-29）：M 拿到的 D 的结论被摘要截断，只能发留言去问已经结束的 D。
    正确做法是把长产出放磁盘、把路径给上游 —— 上游有 fs.read 这只眼睛。
    """
    st, _registry, _cond, root = _ws(tmp_path)
    child_gw = ScriptedGateway([json.dumps({"final": "结论正文：这三条断言证据最弱",
                                            "evidence": ["k-0001"], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}}, ensure_ascii=False)])
    backend = LlmBackend(inner=LocalBackend({}), loops=LOOPS, session_root=root,
                         seam_factory=lambda role: LlmSeam(role=role, session_root=root,
                                                           gateway=child_gw, price=(0.0, 0.0),
                                                           sid="t"),
                         store=st, sid="t")
    cond = Conductor(st, backend=backend)
    backend.conductor = cond
    registry = build_registry(store=st, conductor=cond, workspace_root=str(root)).registry
    backend.registry = registry
    m_gw = ScriptedGateway([json.dumps({"summon": {"role": "D", "task": "派活：把这件事办掉",
                                                    "params": {"qid": "q-1"}}},
                                       ensure_ascii=False),
                            json.dumps({"final": "读到了", "evidence": [], "notify": {"to": "M", "summary": "收工：见 final", "body": "## 结论\n见 final。\n## 依据\n（见这一趟的步骤）\n"}}, ensure_ascii=False)])
    run = run_role("M", "派 D 并读它的全文", store=st, registry=registry, conductor=cond,
                   seam=LlmSeam(role="M", session_root=root, gateway=m_gw, price=(0.0, 0.0),
                                sid="t"), workspace_root=str(root), sid="t", from_env=False)
    step = run.steps[0]
    path = str(step.result.get("llm_run_path") or "")
    assert path and pathlib.Path(path).is_file(), step.result
    body = pathlib.Path(path).read_text(encoding="utf-8")
    assert "结论正文" in body and "k-0001" in body, body[:400]
    assert "llm_run" not in step.result, "落盘成功时不该再内联整份记录（那正是截断的来源）"
