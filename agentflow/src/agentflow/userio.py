"""用户频道：向用户提问、停着等回答，以及"没答"这一档三态。

## 为什么它必须是结构而不是提示词

"能互动"在提示词里写一百句都不算数：模型说"我想问用户"之后，框架得真的有一条路
把问题送到人面前、把回答带回来。在没有这条路之前，模型只有两种坏选择 ——
替用户把关键取舍定了（事后无法追溯），或者卡在那里不动。

这一层给的是第三条路，并守住两条纪律：

1. 问题是持久的、可被事后复核的：问题与回答都追加进项目会话记录
   （`kind="user_question"` / `"user_answer"`），谁在什么时候问了什么、用户怎么答的，
   事后都能逐条读出来。不新增表（与"候选落点先落文件"一致）。
2. 没答就是没答：没答「绝不许」被当成"用户默许"。迟到的回答也不会被丢掉：
   `read_replies()` 会把落在日志里的回答捞出来（含迟到的），下一次运行照样看得到。

## 等回答，不超时继续

`ask_user` 若最多等 `DEFAULT_TIMEOUT_SEC`（30 秒）、超时返回 `NO_ANSWER`，
调用方（模型循环）就会「继续往下跑」—— 问了、没人答、模型自己把关键取舍定了，
而事后从读数上分不清"它问过"与"它没问过"。

所以口径是「就停着」—— 问了就停在那里等回答，不许超时后继续。
下面是落地形态；其中字段形状参考 DSH 的 `dsh-tool-ask-user`（MIT），
规则是我们自己的（出处逐条写在句子里）：

- 「默认一直等」（`timeout_sec=None`）：等到有回答、或者被这一趟运行的取消信号中止。
  `DEFAULT_TIMEOUT_SEC` 这个常量「保留但不再是默认值」—— 留着是因为历史会话事件里
  写着 `timeout_sec` 这个字段（读老记录还要用到它），也因为它是一处显式的历史口径：
  改成"无限等"不是把 30 秒调大，而是取消"超时后继续"这件事本身。
- 「等待期间不产生 token 开销」：等的是磁盘上的一条回答事件，不调模型。
- 「`wait=False` 或 `timeout_sec=0` = 问了就停」：登记问题、立刻返回 `pending`，
  由调用方（`agent_loop`）停下来等人答。
- 「无人值守档（`ASK_POLICY="unattended"`）确定性拒绝」：不落问题、不提示人、
  返回 `refused`。依据是运行时的三态纪律（「所有空必须三态」：
  没人在场是"没查成"，不是"通过"）与「就停着」的运行时口径
  （没问过就不许当成默许）—— 它不是"问一下试试"。

## 谁可以问用户（我们的结构决定的）

「它是用户唯一面对的东西」—— 用户只对主控说话，
主控召唤 A–H、再把结果汇总成人看到的东西。`capabilities.NON_SUMMONABLE = {"M"}`
让这条结构成立（主控不可被任何人召唤 ⇒ 它永远是顶层入口）。于是：

只有主控（`schema.CONDUCTOR_ROLE` = `"M"`）可以问用户。 A–H 一律不当面问人 ——
把未决问题写进自己的结果，交回召唤者，由主控汇总。人工直接驱动单个角色
（`agentflow run-agent D`）是「运维/测试」路径，不是用户通道：那条路上 `role != M`，
问用户同样被拒，未决问题出现在结果里，由操作者读。

## `NO_ANSWER` 的含义变了（逐字说清）

`ask_user` 返回 `problem=NO_ANSWER` 时，它现在说的是「还停在等」，不再是
「这次提问失败了」。它仍然是三态里的"没查成"：我们「没有查到用户的意向」，
所以既不能当作"用户同意"，也不能当作"用户拒绝"—— 唯一合法的处置是停在那里等。
停止本身由调用方落地：`agent_loop` 见到 `state="pending"` 就把整趟运行停成
`stop_reason="waiting_for_user"`（不再发任何模型请求），人答完再 `--resume` 续跑。

## 形状（形态参考 DSH 的 `dsh-tool-ask-user`，MIT；同时对旧的会话文件保持可读）

- 提问：`{"id"→qid, "question"→text, "header", "options":[{"label","description"}],
  "multiSelect"→multi_select}`；选项「既可以是新形状的字典，也可以是旧的裸字符串」
  （旧会话事件、旧调用方、`llmseam` 里那张函数面 schema 现在都还是裸字符串）。
- 回答：`{"qid", "selected": [...], "custom": "..."}`；`selected` 可 0/1/n 个；
  `custom` 对多选是补充、对单选是覆盖；不用则省略。读法 `reply_text(event)`：
  `custom` 非空就用它，否则把 `selected` 用「、」拼起来，否则退回旧的 `answer` 字段
  （老会话文件必须照样读得出来）。

## 谁在"回答"

人：CLI 用 `answer_question(...)`（或者直接往会话记录里追加一条 `user_answer`）。
自动化验收里则由脚本扮演用户（这也是 `ask_user` 允许显式给 `qid` 的原因：
测试可以先登记一条回答，再让 `ask_user` 精确地等到它，从而不依赖睡眠与竞态）。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import schema as S
from . import sessions as SS

#: 事件类型（落进会话记录，append-only）。
ASK_KIND = "user_question"
ANSWER_KIND = "user_answer"

#: "用户"这个发件人的唯一写法（会话记录里 `from` 那一栏用它）。
#:
#: 为什么需要一个常量：口径「插话只有 M 可能受到用户的插话」，
#: "这条是不是用户发的"因而是插话通道的权限判据。在此之前这个字面量散在调用方
#: （CLI、Web、测试各写一遍）—— 判据落在散落的字面量上，改一处就会有一处静默失效
#: （本项目反复踩的那类形态）。
USER = "用户"

#: 三态码：等不到回答时的结论。它属于 `judge.JUDGE_PROBLEMS` 那一族"没查成"，
#: 消费方必须走"停下来等"（不许折成"用户同意"）。
#:
#: 它的含义是「还停在等」而不是「提问失败」—— 见模块 docstring
#: 里那一节。名字没改是有意的：历史会话记录、`closing` / `reviewaccept` 两个判据层
#: 与提示词里都写着这个字面量，改名字会把"同一件事"变成两处口径。
NO_ANSWER = "user_no_answer"
#: 无人值守档（`ASK_POLICY="unattended"`）的拒绝码：它是「确定性拒绝」，
#: 不是"等不到" —— 两者必须分得开，否则 CI 里的"没人可问"会被读成"问了没人答"。
ASK_REFUSED = "ask_refused"
#: 非主控角色当面问用户的拒绝码（「运行时」协作纪律：人机通道归主控）。
#: 依据是「它是用户唯一面对的东西」与
#: `capabilities.NON_SUMMONABLE = {"M"}`（主控永远是顶层入口）—— 不是开发期纪律。
#: 与 `ASK_REFUSED` 刻意分开：一个是"没人可问"，一个是"不该由你问"，
#: 处置方向不同：前者按最保守的做法继续，后者交回召唤者。
#: 落点在循环那一层（`agent_loop._do_ask_user`），见 `ask_user` 的 `role` 一档。
ASK_NOT_CONDUCTOR = "not_conductor"
#: 等待被这一趟运行的取消信号中止。问题仍留在待答清单里：我们的会话记录是
#: append-only 的审计面，撤回只体现在这一档码上，不删已经落盘的问题。
ASK_CANCELLED = "ask_cancelled"

#: 历史默认等待上限（秒）。「不再是默认值」（见模块 docstring）：
#: 它现在只服务于两件事 —— 读老会话事件里的 `timeout_sec` 字段的兜底口径，
#: 以及给"我知道自己在做什么"的调用方一个具名常量。
DEFAULT_TIMEOUT_SEC = 30.0
#: 轮询间隔（秒）。等待就是轮询磁盘上的回答事件，不产生任何 token 开销。
DEFAULT_POLL_SEC = 0.25

#: 无人值守档：`"ask"`（默认，问人）或 `"unattended"`（确定性地拒绝提问，不提示人）。
#:
#: 这是模块级缺省：`ask_user(policy=...)` 没给时读它，于是"整进程无人值守"
#: 只需要改这一处（`agentflow run-agent --no-ask` 走的是显式传参那条路，
#: 不改全局 —— 一个进程里跑第二次调用时不该继承上一次的档位）。
ASK_POLICY = "ask"
#: 认得的策略取值。认不出来的一律按无人值守处置（fail-closed）：把拼错的策略
#: 当成"ask"会让无人值守的运行静默地开始等人。
ASK_POLICIES = ("ask", "unattended")
#: 历史取值（等价于 `"unattended"`）：只为兼容老配置与老调用方保留，不再新写。
ASK_POLICY_LEGACY = ("never",)
#: 判定"这一档要不要拒绝"用的小表（新值 + 历史别名）。
ASK_POLICIES_REFUSE = ASK_POLICIES[1:] + ASK_POLICY_LEGACY

#: `AskOutcome.state` 的取值（四档，不是一个能折平的布尔）。
#:
#: 为什么"停着等"与"被取消"要分开：前者是"还有人可能会答"，后者是"这一趟已经被叫停"
#: —— 两者的下一步动作完全不同（等 vs 收工），折成一个会逼调用方去猜。
STATE_ANSWERED = "answered"
STATE_PENDING = "pending"
STATE_CANCELLED = "cancelled"
STATE_REFUSED = "refused"

# ---------------------------------------------------------------- M→用户交付记录
#
# 2026-11-30（align-m-delivery）：`out/report/REPORT.md` 不再是交付物。「M 向用户交付」
# 的第一类载体是这一趟的 `final`（它落在收工事件 `agent_run_end` 上，网页按
# `role==M` 已经读得到，见 `webui/readers._chat_line`），而交付物本体仍用既有表
# （`documents` 一行 / `out/package/main.tex` + 编译回执），见 `closing._check_delivery`。
#
# 这一节只做一件事：给交付事件补上收件人与投递 / 已读两格，且只有这一处
# 合成它 —— 写侧（`agent_loop` 的收工事件）与读侧（`closing` / `webui`）都调
# :func:`delivery_record`，不许各拼一份（取证：`agentflow/temp/probe-up-vs-child/REPORT.md`
# §2 ②⑧ 与 §7 第 1 条：改前 `agent_run_end` 连 `to` 都没有，网页只能按"发信人是不是 M"
# 猜这一条说给谁听）。

#: 交付记录挂在哪个事件上（收工那一行；`final` 与它同源）。
DELIVERY_EVENT_KIND = "agent_run_end"
#: 收件人那一格的唯一写法：M 的 `final` 是交给用户的，不是交给某个角色的。
DELIVERY_TO = USER
#: 「已读」三态。没有逐条已读回执这一档 —— 把"写进盘了"折成"用户看到了"
#: 是本项目反复踩的假绿。
READ_READ = "read"
READ_UNREAD = "unread"
READ_UNKNOWN = "unknown"


def _is_user_activity(event: Mapping[str, Any]) -> bool:
    """这一条事件能不能算"用户回来过"（已读的唯一证据）。

    三档，都是用户在同一个会话里真的做过的事：答了一次提问（`user_answer`）、
    插了一次话（`agent_interjection`）、或起了一趟新的运行（M 的 `agent_run_start`）。
    它证明的是"用户回到过这个对话"，不是"逐条读过那一行" —— 所以
    :func:`delivery_record` 把来源写成 `read_source="user_returned"`，不许升级成别的说法。
    """
    kind = str(event.get("kind") or "")
    if kind in (ANSWER_KIND, "agent_interjection"):
        return True
    if kind == "agent_run_start":
        return str(event.get("role") or "") == str(S.CONDUCTOR_ROLE)
    return False


def delivery_record(*, role: str, final: str, ts: str = "", to: str = "",
                    later_events: Sequence[Mapping[str, Any]] = (),
                    conductor: str = "") -> dict[str, Any]:
    """M→用户交付记录（唯一合成点）：收件人 + 投递 / 已读。

    参数：

    - `role` / `final` / `ts`：收工那一行自己的三格（写侧与读侧都从这里进）；
    - `to`：事件上显式记的收件人（老事件没有这一格，给空串）；
    - `later_events`：这条交付之后的会话事件（调用方按位置切好再给 ——
      不在这里比时间戳：同一秒多条事件的先后只有位置说得清）；
    - `conductor`：主控的角色名（缺省取 `schema.CONDUCTOR_ROLE`，判据里可打桩）。

    读数（逐格说清它证明什么）：

    - `to` / `to_source`：收件人。`event` = 事件上真有；`role` = 由"M 的 final"推出；
      空 = 不是向用户交付（别的角色的收工行、或没有 `final` 的收工行）。
    - `delivered` / `delivered_at`：投递 = 这条交付已落进用户面读得到的那条流
      （`agent_run_end.final`）。它只说明"写进去了"，不说明"人看到了"。
    - `read` / `read_at` / `read_source`：已读三态 —— `read`（交付之后用户在同一个
      会话里有过动作，`read_source="user_returned"`）/ `unread`（没有那个证据，
      `read_source="no_receipt"`）/ `unknown`（不是向用户交付的那一行，这一格没有对象）。
      `unread` 不等于"用户没读过"：我们只有"用户回来过"这一种证据，没有逐条回执。
    """
    conductor = conductor or str(S.CONDUCTOR_ROLE)
    body = str(final or "")
    recipient = str(to or "")
    to_source = "event" if recipient else ""
    if not recipient and str(role or "") == conductor:
        # M 的 final 没有收件人那一栏可写（它没有上级）；收件人就是用户。
        recipient, to_source = DELIVERY_TO, "role"
    delivered = bool(recipient) and bool(body.strip())
    record: dict[str, Any] = {
        "kind": DELIVERY_EVENT_KIND,
        "from": str(role or ""),
        "to": recipient,
        "to_source": to_source,
        "carrier": "final",
        "body_chars": len(body),
        "delivered": delivered,
        "delivered_at": str(ts or "") if delivered else "",
        "read": READ_UNKNOWN,
        "read_at": "",
        "read_source": "",
        "later_user_events": 0,
    }
    if str(role or "") != conductor or not body.strip():
        # 别的角色的收工行不是"向用户交付"（它们向上交差走 handoff / 板项），
        # 没有 final 的收工行也没有交付可读 —— 两档都记 `read=unknown`（没有对象）。
        record["note"] = ("不是 M 向用户的交付（这一行没有 `final`，或说话的不是主控）"
                          "⇒ 投递/已读两格没有对象，记 unknown（不是 unread）")
        return record
    acts = [one for one in later_events if _is_user_activity(one)]
    if acts:
        record.update(read=READ_READ, read_at=str(acts[0].get("ts") or ""),
                      read_source="user_returned",
                      later_user_events=len(acts))
    else:
        record.update(read=READ_UNREAD, read_source="no_receipt",
                      later_user_events=0)
    record["note"] = (
        "投递 = 这条交付已落进用户面读得到的会话流（`agent_run_end.final`）；"
        "已读 = 这条交付之后用户在同一个会话里有过动作（回答 / 插话 / 再起一趟）"
        "（`read_source=user_returned`）。没有逐条已读回执：`unread` 只说明"
        "「没看到用户回来」，不说明「用户没读过」")
    return record


def newest_delivery(events: Sequence[Mapping[str, Any]], *,
                    conductor: str = "") -> dict[str, Any]:
    """这一段会话里 M 最后一条收工行的交付记录（没有就返回 `{}`）。

    收工门那一格（`closing._check_delivery`）、内容级验收的附件诚实（`reviewaccept`）
    与判据都从这里取 —— "哪一条是这一趟的交付"只有这一处判（最后一条 `agent_run_end`，
    按位置取，不比时间戳：同一秒的多条只有先后说得清）。

    返回的 dict 比 :func:`delivery_record` 多两格：`event_index`（它在事件列表里的位置）
    与 `events_after`（这条之后还有多少条事件 —— 已读就是从那些里现算的）。
    交付正文不放进来（`final` 动辄上万字，读数会被它撑爆）：调用方用
    `events[record["event_index"]]["final"]` 取。
    """
    wanted = conductor or str(S.CONDUCTOR_ROLE)
    idx = -1
    for i, ev in enumerate(events):
        if (str(ev.get("kind") or "") == DELIVERY_EVENT_KIND
                and str(ev.get("role") or "") == wanted):
            idx = i
    if idx < 0:
        return {}
    ev = events[idx]
    record = delivery_record(role=str(ev.get("role") or ""),
                             final=str(ev.get("final") or ""),
                             ts=str(ev.get("ts") or ""),
                             to=str(ev.get("to") or ""),
                             later_events=events[idx + 1:],
                             conductor=wanted)
    record.update(event_index=idx, events_after=len(events) - idx - 1)
    return record


@dataclass(frozen=True)
class Option:
    """一个选项：`label` 是回答里原样带回来的那一位，`description` 是给人读的补充。

    为什么不是裸字符串（形态参考 DSH 的 `dsh-tool-ask-user`，MIT；而"选项要能带一句
    解释"这条要求是我们自己的接口契约）：选项常常需要一句解释
    （"选这个的代价是什么"），而裸字符串没有地方放它；更硬的一条是"推荐"这件事 ——
    推荐的做法是把选项放首位并在 label 末尾写 `(Recommended)`，那要求 label 是一个
    独立的、可比较的字符串，而不是一整句人话。
    """

    label: str
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        """落档/打印用的扁平结构（与 DSH 的选项形状逐字对应）。"""
        return {"label": self.label, "description": self.description}


def coerce_option(value: Any) -> Option:
    """把一条选项读成 `Option`：新形状（字典）与旧形状（裸字符串）都认。

    兼容读法是这一层的硬要求：会话记录是 append-only 的，历史上落盘的
    `user_question` 事件里 `options` 是一串裸字符串，而 `llmseam` 里那张给模型看的
    函数面 schema 现在也仍然只广告 `array of string`。读不出来的东西一律按
    `str(value)` 收下（不静默丢选项 —— 选项少了，人就看不到可选项）。
    """
    if isinstance(value, Option):
        return value
    if isinstance(value, Mapping):
        return Option(label=str(value.get("label") or ""),
                      description=str(value.get("description") or ""))
    return Option(label=str(value))


def coerce_options(values: Any) -> tuple[Option, ...]:
    """一串选项 ⇒ `tuple[Option, ...]`（`None` 与空串按空表处置）。"""
    if values is None:
        return ()
    if isinstance(values, (str, bytes)):
        return (coerce_option(values),)
    return tuple(coerce_option(v) for v in values)


@dataclass(frozen=True)
class Question:
    """一条待回答（或已回答）的问题。"""

    qid: str
    role: str
    text: str
    options: tuple[Option, ...] = ()
    ts: str = ""
    #: `None` = 一直等（新默认）。老事件里写着 30.0/60.0 之类的数，照样读得出来。
    timeout_sec: float | None = None
    #: 短标题（DSH 的 `header`）：界面里当行首用，问题正文可能很长。
    header: str = ""
    #: 多选题（DSH 的 `multiSelect`）：`selected` 可以有 n 个。
    multi_select: bool = False

    @property
    def option_labels(self) -> tuple[str, ...]:
        """选项的 label（需要字符串的地方用它，例如表格与提示词）。"""
        return tuple(o.label for o in self.options)

    def to_dict(self) -> dict[str, Any]:
        """落档/打印用的扁平结构（不含答案：答案在回答事件里）。"""
        return {"qid": self.qid, "role": self.role, "text": self.text,
                "options": [o.to_dict() for o in self.options],
                "option_labels": list(self.option_labels),
                "header": self.header, "multi_select": self.multi_select,
                "ts": self.ts, "timeout_sec": self.timeout_sec}


@dataclass
class AskOutcome:
    """一次提问的结局：答案（可能没有）、状态档、三态码、以及这条问题的 id。"""

    qid: str
    answer: str = ""
    problem: str = ""
    waited_sec: float = 0.0
    by: str = ""
    #: `answered` / `pending` / `cancelled` / `refused`；空串 = 这一档没落成
    #: （例如问题没能写进会话记录 —— 那时连"在等什么"都不存在，不许编一个状态）。
    state: str = ""
    #: 回答的原始形状（`read_replies` 也逐项给出这两栏；`answer` 是它们读出来的文本）。
    selected: tuple[str, ...] = ()
    custom: str = ""
    note: str = ""

    @property
    def answered(self) -> bool:
        """拿到回答了没有。

        为什么以 `state` 为准（而不是"answer 非空且没有 problem"）：DSH 的「跳过此问题」
        发的是空 `{selected: []}` —— 那也是一次回答（人看了一眼、决定不选），
        而按"答案非空"判会把这次回答读成"没答"。`state` 为空（老调用方手搭的对象）
        时退回旧判据，保持向后兼容。
        """
        if self.state:
            return self.state == STATE_ANSWERED
        return bool(self.answer) and not self.problem

    def to_dict(self) -> dict[str, Any]:
        """一次提问的结局读数（含 waited_sec 与是谁答的）。"""
        return {"qid": self.qid, "answer": self.answer, "problem": self.problem,
                "answered": self.answered, "state": self.state,
                "selected": list(self.selected), "custom": self.custom,
                "waited_sec": round(self.waited_sec, 3), "by": self.by,
                "note": self.note}


def reply_text(event: Mapping[str, Any]) -> str:
    """从一条回答事件里读出"用户到底说了什么"（唯一的读法）。

    三档，按新到旧：`custom` 非空就用它（单选里它是覆盖）；否则把 `selected`
    用「、」拼起来；否则退回旧的 `answer` 字段（老会话文件里只有它）。

    一条已知的简化：DSH 里 `custom` 对「多选」是"补充"而不是"覆盖"，而这里
    只要 `custom` 非空就返回它。补选的那几个 label 不会丢 —— 它在事件的 `selected`
    里，`read_replies` 逐项给出；需要两者一起看的消费方读 `selected` 那一栏。
    """
    custom = str(event.get("custom") or "")
    if custom.strip():
        return custom
    selected = [str(x) for x in (event.get("selected") or [])]
    if selected:
        return "、".join(selected)
    return str(event.get("answer") or "")


def _events(session_root: Path, sid: str | None, *,
            cache: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
            ) -> list[dict]:
    """一段会话的事件；给了 `cache`（`{sid: 事件}`）且命中就不再读盘。

    为什么留这个口：`workspace_pending_view` 与它下游本来会把
    每个会话文件读 2–3 遍，而这些调用点拿到的是同一份事件。`cache` 由调用方从
    `sessions.list_sessions(read_cache=…)` 那一遍读盘里带过来；不传就照旧自己读。
    返回列表是新的（浅拷贝）—— 调用方就地 `append/排序` 污染不到那一遍的缓存。
    """
    if cache is not None and sid is not None:
        hit = cache.get(str(sid))
        if hit is not None:
            return list(hit)
    events, _problems = SS.read_session(session_root, sid=sid)
    return events


def _next_qid(events: Sequence[Mapping[str, Any]]) -> str:
    """下一个问题号：取所有已出现过的 qid 的数值上界 + 1。

    为什么不是"数一数有多少条提问"：qid 必须先登记回答也可能先存在（自动化里"先答后问"，
    或者一条迟到的回答先落盘）。按提问条数编号会与那些 qid 撞号，而撞号的后果是
    `ask_user` 拿到上一个问题的答案当成本次的回答 —— 静默的错配，比报错坏得多。
    """
    top = 0
    for e in events:
        qid = str(e.get("qid") or "")
        if len(qid) > 1 and qid[0] == "q" and qid[1:].isdigit():
            top = max(top, int(qid[1:]))
    return f"q{S.format_id(top + 1)}"


def _timeout_of(event: Mapping[str, Any]) -> float | None:
    """事件里的 `timeout_sec` 读回成数；缺字段或写的是 `None` ⇒ `None`（= 一直等）。

    为什么不用 `DEFAULT_TIMEOUT_SEC` 兜底：那会把"这条问题是默认档（一直等）"
    读成"它等了 30 秒" —— 一个读数被静默换成了另一个意思。
    """
    raw = event.get("timeout_sec")
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _question_of(event: Mapping[str, Any]) -> Question:
    """一条 `user_question` 事件 ⇒ `Question`（选项兼容裸字符串这个旧形状）。"""
    return Question(qid=str(event.get("qid") or ""), role=str(event.get("role") or ""),
                    text=str(event.get("text") or ""),
                    options=coerce_options(event.get("options")),
                    ts=str(event.get("ts") or ""),
                    timeout_sec=_timeout_of(event),
                    header=str(event.get("header") or ""),
                    multi_select=bool(event.get("multi_select")
                                      or event.get("multiSelect")))


def _pending_from_events(events: Sequence[Mapping[str, Any]]) -> list[Question]:
    """已读好的事件 ⇒ 还没被回答的问题（`pending_questions` 与 `pending_view` 共用）。

    共用这一处是为了让"问了还没答"只有一份判据，同时让 `pending_view` 不必
    为了拿待答清单再把同一段会话读一遍。
    """
    answered = {str(e.get("qid")) for e in events if e.get("kind") == ANSWER_KIND}
    return [_question_of(e) for e in events
            if e.get("kind") == ASK_KIND and str(e.get("qid")) not in answered]


def pending_questions(session_root: Path | str, *, sid: str | None = None,
                      cache: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
                      ) -> list[Question]:
    """还没被回答的问题（按提问顺序）。给 CLI 用：人打开终端时就能看到它在等什么。

    语义没有变（"问了还没答"）—— 变的只是"没答时框架会停下来"这件事的落点
    （在 `agent_loop` / `run-agent` 里，不在这里）。
    `cache` 是 `{sid: 事件}`（见 :func:`_events`），给了且命中就不再读盘。
    """
    root = Path(session_root)
    return _pending_from_events(_events(root, sid, cache=cache))


def list_questions(session_root: Path | str, *, sid: str | None = None) -> list[Question]:
    """「所有」问题（含已回答的，按提问顺序）。

    与 `pending_questions` 分开是有意的：待人处置的清单与"问过什么"的历史不是一件事，
    而界面（回放）要的是后者。两者合成一个带过滤参数的函数，迟早会出现
    "某个调用方忘了过滤" ⇒ 面板把答过的问题又列一遍。
    """
    root = Path(session_root)
    return [_question_of(e) for e in _events(root, sid) if e.get("kind") == ASK_KIND]


def session_ids_with_questions(session_root: Path | str, *,
                               cache: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
                               ) -> list[str]:
    """哪些会话里出现过提问（给界面做跨会话扫描）。

    为什么要它：待答的东西必须「全局可达」。这条界面纪律我们抄自 DSH 的
    `dsh-client-ui-user-questions`，而它在我们
    自己的结构里同样成立：「用户只对主控说话」——
    提问正阻塞着某一趟运行，而那一趟的会话可能不在人当前看的地方。
    于是人得先知道"该去哪些会话里找"，而这件事只有读遍 `sessions/` 才知道。
    读不出坏行的会话照样返回（提问可能就在那些好行里）—— 由调用方按需报出坏行数。

    `cache` 是 `{sid: 事件}`：给了它就不再自己 `list_sessions` + 逐会话读盘
    （否则会"一遍变两遍"）。会话号集合与顺序口径不变：按 sid 排序，
    与 `list_sessions` 按文件名排序是同一个次序（sid 就是文件名的 stem）。
    """
    root = Path(session_root)
    out: list[str] = []
    if cache is not None:
        for sid in sorted(cache):
            if sid and any(e.get("kind") == ASK_KIND for e in cache[sid]):
                out.append(sid)
        return out
    for row in SS.list_sessions(root):
        sid = str(row.get("sid") or "")
        if not sid:
            continue
        events, _problems = SS.read_session(root, sid=sid)
        if any(e.get("kind") == ASK_KIND for e in events):
            out.append(sid)
    return out


def read_replies(session_root: Path | str, *, role: str | None = None,
                 sid: str | None = None) -> list[dict[str, Any]]:
    """读回答（含迟到的）。给 `role` 时只返回"问这个角色的那些问题"的回答。

    迟到的回答必须留在这条路上：用户答完之后（哪怕提问那一趟已经停了）那条回答
    对下一次运行仍然是有用的事实 —— 丢掉它就等于把用户说过的话当没说过。

    每一项同时给出 `selected` 与 `custom`（新形状的原样）以及 `answer`
    （= `reply_text` 读出来的那句话）：既有读者（`agent_prompts.user_replies_digest`、
    `autonomy._latest_user_answer`）只认 `answer`，它们不许因为这一版而读不到东西。
    """
    root = Path(session_root)
    events = _events(root, sid)
    asked: dict[str, str] = {}
    text_of: dict[str, str] = {}
    for e in events:
        if e.get("kind") != ASK_KIND:
            continue
        qid = str(e.get("qid"))
        asked[qid] = str(e.get("role") or "")
        text_of[qid] = str(e.get("text") or "")
    out: list[dict[str, Any]] = []
    for e in events:
        if e.get("kind") != ANSWER_KIND:
            continue
        qid = str(e.get("qid"))
        asker = asked.get(qid)
        if asker is None:
            continue                      # 回答指向一个不存在的问题：不算（也不静默当成别人的）
        if role is not None and asker != role:
            continue
        selected = tuple(str(x) for x in (e.get("selected") or []))
        custom = str(e.get("custom") or "")
        out.append({"qid": qid, "role": asker, "question": text_of.get(qid, ""),
                    "answer": reply_text(e), "selected": selected, "custom": custom,
                    "by": str(e.get("by") or "user"),
                    "ts": str(e.get("ts") or ""), "late": bool(e.get("late"))})
    return out


def answer_question(session_root: Path | str, *, qid: str, answer: str | None = None,
                    selected: Sequence[Any] = (), custom: str = "",
                    by: str = "user", late: bool = False, sid: str | None = None) -> str:
    """登记一条回答。返回问题串（空串 = 写成了）。

    `answer` 是「兼容参数」：旧调用方（`agentflow answer` 的位置参数、各测试、
    真机脚本）写的都是它，语义等价于 `custom`（给了就覆盖 `custom`）。
    新调用方用 `selected` / `custom` 那一对，形状与 DSH 的回答一致。

    事件里三栏都写：`selected` + `custom`（新形状）与 `answer`（`reply_text` 读出来的
    那句话）。为什么连 `answer` 也写：`autonomy._latest_user_answer` 直接读
    `event["answer"]`（它不看 `selected`），而"答了却读不到"与"没答"在读数上
    长得一模一样 —— 那正是三态纪律要挡的形态。

    写成功之后通知 `set_answer_hook` 装上的监听器（网页端据此发 `answered`）。
    """
    custom_text = str(custom or "")
    if answer is not None:
        custom_text = str(answer)
    row: dict[str, Any] = {"kind": ANSWER_KIND, "qid": qid,
                           "selected": [coerce_option(x).label for x in (selected or ())],
                           "custom": custom_text, "by": by, "late": bool(late)}
    row["answer"] = reply_text(row)
    _path, problem = SS.append(session_root, row, sid=sid)
    if not problem:
        _notify(_ANSWER_HOOK, session_root, qid, str(sid or ""))
    return problem


def _find_answer(session_root: Path, qid: str, sid: str | None) -> dict | None:
    for e in _events(session_root, sid):
        if e.get("kind") == ANSWER_KIND and str(e.get("qid")) == qid:
            return e
    return None


# ====================================================================== 写路径上的可选钩子
#
# 与 `sessions.py` 同一族、同三条纪律（见那边的说明）：缺省 `None` ⇒ 行为逐字节不变；
# 监听器是旁路、坏了不许把写路径带坏（记进 `hook_problem()`，不静默吞）；只有
# 真的写成才通知。`sse.attach()` 把这两个槽接到"发 `question` / `answered`"上。
#
#: 新问题落盘之后的监听器：`(root, question, sid) -> None`。
_QUESTION_HOOK: "Callable[[Any, Question, str], None] | None" = None
#: 回答落盘之后的监听器：`(root, qid, sid) -> None`。
_ANSWER_HOOK: "Callable[[Any, str, str], None] | None" = None
#: 上一次监听器抛出的问题（空串 = 没出过问题）。两个槽共用这一条读数 ——
#: 它们同生同灭（`attach`/`detach` 一起装一起撤），分成两条只会让人多看一眼。
_HOOK_PROBLEM: str = ""


def set_question_hook(hook: "Callable[[Any, Question, str], None] | None"
                      ) -> "Callable[[Any, Question, str], None] | None":
    """装上/撤掉"新问题落盘之后"的监听器；返回被替换掉的那一个。"""
    global _QUESTION_HOOK  # noqa: PLW0603 - 一个进程一个槽，与 sessions 那一族同形
    previous, _QUESTION_HOOK = _QUESTION_HOOK, hook
    return previous


def set_answer_hook(hook: "Callable[[Any, str, str], None] | None"
                    ) -> "Callable[[Any, str, str], None] | None":
    """装上/撤掉"回答落盘之后"的监听器；返回被替换掉的那一个。"""
    global _ANSWER_HOOK  # noqa: PLW0603 - 同上
    previous, _ANSWER_HOOK = _ANSWER_HOOK, hook
    return previous


def hook_problem() -> str:
    """两个监听器上一次抛出的问题（空串 = 没出过问题）。"""
    return _HOOK_PROBLEM


def _notify(hook: "Callable[..., None] | None", *args: Any) -> None:
    """把一个刚写成的事实交给监听器（`hook` 为 `None` ⇒ 立刻返回）。

    接住异常并记一条读数（同 `sessions._notify_append`）：推送坏掉不许变成
    "回答没落盘" —— 那是两件事，且后者要严重得多。
    """
    global _HOOK_PROBLEM  # noqa: PLW0603 - 只记最近一条
    if hook is None:
        return
    try:
        hook(*args)
    except Exception as exc:  # noqa: BLE001 - 旁路：见 `_notify` 的 docstring
        _HOOK_PROBLEM = f"{type(exc).__name__}: {exc}"
    else:
        _HOOK_PROBLEM = ""


# ====================================================================== 渲染视图（裁定 L1 的收敛入口）
#
# 裁定 L1：待答与选项的读取收敛到本模块。理由不是"整齐"，而是它们若有两份
# 独立实现：`webui/state.py` 的 `_scan` 与 `option_view` 各自扫一遍 `user_question`
# 事件、各自认一遍选项的两种形状（裸串 / `{label, description}`）。两份实现漂移的
# 表现是"同一份会话文件，CLI 说还有三条待答、网页说没有"——而没有任何东西会报错。
#
# 这里给出的三个函数是给读者用的（不是给写者）：它们把 `Question` / 回答事件
# 读成 JSON 安全的字典（前端 `PendingQuestion` / `OptionRow` 那一族形状）。
# `webui/state.py` 的 `option_view` 与 `answer_text_of` 是这两个视图的同义旧名
# （它们的行为必须逐字相同 —— 判据 `tests/test_webui_readers.py` 里有一条断言两边
# 给出的键与值都一样）。收敛的下一步是 `_scan` 改调本模块，那一处在 A 线的文件里。


def option_view(raw: Any) -> dict[str, Any]:
    """把一个选项读成 `{label, description, multi}`（前端 `OptionRow` 的形状）。

    裸字符串（旧会话事件、`llmseam` 的旧 schema）与新形状（`Option` / 字典）都认 ——
    兼容读法在这一层的硬要求，理由与 `coerce_option` 的 docstring 同一条。
    `multi` 是选项自己的多选标记（问题级的多选在 `Question.multi_select` 上）；
    读不到就是 `False`（那是"这个选项没说"），与"问题不是多选"不是同一个问题。
    """
    if isinstance(raw, str):
        return {"label": raw, "description": "", "multi": False}
    if isinstance(raw, Option):
        return {"label": raw.label, "description": raw.description, "multi": False}
    label = ""
    desc = ""
    multi = False
    if isinstance(raw, Mapping):
        label = str(raw.get("label") or raw.get("text") or raw.get("value") or "")
        desc = str(raw.get("description") or raw.get("desc") or raw.get("hint") or "")
        multi = bool(raw.get("multiSelect") or raw.get("multi") or raw.get("multiple"))
    else:
        for name in ("label", "text", "value"):
            got = getattr(raw, name, None)
            if got is not None:
                label = str(got)
                break
        for name in ("description", "desc", "hint"):
            got = getattr(raw, name, None)
            if got is not None:
                desc = str(got)
                break
        multi = bool(getattr(raw, "multiSelect", False) or getattr(raw, "multi", False))
    if not label and not desc:
        label = str(raw) if raw is not None else ""
    return {"label": label, "description": desc, "multi": multi}


def question_view(question: Question, *, sid: str = "", index: int | None = None
                  ) -> dict[str, Any]:
    """把一条问题读成前端那个 `PendingQuestion` 的形状。

    `index` 是"这条问题在会话事件里的第几条"（`None` = 没给，如实留空而不是编一个 0）。
    `options` 是 :func:`option_view` 的对象族（不是裸字符串数组）—— 这一点
    类型以盘上为准（`OptionRow[]`）。
    """
    return {
        "qid": question.qid,
        "sid": str(sid),
        "role": question.role,
        "ts": question.ts,
        "timeout_sec": question.timeout_sec,
        "text": question.text,
        "options": [option_view(o) for o in question.options],
        "multi": bool(question.multi_select),
        "index": index,
    }


def reply_view(event: Mapping[str, Any]) -> dict[str, Any]:
    """把一条回答事件读成前端那一族的形状（`answer` 是读出来的那句话）。"""
    selected = tuple(str(x) for x in (event.get("selected") or []))
    return {"qid": str(event.get("qid") or ""), "answer": reply_text(event),
            "selected": list(selected), "custom": str(event.get("custom") or ""),
            "by": str(event.get("by") or "user"), "late": bool(event.get("late"))}


def pending_view(session_root: Path | str, *, sid: str | None = None,
                 cache: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
                 ) -> list[dict[str, Any]]:
    """一个会话里"还没被回答"的问题，逐条读成 `question_view` 的形状。

    与 `pending_questions` 的分工：那个给 Python 调用方（`Question` 对象），
    这个给读者/前端（JSON 安全的字典，带 `sid` 与事件下标）。两者都在本模块，
    于是"待答"这条口径只有一个来源。
    `cache` 是 `{sid: 事件}`：给了且命中就不再读盘（同一份事件下面还要用一次）。
    """
    root = Path(session_root)
    events = _events(root, sid, cache=cache)
    index_of: dict[str, int] = {}
    for i, e in enumerate(events):
        if e.get("kind") == ASK_KIND:
            qid = str(e.get("qid") or "")
            index_of.setdefault(qid, i)
    return [question_view(q, sid=str(sid or ""), index=index_of.get(q.qid))
            for q in _pending_from_events(events)]


def workspace_pending_view(session_root: Path | str, *,
                           cache: Mapping[str, Sequence[Mapping[str, Any]]] | None = None
                           ) -> list[dict[str, Any]]:
    """全部会话里还没被回答的问题（"待答必须全局可达"那条界面纪律的落点）。

    为什么它不是 `pending_view(root)` 能顶替的：不给 `sid` 时 `read_session` 读的是
    默认会话（`session_id()`），而界面上要的恰恰是"不挑会话"的那一份 —— 提问
    正阻塞着某一趟，而那一趟可能不在人当前看的地方（`DESIGN-CONDUCTOR.md` §1.1）。
    排序按 `(sid, index)`，于是两次调用的顺序稳定（判据按顺序比）。

    `cache` 是 `{sid: 事件}`（由 `sessions.list_sessions(read_cache=…)` 那一遍读盘
    带过来）：给了就不再把每个会话文件读 2 遍。不给 ⇒ 照旧自己读。
    """
    root = Path(session_root)
    out: list[dict[str, Any]] = []
    for sid in session_ids_with_questions(root, cache=cache):
        out.extend(pending_view(root, sid=sid, cache=cache))
    out.sort(key=lambda q: (str(q.get("sid") or ""),
                            q.get("index") if isinstance(q.get("index"), int) else -1))
    return out


def ask_user(session_root: Path | str, *, role: str, question: str,
             options: Any = (), timeout_sec: float | None = None, wait: bool = True,
             sid: str | None = None, qid: str | None = None,
             poll_sec: float = DEFAULT_POLL_SEC,
             cancel_check: Callable[[], bool] | None = None,
             policy: str | None = None, header: str = "",
             multi_select: bool = False) -> AskOutcome:
    """把问题登记进用户频道，然后「停着等」回答（默认一直等）。

    ## 参数（每一档都在说"停下来等多久"这件事）

    - `wait=False` 或 `timeout_sec=0`：登记问题后「立刻」返回 `state="pending"`。
      调用方（`agent_loop`）据此把整趟运行停下来 —— 这就是「问了就停」那一档。
    - `timeout_sec=None`（默认）：一直等，直到有回答或 `cancel_check` 返回真。
    - `timeout_sec>0`：等到那个上限；到了上限仍然是 `pending`（「不是失败」：
      含义变了，见模块 docstring），调用方照样停。
    - `cancel_check`：每一轮轮询调一次，返回真就停止等待并落 `state="cancelled"`。
      取消的判据来自「发起的这一趟运行」自己的取消令牌，不是全局开关。
    - `policy`：不给时读模块级 `ASK_POLICY`。它是 `"unattended"`（历史别名 `"never"`）
      时「不落问题」、直接返回 `state="refused"`、`problem="ask_refused"`：确定性的拒绝。
      认不出的取值也按这一档处置（fail-closed）。
    - `role`：这一档不在本函数里拦。`ask_user` 是通道的底层原语，`role` 是
      「回答归谁」的归属字段（`read_replies(role=...)` 按它做隔离，判据见
      `tests/test_interaction.py::test_answers_are_scoped_to_the_role_that_asked`）。
      「只有主控当面问人」这条纪律的落点在「循环」那一层：`agent_loop` 见到
      `role != CONDUCTOR_ROLE` 就按 `ASK_NOT_CONDUCTOR` 挡回并让角色把未决问题
      写进结果（见 `agent_loop._do_ask_user`）。放那里的理由是：会"停住等人"的
      只有循环；底层原语保持按角色可用，是项目既有的能力，不因这条纪律被削掉。
    - `qid` 可以显式给：测试与"先答后问"的自动化用得上（避免睡眠与竞态）。

    ## 三态与返回值

    `AskOutcome.state` 四档：`answered` / `pending` / `cancelled` / `refused`。
    `pending` 时 `problem=NO_ANSWER`（含义是「还停在等」，不是「问失败了」）；
    `cancelled` 时 `problem=ASK_CANCELLED`；`refused` 时 `problem=ASK_REFUSED`。
    问题没能写进会话记录时 `state=""`、`problem` 里带失败原因 —— 那一档连
    "在等什么"都不存在，不许折成 `pending`（折了就会让调用方停在等一个
    没人能看到的 qid）。
    """
    root = Path(session_root)
    eff_policy = ASK_POLICY if policy is None else str(policy)
    if eff_policy not in ASK_POLICIES and eff_policy not in ASK_POLICY_LEGACY:
        # fail-closed：认不出的策略按无人值守处置。把 `"nevr"` 当成"ask"
        # 会让无人值守的运行开始等人 —— 那正是这一档要防的。
        return AskOutcome(qid="", state=STATE_REFUSED, problem=ASK_REFUSED,
                          note=(f"认不出的提问策略 {eff_policy!r}"
                                f"（只认 {ASK_POLICIES + ASK_POLICY_LEGACY}）"
                                "⇒ 按无人值守处置：确定性拒绝，而不是降级成'问一下试试'。"))
    if eff_policy in ASK_POLICIES_REFUSE:
        # 无人值守档：确定性拒绝，而且「不提示人」（不落问题）。
        return AskOutcome(qid="", state=STATE_REFUSED, problem=ASK_REFUSED,
                          note=("无人值守档（ASK_POLICY=unattended）：问用户被确定性拒绝 —— "
                                "这是三态里的「没人在场」，不是'等不到'；按最保守的做法继续，"
                                "并把「这件事本该问用户但没人可问」写进结论。"))

    opts = coerce_options(options)
    events = _events(root, sid)
    my_qid = qid or _next_qid(events)
    # 先看"是不是已经有答案了"（先答后问 / 重放同一 qid 的场合）
    found = _find_answer(root, my_qid, sid)
    if found is None:
        problem = ""
        written = False
        if my_qid not in {str(e.get("qid")) for e in events if e.get("kind") == ASK_KIND}:
            _p, problem = SS.append(root, {"kind": ASK_KIND, "qid": my_qid, "role": role,
                                           "text": question, "header": header,
                                           "options": [o.to_dict() for o in opts],
                                           "multi_select": bool(multi_select),
                                           "timeout_sec": (None if timeout_sec is None
                                                           else float(timeout_sec))}, sid=sid)
            written = not problem
        if problem:
            return AskOutcome(qid=my_qid, problem=f"问题没能落档：{problem}",
                              note=("用户频道这条通道没通（问题没能落进会话记录）⇒ "
                                    "这不是'停在等回答'：没有 qid 就没有人能答。"
                                    "按最保守的做法继续，并把这件事写进结论。"))
        if written:
            # 只有新写下一条问题时才通知：`my_qid` 已经在盘上时这次调用什么都没写，
            # 再发一条 `question` 会让网页端把同一件事显示两遍。
            # 生效的会话号是那个真的被用到的（`sid` 没给 ⇒ 默认会话号）——
            # 事件里的 sid 必须与它落盘的那一段会话一致，否则前端按 sid 过滤会漏掉它。
            _notify(_QUESTION_HOOK, root,
                    Question(qid=my_qid, role=role, text=question, options=opts,
                             ts="",
                             timeout_sec=(None if timeout_sec is None
                                          else float(timeout_sec)),
                             header=header, multi_select=bool(multi_select)),
                    str(sid or SS.session_id()))
    # ---- 等：轮询磁盘上的回答事件（不产生任何 token 开销）
    t0 = time.monotonic()
    cancelled = False
    want_wait = bool(wait) and (timeout_sec is None or float(timeout_sec) > 0)
    if found is None and want_wait:
        deadline = None if timeout_sec is None else t0 + max(0.0, float(timeout_sec))
        # 轮询间隔的下限：0 会让"一直等"变成忙等（会烧满一个核）。
        interval = float(poll_sec) if float(poll_sec) > 0 else 0.05
        while True:
            if cancel_check is not None and cancel_check():
                cancelled = True
                break
            found = _find_answer(root, my_qid, sid)
            if found is not None:
                break
            if deadline is not None and time.monotonic() >= deadline:
                break
            from . import clock as CLK

            CLK.await_io(interval, "等用户回答（轮询磁盘上的回答事件）",
                         kind="user", where="userio.ask")
    waited = time.monotonic() - t0
    if cancelled:
        return AskOutcome(qid=my_qid, state=STATE_CANCELLED, problem=ASK_CANCELLED,
                          waited_sec=waited,
                          note=("等待被当前轮次的取消信号中止：这一趟停在这里。"
                                "问题仍留在待答清单里 —— 取消不等于用户答过了。"))
    if found is None:
        return AskOutcome(qid=my_qid, state=STATE_PENDING, problem=NO_ANSWER, waited_sec=waited,
                          note=("还停在等用户回答（user_no_answer 的含义是「还停在等」，"
                                "不是「问失败了」）⇒ 框架会停下这一趟，等人答完再续跑。"
                                "绝不许把它当成用户同意。"))
    return AskOutcome(qid=my_qid, answer=reply_text(found), by=str(found.get("by") or "user"),
                      state=STATE_ANSWERED, waited_sec=waited,
                      selected=tuple(str(x) for x in (found.get("selected") or [])),
                      custom=str(found.get("custom") or ""))


@dataclass
class _Probe:
    """自检用的小账本（避免在自检里写断言库）。"""

    problems: list[str] = field(default_factory=list)

    def check(self, ok: bool, what: str) -> None:
        """记一条自检结论。"""
        if not ok:
            self.problems.append(what)


def selftest() -> int:
    """自检：停着等 / 立刻停 / 被取消 / 无人值守拒绝 / 回答形状三态 / 迟到回答。

    语义是"停着"：`NO_ANSWER` 那一档不再意味着"提问失败"，
    而是"还停在等"。所以这一份自检也逐条对着新语义来（旧的那一份判的是
    "超时返回 user_no_answer 就对了"，那一条正是要废掉的口径）。
    """
    import tempfile

    p = _Probe()
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # 正控：先登记回答，再问同一个 qid ⇒ 立刻拿到（先答后问那条路）
        p.check(answer_question(root, qid="q0001", answer="选 A", sid="t") == "", "回答没写成")
        got = ask_user(root, role="D", question="用哪个口径？", qid="q0001",
                       timeout_sec=1.0, sid="t")
        p.check(got.answered and got.answer == "选 A", f"没等到回答：{got.to_dict()}")
        # 负控：问了就停（timeout 0）⇒ pending，而不是"失败"；问题留在待答清单里
        miss = ask_user(root, role="D", question="还要继续吗？", timeout_sec=0.0, sid="t")
        p.check(miss.state == STATE_PENDING and miss.problem == NO_ANSWER and not miss.answered,
                f"没有停着等：{miss.to_dict()}")
        p.check("不许把它当成用户同意" in miss.note, f"停着等的说明里没有三态纪律：{miss.note}")
        pend = pending_questions(root, sid="t")
        p.check(any(q.qid == miss.qid for q in pend), f"待答清单里没有那条问题：{pend}")
        # 迟到：答完之后 read_replies 必须能看到它（并能让下一次运行读到）
        p.check(answer_question(root, qid=miss.qid, answer="STOP 先停", late=True, sid="t") == "",
                "迟到的回答没写成")
        replies = read_replies(root, role="D", sid="t")
        p.check(any(r["qid"] == miss.qid and "STOP" in r["answer"] for r in replies),
                f"迟到的回答没被捞出来：{replies}")
        p.check(not any(q.qid == miss.qid for q in pending_questions(root, sid="t")),
                "回答之后它还在待答清单里")

        # 回答形状三态：selected 拼串 / custom 覆盖 / 旧的裸 answer 字段
        q2 = ask_user(root, role="D", question="多选还是单选？",
                      options=["甲", {"label": "乙", "description": "乙的代价"}],
                      timeout_sec=0.0, qid="q0100", sid="t")
        asked_back = [q for q in pending_questions(root, sid="t") if q.qid == "q0100"]
        p.check(q2.state == STATE_PENDING and asked_back
                and asked_back[0].option_labels == ("甲", "乙")
                and asked_back[0].options[1].description == "乙的代价",
                "选项的两种形状没有都被读出来")
        p.check(answer_question(root, qid="q0100", selected=["甲", "乙"], sid="t") == "",
                "多选回答没写成")
        p.check(any(r["qid"] == "q0100" and r["answer"] == "甲、乙" for r in read_replies(root, sid="t")),
                "多选回答没有被拼成一句")
        # 再答一次（人改主意 / 单选覆盖）：latest 那一条的 custom 覆盖 selected，
        # 而 selected 本身留在形状里（要两者一起看的消费方读它）
        p.check(answer_question(root, qid="q0100", selected=["甲"], custom="其实选丙",
                                sid="t") == "", "覆盖式回答没写成")
        p.check(any(r["qid"] == "q0100" and r["answer"] == "其实选丙"
                    and r["selected"] == ("甲",) for r in read_replies(root, sid="t")),
                "custom 没有覆盖 selected（或 selected 丢了）")
        # 老会话文件：只有 `answer` 字段、选项是裸字符串
        SS.append(root, {"kind": ASK_KIND, "qid": "q0900", "role": "D", "text": "老问题",
                         "options": ["老甲"], "timeout_sec": 30.0}, sid="t")
        SS.append(root, {"kind": ANSWER_KIND, "qid": "q0900", "answer": "老回答",
                         "by": "user"}, sid="t")
        old = [r for r in read_replies(root, sid="t") if r["qid"] == "q0900"]
        p.check(old and old[0]["answer"] == "老回答", f"老会话文件的回答读不出来：{old}")
        p.check([q.option_labels for q in list_questions(root, sid="t")
                 if q.qid == "q0900"][0] == ("老甲",), "老事件的裸字符串选项没读出来")

        # 无人值守档：确定性拒绝，问题不落盘（新值 + 历史别名都要拒）
        before = len(list_questions(root, sid="t"))
        for value in ("unattended", "never"):
            refused = ask_user(root, role="M", question="这条要不要问？", policy=value, sid="t")
            p.check(refused.state == STATE_REFUSED and refused.problem == ASK_REFUSED,
                    f"无人值守档（{value}）没有确定性拒绝：{refused.to_dict()}")
            p.check(len(list_questions(root, sid="t")) == before,
                    f"拒绝的那一档（{value}）却把问题落盘了")
            p.check(not refused.answered and refused.qid == "", "拒绝档不该有 qid")
        # 认不出的策略：同样 fail-closed（不许降级成"问一下试试"）
        weird = ask_user(root, role="M", question="x", policy="nevr", sid="t")
        p.check(weird.state == STATE_REFUSED, f"认不出的策略没有被拒：{weird.to_dict()}")

        # 取消：当前轮次的信号为真 ⇒ cancelled（不是 pending，也不是 answered）
        calls = {"n": 0}

        def _cancel() -> bool:
            """扮当前轮次的取消信号：第一次轮询就置位。"""
            calls["n"] += 1
            return True

        cancelled = ask_user(root, role="D", question="会被取消的问题", sid="t",
                             cancel_check=_cancel)
        p.check(cancelled.state == STATE_CANCELLED and cancelled.problem == ASK_CANCELLED,
                f"取消没有落成 cancelled：{cancelled.to_dict()}")
        p.check(calls["n"] >= 1, "cancel_check 一次都没被调用")
        p.check(any(q.qid == cancelled.qid for q in pending_questions(root, sid="t")),
                "取消之后问题不在待答清单里（取消不等于答过了）")

        # 会话枚举：提问落在哪些会话里（界面跨会话扫描那两个函数的判据）
        p.check(session_ids_with_questions(root) == ["t"],
                f"会话枚举不对：{session_ids_with_questions(root)}")
        p.check(len(list_questions(root, sid="t")) >= len(pending_questions(root, sid="t")),
                "list_questions 必须含已回答的那些")

    if p.problems:
        print("SELF-CHECK FAILED")
        for x in p.problems:
            print("  -", x)
        return 1
    print("SELF-CHECK DONE（停着等 / 问了就停 / 取消 / 无人值守拒绝 / 回答形状三态 / 迟到回答）")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(selftest())
