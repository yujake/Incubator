"""LLM 驱动的角色循环：模型决定调哪个工具、唤起谁、给谁留言，框架负责执行与留痕。

角色之间原本没有一条"由模型决定"的协作路径 —— `Conductor.summon` 是给编排层用的
（`run_plan` 拿一份写死的计划去跑），于是"互相唤起"只发生在脚本里。这一层把三件事
接起来：提示词（`agent_prompts`）、模型缝（`llmseam`，每次调用带版本与哈希落档）、
工具与召唤（`ToolRegistry.call` 与 `Conductor.summon`，被拒的理由原样回到模型手里）。

循环形状（正典清单与条数只在 `SHAPES` 一处定义）：`{"tool": ...}` → `ToolRegistry.call(name, role=...)`，角
色面不对就 `role_denied`；`{"summon": ...}` → `Conductor.summon(..., by=<本角色>)`；`{"message": ...}` → 一
条 `agent_message` 事件（持久，收件人下次运行时在收件箱里看到）；`{"final": ...}` → 收工，带自报证据 id。

三态与"不许静默"：没接线 ⇒ 不发请求 + `stop_reason="not_wired"` 并落一条记录；坏 JSON ⇒ `bad_json_limit`（总
数 `run.bad_json` 与连击 `run.bad_json_streak` 分开记，判据是连击）；参数不是合法 JSON（
`judge_bad_args`）另计 `run.bad_args` ⇒ `bad_args_limit`；没拿到可用回复（`judge_timeout` /
`judge_output_limit` / `judge_no_reply:<kind>`）另计 `run.no_reply` ⇒ `model_timeout` / `model_output_limit`
（判据与处置见 `LoopRun.no_reply` 与 `_no_reply_line`）；其中连接类
（`judge_no_reply:<kind>`）另走 `reconnect.BackoffGate`：失败先等（单飞 + 指数退避 + 抖动）
再重试同一轮，等待写进 `kind=reconnect` 事件；补满 `max_bad_json` 次或总等待超限
（`AGENTFLOW_RECONNECT_TOTAL_SEC`，默认 300 秒）⇒ `model_unreachable` 停机，收场那句话
说清"等过多久还是没回来"；工具/召唤被拒带原因码并原样回
给模型；步数或预算耗尽则停，`stop_reason` 如实写进运行记录。消息落进项目会话记录（`sessions.append`，不新增
表），"读过哪些"用 append-only 的 `agent_inbox` 事件登记 ⇒ "投递"可复算。
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
import tempfile
import time
from dataclasses import dataclass, field
from functools import wraps
from pathlib import Path
from typing import Any, ClassVar, Mapping, Sequence

from . import agent_prompts as AP
from . import autoretire as _AR      # 收工前自动收尾的只读判据（ROOTGATE-③）
from . import capabilities as C
from . import clock as CLK
from . import clockwakes as CLKW
from . import leanscope as _LEANSCOPE
from . import policy as P
from . import schema as S
from . import sessions as SS
from . import userio as U
from . import workdemand as WD
from . import llmseam as LL
from . import promptstability as PSTAB
from . import reconnect as RC
from . import stepdispatch as SD
from .llmseam import LlmSeam, assert_real_seam

SHAPES = ("tool", "summon", "summon_many", "message", "handoff", "note", "ask_user", "final",
          "retire", "roster", "interrupt")
#: 出站门：哪些形状由秘书接管（涉及结构化交互的形状要秘书接管）。
#: 判据是"这个形状是不是跨智能体的结构化交互"——
#: `summon` / `summon_many`（委托）· `handoff`（手稿通道）· `message`（私聊/公共频道，
#: 带 `to`/`subject`/`body`/`reply_to` 四个字段与一条协作边准入）。
#: 不在门里的四个（`tool` = 代码的硬闸与参数表；`note` = 写自己的台账；
#: `ask_user` = 直接问用户；`final` = 终态字段闸 `notify_reading`）各有各的接住者，
#: 登记在 `tests/test_secretary.py::STRUCTURED_INTERACTION` / `NOT_STRUCTURED` 那张表里
#: （形状表与登记表等额：新增一个形状不登记就红）。
SECRETARY_OUTBOUND_SHAPES: tuple[str, ...] = ("summon", "summon_many", "handoff", "message")

#: `own.<动作>` 的受控拒绝要原样带回模型的读数键。
#:
#: 为什么要有这张白名单：动作自己的受控拒（`_refuse` 的形态）若只带 `problems` /
#: `missing` / `stmt_id` 那一小撮，那些"为什么没判成"的读数就全丢 —— `same_statement`
#: （同一命题检索：关键词 / 命中几条 / 实际给模型看了哪几条 / 判了没有 / 发了几个模型
#: 调用）、`searched`、`same_as`、`seam_source` 到了模型眼前一个都不剩，于是它只能猜
#: "我是不是参数写错了"。
#:
#: 白名单而不是"全透传"：动作返回值里可能有内部行缓存（`_row`）与大块原文，那些不该
#: 借受控拒漏给模型。新增读数时在这里登记 —— 这是"模型看得见什么"的唯一落点。
_OWN_REFUSAL_READING_KEYS: tuple[str, ...] = (
    # 原有：表/号/依赖面那几个能改参数的读数
    "problems", "missing", "stmt_id", "available_lit_ids",
    "literature_rows", "unresolved", "changes", "upgraded",
    # ③ 判定 / 检索读数（"为什么没判成"必须看得见）
    "searched", "same_statement", "same_as", "seam_source",
    "keywords", "keyword_checked", "hits_total", "hits_named",
    "judged", "model_calls", "proposition_adjudication",
    # 2026-11-28（空心拒信）：动作侧写在这两格里的受控码与一句话理由
    "why", "refused",
)

#: 扁平形态的别名表：`(规范形状, 必须同时出现的键, 留痕标签)`。
#:
#: 这些键集来自「提示词里那个原生函数面」（`framework_summon(role=…, action=…, params=…)`、
#: `framework_summon_many(targets=[…])`）：模型可能把 `framework_summon` 的实参直接当成
#: 一句话写出来 —— 没有 `summon` 这个外层键 —— 整趟运行因此以 `bad_json_limit` 收场。
#: 收下它的判据是「这组键没有第二种含义」（`role`+`action` 只可能是召唤；`targets` 只可能
#: 是批量召唤），而拒收的代价是整趟作废。
#:
#: 只登记这两个：`ask_user` / `note` / `message` 的扁平形态没有证据支持，
#: 而且它们的键（`question` / `text` / `to`）更容易与将来的工具参数撞名 ——
#: 有读数再加，不预先放宽。
FLAT_SHAPE_ALIASES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("summon", ("role", "action"), "role"),
    ("summon_many", ("targets",), "targets"),
    # `retire`（名册口径）：必填键表也在这里一处 ——
    # 父拿着名册名说"A1 退役"。`roster` 不进这张表：它的 `of` 可省（缺省 = 自己），
    # 没有"必填的扁平键"这回事（空键表会让扁平化那条路写出一个没有键的对象）。
    ("retire", ("name",), "name"),
)

#: 这些拒绝理由 ⇒ 自动转成"请主控代唤"的申请。
#:
#: `forbidden_edge`：目标不在 `capabilities.ALLOWED_EDGES` 里（例如 G 想找 A 要文献）；
#: `depth_exceeded`：召唤链已经到 `policy.max_depth`。两者都是"这条路今天不通"，
#: 而不是"我参数写错了" —— 参数错（`invalid_params`）该自己改，越权不该重试。
RELAY_REFUSALS: frozenset[str] = frozenset({"forbidden_edge", "depth_exceeded"})

#: 代唤申请的留言标题（机器可识别的那一位；改它要同时改提示词里的同一句）。
RELAY_SUBJECT = "请代唤"

#: 定义待补那件事的向上报文标题（问直接父）。
#:
#: 为什么与 `RELAY_SUBJECT` 分开：那一条是"我要做的事被策略拒了，请父替我召唤"，
#: 这一条是"我缺一条定义，请父就地给我"。收件人同一套（`_relay_recipient`），
#: 但载荷与事件种类不同 —— 折成同一个标题，审计就分不出"这一次到底是哪种请求"。
DEFINITION_ASK_SUBJECT = "定义待补：请就地给出"

#: 每一步最后读到的那段输出契约。
#:
#: 为什么要在最后一行重述一遍：系统提示词有 6k+ token，循环协议埋在中间；
#: 模型不是不听指令，是没读到 —— 中间那句"请只输出一个 JSON 对象"离它的回答太远了
#: （照抄不全会连续产出散文，三次 `judge_bad_json` 就把这一趟判死）。
JSON_TAIL = (
    "只回一行 JSON（不要解释、不要 Markdown 围栏、不要前后缀）。形状取其一"
    "（键名与嵌套层级照抄，`<...>` 与 `{...}` 是占位符）。把下面这些行**连括号一起抄**、"
    "只把占位符换成你的内容：不要自己数括号、也不要自己加一层嵌套 —— "
    "实测最常见的坏 JSON 就是最后多补一个 `}`。收件人只写**具体实例**（名册名 / 绝对编号）"
    "或 M 的本号：**广播已退场**，以前那种 `to=ALL` 现在会被受控拒绝（`broadcast_retired`），"
    "改点具体的人：\n"
    '{"tool": "<工具名>", "args": {...}}\n'
    # 骨架里没有 `action` 这一格，也不教 `A-H`
    # 这种角色级寻址 —— `_do_summon` 只读 `role` + `task` + `params`（形状里没有填动作的
    # 位置，见那里的注释），而寻址一律落在一个真的角色名上（伙伴表里那一格）。
    '{"summon": {"role": "<伙伴表里的角色名>", "task": "<一件可判定的活>", "params": {...}}}\n'
    '{"summon_many": {"targets": [{"role": "<伙伴表里的角色名>", "task": "<一件可判定的活>",'
    ' "instance": "<可选>"}], "why": "<为什么一次派这一批>"}}\n'
    '{"message": {"to": "<名册名或绝对编号，或 M 的本号>", "subject": "...", "body": "..."}}\n'
    # 骨架里的字段名用协议的首选名：`HANDOFF_PROTOCOL` 逐字写着"旧名仍然接受，但新写的
    # 一律用 `summary`" —— 骨架是每一步都发的那份文档、模型照抄它，两边口径相反却因为
    # 解码器三个名字都收而没有任何地方会报错。判据：
    # `tests/test_agent_loop.py::test_the_skeleton_teaches_the_preferred_handoff_field_names`
    # （骨架必须用 `summary`；且"旧名仍然接受"这半句兼容性也当场真调验证）。
    '{"handoff": {"to": "<名册名或绝对编号，或 M 的本号>", "summary": "<一句话描述>", "body": "<markdown 正文>",'
    ' "refs": ["<前序手稿编号>"], "revises": "<要订正的手稿号，可不填>"}}\n'
    '{"note": "一句话"}\n'
    '{"ask_user": {"question": "...", "options": ["..."]}}\n'
    # 名册口径的两个新形状。`brief` 是"造一个子代理"时必给的一句简介；
    # 复用已有子代理写 `reuse:"D1"`（名册名，不是台账号）—— 它不新增名册项，只多一次调用。
    '{"retire": {"name": "A1"}}\n'
    '{"roster": {"of": "self"}}\n'
    # `interrupt` 停的是某一个子代理当前那一轮 —— 它不是全局叫停
    # （那是 `conductor.stop`，所有人都停），也不是"结束它"（那是 `retire`）。
    '{"interrupt": {"name": "D1"}}\n'
    # `final` 的层级：骨架写顶层 `{"final": <字符串>, "evidence": [...]}`，解码器读的也是
    # 顶层（`_decode_shape` 的 final 那一支），原生工具面的 schema 也是顶层（`llmseam.py` 的
    # `framework_final`）。写成嵌套两层会出事：模型照抄后 `final` 落成一个 JSON 字符串、
    # `evidence` 恒为空 —— 也就是"结论不是一句话、引用全丢"，而形状名两边都是 `final`，
    # 所以 `_shape_of` 那条同源判据照不到这一跳（判据只认形状名，不认字段怎么读）。
    # 判据（已扩到解码器那一跳）：`test_the_skeleton_and_the_parser_speak_the_same_shape`。
    '{"final": "<结论>", "evidence": ["<你实际用到的 id>"]}'
)

#: 公共频道的历史写法：**只读旧数据 + 写入口认得出才拒得掉**，写侧不再产生它。
#: 读侧折算在 :func:`_legacy_all`，拒信识别在 :func:`_is_all_recipient`；退场来历
#: 只说一次，见 :func:`_broadcast_retired_refusal` 的 docstring。
ALL = "ALL"

#: 广播通道退场的受控拒绝码（写入口 `message` / `handoff` 共用一份）。
BROADCAST_RETIRED = "broadcast_retired"

#: 那条拒信里的"那我该怎么办"（两个写入口逐字共用一份，避免两处各写一句）。
_BROADCAST_RETIRED_HOW_TO_FIX = (
    "改点具体的人（收件人必须是实例）：名册名（如 D1）或绝对编号（如 t-000123）；"
    "要通知整棵树就逐层点下去（每层点它自己的直接子代理）；"
    "要跟主控说话就写 M 的本号（M 是顶层发起方，不是角色桶）。")


def _legacy_all(token: Any) -> str:
    """**只读旧数据**：把 legacy `#public` 折算成 `ALL`（历史行里的那个写法）。

    写侧不再产生任何一种"给所有人"的写法（2026-11-16 工具面 / 2026-11-20 通道面 /
    2026-11-25 写侧代码），所以这里没有"写前归一"的调用点；它只服务
    `read_messages` / `read_interjections` / `message_source` 那几条读口，以及
    `_is_all_recipient` 的拒信识别（认得出旧写法才拒得掉）。
    """
    want = str(token or "").strip()
    return ALL if want.lower() == "#public" else want


#: 公聊里"这条其实是在对某个具体代理下指令"的指令语气词表
#: （判据本体 `AgentLoop._public_addressee`；受控词表，加一个取值就是放宽一整格）。
#: 为什么需要这一格：业主 2026-10-19 第 5 条 —— 公共频道若保留，它是公告栏，
#: 不是对话；"公告栏里点名某人下指令"正是绕开名册的那条路（它进的是收件箱，
#: 而收件箱是按角色收的 ⇒ 同角色的所有实例都会读到）。
PUBLIC_DIRECTIVE_MARKS: tuple[str, ...] = (
    "请", "你去", "你要", "要你", "必须", "务必", "立刻", "马上", "尽快",
    "给我", "回我", "回复我", "执行", "照做", "去做", "来做",
)

#: 草稿本目录名：`<项目根>/notes/<角色>.md`。它刻意不在数据面里 ——
#: 于是只读角色（C / H）也能"有手"：写自己的思考不算写数据。
NOTES_DIR_NAME = "notes"

#: 子循环的完整产出落点：`<项目根>/runs/<角色>-<时间戳>-<序号>.json`。
#:
#: 为什么必须落盘而不是塞进召唤结果：真机实测（2026-09-29）M 拿到的 D 的结论被摘要截断，
#: 于是它只能发留言去问 D"把结论正文回传" —— 而 D 的循环早已结束，问也问不回来。
#: 正确做法是把长产出放磁盘、把路径给上游：上游有眼睛（fs.read），自己去读全文。
RUNS_DIR_NAME = "runs"
#: `runs/<角色>-<时间戳>-<序号>.json` 里序号的上限（B11 的 `O_EXCL` 重试用它兜底）。
_RUN_ARTIFACT_MAX_SEQ = 9999

#: 单个工具结果回给模型时的字符上限（超了按字段截断并写明截了多少）。
#:
#: 窗口太小，模型就会把步数花在"换个姿势再读一遍"上：验收表、断言台账、findings
#: 装不进小窗口时，表现不是"模型笨"，而是"它反复做同一件事"。6000 = 两倍"一条定理
#: 切片"（`test_budget_knobs.STATEMENT_SLICE_CHARS` = 2600）：一次能装下半篇的连续
#: 正文，而代价（每步多一点 token）远小于"重读二十次"的代价。
RESULT_CHARS = 6000
#: 模型自己那一步说了什么，回显时的上限（够长到能看见自己给的参数没被截成半截路径）。
ECHO_CHARS = 600


def _clip(value: Any, limit: int = RESULT_CHARS) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return text
    return text[:limit] + f"…（原文 {len(text)} 字，已截断）"


#: 板项正文（`tasks.detail`）的上限 —— 写入侧与渲染侧共用这一个数，不许两处各拍一个。
#:
#: 关系一句话（交接口径）：写入侧定"存多少"，渲染侧定"念多少"，念的那个不许小于存的。
#: 两条都在这个常量上收口：`obligations._register_body` / `_resubmit_body` 按它截（存多少），
#: `_clip_board_detail` 也按它截（念多少）；两处调同一个数，就不存在"写者认为完整、
#: 读者却被再切一刀"的缝。
#:
#: 480 是量出来的，不是拍的：`b-register` 的完整正文 462 字（收口条件起于 211、
#: "两条路"起于 319、第 ② 条「明确放弃…理由与时间…作废」的句号落在 462），
#: 480 = 462 + 18 字余量（命题号 / 稿路径 / 时刻在正常范围内变长）；
#: `v-resubmit` 的完整正文 306 字（同一档义务，两条出路在 217–300）。
#:
#: 比这更小的上限会把两条出路都切掉：`v-resubmit` 只剩到"…同时"（`作废` 没了），
#: `b-register` 连第 ② 条都看不见 —— 收件人读到的是"只有必须收录这一条路"。
#: 超过 480 的只可能来自旧台账 / 别的写者，那时照旧截断并指路
#: （`BOARD_DETAIL_TRUNCATED`）—— 只留一个省略号，收件人会以为那条路本来就不存在。
BOARD_DETAIL_CHARS = 480
#: 板项正文被渲染层截断时补的那句指路（"完整内容在哪"必须写出来）。
BOARD_DETAIL_TRUNCATED = "…（正文截断过，完整内容在台账 detail）"


def _clip_board_detail(value: Any, limit: int | None = None) -> str:
    """板项正文进提示词的那一格：不超上限原样给；超了才截，并指路"全的在台账 detail"。

    为什么不复用 `_clip`：它截断后只说"原文 N 字，已截断"—— 读的人知道少了，却不知道
    少的那一段去哪里读。对"两条出路"这种必须完整读到的正文，那等于把第二条路藏起来。

    `limit` 默认取模块级的 `BOARD_DETAIL_CHARS`（调用时才读，不绑死在签名上）：
    判据要能把上限打回 300 做反真空。
    """
    cap = max(1, int(BOARD_DETAIL_CHARS if limit is None else limit))
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= cap:
        return text
    return text[:cap] + BOARD_DETAIL_TRUNCATED


#: 观测层渲染单个字段时的下限（给最短的那个字段也不能给到 0 字）。
FIELD_CHARS_MIN = 120
#: 落进"审计记录/台账"的字符串上限。观测层给模型看的是预算内的视图，
#: 而记录要的是"他当时到底拿到了什么" —— 这个上限只防"一屏数据把会话文件撑爆"。
#:
#: 别拿会话记录量"模型看到的窗口有多大"：记录里的 `data` 是「审计副本」，它被这一档
#: 切到 2000 字（标记是"落档截断"），而模型看到的观测是 `RESULT_CHARS`/`_clip_fields`
#: 那一份。两者的数不一样，量错了就会得出"RESULT_CHARS 太小"这种反向结论。
RECORD_CHARS = 2000


def _flatten_one_level(result: Mapping[str, Any]) -> dict[str, Any]:
    """把工具结果里那一层 `data` 字典摊平（`data.rows` 这样带前缀）。

    为什么要摊平：工具的 `data` 常常是一个十几个键的字典，而"按字段分配预算"
    只有在这一层才谈得上。摊平之前 `data` 是一个字段，它的尾巴（比如 `documents`
    那一栏 —— 验收表背后的 doc_id）会被整段切掉，而切掉的部分
    恰好是"下一步该派谁"的读数。
    """
    top = list(result.items())
    flat: dict[str, Any] = {}
    for key, value in top:
        if isinstance(value, Mapping) and len(value) > 1:
            for sub, inner in value.items():
                flat[f"{key}.{sub}"] = inner
        else:
            flat[key] = value
    return flat


def _render_fields(result: Mapping[str, Any], limit: int = RESULT_CHARS
                   ) -> tuple[dict[str, Any], dict[str, int]]:
    """把一步的结果摊平、逐字段限长：返回（渲染字典, 被剪字段的实给字数）。

    第二个返回值是「观测层到底给了模型多少」的唯一读数来源：键是**被剪过**的字段，
    值是它实际给出的字数（不含截断说明）。没被剪的字段不在里面，调用方用原值长度即可。
    `fs.read` 的三格读数（`observed_chars` / `file_chars` / `cut`）与续读建议都从它算
    —— 不许各处再按字符串长度各数一遍：那正是"两个截断口径"的老病根。

    预算按"便宜的先给满、贵的再平分"来分，而不是等分：等分在两头都错 ——
    一个 `data` 独大的结果（`fs.read`）会被压到 1/5，而十几个键的结果（验收表）
    会把每一栏都压成 120 字。这里先让"放得下的小字段"整份通过，剩下的额度再给大字段平分。
    """
    flat = _flatten_one_level(result or {})
    rendered = {key: (value if isinstance(value, str)
                      else json.dumps(value, ensure_ascii=False, default=str))
                for key, value in flat.items()}
    cheap_cap = max(FIELD_CHARS_MIN, limit // 8)
    cheap = [key for key, text in rendered.items() if len(text) <= cheap_cap]
    big = [key for key, text in rendered.items() if len(text) > cheap_cap]
    left = max(FIELD_CHARS_MIN, limit - sum(len(rendered[key]) for key in cheap))
    per = max(FIELD_CHARS_MIN, left // len(big)) if big else 0
    out: dict[str, Any] = {}
    observed: dict[str, int] = {}
    for key, value in flat.items():
        text = rendered[key]
        budget = len(text) if key in cheap else per
        if len(text) > budget:
            out[key] = (text[:budget] +
                        f"…（该字段原 {len(text)} 字，这里只给了前 {budget} 字 —— 这是**观测层**的截断，"
                        f"不是内容没了；要后面的部分见下面的续读办法）")
            observed[key] = budget
        else:
            # 没被截的字段保持原样（结构还在），只有被截的那个退化成"带说明的字符串"。
            out[key] = value
    return out, observed


def _dump_fields(rendered: Mapping[str, Any], limit: int = RESULT_CHARS) -> str:
    """渲染字典 → 模型看到的那段 JSON 文本（整体超长时再兜一刀，见 `_clip`）。"""
    text = json.dumps(dict(rendered), ensure_ascii=False, default=str)
    return text if len(text) <= limit * 2 else _clip(text, limit * 2)


def _clip_fields(result: Mapping[str, Any], limit: int = RESULT_CHARS) -> str:
    """把一步的结果渲染出来，但逐字段限长，而不是整体切掉尾部。

    为什么不是 `_clip(result)`：`meta`（里面有 `total_bytes` / 续读位置）与同批到达的
    新消息都在 JSON 的尾部，整体截断正好把它们切掉 ⇒ 模型只知道"内容很长"，
    不知道"怎么读剩下的"，于是反复重读同一个开头。逐字段限长保证每个键都在，
    代价是每个键都短一点。字段预算与"实给多少字"的唯一实现是 `_render_fields`。
    """
    out, _observed = _render_fields(result, limit)
    return _dump_fields(out, limit)


#: `fs.read` 观测读数的键（`_file_read_readings` 的产出；`_observe` 照这个顺序并进返回）。
FILE_READING_KEYS: tuple[str, ...] = ("observed_chars", "file_chars", "cut",
                                      "read_state", "next_line", "lines_seen")


def _file_read_readings(result: Mapping[str, Any],
                        observed: Mapping[str, int]) -> dict[str, Any] | None:
    """`fs.read` 那一次观测的读数：看了多少 / 全文多少 / 剪没剪 / 三态。

    口径只在这里定一次（工具侧的 `file_chars` / `shown_chars` / `line_range` 由
    `tools/fs_tools.fs_read` 给，见它的 docstring）：

    - `observed_chars`：模型这次真的看到的正文字符数。工具的分段窗口与观测层的
      逐字段剪裁取小的那个（`observed["data"]` 是被剪过的实给字数；没剪就是窗口长度）。
    - `file_chars`：整份文件的字符数（不是字节数）。字节上限先读过一刀时读不出来
      ⇒ `None` —— 不知道不等于 0，更不等于读完。
    - `cut`：`observed_chars < file_chars`。`file_chars is None` 时一律 `True`：
      未知不是完整。
    - `read_state`：complete / partial / unknown / failed。读失败不许折成"读完了"，
      没读完不许折成"完成"（三态纪律）。
    - `next_line` / `lines_seen`：下一条该从第几行起、这次观测真的到了哪一行的区间。
      工具窗口（`meta.line_range`）说的是"取了多少行"，这里是"看见了多少行" ——
      观测层在字符上先剪一刀时两者不同，两块数不许混用。

    不是 `fs.read` 的结果返回 `None`（本函数不替别的工具编读数）。
    """
    meta = result.get("meta")
    if not isinstance(meta, Mapping) or "file_chars" not in meta:
        return None
    total = meta.get("file_chars")
    total = int(total) if isinstance(total, int) else None
    if result.get("ok") is False:
        # 失败这一档 `data` 是 None（没读到正文）—— 先判它，别被"不是字符串"当成
        # "这不是一次读文件"漏掉：三态里最不能折的那一折就是"没读成"。
        return {"observed_chars": 0, "file_chars": total, "cut": True,
                "read_state": "failed", "next_line": None, "lines_seen": []}
    data = result.get("data")
    if not isinstance(data, str):
        return None
    cap = observed.get("data")
    seen_chars = int(cap) if isinstance(cap, int) else len(data)
    seen_chars = max(0, min(seen_chars, len(data)))
    start = int(meta.get("start_line") or 1)
    if seen_chars < len(data):
        # 观测层剪在字符上：给了哪些行要现算（这是"看见"的行区间，不是工具取的窗口）。
        prefix = data[:seen_chars]
        whole = prefix.count("\n")
        mid_line = bool(prefix) and not prefix.endswith("\n")
        end = start + whole - 1 if not mid_line else start + whole
        seen = [start, end] if end >= start else []
        next_line = start + whole
    else:
        rng = meta.get("line_range")
        seen = ([int(rng[0]), int(rng[1])]
                if isinstance(rng, (list, tuple)) and len(rng) == 2 else [])
        nxt = meta.get("next_line")
        next_line = int(nxt) if isinstance(nxt, int) else None
    if total is None:
        return {"observed_chars": seen_chars, "file_chars": None, "cut": True,
                "read_state": "unknown", "next_line": None, "lines_seen": seen}
    cut = seen_chars < total
    return {"observed_chars": seen_chars, "file_chars": total, "cut": cut,
            "read_state": "partial" if cut else "complete",
            "next_line": next_line if cut else None, "lines_seen": seen}


def _for_record(result: Mapping[str, Any]) -> dict[str, Any]:
    """落档用的结果视图（长字符串截到 `RECORD_CHARS`，其余原样）。"""
    out: dict[str, Any] = {}
    for key, value in (result or {}).items():
        if isinstance(value, str) and len(value) > RECORD_CHARS:
            out[key] = value[:RECORD_CHARS] + f"…（落档截断，原 {len(value)} 字）"
        else:
            out[key] = value
    return out


def _continue_hint(result: Mapping[str, Any],
                   readings: Mapping[str, Any] | None = None) -> str:
    """从结果里读出"还要更多怎么办"，写成一句可执行的话。

    没有续读办法时返回空串（不编造）。这是上一个坑的正面：截断必须附带出路，
    否则"少给一点并说清楚"仍然等于"给不出来"。

    `readings` 是观测层对 `fs.read` 现算的那几格（见 `_file_read_readings`）。
    它在的时候，这一句里的数字与"下一条从第几行起"一律以它为准：工具的
    `meta.next_line` 说的是"窗口取到哪一行"，而观测层可能先在字符上剪了一刀 ——
    两者不是一回事，混用就会把模型引到一段它其实没看过的行上。
    """
    meta = result.get("meta")
    if not isinstance(meta, Mapping):
        return ""
    tool = "fs.read" if readings else str(result.get("tool") or "该工具")
    # 续读那一格与总行数各只读一次（`total_lines` 原先三处各 `.get` 一遍）。
    window_next = meta.get("next_line")
    total_lines = meta.get("total_lines")
    first = int(meta.get("start_line") or 1)
    last = None
    if readings and readings.get("lines_seen"):
        first, last = int(readings["lines_seen"][0]), int(readings["lines_seen"][1])
    if last is None:
        last = first + max(0, int(meta.get("lines_read") or 0)) - 1
    size = ""
    if readings and readings.get("file_chars") is not None:
        size = f"；本次 {readings['observed_chars']} 字 / 全文 {readings['file_chars']} 字"
    if window_next is not None:
        # 工具自己就是分段读的：下一段从工具说的地方起；但若观测层在这一次窗口里
        # 又剪了一刀，就以观测读数为准（否则会把模型引到它没看过的行上）。
        next_line = window_next
        if readings and readings.get("next_line") is not None:
            next_line = readings["next_line"]
        return (f"【续读】{tool} 本次到第 {first}–{last} 行（共 {total_lines} 行）{size}："
                f"再调一次 {tool}(path=…, start_line={next_line}) 接着读")
    if meta.get("truncated"):
        unknown = ""
        if readings and readings.get("file_chars") is None:
            unknown = "；全文多少字这一次读不出来（不是读完了）"
        return (f"【没读完】{tool} 只读了前 {meta.get('bytes_read')} / "
                f"{meta.get('total_bytes')} 字节{unknown}："
                f"要剩余部分就再调一次并给更大的 max_bytes")
    if readings and readings.get("read_state") == "failed":
        return (f"【没读成】{tool} 这一次一个字的正文都没拿到（不是读完了，也不是文件是空的）："
                "先照上面的错误改路径或换一件工具，再来读")
    if readings and readings.get("read_state") == "partial":
        n, m = readings["observed_chars"], readings["file_chars"]
        nxt = readings.get("next_line")
        if nxt is not None:
            # 从第 1 行起的整段读才算"前 N 字"；从中间起的窗口如实说是"第 a–b 行这 N 字"。
            seen = (f"你只看到前 {n} 字" if first <= 1
                    else f"你只看到第 {first}–{last} 行这 {n} 字")
            return (f"【分段】{seen}，全文 {m} 字，剩余用 {tool}(path=…, "
                    f"start_line={nxt}) 取（下一条从第 {nxt} 行起）")
        if n == 0:
            # `start_line` 越过文件尾：空窗口不是"文件是空的"（工具那侧的 note 已这么说）。
            return (f"【分段】你只看到 0 字（第 {first} 行起已经超出文件尾），全文 {m} 字；"
                    "文件本身不是空的 —— 要正文从第 1 行起再读一次")
        return (f"【分段】你只看到第 {first}–{last} 行这 {n} 字，全文 {m} 字；"
                "已经到文件尾 —— 前面的行还没给过，要从第 1 行起再读一次")
    return ""


def _observe(result: Mapping[str, Any]) -> str:
    """一步的结果 → 模型看得见的那段文本（`data` 可截，`meta` 与续读提示必须到）。

    `fs.read` 多一步：把「看了多少 / 全文多少 / 剪没剪」三格（外加三态、下一行、
    这次真的到了哪些行）写进同一份 JSON 的顶层，再让 `_continue_hint` 生成那句
    逐字的"你只看到前 N 字，全文 M 字，剩余用 fs.read(path=…, start_line=X) 取"。
    读数与提示由同一个函数算（`_file_read_readings`）—— 于是不会再有
    "正文剪了、提示还说整段给了"这种两个口径打架的形态。
    """
    out, observed = _render_fields(result)
    readings = _file_read_readings(result, observed)
    if readings:
        out.update({key: readings[key] for key in FILE_READING_KEYS})
    text = _dump_fields(out)
    hint = _continue_hint(result, readings=readings)
    return text + ("\n" + hint if hint else "")


# ---------------------------------------------------------------- 简报行的唯一拼法
#
# 下面四个函数是「一步在 transcript 里长什么样」的「唯一拼法」：循环里 `transcript +=`
# 用的是它们，`resume_transcript(...)`（从会话记录重建续跑用的 transcript）用的也是它们。
#
# 为什么必须只有一处（这是这一版最重要的一条结构要求）：续跑要写进 `run.transcript`
# 的那份简报，必须与当时那一趟逐字一致 —— 否则"续跑"会变成"换一段稍微不同的话
# 接着问"，而模型对同一件事的下一步会因此漂移，且没有任何判据看得见这个漂移。
# 两处各写一份 f-string 的形态，实测只会在第一次有人改文案时对不上（而那时没有测试）。
def _canonical(value: Any) -> Any:
    """把一份结构按键名递归排序（字典的键顺序在落档时被钉死）。

    为什么需要它：`SS.append` 写事件时用的是 `json.dumps(..., sort_keys=True)`，
    所以「从事件读回来」的那份 payload/result 是排好序的，而循环手里那份是模型
    JSON 的原始键序。`_step_line` 两边都要调 —— 于是它在"当时那一份"与"重建那一份"
    之间必须走同一条口径：按键排序。否则"逐字相等"永远差一个键序，
    而那种差异在读差异的人眼里看起来像"内容变了"（实测：重建出来的 `[第 1 步]`
    与当时那一行只是键序不同，判据报的是"没有接着上次那份对话"）。
    """
    if isinstance(value, Mapping):
        return {str(k): _canonical(value[k])
                for k in sorted(value, key=lambda k: str(k))}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


#: 指纹里不算调用身份的键（`draft/37` §140）：`why` 是"我为什么这么做"的自述，
#: 换个说法不该让同一次调用变成"新的"—— T2 第 5 趟 M 写了 14 条近乎相同的 note，
#: 只因为正文里带"第 N 步："这个前缀，§136 的活性判据一次也没响。
PROSE_KEYS: tuple[str, ...] = ("why",)
#: 正文里的"第 N 步"前缀（同上：它是自述里的时间戳，不是调用内容）。
_STEP_PREFIX_RE = re.compile(r"第\s*\d+\s*步[:：]?")


def _strip_step_prefixes(value: Any) -> Any:
    """把字符串里的"第 N 步"前缀抹平成 `第N步`（递归；只对正文形状用）。"""
    if isinstance(value, str):
        return _STEP_PREFIX_RE.sub("第N步", value)
    if isinstance(value, Mapping):
        return {k: _strip_step_prefixes(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_strip_step_prefixes(v) for v in value]
    return value


def _call_key(shape: str, payload: Mapping[str, Any]) -> str:
    """一次调用的"键"：形状 + 参数（规范化 JSON）。用于"这是不是同一次调用"。

    `default=str`：载荷里可能有非 JSON 值（工具层塞进去的对象），
    这一个是判据输入而不是交付面，所以只求"同样的载荷得到同样的键"。
    自述字段（`why`）与正文里的"第 N 步"前缀不参与（见 `PROSE_KEYS` 的理由）。
    """
    clean = {k: v for k, v in dict(payload or {}).items() if k not in PROSE_KEYS}
    if shape in ("note", "message", "handoff"):
        clean = _strip_step_prefixes(clean)
    return json.dumps([shape, clean], ensure_ascii=False, sort_keys=True, default=str)


def _call_reading(result: Mapping[str, Any]) -> str:
    """一步结果的"读数"：规范化 JSON。同样的调用 + 同样的读数 = 没有新事实。"""
    return json.dumps(_for_record(result or {}), ensure_ascii=False,
                      sort_keys=True, default=str)


#: 一次召唤里"这件事是什么"的主题字段（按优先级）：同一个主题 + 同一类读数 = 同一条路。
#: 为什么按字段值取主题、而不是拿整份参数：参数里最先变的往往是"这次改的那一处"
#: （Lean 源码、一行措辞），而主题字段恰恰是不该变的那一部分。
_STALL_SUBJECT_KEYS: tuple[str, ...] = ("claim", "statement_full", "topic", "title",
                                        "problem", "script_path", "path", "doc_id")


def _norm_subject(value: Any) -> str:
    """主题的规范化：压空白、去标点、转小写、截前 60 字（换一行不算换了题目）。"""
    text = str(value or "")
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff ]+", "", text)
    return text[:60]


def _summon_reading_class(result: Mapping[str, Any]) -> str:
    """召唤这一步的"读数类"：只取结论形态（`reason` / `verified` / `outcome`），不取数值。

    `result["payload"]` 是工具层原样回的那份 JSON（字符串），真机里形如
    `{"checked": true, "verified": false, "reason": "compile_error", ...}` ——
    `reason` 正是"这一类的结论"。
    """
    raw = result.get("payload")
    data: Any = {}
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
    elif isinstance(raw, Mapping):
        data = dict(raw)
    if not isinstance(data, Mapping):
        data = {}
    for key in ("reason", "status", "outcome"):
        got = data.get(key) or result.get(key)
        if isinstance(got, str) and got:
            return f"{key}={got[:40]}"
    if "verified" in data:
        return f"verified={bool(data['verified'])}"
    return f"outcome={result.get('outcome') or result.get('status') or 'ok'}"


def _stall_key(shape: str, payload: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    """「同一条路」的粗键：目标 + 主题 + 读数类（`draft/39` §6.23 的 D31）。

    真机读数（T1 第 17 趟）：M 连着 19 次 派 `E.check_formal`，每一步都改一处
    Lean 源码再试，读数一路是 `reason=compile_error`（报错从 `expected token`
    变成 `unsolved goals` / `simp made no progress`）—— 参数每次都不同，于是
    `_call_key` 那条"同参数"的连击每步都归零，活性判据眼看着它烧掉 60 步 / $1.6、
    一句话都没说。"改了参数"不等于"换了做法"：这一条认的是同一条路 + 同一类读数。

    只对召唤（`summon` / `summon_many`）算：工具调用那条路已经由
    `_call_key` + `_call_reading` 逐字看住了，再叠一层只会把"参数确实变了的重问"
    误判成卡住。
    """
    if shape not in ("summon", "summon_many"):
        return ""
    if shape == "summon":
        targets = [payload]
    else:
        targets = [t for t in (payload.get("targets") or []) if isinstance(t, Mapping)]
    if not targets:
        return ""
    parts: list[str] = []
    for t in targets:
        params = t.get("params")
        params = params if isinstance(params, Mapping) else {}
        subject = ""
        for key in _STALL_SUBJECT_KEYS:
            if params.get(key) not in (None, ""):
                subject = _norm_subject(params[key])
                break
        parts.append(f"{t.get('role')}.{t.get('action')}#{subject}")
    return "|".join(sorted(parts)) + "|" + _summon_reading_class(result)


def _stall_line(*, streak: int, alert: int, what: str) -> str:
    """「同一条路」那一步的提醒（D31）。

    与 `_dead_loop_line` 的分工：那一条认"同一个调用"，这一条认"同一件事、同一类结果"。
    这一条不宣告任何判停（`stall_*` 不参与 `stop_reason`）：真机里那条路最后是
    走通了的，问题不在"该不该停"，而在"没人把这件事说出来、也没人给它一个预算"。
    """
    if streak >= alert:
        return (f"【同一条路】同一件事、同一类读数，这是连续第 {streak} 次（{what}）——"
                f"参数改了但结论没变，那不是新做法。把命题改小到能一次过，"
                f"或者把「卡在哪」写进 final 并如实记「未核到」；"
                f"别把剩下的预算继续交给同一类失败。")
    return (f"【同一条路】同一件事、同一类读数，这是连续第 {streak} 次（{what}）——"
            f"再试之前先换一样东西：把命题改小、换检查条件，或者换一条路"
            f"（数值实验 / 文献 / 论证）。")


#: 参数类拒绝的标记（出现在结果里的 `kind`/`refusal_reason`/`detail` 上）——
#: 命中的那一步要把声明的参数表原样回给模型（`draft/37` §140 的协作改进 A）。
_PARAM_REFUSAL_MARKERS: tuple[str, ...] = (
    "invalid_params", "param_error", "参数不合法", "validation_error", "missing_param",
    "unknown_param", "params_invalid", "budget_incomplete", "bad_params",
)


def render_params(schema: Any) -> str:
    """把一份参数 schema 渲染成一行可读的"参数表"（键 / 类型 / 必填 / 枚举 / 说明）。

    为什么要它：模型被拒时唯一能自救的信息就是声明的形状。T2 第 5 趟里
    `D.register_conjecture` 撞了 18 次参数错、`F.create_plan` 撞了 4 次 ——
    而 `testable` / `budget` 当时的声明只有 `{"type": "object"}`（子键一个字没写）。
    这里的渲染与那条修法是同一件事的两半：声明写清 + 被拒时原样回给模型。
    """
    if not isinstance(schema, Mapping):
        return ""
    props = schema.get("properties")
    if not isinstance(props, Mapping):
        return ""
    required = {str(x) for x in (schema.get("required") or [])}
    parts: list[str] = []
    for key, spec in props.items():
        if not isinstance(spec, Mapping):
            continue
        bits = [str(spec.get("type") or "?")]
        if str(key) in required:
            bits.append("必填")
        enum = spec.get("enum")
        if isinstance(enum, (list, tuple)) and enum:
            bits.append("枚举 [" + "/".join(str(x) for x in list(enum)[:8]) + "]")
        if spec.get("description"):
            bits.append(str(spec["description"])[:110])
        parts.append(f"{key}: " + "，".join(bits))
    tail = "（参数表是封闭集合：多传一个键会被拒）" if schema.get("additionalProperties") is False else ""
    return "；".join(parts) + tail


def looks_like_a_param_refusal(result: Any, *, depth: int = 4) -> bool:
    """这一步是不是"参数形状/取值不对"那一类拒绝（递归找标记，只找有限层）。"""
    if depth <= 0:
        return False
    if isinstance(result, Mapping):
        for key in ("kind", "refusal_reason", "detail", "error", "problem"):
            text = str(result.get(key) or "")
            if any(mark in text for mark in _PARAM_REFUSAL_MARKERS):
                return True
        return any(looks_like_a_param_refusal(v, depth=depth - 1) for v in result.values())
    if isinstance(result, (list, tuple)):
        return any(looks_like_a_param_refusal(v, depth=depth - 1) for v in result)
    return False


def _call_brief(shape: str, payload: Mapping[str, Any]) -> str:
    """一句话说清"这一次调用是什么"（给「原地打转」的提醒与收工语用）。"""
    if shape == "tool":
        return f"工具 {payload.get('name')}"
    if shape == "summon":
        return f"唤起 {payload.get('role')}.{payload.get('action')}"
    if shape == "summon_many":
        return f"一批唤起（{len(payload.get('targets') or [])} 项）"
    if shape in ("note", "message", "handoff"):
        return f"一条 {shape}"
    return shape


def _first_call_action(face: Any, call: Any, shape: str, payload: Mapping[str, Any]) -> str:
    """这一步第一条调用的动作名（读数用：广告名映回真名，`fs_read` → `fs.read`）。

    只服务"逐条记账"的第一条那一格 —— 其余条目的名字由 `stepdispatch` 从载荷里取。
    取不到（没有原生面 / 没有调用表）就退回形状名，绝不编一个名字出来。
    """
    calls = tuple(getattr(call, "tool_call_list", ()) or ())
    if face is not None and calls:
        try:
            return str(face.action_name(calls[0]))
        except Exception:  # noqa: BLE001 —— 读数坏了不许带走这一步
            pass
    return SD.action_of(shape, payload)


# D-35 的读数"只执行第 1 条"到 2026-10-22 为止是本文件唯一处理"一步多条调用"的落点。
# 现在那件事搬到 `stepdispatch.catch_step_request`（接住 → 拆分 → 逐条执行 → 汇总），
# 理由与"为什么不能在循环里再写一段多条怎么办"见该模块 docstring。
# 本文件不再有"多条怎么办"的分支：循环只按 `StepDispatch.items` 逐条走同一条路
# （判据 `tests/test_multi_call_is_split_and_executed.py` 的"没有旁路"那一条扫源码）。


def _dead_loop_line(*, streak: int, same_reading: int, limit: int, what: str) -> str:
    """「原地打转」那一步的提醒：同调用 + 同读数 ⇒ 这一步没有新事实。

    为什么它必须能从句结果重建（`draft/37` §136 的实现约束）：transcript 有两条产路
    —— 循环里当场 `+=`，以及 `resume_transcript` 从会话记录重建。这段话由
    `_step_line` 渲染（它读的就是那一步的 `result`），所以两条产路逐字同一份；
    写成"循环里另加一句"的形态会在续跑时丢掉这一句，而没有任何判据看得见那个漂移。

    两种措辞分开（`same_reading == streak` 才算"没有新事实"）：读数在变的重问
    （轮询、等状态）是正当的 —— 它不该被说成"原地打转"，但也值得被问一句
    "它还会给你新东西吗"（那是三态纪律：把"没变"与"在变"写清楚，别折成一档）。
    """
    if same_reading >= streak:
        return (f"【没有新事实】同一个形状、同一份参数、同样的读数，这是连续第 {streak} 次"
                f"（{what}）。重复同一次调用不会产生新读数：换参数、换脚本、换子目标，"
                f"或者把「卡在哪」写进 final 收工。连续 {limit} 次这一趟会以 "
                f"`no_progress_limit` 收工 —— 那不是失败，是「这一趟没有往前走」。")
    return (f"【同一个调用】同一个形状、同一份参数连着第 {streak} 次（同一读数连着 "
            f"{same_reading} 次，{what}）—— 读数还在变，所以这不是原地打转。"
            f"但连着问同一件事三次之后，先问自己一句：它还会给你新东西吗？"
            f"不会再给就换做法，或者把「卡在哪」写进 final 收工。")


#: 拒因的"谁在拒"那一格：受控拒因码 → 判停用的稳定键。
def _structured_refusal_code(result: Mapping[str, Any]) -> str:
    """工具层的结构化"业务拒绝"（`_refusal_key` 的第 5 / 6 档，抽成一支好打桩）。

    两档（真机 `paper-rewrite-3` 的读数把它们的优先级倒过来了，见 `_refusal_key`）：

    - `patrol_round.missing` 非空 ⇒ `"patrol_round_missing"`：轮查这一轮漏了号；
    - `data.status == "refused"` 且 `data.refused` 非空 ⇒ 那一格（如 `not_active`）。

    为什么单独一个函数：反真空判据要能**只摘掉这两档**而不动框架闸那一档
    （`tests/test_the_patrol_round_reaches_the_same_channel.py::test_h_missing_enters_the_same_refusal_channel` 就是这么打的）。
    """
    round_ = result.get("patrol_round")
    if isinstance(round_, Mapping) and round_.get("missing"):
        return "patrol_round_missing"
    data = result.get("data")
    if isinstance(data, Mapping) and str(data.get("status") or "") == "refused":
        return str(data.get("refused") or "")
    return ""


def _refusal_key(result: Any) -> str:
    """这一步"被什么拒了"的稳定键（空串 = 这一步没被拒）。

    ## 键只装"谁在拒"，绝不装读数

    这是读数纪律：同一道闸在不同拍里给出的键必须逐字相同，否则
    "同一拒因连续 N 次"永远累计不起来（判停就成了摆设）。所以键里只有受控拒因码
    （`refused` / `refusal_reason`）与工具层的结构化档（`meta.kind`）——
    "拒的时候局面是什么样"（子数、在册数、候选项）留在 `refusal_reading` 那一格，
    由 `_refusal_beat` 拿去做"一模一样的拒"的第二半判据。

    ## 六个来源，按优先级

    1. `refused`：框架闸给的理由码（`children_running` / `monitor_turn_restricted` /
       `not_in_roster` / `no_owner`…）；
    2. `refusal_reason`：受控词表那一档（召唤被拒的 `forbidden_edge`、动作 `refuse(...)`
       的 `invalid_params`…）；
    3. `ok=False` 且带 `meta.kind`：工具层的结构化档（`role_denied` / `param_error` /
       `unknown_tool` / `tool_error`…）。工具层把 handler 的 `refuse(...)` 摊平成
       `{tool, ok, data, error, meta}`，细一档的原因只剩 `meta.kind` 这一处可读；
    4. 都没有 ⇒ 空串（这不是拒因：坏 JSON / 没回复 / 超时各走自己那一档）。

    `final_refused`（收工门）刻意键成空串：它有自己的上限（`max_final_refused`），
    两套账同时记同一件事，读数就说不清是哪一套停的。

    边界：逐项被拒的批量（`summon_many` 的 `results[].refusal_reason`）不算"这一步被拒"
    —— 那一步本身派出了活，被拒的是其中几项，它们有自己的读数（`summons_refused`）。

    ## 第 5 / 第 6 档：工具层的结构化"业务拒绝"与轮查漏号（PATROL-ROUND，2026-12-02）

    改前这两件都不进这条通道，于是真机 `paper-rewrite-3` 的读数恰好反着：

    - 对着**已经死掉的号**说「过」（`data.refused="not_active"`，`ok=True`）被拒 5 次
      ⇒ 一格都不计、连提醒都没有；
    - **格式写错**（`ok=False` + `meta.kind`）⇒ 进连击，5 条就判死整趟。

    判据恰好拦错了那一头。所以加两档：

    5. `data.refused` 且 `data.status == "refused"`：工具层的业务拒绝（三态里的"拒了"那一档，
       与 `ok=False` 的框架错误分得开）。只认 `status=="refused"` 这一格，不许把所有
       带 `refused` 的回执都收进来 —— 那会把 `already_done` 一类"其实办完了"的读数
       算成拒因；
    6. `patrol_round.missing` 非空：这一轮轮查**漏了号**（SOP 逐字：「那一轮里漏掉任何一个
       活跃号都算没做完」）。框架在 `_do_tool` 把工具回执里的 `patrol_round` 抬到顶层
       （`{"verdicts": …, "missing": [...]}`），这一档读的就是它。

    两档都排在"顶层 `refused`"之后：框架闸自己的理由码永远优先，工具层读数不与它抢。
    """
    if not isinstance(result, Mapping):
        return ""
    if result.get("final_refused"):
        return ""
    code = str(result.get("refused") or result.get("refusal_reason") or "")
    if not code:
        code = _structured_refusal_code(result)
    if not code:
        meta = result.get("meta")
        if result.get("ok") is False and isinstance(meta, Mapping):
            code = str(meta.get("kind") or "")
    if not code:
        return ""
    kind = str(result.get("kind") or "")
    return f"{code}|{kind}" if kind else str(code)


def _refusal_nudge_line(*, streak: int, limit: int, key: str, what: str) -> str:
    """「同一个拒因」连着第 N 次的那一句提醒（与 `_dead_loop_line` 同族）。

    为什么这一档必须存在：拒信只说"这一次为什么被拒"，它说不了"你已经撞了三下同一道闸"。
    模型读到的是同一条处置路径 —— 没有这一句，它只会在同一处再撞两下，然后被框架
    直接收工（那两笔模型调用买不到任何新做法）。
    """
    return (f"【同一个拒因】{what}被同一道闸连着拒了第 {streak} 次（拒因键 {key}）——"
            "这几步的处置路径一模一样，再问一次还是同一个答案。"
            f"连续 {limit} 次同样的拒因这一趟会以 `no_progress_limit` 收工："
            "在收工之前把拒信点名的那件事真的办掉，或者换一条路。")


def _refusal_stop_line(*, streak: int, limit: int, key: str, what: str) -> str:
    """同一拒因到上限时那一句收工语（进 `run.final`）。

    为什么不新造一档 `stop_reason`：停止理由是同一张表上的三件事（退出码 / 界面徽标 /
    是否进退出码表，见 `stop_reasons.STOP_REASONS`），新造一档要同时动那张表与它的两个
    投影；而 `no_progress_limit` 的语义（循环自己判定该收工、没有 final）本来就盖住它。
    于是拒因写在正文这一句与 `refusal_key` 读数里，`stop_reason` 沿用既有那一档。
    """
    return (f"同一个拒因连续 {streak} 次 ⇒ 收工（拒因键 {key}；上限 {limit} 次，"
            "与「原地打转」那一档同一处阈值）："
            f"{what}被同一道闸拒了 {streak} 次，每一次的处置路径都一样 —— "
            "再问一次买不到新答案。拒信点名的清单与路径就在上面几步的结果里；"
            "把它们真的办掉之后再来收工。")


def final_refusal_beats_text(first_refusal: Mapping[str, Any] | None,
                             final_gate: Mapping[str, Any] | None) -> str:
    """补救窗口用尽时那一句"它到底试没试过销号"（进 `run.stop_reason` 的收尾读数）。

    三档，判据是"在册节点数变了没有"这个结构读数，不去猜它调过哪件工具。

    2026-11-03（153-U-04）补第四档：先问 `checked`。改前这里直接拿 `count` 比
    `count`，而 `checked=False` 的那几档 `count` 恒 0 ⇒ 比出来是"从 0 减到 0"，
    落到第三档那句"在册节点已清空，卡在已销号节点名下的未消项" —— 假原因
    （台账根本没读成，谈不上清空）。所以 `checked` 不是真值时先说"没查成"。
    """
    first = dict(first_refusal or {})
    last = dict(final_gate or {})
    if not last.get("checked"):
        return ("这一格始终没查成（"
                f"{str(last.get('reason') or first.get('reason') or '没给原因')}）"
                "⇒ 在册数读不出来：既不能说清空了，也不能说它没试过销号")
    if last.get("count") is None:
        # 2026-12-13（D2 同批）：`machine.refuse` 那一支在 `retire_integrity` 之前
        # 就 return，`count` 是 None（不是 0）。改前 0 被读成"在册 0 个" ⇒ 收尾语
        # 断言"在册节点已清空"；真机 07:32 的读数是 57 个在册、t-000230 从未销号。
        return ("最后一次拒信来自收工门的 machine 那一支（名册那一格还没跑）"
                "⇒ 在册数没读到（count=None）：既不能说清空了，"
                "也不能说它没试过销号；按 machine 的拒因逐格处置")
    if first.get("count") is None:
        return (f"第一次拒信时名册那一格没读到（count=None），最后一次在册 "
                f"{int(last.get('count') or 0)} 个 ⇒ 不能判它动没动过销号；"
                "按最后一次的拒信处置")
    was = int(first.get("count") or 0)
    now = int(last.get("count") or 0)
    if now < was:
        return f"在册从 {was} 个减到 {now} 个：它动过销号工具，只是没销干净"
    if now > 0:
        return f"在册仍是 {now} 个，一个都没少：它一次都没试过销号"
    return "在册节点已清空，卡在已销号节点名下的未消项（见上面那句 why）"


def _step_line(step: int, payload: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    """一个有效步的简报行：模型说了什么 + 框架执行结果（键序见 `_canonical`）。"""
    return _spoken_half(step, payload) + _result_half(result)


def _spoken_half(step: int, payload: Mapping[str, Any]) -> str:
    """一步的"你说了"那半（S-C 改成消息序列之后，它进 assistant 那条消息）。"""
    return (f"\n\n[第 {step + 1} 步] 你说了：{_clip(_canonical(payload), ECHO_CHARS)}")


def _result_half(result: Mapping[str, Any]) -> str:
    """一步的"框架执行结果"那半（S-C 之后它进 tool 那条消息）。"""
    return f"\n框架执行结果：{_observe(_canonical(result))}"


# ---------------------------------------------------------------- 消息序列（S-C，裁定 5甲）
#
# 搬的是 DSH 的 messages：assistant 带 `tool_calls`、tool 带 `tool_call_id`。
# 我们的形态有一处必须说清的差异：协议是 JSON 形状的（每一步都是一句话，
# 不是原生函数调用），所以"一次工具调用"对我们等于"一步"—— 每一个非 final 的步
# 都落成 `assistant(tool_calls=[{id, name=形状, arguments=载荷}])` + `tool(结果)` 两条。
# `id` 由步号派生（不是随机数）：会话记录里只有步号，而重建序列要与当时那一份逐条相等。

#: 序列里允许的角色（与 DSH 的三种同名）。
MESSAGE_ROLES: tuple[str, ...] = ("user", "assistant", "tool")


def call_id_of(step: int) -> str:
    """第 `step` 步那次调用的 id —— 由步号派生，所以从会话记录里重建得回来。"""
    return f"call-{int(step) + 1}"


def user_message(content: str) -> dict[str, Any]:
    """一条 user 消息（开场简报那一整段、以及插话那一段，都是"别人对我说的"）。"""
    return {"role": "user", "content": str(content)}


def assistant_message(step: int, payload: Mapping[str, Any], *,
                      content: str = "", name: str = "",
                      reasoning: str = "") -> dict[str, Any]:
    """一条 assistant 消息：它在这一步要求了哪一件事（`tool_calls` 那半）。

    `content` 放"你说了"那半（渲染回文本时与改前逐字相同）；`tool_calls` 是结构化的
    那一份（这才是序列化的收益：谁调的、参数是什么，不必再从一行散文里解析）。

    `reasoning`（12-A=乙，业主裁定"原样带回去"）：那一趟"我先想……"的原文，
    占 `reasoning_content` 那一格（DSH 的同名格）。只有非空才写那一格 ——
    写一个空串会让"它没想"与"它想了但原文丢了"在盘上长得一样。
    """
    shape = str(name or payload.get("tool") or payload.get("shape") or "step")
    out: dict[str, Any] = {"role": "assistant", "content": str(content),
                           "tool_calls": [{"id": call_id_of(step), "type": "function",
                                           "function": {"name": shape,
                                                        "arguments": _clip(_canonical(payload),
                                                                           ECHO_CHARS)}}]}
    if reasoning:
        out["reasoning_content"] = str(reasoning)
    return out


def tool_message(step: int, content: str, *, name: str = "") -> dict[str, Any]:
    """一条 tool 消息：框架对第 `step` 步那个调用的回答（`tool_call_id` 必须配对）。"""
    out: dict[str, Any] = {"role": "tool", "tool_call_id": call_id_of(step),
                           "content": str(content)}
    if name:
        out["name"] = str(name)
    return out


def _invalid_correction(step: int, problem: str, detail: str) -> str:
    """一个 invalid 步的纠正话术（按 `problem` 分档）—— 与 `resume_messages` 的取法同一份。

    为什么要一个名字：拆分口径里每条装不出来的调用也要落一对 assistant/tool 消息
    （续跑重建是按 `agent_step` 事件逐条重放的，只落事件不落消息会让重建出来的那一段
    比当时多两步）。那对消息的纠正话术必须与重建侧逐字相同，所以选档这件事只写一处。
    """
    if problem == "judge_bad_args":
        return _bad_args_line(step, detail)
    if problem == "judge_bad_json":
        return _bad_json_line(step, problem, detail)
    if _is_no_reply(problem):
        return _no_reply_line(step, problem, detail)
    return _invalid_line(step, problem)


def render_messages(messages: Sequence[Mapping[str, Any]]) -> str:
    """把序列渲染成那份 prompt 文本（S-C：`transcript` 从载体降成渲染）。

    逐字不变这件事是刻意的：`run.transcript` 的所有读者（Web UI 的事件回放、续跑、
    `--resume`）拿到的是同一份文本 —— 换的是"谁是载体"，不是"念出来是什么"。

    一处例外（12-A=乙，业主裁定"原样带回去"）：assistant 那条若带 `reasoning_content`，
    它会原样出现在那一句之前，前缀只有"我先想："那几个字（文本传输面唯一需要的结构标记
    —— DSH 靠消息字段把思维链带回去，我们的传输面是一段文本 ⇒ 它必须念出来）。
    代价是提示词变长（裁定里写明的），收益是"它记得自己想过什么"。
    """
    parts: list[str] = []
    for m in messages:
        thought = str(m.get("reasoning_content") or "")
        if thought:
            parts.append(f"\n\n[第 {_step_of_call_id(m)} 步] 我先想：{thought}")
        parts.append(str(m.get("content") or ""))
    return "".join(parts)


def _step_of_call_id(message: Mapping[str, Any]) -> int:
    """从 `tool_calls[0].id`（`call-<n>`）读回步号 —— 渲染"我先想"那一行要用它。"""
    for c in (message.get("tool_calls") or []):
        if isinstance(c, Mapping):
            cid = str(c.get("id") or "")
            if cid.startswith("call-") and cid[5:].isdigit():
                return int(cid[5:])
    return 0


def _recorded_reasoning(text: str) -> str:
    """思维链落档/进消息用的是同一份文本（12-A=乙 的 item-相等前提）。

    为什么要过 `_for_record` 这一道：一段上千字的思维链会随每一步进会话记录，
    而"落档截断"的口径在本仓只有一处（`RECORD_CHARS`）。让消息与事件共用那一份，
    两件事同时成立：① 重建序列与当时那份逐条相等；② 截断标记就在那条消息的文本里
    （"截断这件事要写进那条消息本身"，施工单 §3 第 4 条）。
    """
    raw = str(text or "")
    if not raw:
        return ""
    return str(_for_record({"reasoning": raw})["reasoning"])


class _CompactionRefused(Exception):
    """摘要这一次没拿到（没接线 / 调不通 / 空回复）⇒ 不压，如实落读数。

    与 `ValueError`（接线错误：注入的 summarize 违约）刻意分开：前者是一次失败
    （warn-and-continue，照 DSH 自动路径），后者是本仓自己的接线 bug，该炸就炸。
    """


#: 摘要那一次调用的指令（S-B / 裁定 8乙）。措辞是我们的，不是 DSH 那段逐字：
#: DSH 的 8 个固定小节是给英文会话写的，而我们的历史是中文 + 台账编号 +
#: "三态纪律"那一套本仓特有的口径 —— 逐字搬会让摘要漏掉这几样。
#: 结构照它（固定小节 + 规则），内容按我们的形态写。
COMPACTION_INSTRUCTION = """\
把下面这一段历史改写成一份**可继续工作的检查点摘要**。按这五个小节写，缺的写"无"：

1. 任务与目标：这一趟要做什么（原文里的那句话里的目标，别改写成别的）。
2. 已确认的事实与决定：已经查证过什么、定下过什么口径（带上来源/编号）。
3. 读过与引用过的编号：台账 id（`lit:` / `stmt:` / `exp:` / `rel:` / 手稿号）逐条列出。
4. 未完成与卡点：还没做什么、卡在哪（不知道的写"未知"，不要猜）。
5. 下一步：接着做时第一件该干的事。

规则：只复述上面给的历史里出现过的东西；不许下新结论、不许补充新事实、
不许写"我将要"这类计划外的承诺。摘要要比原文短得多 —— 它是检查点，不是第二份报告。"""


def step_node_tokens(step: int, payload: Mapping[str, Any],
                     result: Mapping[str, Any]) -> int:
    """这一步作为"节点"的估价（S-B：节点计价，给压力门当输入）。

    按未截断的那一份算（施工单 §2 逐字：不要用 `_for_record` 的截断副本 ——
    那会系统性偏小，于是压力门永远晚一步才响）。这里收到的 `result` 是循环手里
    那一份（`_for_record` 之前），所以那一句成立；`_result_half` 内部那次观测层的
    截断仍按它自己的口径剪一次，那是模型实际看到的那一份 —— 计价要按
    "它会占多少上下文"算，所以用被观测层剪过的那一份是对的。
    """
    from . import tokenestimate as TE

    msgs = [assistant_message(step, payload, name="step", content=_spoken_half(step, payload)),
            tool_message(step, _result_half(result), name="step")]
    return TE.estimate_messages(msgs).tokens


def message_sequence_problem(messages: Sequence[Mapping[str, Any]]) -> str:
    """序列的配对判据（S-C 的负控）：每一条 `tool` 必须挂在上一条 assistant 给的 id 上。

    DSH 的 tool 消息靠 `tool_call_id` 与 assistant 的 `tool_calls[].id` 配对 ——
    挂错 id 的后果是模型看到"一个它没要求过的结果"（它会把那条结果当成别人的，
    或者干脆当成协议漂移）。这个函数是那条判据的唯一实现，判据文件直接拿它做负控。
    返回空串 = 配对都对；非空 = 那句话就是问题本身。
    """
    last_ids: set[str] = set()
    for i, m in enumerate(messages or []):
        role = str(m.get("role") or "")
        if role not in MESSAGE_ROLES:
            return f"第 {i} 条的角色是 {role!r}，不在 {MESSAGE_ROLES} 里"
        if role == "assistant":
            ids = {str(c.get("id") or "") for c in (m.get("tool_calls") or [])
                   if isinstance(c, Mapping)}
            if not ids or "" in ids:
                return f"第 {i} 条 assistant 没有可配对的 tool_calls"
            last_ids = ids
        elif role == "tool":
            cid = str(m.get("tool_call_id") or "")
            if not cid:
                return f"第 {i} 条 tool 没有 tool_call_id"
            if cid not in last_ids:
                return (f"第 {i} 条 tool 挂在 {cid!r} 上，而上一条 assistant 给的 id 是 "
                        f"{sorted(last_ids) or '（没有）'} —— 挂错 id 等于把结果交给"
                        "一个没要求过它的调用")
            last_ids = set()
        else:
            last_ids = set()
    return ""


def _invalid_line(step: int, problem: str) -> str:
    """一个形状不合法（`_shape_of` 判不出来）的步：请它按协议重说一次。"""
    return f"\n\n[第 {step + 1} 步] 框架：{problem}。请按循环协议重说一次。"


def _payload_line(step: int, shape: str, problem: str) -> str:
    """形状说对了、某个值写错了的那一步（`draft/37` §140）：只改那个值，别换形状。

    为什么与 `_invalid_line` 分开：这两类的处置方向相反 ——
    "认不出形状"要请它回到协议（骨架就在提示词里），
    "值写错了"要请它别动形状、只改那一个字段（换形状会把好不容易走对的一步弄丢）。
    """
    return (f"\n\n[第 {step + 1} 步] 框架：形状我认出来了（`{shape}`），坏的是那个值："
            f"{problem}。请**只改那个字段**再发一次同样形状的一步 —— 不要换形状、"
            f"也不要写解释。")


def _bad_args_line(step: int, detail: str) -> str:
    """工具参数不是合法 JSON 的那一步（`draft/37` §65：交回工具层让它改参数）。"""
    return (f"\n\n[第 {step + 1} 步] 框架：{detail}。"
            "工具名我收到了，坏的是那个参数 —— 把参数写成一个合法"
            " JSON 对象再调用一次（别改调别的工具，也别写解释）。")


#: 「JSON 里有一段字符串没写好」的解析报错特征（`json.JSONDecodeError.msg` 的原文）。
#:
#: 真机读数（2026-10-05 T2，`projects/p6h-research-from-zero`，sid `t2h`）：M 在
#: `summon_many` 的 params 里内联一整段构造脚本/命题文本，回复只有 400–500 token
#: （远没到 8192 的输出上限），却在同一类位置连着三次 `Expecting ',' delimiter`
#: ⇒ `bad_json_limit`，49 步 / $0.62 全废。那不是"没按协议说"，而是"长字符串里有
#: 没转义的引号/换行"——两种处置完全不同（前者重述协议，后者要它把长文本落盘再引用）。
_BROKEN_STRING_MARKERS: tuple[str, ...] = (
    "Expecting ',' delimiter", "Unterminated string", "Invalid control character",
    "Expecting ':' delimiter", "Invalid \\escape", "Expecting property name enclosed",
)


def _bad_json_line(step: int, problem: str, detail: str) -> str:
    """整条回复不是可解析 JSON 的那一步（重述输出契约，含骨架）。

    两种坏法分开说（`draft/39` §6.24 的 D32）：
    - 字符串坏（`_BROKEN_STRING_MARKERS` 命中）：这一步的 JSON 形状其实是对的，
      只是某段长文本里有一个没转义的引号/换行 —— 处置是"别内联长文本，先落盘再用
      路径引用"，不是"再念一遍协议"；
    - 其它（多半真是形状漂移）：重述协议 + 骨架。
    为什么必须分开：真机里 M 连着三次撞的是前一种，而它每次收到的都是后一种那句话
    （"只回一行 JSON"）—— 它照做了，然后照样坏在同一处。不可行动的纠正等于没纠正。
    """
    head = (f"\n\n[第 {step + 1} 步] 框架：你上一条回复不是可解析的 JSON 对象"
            f"（{problem}；{_clip(detail, 240)}）。")
    if any(marker in detail for marker in _BROKEN_STRING_MARKERS):
        return (head + "**这一次不是形状漂移，是某段字符串里的引号或换行没转义**"
                "（长文本内联进 JSON 时最常见）。处置：别把长源码/长文本内联进这一步 —— "
                "先 `fs.write` 把它落盘（一次一小段就够），召唤时用 `script_path` / `path` "
                "引用它；确实要内联就把双引号写成反斜杠加双引号、把换行写成反斜杠加 n。"
                "**还有一个更省事的办法：把这一步拆小** —— 一次只派一个 target、"
                "参数里的长文本压到一两句（≤200 字），细的写进文件。"
                "然后只回一行 JSON（不要写分析、不要写 Markdown）。骨架：\n" + JSON_TAIL)
    return (head + "**不要写分析、不要写方案、不要写 Markdown**："
            "只回一行 JSON。骨架：\n" + JSON_TAIL)


def _unknown_tool_line(step: int, detail: str) -> str:
    """点了一个没广告过的函数名：纠正的是名字，不是协议（2026-12-08 真机）。"""
    return (f"\n\n[第 {step + 1} 步] 框架：{detail}。"
            "这不是 JSON 坏了，也不是形状漂移：这一趟的工具面上没有这个函数名。"
            "处置：从工具说明里挑一个真名重试（上面那句列了广告过的前几个），"
            "参数按它的 schema 写；不要把名字换成泛称（例如只写 `tool`）。"
            "然后照旧只回一行 JSON。骨架：\n" + JSON_TAIL)


#: 「没拿到可用的回复」的那一档（`LoopRun.no_reply`）里有名字的两个成员：
#: 超时、以及"输出预算被思考吃光"。第三族 `judge_no_reply:<error_kind>` 带后缀，
#: 不能写成元组里的一个字面量 —— 成员判据只有 `judge.is_no_reply` 一处，
#: 本常量留在这里是给读的人看这一档有哪几张脸（不再参与判定）。
_NO_REPLY_NAMED: tuple[str, ...] = ("judge_timeout", "judge_output_limit")


def _sec_text(value: Any) -> str:
    """把秒数写成一句人话（最多三位小数，末尾的零不写）。

    为什么不用固定的 `:.1f`：等待闸在判据里会被注入很小的步长（0.0075 秒），
    一位小数会把"等过 0.0225 秒"写成"等过 0.0 秒" —— 那个 0 会被读成"根本没等"，
    而这一格存在的意义正是把"等过了"与"根本没等"分开。
    """
    text = f"{float(value):.3f}".rstrip("0").rstrip(".")
    return text or "0"


def _is_no_reply(problem: str) -> bool:
    """这一档的成员判据 —— 转发 `judge.is_no_reply`（`judge_no_reply:<kind>` 那一族带后缀）。

    为什么不在这里就地判（2026-10-15 T5 第 8 趟 `t5h` 的真机读数）：本函数此前不存在，
    这里拿的是上面那张两元组，而网关把 DNS 失效折成 `error_kind="network"`
    ⇒ 落成 `judge_no_reply:network` ⇒ 不在元组里 ⇒ 被算进坏 JSON，
    三次连击把 run 判成 `bad_json_limit`、收场那句话还说"模型没给出可解析的 JSON"。
    成员表在 `judge`（失败码的唯一定义处），这里只许转发。
    """
    from . import judge as J   # 惰性：`agent_loop` 的 import 面已经很宽，不在这里加一条

    return J.is_no_reply(problem)


def _no_reply_line(step: int, problem: str, detail: str) -> str:
    """这一次没拿到可用的回复（`judge_timeout` / `judge_output_limit` / `judge_no_reply:*`）
    要回给它的那一句。

    为什么不复用"坏 JSON"那一行（2026-10-12 T2 真机读数）：那一行纠正的是"它说错了"，而这里它什么都没说；可
    行动的那句话是"把这一步拆小"—— 上限固定时，唯一由它控制的就是这一步要产出多少（单次请求的耗时与这一步要
    产出的长度成正比）。

    第三档（2026-10-15 T5 第 8 趟）：`judge_no_reply:<kind>` 是"我们根本没连上"（那一趟是 DNS），这一档里它
    没有任何可改的地方 ⇒ 那一行不许写"把这一步拆小"，只如实说明并把同样的请求再发一次。
    """
    why = f"：{_clip(detail, 200)}" if detail else ""
    if problem == "judge_output_limit":
        head = (f"\n\n[第 {step + 1} 步] 框架：上一条回复把**输出预算全花在思考上**了"
                f"（{why}）—— 正文一个字都没留下。处置：**下一步只回一行 JSON**，"
                "把想法压到十句以内（推理与正文共用同一份输出预算）；"
                "这一步要做的事如果本来就大，就把它拆小。")
    elif problem.startswith("judge_no_reply:"):
        head = (f"\n\n[第 {step + 1} 步] 框架：上一条请求**没送到 / 没回来**（{why}）—— "
                "这一次不是你回了坏东西，也不是这一步太大，是这台机器到模型的那条路"
                "这一会儿不通（网关已经按重试次数试过）。**你什么都不用改**："
                "把同样这一步再做一遍即可；如果连着几次都不通，这一趟会停下来并把原因写清。")
    else:
        head = (f"\n\n[第 {step + 1} 步] 框架：上一条请求**没等到返回**（超时{why}）—— "
                "不是你回了坏东西，是这一条回复在规定时间内没有回来。处置：**把这一步拆小**"
                "（一次只做一件事、只派一个 target，长产物先落盘再用路径引用），"
                "单次回复短了才来得及返回。")
    return head + "然后照旧只回一行 JSON。骨架：\n" + JSON_TAIL


def _dump_invalid_reply(root: str, sid: str | None, step: int, text: str,
                        role: str = "") -> str:
    """把解析不出来的整条回复原样落盘，返回工作区相对路径。

    为什么必须落盘（`draft/39` §6.28 的 D40）：`raw_reply` 被 `_clip(..., 600)` 剪过，
    而"坏在第 1608 个字符"恰好落在剪掉的那一段里 —— T2 第 6/8/10 三趟死在同一类失败上，
    每一次都只能靠猜（报错给了列号，证据却被剪掉了）。三态纪律在这一层的落点：
    "没解析出来"要留下可复核的原文，而不是一条摘要。

    文件名必须带角色（2026-10-28）：同一段会话里所有角色共用一个 sid，而步号是
    各角色自己的计数 ⇒ 两个角色在第 7 步都坏掉时，后写的会把前一份覆盖掉。真机
    `projects/paper-rewrite-78c` 一次就有 14 个坏步落在 13 个文件名上（`B` 与 `V`
    都在第 7 步坏过、`D` 与 `B` 都在第 9 步坏过）—— 事后要归因只能靠事件的 `raw_reply`
    里的前 200 字猜，而这正是"证据被剪掉"的那个形态。

    没有工作区时不退回进程 cwd（OUTPROBE，2026-11-22）：`Path(root or ".")` 会把
    证据写进"跑这一趟的那个目录"，而跑测试时那个目录是仓库根 `agentflow/` ⇒ 每跑一次
    `pytest`，`agentflow/out/invalid/*.txt` 就多几份（删了又出现）。三态纪律的落点：
    "没解析出来"这条证据不能丢（这是本函数存在的理由），但它不属于工作区时就落到系统
    临时目录下的固定位置，并把绝对路径回给事件 —— 读者一眼看出它不在工作区里。
    """
    safe_sid = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(sid or "run")) or "run"
    safe_role = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(role or "")) or "run"
    rel = f"out/invalid/{safe_sid}-{safe_role}-step{step}.txt"
    base = str(root or "").strip()
    if base:
        path = Path(base) / rel
        reported = rel
    else:
        path = Path(tempfile.gettempdir()) / "agentflow-invalid" / Path(rel).name
        reported = str(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text or "", encoding="utf-8", newline="\n")
    except OSError:
        return ""
    return reported


#: 开场那条 user 消息要念的事实（`_opening_transcript` 的入参键）——一处列名。
#:
#: 它与 `promptstability.STEP_VOLATILE_FACTS` 里"跨 run 会变"的那几格同源：
#: 那些格从 system 挪出来之后，真值就住在这条消息里（判据
#: `tests/test_cross_run_prefix_is_reused.py` 逐个名字对账两处，少了谁就红）。
#:
#: 2026-10-21 第二批（`availability` / `parent_limits`）：这两格不是"这一趟活的事实"，
#: 而是"这一次 run 的配置"—— 前者随伙伴配置变（谁配了 provider / key），后者随
#: `Policy` 变（`cli.py` 每趟用 `wall_clock_sec` / `usd_budget` 现造）。放进 system 会让
#: 换一次配置就断开前缀缓存；落点与那十格同一个：开场这一条消息（消息不是前缀）。
OPENING_FACT_KEYS: tuple[str, ...] = (
    "task", "inbox", "board", "children", "user_replies",
    "summoned_by", "task_id", "depth", "parent_task_id", "workspace_root",
    "availability", "parent_limits",
    # 我名下被 V 判「有毛病」的证明明细。它与上面十二格同一个落点（开场那条 user
    # 消息），因为它是"这一趟要补哪几条"的活账 —— 换一趟活/V 多签一签，它就不同；
    # 放进 system 会让前缀在每一签之后作废。
    "v_rejections",
    # 2026-12-13（启动自愈清扫）：这一趟起跑前清了哪些存量病态。它按"这一趟启动"
    # 变（同一工作区第二趟起跑通常一条都不清），所以与上面那些格同一个落点：
    # 只念在开场那条 user 消息里。
    "selfheal",
)


def opening_facts(facts: Mapping[str, Any]) -> dict[str, Any]:
    """开场那条消息里真的念出来的那十四格（缺省句已代入）—— 落事件用这一份。

    为什么要代入缺省（而不是落原始值）：`agent_run_start.opening_facts` 的读者是
    "这一趟的模型到底读到了什么"。原始值里的空串在消息里会被 `prompt_facts` 换成
    一句人话（"（此刻名下没有子代理）"），落原始值就答不出那个问题 ——
    而"读到了什么"正是判据要断言的那件事（`tests/test_cross_run_prefix_is_reused.py`：
    逐格断言"在 user 消息里、不在 system 里"）。

    代入是幂等的：把这些值再喂回 `_opening_transcript`（续跑重建走那条路）
    得到同一句话，所以"重建 == 当时那一份"不受这一层影响。

    `selfheal` 这一格对缺格宽容（缺省当"没有需要清扫的"）：它是 2026-12-13 才加的，
    老夹具 / 老调用方还没有这一格；其余格仍然严格点名（缺一格就是循环忘了算）。
    """
    defaulted = AP.prompt_facts(
        **{k: facts[k] for k in OPENING_FACT_KEYS if k != "selfheal"},
        selfheal=str(facts.get("selfheal") or ""))
    return {k: defaulted[k] for k in OPENING_FACT_KEYS}


def _opening_transcript(task: str, *, inbox: str, summoned_by: str, task_id: str,
                        depth: int, parent_task_id: str = "", children: str = "",
                        board: str = "", user_replies: str = "",
                        workspace_root: str = "", availability: str = "",
                        parent_limits: str = "", v_rejections: str = "",
                        selfheal: str = "") -> str:
    """一趟循环开头的简报（任务 / 父与子 / 用户回答 / 处境 / 派活上限）。

    ## 为什么这里没有「收件箱」与「板」两格

    开场这一条消息是快照：谁派的、深度、台账号、名册、工作区 —— 一趟定一次，
    续跑要能逐字重建它（`tests/test_user_channel_stop_and_resume.py` 的
    `rebuilt == run.messages` 就是这条判据）。

    而留言与板项是流水：跑到一半子代理交差、父代理回复、V 的判决、计时器到点，
    每一步都可能新增。把流水塞进快照，就再也送不到收件人手里 —— 开卷之后唯一还会
    送东西的是"一步执行完之后听一次"那条耳朵（`AgentLoop._hear`），而它对
    `invalid` / 没拿到回复 / 正在阻塞等子 / 收工那几步都不发生；"送过没有"在盘上
    也可以一条记录都没有。缺的不是"再调一次渲染"，是"把流水的投递口从'上一步的耳朵'
    改成'每一次 ask_step 之前的一次读数'"。

    所以两格搬去了 :func:`mailbox_digest` / `AgentLoop._deliver_mailbox`：每一次
    `ask_step` 之前现算一次"发给我、还没读过的"那批，作为一条独立的增量消息投进去
    （不是重渲染开卷：重渲染会同时破坏续跑可重建性与去重）。三个后果都是刻意的：

    1. 快照里不再有流水 ⇒ 开场那一段与"之后到了什么"不再互相覆盖；
    2. `inbox` / `board` 两个形参仍然留着（它们仍在 `OPENING_FACT_KEYS` 与
       `agent_run_start.opening_facts` 里，是这一趟开头的读数），但一个字都不再渲染
       —— 判据 `tests/test_mailbox_delivers_mid_run_and_wakes_the_parent.py` 的第 3 条
       钉着"开卷那段不再包含 board/inbox 两格"；
    3. 流水只有一条通道、一个状态机（板项 `queued → seen`，留言 `agent_inbox` 投递登记），
       "投过没有"因此可复算（append-only 的 `agent_mailbox` 事件）。

    其余各格（`task` / `task_id` / `depth` / `children` / `parent_task_id` / `summoned_by`
    / `user_replies` / `workspace_root` / `availability` / `parent_limits`）都是"这一趟的
    事实"或"这一次 run 的配置"：放进 system 会让前缀在换一趟活 / 换一次配置时作废，
    所以只在这条消息里念一遍（缺省句唯一来源仍是 `agent_prompts.prompt_facts`），
    system（前缀）逐字节不变。
    """
    defaulted = AP.prompt_facts(task=task, summoned_by=summoned_by, task_id=task_id,
                               depth=depth, parent_task_id=parent_task_id,
                               children=children, board=board, inbox=inbox,
                               user_replies=user_replies, workspace_root=workspace_root,
                               availability=availability, parent_limits=parent_limits,
                               v_rejections=v_rejections, selfheal=selfheal)
    # `inbox` / `board` 仍然过一遍 `prompt_facts`（缺省句的代入口只有那一处），
    # 但这里刻意不把 `defaulted['inbox']` / `defaulted['board']` 念出来：它们是流水，
    # 归属 `_deliver_mailbox`（见 docstring 的第一节）。
    return (f"你的任务：{defaulted['task']}\n\n"
            # 启动自愈清扫的读数：这一趟起跑前清了什么、什么判不了。
            f"本次启动自愈清扫（清了什么）：{defaulted['selfheal']}\n\n"
            # V 的判决必须递到 F（让 F 去修）：这一栏是
            # "V 已经判过、判的是有毛病"的逐条读数（数据源只有 V 的台账）。
            f"我名下被 V 判「有毛病」的证明（逐条读 V 的台账）："
            f"{defaulted['v_rejections']}\n\n"
            f"你名下的子代理（名册摘要：名字 · 一句简介 · 状态；"
            f"这是这一趟开始那一刻的快照）：{defaulted['children']}\n\n"
            f"用户回答过的问题（含迟到送达的回答）：{defaulted['user_replies']}\n\n"
            f"现在的接线态（谁当前真的能被唤起；没接线的派了也会被拒）：\n"
            f"{defaulted['availability']}\n\n"
            f"你的派活上限（四类数字现算）：\n{defaulted['parent_limits']}\n\n"
            f"你的处境：由 {defaulted['summoned_by']} 发起，"
            f"召唤链深度 {defaulted['depth']}，台账号 {defaulted['task_id']}；"
            f"父代理台账号：{defaulted['parent_task_id']}；"
            f"工作区根目录：{defaulted['workspace_root']}。")


def _is_role_name(value: str) -> bool:
    """`value` 是不是一个真角色名（`schema.ROLES` 或主控）。

    为什么需要它：`tasks.called_by` 这一格对顶趟写的是 `"user"`
    （`Conductor.open_top_level_run(by="user")`），而 `"user"` 不是角色
    —— 把它当收件人角色传给 `open_item` 会被 `Task.validate` 拒掉
    （实测：`role 必须是 (…) 之一，收到 'user'`，于是终态通报一条都落不成）。
    角色名单的唯一来源是 `schema`（`ROLES` + `CONDUCTOR_ROLE`），这里照读、不抄。
    """
    return value in (*S.ROLES, S.CONDUCTOR_ROLE)


def _message_landed(result: Mapping[str, Any]) -> bool:
    """这一步的留言真的落成了没有（`LoopRun.messages_sent` / `messages_refused` 的唯一判据）。

    为什么不能只看 `shape == "message"`：受控拒绝
    （`not_in_roster` / `not_an_edge` / `member_retired` / `public_is_not_a_conversation`
    / `no_task_id`）同样产出一行 `shape == "message"` 的步，而它
    一条都没落盘。按形状数就会把受控拒绝读成"发成了"，回执凭空说收件人收到了一条
    根本不在它收件箱里的信（`tests/test_a_message_receipt_never_lies.py` 守这一条）。

    判据两条，缺一不可：
    1. 没有受控拒绝理由码（`refused` 为空）：被拒的那一步没有落点；
    2. 有落点，且回执态说得过去：`message_sent`（会话里那条 `agent_message` 的编号）
       或 `item_id`（收件人名下的板项编号）任一非空 —— 这两个编号是"真的落成了"唯一
       能事后核的东西；同时回执态要么是 `ok` 真，要么是 `receipt="no_reader"`
       （"落盘了，但此刻没有任何进程会读它"）。

    为什么第 2 条不写成"`ok` 为真"：`ok` 在角色通道与公共频道上量的是"收件人有没有
    读者"（见 `_message_by_channel` 的 `receipt` 三态），`ok=False` + `receipt="no_reader"`
    的那一步留言确实落盘了、收件人的收件箱或板上读得到，只是没有进程会主动去读它 ——
    那是"没人读"，不是"没发出"。把这一档折成"没发出"，`messages_sent` 就会反过来少报
    （三条已登记的判据量的正是"落盘了"：`test_agent_loop.py::
    test_messages_are_durable_and_reach_only_the_recipient` /
    `test_a_role_can_send_a_private_message_to_the_conductor` 与
    `test_shape_vs_value_errors.py::test_to_all_is_the_public_channel`；
    `test_inbox_delivery.py` 另有一条把 `ok is False` 钉在 `no_reader` 这一档上）。
    """
    if not isinstance(result, Mapping):
        return False
    if str(result.get("refused") or ""):
        return False
    landed = str(result.get("message_sent") or "") or str(result.get("item_id") or "")
    if not landed:
        return False
    return result.get("ok") is True or str(result.get("receipt") or "") == "no_reader"


#: 这一步的结局里"没有派出去"的那几档（`_summon_landed` 判据 1 的取值表）。
#:
#: `refused`：策略/闸门说的"不"。2026-12-10 起闸拒不建台账行、`task_id` 为 `None`
#: （业主：「闸拒就应该不会出实例，不会出实例就不会进台账」）；但历史工作区里仍有
#: 带号的 refused 行，而且"派出去之后被角色拒"（`not_wired` / 业务拒绝）也带号 ——
#: 所以"光看编号会把被拒读成派出去了"这条理由仍然成立，判据不能只看 `task_id`。
#: `cancelled`：取消之后不产生新任务；`wash_proposed`：两段式的第一段，结果自己写着
#: "这一趟没有派活"。
SUMMON_NOT_DISPATCHED: tuple[str, ...] = ("refused", "cancelled", "wash_proposed")


def _summon_landed(result: Mapping[str, Any]) -> bool:
    """这一步的召唤真的派出去了没有（`LoopRun.summons` / `summons_refused` 的唯一判据）。

    为什么不能只看 `shape == "summon"`：两种"形状对、
    什么也没派出去"的步同样产出一行 `shape == "summon"`：

    1. 受控拒绝（`forbidden_edge` / `depth_exceeded` / `invalid_params` / `no_owner` …）
       —— 闸拒（2026-12-10 起）没有号、没有行；但"派出去之后被角色拒"
       （`not_wired` / 业务拒绝）仍有号，历史工作区里的 refused 行也带号 ⇒
       只看 `task_id` 仍会把被拒读成"有落点"。第 1 条因此必须先判 `refused`；
    2. 两段式洗格式请示（`outcome="wash_proposed"`、`executed=False`）—— 结果自己
       写着"这一趟没有派活"。

    判据三条，缺一不可：

    1. 没有受控拒绝：`refused` 与 `refusal_reason` 都空，且 `outcome` 不在
       :data:`SUMMON_NOT_DISPATCHED` 里、`status` 不是 `cancelled`；
    2. 不是"请示/没执行"：`executed` 不许是 `False`（两段式第一段显式写这一格）；
    3. 有落点，且那一步说得出"派出去了"：`task_id` 非空 —— 被拒的那一行也有编号，
       所以第 1 条必须先判；派出去之后失败的（`status="failed"`）算派出去了
       （子代理真的跑过，只是跑坏了），回执不许把"派了没成"折成"没派"。

    为什么第 3 条不写成"`ok` 为真"：`SummonResult.ok` 的判据是
    `status == "done" and outcome == "ok"`，于是 `no_result` / `not_applicable`
    这些"跑完了、只是没东西"的召唤会被读成"没派出去"—— 那是反过来少报，与这边要治的
    缺陷同形（同一个取舍见 :func:`_message_landed` 的 docstring）。
    """
    if not isinstance(result, Mapping):
        return False
    if result.get("executed") is False:
        return False
    if str(result.get("refused") or "") or str(result.get("refusal_reason") or ""):
        return False
    if str(result.get("outcome") or "") in SUMMON_NOT_DISPATCHED:
        return False
    if str(result.get("status") or "") == "cancelled":
        return False
    return bool(str(result.get("task_id") or ""))


@dataclass(frozen=True)
class LoopStep:
    """循环里的一步：模型说了什么、框架做了什么、结果是什么。"""

    index: int
    shape: str
    payload: Mapping[str, Any]
    result: Mapping[str, Any]
    problem: str = ""
    #: 这一步那次模型调用的缓存读数（`promptstability.prompt_cache_record`）。
    #:
    #: 为什么它必须挂在 `step` 上（2026-10-19）：上游的
    #: `usage.prompt_cache_hit_tokens` / `prompt_cache_miss_tokens` 从 2026-10-14 起
    #: 就已经被读进来了（`llmseam` 的 `SeamCall.cache_hit_tokens` 两格，计价也按两档算了），
    #: 但它们从没进过任何 run 记录 —— 于是"这一趟到底命中没命中"在事后
    #: 一条都答不出来，而它正是"提示词前缀稳不稳定"这件事唯一的端到端读数。
    #: 空 dict = 这一步没有模型调用（不是"零命中"——那是 `hit=0`）。
    cache: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """落会话记录用的扁平结构（模型说了什么、框架做了什么、结果是什么）。"""
        return {"index": self.index, "shape": self.shape, "payload": dict(self.payload),
                "result": dict(self.result), "problem": self.problem,
                # 三态：`prompt_cache` 这个键在、内容是 unknown（上游没给读数），
                # 与"这个键根本没有"（写入被删掉）必须分得开。
                "prompt_cache": dict(self.cache)}


@dataclass


class LoopRun:
    """一次角色运行的完整记录（含每一步与提示词审计读数）。"""

    role: str
    task: str
    steps: list[LoopStep] = field(default_factory=list)
    final: str = ""
    evidence: list[str] = field(default_factory=list)
    stop_reason: str = "final"
    #: 优雅停止时框架翻成 `block` 的那批任务/委托（业主 2026-10-13：
    #: 「接收到停的时候，剩余任务委托状态自动变成block」+「最终由M整理汇报用户」）。
    #: 形状取自 `stopctl.block_remaining_tasks` 的读数：`{checked, blocked, blocked_items, why}`。
    #: 它是"停的时候手上还剩什么"的唯一读数 —— 父在子结果里读它，M 再汇总进交付说明。
    blocked_remaining: dict[str, Any] = field(default_factory=dict)
    prompt_audit: dict[str, Any] = field(default_factory=dict)
    #: 这一趟的提示词缓存汇总（`promptstability.summarize_prompt_cache`）：
    #: `{calls, hit, miss, unknown_calls, hit_rate, mismatched_calls, saved_usd,
    #:   saved_unknown_calls, why}`。
    #:
    #: 为什么它是 `LoopRun` 的一等字段而不是从 `steps` 现算：收工那一行要打印它，
    #: 而"收工那一行"的读者（人、Web UI、下一次运行）手上没有 `LoopRun` 对象；
    #: 同时它也是"前缀稳不稳"这条判据在真机上的唯一读数 —— 没有它，
    #: 提示词改动的效果就只能在离线判据里看，真机花的钱买不到任何证据。
    prompt_cache: dict[str, Any] = field(default_factory=dict)
    spend: dict[str, Any] = field(default_factory=dict)
    #: 坏 JSON 的「总数」（审计读数：这一趟一共说了几次不是 JSON 的话）。
    bad_json: int = 0
    #: 坏 JSON 的「连击数」：停不停的判据，任何一个有效步都会把它清零。
    #:
    #: 为什么要有这个数（`draft/37` §68 的第十二趟真机）：`max_bad_json` 这条闸门
    #: 一直写着"连续 N 次"，而实现数的是「总数」 —— 于是三次坏回复「散布在 14 步里」
    #: （第 7、11、13 步，中间第 8–10、12 步都成功）也照样把整趟判死，
    #: 而那一趟的模型其实在恢复（坏一次、下一次就写对）。判"它在原地打转"
    #: 需要的读数本来就是连击。措辞与实现必须说同一件事。
    bad_json_streak: int = 0
    #: 参数坏（`judge_bad_args`）的总数与连击数 —— 与 `bad_json` 「分开计」（`draft/37` §65）。
    #:
    #: 为什么分开：DSH 的 `ToolArgsError` 口径是"参数错交回工具层"，
    #: 不是"模型没给出可解析的形状"。折叠成一个计数会让两件处置方向不同的事
    #: 共用一个停止理由：形状漂移要收紧协议（改提示词/骨架构型），
    #: 参数写坏只要把错误交回去让它重说一次 —— 真机里两次 `judge_bad_args`
    #: 就把一趟运行判成 `bad_json_limit` 收场，而它离"改对参数"只差一步。
    bad_args: int = 0
    bad_args_streak: int = 0
    #: 「没拿到可用的回复」的总数与连击数 —— 与上面两档分开计。
    #:
    #: 这一档装的不是"它说错了"，而是"它没有给出可用的回复"，今天有两个成员：
    #: `judge_timeout`（我们没等到返回）与 `judge_output_limit`（输出预算被思考吃光）。
    #:
    #: 为什么必须有这一档（2026-10-12 第一次无 Lean T2 真机读数）：步 1 连着三次
    #: `detail=超过 60.0s 未返回`、步 2/18 是"思维链 109,397 / 96,969 字而正文一个字没有"，
    #: 而它们当时都落成 `judge_failed:ModelReplyNotOk` ⇒ 计数进 `bad_json_streak`、
    #: 收场措辞是"连续 3 次没有给出可解析的 JSON"。那句归因是错的：模型没有"给出"
    #: 任何东西 —— 一端是我们在等另一端（超时），另一端是它把预算全花在思考上。
    #: 归因错的后果不是难看，是修错地方：坏 JSON 的处置是收紧输出协议，
    #: 超时的处置是调大上限，输出吃光的处置是把这一步拆小、把思考压短 —— 三个方向。
    #: 于是给它自己的计数与自己的停止理由（`model_timeout` / `model_output_limit`）。
    no_reply: int = 0
    no_reply_streak: int = 0
    #: 「原地打转」的读数（`draft/37` §136）：这一趟最长的一次
    #: 「同调用 + 同读数」连击（`dead_loop_max`）与"同调用"连击（`same_call_max`）。
    #:
    #: 为什么两个都要：`dead_loop` 是"没有新事实"（判停的判据），
    #: `same_call` 是"一直在问同一件事"（读数不是判据）—— 轮询是正当的
    #: （读数每次都在变），但"同一件事问了 9 遍"这件事应该看得见。
    dead_loop_max: int = 0
    same_call_max: int = 0
    #: 「同一条路 + 同一类读数」的最长连击（D31）：参数改动了但结论类没变的最长一串。
    #: 与 `dead_loop_max` 并列报出来，因为"同一件事问了 9 遍"与"同一条路撞了 9 次
    #: 同一类墙"是两种不同的卡法，处置也不同（前者换问法，后者换做法或改小目标）。
    stalled_max: int = 0
    #: 「提醒」这一档的读数（裁定 10丙：提醒与判停必须在读数上分开报）：
    #: 提醒触发了几次、以及"因此判停了没有"。改前这两个问题共用 `dead_loop_max` 一个数
    #: （它既当"提醒过没有"又当"停没停"），而那正是"两档分开"要拆开的地方。
    dead_loop_nudges: int = 0
    stalled_nudges: int = 0
    dead_loop_stopped: bool = False
    #: ---- 同一拒因（Q17，2026-10-26）
    #:
    #: 被闸拒的步在改前进不了活性记账：收工门（`children_running`）与 D-68 那两道闸
    #: 都在"条目执行"之前 `continue`，而 `same_call` / `dead` 的更新点在执行之后。
    #: 真机形态：同一趟 215 次一模一样的收工被拒、217 次模型调用、31 秒，
    #: `dead_loop_stopped=False`，最后靠孩子后端超时收场。
    #:
    #: 四格各答一件事（与 `dead_loop_*` 分开报，谁也没冒充谁）：
    #: - `refusal_key`：拒因键。稳定：只装"谁在拒"（`_refusal_key` 的口径），不装读数；
    #: - `refusal_reading`：那一步的读数（`_call_reading` 那一份规范化 JSON）。键相同而它
    #:   变了 = 同一道闸、不同局面（子数在减、在册数在变）⇒ 那是进展，streak 从头数；
    #: - `refusal_streak`：当前连击（"连着几次"）；
    #: - `refusal_max` / `refusal_stopped`：这一趟的最长连击 / 是不是因为这一档停的。
    #:   2026-10-26（F1a 第 ② 条）：这两格刻意不进 `to_dict()` —— 它们除了测试以外
    #:   全仓 0 个读者，而"是哪一档停的"这件事由 `refusal_key` + `refusal_streak` 与
    #:   `dead_loop_max` 三格就能复算（`stop_reason` 两档同为 `no_progress_limit`）。
    #:   留着"交付面上一格没人读的数"就是把"看起来交出去了"当成"交出去了"。
    refusal_key: str = ""
    refusal_reading: str = ""
    refusal_streak: int = 0
    refusal_max: int = 0
    refusal_stopped: bool = False
    #: ---- 同一拒因的连击按「模型回合」计（ENVELOPE-R2，2026-12-02）
    #:
    #: 病：真机 `projects/paper-rewrite-3` 一个模型回合给了 13 条调用，其中 8 条被同一道闸
    #: 拒掉 ⇒ 旧口径把它数成 8 次连击（逐条累加），第 5 条就在**回合中途**判停；
    #: `dead_loop_nudge=3` 那句提醒写进了排在被判停那一条之后的结果里，模型一次都没读到。
    #:
    #: 改法：同一 `turn_index` 只累加 1（`refusal_turn` 记"这一拍已经记过哪个回合"），
    #: 判停推到**回合边界**（`refusal_stop_*` 记住该在哪一步之后收工）。
    #: 三格都是内部读数：`refusal_turn` 只用于去重，`refusal_stop_step` / `refusal_stop_brief` 只在
    #: "已判停但这一回合还没跑完"的那一段里被读到 —— 都不进 `to_dict()`。
    refusal_turn: int = -1
    refusal_stop_step: int = -1
    refusal_stop_brief: str = ""
    #: 最近一次计数清零发生在第几步（裁定 12-F：计数按委托记账，"这一次委托从哪算起"要可复核）。
    counters_reset_at: int = 0
    #: 这一趟压了几次历史（S-B；读数，不是判据）：0 = 一次都没压。
    compactions: int = 0
    #: ---- 信箱与唤醒的两个收口读数（D-52 / D-53）
    #:
    #: 业主的施工单第 ④ 条要两个数："这一趟投递了多少条 / 唤醒了几次"。
    #: 读数落在 `agent_run_end`（与 `agent_mailbox` / `agent_wake` 那两条事件同源），
    #: 于是"投了几条"既能从事件流逐条复算，也能从收工那一行一眼读到。
    #:
    #: `mailbox_items` / `mailbox_msgs` 是这一趟投进去的 id（按投递顺序）：
    #: 只报 count 的话，"投的是哪几条"还得去翻事件；而"投过没有"正是 D-52 要回答的问题。
    mailbox_items: list[str] = field(default_factory=list)
    mailbox_msgs: list[str] = field(default_factory=list)
    #: 监控回合数与唤醒标记数（`wake_ids` 逐条点名）。
    monitor_turns: int = 0
    wakes: int = 0
    wake_ids: list[str] = field(default_factory=list)
    #: 唤醒事件的明细（`wake_id` / `reason` / `due_at` / `mailbox_item_id`）：
    #: 收工那一行要能回答"为什么被叫醒"，而不只是"叫醒过几次"。
    wake_events: list[dict[str, Any]] = field(default_factory=list)
    #: 推了几次时钟 / 推响了几条计时器（D-53 的生产端读数）。
    clock_pumps: int = 0
    clock_fired: int = 0
    #: ---- 挂机（2026-10-27，业主口径「挂机是将进程挂在时钟上」）
    #:
    #: 这一格回答三个问题：这一趟真的挂过机吗（`parked_turns` / `asked_sec`）、
    #: 被叫醒的那几拍省下了几次模型调用（`woke_turns` / `skip_calls` /
    #: `woke_reasons`）、最后一次读到的是谁在等（`waiters`）。
    #:
    #: 为什么它是一等字段：改前"挂机"只存在于 `clock.waiters()` 这个读数面上，而循环
    #: 的控制流里一处 `park` 都没有（真机探针：父代理起了 `wait_for` 之后又走了 3 个
    #: 回合，`parked_steps=3 / parked_calls=3`）。这一格是"循环真的不调模型了"的机器读数。
    park: dict[str, Any] = field(default_factory=dict)
    elapsed_sec: float = 0.0
    notes: list[str] = field(default_factory=list)
    #: 「收工那一步」的原始载荷（模型给的 `final` / `evidence` / `notify` 逐字一份）。
    #: 为什么要加这一格（2026-10-08 真机读数）：`shape == "final"` 那一支在 `run()` 里 `break`，
    #: 而 `agent_step` 事件在 break 之后的公共尾段落 ⇒ 收工这一步的事件从不落盘（`tests/test_status_report.py`
    #: 的 `len(steps) == 2 and len(run.steps) == 3` 钉着它），于是 `notify` 与 `evidence` 只活在内存里
    #: （现场 `projects/p5-review-t17/sessions/t1q.jsonl`：`agent_run_end` 只留结论文本与哈希 —— 全仓 17.3MB
    #: 会话里没有一条 `agent_step` payload 带 `notify`）。不改成"给 final 补一条 `agent_step`"：那会把收工那一步
    #: 塞进 `resume_transcript` 重拼的简报，"重建的那一段"与"当时拼的那一段"不再逐字相等 —— 而那正是续跑判据
    #: `tests/test_user_channel_stop_and_resume.py::test_resume_messages_is_item_equal_to_the_live_sequence` 守的东西。
    final_payload: dict[str, Any] = field(default_factory=dict)
    #: 这一趟停在等哪个问题（`stop_reason="waiting_for_user"` 时非空）。
    #:
    #: 为什么它是一个独立的字段而不是塞进 `final` 的一句话：人/界面要拿它去对
    #: 待答清单与回答入口（`agentflow answer <qid>`），从一句话里正则抠一个号
    #: 是"看起来能用、迟早漂移"的那类做法。
    waiting_for: str = ""
    #: 这一趟是从第几步接着跑的（0 = 全新开始，>0 = `--resume` 续跑的第几步）。
    resumed_from: int = 0
    #: 收工时被"强制 notify 表"打回的次数（`draft/39` §3.2/§3.3，用户 2026-10-05 裁）。
    #:
    #: 为什么它必须是个独立读数：用户点名的口径是"打回重填、不代填"——
    #: 于是"缺留痕"这件事在台账上的形态是"这一趟被打回了几次、最后是不是以 `no_notify` 收的"。
    #: 只报一个 stop_reason 看不出"它试了几次"。
    notify_rejections: int = 0
    #: 这一趟为"D-68 收工门（整棵树销号）"让出的补救拍数（Q12，2026-10-26）。
    #:
    #: 为什么它必须与 `stop_reason` 并排读：0 有两种含义 —— "收工一次就过"（正控那一趟）
    #: 与"还没让出补救拍就被别的原因收工了"（协议连击 / 预算 / 叫停）；`>0` 才是
    #: "拒过、并且真的又给了它几拍去销号"。只报 stop_reason 看不出"它有没有被给过机会"。
    final_refused_beats: int = 0
    #: 这一趟按 notify 表真的落成的手稿编号（按发生顺序）。空列表 + `stop_reason="final"`
    #: 只对主控成立（M 向用户回复不做这套）。
    handoffs: list[str] = field(default_factory=list)
    #: ---- 交差（2026-10-27，业主第四条裁定）
    #:
    #: 「如果已无事可做且无计时器，这意味着它交差了，需要向父代理报告，父代理把它记为
    #: 静默子代理」。两格分开：
    #:
    #: - `handed_off`：这一趟自己交差时落的那条读数（`{at, reason, timers, children,
    #:   handoff_id, reported}`；没交差就是 `{}`）；
    #: - `silent_children`：这一趟作为父代理"收到"了哪几个子代理的交差（按收到顺序）——
    #:   它就是父的读数里"+1"的那一格，与 `activity_snapshot` 的 `handoffs` 同源。
    handed_off: dict[str, Any] = field(default_factory=dict)
    silent_children: list[str] = field(default_factory=list)
    #: 这一趟为哪几个静默子代理开过"要不要销号"的问询（按开过的顺序）。
    #:
    #: 与 `silent_children` 分开的理由：交差"收到"是读数（可能被同一批唤醒重复计），
    #: 而问询"开过"是一次写（同一条唤醒被重复消费时不该在板上堆第二张单子）。
    #: 板项那一侧另有 `input_key` 的幂等（`retire-ask@<子编号>`），两层各管一件事。
    silent_children_asked: list[str] = field(default_factory=list)
    #: 这一趟退场时真的被结算成 `cut_off_by_parent` 的那几个子代理编号（按结算顺序）。
    #:
    #: 为什么是"真的被结算成的"而不是"退场时还在跑的"：两者不是同一件事 —— 有的子行可能
    #: 已经被优雅停止那一支翻成了 `block`（它有自己的档，不许混），有的行可能读/写不成。
    #: 父行那一句"我退出时掐断了 N 个还在跑的子：…"与判据 (b) 读的都是这一格，
    #: 于是"打标记那一步被打桩掉"时，子行没有标记、父行也不会点名（反真空那条同时红）。
    cut_off_children: list[str] = field(default_factory=list)
    #: 收工自动提交（业主 2026-11-11 裁定 ②）：E 这一趟退场时框架写进
    #: `tasks.artifacts` 的那几份拿签稿；`auto_submitted_count=None` = 这一格没读
    #: （不是「0 份」）。F 的同名读数在它自己的 `step` 返回值里，不走这三格。
    auto_submitted: list[dict[str, Any]] = field(default_factory=list)
    auto_submitted_count: int | None = None
    still_unsubmitted: list[dict[str, Any]] = field(default_factory=list)
    #: A 这一拍退场时的收尾自驱读数（ACLEAR2；唯一接线点见
    #: `agent_a/clear_stage.drive_at_run_exit`）。
    #:
    #: 为什么它是 `LoopRun` 的一等字段：真机 `lp-ball-15` 的 A 221 步里
    #: `own.run_once` 被调了 0 次（模型直接用 `lit.*` 把判收做完），ACLEAR 挂在
    #: `run_once` 三个出口上的自驱一次都没触发，于是"判完没清表"的三个委托留到了
    #: 收工门。挂到这一拍退场之后，"这一拍自己清了几条 / 哪个委托 / 归档在哪"
    #: 必须与这次运行一起落盘（`runs/A-*.json`），否则下一趟读到的只是"表刚好干净了"。
    #:
    #: 空 dict = 这一趟不是 A（或那个接线被打桩掉）—— 与"查过了、没有要清的"
    #: （`checked=True`）分得开；字段形状见 `agent_a/clear_stage.py` 里
    #: `_clear_stage_self_drive` / `_unprocessed_reason_self_drive` 的返回说明。
    clear_stage: dict[str, Any] = field(default_factory=dict)
    unprocessed_reasons: dict[str, Any] = field(default_factory=dict)
    #: 这一趟每次派活产生了哪些子产出（`_call_productions` 的条目，按发生顺序）：
    #: `{kind, counted, task_id, role, step, status, outcome, handoff_id, outputs,
    #:   disposition, evidence?, recon_only?, waiver?}`。
    #:
    #: 为什么它是一个一等字段（而不是收工时从 `steps` 现算）：业主的规矩是
    #: 父代理必须处理子代理的产出，而"这一次调用产出了什么"要在调用那一刻
    #: 就落下来 —— 会话事件里同样有一份（`agent_step.productions`），
    #: 两处同源（`_call_productions` 只实现一次）。
    productions: list[dict[str, Any]] = field(default_factory=list)
    #: 子产出的处理读数（业主裁定：父必须处理子产出）。口径见 `summon_consumption`：
    #: `summons_total`（有产出的子任务数）、`summons_consumed`（留下了指到它的效应）、
    #: `summons_waived`（写了受控的 `not_consumed`）、
    #: `summons_unknown`（留下了其它可指涉证据、但拿不到能归到这一条的字面量 ——
    #: 判不了，不是没处理；2026-11-16 软判据加的那一档）、
    #: `summons_unconsumed`（既没效应、也没有其它可指涉证据、也没声明 —— 判据要抓的那一格）。
    #: `summons_continued` 是 `summons_consumed` 的细分（其中"再派活"的有几条），
    #: 是读数不是判据。
    #:
    #: 为什么是一等字段：收工那一行（`agent_run_end`）要打印它，而那一行的读者
    #: （人、Web UI、下一个父代理）手上没有 `LoopRun` 对象 —— 这条规矩唯一的
    #: 执行面就是"读数看得见"。
    summons_total: int = 0
    summons_consumed: int = 0
    summons_continued: int = 0
    summons_waived: int = 0
    summons_unknown: int = 0
    summons_unconsumed: int = 0
    #: 那份明细（`summon_consumption()` 的完整返回：逐条处置 + 不成立的拒绝说明）。
    summon_consumption: dict[str, Any] = field(default_factory=dict)
    #: 收工那一刻"名下还有几条证明没有 V 的签字"（D12 的读数）：
    #: `{checked, total, unsigned, stmt_ids, unreadable, reason}`。
    #:
    #: 为什么要有这一格（业主 2026-10-22「final 无未了义务读数」）：`shape == "final"` 那一支
    #: 在收到就 `break` —— 模型说"做完了"，框架就把这句话当结论落盘，而"还有两条证明没送
    #: V、或送了被判定有毛病"这件事在收工那一行上一个字都没有。读者（人 / 父代理 / Web UI）
    #: 于是拿到一份看起来完整的交付，欠账只在事后翻 `verifications` 时才发现。
    #:
    #: 只做读数：不打回、不拦、不改 `stop_reason`、不改退出码 —— 这一格的用处是让"它说做完了"
    #: 与"它名下还有没签住的证明"在同一行上并排出现，由读的人决定怎么办。
    #: 口径与 `v_rejections_digest` / 收工门 R10 同一处判据（`verifications.statement_review_reading`）：
    #: `unsigned` 数的是"`proof_text` 非空、而最近那一签不是 `signed`"的那些命题
    #: （`rejected` / `stale` / `unsigned` / `unreadable` 都算未了 —— 读不出来的不许折成签过了）。
    #: 刻意不进 `to_dict()`：那是交付面（`runs/*.json`），这一格是读数，落在 `agent_run_end` 上。
    final_gaps: dict[str, Any] = field(default_factory=dict)
    #: 这一趟是什么时候开始的（`S.now_iso()` 的形态）。
    #:
    #: 为什么要有它（`draft/37` §125）：`user_stop` 那条判据要的是"本次运行「开始之后」
    #: 收到的那条回答里有没有 STOP" —— 回答是 append-only 的审计面，
    #: 翻到一条上一次留下的 STOP 就停会把之后每一趟都判死。刻意不进 `to_dict()`：
    #: 它是运行内判据的输入，不是交付面（`agent_run_start` 事件里已经有时间）。
    started_at: str = ""
    #: 这一趟是什么时候收的（`S.now_iso()` 的形态；空串 = 还没收）。
    #:
    #: 与 `started_at` 的处置刻意相反（2026-11-02，83 的真机读数）：start「不进」`to_dict()`
    #: （它是运行内判据的输入，`agent_run_start` 事件里已经有时间），而 end「必须进」——
    #: 它是 `runs/*.json` 这份交付面唯一的收口时刻。改前 83 的 `runs/` 下 71 份 json 里
    #: 0 份有 `end_ts`，于是"这一趟什么时候收的"只能从文件名/事件去猜。
    ended_at: str = ""
    #: 这一趟最终的那份简报（重建续跑时的逐字对照物）。
    #:
    #: 刻意「不进 `to_dict()`」：那份记录会写成 `runs/*.json` 的产出文件，
    #: 而简报里有整段观测文本（单字段上限 6000 字 × 步数）—— 把它抄进去会让
    #: 审计文件翻几倍，而它本来就是 `agent_step` 事件重算得出来的东西。
    transcript: str = ""
    #: 这一趟的消息序列（S-C，裁定 5甲）：`[{role: user|assistant|tool, ...}]`，
    #: assistant 带 `tool_calls`（`id` 由步号派生 ⇒ 会话记录里重建得回来）、
    #: tool 带 `tool_call_id`（配对判据在 `message_sequence_problem`）。
    #:
    #: 与 `transcript` 的关系：序列是载体，文本是它的渲染
    #: （`render_messages(messages) == transcript` 由构造保证）。`transcript` 留着是因为
    #: 它的读者还在（Web UI 的事件回放、续跑简报、`--resume`）；`to_dict()` 只报条数
    #: 与角色分布 —— 整份序列逐条进 `agent_run_end` 会把会话记录撑大，而它是可重建的
    #: （`agent_step` 事件里有步号与载荷）。
    messages: list[dict[str, Any]] = field(default_factory=list)

    @property
    def summons(self) -> list[str]:
        """这次运行真的派出去的召唤（按发生顺序，可重复）。

        判据是 :func:`_summon_landed`（看那一步的结果有没有真的开出一行子任务），
        不是 `shape == "summon"`。受控拒绝（`forbidden_edge` 之类）与两段式请示
        （`wash_proposed`）也是 `shape == "summon"` 的步，把它们数进来就是回执说谎。
        没派出去的那些逐条进 :attr:`summons_refused`。
        """
        return [str(s.payload.get("role") or "") for s in self.steps
                if s.shape == "summon" and _summon_landed(s.result)]

    @property
    def summons_refused(self) -> list[dict[str, Any]]:
        """这次运行里"尝试过但没派出去"的召唤，逐条点名（按发生顺序）。

        每一条 `{to, refused, outcome, error}`：
        - `to`：模型写下的角色（与 `summons` 同一格口径，便于对账）；
        - `refused`：受控拒绝的理由码（`forbidden_edge` / `depth_exceeded` /
          `invalid_params` / `no_owner` / `member_retired` …；那一格在派活结果里叫
          `refusal_reason`，这里与 `refused` 合并成同一格）；空串表示那一步没有理由码，
          此时看 `outcome`（例如两段式的 `wash_proposed`：不是被拒，是在等父表态）；
        - `outcome`：那一步的结局（`refused` / `wash_proposed` / …）——「被拒」与
          「等你表态」在读数上就靠它分开；
        - `error`：那一步给模型/人读的那句话（没有 `error` 时取 `detail`，再退到 `note`）。

        为什么它与 `summons` 是一对：只报"真派出去的"会让"被拒/在请示"在回执上消失
        （同一个缺陷的另一半，与 `messages_sent` / `messages_refused` 同形）。
        """
        out: list[dict[str, Any]] = []
        for s in self.steps:
            if s.shape != "summon" or _summon_landed(s.result):
                continue
            result = s.result if isinstance(s.result, Mapping) else {}
            out.append({"to": str(s.payload.get("role") or ""),
                        "refused": str(result.get("refused")
                                       or result.get("refusal_reason") or ""),
                        "outcome": str(result.get("outcome") or ""),
                        "error": str(result.get("error") or result.get("detail")
                                     or result.get("note") or "")})
        return out

    @property
    def messages_sent(self) -> list[str]:
        """这次运行真的发出去的留言（按发生顺序，可重复）。

        判据是 :func:`_message_landed`（看那一步的结果有没有落点），不是 `shape == "message"`。
        被受控拒掉的那一步也是 `shape == "message"`，把它数进来就是回执说谎。
        没落成的那些逐条进 :attr:`messages_refused`。
        """
        return [str(s.payload.get("to") or "") for s in self.steps
                if s.shape == "message" and _message_landed(s.result)]

    @property
    def messages_refused(self) -> list[dict[str, Any]]:
        """这次运行里"尝试过但没落成"的留言，逐条点名（按发生顺序）。

        每一条 `{to, refused, receipt, error, how}`：
        - `to`：模型写下的收件人（与 `messages_sent` 同一格口径，便于对账）；
        - `refused`：受控拒绝的理由码（`not_in_roster` / `not_an_edge` / `member_retired` /
          `public_is_not_a_conversation` / `no_task_id` …）；空串表示
          那一步没有理由码，此时看 `error` 里那句说明（它照样没落成）；
        - `receipt`：那一步的回执态（没落成时通常是 `unknown`，不许读成"送到了"）；
        - `error`：那一步给模型/人读的那句话（没有 `error` 时取 `note`）；
        - `how`：寻址判据的结论（`addressing.how`）—— `not_in_roster`（不在父∪子里）与
          `not_an_edge`（没有协作边）在读数上就靠它分开。

        为什么它与 `messages_sent` 是一对：只报"发出去的那几条"会让"被拒"在回执上消失
        （同一个缺陷的另一半：回执不能说谎，也不能只说好消息）。
        """
        out: list[dict[str, Any]] = []
        for s in self.steps:
            if s.shape != "message" or _message_landed(s.result):
                continue
            result = s.result if isinstance(s.result, Mapping) else {}
            addressing = result.get("addressing")
            addr = addressing if isinstance(addressing, Mapping) else {}
            out.append({"to": str(s.payload.get("to") or ""),
                        "refused": str(result.get("refused") or ""),
                        "receipt": str(result.get("receipt") or ""),
                        "error": str(result.get("error") or result.get("note") or ""),
                        "how": str(addr.get("how") or "")})
        return out

    def to_dict(self) -> dict[str, Any]:
        """一次运行的完整记录（每一步 + 提示词审计 + 用量 + 停止原因）。

        顶层键集合（逐格，顺序即声明序）：
        `role` / `task` / `steps` / `final` / `evidence` / `stop_reason` / `bad_json` /
        `blocked_remaining` / `bad_json_streak` / `bad_args` / `bad_args_streak` /
        `no_reply` / `no_reply_streak` / `dead_loop_max` / `same_call_max` /
        `stalled_max` / `dead_loop_nudges` / `stalled_nudges` / `dead_loop_stopped` /
        `refusal_key` / `refusal_reading` / `refusal_streak` /
        `counters_reset_at` / `compactions` / `mailbox_items` / `mailbox_msgs` /
        `mailbox_delivered` / `monitor_turns` / `wakes` / `wake_ids` / `wake_events` /
        `clock_pumps` / `clock_fired` / `park` / `handed_off` / `silent_children` /
        `silent_children_asked` / `cut_off_children` / `auto_submitted` /
        `auto_submitted_count` / `still_unsubmitted` / `clear_stage` /
        `unprocessed_reasons` / `waiting_for` / `resumed_from` /
        `notify_rejections` / `final_refused_beats` / `handoffs` / `summons` / `summons_refused` /
        `messages_sent` / `messages_refused` / `productions` / `summons_total` /
        `summons_consumed` / `summons_continued` / `summons_waived` /
        `summons_unknown` / `summons_unconsumed` / `summon_consumption` / `prompt_audit` / `spend` /
        `prompt_cache` / `elapsed_sec` / `end_ts` / `notes` / `final_payload`。

        （判据 `tests/test_summons_and_numbered_addressing.py::test_to_dict_documents_every_key_it_returns`
        要求两个方向都相等，所以"加了键没补文档"会当场红。这份清单只记文档，不是行为。）

        `summons` 与 `summons_refused` 是同一件事的两半，判据都在
        :func:`_summon_landed`：前者只记真的开出了子任务的召唤，后者逐条点名"尝试过但
        没派出去"的那几条（`to` / 理由码 / 结局）。只报前者会让"被拒 / 在请示"在回执上
        消失。

        `messages_sent` 与 `messages_refused` 是同一件事的两半，判据都在
        :func:`_message_landed`：前者只记真的落成的收件人，后者逐条点名"尝试过但没落成"
        的那几条（`to` / 理由码 / 回执态）。只报前者会让"被拒"在回执上消失。
        """
        return {
            "role": self.role, "task": self.task,
            "steps": [s.to_dict() for s in self.steps],
            "final": self.final, "evidence": list(self.evidence),
            "stop_reason": self.stop_reason, "bad_json": self.bad_json,
            "blocked_remaining": dict(self.blocked_remaining),
            "bad_json_streak": self.bad_json_streak,
            "bad_args": self.bad_args, "bad_args_streak": self.bad_args_streak,
            "no_reply": self.no_reply,
            "no_reply_streak": self.no_reply_streak,
            "dead_loop_max": self.dead_loop_max, "same_call_max": self.same_call_max,
            "stalled_max": self.stalled_max,
            # 两档分开报：提醒了几次 / 有没有因此判停 / 账从第几步算起。
            "dead_loop_nudges": self.dead_loop_nudges, "stalled_nudges": self.stalled_nudges,
            "dead_loop_stopped": self.dead_loop_stopped,
            # 同一拒因那一档：拒因键 / 那一步的读数 / 当前连击。三格与
            # `dead_loop_*` 分开报 —— 两档都写 `no_progress_limit` 收工，只有这几个数
            # 分得清是哪一档停的（谁也没冒充谁）。最长连击与"是不是因它停的"两格
            # 不进这里：它们没有读者，能复算。
            "refusal_key": self.refusal_key,
            "refusal_reading": self.refusal_reading,
            "refusal_streak": self.refusal_streak,
            "counters_reset_at": self.counters_reset_at,
            # 这一趟压了几次（0 = 一次都没压；与"没启用"那一档合起来读）。
            "compactions": self.compactions,
            # 两个收口读数：投了几条（板项 / 留言分别列 id）、
            # 唤醒了几次（编号逐条点名）、监控回合数、推时钟的次数与推响的条数。
            "mailbox_items": list(self.mailbox_items),
            "mailbox_msgs": list(self.mailbox_msgs),
            "mailbox_delivered": len(self.mailbox_items) + len(self.mailbox_msgs),
            "monitor_turns": self.monitor_turns,
            "wakes": self.wakes,
            "wake_ids": list(self.wake_ids),
            "wake_events": [dict(e) for e in self.wake_events],
            "clock_pumps": self.clock_pumps,
            "clock_fired": self.clock_fired,
            # 挂机那一支的收口读数（`LoopRun.park` 的说明）：挂了多久、叫醒过几次、
            # 省下了几次模型调用。与 `agent_run_end` 的那一格同源。
            "park": dict(self.park),
            "handed_off": dict(self.handed_off),
            "silent_children": list(self.silent_children),
            "silent_children_asked": list(self.silent_children_asked),
            "cut_off_children": list(self.cut_off_children),
            # 收工自动提交（E）：与 `agent_run_end` 的三格同源；`None` = 这一格没读。
            "auto_submitted": [dict(x) for x in self.auto_submitted],
            "auto_submitted_count": self.auto_submitted_count,
            "still_unsubmitted": [dict(x) for x in self.still_unsubmitted],
            # A 的收尾自驱（ACLEAR2）：与 `agent_run_end.notes` 那一句同源；
            # 空 dict = 这一趟不是 A（不是「查过了没有要清的」）。
            "clear_stage": dict(self.clear_stage),
            "unprocessed_reasons": dict(self.unprocessed_reasons),
            "waiting_for": self.waiting_for, "resumed_from": self.resumed_from,
            "notify_rejections": self.notify_rejections,
            # 收工门的补救拍数：与 `notify_rejections` 并列 ——
            # 两格都是"收工被打回了几次"，一格管留痕表，一格管整棵树销号。
            "final_refused_beats": self.final_refused_beats,
            "handoffs": list(self.handoffs),
            "summons": self.summons,
            # 召回收执的另一半：尝试过但没派出去的那几条逐条点名，
            # 与 `summons` 同一份判据（`_summon_landed`）。
            "summons_refused": self.summons_refused,
            "messages_sent": self.messages_sent,
            # 回执的另一半：尝试过但没落成的那几条逐条点名，
            # 与 `messages_sent` 同一份判据（`_message_landed`）。
            "messages_refused": self.messages_refused,
            # 子产出处理读数（业主裁定：父必须处理子产出）：四个数 + 那份明细。
            # 与 `agent_run_end` 的那一格同源（同一份 `summon_consumption`）。
            "productions": [dict(p) for p in self.productions],
            "summons_total": self.summons_total,
            "summons_consumed": self.summons_consumed,
            "summons_continued": self.summons_continued,
            "summons_waived": self.summons_waived,
            "summons_unknown": self.summons_unknown,
            "summons_unconsumed": self.summons_unconsumed,
            "summon_consumption": dict(self.summon_consumption),
            "prompt_audit": dict(self.prompt_audit), "spend": dict(self.spend),
            # 提示词缓存的汇总（`LoopRun.prompt_cache` 的说明）：与 `spend` 并列，
            # 因为它们是同一笔钱的两面（花了多少 / 省了多少）。
            "prompt_cache": dict(self.prompt_cache),
            "elapsed_sec": round(self.elapsed_sec, 3), "end_ts": self.ended_at,
            "notes": list(self.notes),
            # 收工那一步的原始载荷（`LoopRun.final_payload`）：与 `agent_run_end` 落盘的那
            # 一格同一份 —— "给调用方的返回"与"盘上的记录"不该各是一份。
            "final_payload": dict(self.final_payload),
        }


# ------------------------------------------------------------------ 消息
# ------------------------------------------------------------------ 集体插话
#: 2026-11-30 业主裁定（逐字）：「用词表触发是错误的！！去除这个设计！！应该 M 自己分析用户
#: 语义做这些」⇒ 写入侧不分类：插话事件里只有"用户说了什么"，没有"框架判出来这是不是
#: 叫停"的那一格。判断权在 M —— 它读正文语义，自己决定要不要调 `conductor.stop`。
#: 为什么那条词表注定失效（历史读数）：web 端的插话 subject 恒为「用户插话」，语义全在 body；
#: 旧实现只扫 subject ⇒ 写在正文里的"优雅停止""停止真机"永远匹配不上，那一格恒落 false，
#: 而由它驱动的那份"有没有改变做法"的读数在各趟里恒为 0 条。


def send_interjection(session_root: Path, *, sender: str, subject: str, body: str,
                      to: str = S.CONDUCTOR_ROLE,
                      sid: str | None = None) -> tuple[str, str]:
    """写一条插话：只有用户能发，只有主控 M 会收到（所有者 2026-10-08 裁定）。返回 `(编号, 问题)`。

    逐字：「插话只有 M 可能受到用户的插话，处理学 dsh。」⇒ 这条通道收窄成用户 → M 一条，
    对应 DSH 里"人在中途说话、在最近步边界被 steer"那一档（`draft/84` §8.3）；同伴之间
    传话走留言/交接手稿（`draft/85` §2.1 的工作项）。权限判据落在这一层：拒绝时零写入
    并给一条可执行的说明。

    送达方式（下一步开头单列一段【插话】、**不打断当前步**）一个字没改。编号由脚本按
    会话内顺序发（`i-0001`…），模型不许自己编号。

    `to` 只为兼容旧调用点而留：缺省就是主控，也只接受主控（写侧不再有 `ALL` 缺省，
    也不再收 `ALL`）。它不改变落盘 —— 事件里的收件人恒为 `S.CONDUCTOR_ROLE`。
    """
    # 传进来的必须是工作区根：`sessions/` 由本函数自己拼（`sessions.append` 里那段）。
    # 传 `sessions/` 不会报错 —— 它会安安静静写出 `<工作区>/sessions/sessions/<sid>.jsonl`，
    # 于是一条插话落了盘却永远不会被 M 读到（2026-10-27 实测踩过一次）。所以这里直接拒。
    _root = Path(session_root)
    if _root.name == "sessions":
        return "", (f"`session_root` 要的是**工作区根**，收到的是 sessions 目录（{_root}）—— "
                    "那样会写出 `<工作区>/sessions/sessions/<sid>.jsonl`，插话永远不会被读到。"
                    "传 `<工作区>` 即可。")
    who = str(sender or "").strip()
    if who != U.USER:
        return "", (f"插话只有用户能发（所有者 2026-10-08：「插话只有 M 可能受到用户的插话」），"
                    f"收到 sender={who!r}。角色之间的传话走留言（`message.send`）或交接手稿 —— "
                    "那两条都有收件人可查的落点，插话没有。")
    target = str(to or S.CONDUCTOR_ROLE).strip()
    if target != S.CONDUCTOR_ROLE:
        return "", (f"插话只送给主控（{S.CONDUCTOR_ROLE}），收到 to={target!r} —— "
                    "所有者 2026-10-08：只有 M 会收到用户的插话。要指定别的角色请用 `message.send`。")
    # 2026-12-03（跨天）：`sid` 缺省不能用"当天日期" —— 一趟真机可以跨零点，缺省落进
    # 新的那一天，正在跑的 M 读不到。解析一律走 `sessions.resolve_sid`（正在跑的那一场）。
    if sid is None:
        sid, sid_problem = SS.resolve_sid(session_root)
        if sid_problem and not sid:
            return "", sid_problem
    events, problems = SS.read_session(session_root, sid=sid)
    n = sum(1 for e in events if e.get("kind") == "agent_interjection") + 1
    iid = f"i-{S.format_id(n)}"
    payload = {"kind": "agent_interjection", "interjection_id": iid, "from": str(sender),
               "to": str(S.CONDUCTOR_ROLE), "subject": str(subject or ""),
               "body": str(body or "")}
    # 先投收件箱、再落会话事件：事件要带上"这一份投没投成"的三档读数
    # （`inbox_state`），所以不能先落盘再补 —— 那两格永远进不了盘。
    inbox, inbox_problem = _deliver_interjection_to_inbox(
        Path(session_root), subject=subject, body=body, iid=iid)
    if inbox:
        payload["inbox_item_id"] = inbox
        payload["inbox_state"] = "delivered"
        failure = ""
        # 送达语义仍在会话事件那一侧（下一步开头单列【插话】段，E7 判据钉着它）；
        # 收件箱那一条是**送达收据**，不重复正文。
        # 所以这里**不**标 seen：标了就等于把插话从"未读"里摘掉，模型那一段就没了。
    else:
        payload["inbox_state"] = ("no_conductor" if "没有正在跑的主控" in inbox_problem
                                  else "failed")
        payload["inbox_note"] = str(inbox_problem)
        failure = inbox_problem if payload["inbox_state"] == "failed" else ""
    path, problem = SS.append(session_root, payload, sid=sid)
    if problem:
        return "", problem
    return iid, failure


def _deliver_interjection_to_inbox(root: Path, *, subject: str, body: str,
                                   iid: str) -> tuple[str, str]:
    """把一条插话落成主控名下的 `message` 板项（与 `_deliver_to_instance` 同一形状）。

    返回 `(板项编号, 问题)`：问题非空即"这一份没收进收件箱"，由调用方如实转述。
    """
    from .conductor import Conductor
    from .store import Store

    try:
        store = Store(root)
        rows = store.rows("tasks")
    except Exception as exc:  # noqa: BLE001 - 读不成台账 ⇒ 收件箱那一份落不了
        return "", f"台账读不成（{type(exc).__name__}: {exc}）"
    owner = ""
    for row in rows:
        if str(row.get("role") or "") != S.CONDUCTOR_ROLE:
            continue
        if str(row.get("status") or "") != "running":
            continue
        owner = str(row.get("task_id") or "")
    if not owner:
        return "", ("台账里没有正在跑的主控 ⇒ 这条插话只落在会话里，"
                    "没有收件箱可投（下次起跑不会读到它）")
    try:
        cond = Conductor(store)
        item_id = cond.open_item(
            kind="message", role=S.CONDUCTOR_ROLE, expects="ack", action="message",
            summary=f"用户插话 {iid}：{subject or '（无主题）'}", called_by=str(U.USER),
            parent_task_id=owner, input_key=f"message@{U.USER}:{iid}->{owner}")
        # 收据不抄正文：正文的唯一一份在会话事件里（下一步开头那段【插话】）。
        # 两边都写全文 ⇒ 同一句话在提示词里出现两遍，模型会当成两条不同的指示。
        cond.set_item_detail(
            item_id,
            (f"这一条的正文在会话事件 {iid} 里（本趟下一步开头会单列【插话】原样念到）。"
             "收件箱这条是送达收据：读到即 ack，别把它当第二份指示。"))
    except Exception as exc:  # noqa: BLE001 - 开板项失败要如实说，不许当"已送达"
        return "", f"{type(exc).__name__}: {exc}"
    return item_id, ""


def read_interjections(session_root: Path, role: str, *, sid: str | None = None,
                       ) -> tuple[list[dict[str, Any]], list[str]]:
    """这个角色还没消费过的插话（只有主控 M 有；所有者 2026-10-08 裁定 T18）。

    "消费过"由 `agent_interjection_seen` 事件记（`mark_interjections_seen`）——
    不记在内存里：续跑时那一趟要能接着从"已经读过哪些"往下走，否则同一段插话
    会被念第二遍（而"念第二遍"与"又来了一条"在模型眼里长得一样）。

    收口为什么在读取这一层（而不是只靠发送那一层挡住）：历史会话里确实有
    `to="ALL"` 的插话（D07 那一版留下的），读侧再挡一次，才不会让"后来改了发送口
    但老会话还在"变成一条静默通道。返回空表不是"没查成"：非主控角色本来就没有
    这条通道（要传话请走留言）。
    """
    if str(role) != S.CONDUCTOR_ROLE:
        return [], []
    events, problems = SS.read_session(session_root, sid=sid)
    seen: set[str] = set()
    for e in events:
        if e.get("kind") == "agent_interjection_seen":
            seen.update(str(x) for x in (e.get("ids") or []))
    out: list[dict[str, Any]] = []
    for e in events:
        if e.get("kind") != "agent_interjection":
            continue
        iid = str(e.get("interjection_id") or "")
        if not iid or iid in seen:
            continue
        to = _legacy_all(e.get("to") or ALL)
        if to in (ALL, role):
            # 读出来的行也只写一种写法（旧行里那个 legacy 字面量在上面那一行折算了）
            out.append({**dict(e), "to": to})
    return out, problems


def mark_interjections_seen(session_root: Path, role: str, ids: list[str], *,
                            sid: str | None = None, step: int | None = None,
                            ) -> tuple[Path | None, str]:
    """登记"这些插话我读过了"（带步号 —— 于是"谁在第几步收到"可查）。"""
    if not ids:
        return None, ""
    return SS.append(session_root, {
        "kind": "agent_interjection_seen", "role": role, "ids": [str(x) for x in ids],
        "step": int(step) if step is not None else None,
    }, sid=sid)


def _interjection_block(items: list[Mapping[str, Any]]) -> str:
    """插话在简报里的那一段：摆在最显眼的位置，并标明优先级。

    这一段对所有插话同一形状：框架不再判断插话的类型（2026-11-30 业主裁定：词表触发是
    错误的），所以这里既不标"这一条是叫停"，也不写"你必须调哪个工具"的指令块 —— 判断权在 M。
    它只把用户说的原话念到，改不改做法、要不要停，由 M 按语义自己定。
    """
    lines = ["", "=" * 60,
             "【插话】以下是用户/主控发给你的插话，**优先于你自己的计划**（收到它不代表"
             "当前这一步被中断：这一步照常做完，但做之前先按它调整做法）："]
    for it in items:
        lines.append(f"- [{it.get('interjection_id')}] 来自 {it.get('from')}："
                     f"{it.get('subject')} —— {_clip(str(it.get('body') or ''), 400)}")
    lines.append("=" * 60)
    return "\n".join(lines) + "\n"


def public_visibility(msg: Mapping[str, Any], *, parent_task_id: str = "",
                      parent_role: str = "") -> tuple[bool, str]:
    """一条公共频道留言对"我"可不可见（S6-a，业主 T20/T21 + 乙）。返回 `(可见, 读数)`。

    口径（`draft/86` §14.6 乙，逐条）：
    - `by_framework=True`（框架通报）⇒ 所有角色，读数 `framework`；
    - 带 `from_task_id` ⇒ 它的直接子级（`from_task_id == 我的父实例号`），读数 `instance`；
    - 带 `from_task_id` 但我不是它的子级 ⇒ 谁也（除它自己）看不到，读数 `not_my_parent`；
    - 老消息（没有 `from_task_id`）⇒ 按角色级回退 `from == 我父的角色`，读数 `role_fallback`；
    - 老消息、而我连父角色都不知道 ⇒ 看不到（不许当成"全角色可见"，也不许一律丢掉历史），读数 `unknown_parent`。
    框架那一档必须留（T21 之后唯一的例外，`draft/86` §14.6 写了理由）：叫停是框架代表主控发的全树通知，而工具层手上没
    有实例号、全树叫停又是安全件（听不到叫停的子孙会继续烧钱）；S4 的"沿边逐层下发"落地后这一档退休。代理自己发的
    public 必须带 `from_task_id`（`_do_message` 那一层受控拒绝）。
    """
    if msg.get("by_framework"):
        return True, "framework"
    frm_tid = str(msg.get("from_task_id") or "")
    if frm_tid:
        if parent_task_id and frm_tid == str(parent_task_id):
            return True, "instance"
        return False, "not_my_parent"
    parent_role = str(parent_role or "")
    if parent_role and str(msg.get("from") or "") == parent_role:
        return True, "role_fallback"
    return False, "unknown_parent"


def read_messages(session_root: Path, role: str, *, sid: str | None = None,
                  parent_task_id: str = "", parent_role: str = "",
                  ) -> tuple[list[dict[str, Any]], list[str]]:
    """读某个角色的收件箱（含未投递标记）。返回 `(消息, 问题)`。

    `parent_task_id` / `parent_role` 是公共频道可见面的两格（S6-a，业主 T21 附二 乙）：
    公聊只有"发信人是我的直接父"（实例级）或"这一条是框架通报"才进得了我的收件箱；
    老消息（没有 `from_task_id`）按角色级回退，并在行上留 `visibility` 读数。
    私聊逐字按老口径（`to == role`），不吃这两格。
    """
    events, problems = SS.read_session(session_root, sid=sid)
    delivered: set[str] = set()
    for event in events:
        if event.get("kind") == "agent_inbox" and str(event.get("role")) == role:
            delivered.update(str(x) for x in (event.get("delivered") or []))
    out: list[dict[str, Any]] = []
    for i, event in enumerate(events, 1):
        if event.get("kind") != "agent_message":
            continue
        to = _legacy_all(event.get("to"))
        reading = "private"
        if to != role:
            if to != ALL:
                continue
            visible, reading = public_visibility(event, parent_task_id=parent_task_id,
                                                 parent_role=parent_role)
            if not visible:
                continue
        if str(event.get("from")) == role:
            continue                     # 自己说的不用再听一遍
        msg_id = str(event.get("msg_id") or "")
        if not msg_id:
            # 坏行不给"替身号"（`draft/83` D79）：旧写法按事件序号编一个 `m{i:04d}`，
            # 而那个 i 是全部事件的序号、不是消息序号 ⇒ 它会与真实号重复，
            # 而 `delivered` / `consume:` 都以 msg_id 为键 ⇒ 要么误判"已投递"、
            # 要么误判"已消费"（三态塌成一态）。身份读不出来就如实报坏行。
            problems.append(f"第 {i} 条 agent_message 没有 msg_id ⇒ 这一条的身份读不出来")
            continue
        out.append({**event, "to": to, "msg_id": msg_id, "delivered": msg_id in delivered,
                    "visibility": reading})
    return out, problems


def pending_wake(session_root: Path | str, role: str, *, sid: str | None = None,
                 parent_task_id: str = "", parent_role: str = "") -> dict[str, Any]:
    """我停着的时候，有没有"值得再开一轮"的东西（S-G，裁定 15；DSH 的 `next-turn`）。

    `{"checked", "pending", "count", "why"}`

    只认"还没投递过的"留言：`inbox_digest` 的 `fresh` 是这一轮新渲染、且还没投递的 id，而 `mark_delivered`
    刻意推迟到"模型真的被问过一次"才写 ⇒ 读过的旧留言不会一轮又一轮地开循环（那会把"轮次已用尽"的停止变成死
    循环，而且烧钱）；三态：会话读不成 ⇒ `checked=False`，不许折成"没有新消息"（折过去会把一次真的唤醒吞掉，
    而"有人叫我"在盘上是有痕迹的）。

    不做"父代理循环里 sleep N 秒再看一次"（施工单 S-G 第 3 条逐字禁的形态）：那是 DSH 明确没有的东西，而且会
    把墙钟吃掉；唤醒是事件驱动的 —— 事件就是"收件箱里有新的、还没投递的留言"。
    """
    text, fresh, problems = inbox_digest(session_root, role, sid=sid, window=None,
                                        parent_task_id=parent_task_id,
                                        parent_role=parent_role)
    if problems:
        return {"checked": False, "pending": [], "count": 0,
                "why": "；".join(str(p) for p in problems), "text": text}
    return {"checked": True, "pending": [str(x) for x in fresh], "count": len(fresh),
            "why": "", "text": text}


def message_source(record: Mapping[str, Any]) -> dict[str, str]:
    """一条留言的来源读数（S-G）：`{kind, form, summary}` —— DSH 的 `source` 那一格。

    为什么必须搬（施工单 S-G 逐字）：DSH 的通知是带 `source{kind, form:"notice", summary}` 的消息（
    `dsh-subagent:663-680`），而我们的 `heard` 是裸 dict ⇒ "这条是子代理结算 / 插话 / 广播"在读数上分不开；
    分开之后，"父收到的哪一条是孩子的交差通报"就有了机器可判的答案。

    四种 kind（取值刻意少而稳，且都是盘上已有的字面量）：`subagent-settled`（框架投递的通报，`by_framework`
    为真，即 `_emit_settlement` 那一类）、`broadcast`（`channel == "public"`）、`user`（发信人是用户/主控以
    外的用户频道）、`message`（其余：角色之间的一条普通留言）。

    `broadcast` 这一档只读历史数据：新写入不再产生 `channel="public"`（退场来历见
    :func:`_broadcast_retired_refusal`），保留它是为了让 2026-11-20 之前的旧行读得出来。
    """
    channel = str(record.get("channel") or "")
    sender = str(record.get("from") or "")
    if record.get("by_framework"):
        kind = "subagent-settled"
    elif channel == "public":
        kind = "broadcast"
    elif sender in ("user", "用户"):
        kind = "user"
    else:
        kind = "message"
    return {"kind": kind, "form": "notice", "summary": str(record.get("subject") or "")}


def send_message(session_root: Path, *, sender: str, to: str, subject: str, body: str,
                 reply_to: str = "", sid: str | None = None, from_task_id: str = "",
                 by_framework: bool = False,
                 extra: Mapping[str, Any] | None = None) -> tuple[str, str]:
    """发一条消息（append-only）。返回 `(msg_id, 问题)`。

    收件人这一层不做判据：`to` 原样落盘，能不能发在写入口（:func:`_broadcast_retired_refusal`
    与寻址那两道）。`channel` 写死成 `private`（读旧的 `channel="public"` 行是读侧的事，
    见 :func:`message_source`）。

    编号口径：取现有最大号 + 1（`draft/83` D79）。旧写法"数一数有多少条 `agent_message` 再加一"在正常
    append-only 会话里与 max+1 恰好相等，但只要一条坏行占号、或将来做了删除/搬迁就会撞上已用过的号 ——而
    `msg_id` 正是投递登记与消费判定的键（撞号 = 两条消息共享一个身份）。

    `from_task_id` / `by_framework`（S6-a）：公共频道的可见面靠这两格判（见 :func:`public_visibility`），只
    在给了的时候写 —— 恒为假的键会让"谁都没写"与"框架特意写了假"长得一样。`extra`（2026-10-19）：附加结构化
    键，并进同一条记录（不给 ⇒ 与从前逐字节相同），今天只有 `conductor.escalate` 用它带
    `escalation{need,kind,evidence}`；不另发一条事件，因为收件箱是按 `agent_message` 收的（:func:
    `read_messages` 只认这一种 kind），"父收到了"与"父拿到细节"必须是同一条。

    `to` 原样落盘：历史写法 `#public` 只在读侧由 :func:`_legacy_all` 折算，写侧没有
    "落盘前先归一"这一步。
    """
    events, _problems = SS.read_session(session_root, sid=sid)
    used = [str(e.get("msg_id") or "") for e in events if e.get("kind") == "agent_message"]
    nums = [int(m[1:]) for m in used if m[:1] == "m" and m[1:].isdigit()]
    msg_id = f"m{S.format_id((max(nums) + 1) if nums else 1)}"
    rec: dict[str, Any] = {
        "kind": "agent_message", "msg_id": msg_id, "from": sender, "to": to,
        "subject": subject, "body": body, "reply_to": reply_to,
        # 公共频道已退场（2026-11-20 工具/通道面、2026-11-25 写侧代码删除）：
        # 这里不再有 `channel="public"` 这一支 —— 读侧仍认历史行（`_legacy_all` /
        # `message_source`），写侧不再产出它。要给多人，就逐条写给人。
        "channel": "private",
    }
    if str(from_task_id or ""):
        rec["from_task_id"] = str(from_task_id)
    if by_framework:
        rec["by_framework"] = True
    if extra:
        for k, v in dict(extra).items():
            # 核心那几格不许被附加键盖掉（撞键 = 一条消息的身份被改写）
            if k not in rec:
                rec[str(k)] = v
    _path, problem = SS.append(session_root, rec, sid=sid)
    return msg_id, problem


def mark_delivered(session_root: Path, role: str, ids: Sequence[str], *,
                   sid: str | None = None) -> str:
    """登记"这些消息已经在这个角色的收件箱里投递过"。返回问题（空串 = 落成）。"""
    if not ids:
        return ""
    _path, problem = SS.append(session_root, {
        "kind": "agent_inbox", "role": role, "delivered": sorted(set(ids)),
    }, sid=sid)
    return problem


def note_path(session_root: Path, role: str, instance: str = "") -> Path:
    """这一支笔的草稿本路径：`<项目根>/notes/<角色>.md` 或 `notes/<角色>-<实例>.md`。

    K1 / SH-01（2026-11-19）：改前只拼角色，两个 E 实例写的是同一份 `notes/E.md` ——
    实测（探针 p8 ⑥）两实例算出来的路径逐字相同。业主口径是「每个实例自己管自己的
    计划与稿」，草稿本同族。实例标签读不到（直调 / 单实例）⇒ 文件名与改前逐字相同，
    不因为拿不到身份而换一个名字。
    """
    label = f"{role}-{instance}" if str(instance or "").strip() else str(role)
    return session_root / NOTES_DIR_NAME / f"{label}.md"


def _identity_label(role: str, instance: str = "") -> str:
    """写盘面用的实例标签：显式给的优先，否则读 `identity.current_instance()`。"""
    got = str(instance or "").strip()
    if got:
        return got
    try:
        from .identity import current_instance

        return str(current_instance() or "").strip()
    except Exception:  # noqa: BLE001 —— 读不到身份不挡这一笔（落角色桶，不编名字）
        return ""


def write_note(session_root: Path, role: str, text: str, *,
               sid: str | None = None, instance: str = "",
               store: Any = None, task_id: str = "") -> tuple[str, str]:
    """往草稿本追加一行。返回 `(路径, 问题)`；问题非空表示没写成。

    `store` / `task_id` 是产物归属的实例上下文（K1/K2）：有 store 时
    `artifacts.record` 按名册项出生号落 `instance_code`；直调面（测试 / 脚本）
    没有它们 ⇒ 那一格留空 + `instance_why`，不拿名册名或 task_id 顶。
    """
    label = _identity_label(role, instance)
    path = note_path(session_root, role, label)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"- [{stamp}] {text.strip()}\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
    except OSError as exc:
        return str(path), f"{type(exc).__name__}: {exc}"
    # ---- 产物归属（`ARTIFACTS.jsonl`）：草稿本文件也是内容产物，追加之后补登记。
    #
    # 登记失败不折成"便签没写成"（那一行已经在盘上），但必须回到 `problem` 里点名：
    # `_do_note` 把它读成 `ok=False` —— 于是"有便签、无归属"不会静默过去。
    # `sha256` 由 `artifacts.record` 从盘上现算（整份文件，不是刚追加那一行）。
    #
    # K1 / SH-01：`producer` 也按同一把尺 —— 有实例就是 `agent-<角色>-<实例>`，
    # 否则退回改前的角色名（读侧老值照认）。
    from . import artifacts as A
    from .identity import actor_for

    producer = actor_for(role, label) if label else str(role or "")
    _entry, _reg_problem = A.record_or_problem(
        session_root, path=f"{NOTES_DIR_NAME}/{path.name}",
        producer=producer, kind="note",
        task_id=str(task_id or ""), instance=str(label or ""),
        store=store,
        note="草稿本追加一行（agent_loop.write_note）")
    _p, problem = SS.append(session_root, {"kind": "agent_note", "role": role,
                                           "text": text.strip(), "path": str(path)},
                            sid=sid)
    if _reg_problem:
        problem = (_reg_problem + "；便签本身已追加到盘上"
                   + (f"；{problem}" if problem else ""))
    return str(path), problem


def notebook_digest(session_root: Path, role: str, limit: int = 6,
                    instance: str = "") -> str:
    """草稿本最近几条（进提示词，让"我上一步想过什么"不必靠记忆）。"""
    path = note_path(session_root, role, _identity_label(role, instance))
    if not path.is_file():
        return "（草稿本还是空的）"
    try:
        lines = [ln.rstrip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except OSError as exc:
        return f"（草稿本读不出来：{type(exc).__name__}: {exc}）"
    return "\n".join(lines[-limit:]) if lines else "（草稿本还是空的）"


def inbox_digest(session_root: Path, role: str, *, sid: str | None = None,
                 window: int | None = 8, parent_task_id: str = "",
                 parent_role: str = "") -> tuple[str, list[str], list[str]]:
    """收件箱摘要：`(文本, 这一轮新渲染出来、且还没投递的 id, 读会话时的问题)`。

    `parent_task_id` / `parent_role` 转给 :func:`read_messages`（公共频道的可见面，S6-a）：谁读就得以谁的身
    份读 —— 缺了这两格，公聊会按"老消息回退"那一档要么读不到、要么读成别人的（两种都是静默错）。

    第二个返回值是"渲染过的"而不是"全部未投递的"（`draft/83` §11 的 D75）：旧实现渲染 `messages[-8:]` 却把全
    部未投递的 id 交给调用方去 `mark_delivered` ⇒ 第 9 条及更早的留言既不进提示词、也不再是 fresh，永久静默
    丢失（真机：128 个会话 579 条留言里只有 8 条被标记读过）。现在两个集合只有一个来源：这里返回什么，调用方
    就标什么。未投递优先（时间升序，老的先读），装得下再补最近的已投递项当背景，装不下就在末尾写明"还有 K 条
    没渲染，下一步继续"；`window=None` = 不限窗口（`_hear` 那条路渲染多少就标多少）。
    """
    messages, problems = read_messages(session_root, role, sid=sid,
                                       parent_task_id=parent_task_id,
                                       parent_role=parent_role)
    if not messages:
        return "（没有收到留言）", [], problems
    fresh = [m for m in messages if not m.get("delivered")]
    delivered = [m for m in messages if m.get("delivered")]
    if window is None:
        pick = list(messages)
    else:
        n = max(1, int(window))
        room = n - len(fresh)
        pick = (list(fresh) + delivered[-room:]) if room > 0 else list(fresh[:n])
        pick = pick[:n]
    lines: list[str] = []
    for m in pick:
        mark = "" if m.get("delivered") else "（新）"
        lines.append(f"- {mark}[{m['msg_id']}] 来自 {m.get('from')}：{m.get('subject')} —— "
                     f"{_clip(m.get('body'), 300)}")
    backlog = len(fresh) - sum(1 for m in pick if not m.get("delivered"))
    if backlog > 0:
        # 积压必须是可读的事实：否则"读不完"与"没有新东西"在提示词里长得一模一样。
        lines.append(f"- （还有 {backlog} 条留言没渲染 —— 下一步继续读）")
    # 返回这一轮新渲染出来的、且还没投递的那些：已经投递过的那些当背景渲染，
    # 但它们已经标过了（重复标是幂等的，可把它们混进来会让"标记集合"这个读数变糊）。
    return "\n".join(lines), [str(m["msg_id"]) for m in pick if not m.get("delivered")], problems

def find_live_same_instance(store: Any, role: Any, instance_code: Any, *,
                            exclude_task_id: Any = "") -> dict[str, Any]:
    """这个实例码此刻在飞的那一趟（按实例级绝对编码认，不按名册名认）。

    ③ 的"有同实例活号就 reparent"那一支：实例码出生即定、跨 summon 不变，
    所以同一个 B1 换了台账号仍是同一个实例。终态行 / 别的实例 / 读不出码的
    行都不算。读不成 ⇒ 空字典（调用方按"没有活号"走转交父那一支，不猜）。
    """
    if store is None or not str(instance_code or "").strip():
        return {}
    want = str(instance_code).strip()
    try:
        from .conductor import UNFINISHED_STATUSES
        from . import identity as _ID

        rows = list(store.rows("tasks"))
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 没有可判的活号
        return {}
    alive: list[dict[str, Any]] = []
    for row in rows:
        tid = str(row.get("task_id") or "")
        if not tid or tid == str(exclude_task_id or ""):
            continue
        if str(row.get("kind") or ""):          # 板项不是"在飞的一趟"
            continue
        if str(row.get("status") or "") not in UNFINISHED_STATUSES:
            continue
        if str(row.get("role") or "") != str(role or ""):
            continue
        try:
            code = str(_ID.absolute_identity(
                store, str(role or ""), task_id=tid).get("code") or "")
        except Exception:  # noqa: BLE001 —— 这一行判不了 ⇒ 不算活号
            continue
        if code == want:
            alive.append(dict(row))
    if not alive:
        return {}
    alive.sort(key=lambda r: (str(r.get("started_at") or ""), str(r.get("task_id") or "")))
    return alive[-1]


def transfer_open_work_items(conductor: Any, *, role: Any, task_id: Any,
                             parent_task_id: Any = "",
                             instance_code: Any = "",
                             live_task_id: Any = "") -> dict[str, Any]:
    """把已收工任务名下未收口的 work 项转交出去（③ 的唯一实现）。

    ## 判据只有两个面

    - 收件人：同实例还有在飞的一趟 ⇒ 转给它（它才是还能改这份稿/办这件事的人）；
      没有 ⇒ 转给父（并给它开一条 message 点名这一项）；父也没有 ⇒ 留在板上
      （读数 `kept` 点名，不静默）。
    - 判据行：`parent_task_id == 我 ∧ expects == "work" ∧ item_state != "done"`。
      只转"要干活"的项；`ack` 类不转（那是收件人读完就完的通报）。

    ## 为什么转交不是作废

    `autoretire` 对 `expects=work` 一条都不许作废；转交只改归属（`item:reparent`
    留痕），项本身仍开着。原实例名下的未消项因此变 0（收工门按父计数），
    而义务没有消失 —— 它换了一个还能处置它的人。
    """
    out: dict[str, Any] = {"checked": True, "items": [], "transferred": [],
                           "kept": [], "target": "", "target_kind": "",
                           "message_item": "", "problems": [], "why": ""}
    tid = str(task_id or "")
    if conductor is None or not tid:
        out.update(checked=False,
                   why="没有 conductor / 台账号 ⇒ 读不到名下未消项（不是「没有」）")
        return out
    look = getattr(conductor, "open_items_of", None)
    if not callable(look):
        out.update(checked=False, why="这个 conductor 没有 `open_items_of` ⇒ 没查成")
        return out
    try:
        rows = [dict(r) for r in look(tid)]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out.update(checked=False, why=f"{type(exc).__name__}: {exc}")
        return out
    mine = [r for r in rows
            if str(r.get("parent_task_id") or "") == tid
            and str(r.get("expects") or "") == "work"
            and str(r.get("item_state") or "") != "done"]
    out["items"] = [str(r.get("task_id") or "") for r in mine]
    if not mine:
        out["why"] = "名下没有未收口的 work 项（没有要转交的）"
        return out
    target = str(live_task_id or "")
    kind = "same_instance" if target else ""
    if not target:
        live = find_live_same_instance(conductor.store, role, instance_code,
                                       exclude_task_id=tid)
        if live:
            target, kind = str(live.get("task_id") or ""), "same_instance"
    parent = str(parent_task_id or "")
    if not target and parent and parent != tid:
        target, kind = parent, "parent"
    if not target:
        out.update(kept=list(out["items"]),
                   why=("名下没有同实例活号、也没有父号 ⇒ 这些项留在板上"
                        "（上位会从树读数里看到；不是「已经转交」）"))
        return out
    out["target"], out["target_kind"] = target, kind
    for row in mine:
        iid = str(row.get("task_id") or "")
        text, problem = conductor.reparent_item(
            iid, to_task_id=target, by_task_id=tid,
            why=f"task_exit:{role}:{tid}")
        if problem:
            out["kept"].append(iid)
            out["problems"].append(f"{iid}：{problem}")
        else:
            out["transferred"].append(iid)
    if kind == "parent" and out["transferred"]:
        # 父那一支：转交之外还要发一条 message 点名这一项 —— 父的板面上"多了一条
        # 别人的活"不等于它知道"这是刚退场那一趟交回来的"。
        try:
            prow = conductor._task(target) or {}
            body = ("这些项原本挂在已收工的任务 " + tid + " 名下，收工时转交给你："
                    + "、".join(out["transferred"]))
            mid = conductor.open_item(
                kind="message", role=str(prow.get("role") or S.CONDUCTOR_ROLE),
                expects="ack", action="message",
                summary=f"退场转交：{len(out['transferred'])} 项来自 {tid}",
                called_by=str(role or ""), parent_task_id=target,
                depth=max(1, int(prow.get("depth") or 1)) + 1,
                input_key=f"exit-transfer@{tid}->{target}")
            conductor.set_item_detail(mid, body[:400])
            out["message_item"] = mid
        except Exception as exc:  # noqa: BLE001 —— 转交照旧，消息没开成要如实报
            out["problems"].append(f"转交消息没开成（{type(exc).__name__}: {exc}）")
    out["why"] = (f"转交 {len(out['transferred'])} 项到 {target}"
                  + ("（同实例活号）" if kind == "same_instance" else "（父）"))
    return out


def board_item_sort_key(row: Mapping[str, Any]) -> tuple[int, int, str, str]:
    """板摘要的排序键：有父的 work 项 → 有父的 ack → 无父的 work → 无父的 ack。

    2026-12-13（③ 同批）：老的键只有 `(started_at, task_id)`，而广播项的
    `started_at` 是空串 ⇒ 它们永远排在前面，把"挂在自己名下、要自己干的活"
    挤出 window=8（真机 `t-000242` 排第 64/65）。有父 = 有人点名"这件事归谁"，
    它比"角色广播"更该先被读到；同组内仍按老键，保持同一条时间序。
    """
    return (0 if str(row.get("parent_task_id") or "") else 1,
            0 if str(row.get("expects") or "") == "work" else 1,
            str(row.get("started_at") or ""),
            str(row.get("task_id") or ""))


def board_digest(conductor: Any, *, my_task_id: str,
                 window: int | None = 8, role: str = "",
                 instance: str = "") -> tuple[str, list[str], list[str]]:
    """板摘要（挂在我名下的工作项进上下文）：`(文本, 这一轮渲染出来的项 id, 问题)`。

    口径与 `inbox_digest` 同源（`draft/83` §11 的 D75）：渲染集合 = 标记集合 —— 返回什么 id 就 `mark_item_seen` 什么；
    "渲染 8 条却把全部未读标掉"同样会让第 9 项永久静默丢失。

    "渲染即 seen"（业主 A3=甲）：板项的"已投递"标记就是它自己的状态机 —— `queued`/`claimed` ⇒ 还没被谁读进任何一步；
    `seen` 由这一步写（`seen_by` = 我的台账号、`seen_step` = 第几步）；未 seen 的项才算"新"，渲染了就标 seen，标了才不
    再进下一轮的窗口。
    三态（不许把"没读成"折成"板上没事"）：没有 conductor / 没有台账号 / 读失败 —— 三种都返回一句带括号的问题并进第三个
    返回值（`run.notes`），最后一种绝不返回"（板上没有要你处理的事）"；`window=None` = 不限窗口（与 `inbox_digest` 的
    `_hear` 那一档同义）。
    """
    if conductor is None:
        return "（读不到工作项板：这一趟没有 conductor 句柄）", [], []
    if not str(my_task_id or ""):
        return "（这一趟还没落台账，读不到挂在你名下的项）", [], []
    look = getattr(conductor, "open_items_of", None)
    if not callable(look):
        return "（读不到工作项板：这个 conductor 没有 `open_items_of`）", [], []
    look_for = getattr(conductor, "open_items_for", None)
    try:
        rows = list(look(my_task_id))
        if callable(look_for) and (role or instance):
            extra = [dict(r) for r in look_for(role, instance)]
            have = {str(r.get("task_id") or "") for r in rows}
            rows.extend(r for r in extra if str(r.get("task_id") or "") not in have)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"板上没事"
        why = f"{type(exc).__name__}: {exc}"
        return f"（工作项板没读成：{why}）", [], [f"工作项板没读成：{why}"]
    if not rows:
        return "（板上没有要你处理的事）", [], []
    # 老的先读：按落行时间 + 编号（与 board_view 的排序同口径，免得两处读出两个顺序）
    # ---- 2026-12-13（③ 同批）：有父的 work 项排在广播项之前 --------------------
    #
    # 现场（`temp/retire-dirty/REPORT.md` §5 R4）：`t-000318` 的 `open_items_of`
    # 有 65 项，按 `(started_at="", task_id)` 排，`t-000242` 排第 64/65；前 63 条
    # 全是 `parent=None` 的角色广播项（11 条 `b-register@` + 52 条 `tier@`）⇒
    # window=8 起跑永远看不到那条"挂在自己名下、要自己干的活"。
    # 排序轴只加一条：有父（挂树上、有人点名"这件事归谁"）优先于无父广播；
    # 同一组内仍按老的 `(started_at, task_id)`，work 再优先于 ack。
    rows.sort(key=board_item_sort_key)
    n = len(rows) if window is None else max(1, int(window))
    pick = rows[:n]
    lines: list[str] = []
    for r in pick:
        fresh = str(r.get("item_state") or "") in ("queued", "claimed")
        mark = "（新）" if fresh else "（已读）"
        lines.append(f"- {mark}[{r['task_id']}] {r.get('kind')}"
                     f"·要{'一个回执' if str(r.get('expects') or '') == 'ack' else '一件活'}"
                     f" 来自 {r.get('called_by')}：{_clip_board_detail(r.get('detail'))}")
    backlog = len(rows) - len(pick)
    if backlog > 0:
        # 积压必须是可读的事实：否则"读不完"与"没有新东西"在提示词里长得一样。
        lines.append(f"- （还有 {backlog} 项没渲染 —— 下一步继续读）")
    return ("\n".join(lines),
            [str(r["task_id"]) for r in pick
             if str(r.get("item_state") or "") in ("queued", "claimed")],
            [])


# ---------------------------------------------------------------- 信箱（D-52）
#
# ## 它治的是哪一种病（一句话）
#
# 快照（这一趟是什么：谁派的、深度、台账号、名册）与流水（这期间到了什么：留言、
# 板项、V 的判决、计时器到点）此前被混在同一个落点上 —— `_opening_transcript` 的
# 九格。而那条消息只在跑起头渲染一次，于是流水被冻住：中途到达的一切读不到。
#
# ## 形态
#
# `mailbox_digest` 只读、只渲染（三态：读不成是"没查成"，不是"没有新东西"）；
# `AgentLoop._deliver_mailbox` 是唯一的投递点（每一次 `ask_step` 之前），投完把板项
# 推到 `seen`、把留言登记成已投递，并落一条 append-only 的 `agent_mailbox` 事件
# （以 item_id / msg_id 为键 ⇒ "投过没有"可复算；续跑按它重放那一段）。

#: 一次投递最多几条（板项与留言各算各自的上限）。其余按到达序留到下一次 ——
#: 一条不丢，且"还有 N 条没投"写在增量段末尾（否则"读不完"与"没新东西"同形）。
MAILBOX_LIMIT: int = 8

#: 「最近被撤销的项」那一格在渲染集（`AgentLoop._mailbox_rendered`）里的键前缀。
#:
#: 为什么键不是被撤项的 task_id：那一行此前作为"未消项"可能已经被渲染过了（它
#: 正是「我读过的、然后被撤了」这种最常见的情形）⇒ 用 task_id 当键会把最该提醒的
#: 那一条永久滤掉。这里用"被撤项的编号"另起一个键空间，与任何 task_id 都不会撞。
REVOKED_RECENT_KEY_PREFIX: str = "revoked-recent@"

#: 「这一拍读不成的说明」在渲染集（`AgentLoop._mailbox_rendered`）里的键前缀。
#:
#: 为什么它也要进渲染集（R10FIX-D1 的第三半）：会话文件里真有读不出来的行时，
#: `read_session` 每一拍都会把同一批说明交回来，而 `mailbox_digest` 此前把它们
#: 原样塞进 `run.notes` —— 真机 lp-ball-10 的顶趟因此把同一批 84 个坏行号重报了
#: 55 次（4589 条 note，`agent_run_end.notes` 9167 条）。"没查成"必须每拍都算
#: （`checked=False` 照旧），但同一句说明这一趟只让 M 看一次。
#:
#: 键里放整句说明：说明文本本身带行号（或行号范围），所以"另一批坏行"会得到
#: 另一个键、照常报出来 —— 去重的是重复，不是问题。
MAILBOX_PROBLEM_KEY_PREFIX: str = "mailbox-problem@"

#: 信箱投递事件的 `kind`（append-only 的审计面）。
#:
#: 为什么不复用 `agent_inbox`：那一条的键是 `delivered`（留言的 msg_id），投递登记的
#: 读者也按它算"留言读过没有"。板项的键是 `item_id`（`tasks` 表的 task_id），两套键
#: 混在一条事件里，"投过几条"就会把两种东西加在一起（而它们的消费语义不同：
#: 留言是投递登记，板项是状态机 queued → seen）。
MAILBOX_EVENT: str = "agent_mailbox"

#: 监控回合里放行的形状（D-53 的出口限定）。`note` 在列：它只写自己的台账，
#: 什么也不派；`final` 是收口。
MONITOR_TURN_SHAPES: frozenset[str] = frozenset({"tool", "summon", "summon_many",
                                                 "note", "final"})

#: 监控回合里放行的工具名（`tool` 那一档）。除 watch / guide 外，还有轮查 SOP 的
#: `conductor.patrol` / `conductor.patrol_verdict`（2026-12-20：O7 15:13 M 在监控回合
#: 被拒，轮查 SOP 第①步走不通；这两件是主控自己的监控/指导动作，不是开新研究方向）。
MONITOR_TURN_TOOLS: frozenset[str] = frozenset({
    "conductor.watch", "conductor.guide",
    "conductor.patrol", "conductor.patrol_verdict",
})


def monitor_actions_text(role: str) -> str:
    """监控回合这一回合里可用的动作（按角色渲染；提示词与拒信共用这一份）。

    为什么必须按角色：`conductor.watch` / `conductor.guide` 只在主控的工具面上
    （`MONITOR_TURN_TOOLS` 是这两件，而非 M 角色连一件都没有）。改前给十一个角色
    都写"只许 watch / guide / 补派 / 收口" ⇒ 非 M 读到两件它没有的工具，照做只会
    拿 `unknown_tool` / 越权拒绝。非 M 走得通的只有补派、收口、note 三类
    （`MONITOR_TURN_SHAPES` 里它们都在，且 `note` 只写自己的台账）。
    """
    if str(role) == S.CONDUCTOR_ROLE:
        return ("`conductor.watch`（看全树）/ `conductor.guide`（给指导）/ "
                "`conductor.patrol`（轮查全树）/ `conductor.patrol_verdict`（轮查结论）/ "
                "补派（`summon` 一个或 `summon_many` 一批）/ 收口（`final`）")
    return ("补派（`summon` 一个或 `summon_many` 一批）/ 收口（`final`）/ "
            "`note`（只写自己的台账）")


def monitor_exit_text(role: str) -> str:
    """监控回合的提示块末段：本回合是什么类型、这一回合能用什么、别的动作怎么走。

    2026-12-09（`monitor_turn_restricted` 20 条）：改前这一段只写"出口只许这几类"，
    从未有一句话把"本回合是监控回合"与"要别的动作先 final 再被派"同时写给模型 ——
    于是模型要撞一次拒信才知道。现在三件事写在同一句里：类型 / 可用动作 / 出路。

    FC-27：业主已批准（"之前没派的可以派"）；noai_gate 仍报 required_approvals=2，
    本次只满足 1/2（业主 1 名）。
    """
    return (f"本回合是监控回合：可用动作只有 {monitor_actions_text(role)}。"
            "要别的动作请先 `final` 收本回合、再被派 —— 监控回合不许开新的研究方向，"
            "也不许拿它做研究。")


def monitor_redo_text(role: str, rejected: str) -> str:
    """拒信末段：本回合可用哪几类、被拒的那一件怎么走（先 finish 再被派）。

    为什么必须写这一句：`monitor_turn_restricted` 闸的是"这一回合的类型"，不是
    "这个动作永远不许做"。只写"只许 watch / guide / 补派 / final"会让模型在监控回合里
    换着名字试别的动作（20 条拒信里多数是这种）；唯一正路是发 `final` 收掉本回合，
    让派它的那一方在普通回合里重新派这一件。
    """
    return (f"本回合可用：{monitor_actions_text(role)}；若你需要 {rejected}，"
            "先 finish 再被派 —— 即先发 `final` 收本回合，让 M 把这件重新派给你。")

#: 出口限定连拒几次之后放开（安全阀；理由见 `AgentLoop._monitor_refusal`）。
MONITOR_REFUSAL_LIMIT: int = 3

#: 挂机那一支的会话事件 `kind`（append-only；续跑重建不读它 —— `resume_messages` 只认
#: `agent_step` 与 `MAILBOX_EVENT`，于是这条事件不改变"重建 == 当时那一份"）。
PARK_EVENT: str = "agent_park"


#: 挂机 / 唤醒 / 到点三类事件里"读得懂"的那几格（2026-11-23 C1FIX-TIME）。
#:
#: 为什么收进 `payload`：Web UI 的逐条事件读模型（`webui/readers._event_row` 的
#: `_EVENT_FIELDS`）只放行一张白名单，`payload` 是其中唯一自由形状的字典。这三类事件
#: 此前把读数摊在顶层，于是事件面板上它们只剩 `kind` / `ts` / `role` —— "谁在等、
#: 等多久、为什么"从那一面读不出来。这一份只是多一个投影：判定、事件序、既有顶层键
#: 一个都不动（`resume_messages` 也不读这三类事件）。
EVENT_PAYLOAD_FIELDS: tuple[str, ...] = ("reason", "waiting_on", "waited_sec",
                                         "trigger", "timer_id")

#: 一条计时器读数里最该被人读到的几格（够回答"等谁 / 等多久 / 为什么"）。
_TIMER_READING_KEYS: tuple[str, ...] = ("timer_id", "wait_for", "purpose", "waiting_on_text",
                                        "waited_sec", "parked_sec", "triggered_by",
                                        "woke_reason")


def _payload_timer_rows(rows: Any, *, limit: int = 8) -> list[dict[str, Any]]:
    """把一串计时器读数压成事件 payload 里那几格（空值的键不写，免得"没读到"像"是空"）。

    长文本（`purpose` / `reason` / `waiting_on_text`）截到 200 字：事件是给人读的投影，
    完整原文仍在顶层与时钟簿记里 —— payload 不该把一份 3000 字的派活原话抄第二遍。
    """
    out: list[dict[str, Any]] = []
    for row in (rows or ()):
        if not isinstance(row, Mapping):
            continue
        cell: dict[str, Any] = {}
        for key in _TIMER_READING_KEYS:
            value = row.get(key)
            if value in (None, ""):
                continue
            cell[key] = (str(value)[:200] if key in ("purpose", "reason",
                                                     "waiting_on_text") else value)
        if cell:
            out.append(cell)
        if len(out) >= int(limit):
            break
    return out


def _park_event_payload(*, decision: str, reason: str, woke_reason: str,
                        waited_sec: float, waiters: Any, timers: Any) -> dict[str, Any]:
    """`agent_park` 那一拍的 payload：谁在等、等了多久、为什么、哪条计时器。

    `waiters` 收挂机读数（`run.park["waiters"]` 的富行）；`timers` 收这一拍读到的
    待发计时器（`out["timers"]`）。两串都缺时 payload 里仍有 `trigger` / `reason` /
    `waited_sec` 三格 —— 不许折成空字典（那是"没有读数"，不是"没在等"）。
    """
    waiting = _payload_timer_rows(waiters)
    pending = _payload_timer_rows(timers)
    parked = [float(r.get("parked_sec") or 0.0) for r in waiting]
    timer_id = ""
    if waiting:
        timer_id = str(waiting[0].get("timer_id") or "")
    elif pending:
        timer_id = str(pending[0].get("timer_id") or "")
    return {
        "trigger": str(woke_reason or decision or ""),
        "decision": str(decision or ""),
        "reason": str(reason or "")[:400],
        "waiting_on": waiting,
        "waited_sec": round(float(waited_sec or 0.0), 3),
        "timer_id": timer_id,
        "parked_sec": round(max(parked) if parked else 0.0, 3),
        "timers": pending,
    }


def _wake_event_payload(events: Any) -> dict[str, Any]:
    """`agent_wake` 的 payload：哪几条唤醒（`wake_id` / `timer_id`）、等谁、等了多久、为什么。"""
    rows = [r for r in (events or ()) if isinstance(r, Mapping)]
    waited = [float(r.get("waited_sec") or 0.0) for r in rows]
    return {
        "trigger": "wake",
        "wake_ids": [str(r.get("wake_id") or "") for r in rows if str(r.get("wake_id") or "")],
        "timer_id": next((str(r.get("timer_id") or "") for r in rows
                          if str(r.get("timer_id") or "")), ""),
        "timer_ids": [str(r.get("timer_id") or "") for r in rows
                      if str(r.get("timer_id") or "")],
        "waiting_on": [str(r.get("wait_for") or "") for r in rows
                       if str(r.get("wait_for") or "")],
        # 时钟侧的既有取值：`"inbox"` = 收件箱来信打掉兜底表（`_knock_lifeline`），
        # `"target_event"` / `"deadline"` 一类 = 到点判定。唤醒标记消费后就不在盘上了，
        # 这一格让"被什么叫醒的"事后还能从会话事件里复算（含 Web UI 的面板）。
        "triggered_by": [str(r.get("triggered_by") or "") for r in rows
                         if str(r.get("triggered_by") or "")],
        "waited_sec": round(max(waited) if waited else 0.0, 3),
        "reasons": [str(r.get("purpose") or r.get("reason") or r.get("message") or "")[:200]
                    for r in rows],
        "mailbox_item_ids": [str(r.get("mailbox_item_id") or "") for r in rows
                             if str(r.get("mailbox_item_id") or "")],
    }


def _clock_event_payload(fired: Any, deferred: Any, errors: Any) -> dict[str, Any]:
    """`agent_clock` 的 payload：这一拍推响了哪几条表、等谁、等了多久、为什么。"""
    rows = [r for r in (fired or ()) if isinstance(r, Mapping)]
    waited = [float(r.get("waited_sec") or 0.0) for r in rows]
    return {
        "trigger": "timer_due",
        "timer_id": next((str(r.get("timer_id") or "") for r in rows
                          if str(r.get("timer_id") or "")), ""),
        "timer_ids": [str(r.get("timer_id") or "") for r in rows
                      if str(r.get("timer_id") or "")],
        "waiting_on": [str(r.get("wait_for") or "") for r in rows
                       if str(r.get("wait_for") or "")],
        "waited_sec": round(max(waited) if waited else 0.0, 3),
        "reasons": [str(r.get("purpose") or r.get("reason") or r.get("message") or "")[:200]
                    for r in rows],
        "fired_count": len(rows),
        "deferred_count": len(list(deferred or ())),
        "error_count": len(list(errors or ())),
    }


#: 挂机的一拍最多睡多久（秒）。第一拍取 `PARK_SLICE_MIN_SEC`，之后翻倍到本上界。
#:
#: 为什么要有上下界：下界 0.5 秒让"事件唤醒"（子代理发来一条留言）不会因为父代理正
#: 睡在一个长拍里而晚到整整一拍；上界 300 秒与 `CHILD_RETURN_WAIT_SEC` 同一档。
#: 停机开关不靠这一格被看到：这一拍内部还会切成不超过 `PARK_STOP_POLL_SEC` 的小片，
#: 每片之后读一次开关（Q21，见那一条的说明）。这不是轮询：每一片都记进主时钟的
#: 等待账（`kind="park"`），期间不调模型、不落回合。
PARK_SLICE_MIN_SEC: float = 0.5
PARK_SLICE_MAX_SEC: float = 300.0

#: 「等谁」的唤醒连着几拍都没有可做的事 ⇒ 受控收口（不再一拍接一拍地空转）。
#:
#: 现场（2026-12-09，真机 `projects/my-research-1`）：19:21 的 M（pid 25744）卡在唤醒趟，
#: CPU 800 秒、5 分钟没有读写，却一直占着 `loop_already_running` 那把循环锁；停掉它才能
#: 起下一趟 M。唤醒的内容已经进了上下文，第三支按设计"这一拍不调模型、下一拍再问"；
#: 但如果盘上一直有新的"等谁"唤醒、而每一步都无事可做，这一支就一拍接一拍地跳过模型、
#: 既不出结果也不上锁的出口。三拍是个小上限：第一拍按原口径跳过模型，第二、三拍仍给
#: 盘上的新事实一个机会；第三拍仍然无事可做 ⇒ 以 `final` 受控收口（不是挂机、不是交差）。
#:
#: 为什么不是"第一拍就收口"：`tests/test_park_is_a_real_stop.py` 的第 4 条钉的是
#: "被叫醒那一拍不调模型、下一拍照常问" —— 第一拍就收口会把那条口径改掉。上限只落在
#: "连续三拍都没有可做的事"这个更窄的形态上。
IDLE_WAKE_LIMIT: int = 3

#: 「空场」连着几拍 ⇒ 受控收口（与 `IDLE_WAKE_LIMIT` 同族，2026-12-11 审计 §5-3）。
#:
#: 现场：`_park_gate` 的五支没有一支覆盖"零计时器 + 零 wait_any 意图 + 零待办"：
#: ① 要 wait_any+计时器、② 要 wait_any、③ 要"等谁"的唤醒、④ 要 parked、
#: ⑤ 是"有活" ⇒ 落到"照常问模型"；而 `max_steps` 不是硬闸。于是 M 空转时
#: 一拍接一拍烧模型调用，只有 `no_progress_limit` / 拒绝连击收尾。
#:
#: 收口不是"交差"（无事可做不等于这件事做完了）、不是"挂机"（那会把循环锁继续
#: 吃在等下一拍上），而是与 ③ 的空闲唤醒同一档：以 `final` 收口，`run_role` 的
#: 收行闭包把顶趟那一行写成终态。取 3 与 `IDLE_WAKE_LIMIT` 同值：第一拍仍给盘上
#: 的新事实一个机会，第三拍仍然什么都没有才收口。
#:
#: 2026-12-11 收窄：只有上一拍形状是 `note` 时这一支才计数（见
#: `_empty_scene_reading`）。旧口径"只排除 invalid/final/ask_user"把正常动作拍
#: 也数成空场，全量实测截断了 48 条运行（C10 的 M 没走到 `conductor.closing` 就
#: 被收成 `final`）—— 那比"多烧几拍模型调用"更坏，所以宁可由
#: `no_progress_limit` / 拒绝连击去收动作连击，这一支只收"自言自语"。
EMPTY_SCENE_LIMIT: int = 3

#: 挂机期间多久看一次停机开关（秒）：这一拍里每一片的上限，也是"叫停之后这一趟多久
#: 收工"那个数的来源（Q21，2026-10-26）。
#:
#: 为什么要有这一格：改前 `_park_slice` 只睡一次，片长按上面的退避翻倍到 300 秒；
#: 而停机判定 `_stop_applies` 只在循环头被 `_user_stop_reason` 调一次。于是开关落在
#: 300 秒那一片里时，这一趟要睡满才可能看到它（探针 `agentflow/temp/_q21_probe.py` 的改前读数：
#: 开关之后又睡了 300.0 秒）；更糟的形态是开关投在模型调用的回调里 —— 挂机不调模型，
#: 开关永不出现，空转到 CI 超时（`tests/test_timers_and_handoff_semantics.py` 那一段
#: 注释记过那一次）。业主的口径是"叫停 5 秒内这一趟收工"。现在把等待切成不超过本值的
#: 小片，片后即读：命中就当场退出这一片，由下一拍的循环头走既有的收尾
#: （`stop_reason` 仍是 `stop_file` / `force_stop` 那两档，不新造）。
#:
#: 为什么是 5 秒：它与 `CHILD_EXIT_DRAIN_SEC` 同一档（收工时等孩子也是这么久），
#: 比它短只是更频繁地读一个文件（`stopctl.read_stop`：一次存在性检查 + 一次 JSON 读），
#: 比它长就破了业主那个 5 秒的数。这一格只改"多久读一次"，不改退避：每一拍的睡眠总量
#: 仍是上面那条退避算出来的（0.5, 1, 2, 4, 8, ...），片只是它的细分。
PARK_STOP_POLL_SEC: float = 5.0

#: 挂机判据里「研究未尽」那一档的会话事件 `kind`（受控告警；append-only）。
#:
#: 它回答的是"同一个读数连续挡了 N 拍、框架凭什么不再挡"——没有这一条，那一步
#: 在盘上只剩一句 `run.notes`，而人看不出"到底是谁把挂机放开的"。
RESEARCH_STALL_EVENT: str = "agent_research_stalled"

#: 「研究未尽」连续挡几次挂机之后报一次受控告警、并放开挂机（不许无限空转）。
#:
#: 判据：`agentflow.researchpending.pending_reading` 的 `pending=true` ⇒ 这一拍不许 park，
#: 必须把 `next_action` 排给模型。而"M 就是不排、读数也不变"是真实存在的形态
#: （模型连着说"我再看看"），所以同一 `fingerprint` 连续挡到本值就报一次告警并放开
#: 这一档的挡 —— 之后按既有挂机口径走（20 分钟轮查照旧），直到读数变化再重新挡。
#: 为什么是 3：与 `dead_loop_nudge` 同一档（"已经重复到不像在办事了"的最低门槛），
#: 而"报一次"必须真的只有一次（按 `fingerprint` 记账，同一读数只发一条事件）。
RESEARCH_STALL_LIMIT: int = 3

#: 可抢占派活（D-64）：派完在"这一步"里最多等多久（秒）。
#:
#: 真机读数（sylow3 只读复算）说这个数不能是"无上限"：M（t-000001）第 5 步的
#: `summon_many` 从 17:34:25 一直阻塞到 19:06:48（92 分钟），那期间父代理一步都
#: 没有，于是"下一次 ask_step 之前的投递"结构上不可能发生（t-000031 的通报迟到
#: 20m28s）。也不能是 0：`summon` 的既有契约是"返回值里有孩子的结果"，秒级的孩子
#: 必须照旧在同一个步里回来（`tests/test_d_summons_c_and_c_reports_back.py`）。
#:
#: 取的 180 秒是两个方向的折中，两边都有读数撑着：
#:   · 上界：真机那次是 92 分钟 ⇒ 180 秒把"零回合 92 分钟"改成"最迟 3 分钟一次回合"；
#:   · 下界：`tests/test_agent_loop.py` 那种"嵌套循环当孩子"的夹具在机器被压满时
#:     实测要 20 秒级；短于这个数会让"孩子还没回来"变成一个与机器快慢有关的抖动
#:     （那类判据本该只在真·长任务上红）。
CHILD_STEP_WAIT_SEC: float = 180.0

#: 可抢占派活（D-64）：返场点上最多等多久（秒）——"定期返场"的那个周期。
#:
#: 父代理还有子在跑时，每一次被问之前先等"有孩子回来 / 有时钟唤醒到点"。
#: 取的参考是 D-53 那条业主口径「每 10 分钟看一次全树」的一半：孩子一回来就立刻
#: 返场（那是生产性的回合），什么都没有时最迟 5 分钟返场一次（那是"定期"）。
#: 为什么不能是 0：还有子在跑又没有任何新事实时，立刻问模型只会买到一句
#: "我还在等"；而循环的步数没有硬闸（裁定 12-K），那是无限烧钱。
#: Q33（2026-10-26）：这一条只对"不欠返场"的拍成立。派活之后那一拍欠模型一个回合，
#: 它不等（`_should_wait_for_children` 只读返场判据）—— 否则业主口径的"派完立刻给
#: 一个回合"实际是"派完最多等 5 分钟再问"。
CHILD_RETURN_WAIT_SEC: float = 300.0

#: 收工时还在跑的孩子最多再等多久（秒）。到点就如实留痕、不再等 ——
#: 一次收工不该被一个后台 handler 拖成"这条命令不返回"。
CHILD_EXIT_DRAIN_SEC: float = 5.0

#: 退场时对"还在跑的子"做受控处置的窗口（秒）：先切那一支的取消信号，再最多等这么久。
#:
#: 为什么必须在写 `cut_off_by_parent` 之前先切信号（2026-12-11 审计 §5-2）：
#: 改前退场结算只写台账、不碰执行 ⇒ 台账说"被父掐断"，子线程继续跑完自己那一趟、
#: 继续花钱；而它的终态由父先占了（`finish` 幂等先到先得），后续花销要靠
#: "迟到终态"那条路才写得回 `tasks.tokens`。给一个有限窗口既能把它停住，
#: 又不会把父的收工拖成一个后台 handler。
CHILD_EXIT_CANCEL_SEC: float = 0.5

#: 可抢占派活的开关（D-64）。`False` = 退回改前"派完等全部完成"的旧拼法。
#:
#: 为什么留一个开关而不是无条件打开：这是"反真空"判据的挂点
#: （`tests/test_summon_is_preemptible.py` 的 d 条：把它打桩成 False ⇒ a/b 两条必红）。
#: 没有这一格，"父代理拿到了回合"可能只是被别的东西满足的 —— 那样的判据什么都没钉住。
PREEMPTIBLE_DISPATCH: bool = True


def _takes_kwarg(fn: Any, name: str) -> bool:
    """`fn` 收不收名为 `name` 的关键字（签名里带可变关键字形参也算收）。

    为什么要探这一下：D-64 的开关是给 `Conductor.run_plan` 加的一个关键字
    （`preemptible=`），而一批判据与外部调用点把它换成了替身
    （`def run_plan(calls, token=None)`）。硬传那个关键字对替身是 TypeError，
    而那种红的形状与"可抢占坏了"一样 —— 探签名把两者分开，替身走它自己那一套。
    """
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    if name in params:
        return True
    return any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())


def _patched_on_instance(obj: Any, name: str) -> bool:
    """`obj` 上的 `name` 是不是被换成了实例属性（替身）。

    为什么这一格是"可抢占要不要让路"的判据：一批判据用
    `monkeypatch.setattr(cond, "summon", 替身)` 把派活那一层换掉，为的是只量
    名册登记或父编号。可抢占走的是另一条入口（`summon_preemptible` /
    `run_plan(preemptible=True)`），硬接上去就等于绕开它换掉的那一个 —— 那种红
    看起来像"可抢占把别的判据弄坏了"，实际是"绕开了替身"。
    所以：调用方显式换掉过 ⇒ 走它给的那一个（阻塞版），一行都不抢。
    """
    return name in getattr(obj, "__dict__", {})


def _child_record_done(rec: Mapping[str, Any]) -> bool:
    """这一笔挂账是不是"全落定了"（⇒ 可以从返场清单上摘掉）。"""
    handle = rec.get("handle")
    if handle is None:
        return True
    if str(rec.get("kind") or "") == "summon_many":
        done = getattr(handle, "done", None)
        return bool(done()) if callable(done) else True
    done = getattr(handle, "done", None)
    return bool(done()) if callable(done) else True

#: 板项渲染成提示词里那一行的顺序口径 —— 与 `board_digest` 同一条（到达序 =
#: 落行时间 + 编号）。两处都按这个键排，免得同一批项读出两个顺序。
def _board_item_line(row: Mapping[str, Any]) -> str:
    """一条板项在提示词里的那一行（`board_digest` 与信箱共用同一句话）。"""
    return (f"- （新）[{row['task_id']}] {row.get('kind')}"
            f"·要{'一个回执' if str(row.get('expects') or '') == 'ack' else '一件活'}"
            f" 来自 {row.get('called_by')}：{_clip_board_detail(row.get('detail'))}")


def _revoked_recent_key(entry: Mapping[str, Any]) -> str:
    """「最近被撤销」一条在渲染集里的键（见 `REVOKED_RECENT_KEY_PREFIX` 的说明）。"""
    return REVOKED_RECENT_KEY_PREFIX + str(entry.get("item_id") or "")


def _revoked_recent_line(entry: Mapping[str, Any]) -> str:
    """一条「最近被撤销」在提示词里的那一行（收件人读得懂的句子，不是台账原文）。

    念全四格：被撤的编号 / 谁撤的 / 理由 / 何时；`summary` 是那一行原来的摘要
    （摘要与 `conductor._board_item_summary` 同一个读口，不从通知行来）。
    """
    at = str(entry.get("at") or "")
    when = f"，{at}" if at else ""
    return (f"- [{entry.get('item_id')}] 已被 {entry.get('by')} 撤销"
            f"（理由：{entry.get('reason') or '（没写）'}{when}）："
            f"{_clip_board_detail(entry.get('summary'))} —— 你不需要再处理它")


def mailbox_digest(conductor: Any, session_root: Path | str, role: str, *,
                   my_task_id: str, sid: str | None = None,
                   parent_task_id: str = "", parent_role: str = "",
                   limit: int = MAILBOX_LIMIT,
                   rendered: Sequence[str] = (),
                   instance: str = "") -> dict[str, Any]:
    """投给我、还没读过的那一批：`{checked, text, item_ids, msg_ids, problems,
    problem_ids, problems_repeated, backlog, reason, items, revoked_recent,
    revoked_ids}`。

    `problems` 是这一拍要报出去的那几条（已经被前面某一拍报过的不在其中，
    见 `MAILBOX_PROBLEM_KEY_PREFIX`）；`problem_ids` 是它们的渲染键（投递点把它并进
    `AgentLoop._mailbox_rendered`）；`problems_repeated` 是这一拍被折掉的重复条数
    （读数：去重不是"没问题"）。

    ## 「最近被撤销的项」为什么在这里

    撤销不落新行：留痕写在被撤那一行自己的 `inputs` 里
    （`revoke:expired:by=…:owner=…:from=…:to=done:at=…:reason=…`），
    `void_items` 返回的 `notified` 只带 `carrier="revoked_recent@<收件人>"`
    （`notice_id` 那一格已摘掉）。`open_items_of` 按定义看不见已撤项 ⇒
    收件人的板面摘要里永远没有「我名下那条被撤了」。而
    `conductor.board` / `conductor.patrol` 都是 M 才拿得到的工具（收件人调不到），
    所以这一格只能挂在收件人那一侧的投递点上：这就是本函数。
    它另起一段、另开一格 `revoked_recent`（`{item_id, by, reason, at, summary}`，
    判据在 `conductor.revoked_recent_of`），不进任何 open 计数。没有撤项时
    那一段连标题都不出现（`revoked_recent` 是空表），逐字见判据 c。它只念最近
    N 条（`conductor.REVOKED_RECENT_LIMIT`，缺省 5）；更早的去台账看。

    ## 只认 `item_state == "queued"`

    板项的状态机是 `queued → claimed → seen → done`（`schema.ITEM_STATES`）。
    `claimed` 是"某个实例接手了"、`seen` 是"已经读进过某一步的提示词"——
    对"该不该再投一次"这个问题，只有 `queued` 的答案是"该"。把 `seen` 折进来会让
    同一条通报每一步都重投一遍（模型会以为它又来了）；把 `claimed` 折进来会让
    一个已经有人在处理的项被念两次。

    两层去重，各管一件事（判据第 2 条把这条写死：只靠状态机那一层，
    超上限时队头被下一步重投、队尾永远轮不到）：

    - `rendered`：这一趟已经渲染进过提示词的 id（`AgentLoop._mailbox_rendered`），
      管"这一趟还要不要再渲染它"；
    - `item_state == queued`：状态机，管"跨趟还要不要再投它"（`seen` = 已经承认过）。

    两层都是必要的：承认送达是推迟的（要等"模型真的被问过一次"），而渲染是立刻的 ⇒
    只靠状态机，一次装不下的积压会在下一步被同一批队头项重新占满。

    ## 三态（不许折平）

    - `checked=True` + `text=""`：查过了，这一趟没有新东西；
    - `checked=False` + `problems`：没查成（没有 conductor / 没有台账号 / 读失败）
      —— 此时 `text` 里是一句带括号的说明，不是"板上没事"。

    上限 `limit`：板项与留言各取前 `limit` 条（到达序），其余的条数进 `backlog`，
    并写成增量段末尾那句"还有 N 条没投"。
    """
    got: dict[str, Any] = {"checked": True, "text": "", "item_ids": [], "msg_ids": [],
                           "problems": [], "backlog": 0, "reason": "",
                           "items": [], "revoked_recent": [], "revoked_ids": []}
    n = max(1, int(limit))
    already = {str(x) for x in (rendered or ())}
    blocks: list[str] = []

    # ---- ① 板项（收件人 = 我，状态 = queued）
    if conductor is None:
        got["checked"] = False
        got["reason"] = "这一趟没有 conductor 句柄 ⇒ 读不到板项"
        got["problems"].append("信箱读不到板项：这一趟没有 conductor 句柄")
    elif not str(my_task_id or ""):
        got["checked"] = False
        got["reason"] = "这一趟还没有台账号 ⇒ 读不到发给你的板项"
        got["problems"].append("信箱读不到板项：这一趟没有台账号（尚未落台账）")
    else:
        look = getattr(conductor, "open_items_of", None)
        if not callable(look):
            got["checked"] = False
            got["reason"] = "这个 conductor 没有 `open_items_of` ⇒ 读不到板项"
            got["problems"].append("信箱读不到板项：conductor 没有 `open_items_of`")
        else:
            try:
                rows = list(look(my_task_id))
            except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
                why = f"{type(exc).__name__}: {exc}"
                got["checked"] = False
                got["reason"] = f"工作项板没读成：{why}"
                got["problems"].append(f"信箱读不到板项：{why}")
            else:
                # K9：除了「挂在我名下」的项，还要读「地址是投给我的」那一格 ——
                # 一个实例不在飞时落下的义务挂在它的实例地址上（行上 `instance`），
                # 不挂在任何台账号名下；只按 `open_items_of` 读会让它永远没人收。
                look_for = getattr(conductor, "open_items_for", None)
                if callable(look_for) and str(instance or ""):
                    try:
                        extra = [dict(r) for r in look_for(role, str(instance))]
                    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
                        got["checked"] = False
                        got["problems"].append(
                            f"信箱读不到「投给我的项」：{type(exc).__name__}: {exc}")
                        extra = []
                    have = {str(r.get("task_id") or "") for r in rows}
                    rows.extend(r for r in extra
                                if str(r.get("task_id") or "") not in have)
                queued = [dict(r) for r in rows
                          if str(r.get("item_state") or "") == "queued"
                          and str(r.get("task_id") or "") not in already]
                queued.sort(key=lambda r: (str(r.get("started_at") or ""),
                                           str(r.get("task_id") or "")))
                pick = queued[:n]
                got["backlog"] = max(0, len(queued) - len(pick))
                got["item_ids"] = [str(r.get("task_id") or "") for r in pick]
                got["items"] = pick
                if pick:
                    blocks.append("【新到的板项】（发给你的、还没读过的）\n"
                                  + "\n".join(_board_item_line(r) for r in pick))
                if got["backlog"]:
                    blocks.append(f"- （还有 {got['backlog']} 项没渲染 —— 下一次投递继续）")
        # ---- ①b 「最近被撤销的项」----
        # 为什么落在这一层、为什么不进 open 计数，见本函数 docstring 同名那一节；
        # 这里只有一件事：读口是 `revoked_recent_of`，渲染键是 `REVOKED_RECENT_KEY_PREFIX`。
        look_revoked = getattr(conductor, "revoked_recent_of", None)
        if not callable(look_revoked):
            got["checked"] = False
            got["problems"].append(
                "信箱读不到「最近被撤销的项」：这个 conductor 没有 `revoked_recent_of`")
        else:
            try:
                recent = [dict(r) for r in look_revoked(my_task_id)]
            except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
                got["checked"] = False
                got["problems"].append(
                    f"信箱读不到「最近被撤销的项」：{type(exc).__name__}: {exc}")
            else:
                # 渲染集合 = 投递集合：这一格没有状态机（被撤的行已经是 done），
                # 去重只有渲染集这一层，键用 `REVOKED_RECENT_KEY_PREFIX` + 板项编号
                # （不与任何 task_id 撞名）。`revoked_recent_of` 只回最近 N 条
                # （`conductor.REVOKED_RECENT_LIMIT`）—— 更早的是台账里的历史，不再念。
                fresh_revoked = [r for r in recent
                                 if _revoked_recent_key(r) not in already]
                pick_revoked = fresh_revoked[:n]
                got["revoked_recent"] = pick_revoked
                got["revoked_ids"] = [_revoked_recent_key(r) for r in pick_revoked]
                if pick_revoked:
                    blocks.append(
                        "【最近被撤销的项】（这些项不欠你任何动作 —— 不需要再处理；"
                        "只是告诉你它们已不在你名下）\n"
                        + "\n".join(_revoked_recent_line(r) for r in pick_revoked))

    # ---- ② 留言（`agent_inbox` 那条通道的未投递项）
    try:
        msg_text, fresh, msg_problems = inbox_digest(
            Path(session_root), role, sid=sid, window=n,
            parent_task_id=parent_task_id, parent_role=parent_role)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        msg_text, fresh, msg_problems = "", [], [f"收件箱没读成：{type(exc).__name__}: {exc}"]
    fresh = [str(x) for x in fresh if str(x) not in already]
    if msg_problems:
        got["checked"] = False
        got["problems"].extend(f"信箱读不到留言：{p}" for p in msg_problems)
        got["reason"] = got["reason"] or "；".join(str(p) for p in msg_problems)
    if fresh:
        got["msg_ids"] = fresh
        blocks.append("【新到的留言】\n" + msg_text)

    if blocks:
        got["text"] = ("【信箱】这一段是本次投递的增量（不是这一趟的开场快照；"
                       "开场那一段只放这一趟的事实，流水在这里现念）：\n\n"
                       + "\n\n".join(blocks))
    # ---- 「读不成」这一趟只让 M 看一次（R10FIX-D1 的第三半，理由见
    # `MAILBOX_PROBLEM_KEY_PREFIX`）。`checked` / `reason` 照旧每拍都算：这里只
    # 折"重报"，不折"没查成"。`problem_ids` 交给投递点并进渲染集（它是这一趟的
    # "已经让 M 看过哪几句"），下一个 `mailbox_digest` 就按同一份集合滤。
    fresh_problems = [p for p in got["problems"]
                      if f"{MAILBOX_PROBLEM_KEY_PREFIX}{p}" not in already]
    got["problem_ids"] = [f"{MAILBOX_PROBLEM_KEY_PREFIX}{p}" for p in fresh_problems]
    got["problems_repeated"] = len(got["problems"]) - len(fresh_problems)
    got["problems"] = fresh_problems
    return got


def record_mailbox_delivery(session_root: Path | str, role: str, *, step: int,
                            shape: str, text: str, item_ids: Sequence[str] = (),
                            msg_ids: Sequence[str] = (), wake_ids: Sequence[str] = (),
                            revoked_ids: Sequence[str] = (),
                            task_id: str = "", sid: str | None = None) -> str:
    """落一条 append-only 的投递事件；返回问题串（空 = 落成了）。

    `shape` 两档（续跑重放按它分叉，别把两档折平）：

    - `"turn"`：投递点落在一次 `ask_step` 之前 ⇒ 它是一条独立的 user 消息，
      续跑要按事件序把这条消息原样重放回序列里（`rebuilt == run.messages` 靠它）；
    - `"step_tail"`：投递落在某一步执行之后（`Agent.p._hear` 那条耳朵）⇒ 那段文字
      在这条步的 tool 结果里，续跑不再另加消息（另加会让重建的那一段多一条）。

    `item_ids` / `msg_ids` / `wake_ids` / `revoked_ids` 是这一条事件的键：
    `agent_mailbox` 事件因此可以按编号复算"这一条投过没有"，而不用相信任何内存状态。
    `revoked_ids` 是「最近被撤销的项」那一格的键（形如 `revoked-recent@t-000123`）：
    那一格没有状态机可推进（被撤的行已经是 done），投递记录是它跨趟可复算的唯一落点。
    """
    return SS.append(Path(session_root), {
        "kind": MAILBOX_EVENT, "role": str(role), "task_id": str(task_id or ""),
        "step": int(step), "shape": str(shape), "text": str(text),
        "item_ids": [str(x) for x in (item_ids or ())],
        "msg_ids": [str(x) for x in (msg_ids or ())],
        "wake_ids": [str(x) for x in (wake_ids or ())],
        "revoked_ids": [str(x) for x in (revoked_ids or ())],
        "at": S.now_iso(),
    }, sid=sid)[1]


# ---------------------------------------------------------------- 时钟唤醒（D-53 的读口）
#
# `clock.py` 把落点与读口都做好了（`read_wakes` / `pending_wakes` / `consume_wakes`），
# 但它的读口径是"按收件人台账号"。而这一层有两个读者：正在跑的循环手上有台账号
# （按编号读），`autonomy` 的轮边界上没有（每一轮 `run_role` 都会新开一行台账号）
# ⇒ 那里只能按角色读。两个口径都在这一处实现，别在调用方各写一份过滤。

def pending_clock_wakes(workspace: str | Path, *, role: str = "",
                        task_id: str = "") -> dict[str, Any]:
    """读"等我消费"的时钟唤醒标记；三态：`checked=False` 是"没查成"。

    过滤口径：给了 `task_id` 就按编号（正在跑的循环用这一档）；否则按 `role`
    （`autonomy` 的轮边界用这一档 —— 每一轮都会新开一行台账号，上一轮的编号已经
    不是这一轮的，"按编号读"在那里必然读到空）。两样都不给 = 全部（判据用）。
    """
    got = CLK.read_wakes(workspace)
    if not got.get("checked"):
        return {"checked": False, "events": [], "count": 0,
                "reason": str(got.get("reason") or "唤醒标记没读成"),
                "role": str(role or ""), "task_id": str(task_id or "")}
    events = [dict(e) for e in (got.get("events") or []) if isinstance(e, Mapping)]
    if str(task_id or ""):
        want = str(task_id)
        events = [e for e in events if str(e.get("task_id") or "") == want]
    elif str(role or ""):
        want = str(role)
        events = [e for e in events if str(e.get("role") or "") == want]
    return {"checked": True, "events": events, "count": len(events), "reason": "",
            "role": str(role or ""), "task_id": str(task_id or "")}


def consume_clock_wakes(workspace: str | Path,
                        events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """把这些唤醒标记消费掉（按 `task_id` 分组调 `clock.consume_wakes`）。

    为什么要分组：`clock.consume_wakes` 的签名是"一个收件人 + 一批编号"（删除与
    "返回被删的那几条"必须在同一个读-改-写里完成，那是 `clock.py` 的口径）。
    跨收件人的一批只能拆成几次调用；拆的时候每组的 `wake_ids` 都要带上，
    否则会把同一收件人名下别人的唤醒一起删掉。
    """
    by_task: dict[str, list[str]] = {}
    for e in events or ():
        if not isinstance(e, Mapping):
            continue
        tid = str(e.get("task_id") or "")
        wid = str(e.get("wake_id") or "")
        if wid:
            by_task.setdefault(tid, []).append(wid)
    consumed: list[dict[str, Any]] = []
    problems: list[str] = []
    checked = True
    for tid, wake_ids in by_task.items():
        got = CLK.consume_wakes(workspace, tid, wake_ids=wake_ids)
        if not got.get("checked"):
            checked = False
            problems.append(f"唤醒标记没消费成（{tid}）：{got.get('reason')}")
            continue
        consumed.extend(dict(x) for x in (got.get("consumed") or []) if isinstance(x, Mapping))
    return {"checked": checked, "consumed": consumed, "count": len(consumed),
            "problems": problems,
            "reason": "；".join(problems)}


#: V 的「有毛病」那一档的逐字取值（词表真身是 `verifications.parse_verdict`）。
V_VERDICT_REJECTED = "有毛病"

#: 「V 判决项」在板上的 `input_key` 前缀 —— 幂等投递的唯一键（同一条判决只开一项）。
V_VERDICT_ITEM_PREFIX = "v-verdict@"


def _washed_text(sign: Mapping[str, Any]) -> str:
    """台账那一行上秘书洗过的转达文本（没有这一格 / 没洗过 ⇒ 空串）。

    为什么单独一格函数：`washed_relay` 在台账上是条件写入的（只有 `washed=True` 才写），
    "没有这一格"与"有这一格但文本为空"都必须读成"没有洗过的转达"；两处调用
    （读侧挑明细 / 交付那一侧的兜底）各写一遍正则式的取值迟早会漂。
    """
    relay = sign.get("washed_relay")
    if not isinstance(relay, Mapping):
        return ""
    return str(relay.get("text") or "")


def _v_rejection_detail(sid: str, e: Mapping[str, Any], sign: Mapping[str, Any],
                        via: str) -> dict[str, Any]:
    """一条要交回 F 的 V 意见 ⇒ 明细那一格（两档共用，只有 `via` 与交付措辞不同）。

    步号 / 缺陷步 / findings 都从台账那一行读（`statement_review_reading` 只回编号，
    不回 `defect_step`）—— 这一格是"读侧那一份"的唯一落点，别处不许再拼一遍。
    """
    from . import verifications as VR      # 惰性：与 `v_rejections_digest` 同一处依赖
    # findings 只走一遍：步号列（原式）与 `first`（第一个带 int 步号的行）同源，
    # 原先同一份 findings 被两处各扫一遍、每格 `step` 还被各取两次。
    findings = sign.get("findings") or ()
    steps: list[int] = []
    first: dict[str, Any] = {}
    relay_findings: list[dict[str, Any]] = []
    for f in findings:
        if not isinstance(f, Mapping):
            continue
        relay_findings.append(dict(f))
        step_no = f.get("step")
        if not isinstance(step_no, int):
            continue
        steps.append(int(step_no))
        if not first:
            first = dict(f)
    defect = sign.get("defect_step")
    if isinstance(defect, int) and defect not in steps:
        steps.insert(0, defect)
    # 秘书判 fault 那一档：V 的结论词写「成立」⇒ 台账行上没有
    # `defect_step`；而秘书洗过的文本里往往点名了"第 N 步"。不读它，板上就会写
    # "步号没读到" —— 那句话是假的：步号就在洗过的文本里。只在没有缺陷步时兜底。
    if not steps:
        import re as _re
        m = _re.search(r"第\s*(\d+)\s*步",
                       str((sign.get("washed_relay") or {}).get("text") or ""))
        if m:
            steps.append(int(m.group(1)))
            defect = int(m.group(1))
    return {
        "stmt_id": sid,
        "proof_no": int(e.get("proof_no") or 1),
        "label": str(e.get("label") or f"{sid}#p{int(e.get('proof_no') or 1)}"),
        #: 结论按两态读（`VR.read_verdict`）：老行上那个已取消的档读成 `成立`，
        #: 交付那一侧就不会把一句已经不存在的判词抄给 F。
        "verdict": VR.read_verdict(sign) or V_VERDICT_REJECTED,
        "unresolved_errors": int(e.get("unresolved_errors")
                                 or sign.get("unresolved_errors") or 0),
        "verification_id": str(e.get("verification_id") or ""),
        "ledger": f"verifications/{sid}.jsonl",
        "steps": sorted(set(steps)),
        "defect_step": (int(defect) if isinstance(defect, int) else
                        (steps[0] if steps else None)),
        "finding": {"step": first.get("step"), "kind": str(first.get("kind") or ""),
                    "detail": str(first.get("detail") or "")} if first else {},
        #: 全部 findings（不是只第一条）：每条保留 `step` / `kind` / `detail` / `quote` /
        #: `level` / `suggestion` 等原键 —— 转达那一侧要把「改哪几步、改什么」一次交全。
        #: 静默截断正是 `t-000303` 里作者拿不到全量、同正文重判 3 次的根因。
        "findings": relay_findings,
        "findings_total": len(relay_findings),
        # 「它的 proof_text 是否与现文一致」：`in_sync=True` 且 state=rejected
        # 就是「这一签盖的正是现在这一份、结论不是成立」。
        "in_sync": bool(e.get("in_sync")),
        "proof_sha256": str(e.get("proof_sha256") or ""),
        #: V 的意见经秘书洗过之后那一份转达文本
        #: （台账那一行的 `washed_relay.text`）。空 = 这一签没洗过（历史行 /
        #: 洗不出来）—— 交付那一侧据此把"洗过"与"没洗过"分开写。
        "washed": _washed_text(sign),
        #: 这一条是凭什么进明细的（见 docstring 那一节的两档）：交付那一侧
        #: 按它决定措辞 —— 两档在板上不许长得一样。
        "via": via,
    }


#: 一条转达里逐条列 findings 时，每条正文的长度上限（不是条数上限）。
RELAY_FINDING_CHARS = 240
#: 一条转达里最多逐条列出几条 findings；多出来的按编号指回台账（不静默截断）。
RELAY_FINDING_INLINE = 6


def _findings_relay_text(detail: Mapping[str, Any], *, limit: int | None = None,
                         per: int = RELAY_FINDING_CHARS) -> str:
    """把一条判词的全部 findings 排成可读的一段（B 的转达那一格）。

    ## 缺陷现场（`t-000303`）

    改前 `_v_rejection_detail` 的 `finding` 只放第一条（`agent_loop.py` 原 `:3065`），
    于是作者拿到的转达只有「第 6 步」一条；作者回话「那条判词经转达时被截断…不足以
    改稿」，同一份正文被重判 3 次。这一格把 findings 全量列出来：

    - 每条给 `第 N 步` + `〔kind〕` + `detail`（有 `quote` 时补 `原句：…`）；
    - 超过 `limit` 条时明写「共 N 条，这里列前 k 条；其余按编号在台账 `#vid` 的
      findings 里取」—— 截断必须写明还有几条、怎么取，不许只留省略号；
    - 空 findings ⇒ 空串（"没有 finding"不是一段话）。
    """
    fs = [dict(f) for f in (detail.get("findings") or ()) if isinstance(f, Mapping)]
    total = int(detail.get("findings_total") or len(fs))
    if total <= 0 and not fs:
        return ""
    if total < len(fs):
        total = len(fs)
    cap = max(1, int(RELAY_FINDING_INLINE if limit is None else limit))
    rows: list[str] = []
    for i, f in enumerate(fs[:cap], start=1):
        step = (f"第 {f['step']} 步" if isinstance(f.get("step"), int)
                else "步号未给")
        kind = f"〔{f.get('kind')}〕" if str(f.get("kind") or "") else ""
        body = str(f.get("detail") or f.get("quote") or "").strip()
        if len(body) > per:
            body = body[:per] + "…"
        one = f"{i}. {step}{kind}{body}"
        quote = str(f.get("quote") or "").strip()
        if quote and quote != body:
            one += f"（原句：{quote[:per]}）"
        rows.append(one)
    head = f"判词 findings 共 {total} 条"
    if not rows:
        return (f"{head}；逐条在台账 `{detail.get('ledger') or ''}`"
                f"#{detail.get('verification_id') or '?'} 的 findings 里取")
    head += "：" + "；".join(rows)
    left = total - len(rows)
    if left > 0:
        head += (f"；还有 {left} 条（第 {len(rows) + 1}–{total} 条）按编号在台账 "
                 f"`{detail.get('ledger') or ''}`#{detail.get('verification_id') or '?'} "
                 "的 findings 里取（不静默截断）")
    else:
        head += (f"（逐条原文与步号见台账 `{detail.get('ledger') or ''}`"
                 f"#{detail.get('verification_id') or '?'}）")
    return head


def v_rejections_digest(root: str | Path, rows: Sequence[Mapping[str, Any]],
                        *, limit: int = 8, store: Any = None,
                        ) -> tuple[str, list[dict[str, Any]], list[str]]:
    """我名下被 V 判「有毛病」的证明明细：`(文本, 明细, 问题)`。

    ## 这一格为什么存在

    V 的判决必须递到 F（让 F 去修），否则瞎写的证明不能用。V 的 `有毛病` 只落
    `verifications/<命题号>.jsonl`，运行期没有任何一处读 `verifications` ⇒ F 看不到
    「V 判过、判的是有毛病」：数据诚实，但没有人看得见、也没有人去修；只有收工门事后
    把它记成 rejected，运行期零后果。这一格就是那条判决的读侧落点。

    ## 唯一判据不在这里（两处各写一份就会漂）

    逐条证明的结论一律读 `verifications.statement_review_reading`（与 `closing` 的
    收工门同一个函数）：它答「这一份正文最近那一签是什么」。这里只做两件事 ——
    把 `state="rejected"` 的那些挑出来，再把那一签整行上的步号与 findings 读出来
    （`statement_review_reading` 只回编号，不回 `defect_step`）。

    ## 两档进明细，`via` 说清是哪一档

    - `via="verdict"`：V 自己的结论写的是「有毛病」；
    - `via="secretary_fault"`：V 的结论词写的是「成立」，而秘书的语义判定说
      「这一回复指出了缺陷」（`secretary_judge.axis == "fault"`，落在台账那一行上）。
      这一档的 V 原文不进明细 —— 只有洗过的那一份（`washed_relay.text`）才算转达；
      洗不出来就不出现在明细里，并进 `problems`（洗稿纪律：洗不出来不输出原文）。
      为什么这一档必须递：语义判定存在的理由就是"V 的结论词与它说的话不一致"，
      只按结论词分档会让这一整档洗了稿却送不出去，而盘上没有任何读数会说它没送到。
    - 两档的 `verdict` 各自如实保留（`成立` 就是 `成立`）：交付那一侧按 `via` 决定
      措辞，不许把 V 写「成立」的那一档说成「V 判有毛病」。
    - 不进明细的那几档（都不许冒充打回）：秘书这一问"没查成"（`checked=False`：框架失败，
      读数由 `verify_proof` 的 `secretary_unjudged` 报）。老台账行上那个已取消的秘书轴名
      读出来是空轴 —— 它落在"轴读不出来"那条通用纪律上（不计票、也不清零），
      也不是一次打回。

    ## 三态（不许把「没读成」折成「没有毛病」）

    - 「名下没有被 V 判有毛病的证明」是一句有内容的读数（每条都签过成立 / 一条都没签过）；
    - 读不出来（台账坏行 / 表读不到）⇒ 那一条进 `problems`，文本里明写「这一条没读成」；
    - `rows` 是调用方现读的 `statements`，本函数不读表（一处读表、一处判据）。

    ## 渲染集合 = 投递集合（与 `board_digest` / `inbox_digest` 同一条纪律）

    返回的 `明细` 是全量（投递那一侧要用），但 `文本` 只渲染前 `limit` 条并把
    「还有几条没渲染」写出来 —— 静默截断会让第 9 条永远不进任何人的视野。
    """
    from . import verifications as VR      # 惰性：本模块的运行期只在这一格读台账

    details: list[dict[str, Any]] = []
    #: 只缺"审阅证据"的那几条（程序性 / 文风）—— 不进 `details`（那不是要 F
    #: 改的缺陷），但必须在读数里显形：静默丢掉会让"V 的报告一直不合格"看不见。
    report_defects: list[dict[str, Any]] = []
    problems: list[str] = []
    for row in rows:
        sid = str(row.get("stmt_id") or row.get("statement_id") or "")
        if not sid or str(row.get("kind") or "") == "concept":
            continue
        # 没有可审的证明 ⇒ 它是「还没送 V」，不是「V 判过有毛病」（两条读数必须分开）。
        if not VR.proof_list(row):
            continue
        try:
            reading = VR.statement_review_reading(root, row)
        except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」，不是「没有毛病」
            problems.append(f"{sid}：第 3 位读数没读成（{type(exc).__name__}: {exc}）")
            continue
        problems.extend(f"{sid}：{p}" for p in (reading.get("problems") or []))
        proofs = [e for e in (reading.get("proofs") or []) if isinstance(e, Mapping)]
        rejected = [e for e in proofs if str(e.get("state") or "") == "rejected"]
        #: 秘书判了 fault 的那一档只可能落在 `holding` 上：fault 会把连续次数归零
        #: （`verifications._hold_run_lengths`），所以它不可能是 `signed`；而结论词若是
        #: 「有毛病」它已经在上面那一档里（不重复收）。
        maybe_fault = [e for e in proofs if str(e.get("state") or "") == "holding"]
        if not rejected and not maybe_fault:
            continue
        # 那一签的整行（步号 / findings）：唯一的读口是台账文件本身，不复制第二份。
        signed: dict[str, dict[str, Any]] = {}
        try:
            led_rows, _bad = VR.list_verifications(root, statement_id=sid, limit=None)
        except Exception as exc:  # noqa: BLE001
            led_rows = []
            problems.append(f"{sid}：台账读不成（{type(exc).__name__}: {exc}）⇒ "
                            "步号这一格没读出来")
        for r in led_rows:
            signed[str(r.get("verification_id") or "")] = dict(r)
        faulted: list[Mapping[str, Any]] = []
        for e in maybe_fault:
            vid = str(e.get("verification_id") or "")
            sign = signed.get(vid) or {}
            if VR.ledger_axis(sign) != "fault":
                # 只有 fault 那一档才是"有毛病，要交回 F 改"。"没判成"（checked=False）是
                # 框架面的事；老行上那个已取消的轴名读出来是空轴 —— 两者都
                # 不是 V 的判决，都不许冒充成一次打回。
                continue
            if not _washed_text(sign):
                # 洗稿纪律：洗不出来就不输出 V 的原文 ⇒ 这一条不转达，但要留一句
                # 读数（"没送到"不许静默）。
                problems.append(
                    f"{e.get('label') or sid}：秘书判定这一回复指出了缺陷，但没洗出可转达的"
                    "文本 ⇒ 这一条不转达（洗不出来不输出 V 的原文）")
                continue
            faulted.append(e)
        if not rejected and not faulted:
            continue
        #: 进明细的唯一理由 = 秘书判 fault（axis 只由秘书给）。`via` 只决定措辞：
        #: V 自己写的就是「有毛病」⇒ 用旧措辞；否则说明是秘书从「成立」里读出来的。
        for e in rejected + faulted:
            sign = signed.get(str(e.get("verification_id") or "")) or {}
            via = ("verdict" if VR.read_verdict(sign) == "有毛病"
                   else "secretary_fault")
            # ---- 程序性 / 文风不进"要 F 改"的明细 -------------------------------
            #
            # 这一档不是对证明的判断（V 说没逐行验证 / 依据落在不归 V 判的面上），
            # 正文没有被指出数学缺陷 ⇒ 不该让 F 去改稿。它走另一条路：送给送审者的
            # "本轮无有效判定、可原样再送"的读数（`obligations.record_verdict` 判类别）
            # + `report_fix_list`。
            # 只认 `source="row"` 的新行：老行没有类别格，读侧推定只作显示。
            _kind = VR.fault_kind_of(sign)
            if (str(_kind.get("source") or "") == "row"
                    and str(_kind.get("kind") or "") in ("procedural", "style")):
                report_defects.append({
                    "label": str(e.get("label") or f"{sid}#p1"),
                    "kind": str(_kind.get("kind") or ""),
                    "verification_id": str(e.get("verification_id") or ""),
                    "stmt_id": sid,
                })
                continue
            if via == "secretary_fault" and not _washed_text(sign):
                #: 洗稿纪律：秘书判 fault、但没洗出可转达的文本 ⇒ 这一条不进明细
                #: （不输出 V 的原文），并留一句读数（"没送到"不许静默）。
                problems.append(
                    f"{e.get('label') or sid}：秘书判定这一回复指出了缺陷，但没洗出可转达的"
                    "文本 ⇒ 这一条不转达（洗不出来不输出 V 的原文）")
                continue
            details.append(_v_rejection_detail(sid, e, sign, via))
    details.sort(key=lambda d: (d["stmt_id"], int(d["proof_no"])))
    if not details and not problems and not report_defects:
        return ("（名下没有被 V 判「有毛病」的证明：要么每条都签过成立，"
                "要么一次都还没送 V）"), [], []
    lines: list[str] = []
    if details:
        #: 进明细的唯一理由 = 秘书判 fault。V 的 `verdict` 只是陈述，所以这里
        #: 不再按"V 自己写的结论"分两种抬头 —— 逐行用 `via` 说明它是秘书判出来的。
        lines.append(f"被 V 判「有毛病」的证明共 {len(details)} 条"
                     f"（数据源 `verifications/*.jsonl` 逐条读；步号就是秘书判定指出的那一步）：")
        for d in details[:max(1, int(limit))]:
            step = ("第 %s 步" % d["defect_step"]) if d.get("defect_step") else "步号没读到"
            # 渲染集合 = 投递集合：洗过的那一份也必须在这里出现（否则"板上是洗过的、
            # 开场事实是原文"—— 两份说法，而 F 只信它先读到的那一份）。
            what = str(d.get("washed") or (d.get("finding") or {}).get("detail") or "")
            #: B（2026-11-28）：全部 findings 一次交全（不再只转第一条）。
            findings_note = _findings_relay_text(d)
            if d.get("via") == "secretary_fault":
                lines.append(
                    f"- {d['label']}：V 的结论写的是 {d['verdict']}，秘书判定它的回复指出了"
                    f"缺陷（最近一签 {d['verification_id'] or '（没读到编号）'}，"
                    f"{d['ledger']}）；错在{step}"
                    + (f"（{what}）" if what else "") + "；"
                    + (f"{findings_note}；" if findings_note else "")
                    + f"这一签盖的就是现在这一份（proof_text 与现文一致）："
                    f"{'True' if d['in_sync'] else 'False'}；"
                    f"下一步：补齐{step}之后把这一份重新送 V（`verify.verify_proof`）重签，"
                    "不许绕开")
                continue
            lines.append(
                f"- {d['label']}：verdict={d['verdict']}、"
                f"unresolved_errors={d['unresolved_errors']}、最近一签 "
                f"{d['verification_id'] or '（没读到编号）'}（{d['ledger']}）；"
                f"错在{step}" + (f"（{what}）" if what else "") + "；"
                + (f"{findings_note}；" if findings_note else "")
                + f"这一签盖的就是现在这一份（proof_text 与现文一致）："
                f"{'True' if d['in_sync'] else 'False'}；"
                f"下一步：补齐{step}之后把这一份重新送 V（`verify.verify_proof`）重签，不许绕开")
        backlog = len(details) - len(details[:max(1, int(limit))])
        if backlog > 0:
            lines.append(f"- （还有 {backlog} 条没渲染 —— 板上另有判决项，"
                         "`attack.status` 之外没有别的读法）")
    if problems:
        lines.append("- 没读成的：" + "；".join(problems[:4])
                     + (f"（另 {len(problems) - 4} 条）" if len(problems) > 4 else ""))
    if report_defects:
        # 程序性 / 文风那几档不是"要 F 改"的缺陷（正文没被指出数学缺陷），
        # 但它们也不许静默消失 —— 点名几条、说清义务在谁身上。
        lines.append(
            f"- 另 {len(report_defects)} 条只是报告层面（程序性/文风："
            + "、".join(sorted({str(d['kind']) for d in report_defects}))
            + "）：这一份正文没有被指出数学缺陷 ⇒ 不进改稿清单，可原样再送同一 sha"
              "（不必改稿换 sha）；待改的是 V 的报告，见 `verifications.report_fix_list`。")
    lines.extend(_v_delivery_lines(root, details, store=store))
    return "\n".join(lines), details, problems


def _v_delivery_lines(root: str | Path, details: Sequence[Mapping[str, Any]],
                      *, store: Any = None) -> list[str]:
    """「这几条判决送到 F 手上没有」那一段（回执不落文件、送达现算）。

    为什么加在 `v_rejections_digest` 里而不是新造一份摘要：板项的开项与幂等键本来就长在
    这一条链上（`V_VERDICT_ITEM_PREFIX` + `<label>@<verification_id>`），送达读数离开
    这份明细就得多读一遍台账；两处各读一遍，迟早对同一批判决给出两个数。

    三档分开报（`delivered` / `dispatched_only` / `not_dispatched`）—— 把三档折成一个
    "未送达"会让"没人投"与"投了没人读"在读数上同形。
    """
    if not details:
        return []
    from . import vsigns as _VSP   # 惰性：与 `v_rejections_digest` 同一处依赖

    mailbox = _VSP._mailbox_times(root)
    # 三档按 `state` 一趟分桶（原先先建一份 `rows`、再逐档各扫一遍）；`total` 就是
    # 原来 `len(rows)` 的那个分母 —— 三档之外的 `state` 照旧进分母、不落任何一桶。
    delivered: list[dict[str, Any]] = []
    dispatched: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    total = 0
    for d in details:
        label = str(d.get("label") or "")
        one = _VSP.delivery_of(root, store, label=label,
                               verification_id=str(d.get("verification_id") or ""),
                               mailbox=mailbox)
        row = {"label": label, **one}
        total += 1
        if row["state"] == "delivered":
            delivered.append(row)
        elif row["state"] == "dispatched_only":
            dispatched.append(row)
        elif row["state"] == "not_dispatched":
            missing.append(row)
    if not store:
        return ["- 送达：这一趟没有 store ⇒ 送达那一半没查成（不是「没送达」）"]
    line = (f"- 送达：已送达 {len(delivered)}/{total} 条")
    if dispatched:
        line += f"；开了板项但还没读 {len(dispatched)} 条（{', '.join(r['label'] for r in dispatched[:4])}）"
    if missing:
        line += (f"；**连板项都没有** {len(missing)} 条"
                 f"（{', '.join(r['label'] for r in missing[:4])}）—— 投递发生在收件人下一次"
                 "起跑那一刻，那一次没发生就没有任何人被通知")
    out = [line]
    for r in delivered[:4]:
        out.append(f"  · {r['label']}：送达 {r['delivered_to'] or '（没读到收件角色）'}"
                   f"（板项 {r['item_task_id'] or '—'}，读于第 {r['read_step']} 步"
                   f"{'，' + r['delivered_at'] if r.get('delivered_at') else '，时刻没读到'}）")
    return out


def global_v_rejections_text(root: str | Path, store: Any = None, *,
                             limit: int = 8) -> tuple[str, list[str]]:
    """「全局」的 V 打回读数（`(文本, 问题)`）—— M 侧那一格。

    为什么 M 需要它、而 F 那一份不够：`v_rejections_digest` 问的是"「我名下」被 V 判
    「有毛病」的证明"，而 M 名下没有命题、也没有证明 —— 于是它那一格永远渲染成缺省句
    「名下没有被 V 判「有毛病」的证明」，读到的人会把它当成"一条都没打回"。
    全局读数回答的是另一个问题：「整个工作区里打回了几条、断在第几步、送到了没有。」

    数据源只有三处（全是盘上已有的读数，本函数不写任何东西）：
    `verifications/*.jsonl`（判定）/ `tasks`（板项）/ `sessions/*.jsonl` 的
    `agent_mailbox` 事件（读它的时刻）。数不出来时 `checked=False` 那一档进问题清单，
    「绝不折成"零条打回"」。
    """
    from . import vsigns as _VSP      # 惰性：与 `v_rejections_digest` 同一处依赖

    got = _VSP.receipt_digest(root, store, limit=limit)
    problems = list(got.get("problems") or [])
    if not got.get("checked"):
        return (f"（这一格没读成：{str(got.get('reason') or '台账读不出来')}"
                " ⇒ 不是「没有打回」）"), problems
    if not int(got.get("receipts") or 0):
        return "（全局：台账里没有「有毛病」那一档的签 ⇒ 一条打回都没有，查过了）", problems
    # 窗口只切一次：正文那一段与「还有几条没渲染」读的是同一个切片（原先各算一遍
    # `(got.get("rows") or [])[:max(1, int(limit))]`，`int(limit)` 也跟着算两遍）。
    shown = (got.get("rows") or [])[:max(1, int(limit))]
    lines = [f"全局（不限于我名下）：被 V 判「有毛病」的证明共 {got['receipts']} 条"
             f"（{got['statements']} 条命题；数据源 `verifications/*.jsonl` 逐条读；"
             f"断在哪一步见每条）"]
    for d in shown:
        steps = "、".join(f"第 {s} 步" for s in (d.get("defect_steps") or [])) or "步号没读到"
        where = {"delivered": f"已送达 {d.get('delivered_to') or '（收件角色没读到）'}"
                             f"（{d.get('delivered_at') or '时刻没读到'}）",
                 "dispatched_only": "开了板项、还没被读",
                 "not_dispatched": "「连板项都没开」（没有下一次起跑 ⇒ 没人被通知）"}.get(
                     str(d.get("state") or ""), str(d.get("state") or ""))
        lines.append(f"- {d.get('label')}（{d.get('axis') or 'verdict'}，"
                     f"{d.get('verification_id') or '（没有编号）'}）：{steps}；{where}")
    backlog = int(got["receipts"]) - len(shown)
    if backlog > 0:
        lines.append(f"- （还有 {backlog} 条没渲染）")
    lines.append(f"- 送达：已送达 {got.get('delivered')} 条、未送达 "
                 f"{got.get('undelivered')} 条"
                 + ("（送达那一半没查成）" if not got.get("delivery_checked") else ""))
    return "\n".join(lines), problems


def deliver_v_verdicts(conductor: Any, *, task_id: str, depth: int, role: str = "F",
                       details: Sequence[Mapping[str, Any]] = (),
                       called_by: str = "V", note: str = "") -> dict[str, Any]:
    """把 V 的意见写进收件人的收件板（递到人，不只加读数）。

    「V 的意见」两档：V 自己判了「有毛病」的（`via="verdict"`），以及 V 的结论词写
    「成立」而秘书语义判定说"这一回复指出了缺陷"的（`via="secretary_fault"`）。
    两档都走同一条通道、同一个幂等键前缀，
    措辞按 `via` 分开（见下面「两档明细」那一节）。

    ## 用的就是既有通道（不新造机制）

    `conductor.open_item` + `set_item_detail` —— 与留言 / 通报 / 终态回报同一条路
    （板项 = 收件人名下的一行 `tasks`；`board_digest` 下一趟就会把它渲染给收件人）。
    框架不替 F 改证明：这一项里只有「哪一条、错在第几步、下一步该补什么」，
    正文一个字都不动。

    ## 幂等：同一条判决只开一项

    去重键是板项的 `input_key`（`v-verdict@<命题号>#p<号>@<verification_id>`）。
    没有它，F 每进一次循环就会多一条同样的话，而"板上 N 条"这个读数会随时间失真。

    ## 三态

    - 没有 conductor / 没有台账号 ⇒ `checked=False` + `reason`（不是「送过了」）；
    - 开项抛异常 ⇒ 那一条进 `problems`，其余照开（一条坏不许带走整批）；
    - 已经在了 ⇒ 进 `existing`（不重开，但读得出来它早就在那儿）。

    ## 「洗过的文本」那一档
    `details[*]["washed"]` 非空 ⇒ 这一项递出去的是秘书洗过的意见
    （`Secretary.wash_v_reply` 的 `text`），而不是 V 的原话：
    「V 的意见经秘书清洗后交给 F」。板项的形状一个字不变（`kind="notice"` /
    `expects="ack"` 是 `ITEM_KINDS` / `ITEM_EXPECTS` 的冻结面，不许新增档），
    变的只是 `detail` 的正文。
    `washed` 为空 ⇒ 递的是 V 的原话（老调用点 / 洗不出来那一批），
    并对读的人写明"这一条是 V 的原话（没洗过）"——不许让"洗过"与"没洗过"
    在板上长得一样（那会让一次洗稿失败静默变成一次转达）。

    ## 两档明细，两种措辞（`via`，见 `v_rejections_digest`）
    `via="secretary_fault"` 的那一档：V 自己的结论词可能写的是「成立」，所以这一项
    的第一句必须如实说"V 的意见指出缺陷（V 自己的结论写的是 X）"，不许套用
    "V 判有毛病"的措辞 —— 那是假话，而板项是 F 唯一会读的那一份。
    这一档的 `washed` 必须非空：洗不出来就不投递（不输出 V 的原文），并进 `problems`。
    """
    out: dict[str, Any] = {"checked": False, "role": role, "task_id": str(task_id or ""),
                           "opened": [], "existing": [], "problems": [], "reason": ""}
    if conductor is None:
        out["reason"] = "这一趟没有 conductor 句柄 ⇒ 判决递不到任何板上（不是「已经送到」）"
        return out
    if not str(task_id or ""):
        out["reason"] = "这一趟还没落台账（没有台账号）⇒ 板项挂不到任何人名下"
        return out
    if not callable(getattr(conductor, "open_item", None)):
        out["reason"] = "这个 conductor 没有 `open_item` ⇒ 开不了板项"
        return out
    # 去重口径：优先读整块板（含已经 done 的项），读不到再退回"我名下未消的"。
    try:
        look = getattr(conductor, "_board_rows", None)
        board = [dict(r) for r in (look() if callable(look)
                                   else conductor.open_items_of(task_id))]
    except Exception as exc:  # noqa: BLE001 —— 去重读不成 ⇒ 不静默重开一遍
        out["reason"] = (f"板读不成（{type(exc).__name__}: {exc}）⇒ 为了不重复开项，"
                         "这一批判决没有投递")
        return out
    have = {str(r.get("input_key") or "") for r in board if str(r.get("input_key") or "")}
    for d in details:
        # 幂等键：`v-verdict@<label>@<vid>@<收件人>`。
        # 为什么带收件人：同一 vid 可能被投给多个收件人（同一趟 V 由不同父召唤时）；
        # 键要回答"这一条投给这个收件人了没有"。旧盘上的项没有收件人后缀
        # （`v-verdict@<label>@<vid>`）⇒ 只作为读旧盘的兼容键，不许用它写新项。
        key = (f"{V_VERDICT_ITEM_PREFIX}{d['label']}"
               f"@{str(d.get('verification_id') or '')}@{str(task_id or '')}")
        legacy = (f"{V_VERDICT_ITEM_PREFIX}{d['label']}"
                  f"@{str(d.get('verification_id') or '')}")
        if key in have:
            out["existing"].append(key)
            continue
        if legacy in have:
            # 旧盘上投过的那一条（没有收件人后缀）：不重开，读数照旧。
            out["existing"].append(legacy)
            continue
        step = (f"第 {d['defect_step']} 步" if d.get("defect_step") else "步号没读到")
        #: B（2026-11-28）：板项摘要必须写出 findings 总数与完整取法 —— 板项正文有
        #: 480 字上限，逐条正文放不进时不许只留省略号（那会让作者以为只有一条）。
        _n_findings = int(d.get("findings_total") or 0)
        _where_findings = (f"{d.get('ledger') or '（台账）'}"
                           f"#{d.get('verification_id') or '?'}")
        findings_line = (
            f"判词 findings 共 {_n_findings} 条（逐条 step / 原句 / 问题见台账 "
            f"`{_where_findings}` 的 findings）" if _n_findings > 0 else "")
        # `washed` 非空 ⇒ 递的是秘书洗过的意见（V 的原文不转达）。
        # 空 ⇒ 递 V 的原话，并写明"这一条没洗过"（洗过与没洗过不许在板上长得一样）。
        washed = str(d.get("washed") or "").strip()
        what = washed or str((d.get("finding") or {}).get("detail") or "")
        via = str(d.get("via") or "verdict")
        if via == "secretary_fault" and not washed:
            # 第二道（第一道在读侧）：这一档没有洗过的文本 ⇒ 不投递。
            # 理由就是洗稿纪律：洗不出来就不输出 V 的原文；这一档的"原文"里没有
            # 一条 V 自己判过的缺陷，递过去只会变成一次未洗的转达。
            out["problems"].append(
                f"{d['label']}：秘书判了 fault 而这一条没有洗过的文本 ⇒ 不投递"
                "（洗不出来不输出 V 的原文）")
            continue
        if via == "secretary_fault":
            body = (f"V 的意见指出缺陷：{d['label']}（V 自己的结论写的是"
                    f"「{d.get('verdict') or '（没读到）'}」；秘书判定它的回复指出了缺陷，"
                    f"最近一签 {d.get('verification_id') or '（没读到编号）'}，"
                    f"unresolved_errors={d.get('unresolved_errors')}）\n"
                    + "意见（秘书洗过的转达；V 的原文不转达）：\n"
                    + (f"{what}\n" if what else "")
                    + f"下一步该补的就是{step}；补完把这一份重新送 V"
                    f"（`verify.verify_proof`）重签 —— 不许绕开 V 直接当定理用。\n"
                    + (f"{findings_line}\n" if findings_line else "")
                    + f"这一签盖的就是现在这一份（proof_text 与现文一致）："
                    f"{'True' if d.get('in_sync') else 'False'}")
            summary = (f"V 的意见指出缺陷：{d['label']}（错在{step}"
                       + (f"；findings 共 {_n_findings} 条" if _n_findings else "")
                       + "）")
        elif via == "report":
            # ---- 程序性 / 文风那一档的回执 ---------------------------------
            #
            # 它不是"要 F 改"的意见（正文没被指出数学缺陷），所以措辞与上面两档不同：
            # 说清"本轮无有效判定"、说清"不需要改稿"、说清"可原样再送同一 sha"。
            # `attempts` / `last_at` 让反复重送可见（不设趟数上限）。
            _kind = str(d.get("fault_kind") or "") or "程序性"
            _attempts = d.get("attempts")
            _last_at = str(d.get("last_at") or "")
            body = (f"本轮无有效判定：{d['label']}"
                    f"（类别 {_kind}；最近一签 "
                    f"{d.get('verification_id') or '（没读到编号）'}）\n"
                    "这一份正文没有被指出数学缺陷 —— 不需要改稿。"
                    "可以原样再送同一 sha（同一份正文再走一趟 `verify.verify_proof`，"
                    "新的一趟从 0 起算）。\n"
                    "待改的是 V 的审阅报告，不是这份证明"
                    + (f"；这是同一份正文上第 {_attempts} 趟程序性/文风退回"
                       + (f"（最近一次 {_last_at}）" if _last_at else "")
                       if isinstance(_attempts, int) and _attempts >= 1 else "")
                    + "。\n"
                    "报告层面的待改项见 `verifications.report_fix_list`"
                    "（M / 召唤者读；框架不把它自动塞进 V 的下一趟材料）。")
            summary = f"本轮无有效判定：{d['label']}（可原样再送）"
        else:
            body = (f"V 判「有毛病」：{d['label']}（最近一签 "
                    f"{d.get('verification_id') or '（没读到编号）'}，"
                    f"unresolved_errors={d.get('unresolved_errors')}）\n"
                    + ("意见（秘书洗过的转达；V 的原文不转达）：\n" if washed
                       else (f"错在{step}" + (f"：{what}" if what else "") + "\n"
                             # 洗过与没洗过不许在板上长得一样（见 docstring）。
                             "（这一条是 V 的原话，没有经过秘书洗稿）\n"))
                    + (f"{what}\n" if washed and what else "")
                    + f"下一步该补的就是{step}；补完把这一份重新送 V"
                    f"（`verify.verify_proof`）重签 —— 不许绕开 V 直接当定理用。\n"
                    + (f"{findings_line}\n" if findings_line else "")
                    + f"这一签盖的就是现在这一份（proof_text 与现文一致）："
                    f"{'True' if d.get('in_sync') else 'False'}")
            summary = (f"V 判「有毛病」：{d['label']}（错在{step}"
                       + (f"；findings 共 {_n_findings} 条" if _n_findings else "")
                       + "）")
        # 附加读数：替人送审那一档必须出现在收件人读得到的地方。
        # 放在正文最前面而不是末尾：`set_item_detail` 只留前 400 字，接在末尾等于丢掉。
        if note:
            body = f"{note}\n{body}"
        try:
            item_id = conductor.open_item(
                kind="notice", role=role, expects="ack", action="notice",
                summary=summary,
                called_by=called_by, parent_task_id=task_id,
                # 板项是收件人的子行 ⇒ 深度 = 收件人深度 + 1（`verify` 的
                # `task_depth_discontinuous` 判这一条，挂在自己名下也一样）。
                depth=int(depth or 1) + 1, input_key=key)
            conductor.set_item_detail(item_id, body[:400])
        except Exception as exc:  # noqa: BLE001 —— 一条开不成不许带走整批
            out["problems"].append(f"{d['label']}：板项没开成（{type(exc).__name__}: {exc}）")
            continue
        out["opened"].append(item_id)
        have.add(key)
    out["checked"] = True
    out["reason"] = (f"投递 {len(out['opened'])} 条（已在板上 {len(out['existing'])} 条）"
                     + (f"；{len(out['problems'])} 条没开成" if out["problems"] else ""))
    return out



# ------------------------------------------------------------------ 循环
def _sha(text: str) -> str:
    """文本的 sha256（会话记录里给交付物留指纹用；与 `llmseam._sha` 同一个口径）。"""
    import hashlib

    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _step_task_id(loop: Any) -> str:
    """`agent_step` 那一格 `task_id` 的唯一取值点（沿用 `agent_run_start` 的那个号）。

    ## 为什么每一格都要（`temp/analysis/11-ledger-causes.md` ①）

    `agent_step` 真机 0/564、run 步 0/551 带号，而 `agent_run_start` 是 29/29。
    于是"哪条 task 被拒了几次"在盘上答不了：B 的 19 条拒落在 t-000017 / t-000050 /
    t-000058 / t-000076 哪几行只能靠时间窗猜 —— 而本次 F 有两个并发实例
    （t-000008 / t-000009，同秒起跑），按 `(role, index)` 连两份 run 都分不开。
    号本来就在循环手上（`self.my_task_id` 就是 `run_role` 为这一趟开出的 `tasks` 行号，
    子代理那条路是 `row["task_id"]`）—— 缺的是"每一份作业都把这一格插进去"。

    ## 为什么收成一个函数（而不是九处各写一遍 `str(self.my_task_id or "")`）

    判据要能把"注入"单独打桩成不写（反真空：`tests/test_step_events_carry_the_task_id.py`
    的判据 3）。九处各写一遍的话，那个反真空只能九处一起改 —— 那就不是打桩，是改实现。
    收成一处之后，打桩点与取值口径是同一个对象。

    空串照落（不造一个假编号）：没拿到台账号的那一趟，读侧要看得见"没拿到" ——
    与 `agent_run_end` 那一格逐字同一条纪律。
    """
    return str(getattr(loop, "my_task_id", "") or "")


def _shape_of(data: Mapping[str, Any], *,
              roster: Any = None) -> tuple[str, Mapping[str, Any], str]:
    """把模型的一句输出判成一个形状。判不出来时返回 `("", {}, 原因)`。

    两个「别名形态」（都只改"从哪取键"，不放宽任何校验）：① `{"name": …, "args": …}` 是 `{"tool": …}` 的别名（
    2026-10-03，§61）：真机（第八、十趟）模型有时这么写工具调用，此前被判"认不出的形状"计进 `bad_json`、第 3 次就
    `bad_json_limit`（第十趟的步 8/12/35；与 §65 的 `judge_bad_args` 是两件事：这里坏「形状」，那里坏「参数」）；
    ② 扁平形态（2026-10-03，§68 的第十二趟读数）：`{"role": …, "action": …, "params": {…}}` 是 `framework_summon`
    的签名（第 13 步就这么死的），键集只有一种含义（见 `FLAT_SHAPE_ALIASES`），拒收的代价是整趟作废。

    理由：这些键集没有第二种含义，而"名字/签名"这一层本来就有歧义空间（带点的真名 vs 广告名，见 `_do_tool`）—— 多
    认一个写法比让整趟作废便宜；留痕照旧：payload 带 `shape_alias`（与 `_do_tool` 的 `aliased_from` 同一套做法）。

    `roster`（2026-10-22）：给 `message.to` 用的名册寻址（一个"写法 → 名册成员"的函数，
    真身是 `AgentLoop._address_of` → `roster_addresses`）。不给 ⇒ 判据与改前逐字相同
    （模块级单测直接调本函数的那一档）；给了 ⇒ 名册名 / 绝对编号也能寻址，见
    `_decode_shape` 的 `message` 那一支。
    """
    rewritten, alias = _unwrap_alias(data)
    if rewritten is not None:
        shape, payload, problem = _decode_shape(rewritten, roster=roster)
        if problem or not shape:
            return shape, payload, problem
        return shape, {**payload, "shape_alias": alias}, ""
    return _decode_shape(data, roster=roster)


def _unwrap_alias(data: Mapping[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """把别名形态改写成规范形态；返回 `(改写后的 data, 别名标签)`，不是别名就 `(None, "")`。

    歧义一律「不收」：两个扁平别名同时命中（例如 `role`/`action` 与 `targets` 都在）
    返回 `(None, "")`，让它落回"认不出的形状"那条路 —— fail-closed，
    而不是按表里的先后顺序挑一个（那会让"先写哪个键"决定框架执行哪一件事）。
    """
    if [k for k in SHAPES if k in data]:
        return None, ""
    if "name" in data and isinstance(data.get("name"), str):
        # `{"name": …, "args": …}` ⇒ 规范形态 `{"tool": <名字>, "args": …, "why": …}`。
        # `args` 故意「原样」带过去（不做类型检查）：那条校验在 `_decode_shape` 里，
        # 别名不是第二条解码路径 —— 它只把键搬到规范位置。
        return ({"tool": str(data["name"]), "args": data.get("args") or {},
                 "why": str(data.get("why") or "")}, "name")
    matched = [t for t in FLAT_SHAPE_ALIASES if all(k in data for k in t[1])]
    if len(matched) == 1:
        target, _required, label = matched[0]
        return {target: dict(data)}, label
    return None, ""


def _proposal_fields() -> tuple[str, str]:
    """两段式的两个受控字段名（`accept_proposal` / `reject_proposal`）。

    真身只在 `secretary`（`ACCEPT_PROPOSAL` / `REJECT_PROPOSAL`）—— 本模块不抄第二份，
    只延迟取一次：解码那一步要保证它们活着，循环那一步要把"下一步该带什么"回给模型。
    """
    from .secretary import ACCEPT_PROPOSAL, REJECT_PROPOSAL

    return ACCEPT_PROPOSAL, REJECT_PROPOSAL


#: 解码层把"名册上的一个地址"翻成"哪个角色"时用的两个理由码。
#:
#: 它们只在解码这一步出现，与 `roster_addresses` 自己的码不是同义词也不合并：
#: `not_in_roster` 说的是"不在父∪子里"（名册判据那一层的口径），而解码这一步面对的
#: 是模型写下的一个地址写法 —— 名册上根本没有这个名字/编号，就叫 `unknown_roster_name`
#: （业主 2026-10-22：模型侧「按编号沟通」走不到时，回执要能分开"名字不认识"与
#: "名册说不行"）。
DECODE_UNKNOWN_ROSTER_NAME = "unknown_roster_name"
#: 名册上确实有这一行、但它的角色读不出来（或读出来的不是收件箱认得的角色）⇒
#: 翻不成"谁收" —— 原样投递只会落进一个没人读的收件箱，所以受控拒绝。
DECODE_MEMBER_WITHOUT_ROLE = "member_has_no_role"


def _decode_roster_recipient(written: str, roster: Any) -> dict[str, Any] | None:
    """把模型写下的名册名 / 绝对编号解析成"这个地址对应哪个角色"（解码层的唯一实现）。

    口径只有一处：直接调调用方给的 `roster`（真身是 :func:`roster_addresses` —— 循环把
    `AgentLoop._address_of` 传进来）。本函数不认任何形状（点号名、绝对编号、大小写都
    不自己判），因此"点名册名"这条路只有一份解析实现。

    返回解析结果（`roster_addresses` 的那份 dict）或 `None`：`None` 表示这一次解码
    没有名册上下文（模块级单测直接调 `_decode_shape` / `_shape_of` 的那一档）⇒ 调用方
    按改前逐字相同的那条判据拒收。解析自己抛异常 ⇒ 返回 `roster_unavailable` 那一档
    （读不成不等于"没有这个人"，也不等于"名册校验通过"）。
    """
    if roster is None:
        return None
    try:
        got = roster(str(written or ""))
    except Exception as exc:  # noqa: BLE001 —— 读不成要如实说，不许折成"查过了没问题"
        return {"checked": False, "how": "roster_unavailable", "name": "", "task_id": "",
                "role": "", "candidates": [], "callable": "",
                "refused": "roster_unavailable",
                "error": f"名册寻址没跑成（{type(exc).__name__}: {exc}）"}
    return dict(got) if isinstance(got, Mapping) else None


def _decode_roster_problem(addr: Mapping[str, Any],
                           written: str) -> tuple[str, list[str], str]:
    """名册解析结果能不能翻成"收件箱认得的角色"：`(理由码, 候选, 那句话)`，码空 = 能。

    三档，各有各的码（处置方向不同，不许折平）：
    - 名册这一趟读不成（`roster_unavailable`）⇒ 同一码：不猜"没有这个人"，也不退回
      把编号原样写进 `to`（那会写进一个没人读的收件箱）；
    - 名册上没有这个地址（`not_in_roster`）⇒ `unknown_roster_name`；
      名册自己给的 `ambiguous_in_roster` / `member_retired` 原样带过来 —— "同名多匹配"
      与"已退役"是两种不同的事实，合并会让回执读不出处置方向；
    - 解析到了成员、但角色读不出来 / 不是收件箱认得的角色 ⇒ `member_has_no_role`。

    候选点名：歧义那一档是匹配到的那几个名册名（`candidates`），认不出那一档是
    "你能通话的是"（`callable`）—— 两处都写进那句话里，不许静默。
    """
    how = str(addr.get("how") or "")
    refused = str(addr.get("refused") or "")
    candidates = [str(x) for x in (addr.get("candidates") or [])]
    callable_line = str(addr.get("callable") or "")
    error = str(addr.get("error") or "")
    if refused == "roster_unavailable" or how == "roster_unavailable":
        return ("roster_unavailable", candidates,
                (f"名册这一趟不在手上（{str(addr.get('why') or addr.get('error') or '未给理由')}）"
                 f"⇒ 解析不了 {written or '（空）'} 指向谁；要么把收件人写成角色名，"
                 "要么等名册可读再发（名册没读成不等于'没有这个人'）"))
    if refused == "not_in_roster" or how == "not_in_roster":
        return (DECODE_UNKNOWN_ROSTER_NAME, candidates,
                (f"名册上没有 {written or '（空）'} 这个名字/编号 ⇒ 受控拒绝：不许按名字瞎发。"
                 f"你能通话的是：{callable_line or '（名册上没有人可通话）'}"))
    if refused:
        return refused, candidates, error or f"{written} 的名册解析受控拒绝（{refused}）"
    role = str(addr.get("role") or "")
    if not role or not _known_recipient(role):
        return (DECODE_MEMBER_WITHOUT_ROLE, candidates,
                (f"名册上 {written} 这一行读不出一个收件箱认得的角色（role={role!r}）⇒ "
                 "受控拒绝：原样投递会写进一个没人读得到的收件箱"
                 f"（你能通话的是：{callable_line or '（名册上没有人可通话）'}）"))
    return "", candidates, ""


def _decode_roster_outcome(written: str, roster: Any
                           ) -> tuple[dict[str, Any] | None, dict[str, Any], str]:
    """名册写法在解码层的唯一落点（`message` 与 `handoff` 两条通道共用）。

    返回 `(拒收载荷, 读数格, 那句话)`，三条出口由调用方按同一个顺序读：

    - `拒收载荷` 非空 ⇒ 受控拒绝：里面已经有 `to` / `refused` / `candidates` /
      `callable` / `error`，调用方原样返回（同一份拒绝码，不各写一套）；
    - `拒收载荷` 为空而 `读数格["role"]` 非空 ⇒ 解析到了那个角色：调用方把 `to`
      换成收件箱认得的角色、把读数格原样挂到 `roster_addressing` 上；
    - 两格都空 ⇒ 这一次解码没有名册上下文（`roster is None`：模块级单测直接调
      `_decode_shape` 的那一档）⇒ 调用方按改前的判据拒收。

    为什么抽成一处：`message` 与 `handoff` 的"名册名 / 绝对编号"必须是同一份解析、
    同一个拒绝码。改前只有 `message` 那一支接了名册解析，而 D-63 之后政策教的就是
    名册名 —— 手稿通道若不接，模型照政策写的那一句会被判非法（提示词教了一个框架
    不收的字面量，本仓反复记过的形态）。

    D-63 起读数格多带一格 `addressed_by`（`roster_name` / `task_id` /
    `role_fallback`）：回执上要能看出这一次是靠哪种写法定到收件人的。
    """
    addr = _decode_roster_recipient(written, roster)
    if addr is None:
        return None, {}, ""
    code, candidates, error = _decode_roster_problem(addr, written)
    if code:
        refused = {"to": str(written or ""), "refused": code,
                   "candidates": [str(x) for x in candidates],
                   "callable": str(addr.get("callable") or ""), "error": error}
        return refused, {}, f"{code}：{error}"
    return None, {"written": str(written or ""),
                  "name": str(addr.get("name") or ""),
                  "task_id": str(addr.get("task_id") or ""),
                  "role": str(addr.get("role") or ""),
                  "how": str(addr.get("how") or ""),
                  "addressed_by": str(addr.get("addressed_by") or "")}, ""


def _present_fields(raw: Mapping[str, Any], keys: Sequence[str]) -> dict[str, str]:
    """`keys` 里"给了非空值"的那几格：`{键: str(值)}`，每个键只取一次。

    为什么单独一格：`_decode_shape` 的 `summon` / `summon_many` 两支原先用
    `{k: str(raw.get(k)) for k in keys if str(raw.get(k) or "").strip()}` ——
    同一个键在一句里被 `.get` 两次（判空一次、取值再一次）。这里一趟取值、拿同一份
    判空，键序仍是 `keys` 的顺序（解码出的载荷键序因此逐字不变）。

    "非空"的判据逐字照旧：`raw.get(k) or ""` 后 `.strip()` 为真才算给了
    （None / 空串 / 全空白 / `0` / `False` 一律不算 —— 与原表达式同为假值）。
    """
    out: dict[str, str] = {}
    for k in keys:
        got = raw.get(k)
        if str(got or "").strip():
            out[k] = str(got)
    return out


def _decode_shape(data: Mapping[str, Any], *,
                  roster: Any = None) -> tuple[str, Mapping[str, Any], str]:
    """规范形态的解码：一次只说一件事，取的那个键必须是 `SHAPES` 里的一种。

    清单与条数以 `SHAPES` 为唯一来源，本处不重抄第二份 —— 这里原先手抄的形状条数
    与 `SHAPES` 不一致，漏掉的正是 `handoff`（手稿落行的唯一入口：真机 1542 行手稿里
    967 行由框架派生、模型自写 0 行，而正典表里看不见它）。别名只负责把扁平形态
    改写成这里认的形态。

    两段式（业主 2026-10-21）：`accept_proposal` / `reject_proposal` 这两个受控字段
    由这一步的解码带过去 —— 解码是白名单，漏带就等于"父说了接受、框架没听见"，
    而那在读数上与"父还没表态"完全一样。两个名字的真身只在 `secretary`（唯一来源，
    本处延迟导入）：这里不解码它们的内容，只保证它们活得过去。

    `roster`（2026-10-22，业主「按编号沟通」）：`message.to` 除了角色名 / M / `ALL`
    之外还认名册名（`B1`）与绝对台账号 —— 判据与解析都走调用方给的 `roster`
    （真身是 `roster_addresses`，本处不另写一份形状判断），解析出来的角色才进 `to`
    （收件箱按角色收），原写法与解析结果留在 `roster_addressing` 里供回执对账。
    认不出 / 有歧义 / 名册读不成 ⇒ 受控拒绝码 + 候选点名（见 `_decode_roster_problem`）。
    """
    accept_field, reject_field = _proposal_fields()

    present = [k for k in SHAPES if k in data]
    if len(present) != 1:
        # 三问都要答：哪条规则（一步只说一件事）、给了什么（同时出现的键逐字回显）、
        # 下一步真的存在吗 —— 有：只留一个键，另一个挪到下一步。旧文案只说"重说一次"，
        # 模型不知道**该删哪个**，于是原样重发（真机第二趟就是这一族把整趟判死的）。
        if present:
            return "", {}, (f"一次只能说一件事：同时出现 {present} ⇒ 只保留一个键"
                           f"（可选的形状：{'、'.join(SHAPES)}），把另一件事拆成下一步再说")
        return "", {}, (f"认不出的形状（键：{sorted(data)}）⇒ 这一步只许有一个键，"
                        f"取 {'、'.join(SHAPES)} 之一；键名写错就照上面的清单改一个")
    key = present[0]
    value = data[key]
    if key == "tool":
        if not isinstance(value, str) or not value:
            return "", {}, "tool 必须是一个工具名字符串"
        args = data.get("args") or {}
        if not isinstance(args, Mapping):
            return "", {}, "args 必须是一个对象"
        return key, {"name": value, "args": dict(args), "why": str(data.get("why") or "")}, ""
    if key == "summon":
        if not isinstance(value, Mapping):
            return "", {}, "summon 必须是一个对象"
        role = str(value.get("role") or "")
        action = str(value.get("action") or "")
        if role not in S.ROLES:
            return "", {}, f"角色名 {role!r} 不在 {S.ROLES} 里"
        params = value.get("params") or {}
        if not isinstance(params, Mapping):
            return "", {}, "summon.params 必须是一个对象"
        # S1k-2/S1k-3（名册口径）：`brief` / `name` / `reuse` 三格要带过去 ——
        # 这里原先返回的是写死的键集，于是提示词教了这三格、解码器却把它们丢了
        # （S1k-3 的判据当场抓出来：`roster_problem` 永远是"没给一句任务简介"）。
        # 只在给了的时候带上，老载荷的键集因此一个字节不变。
        # 2026-10-16（S2「M 只派活」）：`task` 也要带过去 —— 广告面（`llmseam.META_FUNCTIONS`）
        # 它是"不点动作时必填的那件活"，解码器丢它 ⇒ 模型写了活、框架说"你没写活"。
        # 判据 `tests/test_native_tool_calls.py::test_every_advertised_key_survives_the_decoder`
        # 当场抓出这一条（它就是为这种"广告一份、解码另一份"设的）。
        extra = _present_fields(value, ("brief", "name", "reuse", "task"))
        # 两段式（业主 2026-10-21）：确认/拒绝那两个受控字段要带过去 ——
        # 这一步的解码是白名单，不带就等于"父说了接受、框架没听见"，
        # 而那在读数上与"父还没表态"长得一样（同一族缺陷见上面 `brief`/`task` 那两段）。
        # 只在给了的时候带：老载荷的键集因此一个字节不变。
        # 字段名不在这里另写一份：真身在 `secretary`（延迟导入 —— 那个模块在装秘书那一侧
        # 才需要，本模块在解码这一步只需要两个字符串）。
        extra.update(_present_fields(value, (accept_field, reject_field)))
        # S1g：动作声明里的参数被摆在了顶层（不在 `params` 里）时，别再静默丢掉它们
        # —— 今天这条路把它们丢在校验之前，于是模型看到的是「缺必填参数」，而那个值
        # 明明就在它写的那一句话里。带两类：① 声明过的键；② 名字写错、但按唯一候选
        # 能折算到某个声明键的那些（原名带过去，改名是秘书的事 —— 它要落账
        # "模型写错了哪个键"）。顶层别的键一个都不带：payload 是会落台账的形状，
        # 宽一格要有判据守着。真正的"收进 params"由秘书洗格式做
        # （`secretary.wash_delegation`）：没接秘书时这几个键是惰性的
        # （`conductor.summon` 只看 `params`），老行为逐字不变。
        extra.update(_carried_top_level_params(role, action, value, params))
        return key, _with_notify({"role": role, "action": action, "params": dict(params),
                                  "why": str(value.get("why") or ""), **extra}, value), ""
    if key == "summon_many":
        if not isinstance(value, Mapping):
            return "", {}, "summon_many 必须是一个对象（{\"targets\": [...]}）"
        targets = value.get("targets")
        if not isinstance(targets, (list, tuple)) or not targets:
            return "", {}, "summon_many.targets 必须是一个非空数组"
        clean: list[dict[str, Any]] = []
        for i, item in enumerate(targets):
            if not isinstance(item, Mapping):
                return "", {}, f"summon_many.targets[{i}] 必须是一个对象"
            role = str(item.get("role") or item.get("target_role") or "")
            action = str(item.get("action") or "")
            if role not in S.ROLES:
                return "", {}, f"summon_many.targets[{i}].role={role!r} 不在 {S.ROLES} 里"
            params = item.get("params") or {}
            if not isinstance(params, Mapping):
                return "", {}, f"summon_many.targets[{i}].params 必须是一个对象"
            # S1k-4：一批派活的目标也各带自己的名册三格（只在给了的时候带，
            # 老载荷的键集因此不变）—— 与 `summon` 那一支同一口径。
            item_extra = _present_fields(item, ("brief", "name", "reuse", "task"))
            # S1g：与 `summon` 那一支同一口径（声明里的参数被摆在目标顶层 ⇒ 别静默丢）。
            item_extra.update(_carried_top_level_params(role, action, item, params))
            clean.append({"role": role, "action": action, "params": dict(params),
                          "instance": str(item.get("instance") or ""),
                          "input_key": str(item.get("input_key") or ""),
                          **item_extra})
        out: dict[str, Any] = {"targets": clean, "why": str(value.get("why") or "")}
        # 两段式：一批也能整批请示/确认（与 `summon` 同一口径，只在给了的时候带）。
        out.update(_present_fields(value, (accept_field, reject_field)))
        return key, _with_notify(out, value), ""
    if key == "ask_user":
        if not isinstance(value, Mapping):
            return "", {}, "ask_user 必须是一个对象"
        question = str(value.get("question") or "").strip()
        if not question:
            return "", {}, "ask_user 得有一个 question"
        options = value.get("options") or []
        if not isinstance(options, (list, tuple)):
            return "", {}, "ask_user.options 必须是数组"
        timeout = value.get("timeout_sec")
        if timeout is not None and not isinstance(timeout, (int, float)):
            return "", {}, "ask_user.timeout_sec 必须是数字"
        # 选项两种形状都收（`userio.coerce_option`）：裸字符串是旧形状，
        # 也是 `llmseam.META_FUNCTIONS` 那张函数面 schema 今天唯一广告的形状；
        # `{"label", "description"}` 是新形状（DSH 的选项形状）。
        # 归一化放在这里而不是留给 `ask_user`：这一步的 payload 会被原样落进
        # `agent_step` 事件，事件里当然要存规范形状，否则事后读不出"当时给了什么选项"。
        return key, {"question": question,
                     "header": str(value.get("header") or ""),
                     "options": [U.coerce_option(x).to_dict() for x in options],
                     "multi_select": bool(value.get("multiSelect")
                                          or value.get("multi_select")),
                     "timeout_sec": float(timeout) if timeout is not None else None}, ""
    if key == "note":
        text = value if isinstance(value, str) else str((value or {}).get("text") or "")
        if not text.strip():
            return "", {}, "note 得有一句话可写"
        return key, {"text": text.strip()}, ""
    if key == "message":
        if not isinstance(value, Mapping):
            return "", {}, "message 必须是一个对象"
        written = str(value.get("to") or "")
        # `to` 的合法集合 = 八个角色 ∪ 主控 M ∪ 公共频道。M 必须在内（2026-09-30 真机修）：框架自己的
        # 代唤通道 `_request_relay` 就用 `to=S.CONDUCTOR_ROLE`（= "M"），而这里原来只认 `S.ROLES`（A–H，
        # 不含 M）⇒ 提示词教角色"直接发给 M"、角色照做却被判 `invalid`（场景 G 白扔一步：那条只该主控看到的
        # 申请被广播），而 `read_messages(role="M")` 本来就收 `to="M"` 的留言。
        # 公共频道只有一个写法 `ALL`（`message` / `handoff` / `notify` 三条通道都从
        # `_is_all_recipient` 那一处判 —— 不许各写一份）。
        to = _recipient_for_channel(written)      # 归一成 `ALL` / 大写角色名
        if not _known_recipient(to):
            # 2026-10-22（业主「按编号沟通」）：`_known_recipient` 之外还认名册名与
            # 绝对台账号 —— 判据与解析都在 `roster_addresses`（经 `roster` 传进来），
            # 这里只负责"翻成谁"与受控拒绝码。改前这些写法一律被判 invalid / bad_args
            # ⇒ 模型照提示词写 `to="B1"` 一步也发不出去，而名册那一层明明支持它。
            # D-63（2026-10-24 业主：「现在怎么还有to谁的写法？已经是名册机制了！」）：
            # 这段解析与 `handoff` 那一支共用同一个落点（`_decode_roster_outcome`）。
            refused, marker, problem = _decode_roster_outcome(written, roster)
            if refused is not None:
                return key, refused, problem
            role = str(marker.get("role") or "")
            if not role:
                return "", {}, (f"收件人 {to!r} 既不是角色（{S.ROLES}）、也不是主控 "
                                f"{S.CONDUCTOR_ROLE}、也不是公共频道 {ALL}")
            # 原写法 + 解析结果（读数要能对回原稿）。`to` 已经是收件箱认得的角色：
            # 收件箱按角色收，把 B1 原样写进 `to` 只会得到一条没有进程读得到的留言
            # （业主 2026-10-22 的原话）。读数格在 `_decode_roster_outcome` 里造，
            # 这里不另拼一份（两份会漂）。
            return key, {"to": role,
                         "subject": str(value.get("subject") or "（无标题）"),
                         "body": str(value.get("body") or ""),
                         "reply_to": str(value.get("reply_to") or ""),
                         "roster_addressing": marker}, ""
        return key, {"to": to, "subject": str(value.get("subject") or "（无标题）"),
                     "body": str(value.get("body") or ""),
                     "reply_to": str(value.get("reply_to") or "")}, ""
    if key == "handoff":
        # 交接手稿（`draft/37` §134，用户口径）：交接工作前「写一份手稿」（编号由脚本分配），
        # 留言只传编号 + 一句简要描述。
        #
        # 为什么做成一种「循环形状」而不是工具：手稿的文件名要写"谁给谁"
        # （`0007-DtoF.md`），而工具层拿不到调用者的身份（注入的 deps 是装配期的，
        # 不含 per-call 的 role）。循环自己知道 `self.role`，所以这条协议放在这里最自然；
        # 读/列仍然做成工具（不需要身份）。
        #
        # 为什么「由框架」把留言合出来（而不是让模型自己再发一条 message）：
        # 用户原话"就传个编号感觉有点尬，可以再附一句简要描述" —— 那一句话是 `summary`
        # （`draft/39` §C2 的正名）；旧名 `brief` / `title` 仍然接受，三者取第一个非空的。
        if not isinstance(value, Mapping):
            return "", {}, "handoff 必须是一个对象"
        to = str(value.get("to") or "")
        # 公共频道只有一个写法 `ALL`（`_known_recipient` / `_recipient_for_channel` 是它
        # 唯一那份判据）。改前这里只收另一条通道习惯用的那个写法，而拒信自己教的正是
        # `ALL`、`JSON_TAIL` 的骨架也写 `<伙伴/M/ALL>` ⇒ 模型照提示词写 `ALL` 会被拒，
        # 被拒后拿到的改法还是 `ALL`，同一步能连撞两次（那正是"提示词教了一个框架不收的
        # 字面量"）。现在三条通道认的是同一件事，也就没有第二份词表可写。
        #
        # D-63（2026-10-24 业主：「现在怎么还有to谁的写法？已经是名册机制了！」）：
        # 名册名 / 绝对编号也是这一格的合法写法 —— 与 `message` 共用同一个解析落点
        # （`_decode_roster_outcome`）。手稿台账的收件人面仍然是角色（`manuscripts` 的
        # 主键口径），所以解析到成员之后 `to` 写它的角色、原写法进 `roster_addressing`；
        # "这一条通知落到哪个实例的板上"由 `_do_handoff` → `_handoff_address` 决定
        # （那一步用的是原写法，不是这里的角色）。
        roster_marker: dict[str, Any] = {}
        if not _known_recipient(to):
            refused, marker, problem = _decode_roster_outcome(to, roster)
            if refused is not None:
                return key, refused, problem
            role = str(marker.get("role") or "")
            if not role:
                return "", {}, (f"收件人 {to!r} 既不是角色（{S.ROLES}）、也不是主控 "
                                f"{S.CONDUCTOR_ROLE}；名册名 / 绝对编号要在名册上下文里解析"
                                f"（广播 `{ALL}` 已退场，会被受控拒绝 `{BROADCAST_RETIRED}`）")
            to = role
            roster_marker = marker
        summary = (str(value.get("summary") or "").strip()
                   or str(value.get("brief") or "").strip()
                   or str(value.get("title") or "").strip())
        body = str(value.get("body") or "").strip()
        if not summary:
            return "", {}, ("handoff 需要 summary（一句话：它就是留言里那句 "
                            "`[手稿 NNNN] <summary>`；旧名 title/brief 也认）")
        if not body:
            return "", {}, ("handoff 需要 body（正文）—— 空手稿是「我交接了」的假证据，"
                            "而这一层存在的全部意义就是可溯源")
        refs = value.get("refs") or []
        if not isinstance(refs, (list, tuple)):
            return "", {}, "handoff 的 refs 必须是编号数组"
        ret = {"to": _recipient_for_channel(to), "summary": summary,
               "body": body,
               "refs": [str(x) for x in refs],
               # `R2b-⑲`：带了这一格 ⇒ 走秘书的 `handoff_revise`（订正某一号，
               # 旧行保留）。它是可选键：不填就是新增（旧行为逐字不变）。
               "revises": str(value.get("revises") or "").strip(),
               "why": str(value.get("why") or "")}
        if roster_marker:
            # 只在原写法是名册写法时才加这一格：老载荷的键集因此一个字节不变
            # （与 `notify` / `blocked` 那些"给了才带"的键同一条纪律）。
            ret["roster_addressing"] = roster_marker
        return key, ret, ""
    if key in ("retire", "roster", "interrupt"):
        # 名册面的两个形状（S1k-2 加进 `SHAPES`、S1k-3 的判据直接打在 `_do_retire` /
        # `_do_roster` 上）—— 解码器当时漏了这两支，于是它们一路掉进下面那个
        # `final` 兜底：真机实测（M2 的 K1 探针，2026-10-09）模型写
        # `{"retire": {"name": "D1"}}`，落成 payload `{"final": "{\"name\": \"D1\"}"}`，
        # `_do_retire` 读不到 `name` ⇒ 连拒 6 次「要退谁：`name` 是名册名，不能空」、
        # 12 步用尽。单测全绿（它们绕过了 `_shape_of`），只有真跑抓得到 ——
        # 这正是"M2 必须含一次真机探针"这条要求的价值。
        if not isinstance(value, Mapping):
            return "", {}, f"{key} 必须是一个对象"
        if key == "retire":
            name = str(value.get("name") or "").strip()
            if not name:
                return "", {}, ("retire 需要 `name`（名册名，例如 \"D1\"）："
                                "「要退谁」只能用名册名说，绝对编码不是父子之间的指称")
            return key, {"name": name}, ""
        if key == "interrupt":
            # S-H（裁定 14）：与 `retire` 同一条指称纪律 —— 名册名，不是台账号。
            name = str(value.get("name") or "").strip()
            if not name:
                return "", {}, ("interrupt 需要 `name`（名册名，例如 \"D1\"）："
                                "「要停谁」只能用名册名说，绝对编码不是父子之间的指称")
            return key, {"name": name}, ""
        of = str(value.get("of") or "self").strip() or "self"
        # `of` 只做"是不是字符串"这一层：可见面由读侧判（`_do_roster` 对越界的名字
        # 受控拒绝并点名"越界"）—— 解码器预判"这个名字算不算数"会把两件事混起来，
        # 而其中一件（我能不能看）只有读侧知道。
        #
        # `scope`（S-H 裁定 14 的"全树"那一档）必须原样带过：它此前在解码器这一层被丢掉，
        # 于是提示词里写的 `scope="descendants"` 在协议上不可达 ——
        # 读侧 `_do_roster` 支持它、原生工具面的 schema 也补了它、秘书那一侧的正控也测过，
        # 断的只有这一条缝（业主 2026-10-11 口径：一切以代码为参考 ⇒ 把代码自己的意图接通）。
        # 取值合法性仍归读侧判（不认的值当场拒绝），与 `of` 同一条分工。
        # 空串不写进 payload：`{"of": …}` 的形状保持不变（老路径逐字节不变）。
        scope = str(value.get("scope") or "").strip()
        return key, ({"of": of, "scope": scope} if scope else {"of": of}), ""
    final = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    payload: dict[str, Any] = {"final": final,
                               "evidence": [str(x) for x in (data.get("evidence") or [])]}
    if data.get("notify") is not None:
        # `notify` 原样带过：它的校验统一在 `notify_reading` 里做（那一层才知道角色、
        # 才知道这是连续第几次被打回 —— 而"打回"要附四件事的警告，警告的措辞只有一处）。
        # 解码器只负责"认出了 final 这个形状"（纯函数、可单测）。
        payload["notify"] = data.get("notify")
    if data.get("blocked") is not None:
        # 业主 2026-10-09 的第四句：层层上报困难会带来一种停机状态 ——
        # 所有活跃子代理都是 blocked。子代理用它自己的收工那句话声明"我这趟卡住了"：
        # `{"final": "...", "blocked": {"what": "...", "why": "..."}}`。
        # 只在给了的时候带过（与 `notify` 同一纪律：恒为空的键会让"没声明"与"声明了空"
        # 长得一样），校验与落痕都在 `_execute` 那一层（`note_blocked`）。
        payload["blocked"] = data.get("blocked")
    if data.get("not_consumed") is not None:
        # 业主裁定（父必须处理子产出）的如实声明那一格：父在收工那句话里显式写
        # `"not_consumed": [{"task_id": …, "code": …, "why": …}]`。
        # 解码器只做"认出了这个键、原样带过"（与 `notify` / `blocked` 同一纪律：
        # 恒为空的键会让"没声明"与"声明了空"长得一样）；受控理由码与
        # "这个 task_id 是不是这趟真的派过的"在 `summon_consumption` 里判 ——
        # 那里才知道这一趟派过什么（解码器是纯函数，判不了）。
        payload["not_consumed"] = data.get("not_consumed")
    return key, payload, ""


#: `final.notify` 的字段表（`draft/39` §3.2）：`to` / `summary` / `body` 必填，`refs` / `why` 可选。
NOTIFY_FIELDS: tuple[str, ...] = ("to", "summary", "body", "refs", "why")


def _declared_params(role: str, action: str) -> list[str]:
    """`(角色, 动作)` 声明里的参数键名（读不到 ⇒ 空列表 = 这一格判不了，不是"没有参数"）。

    用途只有一处（S1g）：解码派活形状时，把被摆在顶层的声明参数带上，
    别让它们在校验之前就消失。空列表在这里只意味着"不带任何顶层参数"，
    也就是今天的行为 —— 读不到声明绝不等于"这些键不合法"。
    """
    try:
        spec = C.find_action(str(role), str(action))
    except Exception:  # noqa: BLE001 —— 声明读不到不是"没有这个动作"
        return []
    try:
        props = dict(getattr(spec, "params", None) or {}).get("properties") or {}
    except Exception:  # noqa: BLE001
        return []
    return [str(k) for k in props]


def _carried_top_level_params(role: str, action: str, raw: Mapping[str, Any],
                              params: Mapping[str, Any]) -> dict[str, Any]:
    """顶层那些其实是参数的键（S1g）：声明过的 + 名字写错但唯一候选能折算的。

    值原样带走、键原名带走 —— 改名与落账都归秘书（它要写清"模型写错了哪个键"）。
    候选算法与秘书用的是同一份（`secretary.declarations_candidates` →：
    `tools.base.candidate_tool_names`），不在这里另写一份。
    """
    props = _declared_params(role, action)
    if not props:
        return {}
    from .secretary import declarations_candidates

    taken: dict[str, Any] = {}
    for prop in props:
        if prop in params or prop in ("name", "params"):
            # `name` / `params` 这两格是形状自己的（名册名 / 参数容器），
            # 同名参数不许把它们顶掉（`E.run_experiment` 恰好声明了这两个名字）。
            continue
        if raw.get(prop) is not None:
            taken[prop] = raw.get(prop)
    for key in raw:
        if key in taken or key in params or key in _SHAPE_PROTOCOL_KEYS:
            continue
        cand = declarations_candidates(str(key), props)
        if len(cand) == 1:
            taken[str(key)] = raw.get(key)      # 原名带着（改名是秘书的事）
    return taken


#: 形状协议自己的键（不是动作参数）：顶层带这些键不算"参数摆错了地方"。
#: 与 `secretary.Secretary._SHAPE_KEYS` 是同一份口径的解码侧副本 ——
#: 那边管"折叠时跳过谁"，这边管"压根不带谁"，两处不同名会被读成两件事。
_SHAPE_PROTOCOL_KEYS: tuple[str, ...] = ("role", "action", "params", "brief", "name",
                                         "reuse", "input_key", "instance", "targets",
                                         "notify", "why", "shape_alias", "tool", "args",
                                         # 两段式的确认/拒绝：它们是协议字段，
                                         # 既不是动作参数，也不许被折算进 `params`
                                         # （真身见 `secretary.ACCEPT_PROPOSAL` / `REJECT_PROPOSAL`）。
                                         "accept_proposal", "reject_proposal")


def _with_notify(payload: dict[str, Any], raw: Mapping[str, Any]) -> dict[str, Any]:
    """把派活形状里的 `notify` 原样带进 payload（没有这个键就一个字节都不加）。

    为什么不总是加一个 `notify: None`：payload 是落台账的形状，多一个恒为 None 的键
    会让"模型没填"与"框架没接住"在记录上长得一样；而且历史上按 payload 逐键比对的判据
    会因此集体变红（那是判据在替我们守"形状不许悄悄变宽"）。
    """
    if raw.get("notify") is None:
        return payload
    return {**payload, "notify": raw.get("notify")}


def _is_all_recipient(token: Any) -> bool:
    """这个写法是不是"给所有人"（`ALL`，大小写不敏感；legacy 写法折算后也算）。

    legacy 那一支走的是 `_legacy_all`（读旧数据用），所以判据本身只有一条：
    `_legacy_all(token).upper() == ALL`。
    """
    return _legacy_all(token).upper() == ALL


def _broadcast_retired_refusal(*, to: Any, shape: str) -> dict[str, Any]:
    """写入口对 `to=ALL` 的受控拒绝（`{}` = 放行）—— 唯一一处产生 `broadcast_retired`。

    三个发出口（`_do_message` / `_outbound_hook` / `_do_handoff`）都先问它，谁也不许
    自己写一份"收件人是不是广播"的比对（判据是 :func:`_is_all_recipient`，旧写法
    `#public` / 小写 `all` 也算）。框架自己也不再补 `ALL` 缺省：`_dispatch_notify` /
    `_derived_dispatch_notify` 的多目标留痕改成逐目标拆条或交给主控。

    退场来历只说这一次：2026-11-16 工具面（「广播工具…全面退场」）→ 2026-11-20
    通道面（「确认没用的东西就删」+「收件人必须是实例」）→ 2026-11-25 写侧代码。
    读侧一个字没动：`_legacy_all` 仍把旧写法折成 `ALL`，`read_messages` /
    `message_source` 照旧读得出历史行（兼容不许破）。
    """
    if not _is_all_recipient(to):
        return {}
    error = (f"广播已退场（受控拒绝 `{BROADCAST_RETIRED}`）：`to={ALL}` 不再是一个收件人 —— "
             "这一条一个字节都没落盘（受控拒绝不是「稍后再试」）。")
    base: dict[str, Any] = {
        "ok": False, "to": str(to or ""), "refused": BROADCAST_RETIRED,
        "addressing": {"checked": True, "how": BROADCAST_RETIRED,
                       "refused": BROADCAST_RETIRED, "to": str(to or ""),
                       "addressed_by": "",
                       "why": "广播通道已退场：收件人必须是具体实例（名册名 / 绝对编号）或主控 M 的本号"},
        "error": error, "how_to_fix": _BROADCAST_RETIRED_HOW_TO_FIX,
    }
    if shape == "handoff":
        return {**base, "handoff": "未写成",
                "note": ("这一条受控拒绝：手稿一行没写、留言一条没发"
                         "（受控拒绝不是「稍后再试」）")}
    return {**base, "message": "未发出", "receipt": "unknown"}


def _known_recipient(token: Any) -> bool:
    """收件人写法认不认（大小写不敏感；`ALL` 算"给所有人"）。

    这一格只回答"写法认不认"（解码层用），不回答"能不能发"：`ALL` 认，但写入口会以
    :func:`_broadcast_retired_refusal` 受控拒绝它 —— 两件事分开，拒信才带得动
    "改点具体的人"那一句。
    """
    want = str(token or "").strip()
    return _is_all_recipient(want) or want.upper() in {r.upper() for r in (*S.ROLES,
                                                                          S.CONDUCTOR_ROLE)}


def message_admission(role: str, to: str, reply_to: str = "") -> str:
    """私聊的准入判据（唯一一份实现）：通过返回空串，不通过返回那句理由。

    为什么抽成模块级函数（而不是留在 `_do_message` 里、让秘书自己再抄一份）：
    `message` 是结构化交互 ⇒ 秘书要接管它（所有者的裁定），而秘书住在 `secretary.py`。
    它若自己写一遍"`to in partners_out(role)`"，两份判据漂了没有任何东西会红 ——
    这正是本仓反复登记的形态（同一件事两份实现）。所以秘书那一侧靠依赖注入
    拿这个函数（`Secretary.optimize_outbound(..., admission=message_admission)`），
    它的文件里不出现 `partners_out`（判据：`tests/test_secretary.py` 用 AST 扫）。

    `reply_to` 非空 ⇒ 放行：那是"回一条已经存在的对话"，协作边早在对方开口时成立过。
    `ALL`（广播）在**活写入口**已经被 `_broadcast_retired_refusal` 拒掉；这一层仍认它，
    只因为 `_message_legacy`（判据对照的旧管道）直接调本函数 —— 那是死默认值，不是活路。
    """
    to = _legacy_all(to)
    if to == ALL:
        return ""
    allowed = (to in AP.partners_out(role) or role in AP.partners_out(to) or bool(reply_to))
    if allowed:
        return ""
    return (f"{role} 与 {to} 之间没有协作边（{role} 能叫的是 {sorted(AP.partners_out(role))}）"
            f"⇒ 私聊不成立；要指定收件人就点名册名/绝对编号，要跟主控说话就写 M 的本号。")


def _callable_members(secretary: Any, *, owner: str
                      ) -> tuple[list[dict[str, Any]], str]:
    """我「能通话的人」 = 我的父 + 我的子（「只有这些编号能通话」）。

    返回 `(成员, 问题)`；问题非空 ⇒ 名册这一格没读成（调用方按 `roster_unavailable` 处理 —— 不许当成"名册里一个人都
    没有"，那会把一次读失败变成一次静默的按角色名投递）。每个成员：
    `{"kind": "parent"|"child", "name", "task_id", "role", "brief", "retired"}`，`task_id` 是「绝对编号」，
    `name` 是名册名（父的名册名记在祖父的名册里，由 `roster_view` 的 `parent` 那一格换算好；读不到就是空串）。

    三件刻意的事：只读 `roster_view(owner=我自己)` 这一份（父在 `parent`、子在 `rows`，不另造视图）；`limit` 给到极
    大（默认只回 20 行，用默认值数匹配会在第 21 个子代理上悄悄数错，`more` 是读数不是判据）；父的 `checked` 为假（台
    账读不成 / 我这一行不在台账里）⇒ 集合「不完整」⇒ 报问题而不是"没有父"（少一个成员会变成一次「误拒」，与"多放进来
    一个"一样错）。
    """
    try:
        view = secretary.roster_view(owner=str(owner or ""), limit=1_000_000)
    except Exception as exc:  # noqa: BLE001 —— 读不成要如实说
        return [], f"名册读不成（{type(exc).__name__}: {exc}）"
    if not view.get("checked"):
        return [], f"名册没读成（{view.get('reason') or '未给理由'}）"
    parent = dict(view.get("parent") or {})
    if not parent.get("checked"):
        return [], (f"父是谁没读成（{parent.get('why') or '未给理由'}）"
                    "⇒ 能通话的集合不完整（不许当成'没有父'）")
    members: list[dict[str, Any]] = []
    if str(parent.get("task_id") or ""):
        members.append({"kind": "parent", "name": str(parent.get("name") or ""),
                        "task_id": str(parent.get("task_id") or ""),
                        "role": str(parent.get("role") or ""), "brief": "",
                        "retired": False})
    for r in view.get("rows") or []:
        members.append({"kind": "child", "name": str(r.get("name") or ""),
                        "task_id": str(r.get("task_id") or ""),
                        "role": str(r.get("role") or ""),
                        "brief": str(r.get("brief") or ""),
                        # `status` 的四档里 `retired` 是唯一"不许再被寻址"的那一档；
                        # `running`/`idle`/`ready` 都还叫得应（板项会等它下次进循环）。
                        "retired": str(r.get("status") or "") == "retired"})
    return members, ""


def _callable_line(members: Sequence[Mapping[str, Any]]) -> str:
    """「你能通话的是：…」那一句（受控拒绝的拒信里必须给的那一份名单）。"""
    live = [m for m in members if not m.get("retired")]
    if not live:
        return "（这张名册上没有一个可通话的人：先派活，名下才会有子代理）"
    parts = []
    for m in live:
        mark = "父" if str(m.get("kind") or "") == "parent" else "子"
        parts.append(f"{mark} {m.get('name') or '（无名）'}（{m.get('task_id')}）")
    return "、".join(parts)


#: 探针读数里「这一条按名册投得成投不成」的那几格（成功的一档挪进 `addressing.roster_probe`）。
_ROSTER_PROBE_KEYS: tuple[str, ...] = ("checked", "how", "refused", "error", "why")

#: 名册不可用时私聊的拒信（理由码沿用读数取值 `roster_unavailable`，不新造词）。
#:
#: 为什么写死一句而不是每个分支各写一句：这一档的判据是同一个（名册读不出来 ⇒ 不校验就不许
#: 开私聊），拒信要回答的也是同一个问题「那我该怎么办」。分支只补"为什么读不出来"。
_ROSTER_UNAVAILABLE_REFUSAL = (
    "名册不可用 ⇒ 私聊不投递（fail-closed：读不出名册时不许按角色名开私聊 —— "
    "那是「没校验」，不是「校验通过」）。上行给父（escalate / 步数上报 / 请代唤）"
    "与手稿的角色级通道不受影响：它们的收件人不是按名册挑出来的")


def delivery_addressing(base: Mapping[str, Any], addr: Mapping[str, Any]) -> dict[str, Any]:
    """成功那一档的 `addressing`：只讲「这一条实际怎么投的」，名册探针另起一格。

    为什么不能把 `addr` 原样合进成功的结果：`to` 写角色名、
    而那个角色不在我的名册上时，探针给的是 `refused="not_in_roster"` 加一句拒信；
    角色级那一支（按协作边）本来就能把这一条发出去 —— 于是同一个 `addressing` 里
    `ok=true` 与 `refused="not_in_roster"` 并存。走 `ok` 的判据不会因此误判，但事后
    按 `addressing.refused` 统计「被拒几条」的人会把成功的一步算进被拒。

    两种修法（清空 / 另起一格）里选后者：`refused` 与 `error` 从 `addressing` 移出，
    探针的整份读数原样进 `addressing.roster_probe` —— 「为什么这次能发给非名册收件人」
    这句话必须还读得到（收紧规则不等于把理由抹掉）。探针没有拒绝时那一格不出现
    （成功的一步不为空读数长出一个键）。

    `addressed_by`（`roster_name` / `task_id` / `role_fallback` /
    `role_dispatch` / `channel`）留在成功那一档的 `addressing` 里：它不属于"被拒"，
    而是"这一条是靠哪一种写法定到收件人的" —— 抹掉它，兼容档（角色代号兜到的那些）
    就数不出来了。它也不进 `roster_probe`：那是"名册探针怎么答的"，与"最终用了哪一档"
    是两个问题。
    """
    merged = {**base, **addr}
    out = {k: v for k, v in merged.items() if k not in ("refused", "error")}
    probe = {k: merged.get(k, "") for k in _ROSTER_PROBE_KEYS}
    if str(probe.get("refused") or "") or str(probe.get("error") or ""):
        out["roster_probe"] = probe
    return out


def roster_addresses(secretary: Any, *, to: str, owner: str = "",
                     my_task_id: str = "", sender: str = "") -> dict[str, Any]:
    """把收件人写法 `to` 解析成"名册上的那个成员"。

    口径：名册 = 自己的父与子（含绝对编号），「只有这些编号能通话」，其余 `to` 一律拒收（不许按角色名随便
    发）。可接受的写法三种，且三种都必须落在"父 ∪ 子"里：①绝对编号（`task_id`，第一公民）；②名册名（`F1` /
    `D1`）；③角色名（`F`，只作便利写法 —— 名册内唯一匹配才算，匹配到 0 个或多个都拒）。
    返回三态（不许折平）：`checked`（名册读成了没有，`False` 不等于"名册里没有这个人"）、`how`（这一条为什么这么投）、
    `kind`/`name`/`task_id`/`role`（解析到的成员）、`candidates`（同名多匹配时全部的候选名册名）、`callable`（「你能通
    话的是：…」，每一张拒信都带它）、`refused`（受控拒绝的理由码，空串 = 没拒）、`error`（给人/给模型读的那句拒信）。
    `how` 的取值（每一个都由某一行产出，没有死取值）：`outside_roster`（① `ALL` —— 2026-11-25
    复核：写入口在寻址之前就受控拒绝它，本判据够不到；这一支留着只为"万一将来有调用方绕过写
    入口"时的三态读数，以及老管道 `_message_legacy` 的对照；②用户；③主控 M —— 代唤协议逐字
    要求任何角色都能把申请发给它；外加主控当发信人时按角色名派活
    /通知那一档）、`roster_unavailable`（没有秘书 / 没有台账号 / 名册读不成 ⇒ 私聊「不投递」：
    这一档带 `refused="roster_unavailable"` 与一句拒信，调用方按受控拒绝处理 —— fail-closed：名册读不出来
    就不投递，不退回按角色名照发）、`parent` / `child`
    （解析到了 ⇒「只投那一个」）、`member_retired`（已退役 ⇒ 受
    控拒绝：名字永久不复用）、`not_in_roster`（不在"父 ∪ 子"里 ⇒ 受控拒绝）、`ambiguous_in_roster`（角色名或
    绝对编号匹配到多个 ⇒ 受控拒绝 + 列候选，「不替你挑一个」）。
    这一格「只判"发给谁"」，不判"能不能发"：协作边准入仍是 `message_admission` 那一份唯一实现。

    ## `addressed_by`

    这一格回答「这一次的收件人是靠哪一种写法定下来的」，取值与产出它的那一行一一对应：

    | 取值 | 含义 | 落到哪里 |
    |---|---|---|
    | `task_id` | 写的是绝对编号（第一公民） | 那个实例 |
    | `roster_name` | 写的是名册名（`D1`） | 那个实例 |
    | `role_fallback` | 写的是角色代号，而该角色在册恰好一个 | 那一个实例（兼容档） |
    | `role_dispatch` | 写的是角色代号、发信人是主控 M、而此刻在册 0 个 | 角色通道（派活/通知） |
    | `channel` | `ALL` / 用户 / 主控 M | 频道（不归名册管） |
    | 空串 | 没有解析到任何收件人（含全部受控拒绝） | 无 |

    为什么必须有这一格：没有它，"按名册名发"与"按角色代号发"在回执上长得一样 ——
    `how` 都是 `parent` / `child`，读的人分不出这一次到底用的是哪一档，于是
    「角色代号还能不能当收件人」这件事在盘上没有读数。有了它，兼容档是可见的、
    也是可数的（`role_fallback` 出现的次数就是"还有多少条在用角色代号"）。
    它刻意不是"收件人是不是唯一的"那种判断：唯一性由 `ambiguous_in_roster` 那一档拒。
    """
    out: dict[str, Any] = {
        "to": str(to or ""), "checked": False, "how": "", "kind": "", "name": "",
        "task_id": "", "role": "", "brief": "", "candidates": [], "callable": "",
        "refused": "", "error": "", "why": "", "addressed_by": "",
    }
    token = str(to or "").strip()
    if _is_all_recipient(token) or token in ("user", "用户") or token == S.CONDUCTOR_ROLE:
        out.update(checked=True, how="outside_roster", addressed_by="channel",
                   why=(f"`{ALL}` / 用户 / 主控 M 不是'给名册上的某个代理发消息'："
                        "公共频道另有可见面判据（业主 T20/T21），用户是频道外的读者，"
                        "而 M 是顶层发起方（名册上没有它的上级）—— 代唤协议逐字要求"
                        "任何角色都能把申请发给它"))
        return out
    if secretary is None:
        out.update(how="roster_unavailable", refused="roster_unavailable",
                   error=_ROSTER_UNAVAILABLE_REFUSAL,
                   why=("这一趟没有秘书 ⇒ 名册不在手上（私聊不投递；"
                        "读数仍标 roster_unavailable，但它不是「名册校验通过」）"))
        return out
    if not str(owner or ""):
        out.update(how="roster_unavailable", refused="roster_unavailable",
                   error=_ROSTER_UNAVAILABLE_REFUSAL,
                   why="这一趟没有台账号 ⇒ 不知道读谁的名册（私聊不投递）")
        return out
    members, problem = _callable_members(secretary, owner=str(owner))
    if problem:
        out.update(how="roster_unavailable", refused="roster_unavailable",
                   error=f"{problem} ⇒ {_ROSTER_UNAVAILABLE_REFUSAL}",
                   why=f"{problem} ⇒ 私聊不投递")
        return out
    out["callable"] = _callable_line(members)
    mine = str(my_task_id or "")
    # 同一批成员原先被逐支各扫一遍（按号 / 按名 / 按角色的在册与退役各一支）：
    # 一趟建三张索引，后面按 token 取列表 —— 每个桶里的顺序仍是名册顺序，
    # 于是 `hit[0]` 与候选排序（`sorted(...)`）的输入与改前逐条相同。
    by_id: dict[str, list[Mapping[str, Any]]] = {}
    by_name: dict[str, list[Mapping[str, Any]]] = {}
    by_role: dict[str, list[Mapping[str, Any]]] = {}
    for m in members:
        tid = str(m.get("task_id") or "")
        if tid:
            by_id.setdefault(tid, []).append(m)
        nm = str(m.get("name") or "")
        if nm:
            by_name.setdefault(nm, []).append(m)
        row_role = str(m.get("role") or "")
        if row_role:
            by_role.setdefault(row_role, []).append(m)
    # ① 绝对编号（第一公民）；自己那一行不算（"发给我自己"没有意义）
    hit = [m for m in by_id.get(token, ()) if str(m.get("task_id") or "") != mine]
    how_hint = token
    addressed_by = "task_id" if hit else ""
    if len(hit) > 1:
        # ⑦ 同一个号在名册上对应多个成员 ⇒ 拒歧义，不静默取 hit[0]：
        # 取 hit[0] 会把信静默投给名字排序第一个的那个成员，
        # 而"同一个号两个名字"正是名册重复里最危险的一档（第二个名字永远收不到）。
        names = sorted(str(m.get("name") or m.get("task_id") or "") for m in hit)
        out.update(checked=True, how="ambiguous_in_roster", task_id=token,
                   candidates=names, refused="ambiguous_in_roster",
                   error=(f"绝对编号 {token} 在你的名册上对应 {len(names)} 个成员"
                          f"（{'、'.join(names)}）⇒ 受控拒绝：不替你挑一个 —— "
                          "同一个号不该有两个名字（这一份名册要人核）；"
                          "核清之前请写名册名，或换一个号"),
                   why=f"按号多匹配：{names}（同一个号两个名字）")
        return out
    # ② 名册名
    if not hit:
        hit = list(by_name.get(token, ()))
        if hit:
            addressed_by = "roster_name"
    # ③ 角色名（便利写法：名册内唯一匹配）
    if not hit and token.upper() in S.ROLES:
        role = token.upper()
        role_rows = by_role.get(role, ())
        live = [m for m in role_rows if not m.get("retired")]
        if len(live) == 1:
            hit = live
            addressed_by = "role_fallback"
            how_hint = f"角色代号 {role} 在名册内唯一匹配（兼容档）"
        elif len(live) > 1:
            names = sorted(str(m.get("name") or m.get("task_id") or "") for m in live)
            out.update(checked=True, how="ambiguous_in_roster", role=role,
                       candidates=names, refused="ambiguous_in_roster",
                       error=(f"角色代号 {role} 在你的名册上在册 {len(names)} 个"
                              f"（{'、'.join(names)}）⇒ 受控拒绝：不替你挑一个 —— "
                              f"请写名册名或绝对编号：{' 或 '.join(names)}"
                              f"（名册名就是那个实例的名字，绝对编号是它的台账号）"),
                       why=f"名册内同名多匹配：{names}")
            return out
        else:
            dead = [m for m in role_rows if m.get("retired")]
            if dead:
                m = dead[0]
                return _retired_member(out, m)
    if not hit:
        if str(sender or "") == S.CONDUCTOR_ROLE and token.upper() in S.ROLES:
            # 主控「按角色派活/通知」那一档：它名下此刻还没有这个角色的实例是正常形态
            # （实例是它 `summon` 时才造出来的），而调度的第一句话就是按角色说的。
            # 这「不是」新放宽：改前 `to="E"` 走的正是这条通道（判据
            # `test_agent_loop.py::test_messages_are_durable_and_reach_only_the_recipient`）。
            # 名册里「有」匹配时上面那几支先命中，所以"同名多实例不许随便挑"对 M 同样成立。
            # `addressed_by="role_dispatch"`：它确实没有落到任何实例上（这是在册 0 个
            # 那一档），读数要能把它与"落到了某个实例"分开。
            out.update(checked=True, how="outside_roster", role=token.upper(),
                       addressed_by="role_dispatch",
                       why=(f"发信人是主控 M ⇒ 按角色代号 {token.upper()} 派活/通知不归名册管"
                            "（它名下这会还没有那个角色的实例）"))
            return out
        out.update(checked=True, how="not_in_roster", refused="not_in_roster",
                   error=(f"{token or '（空）'} 不在你的名册里（只有父与子能通话）⇒ 受控拒绝："
                          f"不许按角色代号随便发 —— 请写名册名或绝对编号。"
                          f"你能通话的是：{out['callable']}"),
                   why=f"名册上没有 {token}（父 ∪ 子 里没有这个编号/名字）")
        return out
    member = hit[0]
    if member.get("retired"):
        return _retired_member(out, member)
    out.update(checked=True, how=str(member.get("kind") or ""),
               kind=str(member.get("kind") or ""), name=str(member.get("name") or ""),
               task_id=str(member.get("task_id") or ""),
               role=str(member.get("role") or ""), brief=str(member.get("brief") or ""),
               addressed_by=addressed_by,
               why=(f"名册成员（{'父' if member.get('kind') == 'parent' else '子'}）"
                    f"{member.get('name') or member.get('task_id')} → "
                    f"实例 {member.get('task_id')}（{how_hint}）"))
    return out


def _retired_member(out: dict[str, Any], member: Mapping[str, Any]) -> dict[str, Any]:
    """退役的名册成员 ⇒ 受控拒绝（理由码 `member_retired`，可读）。"""
    label = str(member.get("name") or member.get("task_id") or "")
    out.update(checked=True, how="member_retired", kind=str(member.get("kind") or ""),
               name=str(member.get("name") or ""),
               task_id=str(member.get("task_id") or ""),
               role=str(member.get("role") or ""), refused="member_retired",
               error=(f"{label} 已退役（业主 B1：名字永久不复用）⇒ 受控拒绝："
                      "退役的名册成员不许再被寻址"),
               why=f"{label} 在名册里标着 retired")
    return out


def _recipient_for_channel(token: Any) -> str:
    """收件人归一成"大写写法"（legacy `#public` 先由 :func:`_legacy_all` 折算）。

    只归一，不判"能不能发"：等价/合法与否的真身是 `_is_all_recipient` / `_known_recipient`；
    `ALL` 是否可发由写入口的 `_broadcast_retired_refusal` 答（2026-11-20 起一律拒）。
    改前这里有一个 `all_as=` 参数、只为"两条通道认的写法不同"而存在 —— 已删。
    """
    return _legacy_all(token).upper()


def notify_shape_problem(notify: Any, *, address_of: Any = None) -> str:
    """`final.notify` 的形状检查（空串 = 合规）。只判形状，不判"该不该有这一栏"。

    `to` 的收件人面与 `message` / `handoff` 是同一处真身：角色名 / 主控 M 由
    :func:`_known_recipient` 认，名册名 / 绝对编号由调用方给的 `address_of`
    （真身 :func:`roster_addresses`，经 :func:`_decode_roster_outcome`）解析 ——
    本函数不另写一份"这像不像一个名册名"的判据。`ALL`（广播）已退场：
    它是受控拒绝 `broadcast_retired`，不是收件人（拒信与两个写入口逐字同一份
    `_BROADCAST_RETIRED_HOW_TO_FIX`）。
    """
    if not isinstance(notify, Mapping):
        return f"notify 必须是一个对象（字段：{list(NOTIFY_FIELDS)}），收到 {type(notify).__name__}"
    unknown = sorted(set(notify) - set(NOTIFY_FIELDS))
    if unknown:
        return (f"notify 里有不认识的字段 {unknown}：只有 {list(NOTIFY_FIELDS)} —— "
                "拼错的字段会被静默忽略，于是它与「没填」长得一样")
    to = str(notify.get("to") or "").strip()
    if not to:
        return (f"notify.to 没填（要交给谁：名册名（如 D1）/ 绝对编号（如 t-000123）/ "
                f"角色名（{list(S.ROLES)}），或主控 {S.CONDUCTOR_ROLE} 的本号；"
                f"广播 `{ALL}` 已退场，填它会被受控拒绝 `{BROADCAST_RETIRED}`）")
    if _is_all_recipient(to):
        return (f"notify.to={to!r} 是广播（受控拒绝 `{BROADCAST_RETIRED}`）："
                f"`to={ALL}` 已不是收件人 —— " + _BROADCAST_RETIRED_HOW_TO_FIX)
    if not _known_recipient(to):
        if address_of is None:
            return (f"notify.to={to!r} 既不是角色（{list(S.ROLES)}）、也不是主控 "
                    f"{S.CONDUCTOR_ROLE}；名册名 / 绝对编号要在名册上下文里解析")
        refused, marker, problem = _decode_roster_outcome(to, address_of)
        if refused is not None or not str(marker.get("role") or ""):
            return (f"notify.to={to!r} 不是收件人：{problem or '名册上没有解析到角色'} "
                    f"（广播 `{ALL}` 已退场，会被受控拒绝 `{BROADCAST_RETIRED}`）")
    if not str(notify.get("summary") or "").strip():
        return "notify.summary 没填（一句话：交给对方什么 —— 它会被拼进那条留言）"
    if not str(notify.get("body") or "").strip():
        return ("notify.body 没填（markdown 正文：做了什么 / 依据（实验号、文献号、手稿号）/ "
                "要对方做什么 / 我卡在哪）")
    refs = notify.get("refs")
    if refs is not None and not isinstance(refs, (list, tuple)):
        return "notify.refs 必须是数组（前序手稿编号或 stmt:/exp:/lit:/rel:/q:/c: 这类台账引用）"
    return ""


def clean_notify(notify: Mapping[str, Any], *, address_of: Any = None) -> dict[str, Any]:
    """把 `notify` 规范化（收件人归一成大写角色名、`refs` 转字符串数组）。

    收件人那一格调的是与 `message` / `handoff` 同一个归一函数（`_recipient_for_channel`），
    名册名 / 绝对编号再经 :func:`_decode_roster_outcome`（真身 :func:`roster_addresses`）
    翻成手稿台账认得的角色 —— 原写法与解析结果一起留在 `roster_addressing` 里，
    由 `_do_handoff` 按原写法寻址到那个实例（与 `_decode_shape` 的 `handoff` 那一支
    同一份读数格）。三条通道共用一处判据，谁也不许自己判一遍"哪些写法算给所有人"。
    """
    to = str(notify.get("to") or "").strip()
    out = {"to": _recipient_for_channel(to),
           "summary": str(notify.get("summary") or "").strip(),
           "body": str(notify.get("body") or ""),
           "refs": [str(x) for x in (notify.get("refs") or [])],
           "why": str(notify.get("why") or "").strip()}
    if address_of is not None and not _known_recipient(to):
        refused, marker, _problem = _decode_roster_outcome(to, address_of)
        if refused is None and str(marker.get("role") or ""):
            out["to"] = str(marker["role"])
            out["roster_addressing"] = marker
    return out


def _notify_help(problem: str, *, attempt: int,
                 what: str = "收工那一句（final）") -> str:
    """被打回时给模型看的那一段（用户点名要的"四件事" + 连续两次要反思）。

    四件事（`draft/39` §3.3 的裁定）：① 命中了哪个字段；② 正例；③ 反例；
    ④ "只改这一个字段再发一次"。为什么必须四件都给：只说"格式不对"时，模型下一句
    往往是把整段结论重写一遍（结论因此漂移），而这里要救的只是那一栏。

    `what` 说明被拒的是哪一句（收工 / 派活）—— 两处共用同一张表与同一段话，措辞只有这一份。
    """
    lines = [
        f"【打回重填】{what}必须带 notify 表，而你这一份的问题是：{problem}",
        "① 命中字段：见上一行那句（说的就是哪一个键）。",
        "② 正例：{\"final\": \"本轮把 X 推到 Y（读数见下）\", \"notify\": {\"to\": \"D\", "
        "\"summary\": \"交给 D：X 的族构造证据\", \"body\": \"## 我做了什么\n…\n## 依据\n"
        "exp:0002 / lit:0004\n## 要你做什么\n…\n## 我卡在哪\n…\", \"refs\": [\"0003\"]}}",
        "③ 反例：{\"final\": \"做完了\"}（没有 notify）；{\"notify\": {\"to\": \"D\"}}"
        "（缺 summary 与 body）；{\"notify\": {\"to\": \"Z\", …}}（收件人不是角色）。",
        "④ 只改这一个字段再发一次：final 的正文与你原来的结论照旧写，别整段重写 —— "
        "被救的只是那一栏。",
    ]
    if attempt >= 2:
        lines.append(
            f"这是连续第 {attempt} 次没按格式填：请**先说明你上一次为什么没按格式填**"
            "（一句话即可），再按上面的正例重发。")
    return "\n".join(lines)


def _dispatch_label(item: Mapping[str, Any]) -> str:
    """派活的那一行怎么称呼它（派生手稿的清单与"一句话"都用它）。

    2026-10-16（业主口径 S2 最终形态）：「action 完全不用父代理填」⇒ 派活不带动作，
    于是原来那句 `f"{role}.{action}"` 会拼出 `D.` 这种没有信息的一行。
    空动作时改用那件活（`task`／`params.task`），读的人才知道派了什么。
    """
    role = str(item.get("role") or "")
    action = str(item.get("action") or "").strip()
    if action:
        return f"{role}.{action}"
    task = str(item.get("task") or (item.get("params") or {}).get("task") or "").strip()
    return f"{role}（派活：{task or '（没写活）'}）"


def _summon_key(action: str, params: Mapping[str, Any]) -> str:
    """角色没给 `input_key` 时派生一个确定性键。

    为什么必须有这个兜底（2026-09-30 真机）：角色自己发的 `summon` 形状里没有
    `input_key` 这个字段（形状只有 role / action / params / why），于是那一行落库时
    `input_key=""` ⇒ `verify_tasks` 报 `task_without_input_key`：这条召唤
    结构上无法参与循环检测。实测现场是场景 G 的 `t-0252`（G 自己派 A 去要文献）。

    键的语义是"同一件事"：同一份 `(action, params)` 再要一次就是同一个键 ——
    那正是循环检测要抓的形态（同一条三元组出现在祖先链上即判循环）。
    参数为空时退化成 action 本身（仍然非空、仍然稳定）。
    """
    raw = json.dumps({"action": action, "params": dict(params or {})},
                     ensure_ascii=False, sort_keys=True, default=str)
    return f"{action}@{_sha(raw)[:12]}"


# ------------------------------------------------------------------ 子产出的处理
# 业主裁定（真机证据已核实）：父代理必须处理子代理的产出 —— 现场 `projects/mp4/data/tasks.json` 里 F 的任务
# 都是 `called_by=D`，而 D 派完 F、拿到结果就 `final` 了，F 的产出只留给 M 下一轮读，推进责任被真空地转给最上层。
# 判读三样（唯一实现 `summon_consumption`）：`_call_productions` → `LoopRun.productions`（落点
# `agent_step.productions`）、处置 `consumed` / `waived` / `unknown` / `unconsumed`、汇总读数 `LoopRun.summons_total` 等（落进
# `agent_run_end`）。判据口径（业主 2026-10 修正）：「处理」不是白名单（那三条只是举例，正表会误杀没列举到的
# 合法形态），而是效应证据 —— 这次 summon 之后父在任何一步留下可查的效应、且指到那条子产出（`task_id` /
# 产物路径 / 台账 id）即算处理；"可查"用负表判、并要它真的落成（`_is_effect_evidence` 排除只读侦察、无效步
# 与受控拒绝）⇒「列举」只在文档里。

#: 一条子产出的处置（受控词表）。`unconsumed` 就是这条规矩要抓的那一格。
#:
#: 顺序即文档顺序：处理了（效应证据）/ 如实声明不处理 / 拿不到能把这件事归到这一条的
#: 字面量（`unknown`，2026-11-16 加 —— 业主「将机械判据改成软的」）/ 没处理。
#: 注意这里没有"属于哪一类处理"的取值 —— 那不是判据（见上面的口径说明）；
#: 每一类处理的形状记在那条产出的 `evidence.effect` 里，只作说明、不参与判定。
SUMMON_DISPOSITIONS: tuple[str, ...] = ("consumed", "waived", "unknown", "unconsumed")

#: `not_consumed` 的受控理由码。自造码 / 空串都不算 waive（负控 ④）：
#: 一张随便写的"我不处理它"等于把这条规矩降成一句自我声明。
NOT_CONSUMED_CODES: tuple[str, ...] = ("superseded", "out_of_scope", "waiting_on_other")

#: "只读侦察"的工具名：命中了子产出也不算效应。
#:
#: 业主逐字给的例子是 `fs.list` / `status_report`。这里把同族的"看一眼"一并登记
#: （`fs.stat` 只看元信息、`fs.search` 只搜、`table.list` / `table.schema` 只看表结构）——
#: 它们的共同形态是"参数能指到产物，但这一步没有改变任何东西"。
#: 刻意不含 `fs.read`：读子代理写的那份报告就是在用它。
RECON_ONLY_TOOLS: tuple[str, ...] = ("fs.list", "fs.stat", "fs.search", "status_report",
                                     "conductor.status", "table.list", "table.schema")

#: 子产出里"可以被别人指到"的两类字面量：台账 id 与产物路径。
#: 判据就是"后续那一步的参数/载荷里出现了其中一个"——业主逐字点名的两类指称。
_CHILD_OUTPUT_ID = re.compile(
    r"\b(?:t|exp|stmt|lit|rel|doc|msg|q|conj|att|proof|ho|handoff|plan|bit)-\d{4,8}\b")
_CHILD_OUTPUT_PATH = re.compile(
    r"(?:[\w.-]+/)+[\w.-]+\.(?:md|markdown|json|jsonl|txt|tex|lean|csv|py|bib)")


def child_outputs_of(result: Mapping[str, Any], *, own_task_id: str = "",
                     limit: int = 40) -> list[str]:
    """这次调用留下的、可以被别人指到的子产出（台账 id + 产物路径）。

    为什么判据落在"字面量"上（而不是"语义上有没有用到"）：机器读数只能读出一行参数里出现了什么。`t-000006`
    这种台账号与 `reports/attack-1.md` 这种产物路径正是父子之间已经在用的指称（业主的措辞逐字就是这两类）；"
    语义上有没有用到"要人来读，不是判据能回答的问题。

    父自己的台账号被剔掉（`own_task_id`）：否则父在后续任何一句里提到自己，都会把所有子产出判成"处理过了"——
    那是这条判据最容易被凑绿的一条路。三态：抽不到任何字面量 ⇒ 空列表，这不等于"没有产出"：`task_id` 一定在
    （由 `_production_item` 补上），它是业主逐字允许的指称。
    """
    text = json.dumps(result, ensure_ascii=False, default=str)
    raw: list[str] = [m.group(0) for m in _CHILD_OUTPUT_ID.finditer(text)]
    raw += [m.group(0) for m in _CHILD_OUTPUT_PATH.finditer(text)]
    own = str(own_task_id or "")
    seen: list[str] = []
    for token in raw:
        if own and token == own:
            continue
        if token and token not in seen:
            seen.append(token)
    return seen[:limit]


def _production_item(result: Mapping[str, Any], *, step: int,
                     own_task_id: str) -> dict[str, Any] | None:
    """一条 summon 产出（`task_id` 是它的身份；被拒的调用没有产出）。"""
    tid = str(result.get("task_id") or "")
    outcome = str(result.get("outcome") or "")
    if not tid or outcome == "refused":
        return None
    outputs: list[str] = []
    for token in [tid, *child_outputs_of(result, own_task_id=own_task_id)]:
        if token and token not in outputs:
            outputs.append(token)
    return {"kind": "summon", "counted": True, "task_id": tid,
            "role": str(result.get("role") or result.get("summoned") or ""),
            "step": int(step), "status": str(result.get("status") or ""),
            "outcome": outcome, "handoff_id": "", "outputs": outputs,
            "disposition": ""}


def _call_productions(shape: str, payload: Mapping[str, Any], result: Mapping[str, Any],
                      *, step: int, own_task_id: str = "") -> list[dict[str, Any]]:
    """把一次 `summon` / `summon_many` / `handoff` 折成"这次调用产生了哪些子产出"。

    三种形状的落点不一样：`summon` ⇒ 一个 `task_id` + 它带回来的结果（`status` / `outcome` / 产物路径与
    `final` 里出现的台账 id）；`summon_many` ⇒ 每个 target 各一条，批量结果没有逐项 `final`/路径的形状（见
    `_do_summon_many` 的 `results` 条目），于是产出字面量只有 `task_id` —— 而业主的判据逐字允许用 `task_id`
    指称；`handoff` ⇒ 手稿是对等通道，不是"下级产出"（没有 `task_id`、也没有子结果可以消费）⇒ 记一条
    `counted=False`，不进 `summons_*` 四个读数，进 `productions` 只是因为业主点名要"这次调用产生了哪些子产出
    "在一处读得到。

    被拒的调用（`outcome="refused"`）没有子产出 ⇒ 一条都不记（于是判据对它没有对象，而不是把它算成"父没处理"）
    。
    """
    out: list[dict[str, Any]] = []
    if shape == "summon":
        item = _production_item(result, step=step, own_task_id=own_task_id)
        if item:
            out.append(item)
    elif shape == "summon_many":
        rows = result.get("results")
        if isinstance(rows, (list, tuple)):
            for row in rows:
                if not isinstance(row, Mapping):
                    continue
                item = _production_item(row, step=step, own_task_id=own_task_id)
                if item:
                    out.append(item)
    elif shape == "handoff":
        hid = str(result.get("id") or "")
        if bool(result.get("ok")) and hid:
            out.append({"kind": "handoff", "counted": False, "task_id": "", "role": "",
                        "step": int(step), "status": "", "outcome": "ok", "handoff_id": hid,
                        "outputs": [], "disposition": ""})
    return out


def _waiver_declarations(run: "LoopRun",
                         known: set[str]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """把各步（含收工那一步）里的 `not_consumed` 读成 waive 表 + 不成立的理由。

    受控三件套（缺一不算 —— 负控 ④ 就是这三条）：`task_id` 指到这一趟真的派过的
    子任务、`code` 在 `NOT_CONSUMED_CODES` 里、`why` 非空（一句话理由）。

    不成立的声明不静默丢弃：逐条进 `problems`，收工那一行会把它念出来。
    静默丢弃会造出最坏的形态 —— 模型写了"我为什么没处理它"，框架不认，
    而双方都以为已经交代过了。
    """
    waivers: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    for s in run.steps:
        raw = dict(s.payload).get("not_consumed")
        if raw is None:
            continue
        if isinstance(raw, Mapping):
            items: list[Any] | None = [raw]
        elif isinstance(raw, (list, tuple)):
            items = list(raw)
        else:
            items = None
        if items is None:
            problems.append(f"第 {s.index} 步的 not_consumed 必须是数组或对象，"
                            f"收到 {type(raw).__name__}")
            continue
        for i, item in enumerate(items):
            where = f"第 {s.index} 步 not_consumed[{i}]"
            if not isinstance(item, Mapping):
                problems.append(f"{where} 必须是一个对象（task_id / code / why）")
                continue
            tid = str(item.get("task_id") or "").strip()
            code = str(item.get("code") or "").strip()
            why = str(item.get("why") or "").strip()
            if not tid:
                problems.append(f"{where} 没写 task_id ⇒ 不知道在拒哪一条子产出，不算 waive")
                continue
            if tid not in known:
                problems.append(f"{where} 指的 {tid} 不是这一趟派过的子任务 ⇒ 不算 waive")
                continue
            if code not in NOT_CONSUMED_CODES:
                problems.append(f"{where} 的理由码 {code!r} 不在受控表里"
                                f"（只认 {list(NOT_CONSUMED_CODES)}）⇒ 不算 waive")
                continue
            if not why:
                problems.append(f"{where} 只有理由码、没有一句话理由（why 是空的）⇒ 不算 waive")
                continue
            waivers[tid] = {"code": code, "why": why, "step": int(s.index)}
    return waivers, problems


def _is_effect_evidence(shape: str, payload: Mapping[str, Any],
                        result: Mapping[str, Any]) -> bool:
    """这一步有没有留下可查的效应 —— 判据是负表，不是白名单；且必须真的落成了。

    为什么是负表（业主 2026-10 的修正，逐字）："处理"的真实形态远不止三条 —— 写进台账、改计划、立/改猜想、写
    报告、据以改派别的角色、用它的读数做判断、把它交给 H 审、把它折进收工结论……一张正表（"只有这三种算"）会
    把没被列举到的合法形态全判红，而且每加一种形态就要改一次判据。

    所以这里只排除两档：「只读侦察」（`RECON_ONLY_TOOLS`，业主逐字「`fs.list`/`status_report` 这类只读侦察不
    算」—— 它没有改变任何东西，不是效应）；`invalid` 步（它连一次真的调用都不是）。其余一律算「效应候选」，
    真正的判据落在那句"它有没有指到那条子产出"上 ⇒ "列举"只活在文档里，不活在判据里。

    为什么还要看结果（2026-11-23，REAL-FIX-6 挖出的产品洞）：只按形状判会把受控拒绝读成效应 —— 父写
    `reports/verdict.md` 被 `reports_is_retired` 拒掉（`ok=False`、零字节落盘），改前照样记成 `consumed`、
    `unconsumed=0`。"试过写"不是"处理了"：一次没有落成的调用什么都没留下，父手上那条子产出仍然没人读。
    每一种形状读它自己的"落成了没有"真身，不在这里另造第二份判据：
    `tool` 看 `ok`（工具层唯一的成功信号）；`summon`/`summon_many` 用 `_summon_landed`（被拒 / 两段式请示 /
    取消都不算，派出去但子代理跑坏了算）；`message` 用 `_message_landed`（拒信不算，`receipt="no_reader"`
    那种"落盘了但没人读"仍算）；`handoff` 看 `ok`；`final` 看收工闸有没有拒；其余带 `ok` 的形状看 `ok`。
    `roster` 是只读查询（结果里只有 `checked`/`rows`，没有 `ok`）⇒ 与只读侦察同档，不算效应。
    """
    if shape == "invalid":
        return False
    if shape == "tool":
        if str(payload.get("name") or "") in RECON_ONLY_TOOLS:
            return False
        return result.get("ok") is True
    if shape in ("summon", "summon_many"):
        return _summon_landed(result)
    if shape == "message":
        return _message_landed(result)
    if shape == "final":
        # 收工落成时这一步没有 `ok`（它只在那几道闸之后才走到）。被拒的两支分别写
        # `ok=False`（还有子代理没回来）与 `final_refused`（结构完整性闸）。
        if result.get("ok") is False:
            return False
        return not (result.get("refused") or result.get("final_refused"))
    if shape == "roster":
        return False
    return result.get("ok") is True


def _effect_label(shape: str, payload: Mapping[str, Any]) -> str:
    """这次效应长什么样（只作说明，不参与判定 —— 判据不是按形状分类的）。

    为什么要给这行字：读数要能被人读懂"它到底做了什么"。但它不进判据：
    写成"只认下面这几行字"就把效应证据又缩回成白名单了。
    """
    if shape == "tool":
        return f"工具 {str(payload.get('name') or '?')}"
    if shape in ("summon", "summon_many"):
        return "再派活"
    if shape == "handoff":
        return "交接手稿"
    if shape == "final":
        return "收工结论里的具体产物指涉"
    if shape == "message":
        return "对外留言"
    if shape == "note":
        return "笔记"
    return f"形状 {shape}"


#: 「其它可指涉证据」的受控词表（2026-11-16，业主「将机械判据改成软的或卸掉让它
#: 自己写」；本批选"改软"）。
#:
#: 命中它们 ⇒ `disposition="unknown"`（不是 consumed，也不是 unconsumed）：父确实拿
#: 这条子产出做了某件事，但机器读数拿不到能把这件事归到这一条上的字面量。
#: 真机 12/45 假红就是这些形态（板项号 / 稿名 / 判词正文），而原来它们全被读成
#: "没处理"。为什么不是"卸掉机械判据"：卸掉之后 `unconsumed` 只剩模型自述，
#: "真没处理"（h）就再没有任何独立读数；而"改软"保留它、只把判不了的那一档折成
#: 三态里的 `unknown`（本仓反复强调的"没查成 ≠ 没问题"）。
SUMMON_WEAK_EVIDENCE: tuple[str, ...] = (
    "board_close",   # 板项收口（conductor.ack / void_items / retire_child）
    "manuscript",    # 稿名（f-proof-N / b-proof-N / reports/*proof-N）
    "verdict",       # 判词正文（成立 / 不成立 / 打回 / signed / refuted …）
    "mailbox",       # 对外留言（message 形状）
    "dispatch",      # 又派了活（summon / summon_many）
)

#: 每一档"为什么拿不到字面量"（读数是给人看的，不参与判定）。
SUMMON_WEAK_EVIDENCE_WHY: dict[str, str] = {
    "board_close": "收口了一个板项：板项号不一定是这条子任务的 task_id"
                   "（`conductor.post_task` 会另开一行）",
    "manuscript": "句子里有稿名：稿名不是那条 summon 的 outputs 字面量",
    "verdict": "句子里有判词正文：判词是散文，不带台账 id",
    "mailbox": "对外留言：留言里有没有用到这条子产出，机器读不出来",
    "dispatch": "又派了活：新任务的参数里没有上一批子任务的字面量",
}

#: 稿名的形态（`reports/` 那一半与裸名都收；不带扩展名也算 —— 真机上父常只写
#: 例如 f-proof-3 那一族）。
_WEAK_MANUSCRIPT = re.compile(
    r"(?<![A-Za-z0-9_-])(?:reports/)?[a-z0-9][a-z0-9_-]*-proof-\d+")

#: 判词正文里的受控词（三个中文档 + 两个英文档；只作"这一句像判词"的读数）。
_WEAK_VERDICT_WORDS: tuple[str, ...] = (
    "成立", "不成立", "存疑", "打回", "signed", "refuted")


def weak_consumption_evidence(shape: str, payload: Mapping[str, Any],
                              text: str) -> str:
    """除"字面量指到子产出"之外，这一步留下了哪一类可指涉证据（空串 = 没有）。

    判据不是白名单：每一档都是"能指涉、但不能归到这一条"的形态，返回的只是词表里
    的名字（`SUMMON_WEAK_EVIDENCE`），具体哪一步由调用方记进 `weak_evidence`。

    只被 `summon_consumption` 调用（效应判定已经由 `_is_effect_evidence` 做完 ——
    这个函数不重复判"算不算效应"）。
    """
    name = str(payload.get("name") or "")
    if name in ("conductor.ack", "conductor.void_items", "conductor.retire_child"):
        return "board_close"
    if shape in ("summon", "summon_many"):
        return "dispatch"
    if shape == "message":
        return "mailbox"
    if _WEAK_MANUSCRIPT.search(text):
        return "manuscript"
    if any(word in text for word in _WEAK_VERDICT_WORDS):
        return "verdict"
    return ""


def summon_consumption(run: "LoopRun") -> dict[str, Any]:
    """父代理处理了它派出去的子产出没有 —— 一趟运行结束时的现算读数。

    判据（效应证据口径，不是白名单）：在这一次 `summon` 之后，父只要在任何一步留下了可查的效应、且这一步指到了那条子产
    出（`task_id` / 产物路径 / 台账 id）就算处理了（`disposition="consumed"`）。业主点名的形态只是举例：写进台账（
    `table.create/update`、`register_*`）、改计划、立/改猜想、写报告（`fs.write`）、再派活、交给 H 审、用它做判断、折
    进 final ……任何一条都算；效应由 `_is_effect_evidence` 用负表判（只排除只读侦察（`fs.list` / `status_report` 这类）
    与 `invalid` 步），并且要求那一步真的落成了（受控拒绝不算 —— 2026-11-23：一次被拒的 `fs.write` 什么都没写，
    不能拿它当"父处理了子产出"）。
    两端：如实声明不处理（`disposition="waived"`）—— 显式写一条 `not_consumed`（
    `{"task_id": …, "code": <受控理由码>, "why": "<一句话理由>"}`），理由码必须在 `NOT_CONSUMED_CODES` 里、理由不许是
    空串（自造码 / 空码 / 空理由都不算，负控 ④）；判不了（`disposition="unknown"`）—— 后续某一步留下了
    「其它可指涉证据」（`SUMMON_WEAK_EVIDENCE`：板项收口 / 稿名 / 判词正文 / 留言 / 再派活），但拿不到能把这件事
    归到这一条子产出上的字面量 —— 假红（真机 12/45）落在这一档，它不是"没处理"；没处理（`disposition="unconsumed"`）
    —— 既没留下指到它的效应、也没有其它可指涉证据、也没声明。
    三态与反真空：`summons_total == 0` ⇒ 判据没有对象（不红，但仍报 0）；被拒的调用（`outcome="refused"`）不进
    `summons_total`；只读侦察指到了产物（`recon_only`）既不算处理也不静默，逐条留在明细里。
    """
    productions = [dict(p) for p in (getattr(run, "productions", None) or [])]
    counted = [p for p in productions
               if bool(p.get("counted", True)) and str(p.get("task_id") or "")]
    waivers, problems = _waiver_declarations(run, {str(p["task_id"]) for p in counted})
    for p in counted:
        tid = str(p["task_id"])
        if tid in waivers:
            p["disposition"] = "waived"
            p["waiver"] = dict(waivers[tid])
            continue
        hit: dict[str, Any] | None = None
        recon: dict[str, Any] | None = None
        weak: dict[str, Any] | None = None
        for s in run.steps:
            if int(s.index) <= int(p["step"]):
                continue
            step_payload = dict(s.payload)
            # 判据只看"它拿这条子产出做了什么"，不看它怎么拒绝它：
            # `not_consumed` 声明里必然写着那个 `task_id`（不然不知道在拒哪一条），
            # 把它算成"指到了产物"会让每一条合法的 waiver 都自动变成消费 ——
            # "拒绝并说明"那条通路就当场失去意义（负控 ④ 当场抓出过这个形态）。
            scan = {k: v for k, v in step_payload.items() if k != "not_consumed"}
            text = json.dumps(scan, ensure_ascii=False, default=str)
            effect = _is_effect_evidence(s.shape, step_payload, s.result)
            refs = [str(t) for t in (p.get("outputs") or [])
                    if str(t) and str(t) in text]
            if not refs:
                # 软判据那一半（2026-11-16）：拿不到字面量时，先看这一步有没有
                # "其它可指涉证据"。只记第一处（诊断用），判定在循环之后。
                if weak is None and effect:
                    kind = weak_consumption_evidence(s.shape, step_payload, text)
                    if kind:
                        weak = {"step": int(s.index), "shape": s.shape, "kind": kind,
                                "why": SUMMON_WEAK_EVIDENCE_WHY.get(kind, "")}
                continue
            if not effect:
                recon = recon or {"step": int(s.index), "shape": s.shape,
                                  "effect": _effect_label(s.shape, step_payload),
                                  "refs": refs}
                continue
            hit = {"step": int(s.index), "shape": s.shape,
                   "effect": _effect_label(s.shape, step_payload), "refs": refs}
            break
        if hit is not None:
            p["disposition"] = "consumed"
            p["evidence"] = hit
        elif weak is not None:
            p["disposition"] = "unknown"
            p["weak_evidence"] = weak
        else:
            p["disposition"] = "unconsumed"
            if recon is not None:
                p["recon_only"] = recon
    # 计数的唯一取值来源是那张受控词表（`SUMMON_DISPOSITIONS`）：
    # 于是"有哪几种处置"只在定义处回答一次，这里不另抄一份取值清单
    # （抄两份的形态是"词表加了取值、计数悄悄不认它"）。
    counts = {d: sum(1 for p in counted if str(p.get("disposition") or "") == d)
              for d in SUMMON_DISPOSITIONS}
    consumed, waived, unknown, unconsumed = (counts["consumed"], counts["waived"],
                                             counts["unknown"], counts["unconsumed"])
    # "继续派"只是 consumed 的一个细分（读数，不是判据）：它回答的是
    # "这些处理里有多少是把它接着派出去了"，而"算不算处理"由效应证据判。
    continued = sum(1 for p in counted if p["disposition"] == "consumed"
                    and str((p.get("evidence") or {}).get("shape") or "")
                    in ("summon", "summon_many"))
    return {
        "summons_total": len(counted),
        "summons_consumed": consumed,
        "summons_continued": continued,
        "summons_waived": waived,
        "summons_unknown": unknown,
        "summons_unconsumed": unconsumed,
        "productions": productions,
        "waiver_problems": problems,
    }


def summon_consumption_sentence(reading: Mapping[str, Any]) -> str:
    """收工那一行里的那句话（与 `agent_run_end.summon_consumption` 同源）。

    为什么总要说一句（哪怕 `summons_total=0`）：这条判据的反真空形态就是
    "这一趟没有对象"。不出声时，"没派过子"与"派了没处理"在收工那一行上
    长得一模一样 —— 而那正是这条规矩要消灭的形态。
    """
    total = int(reading.get("summons_total") or 0)
    if total == 0:
        return ("子产出处理读数：summons_total=0（这一趟没派过子代理 ⇒ 没有要处理的"
                "子产出；判据没有对象，不红）")
    unknown = int(reading.get("summons_unknown") or 0)
    line = (f"子产出处理读数：summons_total={total}，"
            f"consumed={int(reading.get('summons_consumed') or 0)}，"
            f"waived={int(reading.get('summons_waived') or 0)}，"
            f"unknown={unknown}，"
            f"unconsumed={int(reading.get('summons_unconsumed') or 0)}")
    if int(reading.get("summons_continued") or 0):
        line += f"（consumed 里有 {int(reading['summons_continued'])} 条是『继续派』）"
    if unknown:
        line += (f"；{unknown} 条**判不了**（后续有其它可指涉证据：板项收口 / 稿名 / "
                 "判词正文 / 留言 / 再派活，但拿不到那条子产出的字面量）—— "
                 "这一档不是『没处理』，也不是『处理了』")
    bad = [str(p.get("task_id") or "") for p in (reading.get("productions") or [])
           if isinstance(p, Mapping) and str(p.get("disposition") or "") == "unconsumed"]
    if bad:
        line += (f"；**没处理**的是 {bad} —— 拿到结果不等于处理了：在它之后留下任何"
                 "指到它的效应（写台账 / 改计划 / 改猜想 / 写报告 / 再派活 / 折进结论 …），"
                 "或者写 `not_consumed`（受控码 + 一句理由）如实声明不处理")
    problems = [str(x) for x in (reading.get("waiver_problems") or [])]
    if problems:
        line += f"；不成立的拒绝说明：{'；'.join(problems)}"
    return line


def summon_consumption_verdict(reading: Mapping[str, Any]) -> dict[str, Any]:
    """这条判据的红/绿两行可演示形态：一行状态、一行为什么。

    - `green`：`summons_total > 0` 且 `summons_unconsumed == 0` 且 `summons_unknown == 0`；
    - `red`：`summons_unconsumed > 0`（拿到了结果却没留下指到它的效应、也没有其它可指涉证据）；
    - `unknown`：没有 `unconsumed`、但有 `summons_unknown > 0` —— 判不了，不是通过；
    - `n/a`：`summons_total == 0` —— 判据没有对象。它既不是红、也不是通过：
      把"没派过子"折成通过，等于给一条什么都没管的 run 发绿灯（反真空，业主 ⑤）。
    """
    total = int(reading.get("summons_total") or 0)
    bad = int(reading.get("summons_unconsumed") or 0)
    undecided = int(reading.get("summons_unknown") or 0)
    if total == 0:
        status = "n/a"
        why = ("这一趟没有派过子代理（summons_total=0）⇒ 判据没有对象：不红，"
               "但也不记通过")
    elif bad:
        status = "red"
        why = (f"派了 {total} 条子任务，其中 {bad} 条拿到了结果却没有处理"
               "（它之后没有任何一步留下指到它的效应，也没有其它可指涉证据、"
               "也没有写受控的 not_consumed）")
    elif undecided:
        status = "unknown"
        why = (f"派了 {total} 条子任务，其中 {undecided} 条判不了（后续有其它可指涉证据："
               "板项收口 / 稿名 / 判词正文 / 留言 / 再派活，但拿不到那条子产出的字面量）"
               " —— 这一档不是『没处理』，也不是『处理了』")
    else:
        status = "green"
        why = (f"派了 {total} 条子任务，全部处理过"
               f"（consumed={int(reading.get('summons_consumed') or 0)}，"
               f"waived={int(reading.get('summons_waived') or 0)}）")
    return {"status": status, "why": why, "summons_total": total,
            "summons_unconsumed": bad, "summons_unknown": undecided,
            "line": (f"[父必须处理子产出] {status.upper()} "
                     f"summons_total={total} unconsumed={bad} unknown={undecided}：{why}")}


#: 步数上报的节奏（D11，2026-11-09）：`0`（含负数）=「不上报」。
#:
#: 这不是"关掉闸" —— 闸本来就没有（业主 2026-10-10 裁定 12-K：不设步数硬闸，
#: 循环的步号计数器无限）。它关掉的只是"每满 N 步向父代理报一次账"这条进度上报。
#: 改前是 `max(1, n)`：给 0 会变成 1 ⇒「每步都报」，方向正好相反。
def _step_report_every(max_steps: Any) -> int:
    """上报节奏的规范值：`<= 0` 折成 0（= 不上报），其余原样。"""
    n = int(max_steps)
    return n if n > 0 else 0


def _step_report_wording(max_steps: Any) -> str:
    """每步 user 消息里那句"步数"说明（`0` 与正数两种口径，别的写法不许出现）。

    为什么单独一个函数：这句话是模型会读到的（每步 user 消息），而 `0` 的语义
    必须与 `run` 里的上报分支逐字一致 —— 两处各写一遍就会漂成
    "提示词说每满 0 步报一次，代码一次都不报"。
    """
    every = _step_report_every(max_steps)
    if every > 0:
        return f"每满 {every} 步会向父代理报一次账，由它决定继续放行还是刹停"
    return "步数上报已关（0 = 不上报），不会有步数报告；步数本来没有硬上限"


# ---------------------------------------------------------------- 收工门（乙）的三个读法
#
# 放在类外只为体量：`src_functions_gt200_lines` 是软基线（95），这道门是「F/E/B
# 各一条、读三张台账」的合体，塞进一个方法就顶过 200 行 —— 判据不许抬，所以三个
# 角色的读法各落一处，方法只做「谁适用 / 三态 / 拒信」。


def _sign_gate_entry(root: str, rel: str) -> dict[str, Any]:
    """稿头元信息（计划号 / 标签 / 命题类型 / 版本）的唯一读口 —— `proofregistry.parse_entry`。

    稿里没有命题号（业主 2026-11-13）⇒ 新写的稿不再产生那一行；本函数读到的
    `statement_id` 只会来自盘上老稿（读兼容），不参与任何"这份稿属于哪条命题"的判断。

    读不出来给空 dict（不猜一个号）：那一份稿因此不会被算成「某个计划号的签稿」，
    也不会被算成「已放弃」—— 两者都会让这道门静默放行。
    """
    if not rel:
        return {}
    try:
        from . import proofregistry as _PR

        text = (Path(root) / rel).read_text(encoding="utf-8")
        return dict(_PR.parse_entry(text))
    except Exception:  # noqa: BLE001 —— 读不出来按「没这一格」处理
        return {}


def _sign_gate_family(rel: str) -> str:
    """稿路径 ⇒ 族名；认不出给空串（不猜一个族出来）。

    收工门的候选按 `(族, 号)` 索引（E 两族各有独立号段、都从 `000000` 起）；
    老读数里若没带 `family`，就在这里按载体路径现认一次 —— 与
    `manuscriptclosing.signed_candidates` 用的是同一张族表（`manuscriptfamily`），
    不另写一条前缀判定。
    """
    if not rel:
        return ""
    try:
        from . import manuscriptfamily as _MFAM

        return str(_MFAM.classify_manuscript(rel).get("family") or "")
    except Exception:  # noqa: BLE001 —— 认不出族 ⇒ 不在这道门的对象里
        return ""


def _sign_gate_plan_in_scope(row: Mapping[str, Any], owner: str) -> bool:
    """这一条计划在不在「本实例」的收工门里（FX-13）。

    口径与 `AgentF._plan_owner_of` 逐字同源：`created_by` 是 F 的实例键
    （`agent-F-<标签>`）时，它必须等于本实例的归因名；角色桶（`agent-F`）/ 空串 /
    不是 F 的键（老行 / 夹具 / 别的角色）都按「没有实例归属读数」处理 —— 不把
    「没有归属」折成「属于别人」（那会让 K1/K2 之前落的计划在门里静默消失）。
    `owner` 为空（这一趟没有实例身份）⇒ 不过滤（与 K3 的三态同一条纪律）。
    """
    if not owner:
        return True
    cb = str(row.get("created_by") or "").strip()
    from . import identity as _IDENTITY

    got = _IDENTITY.split_actor("F", cb)
    if not got.get("matched") or got.get("role_level"):
        return True
    return cb == str(owner)


def _sign_gate_f(store: Any, root: str, cands: Mapping[str, Mapping[str, Any]],
                 out: dict[str, Any], *, owner: str = "") -> None:
    """F：计划号 → 它的稿 → 现行的 V 签；没有签且不是终态 abandoned ⇒ 欠签。

    稿的两种痕迹都读：`history[].manuscript_id`（真机每一轮 proof 都记）与稿头
    `- 计划：`（那一份稿自己写着属于谁）；两处取并集，少读一处就有计划号会静默放行。

    ## FX-13（2026-11-18）：只遍历本实例的计划

    改前这里 `store.rows("attack_plans")` 读全表 ⇒ 一个 F 的收工门会拿别人的
    计划判自己欠不欠签（别人的稿没签，我收不了工）。现在 `owner` 给出本实例的归因
    名，`_sign_gate_plan_in_scope` 只留下本实例的与没有实例归属的老行；`owner`
    为空（直调 / 没有实例身份）才退回全表 —— 读不到实例时不许假装自己是某一个。
    """
    try:
        plans = [dict(r) for r in store.rows("attack_plans")]
    except Exception as exc:  # noqa: BLE001 —— 读不成 fail-closed
        out.update(checked=False, complete=False,
                   reason=f"{type(exc).__name__}: {exc}",
                   why=(f"还没收工：`attack_plans` 读不出来"
                        f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
        return
    plans = [row for row in plans if _sign_gate_plan_in_scope(row, owner)]
    # F 这一道门只拿 `f-proof`（见 `_v_wait_gate_reading` 的 `families`）：
    # 别的族的同号稿是另一份稿，不在本门的 `cands` 里 ⇒ 这里按号取候选是安全的。
    # 候选本身的身份仍是 `(族, 号)`（`signed_candidates` 分桶），不让单号跨族串台。
    by_mid: dict[str, dict[str, Any]] = {mid: cand for (_family, mid), cand in cands.items()}
    by_plan: dict[str, list[str]] = {}
    for mid, cand in by_mid.items():
        pid = str(_sign_gate_entry(root, str(cand.get("manuscript") or "")).get(
            "plan_id") or "")
        if pid:
            by_plan.setdefault(pid, []).append(mid)
    from . import lifecycle as _LC

    for row in plans:
        pid = str(row.get("plan_id") or "")
        mids: list[str] = []
        for hist in list(row.get("history") or []):
            if not isinstance(hist, Mapping):
                continue
            one = str(hist.get("manuscript_id") or "").strip()
            if one:
                mids.append(one)
        mids = list(dict.fromkeys(mids + by_plan.pop(pid, [])))
        signed = [m for m in mids if bool(by_mid.get(m, {}).get("signed"))]
        # ---- 2026-11-13（业主裁定）：计划下那份稿所属命题已退休 ⇒ 不算「缺签」 ----
        #
        # 计划的口径是"继续 / 放弃 / 更改"，而"这条命题被标成错误或明确放弃了"
        # 是另一件事、已经落到 statements 上。若那条计划唯一那份 f-稿的命题退休了，
        # 计划仍然可能要有别的产出，但不该因为"那份稿没签"而判 missing ——
        # 它永远不会再被签（稿随命题作废）。`hard_to_prove` 同档：那一份也不再等签。
        retired_mids: list[str] = []
        hard_mids: list[str] = []
        try:
            from . import manuscriptretire as _MR

            for mid in mids:
                flow = _MR.flow_reading(
                    store, rel=str(by_mid.get(mid, {}).get("manuscript") or ""),
                    manuscript_id=mid)
                if flow.get("retired"):
                    retired_mids.append(mid)
                elif flow.get("hard_to_prove"):
                    hard_mids.append(mid)
        except Exception as exc:  # noqa: BLE001 —— 读不成 fail-closed（照旧算缺签）
            out.update(checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：稿↔命题的退休读数读不出来"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return
        # 「放弃」只有一份判据：`lifecycle.state_of_plan`（改前本行自写一份名单，
        # 与 closing 的三处、`create_plan` 的判重各写一遍 —— FIX186-A）。
        abandoned = _LC.state_of_plan(row).get("state") == _LC.ABANDONED
        out["plans"].append({
            "plan_id": pid, "abandoned": abandoned,
            "manuscripts": mids, "signed_manuscripts": signed,
            "retired_manuscripts": retired_mids, "hard_to_prove_manuscripts": hard_mids,
            "missing": (not abandoned) and (not signed)
                       and (not retired_mids) and (not hard_mids),
        })
        if abandoned or signed or retired_mids or hard_mids:
            continue
        lack = ("这一条计划一份稿都没有" if not mids else
                "这些稿都不是现行的签：" + "、".join(
                    f"{m}（{str(by_mid.get(m, {}).get('manuscript') or '路径没读到')}，"
                    f"{str(by_mid.get(m, {}).get('state') or '稿不在盘上')}）"
                    for m in mids))
        out["problems"].append({
            "where": f"计划 {pid or '（编号没读到）'}",
            "what": (f"{lack} ⇒ 两条正路：① 继续等 V / 改稿再送 V、拿到"
                     "「成立」（有签的计划号才算可 finish）；② 把这个计划号"
                     "明确放弃（`attack_plans.status=abandoned`，由主控/人裁定，"
                     "不是再推一轮）"),
        })
    for pid, mids in by_plan.items():
        out["problems"].append({
            "where": f"计划 {pid}（不在 `attack_plans` 里）",
            "what": (f"稿头指着这个计划号（{('、'.join(mids))[:80]}），"
                     "但计划台账里没有它 ⇒ 先把这个计划号登记进台账"),
        })


def _sign_gate_b(store: Any, root: str, cands: Mapping[str, Mapping[str, Any]],
                 out: dict[str, Any]) -> None:
    """B：`b-proof` 稿没有现行的签、且那条命题没有退休 ⇒ 欠签。

    "稿属于哪一条命题"只走一个读口（`manuscriptretire.flow_reading`：三源并集反查），
    不在这道门里再写一份扫描 —— B / E 两道门读同一份事实。
    """
    for (_family, mid), cand in cands.items():
        if bool(cand.get("signed")):
            continue
        rel = str(cand.get("manuscript") or "")
        sid = str(_sign_gate_entry(root, rel).get("statement_id") or "")
        abandoned = False
        srow: dict = {}
        try:
            from . import manuscriptretire as _MR
            from .agent_f import delivery as _DL

            flow = _MR.flow_reading(store, rel=rel, manuscript_id=mid)
            if not flow.get("checked"):
                out.update(checked=False, complete=False,
                           reason=str(flow.get("why") or "稿↔命题的反查没查成"),
                           why=(f"还没收工：稿↔命题的反查没查成"
                                f"（{flow.get('why') or '没给原因'}）⇒ 按『没查成』挡"))
                return
            srow = dict(flow.get("row") or {})
            if not srow and sid:
                # 老盘：稿头仍写着命题号的那一档（Z2 起新稿不再写，但存量行要读得出）
                srow = next((dict(r) for r in store.rows("statements")
                             if str(r.get("stmt_id") or "") == sid), {})
            abandoned = bool(srow and _DL.abandoned_of(srow).get("abandoned"))
        except Exception as exc:  # noqa: BLE001 —— 读不成 fail-closed
            out.update(checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：`statements` 读不出来"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return
        if abandoned:
            continue
        # ---- 2026-11-13（业主裁定）：另外两个「不再要签」的终态 --------------------
        #
        # 错误那一档（今天叫 `refuted`，词表补丁落地后叫 `error`）：稿随命题一并作废
        # ⇒ 永远不会再被签，要它签就是永远红。
        # `hard_to_prove`（优化栏 = 难以自证）：优化做过了、结论是证不出来 ⇒ 它不欠签，
        # 但也不算已签（要不要上报成研究任务由父代理裁）。
        # 这一档显式判一次，不靠下面那条 `external_lit` 占位签豁免兜着：那条豁免的
        # 理由是"引文侧的证据是引文本身"，与"证不出来"是两件事，两件事不能互相代表。
        from . import errorstate as _ES
        from . import evidencebits as _EB

        if srow and _ES.statement_refuted(row=srow)["state"] == _ES.STATE_ERROR:
            continue
        if srow and _EB.hard_to_prove_by_proof(srow):
            out.setdefault("hard_to_prove", []).append(str(mid))
            continue
        # 2026-11-13（甲）：引文侧登记现在会落一份 b-稿（命题 + 出处 + 逐字引文），
        # 那份稿的"证据"是引文本身（逐字回验那条线），不是 V 读一遍论证。
        #
        # 2026-11-18（VPLACE1 缺口 b）：豁免原先只看 `origin=external_lit` +
        # `source_lit_id`（行级），既不 `quote_verified`、也不分第几遍 ⇒ 同一
        # 引文命题的第二遍改写 b-稿也在豁免里。现在判据只有一处
        # （`evidencebits.quote_carrier_reading`，读行上的落盘标记
        # `quote_carrier`）：只有"这一份稿就是第一遍载体"才免签；第二遍 / 判不了的
        # 存量行一律按欠签处理（宁可欠签，不静默放过）。
        _carrier = _EB.quote_carrier_reading(
            srow, manuscript_id=str(mid), manuscript=rel)
        if bool(_carrier.get("first_pass")):
            out.setdefault("quote_first_pass", []).append({
                "manuscript_id": str(mid), "manuscript": rel,
                "why": str(_carrier.get("why") or "")})
            continue
        out["problems"].append({
            "where": f"稿 {mid}（{rel or '路径没读到'}）",
            "what": (f"这一份 b-proof 没有现行的 V 签"
                     f"（{str(cand.get('state') or 'unsigned')}），而它对应的命题"
                     "没有明确放弃 ⇒ 两条正路：① 等 V 的签 / 改稿再送；"
                        "② 明确放弃那一条命题（`table.update`：`status=abandoned` + "
                        "`quote_reason=abandoned@…` 按五档给理由）"),
        })


def _sign_gate_e(store: Any, root: str, cands: Mapping[str, Mapping[str, Any]],
                 out: dict[str, Any]) -> None:
    """E：`e-proof` 无签 ⇒ 拒；`e-num` 只拦无稿（无签正常）；撤销的实验不算。"""
    try:
        from . import exhaustionreport as _ER
    except Exception as exc:  # noqa: BLE001
        out.update(checked=False, complete=False,
                   reason=f"{type(exc).__name__}: {exc}",
                   why=f"还没收工：E 的稿读口没接上（{type(exc).__name__}: {exc}）")
        return
    for (family, mid), cand in cands.items():
        rel = str(cand.get("manuscript") or "")
        # 族从候选的键里读（`signed_candidates` 按 `(族, 号)` 分桶）。老读数没带族时
        # 按载体路径现认一次；认不出 ⇒ 不在这道门的对象里（与改前同一个处置）。
        fam = str(family or _sign_gate_family(rel))
        if fam != "e-proof" or bool(cand.get("signed")):
            continue
        # ---- 2026-11-13：稿所属命题退休 / 优化栏=难以自证 ⇒ 不再要签 --------------
        #
        # E 这一道门此前完全不看命题状态（它按 experiment 认稿）⇒ 一条被标成
        # `refuted` 的命题，它的 e-proof 会永远被要签。反查走 `manuscriptretire`
        # （三源并集，与 B 那道门同一个判据），不在这里再写一份"稿属于哪条命题"。
        try:
            from . import manuscriptretire as _MR

            flow = _MR.flow_reading(store, rel=rel, manuscript_id=mid)
            if not flow.get("checked"):
                out.update(checked=False, complete=False,
                           reason=str(flow.get("why") or "稿↔命题的反查没查成"),
                           why=(f"还没收工：稿↔命题的反查没查成"
                                f"（{flow.get('why') or '没给原因'}）⇒ 按『没查成』挡"))
                return
        except Exception as exc:  # noqa: BLE001 —— 读不成 fail-closed
            out.update(checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：稿↔命题的退休读数读不出来"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return
        if flow.get("retired") or flow.get("hard_to_prove"):
            if flow.get("hard_to_prove"):
                out.setdefault("hard_to_prove", []).append(str(mid))
            continue
        eid = ""
        try:
            eid = str(_ER.experiment_id_of_manuscript(root, rel) or "")
        except Exception:  # noqa: BLE001 —— 读不出实验号就按「没放弃」处理
            eid = ""
        voided = False
        try:
            row = next((dict(r) for r in store.rows("experiments")
                        if str(r.get("experiment_id") or "") == eid), None) if eid else None
            voided = bool(row and S.experiment_is_voided(row))
        except Exception as exc:  # noqa: BLE001
            out.update(checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：`experiments` 读不出来"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return
        if voided:
            continue
        out["problems"].append({
            "where": f"E 的证明稿 {mid}（{rel}）",
            "what": (f"这一份 e-proof 没有现行的 V 签"
                     f"（{str(cand.get('state') or 'unsigned')}）⇒ 穷举证明档要签："
                     "等 V 的签 / 改稿再送；实验行被撤销的话不算欠签"),
        })
    try:
        experiments = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不成 fail-closed
        out.update(checked=False, complete=False,
                   reason=f"{type(exc).__name__}: {exc}",
                   why=(f"还没收工：`experiments` 读不出来"
                        f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
        return
    for row in experiments:
        if S.experiment_is_voided(row):
            continue
        eid = str(row.get("experiment_id") or "")
        out["experiments"].append(eid)
        try:
            num = _ER.find_manuscript_relpath(root, eid, family="e-num")
            proof = _ER.find_manuscript_relpath(root, eid, family="e-proof")
        except Exception as exc:  # noqa: BLE001
            out.update(checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：实验 {eid} 的稿查不成"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return
        if num.get("found") or proof.get("found"):
            continue
        out["problems"].append({
            "where": f"实验 {eid}",
            "what": ("这一条实验没有落任何 E 稿（`e-num` / `e-proof`）⇒ 普通数值"
                     "实验也必须有稿（业主 2026-11-08）：先补 `manuscripts/E/e-num-"
                     f"{eid}.md`；这一族无签是正常的"),
        })


def _summon_batch_counts(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """批量派活的读数前六格：`summoned` / `count` 与四格计数，一趟数完。

    为什么单独一格函数：`_do_summon_many` 的返回值前六键原先各扫一遍 `items`
    （`summoned` 一趟 + 四个 `sum()` 各一趟）。合并成一趟之后键序仍与原来逐字一致
    （后四格由调用方接在 `**` 之后）；`outcome` 与 `status` 是两根轴，各判各的 ——
    合成一根（或并成 `elif`）会让 `status="failed"` 与 `outcome="failed"` 那一档
    互相替对方作答，读数的口径就变了。
    """
    summoned: list[str] = []
    ok_count = refused_count = failed_count = running_count = 0
    for i in items:
        summoned.append(f"{i['role']}.{i['action']}")
        ok_count += i["outcome"] == "ok"
        refused_count += i["outcome"] == "refused"
        failed_count += i["status"] == "failed"
        running_count += i["status"] == "running"
    return {"summoned": summoned, "count": len(items), "ok_count": ok_count,
            "refused_count": refused_count, "failed_count": failed_count,
            "running_count": running_count}


#: 研究型 / 有门的项目，在 M 发 final 之前从未跑过收工门时的受控拒理由码（22B）。
CLOSING_NOT_RUN_CODE = "closing_not_run_before_final"

#: 交 final 的那一刻手里那一份收工读数不是权威结论时的受控拒理由码（FINALAUTH，2026-11-19）。
#:
#: 与 22B 的 `CLOSING_NOT_RUN_CODE` 同一族、同一处：都长在 `_final_gate_reading` 上，
#: 都走 `final_refused` 那条补救拍（连着被拒满 `max_final_refused` 拍 ⇒ 退出码 5）。
#:
#: 为什么要有这一档（业主 2026-11-19 裁定 ②）：`conductor.closing` 只给
#: `goal` / `goal_met` / `basis` / `task_list`、不给 `project_dir` / `report_path` 时，
#: `ClosingReport.authoritative=False` ⇒ `final_stop_reason` 按保留设计不改退出码
#: ⇒ 结论是 `rc=0` 而八格 `verdict=fail`。中途拿来看的那一份读数这样处理是对的（①）；
#: 但"交 final 的那一刻"必须有一份权威结论 —— 否则漏传两个参数就是静默 rc=0。
CLOSING_NOT_AUTHORITATIVE_CODE = "closing_not_authoritative"

#: 「这一趟不设门」的显式声明落点（项目根相对）。它必须带理由 ——
#: 一个可以由模型随手写、又不写理由的豁免，等于没有这道闸。
NO_GATE_DECLARATION_NAME = "out/report/NO-GATE.json"

#: B 的收工门在「本实例自己负责提交的那批稿件还欠优化」时的受控拒理由码
#: （OPT-ALIGN，2026-11-29 业主裁定「一个 B 实例它自己负责提交的那批稿件欠洗稿
#: （应该叫优化）则它不能收工」）。
#:
#: 与 `CLOSING_NOT_RUN_CODE` / `CLOSING_NOT_AUTHORITATIVE_CODE` 同一族、同一处：
#: 都长在 `_final_gate_reading` 上，都走 `final_refused` 那条补救拍。
B_OPTIMIZATION_PENDING_CODE = "b_optimization_pending"

#: B 的收工门在「本实例名下还开着『必须收录』的义务」时的受控拒理由码
#: （B-OWED，2026-12-02）。
#:
#: 与 `B_OPTIMIZATION_PENDING_CODE` 同一族、同一处：都长在 `_final_gate_reading` 上，
#: 都走 `final_refused` 那条补救拍。真机 `projects/paper-rewrite-2` 的现场：收工
#: `can_close=false` 的头一条 blocker 是「6 条收录/重送义务还开着」，六条全部
#: `item_state=seen`、`seen_by` / `seen_step` 都在 —— 信送到了、B 也念到了，而
#: **只有 M 的收工门会报**：B 自己每一趟照常收工，义务留在板上等下一个人想起来。
B_REGISTRATION_OWED_CODE = "b_registration_owed"


def b_owed_registration_reading(loop: Any) -> dict[str, Any]:
    """B 的收工门：本实例名下还开着「必须收录」义务 ⇒ 收工受控拒（B-OWED）。

    ## 为什么这道门必须有

    真机 `projects/paper-rewrite-2`（2026-12-01 18:54 → 12-02 01:35，$15.38）：收工时
    `can_close=false`，头一条 blocker 是「6 条收录/重送义务还开着」。那 6 条全部
    `item_state=seen`（`seen_by` / `seen_step` 都落在 B 的台账号上）—— 不是没送到，
    是送到了、也没人办；而 **B 自己的收工门从来不看这一格**：t-000311 / t-000560 /
    t-000910 每一趟都照常 `done`。M 在收工门才看见，那时已经没人能办了。

    ## 判据只有一处

    「还欠不欠」= `obligations.registration_gap`（唯一实现、三态）。板上那一行是
    **地址与来路**，不是判据：板上开着而盘上事实已了结（正文 + reviewed，或命题被
    明确放弃）的进 `cleared`，**不拦**（同一次 `conductor.closing` 紧跟着的
    `obligations.reconcile` 会按证据收口）。

    ## 谁的活（地址三档，与 `Conductor.open_items_of` 同一口径）

    板项 `parent_task_id == 我`、或 `instance == 我的实例标签`、或按角色落在 B
    （`instance` 为空 —— 这是常态：`ensure_registration` 认不出收件实例时按角色开项）。
    别的实例名下的不拦（与 `_b_optimization_gate_reading` 的「别人的欠账不是我的欠账」
    同一条取舍）。

    ## 三态

    `tasks` / `statements` 读不出来 ⇒ `checked=False` 而**照样拦**：拿"没查成"当
    "没有欠账"就是把没查成折成通过。

    返回 `{applicable, checked, complete, role, instance, open, owed, cleared,
    unknown, code, why, reason}`。
    """
    out: dict[str, Any] = {"applicable": False, "checked": True, "complete": True,
                           "role": str(getattr(loop, "role", "")), "instance": "",
                           "open": 0, "owed": [], "cleared": [], "unknown": [],
                           "code": "", "why": "", "reason": ""}
    if str(getattr(loop, "role", "")) != "B":
        out["reason"] = "不是 B 那一趟 ⇒ 收录义务这一格没有对象"
        return out
    store = getattr(loop, "store", None)
    root = str(getattr(store, "root", "") or getattr(loop, "workspace_root", "") or "")
    if store is None or not root:
        missing = "没有 store" if store is None else "没有工作区根"
        out.update(applicable=True, checked=False, complete=False,
                   code=B_REGISTRATION_OWED_CODE, reason=missing,
                   why=(f"还没收工：收录义务这一格读不成 —— 这一趟{missing} ⇒ "
                        "不知道有没有签了还没收录的 ⇒ 按『没查成』挡"
                        "（不是『都收录过了』）"))
        return out
    from . import obligations as _OBL

    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不成按「没查成」挡
        out.update(applicable=True, checked=False, complete=False,
                   code=B_REGISTRATION_OWED_CODE,
                   reason=f"{type(exc).__name__}: {exc}",
                   why=(f"还没收工：板项读不出来（{type(exc).__name__}: {exc}）⇒ "
                        "不知道有没有签了还没收录的 ⇒ 按『没查成』挡"))
        return out
    me = loop_instance(loop)
    my_instance = str(getattr(loop, "instance", "") or me.get("instance") or "")
    my_task = str(getattr(loop, "my_task_id", "") or "")
    out["instance"] = my_instance
    picked: list[tuple[dict[str, Any], str]] = []
    for row in rows:
        if not str(row.get("kind") or ""):
            continue                      # 板项 = `kind` 非空的行为
        if not str(row.get("input_key") or "").startswith(_OBL.REGISTER_PREFIX):
            continue
        if str(row.get("item_state") or "") == "done" or str(row.get("item_close") or ""):
            continue
        parent = str(row.get("parent_task_id") or "")
        inst = str(row.get("instance") or "")
        if parent and parent == my_task:
            how = "parent"
        elif inst and my_instance and inst == my_instance:
            how = "instance"
        elif not inst:
            how = "role"
        else:
            continue                      # 别的实例名下：不是我的欠账
        picked.append((row, how))
    out["open"] = len(picked)
    if not picked:
        out["reason"] = "查过了：板上没有开着的「必须收录」义务"
        return out
    for row, how in picked:
        key = str(row.get("input_key") or "")
        label = key[len(_OBL.REGISTER_PREFIX):].partition("@")[0]
        if "#p" not in label:
            label = f"{label}#p1"
        sha = _OBL.register_sha_of(key)
        gap = _OBL.registration_gap(store=store, root=root, label=label, proof_sha=sha)
        one = {"task_id": str(row.get("task_id") or ""), "key": key, "label": label,
               "sha": sha, "addressed_by": how,
               "matched_by": str(gap.get("matched_by") or ""),
               "claim_source": str(gap.get("claim_source") or ""),
               "why": str(gap.get("reason") or "")}
        if not gap.get("checked"):
            one["why"] = str(gap.get("reason") or "查不成")
            out["unknown"].append(one)
        elif not gap.get("gap"):
            out["cleared"].append(one)
        else:
            out["owed"].append(one)
    if not (out["owed"] or out["unknown"]):
        out.update(applicable=True,
                   reason=(f"查过了：开着的 {out['open']} 条收录义务都已由盘上事实了结"
                           + (f"（{len(out['cleared'])} 条只差板项收口）"
                              if out["cleared"] else "")))
        return out
    if out["unknown"]:
        out["checked"] = False
    names = "；".join(
        f"{one['task_id']}（{one['label']}，sha {one['sha'][:12]}…，按 {one['addressed_by']} 投给我）"
        for one in (out["owed"] + out["unknown"])[:6])
    more = (f"（另有 {len(out['owed']) + len(out['unknown']) - 6} 条见读数）"
            if len(out["owed"]) + len(out["unknown"]) > 6 else "")
    out.update(applicable=True, complete=False, code=B_REGISTRATION_OWED_CODE,
               reason=(f"{len(out['owed'])} 条该收录而没收录"
                       + (f"、{len(out['unknown'])} 条查不成" if out["unknown"] else "")),
               why=(f"还没收工：本实例名下 {len(out['owed'])} 条「必须收录」义务还开着 —— "
                    f"{names}{more}。这些稿上有成立的 V 签，而 `statements` 那一行还"
                    "拿不出正文 + reviewed=true：那是你欠的活，不是别人的通知。"
                    "两条正路：① 把正文收进那一行 —— `own.register_statement`"
                    "（`proof_manuscript` 点那份稿）/ `own.ingest_manuscript`"
                    "（`manuscript` + `target_stmt_id`，按位置回填）；"
                    "② 确实不收录就明确放弃那一条命题（`status=abandoned` + 可解析的"
                    "放弃标记，理由与时间缺一不可）—— 届时这一项作废 expired。"
                    "办完之后这一项由框架按证据收口，不需要 ack。"
                    + (f"（另有 {len(out['unknown'])} 条查不成："
                       + "、".join(f"{o['task_id']}（{o['why']}）"
                                  for o in out["unknown"][:3])
                       + "）" if out["unknown"] else "")))
    return out


def _instance_label_of_actor(actor: Any) -> str:
    """`agent-<角色>-<实例>` 形态给出实例标签；角色级 / 自由文本 ⇒ 空串。

    只认 `identity.actor_for` 拼出来的那一种（`ACTOR_PREFIX` + 角色 + "-" + 标签），
    不拿自由文本里随便一个"-"当实例标签。为什么要这一格：产物台账老行可能只写了
    实例级 actor（`agent-F-F1`）而没写 `instance` 字段（`manuscript_producer` 会拆，
    但收编占用的老 holder 不一定），这时"有没有实例标签"仍要判得出来。
    """
    text = str(actor or "").strip()
    if not text:
        return ""
    try:
        from . import identity as _ID

        prefix = str(getattr(_ID, "ACTOR_PREFIX", "agent-"))
    except Exception:  # noqa: BLE001 —— 读不到前缀就按唯一契约值（identity 的常量）
        prefix = "agent-"
    if not text.startswith(prefix):
        return ""
    rest = text[len(prefix):]
    role, sep, instance = rest.partition("-")
    return instance if (sep and role and instance) else ""


def _owner_instance_label(who: Mapping[str, Any]) -> str:
    """归属读数的「谁的」那一格：实例标签优先，其次从 actor 拆，最后原样回 owner。

    归属不明（`attribution_known=False`）⇒ 空串：没有实例级标签时，`agent-F` /
    `agent-unknown` 也不是「谁的实例」，不许拿它冒充 owner_instance。
    """
    if not who.get("attribution_known"):
        return ""
    return str(who.get("instance") or _instance_label_of_actor(who.get("owner"))
               or who.get("owner") or "")



# FC-27：业主已批准（"逐个已知缺陷派人修"）；noai_gate 仍报
# required_approvals=2，本次只满足 1/2（业主 1 名）。
# D6 / R2：`statements.created_by` 改成实例级绝对编码之后，本文件两处读它判归属的
# 地方（`_statement_submitter` 的提交者、`loop_instance` 的 `instance_code`）必须
# 认编码，否则概念行的「欠优化」归属会静默退回 `attribution_unknown`。
def _statement_submitter(creator: Any, *, instance: str, actor: str,
                         instance_code: str = "") -> dict[str, Any]:
    """没有稿的候选：按台账那一行的 `created_by` 判"是不是我提交的"。

    与 `optimization_submitter`（按稿认）同形，源不同：概念 / 定义的第一份良定义稿
    还没有稿可认，唯一留得下痕迹的是登记时写进 `statements.created_by` 的那一格。

    ## 两种写法（D6 / R2 之后）

    - 实例级绝对编码（`t-…`，新写法）：判据键就是它，与本趟的 `instance_code`
      直接比（`same` / `foreign`）。两边有一边没有码 ⇒ `attribution_known=False`
      （判不了），不拿名册名 / actor 字符串兜底；
    - **actor / 角色名**（`agent-B-<实例>` / `secretary-B`，改前的老行）：仍按
      `_instance_label_of_actor` 拆实例标签，那一格只有角色级标签 ⇒ 归属不明。

    三态：`checked=True` 且 `attribution_known=True` ⇒ 按 `mine` 分；
    `attribution_known=False`（那一格没有可比的身份）⇒ 不折成"别人的"。
    """
    text = str(creator or "").strip()
    from . import identity as _ID

    if _ID.looks_like_instance_code(text):
        mine_code = str(instance_code or "").strip()
        out: dict[str, Any] = {"checked": True, "mine": False,
                               "attribution_known": bool(mine_code),
                               "instance": mine_code, "owner": text,
                               "instance_code": text, "why": ""}
        if not mine_code:
            out["why"] = (f"登记那一格是实例码 {text}，而这一趟的实例码读不出来"
                          "⇒ 判不了是不是我提交的（不拿名册名兜底）")
            return out
        out["mine"] = text == mine_code
        if not out["mine"]:
            out["why"] = f"提交者是另一个实例（实例码 {text}）"
        return out
    label = _instance_label_of_actor(text)
    out = {"checked": True, "mine": False, "attribution_known": False,
           "instance": label, "owner": text, "instance_code": "", "why": ""}
    if not label:
        out["why"] = (f"登记那一格没有实例标签（created_by={text or '空'}）"
                      "⇒ 判不了是不是我提交的")
        return out
    out["attribution_known"] = True
    out["mine"] = bool(instance) and label == str(instance)
    if not out["mine"]:
        out["why"] = f"提交者是另一个实例（{label}）"
    return out


def optimization_bucket(who: Mapping[str, Any], *,
                        has_manuscript: bool, kind: str = "") -> str:
    """一条候选该进哪一格（四格互斥；`attribution_unknown` 不折成 `not_mine`）。

    - `pending`：这一份是**我**提交的（`who.mine`）；
    - `unattributed`：候选没有原稿（`has_manuscript=False`）—— 它不欠优化，
      欠的是产出方的稿；非命题类（concept / definition）例外，见下一段；
    - `not_mine`：查过了，提交者是**另一个实例**（两处痕迹里有实例级标签）；
    - `attribution_unknown`：有原稿，但两处痕迹都**没有实例级标签**（例如只有角色级
      `agent-F`、或什么都没有）⇒ 归属不明，单列一格，**不折成「不是我提交的」**。
    """
    if who.get("mine"):
        return "pending"
    if not has_manuscript:
        # 2026-12-05（业主口径）：B 的优化只管自己提交的那一批，概念也一样。
        # 概念行没有稿不是「欠别人一份稿」，而是「这一条还没有人开始写良定义稿」；
        # 归属按台账 created_by 的实例标签判（agent-B-<实例>），判不出就单列
        # attribution_unknown（不折成别人的，也不静默算给谁）。
        if str(kind or "").strip().lower() in S.STATEMENT_NON_PROPOSITION_KINDS:
            return "not_mine" if who.get("attribution_known") else "attribution_unknown"
        return "unattributed"
    return "not_mine" if who.get("attribution_known") else "attribution_unknown"


def optimization_attribution_note(rows: list[Mapping[str, Any]]) -> str:
    """「归属不明」那一句（进收工读数的 `notes`；逐条点名；**不据此拒收工**）。"""
    names = "；".join(
        f"stmt:{str(one.get('stmt_id') or '')}（{str(one.get('manuscript') or '')}）"
        for one in list(rows)[:5])
    more = (f"（另有 {len(rows) - 5} 条见读数）" if len(rows) > 5 else "")
    return (f"另有 {len(rows)} 条归属不明（没有实例标签），"
            f"未计入你的欠优化：{names}{more}")


def optimization_submitter(root: str, rel: str, *, instance: str = "",
                           actor: str = "") -> dict[str, Any]:
    """这一份稿的「提交者」是不是我（纯读；只读既有的两处实例痕迹）。

    ## 两处痕迹（K8 / K17 已经在写，不新造第三处）

    - 产物台账：`agent_f.pending.manuscript_producer` 的 `producer_instance` /
      `producer_actor`（稿是我写的那一档，写稿口 `manuscriptform.commit_manuscript`
      落的是它）；
    - 收编占用：`manuscriptids.intake_claim` 的 `instance` / `owner`（稿是我收进台账
      的那一档，`own.ingest_manuscript` 落的是它）。

    ## 「我」是谁

    `instance` / `actor` 是这一趟的实例标签（`AgentLoop._b_optimization_gate_reading`
    从 `loop_instance` 取，与 K8 的 `signed_candidates(owner=…)` 同一枚标签）。
    判定只有一条：**哪一处痕迹的标签与我的标签逐字相同，这份稿就是我提交的**。
    两处都没有标签时按「同一个角色只有那一个实例」读成我的（单实例工作区的常态）——
    这一档不是猜：我的标签也是空，两个空相同。

    ## 三态

    `checked=False` = 产物台账**或收编占用**读不出来（"没查成"不是"不是我提交的"）；
    这一档由调用方按 fail-closed 处置（`_b_optimization_gate_reading` 就是拒收工）。

    `mine=False` 再分两档（由 `attribution_known` 回答，别在调用方重猜一遍）：

    - `attribution_known=True`：查过了，提交者是**另一个实例**（两处痕迹里有实例级
      标签，例如 `instance="B2"` 或 actor `agent-B-B2`）⇒ 「别人的」；
    - `attribution_known=False`：有稿，但两处痕迹都**没有实例级标签**（只有角色级
      `agent-F` / `agent-unknown`，或什么都没有）⇒ **归属不明**。调用方必须单列
      （`attribution_unknown`），不许把它折成「不是我提交的」。

    返回 `{checked, mine, instance, owner, attribution_known, source, why}`。
    """
    out: dict[str, Any] = {"checked": False, "mine": False, "instance": "",
                           "owner": "", "attribution_known": False,
                           "source": "", "why": ""}
    rel_txt = str(rel or "").strip().replace("\\", "/")
    if not rel_txt:
        out.update(checked=True, why="没有稿路径 ⇒ 这一行没有可归属的稿")
        return out
    from . import manuscriptids as _MID

    try:
        from .agent_f.pending import manuscript_producer as _producer
    except Exception as exc:  # noqa: BLE001 —— 读口接不上按「没查成」
        out["why"] = f"产物台账读口接不上（{type(exc).__name__}: {exc}）"
        return out
    try:
        prod = dict(_producer(root, rel_txt) or {})
    except Exception as exc:  # noqa: BLE001 —— 读不成不是「没有归属」
        out["why"] = f"产物台账读不出来（{type(exc).__name__}: {exc}）"
        return out
    if not prod.get("checked"):
        out["why"] = str(prod.get("why") or "产物台账读不出来")
        return out
    out["checked"] = True
    prod_instance = str(prod.get("producer_instance") or "")
    prod_actor = str(prod.get("producer_actor") or "")
    ledger_producer = str(prod.get("ledger_producer") or "")
    claim_read: dict[str, Any] = {}
    try:
        claim_read = dict(_MID.intake_claim_reading(root, rel_txt) or {})
    except Exception as exc:  # noqa: BLE001 —— 读不成是「没查成」，不是「没有收编者」
        claim_read = {"checked": False,
                      "why": f"收编占用读不出来（{type(exc).__name__}: {exc}）"}
    if not claim_read.get("checked"):
        # 三态：这一份稿的收编者读不出来 ⇒ 判不了「是不是我提交的」。
        # 把它折成「不是我提交的」会让 B 在占用登记坏掉时躲过自己那批欠优化的账，
        # 所以由调用方按 fail-closed 处置（与产物台账读不出来同一档）。
        out["checked"] = False
        out["why"] = str(claim_read.get("why") or "收编占用读不出来")
        return out
    claim = dict(claim_read.get("holder") or {})
    claim_instance = str(claim.get("instance") or "")
    claim_owner = str(claim.get("owner") or "")
    # 2026-12-10：收编占用那一侧的展示格按 2026-12-09 的口径拆成了
    # `task_id`（判据键）+ `roster_name`（展示名），`instance` 可能为空 —— 而
    # `owner` 是实例级 actor（`agent-B-B1`）。展示标签优先取实例级 actor 里那个
    # 实例名：否则这一格会退到产物台账的 `producer_actor`（F 的稿子上写的是
    # `agent-F`，角色桶，不是任何实例），把「谁提交的」读成 `agent-F`。
    out["instance"] = (prod_instance or claim_instance
                       or _instance_label_of_actor(claim_owner))
    out["owner"] = prod_actor or ledger_producer or claim_owner
    #: 两处痕迹里有没有**实例级**标签（角色级 actor `agent-F` 不算）。
    #: 这一格是「归属不明」的唯一判据：调用方不许再按 `owner` 非空当「归属已查清」——
    #: `agent-F` / `agent-unknown` 都是非空字符串，却都不指向任何实例。
    out["attribution_known"] = bool(
        prod_instance or claim_instance
        or _instance_label_of_actor(prod_actor)
        or _instance_label_of_actor(ledger_producer)
        or _instance_label_of_actor(claim_owner))
    if instance and (prod_instance == instance or claim_instance == instance):
        out.update(mine=True, source="instance")
        return out
    if actor and (prod_actor == actor or ledger_producer == actor
                  or claim_owner == actor):
        out.update(mine=True, source="actor")
        return out
    if not instance and not actor and not (prod_instance or claim_instance
                                           or prod_actor or claim_owner):
        out.update(mine=True, source="single_instance")
        return out
    out["source"] = "other"
    if out["attribution_known"]:
        out["why"] = (
            f"这一份稿的提交者标签是 {_owner_instance_label(out)}，"
            f"不是这一趟的 {instance or actor or '（空）'} ⇒ 别人的欠账不是我的欠账")
    else:
        out["why"] = (
            "这一份稿的两处痕迹都没有实例标签"
            f"（owner={out['owner'] or '（空）'}）⇒ 归属不明"
            "（不是「不是我提交的」）")
    return out


def closing_gate_consulted(loop: "AgentLoop") -> dict[str, Any]:
    """这一趟跑过 `conductor.closing` 没有（唯一判据；反真空用例只打这一处桩）。

    读的是循环自己记下的成功调用（`AgentLoop._closing_gate_readings`），
    不是盘上的判据文件：`out/report/m-verdicts.jsonl` 只在 M 给了 `goal_met` 时才写，
    而"跑了门、看了读数、判了不交"同样是跑过 —— 这一格问的是有没有把门问过。
    """
    calls = [dict(x) for x in (getattr(loop, "_closing_gate_readings", None) or [])]
    return {"consulted": bool(calls), "calls": len(calls),
            "last": calls[-1] if calls else {}}


#: 收工结论不是 pass 时 final 那一拍的受控停止理由（ROOTGATE-②，2026-11-19）。
#:
#: 为什么要有这两档：改前 final 那一拍一律 `stop_reason="final"` ⇒ 退出码 0，
#: 而八格 6/8 的那一趟正是这么被读成"跑成了"（真机 `projects/lp-ball-11`）。
#: `closing_failed` 归 1（查过了、结论是坏），`closing_unknown` 归 2（没查成）。
CLOSING_FAILED_STOP = "closing_failed"
CLOSING_UNKNOWN_STOP = "closing_unknown"

#: 停手那一刻要补跑一次收工门读数的停止理由族（G25，2026-12-02）。
#:
#: ## 为什么要有这一族
#:
#: `_final_gate_reading` 只有一个调用点（`run()` 里 `shape == "final"` 那一支）。
#: 真机 `projects/paper-rewrite-3` 第二趟 M：88 分 07 秒 / 47 步 / `conductor.closing`
#: 0 次 / `stop_reason=no_progress_limit`，`agent_run_end` 的 44 个键里 9 个收工键
#: **全部 ABSENT**（`closing_gate` / `closing_machine` / `closing_authority` /
#: `final_refused` / `machine_pass` / `can_close` / `delivery_risk` / `retire` /
#: `programs`）—— 这一趟"没交东西"没有任何一格说得出。这一族就是那批"模型没有发
#: final 的收工方式"；停手那一刻用只读入口 `closing.check_closing` 补跑一次，
#: 把八格 / blocker / warning / `can_close` 落进 `agent_run_end.closing_on_stop`。
#:
#: ## 为什么不在这里面的两档
#:
#: - `final`：那一支已经跑过 `_final_gate_reading`，再跑一次是重复（记 `already_ran`）；
#: - `final_refused` / `closing_failed` / `closing_unknown`：也都是从 final 那一支
#:   出来的，门已经跑过（`final_refused` 还跑过最多 `max_final_refused` 次）。
#:
#: ## 为什么还有四个"产品里的拼法"
#:
#: `refusal_stopped` / `dead_loop_stopped` 是 `no_progress_limit` 的两档旗标
#: （`stop_reasons.STOP_REASONS` 只有一档）；`force_stop` / `ask_cancelled` /
#: `interrupted_by_parent` 与 `stop_file` 同属"被用户 / 父叫停"那一族（退出码 4）。
#: 给它们名字是因为这一格问的是"停手方式"，不是"退出码表里有几档"。
CLOSING_ON_STOP_REASONS = frozenset({
    "no_progress_limit", "refusal_stopped", "dead_loop_stopped",
    "budget", "wall_clock", "stop_file", "force_stop", "cancelled",
    "ask_cancelled", "interrupted_by_parent",
})


def unsigned_split_reading(readings: Mapping[str, Any] | None) -> dict[str, Any]:
    """从一份收工读数里取「够票未落签」与「一次都没送过」两栏（P2 / G15 唯一读口）。

    `readings` 是 `conductor.closing` 回执的 `readings`（里面有
    `statements_unsigned`）。两档的处置相反：`unissued` 是"V 票已够、签文件没写盘"
    的**框架事故**（查签发那一步，不用重送审），`never_submitted` 才要补送 V。

    三态：回执里没有这一格 / 那一格 `checked=False` ⇒ `checked=False`，计数是
    `None`（不是 0）—— "没查成"与"没有"必须分得开。`line` 是给 M 看的那一行
    （逐号前 5）。
    """
    read = dict(readings) if isinstance(readings, Mapping) else {}
    su = read.get("statements_unsigned")
    su = dict(su) if isinstance(su, Mapping) else {}
    checked = bool(su.get("checked"))
    un = [dict(x) for x in (su.get("unissued") or ()) if isinstance(x, Mapping)]
    ns = [dict(x) for x in (su.get("never_submitted") or ()) if isinstance(x, Mapping)]
    un_ids = [str(x.get("stmt_id") or "") for x in un if str(x.get("stmt_id") or "")]
    ns_ids = [str(x.get("stmt_id") or "") for x in ns if str(x.get("stmt_id") or "")]

    def _count(raw: Any, fallback: int) -> int | None:
        if raw is None:
            return fallback if checked else None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    un_n = _count(su.get("unissued_count"), len(un))
    ns_n = _count(su.get("never_submitted_count"), len(ns))
    line = ""
    if un_n:
        line = (f"够票未落签：{un_n} 条（{'、'.join(un_ids[:5])}"
                f"{'…' if un_n > len(un_ids[:5]) else ''}；"
                "V 票已够而签文件没写盘 ⇒ 框架事故，不用重送审；读数，不拦门）")
    return {"checked": checked, "unissued_count": un_n,
            "unissued_ids": un_ids[:5], "unissued_all_ids": un_ids,
            "never_submitted_count": ns_n, "never_submitted_ids": ns_ids,
            "line": line}


def closing_readings_summary(loop: Any) -> dict[str, Any]:
    """最后一次 `conductor.closing` 回执里的「够票未落签」那一行（给 M 的 final 摘要）。

    为什么从 `_closing_gate_readings` 读而不是再跑一次门：final 那一刻 M 手里已经
    有它自己跑出来的回执（`_do_tool` 记的），再跑一次是重复；而"这一趟没跑过门"
    正是 22B 那一档要拒的事，不该在这一格里重算一遍。

    三态：没跑过门 / 老回执没有 `statements_unsigned` 那一格 ⇒ `checked=False`
    且 `reason` 说清是哪一种（不是"没有够票未落签"）。
    """
    calls = [dict(x) for x in (getattr(loop, "_closing_gate_readings", None) or [])]
    if not calls:
        return {"checked": False, "line": "",
                "reason": "这一趟没跑过 `conductor.closing` ⇒ 没有收工摘要"
                          "（不是「没有够票未落签」）"}
    last = dict(calls[-1])
    uns = dict(last.get("unsigned") or {})
    if not uns:
        return {"checked": False, "line": "",
                "reason": "最后一次 `conductor.closing` 的回执里没有 "
                          "`statements_unsigned` 那一格（不是「没有够票未落签」）"}
    return {**uns, "reason": ""}



def final_stop_reason(loop: Any, run: Any = None) -> str:
    """final 那一拍该落哪个 `stop_reason`（只读 `conductor.closing` 的那一份结论）。

    - 没跑过收工门 / 结论是 `pass` ⇒ `"final"`（0）；
    - 只有权威的那一次门（完整八格且给了 `project_dir` / `report_path`）才改停止
      理由：部分读数（链条彩排只跑门、不交项目根）是读数，不是"这一趟交付的结论"；
    - 非权威的那一份在这里仍然读作 `final`（业主 2026-11-19 裁定 ①「运行中途的
      closing 只取读数，允许，不参与退出码」）：它不改退出码；"交 final 的那一刻必须
      是权威的"那一半由 :func:`closing_final_authority` 受控拒（裁定 ②）。
      两处是同一份裁定的两半，别在任何一处把另一半重算一遍。
    - 结论 `fail` ⇒ `"closing_failed"`（1）；
    - 结论 `unknown` ⇒ `"closing_unknown"`（2）—— 但只在"这一趟本来就要过门"时
      生效（研究型 / 有门的项目）：非研究型项目顺手跑一次门读到 unknown，不该把一趟
      正常收工改判成"没查成"。
    - `NO-GATE.json` 明确声明不设门 ⇒ 不据此改停止理由（显式豁免仍是显式豁免）。

    2026-11-19 之前这里不存在：`stop_reason=final` 一律 0，八格 6/8 也 0。
    """
    calls = [dict(x) for x in (getattr(loop, "_closing_gate_readings", None) or [])]
    if not calls:
        return "final"
    verdict = dict((calls[-1] or {}).get("verdict") or {})
    state = str(verdict.get("verdict") or "")
    if state in ("", "pass"):
        return "final"
    if not verdict.get("authoritative", False):
        # 这一趟没有按"完整交付门"问过（没给项目根 / 报告路径）⇒ 那几格只能说
        # unknown；拿它改运行收工的退出码，会让所有链条彩排一律变成"没完成"。
        return "final"
    root = str(getattr(getattr(loop, "store", None), "root", "")
               or getattr(loop, "workspace_root", "") or "")
    exempt = no_gate_declaration(root) if root else {"declared": False}
    if exempt.get("declared"):
        return "final"
    if state == "unknown" and not closing_gate_requirement(loop).get("required"):
        return "final"
    if run is not None:
        run.notes.append(
            f"收工结论是 {state}（不是 pass）⇒ 这一趟不以 final 收工"
            f"（`stop_reason={CLOSING_FAILED_STOP if state == 'fail' else CLOSING_UNKNOWN_STOP}`）："
            f"{verdict.get('reason') or '见收工门读数'}")
    return CLOSING_FAILED_STOP if state == "fail" else CLOSING_UNKNOWN_STOP


def closing_final_authority(
        loop: Any, *, gate_req: Mapping[str, Any] | None = None,
        consulted: Mapping[str, Any] | None = None,
        exemption: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """交 final 的那一刻，手里那份收工读数算不算权威结论（唯一判据）。

    业主 2026-11-19 的两句话是本函数的全部规格：

    - ①「运行中途的 closing（只取读数）= 非权威，允许，不参与退出码」——
      所以这一格不看中途那些调用、也不自己改 `stop_reason`；那一半留在
      :func:`final_stop_reason`（它见到非权威就读作 `final`，设计保留）。
    - ②「但交 final 的那一刻必须有一份权威结论：若 final 时拿到的是
      non-authoritative ⇒ 受控拒，让 M 带上 `project_dir` / `report_path` 重交；
      不许 rc=0」—— 这一格判的就是"final 时手里那一份"。

    为什么要单开一个函数、而不是把判断塞进 `_final_gate_reading` 的 if 里：
    反真空用例只打这一处桩（与 :func:`closing_gate_consulted` 同一条纪律）——
    把它打桩成 `{"refuse": False}` ⇒ "非权威 final 被拒"那条判据必须红。
    判据只有一份实现，拒绝文案也只有一份（拒信里要点名那两个参数）。

    输入（都可省略，省略时按 `loop` 现读）：

    - `gate_req`：:func:`closing_gate_requirement` 的读数。`required=False`
      （非研究型、也没有门）⇒ 这一格没有对象，不拒：那正是①说的"允许"。
    - `consulted`：:func:`closing_gate_consulted` 的读数（`last` 是最后一次成功调用的读数）。
    - `exemption`：`NO-GATE.json` 的读数。显式豁免仍是显式豁免。

    返回 `{"refuse", "code", "authoritative", "checked", "why", "how_to_fix", "last"}`：

    - `checked=False`：这一趟没跑过门 / 这一趟没有门对象 / 最后一次调用没回
      `readings.verdict`。三态里的"没查成"，不折成"非权威"（也绝不折成"权威"）；
    - `authoritative=True`：最后一次调用就是权威的一次（`project_dir` 与 `report_path`
      都给全了、八格也跑全了）⇒ `refuse=False`；
    - `authoritative=False`：判过了、结论是非权威 ⇒ `refuse=True`，`code` 是
      :data:`CLOSING_NOT_AUTHORITATIVE_CODE`，`why` 与 `how_to_fix` 点名两个参数。
    """
    gate = dict(gate_req) if gate_req is not None else closing_gate_requirement(loop)
    calls = dict(consulted) if consulted is not None else closing_gate_consulted(loop)
    exempt = (dict(exemption) if exemption is not None
              else no_gate_declaration(gate.get("root")))
    last = dict((calls.get("last") or {}).get("verdict") or {})
    out: dict[str, Any] = {
        "refuse": False, "code": "", "authoritative": None, "checked": False,
        "why": "", "how_to_fix": "", "last": last,
        "required": bool(gate.get("required")), "consulted": bool(calls.get("consulted")),
        "exempt": bool(exempt.get("declared")),
    }
    if not gate.get("required"):
        out["why"] = ("非研究型、也没有门（没有研究问题 / 验收表 / 论文包）⇒ 这一格没有对象："
                      "中途拿来看的那一份非权威读数允许存在，不影响退出码（裁定 ①）")
        return out
    if exempt.get("declared"):
        out["why"] = f"这一趟按 no_gate 声明放行：{exempt.get('reason') or '（已声明）'}"
        return out
    if not calls.get("consulted"):
        # 从未跑过门由 22B 那一档拒（`CLOSING_NOT_RUN_CODE`）；这里不重复报同一个病。
        out["why"] = "这一趟没跑过收工门 ⇒ 这一格没有可判的读数（22B 那一档负责拒）"
        return out
    if not last:
        out["why"] = ("最后一次 `conductor.closing` 没回 `readings.verdict` ⇒ "
                      "这一格没查成（不折成「非权威」，也不折成「权威」）")
        return out
    out["checked"] = True
    out["authoritative"] = bool(last.get("authoritative", False))
    if out["authoritative"]:
        out["why"] = "最后一次收工门是权威的一次（完整八格 + 给了 project_dir / report_path）"
        return out
    out.update(
        refuse=True, code=CLOSING_NOT_AUTHORITATIVE_CODE,
        why=("还没收工：交 final 需要一份**权威**的收工结论，而手里这一份不是 —— "
             "最后一次 `conductor.closing` 没有同时给 `project_dir` 与 `report_path` ⇒ "
             "`authoritative=False`：`report_shape` / `acceptance` / `artifact_ledger` "
             "那几格只能说「没查成」，它不是「这一趟能不能交」的结论。"
             "（按裁定 ①：运行中途拿这份读数来看是允许的，它不参与退出码；"
             "但**交 final 的那一刻**必须换成权威的那一份。）"),
        how_to_fix=("重跑一次 `conductor.closing`，把两个参数都带上：`project_dir` 给项目根"
                    "（这个工作区就是根 ⇒ `\".\"`；给 `out/package` 会把 `out/package` 再拼一次），"
                    "`report_path` 给报告路径（`out/report/REPORT.md`）。"
                    "拿到权威读数之后，按它的 `failed` / `unknowns` 逐条处置，再发 final。"
                    "若这一趟应当明确不设门：写 `out/report/NO-GATE.json`"
                    "（`{\"no_gate\": true, \"reason\": \"…为什么这一趟不需要收工门…\"}`）再发 final。"),
    )
    return out


#: 交 final 的那一刻，手里那份权威收工读数的 `machine_pass` 是假时的受控拒理由码。
#:
#: 与 22B 的 `CLOSING_NOT_RUN_CODE`、FINALAUTH 的 `CLOSING_NOT_AUTHORITATIVE_CODE`
#: 同一族、同一处：都长在 `_final_gate_reading` 上，都走 `final_refused` 那条补救拍
#: （连着被拒满 `max_final_refused` 拍 ⇒ 退出码 5）。
#:
#: 为什么要有这一档（`temp/fmc/REPORT.md` R2 / 建议 3）：改前那道闸的注释自己写着
#: 「跑过门之后，"门说了什么"**不影响**这道闸……这一道只问"有没有把门问过"」
#: ⇒ `machine_pass=false` 只改退出码（`final_stop_reason` ⇒ `closing_failed`），
#: `final` 照样被记下、交接手稿照样落。真机 `projects/ode-cdc`：三次读数一致
#: `machine_pass=false`（acceptance fail + 3 条 blocker），4 次 `final_refused` 的
#: `why` 里**一次都没提到它**（只提名册销号）。
CLOSING_MACHINE_FAIL_CODE = "closing_machine_fail_before_final"

#: 门没查成（拿不到可判的 `machine_pass` / 只拿到 false 而没有逐格读数）时的受控拒理由码。
#:
#: 三态不许折平：没查成既不是"可以 final"，也不是"门说 fail"。所以它有自己的码、
#: 自己的措辞，且**照样拒**（把"没查成"放行，等于把三态折成"可以交"）。
#:
#: 注意它与"`machine_pass=false` 只由 unknown 格造成"是两件事：后者逐格读数都在、
#: 只是有一格没查成 ⇒ 不拒（判断权归 M）；这一档是连"谁拖假的"都读不到 ⇒ 判不了 ⇒ 拒。
CLOSING_MACHINE_UNCHECKED_CODE = "closing_machine_unchecked_before_final"


def closing_machine_gate(
        loop: "AgentLoop", *, gate_req: Mapping[str, Any] | None = None,
        consulted: Mapping[str, Any] | None = None,
        exemption: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """交 final 的那一刻，收工门那八格说了什么（`machine_pass` 是唯一判据，三态）。

    ## 为什么要这一格（业主授权的收工通道改动，2026-11-28）

    `_final_gate_reading` 此前只问"有没有把门问过"（22B），"门说了什么"由 M 自己判。
    真机 `projects/ode-cdc` 的形态：门三次都说 `machine_pass=false`（`acceptance` 那一格
    fail + 3 条 blocker：5 条 open findings 未复核 / `claim-1` 引 `lit:000002` 实词无交集 /
    正文结果章节没引台账），而 M 每一次 final 都被"名册销号"拦下 —— 拒信只提名册，
    于是它一直在销号，**始终没看见门在说什么**。这一格把门自己的结论接进同一道闸：
    `machine_pass=false` ⇒ final 受控拒，拒信逐格点名"哪几格不是 pass、各自为什么"。

    三态（本函数自己的口径，写在这里就是定义）：

    - `machine_pass is True` ⇒ `state="pass"`，不拒（门说可以交）；
    - `machine_pass is False` ⇒ **先看它是被谁拖假的**（`machine_pass` 是"八格全 pass"
      且没有 blocker 的旧读数；**它本身不是门**，业主 2026-11-28：「不是闸去要求」）：
      * 由 **fail** 造成（有 `status=fail` 的格，或有 blocker）⇒ `state="fail"`、
        `code=CLOSING_MACHINE_FAIL_CODE`，**拒**：拒信点名所有 fail 的格与 blocker
        及它们的 `why`（保留 `fix-final-gate` 的行为与逐格点名）；
      * 只由 **unknown** 造成（没有 fail / blocker，有 `status=unknown` 的格）⇒
        `state="unknown"`、**不拒**：逐格点名"哪一格没查成、为什么"；带不带这个未知
        收工是 **M 的判断权**（业主：「究竟最后写什么由 M 判断」），不是闸的；
      * 只由 **na** 造成（没有 fail / blocker / unknown，有 `status=na` 的格）⇒
        `state="na"`、**不拒**：`na` 是"没有可判对象"，不是缺陷、也不是通过；
      * 只拿到 false、逐格读数读不到 ⇒ `state="unchecked"`、
        `code=CLOSING_MACHINE_UNCHECKED_CODE`，**拒**：判不了"是谁拖假的"就不许
        读成"可以 final"；
    - 拿不到可判的 `machine_pass`（最后一次调用没回 `readings.verdict` / 那一格不是布尔 /
      老版本没这一格）⇒ `state="unchecked"`、`code=CLOSING_MACHINE_UNCHECKED_CODE`，
      **拒**：没查成不是过，也不是不过。

    为什么只拦 fail 而不拦 unknown / na（2026-11-28，两份半成品撞车的修法）：
    `fix-readings-truth` 把"零承重断言"记成 `unknown`（"没有可判对象不许记 pass"，
    这一半对），`fix-final-gate` 又让 `machine_pass=false`（含 `verdict=unknown`）
    一律拒 final ⇒ 合起来，一份没有承重断言的论文永远收不了工（rc=5）。业主三条口径
    是唯一依据：「不是闸去要求」「不许把它变成 fail」「究竟最后写什么由 M 判断」。
    所以闸只拦确定的坏（fail / blocker）；unknown 与 na 逐格点名、不单独构成
    "不许 final"。零承重断言那一格本身改记 `na`（`closing._check_load_bearing`），
    `unknown` 只留给"有对象、却查不成"。

    没有对象的三档**不拒**（这三档交给已有的闸说，别在这里重复报同一个病）：
    `required=False`（非研究型 ⇒ 没有门）、`NO-GATE.json` 已声明、`consulted=False`
    （从未跑过门 ⇒ 22B 的 `CLOSING_NOT_RUN_CODE` 负责拒）。

    为什么单开一个函数（与 :func:`closing_final_authority` 同一条纪律）：反真空用例
    只打这一处桩 —— 把它打桩成 `{"refuse": False}`（等价于"只看问过没有"）⇒
    "`machine_pass=false` 由 fail 造成被拒"那条判据必须红。
    （`tests/test_fixfinal_machine_pass_blocks_final.py`、`tests/test_load_bearing_na_and_final_gate.py`）

    返回 `{"refuse","code","checked","state","machine_pass","verdict","cells",
    "fail_cells","unknown_cells","na_cells","blockers","reason","why","how_to_fix","last"}`。
    """
    gate = dict(gate_req) if gate_req is not None else closing_gate_requirement(loop)
    calls = dict(consulted) if consulted is not None else closing_gate_consulted(loop)
    exempt = (dict(exemption) if exemption is not None
              else no_gate_declaration(gate.get("root")))
    last = dict((calls.get("last") or {}).get("verdict") or {})
    call = dict(calls.get("last") or {})
    # 老回执的兼容：`_do_tool` 在记 `readings.verdict` 之外，还把工具回执顶层的
    # `machine_pass` 单独记了一格。早期/替身回执可能只有顶层那一格（没有 `readings.verdict`）
    # ⇒ 用它当同一份判据，但"逐格读数"仍按"没读到"处理（不许把"没逐格读数"折成"八格全 pass"）。
    if not isinstance(last.get("machine_pass"), bool) \
            and isinstance(call.get("machine_pass"), bool):
        last = {"machine_pass": bool(call["machine_pass"]),
                "verdict": str(last.get("verdict") or ""),
                "cells": list(last.get("cells") or ()),
                "blockers": list(last.get("blockers") or ()),
                "reason": str(last.get("reason") or "")}
    out: dict[str, Any] = {
        "refuse": False, "code": "", "checked": False, "state": "",
        "machine_pass": None, "verdict": "", "cells": [],
        "fail_cells": [], "unknown_cells": [], "na_cells": [],
        "blockers": [], "reason": "", "why": "", "how_to_fix": "", "last": last,
    }
    if not gate.get("required"):
        out["state"] = "no_object"
        out["why"] = ("非研究型、也没有门 ⇒ 这一格没有对象（门那八格不是这一趟的交付口径）")
        return out
    if exempt.get("declared"):
        out["state"] = "exempt"
        out["why"] = f"这一趟按 no_gate 声明放行：{exempt.get('reason') or '（已声明）'}"
        return out
    if not calls.get("consulted"):
        out["state"] = "not_consulted"
        out["why"] = "这一趟没跑过收工门 ⇒ 这一格没有可判的读数（22B 那一档负责拒）"
        return out
    if not last:
        out.update(
            checked=False, state="unchecked", refuse=True,
            code=CLOSING_MACHINE_UNCHECKED_CODE,
            why=("还没收工：最后一次 `conductor.closing` **没回** `readings.verdict` ⇒ "
                 "门那八格说了什么在盘上读不到（这一格按『没查成』拦，不按『干净』放行，"
                 "也不折成『门说 fail』）⇒ 重跑一次 `conductor.closing`，确认它回了 "
                 "`readings.verdict.machine_pass`，再发 final（收工门这一格）"),
            how_to_fix=("重跑 `conductor.closing`（带 `project_dir` / `report_path`），"
                        "看回执里的 `readings.verdict.machine_pass` 与 `failed`；"
                        "拿不到这两格就说明这一版门的回执形状变了，先修门再收工"),
        )
        return out
    out["verdict"] = str(last.get("verdict") or "")
    cells = [dict(c) for c in (last.get("cells") or ()) if isinstance(c, Mapping)]
    out["cells"] = cells
    out["fail_cells"] = [str(c.get("check") or "") for c in cells
                         if str(c.get("status") or "") == "fail"]
    out["unknown_cells"] = [str(c.get("check") or "") for c in cells
                            if str(c.get("status") or "") == "unknown"]
    out["na_cells"] = [str(c.get("check") or "") for c in cells
                       if str(c.get("status") or "") == "na"]
    out["blockers"] = [dict(b) for b in (last.get("blockers") or ())
                       if isinstance(b, Mapping)]
    out["reason"] = str(last.get("reason") or "")
    mp = last.get("machine_pass")
    if not isinstance(mp, bool):
        out.update(
            checked=False, state="unchecked", refuse=True,
            code=CLOSING_MACHINE_UNCHECKED_CODE,
            why=("还没收工：最后一次 `conductor.closing` 的 "
                 "`readings.verdict.machine_pass` **不是布尔**"
                 f"（读到 {mp!r}）⇒ 门那八格说没说可以交，这一格判不了 "
                 "（按『没查成』拦：不折成『可以 final』，也不折成『门说 fail』）"
                 "⇒ 重跑一次门；若仍然没有这一格，说明这一版门的回执形状变了"),
            how_to_fix="重跑 `conductor.closing`（带 `project_dir` / `report_path`）再发 final",
        )
        return out
    out["machine_pass"] = mp
    if mp is True:
        out.update(checked=True, state="pass",
                   why="门自己的机器口径是 pass（`machine_pass=true`）")
        return out
    # ---- machine_pass=false：先看它是被谁拖假的，再决定拒不拒 ----
    #
    # 2026-11-28（业主口径 + 两条路撞车后的口径合一）：`machine_pass` 是"八格全 pass"
    # 的旧读数，**它本身不是门**。旧行为把 `machine_pass=false` 一律拒，于是两份半成品
    # 合起来成了：零承重断言 ⇒ `load_bearing=unknown` ⇒ `machine_pass=false` ⇒ 一份
    # 没有承重断言的论文永远收不了工。业主三条口径：「不是闸去要求」「不许把它变成
    # fail」「究竟最后写什么由 M 判断」。
    #
    # 现在按 **原因** 分三档：
    #   - fail（有 fail 格 / 有 blocker）⇒ 拒（确定的坏，保留 fix-final-gate 的逐格点名）；
    #   - 只由 unknown 造成 ⇒ 不拒，逐格点名"哪一格没查成"（M 判带不带这个未知收工）；
    #   - 只由 na 造成 ⇒ 不拒，逐格点名（`na` 是"没有可判对象"，不是缺陷也不是通过）；
    #   - 逐格读数读不到、只拿到一个 false ⇒ 判不了原因 ⇒ 拒（没查成，不是可以 final）。
    def _cell_line(c: Mapping[str, Any]) -> str:
        return (f"{c.get('check')}（{c.get('status')}）："
                f"{str(c.get('why') or '门没给这一格的原因')}")

    group_lines: list[str] = []
    if out["fail_cells"]:
        group_lines.append("判 fail 的格 —— " + "；".join(
            _cell_line(c) for c in cells if str(c.get("status") or "") == "fail"))
    if out["unknown_cells"]:
        group_lines.append("没查成的格 —— " + "；".join(
            _cell_line(c) for c in cells if str(c.get("status") or "") == "unknown"))
    if out["na_cells"]:
        group_lines.append("不适用的格（`na` 不是 pass、也不是缺陷）—— " + "；".join(
            _cell_line(c) for c in cells if str(c.get("status") or "") == "na"))
    if out["blockers"]:
        group_lines.append("blocker —— " + "；".join(
            f"{b.get('check')}/{b.get('code')}：{str(b.get('why') or '')}"
            for b in out["blockers"]))
    if out["reason"]:
        group_lines.append(f"门自己的结论是 `verdict={out['verdict'] or '?'}`（{out['reason']}）")
    detail = "。".join(line for line in group_lines if line) or "门没给逐格读数"
    # ---- ①～④：按原因分档决定拒不拒（判定本体在 `_closing_machine_verdict`）------
    return _closing_machine_verdict(out, detail=detail)


def _closing_machine_verdict(out: dict[str, Any], *, detail: str) -> dict[str, Any]:
    """`machine_pass=false` 之后按「被谁拖假」分档：fail / blocker 拒，unknown / na 只点名。

    从 :func:`closing_machine_gate` 整段抽出（只为把那个函数压回 200 行以内）：
    四档的判定顺序、逐格点名的文案与 `out` 的赋值与抽出前逐条相同；`checked` / `refuse`
    在每一档里都显式写。
    """
    # ---- ① 确定的坏：fail 格 / blocker / 门自己的结论就是 fail ⇒ 拒 --------------
    #
    # `verdict == "fail"` 也算 fail 造成：它可能是 `m_says_done=false` / retire 不干净 /
    # 程序没停拖出来的（那几档不改变 `machine_pass` 的布尔值，但门自己的结论已经说
    # "这一趟不能交"）。`unknown` / `na` 两档不在这里 —— 它们只点名、不拦（见下）。
    if out["fail_cells"] or out["blockers"] or out["verdict"] == "fail":
        out.update(
            checked=True, state="fail", refuse=True,
            code=CLOSING_MACHINE_FAIL_CODE,
            why=("还没收工：收工门自己的机器口径是 **`machine_pass=false`** —— "
                 "门说这一趟**还不能交**，所以不许记 final（这一格此前只问"
                 "「有没有把门问过」，门说了什么被丢掉了；真机 `projects/ode-cdc` 的 4 次 final "
                 "被拒时，拒信一次都没提到门在说什么）。拖假 `machine_pass` 的是 fail 格 / "
                 f"blocker / 门自己的 `verdict=fail`（确定的坏）。逐格读数：{detail}。处置：按上面点名的每一条把格修绿、"
                 "或明确说清为什么不认那一格（`conductor.closing` 的读数会记下逐格理由），"
                 "再跑一次门拿到 `machine_pass=true` 的权威读数，然后才发 final"),
            how_to_fix=("逐条处置上面点名的格与 blocker（缺签就补签、缺引用就补引用、"
                        "有人工项就按那一格的要求做），改完之后重跑 `conductor.closing`"
                        "（带 `project_dir` / `report_path`），确认 `machine_pass=true` 再发 final"),
        )
        return out
    # ---- ② 只由 unknown 造成 ⇒ 不单独拦 final（读数点名，判断权归 M）------------
    if out["unknown_cells"]:
        out.update(
            checked=True, state="unknown", refuse=False,
            code="",
            why=("门那一格**没查成**（`machine_pass=false` 只由 unknown 造成、没有 fail / "
                 f"blocker）：没查成既不是「过」也不是「不过」。逐格读数：{detail}。"
                 "带不带这个未知收工由 M 判（读数不是门）；要消掉它：按上面点名的每一格"
                 "补读数（缺台账就补台账、缺签就补签），再跑一次 `conductor.closing` "
                 "拿到 `machine_pass=true` 的权威读数"),
            how_to_fix=("按上面点名的 unknown 逐格补读数；这一格不单独拒 final —— "
                        "M 判要不要带着它收工。补完之后重跑 `conductor.closing`"
                        "（带 `project_dir` / `report_path`）"),
        )
        return out
    # ---- ③ 只由 na 造成 ⇒ 不拦 final（没有可判对象，不是缺陷）------------------
    if out["na_cells"]:
        out.update(
            checked=True, state="na", refuse=False,
            code="",
            why=("门那一格**没有可判对象**（`machine_pass=false` 只由 na 造成、没有 fail / "
                 f"unknown / blocker）：`na` 不是 pass，也不是 fail。逐格读数：{detail}。"
                 "这不是「不许 final」：没有可判对象不等于判过且不合格，也不许把这一格"
                 "变成 fail（业主口径「不是闸去要求」）；带不带这一格收工由 M 判"),
            how_to_fix=("这一格不需要补：`na` = 没有可判对象。要让它有对象，按那一格的"
                        "`why` 补出可判的东西（例如声明一条承重断言），再跑一次 "
                        "`conductor.closing`；不补也不拦 final"),
        )
        return out
    # ---- ④ 只拿到 false、逐格读数读不到 ⇒ 判不了原因 ⇒ 拒（没查成）------------
    out.update(
        checked=True, state="unchecked", refuse=True,
        code=CLOSING_MACHINE_UNCHECKED_CODE,
        why=("还没收工：收工门的 `machine_pass=false` 拿不到逐格读数 ⇒ 判不了它是被 "
             "fail / unknown / na 哪一档拖假的（这一档按『没查成』拦，不按『门说 fail』）"
             " ⇒ 重跑一次 `conductor.closing`（带 `project_dir` / `report_path`），"
             "让回执带上 `readings.verdict.cells` 再发 final"),
        how_to_fix=("重跑 `conductor.closing`（带 `project_dir` / `report_path`），"
                    "看回执里的 `readings.verdict.cells`；拿不到逐格读数说明这一版门的"
                    "回执形状变了，先修门再收工"),
    )
    return out


def no_gate_declaration(project_root: Any) -> dict[str, Any]:
    """这一趟有没有显式声明"不设门"（`out/report/NO-GATE.json`）。

    三态：文件不在 ⇒ `declared=False`（不豁免）；读不懂 / 没写理由 / `no_gate` 不是
    `true` ⇒ 同样 `declared=False`，但理由写清"为什么不认这份声明"（静默豁免是本仓
    最忌的形态）。只有 `{"no_gate": true, "reason": "…非空…"}` 才算数。
    """
    path = Path(str(project_root)) / NO_GATE_DECLARATION_NAME
    out: dict[str, Any] = {"declared": False, "path": str(path), "reason": ""}
    if not path.is_file():
        return out
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 —— 读不懂 = 不豁免
        out["reason"] = f"读了 {path} 但读不懂（{type(exc).__name__}: {exc}）⇒ 不豁免"
        return out
    if not isinstance(raw, Mapping) or raw.get("no_gate") is not True:
        out["reason"] = ("写了 NO-GATE 声明，但 `no_gate` 不是 `true` ⇒ 不豁免"
                         "（要显式写 `{\"no_gate\": true, \"reason\": \"…\"}`）")
        return out
    why = str(raw.get("reason") or "").strip()
    if not why:
        out["reason"] = "写了 `no_gate: true` 却没写理由 ⇒ 不豁免（豁免必须说得出来）"
        return out
    out.update(declared=True, reason=why)
    return out


def _retired_paper_package_files(project_root: str | Path) -> list[str]:
    """退役目录 `out/paper/` 里现存的论文包文件（只报，不读、不算有包）。

    论文包的新落点是 :func:`papercompile.package_dir`（`<项目根>/out/package`）；
    旧目录 `out/paper` 不再被任何读路径认成"有论文包"。但"写在退役目录里"这件事不许
    静默消失 —— 返回的相对路径同时供 `retired_paper_package` / `_files` / `_count`
    与 `retired_note` 使用（唯一探针：删掉它，那几条读数一起消失）。
    """
    from . import papercompile as _PC

    old = Path(str(project_root)) / "out" / "paper"
    return [f"out/paper/{name}" for name in (_PC.TEX_NAME, _PC.PDF_NAME)
            if (old / name).is_file()]


def closing_gate_requirement(loop: "AgentLoop") -> dict[str, Any]:
    """这一趟的项目要不要过收工门（研究型 / 有门的项目才要）。

    判据（三态）：

    - 有 `research_questions` 行 ⇒ 研究型；
    - 盘上有 `out/package/ACCEPTANCE-TARGETS.json`（验收表）或 `out/package/main.tex` /
      `main.pdf`（论文包）⇒ 有门的项目；
    - 只有退役目录 `out/paper/ACCEPTANCE-TARGETS.json` ⇒ 不算有门（旧布局不再支持，
      2026-11-22 `draft/197` §十四 ②），但读数里留 `retired_acceptance_checks` 与一句
      "按未写读"：不许把旧目录的残留静默读成"从来没有表"；
    - 只有退役目录 `out/paper/main.tex` / `main.pdf` ⇒ 同样不算有论文包（旧布局不再支持），
      但读数里留 `retired_paper_package`（含命中的文件名与个数）与一句"按未写读"：
      "没写论文"与"论文写在退役目录里"必须分得开；
    - 两者都不是 ⇒ `required=False`（非研究型；这一道闸对它没有对象）；
    - 读不出来 / 没有工作区根 ⇒ `checked=False`：这一格没查成。它是软闸，
      不据此拦收工（硬的那一道是销号完整性；"判不了"不许折成"干净"这件事在这里
      表现为 `why` 与 `checked` 都留在读数上，而不是再叠一条 fail-closed 的拒）。
    """
    root = str(getattr(getattr(loop, "store", None), "root", "")
               or getattr(loop, "workspace_root", "") or "")
    out: dict[str, Any] = {"checked": True, "required": False, "root": root,
                           "researched": False, "acceptance_checks": False,
                           "paper_package": False, "why": ""}
    if not root:
        out.update(checked=False, required=False,
                   why="没有工作区根 ⇒ 判不了这一趟的项目有没有门（不据此拦）")
        return out
    base = Path(root)
    # 2026-11-22（`draft/197` §十四 ②）：验收表的新落点就是
    # `out/package/ACCEPTANCE-TARGETS.json`（本函数判据注释写的一直是它）；这一行此前读
    # 退役目录 `out/paper` ⇒ 新布局下 `acceptance_checks` 永远为假，"要不要跑收工门"的
    # required 判定被静默放松（业主最恨的"判据/门静默失真"）。
    # 落点常量只认一处（`closing.ACCEPTANCE_TARGETS_NAME`）：两处各写一份就是下一次分叉。
    from . import closing as _CL  # 局部导入：closing 的依赖面大，模块级导入容易绕出环

    checks_rel = str(_CL.ACCEPTANCE_TARGETS_NAME)
    out["acceptance_checks"] = (base / checks_rel).is_file()
    out["acceptance_checks_path"] = str(base / checks_rel)
    # 旧目录有表、新落点没有 ⇒ 按"未写"读（旧布局不再支持），但必须记下来：
    # 不许让"旧目录里那张表"在读数里消失 —— 那等于把旧布局的残留读成"从来没有表"。
    out["retired_acceptance_checks"] = (
        base / "out" / "paper" / Path(checks_rel).name).is_file()
    # 2026-11-22（`draft/197` §十四 ② 的同族）：论文包的新落点是
    # `papercompile.package_dir()`（`<项目根>/out/package`）。这一行此前读退役目录
    # `out/paper` ⇒ 新布局里只有 `out/package/main.tex` 时 `paper_package` 恒为假，
    # "要不要跑收工门"的第三个信号被静默放松。落点只认一处：`papercompile` 的常量。
    from . import papercompile as _PC  # 局部导入：与上面 `_CL` 同一条理由（防环）

    _pkg = _PC.package_dir(base)
    out["paper_package"] = any((_pkg / name).is_file()
                               for name in (_PC.TEX_NAME, _PC.PDF_NAME))
    # 旧目录 `out/paper` 里的论文包同样只作"退役证据"读数（不回退、不算有包）：
    # "没写论文"与"写在退役目录里"必须分得开 —— 后者不许静默读成前者。
    _retired_pkg = _retired_paper_package_files(base)
    out["retired_paper_package"] = bool(_retired_pkg)
    out["retired_paper_package_files"] = _retired_pkg
    out["retired_paper_package_count"] = len(_retired_pkg)
    store = getattr(loop, "store", None)
    if store is None:
        out.update(checked=False,
                   why="没有台账 ⇒ 判不了它是不是研究型项目（不据此拦）")
        return out
    try:
        out["researched"] = len(list(store.rows("research_questions"))) > 0
    except Exception as exc:  # noqa: BLE001 —— 读不到 ⇒ 这一格没查成（不据此拦）
        out.update(checked=False,
                   why=(f"`research_questions` 读不出来（{type(exc).__name__}: {exc}）"
                        "⇒ 判不了这一趟是不是研究型项目（不据此拦）"))
        return out
    out["required"] = bool(out["researched"] or out["acceptance_checks"]
                           or out["paper_package"])
    # 旧目录有验收表/论文包而新落点没有：required 不因它变真（旧布局不再支持），但这句话
    # 必须出现在读数里 —— "没写"与"写在退役目录、门看不见"是两件事，后者不许静默。
    retired_notes: list[str] = []
    if out["retired_acceptance_checks"] and not out["acceptance_checks"]:
        retired_notes.append(
            f"；旧目录有验收表（`out/paper/{Path(checks_rel).name}`）而新落点"
            f" `{checks_rel}` 没有 ⇒ 按「验收表没写」读（旧布局不再支持："
            f"验收表要写到 {checks_rel}）")
    if out["retired_paper_package"] and not out["paper_package"]:
        pkg_rel = "/".join(_PC.PACKAGE_REL)
        named = "、".join(f"`{name}`" for name in _retired_pkg)
        retired_notes.append(
            f"；旧目录有论文包（{named}，共 {len(_retired_pkg)} 个文件）而新落点"
            f" `{pkg_rel}/{_PC.TEX_NAME}` / `{_PC.PDF_NAME}` 没有 ⇒ 按「论文包没写」读"
            f"（旧布局不再支持：论文包要写到 {pkg_rel}/）")
    retired_note = "".join(retired_notes)
    out["retired_note"] = retired_note
    if out["required"]:
        out["why"] = ("研究型 / 有门的项目（"
                      + "、".join(name for name, on in (
                          ("有研究问题", out["researched"]),
                          ("有验收表", out["acceptance_checks"]),
                          ("有论文包", out["paper_package"])) if on)
                      + "）⇒ final 前要先跑 `conductor.closing`")
    else:
        out["why"] = "非研究型、也没有门（没有研究问题 / 验收表 / 论文包）⇒ 不要求跑收工门"
    out["why"] += retired_note
    return out


def loop_instance(loop: Any) -> dict[str, Any]:
    """这一趟的实例标签（K8/K9 共用；不是角色、也不是台账号）。

    唯一来源是 `identity.resolve_identity`（名册名 > 召唤标签 > `tasks.instance`），
    但有一条刻意的收窄：台账号不算实例标签。`resolve_identity` 在四路都空时
    退到 `task_id`（那是"至少还有个稳定键"的兜底），而这里问的是「同族的哪一趟
    是我」—— 拿台账号当标签会让"我名下"随台账号漂移（同一实例换个号就认不出
    自己上一趟的稿，正是 K9 记的病）。所以退到台账号那一档按「没有实例标记」读。

    模块级函数（不是方法）：`_final_gate_reading` 那一路有只带四格属性的壳
    （`tests/test_yi_unsigned_plan_blocks_closing.py` 的 `_Shell`），它也要问这一格。

    返回 `{checked, instance, instance_code, source, why, actor}`（`checked=False` =
    身份读不成，调用方按三态处置，不折成「没有实例」）。`instance_code` 是实例级
    绝对编码（`identity.absolute_identity` 的 `code`）：D6 / R2 之后
    `statements.created_by` 写的就是它，归属判据比这一格、不比名册名。
    """
    try:
        from . import identity as _ID

        got = dict(_ID.resolve_identity(
            getattr(loop, "store", None), str(getattr(loop, "role", "")),
            task_id=getattr(loop, "my_task_id", ""),
            instance=str(getattr(loop, "instance", "") or "")))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        return {"checked": False, "instance": "", "instance_code": "",
                "source": "", "actor": "",
                "why": f"实例身份读不出来（{type(exc).__name__}: {exc}）"}
    if str(got.get("source") or "") == "task_id":
        return {"checked": bool(got.get("checked")), "instance": "",
                "instance_code": str(got.get("instance_code") or ""),
                "source": "", "actor": "",
                "why": ("实例身份只读得到台账号 ⇒ 不拿台账号当实例标签"
                        "（这一趟按角色级读）")}
    return {"checked": bool(got.get("checked")),
            "instance": str(got.get("instance") or ""),
            "instance_code": str(got.get("instance_code") or ""),
            "source": str(got.get("source") or ""),
            "actor": str(got.get("actor") or ""),
            "why": str(got.get("conflict") or "")}


#: 手册里的短名（动作名）⇒ 该角色工具面上「同一动作」的真工具名。
#:
#: 2026-11-28（审计 `temp/audit-ghv/REPORT.md` §4.1 冲突 ② 与 §6 第 7 条）：
#: H 的动作 `review` / `review_report` 的真实现分别是 `review.review_document` /
#: `review.report`，而这两个动作声明成 `write_local` ⇒ 只读角色 H 的 `own.<动作>`
#: 被 `for_role` 结构性剥掉（真机 `own.*` 调用 0 次 / 68 趟），别名那一格只映
#: `own.<短名>` ⇒ 模型照手册喊 `review` 时得到「没有这件工具」，真机 30 次失败里
#: 13 次是这两个短名。
#:
#: 只登记「短名与本名不同形」的那些：同形的那一族（`verify_proof` / `verify_fixes`
#: / `list_findings` …）由 :func:`short_name_tool_target` 的后缀唯一匹配兜住，不在这里
#: 手抄第二份名单。
_SHORT_NAME_TOOL_ALIASES: dict[str, str] = {
    "review": "review.review_document",
    "review_report": "review.report",
}


def short_name_tool_target(raw: str, known: Iterable[str]) -> str:
    """短名 ⇒ 这一趟工具面上一件真工具的名字（认不出 / 不唯一 ⇒ 空串）。

    两档，都不打开任何权限（返回的名字必须已经在这一趟的注册表里）：

    1. 显式表 `_SHORT_NAME_TOOL_ALIASES`：短名与本名不同形的两条（`review` /
       `review_report`）—— 它们没有「同后缀」可匹配；
    2. 后缀唯一匹配：`<组>.<短名>` 恰好一件（`verify_proof` ⇒
       `verify.verify_proof`、`verify_fixes` ⇒ `review.verify_fixes`）。多于一件
       （`read` / `list` 这种）就**不猜**：猜错等于把一次调用派到另一件工具上。

    三态：空串 = 这一趟没有对应的真工具（调用方照旧按 `unknown_tool` 拒），
    不许把「认不出」折成「随便挑一件」。
    """
    name = str(raw or "").strip()
    if not name:
        return ""
    have = {str(item) for item in (known or ())}
    alias = str(_SHORT_NAME_TOOL_ALIASES.get(name) or "")
    if alias and alias in have:
        return alias
    suffix = "." + name
    hits = sorted(item for item in have if item.endswith(suffix))
    if len(hits) == 1:
        return hits[0]
    return ""


def role_action_name_of(raw: str, role: str) -> str:
    """模型写下的名字 ⇒ 本角色的动作名（认不出 ⇒ 空串）。

    只认三种写法：`<角色>.<动作>` / `own.<动作>` / 裸 `<动作>`。
    带别的组名（`doc.revise`）不猜：那可能是另一件工具、或别的角色的事；
    猜错等于把一个"名字不存在"的调用改判成"你该走 M 派活"，比不判更坏。

    这一格只用于顶层 own 动作的受控拒（见
    `AgentLoop._top_level_own_action_refusal`），不参与别名解析、不打开权限。
    """
    text = str(raw or "").strip()
    who = str(role or "").strip()
    if not text or not who:
        return ""
    if text.startswith(f"{who}."):
        return text[len(who) + 1:]
    if text.startswith("own."):
        return text[len("own."):]
    if "." not in text:
        return text
    return ""


#: `ToolRegistry.call` 自己的形参里，模型把它当工具参数写进 `args` 就会在分发点
#: `call(name, role=..., **args)` 撞成裸 `TypeError` 的那两个名字。
#:
#: 为什么只这两格：`args` 会被 `call` 当成参数映射就地合并、`budget` 是
#: `attack.check_budget` / `attack.create_plan` 真正声明过的工具参数、`spill_root`
#: 今天没有任何工具声明 —— 它们不崩，就不在"受控拒"的射程里（射程只认会崩的键）。
_RESERVED_DISPATCH_KEYS: tuple[str, ...] = ("name", "role")


def _role_param_name(params: Mapping[str, Any] | None) -> str:
    """这一件工具把"角色"写在哪个参数名下（空串 = 这件工具没有角色参数）。

    只认两个约定名（`target_role` / `role_name`）与 `<x>_role` / `role_<x>` 这一族：
    不猜别的键 —— 猜错等于把模型引到另一个错参数上，比不指路更糟。
    """
    props = params if isinstance(params, Mapping) else {}
    for name in ("target_role", "role_name"):
        if name in props:
            return name
    for name in props:
        text = str(name)
        if text.endswith("_role") or text.startswith("role_"):
            return text
    return ""


def unwrap_call_envelope(name: str, raw: str, args: Any) -> tuple[Any, dict[str, Any]]:
    """把「整个调用信封被多包一层」的那一层拆掉，返回 `(实参, 读数)`。

    ## 为什么是拆封而不是加一句更好的拒信

    `dispatch_arg_refusal` 的「现场一」（真机 lp-ball-10，2026-11-19）当时的修法是
    **加拒信**：把解释器那句裸 `TypeError` 换成一句带 `how_to_fix` 的受控拒。
    五天后同一个形态在真机 `projects/paper-rewrite-3`（2026-12-02 10:10:34）又出现一次，
    而且这一次它不是一个孤立的笔误 —— 是模型把**自己在同一个回合里刚发过的 13 条调用**
    整批重发了一遍（`{"name": …, "args": {"name": …, "args": {…}}}`）。
    拒信一条不落地被同一条判据拒掉，5 条之后 `refusal_stopped` 判停，整趟 88 分钟
    死在一个纯格式错误上。**加拒信不是修法。**

    ## 判据（三档，缺一条就会把「包错」一律放行）

    1. `args` 必须是 mapping，且同时有 `name` 与 `args` 两格；
    2. `args["name"]` 必须**等于正在调的这件工具的名字**（`name` 是别名解析之后的名字，
       `raw` 是模型写下的原名 —— 两个都算，因为模型抄的是自己写过的那个字符串；
       但**内层写成另一件工具名就不拆**：那是"包错"，不是"多包一层"）；
    3. `args["args"]` 必须是 mapping。

    拆封之后外层多出来的键（真机那一份只有 `name` / `args` 两格，但协议里 `why` 这类
    自述字段可能跟着进来）按「内层优先」合并：内层已有的键不改写，冲突的键名进读数
    `conflicts`（**不静默丢**）。认账不静默：`unwrapped` 读数随结果回去。

    返回 `(args, {})` = 不是那种形状（照原样往下走）；返回 `(inner, {"unwrapped": True, …})`
    = 拆了，读数要落进结果里（`_do_tool` 那一侧挂）。
    """
    if not isinstance(args, Mapping):
        return args, {}
    inner = args.get("args")
    inner_name = args.get("name")
    if not isinstance(inner, Mapping) or not isinstance(inner_name, str):
        return args, {}
    got = inner_name.strip()
    if not got or (got != str(name) and got != str(raw)):
        return args, {}
    kept: dict[str, Any] = dict(inner)
    extra = [str(k) for k in args if k not in ("name", "args")]
    conflicts = [k for k in extra if k in kept]
    for key in extra:
        if key not in kept:
            kept[key] = args[key]
    reading: dict[str, Any] = {"unwrapped": True, "unwrapped_name": got,
                               "unwrapped_extra": extra}
    if conflicts:
        # 外层与内层同名但不同值：内层是模型"真正想交给工具"的那一份，外层那份不覆盖它，
        # 但这件事必须在读数里说出来 —— 静默丢掉一个值等于让调用少一格参数。
        reading["unwrapped_conflicts"] = conflicts
    return kept, reading


def dispatch_arg_refusal(name: str, args: Mapping[str, Any],
                         params: Mapping[str, Any] | None = None) -> dict[str, str]:
    """模型把调用信封多包一层 / 用了分发器自己的形参名时，给一句受控拒信（空 dict = 形状没问题）。

    ## 现场一（R10FIX-D3，真机 lp-ball-10 会话行 3419，2026-11-19 14:18:09）

    M 那一拍给 `conductor.closing` 的 `args` 是 `{"name": "conductor.closing",
    "args": {…全量实参…}}` —— 整个调用信封被多包了一层。分发点是
    `self.registry.call(name, role=..., **args)`，于是 `name` 与位置参数重名 ⇒
    `TypeError: ToolRegistry.call() got multiple values for argument 'name'` 冒到
    结果里（没有 `data` / `meta` / `kind`，也没有"怎么改"）。11 秒后 M 按正确形状
    重发才成功 —— 一次真调用白花，而读数里只有一行 Python 异常。

    ## 现场二（FIXSUMMON，2026-12-01：审计 S2 的 `role="C"`）

    M 的成文政策教它 `conductor.summon(role="C")`，而 `conductor.summon` 的收件人
    参数叫 `target_role`；`role` 是分发器自己的形参（"调用方是谁"）。同一句
    `call(name, role=..., **args)` 于是又撞一次：
    `TypeError: ... got multiple values for keyword argument 'role'`。与现场一同一类
    "信封撞名"，只是撞的是另一格 —— 所以判据从"只认 `name`"扩到会崩的那两个名字
    （`_RESERVED_DISPATCH_KEYS`）。

    形状判据（只认会崩的那两个键，不顺带改别的）：

    - `args` 里出现 `name`：它不是任何工具的声明参数，一定是被多包的那一层；
    - `args` 里出现 `role` 且这件工具没有声明 `role`：`role` 是分发器的保留形参，
      工具自己的角色参数另有名字（`conductor.summon` 是 `target_role`）。

    返回 `{"kind", "how_to_fix", "reason"}`：

    - `kind="param_error"`（与参数门那一档同一个词，下游按它分类处置）；
    - `how_to_fix` 是逐字的改法（把内层实参直接当这件工具的实参 / 把 `role` 换成
      这件工具真正的角色参数名）；
    - `reason` 是给模型看的整句。
    """
    if not isinstance(args, Mapping):
        return {}
    hits = [k for k in _RESERVED_DISPATCH_KEYS if k in args]
    if not hits:
        return {}
    if "name" in hits:
        inner = args.get("args")
        detail = ""
        if isinstance(inner, Mapping):
            keys = "、".join(str(k) for k in list(inner)[:8])
            detail = f"（内层 `args` 里是这 {len(inner)} 个键：{keys}）"
        return {
            "kind": "param_error",
            "how_to_fix": ("把内层 `args` 里的那几个键**直接**作为这件工具的实参传"
                           "（`{\"name\": \"<工具名>\", \"args\": {…}}` 那一层只属于"
                           "「记一次调用」的写法，不属于工具实参）；工具名只写在调用的 "
                           "`name` 字段，别再放进 `args`"),
            # 拒信里只写模型能做的与它看得见的事：`name` 为什么不能进 `args` 是
            # "这一格属于哪一层"，不是"分发器的实现长什么样"（R6：不写实现符号名）。
            "reason": (f"参数形状不对：`args` 里带了 `name`（={args.get('name')!r}）{detail} "
                       f"—— `name` 说的是「调哪一件工具」，不属于工具自己的参数，"
                       f"所以这一笔没有执行 {name}。"),
        }
    # 工具自己声明了 `role` ⇒ 那一格属于工具（`tools/base.py::call` 的同一条规则），
    # 不拒；没声明而模型写了 `role` ⇒ 它写的是分发器的保留形参，这一笔必崩。
    if "role" not in hits or "role" in (params or {}):
        return {}
    hint = _role_param_name(params)
    if hint == "target_role":
        fix = ("把 `role` 删掉、改成 `target_role`：`conductor.summon(target_role=\"C\", "
               "task=\"…\")`。`role` 说的是「谁在调这件工具」，不是这件工具的收件人。")
    elif hint:
        fix = (f"把 `role` 删掉、改成 `{hint}`：`{name}({hint}=\"C\")`。"
               "`role` 说的是「谁在调这件工具」，不是这件工具的参数。")
    else:
        fix = ("把 `role` 删掉：`role` 说的是「谁在调这件工具」，不是这件工具的参数。"
               "派活的收件人写 `conductor.summon(target_role=\"C\", task=\"…\")`；"
               "查角色描述写 `conductor.role_spec(role_name=\"C\")`。")
    return {
        "kind": "param_error",
        "how_to_fix": fix,
        "reason": (f"参数形状不对：`args` 里带了 `role`（={args.get('role')!r}）"
                   f"—— 这一格说的是「谁在调这件工具」，而 {name} 真正的收件人参数"
                   f"另有名字 ⇒ 这一笔没有执行 {name}。"),
    }


def _reviewer_codes(loop: Any) -> tuple[str, str]:
    """这一趟审校者的 `(instance_code, task_code)`（审核轴两格的唯一来源）。

    2026-12-10 业主口径「口径中所有说绝对编码的地方都不是任务号，而应该是实例级
    绝对编码」：`reviewer_instance_code` 是身份（名册项出生号，同一实例跨 summon
    不变）；`reviewer_task_id` 只作"哪一趟审的"记录格。`reviewed_by` 仍是展示名。

    读不到实例码（没有 store / 名册读不成）⇒ 空串：写侧不落身份格，读侧按 unknown
    处置，不拿 `reviewed_by` / 动作号兜底。

    FC-27：业主已批准（"实例级绝对编码，不要用任务号"）；noai_gate 仍报
    required_approvals=2，本次只满足 1/2（业主 1 名）。
    """
    task_code = str(getattr(loop, "my_task_id", "") or "").strip()
    code = ""
    try:
        from . import identity as _ID

        got = _ID.absolute_identity(
            getattr(loop, "store", None), str(getattr(loop, "role", "") or ""),
            task_id=task_code or None,
            instance=str(getattr(loop, "instance", "") or "") or None)
        code = str(got.get("code") or "").strip()
    except Exception:  # noqa: BLE001 —— 身份入口坏了只少一格读数
        code = ""
    return code, task_code


def _write_report_axis(loop, data: Mapping[str, Any], *, run_started: str = "") -> str:
    """`review.report` 那一支的写回（返回空串 = 没写；理由见调用方 docstring）。

    2026-12-09：审核轴除 `reviewed_by`（展示名）外落 `reviewer_task_id`（这一趟的记录格，
    见 :func:`_reviewer_codes`）。老行没有这一格 ⇒ 读侧 unknown，不拿名字判归属。
    """
    verdict = str(data.get("verdict") or "")
    if verdict not in ("accepted", "rejected"):
        return ""
    axis = "成立" if verdict == "accepted" else "有毛病"
    doc_id = str(data.get("doc_id") or "")
    expected_hash = str(data.get("revision_hash") or "")
    from . import claimanatomy as CA
    from . import hreviews as _HR

    _paper_now = _HR.current_paper(getattr(loop.store, "root", "") or "")
    try:
        with loop.store.tx("documents", actor=f"agent-{loop.role}",
                           note=f"H review.report verdict doc:{doc_id}") as tx:
            row = tx.find("documents", doc_id=doc_id)
            if row is None:
                return f"H 的审校裁决没回写：documents 里没有 {doc_id} 这一行"
            current_hash = CA.revision_hash(row)
            if expected_hash and current_hash != expected_hash:
                return ("H 的审校裁决没回写：报告钉的版本 "
                        f"{expected_hash[:12]}… 已不是现行版（{current_hash[:12]}…）"
                        " ⇒ 判词只挂读到的那一版")
            existing_at = str(row.get("reviewed_at") or "")
            run_started = str(run_started or "")
            # 这一行已经有判词：只有"这一趟自己刚写过"才不覆盖（`verify_fixes`
            # 在本次 H 运行里落的 `reviewed_at` 晚于 run.started_at）。上一轮留下的
            # 旧判词（或 G 走 `fs.edit` 没清掉的那一格）要按本报告更新 ——
            # 否则 `documents.reviewed_at` 会永远停在上一次。
            if (str(row.get("review_verdict") or "") and existing_at and run_started
                    and existing_at >= run_started):
                return ""
            row["review_verdict"] = axis
            row["reviewed_at"] = S.now_iso()
            row["reviewed_by"] = f"agent-{loop.role}"
            if _paper_now.get("checked"):
                row["reviewed_paper_sha256"] = str(_paper_now.get("sha256") or "")
                row["reviewed_paper_path"] = str(_paper_now.get("path") or "")
            _review_code, _review_task = _reviewer_codes(loop)
            if _review_code:
                row["reviewer_instance_code"] = _review_code
            else:
                row.pop("reviewer_instance_code", None)
            if _review_task:
                row["reviewer_task_id"] = _review_task
            else:
                row.pop("reviewer_task_id", None)
            tx.upsert("documents", row,
                      note=f"H review.report verdict doc:{doc_id}")
    except Exception as exc:  # noqa: BLE001 —— 回写失败只落读数，不许带走收工
        return (f"H 的审校裁决没回写成（{type(exc).__name__}: {exc}）"
                "⇒ 这一轮判词仍只在报告与 final 里")
    try:
        _HR.record_round(
            getattr(loop.store, "root", "") or "", doc_id=doc_id,
            round_no=int(data.get("round") or 1), verdict=axis,
            paper_sha256=str(_paper_now.get("sha256") or ""),
            paper_path=str(_paper_now.get("path") or ""), source="review_report",
            actor=f"agent-{loop.role}")
        from . import obligations as _OBL

        _OBL.record_h_verdict(
            loop.store, doc_id=doc_id, verdict=axis,
            paper_sha256=str(_paper_now.get("sha256") or ""),
            round_no=int(data.get("round") or 1))
    except Exception:  # noqa: BLE001 —— 逐轮台账失败不带走判词回写
        pass
    return (f"H 的审校裁决已回写 documents doc:{doc_id}："
            f"review_verdict={axis}（报告 verdict={verdict}）")


def _stamp_open_finding_axis(loop) -> str:
    """按「最新一条 open finding」把文档级判词更新到不早于它（R10FIX-D6）。

    ## 现场（真机 lp-ball-10，2026-11-19）

    H 最后一趟 `t-000189`（13:54:12→14:04:06）没有再跑 `review.report` —— 它只补了
    一条手工 finding `000010`（14:03:36，`inconsistent_number` @claim-12）。而
    改前这一格只在"这一趟真有 review.report"时写 ⇒ `documents.reviewed_at` 停在
    13:54:11（round-5 的 `verify_fixes`），比那条 open finding 早 9 分 25 秒。
    收工门读的正是这个差（「有 open findings 而这一版没有复审记录」）。

    ## 口径（只写「有毛病」，不写「成立」）

    - 阳性判词（成立）必须钉在"读到的那一版"上，由签名链负责；这一格一个字不碰；
    - 阴性判词的对象是当前这一版还有未处置的缺陷 —— 只要盘上还有
      `status=open` 的 finding，这句话在收尾这一刻为真，与它早于/晚于哪一版无关
      （finding 说的是"这一版仍有缺陷"，不是"这一版被驳回"）；
    - 只在「最新 open finding 的时刻晚于 `documents.reviewed_at`」时写：幂等，
      也不会把 `review.report` / `verify_fixes` 刚写的那一条覆盖回去；
    - 写入的时刻取 finding 自己的 `created_at`（判词挂的就是它读到的那一刻），
      不取收尾的 now（那会让判词看起来比缺陷更晚，掩盖"中间没人复看过"这段事实）。
    """
    try:
        findings = [dict(r) for r in loop.store.rows("review_findings")
                    if str(r.get("status") or "") == "open"]
    except Exception as exc:  # noqa: BLE001 —— 读不成只落读数，不许带走收工
        return f"H 的 finding 判词没回写：review_findings 读不出来（{type(exc).__name__}: {exc}）"
    latest: dict[str, str] = {}
    counts: dict[str, int] = {}
    for f in findings:
        did = str(f.get("doc_id") or "")
        if not did:
            continue
        at = str(f.get("created_at") or "")
        counts[did] = int(counts.get(did) or 0) + 1
        if at > str(latest.get(did) or ""):
            latest[did] = at
    if not latest:
        return ""
    notes: list[str] = []
    try:
        from . import hreviews as _HR

        _paper_now = _HR.current_paper(getattr(loop.store, "root", "") or "")
        with loop.store.tx("documents", actor=f"agent-{loop.role}",
                           note="H open findings verdict") as tx:
            for did in sorted(latest):
                row = tx.find("documents", doc_id=did)
                if row is None:
                    continue
                if str(latest[did] or "") <= str(row.get("reviewed_at") or ""):
                    continue
                row["review_verdict"] = "有毛病"
                row["reviewed_at"] = str(latest[did])
                row["reviewed_by"] = f"agent-{loop.role}"
                if _paper_now.get("checked"):
                    row["reviewed_paper_sha256"] = str(_paper_now.get("sha256") or "")
                    row["reviewed_paper_path"] = str(_paper_now.get("path") or "")
                _review_code, _review_task = _reviewer_codes(loop)
                if _review_code:
                    row["reviewer_instance_code"] = _review_code
                else:
                    row.pop("reviewer_instance_code", None)
                if _review_task:
                    row["reviewer_task_id"] = _review_task
                else:
                    row.pop("reviewer_task_id", None)
                tx.upsert("documents", row,
                          note=f"H open findings verdict doc:{did}")
                try:
                    _HR.record_round(
                        getattr(loop.store, "root", "") or "", doc_id=did,
                        round_no=int(row.get("review_rounds") or 0),
                        verdict="有毛病",
                        paper_sha256=str(_paper_now.get("sha256") or ""),
                        paper_path=str(_paper_now.get("path") or ""),
                        source="open_findings", actor=f"agent-{loop.role}")
                    from . import obligations as _OBL

                    _OBL.record_h_verdict(
                        loop.store, doc_id=did, verdict="有毛病",
                        paper_sha256=str(_paper_now.get("sha256") or ""),
                        round_no=int(row.get("review_rounds") or 0),
                        open_findings=int(counts[did]))
                except Exception:  # noqa: BLE001 —— 台账失败不带走回写
                    pass
                notes.append(f"{did}（{counts[did]} 条 open finding，"
                             f"最新 {latest[did]}）")
    except Exception as exc:  # noqa: BLE001 —— 同上
        return (f"H 的 finding 判词没回写成（{type(exc).__name__}: {exc}）"
                "⇒ 文档判词仍早于最后一条 open finding")
    if not notes:
        return ""
    return ("H 的 finding 判词已回写 documents：" + "；".join(notes)
            + "（这一趟没有可回写的 review.report 判词 ⇒ 按最新一条 open finding "
            "更新；阳性判词只走报告与签名链）")

def _void_ack_items(cond: Any, *, root: str, task_id: str,
                    item_ids: "list[str]") -> dict[str, Any]:
    """把某节点名下那几条"已被停止翻成 block 的 ack 通知"作废（唯一落点）。

    为什么只走 `conductor.void_items(revoke=False)`：那条口的 deaf 判据本来就要求
    "收件人已销号 / 兜底表被永久抑制" —— 本函数只在 `Secretary.retire` 返回
    `retired` 之后（或 `retire_integrity.dirty` 那一档，已销号）才被调用，正当性
    由它自己核。

    返回 `{"checked","voided","problems"}`：`checked=False` 只在"作废口抛了 / 没接"
    那一档；逐条拒绝落进 `problems`（作废不可逆，拒了必须点名，不许折成"作废了"）。

    为什么是模块级而不是方法：`tests/test_r9fix_auto_retire_ready.py` 用假 self 调
    `AgentLoop._auto_retire_ready`（未绑定）—— 组装在方法里的辅助函数会让那条既有
    判据在假 self 上 AttributeError，而那条判据守的是"只销静默节点"的口径。
    """
    port = getattr(cond, "void_items", None)
    out: dict[str, Any] = {"checked": False, "voided": [], "problems": []}
    if not callable(port):
        out["problems"].append("这一版 conductor 没有 void_items 作废口")
        return out
    try:
        got = dict(port(item_ids, by_task_id=root,
                        why=(f"收工前自动收尾：{task_id} 已销号，名下这几条 ack 通知"
                             "已被停止翻成 block（再没有人会处理；收件人已销号 ⇒ "
                             "叫不醒）")) or {})
    except Exception as exc:  # noqa: BLE001 —— 销了但作废失败要大声说
        out["problems"].append(f"作废抛了（{type(exc).__name__}: {exc}）")
        return out
    out["checked"] = True
    done = {str(x) for x in (got.get("voided") or [])}
    refused = {str(x.get("id") or ""): str(x.get("why") or "")
               for x in (got.get("refused") or [])}
    out["voided"] = sorted(done)
    for iid in item_ids:
        if iid in done or "已经是终态" in refused.get(iid, ""):
            continue
        out["problems"].append(f"{iid} 没作废（{refused.get(iid) or '没给理由'}）")
    return out


def _void_dirty_ack_items(cond: Any, root: str, out: dict[str, Any]) -> None:
    """`retire_integrity.dirty` 那一档：已销号、名下还有 block 通知 ⇒ 只作废。

    什么时候会有这一档（RETIREFIX 复算，真机 lp-ball-15）：一个名册名可以绑多个
    台账号（`Secretary.retire` 的 `_bound_agent_ids`），按其中一个号销号会顺带
    销掉全部绑过的号 —— 其余号的 ack 通知没经过"逐节点"那一轮。不清它们，
    `retire_integrity` 永远算 `dirty`（结构矛盾那一档）。
    """
    look = getattr(cond, "retire_integrity", None)
    if not callable(look) or not callable(getattr(cond, "void_items", None)):
        return
    try:
        got = dict(look(root) or {})
    except Exception as exc:  # noqa: BLE001 —— 读不成要如实说（这一档不是"没有"）
        out["problems"].append(
            f"已销号但名下还有未消项的那一档没读成（{type(exc).__name__}: {exc}）")
        return
    for cell in (got.get("dirty") or []):
        ids = _AR.dirty_voidables(cell)
        if not ids:
            continue
        tid = str(cell.get("task_id") or "")
        void = _void_ack_items(cond, root=root, task_id=tid, item_ids=ids)
        out["voided"].extend(x for x in void["voided"] if x not in out["voided"])
        out["problems"].extend(
            f"{tid} 已销号，但 {p} ⇒ retire_integrity 会一直把它读成 dirty"
            for p in void["problems"])


#: 收工拒信里逐号点名的上限（再多就只说总数，免得一段话把上下文吃光）。
_REFUSAL_NAMED_NODES = 6


def _retire_refusal_advice(reading: Mapping[str, Any]) -> str:
    """收不了工时，按「每一类挡路的东西」给一条真的走得通的动作。

    ## 为什么要这一格（2026-12-04 真机 `projects/task-hw-loc-1`）

    那一趟 final 被拒三次 ⇒ `stop_reason=final_refused` ⇒ `outcome=no_result`
    （台账 `t-000073` 的 detail 写着「收工没做成：final_refused；闭环提醒：在跑的子代理
    2 个（t-000034、t-000040）」）。而这句拒信当时的"下一步"只有两条：
    `conductor.ack` 与 `conductor.retire_child` —— 对当时真正挡路的**两类**节点都不成立：

    - **在飞**的子代理：`Secretary.retire` 受控拒绝「它还在干活（status=running）」；
    - **待机 + 挂着 timer** 的子代理：拒绝「它还会醒过来」（`retire_refusal` 原话就是
      「要么让那些计时器等的事先发生，要么显式让它停（停止≠销号）」）。

    于是在飞的越等越久、待机的永远销不掉，模型照着拒信做也解不开。
    操作者现场解开它的动作是 `clock.timer_cancel tm-000349`（停掉那条 standby 计时器）
    —— 那条口一直挂在工具面上（`clock.timer_cancel`），只是**拒信没提**。
    同一晚 EDA 那趟也是这一类：收工瞬间 `t-000174` 还在飞、`t-000170` 名下 1 条未消项。

    ## 口径

    只读现成的三格：`auto_retire.kept`（静默判据给的原话，含 timer 号）、
    `states.flying` / `stalled`、`programs.running`。没有任何一档 ⇒ 回落到"逐条点名"。
    这里**不新增判据、不放宽销号闸**：销号仍只发给静默节点，只是把"怎么让它静下来"
    说清楚。
    """
    parts: list[str] = []
    kept = [dict(x) for x in ((dict(reading.get("auto_retire") or {}).get("kept")) or ())]
    timer_ids: list[str] = []
    standby: list[str] = []
    for one in kept:
        tid = str(one.get("task_id") or "")
        why = str(one.get("why") or "")
        ids = re.findall(r"tm-\d{6,}", why)
        if ids:
            standby.append(tid)
            timer_ids.extend(x for x in ids if x not in timer_ids)
    flying = int(dict(reading.get("states") or {}).get("flying") or 0)
    stalled = [str(x) for x in (reading.get("stalled") or ())]
    running = [dict(r) for r in ((dict(reading.get("programs") or {})).get("running") or ())]
    if standby and timer_ids:
        parts.append(
            f"待机但挂着计时器的 {len(standby)} 个（{'、'.join(standby[:_REFUSAL_NAMED_NODES])}）"
            f" —— 先 `clock.timer_cancel` 停掉那几条（{'、'.join(timer_ids[:4])}），"
            "停止≠销号：停掉之后它才是静默节点，才轮得到销号")
    if flying:
        parts.append(
            f"还有 {flying} 个在飞的子代理" + (f"（其中 {len(stalled)} 个已停滞）" if stalled else "")
            + " —— 在飞的不能销：要么挂表等它回来（`clock.wait_any` / `clock.start_timer`），"
            "要么明确让它停（`program.stop` 停它手上的程序 / 让它自己收尾），别对它调 "
            "`conductor.retire_child`（写口会拒：还在干活）")
    if running:
        parts.append(f"这一支还有 {len(running)} 个程序在跑 —— 先 `program.stop` 停掉")
    if not parts:
        parts.append("先用 `conductor.ack` 把各节点名下的未消项确认掉，"
                     "再用 `conductor.retire_child` 逐个销号")
    return " ⇒ " + "；".join(parts) + "；整棵树都销号、程序都停下之前不记 final（结构完整性闸）"


def _tracks_live_loop(method: Any) -> Any:
    """`run()` 的"活着的循环"登记：起跑 `loop_started`、收工（含异常）`loop_ended`。

    为什么包一层而不是在方法体里成对写：`run()` 只有一个 `return`，但异常出口有好几个
    （模型缝、store、工具都会抛）。成对写在方法体里只能盖住正常出口，漏掉的那一半是
    "已登记、永远没人注销"——`loop_is_live` 从此恒真，那个号在这个进程里再也叫不醒
    （fail-closed 的方向错成了"永远沉默"）。所以注销放在 `finally`。

    这张登记是 `_renew_lifeline` 唯一的"另起同号循环"闸（2026-10-29 两次挂死的根因），
    也是 `wake_on_lifeline` 之外唯一不读台账 status 的活性读数。
    """
    @wraps(method)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        tid = str(kwargs.get("my_task_id") or "").strip()
        if tid:
            CLK.loop_started(tid)
        try:
            return method(self, *args, **kwargs)
        finally:
            if tid:
                CLK.loop_ended(tid)
    return wrapper


def _lifeline_wake_with(cond: Any, task_id: str) -> dict[str, Any]:
    """兜底表打掉之后"把那个台账号叫起来"的注入实现（`set_lifeline_wake_handler` 那一端）。

    ## 两道闸（顺序与 `Conductor.wake_on_lifeline` 一致）

    ① 已销号 / 销号名单读不全 ⇒ 不叫（业主 2026-10-31 的 fail-closed：读不出它销过没有，
       就不把"叫醒"当结论）；
    ② 它自己的循环**在这一进程里**还活着（`clock.loop_is_live`）⇒ 不叫：那条消息会进
       它自己的收件箱，再叫一次就是复制一个自己（2026-10-29 的挂死）。

    ## 为什么②读进程内登记、不读台账 status

    真机 lp-ball-21 的三支 B 都停在 `status="running"`（13:32 / 13:39 之后再无步、无 park、
    无 run_end），而 M 的两条 guide 在收件箱里躺到强停。台账的 running 只能证明"上一次
    跑没有收尾"，不能证明"此刻有循环在读它"；后者只有进程内的 `loop_started` /
    `loop_ended` 答得了（`draft/113` §二 的结论：权威读数是"这一趟是否正由一个活着的
    循环持有"，不是台账 status）。所以这里以 `loop_is_live` 当闸，台账 status 只在
    挑"该读哪一份销号名单"时用。

    销号闸直接调 `retired_verdict`（同一个读口，不另写一套判定），叫醒直接调
    `resume_runner`（生产里就是 `resume_dispatched`；没接就如实说没接）。
    """
    tid = str(task_id or "").strip()
    if not tid:
        return {"started": False, "task_id": "", "reason": "没有台账号 ⇒ 叫不起来"}
    if cond is None:
        return {"started": False, "task_id": tid, "reason": "这一趟没有主控 ⇒ 叫不起来"}
    if CLK.loop_is_live(tid):
        return {"started": False, "task_id": tid,
                "reason": (f"{tid} 它自己的循环在跑（进程内登记）⇒ 不另起一个同号循环；"
                           "那条消息会进它自己的收件箱")}
    try:
        row = cond._task(tid) or {}
    except Exception:  # noqa: BLE001 - 读不成不拦（宁可叫它；销号闸下面自己会再读）
        row = {}
    try:
        verdict = cond.retired_verdict(tid, parent=str(row.get("parent_task_id") or ""))
    except Exception as exc:  # noqa: BLE001 - 判定自己坏了也是"没叫成"
        return {"started": False, "task_id": tid,
                "reason": f"叫醒判定没跑成（{type(exc).__name__}: {exc}）"}
    if verdict == "retired":
        return {"started": False, "task_id": tid,
                "reason": f"{tid} 已销号 ⇒ 彻底没有了，叫不醒（要它干活就重新派一个）"}
    if verdict == "unknown":
        return {"started": False, "task_id": tid,
                "reason": (f"{tid} 的销号名单读不全 ⇒ 不叫（fail-closed）；"
                           "这一格既不是「已销号」也不是「没销号」")}
    runner = getattr(cond, "resume_runner", None)
    if not callable(runner):
        return {"started": False, "task_id": tid,
                "reason": "这一趟没有接执行侧（resume_runner 未接线）⇒ 只是续上，没人被叫起来"}
    try:
        got = runner(tid, kind="lifeline", previous_status=str(row.get("status") or ""))
    except Exception as exc:  # noqa: BLE001 - 叫不醒要如实回，不许炸掉投递
        return {"started": False, "task_id": tid,
                "reason": f"叫醒失败（{type(exc).__name__}: {exc}）"}
    out = dict(got) if isinstance(got, Mapping) else {}
    out.setdefault("started", False)
    out["task_id"] = tid
    return out


#: 收工 / 停机通报的抬头（`<收件人> 收：<发送者> 这一趟…`）。单独一个常量：
#: 判据要能从正文里把"抬头那一个角色名"读回来，而它不是自然语言的一部分。
NOTICE_ADDRESSEE_SUFFIX: str = " 收："


def settlement_body_for_recipient(final: Any, *, sender_role: str,
                                  to_role: str) -> str:
    """收工 / 停机通报的正文：先写收件人，再写"谁这一趟"。

    ## 现场（2026-11-28 ode-cdc，业主点名的第三个病）

    F 名下那条停机通报的正文写着「A 这一趟：主控 M 自己叫停…第 0 步之后收工」，
    D 名下的那条写着「F 这一趟…」—— 正文开头那个角色名是发送者，而这一行板项
    是收件人名下的通报。收件人读到的是"A 这一趟"，看不出这条通报是挂给自己的。

    根因不在 `_stop_note`：它写 `self.role` 是对的（那是发送者自己那一趟的 `final`，
    人要读的就是"A 这一趟停在这里"）。根因在 `_emit_settlement` 把这句 `final` 逐字
    搬进收件人的板项时没有换抬头。所以修在这一处：`<收件人> 收：<原正文>`，
    发送者仍在正文里（"A 这一趟"照旧可读），收件人的名字进第一个角色位。

    只对"框架停机那一句"（`<发送者> 这一趟：…` 开头）动手：普通收工结论是模型自己
    写的，逐字落板（`tests/test_report_is_mandatory.py` 钉着"body 就是模型那一句"），
    不给它加抬头 —— 那会把模型的内容淹在框架模板里。
    """
    text = str(final or "").strip()
    if not text:
        return ""
    sender = str(sender_role or "")
    to = str(to_role or "")
    if not to:
        return text
    if sender and text.startswith(f"{sender} 这一趟"):
        return f"{to}{NOTICE_ADDRESSEE_SUFFIX}{text}"
    return text


def notice_addressee_of(body: Any) -> str:
    """通报正文抬头上那个角色名（没有抬头 ⇒ 空串，不猜）。读侧与判据共用这一处。

    格式 `"<角色> 收：…"`：`收：` 之前那一段就是收件人。为什么读侧也要一条：
    "正文里的角色名 == 收件人角色"这条判据不许在判据里手写一遍切分 —— 两处各切一次，
    格式一改就只剩一处红（而另一处照样绿）。
    """
    text = str(body or "")
    head, sep, _rest = text.partition(NOTICE_ADDRESSEE_SUFFIX)
    if not sep:
        return ""
    head = head.strip()
    return head if head and " " not in head else ""


@dataclass
class AgentLoop:
    """一个角色的一次循环。跑完即弃（没有可复用的状态，避免两次运行互相污染）。"""

    role: str
    session_root: Path
    registry: Any
    seam: LlmSeam
    conductor: Any = None
    #: 这一趟的实例标签（`conductor.summon(instance=…)` 那一路传进来的名字；空串 =
    #: 没点名）。它只做一件事：挂进 `calling_as(instance=…)`，于是循环里的工具调用
    #: 与写盘面（`attack_tools._agent_for` → claims / ARTIFACTS / 事件）读得到
    #: 「这一趟是哪一个实例」。审计面（`agent_run_start` / `agent_run_end`）同源。
    instance: str = ""
    #: 最近一拍的「研究未尽」与「整棵树有没有人在干活」读数（`_park_gate` 写、提示词那段读）。
    #:
    #: 类级默认 `None`：`_park_gate` 之外的路径（直接拼提示词的夹具、或第一拍之前的读）拿到的
    #: 就是"这一拍还没读到"，不必再写 `getattr(self, ..., None)` —— 那会把名字写成字符串，
    #: 而 `test_r5_orchestration_cost` 的引用判据按真符号（`.py` 的 NAME 记号）计数：
    #: 只在赋值处出现一次的私有名会被读成悬空引用。默认值放在类体里，这两个名字各有两处
    #: 真记号（赋值 + 类级声明），读法也只有属性访问一种。
    _research_cache: dict[str, Any] | None = None
    _tree_cache: dict[str, Any] | None = None
    #: 单次循环最多几步。默认 30（`draft/37` §1.2 的第一条读数）：定 6 的时候，
    #: 一个被驱动的动作连"读完一段正文"都不够 —— 真机实测（2026-10-01）G 的 151 步里
    #: 89 次在读、53 次在写自己的笔记，最后还是没能落盘一处改动；而框架给它的默认是 6。
    #: 步数是"能做完一件事"的最低门槛，不是省钱的旋钮：省钱靠 `usd_budget` 与墙钟。
    max_steps: int = 30
    #: 坏 JSON 的「连击」上限（不是总数 —— 见 `LoopRun.bad_json_streak` 的说明）。
    #: 第十二趟真机（§68）：三次坏回复散布在 14 步里，中间四次都成功，
    #: 而按总数判的那一版把整趟判死了。
    max_bad_json: int = 2
    #: 参数坏多少次才停（`judge_bad_args`，独立的停止理由 `bad_args_limit`）。
    #:
    #: 为什么比 `max_bad_json` 宽：形状漂移是"它没按协议说"，参数写坏是"它说对了
    #: 要调谁、只是那个 JSON 没写对" —— 后者交回工具层就能改对（DSH 的口径），
    #: 所以给它多一次机会，同时仍然保留上限（不设上限等于允许无限重说同一句）。
    max_bad_args: int = 3
    #: D-68 收工门（整棵树销号）连着被拒几拍之后才收工（Q12，2026-10-26）。
    #:
    #: 为什么要有这一格：改前那道闸一被拒就 `break`（同一拍结束这一趟），
    #: 而拒信里那句"再用 conductor.retire_child 逐个销号"没有下一拍可读 ——
    #: 真机 projects/mp3-r3 的 M 那一趟 31 步、17 个节点在册、`retire_child` 零次。
    #: 现在被拒之后还有回合（清单回给模型、由它自己销），这一格是那个补救窗口的上限：
    #: 连着被拒 `max_final_refused` 拍仍未 complete ⇒ 才以 `final_refused` 收尾。
    #:
    #: 为什么是 3 而不是一个大数：这一格买的是"看清单 + 销号"的机会，不是"再想想"。
    #: 它与 `max_bad_args` 同一个量级（都是"说对了要做什么、只是那件事还没办成"，交回去
    #: 再给三次），并且刻意不接进 `max_steps` 那套口径 —— 那是"跑了多少步"的报数量，
    #: 不是"补救几次"的判据（步数本来没有硬闸，钱由预算与墙钟管）。
    #:
    #: ## 计数口径（2026-12-01，R1）：`final_refused_beats` == 实际发出的拒信数
    #:
    #: 先自增再判 `>=`：上限 N 意味着第 N 封拒信之后停（恰好 N 次被判、N 次被拒），
    #: 不是"先判再自增"（那一版上限 3 会真的发出 4 封拒信，读数与实物差一拍 ——
    #: 真机 paper-rewrite-2 的三次拒信后面还跟了 4 步，取证读不出它到底按哪一拍停的）。
    max_final_refused: int = 3
    #: 收工前是否自动收尾（R9FIX-D5）：把「静默且无未消项」的子树替 M 销掉。
    #: 默认开；判据里要专门测"模型自己销号"那条路的，可以把它关掉复现旧现场。
    auto_retire_before_final: ClassVar[bool] = True
    #: 收工时的 `notify` 表最多被打回几次。
    #:
    #: L-05e 之后这个数不再是判据（`draft/52` F 组 / P-10）：强制闸门已经降级成
    #: 读数（收工不带 `notify` ⇒ 不打回、不代填，只把"没有留痕"写进这一步的读数）。
    #: 常量留着是因为它仍在会话记录与 `LoopRun` 的读数面上（历史读数要能解释），
    #: 而不再有任何分支读它去决定行为 —— 这一点由
    #: `tests/test_forced_notify.py::test_the_forced_table_is_retired_in_code_and_the_prompt_half_is_bs`
    #: 钉住（源码里不许再出现 `_notify_bounce(` 与 `no_notify`）。
    max_notify_rejections: int = 3
    #: 「原地打转」的两道闸（`draft/37` §131 第 2 件事 / §136 的落地）：
    #: 同一个形状、同一份参数、同样的读数连着第几次时点名（提醒），第几次时收工。
    #:
    #: 为什么需要它：T2 第 4 趟真机（`projects/p6d-research-from-zero`）里，
    #: M 连着 9 次调 `conductor.ledger`、8 次调 `conductor.closing`、
    #: 6 次写同一份 `ACCEPTANCE.md`，全是"同调用同读数" —— 那 23 步一次也没有产生
    #: 新事实，而框架当时唯一的闸门是"步数/预算用尽"。步数与预算不是活性判据：
    #: 它们能把一趟跑完，但不能说"你在原地打转"。
    #:
    #: 为什么提醒在 3、收工在 6：3 是"已经重复到不像在办事了"的最低门槛（2 次可能是
    #: 读一遍再读一遍），而 6 给模型留三次改主意的机会。两个数都要能被 `AgentLoop`
    #: 覆盖（`run_role` 不收这两个旋钮 —— 它们是安全阀，不是常规调参面）。
    dead_loop_nudge: int = 3
    #: 判停阈值（裁定 10丙：提醒 3 次、判停 5 次）。
    #:
    #: 改前是 6。为什么现在 5 而不是 6：口径没变（"提醒过之后又重复了几次就停"），
    #: 变的是业主当场定的那个数；而那个数写在两处（这里与提示词里那句散文），
    #: 所以 S-D 的判据里有一条"散文里的数字必须等于这一格"（改一处忘了另一处是经典形态）。
    #:
    #: 改前那句注释写的是"6 给模型留三次改主意的机会"—— 5 是两次，
    #: 所以这里不是把数字换掉，是重新推导：提醒在第 3 次，判停在第 5 次 ⇒ 提醒之后还有 2 次。
    max_dead_loop: int = 5
    #: 「同一条路 + 同一类读数」的两个档（`draft/39` §6.23 的 D31）：3 次提醒、6 次再说一遍。
    #:
    #: 为什么不复用 `dead_loop_nudge` / `max_dead_loop`：那一对认的是"同一个调用"
    #: （同形状 + 同参数 + 同读数），而这一对认的是"同一件事 + 同一类结论"——
    #: 参数改一点点（换一行 Lean、改一处措辞）不算换了做法。两条读数分开报，
    #: 因为"同一件事问了 9 遍"与"同一条路撞了 9 次同一类墙"是两种不同的卡法。
    #: 为什么这一对不判停：真机读数（T1 第 17 趟）里那条路最后是走通了的
    #: （第 19 次拿到了 proof 行）—— 在这里判停会把"走得通但走得慢"判成失败。
    #: 它要买的是"看得见 + 提醒"，收敛与否由模型自己决定（提示词里给了试错预算）。
    stall_nudge: int = 3
    stall_alert: int = 6
    #: `max_output_tokens` 这一格已删（2026-10-15 业主裁定：
    #: 「我们不卡 token，只卡总花销的钱」）。
    #:
    #: 它此前是 32,768（上一版从 8,192 抬上来的），而那一格治的正是"写稿步被截断"
    #: —— 但处方错了：我们不设这一栏之后，上游给的额度比 32,768 还宽
    #: （两发真调用对照：不带 `max_tokens` ⇒ `tokens_out=14,015` 且 `finish_reason=stop`；
    #: 带 32,768 ⇒ 12,987）。所以正确的动作是把这一栏整条路删掉（网关的请求体里
    #: 从此不出现 `max_tokens`，见 `modelgw._payload`），而不是继续调这个数。
    #:
    #: 历史读数留在这里，因为它们解释"为什么曾经需要它"：8,192 那一档被打穿过两次
    #: （2026-10-03 第八趟：整份重写 26 KB 的 `main.tex`，`tokens_out` 都是 8192、
    #: 回复截在字符串中间；2026-10-12 T1：思维链 26,215 字把 8,192 吃满、正文 0 字）。
    workspace_root: str = ""
    sid: str | None = None
    token: Any = None
    store: Any = None
    #: 连接类失败（`judge_no_reply:<kind>`）的等待闸（`reconnect.BackoffGate`）。
    #:
    #: 三态，三档各有用途：
    #: - `None`（缺省）= 每次 run 按设置梯子现造一只（`reconnect.gate_from_settings`）；
    #: - `False` = 显式摘掉：保持改前行为（失败立刻进入下一轮、不等待），
    #:   判据 d 的反真空档就走它 —— 没有这一档，判据 a 可以靠"凡失败都写一条
    #:   reconnect 事件"来骗过；
    #: - 给了 `BackoffGate` = 用它（判据注入一只秒数很小的闸，免得真睡 5 秒）。
    reconnect: Any = None
    #: 「用户叫停」的开关文件（`draft/37` §125）。空串 = 不在步循环里查这一条
    #: （多轮自主跑那条路由 `autonomy._stop_before_round` 在「每轮之间」查，
    #: 单趟 `run-agent` 没有那条路，所以由 CLI 把 `--stop-file` 接到这里）。
    stop_file: str = ""
    #: 问用户时等多久（秒）。「缺省 `None` = 一直等」（2026-10-03 用户裁定「就停着」）。
    #: `0` = 登记问题后立刻停（`run-agent --user-wait-sec 0` 那一档）。
    #:
    #: 旧缺省是 30.0：超时之后循环继续往下跑，于是"问了、没人答、模型自己把关键取舍
    #: 定了"这件事在读数上分不出来。语义与理由见 `userio` 的模块 docstring。
    user_timeout_sec: float | None = None
    #: 无人值守档（`userio.ASK_POLICY` 的显式覆盖）：`None` = 按模块级常量走，
    #: `"unattended"`（历史别名 `"never"`）= 问用户被确定性拒绝（不落问题、不停循环）。
#: CLI 的 `--no-ask` 走它，
    #: 而不是去改模块全局 —— 一个进程里跑第二趟时不该继承上一趟的档位。
    ask_policy: str | None = None
    #: 本次运行自己的台账号与深度（由 `run` 设置）。唤起下一环时必须把它当 parent 传下去，
    #: 否则链条在台账里会断成两段互不相干的记录。
    my_task_id: str = ""
    depth: int = 1
    #: 这一趟的收件人（父代理）的台账号与角色 —— 由 `run` 现算（业主 T21 附：
    #: "知道我的父代理是谁"）。它同时是 `_emit_settlement` 挂板项的那个名字（D89）：
    #: 板项/留言的 `parent_task_id` 口径是"收件人的编号"，不是自己的。
    #: 空串 = 这一趟是顶层发起（没有父代理）⇒ 回报挂在这一趟自己名下（它就是这一支的根，
    #: 与改前的行为逐字相同）。
    parent_task_id: str = ""
    #: 父代理的角色（我那一行的 `called_by`）。收件人按角色归队时用它。
    parent_role: str = ""
    #: 父是谁没读成时的理由（空串 = 读成了）。与"没有父"分得开（三态纪律）：
    #: 读不成时 `_resolve_parent` 落到"挂在自己名下"那一档，并把这句话回给调用方。
    parent_problem: str = ""
    #: 这一趟的读写面（绝对路径；空串 = 没切面 ⇒ 老行为：`fs.*` 的沙箱根就是工作区）。
    #: 业主 T23：子代理只能读写父切割给它的面 —— 强制在 `_do_tool`（`_surface_refusal`），
    #: 由 `LlmBackend.call` 从父的名册里读出来传进 `run(surface=…)`（S1n-b）。
    surface: str = ""
    #: 本角色自己的秘书（A 线：`draft/53` v3 的四职责 + 手稿通道增改查）。
    #:
    #: `None` = 没装配（裸 `AgentLoop(...)`；测试与旧调用点）。三种后果，都是有意的：
    #: ① 手稿的写路径关闭 —— 循环形状 `handoff` 与 `summon` 的 `notify` 派生写
    #:    都改由秘书执笔（智能体只保留"查"，`draft/55` §3.2），没秘书就不写；
    #: ② 发件/收件两个钩子是 no-op（`_outbound_hook` / `_inbound_hook`）；
    #: ③ 其余行为逐字不变（秘书的失败姿态是 fail-open，而"没装配"不该改变别的判据）。
    #: 生产路径由 `run_role` 自动装配（每角色一个实例），所以这条默认值只影响裸构造。
    #: 2026-10-08 晚（业主 T14）：秘书从"可给可不给"变成"一定要" ——
    #: 逐字「秘书是个流程上的东西，不是可要可不要的，是一定要的，每唤起一个智能体就自带一个
    #: 秘书帮它忙前忙后」。于是不传时由 `__post_init__` 自动派生（见下面的实现），
    #: `auto_secretary=False` 只留给单测去造"没有秘书"这一态（生产路径上它不可达）。
    secretary: Any = None
    #: 不传秘书时要不要自动派生（`T14`）。默认 True；单测要"没有秘书"那一态时显式关掉。
    auto_secretary: bool = True
    #: 自动派生失败时的理由（空串 = 没事）。must not 静默：写路径关闭这件事
    #: 必须能从盘上/返回值读到（D81 的第 ③ 条就是为它加的留痕）。
    secretary_problem: str = ""
    #: 「容量读不到」那一档每趟只警告一次（S-B；照 DSH `CB:803-808` 的去重）。
    #: 不这样的话每一步都会往会话记录里塞同一句"读不到容量"。
    _compaction_capacity_warned: bool = False
    #: 最近一次摘要调用的读数（S-B：`{"note": "compaction"}` 那一族）。
    #: 判据与 `compaction_summary` 事件都读它 —— 于是"这一笔钱是压缩花的"可归口。
    _last_summary_note: dict[str, Any] = field(default_factory=dict)
    #: 这一趟成功跑过 `conductor.closing` 的次数与逐次读数（22B，2026-11-16）。
    #:
    #: 为什么由循环记而不是让 final 那一刻去盘上找：收工门的读数文件（`m-verdicts.jsonl`）
    #: 只在 M 给了 `goal_met` 时才写，而"跑过门、看了读数、判了不交"也是跑过 ——
    #: 这一格数的是"这一趟有没有把门问过"，不是"门过没过"（过没过由 M 判，见工具）。
    _closing_gate_readings: list[dict[str, Any]] = field(default_factory=list)
    #: 「收工时由我撤」的那把全工作区开关（业主裁定：删是整棵树的事，不是第一个读者的）。
    #: 空 = 这一趟没有读到过该由我收尾撤的开关（或已经撤过）。由 `_stop_applies` 的
    #: `consume_at_end` 决定、由 `_arm_stop_teardown` 记下、由
    #: `_consume_stop_at_teardown` 在 `run()` 收尾（`agent_run_end` 落盘之后）兑现。
    _stop_to_consume_at_end: dict[str, Any] = field(default_factory=dict)
    #: 这一趟挂兜底表的读数（`_arm_lifeline_once` 的返回：armed / skipped / 理由）。
    lifeline_reading: dict[str, Any] = field(default_factory=dict)
    #: 叫醒钩子的接线读数（`_wire_lifeline_wake_handler` 的返回：wired / 理由）。
    lifeline_wake_reading: dict[str, Any] = field(default_factory=dict)
    #: 最近一次扫兜底表是在哪一拍（同一拍只扫一次；见 `_sweep_lifelines`）。
    _lifeline_swept_at_step: int = -1

    # ---------------------------------------------------------------- 信箱与唤醒（D-52 / D-53）
    #: 这一趟是"被唤醒开起来的"时，唤醒的理由（空串 = 不是监控回合）。
    #:
    #: 谁来填：`autonomy` 在轮次边界上读到唤醒后、开那一轮时传给 `run_role`
    #: （`monitoring_of=…`）。它有两个后果，都在本文件里：① 第一条 user 消息旁边多一段
    #: 「监控回合」的树形读数与出口限定；② 这一回合的出口被收窄（见 `_monitor_refusal`）。
    monitor_of: str = ""
    #: 这一趟从哪个路径/哪一段被唤醒的读数（`clock` / `inbox`；空串 = 不是唤醒回合）。
    monitor_source: str = ""
    #: 这一趟已经渲染进过提示词的 id（板项 item_id 与留言 msg_id 混装）。
    #:
    #: 为什么它必须存在（而状态机不能替代它）：承认送达是推迟的（`item_state → seen`
    #: 要等"模型真的被问过一次"），而渲染是立刻的。两步之间如果只靠状态机去重，
    #: 一次装不下而留下的积压会在下一步被同一批队头项重新占满 —— 超上限那条规定
    #: （"其余下一次、一条不丢"）就变成了"队头无限重投、队尾永远轮不到"。
    #: 判据 `tests/test_mailbox_delivers_mid_run_and_wakes_the_parent.py` 的第 2 条
    #: 一开始就是被这个形态打红的（10 条投了两次 8 条、后 2 条一直 queued）。
    #:
    #: 两层各管一件事，不许折平：这一层管"这一趟还要不要渲染它"，状态机管
    #: "跨趟它还要不要投"（`queued` 才是要投；`seen` 是已经承认过的）。
    _mailbox_rendered: set[str] = field(default_factory=set)
    #: 「监控回合」是哪一步（-1 = 这一趟没有监控回合）：出口限定只作用在这一步上。
    _monitor_turn_step: int = -1
    #: 监控回合里被出口限定拒了几次（读数；到上限之后放开，免得把一圈拒信当收工）。
    _monitor_refusals: int = 0
    #: 最近一次唤醒回合的类型判据读数（`workdemand.monitor_turn_verdict` 那一份）。
    #: 为什么留着它：`_deliver_mailbox` 要在 `run.notes` 里留一句"为什么这一回合
    #: 没收窄"，而 `_monitor_block` 只回一段文字 —— 判据只算一次，文字与读数读同一份。
    _monitor_verdict: dict[str, Any] = field(default_factory=dict)

    # ---------------------------------------------------------------- 可抢占的派活（D-64）
    #: 派完在"这一步"里最多等多久（秒）。到点就把"已派出 / 还在跑"交回父代理。
    #:
    #: 为什么要留这一段等待：`summon` / `summon_many` 的既有契约是"返回值里有孩子的
    #: 结果"（业主 2026-10-09：汇报就是返回值；`tests/test_d_summons_c_and_c_reports_back.py`
    #: 钉着它）。秒级、十秒级的孩子照旧在同一个步里回来；而 92 分钟那种阻塞被切成
    #: "等一小段，然后父代理继续拿回合"。
    child_step_wait_sec: float = CHILD_STEP_WAIT_SEC
    #: 返场点上最多等多久（秒）：父代理每一次被问之前，先等"有孩子回来 / 有唤醒到点"。
    #:
    #: 为什么要有它（而不是立刻把回合交给模型）：还有子在跑、又没有任何新事实时，
    #: 立刻问模型买到的是一句"我还在等" —— 而循环的步数没有硬上限（裁定 12-K），
    #: 那种空转是无限烧钱。等到有动静再返场，这也是"不忙等、也不不等待"的落点。
    child_return_wait_sec: float = CHILD_RETURN_WAIT_SEC
    #: 收工时还没回来的孩子最多再等多久（秒）；到点就如实留痕，不再等。
    child_exit_drain_sec: float = CHILD_EXIT_DRAIN_SEC
    #: 退场受控处置窗口（秒）：给还在跑的子切取消信号之后，最多再等这么久让它收。
    child_exit_cancel_sec: float = CHILD_EXIT_CANCEL_SEC
    #: 这一趟还挂着的派活句柄（`{"kind", "handle", "calls", "task_ids", "step"}`）。
    #:
    #: 只装"派出去但还没全部落定"的那些：全部落定的在派活那一步就消费掉了
    #: （于是"孩子很快回来"那条路上的行为与改前逐字相同 —— 一个句柄都不会留下）。
    _child_handles: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        """T14：每唤起一个智能体就自带一个秘书（不传就派生）。

        三条口径：
        1. 给了秘书（`secretary` 非空）⇒ 用它，什么都不做；
        2. `auto_secretary=False` ⇒ 保持 `None`（单测造"没有秘书"那一态的唯一入口）；
        3. 否则派生 —— 失败不抛（fail-open：这一趟照跑，写路径关闭），
           但把理由落进 `secretary_problem` 并写一条 `agent_note`（与 D81 的留痕同族）。
        为什么"装配必定"不等于"运行脆断"：工厂抛异常是环境问题，不该让整个跑批死掉；
        但"没有秘书"这件事必须留痕，否则"没装配"与"不用装配"在盘上长得一样。
        """
        if self.secretary is not None or not self.auto_secretary:
            self._bind_roster_sink()
            return
        if self.store is None:
            self.secretary_problem = ("秘书没装配：这一趟没有 store（`AgentLoop` 裸构造时"
                                      "既没给秘书、也没有可派生的依赖）")
            return
        try:
            self.secretary = _secretary_for(self.role, root=self.session_root,
                                            store=self.store, registry=self.registry,
                                            seam=self.seam, sid=self.sid,
                                            instance=str(getattr(self, "instance", "") or ""))
        except Exception as exc:  # noqa: BLE001 —— 工厂坏了仍 fail-open，但必须留痕
            self.secretary = None
            self.secretary_problem = (f"秘书装配失败（{type(exc).__name__}: {exc}）⇒ 这一趟没有"
                                      "秘书：手稿的写路径整体关闭（`handoff` 与 `summon` 的"
                                      "`notify` 派生都写不成，返回 `ok is False`），而这一趟照跑。")
            try:
                SS.append(self.session_root, {"kind": "agent_note", "role": self.role,
                                              "note": self.secretary_problem}, sid=self.sid)
            except Exception:  # noqa: BLE001 —— 连留痕都写不成时不许把它变成"装配成功"
                pass
        self._bind_roster_sink()

    # ------------------------------------------------- 父与子（业主 T21 附，S1d）
    def _parent_of_mine(self) -> tuple[str, str, str]:
        """我自己那一行 `tasks` 给的 `(父的台账号, 父的角色, 问题)`。

        为什么从台账现读、而不是只信调用方传进来的：`LlmBackend.call` 那条路手上就有行，
        但 `run_role` 那条顶趟路没有 —— 判据（D89）问的是"这一行的父是谁"，
        所以台账是那个唯一口径。

        三态：读成了 ⇒ 问题为空；读不成 ⇒ 问题非空（`("", "", "…")`），
        不许把"读不成"折成"没有父" —— 两者的后果不同（前者是"回报没挂对名字"，
        后者是"这一趟本来就是根"），而它们在盘上长得一样时没人能事后分辨。
        """
        if self.conductor is None:
            return "", "", "没有 conductor 句柄 ⇒ 读不到我这一行的父是谁"
        if not str(self.my_task_id or ""):
            return "", "", "这一趟没有台账号（尚未落台账）⇒ 读不到父是谁"
        look = getattr(self.conductor, "_task", None)
        if not callable(look):
            return "", "", "这个 conductor 没有 `_task` ⇒ 读不到我这一行的父是谁"
        try:
            row = look(self.my_task_id)
        except Exception as exc:  # noqa: BLE001 —— 读不成 ≠ 没有父
            return "", "", f"台账读不成（{type(exc).__name__}: {exc}）"
        if not row:
            return "", "", f"台账里没有我这一行（task_id={self.my_task_id!r}）"
        return (str(row.get("parent_task_id") or ""),
                str(row.get("called_by") or ""), "")

    def _step_counter(self, start: int) -> Iterator[int]:
        """步号计数器：无限（业主 2026-10-10 裁定 12-K：步数上限不作硬标准、不设机器闸）。

        为什么单独一个方法而不是在循环里写 `while True`：这一句就是那条裁定的落点本身，
        值得有个能被 grep 到的名字与 docstring（判据也直接打在它上面）。
        出口不在这里 —— 循环的 `break` 各自带 `stop_reason`（收工/叫停/预算/墙钟/判停/未接线…）。

        ## 与拆分口径的关系（2026-10-22）

        步数按拆分后的条目记（业主要看的步数是拆后的）：一步给 N 条调用 ⇒ N 条条目、
        N 个步号。这里不需要为它加游标 —— 循环里每次迭代只消费一个步号，而"这一回合的第 k 条
        拿到哪个步号"由 `stepdispatch.step_index_of` 算（判据 11 / 12 钉的就是那一处）。
        """
        step = start
        while True:
            yield step
            step += 1

    def _resolve_parent(self, given: str, summoned_by: str) -> tuple[str, str, str]:
        """定这一趟的收件人：`(父的台账号, 父的角色, 问题)`。三条分支，逐条都有理由。

        1. 调用方给了 `given`（`LlmBackend.call` 从它那一行读出来的）⇒ 用它，并把 `summoned_by`（同一个来源
           的 `called_by`）当父的角色；2. 没给 ⇒ 从台账读（`_parent_of_mine`），这是 D89 的修法：子报给父，
           板项的 `parent_task_id` 必须是父的台账号；3. 两个来源都没有 ⇒ 顶层发起：收件人 =
           `(我的台账号, 主控的角色)`，与改前的行为逐字相同。角色为什么落回主控：顶趟那一行的 `called_by` 写
           的是 `"user"`（`open_top_level_run` 的 `by="user"`），而 `"user"` 不是角色名（`schema.ROLES` 里没
           有它）⇒ 按角色归队时只能落到读板的那个人（主控）。

        但"没读成"不是这一支：台账读不成时返回 `pid=""` 并把理由放进第三个返回值 —— 谁都不许把"读不成"当成"
        顶层发起"（前者会让提示词里那一格凭空写一个父编号，拿自己的编号冒充父的编号，模型会照它去沟通）。
        """
        pid, prole, problem = str(given or ""), str(summoned_by or ""), ""
        if not pid:
            pid, prole, problem = self._parent_of_mine()
        if prole and not _is_role_name(prole):
            prole = ""
        if pid:
            return pid, (prole or S.CONDUCTOR_ROLE), ""
        if problem:
            return "", (prole or S.CONDUCTOR_ROLE), problem
        return str(self.my_task_id or ""), (prole or S.CONDUCTOR_ROLE), ""

    def _children_text(self) -> str:
        """此刻我名下的子代理 —— 名册摘要（业主 E17：渲染的是名册，不是台账号）。

        格式：`D1 · 把 X 的族构造证据补齐 · 活跃`（名字 · 一句简介 · 状态）；
        名册读不成时退回 `conductor._children_of` 的代号清单并写明"（名册没读成，
        先给代号）" —— 退回也要看得见，不许静默换成另一种东西。

        四种返回值刻意不同：真清单 / 空串（确实没有 ⇒ 提示词层渲染「（此刻名下没有子代理）」）/
        带括号的问题串（没读成）/ 截断后的"…等 N 个"（把总数写出来，免得"20 个"被读成"正好 20 个"）。

        它是这一趟开始那一刻的名单（提示词在 `run` 里渲染一次）：这一趟里新派的
        子代理不会自己出现在这里。不假装实时 —— 那需要每一步重渲染，见 `draft/85` §5.2。
        """
        if not str(self.my_task_id or ""):
            return "（这一趟还没落台账，读不到子代理清单）"
        # 名册那一支（S1k-2）：有秘书就用它（名字 + 简介 + 状态）。
        if self.secretary is not None and hasattr(self.secretary, "roster_view"):
            try:
                view = self.secretary.roster_view(owner=self.my_task_id)
            except Exception as exc:  # noqa: BLE001 —— 读不成要如实说，别退回代号冒充名册
                return f"（名册没读成：{type(exc).__name__}: {exc}）"
            if view.get("checked"):
                rows = list(view.get("rows") or [])
                if not rows:
                    return ""
                head = "、".join(f"{r.get('name')} · {r.get('brief')} · {r.get('state')}"
                                 for r in rows[:20])
                more = int(view.get("more") or 0)
                return head if not more else f"{head} …等 {len(rows) + more} 个"
            # 名册没读成：如实说，但也别让模型瞎猜——附上代号清单（写清这是代号）
            codes = self._child_codes()
            return (f"（名册没读成：{view.get('reason')}；先给台账号：{codes}）"
                    if codes else f"（名册没读成：{view.get('reason')}）")
        codes = self._child_codes()
        if codes.startswith("（"):
            return codes
        return f"（没有名册可读，先给台账号：{codes}）" if codes else ""

    def _child_codes(self) -> str:
        """`conductor._children_of` 的代号清单（名册不可用时的退路；读不成 ⇒ 带括号的问题）。"""
        if self.conductor is None:
            return "（读不到子代理清单：这一趟没有 conductor 句柄）"
        look = getattr(self.conductor, "_children_of", None)
        if not callable(look):
            return "（读不到子代理清单：这个 conductor 没有 `_children_of`）"
        try:
            kids = [str(x) for x in look(self.my_task_id)]
        except Exception as exc:  # noqa: BLE001 —— 读不成 ≠ 没有子代理
            return f"（子代理清单没读成：{type(exc).__name__}: {exc}）"
        if not kids:
            return ""
        head = "、".join(kids[:20])
        return head if len(kids) <= 20 else f"{head} …等 {len(kids)} 个"

    def _prompt(self, messages: Sequence[Mapping[str, Any]], *, step: int) -> str:
        """这一步发给模型的提示词 = 序列的渲染 + 尾部那几句（S-C，裁定 5甲）。

        改前它接的是一整段 `transcript` 字符串；现在它接的是消息序列并在内部渲染 ——
        "历史载体是谁"从这一处起换了个东西，而念出来的那份文本一个字没变
        （`render_messages` 与改前那些 `+=` 拼法逐字相同，见 `_spoken_half`/`_result_half`）。
        """
        transcript = render_messages(messages)
        # 步数不是收工理由（业主 2026-10-10 裁定 12-K）⇒ 这一段里不再有
        # "这是最后一步"这一支。改前它在第 `max_steps` 步上对模型说
        # 「这是最后一步：不要再调用工具…直接输出 final」—— 那是硬闸的口吻，
        # 模型读到它会赶在线上交一个没做完的结论；而循环当时确实会收工，
        # 所以那句话是真的。现在循环不再因步数收工，这句话就成了谎话
        # （比没有更糟：它会让模型自己把活截断）。留给模型的是报告阈值本身。
        tail = ("请按循环协议输出下一步（一个 JSON 对象，"
                f"{len(SHAPES)} 种形状取其一：{' / '.join(SHAPES)}）。")
        # 输出契约重述在最后一行（`draft/28` §195 实测）：
        # 系统提示词有 6k+ token，循环协议埋在中间；真机跑 M 做"核验证明"那种长任务时，
        # 模型连着三次回了 1400–2400 字的散文（`judge_bad_json` ⇒ `bad_json_limit`），
        # 而中间那句"请只输出一个 JSON 对象"它没听。把骨架放到它最后读到的那一行。
        #
        # 原生工具面在场时多一句（`draft/37` §52 的真机读数）：那一趟模型看到了函数面
        # （`tools` 里有 `fs_list`），却仍然按文本协议回了一行 JSON，并把广告名
        # （`fs_list`）写进了 `tool` 字段 —— 于是执行层报 `unknown_tool`。
        # 所以这一句要说清两条写法各自的名字从哪来（真名 vs 广告名）。
        face_note = ""
        if getattr(self, "_face", None) is not None:
            face_note = ("（本岗同时开了原生工具调用：你可以直接走函数调用接口；"
                         "若仍回一行 JSON，`tool` 字段要写真名（工具清册里那个，"
                         "例如 `fs.read`），不是函数名里的下划线写法。两种都可以。）\n")
        # ---- 每步会变的两格挪到 user 消息里（2026-10-19，前缀缓存那一轴）
        # 改前它们在「system」里（那个每步重算 system 的实现今为 `_system_at_step` 的前身），于是几乎每一步
        # system 都变 ⇒ 上游前缀缓存永不命中（实测：第 0 步 54,902 字 / 第 1 步从第 35,035 个字符起就不同，
        # 差异正是"剩余预算 … 已用 0.000000 → 0.001200"）。现在 system 里那两格是静态指路语
        # （`promptstability.SYSTEM_PLACEHOLDERS`），数字在这里现读、追加在消息尾部 ⇒ 前面的前缀逐字节不变。
        # 2026-10-21 补的"跨 run 也会变"那十格不在这条尾部：它们一趟内不变，念在开场那条 user 消息里就够
        # （`_opening_transcript`）。不把 system 里那份冻在开局：那会让 system 说假话（余额是旧的），
        # 而循环协议里逐字写着"预算耗尽时必须收工"。
        notebook = notebook_digest(self.session_root, self.role,
                                   instance=str(getattr(self, "instance", "") or ""))
        # 缺目的那一句问询（业主 2026-10-26：「purpose自动填充没做好，且问询没落地」）。
        # 它只进"每步这一条 user 消息"，不碰 system prompt —— 后者要逐字节稳定
        # （`_system_at_step` 守着前缀缓存），而这一句每拍都可能变。
        ask = self._purpose_ask_note()
        # 「未尽研究」那段读数先落一个局部名，不在 f-string 里直接调：Python 3.11 的
        # `tokenize` 不把 f-string 表达式展开成 `NAME` 记号，于是"真符号计数"
        # （`test_r5_orchestration_cost` 的引用判据）只数得到 `_research_block` 的
        # 定义那一处、数不到这次调用 ⇒ 一个活着的符号会被读成悬空引用。先调用、
        # 再插值：行为逐字不变（同一个方法、同一个时点、同一段文本）。
        research_block = self._research_block()
        # 工作区读数（未收编本地材料 + E 的程序目录）：每步用真实 workspace_root 现读。
        # 它不进 system：盘上文件/台账每步会变，`_system_at_step` 会把变化判成漂移、
        # 废掉前缀缓存；而 system 那一份 `{{workspace_root}}` 已被 `split_facts` 换成
        # 指路语，`_pending_local_materials` 扫不到盘（改前 LOCAL_MATERIALS 段的根因）。
        # 与 `_manuscript_block` / `_concept_block` 同族：空串不出块、不碰 system 前缀。
        workspace_block = self._workspace_reading_block()
        # 「你名下还没送 V 的稿」那一段（产出者专用；与 `_pending_work` 第 4 条同一份读数）：
        # 也先落局部名再插值（理由同上：f-string 里的调用不会被真符号计数看见）。
        manuscript_block = self._manuscript_block()
        # 行动菜单那两段（2026-12-02）：
        # ① `_write_menu_block`（M 专用）—— 「成文这道门」：什么时候派 G、三条各读到什么、
        #    「派 G 成文」是不是下一步的默认动作之一、还缺什么才能收工。
        #    为什么要有它：真机第二趟 47 步里 35 步在轮查、一次 G 都没派，而 10:07:58 那一拍的
        #    reasoning 里明明写着要交 `out/package/...` 与 paper(G)——它的 Options 清单里
        #    没有"派 G"这一项（`temp/forensic-r2/REPORT.md` §问4）。读数是处方，不是闸。
        # ② `_concept_block`（B 专用）—— 零引用概念的收工读数（条数 + 前 5 个号）。
        #    为什么要有它：真机第二趟 140 条 external_lit 概念一条都没进依赖面
        #    （`temp/forensic-inherit/REPORT.md` Q3）。同样只是读数。
        write_menu_block = self._write_menu_block()
        concept_block = self._concept_block()
        return (f"{transcript}\n\n---\n现在是第 {step + 1} 步（步数没有硬上限；"
                f"{_step_report_wording(self.max_steps)}）。{tail}\n"
                f"剩余花销预算：{self._budget_text()}\n"
                f"你的草稿本（最近几条，每一步现读）：\n{notebook}\n"
                f"{workspace_block}"
                f"{ask}"
                f"{research_block}"
                f"{manuscript_block}"
                f"{write_menu_block}"
                f"{concept_block}"
                f"{face_note}"
                f"{JSON_TAIL}")

    def _purpose_ask_note(self) -> str:
        """缺目的的问询（"问询没落地"那一半的落点：必须出现在模型读到的那段话里）。

        业主 2026-10-25 的裁定是"目的缺了不报错，只是让它追加目的"—— 于是这条问询
        只要有一个地方没接上，缺目的就会静默地一路缺到到点那一刻（那时消息里只剩
        「（目的未填）」）。真机 `projects/mp3-r3` 的读数正是这样：`purpose_missing`
        在工具读数里一直有，而模型的提示词里一次都没出现过。

        读的是 `clock.timers_missing_purpose(root, for_task_id=我的台账号)` —— 与
        `clock.now` 的 `purpose_pending`、到点消息的 `PURPOSE_PROMPT` 是同一份读数与
        同一个常量；按台账号筛，所以别人的缺目的不会刷到我这一拍上。

        三态：读不成（时钟簿记坏了）⇒ 空串（这一拍不追问）—— 那一件事由
        `clock.now` 的 `purpose_pending` 如实报"读不成"，不在这里编一句。
        """
        root = self._clock_root()
        if not root:
            return ""
        try:
            rows = CLK.timers_missing_purpose(root,
                                              for_task_id=str(self.my_task_id or ""))
        except Exception:  # noqa: BLE001 —— 追问读不成不该拦住这一拍
            return ""
        if not rows:
            return ""
        lines = ["- %s（%s）：clock.timer_purpose(entry_id=%s, purpose=…)"
                 % (str(r.get("id") or ""), str(r.get("kind") or ""), str(r.get("id") or ""))
                 for r in rows]
        return ("【缺目的】你起的 %d 条等待还没写目的 —— %s\n"
                "逐条补（补的是同一条表，不是新建一条）：\n%s\n"
                % (len(rows), CLK.PURPOSE_PROMPT, "\n".join(lines)))

    def _wired_roles(self) -> list[str]:
        """后端登记表里真的能接活儿的角色（真身读数）。

        为什么不用 `host.wiring_status` 当唯一来源：那个函数在不给 providers 时会
        重新算一遍接线（`A` 需要 providers，不给就报 `no_provider`），而这一趟真正的
        接线是 `cli.cmd_run_agent` 建的（`--provider` → 配置 → `openalex`）。
        两边问的是同一个问题、答案却不同 —— 而模型只看得见后者（`draft/37` §106）。
        """
        backend = getattr(self.conductor, "backend", None)
        for cand in (backend, getattr(backend, "inner", None)):
            fn = getattr(cand, "known_roles", None)
            if not callable(fn):
                continue
            try:
                roles = [str(r) for r in fn()]
            except Exception:  # noqa: BLE001 —— 问不出来就当没这一路读数
                continue
            if roles:
                return sorted(set(roles))
        return []

    def _availability(self) -> dict[str, str] | None:
        """现在的接线态（哪个伙伴真的能被唤起）。拿不到就返回 None 并留一条 note。

        2026-10-04 修正（`draft/37` §106）：这一栏此前会说谎 —— 它原先只调 `host.wiring_status(store, ...)`，
        那个读数不带 providers，于是 A 被报成 `no_provider`，哪怕这一趟明明接了 openalex。真机后果（T1 第
        14 趟）：M 的提示词里那栏写着"接线态（这一栏是事实）"`A -> no_provider`，它在第 22 步据此写下「A 未
        接线（no_provider）⇒ 盘外引文放弃检索」，整趟没派过一次 A（而 A 的检索是通的：离线探针一次查询就登记
        了 9 行文献、含 Kuchment 那篇 DOI）。

        修法：先问真身（后端登记表里有哪些角色 ⇒ 它们真的能被唤起），再用主机读数补上其余角色（没接线的仍然
        如实报 —— 不是把这一栏变成永远"wired"）。
        """
        reg: dict[str, str] = {}
        if self.store is not None:
            try:
                from .host import wiring_status

                reg = dict(wiring_status(self.store, workspace_root=self.workspace_root))
            except Exception:  # noqa: BLE001 —— 主机读数拿不到就只给真身那一半
                reg = {}
        for role in self._wired_roles():
            reg[role] = "wired"
        return reg or None


    def _arm_lifeline_once(self) -> dict[str, Any]:
        """这一趟开跑时挂上兜底计时器（业主 2026-10-29 第 3 条：通用设计，每号一条）。

        幂等：已经有一条 ⇒ `skipped="already"`（重启/续跑不会多长一条）。
        fail-open：挂不上不拦这一趟，但读数里留着 `skipped` 与理由
        （"没挂上"不许折成"挂上了"）。
        """
        root = self._clock_root()
        me = str(self.my_task_id or "")
        if not root or not me:
            return {"armed": False, "skipped": "no_root" if not root else "no_task_id",
                    "reason": "没有时钟根或台账号 ⇒ 兜底计时器挂不上"}
        try:
            got = dict(CLK.arm_lifeline(root, task_id=me, role=str(self.role or "")))
        except Exception as exc:  # noqa: BLE001 —— 挂不上不许拦下这一趟
            got = {"armed": False, "skipped": "error",
                   "reason": f"{type(exc).__name__}: {exc}"}
        self.lifeline_reading = got
        return got

    def _wire_lifeline_wake_handler(self) -> dict[str, Any]:
        """把"兜底表被打掉 ⇒ 把这个台账号叫起来"接上（`set_lifeline_wake_handler`）。

        ## 为什么接在这里

        `set_lifeline_wake_handler` 全仓只在 `host.wired_conductor` 里接过一次；
        而 `run-agent` / 自主跑走的是 `host.wired_llm_conductor` —— 那一条只接了
        `resume_runner`（`test_the_block_table_wakes_one_by_one` 的注释记的也是它），
        于是 `_renew_lifeline` 读到 `handler is None`、只续不叫，读数写着"没人被叫起来"。
        这一趟的循环就是"把台账号 resume 起来的那条路"，接线放在起跑处，两条装配路
        都覆盖（子代理的循环也走 `run()`）。

        fail-open：没主控 / 没 `wake_on_lifeline` ⇒ 不接，读数说清为什么。
        """
        cond = self.conductor
        if cond is None or not callable(getattr(cond, "wake_on_lifeline", None)):
            self.lifeline_wake_reading = {
                "wired": False,
                "reason": "这一趟没有主控（或它没有 wake_on_lifeline）⇒ 叫醒钩子不接"}
            return self.lifeline_wake_reading
        try:
            CLK.set_lifeline_wake_handler(
                lambda task_id: _lifeline_wake_with(cond, task_id))
        except Exception as exc:  # noqa: BLE001 —— 接不上不许拦下这一趟
            self.lifeline_wake_reading = {
                "wired": False, "reason": f"叫醒钩子没接上：{type(exc).__name__}: {exc}"}
            return self.lifeline_wake_reading
        self.lifeline_wake_reading = {"wired": True, "reason": ""}
        return self.lifeline_wake_reading

    def _sweep_lifelines(self, *, step: int) -> dict[str, Any]:
        """把"本实例收件箱里有未读来信"交给兜底表（`clock.sweep_lifelines` 的生产调用点）。

        ## 它做/不做的事（业主 2026-11-30 的用词纠正）

        来信到达时，兜底表被打掉只做两件事：**结束待机**（挂机/等子片在下一个
        片边界退出，让这一趟在**下一个步边界**读到来信）＋ **落一条唤醒标记**。
        **不**做第三件：不打断它手上正在做的那一步（不抢占、不中止当前模型调用、
        不抢扇出）。`clockevents._close_waiters_for_event` 的"不做当场投递"记的也是
        同一条理由：当场投递会让每次扇出被第一件回来的子代理抢占。

        ## 扫描面：按号查本实例收件箱

        改前这里 `rows = cond._tasks()` 读整张 `tasks` 表，再自己按 `kind` /
        `input_key` / `item_state` / `parent_task_id` 筛一遍 —— 那是"抓公共数据"。
        现在逐个兜底表拥有者调 `Conductor.unread_incoming_of(号)`：判据（来信两条 +
        未读一档 + 收件地址）只有那一处实现。收工汇报 `notice@…`、`clock:<timer>`
        到点通知、progress 都不算来信；"被等的是我"（target / join）**不实现** ——
        那是别人的事，本方法不查。

        ## 在跑的号也要扫（业主 2026-11-30 裁定）

        "收件人循环还活着"只决定要不要**另起一趟跑**（`_renew_lifeline` 的
        `loop_is_live` 闸），不决定要不要叫醒它：铃照样敲、唤醒标记照样落
        （`clockwakes.sweep_lifelines` 的 `kept_wakes`），挂机中的那一趟
        0.5 s 一片的 `_wait_for_children` 就会读到（`_wake_pending`）。

        自己在推时钟的这一拍不替自己敲：紧跟着的 `_deliver_mailbox` 会读收件箱
        （同一个方法里），替自己敲只会多换一条兜底表、多记一条会被下一拍当
        "唤醒"消费掉的标记。别的循环推时钟时照敲（`me` 只是推时钟的那一个）。

        省钱的两处：① 一条兜底表都没有 ⇒ 连台账都不读；② 同一拍只扫一次
        （一步里的多个动作条目各推一次时钟，读的是同一份台账）。
        """
        root = self._clock_root()
        cond = self.conductor
        if not root or cond is None:
            return {"checked": False, "knocked": [], "reason": "没有时钟根或主控 ⇒ 扫不了"}
        # 每步最多扫一次：一步里的多个动作条目各会推一次时钟（`stepdispatch` 那条
        # 调用点），同一拍的台账读没有区别 —— 重复扫只是把 O(步×任务) 乘上"动作数"。
        # 2026-11-24 全量 #21 的耗时对拍：`test_agent_loop.py` 51 条 ON 40.9s /
        # OFF 38.4s、103 次扫 ⇒ 约 25–30 ms/次（小工作区）；这一步去重把同一拍里
        # 的重复读按"动作数"倍砍掉。
        if int(step) == int(self._lifeline_swept_at_step):
            return {"checked": True, "knocked": [], "reason": "这一拍已经扫过"}
        self._lifeline_swept_at_step = int(step)
        try:
            owners = CLKW.lifeline_owners(root)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            return {"checked": False, "knocked": [],
                    "reason": f"兜底表读不成：{type(exc).__name__}: {exc}"}
        # 挂着兜底表的每一个号都要看 —— 包括正在跑的那些（见 docstring 那一节）。
        wanted = {str(o) for o in owners}
        if not wanted:
            return {"checked": True, "knocked": [],
                    "reason": "没有挂着兜底表的号 ⇒ 没有要扫的"}
        me = str(self.my_task_id or "")
        unread: dict[str, int] = {}
        for owner in sorted(wanted):
            if owner == me:
                continue
            try:
                got = cond.unread_incoming_of(owner)
            except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
                return {"checked": False, "knocked": [],
                        "reason": f"收件箱读不成（{type(exc).__name__}: {exc}）"}
            if got:
                unread[owner] = len(got)
        if not unread:
            return {"checked": True, "knocked": [], "reason": ""}
        try:
            return dict(CLKW.sweep_lifelines(root, unread=unread))
        except Exception as exc:  # noqa: BLE001 —— 推时钟那一拍不许被这一层带走
            return {"checked": False, "knocked": [],
                    "reason": f"兜底表扫描失败：{type(exc).__name__}: {exc}"}


    def _clock_root(self) -> str:
        """本实例的时钟根（`<根>/out/clock/…` 就在它下面）。

        优先 `workspace_root`（与 `registry` 的构造同源：`build_registry(workspace_root=…)`
        把时钟工具绑在同一个根上）；没有就退到 `store.root`。两者都没有 ⇒ 空串
        （调用方据此报"推不了时钟"，而不是假装推过）。
        """
        root = str(self.workspace_root or "")
        if root:
            return root
        return str(getattr(self.store, "root", "") or "")

    def _stamp_step(self, *, step: int) -> str:
        """把"这一步开始了"追加到盘上的步轨迹里（停滞读数的写侧）。返回问题（空串 = 写成了）。

        写的是 `<工作区>/out/steps/<台账号>.jsonl`（一个代理一个文件，一行一步、追加 ——
        名字叫 steps，盘上就是轨迹；2026-11-22 NAMEFIX-B1 ① 之前是每步覆盖同一个 `.json`，
        于是 42 个任务只有 42 个"最后一次步号"）。为什么不在收工时写一次、也不写进台账：
        理由在 `conductor.STEPS_DIR` 与 `conductor.stamp_step` 的 docstring 里（台账没有
        "最近一步"这一列，而每步改它会把锁竞争放大成代价；这一格只要一行几十字节的事实）。

        三态：没有 conductor / 没有台账号 ⇒ 空串（这一趟本来就不在台账里，没有
        可读的行要标停滞）；写不成 ⇒ 那一句问题（不是"写成了"）。
        """
        cond = self.conductor
        tid = str(self.my_task_id or "")
        if cond is None or not tid:
            return ""
        root = str(getattr(getattr(cond, "store", None), "root", "") or "")
        if not root:
            root = self._clock_root()
        if not root:
            return "没有工作区根 ⇒ 这一步没有落痕（停滞那一格会读成「没有证据」）"
        from .conductor import stamp_step as _stamp   # 惰性：避免模块级循环导入

        try:
            _path, problem = _stamp(root, task_id=tid, role=str(self.role or ""),
                                    step=int(step), sid=str(self.sid or ""))
        except Exception as exc:  # noqa: BLE001 —— 落痕写不成不许拦住这一步
            return f"{type(exc).__name__}: {exc}"
        return str(problem or "")

    def _pump_clock(self, *, step: int, when: str,
                    run: "AgentLoop.LoopRun") -> dict[str, Any]:
        """把到点的计时器推一下（`clock.fire_due`）—— D-53 的生产端。

        生产时钟没有后台线程，所以"到点动作"要有人在步进点/等待点推它。
        推在哪两处：① 每一次 `ask_step` 之前（本方法由 `_deliver_mailbox` 调）；
        ② 每一个被拆出来的条目执行之前（`stepdispatch` 那几条）。

        为什么"推在别人身上"也是对的：`clock.fire_due(workspace)` 是按工作区扫
        全部待发计时器（不区分收件人），而每个 agent 的循环都在推 ⇒ 父在等子（阻塞式
        派活、一步都还没发生）的那段时间里，子代理的步进点会替它把到点的表推响，
        于是"到点项 + 唤醒标记"在父还没回到自己回合时就已经落在盘上。

        三态：`checked=False` 表示这一次没查成（读不到时钟 / 簿记读不成），
        调用方不许把它读成"没有到点的计时器"。
        """
        root = self._clock_root()
        if not root:
            return {"checked": False, "fired": [], "deferred": [], "errors": [],
                    "reason": "没有工作区根 ⇒ 推不了时钟（不是「没有到点的计时器」）"}
        try:
            report = dict(CLK.fire_due(root))
        except Exception as exc:  # noqa: BLE001 —— 推不成是"没查成"
            return {"checked": False, "fired": [], "deferred": [], "errors": [],
                    "reason": f"推时钟失败：{type(exc).__name__}: {exc}"}
        run.clock_pumps += 1
        fired = list(report.get("fired") or ())
        if fired:
            run.clock_fired += len(fired)
            SS.append(self.session_root, {
                "kind": "agent_clock", "role": self.role, "task_id": str(self.my_task_id or ""),
                "step": int(step), "when": str(when), "fired": fired,
                "deferred": list(report.get("deferred") or ()),
                "errors": list(report.get("errors") or ()),
                # 读模型只放行 `payload`（见 `EVENT_PAYLOAD_FIELDS` 的说明）：
                # 这一拍推响了谁、等多久、为什么，收进这一格。
                "payload": _clock_event_payload(
                    fired, report.get("deferred") or (), report.get("errors") or ()),
            }, sid=self.sid)
        elif not report.get("checked", True):
            run.notes.append(f"时钟推不动（{report.get('reason') or '没查成'}）⇒ "
                             "这一格的读数是 unknown，不是「没有到点的计时器」")
        elif report.get("deferred") or report.get("errors"):
            run.notes.append(f"时钟推到一半（deferred {len(report.get('deferred') or [])} / "
                             f"errors {len(report.get('errors') or [])}）—— 计时器保持 pending，"
                             "下一次步进再推")
        # ---- 兜底表：投递侧那一半（"有与我有关的东西来了"= 收件箱里有未读板项）。
        # 为什么挂在推时钟这一拍：这是全仓唯一"某个活着的循环正在跑"的时刻，也是
        # `fire_due` 那一套按工作区扫全表的既有位置；不这样挂，投递（板项落盘）就
        # 不会在任何一处撞到兜底表（见 `_sweep_lifelines` 的 docstring）。
        sweep = self._sweep_lifelines(step=step)
        report["lifeline_sweep"] = dict(sweep)
        if sweep.get("knocked"):
            run.notes.append(
                "兜底表：收件箱里有未读 ⇒ 打掉+续上 "
                f"{len(sweep.get('knocked') or [])} 条"
                + (f"、叫醒 {len(sweep.get('woke') or [])} 个"
                   if sweep.get("woke") else "（没有另起一趟跑的）")
                + (f"、给正在跑的 {len(sweep.get('kept_wakes') or [])} 个落了唤醒标记"
                   "（它自己的循环会读到；不另起同号循环）"
                   if sweep.get("kept_wakes") else ""))
        elif not sweep.get("checked", True):
            run.notes.append(f"兜底表扫描没查成（{sweep.get('reason') or '没查成'}）"
                             "⇒ 这一格是 unknown，不是「没有要打掉的」")
        if sweep.get("knocked") and str(sweep.get("reason") or ""):
            # 这一句此前只活在返回值里（`_deliver_mailbox` 把返回值丢掉 ⇒ 盘上读不到）：
            # "它自己的循环在跑 ⇒ 只落标记、不另起跑"与"唤醒标记没写成 ⇒ 不算已叫醒"
            # 都写在这格 `reason` 上，如实进 notes 才分得开"叫了"与"没叫成"。
            run.notes.append(f"兜底表：{sweep.get('reason')}")
        return report

    def _take_wakes(self, *, step: int, run: "AgentLoop.LoopRun") -> dict[str, Any]:
        """读一次"等我消费"的唤醒标记（并消费掉）—— D-53 的消费端。

        三态（这一段是 D-53 明确要求的）：
        - 读到了、有唤醒 ⇒ `consumed` 非空 ⇒ 这一步是监控回合；
        - 读到了、没有唤醒 ⇒ `consumed` 空 ⇒ "还没到"，不是"查过了没问题"；
        - 读不成 ⇒ `checked=False` + `reason` 进 `run.notes`（未知不许折成"没有"）。
        """
        root = self._clock_root()
        if not root or not str(self.my_task_id or ""):
            return {"checked": False, "consumed": [], "count": 0,
                    "reason": "没有工作区根或台账号 ⇒ 这个读口读不到（不是「没有唤醒」）"}
        got = pending_clock_wakes(root, task_id=self.my_task_id)
        if not got.get("checked"):
            run.notes.append(f"唤醒标记没读成（{got.get('reason')}）⇒ 这一格是 unknown，"
                             "不是「没有唤醒」")
            return got
        if not got.get("events"):
            return {"checked": True, "consumed": [], "count": 0, "reason": ""}
        consumed = consume_clock_wakes(root, got["events"])
        for p in consumed.get("problems") or ():
            run.notes.append(p)
        events = list(consumed.get("consumed") or ())
        if events:
            run.wakes += len(events)
            run.wake_ids.extend(str(e.get("wake_id") or "") for e in events)
            run.wake_events.extend(dict(e) for e in events)
            # ---- 父代理把交差的子代理记为静默（业主 2026-10-27 第四条，父侧那一半）
            #
            # 一条唤醒里带着 `wait_for=task:<子>` ⇒ 那条计时器等的是某个子代理；它这次
            # 回来是因为"孩子收口/说话了"。若孩子是交差走的，交差账上已经有它那一行
            # （子代理自己落的，`clock.record_handoff`），这里补"谁接收了它"并把编号
            # 记进这一趟的读数（`run.silent_children`，父自己的读数 +1）。
            for event in events:
                self._note_child_handoff(event, run=run)
            SS.append(self.session_root, {
                "kind": "agent_wake", "role": self.role, "task_id": str(self.my_task_id or ""),
                "step": int(step), "wake_ids": [str(e.get("wake_id") or "") for e in events],
                "reasons": [str(e.get("reason") or "") for e in events],
                # 这一格是时钟侧既有的取值（`_knock_lifeline` 打的是 `"inbox"`，"inbox"
                # 就是"有未读来信"那条路）。摊到事件上是因为唤醒标记被消费之后就没了
                # —— 事后只能从这一格复算出"这一次是被来信叫醒的，不是轮查"。
                "triggered_by": [str(e.get("triggered_by") or "") for e in events],
                "mailbox_item_ids": [str(e.get("mailbox_item_id") or "") for e in events],
                "checked": bool(consumed.get("checked")),
                # 读模型只放行 `payload`：这一拍被谁叫醒、等谁、等了多久、为什么。
                "payload": _wake_event_payload(events),
            }, sid=self.sid)
        return {"checked": bool(consumed.get("checked")), "consumed": events,
                "count": len(events), "reason": str(consumed.get("reason") or "")}

    def _note_child_handoff(self, event: Mapping[str, Any],
                            *, run: "AgentLoop.LoopRun") -> str:
        """父侧：这条唤醒是不是"某个子代理交差了"？是就记下来并返回那个编号。

        判据只有一条（`wait_for` 解析成 `task:<子>`）：那正是 `conductor.arm_child_waiter`
        派活时自动起的那条计时器的写法 —— 于是"收到子代理交差"这件事在盘上有唯一的
        入口，不靠解消息文本猜。返回空串 = 这条唤醒不关交差的事。
        """
        wait_for = str(event.get("wait_for") or "")
        if not wait_for:
            return ""
        try:
            kind, ref = CLK.parse_wait_for(wait_for)
        except CLK.ClockError:
            return ""
        if kind != "task":
            return ""
        root = self._clock_root()
        if not root:
            return ""
        try:
            got = CLK.mark_handoff_seen(root, task_id=ref,
                                        by_task_id=str(self.my_task_id or ""))
        except Exception as exc:  # noqa: BLE001 - 读数坏了不许拦住唤醒消费
            run.notes.append(f"交差记账没成（{type(exc).__name__}: {exc}）")
            return ""
        if not got.get("checked"):
            run.notes.append(f"交差账读不成：{got.get('reason') or '没查成'}")
            return ""
        if not got.get("found"):
            return ""
        if ref not in run.silent_children:
            run.silent_children.append(ref)
        run.notes.append(
            f"子代理 {ref} 交差了 ⇒ 记为静默（交差编号 "
            f"{str((got.get('row') or {}).get('handoff_id') or '（没记）')}；"
            f"本趟收到 {len(run.silent_children)} 个子代理的交差）")
        # ---- 收工交付时自动问询父代理"要不要销号它"（业主 2026-10-26 第三条裁定）
        #
        # 业主逐字：「M 以及其它父代理都没有销号无用的静默子代理的意识，这个可以在
        # 子代理收工交付时系统自动问询是否销号」。
        #
        # 为什么挂在这一处：这里正是父代理把交差的子代理"记为静默"的那一刻（交差账
        # 上有它那一行），于是"它已静默"这句话有盘上证据 —— 问询读的就是那份三态，
        # 不是照手交差就开一张单子。只问一次（`first`）：同一条唤醒被重复消费时不再
        # 往板上堆第二张单子（`open_retire_question` 那边还有 input_key 的幂等）。
        #
        # 只问不销：本处一个字节都不碰名册，`conductor.retire_child` 仍是唯一入口，
        # 而且它自己那道"只对静默生效"的闸一个字没改。
        if ref not in run.silent_children_asked:
            run.silent_children_asked.append(ref)
            ask = self._ask_retire_silent_child(ref)
            if ask.get("opened"):
                run.notes.append(
                    f"销号问询已落在名下（板项 {ask.get('item_id')}）："
                    f"子代理 {ref} 已静默 —— 要不要销号由父这一步决定"
                    "（不销也行，它会在名册上一直挂着）")
            elif str(ask.get("why") or ""):
                run.notes.append(f"销号问询没落成：{ask['why']}")
        return ref

    def _ask_retire_silent_child(self, ref: str) -> dict[str, Any]:
        """"要不要销号这个已静默的子代理"那一条问询的挂载点（业主 2026-10-26）。

        判定与落盘都在 `Conductor.open_retire_question`（它先读三态，只有真的静默
        才开这一条）；这一层只做"这一趟有没有地方落它"与"落不成的如实回报"。

        三态：没有 conductor / 没有台账号 ⇒ `checked=False` + 理由（不是"问过了"）；
        conductor 上没有那一格（老装配）⇒ 同样如实说；开成功 ⇒ `opened=True` 与板项编号。
        """
        blank: dict[str, Any] = {"checked": False, "opened": False, "item_id": "",
                                 "silent": False, "why": "", "reason": ""}
        cond = self.conductor
        mine = str(self.my_task_id or "")
        if cond is None or not mine:
            blank["why"] = ("这一趟没有 conductor 或台账号 ⇒ 没有地方落这条问询"
                            "（不是「问过了」）")
            return blank
        look = getattr(cond, "open_retire_question", None)
        if not callable(look):
            blank["why"] = "conductor 没有 open_retire_question（这一格没接上）"
            return blank
        try:
            got = look(parent_task_id=mine, child_task_id=str(ref),
                       parent_role=str(self.role or ""))
        except Exception as exc:  # noqa: BLE001 —— 问询没开成不许带走唤醒消费
            blank["why"] = f"问询没开成（{type(exc).__name__}: {exc}）"
            return blank
        if not isinstance(got, Mapping):
            blank["why"] = "问询的读数不是对象（这一格没接上）"
            return blank
        return dict(got)

    def _tree_reading(self) -> str:
        """这一支的最新树形读数（谁在飞 / 谁排队 / 谁交差 / 谁失败）—— 现读，三态。

        D-53 的监控回合必须带这一格：没有它，"叫醒它看看全树"就只是叫醒它，
        它还得自己再发一条 `conductor.watch` 才知道看什么（而监控回合的步数也是钱）。
        读不成 ⇒ 带括号的说明，绝不是"这一支一个子代理都没有"。
        """
        cond = self.conductor
        if cond is None:
            return ("（读不到树形读数：这一趟没有 conductor 句柄 ⇒ 这是「没查成」，"
                    "不是「这一支没有子代理」）")
        look = getattr(cond, "tree", None)
        if not callable(look):
            return "（读不到树形读数：这个 conductor 没有 `tree` ⇒ 不是「没有子代理」）"
        try:
            rows = list(look(str(self.my_task_id or "") or None)) if self.my_task_id else list(look())
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            return (f"（树形读数没读成：{type(exc).__name__}: {exc} ⇒ "
                    "不是「名下没有在飞的子代理」）")
        if not rows:
            return ("（台账里读不到这一支的任何行 —— 这是「读不到」，"
                    "不是「这一支没有任何代理」）")
        label = {"running": "在飞", "pending": "排队", "done": "已交差",
                 "failed": "失败", "cancelled": "已取消"}
        lines: list[str] = []
        for r in rows[:40]:
            status = str(r.get("status") or "")
            lines.append(f"- {'  ' * max(0, int(r.get('level') or 0))}"
                         f"[{r.get('task_id')}] {r.get('role')}·{status}"
                         f"（{label.get(status, '未知')}；名下未消 {int(r.get('items') or 0)} 项）")
        if len(rows) > 40:
            lines.append(f"- （还有 {len(rows) - 40} 行没渲染）")
        return "\n".join(lines)

    def _open_item_rows(self) -> dict[str, Any]:
        """板上挂在我名下、还没消的项（判"这一拍有没有要它干活的投递"的唯一读口）。

        为什么单独读一次而不复用 `mailbox_digest`：那一份只回"这一拍新到的"
        （`item_state == "queued"` 且这一趟没渲染过），而真机上叫醒 G7 的那条指导
        （`t-000560`）在上一拍的 `step_tail` 里就已经投过、状态是 `seen` ——
        按"新到的"读会读不到它，于是那一格会恒判成监控回合（缺陷原样保留）。
        只在"这一回合真的有唤醒"时读它（`_deliver_mailbox` 那一支），所以
        每一步多读一次台账这件事只发生在唤醒回合上。

        三态：没有 conductor / 没有台账号 / 读失败 ⇒ `checked=False` 并给理由，
        不许折成"板上没有要它干活的投递"。
        """
        if self.conductor is None:
            return {"checked": False, "rows": [], "reason": "没有 conductor 句柄"}
        if not str(self.my_task_id or ""):
            return {"checked": False, "rows": [], "reason": "这一趟还没有台账号"}
        look = getattr(self.conductor, "open_items_of", None)
        if not callable(look):
            return {"checked": False, "rows": [],
                    "reason": "这个 conductor 没有 `open_items_of`"}
        try:
            rows = [dict(r) for r in look(str(self.my_task_id))]
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            return {"checked": False, "rows": [],
                    "reason": f"{type(exc).__name__}: {exc}"}
        return {"checked": True, "rows": rows, "reason": ""}

    def _monitor_block(self, *, wakes: Mapping[str, Any], step: int,
                       items: Sequence[Mapping[str, Any]] = (),
                       rows: Sequence[Mapping[str, Any]] = (),
                       rows_checked: bool = True) -> str:
        """监控回合那一段（树形读数 + 触发原因 + 出口限定）。不是监控回合 ⇒ 空串。

        两个入口：① 本文件在回合边界读到唤醒（`_take_wakes` 有消费）；② 调用方
        （`autonomy` 的轮边界）把这一趟标记成监控回合（`self.monitor_of` 非空）。

        但"被唤醒"只是"这一回合有唤醒"这个读数，不是回合类型的判据
        （2026-12-14 真机 `my-research-4`：M 的一条指导投递叫醒 G7，G7 那一回合被
        开成监控回合，正在写的论文四件交付全被拒）。类型由
        `workdemand.monitor_turn_verdict` 判：投给我的那一批里有一条要它干活
        （`expects=work` / `kind=message` / `input_key=relay@`）⇒ 这是执行回合，
        这一段不出现、出口也不收窄；只有纯通报（到点 / 轮查 / 保活 / 回执）才收窄。

        FC-27：业主已批准（"修到产出论文"）；noai_gate 仍报 required_approvals=2，
        本次只满足 1/2（业主 1 名）。
        """
        verdict = WD.monitor_turn_verdict(
            wakes=wakes.get("consumed") or (), monitor_of=self.monitor_of,
            rows=rows, items=items, step=step, rows_checked=rows_checked)
        self._monitor_verdict = dict(verdict)
        if not verdict.get("woke") or not verdict.get("monitor"):
            return ""
        wake_ids = [str(e.get("wake_id") or "") for e in (wakes.get("consumed") or ())]
        reasons = [str(e.get("reason") or "") for e in (wakes.get("consumed") or ())]
        why = "；".join(x for x in reasons if x) or str(self.monitor_of or "") or \
            "收件箱里有没投递的留言"
        lines = ["【监控回合】这一回合是被唤醒开起来的（不是新派的研究方向）。",
                 f"触发原因：{why}"]
        for e in (wakes.get("consumed") or ()):
            lines.append(f"- 唤醒 {e.get('wake_id')}：{e.get('reason')}"
                         f"（到点 {e.get('due_at') or '未记录'}；"
                         f"对应板项 {e.get('mailbox_item_id') or '（没有）'}）")
        if wake_ids:
            lines.append(f"- 唤醒编号：{', '.join(wake_ids)}")
        lines += ["", "这一支的最新树形读数（现读，不是开场那一刻的快照）：",
                  self._tree_reading(), "",
                  monitor_exit_text(self.role),
                  "其它动作会被框架拒（`monitor_turn_restricted`）。"
                  f"（本回合 = 第 {step + 1} 步。）"]
        return "\n".join(lines)

    # ---------------------------------------------------------- 子代理返场（D-64）
    def _register_child_handle(self, handle: Any, *, kind: str, calls: Sequence[Any],
                               step: int = -1) -> dict[str, Any]:
        """把一个派活句柄挂在循环上（返场点从这里读）。返回那一笔挂账。

        ## 登记时机（"派出去就登记，落定了就摘掉"）

        派活那一步会先登记再等一小段：这样等待期间到达的时钟唤醒能把它打断
        （D-53 的监控回合不该被一个 180 秒的等待压住），而"等到了"的那些
        在下面被取走、摘掉 —— 于是"孩子很快回来"那条路上的行为与改前逐字相同
        （结果照旧写进派活那一步的返回值，一个句柄都不会留下）。
        """
        wait_any = getattr(handle, "wait_any", None)
        if kind != "summon_many" and not callable(wait_any):
            wait_any = getattr(handle, "wait", None)
        rec = {
            "kind": str(kind), "handle": handle, "calls": list(calls),
            "step": int(step), "wait": wait_any, "taken": False,
        }
        self._child_handles.append(rec)
        return rec

    def _forget_child_handle(self, rec: Mapping[str, Any]) -> None:
        """把一笔挂账摘掉（派活那一步已经把它的结果写进返回值了）。"""
        self._child_handles = [r for r in self._child_handles if r is not rec]

    def _children_running(self) -> list[str]:
        """还在跑的编号（全部挂着的句柄合起来，按登记顺序）。"""
        out: list[str] = []
        for rec in list(self._child_handles):
            handle = rec.get("handle")
            if handle is None:
                continue
            if rec["kind"] == "summon_many":
                out.extend(str(x) for x in (handle.running() or ()) if x)
            else:
                tid = getattr(handle, "task_id", None)
                if tid and not handle.done():
                    out.append(str(tid))
        return out

    def _take_child_results(self, rec: Mapping[str, Any]) -> list[Any]:
        """取走这一笔"新回来的"结果（每一条只投一次）。"""
        handle = rec.get("handle")
        if handle is None:
            # 这一笔本来就没有句柄（不是在"取"这一刻丢了）：没有东西可投，空是准数，
            # 不是把"没取"折叠成"没有结果"。真取坏的那一档在下面 `taken` 那两支里。
            return []
        if rec["kind"] == "summon_many":
            take = getattr(handle, "take_settled", None)
            return list(take() or ()) if callable(take) else []
        if rec.get("taken") or not handle.done():
            return []
        rec["taken"] = True            # type: ignore[index]
        return [handle.result()]

    def _child_settled_text(self, rows: Sequence[Any]) -> str:
        """把回来的那几条渲染成一段给人读的增量（与阻塞版里的字段同名）。"""
        lines: list[str] = []
        for r in rows:
            head = (f"- [{getattr(r, 'task_id', '') or '（没编号）'}] "
                    f"{getattr(r, 'role', '')} 结局 "
                    f"{getattr(r, 'status', '')}/{getattr(r, 'outcome', None) or '-'}")
            reason = str(getattr(r, "refusal_reason", None) or "")
            if reason:
                head += f"（拒绝理由 {reason}）"
            detail = _clip(getattr(r, "detail", "") or getattr(r, "error", "") or "", 200)
            lines.append(f"{head}：{detail}" if detail else head)
            payload = getattr(r, "payload", None)
            if isinstance(payload, Mapping):
                path = str(payload.get("llm_run_path") or "")
                if path:
                    lines.append(f"  它的完整记录：{path}；它的结论："
                                 f"{_clip(payload.get('final') or '（没留下结论）', 300)}")
        return "\n".join(lines)

    def _should_wait_for_children(self, *, back: Mapping[str, Any],
                                  consumed_wake: bool) -> bool:
        """这一拍等不等子 —— 只喂返场判据（`_return_reading`）的同一个结论，别的条件一个不加。

        ## 为什么它必须单独一处（Q33，2026-10-26）

        改前 `wait` 只有一条条件（"这一拍没消费到唤醒"），于是"派活之后欠模型一拍"
        与"这一拍先等子"是两句话：欠返场的那一拍照旧先等满 `child_return_wait_sec`
        （缺省 300 秒）才问模型 —— 业主口径的"派完立刻给一个回合"实际是"派完最多等
        5 分钟再问"。

        现在这条表达式只喂进一个判据的结论：`back["owed"]`（`_return_reading` 给的
        "这一拍欠模型一个回合"）。欠 ⇒ 不等子（那一拍先把模型叫起来，让它看到
        "活派出去了、还在跑"）；不欠 ⇒ 照旧等 —— `CHILD_RETURN_WAIT_SEC` 是"等子
        回话"的正常成本，一个字没取消。

        另外两条不是新判据，是把既有的两格待接口径搬到这里：
        - 这一拍消费到了唤醒 ⇒ 那段话已经进上下文，本来就不等（改前就在这一处）；
        - 返场判据读不成（`checked=False`）⇒ 照常问模型（`_park_gate` 的同一口径：
          不把"没查成"当成"没在等"），于是这一拍也不该先白睡掉 300 秒。

        "每批只返场一次"没有变：判据给过之后 `owed` 就是 False（`beat_given` 从
        `run.steps` 读"那次派活已经不是最后一步"），下一拍起照旧等。
        """
        if consumed_wake:
            return False
        if not bool(back.get("checked", True)):
            return False
        return not bool(back.get("owed"))

    def _children_round_trip(self, *, step: int, run: "AgentLoop.LoopRun",
                             wait: bool, skip_reason: str = "") -> dict[str, Any]:
        """返场点：把已经回来的孩子取走、渲染成一段增量；还没回来的等一小段。

        ## 为什么它挂在 `_deliver_mailbox` 上（而不是另开一个投递点）

        D-52 已经把"每一次 `ask_step` 之前投一次增量"这件事收敛到那一个点上，
        D-64 的回灌必须走同一条：孩子回来的结果与板项、留言一样，都是"这一步
        才到的事实"，混进同一条 user 消息才不会出现"两条增量、两种去重"。

        ## 等待语义（不是忙等，也不是不等待）

        `wait=True` 时最多等 `child_return_wait_sec` 秒，但只要有孩子落定、
        或者时钟唤醒到点，就立刻返场（那是生产性的回合）。等待本身走句柄的
        条件变量（`WaveHandle.wait_any` / `SummonHandle.wait`），不是空转。

        ## 返场那一拍不等子（Q33，2026-10-26）

        `wait` 由 `_should_wait_for_children` 给，而那一位唯一的输入是返场判据
        （`_return_reading`）的结论：这一拍欠模型一个回合 ⇒ 不等子，直接把模型叫起来，
        让它看到"活派出去了、还在跑"。`skip_reason` 只在这一拍没等时进读数
        （`return` = 为了返场没等，`wake` = 被叫醒的那一拍本来就不等）——
        于是"这一拍等了 N 秒"与"这一拍为了返场没等"落在同一个格子里，分得开。
        """
        running_before = self._children_running()
        waited = {"reason": str(skip_reason or "none"), "waited_sec": 0.0}
        if wait and running_before:
            waited = self._wait_for_children(timeout=float(self.child_return_wait_sec))
        settled: list[Any] = []
        still: list[str] = []
        for rec in list(self._child_handles):
            settled.extend(self._take_child_results(rec))
            handle = rec.get("handle")
            if rec["kind"] == "summon_many":
                still.extend(str(x) for x in (getattr(handle, "running", lambda: [])() or ())
                             if x)
            else:
                tid = getattr(handle, "task_id", None)
                if tid and not handle.done():
                    still.append(str(tid))
        # 全部落定的那些从挂账上摘掉（下一回合不再看它）
        self._child_handles = [r for r in self._child_handles
                               if not _child_record_done(r)]
        text = ""
        if settled:
            text = ("【子代理返场】你派出去的那些活回来了几条（这不是新消息，是你自己的"
                    "子代理交差）：\n" + self._child_settled_text(settled))
        if still:
            text = (text + "\n\n" if text else "") + (
                f"【子代理还在跑】名下还有 {len(still)} 项没回来："
                f"{'、'.join(still)}。它们回来之后会在下一次返场时投到这里。"
                "这段时间你仍拿得到回合：可以 `conductor.watch` 看全树、`conductor.guide` "
                "给指导、补派新活，或者把手上别的事推进；收工（final）会被拒到它们回齐"
                "（可抢占不等于不等孩子）。")
        return {"text": text, "settled": settled, "running": still,
                "checked": True, "wait": waited}

    def _wait_for_children(self, *, timeout: float) -> dict[str, Any]:
        """等"全部回来 / 时钟唤醒到点 / 到点"。返回读数（`reason` 说清是哪一种）。

        ## 一个坑：`wait_any` 不是"全部落定"

        句柄那两档的等待语义不同：`WaveHandle.wait_any()` 是"又有东西落定"
        （可抢占的语义），`SummonHandle.wait()` 是"这一个落定"。两种情况都可能
        "还有别人在跑"，所以这里只把它当作"带早醒的睡"，不把它当成
        "全回来了"—— 每一轮都回到 `_children_running()` 重新判。
        改前的写法（`wait(...) is True ⇒ settled`）会让"2 个孩子里回来 1 个"
        读成"全回来了"，于是派活那一步把另一个还在跑的孩子记成终局。

        每 0.5 秒看一眼唤醒标记（它是文件，读一次很便宜）：这样 D-53 的
        "每 10 分钟看一次全树"不会因为父代理正卡在等孩子里而晚到整整一个切片。
        """
        began = time.monotonic()
        deadline = began + max(0.0, float(timeout))
        while True:
            if not self._children_running():
                return {"reason": "settled", "waited_sec": time.monotonic() - began}
            if self._wake_pending():
                return {"reason": "wake", "waited_sec": time.monotonic() - began}
            left = deadline - time.monotonic()
            if left <= 0:
                return {"reason": "slice", "waited_sec": time.monotonic() - began}
            for rec in list(self._child_handles):
                wait = rec.get("wait")
                if not callable(wait):
                    continue
                try:
                    wait(min(left, 0.5))
                except Exception:  # noqa: BLE001 - 等坏了不许把返场点一起带走
                    continue

    def _wake_pending(self) -> bool:
        """有没有到点的唤醒（读不成 ⇒ 当作没有；下一次会重新读）。"""
        try:
            from . import clock as CLK

            got = CLK.pending_wakes(self.session_root, task_id=str(self.my_task_id or ""))
        except Exception:  # noqa: BLE001 - 见 docstring
            return False
        return bool(int(got.get("count") or 0)) if isinstance(got, Mapping) else False

    def _children_hold(self) -> str:
        """收工门（D-64 与 D-68 的接缝）：还有孩子在跑 ⇒ 不许收口。

        返回拒信（空串 = 放行）。业主口径的机器形态：「final 仍要求整棵树销号」——
        于是"可抢占"不许变成"不等子就收口"。这一道闸只认我自己派出去、还没回来
        的那些（台账里别人的行不在我的判断范围内：那是 D-68 那一条收工门的事）。
        两道门各管一件事，顺序上这一道先响（它更具体：点名到编号）。

        2026-10-26 补：拒信里带一格停滞读数（"其中 M 个已停滞超过 N 分钟"）。
        理由与 D-68 那道门同一句：结不了项的那一半正是这些"显示在飞、实际没动静"
        的活，父要知道自己是该"再等一次返场"还是"该处置它"。停滞不改判据 ——
        这一道门的放行条件一个字没动。
        """
        running = self._children_running()
        if not running:
            return ""
        return (f"收工被拒（children_running）：你名下还有 {len(running)} 项派出去的活"
                f"没回来（{'、'.join(running)}）"
                + self._stalled_children_note(running)
                + "。可抢占不等于不等孩子 —— 它们回来之后"
                "结果会在下一次返场时投给你。现在可以：`conductor.watch` 看它们到哪一步、"
                "`conductor.guide` 给它们一句指导、补派新活，或者先推进手上别的事；"
                "它们回齐了再 final。")

    def _stalled_children_note(self, tids: Sequence[str]) -> str:
        """这一批在飞的子里有几个已停滞（结项拒信里那一格）；读不成也如实说。

        口径只有一处（`Conductor.activity_snapshot` 的 `stalled` 那一格，判定在
        `conductor.agent_state`）：这一层只挑出"在这批编号里"的那几个，不另判一遍。

        三态：没有 conductor / 没有 `activity_snapshot` ⇒ 空串（这一趟本来就没有
        可读的台账）；读不成 ⇒ 一句带括号的说明（不是"没有停滞的子"）。
        """
        cond = self.conductor
        look = getattr(cond, "activity_snapshot", None) if cond is not None else None
        if not callable(look):
            return ""
        try:
            snap = dict(look())
        except Exception as exc:  # noqa: BLE001 —— 读不成不许折成"没有停滞"
            return f"（停滞读数没读成：{type(exc).__name__}: {exc} ⇒ 不是「没有停滞的子」）"
        if not snap.get("checked"):
            return (f"（停滞读数没读成：{str(snap.get('reason') or '没查成')} ⇒ "
                    "不是「没有停滞的子」）")
        by_task = dict(snap.get("by_task") or {})
        stalled = [str(t) for t in tids if (by_task.get(str(t)) or {}).get("stalled")]
        from .conductor import STALLED_AFTER_SEC as _STALLED   # 惰性：避免模块级循环导入
        mins = int(_STALLED // 60)
        if not stalled:
            return f"；其中 0 个已停滞（阈值 {mins} 分钟）"
        return (f"；其中 {len(stalled)} 个已停滞超过 {mins} 分钟"
                f"（{'、'.join(stalled[:6])}）"
                " —— 停滞不等于静默：它们仍要等交差才能销号")

    def _cancel_children_at_exit(self, tids: Sequence[str]) -> dict[str, Any]:
        """退场受控处置：给还在跑的子切那一支的取消信号（不是全局取消）。

        为什么不是 `conductor.cancel()`：那是全局信号，会把父自己与别的支一起停掉
        （`temp/fmc/REPORT.md` R1 的教训）。这里只切 `scope_task_id=<子号>` 那一支：
        `CancelToken.cancel_scope` 的默认判据是"台账号恰好等于子树根"，而子循环的
        `my_task_id` 就是那个号 ⇒ 它下一次步进判停时命中。

        返回 `{checked, requested, skipped, reason}`：
        - `checked=False` ⇒ 没有可用的取消信号，子线程没有被处置（读数必须这么说，
          不许折成"已经取消了"）；
        - `requested` 是切成功的子号；`skipped` 是逐条理由（子号 + 为什么没切）。
        """
        out: dict[str, Any] = {"checked": True, "requested": [], "skipped": [],
                               "reason": ""}
        want = [str(t) for t in tids if str(t)]
        tok = self.token
        cancel_scope = getattr(tok, "cancel_scope", None)
        if not callable(cancel_scope):
            out["checked"] = False
            out["reason"] = ("这一趟没有可用的取消信号（token.cancel_scope 未接线）⇒ "
                             "在跑的子没有被处置：只写台账，不停执行")
            return out
        for tid in want:
            try:
                cancel_scope(tid, "user",
                             detail=("父代理退场：这一趟不再需要它的产出，"
                                     "退场结算按受控处置结束它"),
                             by="parent_exit")
            except Exception as exc:  # noqa: BLE001 —— 一条切不成不许带走其余几条
                out["skipped"].append(f"{tid}：切取消信号失败（{type(exc).__name__}: {exc}）")
                continue
            out["requested"].append(tid)
        if not out["requested"] and out["skipped"]:
            out["reason"] = "；".join(out["skipped"])
        return out

    def _write_children_cut_off(self, tids: Sequence[str], *, run: "AgentLoop.LoopRun",
                                waited_sec: float = 0.0) -> dict[str, Any]:
        """把"父退场时还在跑的那几个子"结算成 `cut_off_by_parent`（唯一写字那一步）。

        为什么它是单独一步（而不是并进 `_settle_children_at_exit`）：反真空要能把它整步
        打桩掉，而"打桩掉之后子行没有标记、父行也不点名"必须同时成立（判据 e）。
        于是"哪些编号真的被结算了"由它的返回值决定，`run.cut_off_children` 也只从它取。

        档位不在这里判：`status` / `outcome` / 那一格标记由
        `schema.child_ending(cut_off=True)` 一处给（D22 的"三档同一个判定点"）。
        这一处只做三件只有它能做的事：
          1. 逐条写终态 —— `conductor.finish` 是幂等的（先到先得），子线程晚到的自己那一笔
             会被幂等分支挡住，于是"被掐断"不会被子后来的交付改写；
          2. 分三档报读数：写成了 / 台账里已经是别人的终态（不动它）/ 没写成（留原因）；
          3. 交出写成的那几个编号（父行点名与判据 b 读的就是它）。

        返回 `{written, already_terminal, problems}`；任何一档都不许静默丢。
        """
        out: dict[str, Any] = {"written": [], "already_terminal": [], "problems": []}
        cond = self.conductor
        if cond is None:
            out["problems"].append(
                "退场结算没做：这一趟没有 conductor（子行的终态没人写，它们会留在 running）")
            return out
        ending = S.child_ending(cut_off=True)
        detail = (f"父代理退场时它还在跑（已经又等了 {float(waited_sec):.1f}s）⇒ 这一行由"
                  "父的退场结算写成终态：结果未知，不是 ok（它的产出没有并入父这一趟）")
        # 花销必须从账本抄回这一行（与 `finish_top_level_run` 同一条纪律）：`tasks.tokens/usd`
        # 由 `usage_ledger` 派生，写 0 而账本里有数 ⇒ `verify_all` 报
        # `usage_task_total_mismatch`（"两处对同一次召唤给出不同数字"）。抄不回来就留 0 并
        # 记一条 note —— 抄账是旁路，不许把"结算"这一步带走。
        meter = getattr(cond, "meter", None)
        # 账本只读一次：花销与调用数都从这一份现算（与 `tasks.tokens/usd` 同源）。
        # 读不成 ⇒ 空表 + 一条问题（抄账是旁路，不许把结算带走）。
        _ledger: list[dict[str, Any]] = []
        try:
            if getattr(cond, "store", None) is not None:
                _ledger = [dict(r) for r in cond.store.rows("usage_ledger")]
        except Exception as exc:  # noqa: BLE001 —— 抄不到就记 0 / None 的理由见下
            out["problems"].append(
                f"账本没读成（{type(exc).__name__}: {exc}）⇒ 退场结算的 tokens/usd 记 0")
        for tid in [str(t) for t in tids if str(t)]:
            _mine = [r for r in _ledger if str(r.get("task_id") or "") == tid]
            tokens = sum(int(r.get("tokens_total") or 0) for r in _mine)
            usd = round(sum(float(r.get("usd") or 0.0) for r in _mine), 6)
            if meter is not None:
                try:
                    tokens = int(meter.tokens_for(tid))
                    usd = float(meter.usd_for(tid))
                except Exception as exc:  # noqa: BLE001 —— 抄不回来见上面那段
                    out["problems"].append(
                        f"{tid}：花销没抄回来（{type(exc).__name__}: {exc}）⇒ 这一行记 0")
            try:
                # 同号多趟：父的退场结算写的是"这个子当前那一趟"的终态。起点从台账行读；
                # 子若已经被同号续跑接替过，这一笔只收它自己那一趟（不会盖掉新趟）。
                _run_at = ""
                _look = getattr(cond, "_task", None)
                if callable(_look):
                    try:
                        _run_at = str((_look(tid) or {}).get("started_at") or "")
                    except Exception:  # noqa: BLE001 —— 读不到起点就退回老口径（不带走结算）
                        _run_at = ""
                res = cond.finish(tid, status=ending["status"], outcome=ending["outcome"],
                                  detail=detail, tokens=tokens, usd=usd,
                                  run_started_at=_run_at)
            except Exception as exc:  # noqa: BLE001 —— 一条写不成不许带走其余几条
                out["problems"].append(
                    f"{tid}：退场结算没写成（{type(exc).__name__}: {exc}）")
                continue
            got = str(getattr(res, "outcome", None) or "")
            if got == "cut_off_by_parent":
                out["written"].append(tid)
                # ---- R9FIX-D8：父的退场结算必须给子这一趟补一条 `agent_run_end` ----
                #
                # 现场（真机 lp-ball-9，V 的 t-000186/t-000191）：子线程被父的退场
                # 掐断，`tasks` 行由这里写成 `cut_off_by_parent`，但会话里只有
                # `agent_run_start`、没有 `agent_run_end` ⇒ `sessions.runs_in_session`
                # 的 `spend_usd` 是 `None`，两趟的 $0.615 在会话口径里没有主人。
                # 这里补的是"这一趟怎么结束的"那一条读数：花销从账本抄（与上面
                # `tasks.tokens/usd` 同源），`settled_by` 标明是父的退场结算写的。
                # 幂等：子线程若晚一步写出自己那条 end，读侧按 `task_id` 配对，
                # 先到的那条就是终态（`runs_in_session` 的既有口径），不会双计。
                SS.append(self.session_root, {
                    "kind": "agent_run_end", "role": str(getattr(res, "role", "") or ""),
                    "task_id": tid, "stop_reason": got,
                    "final": detail, "final_chars": len(detail),
                    "spend": {"calls": len(_mine), "usd": float(usd),
                              "unknown_usd_calls": 0},
                    "settled_by": "parent_exit", "synthetic": True,
                    "ts": S.now_iso(),
                }, sid=self.sid)
            else:
                # 幂等分支：这一行已经是终态（例如优雅停止那一支把它翻成了 block）。
                # 那是它自己的档 —— 不改写，也不并进"被掐断"（判据 d 守这一条）。
                out["already_terminal"].append(
                    f"{tid}（已是 {getattr(res, 'status', '') or '?'}/{got or '无 outcome'}）")
        # 写在"谁写谁记"那一处：`run.cut_off_children` 只有一个赋值点（就是这里），
        # 父行点名与判据 (b) 都读它 —— 于是"打桩掉这一步"时它保持空（判据 e 的机器形态）。
        run.cut_off_children = list(out["written"])
        return out

    def _settle_items_at_exit(self, *, run: "AgentLoop.LoopRun") -> None:
        """退场：把这一趟留下的写权占用释放掉（D2 治本，2026-12-13）。

        为什么必须在退场这一处：占用登记 `runs/manuscript-claims.json` 的键是
        实例级绝对编码，而"这一趟结束了"只有退场这一刻说得准 —— 收工门、收工对账、
        自动收尾都不在每个出口上经过，只有这里在每个 `break` 之后都经过。

        三态纪律：读不到实例码 ⇒ 不释放（不拿台账号兜底），但 `run.notes` 里要
        看得见"这一格没查成"；释放失败 ⇒ 同样如实写，不许把"没释放"折成"没有占用"。

        返回读数挂在会话事件 `agent_items` 的 `claims` 那一格（append-only，供
        事后复算"这一趟放开了哪些稿"）。
        """
        out: dict[str, Any] = {"checked": False, "released": [], "count": 0,
                               "rows": [], "why": "", "audit_problem": ""}
        transfer: dict[str, Any] = {"checked": False, "items": [],
                                    "transferred": [], "kept": [], "target": "",
                                    "target_kind": "", "message_item": "",
                                    "problems": [], "why": ""}
        if self.store is None or self.conductor is None:
            out["why"] = ("没有 store / conductor ⇒ 释放写权占用这一格没查成"
                          "（不是「没有占用」）")
            transfer["why"] = ("没有 store / conductor ⇒ 转交未消项这一格没查成"
                               "（不是「名下没有未消项」）")
            run.notes.append(f"退场释放写权占用没查成：{out['why']}")
            run.notes.append(f"退场转交未消项没查成：{transfer['why']}")
            return
        code = ""
        try:
            from . import identity as _ID
            from . import manuscriptids as _MID

            ident = _ID.absolute_identity(self.store, self.role,
                                          task_id=str(self.my_task_id or ""))
            code = str(ident.get("instance_code") or "")
            if not code:
                out["why"] = (str(ident.get("why") or "")
                              or "这一趟没有实例级绝对编码 ⇒ 不知道释放谁的占用")
            else:
                # 2026-12-13（业主「不许出现无主的稿」）：收工不释放成无主，先转交给
                # 同族活实例；确实没有同族活实例才标 orphaned 并开义务。释放只留给
                # 写入口回滚（`release_claims_for`），不是收工处置。
                out = dict(_MID.hand_over_claims_for(
                    getattr(self.store, "root", ""), instance_code=code,
                    task_id=str(self.my_task_id or ""), role=str(self.role),
                    store=self.store, conductor=self.conductor,
                    by=f"task_exit:{self.role}",
                    reason=(f"{self.role} {self.my_task_id} 收尾：写权占用转交同族活实例")))
        except Exception as exc:  # noqa: BLE001 —— 转交失败不许带走退场
            out.update(checked=False, why=f"{type(exc).__name__}: {exc}")
        if out.get("handed_over") or out.get("orphaned"):
            run.notes.append(
                f"退场转交写权占用：转交 {len(out.get('handed_over') or [])} 条、"
                f"无主 {len(out.get('orphaned') or [])} 条"
                f"（{'、'.join(str(x) for x in (out.get('handed_over') or []))}"
                + ("；无主已开义务" if out.get("orphaned") else "") + "）")
        elif not out.get("checked"):
            run.notes.append(f"退场转交写权占用没查成：{out.get('why') or '没给原因'}")
        if out.get("audit_problem"):
            run.notes.append(f"退场转交的审计台账没写成：{out['audit_problem']}")
        # ---- ③（2026-12-13）：名下未收口的 work 项转交出去 --------------------
        try:
            transfer = transfer_open_work_items(
                self.conductor, role=self.role, task_id=self.my_task_id,
                parent_task_id=str(self.parent_task_id or ""),
                instance_code=code)
        except Exception as exc:  # noqa: BLE001 —— 转交失败不许带走退场
            transfer = {"checked": False, "items": [], "transferred": [],
                        "kept": [], "target": "", "target_kind": "",
                        "message_item": "", "problems": [],
                        "why": f"{type(exc).__name__}: {exc}"}
        if transfer.get("transferred"):
            run.notes.append(
                f"退场转交未消项：{len(transfer['transferred'])} 项 → "
                f"{transfer.get('target')}（{transfer.get('target_kind')}）"
                + (f"；消息 {transfer['message_item']}" if transfer.get("message_item") else ""))
        if transfer.get("kept"):
            run.notes.append(
                "退场转交未消项：没转成的 " + "、".join(transfer["kept"]))
        if not transfer.get("checked"):
            run.notes.append(f"退场转交未消项没查成：{transfer.get('why') or '没给原因'}")
        run.notes.extend(f"退场转交：{p}" for p in (transfer.get("problems") or []))
        try:
            SS.append(self.session_root, {
                "kind": "agent_items", "role": self.role,
                "task_id": str(self.my_task_id or ""), "step": -1,
                "claims": dict(out), "transfer": dict(transfer),
                "why": "exit", "checked": bool(out.get("checked")),
            }, sid=self.sid)
        except Exception:  # noqa: BLE001 —— 事件写不成不改变已释放的登记
            pass

    def _settle_children_at_exit(self, *, run: "AgentLoop.LoopRun") -> None:
        """退场：还挂着的孩子最多再等 `child_exit_drain_sec` 秒，然后如实留痕。

        为什么不是无限等：一次收工（预算用完 / 叫停 / 协议连击）不许被一个后台
        handler 拖住；那些孩子是台账里真实的行 —— 改前这一句只写读数、一个字段都不落
        到子行上，于是"被父退场掐断"与"自己正常交付"在台账上长得一模一样（D22）。
        现在它做四件事，顺序不能换：
          0. 先受控处置（`_cancel_children_at_exit`：给在跑的子切那一支的取消信号，
             再最多等 `child_exit_cancel_sec` 让它收）—— 台先说"被掐断"、执行还在
             烧钱的形态必须断在写台账之前（2026-12-11 审计 §5-2）；
          1. 再结算（`_write_children_cut_off`：写子行的终态 + 标记）；
          2. 再留痕（`run.notes` 那一句点名到编号 + 受控处置的读数）；
          3. 最后落事件（`agent_children` 的 `why="exit"`，`settled` 那格写的是真被结算的）。
        `run.cut_off_children` 只从第 1 步的返回值取 —— 这样"打标记那一步被打桩掉"时，
        子行没有标记、父行也不点名（反真空的机器形态）。
        """
        running = self._children_running()
        if not running:
            self._child_handles = []
            return
        waited = 0.0
        if float(self.child_exit_drain_sec) > 0:
            got = self._wait_for_children(timeout=float(self.child_exit_drain_sec))
            waited = float(got.get("waited_sec") or 0.0)
        left = self._children_running()
        if not left:
            self._child_handles = []
            return
        # ---- 受控处置：先把还在跑的那几支切停，再写台账（顺序是判据的一部分）
        cancel = self._cancel_children_at_exit(left)
        cancel_waited = 0.0
        if cancel["requested"] and float(self.child_exit_cancel_sec) > 0:
            got = self._wait_for_children(timeout=float(self.child_exit_cancel_sec))
            cancel_waited = float(got.get("waited_sec") or 0.0)
        settled = self._write_children_cut_off(
            left, run=run, waited_sec=waited + cancel_waited)
        written = len(run.cut_off_children)
        note = (f"收工时还有 {len(left)} 项派出去的活没回来（{'、'.join(left)}）；"
                f"已经又等了 {waited:.1f}s，其中 {written} 项已由父的退场结算写成终态"
                f"（outcome=cut_off_by_parent、settled_at_parent_exit=True："
                "它们当时还在跑，结果未知 —— 不假装它们回来了）")
        if cancel["requested"]:
            note += (f"；退场前已给 {len(cancel['requested'])} 项切了取消信号"
                     f"（{'、'.join(cancel['requested'])}），又等了 {cancel_waited:.1f}s")
        if cancel["skipped"]:
            note += "；没有切成的：" + "、".join(cancel["skipped"])
        if not cancel["checked"]:
            note += f"；{cancel['reason']}"
        if settled["already_terminal"]:
            note += ("；另有 " + "、".join(settled["already_terminal"])
                     + " 已经在台账里落了别人的终态（那是它们自己的档，这一处不改写）")
        run.notes.append(note)
        run.notes.extend(f"退场结算：{p}" for p in settled["problems"])
        SS.append(self.session_root, {
            "kind": "agent_children", "role": self.role,
            "task_id": str(self.my_task_id or ""), "step": -1,
            "settled": list(run.cut_off_children), "running": list(left),
            "settled_at_parent_exit": list(run.cut_off_children),
            "kept": list(settled["already_terminal"]),
            "problems": list(settled["problems"]),
            "waited_sec": round(waited + cancel_waited, 3),
            "cancel_checked": bool(cancel["checked"]),
            "cancel_requested": list(cancel["requested"]),
            "cancel_skipped": list(cancel["skipped"]),
            "cancel_reason": str(cancel["reason"]),
            "why": "exit", "checked": True,
        }, sid=self.sid)

    def _deliver_mailbox(self, *, step: int, messages: list[dict[str, Any]],
                         run: "AgentLoop.LoopRun") -> dict[str, Any]:
        """信箱投递点：每一次 `ask_step` 之前投一次增量（本模块唯一的投递点）。

        三件事按顺序，缺一件都不算投递成功：

        1. 先推时钟（`_pump_clock`）—— 到点动作要在读信箱之前发生，否则这一趟
           读到的永远是"上一刻盘上的样子"（到点项刚写出来就漏掉一轮）；
        2. 读唤醒（`_take_wakes`）—— 有唤醒就把这一段变成监控回合（树形读数 + 出口限定）；
        3. 读信箱（`mailbox_digest`）—— 板项 + 留言，渲染成一段增量消息，
           追加成一条 user 消息（不是重渲染开卷），并落一条 `agent_mailbox` 事件。

        投递的承认（板项 `→ seen`、留言 `→ 已投递`）不在这里：它推迟到"模型真的
        被问过一次"之后（`run()` 里 `call.ok` 那一支）。为什么：这一步的提示词还没
        发出去，此刻承认送达就是把"没发出去"记成"读过了"。

        返回 `{text, item_ids, msg_ids, wake_ids, monitor, checked, children,
        problems}`：`run()` 把 id 并进待标记的那两个队列，并在成功调用
        之后落定。其中一格是返场读数：`children["wait"]` 说这一拍实际等没等
        ——`wait.reason == "return"` 就是"这一拍为了返场没等"。
        """
        self._pump_clock(step=step, when="turn", run=run)
        wakes = self._take_wakes(step=step, run=run)
        # 这一拍消费到的唤醒只读一次：`wake_ids` 两处产出同源（空投递那一支与最终返回），
        # 监控回合那一格也从同一份上滤。`_take_wakes` 的 `consumed` 逐条都是 Mapping。
        consumed = wakes.get("consumed") or ()
        wake_ids = [str(e.get("wake_id") or "") for e in consumed]
        # ---- 轮查那一拍不是监控回合：它的正文是 SOP，而 SOP 的第 ③ 步是
        # "结完这一轮才允许做别的（自由行动）"。2026-12-20 起 `MONITOR_TURN_TOOLS`
        # 也已放行 `conductor.patrol` / `conductor.patrol_verdict`（O7 15:13 真机
        # 在监控回合被拒后修的）；轮查唤醒仍不进监控档，正文由 `_patrol_wake_block`
        # 原样投进这一拍的增量（`clock.due_message`，一个字都不重拼）。
        # 同一拍里既有子代理唤醒又有轮查时，那一拍仍是监控回合（子代理那一条要的就是
        # "被叫醒只看全树"），轮查的正文照旧在增量里，SOP 从下一拍起可执行。
        patrol_block = self._patrol_wake_block(wakes)
        # 唤醒本身不是回合类型的判据（见 `workdemand` 的模块 docstring）：这一回合
        # 是不是监控回合，要等下面读完信箱、知道"投给我的那一批里有没有要我干活的"
        # 才判得出。轮查的唤醒不进监控档这一条不变（理由见上），这里只把它从判据的
        # 输入里摘掉；`monitor` 的落点因此挪到信箱投递之后（只有 `parts` 读它）。
        wake_list = [e for e in consumed
                     if isinstance(e, Mapping) and not CLK.is_patrol_timer(e)]
        # ---- 子代理返场：与板项 / 留言同一条投递点
        #
        # 位置在这一处的理由：唤醒已经消费完（有唤醒就是监控回合，不再等孩子，
        # 否则"被叫醒看全树"会先被一个 5 分钟的等待拖住），而信箱还没读
        # （孩子回来的结果与板项、留言拼成同一条增量，才有同一个去重面）。
        #
        # 等不等子不在这里判：`wait` 由 `_should_wait_for_children`
        # 给，而那一位只读返场判据（`_return_reading`）的结论 —— 这一拍欠模型一个
        # 回合就不等，直接问。判据给过之后照旧等，见那一处的 docstring。
        wakes_reading = self._wake_readings(wake_ids)
        back = self._return_reading(parked=self._park_reading(),
                                    wakes=wakes_reading, run=run)
        # 这一格只喂下面 `skip_reason` 那一支（不进任何读数：见本函数 docstring 末段）。
        return_beat = bool(back.get("owed"))
        wait = self._should_wait_for_children(back=back,
                                              consumed_wake=bool(wakes.get("consumed")))
        children = self._children_round_trip(
            step=step, run=run, wait=wait,
            skip_reason="" if wait else ("return" if return_beat else "wake"))
        # 返场那一格的三份读数（回来的 / 还在跑的 / 等没等）各取一次：SS 事件、
        # run.notes 与返回值三处读的是同一份，别让它们各 `.get` 一遍。
        settled = children.get("settled") or ()
        running = children.get("running") or ()
        wait_reading = children.get("wait") or {}
        if settled or running:
            SS.append(self.session_root, {
                "kind": "agent_children", "role": self.role,
                "task_id": str(self.my_task_id or ""), "step": int(step),
                "settled": [str(getattr(r, "task_id", "") or "") for r in settled],
                "settled_outcomes": [str(getattr(r, "outcome", None) or "") for r in settled],
                "running": [str(x) for x in running],
                "waited_sec": round(float(wait_reading.get("waited_sec") or 0.0), 3),
                "wait_reason": str(wait_reading.get("reason") or ""),
                "checked": True,
            }, sid=self.sid)
            run.notes.append(
                f"第 {step} 步返场：子代理回来 {len(settled)} 条，"
                f"还在跑 {len(running)} 条"
                + ("（这一拍为了返场没等子：返场判据给过之后才等）"
                   if str(wait_reading.get("reason") or "") == "return" else
                   f"（等待 {float(wait_reading.get('waited_sec') or 0):.1f}s，"
                   f"原因 {wait_reading.get('reason') or 'none'}）"))
        got = mailbox_digest(
            self.conductor, self.session_root, self.role,
            my_task_id=str(self.my_task_id or ""), sid=self.sid,
            parent_task_id=self.parent_task_id, parent_role=self.parent_role,
            rendered=sorted(self._mailbox_rendered),
            instance=str(loop_instance(self).get("instance") or ""))
        # 问题清单与 checked 一并取一次：这两格在「空投递那一支」与「最终返回」都读。
        problems = list(got.get("problems") or ())
        for p in problems:
            run.notes.append(str(p))
        # 「这一拍报过了」要立刻记账（R10FIX-D1）：下一拍 `mailbox_digest` 按同一份
        # 渲染集滤掉重复的读不成说明。它记在空投递那一支之前 —— 那一支也把
        # `problems` 记进 `run.notes` 了，漏记就会让同一句每一拍重来一次。
        self._mailbox_rendered.update(str(x) for x in (got.get("problem_ids") or ()))
        item_ids = [x for x in got.get("item_ids") or () if x]
        msg_ids = [x for x in got.get("msg_ids") or () if x]
        # 「最近被撤销」的键只进渲染集（这一格没有状态机可推进：被撤的行已经是 done）。
        revoked_ids = [x for x in got.get("revoked_ids") or () if x]
        # ---- 回合类型（2026-12-14 真机 `my-research-4` 的硬缺陷）：判据在 `workdemand`。
        #
        # 位置必须在读完信箱之后：这一格要问的是"投给我的那一批里有没有一条要我干活"，
        # 而那一批正是上面 `mailbox_digest` 刚读到的（外加板上刚投过、还没消的项 ——
        # 叫醒 G7 的那条指导上一拍就投过、状态已是 `seen`，只读"新到的"会漏掉它）。
        # 位置也只能在这里：`monitor` 只被下面的 `parts` 与 `_monitor_turn_step` 读。
        woke = bool(wake_list) or bool(str(self.monitor_of or ""))
        open_rows = self._open_item_rows() if woke else {
            "checked": True, "rows": [], "reason": ""}
        monitor = self._monitor_block(
            wakes={"consumed": wake_list}, step=step,
            items=got.get("items") or (),
            rows=open_rows.get("rows") or (),
            rows_checked=bool(open_rows.get("checked")))
        if woke and not monitor:
            verdict = self._monitor_verdict
            run.notes.append(
                f"第 {step} 步是被唤醒的，但落地的是要它干活的投递"
                f"（{verdict.get('demand') or '判据没给证据'}）⇒ 本回合是执行回合，"
                "出口不收窄（`monitor_turn_restricted` 不作用在这一步）"
                + ("" if verdict.get("checked", True) else
                   "；注意：板上未消项那一格没读成（checked=false），这一格判成"
                   "执行回合凭的是这一拍新投的那一批"))
        parts = [x for x in (monitor, patrol_block, str(children.get("text") or ""),
                             str(got.get("text") or "")) if x]
        checked = bool(got.get("checked"))
        if not parts:
            return {"text": "", "item_ids": [], "msg_ids": [], "revoked_ids": [],
                    "wake_ids": wake_ids,
                    "monitor": bool(monitor), "checked": checked,
                    "children": children,
                    "problems": problems}
        text = "\n\n".join(parts)
        messages.append(user_message(text))
        problem = record_mailbox_delivery(
            self.session_root, self.role, step=step, shape="turn", text=text,
            item_ids=item_ids, msg_ids=msg_ids, wake_ids=wake_ids,
            revoked_ids=revoked_ids,
            task_id=str(self.my_task_id or ""), sid=self.sid)
        if problem:
            run.notes.append(f"信箱投递事件没落成：{problem}")
        # 渲染集：这一趟已经把它念进过提示词了（与"承认送达"分开的一层，见字段说明）。
        self._mailbox_rendered.update(item_ids)
        self._mailbox_rendered.update(msg_ids)
        self._mailbox_rendered.update(revoked_ids)
        if monitor:
            self._monitor_turn_step = int(step)
            run.monitor_turns += 1
        return {"text": text, "item_ids": item_ids, "msg_ids": msg_ids,
                "revoked_ids": revoked_ids, "wake_ids": wake_ids, "monitor": bool(monitor),
                "checked": checked, "children": children,
                "problems": problems}

    # ---------------------------------------------------------- 挂机（回合调度的那一支）

    def _park_reading(self) -> dict[str, Any]:
        """本趟还挂在时钟上的 waiter（`clock.waiters` 的读侧，按台账号认）。

        三态：读不成 ⇒ `checked=False`（"没查成"不是"没有挂机"）。
        归属的判据与 `clock.observe_work` 同一处：等的是"本 task 那一条"（`task_id`
        相等）；拿不到台账号时退到角色（与 `pending_clock_wakes` 的两档过滤同源）。

        `waiters()` 的行是给读数用的（它不带 `task_id`），所以归属那一半读
        `TimerBook.get(timer_id)` 的原对象 —— 同一份簿记，不另算一份。
        """
        root = self._clock_root()
        if not root:
            return {"checked": False, "count": 0, "waiters": [], "timers": [],
                    "reason": "没有工作区根 ⇒ 挂机读数读不到（不是「没有挂机」）"}
        try:
            got = CLK.waiters(root)
            bucket = CLK.book(root)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有挂机"
            return {"checked": False, "count": 0, "waiters": [], "timers": [],
                    "reason": f"挂机读数读不成：{type(exc).__name__}: {exc}"}
        reading = CLK.now()
        rows: list[dict[str, Any]] = []
        timers: list[Any] = []
        for row in got.get("waiters") or ():
            if str(row.get("park_state") or "") != "parked":
                continue
            timer = bucket.get(str(row.get("timer_id") or ""))
            if timer is None or not self._is_my_waiter(timer):
                continue
            # 兜底计时器不是"它在等谁"（业主 2026-10-29：代理对它无感）：
            # 把它算进挂机，这一趟就会永远 park 在一条它根本不知道的表上。
            if CLK.is_lifeline(timer):
                continue
            rows.append(timer.row(reading))
            timers.append(timer)
        return {"checked": bool(got.get("checked", True)), "count": len(rows),
                "waiters": rows, "timers": timers,
                "reason": str(got.get("reason") or "")}

    def _is_my_waiter(self, timer: Any) -> bool:
        """这一条计时器等的是不是我。

        `Timer.is_park` 先过一遍：等时间的那一条不是挂机（`timer_start(after_sec=…)`
        只是"有目的的睡"，它的到点该开一个监控回合，不该把这一趟停住）。
        """
        if not bool(getattr(timer, "is_park", False)):
            return False
        mine = str(self.my_task_id or "")
        if mine:
            return str(getattr(timer, "task_id", "") or "") == mine
        role = str(self.role or "")
        return bool(role) and str(getattr(timer, "role", "") or "") == role

    def _wake_readings(self, wake_ids: Sequence[str]) -> dict[str, Any]:
        """这一拍消费到的唤醒各是哪一类：`park`（等谁）与 `timed`（等时间）。

        为什么必须分开：等时间的唤醒是监控回合的触发（D-53：到点看一眼全树），它本来
        就该开一个回合；而"等谁"的唤醒只是"挂机结束了"这一个事实 —— 它带来的那段话
        已经进了这一步的 `messages`，下一拍照常问就够，不必现在多花一次模型调用。

        分不出来的那几条一律按 `timed` 算（宁可多问一次，不许把该处理的事静默压掉）。
        """
        wanted = [str(w) for w in (wake_ids or ()) if w]
        out: dict[str, Any] = {"checked": True, "count": len(wanted),
                               "park": [], "timed": [], "reason": ""}
        if not wanted:
            return out
        root = self._clock_root()
        if not root:
            out.update(checked=False, timed=[{"wake_id": w, "wait_for": "", "woke_reason": ""}
                                             for w in wanted],
                       reason="没有工作区根 ⇒ 分不出唤醒是哪一类（按等时间处理）")
            return out
        try:
            known = {str(t.wake_id): t for t in CLK.book(root).all() if str(t.wake_id or "")}
        except Exception as exc:  # noqa: BLE001 —— 读不成按"等时间"处理（见 docstring）
            out.update(checked=False, timed=[{"wake_id": w, "wait_for": "",
                                              "woke_reason": ""} for w in wanted],
                       reason=f"计时器簿记读不成（{type(exc).__name__}: {exc}）⇒ 按等时间处理")
            return out
        for wake_id in wanted:
            timer = known.get(wake_id)
            rec = {"wake_id": wake_id,
                   "wait_for": str(getattr(timer, "wait_for", "") or ""),
                   "woke_reason": str(getattr(timer, "woke_reason", "") or ""),
                   "purpose": str(getattr(timer, "purpose", "") or "")}
            (out["park"] if rec["wait_for"] else out["timed"]).append(rec)
        return out

    def _park_purpose(self, rows: Sequence[Mapping[str, Any]]) -> str:
        """这一拍等待的目的（进主时钟的等待账；`note_wait` 要求非空）。"""
        bits: list[str] = []
        for row in rows[:3]:
            who = str(row.get("wait_for") or "")
            why = str(row.get("purpose") or "")
            bits.append(f"{who}（{why}）" if why else who)
        tail = "、".join(b for b in bits if b) or "（没有可读的等谁）"
        return f"挂机等 {tail}：睡到下一个到点或唤醒（不调模型、不落回合）"

    def _arm_patrol_timer(self) -> dict[str, Any]:
        """挂机这一下：把下一轮轮查计时器挂上（业主 2026-10-27 傍晚）。

        业主逐字：「20分钟计时 -> 时间到立刻进自动审阅工具 -> 审完后 M 自由行动 ->
        M 无事可做后启动轮查计时」。

        ## 挂点为什么在这里

        "无事可做"在今天的代码里只有一处判得出来：`_park_gate` —— 它的第 ①/④ 两支
        是唯一"这一拍真的不调模型、睡在时钟上"的地方（两者的共同落点是
        `_park_sleep_once`）。所以挂点在它们调 `_park_sleep_once` 之前：

        - 不在循环头挂：那里还分不清"手上有活"与"无事可做"，而第 ⑤ 支（有计时器但手上
          有活）按业主口径是"计时器不阻塞动作"，那一拍不该动计时器账；
        - 不是每一拍都挂：挂机的一拍可以短到 0.5 秒，不判重的话一分钟能挂出几十条；
        - 唯一的"恰好一条"判据与非 M 不挂都落在 `clock.start_patrol_timer` 一处
          （把规则写成代码的地方，判据也在那里断言），这一层只负责把读数带回
          `run.park["patrol"]`：`mounted` = 这一拍真的挂了一条，`skipped="already"` = 常态。

        三态：没有工作区根 / 没有台账号 / 簿记读不成 ⇒ `checked=False` 加理由，
        "没查成"不算"已经有一条"（下一拍还会再问一次）。
        """
        root = self._clock_root()
        me = str(self.my_task_id or "")
        if not root or not me:
            return {"checked": False, "mounted": False, "skipped": "no_root", "timer_id": "",
                    "reason": ("没有工作区根或台账号 ⇒ 轮查计时器挂不上"
                               "（这不是「已经有一条」）")}
        try:
            got = dict(CLK.start_patrol_timer(root, task_id=me, role=str(self.role or "")))
        except Exception as exc:  # noqa: BLE001 - 挂不上不许拦住这一拍的挂机
            return {"checked": False, "mounted": False, "skipped": "error", "timer_id": "",
                    "reason": f"{type(exc).__name__}: {exc}"}
        got.setdefault("checked", False)
        return got

    def _patrol_left(self) -> float | None:
        """下一条轮查计时器还有多少秒（读不到 ⇒ None：不封顶）。

        为什么挂机的睡要拿它封顶：轮查不是"等谁"的那一档（它没有 `wait_for`），
        所以它不在 `parked["waiters"]` 里 —— 不在这里显式加一道封顶，挂机的一拍
        （最长 `PARK_SLICE_MAX_SEC`）就会把业主的"时间到立刻进自动审阅工具"读成
        "最多晚 5 分钟"。封顶之后，那一拍睡到轮查到点就停，下一拍立刻推时钟。

        读不成 / 没有轮查计时器 ⇒ None（这条路径上"不封顶"与"没有可等的时刻"同义，
        而两者都不改变已有的封顶逻辑）。
        """
        root = self._clock_root()
        if not root:
            return None
        try:
            got = CLK.next_patrol(root)
        except Exception:  # noqa: BLE001 - 读不成不封顶，下一拍还会再读一次
            return None
        left = got.get("remaining_sec") if got.get("checked") else None
        try:
            return float(left) if left is not None else None
        except (TypeError, ValueError):
            return None

    def _patrol_wake_block(self, wakes: Mapping[str, Any]) -> str:
        """轮查那一拍要摆在 M 面前的那一段（SOP 正文 + 异常清单，原样搬过来）。

        正文从哪来：`clock.record_wake` 落的那一条 `message` —— 它就是
        `clock.due_message` 在轮查那一档拼出来的东西（SOP 四步 + `patrol_section`
        的异常清单，唯一拼法在 `clock.py`）。这里只加一行抬头，不重新拼一份：
        各拼一份迟早会漂，而漂了没有判据会红。

        为什么它不并进监控回合那一段（`_monitor_block`）：监控回合的出口限定
        （`MONITOR_TURN_TOOLS`）2026-12-20 前只放 watch / guide / 补派 / 收口，SOP 的
        第 ① 步 `conductor.patrol` 与第 ② 步 `conductor.patrol_verdict` 都会被它拒掉
        （O7 15:13 真机）；现在两件已放行 —— 轮查唤醒仍不进监控档（见 `_deliver_mailbox`）。
        """
        rows = [e for e in (wakes.get("consumed") or ())
                if isinstance(e, Mapping) and CLK.is_patrol_timer(e)]
        if not rows:
            return ""
        lines = ["【轮查的到点】这一段是时钟送来的规范动作（不是提醒：四步按顺序做）。"]
        for event in rows:
            body = str(event.get("message") or "").strip()
            # 正文没落下来时只说"没有正文"，不在这里补一份 SOP —— 补的那一份与
            # `clock.patrol_sop_text` 是两处拼法，而反真空判据要能的正是"正文空了
            # 四步就不该出现"。
            lines.append(body if body else
                         "（这一拍没有正文可念：唤醒里的 message 是空的 ⇒ 本拍按没查成记）")
        return "\n".join(lines)

    def _clock_next_wake(self) -> float | None:
        """主时钟给的"下一拍应当在多少秒后醒"（读不成 => `None`，不折成 0）。

        口径写死在 `clock.TimerBook.next_wake_epoch`：堆顶 / 下次补偿对账 /
        下一次周期性巡查取较早者。挂机的片长封顶读的就是这一格
        （`_park_sleep_once`），于是"到点"不会被一个长拍压过去。

        三态：没有工作区根 / 读数 `checked=False` / 没有这一格 => `None`。
        这一档下片长按既有退避照旧封顶 —— 不许把"没查成"折成"马上要醒"：
        那会把挂机变成 0.05 秒一轮的忙等，而忙等在读数上与挂机长得不一样。
        """
        root = self._clock_root()
        if not root:
            return None
        try:
            got = CLK.next_due(root)
        except Exception:  # noqa: BLE001 - 读不成是"没查成"
            return None
        if not isinstance(got, dict) or not got.get("checked"):
            return None
        value = got.get("next_wake_sec")
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _park_sleep_once(self, *, run: "AgentLoop.LoopRun",
                         parked: Mapping[str, Any]) -> dict[str, Any]:
        """挂机的一拍：睡到"下一个到点/唤醒"，返回这一拍的读数。

        睡多久：`PARK_SLICE_MIN_SEC` 起步、每拍翻倍到 `PARK_SLICE_MAX_SEC`；若这一批
        waiter 里有"它会自己响"的时刻（闹钟的 `due_at`、`max_wait_sec` 的上限），
        再按那个时刻封顶 —— 于是"到点"不会被一个长拍压过去，而"事件唤醒"最迟一拍
        就能被读到。每一拍都记进主时钟的等待账（`kind="park"`），不是空转。

        片长的封顶还接上了主时钟的 `next_wake_in_sec`（`_clock_next_wake`）：
        那是 `min(堆顶, 下次补偿对账, 下一次周期性巡查)` 的口径，于是这一拍精确睡到
        下一个到点，而不是今天这样一刀切到 `PARK_SLICE_MAX_SEC`（300 秒）。
        它只在为正数时参与封顶：已经过点（<= 0）那一档由下一次 pump 自己投递，
        在这里空转只会把挂机变成 0.05 秒一轮的忙等。

        这一拍睡到一半被叫停时（Q21）：`_park_slice` 的每一片之后都读过停机开关，
        命中就带着 `stopped=True` 提前返回。这里只把这件事变成读数
        （`run.notes` 一句"在挂机中被叫停（等了 X 秒）" + `run.park` 的
        `stopped_in_park` / `stopped_sec`），收尾仍由下一拍的循环头做
        （`_user_stop_reason` → 既有的 `stop_file` / `force_stop` 两档）。

        每一片之后也读一次唤醒标记（`_wake_pending`）：命中就带着 `woke=True`
        提前返回（**结束待机**，不是在片里读收件箱）。这样"来信到达 ⇒ 兜底表被打掉
        ⇒ 唤醒标记落盘"对**纯挂机等计时器**那一档也成立（等子那一档本来就在
        `_wait_for_children` 里每 0.5 s 读一次）。

        睡完不在这里判断"醒了没有"：下一拍照旧从 `_deliver_mailbox` 开始（推时钟、
        消费唤醒、读信箱），判定只在一处（`_park_gate`）。
        """
        rows = list(parked.get("waiters") or ())
        asked = float(run.park.get("asked_sec") or 0.0)
        backoff = float(run.park.get("slice_sec") or PARK_SLICE_MIN_SEC)
        seconds = max(PARK_SLICE_MIN_SEC, backoff)
        horizon: list[float] = []
        for row in rows:
            remain = row.get("remaining_sec")
            if remain is not None:
                horizon.append(max(0.0, float(remain)))
            cap = row.get("max_wait_sec")
            if cap is not None:
                horizon.append(max(0.0, float(cap) - float(row.get("waited_sec") or 0.0)))
        # 轮查那一档也要封顶（业主 2026-10-27 傍晚：时间到立刻进自动审阅工具）。它没有
        # `wait_for`（不是"等谁"），因此不在上面的 `rows` 里；不显式加这一道，最长的一拍
        # （`PARK_SLICE_MAX_SEC`）就会把"立刻"读成"最多晚 5 分钟"。
        patrol_left = self._patrol_left()
        if patrol_left is not None:
            horizon.append(max(0.0, float(patrol_left)))
        # 主时钟的"下一拍到点"（施工单第 ③ 条的最后半句）：堆顶 / 下次对账 /
        # 下一次周期性巡查取较早者，于是片长精确睡到下一个到点。
        clock_left = self._clock_next_wake()
        if clock_left is not None and clock_left > 0.0:
            horizon.append(float(clock_left))
        if horizon:
            seconds = min(seconds, max(0.05, min(horizon)))
        seconds = max(0.05, min(seconds, PARK_SLICE_MAX_SEC))
        problem = ""
        slept: dict[str, Any] = {}
        try:
            got = self._park_slice(seconds=seconds, purpose=self._park_purpose(rows))
            slept = dict(got) if isinstance(got, Mapping) else {}
        except Exception as exc:  # noqa: BLE001 —— 睡不下去要如实说，不许静默空转
            problem = f"{type(exc).__name__}: {exc}"
        stopped = bool(slept.get("stopped")) and not problem
        woke = bool(slept.get("woke")) and not problem
        waited = 0.0 if problem else seconds
        piece = 0.0
        if stopped or woke:
            # 这一片没睡满：只记真睡了的那一段（`_park_slice` 报的是它自己请的秒数）；
            # `piece` 是"叫停/叫醒之后又等了多久"的上界（开关落在这一片里 ⇒ 最多一片）。
            waited = min(seconds, max(0.0, float(slept.get("asked_sec") or seconds)))
            piece = min(waited, max(0.0, float(slept.get("piece_sec") or waited)))
        run.park["asked_sec"] = round(asked + waited, 6)
        run.park["slice_sec"] = min(PARK_SLICE_MAX_SEC, max(seconds, seconds * 2.0))
        run.park["parked_turns"] = int(run.park.get("parked_turns") or 0) + 1
        note = ""
        if stopped:
            note = (f"在挂机中被叫停（等了 {piece:.1f} 秒）：开关落在这一片里，这一片"
                    f"睡完之后读到它（这一拍一共等了 {waited:.1f} 秒）⇒ 立刻从挂机里"
                    "退出来，由下一拍的循环头走既有的停机收尾")
            run.notes.append(note)
            run.park["stopped_in_park"] = int(run.park.get("stopped_in_park") or 0) + 1
            run.park["stopped_sec"] = round(
                float(run.park.get("stopped_sec") or 0.0) + piece, 6)
        elif woke:
            # 「结束待机」：这一片读到唤醒标记就退出，**不**在这里读收件箱、也不中止
            # 任何东西 —— 下一拍照旧从 `_deliver_mailbox` 开始（推时钟 → 消费唤醒 →
            # 读信箱），判定仍只在 `_park_gate` 一处。
            note = (f"挂机中被叫醒（{slept.get('woke_reason') or '收件箱里有未读的来信'}）："
                    f"这一片在 {piece:.1f} 秒后退出，下一拍从 `_deliver_mailbox` 起读")
            run.notes.append(note)
            run.park["woke_in_park"] = int(run.park.get("woke_in_park") or 0) + 1
        return {"waited_sec": waited, "asked_sec": run.park["asked_sec"],
                "stopped": stopped, "woke": woke,
                "woke_reason": str(slept.get("woke_reason") or ""),
                "note": note, "reason": note or problem}

    def _park_slice(self, *, seconds: float, purpose: str) -> dict[str, Any]:
        """挂机的一拍真睡（唯一落点，进主时钟的等待账），并且每片之后看一次停机开关。

        为什么单独一个方法：判据要把它换成"替身缝"（推进假时钟、半路投一条留言），
        于是挂机这条控制流可以零真时间、零模型钱地跑完 —— 与 `fetch._default_sleep`
        同一档的缝。假时钟在装的时候它按 `clock.await_io` 的既有口径不真睡（账照记、
        `skipped` 计数 +1）。

        为什么要在这里切片（Q21，2026-10-26）：停机判定 `_stop_applies` 只在循环头被
        `_user_stop_reason` 调一次，而挂机这一拍睡完才回循环头 —— 改前这一片最长
        `PARK_SLICE_MAX_SEC`（300 秒），于是"叫停"最多要等 300 秒；更糟的形态是开关
        投在模型调用的回调里：挂机不调模型 ⇒ 开关永不出现 ⇒ 空转。现在把这一拍切成
        不超过 `PARK_STOP_POLL_SEC` 的小片、每片之后读一次开关：命中就带着
        `stopped=True` 提前返回，调用方（`_park_sleep_once`）落读数，下一拍的循环头
        走既有的收尾。片只是这一拍的细分，拍的总量仍由退避决定（判据 c 钉这一条）。

        只读不撤（见 `_park_stop_reading`）：撤与收尾是循环头那次 `_user_stop_reason`
        的事，它才分得清 `remove` 与 `consume_at_end`（树根收尾才撤）。在这里顺手撤掉，
        同一棵树里还没读到的循环下一刻就读成"没人叫停"了。

        返回 `{"checked", "asked_sec", "stopped", "stop_reason", "piece_sec", "why"}`；
        `asked_sec` 是这一片真的请了多少秒（被叫停时它小于入参 `seconds`），
        `piece_sec` 是"叫停之后又等了多久"的那一格的上界（开关落在这一片里，
        这一片睡完才读到 ⇒ 最多一片，即 `PARK_STOP_POLL_SEC`）。
        """
        total = max(0.0, float(seconds))
        waited = 0.0
        while total - waited > 1e-9:
            piece = min(PARK_STOP_POLL_SEC, total - waited)
            CLK.await_io(piece, purpose, kind="park", where="agent_loop.park")
            waited += piece
            hit = self._park_stop_reading()
            if hit.get("stop"):
                return {"checked": bool(hit.get("checked", True)),
                        "asked_sec": round(waited, 6), "stopped": True,
                        "stop_reason": str(hit.get("stop_reason") or ""),
                        "piece_sec": round(piece, 6),
                        "why": str(hit.get("why") or "")}
            if self._wake_pending():
                # 信到了（兜底表被打掉、唤醒标记落盘）⇒ 结束这一拍待机。
                # 只退出睡眠，不在这里读收件箱、不中止任何东西（下一拍
                # `_deliver_mailbox` 照旧推时钟 / 消费唤醒 / 读信箱）。
                return {"checked": True, "asked_sec": round(waited, 6),
                        "stopped": False, "stop_reason": "",
                        "woke": True,
                        "woke_reason": str(CLKW.INBOX_WAKE_REASON),
                        "piece_sec": round(piece, 6), "why": ""}
        return {"checked": True, "asked_sec": round(waited, 6), "stopped": False,
                "stop_reason": "", "piece_sec": 0.0, "why": ""}

    def _park_stop_reading(self) -> dict[str, Any]:
        """挂机一片之后那一次"停机开关"的读（Q21）：返回
        `{"checked", "stop", "stop_reason", "why"}`。

        与循环头 `_user_stop_reason` 读的是同一把开关、同一份"管不管我"的判据
        （`stopctl.read_stop` + `_stop_applies`）。差别只有两条，且都是刻意的：

        1. 只读不撤：`_stop_applies` 给的 `remove` / `consume_at_end` 在这里一个字都
           不用 —— 撤与收尾是循环头那一次的事（它分得清"子树那一支的根读时即撤"与
           "全工作区树根收尾才撤"）。在这里撤掉，等于把还没读到的兄弟/子孙的开关吃掉；
        2. 不查父叫停我这一轮的那份中断信号（`stopctl.read_interrupt`）：那份是一次性
           信号、读到即消费，在片里消费掉它，循环头就再也读不到了（"叫停了却没收工"）。
           Q21 的范围只是工作区那把开关。

        三态：读不成 ⇒ `checked=False` 且 `stop=False`（判不了不停），与 `_stop_applies`
        的"判不了 ≠ 适用"同一条纪律。
        """
        try:
            from . import stopctl
        except Exception as exc:  # noqa: BLE001 —— 模块都导不进来 ⇒ 判不了
            return {"checked": False, "stop": False, "stop_reason": "",
                    "why": f"stopctl 没导进来（{type(exc).__name__}）⇒ 判不了"}
        state: Any = None
        try:
            # 与 `_user_stop_reason` 同一个顺序：显式给的路径先看，没有再读工作区那份。
            if self.stop_file and Path(self.stop_file).exists():
                state = stopctl.read_stop(self.session_root, explicit=self.stop_file)
                if state is None:
                    return {"checked": True, "stop": False, "stop_reason": "",
                            "why": "显式给的停机开关路径上没有开关"}
            if state is None:
                state = stopctl.read_stop(self.session_root)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没叫停"
            return {"checked": False, "stop": False, "stop_reason": "",
                    "why": f"停机开关读不成（{type(exc).__name__}: {exc}）⇒ 判不了"}
        if state is None:
            return {"checked": True, "stop": False, "stop_reason": "", "why": ""}
        verdict = self._stop_applies(state)
        if not verdict.get("stop"):
            return {"checked": True, "stop": False, "stop_reason": "",
                    "why": str(verdict.get("why") or "")}
        return {"checked": True, "stop": True,
                "stop_reason": stopctl.stop_reason_of(state),
                "why": str(verdict.get("why") or "")}

    def _wait_any_reading(self) -> dict[str, Any]:
        """本趟"等待任意计时器返回"的读数（业主 2026-10-27 第三条裁定）。

        「可启动计时器"等待任意计时器返回"」—— 这是一个显式的意图（`clock.request_wait_any`
        记的那一条），不是"有计时器"本身。三态：读不成 ⇒ `checked=False`
        （"没查成"不是"它没要求等"）。

        ## 兜底表不算"它还在等的计时器"（2026-10-29 起跑就挂的那次挂死）

        `clock.wait_any_reading` 的 `pending` 把名下所有 pending 计时器都数进去，
        兜底表也在里面。剔掉它是必须的：`_park_gate` 第 ① 支读 `waiting and pending`、
        第 ② 支读 `requested and not pending`；不剔 ⇒ 起跑就挂一条兜底表之后永远
        走第 ① 支（挂机），"无事可做且无计时器 ⇒ 交差"那一支永远到不了 ——
        `test_timers_and_handoff_semantics` 的 d 条就是这么挂住的（`draft/113` §一
        只排除了 `_park_reading` 那一处，漏的就是这里）。口径与 `_park_reading`
        同一句：代理对兜底表无感。
        """
        root = self._clock_root()
        if not root or not str(self.my_task_id or ""):
            return {"checked": False, "waiting": False, "pending": [], "woke": [],
                    "purpose": "", "wait_id": "",
                    "reason": "没有工作区根或台账号 ⇒ 这一格读不到（不是「没要求等」）"}
        try:
            got = dict(CLK.wait_any_reading(root, str(self.my_task_id)))
        except Exception as exc:  # noqa: BLE001 - 读不成是"没查成"
            return {"checked": False, "waiting": False, "pending": [], "woke": [],
                    "purpose": "", "wait_id": "",
                    "reason": f"等待意图读不成：{type(exc).__name__}: {exc}"}
        if got.get("pending"):
            bucket = CLK.book(root)
            kept: list[str] = []
            for timer_id in got.get("pending") or ():
                timer = bucket.get(str(timer_id))
                if timer is not None and CLK.is_lifeline(timer):
                    continue
                kept.append(str(timer_id))
            got["pending"] = kept
            # `waiting` 是"确实还有计时器没回来"；剔完之后要按剩下的重算，
            # 否则读数里写着 waiting=True 而 pending 是空表（自相矛盾的两格）。
            got["waiting"] = bool(kept) and not got.get("woke")
        return got

    def _research_reading(self) -> dict[str, Any]:
        """M 这一拍「研究还没做完」的读数（唯一实现在 `agentflow.researchpending`）。

        为什么只在 M 身上读：这一档挡的是编排空转（D 已经把候选族交回来，而没有人
        把它排成"立命题 → 派 F 落稿 → 派 V 签 → 派 B 收录"）。非 M 的"手上有活"口径
        一个字不动（它们的挂机由 `_pending_work` 那三条照旧判）；把这一档发给所有角色
        会让执行侧的 park 语义跟着变，那是另一件事。

        三态：读不成 ⇒ `checked=False` 且 `pending=True`（fail-closed：不知道研究做没
        做完的时候，不许把它读成"做完了"然后挂机），理由原样带回。
        """
        empty = {"checked": True, "pending": False, "gaps": [], "next_action": None,
                 "counts": {}, "fingerprint": "", "reason": ""}
        if str(self.role) != S.CONDUCTOR_ROLE:
            return empty
        if self.store is None:
            return {"checked": False, "pending": True, "gaps": [], "next_action": None,
                    "counts": {}, "fingerprint": "",
                    "reason": "没有 store ⇒ 研究是否做完读不了（不是「做完了」）"}
        try:
            from . import researchpending as RP

            return dict(RP.pending_reading(self.store))
        except Exception as exc:  # noqa: BLE001 —— 读不成不许折成"研究做完了"
            return {"checked": False, "pending": True, "gaps": [], "next_action": None,
                    "counts": {}, "fingerprint": "",
                    "reason": f"研究未尽读数没查成（{type(exc).__name__}: {exc}）"}

    @staticmethod
    def _agents_working(by_task: Mapping[str, Any], *, me: str) -> list[str]:
        """「除我以外谁在飞」—— 这条判据的唯一实现（`_tree_busy_reading` 读它）。

        为什么要除掉自己：不摘 `me` 那一行，就是"看见自己在干活就允许给自己挂机"。
        M 在读这一拍时自己的台账行就是 `running`（`agent_state` 第 ⑥ 步在没有钟压着时
        正是把它读成"在飞"），不摘它，`busy` 在这类拍上恒真、判据形同废纸。

        输入是 `Conductor.activity_snapshot()` 的 `by_task`（三态唯一实现的输出），
        这里只做"挑出 flying 且不是我"这一件事，不另判一遍三态。
        """
        mine = str(me or "")
        return sorted(str(tid) for tid, cell in by_task.items()
                      if str(tid) != mine
                      and str((cell or {}).get("state") or "") == "flying")

    @staticmethod
    def _item_owner_can_still_act(row: Mapping[str, Any]) -> bool:
        """这条未消板项的『收件人』还"在不在"—— 决定它算不算"有人在干活"。

        ## 为什么要有这一针

        未消板项若挂在已收工的收件人名下，就再没有人会处理它：父不许代 ack，
        `void_items` 也只许作废"叫不醒"的收件人的项。把这种死项算进"树忙"，
        读数就虚高且恒真 ⇒ `_research_guard` 的第 ① 档永远优先，研究未尽那一档
        一次都拦不下来。

        ## 判据只有一处

        委托 `secretary.is_live_agent`（"这一行还算不算在跑"的唯一判据：轴是 agent，即
        `kind` 为空、不是顶趟行、`status` 在活档 `LIVE_TASK_STATUSES`）。这里『不』自己
        读 `kind` / `status` —— 那会是第二份判据
        （判据：`tests/test_the_axis_is_asked_in_one_place.py` 与
        `tests/test_the_axis_and_liveness_are_asked_separately.py`）。

        ## 三档

        - 收件人还在（活档 `pending` / `running`）⇒ True：它名下没结的项就是"它手上还有活"；
        - 收件人已不在活档（`done` / `cancelled` / `failed`，以及停住的 `block`）⇒ False：
          它此刻不在跑，那些项也就没有人正在处理（`block` 那一档要等 `wake_blocked`
          把它唤回活档，才重新算"它手上有活"—— 唤醒是另一次写，不由这一格代劳）；
        - 台账里没有收件人那一行 ⇒ False：`is_live_agent({})` 走 `row_axis` 的
          "其余"档，与"已收工"同档 —— "台账里没有这一行"本身就是查得到的结论，
          不是"没查成"（"没查成"由调用方的 `open_problem` 那一支说）。
        """
        from .secretary import is_live_agent      # 惰性：与本模块其余几处引用秘书同姿态

        return bool(is_live_agent(dict(row or {})))

    def _tree_busy_reading(self) -> dict[str, Any]:
        """整棵树「有没有（除我以外的）人在干活」的读数（`_research_guard` 的第二个输入）。

        ## 为什么要有这一格

        挂机的前提是"无事可做"，而"无事可做"只问"有没有人找我"，不问"别人是不是
        正在跑" ⇒ 研究未尽时连别的角色正在登记概念也照挡，那是不许可的过度催促。

        ## 读数来源（只读既有读数，不新造状态）

        本体是 `Conductor.activity_snapshot()` —— 它是 `conductor.agent_state` 三态
        （在飞 / 待机 / 静默 / 未读到）唯一实现的调用点，`conductor.patrol` 与
        `conductor.state` 读的也是同一份台账快照。`state == "flying"` 就是"它自己在跑"。

        ## 除掉 M 自己

        查在飞时不能不除掉自己，否则"看见自己在干活"就成了一条挂机的理由。

        三样都不进这里，它们各有各的读者：
        - 自己那一行（`_agents_working` 的 `me` 那一刀）：M 此刻正在读这一拍，
          自己的台账行永远是 `running`，不除掉它这条判据恒真；
        - 自己名下的板项：那是 `_pending_work` 的第 2 条（该 M 自己做，不是"别人在干活"）；
        - 自己挂的计时器 / 自己的 mail：那是 `_park_reading` 与 `_pending_work` 的第 1 条。
        被排除掉的那一条原样带回 `excluded`（task_id / role / state），给读数复核用。

        ## 口径

        `busy = working or unfinished`：
        - `working`：除 M 以外、三态为"在飞"的那些台账号；
        - `unfinished`：除 M 以外、名下还有未消板项『且收件人还活着』的那些父号（与
          `Conductor.open_items_by_parent` 同一份读数，收件人那一刀由
          :meth:`_item_owner_can_still_act` 判）；
        - `stale_items`（『不』进 `busy`）：名下还有未消板项、但收件人已经收工的那些父号
          —— 那些项永远不会再被处理，算进 `busy` 就是让这条判据恒真。它们不静默消失：
          照旧进读数与 `why_text`。

        ## 为什么 `unfinished` 要问收件人还在不在

        不看收件人在不在，已收工收件人名下的通知就会每拍报成"还有未结项" ⇒
        `_research_guard` 第 ① 档恒真、研究不尽那一档一次都落不了地。判据：
        `test_park_gate_whole_tree_busy.py` 的 a2 / b / d / e（这一刀不是"树忙恒 False"：
        `working` 一个字没动）。

        ## 三态

        - 没有主控句柄 / 没有台账号（分不出哪一行是自己）/ 台账与时钟读不成 ⇒ `checked=False`；
        - 已经看见有人在飞 ⇒ 结论成立，`checked=True`（其余行读不成不影响"有人在干活"）；
        - 没人在飞、却有代理行三态读不成、或未结项读不成 ⇒ `checked=False`：
          "全部 idle" 这个结论不成立 —— 不许把"没查成"折成"没人"（fail-closed）。
        调用方（`_research_guard`）在 `checked=False` 时归到固定键、照样挡，仍受
        `RESEARCH_STALL_LIMIT` 的上限 —— 既不静默放行，也不无限催。
        """
        empty: dict[str, Any] = {
            "checked": True, "busy": False, "working": [], "unfinished": [],
            "unfinished_count": 0, "stale_items": [], "stale_count": 0, "unknown": [],
            "excluded": {"task_id": "", "role": "", "state": ""},
            "why_text": "", "reason": ""}
        me = str(self.my_task_id or "")
        if self.conductor is None:
            return {**empty, "checked": False,
                    "reason": "没有主控句柄 ⇒ 整棵树里有谁在干活读不到（不是「没人」）"}
        if not me:
            return {**empty, "checked": False,
                    "reason": ("没有台账号 ⇒ 分不出台账里哪一行是它自己"
                               "（「除掉自己」这一步做不了，这条判据就会恒真）⇒ 这一格读不成")}
        try:
            snap = dict(self.conductor.activity_snapshot())
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            return {**empty, "checked": False,
                    "reason": f"整棵树的活动读数没查成（{type(exc).__name__}: {exc}）"}
        if not snap.get("checked"):
            return {**empty, "checked": False,
                    "reason": ("整棵树的活动读数没查成（"
                               + str(snap.get("reason") or "没查成")
                               + "）⇒ 谁在飞判不了（不是「没人」）")}
        by_task = {str(k): dict(v) for k, v in (snap.get("by_task") or {}).items()}
        cell = by_task.get(me) or {}
        excluded = {"task_id": me, "role": str(cell.get("role") or ""),
                    "state": str(cell.get("state") or "")}
        working = self._agents_working(by_task, me=me)
        unknown = sorted(tid for tid, c in by_task.items()
                         if str(tid) != me and str(c.get("state") or "") == "unknown")
        open_problem = ""
        unfinished: list[str] = []
        unfinished_count = 0
        # 收件人已经收工的那些未消项（`{owner, role, status, count}`）：不算"有人干活"，
        # 但也不许静默消失 —— 它们照旧进读数与 `why_text`。
        stale_owners: list[dict[str, Any]] = []
        stale_count = 0
        rows: list[dict[str, Any]] = []
        try:
            # 台账只读一次：收件人那一行与未消项都要它（`_tasks()` 是一次整表反序列化）。
            rows = list(self.conductor._tasks())
            groups = self.conductor.open_items_by_parent(rows)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            groups = None
            open_problem = f"未结项读数没查成（{type(exc).__name__}: {exc}）"
        if groups is not None:
            owner_row = {str(r.get("task_id") or ""): r for r in rows}
            for pid, open_rows in groups.items():
                if str(pid) == me or not open_rows:
                    continue
                owner = owner_row.get(str(pid)) or {}
                if not self._item_owner_can_still_act(owner):
                    stale_owners.append({"owner": str(pid),
                                         "role": str(owner.get("role") or ""),
                                         "status": str(owner.get("status") or ""),
                                         "count": len(open_rows)})
                    stale_count += len(open_rows)
                    continue
                unfinished.append(str(pid))
                unfinished_count += len(open_rows)
        unfinished.sort()
        stale_owners.sort(key=lambda x: str(x.get("owner") or ""))
        why: list[str] = []
        if working:
            why.append("除 M 以外在飞：" + "、".join(working[:6]))
        if unfinished:
            why.append(f"除 M 以外还有 {unfinished_count} 条未结项"
                       f"（{'、'.join(unfinished[:6])}）")
        if stale_owners:
            why.append(f"另有 {stale_count} 条未结项挂在已收工的号下"
                       f"（{'、'.join(str(x.get('owner') or '') for x in stale_owners[:6])}）"
                       "—— 收件人不会再处理，不算有人在干活")
        if not working and not unfinished:
            why.append("除 M 以外没有人在飞、也没有未结项")
        out: dict[str, Any] = {**empty, "working": working, "unfinished": unfinished,
                               "unfinished_count": unfinished_count,
                               "stale_items": stale_owners, "stale_count": stale_count,
                               "unknown": unknown,
                               "excluded": excluded, "busy": bool(working or unfinished),
                               "why_text": "；".join(why)}
        if out["busy"]:
            # 已经看见有人在干活 ⇒ 这个结论不受别行读不成影响（它们只会更保守）。
            return out
        if unknown or open_problem:
            out["checked"] = False
            out["reason"] = (open_problem
                             or (f"有 {len(unknown)} 个代理的三态读不成（"
                                 + "、".join(unknown[:6])
                                 + "）⇒ 整棵树闲不闲判不了（不是「都没人」）"))
            return out
        return out

    def _research_guard(self, *, step: int, run: "AgentLoop.LoopRun",
                        reading: Mapping[str, Any],
                        tree: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """这一拍要不要因为「研究未尽」而不许挂机（以及连续挡了几次）。

        `tree` 是 `_tree_busy_reading` 的读数：整棵树有人干活 ⇒ 这一档优先放过
        （业主 2026-11-06：「只要整个树有人干活，且 M 自己暂无可直接做完的板项，
        它就能挂机」）。只有"整棵树都闲着"时，研究未尽才拦它、让它派一个人。

        返回 `{pending, checked, blocked, stalled, streak, fingerprint, reason}`：
        `blocked=True` ⇒ 调用方把这一拍落成 `decision="run"`（问模型，`next_action`
        进提示词），不许 park；`stalled=True` ⇒ 同一读数已经连续挡到
        `RESEARCH_STALL_LIMIT`，这一拍报过（只报一次）受控告警之后放开挡 —— 于是
        "模型就是不排动作"不会变成无限空转。

        记账只在本方法：`run.park["research_fp"]` / `["research_streak"]` /
        `["research_warned"]`。读数一变（`fingerprint` 换了）就重新从 1 数起。

        三档的次序（业主 2026-11-06）：
        ```
        ① 整棵树有人干活（`tree.busy`）              ⇒ 不拦（照常 park；优先于研究未尽）
        ② 整棵树闲着（或读不成）且 gaps 非空          ⇒ 拦（decision="run" + next_action）
        ③ 整棵树闲着且 gaps 空                       ⇒ 不拦（`pending=False` 那一支）
        ```
        `tree.checked=False` 归到固定键（`…|tree-unreadable`）并照旧挡：
        不许静默放行，也不许无限催 —— 同一固定键连续挡到 `RESEARCH_STALL_LIMIT`
        同样报受控告警并放开。
        """
        tree = dict(tree or {})
        out: dict[str, Any] = {"pending": bool(reading.get("pending")),
                               "checked": bool(reading.get("checked")),
                               "blocked": False, "stalled": False, "streak": 0,
                               "fingerprint": str(reading.get("fingerprint") or ""),
                               "tree_checked": bool(tree.get("checked")),
                               "tree_busy": bool(tree.get("busy")),
                               "tree_reason": str(tree.get("reason") or tree.get("why_text") or ""),
                               "reason": ""}
        if str(self.role) != S.CONDUCTOR_ROLE or not out["pending"]:
            run.park["research_fp"] = ""
            run.park["research_streak"] = 0
            return out
        # ---- ① 整棵树有人干活 ⇒ 这一档优先放过（业主 2026-11-06 逐字口径）。
        #
        # 这一拍不是"无事可做"：别人正在跑，M 睡下去会被人叫醒；此时为"研究未尽"
        # 把它叫起来排动作，就是过度催促。所以：不挡、不记账（连续挡的计数从头数），
        # 照常走 park —— 研究未尽这一段仍会进提示词（`_research_block` 念的是同一份
        # 读数），于是模型看得见"为什么这一拍可以睡"。
        if out["tree_busy"]:
            run.park["research_fp"] = ""
            run.park["research_streak"] = 0
            out["reason"] = ("整棵树有人正在干活（"
                             + str(tree.get("why_text") or "除 M 以外有代理在飞")
                             + "）⇒ 研究未尽这一档这一拍不拦，照常挂机等它")
            return out
        # 读不成的那一档没有 gap、也就没有 fingerprint：给它一个固定键，否则
        # `fp` 恒空 ⇒ streak 永远从 1 数起 ⇒ 永远挡下去（那正是"无限空转"）。
        # 整棵树闲不闲读不成时同样归到固定键：这一档的挡与"读不成"这件事绑定，
        # 读数一变就重新数，但不会因为每拍都读不成而永远挡下去。
        fp = out["fingerprint"] or "unreadable"
        if not out["tree_checked"]:
            fp = f"{fp}|tree-unreadable"
        out["fingerprint"] = fp
        previous = str(run.park.get("research_fp") or "")
        streak = int(run.park.get("research_streak") or 0) + 1 if (fp == previous) else 1
        run.park["research_fp"] = fp
        run.park["research_streak"] = streak
        out["streak"] = streak
        counts = dict(reading.get("counts") or {})
        action = dict(reading.get("next_action") or {})
        gap_text = "；".join(
            f"{g.get('code')}×{g.get('count')}"
            for g in (reading.get("gaps") or ()) if isinstance(g, Mapping)) or "读数没查成"
        out["reason"] = (
            f"研究未尽（{gap_text}；读数 "
            + "，".join(f"{k}={v}" for k, v in counts.items())
            + f"）⇒ 这一拍不许挂机干等，必须当场排一个动作："
            + str(action.get("summary") or "先查 `conductor.state` 的 research 读数")
            + ("；整棵树都闲着（" + str(tree.get("why_text") or "除 M 以外没有人在飞")
               + "）" if out["tree_checked"]
               else "；整棵树闲不闲读不成（" + (out["tree_reason"] or "没查成")
               + f"）⇒ 按固定键挡，最多挡 {RESEARCH_STALL_LIMIT} 拍"))
        if streak < RESEARCH_STALL_LIMIT:
            out["blocked"] = True
            return out
        out["stalled"] = True
        out["reason"] += (f"（同一读数连续第 {streak} 次仍没有排出行程 ⇒ "
                          "报一次受控告警并放开这一档的挡，不许无限空转）")
        warned = [str(x) for x in (run.park.get("research_warned") or ())]
        if fp and fp not in warned:
            run.park["research_warned"] = warned + [fp]
            run.notes.append("研究未尽 · 受控告警：" + out["reason"])
            try:
                SS.append(self.session_root, {
                    "kind": RESEARCH_STALL_EVENT, "role": self.role,
                    "task_id": str(self.my_task_id or ""), "step": int(step),
                    "fingerprint": fp, "streak": streak,
                    "counts": counts, "gaps": [dict(g) for g in (reading.get("gaps") or ())
                                               if isinstance(g, Mapping)],
                    "next_action": action, "reason": out["reason"],
                    # 整棵树那一格的读数（这一档最后是被谁放开的：树闲 / 树读不成）。
                    "tree_checked": out["tree_checked"],
                    "tree_busy": out["tree_busy"],
                    "tree_reason": out["tree_reason"],
                }, sid=self.sid)
            except Exception as exc:  # noqa: BLE001 —— 落不成告警不许拦住这一拍
                run.notes.append(f"研究未尽告警没落成（{type(exc).__name__}: {exc}）")
        return out

    @staticmethod
    def _note_research_gate(out: dict[str, Any],
                            guard: Mapping[str, Any]) -> None:
        """把这一拍「研究未尽」的结论抄进 `agent_park` 读数（不另算一遍）。"""
        out["research_blocked"] = bool(guard.get("blocked"))
        out["research_stalled"] = bool(guard.get("stalled"))
        out["research_streak"] = int(guard.get("streak") or 0)
        out["tree_checked"] = bool(guard.get("tree_checked"))
        out["tree_busy"] = bool(guard.get("tree_busy"))

    def _research_block(self) -> str:
        """提示词里那段「未尽研究」读数（M 专用；没有未尽项 ⇒ 空串）。

        为什么提示词里要有这一段：只把挂机挡住、不把"为什么被挡住、下一步该排什么"
        念给模型，它下一拍看到的还是一份没有新事实的上下文 —— 那只是把 20 分钟一次的
        空转换成 0.5 秒一次的空转。所以判据值 + `next_action` 必须进它读到的那段话。

        2026-11-06 起这段还要念「整棵树有没有人在干活」（`_tree_cache`，与
        `_research_guard` 同一份读数）：判据从"研究未尽就拦"改成"整棵树闲着才拦"，
        模型必须看得见这个新事实 —— 否则它读到的仍是"不许挂机"，而框架却可能已经
        让它睡了（或者反过来让它排动作时它不知道为什么）。读数的三种形态分开念：
        有人干活 / 都闲着 / 读不成，绝不把"没查成"折成"没人"。
        """
        if str(self.role) != S.CONDUCTOR_ROLE:
            return ""
        reading = self._research_cache
        if not isinstance(reading, Mapping) or not reading.get("pending"):
            return ""
        counts = dict(reading.get("counts") or {})
        gaps = [g for g in (reading.get("gaps") or ()) if isinstance(g, Mapping)]
        action = dict(reading.get("next_action") or {})
        tree = self._tree_cache
        lines = ["【未尽研究（机制读数，不是建议）】",
                 "- 判据：" + ("，".join(f"{k}={v}" for k, v in counts.items()) or "读数没查成"),
                 "- 未尽项：" + ("；".join(
                     f"{g.get('code')}×{g.get('count')}（"
                     + "、".join(str(x) for x in (g.get("ids") or ())[:6]) + "）"
                     for g in gaps) or "没查成")]
        tree_busy = False
        if not isinstance(tree, Mapping):
            lines.append("- 整棵树：这一拍没读到活动读数 ⇒ 不拿「没读到」当「没人干活」")
        elif not tree.get("checked"):
            lines.append("- 整棵树：闲不闲读不成（" + str(tree.get("reason") or "没查成")
                         + "）⇒ 这一档按「判不了」处理：仍挡挂机，"
                         f"且最多挡 {RESEARCH_STALL_LIMIT} 拍（不静默放行）")
        elif tree.get("busy"):
            tree_busy = True
            lines.append("- 整棵树：有人正在干活（"
                         + str(tree.get("why_text") or "除 M 以外有代理在飞")
                         + "）⇒ 研究未尽这一档这一拍不拦：可以挂机等它回来")
        else:
            lines.append("- 整棵树：都闲着（"
                         + str(tree.get("why_text") or "除 M 以外没有人在飞")
                         + "）")
        if not tree_busy:
            lines.append("- 这一拍不许挂机干等；必须当场排一个动作："
                         + str(action.get("summary")
                               or "先查 `conductor.state` 的 research 读数"))
        return "\n".join(lines) + "\n"

    def _my_instance(self) -> dict[str, Any]:
        """这一趟的实例标签（`loop_instance` 的薄包装；见那一处的口径）。"""
        return loop_instance(self)

    def _manuscript_pending(self) -> dict[str, Any]:
        """产出者名下「已登记、V 签还没到」的稿（本拍有没有待办的第 4 条）。

        ## 业主 2026-11-18：「谁写稿，谁就对稿负责」

        改前这一格写死 `role == "F"`（`reports/f-proof-*` 是 F 的稿族），于是 E 的
        `reports/e-proof-*.md` 与 B 写的 `reports/b-proof-*.md` 若已登记未送审，
        它们的产出者照样可以挂机 —— 挂机判据的前三条（新投递 / 未消项 / 待消费的
        子产出）都只问"有没有人找我"，不问"我手上那一份稿送审了没有"。

        现在的判定依据是"这份稿是谁写的"，两处现读、没有角色字面量：

        - 哪些角色是产出者：`manuscriptopen.ROLE_FAMILIES`（手稿写口的角色面，
          唯一一张角色-族表）⇒ 今天就是 F / E / B；不在表里的角色返回"查过了、
          这一条与它无关"（`checked=True, count=0`），不因这一条被拦；
        - 这一份稿的产出者是谁：`agent_f.pending.unsubmitted_reading(owner=…)`
          → `manuscript_producer`（台账 `producer` / `instance` 优先、稿族兜底）。
          「我名下」是实例，不是角色（K8）：`_my_instance()` 读得到实例标签时
          只留这个实例产出的稿；同族里没有实例归属的稿进 `unattributed`，不算给谁。

        ## 三态

        没有工作区根 / 扫描读不成 / 产出者表读不成 ⇒ `checked=False`：调用方按
        fail-closed 挡挂机（"不知道有没有等签的稿"不许折成"没有"）。
        """
        empty: dict[str, Any] = {"checked": True, "count": 0, "items": [],
                                 "why": "", "problems": [], "producer": "",
                                 "owner_task": "", "owner_instance": "",
                                 "owner_source": "", "unattributed": []}
        role = str(self.role)
        try:
            from .agent_f import pending as _FP

            families = tuple(_FP.producer_families(role))
            producers = tuple(_FP.producer_roles())
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有"
            return {**empty, "checked": False,
                    "why": (f"手稿产出者表读不出来（{type(exc).__name__}: {exc}）"
                            " ⇒ 这一拍不按「无事可做」处置")}
        if not families:
            return {**empty, "producer": role,
                    "why": (f"{role} 不是手稿产出者（产出者有 "
                            f"{'、'.join(producers)}）：这一条与它无关")}
        root = str(self.workspace_root
                   or getattr(self.store, "root", "") or "")
        if not root:
            return {**empty, "checked": False, "producer": role,
                    "why": "没有工作区根 ⇒ 已登记稿这一格没查成（不是「没有稿」）"}
        # K8（业主 2026-11-18）：问的是「我名下」的稿 —— 实例标签读得到就按实例
        # 过滤（两个 F 实例各有一份待签稿时各自只读到 1 份）；读不到实例标签的那一
        # 档（直调 / 单实例装配 / 只拿得到台账号）按角色级读，与改前同一口径。
        me = self._my_instance()
        instance = str(me.get("instance") or "")
        # 绝对编码才是归属判据（2026-12-09 业主口径）：`my_task_id` 是本趟台账号；
        # `instance` 只是展示格（两个父各自名下的第二个 F 会逐字相同）。
        owner_task = str(getattr(self, "my_task_id", "") or "")
        try:
            got = dict(_FP.unsubmitted_reading(
                root, owner_task=owner_task or None, producer=role,
                store=getattr(self, "store", None)))
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有"
            return {**empty, "checked": False, "producer": role,
                    "why": (f"已登记稿读数没查成（{type(exc).__name__}: {exc}）"
                            " ⇒ 这一拍不按「无事可做」处置")}
        return {"checked": bool(got.get("checked")), "count": int(got.get("count") or 0),
                "items": [dict(x) for x in (got.get("items") or [])],
                "why": str(got.get("why") or ""),
                "problems": [str(x) for x in (got.get("problems") or [])],
                "producer": role,
                "owner_task": owner_task,
                "owner_instance": instance,
                "owner_source": str(me.get("source") or ""),
                "unattributed": [dict(x) for x in (got.get("unattributed") or [])]}

    def _workspace_reading_block(self) -> str:
        """提示词里那段「工作区读数」（未收编本地材料 + E 的 code/exp 程序目录）。

        为什么落在每步 user 尾部而不是 system：`_pending_local_materials` 扫的是盘上
        `source/library/reference` 与 `data/literature.json`（E 另看 `code/exp/`）——
        A 收编一份、E 新落一份程序，读数就该在下一拍变；放进 system 会被
        `_system_at_step` 判成漂移并破掉前缀缓存，而 system 里 `{{workspace_root}}` 又
        被 `promptstability.split_facts` 换成了指路语（闭包拿到占位语就永远扫不到盘）。
        开场快照也不行：收编后「未收编材料=0」不会消失、E 新程序看不见。

        根用真实 `self.workspace_root`（与 `facts["workspace_root"]` 同源；没有就退回
        store 根）。三态由 `AP.workspace_reading_block` 保留；这里只把"读数函数自己
        抛错"也念成「没查成」，绝不静默折成「没有」。
        """
        root = str(self.workspace_root or getattr(self.store, "root", "") or "")
        if not root:
            return ""
        try:
            return AP.workspace_reading_block(root, str(self.role))
        except Exception as exc:  # noqa: BLE001 —— 读数抛错按「没查成」念，不静默
            return (f"{AP.WORKSPACE_READING_HEADER}\n"
                    f"- **未收编的本地材料**：没查成 —— 读数函数抛错"
                    f"（{type(exc).__name__}: {exc}）\n")

    def _manuscript_block(self) -> str:
        """提示词里那段「你名下已登记、还没送 V 的稿」（产出者专用；没有 ⇒ 空串）。

        为什么要有这一段（业主 2026-11-18「谁写稿，谁就对稿负责」）：`_pending_work`
        第 4 条会因为它挡下挂机，可那段 why 只落在 `run.park` / `run.notes` 里 ——
        模型拿到的"多给的一拍"上下文里没有一句话说它为什么被留下、下一步该派谁。
        这一格把同一份读数（`_manuscript_cache`，`_park_gate` 里与 `_pending_work`
        同一拍现读）念进 `_prompt`：逐份给「稿路径 + 正文 sha 前 12 + 等了多久」，
        再给 `agent_f.pending.summon_action` 的 `task`（谁派、派谁、点哪一份稿）。

        三态：读数没查成 ⇒ 明写「没查成」，不折成「没有待签的稿」；不是产出者 /
        0 份 ⇒ 空串（不往 M / G / H 的上下文里塞与它无关的噪音）。
        """
        reading = getattr(self, "_manuscript_cache", None)
        if not isinstance(reading, Mapping):
            return ""
        items = [dict(x) for x in (reading.get("items") or ()) if isinstance(x, Mapping)]
        if not reading.get("checked", True):
            return ("【送审读数没查成】" + str(reading.get("why") or "没查成")
                    + "\n- 这一拍不把它读成「没有待签的稿」（没查成 ≠ 没有）："
                    "先查工作区里的稿与签，再决定派不派 V。\n")
        if not items:
            return ""
        from .agent_f import pending as _FP

        lines = ["【你名下已登记、V 签还没到的稿（这一拍不许当无事可做）】"]
        for one in items[:6]:
            lines.append("- " + _FP.manuscript_cell_text(one))
            task = str(dict(one.get("next_action") or {}).get("task") or "")
            if task:
                lines.append("  下一步：" + task)
        if len(items) > 6:
            lines.append(f"- 另有 {len(items) - 6} 份见 `F.step` 的 `delivery.unfinished`。")
        lines.append("派 V 是产出者自己的动作（谁写稿谁负责）：这一拍就派，别等下一轮。")
        return "\n".join(lines) + "\n"

    def _write_menu_block(self) -> str:
        """提示词里那段「成文这道门」（M 专用；非论文任务 / 已有论文包 ⇒ 空串）。

        ## 为什么要有这一段（2026-12-02，真机第二趟）

        47 步里 35 步（74.5%）在轮查，一次 G 都没派、`out/report/ASSET-BASIS.json` 没写、
        `out/package/` 一个字都没有；而 M 在 10:07:58 那一拍的 reasoning 里逐字写着要交
        `ACCEPTANCE-TARGETS.json` / `ACCEPTANCE.md` / `ASSET-BASIS.json` / "the paper (G)"
        —— 同一段的 `Options:` 清单里却只有"再一轮轮查 / 批量销号 / 等三个 D"。
        取证结论是「它的行动菜单里没有『成文』这一项」，不是「没东西可派」
        （`temp/forensic-r2/REPORT.md` §问4）。

        处方因此是**读数**不是闸：`writemenu.write_menu` 把三条触发条件、
        「派 G 成文是不是下一步的默认动作之一」、以及「还缺什么才能收工」念给它。
        非论文任务 / 已有论文包的那一档返回空串 —— 不新增任何"必须派 G"的硬闸，
        非论文任务照旧可以一路做到收工。

        三态：题面读不成 / 论文包没查成 / 成文依据读不出来，都按"没查成"念，
        不折成"不要论文"或"没有包"。
        """
        if str(self.role) != S.CONDUCTOR_ROLE:
            return ""
        store = getattr(self, "store", None)
        root = str(getattr(store, "root", "") or self.workspace_root or "")
        if not root:
            return ""
        from . import writemenu as _WM

        try:
            reading = _WM.write_menu(getattr(self, "task_text", ""), store, root,
                                     closing_consulted=closing_gate_consulted(
                                         self).get("consulted"))
        except Exception as exc:  # noqa: BLE001 —— 这一屏读不成不许拦住这一拍
            return (f"【成文这道门】这一屏没查成（{type(exc).__name__}: {exc}）⇒ "
                    "别据此认为「不需要成文」，下一拍重读一次。\n")
        return _WM.render_write_menu(reading)

    def _concept_block(self) -> str:
        """提示词里那段「零引用概念（收工读数）」（B 专用；没有 external_lit 概念 ⇒ 空串）。

        为什么要有这一段：真机第二趟 `statements` 从 29 涨到 176，新增的 140 条
        `origin=external_lit` 概念**一条都没进依赖面** —— 文献抽取本身是设计，
        "抽完不落用途"是缺陷（`temp/forensic-inherit/REPORT.md` Q3）。
        这一段只做两件事：点名零引用的那一批（条数 + 前 5 个号），并把
        "下一轮只为将被用到的概念落行"写成约束。

        三态：两张表任一读不出来 ⇒ 明写「没查成」，不折成「零引用 0 条」。
        """
        if str(self.role) != "B":
            return ""
        store = getattr(self, "store", None)
        if store is None:
            return ""
        from . import conceptusage as _CU

        try:
            reading = _CU.concept_usage(store)
        except Exception as exc:  # noqa: BLE001 —— 读不成按没查成念
            reading = {"checked": False,
                       "why": f"概念读数没跑成（{type(exc).__name__}: {exc}）"}
        return _CU.render_concept_block(reading)

    def _pending_work(self, mailbox: Mapping[str, Any]) -> dict[str, Any]:
        """本趟"手上有活吗"的读数（`_park_gate` 第三个判据的输入）。

        口径（业主 2026-10-27：「计时器不阻塞智能体动作，智能体可在多计时器同时存在时
        继续手上工作」）—— 有活 = 下列任一条为真：

        1. 这一拍有新投递（板项 / 留言 / 唤醒被消费 / 「最近被撤销的项」）：那几段话
           就在这一步的上下文里，模型得读它；
        2. 我名下有未消的板项（`conductor.open_items_of`）：那是等着我处置的事；
        3. 有子代理刚刚落定、它的产出一句都没被消费（`mailbox["children"]["settled"]`）；
        4. 名下有「已登记、V 签还没到」的稿（`_manuscript_pending`）：那是等着产出者
           自己派 V 的活 —— 真机 INV7 的两次 park 正是漏了这一条。这一条按「谁写稿」
           判（F / E / B 三族的产出者都算），不再只对 F 生效（业主 2026-11-18）。

        三条都不成立才叫"本趟确实无事可做"。刻意不把"有计时器"算成"有活"
        （那正是改前的错），也不把"名下有在飞的子代理"算成"有活"（子代理都在等 ⇒
        无事可做，见 ③ 的第二条）。
        """
        out: dict[str, Any] = {"checked": True, "busy": False, "why": [],
                               "items": [], "delivered": 0,
                               "manuscripts": {"checked": True, "count": 0, "items": [],
                                               "why": "", "problems": [], "producer": ""}}
        delivered = len(mailbox.get("item_ids") or ()) + len(mailbox.get("msg_ids") or ())
        delivered += len(mailbox.get("wake_ids") or ())
        # 「最近被撤销」也是这一拍的新投递：那一段话已经在上下文里，模型得读它。
        # 不算进它会把"名下那条被撤了"压到下一次唤醒之后才被看到 —— 而这一格的
        # 全部意义就是"撤销之后真能提醒到"（业主 2026-11-06）。
        delivered += len(mailbox.get("revoked_ids") or ())
        out["delivered"] = delivered
        if delivered:
            out["busy"] = True
            out["why"].append(f"这一拍新投递了 {delivered} 条（板项/留言/唤醒）")
        items: list[str] = []
        if self.conductor is not None and str(self.my_task_id or ""):
            try:
                open_items = self.conductor.open_items_of(str(self.my_task_id))
                # K9：加「地址投给我这个实例」的那一格（实例不在飞时落下的义务）。
                look_for = getattr(self.conductor, "open_items_for", None)
                my_instance = str(loop_instance(self).get("instance") or "")
                if callable(look_for) and my_instance:
                    open_items = list(open_items) + list(look_for(self.role, my_instance))
                items = [str(r.get("task_id") or "") for r in open_items if r.get("task_id")]
                items = list(dict.fromkeys(items))
            except Exception as exc:  # noqa: BLE001 - 读不成是"没查成"，按有活处置
                out["checked"] = False
                out["busy"] = True
                out["why"].append(f"未消项读不成（{type(exc).__name__}: {exc}）")
            else:
                out["items"] = items
                if items:
                    out["busy"] = True
                    out["why"].append(f"名下还有 {len(items)} 条未消的板项")
        settled = list((mailbox.get("children") or {}).get("settled") or ())
        if settled:
            out["busy"] = True
            out["why"].append(f"有 {len(settled)} 条子产出刚落定、还没被用")
        # ---- 第 4 条（INV7 / 业主 2026-11-18）：产出者名下已登记、还没送 V 的稿 ----
        manuscripts = self._manuscript_pending()
        out["manuscripts"] = dict(manuscripts)
        if not manuscripts.get("checked", True):
            out["checked"] = False
            out["busy"] = True
            out["why"].append("已登记稿读数没查成（"
                              + str(manuscripts.get("why") or "没查成")
                              + "）⇒ 这一拍不按「无事可做」处置")
        elif int(manuscripts.get("count") or 0) > 0:
            out["busy"] = True
            out["why"].append(
                str(manuscripts.get("why") or "名下有已登记、还没送 V 的稿")
                + "（派 V 才算交差；这一拍不许挂机）")
        out["why_text"] = "；".join(out["why"]) or "这一拍没有新投递、没有未消项、没有待消费的子产出"
        return out

    def _return_reading(self, *, parked: Mapping[str, Any], wakes: Mapping[str, Any],
                        run: "AgentLoop.LoopRun",
                        work: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """要不要返场这一件事的唯一判据（`_park_gate` 的第 ③ / ④ 两支都从这里取结论）。

        ## 为什么要有这一处

        两条口径正面相撞："派活是可抢占的：派完下一拍要给模型一次回合"，与
        "无事可做就挂在时钟上"。撞点不是某一条判据写错了，而是"返场"这件事没有落点：
        `_pending_work` 的三条判据（新投递 / 未消项 / 待消费的子产出）按定义都不含
        "我刚派出去、此刻还在跑的那一批"，于是派活之后的每一拍都读成"无事可做"，
        第 ④ 支把整个派活窗口挂掉。第 ③ 支的形态同族：孩子回来那一拍按"无事可做"跳过
        （那一档本身是对的），而下一拍又因为"还有一条 waiter 在飞"落回第 ④ 支去睡 ——
        那一批的产出已经在上下文里，却要再等一个 `PARK_SLICE` 才被读到。

        ## 输入三样

        1. 这一拍有没有新事：`work`（`_pending_work` 的读数，原样带进来）；
        2. 我是不是在等我这一趟刚派出去的活：`parked` 的 waiter 与 `self._child_handles`
           这条结构账的交集。为什么只认结构账、不认 `wait_for` 的表象：模型自己起的那条
           `wait_for=task:<历史子>` 长得一模一样（`tests/test_park_is_a_real_stop.py`
           第 3 条就是它），但那是"等别人"，不是"等我自己刚派的"；
        3. 那些子此刻什么状态：`_children_running()` 的现读（句柄那一层，不是台账快照）。

        ## 两个调用点

        这一处判据有两个读者，读的都是同一个结论 `owed`：

        - `_deliver_mailbox`（投递之前）：那一拍"等不等子"就由它决定
          （`_should_wait_for_children` 只读这里的 `owed`）；
        - `_park_gate`（投递之后）：那一拍"调不调模型"由它决定（第 ③b 支）。

        两个读者的输入差一格：`_deliver_mailbox` 调得早，投递读数（`work`）还没算出来，
        于是 `work` 省掉（`new_work` 那一格只是读数，判 `owed` 一个字都不读它）。
        `owed` 的三个来源（结构账 / `run.steps` / `return_owed`）两边读的是同一份，
        中间只可能有一件事变：孩子在投递这一步里落定 —— 那只会把"欠"读成"不欠"
        （不会反过来），于是返场那一拍要么先发生，要么带着已落定的产出问模型，
        不会出现"该返场却没返场还多睡一觉"。

        ## 输出

        - `owed_batch`：这一批我派的子此刻还在跑，而派活之后还没有过一拍模型回合
          （`run.steps` 里最近一步仍是那次派活 ⇒ 这一批一次回合都没给过）；
        - `owed_wake`：上一拍是"等谁"的唤醒、而那条唤醒点名的正是我派的子 —— 那一拍
          按第 ③ 支跳过（不调模型），于是这一拍必须补上模型回合；
        - `owed = owed_batch or owed_wake`：这一拍不算"无事可做"，要返场。

        "这一批已经给过回合"由 `run.park["return_given"]` 记（写侧在 `_park_gate` 尾部）：
        给了就销账，于是每批只返场一次，之后照旧按挂机口径走。

        三态：句柄账读不成 ⇒ `checked=False`（读不成不许折成"没有欠的那一拍"）。
        """
        out: dict[str, Any] = {
            "checked": True, "owed": False, "owed_batch": False, "owed_wake": False,
            "why": "", "own": [], "own_running": [], "task_waiters": [],
            "own_waiters": [], "all_task_waiters": False, "woke_own": [],
            "woke_children": [], "new_work": bool((work or {}).get("busy")),
            "return_owed": [], "batch_step": -1,
        }
        # ---- 这一趟派出去、句柄还挂着的那些子（"这一批是我这一趟刚派的"的唯一证据）
        own: list[str] = []
        try:
            for rec in list(self._child_handles):
                handle = rec.get("handle")
                if handle is None:
                    continue
                if str(rec.get("kind") or "") == "summon_many":
                    for row in handle.dispatched() or ():
                        tid = str((row or {}).get("task_id") or "")
                        if tid and tid not in own:
                            own.append(tid)
                else:
                    tid = str(getattr(handle, "task_id", None) or "")
                    if tid and tid not in own:
                        own.append(tid)
            running_now = set(self._children_running())
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            out.update(checked=False,
                       why=(f"派活句柄账读不成（{type(exc).__name__}: {exc}）"
                            "⇒ 这一格不判返场（读不成不是「不欠回合」）"))
            return out
        out["own"] = list(own)
        out["own_running"] = [tid for tid in own if tid in running_now]
        # ---- 这一拍的 waiter 是不是"全都在等子"（第 ④ 支"挂着等谁"那一半的前提）
        bad_waiter = False
        task_waiters: list[str] = []
        for row in parked.get("waiters") or ():
            raw = str(row.get("wait_for_resolved") or row.get("wait_for") or "")
            try:
                kind, ref = CLK.parse_wait_for(raw)
            except Exception:  # noqa: BLE001 —— 解析不了就不把它算成"等子"
                bad_waiter = True
                continue
            if str(kind) != "task":
                bad_waiter = True
                continue
            task_waiters.append(str(ref))
        out["task_waiters"] = task_waiters
        out["all_task_waiters"] = bool(task_waiters) and not bad_waiter
        out["own_waiters"] = [tid for tid in task_waiters if tid in own]
        all_own = bool(out["all_task_waiters"]) and len(out["own_waiters"]) == len(task_waiters)
        # ---- 这一批派出去之后给过模型回合没有（`run.steps` 里最近一步还是不是那次派活）
        steps = list(getattr(run, "steps", ()) or ())
        batch_step = -1
        for i, step in enumerate(steps):
            if str(getattr(step, "shape", "") or "") not in ("summon", "summon_many"):
                continue
            result = getattr(step, "result", None)
            if not isinstance(result, Mapping):
                continue
            if result.get("preempted") or result.get("preemptible"):
                batch_step = i
        out["batch_step"] = batch_step
        beat_given = batch_step >= 0 and batch_step < len(steps) - 1
        out["owed_batch"] = bool(all_own and out["own_running"] and not beat_given)
        if out["owed_batch"]:
            out["why"] = (f"派活之后还没给过模型回合：这一批 {len(out['own_running'])} 项"
                          f"还在跑（{'、'.join(out['own_running'][:6])}），这一拍的 waiter "
                          "全是在等它们 ⇒ 这一拍返场问模型一次，下一拍起才按挂机口径走")
        # ---- 上一拍是"等谁"的唤醒、点名的正是我派的子 ⇒ 这一拍补上那个回合
        owed_ids = [str(x) for x in (run.park.get("return_owed") or ()) if str(x)]
        out["return_owed"] = owed_ids
        out["owed_wake"] = bool(owed_ids)
        if out["owed_wake"] and not out["owed_batch"]:
            out["why"] = (f"上一拍是等谁的唤醒（{'、'.join(owed_ids[:4])} 回来）—— 那一拍"
                          "按 ③ 跳过，那一批的产出现在就在上下文里 ⇒ 这一拍返场问模型"
                          "（不许再睡一拍）")
        # ---- 这一拍消费到的唤醒点的是不是我派的子（第 ③ 支据此记那一笔"欠"）
        known = set(own) | {str(x) for x in (run.park.get("own_children") or ()) if str(x)}
        woke_own: list[str] = []
        for row in wakes.get("park") or ():
            raw = str(row.get("wait_for") or "")
            try:
                kind, ref = CLK.parse_wait_for(raw)
            except Exception:  # noqa: BLE001 —— 解析不了就不算"我派的子"
                continue
            if str(kind) == "task" and str(ref) in known and str(ref) not in woke_own:
                woke_own.append(str(ref))
        out["woke_own"] = woke_own
        out["woke_children"] = woke_own
        out["owed"] = bool(out["owed_batch"] or out["owed_wake"])
        if not out["owed"] and not out["why"]:
            out["why"] = ("不欠模型回合：这一批已经给过回合，或者这一拍挂着的不是这一趟"
                          "派的活（那是等别人，按 p206 挂机）")
        return out

    def _empty_scene_reading(self, *, pending_timers: Sequence[str],
                             parked: Mapping[str, Any], want: Mapping[str, Any],
                             work: Mapping[str, Any], back: Mapping[str, Any],
                             research: Mapping[str, Any], tree: Mapping[str, Any],
                             last_shape: str = "") -> dict[str, Any]:
        """「这一拍是不是空场」的唯一判据（`_park_gate` 第 ⑥ 支的输入）。

        空场 = 下列全部成立：
        - 一条待发计时器都没有（`pending_timers` 空）；
        - 一条"等谁"的 parked waiter 都没有、也没有 wait_any 意图；
        - 这一拍没有新投递 / 未消板项 / 待消费子产出（`work.busy` 为假）；
        - 不欠返场（`back.owed` 为假）；
        - 名下没有在跑的下级（读不成 ⇒ 不算空场，不误收口）；
        - 研究未尽读得成且为假、整棵树读得成且不忙（M 那份守卫的同一口径）；
        - 上一拍是 `note`：只有"自述笔记"这一个形状什么都没发生（不落台账、不派活、
          不投递、不结束这一趟）。`tool` / `summon` / `message` / `handoff` 都是动作，
          不能从"世界此刻没有待办"推出"模型没有下一步"；`invalid`（坏 JSON）与
          `final`（收工被拒）各有自己的判停/收工闸，不许被这一支抢先改写结论；
          第一拍（还没有步）也留给模型。

        三态：任何一格读不成 ⇒ `checked=False` + `why`，调用方按"照常问模型"处置。
        返回 `{checked, empty, why, children}`。
        """
        why: list[str] = []
        # 空场只接住"不做事"的那一拍：上一拍必须是 `note`（自述笔记 —— 既不落台账、
        # 不派活、不投递、也不结束这一趟）。动作那一族（`tool` / `summon` / `summon_many` /
        # `message` / `handoff`，见 `SHAPES`）都是"做了点什么"的形状：一次 `tool` 可能正是这一步的
        # 全部工作（读一份材料、退一个子代理、调一次收工门），从"世界此刻没有待办"
        # 推不出"模型没有下一步"。2026-12-11 的全量实测证明旧口径（只排除
        # invalid/final/ask_user）会截断仍在正常走脚本的运行：13 条循环判据、20 条
        # A/F 彩排、15 条 C9/C10 彩排因此变红 —— C10 的 M 在调 `conductor.closing`
        # 之前就被截成 `final`，收工门整段被绕过（那不是"受控收口"，是静默放行）。
        # `invalid` / `final` / `ask_user` 各有自己的判停/收工闸，同样不在这里收。
        if last_shape != "note":
            return {"checked": True, "empty": False, "children": [],
                    "why": (f"上一拍形状是 {last_shape or '（还没有步）'} ⇒ "
                            "不按空场收口（只有 note 是'什么都没发生'的形状；"
                            "动作形状各有自己的判停/收工闸）")}
        if pending_timers:
            why.append(f"还有 {len(pending_timers)} 条计时器没回来")
        if int(parked.get("count") or 0):
            why.append(f"还挂着 {int(parked.get('count') or 0)} 条等谁的计时器")
        if bool(want.get("requested")):
            why.append("有 wait_any 意图")
        if bool(work.get("busy")):
            why.append(f"手上有活（{work.get('why_text')}）")
        if bool(back.get("owed")):
            why.append("欠模型一个返场回合")
        if bool(research.get("pending")):
            why.append("研究未尽")
        if not bool(research.get("checked", True)):
            return {"checked": False, "empty": False, "children": [],
                    "why": f"研究未尽读数没查成（{research.get('reason') or '没查成'}）"}
        if not bool(tree.get("checked", True)):
            return {"checked": False, "empty": False, "children": [],
                    "why": (f"整棵树读数没查成（{tree.get('reason') or '没查成'}）")}
        if bool(tree.get("busy")):
            why.append(f"整棵树还有人在干活（{tree.get('why_text') or '忙'}）")
        if why:
            return {"checked": True, "empty": False, "children": [],
                    "why": "；".join(why)}
        try:
            children = [str(x) for x in self._children_running() if str(x)]
        except Exception as exc:  # noqa: BLE001 —— 读不成按"有孩子在跑"处置
            return {"checked": False, "empty": False, "children": [],
                    "why": (f"在飞子句柄账读不成（{type(exc).__name__}: {exc}）⇒ "
                            "不按空场收口")}
        if children:
            return {"checked": True, "empty": False, "children": children,
                    "why": f"名下还有 {len(children)} 个在跑的下级"}
        return {"checked": True, "empty": True, "children": [], "why": "空场"}

    def _park_gate(self, *, step: int, run: "AgentLoop.LoopRun",
                   mailbox: Mapping[str, Any]) -> dict[str, Any]:
        """这一拍调不调模型 —— 挂机/交差那一支的唯一判据（`_deliver_mailbox` 之后调）。

        ## 口径（计时器不阻塞智能体动作）

        有计时器不等于要停：智能体可在多计时器同时存在时继续手上工作，直到它认为
        无事可做时，才启动计时器"等待任意计时器返回"。于是判据是下面五条：

        1. 本趟显式要求过"等待任意计时器返回"（`clock.request_wait_any`）且确实还有计时器
           没回来 ⇒ 挂机（不调模型），到任一计时器返回/事件到达再醒；
        2. 同样显式要求过等，而一条计时器都没有 ⇒ 交差：向父代理报告
           （`_hand_off`），由父代理把它记为静默；
        3. 这一拍消费到的是"等谁"的唤醒（`_take_wakes` 已经消费过）⇒ 这一拍不调模型：
           唤醒带来的那段话已经在 `messages` 里，下一拍问它就行；
        4. 没有显式要求等、但有计时器没回来、且本趟确实无事可做
           （`_pending_work` 三条都不成立）⇒ 挂机；
        5. 其余（手上有活 / 读数读不成）⇒ 照常 `ask_step`。计时器在后台继续走，到点只落
           唤醒标记 —— 这一条就是"计时器不阻塞动作"。

        第 ③ 与第 ④ 两支共用一个入口：返场。判据只有一处（`_return_reading`）：
        这一拍要等的那一批是不是我这一趟刚派出去、此刻还在跑的子，而派活之后还没给过
        模型回合（或者上一拍是它们的唤醒、被第 ③ 支跳过了）⇒ 这一拍不算"无事可做"，
        先问模型一次。给过就记进 `run.park["return_given"]`，之后照旧按第 ④ 支挂机 ——
        于是"派完下一拍给一个回合"与"无事可做就挂机"落在同一处判据上，而不是两条口径
        各说各话。

        只按"本趟有 parked waiter 就不调模型"来判，会把"父代理一边等子、一边手上有活"
        也停住；判据 ③a 钉的就是这一条（起表 + 有活 ⇒ 仍要调模型）。

        ## 轮查的挂点

        第 ① 与第 ④ 两支在睡之前先调 `_arm_patrol_timer`：这两支是全仓仅有的"这一拍真的
        不调模型、要挂在时钟上"的地方，也就正好是"无事可做"唯一判得出来的那一处。
        恰好一条与非 M 不挂的规则在 `clock.start_patrol_timer` 一处实现（这里只带读数）。

        第 ② 支（交差）刻意不挂：无事可做且无计时器就是交差，而轮查是"还有计时器时
        怎么等"的那一档；另外 `clock.request_wait_any` 在零条计时器时会受控拒绝
        （`no_timers_to_wait`），所以第 ② 支在 M 身上只有"起意之后那条表被撤掉"这一种
        来路（见 `tests/test_timers_and_handoff_semantics.py` 的 d 条），不该被轮查掩盖。

        ## 第 ⑥ 支：空场受控收口（2026-12-11 审计 §5-3）

        上面五支都不命中的"零计时器 + 零 wait_any 意图 + 零待办 + 零下级"落到这里：
        连数 `EMPTY_SCENE_LIMIT` 拍仍是空场 ⇒ `decision="idle"`（与第 ③ 支的空闲唤醒
        同一档），由 `run()` 以 `final` 收口。判定本体在 `_empty_scene_reading`；
        读不成（研究 / 整树 / 子句柄账）一律不算空场，照常问模型。

        返回 `{skip_model, decision, woke_reason, waited_sec, reason, ...}`；`decision` 是
        `park` / `woke` / `handoff` / `run` 四档（进 `agent_park` 事件与 `run.park` 的读数）。
        `patrol` 那一格只在挂机的两支里有（`mounted` / `skipped` 说清这一拍挂没挂、为什么）。
        """
        wakes = self._wake_readings(mailbox.get("wake_ids") or ())
        parked = self._park_reading()
        want = self._wait_any_reading()
        work = self._pending_work(mailbox)
        # 这一拍「已登记、还没送 V」的读数：与 `_pending_work` 第 4 条同一份，
        # 供 `_prompt` 念给模型（改前它只进 `run.park` / `run.notes` ⇒ 见 `_manuscript_block`）。
        self._manuscript_cache = dict(work.get("manuscripts") or {})
        back = self._return_reading(parked=parked, work=work, wakes=wakes, run=run)
        # ---- 「研究未尽」这一档：挂机的前提是"无事可做"，
        # 而"无事可做"的三条判据（新投递 / 未消板项 / 待消费子产出）都只问
        # "有没有人找我"，不问"盘上的研究做完了没有"。于是 D 交了候选族、statements
        # 还是 0 的时候，M 每一拍都读成无事可做 ⇒ 每 20 分钟醒一次再 park。
        # 判据本体在 `researchpending.pending_reading`（纯读、可复核）；这里只消费它的结论。
        research = self._research_reading()
        self._research_cache = research
        # ---- 「整棵树有没有人在干活」：研究未尽这一档的第二个输入。
        # 只读既有读数（`_tree_busy_reading` → `Conductor.activity_snapshot`），
        # 只对 M 读（这一档只挡 M；非 M 的挂机口径一个字不动）。
        tree: dict[str, Any] = (
            self._tree_busy_reading() if str(self.role) == S.CONDUCTOR_ROLE
            else {"checked": True, "busy": False, "working": [], "unfinished": [],
                  "unfinished_count": 0, "stale_items": [], "stale_count": 0, "unknown": [],
                  "excluded": {"task_id": "", "role": "", "state": ""},
                  "why_text": "非 M：这一档不读", "reason": ""})
        self._tree_cache = tree
        pending_timers = list(want.get("pending") or ())
        out: dict[str, Any] = {"skip_model": False, "decision": "run", "woke_reason": "",
                               "waited_sec": 0.0, "reason": "",
                               "parked": int(parked["count"]),
                               "wait_any": bool(want.get("requested")),
                               "timers": pending_timers,
                               "pending_work": bool(work.get("busy")),
                               "work_reason": str(work.get("why_text") or ""),
                               "manuscripts": dict(work.get("manuscripts") or {}),
                               "research": {"checked": bool(research.get("checked")),
                                            "pending": bool(research.get("pending")),
                                            "fingerprint": str(research.get("fingerprint") or ""),
                                            "counts": dict(research.get("counts") or {}),
                                            "next_action": (dict(research.get("next_action") or {})
                                                            or None),
                                            "gaps": [dict(g) for g in (research.get("gaps") or ())
                                                     if isinstance(g, Mapping)]},
                               "tree": dict(tree),
                               "tree_busy": bool(tree.get("busy")),
                               "tree_checked": bool(tree.get("checked")),
                               "research_blocked": False,
                               "research_stalled": False,
                               "research_streak": 0,
                               "waiters": [str(w.get("timer_id") or "")
                                           for w in parked["waiters"]],
                               "reentry": bool(back.get("owed")),
                               "reentry_reason": str(back.get("why") or ""),
                               "own_children": list(back.get("own_running") or ()),
                               "checked": bool(wakes["checked"] and parked["checked"]
                                               and want["checked"] and work["checked"]
                                               and back.get("checked", True))}
        # ---- 第 ⑥ 支的输入：这一拍是不是空场（零计时器 + 零等谁 + 零待办 + 零下级）
        _steps = list(getattr(run, "steps", ()) or ())
        empty_scene = self._empty_scene_reading(
            pending_timers=pending_timers, parked=parked, want=want, work=work,
            back=back, research=research, tree=tree,
            last_shape=str(getattr(_steps[-1], "shape", "")) if _steps else "")
        out["empty_scene"] = bool(empty_scene.get("empty"))
        out["empty_checked"] = bool(empty_scene.get("checked"))
        out["empty_reason"] = str(empty_scene.get("why") or "")
        if not empty_scene.get("empty"):
            # 只要出现任何一件"有活"的事，连着的空场计数就断（与 `idle_wake_streak` 同族）。
            run.park["empty_scene_streak"] = 0
        if not out["checked"]:
            why = (parked.get("reason") or want.get("reason")
                   or wakes.get("reason") or work.get("why_text") or "没查成")
            reason = (f"挂机/等待意图读数没查成（{why}）⇒ 照常问模型，"
                      "不把「没查成」当成「没在等」")
            out["reason"] = reason
            run.notes.append(f"挂机读数：{reason}")
        elif want.get("waiting") and pending_timers:
            # ① 显式要求等 + 还有计时器 ⇒ 挂机
            # ---- 但"无事可做"是这一支的前提（业主口径：「如果已无事可做且无计时器，这意味
            # 着它交差了」），所以先看这一拍有没有活：有新投递（留言 / 板项 / 子产出）或名下
            # 有未消项 ⇒ 它有活，不挂，先给模型一拍。
            # 为什么这一格以前缺（2026-10-28 真机）：第 ① 支从不看 `_pending_work`，而第 ④ 支
            # 看（`elif parked["count"] and not work.get("busy")`）⇒ 同一件事在两条挂机支上
            # 两套口径：隐式挂机会被新投递打断，显式"等任意计时器返回"不会。页面上因此出现
            # "待机 + 未读 2"：留言被 `_deliver_mailbox` 投进上下文之后，模型要等到计时器
            # 到点才有下一拍 —— 而业主的原话是"无事可做才挂"，"这一拍有新留言"正是有事可做。
            if work.get("busy"):
                out.update(skip_model=False, decision="run",
                           reason=(f"它要求等任意计时器返回，但这一拍有活"
                                   f"（{work.get('why_text')}）⇒ 不挂机，先给模型一拍"))
                run.notes.append("等任意计时器时被打断：" + str(work.get("why_text") or ""))
            else:
                # ---- 「研究未尽」先问一次（真机 R-mk-infinite-93）：显式要求等也不许把
                # 这一拍睡过去。判据与告警的记账只在 `_research_guard` 一处。
                guard = self._research_guard(step=step, run=run, reading=research,
                                             tree=tree)
                self._note_research_gate(out, guard)
                if guard.get("blocked"):
                    out.update(skip_model=False, decision="run",
                               reason=str(guard.get("reason") or ""))
                    run.notes.append("研究未尽 ⇒ 不挂机：" + str(guard.get("reason") or ""))
                else:
                    # ---- 无事可做、要挂机等的那一下：先把下一轮轮查计时器挂上（业主
                    # 2026-10-27 傍晚：「M 无事可做后启动轮查计时」）。恰好一条由
                    # `clock.start_patrol_timer` 保证（`skipped="already"` 是常态）；
                    # 这里只把读数带回 `run.park`。
                    patrol = self._arm_patrol_timer()
                    run.park["patrol"] = patrol
                    if patrol.get("mounted"):
                        run.notes.append(f"轮查：{patrol.get('reason')}")
                    slept = self._park_sleep_once(run=run, parked=parked)
                    # 允许 park 的那一档要贴出"为什么可以睡"的读数（业主 2026-11-06）：
                    # 这一档能走到这里，要么研究已收工，要么整棵树有人正在干活。
                    gate_note = (str(guard.get("reason") or "")
                                 if guard.get("tree_busy") else "")
                    out.update(skip_model=True, decision="park",
                               waited_sec=float(slept.get("waited_sec") or 0.0),
                               patrol=patrol,
                               reason=((str(slept.get("reason") or "") or
                                        f"它要求等任意计时器返回：还有 {len(pending_timers)} 条没回来"
                                        "（这一拍不调模型）")
                                       + (f"；{gate_note}" if gate_note else "")))
                    run.park["skip_calls"] = int(run.park.get("skip_calls") or 0) + 1
                    run.park["wait_any"] = True
        elif want.get("requested") and not pending_timers:
            # ② 显式要求等 + 一条计时器都没有 ⇒ 无事可做 ⇒ 交差
            #
            # 2026-12-03（真机 `projects/task-hw-loc-1` 的 `cut_off_by_parent`）：这一档
            # 少看了一件东西 —— 名下还有在跑的下级。现场：M 最后一拍说「只剩 t-000013
            # 一条主战线在飞…挂机等它收口」，下一拍走进这里；交差账自己记着
            # `children=["t-000013"]`、`timers=["tm-000102"]`（只剩兜底表）；父代理退场
            # 结算随即把孩子写成 `cut_off_by_parent`（结果未知、产出没并进来）⇒ 整趟没有
            # 论文包。「无事可做」不含"我自己的孩子在跑"：那是**有事在等**。
            # 这一档只把交差换成给模型一拍（让它挂表 / 轮查 / 收口），不新造终止态。
            _running_children: list[str] = []
            try:
                _running_children = [str(x) for x in self._children_running()]
            except Exception:  # noqa: BLE001 —— 读不成按"没有"处理（不因读数拦住交差）
                _running_children = []
            if _running_children:
                out.update(skip_model=False, decision="run",
                           reason=(f"它要求等任意计时器返回，但名下还有 {len(_running_children)} "
                                   f"个在跑的下级（{'、'.join(_running_children[:4])}）"
                                   "⇒ 不是「无事可做」：先给它一拍（挂表 / 轮查 / 收口）"))
                run.notes.append("名下还有在跑的下级 ⇒ 不交差："
                                 + "、".join(_running_children[:4]))
            else:
                # 兜底表在这一档也挂一次（幂等重复）：起跑处已经挂过（每号一条），这里是
                # "这一趟要静默了"那一刻的确认 —— 已有 ⇒ `skipped="already"`，改前语义
                # （交差那一刻保证盘上有一条）一个字没丢。2026-10-29 两次挂死的原因不是
                # "起跑处挂"，而是 `clock.wait_any` 的 `pending` 把兜底表数成了在等的表
                # （见 `_wait_any_reading`）与"活跃期叫醒自己"（见 `loop_is_live`）。
                #
                # 「研究未尽」先挡：研究没做完时，"无事可做 ⇒ 交差"会把整盘活静默地放掉。
                # 这一档只把交差换成"排动作"，
                # 不新造任何终止态。
                guard = self._research_guard(step=step, run=run, reading=research,
                                             tree=tree)
                self._note_research_gate(out, guard)
                if guard.get("blocked"):
                    out.update(skip_model=False, decision="run",
                               reason=str(guard.get("reason") or ""))
                    run.notes.append("研究未尽 ⇒ 不交差：" + str(guard.get("reason") or ""))
                else:
                    self._arm_lifeline_once()
                    out.update(skip_model=True, decision="handoff",
                               reason=("它要求等任意计时器返回，而一条计时器都没有 ⇒ "
                                       "无事可做且无计时器 ⇒ 交差（向父代理报告）"))
                    run.park["handoff_turns"] = int(run.park.get("handoff_turns") or 0) + 1
        elif wakes["park"] and not wakes["timed"]:
            # ③ 这一拍消费到的是"等谁"的唤醒：内容已进上下文，下一拍再问
            reason = str(wakes["park"][-1].get("woke_reason") or "")
            # ---- 无事可做的唤醒趟要收口（2026-12-09，真机 my-research-1）----
            #
            # 第三支按设计"这一拍不调模型、下一拍再问"。但若盘上一直有新的"等谁"唤醒、
            # 而每一拍都没有可做的事，这一支就一拍接一拍地跳过模型：不落结果、不睡、
            # 循环锁一直被占着。计数只数"这一拍除了唤醒本身什么都没有"的那些拍；
            # 到 `IDLE_WAKE_LIMIT` 就以 `final` 受控收口（`run()` 那一支 break 并收行）。
            other_delivered = (int(work.get("delivered") or 0)
                               - len(mailbox.get("wake_ids") or ()))
            manuscripts = dict(work.get("manuscripts") or {})
            idle_worth = (other_delivered <= 0
                          and not work.get("items")
                          and not int(manuscripts.get("count") or 0)
                          and not ((mailbox.get("children") or {}).get("settled") or ())
                          and not parked["count"] and not pending_timers
                          and not want.get("waiting") and not research.get("pending"))
            if idle_worth:
                try:
                    idle_worth = not self._children_running()
                except Exception:  # noqa: BLE001 —— 读不成按"有孩子在跑"处置（不误收口）
                    idle_worth = False
            streak = (int(run.park.get("idle_wake_streak") or 0) + 1) if idle_worth else 0
            run.park["idle_wake_streak"] = streak
            if idle_worth and streak >= IDLE_WAKE_LIMIT:
                out.update(
                    skip_model=True, decision="idle", woke_reason=reason,
                    reason=(f"连续 {streak} 拍只消费到「等谁」的唤醒，而没有新投递、"
                            "没有未消项、没有在等谁、没有计时器、研究也尽了 ⇒ "
                            "受控收口（不挂机、不空转、不占着循环锁）"))
                run.park["idle_wake_exit"] = True
                run.park["skip_calls"] = int(run.park.get("skip_calls") or 0) + 1
            else:
                out.update(skip_model=True, decision="woke", woke_reason=reason,
                           reason="这一拍消费到的是等谁的唤醒：内容已进上下文，下一拍再问")
                run.park["woke_turns"] = int(run.park.get("woke_turns") or 0) + 1
                run.park["skip_calls"] = int(run.park.get("skip_calls") or 0) + 1
                run.park["woke_reasons"] = list(run.park.get("woke_reasons") or []) + [reason]
        elif back.get("owed") and not work.get("busy"):
            # ③b 返场：第 ③ 支与第 ④ 支的结论都从这一处判据取（`_return_reading`）。
            # 这一拍之所以"不是无事可做"只有两种来路：这一批是我这一趟刚派出去、此刻还在
            # 跑的子（派活之后还没给过模型回合），或者上一拍是"等谁"的唤醒、那条唤醒点名的
            # 正是我派的子（第 ③ 支跳过了那一拍，产出就悬在上下文里）。
            # 两种都给且只给一拍：给了之后 `run.park["return_given"]` 点名这一批，判据就
            # 不再成立，下一拍起照旧按第 ④ 支挂机（"无事可做 ⇒ 挂机"一个字没丢）。
            reason = str(back.get("why") or "")
            out.update(skip_model=False, decision="run", reason=reason)
            run.notes.append(f"返场（Q22）：{reason}")
        elif parked["count"] and not work.get("busy"):
            # ④ 有计时器在等 + 本趟确实无事可做 ⇒ 挂机
            # ---- 但"无事可做"还要过「研究未尽」这一关：
            # 板上未结项 0 ≠ 研究做完了；`researchpending.pending_reading` 非空 ⇒ 这一拍
            # 不许 park，必须把 next_action 排给模型（提示词那一段由 `_research_block` 拼）。
            guard = self._research_guard(step=step, run=run, reading=research,
                                         tree=tree)
            self._note_research_gate(out, guard)
            if guard.get("blocked"):
                out.update(skip_model=False, decision="run",
                           reason=str(guard.get("reason") or ""))
                run.notes.append("研究未尽 ⇒ 不挂机：" + str(guard.get("reason") or ""))
            else:
                # ---- 第 ① 支同一句话：挂机的那一下才挂下一轮轮查计时器（不是每拍都挂）。
                patrol = self._arm_patrol_timer()
                run.park["patrol"] = patrol
                if patrol.get("mounted"):
                    run.notes.append(f"轮查：{patrol.get('reason')}")
                slept = self._park_sleep_once(run=run, parked=parked)
                note = ""
                if back.get("own_waiters") and not back.get("owed"):
                    # 这一批确实是我派的、确实还在跑，而返场判据这一拍已经不成立了
                    # （那一拍给过）—— 把这句话写进读数，免得读的人再把它当成 Q22 的形态。
                    note = ("（这一批我派出去的子还在跑；返场那一拍已经按判据给过，"
                            "从这一拍起按挂机口径等）")
                out.update(skip_model=True, decision="park",
                           waited_sec=float(slept.get("waited_sec") or 0.0),
                           patrol=patrol,
                           reason=((str(slept.get("reason") or "") or
                                    "挂着等谁且本趟无事可做：这一拍不调模型，睡了就再看" + note)
                                   + ((f"；{guard.get('reason')}")
                                      if guard.get("tree_busy") else "")))
                run.park["skip_calls"] = int(run.park.get("skip_calls") or 0) + 1
        elif parked["count"]:
            # ⑤ 有计时器在等，但手上有活 ⇒ 照常调模型（"计时器不阻塞动作"）
            out["reason"] = (f"有 {int(parked['count'])} 条计时器在后台走，但手上有活"
                             f"（{work.get('why_text')}）⇒ 照常问模型")
        elif empty_scene.get("empty"):
            # ⑥ 零计时器 + 零等谁 + 零待办 + 零下级 ⇒ 受控收口（2026-12-11 审计 §5-3）
            #
            # 这一支不是"交差"（无事可做 ≠ 这件事做完了），也不是"挂机"（没有计时器可挂，
            # 挂机只会把循环锁继续吃在"等下一拍"上）：它走 `decision="idle"` 这一档，
            # 由 `run()` 的同一支以 `final` 收口并收行 —— 与第 ③ 支的
            # `IDLE_WAKE_LIMIT` 同族，只是触发面从"等谁的唤醒"扩到"整拍都空"。
            #
            # 为什么要连数几拍而不是第一拍就收：第一拍仍给盘上的新事实一个机会
            # （模型可能正要在同一拍里起表 / 开项 / 派活）；连到上限仍然什么都没有，
            # 才是"这一趟没有下一步可做了"。
            streak = int(run.park.get("empty_scene_streak") or 0) + 1
            run.park["empty_scene_streak"] = streak
            if streak >= EMPTY_SCENE_LIMIT:
                out.update(
                    skip_model=True, decision="idle", idle_kind="empty",
                    reason=(f"连续 {streak} 拍空场：没有计时器、没有等谁、没有待办、"
                            "名下也没有在跑的下级 ⇒ 受控收口（不挂机、不空转、"
                            "不占着循环锁）"))
                run.park["empty_scene_exit"] = True
                run.park["skip_calls"] = int(run.park.get("skip_calls") or 0) + 1
            else:
                out.update(
                    skip_model=False, decision="run",
                    reason=(f"空场第 {streak} 拍（零计时器 / 零等谁 / 零待办）⇒ "
                            "再给模型一拍（到 "
                            f"{EMPTY_SCENE_LIMIT} 拍照旧空场就受控收口）"))
                run.notes.append(
                    f"空场第 {streak} 拍：{empty_scene.get('why') or '没有下一步可做'}")
        if not out["skip_model"]:
            # 这一拍真的问模型了 ⇒ "连续无事可做"的计数清零（只数连着的那几拍）。
            run.park["idle_wake_streak"] = 0
        # ---- 回模型那一拍：把"等待任意计时器返回"那条意图撤掉（业主 2026-10-27 第三条）
        #
        # 那个意图是一个显式动作（「直到它认为无事可做时，可启动计时器等待任意计时器返回」），
        # 不是一个持续状态：只要这一拍要回模型，它就已经消费完了 —— 要等就再要一次。
        # 不撤的后果是实测过的形态：起意 → 被子代理一句话叫醒 → 循环回模型干活 →
        # 那条意图还挂在账上，于是下一拍"我改主意了、手上有活"仍会被旧意图按回挂机档，
        # 而 `wait_any_reading` 的 `requested` 永远是假（`woke` 非空）⇒ 连交差都判不出来。
        # 撤的动作只在"这一拍真的要调模型"时做：挂机与交差那两档的意图本身就是这次要用的东西。
        if not out["skip_model"] and str(want.get("wait_id") or ""):
            root = self._clock_root()
            me = str(self.my_task_id or "")
            if root and me:
                try:
                    dropped = CLK.cancel_wait_any(root, me)
                except Exception as exc:  # noqa: BLE001 - 撤不掉不许拦住这一拍
                    run.notes.append(f"等待意图没撤成（{type(exc).__name__}: {exc}）")
                else:
                    out["wait_cancelled"] = int(dropped.get("cancelled") or 0)
                    run.park["wait_cancelled"] = int(
                        run.park.get("wait_cancelled") or 0) + out["wait_cancelled"]
                    if not dropped.get("checked"):
                        run.notes.append(
                            f"等待意图没撤成：{dropped.get('reason') or '没查成'}")
        # ---- 返场账（Q22）：这一批"欠模型一拍"的记与销都只在这一处。
        #
        # 记：这一拍消费到的"等谁"唤醒点名的正是我这一趟派的子 ⇒ 下一拍要返场。第 ③ 支
        # 那一拍本身按 p206 不调模型，于是这一笔账是它与"回来之后下一拍必须问模型"之间
        # 唯一的连接（没有它，那一拍会被第 ④ 支接去睡觉）。
        # 销：任何一次真的问了模型的拍都算还过 —— 每批只还一次，之后照旧挂机。
        own_known = {str(x) for x in (run.park.get("own_children") or ()) if str(x)}
        own_known |= {str(x) for x in (back.get("own") or ()) if str(x)}
        if own_known:
            run.park["own_children"] = sorted(own_known)
        if out["skip_model"] and str(out["decision"]) == "woke" and back.get("woke_own"):
            run.park["return_owed"] = list(back["woke_own"])
        elif not out["skip_model"]:
            run.park["return_owed"] = []
        if not out["skip_model"]:
            own_running = {str(x) for x in (back.get("own_running") or ()) if str(x)}
            if own_running:
                given = {str(x) for x in (run.park.get("return_given") or ()) if str(x)}
                run.park["return_given"] = sorted(given | own_running)
            if back.get("owed"):
                run.park["reentry_turns"] = int(run.park.get("reentry_turns") or 0) + 1
                run.park["reentry_reasons"] = list(
                    run.park.get("reentry_reasons") or []) + [str(back.get("why") or "")]
        run.park["decision"] = str(out["decision"])
        # ---- 「研究未尽」那一档的收口读数（与 `agent_park` 事件同源）：
        # 这一拍读到了什么、挡没挡、连续第几次、被放开时告警过没有。
        run.park["research"] = dict(out["research"])
        run.park["research_blocked"] = bool(out["research_blocked"])
        run.park["research_stalled"] = bool(out["research_stalled"])
        run.park["research_streak"] = int(out["research_streak"])
        # ---- 「整棵树有人干活」那一格的收口读数（与 `agent_park` 事件同源）：
        # 除 M 以外谁在飞（`working`）、谁被排除（`excluded`）、除 M 以外还有几条未结项。
        run.park["tree"] = dict(out["tree"])
        run.park["tree_busy"] = bool(out["tree_busy"])
        run.park["tree_checked"] = bool(out["tree_checked"])
        run.park["waiters"] = [
            {"timer_id": str(w.get("timer_id") or ""), "wait_for": str(w.get("wait_for") or ""),
             "purpose": str(w.get("purpose") or ""), "parked_sec": w.get("parked_sec"),
             "parked_steps": w.get("parked_steps"), "parked_calls": w.get("parked_calls")}
            for w in parked["waiters"]]
        run.park["checked"] = bool(out["checked"])
        run.park["timers"] = pending_timers
        run.park["manuscripts"] = dict(out.get("manuscripts") or {})
        if out["skip_model"]:
            SS.append(self.session_root, {
                "kind": PARK_EVENT, "role": self.role,
                "task_id": str(self.my_task_id or ""), "step": int(step),
                "decision": str(out["decision"]), "woke_reason": str(out["woke_reason"]),
                "waited_sec": round(float(out["waited_sec"] or 0.0), 3),
                "parked": int(out["parked"]), "waiters": list(out["waiters"]),
                "wait_any": bool(out["wait_any"]), "timers": list(pending_timers),
                "pending_work": bool(out["pending_work"]),
                "manuscripts": dict(out.get("manuscripts") or {}),
                "research": dict(out["research"]),
                "tree": dict(out["tree"]),
                "tree_busy": bool(out["tree_busy"]),
                "tree_checked": bool(out["tree_checked"]),
                "checked": bool(out["checked"]), "reason": str(out["reason"]),
                # 读模型只放行 `payload`：谁在等（富行）、等多久、为什么、哪条计时器。
                # 富行取自 `run.park["waiters"]`（与事件同源的 `_park_reading` 投影），
                # 顶层 `waiters` 仍是编号串 —— 既有读者一个字不动。
                "payload": _park_event_payload(
                    decision=str(out["decision"]), reason=str(out["reason"]),
                    woke_reason=str(out["woke_reason"]),
                    waited_sec=float(out["waited_sec"] or 0.0),
                    waiters=run.park.get("waiters") or (), timers=pending_timers),
            }, sid=self.sid)
        return out

    def _hand_off(self, *, step: int, run: "AgentLoop.LoopRun") -> dict[str, Any]:
        """交差：无事可做且没有计时器 ⇒ 向父代理报告，父代理把它记为静默。

        业主 2026-10-27 第四条裁定逐字：

            「如果已无事可做且无计时器，这意味着它交差了，需要向父代理报告，父代理把它
              记为静默子代理。」

        三件事，缺一件都不算交差（与 D-52 那两条投递同一族纪律）：

        1. 落一条交差账（`clock.record_handoff`）：`<工作区>/out/clock/handoffs.json` 一行，
           带父的编号 —— 父侧读数（`conductor.handoffs_reading`）就从这个文件来；
        2. 走既有的消息通道报告（`send_message`，subject 是 `clock.HANDOFF_SUBJECT`）：
           父代理的收件箱里那一行就是"孩子交差了"；通道不新造；
        3. 这一趟的收尾读数：`run.handed_off` + `stop_reason="handoff"` + 一句 `final`。

        失败姿态：三件各自记问题、都不抛 —— "报告没送到"与"没交差"必须分得开，
        所以问题写进 `run.notes` 与 `run.handed_off["problems"]`。
        """
        out: dict[str, Any] = {"at": "", "reason": "", "timers": [], "children": [],
                               "handoff_id": "", "reported": False, "problems": []}
        root = self._clock_root()
        me = str(self.my_task_id or "")
        handoff_reason = ("无事可做且没有任何计时器 ⇒ 交差"
                          "（业主 2026-10-27：这正是「交差」的定义）")
        try:
            running = self._children_running()
        except Exception:  # noqa: BLE001 - 读数坏了不许拦住交差
            running = []
        out["children"] = [str(x) for x in running]
        if root and me:
            try:
                waited = CLK.wait_any_reading(root, me)
                out["timers"] = list(waited.get("pending") or ())
            except Exception:  # noqa: BLE001
                out["timers"] = []
            try:
                got = CLK.record_handoff(root, task_id=me,
                                         parent_task_id=str(self.parent_task_id or ""),
                                         role=str(self.role or ""), reason=handoff_reason,
                                         timers=out["timers"], children=out["children"])
                out["handoff_id"] = str(got.get("handoff_id") or "")
                out["at"] = str(got.get("at") or "")
                if got.get("duplicate"):
                    out["problems"].append("这一趟之前已经交过差了（账上是同一条）")
            except Exception as exc:  # noqa: BLE001 - 交差账写不成要如实说
                out["problems"].append(f"交差账没写成：{type(exc).__name__}: {exc}")
            if self.parent_role:
                try:
                    msg_id, problem = send_message(
                        self.session_root, sender=self.role, to=self.parent_role,
                        subject=CLK.HANDOFF_SUBJECT,
                        body=(f"{handoff_reason}。这一趟没有任何未了的计时器，"
                              f"台账号 {me}；账上编号 {out['handoff_id'] or '（没落成）'}"),
                        sid=self.sid, from_task_id=me)
                    out["reported"] = bool(msg_id) and not problem
                    if problem:
                        out["problems"].append(f"交差报告没送到：{problem}")
                except Exception as exc:  # noqa: BLE001
                    out["problems"].append(f"交差报告抛了：{type(exc).__name__}: {exc}")
            else:
                out["problems"].append("没有父的角色 ⇒ 交差报告没送出去（账还是落了一条）")
        else:
            out["problems"].append("没有工作区根或台账号 ⇒ 交差账没落成")
        out["reason"] = handoff_reason
        run.handed_off = dict(out)
        # 交差这一档刻意不新起一个 `stop_reason`：退出码表在 `cli.py`（本轮禁改），
        # 而"新档不登记"会让它静默落进兜底异常档（1）—— 那会把"交差"读成"出错了"。
        # 它是正常收工的一种（`LoopRun.stop_reason` 的缺省值就是 `final`），
        # 区分它的读数是 `run.handed_off` 与 `agent_handoff` 事件。
        run.final = (f"交差：{handoff_reason}。已向父代理报告"
                     f"（交差编号 {out['handoff_id'] or '（没落成）'}；"
                     f"报告{'已送出' if out['reported'] else '没送出'}）。"
                     + ("；".join(out["problems"]) if out["problems"] else ""))
        SS.append(self.session_root, {
            "kind": "agent_handoff", "role": self.role, "task_id": me,
            "step": int(step), "handoff_id": out["handoff_id"],
            "reported": bool(out["reported"]), "parent_task_id": str(self.parent_task_id or ""),
            "timers": list(out["timers"]), "children": list(out["children"]),
            "problems": list(out["problems"]), "reason": handoff_reason,
        }, sid=self.sid)
        return out

    def _monitor_refusal(self, shape: str, payload: Mapping[str, Any], *, step: int) -> str:
        """监控回合的出口限定：这一句该不该被拒（空串 = 放行）。

        D-53 的业主口径是"监控回合只许 watch / guide / 补派 / 收口"，
        理由写在 `draft/146`（"不许在监控回合里开新的研究方向 —— 否则会变成
        用监控回合偷偷做研究"）。它必须是框架闸，不能只写在提示词里：
        提示词是建议，而这一步花的是真钱。

        放行的形状：`tool` 里名字是 `conductor.watch` / `conductor.guide`；
        `summon` / `summon_many`（补派）；`final`（收口）；`note`（写自己的台账 ——
        它什么也不派，不构成"开研究方向"）。其余一律受控拒绝。

        拒信要说三件事（2026-12-09，`monitor_turn_restricted` 20 条）：本回合可用
        哪几类、被拒的这一件是什么、要它就先 finish 再被派 —— 后一句由
        `monitor_redo_text` 统一渲染（与提示块共用同一份可用动作清单）。

        安全阀：连拒 `MONITOR_REFUSAL_LIMIT` 次之后放开，并在 `run.notes` 里留一句
        —— 不然一个把名字写错的模型会在监控回合里被永久拒在原地（拒信不计入
        `bad_json` 那一族，也就没有别的闸去停它）。
        """
        if int(self._monitor_turn_step) < 0 or int(self._monitor_turn_step) != int(step):
            return ""
        if self._monitor_refusals >= MONITOR_REFUSAL_LIMIT:
            return ""
        if str(shape) in MONITOR_TURN_SHAPES:
            if str(shape) != "tool":
                return ""
            name = str(payload.get("name") or "")
            if name in MONITOR_TURN_TOOLS:
                return ""
        self._monitor_refusals += 1
        what = _call_brief(shape, payload) or shape
        rejected = (f"`{payload.get('name')}`"
                    if shape == "tool" and payload.get("name") else what)
        return (f"监控回合的出口限定：{what} 不属于本回合可用的动作 —— "
                "这一回合是被时钟/收件箱唤醒开起来的。"
                + monitor_redo_text(self.role, rejected)
                + f"（第 {self._monitor_refusals}/{MONITOR_REFUSAL_LIMIT} 次被拒；"
                "到上限之后框架会放开这一限制并留一条读数。）")

    def _hear(self, *, step: int = 0, run: "AgentLoop.LoopRun | None" = None
              ) -> list[dict[str, Any]]:
        """听一次新消息 + 新板项：把这次运行期间新到的取出来并登记。

        这里用 `window=None`：这一步的结果会把新到的全部并进去（`heard` 就是它们），
        所以"渲染了多少就标多少"这条纪律在这里等价于"标全部新到的" ——
        与信箱投递点（有窗口、见 `mailbox_digest`）口径一致，只是窗口与落点不同：
        这一处把新到的并进这一步的结果（模型在下一步的 tool 消息里读到），
        信箱那一处把它作为一条独立的增量 user 消息（在下一步的提示词之前）。

        板项那一半（S1i，业主 A3=甲"渲染即 seen"）：未 `seen` 的项与留言同一处取，
        取到什么就标什么（`mark_item_seen`，带 `seen_by`/`seen_step`）——
        于是"挂在父名下的交差通报"在下一步就进得了上下文，而不是等下一次运行。

        2026-10-24（D-52）：这一处也落一条 `agent_mailbox` 事件（`shape="step_tail"`），
        于是"投过没有"在盘上是可复算的 —— 改前板项被标 seen 之后没有任何投递记录
        （真机 `projects/sylow3`：t-000031 / t-000038 的 `seen_step=8` 在会话里找不到
        对应的投递事件，只能靠猜它是哪一步读到的）。
        """
        digest, fresh, problems = inbox_digest(self.session_root, self.role, sid=self.sid,
                                              window=None,
                                              parent_task_id=self.parent_task_id,
                                              parent_role=self.parent_role)
        board_text, board_ids, board_problems = board_digest(
            self.conductor, my_task_id=self.my_task_id, window=None,
            role=self.role, instance=str(getattr(self, "instance", "") or ""))
        if not fresh and not board_ids:
            return []
        problem = mark_delivered(self.session_root, self.role, fresh, sid=self.sid)
        heard: list[dict[str, Any]] = []
        messages, _ = read_messages(self.session_root, self.role, sid=self.sid,
                                    parent_task_id=self.parent_task_id,
                                    parent_role=self.parent_role)
        for m in messages:
            if str(m.get("msg_id")) in fresh:
                heard.append({"id": m.get("msg_id"), "from": m.get("from"),
                              "channel": m.get("channel"), "subject": m.get("subject"),
                              "body": _clip(m.get("body"), 400),
                              # S-G：来源那一格（DSH 的 `source`）—— 没有它，
                              # "这条是孩子交差 / 广播 / 用户的话"在读数上分不开。
                              "source": message_source(m)})
        if problem:
            heard.append({"投递登记失败": problem})
        if board_ids:
            heard.append({"板": _clip(board_text, 1200)})
            for item_id in board_ids:
                state, why = self.conductor.mark_item_seen(item_id, by_task_id=self.my_task_id,
                                                           step=step)
                if not state:
                    heard.append({"板项没标成 seen": f"{item_id}：{why}"})
                else:
                    # 与 mailbox 渲染点同一条规则：停止通知（kind=notice, expects=ack）
                    # 读到即框架代 ack 并落 stop-acked / edge-ack 痕。step-tail 这一路
                    # 原先只标 seen 不 ack；若这一趟随即收工，通知停在 seen、父行无痕，
                    # 收尾的 note_edge_release 就永远判不到"已确认"（2026-12-21 真机现场）。
                    ack_note = self._ack_stop_notice(item_id, step)
                    if ack_note and run is not None:
                        run.notes.append(ack_note)
        heard.extend({"板读取问题": p} for p in board_problems)
        # 投递记录（append-only）：`step_tail` 那一档在续跑重放时不另加消息
        # （这段文字已经在下面那条 tool 消息里了，另加会让重建多一条）。
        tail_text = "\n\n".join(x for x in (
            ("【板】\n" + board_text) if board_ids else "",
            ("【留言】\n" + digest) if fresh else "") if x)
        if tail_text:
            event_problem = record_mailbox_delivery(
                self.session_root, self.role, step=step, shape="step_tail",
                text=tail_text, item_ids=board_ids, msg_ids=fresh,
                task_id=str(self.my_task_id or ""), sid=self.sid)
            if event_problem:
                heard.append({"投递记录没落成": event_problem})
            # 渲染集同源：这一段文字已经进了这一步的 tool 结果 ⇒ 这一趟不必再渲染它。
            self._mailbox_rendered.update(str(x) for x in board_ids)
            self._mailbox_rendered.update(str(x) for x in fresh)
            if run is not None:
                run.mailbox_items.extend(str(x) for x in board_ids)
                run.mailbox_msgs.extend(str(x) for x in fresh)
        return heard

    def _retire_ready_note(self) -> dict[str, Any]:
        """"名下哪几项可以退役了"的就绪读数（只报不动作，业主 T22 与 §1.9）。

        位置：与"板项进上下文"同一处 —— `run` 开头渲染到板项时、以及 `_hear` 拿到板项的那一步。
        为什么不在每一步都算：它要读一次台账快照（代价说明在 `retire_ready` 的 docstring 里），
        而只有"这一步真的读到了板项"时，父才谈得上"要不要退役谁"。

        框架不自动退役（业主逐字：「由父代理决定是否消边」）：这里只把读数并进结果，
        写盘那一步在 `Secretary.retire`（S1k，父说了才做）。读不成也如实并入。
        """
        if self.conductor is None or not str(self.my_task_id or ""):
            return {}
        look = getattr(self.conductor, "retire_ready", None)
        if not callable(look):
            return {}
        try:
            got = look(self.my_task_id)
        except Exception as exc:  # noqa: BLE001 —— 读不成也如实说
            return {"可退役读数没读成": f"{type(exc).__name__}: {exc}"}
        if not isinstance(got, dict) or not got.get("checked"):
            return {"可退役读数没读成": str((got or {}).get("reason") or "读数不是对象")}
        rows = list(got.get("ready") or [])
        if not rows:
            return {}
        return {"可退役": rows}

    def _summarize_for_compaction(self, early: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
        """把被遮蔽的那一段交给模型写摘要（裁定 8乙：机械摘要换成 LLM）。

        返回 `(摘要, 问题)`。三条照 DSH：

        - 送进去的是模型可见的 `content`（三个移植包里 `grep reasoning` 零命中 ⇒
          思维链不进摘要请求：摘要要复述的是"发生了什么"，不是"它当时怎么想的"）；
        - 这次调用记在现成的用量档上 + `note="compaction"`（裁定 12-J=甲：
          不新造 scope、不动 `schema.py`）—— 花销因此可归口，钱不会静默流走；
        - 拿不到摘要（没接线 / 调不通 / 空回复）⇒ 返回问题，不压（warn-and-continue，
          照 DSH 自动路径的姿态）。
        """
        body = "\n\n".join(str(m.get("content") or "") for m in early)
        prompt = f"{COMPACTION_INSTRUCTION}\n\n--- 要压缩的历史 ---\n{body}"
        try:
            call = self.seam.ask(prompt, system=self._compaction_system(), note="compaction",
                                 task_id=str(self.my_task_id or ""))
        except Exception as exc:  # noqa: BLE001 —— 摘要调用抛异常也要如实变成"没压成"
            return "", f"摘要调用抛异常（{type(exc).__name__}: {exc}）"
        if not call.ok:
            return "", f"摘要调用没成（{call.problem}：{call.detail or '无细节'}）"
        text = str(call.text or "").strip()
        if not text:
            return "", "摘要调用回了空文本（空摘要等于把那段历史静默扔掉）"
        return text, ""

    def _compaction_system(self) -> str:
        """摘要那一次调用用的 system：与研究无关的"压缩器"身份（不含本岗的工具面）。

        为什么另起一句而不是复用 `self` 那一份身份提示词：那一份写的是"你是谁、你的职责、
        你的工具面"，而这一次调用要它做的是压缩，不是接着干活 —— 拿干活的身份去要摘要，
        它会按职责继续研究（真机里那种"摘要变成第二份结论"的形态）。
        """
        return ("你是一个上下文压缩器。你的唯一任务是把给定的一段历史改写成一份可继续工作的"
                "检查点摘要。不要继续研究、不要调用工具、不要下新结论 —— 只复述已知信息，"
                "并如实标出未知。")

    def _maybe_compact(self, messages: list[dict[str, Any]], *, step: int,
                       run: "AgentLoop.LoopRun") -> list[dict[str, Any]]:
        """步边界上的压缩判定（S-B / 裁定 7乙 + 8乙 + 12-I=甲）。返回（可能被替换过的）序列。

        四件事按顺序，每一件都有它自己的读数：1. 没配预算（`registry.default_budget is None`）⇒ 什么都不做
        ——那是"没启用"，不是"没查成"（三态的第一档，所以不落任何"没压"的噪声）；2. 走 `compact_by_pressure`；
        3. 没压（未到阈值 / 容量读不到 / 没有可遮蔽的条目 / 摘要更大）⇒ 不替换历史，其中"读不到容量"每趟只警
        告一次（照 DSH `CB:803-808` 的去重）；4. 压了 ⇒ 事件三件套（`compaction_start` /
        `compaction_summary` / `compaction_end`）+ 一条带 `surface_op` 的替换事件（闭区间两端都含），并把
        `[start, end]` 换成一条摘要消息。

        为什么把替换消息也写进事件（施工单 §2 逐字）：只在内存里压会让续跑那一趟看到没压过的版本 —— 而"续跑
        看到的正是当时那份对话"是本仓最强的一条判据（`resume_messages` 读这些事件按序重放，两处逐条相等）。
        """
        budget = getattr(self.registry, "default_budget", None)
        if budget is None:
            return messages
        from . import contextbudget as CB

        cid = f"c{S.format_id(step)}-{self.role}"
        self._last_summary_note = {}
        # ---- ① 压力门（S-B ③）：先问一次"该不该动历史"。
        #
        # DSH 的两条分支（overflow / 压力）都先确认压力，README:89 逐字「低于压力绝不动」
        # ⇒ 剪枝与摘要共用同一道门，不会出现"门说没超、剪枝却动了"那种分叉。
        pressure = CB.pressure_reading(messages, budget=budget)
        if pressure["checked"] and not pressure["over"]:
            return messages
        # ---- ② 剪枝不在这里做（S-B ③ 的落点在工具结果进历史之前，见 `_prune_result`）。
        #
        # 为什么不在这一步边界上剪：到这一步时工具结果已经渲染过（观测层把单字段压到
        # `RESULT_CHARS=6000`），而"假开"那条读数的病根正是"拿渲染过的文本去比 8000 的阈值"。
        # 剪枝必须落在原始结构上（那里没有逐字段上限），也就是 `_prune_result` 那一处。
        def _summarize(early: list[Any]) -> str:
            """`compact_by_pressure` 要的摘要器（8乙：真调模型）。

            拿不到摘要时抛一个受控异常而不是返回空串：返回空串会被
            `compact_by_pressure` 当成"注入的 summarize 违约"抛 `ValueError`，
            而那与"摘要这次没拿到"是两件事（前者是接线错误，后者是一次失败）。
            """
            text, problem = self._summarize_for_compaction(early)
            if problem:
                raise _CompactionRefused(problem)
            self._last_summary_note = {"note": "compaction"}
            return text

        try:
            result = CB.compact_by_pressure(messages, budget=budget, summarize=_summarize)
        except (CB.CompactionNotSmallerError, _CompactionRefused) as exc:
            # 自动路径的处置：如实记一条读数、不替换历史（DSH 手动路径才抛给调用方）。
            SS.append(self.session_root, {
                "kind": "compaction_end", "role": self.role, "compaction_id": cid,
                "step": step, "ok": False, "error": f"{type(exc).__name__}: {exc}"}, sid=self.sid)
            run.notes.append(f"压缩没做成：{exc}")
            return messages
        if not result.compacted:
            if "读不到容量" in result.reason and not self._compaction_capacity_warned:
                self._compaction_capacity_warned = True
                SS.append(self.session_root, {
                    "kind": "agent_note", "role": self.role,
                    "note": f"压缩：{result.reason}"}, sid=self.sid)
                run.notes.append(f"压缩：{result.reason}")
            return messages
        # ---- 压成了：三件套 + 替换事件（start 先落盘 = 事实上的锁，照 DSH `CB:436-452`）
        summary_node = (result.text.split("--- 最近 ", 1)[0]) if result.text else ""
        SS.append(self.session_root, {
            "kind": "compaction_start", "role": self.role, "compaction_id": cid,
            "step": step, "turn": step}, sid=self.sid)
        summary_call_note = self._last_summary_note
        SS.append(self.session_root, {
            "kind": "compaction_summary", "role": self.role, "compaction_id": cid,
            "step": step, "summary": summary_node,
            "shadowed_range": list(result.shadowed_range),
            "shadowed_tokens": result.shadowed_tokens, "framed_tokens": result.framed_tokens,
            "threshold_tokens": result.threshold_tokens, "retain_tokens": result.retain_tokens,
            "chars_per_token": result.chars_per_token, "baseline_source": result.baseline_source,
            "summarizer": result.summarizer, "note": "compaction",
            "usage": dict(self._last_summary_note or {})}, sid=self.sid)
        start, end = result.shadowed_range
        replacement = {"role": "user", "content": summary_node}
        swapped = (list(messages[:start]) + [dict(replacement)] + list(messages[end + 1:]))
        SS.append(self.session_root, {
            "kind": "compaction_swap", "role": self.role, "compaction_id": cid, "step": step,
            # 闭区间、两端都含（DSH `SURF:165-174`）。这是位置 span 不是数值区间
            # （`types.d.ts:115-122` 的警告）⇒ 读回时按位置重放，不许写 range(start, end+1)。
            "surface_op": {"op": "replace", "start_seq": start, "end_seq": end},
            "replacement_index": start, "replacement_message": dict(replacement),
            "shadowed_token_count": result.shadowed_tokens}, sid=self.sid)
        SS.append(self.session_root, {
            "kind": "compaction_end", "role": self.role, "compaction_id": cid,
            "step": step, "ok": True}, sid=self.sid)
        run.compactions += 1
        run.notes.append(
            f"压缩（{result.summarizer}）：{result.shadowed_tokens} token → "
            f"{result.framed_tokens} token（阈值 {result.threshold_tokens}，"
            f"保留额 {result.retain_tokens}，尺 {result.chars_per_token} 字符/token）")
        return swapped

    def _prune_result(self, result: Any, *, step: int, run: "AgentLoop.LoopRun",
                      messages: Sequence[Mapping[str, Any]]) -> Any:
        """把这一步的工具结果按 DSH 的形状剪一遍（S-B ③ / 施工单 §2 的甲方案）。

        返回剪过的结果（没剪就原样返回）。为什么剪的是原始结果结构、而不是渲染后的那段文本：这是"假开"那条读数的病根
        —— 工具层那次剪枝（禁改区 `tools/base.py`）剪的是已经渲染过的字符串，而观测层把单字段压到 `RESULT_CHARS=6000`
        ⇒ 那条分支在当前配置下永远不触发（"剪枝开着"是一句空话）；原始结构没有逐字段上限（
        `{"a": 3000字, "b": 3000字, …}` 就是 15000），所以"跨块一条字符流"这个形状在这里才真的剪得掉东西。
        触发时机（照 DSH，不是"每次都剪"）：DSH 只在压缩触发成立之后剪一次（`CB:887-890`、`:901-904`，README:89「低于
        压力绝不动」），而工具层是每次调用都剪；这里用同一个 `pressure_reading` 问一次压力门 —— 剪枝与摘要因此共用一道
        门，不会出现"门说没超、剪枝却动了"。不需要"替换事件"来保证可重放：剪发生在这���步的结果落档之前 ⇒ `agent_step`
        事件里存的就是剪过的那一份，`resume_messages` 重建时天然拿到它（压缩那条替换动的是更早的节点，才必须靠
        `surface_op` 重放）；`compaction_prune` 仍要落 —— 它是"这一趟剪过、省了多少"的唯一读数。
        """
        budget = getattr(self.registry, "default_budget", None)
        if budget is None or not isinstance(result, (Mapping, list, tuple, str)):
            return result
        from . import contextbudget as CB

        # 压力门：只在"该动历史"的时候剪（容量读不到 ⇒ 不剪，走压缩那条路的"警告一次"）。
        pressure = CB.pressure_reading(messages, budget=budget)
        if not pressure["checked"] or not pressure["over"]:
            return result
        pruned, reading = CB.prune_stream(result, budget=budget)
        if not reading.pruned:
            return result
        SS.append(self.session_root, {
            "kind": "compaction_prune", "role": self.role, "step": step,
            "original_chars": reading.original_chars, "kept_chars": reading.kept_chars,
            "saved_chars": reading.original_chars - reading.kept_chars,
            "reason": reading.reason,
            # 位置语义与压缩那条替换同族，但这里的"被替换的节点"是这一步自己：
            # 结果还没落档，所以重放不需要它（见 docstring）。
            "replaced_node": {"kind": "agent_step", "index": step},
        }, sid=self.sid)
        run.notes.append(f"剪枝（第 {step + 1} 步的结果）：{reading.reason}")
        return pruned

    def _final_gaps_reading(self) -> dict[str, Any]:
        """收工那一刻"我名下还有几条证明没有 V 的签字"（D12 的读数，不打回、不拦）。

        业主 2026-10-22 的口径：`final` 一到就 `break` 是这个缺陷的形态 ——
        模型说"做完了"，框架就把这句话当结论，而"名下还有两条证明没送 V / 送了被判有毛病"
        在收工那一行上一个字都没有。这一格把那件事变成 `agent_run_end` 上的一个数。

        ## 判据只有一处

        `verifications.statement_review_reading`（与 `v_rejections_digest`、收工门 R10 同一个
        函数）：它答"这一份正文最近那一签是什么"。这里只挑 `state != "signed"` 的：
        `rejected`（签过、结论不是成立）/ `stale`（签过、签的是旧版）/ `unsigned`（一次都没签）/
        `unreadable`（台账读不出来 —— 不许折成"签过了"，所以也算未了）。

        ## "名下"的口径

        `statements` 表没有"这一趟/这一个台账号"的列（只有 `created_by` 的岗位名），
        所以这一格与 `v_rejections_digest` 用同一个口径：盘上带 `proof_text` 的命题行
        （`kind="concept"` 不算 —— 概念不参与证明与审校）。它是"这一岗现在名下欠着的"，
        不是"这一趟新写的那几条"；后者没有任何数据面可判，硬造一个会比不报更坏。

        ## 三态

        - 没有 `store` ⇒ `checked=False` + 理由（不是 0 条）；
        - `statements` 读不出来 ⇒ `checked=False` + 理由（同上）；
        - 单条读不出来 ⇒ 那一条算未了（`unreadable` 计数 + 进 `problems`），
          于是"读数不完整"这件事在 `unsigned` 上体现为"至少这么多条没签住"。
        """
        if self.store is None:
            return {"checked": False, "total": 0, "unsigned": None, "stmt_ids": [],
                    "unreadable": 0, "problems": [],
                    "reason": "这一趟没有 store ⇒ 未了义务读不了（不是 0 条）"}
        try:
            rows = [dict(r) for r in self.store.rows("statements")]
        except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
            return {"checked": False, "total": 0, "unsigned": None, "stmt_ids": [],
                    "unreadable": 0, "problems": [],
                    "reason": (f"statements 读不出来（{type(exc).__name__}: {exc}）"
                               " ⇒ 未了义务读不了（不是 0 条）")}
        from . import verifications as VR      # 惰性：运行期只在这一格读台账

        root = getattr(self.store, "root", None) or self.workspace_root
        total = 0
        gaps: list[str] = []
        unreadable = 0
        problems: list[str] = []
        for row in rows:
            sid = str(row.get("stmt_id") or row.get("statement_id") or "")
            if not sid or str(row.get("kind") or "") == "concept":
                continue
            if not str(row.get("proof_text") or "").strip():
                continue
            total += 1
            try:
                reading = VR.statement_review_reading(root, row)
            except Exception as exc:  # noqa: BLE001 —— 读不成不许折成签过了
                unreadable += 1
                gaps.append(sid)
                problems.append(f"{sid}：{type(exc).__name__}: {exc}")
                continue
            problems.extend(f"{sid}：{p}" for p in (reading.get("problems") or []))
            if str(reading.get("state") or "") != "signed":
                if str(reading.get("state") or "") == "unreadable":
                    unreadable += 1
                gaps.append(sid)
        return {"checked": True, "total": total, "unsigned": len(gaps),
                "stmt_ids": gaps[:8], "unreadable": unreadable,
                "problems": problems[:4],
                "reason": ("查过了：名下还欠 V 的签字" if gaps else "查过了：名下每一条都已签住")}

    def _in_flight_reading(self) -> str:
        """收工那一刻"我名下还有几条在飞"（S-G，裁定 15；读数，不拦）。

        四态各自如实（读不成也要说清是哪一档，不许静默返回空串糊过去）：
        - 没有 conductor / 没有台账号 ⇒ 空串（顶层没建行那一档，本来就没有"名下的孩子"）；
        - 台账读不成 ⇒ 一句"没读成"（不许当成"都回来了"——那是把没查成折成查过了）；
        - 一条在飞都没有 ⇒ 空串（绝大多数收工是这一档，不落噪声）；
        - 有在飞 ⇒ 点名那几条 + 明说"不拦收工"（含 DSH 的 `retry` 那一格：读数期间
          台账变了就重算，`retried=True` 要写在句子里）。
        """
        if self.conductor is None or not str(self.my_task_id or ""):
            return ""
        look = getattr(self.conductor, "settlement_reading", None)
        if not callable(look):
            return ""
        try:
            got = look(self.my_task_id)
        except Exception as exc:  # noqa: BLE001 —— 读不成也如实说
            return f"在飞读数没读成（{type(exc).__name__}: {exc}）⇒ 不知道收工时还有没有孩子在飞"
        if not isinstance(got, dict) or not got.get("checked"):
            return f"在飞读数没读成（{str((got or {}).get('reason') or '读数不是对象')}）"
        n = int(got.get("in_flight") or 0)
        if n <= 0:
            return ""
        who = "、".join(f"{r.get('role') or '?'}·{r.get('task_id')}" for r in
                        list(got.get("rows") or [])[:5] if int(r.get("in_flight") or 0) > 0)
        return (f"收工时名下还有 {n} 条在飞：{who}"
                "（读数，不拦收工 —— 这一趟的结论可能不含它们的产出）"
                + ("（注：这个读数是重算过的 —— 读数期间台账又变了）" if got.get("retried") else ""))

    def _v_wait_gate_reading(self) -> dict[str, Any]:
        """收工门：按签拦收工，不按计时器拦。

        口径：拦收工前有计划号未产出 V 签稿、且未放弃。如果一个计划号有 V 签稿，
        则被定义为可 finish 的；对 E 和 B 同样只拦无签收工，不强制落签就收工。
        其中 E 侧对普通数值实验是拦无稿就收工，普通数值实验无签正常。

        判据（三个角色各一条，读的都是台账上现成的痕迹，不新立字段）：

        - F：`attack_plans` 每个计划号 → 它的稿（`history[].manuscript_id` 与稿头
          `- 计划：`）→ V 的颁发表。没有一份「现行的签」、且计划不是终态
          `abandoned` ⇒ 收工受控拒：点名计划号与缺的那份稿。有签 ⇒ 这个计划号
          可 finish —— 只是「可以收工」，不是「签了就替它收工」：这道门只在模型
          发 final 时判，不放行也不提前结束。
        - B：`b-proof` 稿没有现行的签 ⇒ 拒；那一条命题已被明确放弃
          （`status=abandoned` + `quote_reason=abandoned@…`；
          `agent_f.delivery.abandoned_of` 是唯一读口）⇒ 不算欠签。
        - E：`e-proof`（穷举证明档）没有现行的签 ⇒ 拒；`e-num`（普通数值实验）只拦
          无稿 —— 有稿无签是正常（`manuscriptfamily.needs_sign("e-num")` 是假，
          `manuscriptfreeze` 也写「e-num 永远 state=unsigned」）。
          实验行被撤销（`schema.experiment_is_voided`）⇒ 不是欠稿。

        稿的身份是 `(族, 稿号)`，不是单号：E 的 `e-proof` / `e-num` 各走自己的
        号段（两族都从 `000000` 起），F 的 `f-proof-000040` 与 B 的 `b-proof-000040`
        是同一条命题的两条路径 —— 这三类都是不同的稿，不许读成「一个号指到多份
        文件」的 ambiguity；只有「同族 + 同号 + 指到多份不同的文件」才是真的
        `ambiguous_path`（候选分桶见 `manuscriptclosing.signed_candidates`）。

        「签算不算签」只有一条口径：`manuscriptclosing.signed_candidates` 的
        `state=="signed"`（签 sha == 现行正文 sha、签文件可复算）。

        三态：没有对象 ⇒ `applicable=False`；全都签了/放弃了/有稿 ⇒ 放行；
        有「未签未放弃」⇒ `complete=False` + 拒信；台账读不成 ⇒ `checked=False`
        + `complete=False`（fail-closed：不知道的时候不许读成「等了」）。

        返回 `{applicable, checked, complete, role, plans, manuscripts, problems,
        why, reason}`。
        """
        out: dict[str, Any] = {
            "applicable": False, "checked": True, "complete": True,
            "role": str(self.role), "plans": [], "manuscripts": [],
            "experiments": [], "problems": [], "why": "", "reason": "",
        }
        role = str(self.role)
        # 产出者 ⇒ 它自己那几族：`manuscriptopen.ROLE_FAMILIES` 是手稿写口的角色面
        # （唯一一张角色-族表），这里从它派生出"哪些角色有稿这一格"，不再写死
        # `role not in ("F", "E", "B")` 与那张内联的 families 表（业主 2026-11-18
        # 「谁写稿，谁就对稿负责」：判定依据是产出者，不是角色字面量）。
        try:
            from . import manuscriptopen as _MO

            producer_families = {
                str(who): tuple(str(f) for f in fams)
                for who, fams in (_MO.ROLE_FAMILIES or {}).items()}
        except Exception as exc:  # noqa: BLE001 —— 读不成按「没查成」挡
            out.update(applicable=True, checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：产出者表（`manuscriptopen.ROLE_FAMILIES`）读不出来"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return out
        if role not in producer_families:
            out["reason"] = ("这一角色不产出手稿（产出者有 "
                             + "、".join(sorted(producer_families))
                             + "）⇒ 送审等签这一格没有对象")
            return out
        store = self.store
        root = str(getattr(store, "root", "") or self.workspace_root or "")
        if store is None or not root:
            missing = "没有 store" if store is None else "没有工作区根"
            out.update(applicable=True, checked=False, complete=False, reason=missing,
                       why=(f"还没收工：送审等签这一格读不成 —— 这一趟{missing} ⇒ "
                            "不知道有没有未签的计划/稿 ⇒ 按『没查成』挡（不是『都签了』）"))
            return out
        families = producer_families[role]
        # K8：这一道收工门也只量「我名下」的稿（别人的待签稿不是我的欠账）。
        # 绝对编码口径：归属比 `my_task_id`，`instance` 只作展示。
        gate_task = str(getattr(self, "my_task_id", "") or "")
        try:
            from .manuscriptclosing import signed_candidates

            scan = signed_candidates(root, families=families, role=role,
                                     owner_task=gate_task)
        except Exception as exc:  # noqa: BLE001 —— 读不成不许折成「都签了」
            out.update(applicable=True, checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：拿签稿扫描没跑成（{type(exc).__name__}: {exc}）⇒ "
                            "送审等签这一格没查成，按『没查成』挡"))
            return out
        if not scan.get("checked"):
            why = str(scan.get("why") or "颁发表 / 稿目录读不出来")
            out.update(applicable=True, checked=False, complete=False, reason=why,
                       why=f"还没收工：拿签稿扫描没查成（{why}）⇒ 按『没查成』挡")
            return out
        # 稿的身份 = `(family, manuscript_id)`：E 的 `e-proof` / `e-num` 各有独立号段、
        # 都从 `000000` 起。单号索引会让两族共用同一个键（后一份覆盖前一份），
        # 于是 E 的证明稿在门里读成「没有现行的签」—— 这不是同一份稿的两种读法，
        # 是两份不同的稿。F / B 同理按 `(族, 号)` 走，不给 E 打特例。
        cands: dict[tuple[str, str], dict[str, Any]] = {}
        for one in list(scan.get("candidates") or []):
            if not isinstance(one, Mapping):
                continue
            cand = dict(one)
            mid = str(cand.get("manuscript_id") or "")
            if not mid:
                continue
            family = str(cand.get("family") or "")
            if not family:
                # 老读数兜底：候选没带 family 时按它的载体路径现认一次（不猜族）。
                cand["family"] = _sign_gate_family(str(cand.get("manuscript") or ""))
                family = str(cand["family"] or "")
            cands[(family, mid)] = cand
            out["manuscripts"].append({
                "family": family,
                "manuscript_id": mid,
                "manuscript": str(cand.get("manuscript") or ""),
                "state": str(cand.get("state") or ""),
                "signed": bool(cand.get("signed")),
                "why": str(cand.get("why") or ""),
            })
        try:
            if role == "F":
                # FX-13：门只遍历本实例的计划。`owner` 是这一趟的归因名（实例键）；
                # 读不到实例身份时给空串 ⇒ 门退回全表（三态：不假装自己是某一个）。
                from . import identity as _IDENTITY

                _me = _IDENTITY.resolve_identity(
                    store, role, instance=str(getattr(self, "instance", "") or ""))
                _owner = str(_me.get("actor") or "") if _me.get("attributed") else ""
                _sign_gate_f(store, root, cands, out, owner=_owner)
            elif role == "B":
                _sign_gate_b(store, root, cands, out)
            else:
                _sign_gate_e(store, root, cands, out)
        except Exception as exc:  # noqa: BLE001 —— 兜底：读口炸了按「没查成」挡
            out.update(applicable=True, checked=False, complete=False,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：按签拦收工这一格没查成"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return out
        if not out.get("checked"):
            out["applicable"] = True
            return out
        if out["problems"]:
            out["applicable"] = True
            out["complete"] = False
            head = "还没收工：以下计划号 / 稿没有 V 签、也没有被明确放弃 —— "
            body = "；".join(
                f"{str(p.get('where') or '')}：{str(p.get('what') or '')}"
                for p in out["problems"][:5])
            out["why"] = head + body + (
                f"（另有 {len(out['problems']) - 5} 条见读数）"
                if len(out["problems"]) > 5 else "") + (
                "。这道门只拦「未签未放弃」的收工：有签的计划号可以被 finish，"
                "但收不收工仍由你决定；没签的要么等签 / 改稿再送，要么明确放弃。")
            out["reason"] = f"{len(out['problems'])} 条未签未放弃"
            return out
        out["applicable"] = bool(out["plans"] or out["manuscripts"]
                                 or out["experiments"])
        out["reason"] = ("查过了：计划号都有现行的 V 签或已被放弃"
                         if role == "F" else
                         "查过了：没有「无签且未放弃」的稿" if role == "B" else
                         "查过了：证明稿有签或已撤销；普通数值实验都有稿")
        return out

    def _b_optimization_gate_reading(self) -> dict[str, Any]:
        """收工门：本实例自己负责提交的那批稿件里还有「待优化」的 ⇒ 收工受控拒。

        ## 业主裁定（2026-11-29 逐字）

        「一个 B 实例它自己负责提交的那批稿件欠洗稿（**应该叫优化**）则它**不能收工**。」

        ## 口径只有一处，不另立一族
        「欠优化」= `closing.statements_optimization_candidates`（候选面：未放弃 /
        未退休，且「没有原稿」或「至少一份正文的优化态不是 true / hard_to_prove」）。
        它与收工读数 `readings.statements_optimization_candidates` 是同一份函数，
        也是「系统自动抓待优化稿 → 开 B 稿」的那一处清单（`B.open_optimization_drafts`）。
        本门不新造命题号身份、不开义务族，只把这一份清单与「我提交的那批」取交集。
        ## 范围 = 本实例自己负责提交的那批（不是全工作区）
        逐条用 :func:`optimization_submitter` 判归属（产物台账的
        `producer_instance` / 收编占用的 `instance`，两处都是既有的实例痕迹）：
        标签相同的才算我的。读数拆成**四格互斥**（每一格各自带条数 + 逐条点名）：
        - `pending`：我提交的那批还欠优化 ⇒ 收工受控拒；
        - `not_mine`：查过了，提交者是**另一个实例**（两处痕迹里有实例级标签）——
          别人的欠账不是我的欠账（与 K8 的「我名下」同一取舍）；
        - `attribution_unknown`：有原稿，但两处痕迹都**没有实例级标签**（例如只有
          角色级 `agent-F`，或什么都没有）⇒ **归属不明**。它**不折成 `not_mine`**、
          不静默算给谁，也**不据此拒收工**（继承工作区没有实例标签，全员拒会把
          另一个实例的活全卡死）；但收工读数的 `notes` 里必须逐条点名
          「另有 N 条归属不明（没有实例标签），未计入你的欠优化：…」；
        - `unattributed`：候选没有原稿 —— 它不欠优化，欠的是产出方的稿
          （没有可归属的稿，不按「归属不明」算）。
        ## 三态
        `statements_optimization_candidates` 读不出来 ⇒ `checked=False` +
        `complete=False`（收工受控拒）：拿"没查成"当"没有待优化"就是把没查成折成通过。
        归属**读不出来**（`optimization_submitter.checked=False`）也走这一档 ——
        不知道这一份是不是我提交的，就不许当成"不是我的"。
        「归属不明」（`attribution_known=False`）是**查过了、两处痕迹都没有实例标签**，
        不是"没查成"：它进 `attribution_unknown` 单列，不拒收工。
        返回 `{applicable, checked, complete, role, instance, candidates,
        candidates_checked, pending, pending_count, not_mine, not_mine_count,
        attribution_unknown, attribution_unknown_count, unattributed,
        unattributed_count, notes, code, why, reason}`。
        """
        out: dict[str, Any] = {
            "applicable": False, "checked": True, "complete": True,
            "role": str(getattr(self, "role", "")), "instance": "",
            "candidates": 0, "candidates_checked": False,
            "pending": [], "pending_count": 0,
            "not_mine": [], "not_mine_count": 0,
             "attribution_unknown": [], "attribution_unknown_count": 0,
             "unattributed": [], "unattributed_count": 0,
             "not_required": [], "not_required_count": 0,
            "notes": [],
            "code": "", "why": "", "reason": "",
        }
        if str(getattr(self, "role", "")) != "B":
            out["reason"] = "不是 B 那一趟 ⇒ 优化这一格没有对象"
            return out
        store = getattr(self, "store", None)
        root = str(getattr(store, "root", "") or getattr(self, "workspace_root", "")
                   or "")
        if store is None or not root:
            missing = "没有 store" if store is None else "没有工作区根"
            out.update(applicable=True, checked=False, complete=False,
                       code=B_OPTIMIZATION_PENDING_CODE, reason=missing,
                       why=(f"还没收工：欠优化这一格读不成 —— 这一趟{missing} ⇒ "
                            "不知道有没有待优化的稿 ⇒ 按『没查成』挡"
                            "（不是『都优化过了』）"))
            return out
        me = loop_instance(self)
        my_instance = str(me.get("instance") or "")
        if not my_instance and not me.get("checked"):
            # 三态：这一趟连「我是哪个实例」都没查成（台账 / 名册读不出来），
            # 再退到角色级 `agent-B` 去比标签，就是拿一个猜出来的名字判归属 ——
            # 带实例标签的稿会全被读成「别人的」，于是欠优化那批静默放行。
            # 不知道我是谁 ⇒ 不知道这些稿是不是我提交的 ⇒ 按「没查成」挡。
            out.update(applicable=True, checked=False, complete=False,
                       code=B_OPTIMIZATION_PENDING_CODE,
                       reason=str(me.get("why") or "实例身份读不出来"),
                       why=(f"还没收工：这一趟的实例身份没查成"
                            f"（{me.get('why') or '没给原因'}）⇒ 判不了这批稿是不是"
                            "我提交的 ⇒ 按『没查成』挡（不是『别人的欠账』）"))
            return out
        #: 我这一趟的归属标签：实例标签优先；没有实例标签时用角色级 actor
        #: （`identity.actor_for` 是这枚字符串的唯一格式定义 —— `agent-B` /
        #: `agent-B-B1`）。收编占用与产物台账里写的都是同一族标签。
        from . import identity as _IDENTITY
        my_actor = str(me.get("actor") or "") or _IDENTITY.actor_for(
            "B", my_instance)
        out["instance"] = my_instance or my_actor
        try:
            from . import closing as _CL
            cand = _CL.statements_optimization_candidates(store)
        except Exception as exc:  # noqa: BLE001 —— 读不成按「没查成」挡
            out.update(applicable=True, checked=False, complete=False,
                       code=B_OPTIMIZATION_PENDING_CODE,
                       reason=f"{type(exc).__name__}: {exc}",
                       why=(f"还没收工：「未优化清单」读不出来"
                            f"（{type(exc).__name__}: {exc}）⇒ 按『没查成』挡"))
            return out
        out["candidates"] = int(cand.get("count") or 0)
        if not cand.get("checked"):
            why = str(cand.get("reason") or "「未优化清单」没查成")
            out.update(applicable=True, checked=False, complete=False,
                       code=B_OPTIMIZATION_PENDING_CODE, reason=why,
                       why=(f"还没收工：「未优化清单」没查成（{why}）⇒ "
                            "不知道有没有该项优化的稿 ⇒ 按『没查成』挡"
                            "（不是『都优化过了』）"))
            return out
        out["candidates_checked"] = True
        #: 没有稿的候选（概念 / 定义的第一份良定义稿）没有稿可认，归属只能读台账那一行的
        #: `created_by`。一次读全表，循环里只查表（不逐条扫盘）。
        creator_of: dict[str, str] = {}
        try:
            for row in store.rows("statements"):
                creator_of[str(row.get("stmt_id") or "")] = str(row.get("created_by") or "")
        except Exception:  # noqa: BLE001 —— 读不成按「没查成」挡（见下）
            creator_of = {}
        for row in cand.get("rows") or ():
            sid = str(row.get("stmt_id") or "")
            draft = dict(row.get("draft") or {})
            rel = str(draft.get("path") or "")
            if rel:
                who = optimization_submitter(root, rel, instance=my_instance,
                                             actor=my_actor)
            else:
                who = _statement_submitter(creator_of.get(sid, ""),
                                           instance=my_instance, actor=my_actor,
                                           instance_code=str(
                                               me.get("instance_code") or ""))
            if not who.get("checked"):
                out.update(applicable=True, checked=False, complete=False,
                           code=B_OPTIMIZATION_PENDING_CODE,
                           reason=str(who.get("why") or "归属没查成"),
                           why=(f"还没收工：stmt:{sid} 那一份稿的提交者归属没查成"
                                f"（{who.get('why') or '没给原因'}）⇒ "
                                "判不了它是不是我提交的 ⇒ 按『没查成』挡"))
                return out
            one = {"stmt_id": sid, "kind": str(row.get("kind") or ""),
                   "prompt_class": str(row.get("prompt_class") or ""),
                   "optimized_state": str(row.get("optimized_state") or ""),
                   "optimization_required": bool(row.get("optimization_required")),
                   "optimization_obligation": str(row.get("optimization_obligation") or ""),
                   "proof_source": str(row.get("proof_source") or ""),
                   "manuscript": rel, "draft_source": str(draft.get("source") or ""),
                   "unoptimized_proofs": list(row.get("unoptimized_proofs") or ())}
            bucket = optimization_bucket(who, has_manuscript=bool(rel),
                                         kind=str(one.get("kind") or ""))
            if bucket == "pending" and not bool(row.get("optimization_required")):
                # 2026-12-22 业主口径：真有 V 签的自产稿不再自动进入二阶段；只留点名优化。
                out["not_required"].append(one)
            elif bucket == "pending":
                out["pending"].append(one)
            elif bucket == "not_mine":
                out["not_mine"].append({**one,
                                        "owner_instance": _owner_instance_label(who)})
            elif bucket == "attribution_unknown":
                # 归属不明：有原稿，但两处痕迹都没有实例级标签。单列一格 ——
                # 不折成「不是我提交的」，也不据此拒收工；notes 里逐条点名。
                out["attribution_unknown"].append(
                    {**one, "owner_instance": ""})
            else:
                # 没有原稿的那一档：没有可归属的稿（它不欠优化，欠的是产出方的稿）。
                out["unattributed"].append(one)
        out["pending_count"] = len(out["pending"])
        out["not_mine_count"] = len(out["not_mine"])
        out["attribution_unknown_count"] = len(out["attribution_unknown"])
        out["unattributed_count"] = len(out["unattributed"])
        out["not_required_count"] = len(out["not_required"])
        if out["attribution_unknown_count"]:
            note = optimization_attribution_note(out["attribution_unknown"])
            if note:
                out["notes"].append(note)
        if not out["pending_count"]:
            out["reason"] = (
                "查过了：本实例自己负责提交的那批稿件里没有待优化的"
                f"（全工作区候选 {out['candidates']} 条，其中 "
                f"{out['not_mine_count']} 条是别的实例的、"
                f"{out['attribution_unknown_count']} 条归属不明（没有实例标签）、"
                f"{out['not_required_count']} 条已有真 V 签不欠自动优化、"
                f"{out['unattributed_count']} 条还没有原稿）")
            return out
        names = "；".join(
            f"stmt:{one['stmt_id']}（{one['manuscript']}，优化态 "
            f"{one['optimized_state'] or '未记录'}）"
            for one in out["pending"][:5])
        more = (f"（另有 {out['pending_count'] - 5} 条见读数）"
                if out["pending_count"] > 5 else "")
        out.update(applicable=True, complete=False,
                   code=B_OPTIMIZATION_PENDING_CODE,
                   reason=f"{out['pending_count']} 条待优化",
                   why=(
                       f"还没收工：本实例自己负责提交的 {out['pending_count']} 条稿件"
                       f"还欠优化 —— {names}{more}。"
                       "「欠优化」只有一处口径：`closing.statements_optimization_"
                       "candidates`（与收工读数同一份清单）。两条正路："
                       "① 让系统自己开稿：`run` / `run_once` 每一拍都会按这份清单调 "
                       "`open_optimization_drafts`（也可以逐条点名 "
                       "`own.open_polish_copy(statement_id=…)`），B 号副本会连提示词一起"
                       "交到你手上；② 在 B 稿上改正文 → 派 V 重签 → 用优化线收录"
                       "（`own.ingest_manuscript(…, path_group=<这条路径的号>)`）—— "
                       "`optimized_by_proof` 翻真之后这一条才不再挡收工。"
                       "别人的那批不在这一道门的对象里。"))
        return out

    def _auto_retire_ready(self, cond: Any, root: str,
                           run: "AgentLoop.LoopRun | None" = None) -> dict[str, Any]:
        """收工前替 M 把「静默」的子树销掉（R9FIX-D5，方向：停前自动收尾）。

        ## 为什么是这一档（而不是给产品加一个"批量销号"工具）

        真机 lp-ball-9：`final` 被拒时名下有 44/49 个节点还在册，而 `retire_child`
        全程只调了 2 次；M 在 $1.00 保留线以内算过"44 个销号调用做不到"。
        批量销号要动工具面（新参数/新工具 ⇒ 冻结快照重冻 + 抬版本），代价远大于
        这里要解决的问题；而"收工前把已经静默的子树收掉"不新增任何入口 —— 它只是
        把 M 本来要逐个做的动作，在 `final` 那一步一次做完。

        ## 判据（一条都不放宽）

        只销 `retire_ready` 判 `waiting_no_children` 的节点。未消项那一格分两种
        （RETIREFIX，2026-11-21；真机 lp-ball-15：`t-000047` 名下 1 条、`t-000122`
        名下 2 条，全是 `expects="ack"` 的到点通知，收件人就是它们自己）：

        - `items_open == 0` ⇒ 直接销（原口径）；
        - 名下只剩 `expects="ack"`、且已被框架自己翻成 `block` 的通知 ⇒ 先销号，
          再用既有的 `conductor.void_items(revoke=False)` 把这几条作废（那条口的
          deaf 判据本来就要求"收件人已销号"）—— 作废留六格痕。为什么要这一步：
          `block -> done` 是状态机倒退，收件人自己都 ack 不动，而销号闸又要求
          "0 条未消项"，两条互锁（真机 lp-ball-15 的 final 闸就卡在这里）。
        - `queued` / `seen` 的通知（收件人还来得及 ack）⇒ 不碰（业主「就做手，不兜底」）；
          有一条 `expects="work"`（`b-register@` / `v-resubmit@` 那类交付项）⇒ 整节点
          不碰；逐条读数缺一项 ⇒ 不碰；根（M）名下的项不碰。还在飞 / 待机 / 有活跃子 /
          有程序在跑 / 三态读不到 —— 一律不碰，留给 M 按拒信逐条处置
          （`Secretary.retire` 自己那几道闸原样说话）。

        销号仍是 `Secretary.retire`（唯一写口），从最深的开始，所以父在子之后；
        循环到没有进展为止（最多 `autoretire.MAX_ROUNDS` 轮，防病态树）。候选判据
        本身在 `autoretire.ready_now` / `voidable_items`（`closing.machine_feeders`
        读同一份）。

        ## 静默那一格与写口同一份（2026-12-01，R1）

        `ready_now` 现在还要读 `cond.retire_state_of`（时钟感知的三态，与
        `Secretary.retire` 的静默闸同一格）：待机 + 挂着 timer 的节点不进候选、
        不试写口，`kept` 里逐字带 `conductor.retire_refusal` 那句"它还会醒过来"。
        改前投影只读 `retire_ready`（台账 `status`，不看时钟）⇒ 收工门说"能收"、
        final 闸说"还有 8 个在册"（真机 paper-rewrite-2 的零交付）。

        返回读数：`checked` / `retired` / `voided` / `kept` / `problems` / `rounds`。
        """
        out: dict[str, Any] = {"checked": False, "retired": [], "voided": [],
                               "kept": [], "problems": [], "rounds": 0}
        sec = getattr(cond, "secretary", None)
        if sec is None or not callable(getattr(sec, "retire", None)):
            out["problems"].append("没有秘书 ⇒ 自动收尾没有写口（留给 M 逐条销）")
            return out
        try:
            order = cond.subtree_postorder(root)
        except Exception as exc:  # noqa: BLE001 —— 读不到就留给 M，不猜
            out["problems"].append(f"子树次序读不成（{type(exc).__name__}: {exc}）")
            return out
        if not order.get("checked"):
            out["problems"].append(f"子树次序没查成（{order.get('reason')}）")
            return out
        out["checked"] = True
        ordered = [str(t) for t in (order.get("order") or []) if str(t) and str(t) != root]
        void_port = getattr(cond, "void_items", None)
        # 先清"已销号 + 名下还有 block 通知"那一档（名册名复用 ⇒ 按一个号销号会顺带
        # 销掉其余号，那几笔的通知不会经过下面的逐节点轮次）。收尾后再清一次。
        _void_dirty_ack_items(cond, root, out)
        for _round in range(_AR.MAX_ROUNDS):
            out["rounds"] = _round + 1
            # 判据只有一处（`autoretire.ready_now`）：静默。`closing.machine_feeders`
            # 读同一份（只读投影），所以"会销哪些"与"真的销了哪些"不会各说一套。
            now = _AR.ready_now(cond, root, ordered)
            out["problems"].extend(now["problems"])
            ready = dict(now["ready"])
            info = dict(now["info"])
            progress = False
            for tid in ordered:              # 深 → 浅：父在子之后
                if tid not in ready and tid not in info:
                    continue
                one = info.get(tid) or {}
                void_ids = _AR.voidable_items(one)
                # ---- 写口那一格的静默判据先说话（2026-12-01，R1）--------------
                #
                # 判据只有一处：`autoretire.ready_now` 已经读过 `retire_state_of`
                # （与 `Secretary.retire` 的静默闸同源）。不是静默（待机 + 挂着 timer /
                # 在飞 / 读不到）⇒ 连试都不试：反正写口会拒，而"试一次"会让
                # `kept` 里丢掉那句原话（真机 paper-rewrite-2 的 6 个 standby+timer
                # 就是在这一支里被写成"名下有 0 条未消项"的）。
                if one.get("silent") is not True and (
                        str(one.get("branch") or "") == "waiting_no_children"
                        or void_ids):
                    out["kept"].append({"task_id": tid, "why": (
                        str(one.get("silence_why") or "")
                        or "读不到它是不是静默 ⇒ 不许销（fail-closed）")})
                    continue
                if tid not in ready and not void_ids:
                    one = info.get(tid) or {}
                    if (int(one.get("items_open") or 0) > 0
                            and str(one.get("branch") or "") == "waiting_no_children"):
                        out["kept"].append({"task_id": tid, "why": (
                            f"名下有 {int(one['items_open'])} 条未消项"
                            "（不是「已被停止翻成 block 的 ack 通知」⇒ 不许自动作废，留给 M）")})
                    continue
                if void_ids and not callable(void_port):
                    out["kept"].append({"task_id": tid, "why": (
                        "这一版 conductor 没有 void_items 作废口 ⇒ 名下只剩 ack 通知的"
                        "节点也不销（只报不猜）")})
                    continue
                owner = str((ready.get(tid) or info.get(tid) or {}).get("owner") or root)
                try:
                    name, why = sec.name_of(owner=owner, task_id=tid)
                except Exception as exc:  # noqa: BLE001
                    out["kept"].append({"task_id": tid, "why":
                                        f"名册名没读到（{type(exc).__name__}: {exc}）"})
                    continue
                if not name:
                    out["kept"].append({"task_id": tid, "why": f"名册名没读到（{why}）"})
                    continue
                # 变量名刻意不叫 `reason`：本文件里局部的 `reason = …` 是
                # `stop_reason` 的生产点扫描（`tests/test_run_agent_exit_code_table.py`
                # 第 3 类）认的形态；这一句是「销号理由」，不是循环为什么停 ——
                # 叫 `reason` 会让退出码表多出一条对不上的假档。
                retire_reason = ("收工前自动收尾：静默且无未消项（R9FIX-D5）" if not void_ids else
                                 "收工前自动收尾：静默且名下只剩 ack 通知（销号后作废，RETIREFIX）")
                try:
                    got = sec.retire(owner=owner, name=name, by_task_id=root,
                                     reason=retire_reason)
                except Exception as exc:  # noqa: BLE001 —— 一条销不成不许带走其余
                    out["kept"].append({"task_id": tid, "why":
                                        f"销号抛了（{type(exc).__name__}: {exc}）"})
                    continue
                if str(got.get("action") or "") != "retired":
                    out["kept"].append({"task_id": tid,
                                        "why": "；".join(str(x) for x in (got.get("why") or []))
                                               or f"action={got.get('action') or '?'}"})
                    continue
                out["retired"].append(tid)
                progress = True
                if not void_ids:
                    continue
                void = _void_ack_items(cond, root=root, task_id=tid, item_ids=void_ids)
                out["voided"].extend(void["voided"])
                out["problems"].extend(
                    f"{tid} 已销号，但 {p} ⇒ retire_integrity 会把它读成 dirty"
                    for p in void["problems"])
            if not progress:
                break
        _void_dirty_ack_items(cond, root, out)
        # 收尾后的那一读：把"同名的号已被顺带销掉"的条目从 `kept` 里划掉。不划掉的话
        # 下面那句 run note 会把已经销号的节点点名成"没销"（真机 lp-ball-15：一个名册名
        # 绑多个号 ⇒ 8 个号在别的号那笔销号里一起走了，仍留在 keep 里只是轮内快照过期）。
        look = getattr(cond, "retire_integrity", None)
        left: "set[str] | None" = None
        if callable(look):
            try:
                final = dict(look(root) or {})
            except Exception:  # noqa: BLE001 —— 读不成就不划（宁可多报，不许少报）
                final = {}
            if final.get("checked"):
                left = {str(n.get("task_id") or "") for n in (final.get("nodes") or [])}
                left |= {str(n.get("task_id") or "") for n in (final.get("dirty") or [])}
        kept_seen: set[str] = set()
        deduped: list[dict[str, str]] = []
        for one in out["kept"]:
            tid = str(one.get("task_id") or "")
            if left is not None and tid not in left:
                continue
            if tid in kept_seen:
                continue
            kept_seen.add(tid)
            deduped.append(one)
        out["kept"] = deduped
        if run is not None and (out["retired"] or out["voided"] or out["kept"]):
            run.notes.append(
                f"收工前自动收尾：销掉 {len(out['retired'])} 个静默节点"
                + (f"（{'、'.join(out['retired'][:8])}）" if out["retired"] else "")
                + (f"；顺带作废 {len(out['voided'])} 条只剩 ack 的通知"
                   f"（{'、'.join(out['voided'][:8])}）" if out["voided"] else "")
                + (f"；{len(out['kept'])} 个没销（留给 M 按拒信处置）" if out["kept"] else ""))
        return out

    def _h_review_wait_gate_reading(self) -> dict[str, Any]:
        """G 的收工门：它这支交付的论文行必须有当前版 H 审校记录。

        口径（2026-12-15 业主裁定「G↔H 同型于 F↔V」）与 `_v_wait_gate_reading` 同形：
        只量自己名下（`owner_task` / 实例码）的交付 paper 行；没有当前版 H 审校记录
        （`review_verdict` 空，或判词钉的 `reviewed_paper_sha256` 已不是盘上现行
        `out/package/main.tex` 的 sha）⇒ 受控拒 `h_review_required`，拒信点名 doc_id 与
        「送 H 审」。H 对当前版给判词（哪怕判「有毛病」）后放行 —— 「有毛病 + open
        findings」由收工门 `review_verdict_reading` 拦，不在这里重复判。

        三态：没有 paper 行 ⇒ `applicable=False`；读不成 ⇒ `checked=False,
        complete=False`（不知道的时候不许读成「审过了」）。

        FC-27：业主已批准（"G↔H 同型于 F↔V"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
        """
        out: dict[str, Any] = {
            "applicable": False, "checked": True, "complete": True,
            "role": str(self.role), "papers": [], "problems": [],
            "why": "", "reason": "", "code": "", "how_to_fix": "",
        }
        if str(self.role) != "G":
            out["reason"] = "不是 G ⇒ 论文送 H 审这一格没有对象"
            return out
        store = getattr(self, "store", None)
        root = str(getattr(store, "root", "") or self.workspace_root or "")
        if store is None or not root:
            out.update(applicable=True, checked=False, complete=False,
                       code="h_review_required",
                       why="还没收工：论文送 H 审这一格读不成（没有 store / 工作区根）"
                           " ⇒ 按『没查成』挡",
                       how_to_fix="先确认工作区根与台账可读，再把论文送 H 审")
            return out
        try:
            docs = [dict(r) for r in store.rows("documents")]
        except Exception as exc:  # noqa: BLE001 —— 读不成按「没查成」挡
            out.update(applicable=True, checked=False, complete=False,
                       code="h_review_required",
                       why=f"还没收工：`documents` 读不出来（{type(exc).__name__}: {exc}）⇒ "
                           "不知道这一支的论文有没有 H 审校记录",
                       how_to_fix="先让台账可读（`documents`），再送 H 审")
            return out
        from . import closing as _CL
        from . import hreviews as _HR

        delivered, _superseded = _CL._delivered_documents(docs)
        papers = [r for r in delivered if str(r.get("kind") or "") == "paper"]
        if not papers:
            out["reason"] = "这一支没有交付的 `kind=paper` 行 ⇒ 送 H 审这一格没有对象"
            return out
        my_task = str(getattr(self, "my_task_id", "") or "")
        my_code, _task_code = _reviewer_codes(self)
        my_instance = str(getattr(self, "instance", "") or "")
        mine = [
            r for r in papers
            if ((my_task and str(r.get("owner_task") or "") == my_task)
                or (my_code and str(r.get("owner_instance_code") or "") == my_code)
                or (my_instance and str(r.get("owner_instance") or "") == my_instance))
        ]
        if not mine:
            # 老盘没有归属格：无法按实例裁剪 ⇒ 量全部 paper 行（fail-closed 方向）。
            if any(str(r.get("owner_task") or "")
                   or str(r.get("owner_instance_code") or "")
                   or str(r.get("owner_instance") or "") for r in papers):
                out["reason"] = ("这一支名下没有交付的 paper 行（只量 owner_task / 实例码 "
                                 "对得上的那几行；别的 G 的稿不是我的欠账）")
                return out
            mine = papers
        out["applicable"] = True
        for row in mine:
            did = str(row.get("doc_id") or "")
            standing = _HR.review_standing(store, row)
            state = str(standing.get("state") or "")
            out["papers"].append({
                "doc_id": did,
                "state": state,
                "review_verdict": str(standing.get("raw") or ""),
                "reviewed_paper_sha256": str(standing.get("reviewed_paper_sha256") or "")[:12],
                "current_paper_sha256": str(standing.get("current_paper_sha256") or "")[:12],
                "why": str(standing.get("reason") or ""),
            })
            if state != "current":
                out["problems"].append(
                    f"{did}（{state}：{standing.get('reason') or '没有当前版 H 审校记录'}）")
        if out["problems"]:
            out.update(
                complete=False, code="h_review_required",
                why=("还没收工：这一支交付的论文还没有当前版 H 审校记录 —— "
                     + "；".join(out["problems"][:6])
                     + "。G 交 final 前，自己这支的论文必须处于「H 已审当前版」的状态，"
                       "否则就是「改完未复审 / 从未送审」的交付"),
                how_to_fix=("用 `summon` 派 `H.review`（或 `H.verify_fixes`）审 "
                            "`out/package/main.tex`，在 `task` 里写清 doc_id 与正文落点；"
                            "让 H 的判词钉住盘上现行正文（`documents.reviewed_paper_sha256`）"
                            "后再发 final。改过 `main.tex` 就要重新送审一次"))
        return out

    def _final_gate_reading(self, run: "AgentLoop.LoopRun | None" = None
                            ) -> dict[str, Any]:
        """收工前的结构完整性闸：M 名下整棵树是不是已经全部销号（三态）。

        「最终 final 时应该是 M 下整棵树都已销号，否则不记 final」：M 名下有还在册的
        代理，与它收工那件事就有关系，没有例外的回合。

        返回 `{"checked","applicable","complete","root","nodes","dirty","count",
        "total","root_open_items","stalled","stalled_count","states","programs",
        "programs_ok","why","reason","how_to_fix","closing_authority",
        "optimization","delivery_risk","closing_summary"}`：

        - `optimization`：B 那一趟的「欠优化」门读数（`_b_optimization_gate_reading`
          的原样读数）。业主 2026-11-29：「一个 B 实例它自己负责提交的那批稿件欠洗稿
          （应该叫优化）则它不能收工」。`applicable=True, complete=False` ⇒ 收工受控拒；
          口径只有 `closing.statements_optimization_candidates` 一处（不另立义务族、
          不新造 B 稿身份）。非 B 那一趟是空 dict；

        - `registration_owed`：B 那一趟的「欠收录」门读数
          （:func:`b_owed_registration_reading` 的原样读数）。业主 2026-12-01：
          「不许『义务开着却报能收』：V 签了而 B 没收录 ⇒ 那是欠账」。判据只有
          `obligations.registration_gap` 一处（三态）；板上开着而盘上事实已了结的
          不拦（`cleared`）。非 B 那一趟是空 dict；

        - `applicable`：这道闸对这一趟有没有对象 —— 只有主控 M 有（其余角色名下没有
          "整棵树"这回事），所以非 M 一律 `applicable=False, complete=True`（放行，且
          不落噪声）；"不是 M"是查过了的结论，不是"没查成"；
        - `checked`：台账读到没有。读不成 ⇒ `checked=False` 且这一趟也挡住
          （fail-closed，与"A 的读不全 ⇒ 不叫醒"同一口径）：
          "有没有树、清没清"这件事不知道的时候，不许把它读成"干净"；
        - `complete`：这一支全部销号了没有（`nodes` 与 `dirty` 都空），并且这一支名下
          没有还在跑的程序（`programs_ok`）。两条轴各自给读数，合起来才是"可以收工"；
        - `nodes` / `dirty` / `count` / `total` / `root_open_items`：判据本体在
          `Conductor.retire_integrity`（这一层只做"要不要拦"与"怎么说"）；
        - `stalled` / `stalled_count` / `states`：疑似停滞的那几个编号 / 几个，以及三态
          合计。它是读数（拒信要点名"名下有 N 个在飞子，其中 M 个已停滞超过 N 分钟"），
          不改 `complete`，也不许被读成"可以销"——见 `conductor.agent_state`；
        - `programs` / `programs_ok`：这一支（含我自己那一行）还在跑的程序。
          `programs_ok=False` ⇒ `complete=False`（有主的程序还在跑就不记 final）；
          `programs.checked=False`（程序那一格没查成）不拦收工，但 `run.notes` 与这里都
          必须写"没查成"；无主程序与"账说收口了而进程还在"的那两类只点名、不拦
          （无主进程读数是读数，不是门）；
        - `why`：不干净时那一句人话（逐节点点名 + 未消项条数 + 还在跑的程序 + 处置路径）；
        - `delivery_risk`：`autoretire.delivery_risk` 的读数（`ok` / `would_refuse` 逐号
          点名 / `unknown`）—— 收工门那一格读的是同一份（2026-12-01，R1：收工门与
          final 闸对同一现场给同一结论；更早几道闸挡住时这一格是空 dict，因为那时
          名册还没读）；
        - `how_to_fix` / `closing_authority`：FINALAUTH（2026-11-19 裁定 ②）那一档的
          改法与判据读数。`how_to_fix` 非空时 `code` 是
          `closing_not_authoritative`，点名"把 `project_dir` 与 `report_path` 传给
          `conductor.closing`"；`closing_authority` 是 :func:`closing_final_authority`
          的原样读数（`refuse` / `authoritative` / `checked` / `last`），供事后复核。

        为什么只有这一处：业主那句说的是"不记 final"，而 `final` 落盘的唯一入口是
        `run()` 里 `shape == "final"` 那一支 —— 门放在别处就成了"记了 final 又提醒"。
        """
        reading: dict[str, Any] = {
            "checked": True, "applicable": False, "complete": True,
            "root": str(self.my_task_id or ""), "nodes": [], "dirty": [],
            "count": 0, "total": 0, "root_open_items": 0, "why": "", "reason": "",
            # 停滞读数：`retire_integrity` 的同名格原样透传，
            # 拒信里那一句"其中 M 个已停滞超过 N 分钟"就从这两格来。
            "stalled": [], "stalled_count": 0, "states": None,
            # 程序读数（「注销前检测的能力」）：
            # 这一支名下（含我自己那一行）还有没有程序在跑。`retire_integrity` 的同名格
            # 原样透传（它读的是 `Conductor.programs_in_subtree`，与销号门同一份）。
            # 为什么另开两格而不是把它并进 `complete`：`complete` 数的是名册项
            # （"整棵树都已销号"），程序不是名册项；两条轴的处置也不同 —— 名册没清要
            # ack + retire_child，程序没停要 program.stop / 等它退出。折成一格会让拒信
            # 只说得出其中一件事。
            "programs": {"checked": False, "running": [], "running_count": 0,
                         "unowned": [], "unowned_count": 0,
                         "orphans": {}, "orphan_count": 0, "reason": ""},
            "programs_ok": True,
            # FINALAUTH（2026-11-19 裁定 ②）：非权威的收工读数在 final 那一刻的受拒。
            # 两格都常驻（形状稳定）：`code` 空 = 这一格没拒；`how_to_fix` 是逐字的改法
            # （拒信要说得清"把 project_dir 与 report_path 传给 conductor.closing"）。
            "how_to_fix": "", "closing_authority": {},
            # MACHINEPASS（2026-11-28）：门那八格自己的结论（`closing_machine_gate` 的
            # 原样读数）。同样常驻（形状稳定）：`state` / `machine_pass` / 逐格点名都在里面，
            # 事后复核"这一次 final 是被门拦的、还是被名册拦的"只读这一格。
            "closing_machine": {},
            # B 的欠优化门（OPT-ALIGN，2026-11-29）：`_b_optimization_gate_reading` 的
            # 原样读数常驻（形状稳定）；非 B 那一趟留空 dict。
            "optimization": {},
            # B 的欠收录门（B-OWED，2026-12-02）：`b_owed_registration_reading` 的原样
            # 读数常驻（形状稳定）；非 B 那一趟留空 dict。
            "registration_owed": {},
            # 这一趟会不会零交付（2026-12-01，R1）：`autoretire.delivery_risk` 的读数
            # （`ok` / `would_refuse` 逐号点名 / `unknown`）。它只在这道闸读到名册之后
            # 才有对象；更早的几道闸（收工门没跑 / 权威性 / 门自己 fail）挡住时留空 dict。
            "delivery_risk": {},
        }
        # ---- P2 / G15（2026-12-02）：M 的 final 摘要里要有「够票未落签」那一行 ----
        #
        # 位置在整份读数的最前面（任何一格提前 return 都带上它）：final 被哪一道闸
        # 拒都好，M 都要看得见"这 N 条是签文件没写盘的框架事故、不用重送审"。
        # 原料是它自己最后一次 `conductor.closing` 的回执（`_closing_gate_readings`），
        # 不重跑门；没跑过门 ⇒ `checked=False`（22B 那一档负责拒，这一格不替它判）。
        reading["closing_summary"] = closing_readings_summary(self)
        # ---- 按签拦收工：见 `_v_wait_gate_reading` ----
        #
        # 位置在"是不是主控"那一条之前：非 M 一律 `applicable=False` 返回，若把这道闸
        # 放在后面，它永远走不到（这正是它要补的那个空档）。判的是「计划号/稿有没有
        # 现行的 V 签、或有没有被明确放弃」—— 不是「有没有起计时器」。签了只是
        # 「可 finish」：这道门只在模型发 final 时判，不提前结束这一趟。
        if str(self.role) in ("F", "E", "B"):
            wait_gate = self._v_wait_gate_reading()
            if wait_gate.get("applicable"):
                reading.update(wait_gate)
                if not reading.get("complete"):
                    if run is not None:
                        run.notes.append(str(reading.get("why") or ""))
                    return reading
        # ---- G 的论文送 H 审门（2026-12-15 业主裁定「G↔H 同型于 F↔V」）--------
        #
        # 位置与「按签拦收工」同一处：非 G 一律 `applicable=False` 返回；放在
        # "是不是主控"之前，否则非 M 的 G 永远走不到。判的是「自己名下交付的 paper 行
        # 有没有当前版 H 审校记录」—— 未审 / 改后未复审 ⇒ final 受控拒。
        if str(self.role) == "G":
            h_gate = self._h_review_wait_gate_reading()
            reading["h_review"] = dict(h_gate)
            if h_gate.get("applicable") and not h_gate.get("complete"):
                if run is not None:
                    run.notes.append(str(h_gate.get("why") or ""))
                reading.update(applicable=True, checked=bool(h_gate.get("checked")),
                               complete=False, code=str(h_gate.get("code") or ""),
                               why=str(h_gate.get("why") or ""),
                               how_to_fix=str(h_gate.get("how_to_fix") or ""),
                               reason=str(h_gate.get("reason") or ""))
                return reading
        # ---- B 的欠优化门（OPT-ALIGN，2026-11-29 业主裁定「不能收工」）------------
        #
        # 位置在"是不是主控"那一条之前，与上面按签拦收工同一处：非 M 一律
        # `applicable=False` 返回，放在后面就永远走不到。判的是「本实例自己负责提交的
        # 那批稿件里还有没有待优化的」—— 口径只有 `closing.statements_optimization_
        # candidates` 一处（义务 / 门 / 读数都从那一处算），这里只做实例裁剪与拒信。
        if str(self.role) == "B":
            poly = self._b_optimization_gate_reading()
            reading["optimization"] = dict(poly)
            #: 「归属不明」那一句进 `run.notes`（进拒信那一支时排在自己的 why 之后）：
            #: 不据此拒收工，但收工读数里必须显式可见（业主 2026-11-30 裁定 ②）。
            poly_notes = [str(n) for n in (poly.get("notes") or ()) if str(n)]
            if poly.get("applicable") and not poly.get("complete"):
                if run is not None:
                    run.notes.append(str(poly.get("why") or ""))
                    run.notes.extend(n for n in poly_notes if n not in run.notes)
                reading.update(applicable=True,
                               checked=bool(poly.get("checked")),
                               complete=False,
                               code=str(poly.get("code") or ""),
                               why=str(poly.get("why") or ""),
                               reason=str(poly.get("reason") or ""))
                return reading
            if run is not None:
                run.notes.extend(n for n in poly_notes if n not in run.notes)
        # ---- B 的「欠收录」门（B-OWED，2026-12-02）--------------------------------
        #
        # 位置与上面那两条同一处（按签拦收工 / 欠优化）：非 M 一律 `applicable=False`
        # 返回，放在"是不是主控"之后就永远走不到。判的是「本实例名下还开着『必须收录』
        # 的义务」—— 判据只有 `obligations.registration_gap` 一处（三态），这里只做
        # 地址裁剪与拒信。真机 `projects/paper-rewrite-2` 的 6 条义务全部 `seen`、
        # 而只有 M 的收工门报 —— 那一趟就是从这里缺掉的一格漏过去的。
        if str(self.role) == "B":
            reg = b_owed_registration_reading(self)
            reading["registration_owed"] = dict(reg)
            if reg.get("applicable") and not reg.get("complete"):
                if run is not None:
                    run.notes.append(str(reg.get("why") or ""))
                reading.update(applicable=True, checked=bool(reg.get("checked")),
                               complete=False, code=str(reg.get("code") or ""),
                               why=str(reg.get("why") or ""),
                               reason=str(reg.get("reason") or ""))
                return reading
        if str(self.role) != S.CONDUCTOR_ROLE:
            reading["reason"] = "不是主控那一趟 ⇒ 名下没有整棵树可销（这道闸对它没有对象）"
            return reading
        # ---- 22B（2026-11-16，业主裁定）：研究型 / 有门的项目，final 之前要跑过收工门。
        #
        # 真机形态（`projects/lp-ball-2`，AH2b）：M 在 final 里把"收工前跑 conductor.closing
        # 并逐条对 P1–P11"列成待办，然后交了 final；全表 `conductor.closing` 0 次调用，
        # 于是 `machine_pass=False` 只能在运行外复算时才被看见。工具在 M 的面上，缺的
        # 是"不跑就会被拦住"这一道闸。
        #
        # 软硬的分界（"软硬合适"）：
        #   - 只有"确实知道它是研究型 / 有门的项目"才拦（`required`）—— 非研究型直接放行；
        #   - 显式声明 `out/report/NO-GATE.json`（`no_gate: true` + 非空理由）⇒ 放行；
        #   - 判不了（`checked=False`）⇒ 不拦，但读数与理由留在 `closing_gate` 里
        #     （"判不了"不许读成"干净"，也不叠一条 fail-closed 的拒——硬闸是销号完整性）；
        #   - 跑过门之后，"门说了什么"不影响这道闸：过没过由 M 判（工具里 `can_close`
        #     与 `machine_pass` 都退成读数），这一道只问"有没有把门问过"。
        gate_req = closing_gate_requirement(self)
        consulted = closing_gate_consulted(self)
        exemption = (no_gate_declaration(gate_req.get("root"))
                     if gate_req.get("root")
                     else {"declared": False, "path": "", "reason": ""})
        reading["closing_gate"] = {**gate_req, **consulted, "exempt": exemption}
        if gate_req.get("required") and not consulted.get("consulted") \
                and not exemption.get("declared"):
            # FC-27：业主已批准（"整理缺陷并修"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
            # 这一格的调用账是循环自己的内存账（`_closing_gate_readings`），
            # `--resume` / 重启后清零。旧拒信只说「这一趟从未成功调用过」，既没有
            # 说明「这一趟」指单次 run、也没说上一趟会被清掉，于是跑过门的 M 也被
            # 说成没跑、只能自己猜。现在把范围与清零事实写进 why，并把改法落到
            # how_to_fix：拒信四件事（码 / 为什么 / 下一步 / 读数）分别有落点。
            reading.update(applicable=True, checked=True, complete=False,
                           code=CLOSING_NOT_RUN_CODE)
            why = (
                f"还没收工：这是个研究型 / 有门的项目（{gate_req.get('why')}），"
                "而**本趟（这一次进程 / 这一次续跑）**还没成功调用过 `conductor.closing` ⇒ "
                "「本趟的收工门跑没跑、机器那八格说了什么」没有任何读数。"
                "收工门的调用账只记在本趟内存里（`AgentLoop._closing_gate_readings`）："
                "`--resume` / 会话重启会把它清零（上一趟的调用不算进本趟）。"
                "所以「上一趟跑过、续跑后立刻发 final」也会落在这一支 —— "
                "这不是「你从来没跑过」，而是「这一趟还没跑过」。"
                "M 在 final 里把「跑收工门」列成待办然后交 final，正是真机 "
                "`projects/lp-ball-2` 的形态（AH2b：全表 0 次调用）。"
                "处置：现在（本趟）调 `conductor.closing`（给 `goal_met` 与 `basis`，"
                "让判据落到 `out/report/m-verdicts.jsonl`），按它回的 `failed` / "
                "`unknowns` 逐条处置（或明确说清为什么不认），然后再发 final。"
                "若这一趟应当明确不设门：写 `out/report/NO-GATE.json`"
                "（`{\"no_gate\": true, \"reason\": \"…为什么这一趟不需要收工门…\"}`）"
                "再发 final —— 非研究型项目本来就不会被这一道拦")
            reading["why"] = why
            reading["how_to_fix"] = (
                "在本趟（眼下这一次续跑里）重新调用 `conductor.closing`，"
                "把 `goal_met` / `basis` 与 `project_dir` / `report_path` 都带上，"
                "按回执的 `failed` / `unknowns` 逐条处置后再发 final；"
                "续跑 / 重启后收工门的调用账会清零，须重新问一次门。"
                "确属不设门的项目才写 `out/report/NO-GATE.json`（带理由）")
            if run is not None:
                run.notes.append(why)
            return reading
        if exemption.get("declared") and run is not None:
            run.notes.append(f"收工门这一道按 no_gate 声明放行：{exemption.get('reason')}")
        elif not gate_req.get("checked") and run is not None:
            run.notes.append(f"收工门这一道没查成（不据此拦）：{gate_req.get('why')}")
        # ---- FINALAUTH（2026-11-19，业主裁定 ②）：交 final 时要的是权威的那一份结论。
        #
        # 现场（本仓 31 条彩排 + 真机漏传两参数的形态）：`conductor.closing` 只给
        # `goal` / `goal_met` / `basis` / `task_list` ⇒ `ClosingReport.authoritative=False`
        # ⇒ `final_stop_reason` 按保留设计回 `"final"` ⇒ 结论是 rc=0 而 `verdict=fail`。
        # 裁定 ① 说中途拿这份读数来看是允许的（不参与退出码），裁定 ② 说交 final 的那一刻
        # 必须换成权威的那一份 —— 所以受控拒落在这里：final 被拒（还有补救拍，M 可以带上
        # `project_dir` / `report_path` 重新问一次门再发 final），连着被拒满
        # `max_final_refused` 拍 ⇒ `stop_reason=final_refused`（退出码 5，不许 rc=0）。
        authority = closing_final_authority(
            self, gate_req=gate_req, consulted=consulted, exemption=exemption)
        reading["closing_authority"] = dict(authority)
        if authority.get("refuse"):
            reading.update(applicable=True, checked=True, complete=False,
                           code=str(authority.get("code") or ""),
                           why=str(authority.get("why") or ""),
                           how_to_fix=str(authority.get("how_to_fix") or ""))
            if run is not None:
                run.notes.append(reading["why"])
            return reading
        # ---- MACHINEPASS（2026-11-28，业主授权改 FC-27）：门自己说了什么，这一道也要看。
        #
        # 改前这里只看"有没有把门问过"（见上面 22B 那一段的注释与真机 lp-ball-2）。
        # 真机 `projects/ode-cdc` 的形态是另一半漏洞：门三次都说 `machine_pass=false`
        # （acceptance fail + 3 条 blocker），final 却只被"名册销号"拦 —— 拒信从不提门，
        # 于是 M 一直在销号，始终没看见门在说什么（`temp/fmc/REPORT.md` R2）。
        # 三态（`closing_machine_gate` 的 docstring 是唯一定义）：pass 放行；
        # machine_pass=false 只由 fail 格 / blocker 造成 ⇒ 拒并逐格点名；
        # 只由 unknown / na 造成 ⇒ **不拒**（逐格点名进 `closing_machine` 读数，
        # 带不带这个未知收工由 M 判 —— 业主「读数不是门」）；
        # 拿不到逐格读数 / 拿不到 machine_pass ⇒ 判不了 ⇒ 拒。`closing_machine`
        # 读数常驻（`refuse` 真假都写），所以"这一趟被什么拦的"事后仍读得出来。
        machine = closing_machine_gate(
            self, gate_req=gate_req, consulted=consulted, exemption=exemption)
        reading["closing_machine"] = dict(machine)
        if machine.get("refuse"):
            reading.update(applicable=True, checked=True, complete=False,
                           code=str(machine.get("code") or ""),
                           why=str(machine.get("why") or ""),
                           how_to_fix=str(machine.get("how_to_fix") or ""))
            # ---- 2026-12-13：这一支提前 return，`retire_integrity` 还没跑 ------
            #
            # `count` 的初值是 0（:data:`reading` 的默认值），改前它就这样被
            # `final_refusal_beats_text` 读成"在册 0 个" ⇒ 收尾语写出"在册节点已清空"
            # 这种假原因（真机 07:32：57 个在册、t-000230 从未销号）。这里显式写
            # `None`：这一格不是"读到了 0"，是"根本没读到"。
            reading["count"] = None
            if run is not None:
                run.notes.append(reading["why"])
            return reading
        # ---- 任何 final 都要清仓，没有例外 ----
        #
        # "监控/被唤醒的回合不判"那条例外会是绕闸的口子 —— M 只要在一次被唤醒的回合里
        # 发 `final`，就绕过了"整棵树都要销号"的要求。所以判据只有一条：这一趟的
        # `final` 一律要过 `retire_integrity`；树没清 ⇒ 不记 final
        # （`stop_reason="final_refused"`），谁被唤醒、因为什么被唤醒都一样。
        reading["applicable"] = True
        cond = self.conductor
        mine = str(self.my_task_id or "")
        if cond is None or not mine:
            reading["checked"] = False
            reading["complete"] = False
            # 这一支是挡（fail-closed），不是"照旧放行"。
            # 为什么不让它放行：这一趟是主控（`role == M` ⇒ 这道闸有对象），却读不到
            # "名下那棵树"，于是"清没清"不知道 —— 不知道不许写成"干净"。
            missing = "conductor 没接上" if cond is None else "台账号是空的"
            reading["why"] = (
                f"还没收工：这一趟没有台账（{missing}，"
                f"{reading.get('root') or '（空）'}）⇒ 名下那棵树查不成，"
                "这一格按『没查成』挡，不按『干净』放行"
                " ⇒ 先跑 `conductor.state` 看这一趟有没有接上 conductor，"
                "接上之后再发 final（结构完整性闸）")
            if run is not None:
                run.notes.append(f"收工前的销号完整性没查成：{reading['reason'] or missing}")
            return reading
        look = getattr(cond, "retire_integrity", None)
        if not callable(look):
            reading["checked"] = False
            reading["complete"] = False
            reading["reason"] = "conductor 没有 retire_integrity（这一格没接上）"
            reading["why"] = (
                f"还没收工：{reading.get('root') or mine} 那棵树读不成 —— "
                "这个 conductor 没有 `retire_integrity`（这一格没接上），"
                "于是『整棵树都销号了没有』不知道 ⇒ 按『没查成』挡"
                " ⇒ 先跑 `conductor.state` 确认这台机器上的 conductor 是哪一版，"
                "换一个带 `retire_integrity` 的再收工（结构完整性闸）")
            if run is not None:
                run.notes.append(f"收工前的销号完整性没查成：{reading['reason']}")
            return reading
        try:
            got = look(mine)
        except Exception as exc:  # noqa: BLE001 —— 读不成不许折成"干净"
            reading["checked"] = False
            reading["complete"] = False
            reading["reason"] = f"{type(exc).__name__}: {exc}"
            reading["why"] = (
                f"还没收工：{reading.get('root') or mine} 那棵树读不成 —— "
                f"`retire_integrity` 抛了 {reading['reason']} ⇒ 按『没查成』挡，"
                "不按『干净』放行"
                " ⇒ 先跑 `conductor.state` 看台账与 conductor 还在不在，"
                "修好再发 final（结构完整性闸）")
            if run is not None:
                run.notes.append(f"收工前的销号完整性没查成（{reading['reason']}）")
            return reading
        if not isinstance(got, Mapping):
            reading["checked"] = False
            reading["complete"] = False
            reading["reason"] = "retire_integrity 的读数不是对象"
            reading["why"] = (
                f"还没收工：{reading.get('root') or mine} 那棵树读不成 —— "
                "`retire_integrity` 返回的不是对象（这一格的契约变了）⇒ 按『没查成』挡"
                " ⇒ 先跑 `conductor.state` 看这一版读数是什么形状，"
                "再接一版能读的（结构完整性闸）")
            if run is not None:
                run.notes.append(f"收工前的销号完整性没查成：{reading['reason']}")
            return reading
        for key in reading:
            if key in got:
                reading[key] = got[key]
        reading["applicable"] = True
        if not reading.get("checked"):
            reading["complete"] = False
            why = (f"还没收工：{reading.get('root') or mine} 那棵树读不成 —— "
                   f"`retire_integrity` 自己报『没查成』（{reading.get('reason') or '没给原因'}）"
                   " ⇒ 按『没查成』挡，不按『干净』放行"
                   " ⇒ 先跑 `conductor.state` 看这一趟的台账读到没有，"
                   "读得到再发 final（结构完整性闸）")
            reading["why"] = why
            if run is not None:
                run.notes.append(f"收工前的销号完整性没查成（{reading.get('reason')}）")
            return reading
        reading["complete"] = bool(reading.get("complete"))
        # ---- R9FIX-D5：收工前自动收尾（只销"静默且无未消项"的子树） ----------
        #
        # 只有"树没清"时才试：已经 complete 的树不做一次多余的 retire_ready 扫描。
        # 销完再读一次 retire_integrity —— 这读数是门自己用的，不许拿销号前的快照
        # 报"干净"或"不干净"。
        if not reading["complete"] and getattr(self, "auto_retire_before_final", True):
            auto = self._auto_retire_ready(cond, mine, run)
            reading["auto_retire"] = auto
            if auto.get("retired"):
                try:
                    got2 = look(mine)
                except Exception as exc:  # noqa: BLE001 —— 销完读不回来照样按"没查成"
                    reading["checked"] = False
                    reading["reason"] = (f"自动收尾之后 retire_integrity 读不成"
                                        f"（{type(exc).__name__}: {exc}）")
                else:
                    if isinstance(got2, Mapping):
                        for key in reading:
                            if key in got2:
                                reading[key] = got2[key]
                        reading["applicable"] = True
                        reading["complete"] = bool(reading.get("complete"))
        # ---- 程序读数（G2 第 ② 条，业主 2026-10-26：「注销前检测的能力」）
        #
        # 三件事，顺序不能换：
        #   ① 读不成 ⇒ 不拦收工（程序那一格没有"一定在跑"的证据），但必须留痕：
        #      "没查成"不许折成"没有在跑的程序"（三态纪律）；
        #   ② 有主的、还在跑的 ⇒ 这一次 final 不算完（`programs_ok=False`）：销号不可逆，
        #      而程序还在跑这件事一旦名字销掉就再没有谁与它相关了（昨晚十五个野进程的形态）；
        #   ③ 无主的 / 账说收口了而进程还在的 ⇒ 只点名、不拦：它们不属于这一支，
        #      "不许收工"管不到它们（业主第 ③ 条：无主进程读数是读数，不是门）。
        progs = dict(reading.get("programs") or {})
        running = [dict(r) for r in (progs.get("running") or ())]
        unowned = [dict(r) for r in (progs.get("unowned") or ())]
        orphans = dict(progs.get("orphans") or {})
        stray = ([dict(x) for x in (orphans.get("no_timer") or ())]
                 + [dict(x) for x in (orphans.get("finished_but_alive") or ())])
        program_text = ""
        if not progs.get("checked"):
            if run is not None:
                run.notes.append(
                    "收工前的程序读数没查成"
                    f"（{str(progs.get('reason') or '没查成')}）⇒ 不知道这一支还有没有"
                    "程序在跑（这一格不是『没有在跑的程序』）")
        else:
            from .conductor import program_span_text as _program_text  # 惰性：循环导入
            if running:
                reading["programs_ok"] = False
                program_text = ("；这一支还有 " + str(len(running)) + " 个程序在跑："
                                + "、".join(_program_text(r) for r in running[:6])
                                + (f" 等 {len(running)} 个" if len(running) > 6 else ""))
                if run is not None:
                    run.notes.append(
                        f"收工前这一支还有 {len(running)} 个程序在跑："
                        + "、".join(_program_text(r) for r in running[:6])
                        + " ⇒ 不记 final（程序还在跑，销号会把它留在后面）")
            if unowned or stray:
                # 读数（不拦）：无主程序与"账说收口了而进程还在"的那两类，M 的巡查
                # 要在异常清单里点名它们（业主第 ③ 条）。
                extra = ([_program_text(r) for r in unowned[:6]]
                         + [str(x.get("program") or "（程序名没读到）") for x in stray[:6]])
                if run is not None:
                    run.notes.append(
                        f"收工读数：盘上另有 {len(unowned)} 个无主程序、"
                        f"{len(stray)} 条账与进程对不上（{'、'.join(extra)}）—— "
                        "读数，不拦收工；巡查时按它点名")
        if not reading["programs_ok"]:
            reading["complete"] = False
        # 这一趟会不会零交付：判据与收工门同一处（`autoretire.delivery_risk`）。
        # 喂进去的是销号之后的那一份读数（上面已经重读过），所以：
        #   `ok` ⇒ final 会收；`would_refuse` ⇒ 会拒并逐号点名；`unknown` ⇒ 名册没读成。
        reading["delivery_risk"] = _AR.delivery_risk(
            reading,
            programs_ok=bool(reading.get("programs_ok")),
            programs_checked=bool(dict(reading.get("programs") or {}).get("checked")))
        if reading["complete"]:
            return reading
        nodes = [dict(n) for n in (reading.get("nodes") or [])]
        dirty = [dict(n) for n in (reading.get("dirty") or [])]
        named = "、".join(
            f"{n.get('task_id')}（{n.get('role') or '?'}，名下 {int(n.get('open_items') or 0)}"
            " 条未消项）" for n in nodes[:6])
        more = f"等 {len(nodes)} 个" if len(nodes) > 6 else ""
        # ---- 停滞读数（业主 2026-10-26 第二条裁定）
        #
        # 拒信要点名"名下有 N 个在飞子，其中 M 个已停滞超过 N 分钟"：结不了项的那一半
        # 正是这些"显示在飞、实际没动静"的子代理，父看到这一句才知道下一步是"等它"
        # 还是"处置它"。停滞不等于静默：这一句只进拒信，不改 `complete`、也不许因此
        # 销号（销号的唯一判据仍是"静默"，见 `conductor.agent_state`）。
        from .conductor import STALLED_AFTER_SEC as _STALLED   # 惰性：避免模块级循环导入
        flying = int(dict(reading.get("states") or {}).get("flying") or 0)
        stalled_ids = [str(x) for x in (reading.get("stalled") or ())]
        stall_text = ""
        if flying:
            stall_text = (f"；名下有 {flying} 个在飞的子代理，其中 {len(stalled_ids)} 个"
                          f"已停滞超过 {int(_STALLED // 60)} 分钟"
                          + (f"（{'、'.join(stalled_ids[:6])}）" if stalled_ids else ""))
        roster_dirty = bool(nodes or dirty)
        if not roster_dirty and program_text:
            # 名册清干净了、只剩程序那一格：指路只指程序那一条，不把 ack / retire_child
            # 再念一遍（那两条这时候没有对象）。
            why = (f"还没收工：{reading.get('root') or mine} 名下"
                   + program_text.lstrip("；")
                   + " ⇒ 先 `program.stop` 停掉它们再收工，或等它们自己结束；"
                   "程序还在跑之前不记 final（结构完整性闸）")
        else:
            why = (f"还没销号：{reading.get('root') or mine} 名下整棵树还有 "
                   f"{int(reading.get('count') or 0)}/{int(reading.get('total') or 0)} 个代理在册"
                   + (f"（{named}{more}）" if named else "")
                   + (f"；另有 {len(dirty)} 个已销号节点名下还有未消项" if dirty else "")
                   + stall_text + program_text
                   + _retire_refusal_advice(reading))
        reading["why"] = why
        return reading

    def _closing_on_stop_reading(self, run: "AgentLoop.LoopRun | None" = None
                                 ) -> dict[str, Any]:
        """停手那一刻补跑一次收工门，把读数交给 `agent_run_end.closing_on_stop`（G25）。

        ## 为什么要有这一格（真机读数，2026-12-02）

        `_final_gate_reading` 只有一个调用点（`run()` 里 `shape == "final"` 那一支）。
        真机 `projects/paper-rewrite-3` 第二趟 M：88 分 07 秒 / 47 步 /
        `conductor.closing` 0 次 / `stop_reason=no_progress_limit`，`agent_run_end`
        的 44 个键里 9 个收工键全部 ABSENT ⇒ 这一趟"没交东西"没有任何读数说得出。
        这一格在 `run()` 的收尾（`agent_run_end` 之前）用**只读**入口
        `closing.check_closing` 补跑一次，记下：八格逐格结论（`cells`）、
        blocker / warning 条数、`can_close`、以及「够票未落签」那一行。

        ## 它只是读数，不是闸（业主口径：读数不是门）

        - 不改 `run.stop_reason`、不改退出码、不 append `run.notes`、不写盘
          （`check_closing` 的契约就是只读；真机那 9 个键 ABSENT 是"没跑"，
          不是"跑了没过"）；
        - 读不成（没有 store / 门自己抛了 / 会话身份受控拒绝）⇒ `state="unknown"`，
          绝不静默、也不折成"可以交"；
        - `final` 那一支已经跑过门 ⇒ 记 `state="already_ran"`，不跑第二次。

        触发族见 :data:`CLOSING_ON_STOP_REASONS`；不在族里的停手理由返回 `{}`
        （`agent_run_end` 上就不会出现这一格）。
        """
        reason = str(getattr(run, "stop_reason", "") or "")
        out: dict[str, Any] = {
            "state": "", "checked": False, "reason": "", "stop_reason": reason,
            "can_close": None, "verdict": "", "machine_pass": None,
            "authoritative": False, "counts": {}, "cells": [],
            "blocker_count": None, "warning_count": None, "findings_count": None,
            "blockers": [], "warnings": [],
            "unissued": unsigned_split_reading({}),
            "never_submitted": {"count": None, "ids": []},
            "line": "", "elapsed_ms": 0,
        }
        if reason == "final":
            # final 那一支已经在 `_final_gate_reading` 里跑过门：不跑第二次，只把
            # 最后一次回执里的三格结论抄过来（没有回执就是 `checked=False`）。
            calls = [dict(x) for x in
                     (getattr(self, "_closing_gate_readings", None) or [])]
            last = dict(calls[-1]) if calls else {}
            summ = closing_readings_summary(self)
            out.update(
                state="already_ran", checked=bool(summ.get("checked")),
                can_close=last.get("can_close"), machine_pass=last.get("machine_pass"),
                verdict=str((last.get("verdict") or {}).get("verdict") or ""),
                unissued=summ, line=str(summ.get("line") or ""),
                reason=("这一趟以 final 收工：收工门在 final 那一支已经跑过，"
                        "这一格不重复跑（`already_ran`）"),
            )
            return out
        if reason not in CLOSING_ON_STOP_REASONS:
            return {}
        store = getattr(self, "store", None)
        if store is None:
            out.update(state="unknown", checked=False,
                       reason=("没有工作区（store=None）⇒ 收工门没跑成："
                               "八格与 can_close 都没有读数（不是「可以交」）"))
            return out
        try:
            from . import closing as _CL
            session_root = (getattr(self, "session_root", None)
                            or getattr(store, "root", None))
            sid = str(getattr(self, "sid", "") or "")
            ident = _CL.closing_session_identity(session_root, sid)
            if ident.problem:
                # 号不在盘上不该把整格读数一起作废（八格与它无关）：按"没有会话身份"
                # 传 `NO_SESSION`（`user_pending` 那一格记 unknown），并把原因留在读数里。
                sid_arg = _CL.NO_SESSION
                out["session_note"] = (
                    f"会话身份受控拒绝（{ident.code}：{ident.problem}）"
                    "⇒ user_pending 那一格按没有会话身份记")
            else:
                sid_arg = ident.sid
                out["session_note"] = ""
            out["sid"] = str(sid_arg or "")
            t0 = time.monotonic()
            rep = _CL.check_closing(
                store, project_dir=".", session_root=session_root, sid=sid_arg)
            out["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
            if rep.refusal or not rep.status:
                code = str((rep.refusal or {}).get("code") or "")
                out.update(
                    state="unknown", checked=False,
                    reason=(f"收工门没跑成（{code or '没有逐格读数'}）⇒ "
                            "八格与 can_close 都没有读数（不是「可以交」）"))
                return out
            verdict = _CL.closing_verdict(rep)
            warnings = [f for f in rep.findings if str(f.level or "") == "warning"]
            split = unsigned_split_reading(
                {"statements_unsigned": rep.readings.get("statements_unsigned") or {}})
            out.update(
                state="checked", checked=True,
                can_close=verdict.get("can_close"),
                verdict=str(verdict.get("verdict") or ""),
                machine_pass=verdict.get("machine_pass"),
                authoritative=bool(verdict.get("authoritative")),
                counts=dict(verdict.get("counts") or {}),
                cells=[{"check": str(c.get("check") or ""),
                        "status": str(c.get("status") or ""),
                        "why": str(c.get("why") or "")[:400]}
                       for c in (verdict.get("cells") or ())],
                blocker_count=len(rep.blockers),
                warning_count=len(warnings),
                findings_count=len(rep.findings),
                blockers=[{"check": str(b.check), "code": str(b.code)}
                          for b in rep.blockers],
                warnings=[{"check": str(f.check), "code": str(f.code)}
                          for f in warnings],
                unissued=split,
                never_submitted={"count": split.get("never_submitted_count"),
                                 "ids": list(split.get("never_submitted_ids") or ())},
                line=str(split.get("line") or ""),
                reason=str(verdict.get("reason") or ""),
            )
            return out
        except Exception as exc:  # noqa: BLE001 —— 读数坏了不许把「停」带走
            out.update(state="unknown", checked=False,
                       reason=(f"收工门没跑成（{type(exc).__name__}: {exc}）⇒ "
                               "八格与 can_close 都没有读数（不是「可以交」）"))
            return out

    def _budget_text(self) -> str:
        """给模型看的那一句"预算是多少、花了多少、还剩多少"。

        ## 三个数分开写（2026-11-28，读数说谎的 ④）

        改前的返回串是 `"{left} 美元（上限 {budget}，已用 {spent}…）"`，而
        `_step_report_wording` 在它前面又拼了一句「花销 」⇒ 模型读到的是
        「花销 16.59 美元（上限 20，已用 3.41）」：**「花销」那一格装的是剩余额**。
        真机 ode-cdc 的 M 在信箱里读到 G 的「花销 16.591480（已用 3.408520）」，
        以为 G 花了 16.59、实际只花 3.41。两个数都为真，但被标签读反了。

        现在每个数都带自己的名字：**余额 / 上限 / 已用**，顺序固定；`已用` 这个词
        沿用（每步那条 user 消息的现有判据按它判"数字是新的"），只是把它放回它该在的位置。

        ## 上限读寄存器，不读构造期那个数

        改前只读 `self.seam.usd_budget`（构造期注入的静态上限）。而"用户可追加预算"
        落在盘上寄存器（`budget.json`），`LlmSeam.budget_limit()` 才是"寄存器 > 静态
        上限 > 不限"的唯一读口（`llmseam.py` 的 docstring）。所以**有寄存器时必须报
        寄存器那个数**，不许因为它没被注入到 `usd_budget` 就说「未设置上限」——
        那正是"有寄存器却说没写"的形态。

        三态：上限为 None ⇒ 明说"未设置上限"（余额算不出来），已用那一格照报；
        已用读成 `ledger_unreadable` ⇒ `读数来自` 那一格逐字带出来（不是"花了 0"）。
        """
        spent, src = self._global_spend()
        limit: float | None
        fn = getattr(self.seam, "budget_limit", None)
        if callable(fn):
            try:
                got = fn()
            except Exception:  # noqa: BLE001 —— 读不成退回静态上限（见 `budget_limit`）
                got = None
            limit = (float(got) if got is not None
                     else getattr(self.seam, "usd_budget", None))
        else:
            limit = getattr(self.seam, "usd_budget", None)
        if limit is None:
            return (f"余额算不出来（未设置上限）；已用 {spent:.6f} 美元，"
                    f"读数来自 {src}")
        left = max(0.0, float(limit) - spent)
        return (f"余额 {left:.6f} 美元（上限 {float(limit):.6f}，"
                f"已用 {spent:.6f}，读数来自 {src}）")

    def _global_spend(self) -> tuple[float, str]:
        """全局已花 + 口径来源。缝上有 `spent_usd()` 就用它（权威账）；
        没有（替身缝 / 老调用点）就退回缝自己的累计，并如实标注 `per_seam`。"""
        fn = getattr(self.seam, "spent_usd", None)
        if callable(fn):
            got = fn()
            if isinstance(got, tuple) and len(got) == 2:
                return float(got[0]), str(got[1])
        return float(getattr(self.seam.spend, "usd", 0.0) or 0.0), "per_seam"

    def _note_spend_reconcile(self, run: "AgentLoop.LoopRun") -> None:
        """自报花销与两本实际账对一次（差多少、哪一本读不到），进写点读数。

        ## 为什么写在这一刻

        `run.spend` 刚被 `self.seam.spend.to_dict()` 定下来，而收工那一行
        （`agent_run_end`）还没落盘 —— 会话事件那一本里"这一趟"仍是开着的，
        归属规则（`sessions.runs_in_session`）照它算得出这一趟的事件求和。
        改前这一格只有自报一个数：reconB 的会话口径残差 $0.387873 是在读侧
        才第一次被算出来的（`sessions.unattributed_usd_of`），写点根本不知道
        自己这一趟的账与账本不同。

        ## 它不做两件事

        - 不改自报值：那是模型/框架的账，写点只给第二个读数（差额、两本实际账）；
        - 不当门：读数进 `errorstats` 的过程类读数 `write_point_guarded`。

        三态：账本或会话事件有一本读不到 ⇒ `unchecked`（不是"对上了"）；
        没有台账号 ⇒ 会话事件那一本无法按号归属，同样记 `unchecked`。
        """
        from . import sessions as _SS
        from . import sysresidue as _SR

        store = getattr(self, "store", None)
        root = str(getattr(store, "root", "") or "") or str(self.session_root or "")
        tid = str(getattr(self, "my_task_id", "") or "")
        #: 对账是旁路：读不成只让这一项变 `unchecked`，不许把收工带走。
        problems: list[str] = []
        ledger_usd: float | None = None
        ledger_calls: int | None = None
        if store is None:
            problems.append("没有 store ⇒ `usage_ledger` 那一本读不到")
        else:
            try:
                mine_rows = [r for r in store.rows("usage_ledger")
                             if str(r.get("task_id") or "") == tid]
                ledger_usd = round(sum(float(r.get("usd") or 0.0) for r in mine_rows), 6)
                ledger_calls = len(mine_rows)
            except Exception as exc:  # noqa: BLE001 —— 对账是旁路，读不成记三态
                problems.append(f"`usage_ledger` 没读成（{type(exc).__name__}: {exc}）")
        events_usd: float | None = None
        events_calls: int | None = None
        if not tid:
            problems.append("这一趟没有台账号 ⇒ 会话事件那一本无法按号归属（没查成）")
        elif not self.session_root or not self.sid:
            problems.append("没有会话根 / 会话号 ⇒ 会话事件那一本读不到")
        else:
            try:
                events, read_problems = _SS.read_session(self.session_root, sid=self.sid)
            except Exception as exc:  # noqa: BLE001 —— 同上
                events, read_problems = [], [f"{type(exc).__name__}: {exc}"]
            problems.extend(str(p) for p in read_problems)
            try:
                one_run = next(
                    (r for r in _SS.runs_in_session(events, sid=str(self.sid or ""))
                     if str(r.get("task_id") or "") == tid), None)
            except Exception as exc:  # noqa: BLE001 —— 同上
                one_run = None
                problems.append(f"会话事件没能按趟归拢（{type(exc).__name__}: {exc}）")
            if isinstance(one_run, Mapping):
                raw_events_usd = one_run.get("usd")
                if (isinstance(raw_events_usd, (int, float))
                        and not isinstance(raw_events_usd, bool)):
                    events_usd = float(raw_events_usd)
                raw_events_calls = one_run.get("llm_calls")
                if isinstance(raw_events_calls, int) and not isinstance(raw_events_calls, bool):
                    events_calls = int(raw_events_calls)
            elif not problems:
                problems.append("会话事件里找不到这一趟（按台账号对不上）⇒ 没查成")
        one = _SR.spend_reconcile(run.spend, ledger_usd=ledger_usd,
                                  ledger_calls=ledger_calls, events_usd=events_usd,
                                  events_calls=events_calls, problems=problems)
        problem = _SR.record_spend_reading(root, one, where=tid)
        if problem:
            run.notes.append(f"花销核对读数没记成（自报值照旧）：{problem}")

    def _system_at_step(self, facts: Mapping[str, Any], system: str, *, step: int) -> str:
        """步边界上确认 system 逐字节没变（静态/动态分离之后的守门读数）。

        改前它是"重算会变的那两格、变了就换 system"（业主裁定 J=乙）：动机是对的（`budget_left` 是模型据以决定"还能不
        能继续"的数，花销每步在涨），代价是几乎每步 system 都变 —— 而前缀缓存要求前缀逐字节相同 ⇒ 命中率结构性地是 0。
        实测（2026-10-19 本机，M 岗，非零价）：第 0 步 system 54,902 字，第 1 步 54,902 字，但从第 35,035 个字符起就不
        同（`剩余预算：5.000000 美元（…已用 0.000000…）` → `…已用 0.001200…`）。
        现在这两格在这一步的 user 消息里（`_prompt` 的尾部，现读数字）：system 逐字节稳定，而模型每步照样看得见最新余
        额与草稿本 —— 真话没丢，只是换了载体（`promptstability.SYSTEM_PLACEHOLDERS` 在 system 里那一格写的是"见每步消
        息末尾"的指路语）。
        为什么还要每步渲染一次："逐字节稳定"必须是结构上被检查的。这里每步用静态事实重算一次并逐字比：相同就复用旧串，
        不同就如实发新的并落一条带 diff 读数的 `agent_note` —— `promptstability.first_difference` 给出"从第几个字符起
        不同 + 前后各 80 字"；那一条出现 = 有人往 system 里塞回了每步会变的东西（`DYNAMIC_SECTION_WHITELIST` 就是为这
        件事存在的）。渲染成本实测 11.5 ms（`AP.system_prompt` 一次）。
        """
        cand = AP.system_prompt(self.role, registry=self.registry, **dict(facts))
        if cand == system:
            return system
        reading = PSTAB.step_stability(system, cand)
        SS.append(self.session_root, {
            "kind": "agent_note", "role": self.role,
            # 措辞刻意改了：旧的那句"system 重发（会变的事实变了）"说的是 J=乙 的正常行为，
            # 而这一步现在的正常行为是"不变"。仍然不同 ⇒ 这是一条违规读数，必须说出来。
            "note": (f"system 在步边界上变了（这一步之后仍应是同一段前缀）：第 {step} 步；"
                     f"{reading['reason']}"),
            "step": step,
            "system_sha256": hashlib.sha256(cand.encode("utf-8")).hexdigest(),
            "system_stability": reading,
        }, sid=self.sid)
        return cand

    def _record_invalid_step(self, *, run: "AgentLoop.LoopRun", step: int, call: Any,
                             cache: Mapping[str, Any]) -> dict[str, Any]:
        """把一次"没拿到可用的回复"如实落成一步（`LoopStep` + `agent_step` 事件）。

        改前这一段在 `no_reply` 那一支里就地写着；接上等待闸之后，同一段形状要在
        "等待之前的那几次失败"（重试同一轮）与"外层最后那一次失败"两处落盘。
        两处各写一份迟早漂移（`detail` / `raw_reply` 的截断口径、事件字段名都是
        同一件事），所以只留这一份实现。
        """
        bad_result = {"problem": call.problem, "detail": _clip(call.detail, 600),
                      "raw_reply": _clip(call.text, 600)}
        # 证据的根：工作区优先，其次这一趟的会话根（子代理循环可能没有单独的工作区，
        # 但会话根一定在）。不许落到进程 cwd —— 那会把证据写进跑这一趟的目录，
        # 跑测试时就是仓库根（见 `temp/outprobe/REPORT.md` 的 R1）。
        dump = _dump_invalid_reply(self.workspace_root or self.session_root, self.sid, step,
                                   call.text or "", self.role)
        if dump:
            bad_result["raw_reply_path"] = dump
        run.steps.append(LoopStep(step, "invalid", {}, bad_result,
                                  problem=call.problem, cache=cache))
        SS.append(self.session_root, {
            "kind": "agent_step", "role": self.role, "task_id": _step_task_id(self),
            "index": step, "shape": "invalid",
            "payload": {}, "result": dict(bad_result),
            "prompt_cache": dict(cache),
        }, sid=self.sid)
        return bad_result

    def _ask_step_with_reconnect(self, *, messages: Sequence[Mapping[str, Any]],
                                 system: str, step: int, task_id: str, note: str,
                                 face: Any, run: "AgentLoop.LoopRun", gate: Any
                                 ) -> tuple[dict[str, Any] | None, Any, dict[str, Any] | None]:
        """问模型一次；连接类失败按 `gate` 等待之后重试同一轮。

        为什么重试放在这一层（`ask_step` 的入口处）而不是"失败之后 `continue`"：
        循环的步号按迭代推进，`continue` 会把它推一格 —— 而这里的语义是"同一轮
        再问一次"。重试留在这一层，步号不动（判据 a 钉的就是三次失败落在同一个
        步号上），也只有这一层能在两次调用之间插进等待。

        返回 `(data, call, stop)`：
        - 普通结局：`stop is None`，交给下面原有的分档（坏 JSON / 超时 / 参数…）；
        - 连接类且这个闸已经不该再等（总等待到顶）：`stop` 带读数，外层据此停机；
          这一次失败已经在这里记过账（`_record_invalid_step`），外层不得再记一次。
        """
        while True:
            data, call = self.seam.ask_step(self._prompt(messages, step=step),
                                            system=system, task_id=task_id,
                                            note=note, face=face)
            problem = str(call.problem or "")
            if not RC.is_connection_problem(problem):
                # 只要这次不是"没连上"，链路就是通的 => 下一次再断从 base 起算
                # （DSH 的 connected()：成功即重置）。
                if gate is not None:
                    gate.connected()
                return data, call, None
            if gate is None:
                # 反真空那一档：闸被摘掉 ⇒ 保持改前行为（立刻下一轮、不等待）。
                return data, call, None
            last_round = run.no_reply_streak + 1 > self.max_bad_json
            if last_round:
                # 上限那一次仍归外层那一支：记账与停机的措辞只有一份。
                # 但"总等待已经超了"要先落在这里 —— ④ 要求停机语说清等过多久，
                # 而外层那一支的措辞是"连着 N 次"，它不说这个数。
                if gate.waited_total > gate.total_wait_sec:
                    wait = None
                else:
                    return data, call, None
            else:
                wait = gate.schedule()
                if wait is None:
                    # 单飞/已关闭：不再重试，交给外层按改前处置（不许在这里空转）。
                    return data, call, None
            exhausted = (gate.waited_total + (0.0 if wait is None else wait)
                         > gate.total_wait_sec)
            # 这一次失败要在这里记：外层只记它自己那一笔（最后一次），
            # 否则三次失败会在同一轮里被记成六笔。
            run.no_reply += 1
            run.no_reply_streak += 1
            cache = PSTAB.prompt_cache_record(call)
            bad_result = self._record_invalid_step(run=run, step=step, call=call, cache=cache)
            if exhausted:
                return data, call, {
                    "problem": problem,
                    "detail": str(bad_result.get("detail") or ""),
                    "waited_total": gate.waited_total,
                    "attempt": gate.attempt,
                    "attempts": gate.attempts,
                }
            # 等待走主时钟的唯一入口 `clock.await_io`：它照样真睡满 `wait` 秒（不是假等），
            # 同时把这一段记进主时钟的账。判据
            # `test_e_waits_outside_clock_is_zero_and_a_raw_sleep_turns_it_red` 盯的正是
            # "框架里有没有账外的等待"：这里若写回裸 `time.sleep(wait)`，
            # `clock.raw_wait_census` 会当场点名本行（`waits_outside_clock` 从 0 变 1）。
            CLK.await_io(wait, "连接类失败之后按退避梯子等待，等完再问同一轮",
                        kind="retry",
                        where="agent_loop.AgentLoop._ask_step_with_reconnect")
            gate.settle()
            SS.append(self.session_root, {
                "kind": "reconnect", "role": self.role, "step": step,
                "attempt": gate.attempt,
                "attempts": gate.attempts,
                "wait_sec": round(float(wait), 6),
                "waited_total": round(gate.waited_total, 6),
                "cap_sec": round(gate.last_cap, 6),
                "problem": problem,
            }, sid=self.sid)

    @_tracks_live_loop
    def run(self, task: str, *, summoned_by: str = "", my_task_id: str = "",
            parent_task_id: str = "", surface: str = "",
            depth: int = 1, resumed: tuple[Sequence[Mapping[str, Any]], int] | None = None,
            waiting_for: str = "") -> LoopRun:
        """跑一次循环。`task` 是这次要做的事（被召唤时就是调用方给的参数）。

        `resumed` 是 `(重建出来的消息序列, 从第几步接着跑)`（由 `run_role` 在
        `--resume` 那一趟里从检查点 + 会话记录算出来，见 `resume_messages`）——
        S-C 第 ② 步之前它是"一段文本"，现在是序列本身：给了它就「不再自己拼开头」，
        那一趟要接着说的正是"它上次说过的那些话"，重拼一遍等于换一段话重新开始。
        收件箱那一段仍然现读（新到的留言本来就该听到），投递登记也照旧做
        （那两件事是"这一趟"的事实，不是"上一趟"的）。
        """
        t0 = time.monotonic()
        self.my_task_id = my_task_id
        # 2026-12-20：每次起跑前自动把「item_state=done 但 status 还是 pending/block」的
        # 假未收口板项行收成 status=done（幂等；无行零写）。旧盘与新 stop 路径共用这一口。
        try:
            from . import pendingheal as _PH
            _PH.heal_done_task_rows(getattr(self, "store", None))
        except Exception:  # noqa: BLE001 —— 自愈失败不影响起跑；下一趟再试
            pass
        # 这一趟是被谁唤起的（`run_role` 给非 M 顶层传空串；`LlmBackend.call` 传台账行的
        # `called_by`）。顶层 own 动作拒信用它把"被召唤的子代理"与"顶层那一趟"分开：
        # 老台账行可能没写 `parent_task_id`，只看父号会把它误判成顶层。
        self.summoned_by = str(summoned_by or "")
        self.depth = depth
        # 这一趟的题面（与 `facts["task"]` 同一份文本，`_opening_transcript` 念的就是它）。
        # 存到实例上只为一件事：`_prompt` 每拍要判"题面要不要论文"
        # （「成文这道门」那一屏，`_write_menu_block`）—— `_prompt` 拿不到 `run()` 的局部量，
        # 而把题面再传一层会改 9 个调用点的签名（判据夹具也在用它们）。
        self.task_text = str(task or "")
        # ---- 兜底计时器（业主 2026-10-29 第 3 条：通用设计，每个台账号一条）
        #
        # 起跑处就挂（每号一条）。幂等：已有 ⇒ `skipped="already"`（`arm_lifeline`
        # 已实现）；销过号 ⇒ `skipped="suppressed"`（`lifeline_suppressed` 照旧）。
        # 原来只在 `_park_gate` 第 ② 支（"无事可做 ⇒ 交差"）挂一次 —— 真机 lp-ball-21
        # 的读数就是那个形态：35 条计时器里 lifeline 0 条，B 的三支一条都没有。
        #
        # ## 为什么现在不再挂死（2026-10-29 两次接线都让
        # `test_timers_and_handoff_semantics` 超时，`draft/113` 只排除了两处）
        #
        # ① 复制同号循环那一半：`_renew_lifeline` 里已有 `loop_is_live` 闸
        #    （本趟起跑登记、收工注销，见 `_tracks_live_loop`），所以活跃期每一次
        #    事件命中兜底表都只导致"续一条 + 不叫醒"，不会另起一个同号的自己。
        # ② 永远 park 那一半：`_park_reading` 早就剔了 lifeline，但 `clock.wait_any`
        #    的 `pending` 没剔 —— 起跑就挂之后，它被读成"它还在等的计时器"，
        #    于是第 ② 支（无事可做且无计时器 ⇒ 交差）永远走不到、第 ① 支永远 park。
        #    这一处现在由 `_wait_any_reading` 剔掉（同一句口径：代理对兜底表无感）。
        self._arm_lifeline_once()
        # 叫醒钩子：生产装配（`run-agent` 那条路走 `host.wired_llm_conductor`）只接了
        # `resume_runner`，没接 `set_lifeline_wake_handler` ⇒ `_renew_lifeline` 只续不叫。
        self._wire_lifeline_wake_handler()
        # 这一趟的收件人（父是谁）现算一次：它既是提示词里 `{{parent_task_id}}` 那一格，
        # 也是终态回报挂板项时用的名字（D89）。三条分支见 `_resolve_parent`。
        self.parent_task_id, self.parent_role, self.parent_problem = self._resolve_parent(
            parent_task_id, summoned_by)
        # 读写面（S1n-b）：由调用方传进来（`LlmBackend.call` 从父的名册里读到它）。
        self.surface = str(surface or "")
        # 秘书绑到这一趟的实例上（S1m）：绑上之后它的台账分片、并落一份存活标记
        # （"一实例一秘书"从对象层面落到盘上）。失败 fail-open，但要留痕。
        if self.secretary is not None and str(my_task_id or ""):
            try:
                self.secretary.bind_task(my_task_id)
            except Exception as exc:  # noqa: BLE001 —— 绑定失败不许带走这一趟
                self.secretary_problem = (f"秘书没绑上实例（{type(exc).__name__}: {exc}）"
                                          "⇒ 它的台账仍写老文件（不分片）")
        # 收件箱：`inbox` 是渲染进开场提示词的那一段，`fresh_ids` 是它渲染过的 id
        # —— 下面 `mark_delivered` 只标这一批（D75：旧的写法渲染 8 条、却把全部未投递标掉，
        # 于是第 9 条及更早的留言永久丢失）。
        inbox, fresh_ids, inbox_problems = inbox_digest(self.session_root, self.role, sid=self.sid,
                                                        parent_task_id=self.parent_task_id,
                                                        parent_role=self.parent_role)
        # ---- 业主 2026-10-22 的 B-3：「V 的判决必须递到 F（让 F 去修）」。
        #
        # 两件事在同一处算，但它们是两条独立的路（判据就是这么分工的）：
        # ① 读侧 `v_rejections` 进开场事实 —— 只读 V 的台账，与板项无关；
        # ② 递送 `deliver_v_verdicts` 走既有 `open_item` 通道把判决写成 F 名下的一项。
        # 把 ② monkeypatch 掉 ⇒ ① 照旧有读数、② 板上没有项（反真空，见
        # `tests/test_v_verdict_reaches_f.py`）。框架不替 F 改证明：两项里只有
        # 「哪一条 / 错在第几步 / 下一步该补什么」，正文一个字都不动。
        #
        # 为什么在 `board_digest` 之前：板摘要是"这一刻盘上的板"，投递要在同一步里
        # 就被看见（否则 F 这一趟读到的板永远是上一趟的样子）。
        v_text, v_details, v_problems = "", [], []
        v_delivery: dict[str, Any] = {}
        # 业主 2026-11-01（取证 A/D）：M 与 F 要读的是两个问题 ——
        # F：「我名下哪几条被打回、错在哪一步」（`v_rejections_digest`，还负责把判决递到板上）；
        # M：「全局打回了几条、断在第几步、送到了没有」（`global_v_rejections_text`，只读不投）。
        # 改前只有 F 那一档，于是 M 那一格永远渲染缺省句「名下没有被 V 判「有毛病」的证明」
        # —— 那句话在 M 身上是假的（它名下没有命题，不代表没人被打回）。
        if self.role in ("F", S.CONDUCTOR_ROLE) and self.store is not None:
            _v_root = getattr(self.store, "root", None) or self.workspace_root
            try:
                _stmt_rows = [dict(r) for r in self.store.rows("statements")]
            except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
                v_text = (f"（这一格没读成：`statements` 读不出来"
                          f"（{type(exc).__name__}: {exc}）⇒ 不是「没有毛病」）")
                v_problems = [f"statements 读不出来：{type(exc).__name__}: {exc}"]
            else:
                if self.role == "F":
                    v_text, v_details, v_problems = v_rejections_digest(
                        _v_root, _stmt_rows, store=self.store)
                    v_delivery = deliver_v_verdicts(
                        self.conductor, task_id=my_task_id, depth=depth,
                        role=self.role, details=v_details)
                else:
                    # M：只读不投（投递仍然只发生一次，在 F 的循环里；M 若也开项，
                    # 同一条判决会被开两项 —— 幂等键是按收件人+判决算的）。
                    v_text, v_problems = global_v_rejections_text(_v_root, self.store)
        # 板项（业主 A3=甲 "渲染即 seen"）：与我名下的未消项同一处现读；
        # `board_ids` 会在第一次成功的模型调用之后标成 `seen`（下面与投递标记同址）。
        board, board_ids, board_problems = board_digest(
            self.conductor, my_task_id=my_task_id, role=self.role,
            instance=str(getattr(self, "instance", "") or ""))
        notebook = notebook_digest(self.session_root, self.role,
                                   instance=str(getattr(self, "instance", "") or ""))
        replies = AP.user_replies_digest(U.read_replies(self.session_root, role=self.role,
                                                       sid=self.sid))
        run = LoopRun(role=self.role, task=task)
        run.started_at = S.now_iso()
        # 连接类失败的等待闸：每次 run 现造一只（`attempt` 是"这一趟的退避"，
        # 跨 run 复用会把上一趟的翻倍次数带进来）。三态见 `AgentLoop.reconnect`。
        reconnect_gate = self.reconnect
        if reconnect_gate is None:
            reconnect_gate = RC.gate_from_settings()
        elif reconnect_gate is False:
            reconnect_gate = None
        # 登记"这一趟起的进程"（`draft/37` §128）：强制的 `agentflow stop --force`
        # 就是按这份登记去 `taskkill /T /F` —— 只杀父进程会留下子孙继续跑
        # （§127 的真机读数：包装进程被 kill 之后子进程又跑了 12 分钟）。
        try:
            from . import stopctl

            stopctl.register_pid(self.session_root, self.role, self.sid,
                                 instance=str(getattr(self, "instance", "") or ""),
                                 task_id=str(getattr(self, "my_task_id", "") or ""))
        except Exception as exc:  # noqa: BLE001 —— 登记不上不影响这一趟，但必须留痕
            SS.append(self.session_root, {
                "kind": "agent_note", "role": self.role,
                "note": f"进程登记没写成（{type(exc).__name__}: {exc}）⇒ "
                        "`agentflow stop --force` 找不到这个进程",
            }, sid=self.sid)
        run.notes.extend(f"收件箱读取：{p}" for p in inbox_problems)
        run.notes.extend(f"工作项板读取：{p}" for p in board_problems)
        # V 判决那两条路的读数都进 notes：读侧没读成 / 递送没投成，都不许静默 ——
        # "F 这一趟没看到判决"与"V 没判过"在盘上是两件事。
        run.notes.extend(f"V 判决读取：{p}" for p in v_problems)
        if v_delivery:
            run.notes.append(f"V 判决递送：{v_delivery.get('reason') or '（没有读数）'}")
            run.notes.extend(f"V 判决递送：{p}" for p in (v_delivery.get("problems") or []))
        # 投递标记推迟到第一次成功模型调用之后（`draft/86` §4.1 的 D75 后半）。
        #
        # 为什么不能在这里就标：旧写法在任何模型调用之前落 `mark_delivered`，于是
        # "这一趟在首次 `ask_step` 之前就死掉"（`not_wired`、步 0 撞停机开关、预算已尽）
        # 会把消息的"新"标记永久吃掉 —— 消息还在盘上，但它再也不标"新"，
        # 而且会被挤进 8 条窗口（真机 579 条留言、只有 8 条被标记读过，这个形态是其中一支）。
        # 现在：先进上下文、模型真的被问过一次之后，才承认"它送达了"。
        #
        # 2026-10-24（D-52）：这两条队列从此由信箱投递点（每一次 `ask_step` 之前，
        # `_deliver_mailbox`）追加，开场那一次不再往里塞东西 —— 开卷九格已删掉
        # `inbox` / `board` 两格（见 `_opening_transcript` 的 docstring），所以
        # "开场读到的那批"不再是"进过提示词的那批"：把它们塞进来会造出
        # "没投过却标了 seen / 已投递"的那一族静默错（D-52 要治的正是它）。
        pending_delivery: list[str] = []
        # 板项那一半：投进过提示词、但还没标 seen 的项（与 `pending_delivery` 同一处落定
        # —— "模型真的被问过一次"才算它进过上下文，业主 A3 的"渲染即 seen"落在这里）。
        pending_seen: list[str] = []

        availability = self._availability()
        # 父与子两格（业主 T21 附）：数据在台账里，缺的一直是"渲染给模型看"。
        # `children` 是这一趟开始那一刻的名单；`parent_problem` 非空时如实进 notes
        # （"父是谁没读成"不许静默 —— 那会让回报挂错名字而没人知道）。
        children_text = self._children_text()
        if self.parent_problem:
            run.notes.append(f"父代理没读成：{self.parent_problem} ⇒ 回报挂在这一趟自己名下")
        # 提示词那一格：读成了 ⇒ 真编号（顶层发起时是空串 ⇒ 提示词层渲染"顶层发起"
        # 那句缺省）；没读成 ⇒ 把理由端上去 —— 拿自己的编号冒充父的编号是最坏的
        # 一种"看起来成功"（模型会照它去沟通）。
        parent_fact = self.parent_task_id or (
            f"（没读成：{self.parent_problem}）" if self.parent_problem else "")
        # G8（业主 2026-10-27 裁定）：装配期起的程序也要记在这一趟名下。
        # 装配期唯一会 spawn 的是这两次工具链读数（`toolchain._version_of` → `lean --version`；
        # 真机 `projects/mp3-r4` 的 `tm-000001` 空号就是它，而同一局另外 12 条工具路径起的
        # 程序全都有号）。所以 `with` 只包这两行、不包整趟：包整趟要重排这一段几百行缩进，
        # 只多覆盖"收尾期"那几个落点（`clock._CURRENT_RUN_TASK_ID` 的 docstring 里写着这个缺口）。
        # `run_as` 只有时钟读 ⇒ `current_task_id()` 的语义一个字节都不变，工具路径逐字节不变。
        with CLK.run_as(str(self.my_task_id or ""), self.role):
            _toolchain_facts = AP.toolchain_facts_text()
            _toolchain_formal = AP.toolchain_formal_text()
        facts = dict(task=task, summoned_by=summoned_by, task_id=my_task_id, depth=depth,
                     parent_task_id=parent_fact, children=children_text,
                     board=board,
                     # 2026-10-22（业主 B-3）：我名下被 V 判「有毛病」的证明明细
                     # （读侧那一格；递送那一条走 `deliver_v_verdicts` 的板项）。
                     v_rejections=v_text,
                     # 2026-12-13（启动自愈清扫）：这一趟起跑前清了什么（只念在开场
                     # 那条 user 消息里；它按"这一趟启动"变，不是 system 的前缀）。
                     selfheal=str(getattr(self, "selfheal_text", "") or ""),
                     budget_left=self._budget_text(), inbox=inbox,
                     workspace_root=self.workspace_root, availability=availability,
                     notebook=notebook, user_replies=replies,
                     # 这台机器能不能做形式化核验（现算一次，`draft/37` §89）：
                     # E 在 T1 第 3 趟把 6 次 check_formal 花在 `import Mathlib` 上，
                     # 而框架早就知道本机没装 Mathlib —— 事实必须进模型看得见的地方。
                     # `toolchain_formal` 是同一批读数的第二种用法（怎么写），
                     # 只发给手上真有 `formal.*` 的角色（业主裁定 G；2026-10-22 之后
                     # 受众由 `agent_prompts._FORMAL_ENTRY_TOOLS` 现算，今天只有 L）。
                     toolchain_facts=_toolchain_facts,
                     toolchain_formal=_toolchain_formal,
                     # 派活上限（业主裁定 A）：数字从这一次 run 的 Policy 现算，
                     # 不写死 —— `cli.py` 就传过 `wall_clock_sec`，写死的数字在
                     # 覆盖过的 run 里是谎话。没有 conductor 时退回默认 Policy（那一档
                     # 的派活本来也不会发生：没有 conductor 就没有 summon）。
                     parent_limits=AP.parent_limits_text(
                         getattr(self.conductor, "policy", None) or P.Policy(), self.role,
                         depth=depth))
        # ---- 静态/动态分离（2026-10-19；2026-10-21 扩到"跨 run 也会变"的十格）：system 只拿"任何两趟
        # 都逐字不变"的事实。根因：`budget_left` / `notebook` 是这一步现算的，`task` / `task_id` / `depth` /
        # `parent_task_id` / `summoned_by` / `children` / `board` / `inbox` / `user_replies` /
        # `workspace_root` 是这一趟的事实 —— 前者让"同一趟第 2 步"命中不了、后者让"另一趟第一步"命中不了
        # （实测：两份不同的活从第 95 个字符起就不同），而上游前缀缓存要求前缀逐字节相同。现在这些值走
        # user 消息（每步会变的两格在 `_prompt` 尾部现读，其余十四格在 `_opening_transcript` 里），system 只留
        # 静态指路语（`promptstability.SYSTEM_PLACEHOLDERS`）；`moved`（判为"会变"的键）落进
        # `agent_run_start` ⇒"哪些事实被挪出了 system"在盘上可复核，不用读这段代码。
        system_facts, moved_facts = PSTAB.split_facts(
            {k: v for k, v in facts.items() if k != "selfheal"})
        # `prompt_audit` 用同一份 system 事实：它的 `prompt_sha256` 从此等于
        # 真正发出去的那版 system 的哈希（改前它等于"开局带实时预算那一版"）。
        run.prompt_audit = AP.prompt_audit(self.role, registry=self.registry, **system_facts)
        system = AP.system_prompt(self.role, registry=self.registry, **system_facts)
        if resumed is None:
            start_step = 0
            # ---- S-C（裁定 5甲）第 ① 步：历史载体从"一段字符串"换成消息序列。
            #
            # 开场那一整段（收件箱/任务/身份）是序列里的第一条 `user` 消息；
            # `transcript` 从此是 `render_messages(messages)` 的渲染（逐字不变），
            # 所以它的所有读者（Web UI 回放、续跑、`--resume`）这一步之后照旧。
            messages: list[dict[str, Any]] = [user_message(
                _opening_transcript(**opening_facts(facts)))]
        else:
            rebuilt, start_step = resumed
            run.resumed_from = start_step
            # S-C 第 ② 步：续跑拿到的是消息序列（不是一段文本）——
            # 于是"接着上次那份对话"这句话从"两段字符串相等"变成"两条序列逐条相等"。
            messages = [dict(m) for m in rebuilt]
            # 注意：这里「不」把"上一趟停在等谁"写进 `run.waiting_for`。
            # 那个字段的口径是"这一趟停在等谁"，而上一趟的值只进下面那条 start 事件
            # （它是续跑的输入面）。混用会让一趟收工（final）的 run_end 事件里
            # 挂着一个旧 qid —— 读的人会以为它停在等那个问题。

        # ---- 同号多趟：这一趟在台账上的起点（2026-12-11，审计 §4.1）----
        #
        # 台账行的 `started_at` 是 `(task_id, started_at)` 的后半。续跑时台账在起跑前
        # 就换了新起点，而这条 start 的 `ts` 是之后才写的（秒级、可能差一秒）——
        # 只按 `ts` 配平会认不出"现在跑的是哪一趟"（`stopctl.reconcile_dead_rows`
        # 不许猜，认不出就跳过）。这里把台账上那个起点原样抄进事件，读侧优先用它。
        # 读不到就不写（老工作区没有这一格时，读侧退回 `ts`，见 `stopctl._runs_by_task`）。
        _run_started_at = ""
        try:
            if self.store is not None and str(my_task_id or ""):
                _mine = next((r for r in self.store.rows("tasks")
                              if str(r.get("task_id") or "") == str(my_task_id)), None)
                _run_started_at = str((_mine or {}).get("started_at") or "")
        except Exception:  # noqa: BLE001 —— 读不到这一格不许带走这一趟（读侧有退回口径）
            _run_started_at = ""

        SS.append(self.session_root, {
            "kind": "agent_run_start", "role": self.role, "task": task,
            "summoned_by": summoned_by, "task_id": my_task_id, "depth": depth,
            "run_started_at": _run_started_at,
            # 实例身份（K1/SH-24）：这一趟是哪一个实例。`task_id` 只回答「哪一趟活」，
            # 同一角色两个并发实例各自有号、却看不出「谁是谁」—— 这一格补的就是它。
            # 空串 = 这一层没有实例标签（与 `host.get` 的「空串 = 单例」同一语义）。
            "instance": str(self.instance or ""),
            "prompt_version": run.prompt_audit.get("prompt_version"),
            "prompt_sha256": run.prompt_audit.get("prompt_sha256"),
            # 续跑那两栏：从第几步接着跑、上一趟停在等谁。两者都是"这一趟不是全新的"
            # 这件事的读数 —— 事后看会话记录时，"它是从第 5 步接上的"与"它从第 1 步
            # 重跑了一遍"在别处长得一模一样（步号都从 5 开始之后才分得开）。
            #
            # `resumed_from` 的口径逐字是「这一趟真的从第几步接着跑」（0 = 全新开始）。
            # 被拒的续跑（指纹不符 / 还在等）写的是另一个字段 `resume_attempted_from`
            # —— 它们一步都没跑，写 0 会被读成"它从第 0 步续的"（见 `_note_resume_refusal`）。
            "resumed_from": run.resumed_from, "waiting_for": str(waiting_for or ""),
            # ---- 2026-10-21：开场那条 user 消息要念的十二格事实，原文落在这里。
            #
            # 为什么必须落事件（而不是续跑时现读）：`resume_messages` 要把这一趟的
            # 第一条消息逐字节重建出来（判据：`rebuilt == run.messages`），而那十二格
            # 里有四格（`children` / `board` / `user_replies` / `parent_task_id`）在续跑那一刻
            # 已经可能变了（又有子代理收工、板上又多一项、用户又答了一句）。现读会让
            # "重建的那一段"与"当时那一段"不是同一段 —— 而两边都自称是同一趟。
            # 它们是这一趟开始那一刻的快照，与 `children` 那一格的口径逐字一致。
            #
            # 为什么整包一格（而不是十格平铺在后面）：上面已经平铺了 `task` /
            # `summoned_by` / `task_id` / `depth` 四格（它们本来就在事件里），平铺会撞键。
            # 键名就是 `_opening_transcript` 的入参名（`OPENING_FACT_KEYS` 是那份列名的
            # 唯一来源）：改名会让重建悄悄少一格，而少一格只表现为"开场那句话短了点"。
            "opening_facts": opening_facts(facts),
            # 这一趟有哪些事实被判定为"会变"、因而从 system 挪进了 user 消息
            # （`promptstability.STEP_VOLATILE_FACTS` 那份登记表）。前缀缓存能不能命中
            # 全看这一格是不是空的（空 = system 里没有任何会变的东西）。
            "system_dynamic_facts": sorted(moved_facts),
        }, sid=self.sid)

        # 原生工具面（`draft/37` §49/§50）：广告这一岗的工具 + 循环的非工具形状。
        # 造不出来（比如一个没有 `for_role` 的注册表、或广告名撞车）不是致命：
        # 那就回落去文本 JSON 协议，并把原因留在会话记录里 —— 静默回落会让
        # "这一趟走的是哪条协议"在事前事后都不可读。
        face = None
        try:
            face = LL.build_tool_face(self.role, self.registry)
        except Exception as exc:  # noqa: BLE001 —— 造不出面就回落，不拖垮整趟
            SS.append(self.session_root, {
                "kind": "agent_note", "role": self.role,
                "note": f"原生工具面没造出来（{type(exc).__name__}: {exc}）⇒ 回落文本 JSON 协议",
            }, sid=self.sid)
        SS.append(self.session_root, {
            "kind": "agent_tool_face", "role": self.role,
            "advertised": len(face.functions) if face is not None else 0,
            "sha256": face.sha256 if face is not None else "",
        }, sid=self.sid)
        self._face = face          # `_prompt` 要用它决定"名字从哪来"那一句

        # 活性读数的游标（`draft/37` §136）：上一步的"调用键"与"读数"，以及连击数。
        # `same_call` = 连续同调用；`dead` = 连续同调用 + 同读数（后者才是"没有新事实"）。
        #
        # ## 计数按委托记账（业主 2026-10-10 裁定 12-F + 补充）
        #
        # 逐字：「只有主控会和用户交互，其余子代理不会和用户交互，适应性地改为每做完一个委托清一次」。
        # 于是清零的触发点有两条（都在本文件里现成可判）：
        #   ① 委托边界：这里（新委托开始）与收工处（委托做完）各清一次 —— "这一次委托之内的账"；
        #   ② 只有主控：新的用户消息/插话到手时清（下面那段判 `channel == "user"` 的地方）——
        #      子代理收不到用户消息，这条对它们在结构上不存在。
        # 父代理的一条普通留言不清：留言不是新委托，否则"同一件事被反复要求"最该被发现的时候会被清掉。
        prev_key = ""
        prev_reading = ""
        same_call = 0
        #: 「同一条路」的游标与连击（D31）：上一个粗键，以及它连着出现了几次。
        prev_stall = ""
        stalled = 0
        #: 这两格是读数（提醒过几次），与"因此停了没有"分开报（裁定 10丙 要的两档分开）。
        nudged_calls = 0
        nudged_stalls = 0
        counters_reset_at = start_step        # 最近一次清零发生在第几步（可复核"这一次委托从哪算起"）
        #: D-68 收工门被拒之后用来分辨"试过没有"的那一份读数（Q12，2026-10-26）。
        #:
        #: 第一封拒信原样留一份：收尾时要拿它比"在册节点少了没有"—— 少了 = 它动过
        #: 销号工具、只是没销干净；一个没少 = 它一次都没试（mp3-r3 那一趟就是这个形态：
        #: 17/17 在册、`retire_child` 零次）。两种形态的下一步处置相反，所以必须分得开。
        first_refusal: dict[str, Any] | None = None
        #: 步数上报（业主 2026-10-10 裁定 12-K）。裁定原文逐字：「步数上限不做为硬标准，
        #: 不设机器闸，但向父代理报告步数超限行为，由父代理决定继续放行还是刹停」——
        #: 原文里的「超限」是当时的叫法（历史原文，不是现在的产品文案）；2026-11-09 起
        #: 本仓统一叫「步数报告」，正文与主题都不许再用那个词（D11）⇒
        #: `max_steps` 从"循环自己收工的理由"变成报告节奏：跨过它只落一条上报，
        #: 循环照常继续（父代理什么都不做 ⇒ 继续跑；要停由它走 `interrupt`）。
        #: 文案是对账，不是上限（D11，2026-11-09）：正文叫「步数报告（仅上报）」、
        #: 主题写「不是上限」—— 旧词「超限」会让人以为撞了闸，而闸本来就没有。
        #: `max_steps <= 0` = 不上报（D11 第②件）：改前 `max(1, 0)` 会变成"每步都报"。
        #: 保留的闸只有两件 —— 预算与墙钟（它们不是"轮次预算"），以及 S-D 那道判停。
        report_every = _step_report_every(self.max_steps)
        reports_sent = 0
        next_report_at = report_every        # 0 ⇒ 永远不跨过（不上报）

        #: 不设步数硬闸（照 DSH：它的 agent-loop 里没有 maxSteps 这类字段）。
        #: 出口只有 `break`（收工 / 叫停 / 预算 / 墙钟 / 判停 / 未接线…），每个都带自己的 stop_reason。
        #:
        #: 拆分口径的待执行条目（一步给 N 条调用 ⇒ 这里排着 N 条，逐条执行、逐条计步）。
        pending: list[Any] = []
        dispatch: Any = None
        turn_call: Any = None
        turn_cache: dict[str, Any] = {}
        for step in self._step_counter(start_step):
            if next_report_at and step + 1 >= next_report_at:
                # 跨过节奏 ⇒ 上报（四样读数：已用步数 / 最近在做什么 / 花了多少 / 还没交 final）。
                # 它不改循环行为：父代理不动作就继续跑 —— 这正是本裁定的核心判据。
                reports_sent += 1
                next_report_at += report_every
                step_note = (
                    f"步数报告（第 {reports_sent} 次，仅上报）：已用 {step + 1} 步"
                    f"（阈值 {self.max_steps}，不是上限）；"
                    "最近三步：" + "；".join(_call_brief(s.shape, s.payload) for s in run.steps[-3:])
                    + f"；预算：{self._budget_text()}；到这一步为止没有 final。"
                )
                SS.append(self.session_root, {
                    "kind": "agent_note", "role": self.role, "note": step_note,
                    "steps_used": step + 1, "threshold": int(self.max_steps),
                    "reports_sent": reports_sent,
                }, sid=self.sid)
                # 报给父代理；主控是顶层（`depth == 1`，上面没有人可发）⇒ 读数留在会话里，
                # 由它自己裁。判"有没有父"用的是层号而不是 `summoned_by`：
                # `run_role` 给顶趟的 `summoned_by` 填的就是 `S.CONDUCTOR_ROLE`
                # （`agent_loop.py::delivery_addressing`），所以"父的角色是 M"这件事既可能是顶层、
                # 也可能是"被 M 召唤的孩子"—— 两者用 `summoned_by` 分不开，
                # 而 `depth` 分得开（顶趟 1、被召唤 2 起，`agent_loop.py::run_role`）。
                parent_role = str(self.parent_role or "")
                if int(self.depth or 1) > 1 and parent_role:
                    # 名册（业主 2026-10-19）：步数上报也是"代理发给代理"（它挂的是
                    # 我的名字 `sender=self.role`，不是框架通报）。收件人是父，
                    # 按父的绝对编号过同一份判据；名册拒了就不发，并把理由留在
                    # `run.notes` 里（"没发出去"不许长得像"报过了"）。
                    _addr, _gate = self._roster_gate(
                        parent_role, to_task_id=str(self.parent_task_id or ""))
                    if _gate:
                        run.notes.append(
                            f"步数上报没发出（受控拒绝 {_gate['refused']}）：{_gate['error']}")
                    else:
                        _mid, mproblem = send_message(
                            self.session_root, sender=self.role, to=parent_role,
                            subject=f"步数报告：{self.role} 已用 {step + 1} 步（不是上限）",
                            body=step_note, sid=self.sid, from_task_id=my_task_id,
                            # 进度对账，不是"我回来了"（D11 第③件）：时钟读这一格，
                            # 只落消息、不记事件 ⇒ 父的等待计时器不被这条留言唤醒。
                            extra={"progress": True})
                        if mproblem:
                            run.notes.append(f"步数上报未送达：{mproblem}")
            stop_reason = self._user_stop_reason(run)
            if stop_reason:
                # 人叫停：把这一步之前做过的事「如实收尾」（不是把进程杀掉）。
                # `draft/37` §125 的真机读数：用户在单趟 `run-agent` 里叫停，
                # 那一趟继续跑了 60 多个任务、烧掉 $0.98，最后只能强杀 ——
                # 强杀的结果是台账里没有 `agent_run_end`、盘上没有步检查点，
                # "跑到哪儿了"事后无从回答。这条 break 就是补那一格。
                run.stop_reason = stop_reason
                run.final = run.final or self._stop_note(stop_reason, step)
                # 「接收到停的时候，剩余任务委托状态自动变成 block」—— 收停的这一支
                self._block_remaining(run, stop_reason)
                # S4-b（`draft/84` §2.2）：停止沿边下发 —— 给我还在飞的直接子代理
                # 各开一条 `notice`/`ack` 板项（ack 才算传达到）。放在 break 之前：
                # 这一趟马上就要收工，边上的通知是它最后一次能做的事。
                out = self._notify_children_of_stop(stop_reason)
                if out:
                    run.notes.append(out)
                SS.append(self.session_root, {
                    "kind": "agent_note", "role": self.role,
                    "note": (f"{self._stop_headline(stop_reason)}（{stop_reason}）"
                             f"⇒ 第 {step} 步之后收工；"
                             "已做过的事留在台账与会话记录里，步检查点由 run_role 落盘"),
                }, sid=self.sid)
                break
            budget = getattr(self.seam, "budget_limit", None)
            limit = self.seam.usd_budget if budget is None else budget()
            spent, spent_src = self._global_spend()
            if limit is not None and spent >= limit:
                run.stop_reason = "budget"
                run.final = run.final or (
                    f"预算已耗尽，停止（**全局**已用 {spent:.6f} / 上限 {limit:.6f}；"
                    f"已花读数来自 {spent_src}；"
                    "没有继续调用模型）。追加预算（`agentflow budget --add` 或网页上的预算窗口）"
                    "之后用 `--resume` 可以接着跑。")
                # 业主 2026-10-12：「扣完时自动发送优雅停止请求（这时预算可能会继续扣成
                # 负的一点点，但无大碍）」。三件事一起做：
                # ① 给我还在飞的直接子代理各开一条停止通知（复用用户叫停那一套：板项 + ack）；
                # ② 在工作区落一个一次性停机记录（`stopctl` 的三态 + 历史）——
                #    它让别的进程（CLI 起的另一条循环、E 的实验子进程）也看得到"该收了"；
                # ③ 立刻把它消费掉（记一笔历史、撤走文件）：否则"追加预算后 --resume"会在
                #    第 0 步被自己上一趟留下的开关当场停掉 —— `draft/37` §140 那个 bug 的同一形态。
                out = self._notify_children_of_stop("budget")
                if out:
                    run.notes.append(out)
                # 业主 2026-10-12/13：预算耗尽自动触发的优雅停止走同一条路 ——
                # 剩余任务与委托在这里由框架翻 block（不是等模型自己声明）
                self._block_remaining(run, "budget")
                note = self._land_budget_stop_record(limit)
                if note:
                    run.notes.append(note)
                break
            # ---- 回合前段（一个"回合" = 一次模型调用）
            #
            # 拆出来的条目还排着（`pending` 非空）⇒ 这一趟不向模型要新东西，直接执行下一条：
            # 一个回合管 N 条调用，而"要一次模型"这件事只发生在队列空的时候。
            # 于是"一步给 N 条"与"一步给 1 条"走的是同一条执行路径（`stepdispatch` 的拆分结果），
            # 循环里没有第二支"多条怎么办"。
            if not pending:
                # ---- ENVELOPE-R2（2026-12-02）：同一拒因那一档的**判停在回合边界**
                #
                # 一个回合的条目到这里全部执行完了（`pending` 空 = 下一次模型调用之前）。
                # `_refusal_beat` 在上面的逐条循环里只写读数、不 break ⇒ 这一回合剩下的
                # 条目照常执行（真机那 5 条不再是 `not_executed`），`dead_loop_nudge` 那句
                # 提醒也稳稳落在这一次模型调用的上下文里。
                #
                # 一条边界判据要同时满足两件事：该停的（一回合接一回合撞同一道闸）到这里
                # 停；不该停的（一个回合里 N 条同形）在第 1 个回合根本到不了这里。
                # 反真空：把这一支摘掉 ⇒ 判停永远不落地（`refusal_stopped` 有、收工没有）。
                if run.refusal_stopped and run.stop_reason == "no_progress_limit":
                    self._land_refusal_stop(run, step=step,
                                            brief=run.refusal_stop_brief)
                    break
                # ---- 集体插话（`draft/39` §3.11 二 D07，用户 2026-10-05 裁）
                #
                # 摆在下一步开头：插话不是"再来一条消息"，而是"做这一步之前先看它"。
                # 为什么在预算判据之后、`ask_step` 之前：预算耗尽/用户叫停时不该再被插话
                # 拖着做事；而这一步的提示词是下一句就要发出去的，插话必须在那之前进去。
                new_interjections, ij_problems = read_interjections(self.session_root, self.role,
                                                                    sid=self.sid)
                run.notes.extend(f"插话读取：{p}" for p in ij_problems)
                if new_interjections:
                    ids = [str(i.get("interjection_id") or "") for i in new_interjections]
                    messages.append(user_message(_interjection_block(new_interjections)))
                    _p, seen_problem = mark_interjections_seen(self.session_root, self.role, ids,
                                                               sid=self.sid, step=step)
                    if seen_problem:
                        run.notes.append(f"插话消费登记失败：{seen_problem}")
                    # ---- 新用户消息 ⇒ 进度计数清零（裁定 12-F；只有主控有这条通道）
                    #
                    # 逐字理由（DSH 的承诺，照搬）：「A new user message clears the count,
                    # so a fresh instruction is never treated as a loop」。
                    # 只有 M 收得到用户插话（`read_interjections` 对非主控直接返回空表），
                    # 所以这一格结构上只对主控生效；子代理按"委托边界"清零（见循环头的说明）。
                    # 父代理的一条普通留言不清：留言不是新委托 —— 那条负控在
                    # `tests/test_the_progress_counts_are_per_delegation.py` 里。
                    if any(str(i.get("channel") or "") == "user" for i in new_interjections):
                        prev_key, prev_reading, prev_stall = "", "", ""
                        same_call, stalled = 0, 0
                        counters_reset_at = step
                        # Q17 的同一拒因 streak 按同一句理由清零（新指令不是"同一个循环"）。
                        # `refusal_max` 不清：它是这一趟的最长连击，与 `dead_loop_max` 同族。
                        run.refusal_key, run.refusal_reading = "", ""
                        run.refusal_streak = 0
                        run.refusal_turn = -1
                # ---- S-B（裁定 7乙 + 8乙 + 12-I=甲）：步边界上的压缩判定。
                #
                # 位置与理由：读插话之后、`ask_step` 之前 —— 这一步的提示词是下一句就要发出去的，
                # 压缩必须在那之前生效；而插话（新用户消息）不该被刚压过的历史吃掉。
                # 判定本身在 `_maybe_compact`（它负责三态、事件三件套与"只压一次"的闸门）。
                messages = self._maybe_compact(messages, step=step, run=run)
                # ---- 步进落痕（停滞读数的写侧，业主 2026-10-26 第二条裁定）
                #
                # 位置在这一步的步边界、`ask_step` 之前：停滞那一格问的正是"它最近一步
                # 是什么时候"，所以每一步都要落一次（只在收工时写的读数永远回答成
                # "没在走"）。写不成只影响那一格的可信度，不许拦住这一步 —— 于是问题
                # 只进 `run.notes`，不抛、也不参与任何判定。
                stamp_problem = self._stamp_step(step=step)
                if stamp_problem:
                    run.notes.append(f"步进落痕：{stamp_problem}")
                # ---- 信箱投递点（D-52）：每一次 `ask_step` 之前投一次增量。
                #
                # 为什么必须在压缩之后：压缩会把历史换掉（`surface_op` 的位置 span），
                # 增量段是"这一步才到的"，它不该被刚压过的那一段吃掉；而它又必须
                # 在提示词拼出来之前进 `messages` —— 这一步的提示词是下一句就发出去的。
                # 投进去的板项 / 留言的承认推迟到下面 `call.ok` 那一支（同一条纪律）。
                mailbox = self._deliver_mailbox(step=step, messages=messages, run=run)
                pending_seen.extend(x for x in mailbox.get("item_ids") or ()
                                    if x not in pending_seen)
                pending_delivery.extend(x for x in mailbox.get("msg_ids") or ()
                                        if x not in pending_delivery)
                if mailbox.get("item_ids"):
                    run.mailbox_items.extend(str(x) for x in mailbox["item_ids"])
                if mailbox.get("msg_ids"):
                    run.mailbox_msgs.extend(str(x) for x in mailbox["msg_ids"])
                # ---- 挂机（2026-10-27）：这一拍调不调模型。
                #
                # 位置是结构性的：投递之后（唤醒已经被消费、信箱已经投完）、`ask_step`
                # 之前。业主口径是「挂机是将进程挂在时钟上」，而改前这里没有这一支 ——
                # 父代理起了 `wait_for` 之后循环照旧每拍问模型（真机读数
                # `parked_steps=3 / parked_calls=3`，见 `docs/WIRING-AUDIT-2026-10-27.md`）。
                # 判定只在 `_park_gate` 一处，这里只消费它的结论。
                park = self._park_gate(step=step, run=run, mailbox=mailbox)
                if str(park.get("decision") or "") == "idle":
                    # ---- 无事可做 ⇒ 受控收口（两个同族触发面，2026-12-09 / 2026-12-11）
                    #
                    # ① 唤醒趟：连续 `IDLE_WAKE_LIMIT` 拍只消费到"等谁"的唤醒；
                    # ② 空场：连续 `EMPTY_SCENE_LIMIT` 拍零计时器 / 零等谁 / 零待办
                    #    （2026-12-11 审计 §5-3，`_park_gate` 第 ⑥ 支）。
                    # 两者同一条出口：不挂机（那会把循环锁继续吃在"等下一拍"上）、
                    # 不交差（无事可做不等于这件事做完了）、也不空转：以 `final` 收口，
                    # `run_role` 的收行闭包把顶趟那一行写成终态。文案按触发面分开，
                    # 读数里带 `idle_kind`，事后读得出是哪一档。
                    kind = str(park.get("idle_kind") or "wake")
                    if kind == "empty":
                        streak = int(run.park.get("empty_scene_streak") or 0)
                        run.final = (
                            f"空场收口：连续 {streak} 拍没有计时器、没有等谁、没有待办、"
                            "名下也没有在跑的下级 ⇒ 受控收口（不挂机、不空转；"
                            "不是把这件事做完了）")
                    else:
                        streak = int(run.park.get("idle_wake_streak") or 0)
                        run.final = (
                            f"唤醒回合没有可做的事：连续 {streak} 拍只消费到「等谁」的唤醒，"
                            "而没有新投递、没有未消的板项、没有在等谁、没有计时器、"
                            "研究也尽了 ⇒ 受控收口（不挂机、不空转；不是把这件事做完了）")
                    run.stop_reason = "final"
                    SS.append(self.session_root, {
                        "kind": "agent_note", "role": self.role,
                        "task_id": str(self.my_task_id or ""), "step": int(step),
                        "note": run.final, "idle_kind": kind,
                        "idle_wake_streak": int(run.park.get("idle_wake_streak") or 0),
                        "empty_scene_streak": int(run.park.get("empty_scene_streak") or 0),
                        "empty_reason": str(park.get("empty_reason") or ""),
                    }, sid=self.sid)
                    break
                if str(park.get("decision") or "") == "handoff":
                    # ---- 交差（业主 2026-10-27 第四条）：无事可做且无计时器 ⇒
                    # 向父代理报告，父代理把它记为静默。位置必须在 `ask_step` 之前：
                    # 这一档的定义就是"手上没有可问模型的事"，问一次就多花一次调用，
                    # 而业主点名的正是"这时候它交差了"。
                    self._hand_off(step=step, run=run)
                    break
                if park["skip_model"]:
                    continue
                # 静态/动态分离之后 system 本该一个字节都不变；这里每步确认一次
                # （变了就如实发新的并落一条红灯读数，见 `_system_at_step`）。
                system = self._system_at_step(system_facts, system, step=step)
                data, call, reconnect_stop = self._ask_step_with_reconnect(
                    messages=messages, system=system, step=step, task_id=my_task_id,
                    note=f"{self.role}.step{step}", face=face, run=run,
                    gate=reconnect_gate)
                if reconnect_stop is not None:
                    # ④：等也等过了、还是没回来 ⇒ 停机（与"根本没等"的那一档分开说）。
                    # 措辞里保留"没拿到可用的回复"：这是 no_reply 这一档的名字，
                    # 台账的失败原因那一格读的就是它（`task_outcome_of_loop_stop` 的下游）。
                    run.stop_reason = "model_unreachable"
                    run.final = (
                        f"连着 {run.no_reply_streak} 次没拿到可用的回复：第 {step + 1} 步一共等过 "
                        f"{_sec_text(reconnect_stop.get('waited_total') or 0.0)} 秒还是没回来"
                        f"（共试了 {int(reconnect_stop.get('attempts') or 0)} 次；"
                        f"最后一次：{reconnect_stop.get('problem')}；"
                        f"{_clip(str(reconnect_stop.get('detail') or ''), 200)}）—— "
                        "这不是它回了坏 JSON，是这台机器到模型的那条路不通；停止。"
                        "网络/DNS 与本机到 api 的通路恢复之后可以 `--resume` 续跑。")
                    break
                # 这一步那次调用的缓存读数（三态：上游没给 ⇒ `hit`/`miss` 都是 `None`，
                # 不许折成 0）。它随后挂进这一步的 `LoopStep` 与 `agent_step` 事件 ——
                # 改前上游的读数只到 `SeamCall` 为止，一条 run 记录里都没有它。
                step_cache = PSTAB.prompt_cache_record(call)
                # 模型真的被问过一次之后才登记投递（推迟标记的落点，见上面那段注释）：
                # "模型真的被问过一次"= 这一批消息确实进了上下文 ⇒ 承认它送达。
                if pending_delivery and call.ok:
                    problem = mark_delivered(self.session_root, self.role, pending_delivery,
                                             sid=self.sid)
                    if problem:
                        run.notes.append(f"投递登记失败：{problem}")
                    pending_delivery = []
                if pending_seen and call.ok:
                    # 渲染即 seen（业主 A3=甲）：这一步的提示词里带了它们 ⇒ 标 seen。
                    # 只标渲染过的那些（`board_digest` 返回什么就标什么，D75 的口径）。
                    still: list[str] = []
                    for item_id in pending_seen:
                        state, why = self.conductor.mark_item_seen(
                            item_id, by_task_id=my_task_id, step=step)
                        if not state:
                            still.append(item_id)
                            run.notes.append(f"工作项 {item_id} 没标成 seen：{why}")
                        elif state == "ack_unbacked":
                            run.notes.append(f"工作项 {item_id}：{why}")
                        else:
                            # S4-b：停止通知（`kind=notice`、`expects=ack`）读到就算收到
                            # ⇒ 框架替这一趟 ack 它（"ack 才算传达到"，`draft/84` §2.2）。
                            # 为什么框架可以代 ack：这条通知的对象是这一趟进程（收工），
                            # 不是要模型交付的活；模型有没有"表态"不影响它已经收到这件事。
                            ack_note = self._ack_stop_notice(item_id, step)
                            if ack_note:
                                run.notes.append(ack_note)
                    pending_seen = still
                if data is None:
                    args_error = call.problem == "judge_bad_args"
                    # 「没拿到可用的回复」不进坏 JSON 那一档（`LoopRun.no_reply` 的说明）：
                    # 它不是"它说错了"，是我们没收到能用的回答。
                    no_reply = _is_no_reply(call.problem)
                    auth_failed = call.problem == "judge_auth_failed"
                    if args_error:
                        run.bad_args += 1
                        run.bad_args_streak += 1
                    elif no_reply:
                        run.no_reply += 1
                        run.no_reply_streak += 1
                    elif auth_failed:
                        # key 无效/无权：不是"没查成"（查过了、确定不行），也不是它说错了。
                        # 处置只有一条（换 key / 查额度），重试三次只是把钱再烧一遍 ⇒ 立刻停。
                        # 这里不并进任何 streak（`bad_json` / `no_reply` 都不）：并进去会让
                        # "三连击"这个读数把一个配置错误说成协议问题 —— 而这一条正是
                        # 「归因错 ⇒ 处置错」那一族（2026-10-15 与 `judge_no_reply` 同批加）。
                        pass
                    else:
                        run.bad_json += 1
                        run.bad_json_streak += 1
                    # 把模型实际说了什么、以及「框架为什么不认」都留在这一步里（2026-09-30；
                    # `draft/37` §68 补齐 `detail`）：只有 `problem` 时，"它为什么解析不出来"
                    # 在台账上是不可回答的 —— 真机里 M 连着三次 `judge_bad_json`，我只能靠猜。
                    # 第十二趟更糟：`problem` 是 `judge_bad_json`，而 `detail`（带解析报错
                    # 与原文前 200 字）「根本没进记录」 —— 于是"为什么这两句 JSON 没解析出来"
                    # 又一次只能靠猜。留 detail + raw_reply，两条判据（"说了什么"与
                    # "框架怎么读的"）都在盘上。落盘只有这一份实现（等待重试的那几次
                    # 也走它，见 `_record_invalid_step`）。
                    bad_result = self._record_invalid_step(run=run, step=step, call=call,
                                                           cache=step_cache)
                    if call.problem == "judge_not_wired":
                        run.stop_reason = "not_wired"
                        run.final = ("没有接模型（judge_not_wired）：这次运行没有产生任何判断，"
                                     "也没有写任何数据")
                        break
                    if auth_failed:
                        # 立刻停：理由说实话（既不是"它说错了"，也不是"网络没通"），
                        # 并给出唯一那条可行动的路。步骤与事件已在上面记全（与 `judge_not_wired` 同形）。
                        run.stop_reason = "model_auth_failed"
                        run.final = (f"模型没认这把 key（{_clip(str(call.detail), 200)}）—— "
                                     "这不是它回了坏 JSON，也不是网络没通；"
                                     "换 key / 查额度之后再跑，重试没有意义")
                        break
                    if args_error:
                        # 参数坏：「交回工具层」（`draft/37` §65，DSH 的 `ToolArgsError` 口径）。
                        # 反馈里点名"是哪个函数的参数坏了"（`call.detail` 带着工具名与原文），
                        # 这类错误是可纠正的，不该按"形状漂移"处置。
                        if run.bad_args_streak > self.max_bad_args:
                            run.stop_reason = "bad_args_limit"
                            run.final = (f"连续 {run.bad_args_streak} 次把工具参数写成不合法 JSON"
                                         f"（最后一次：{call.detail}），停止")
                            break
                        # S-C：这一句纠正进 tool 那条消息（配对 id 照给 —— 它确实是
                        # 框架对"这一步那次调用"的回答）。
                        messages.append(assistant_message(step, {}, name="invalid"))
                        messages.append(tool_message(step, _bad_args_line(step, str(bad_result["detail"]))))
                        continue
                    if no_reply:
                        # 这一档不走"重述协议"那条纠正（它不是它说错了），也不与坏 JSON 共用一个上限。
                        # 上限仍复用 `max_bad_json`：它量的是"连着几次这一步没产出任何东西"，
                        # 而上限存在的理由是"不许拿整趟运行去等一个不回来的回答"
                        # （每次超时在网关里已经自己重试过 `ModelSpec.max_retries` 次）。
                        if run.no_reply_streak > self.max_bad_json:
                            # 停止理由逐档说实话（2026-10-15 加第三档）：超时 / 输出吃光 /
                            # 没连上（`judge_no_reply:<kind>`）三者的处置方向不同 ——
                            # 调大上限、拆小这一步、等网络回来 —— 而它们此前共用一个
                            # "bad_json_limit"，那句话在 DNS 失效那一趟是假的。
                            if call.problem == "judge_timeout":
                                run.stop_reason = "model_timeout"
                                nxt = ("超时那一档可调大 AGENTFLOW_MODEL_TIMEOUT_SEC")
                            elif call.problem == "judge_output_limit":
                                run.stop_reason = "model_output_limit"
                                nxt = "输出吃光那一档要把这一步拆小、把思考压短"
                            else:
                                run.stop_reason = "model_unreachable"
                                nxt = ("没连上那一档要看网络/DNS 与本机到 api 的通路"
                                       "（网关已按 `ModelSpec.max_retries` 重试过）")
                            # 等待闸接过之后，这里还要说清"等过了没有"：
                            # 只写"连着 3 次"分不出"根本没等"（闸被摘掉）与
                            # "等过了还是没回来"（网络一直不通）—— 两者处置不同。
                            waited_note = (
                                f"；这一趟为它等过 {_sec_text(reconnect_gate.waited_total)} 秒"
                                if reconnect_gate is not None
                                and reconnect_gate.waited_total > 0 else "")
                            run.final = (
                                f"连着 {run.no_reply_streak} 次没拿到可用的回复"
                                f"（最后一次：{call.problem}；{_clip(str(bad_result['detail']), 200)}）"
                                f"{waited_note} —— "
                                "这不是它回了坏 JSON，是这一步没有产出可用的东西；停止。"
                                f"下一趟可以 `--resume` 续跑；{nxt}")
                            break
                        messages.append(assistant_message(step, {}, name="invalid"))
                        messages.append(tool_message(
                            step, _no_reply_line(step, call.problem, str(bad_result["detail"]))))
                        continue
                    if call.problem == "judge_unknown_tool":
                        # 2026-12-08（真机 my-research-1）：这一档不是坏 JSON —— 模型给的
                        # 结构合法，只是函数名不在广告面上。改前它落到 _bad_json_line
                        # 那句「只回一行 JSON」，而模型要改的是名字。
                        if run.bad_json_streak > self.max_bad_json:
                            run.stop_reason = "bad_json_limit"
                            run.final = (
                                f"连续 {run.bad_json_streak} 次没有点中工具面上的函数名"
                                f"（最后一次：{_clip(str(bad_result['detail']), 200)}），停止")
                            break
                        messages.append(assistant_message(step, {}, name="invalid"))
                        messages.append(tool_message(
                            step, _unknown_tool_line(step, str(bad_result["detail"]))))
                        continue
                    if run.bad_json_streak > self.max_bad_json:
                        run.stop_reason = "bad_json_limit"
                        run.final = (f"连续 {run.bad_json_streak} 次没有给出可解析的 JSON"
                                     f"（最后一次：{call.problem}），停止")
                        break
                    messages.append(assistant_message(step, {}, name="invalid"))
                    messages.append(tool_message(
                        step, _bad_json_line(step, call.problem, str(bad_result["detail"]))))
                    continue
                # `roster=self._address_of`（2026-10-22）：名册名 / 绝对编号也能寻址 ——
                # 解码这一步就要把它们翻成"哪个角色"（收件箱按角色收），判据只有
                # `roster_addresses` 那一份（`_address_of` 只是把它的上下文接上）。
                shape, payload, problem = _shape_of(data, roster=self._address_of)
                if problem:
                    # 「形状认得出来、只是某个值写错了」与「形状认不出来」分开计
                    # （`draft/37` §140 的真机读数）：前者交回模型改那个值就该能救活
                    # （走 `bad_args` 那一档，与"工具参数不是合法 JSON"同一类），
                    # 后者才是"没按协议说"（`bad_json` 那一档）。
                    # 第 5 趟有一整段因为 `{"message":{"to":"ALL"}}` 被算进后者：连着三次
                    # ⇒ 60 秒整段作废，而它离"把 to 改成 ALL"只差一个词。
                    recognized = (next((str(k) for k in data if str(k) in SHAPES), "")
                                  if isinstance(data, Mapping) else "")
                    if recognized:
                        run.bad_args += 1
                        run.bad_args_streak += 1
                    else:
                        run.bad_json += 1
                        run.bad_json_streak += 1
                    bad_result = {"problem": problem, "shape_recognized": recognized,
                                  "raw_reply": _clip(json.dumps(data, ensure_ascii=False, default=str), 600)}
                    run.steps.append(LoopStep(step, "invalid", payload, bad_result,
                                              problem=problem, cache=step_cache))
                    SS.append(self.session_root, {
                        "kind": "agent_step", "role": self.role,
                        "task_id": _step_task_id(self), "index": step, "shape": "invalid",
                        "payload": dict(payload), "result": dict(bad_result),
                        "prompt_cache": dict(step_cache),
                    }, sid=self.sid)
                    if recognized and run.bad_args_streak > self.max_bad_args:
                        run.stop_reason = "bad_args_limit"
                        run.final = (f"连续 {run.bad_args_streak} 次形状说对了、值写错了"
                                     f"（形状 {recognized}；最后一次：{problem}），停止")
                        break
                    if not recognized and run.bad_json_streak > self.max_bad_json:
                        run.stop_reason = "bad_json_limit"
                        run.final = (f"连续 {run.bad_json_streak} 次形状不合法"
                                     f"（最后一次：{problem}），停止")
                        break
                    messages.append(assistant_message(step, data, name=recognized or "step"))
                    messages.append(tool_message(
                        step, _payload_line(step, recognized, problem) if recognized
                        else _invalid_line(step, problem), name=recognized or "step"))
                    continue
                # 说对了一次 ⇒ 连击清零（`draft/37` §68）。清零的判据是"它按协议说出了一个形状"，
                # 不是"那件事办成了" —— 工具被拒、召唤被拒、参数不合法都算说对了协议，
                # 那些走的是各自的纠正路径（`RELAY_REFUSALS` / `invalid_params`）。
                run.bad_json_streak = 0
                run.bad_args_streak = 0
                run.no_reply_streak = 0
                # ---- 接住这一步的请求并拆分（唯一入口：`stepdispatch.catch_step_request`）
                #
                # 模型一次可能给 1 条、也可能给 4 条原生调用。这里把"这一步要求做什么"
                # 整包接住、按原顺序拆成有序条目，下面按条目逐条执行（每条 = 一步）。
                # 单条与多条走的是同一个函数、同一个结果类型：拆一条 = 一条。
                dispatch = SD.catch_step_request(
                    SD.StepRequest(
                        turn_index=step, first_step=step, shape=shape, payload=payload,
                        action=_first_call_action(face, call, shape, payload), call=call),
                    decode=self._decode_call_item)
                if dispatch.problem:
                    # 接住层自己接不住（一个条目都拆不出来）⇒ 整步 unknown。
                    # 绝不允许退化成"只跑第一条"：那正是这次要修掉的形态。
                    unknown = {"problem": dispatch.problem,
                               "detail": _clip(dispatch.detail, 600)}
                    run.steps.append(LoopStep(step, "invalid", {}, unknown,
                                              problem=dispatch.problem, cache=step_cache))
                    SS.append(self.session_root, {
                        "kind": "agent_step", "role": self.role,
                        "task_id": _step_task_id(self), "index": step,
                        "shape": "invalid", "payload": {},
                        "result": dict(unknown), "prompt_cache": dict(step_cache),
                    }, sid=self.sid)
                    run.bad_json += 1
                    run.bad_json_streak += 1
                    messages.append(assistant_message(step, {}, name="invalid"))
                    messages.append(tool_message(step, _invalid_line(step, dispatch.problem)))
                    if run.bad_json_streak > self.max_bad_json:
                        run.stop_reason = "bad_json_limit"
                        run.final = (f"连续 {run.bad_json_streak} 次这一步没有拆出可执行的条目"
                                     f"（最后一次：{dispatch.problem}），停止")
                        break
                    continue
                pending = list(dispatch.items)
                turn_call, turn_cache = call, step_cache
            # ---- 条目执行（一条 = 一步；拆分口径见 `stepdispatch`）
            #
            # 走到这里 `pending` 一定有货：要么刚被 `catch_step_request` 拆出来，
            # 要么是同一回合里剩下的条目。每条都走下面同一条路径 ——
            # 单条与多条没有第二条路（判据 `test_the_single_path_and_the_multi_path_are_one`）。
            item = pending.pop(0)
            step = item.step_index
            call = turn_call
            # 缓存读数与思维链只挂在回合的第一条上：它们量的是"那一次模型调用"，
            # 抄给每一条会让同一笔调用在 `prompt_cache` 汇总里被数 N 次、思维链被读 N 遍。
            step_cache = turn_cache if item.call_index == 0 else {}
            shape, payload = item.shape, item.payload
            # 逐条记账的两个读数（多调用回合，或"我自己的动作"那一条 —— 后者见
            # `_own_action_of` 与 `_land_step_call` 的说明；单条普通工具与改前逐字相同）。
            per_call_ledger = bool(
                dispatch is not None
                and (dispatch.multi or self._own_action_of(shape, payload)))
            item_t0 = time.monotonic() if per_call_ledger else 0.0
            item_spend0 = self._global_spend()[0] if item_t0 else 0.0
            if item.problem:
                # 这一条解码不出来 ⇒ 如实记一条"未执行"，不影响其余条目
                # （判据③：一条被拒不作废整步）。
                self._record_undecodable_item(item, dispatch, run, step_cache, messages)
                continue
            if shape == "final":
                # ---- D-64：还有子代理没回来 ⇒ 这一步的 final 被拒（可重试）
                #
                # 位置在 D-68 那道结构完整性闸之前：这一条更具体（点名到还在跑的编号），
                # 而且它是可恢复的（那几个孩子一定会落定，父只需再等一次返场）。
                # 两条闸各管一件事、不互相替代：
                #   · 这一条管"我自己派出去、还没回来"的（可抢占不许变成不等子就收口）；
                #   · D-68 那条管"整棵树在册节点与未消项"（结构完整性，M 才有对象）。
                hold = self._children_hold()
                if hold:
                    run.notes.append(hold)
                    refused_result: dict[str, Any] = {
                        "ok": False, "refused": "children_running", "error": hold,
                        "detail": hold, "running": self._children_running()}
                    # ---- Q17：被闸拒的这一步也要进"同一拒因"的 streak
                    #
                    # 位置是这一支修法的要害：改前这一支在活性记账之前 `continue`，
                    # 于是同一个"收工被拒"连着 215 次也不算数（判停永不触发）。
                    # 现在先问唯一那处判据，再把它的提醒并进这一步的结果 ——
                    # 于是模型下一步读到"连着第几次"，落盘的那一份与当时那份逐字相同。
                    refusal_verdict = self._refusal_beat(
                        run, refused_result, step=step,
                        brief=_call_brief(shape, payload))
                    if refusal_verdict.get("remark"):
                        refused_result = {**refused_result,
                                          "框架提醒": str(refusal_verdict["remark"])}
                    run.steps.append(LoopStep(step, shape, payload,
                                              _for_record(refused_result), cache=step_cache))
                    SS.append(self.session_root, {
                        "kind": "agent_step", "role": self.role,
                        "task_id": _step_task_id(self), "index": step,
                        "shape": shape, "payload": dict(payload),
                        "result": dict(_for_record(refused_result)),
                        "heuristic_tokens": step_node_tokens(step, payload, refused_result),
                        "prompt_cache": dict(step_cache),
                    }, sid=self.sid)
                    messages.append(assistant_message(
                        step, payload, name=shape, content=_spoken_half(step, payload)))
                    messages.append(tool_message(step, _result_half(refused_result),
                                                 name=shape))
                    if refusal_verdict.get("stop"):
                        # 到上限：这一步已经落全（steps / 事件 / messages 都在上面），
                        # 收工读数由判据自己写好；这里只补那一条"为什么停"的会话事件并 break。
                        self._land_refusal_stop(run, step=step,
                                                brief=_call_brief(shape, payload))
                        break
                    continue
                # ---- 强制 notify 表（`draft/39` §3.2/§3.3，用户 2026-10-05 裁）：除主控外收工必须填这张表
                # （`to`/`summary`/`body`），填错/没填就打回并附格式说明；主控 M 的 `final` 是给用户的回复，
                # 不在这套里（用户原话："向用户回复时不搞这种操作"）。
                # ---- L-05e（`draft/52` F 组 / P-10）：强制闸门降级成读数。收益被真机证伪：5269 个
                # `agent_step` 里 shape 无 `final`、`no_notify` 收场 0 次 ⇒ 旧闸门（不带 `notify` 打回、连续
                # 3 次 ⇒ `stop_reason="no_notify"`）一次都没触发过，只贡献提示词篇幅。新口径只留"要交接就写
                # 手稿"：形状对 ⇒ 秘书照旧执笔一行手稿；没填/填错 ⇒ 不打回、照常收工，只把原因落进这一步
                # 的读数（`notify_problem`）—— 阻塞一条委托比放行更贵。
                #
                # ---- D-68（业主 2026-10-26 逐字）：「最终 final 时应该是 M 下整棵树都已销号，
                # 否则不记 final」。这是结构完整性闸，不是建议：闸不过就一个字节都不写
                # （`run.final` 留空、不落手稿），并把"哪些节点还在册、各自名下还有多少未消项"
                # 的清单交回给模型与盘上。
                # 位置必须在 notify / 手稿之前：一份写着"我做完了"的交接手稿与一次被拒的
                # 收工互相矛盾，而"记了 final 又提醒"正是业主要挡的那一档（不记 final）。
                # Q12（2026-10-26）之后"闸不过"与"这一趟结束"不再是同一件事：被拒 ⇒ 还有
                # 补救拍（下面那一支），连着被拒满 `max_final_refused` 才以 `final_refused` 收尾。
                final_gate = self._final_gate_reading(run)
                if final_gate.get("applicable") and not final_gate.get("complete"):
                    # 拒信只说真原因：`_final_gate_reading` 在"挡住"这一支一定给了
                    # `why`（四条读不成的路径各写各的，判据
                    # `tests/test_final_gate_says_why_it_refused.py` 钉着这件事）。
                    # 改前这里有一句兜底串（"还有节点没销号"，见 153-U-04）：`why` 一旦为空，
                    # 它就会把"台账读不成"说成"还有节点没销号" —— 假原因，已删。
                    why = str(final_gate.get("why") or "")
                    if not why:
                        why = ("收工门没过，而这一格没给出原因（这本身是个缺陷："
                               "`_final_gate_reading` 挡住时必须写 why）⇒ 读数见 "
                               f"{final_gate.get('reason') or '同一条的 reason 也是空的'}")
                    run.notes.append(why)
                    # 清单进这一步的结果：模型下一轮读得到（有几种工具能处置它）；
                    # 落盘的那一份在 `agent_run_end.notes` 与 `runs/*.json` 的 steps 里。
                    # 键集照旧是 `final_refused` + `why` 两格：改前怎么读，现在还怎么读。
                    refusal: dict[str, Any] = {"final_refused": dict(final_gate), "why": why}
                    run.steps.append(LoopStep(step, shape, payload, refusal, cache=step_cache))
                    if first_refusal is None:
                        first_refusal = dict(final_gate)
                    # ---- Q12（业主 2026-10-26）：被拒之后还有回合，销号由模型自己决定
                    #
                    # 改前这一支 `run.stop_reason="final_refused"` 之后紧接着 `break` ——
                    # 同一拍就结束这一趟，而上一行注释写着"模型下一轮读得到"。真机读数
                    # （projects/mp3-r3，M 那一趟 31 步）：拒信点名 17/17 个节点在册、
                    # 处置路径写着 `conductor.retire_child`，而它这一趟一次都没调过 ——
                    # 不是不肯做，是没有下一拍可做。
                    #
                    # 现在的形态与上面 D-64（还有子代理没回来）那一支逐字同构：落 note、
                    # 落这一步的结果、把拒信真的塞进消息序列，然后 `continue`。差别只在
                    # 上限：那一支等的是"孩子一定会落定"，而这一支等的是"模型自己动手销"，
                    # 后者可能一直不动手，所以必须有一个补救窗口（`max_final_refused`）。
                    #
                    # 为什么是"给回合"而不是"框架替它销"：销号是一次有对象的写（销错节点
                    # 不可逆），谁该被销只有它自己按板项与静默读数判得出来。框架能做的只有
                    # 两件：把清单交到它手上、不许它在树没清时记 final —— 两件都还在。
                    # 先计数、再判上限（2026-12-01，R1）：`max_final_refused=3` 必须
                    # 与实际拒信数相等 —— 第 3 封拒信之后停，不再多跑一封。
                    # 改前先判 `beats >= 上限` 再自增（beats 从 0 数到 3），于是上限 3
                    # 实际发出 4 封拒信（第 4 封才收尾）：真机 paper-rewrite-2 的
                    # 三次拒信 + "之后还有 4 步"就是这么来的 —— 读数说 3、实际 4。
                    run.final_refused_beats += 1
                    if run.final_refused_beats >= self.max_final_refused:
                        # ---- 补救窗口用尽：这才是"以 final_refused 结束"的那一刻
                        #
                        # 收尾读数必须分辨两种形态（Q12 的第三条）：
                        #   · 动过销号工具、只是没销干净（在册数少了）⇒ 下一步是继续催；
                        #   · 一拍都没动手（在册数一个没少）⇒ 下一步要先问它卡在哪。
                        # 判据是"在册节点数变了没有"这个结构读数，不去猜它调过哪件工具
                        # （按工具名匹配会把"换了个写法"判成"没试"，而那种误判恰好最贵）。
                        # 2026-11-03（153-U-04）：第三档还必须再分一次 —— `checked=False`
                        # 的那两档 `count` 恒 0，拿它去比会得出"已清空"这句假话。
                        seen = final_refusal_beats_text(first_refusal, final_gate)
                        run.stop_reason = "final_refused"
                        run.notes.append(
                            f"收工被拒之后补救了 {run.final_refused_beats} 拍仍不完整"
                            f"（{seen}）⇒ 这一趟以 `final_refused` 收尾、不记 final。"
                            f"补救上限是 `max_final_refused={self.max_final_refused}`，"
                            "三盏灯（整棵树销号 / 未消项 / 静默判定）的读数都在上面那句 why 里")
                        break
                    # 拒信真的进下一步的 prompt（这一支改前连 `messages.append` 都没有）：
                    # `_result_half` 与其余每一支同一个拼法，于是"当时那份"与"续跑重建那份"
                    # 逐字相同（`resume_messages` 认的是下面那条 `agent_step` 事件）。
                    remedy = (f"（补救拍 {run.final_refused_beats}/{self.max_final_refused}："
                              "这一趟还没有收工。按上面的路径处置完之后可以再发一次 final；"
                              f"连着被拒满 {self.max_final_refused} 拍才会以 `final_refused` 收尾）")
                    messages.append(assistant_message(step, payload, name=shape,
                                                      content=_spoken_half(step, payload)))
                    messages.append(tool_message(step, _result_half(refusal) + remedy,
                                                 name=shape))
                    # 事件与消息同时落（S-C 的配对纪律）：只落一边会让续跑重建出来的序列
                    # 与当时那一份不等 —— 那也是"这一步模型到底看见了什么"唯一可复核的地方。
                    SS.append(self.session_root, {
                        "kind": "agent_step", "role": self.role,
                        "task_id": _step_task_id(self), "index": step,
                        "shape": shape, "payload": dict(payload),
                        "result": dict(_for_record(refusal)),
                        "heuristic_tokens": step_node_tokens(step, payload, refusal),
                        "prompt_cache": dict(step_cache),
                    }, sid=self.sid)
                    continue
                notify_problem = self.notify_reading(payload)
                notify = payload.get("notify")
                step_result: dict[str, Any] = {}
                if notify_problem:
                    step_result["notify_problem"] = notify_problem
                    run.notes.append(f"收工没有可用 notify 表（{notify_problem}）⇒ "
                                     "这一趟没有交接手稿（不打回、不代填）")
                if notify and not notify_problem:
                    # 写手稿 + 转发都由脚本做（模型只填表）—— 这一条是用户口径里
                    # "用脚本生成交接文件并代为转发"的落点；执笔已移交本角色的秘书。
                    # 收件人的名册写法在这里翻成角色（原写法进 `roster_addressing`），
                    # 解析与 `message` / `handoff` 同一处真身（`roster_addresses`）。
                    hand = self._do_handoff(clean_notify(notify, address_of=self._address_of))
                    step_result["notify_handoff"] = hand
                    if hand.get("ok"):
                        run.handoffs.append(str(hand.get("id") or ""))
                run.final = str(payload.get("final") or "")
                run.evidence = list(payload.get("evidence") or [])
                # ---- D12：收工之前读一次"未了义务"（只做读数，不打回、不拦）。
                #
                # 为什么就在这一支里读、而不是收工之后统一算：这一支是唯一一条"模型说做完了"
                # 的路径，而这一格要回答的正是"它说做完了的那一刻，名下还欠几条 V 的签字"。
                # 结算点跟着这句话走，读数才与那句话同一时刻（收工之后统一算会把
                # 收工过程中别的写入也算进来）。
                # 失败不许带走这一趟：读数抛异常就落一条 note，`final` 照旧收工。
                try:
                    run.final_gaps = self._final_gaps_reading()
                except Exception as exc:  # noqa: BLE001 —— 读数坏了不许拦住收工
                    run.final_gaps = {"checked": False, "unsigned": None, "stmt_ids": [],
                                      "reason": (f"未了义务读数抛了异常"
                                                 f"（{type(exc).__name__}: {exc}）")}
                if run.final_gaps.get("unsigned"):
                    run.notes.append(
                        f"收工时名下还有 {run.final_gaps['unsigned']} 条证明没有 V 的签字"
                        f"（读数，不拦收工；明细：{'、'.join(run.final_gaps.get('stmt_ids') or [])}）")
                # 收工那一步的原始载荷进 `LoopRun`（`run()` 末尾把它落进 `agent_run_end`）：
                # 这是"模型填的 notify 到得了盘"的唯一通路 —— 见 `LoopRun.final_payload`。
                run.final_payload = dict(_for_record(payload))
                # 业主 2026-10-09 第四句：整支卡住是一种停机状态 ——
                # 子代理用 `{"final": ..., "blocked": {"what":…, "why":…}}` 声明"我这趟卡住了"，
                # 框架把这一笔落到父那一行（`note_blocked`），于是"我名下在飞的子全 blocked"
                # 在盘上可读（`subtree_blocked`）。上报的正文仍由它自己那条上行报文承载。
                blocked_note = self._note_blocked_declaration(payload)
                if blocked_note:
                    step_result = {**step_result, "blocked": blocked_note}
                if step == 0 and board_ids:
                    # 开场提示词里就带了板项 ⇒ 这一步顺带报"哪几项可以退役了"
                    # （只报不动作；写盘在 S1k）。收工这一步的结果是另一只字典
                    # （`step_result`），所以这里单独并一次。
                    note = self._retire_ready_note()
                    if note:
                        step_result = {**step_result, **note}
                # ---- 拆分口径的逐条记账（`stepdispatch`）
                #
                # 收工这一条也是"回合里的一条"：它同样占一个步号、落一条 `agent_step_call`，
                # 而"第 k 条 <工具名> <结果一句话>"的汇总挂在回合的最后一条上（模型只读一遍）。
                # 改前这里是"只执行第 1 条"的 warn —— 真机三趟 76 个多调用步里丢掉的
                # 107 条全是只读，一条都没执行；现在每一条都有它自己的结局读数。
                if per_call_ledger:
                    final_outcome = SD.outcome_of(shape, payload, {**step_result, "ok": True})
                    final_outcome["elapsed_ms"] = int((time.monotonic() - item_t0) * 1000)
                    final_outcome["usd"] = round(
                        self._global_spend()[0] - item_spend0, 6)
                    dispatch.note(item, final_outcome)
                    self._land_step_call(item, shape, payload, final_outcome, run)
                    batch = dispatch.provenance(item)
                    if item.is_last:
                        summary = dispatch.summary()
                        batch = {**batch, "summary": summary, "turn": dispatch.reading()}
                        step_result = {**step_result, "warn": summary,
                                       "multi_call": batch}
                    else:
                        step_result = {**step_result, "multi_call": batch}
                run.steps.append(LoopStep(step, shape, payload, step_result,
                                          cache=step_cache))
                # 收工结论不是 pass ⇒ 这一拍不以 final 收工（ROOTGATE-②）：八格 6/8
                # 仍 `stop_reason=final` 会让退出码 0，正是 lp-ball-11 的根因。
                # 字面量赋值刻意分开写：`test_run_agent_exit_code_table` 的 AST 扫描
                # 只认 `run.stop_reason = "<取值>"` 这一形。
                _closing_stop = final_stop_reason(self, run)
                if _closing_stop == CLOSING_FAILED_STOP:
                    run.stop_reason = "closing_failed"
                elif _closing_stop == CLOSING_UNKNOWN_STOP:
                    run.stop_reason = "closing_unknown"
                else:
                    run.stop_reason = "final"
                break
            # ---- 主控派活时的留痕（`draft/39` §3.3；L-05e 之后同样是读数不是闸门）
            #
            # 摆在"派活那一刻"（`summon`/`summon_many`）而不是 M 的 final 上：
            # M 的 final 是给用户的回复（用户明确说"向用户回复时不搞这种操作"），
            # 而"谁给谁派了什么活"正是交接的内容。
            #
            # 旧形态：填错形状 ⇒ 打回、那一次派活不发生（连续 3 次 ⇒ `no_notify`）。
            # 新形态（与收工侧同一条裁定）：派活照常发生，形状不对就把问题落进读数、
            # 用框架派生那一份留痕（谁是派生、谁是执笔仍然分得开）—— 不许因为
            # "一张表的格式"而让一次真的要发生的派活停下来。
            # （S1g 之后这段搬到了洗格式之后：留痕要看的是真正发出去的那一份载荷。）
            secretary_note = self._outbound_hook(shape, payload)
            # ---- 两段式（业主 2026-10-21 裁定）：洗格式 → 请示 → 确认 → 才执行。
            #
            # 为什么不是"直接应用"（S1g 的旧形态）：那等于秘书替本体表态
            # （`draft/53` §2 的两条红线：不替它承诺、不改结论）。为什么也不是
            # "永远只建议"（E5 之前的形态）：那让"洗一遍格式"变成一句摆设，
            # 派活实际发出的仍是错名原稿、继续撞闸门。
            #
            # 三档，各有各的读数：
            #   ① 无差异（`washed == original`）⇒ 直接执行，不进第二段（不为"没差异"多花一轮）；
            #   ② 有差异、父还没表态        ⇒ 不执行，返回 `outcome="wash_proposed"` +
            #      `proposal_id` + 逐字段 diff（台账里那一行也带着同一个编号）；
            #   ③ 父带了 `accept_proposal` / `reject_proposal` ⇒ 按它说的那一份执行
            #      （`accepted` 真/假进这一步的结果），编号在台账里核过。
            washed_payload = secretary_note.pop("_washed_payload", None)
            wash_plan = secretary_note.pop("wash_proposal", None)
            face_note = secretary_note.pop("_recipient_face", None)
            retired_note = secretary_note.pop("_broadcast_retired", None)
            accept_field, reject_field = _proposal_fields()
            dispatch_notify: dict[str, Any] | None = None
            wash_audit: dict[str, Any] | None = None
            if isinstance(retired_note, Mapping):
                # 写入口的受控拒在秘书那一道之前就生效，一个字节都没落。
                result = {**dict(retired_note), "outcome": "refused", "washed": False}
                run.notes.append(
                    "收件人 `ALL` 被受控拒绝（broadcast_retired）：改点具体实例，或对 M 发")
            elif secretary_note.get("wash", {}).get("refused"):
                # 硬拒（只有"连派给谁/做什么都不全"这一格）：一行都不落（`draft/90` §1.2）。
                # 其它"洗不动"（缺必填参数…）照旧交给闸门 —— 那一档还会落 `refused` 行
                # 并可能转成"请主控代唤"，秘书抢在前面拒掉会把那条出路一起弄丢。
                result = {"ok": False, "outcome": "refused",
                          "refusal_reason": str(secretary_note["wash"]["refused"]),
                          "detail": ("秘书洗格式：这一趟派活连『派给谁/做什么』都不全 ⇒ 受控拒绝"
                                     f"（{secretary_note['wash'].get('reason') or ''}）"),
                          "washed": False}
            elif isinstance(face_note, Mapping) and face_note.get("fits") is False:
                # 内容与收件面不符（业主 2026-10-26）：秘书在发出口把这份稿子退回本体。
                # 一个字节都不写盘（手稿一行没写、留言一条没发）—— 判据在
                # `Secretary.judge_recipient_face`，这里只照它的结论处置。
                # 拒信与秘书台账那一行（`secretary_decision`）是同一次判断的两份落点：
                # 这一份给本体下一步照着改，那一份事后可复核。
                code = str(face_note.get("refused") or "")
                result = {"ok": False, "outcome": "refused", "refused": code,
                          # `refusal_reason` 只有秘书给了才写：多件派活那一档是
                          # `invalid_params`（任务台账那张受控词表里的取值），公告那一档
                          # 沿用投递闸的 `public_is_not_a_conversation`（它从来只在读数里用，
                          # 不是那张词表的成员 —— 两个落点不互相冒充）。
                          "refusal_reason": str(face_note.get("refusal_reason") or ""),
                          "error": str(face_note.get("reason") or ""),
                          "targets": list(face_note.get("targets") or ()),
                          "named": str(face_note.get("named") or ""),
                          "note": ("这一条没有落盘：秘书在发出口把稿子退回了本体"
                                   "（受控拒绝不是「稍后再试」）。"),
                          "washed": False}
                run.notes.append(
                    "秘书看了内容与收件面：不符 ⇒ 这一条被退回（" + (code or "未给码") + "）")
            elif isinstance(wash_plan, Mapping) and wash_plan.get("outcome"):
                # ② 有差异 ⇒ 不执行。这一格的 `ok` 是 False：确实什么都没派出去；
                # 而 `outcome` 说清"它不是失败，是在等父表态"（受控词表只有这几个值）。
                pid = str(wash_plan.get("proposal_id") or "")
                lines = [str(x) for x in (wash_plan.get("changes") or ())]
                result = {
                    "ok": False, "outcome": str(wash_plan.get("outcome") or ""),
                    "executed": False, "proposal_id": pid,
                    "detail": (f"秘书洗出 {len(lines)} 处格式差异 ⇒ 这一趟没有派活"
                               "（0 行新任务、0 次子任务调用）：要按洗过的形状派 ⇒ 下一步"
                               f"带 accept_proposal=\"{pid}\" 再派一次；要按原稿派 ⇒ 带 "
                               f"reject_proposal=\"{pid}\""),
                    "original": dict(wash_plan.get("original") or {}),
                    "washed": dict(wash_plan.get("washed") or {}),
                    "changes": lines,
                    "changed_keys": list(wash_plan.get("changed_keys") or ()),
                    "diff": dict(wash_plan.get("diff") or {}),
                    "next": {accept_field: pid, reject_field: pid},
                }
                run.notes.append(
                    f"秘书洗格式：{len(lines)} 处格式差异 ⇒ **没有派活**（请示 {pid}）："
                    "下一步带 accept_proposal / reject_proposal 再派一次")
            elif isinstance(wash_plan, Mapping) and wash_plan.get("problem"):
                # 确认/拒绝的编号不成立（查不到 / 指纹不符 / 两个都给了）⇒ 受控拒绝，
                # 不猜它想按哪一份执行。理由码沿用闸门那一档：这次调用本身不成立。
                result = {"ok": False, "outcome": "refused",
                          "refusal_reason": "invalid_params",
                          "detail": str(wash_plan.get("problem") or ""),
                          "washed": False,
                          "proposal_id": str(wash_plan.get("proposal_id") or "")}
            else:
                # ③ 确认/拒绝，或 ① 无差异：执行的那一份就是 `wash_plan["execute"]`
                # （接受 ⇒ washed；拒绝 ⇒ original）。没有计划时按原稿执行 ——
                # 失败方向必须是"发原稿"，绝不因为缺一格读数就静默发洗过的那一份。
                confirmed = (isinstance(wash_plan, Mapping)
                             and wash_plan.get("accepted") is not None)
                if confirmed:
                    # 「执行哪一份」只有一处判据（秘书那一侧 `plan_wash` 的 `execute`）：
                    # 接受 ⇒ washed；拒绝 ⇒ original。这里只照做，不自己再选一次
                    # （两处各选一次 ⇒ 读数说 washed、发出去 original 而没人报错）。
                    chosen = wash_plan.get("execute")
                    if not isinstance(chosen, Mapping) and wash_plan.get("accepted") is True:
                        chosen = washed_payload        # 兜底：秘书没给那一格时仍按 washed
                    if isinstance(chosen, Mapping):
                        payload = dict(chosen)
                    run.notes.append("秘书洗格式：parent **接受了** —— 按洗过的那一份派出"
                                     if wash_plan.get("accepted") is True else
                                     "秘书洗格式：parent **拒绝了** —— 按原稿派出（留痕）")
                if (isinstance(washed_payload, Mapping)
                        and secretary_note.get("wash", {}).get("checked")
                        and dict(washed_payload) != dict(payload)):
                    run.notes.append("秘书洗格式：" + ("；".join(
                        str(c) for c in (wash_plan.get("changes") or ()))
                        if isinstance(wash_plan, Mapping) else "（改了格式格）"))
                if confirmed:
                    # 执行那一刻的三份读数（业主：`original` / `washed` / `accepted` / `proposal_id`
                    # 一起进这一步的结果 —— 不另造表，它进的就是 `agent_step` 那一格）。
                    wash_audit = {
                        "proposal_id": str(wash_plan.get("proposal_id") or ""),
                        "original": dict(wash_plan.get("original") or {}),
                        "washed": dict(wash_plan.get("washed") or {}),
                        "accepted": bool(wash_plan.get("accepted")),
                        "executed_with": str(wash_plan.get("executed_with") or ""),
                        "changes": [str(x) for x in (wash_plan.get("changes") or ())],
                        "changed_keys": list(wash_plan.get("changed_keys") or ()),
                    }
                if shape in ("summon", "summon_many") and self.role == S.CONDUCTOR_ROLE:
                    gate, dispatch_notify = self._dispatch_notify(payload)
                    if gate:
                        run.notes.append(f"派活的 notify 表格式有问题（{gate}）⇒ "
                                         "照常派活，留痕退回框架派生那一份")
                # ---- 时钟推进（D-53 的生产端）：每一条被执行的条目之前推一次。
                #
                # 为什么连"拆出来的每一条"都要推：一条模型回复可能拆出 N 条调用，
                # 这 N 条各占一步、各可能耗时（召唤尤其），而"到点"不该等整个回合
                # 结束才被发现。`fire_due` 是幂等的（已 fired 的不再算 due）。
                self._pump_clock(step=step, when="step", run=run)
                # ---- 监控回合的出口限定（D-53）：被唤醒开起来的那一回合只许
                # watch / guide / 补派 / 收口。这是一道框架闸（不是提示词建议）。
                monitor_refusal = self._monitor_refusal(shape, payload, step=step)
                if monitor_refusal:
                    result = {"ok": False, "refused": "monitor_turn_restricted",
                              "error": monitor_refusal,
                              "detail": monitor_refusal}
                    run.notes.append(f"监控回合出口限定拒了一条：{_call_brief(shape, payload)}")
                    if self._monitor_refusals >= MONITOR_REFUSAL_LIMIT:
                        run.notes.append(
                            f"监控回合出口限定已连拒 {self._monitor_refusals} 次 ⇒ "
                            "从下一步起放开（许可的名单写在提示词里；放开这件事必须留痕）")
                else:
                    # ---- 派活文本判据（业主 2026-11-08）：D 不能命令 E/F 把它的猜想做出来 ----
                    #
                    # `dispatchpolicy.dispatch_text_problems` 改前零调用点（只有直调测试
                    # 在用它），于是 `specs/d.py` / `agent_skills.py` 里那句"机器可核"在
                    # 运行期没有任何约束。这里把它接到派活那一刻：命中 ⇒ 这一步受控拒、
                    # 拒信逐条点名是哪条 `conjecture_id`；只写研究方向 ⇒ 不拦。
                    # 分级理由：这是"这一条派活的内容违反一条明文裁定"，改写文本就能过，
                    # 不是"角色/边不存在"那种结构性拒绝 ⇒ `invalid_params`（受控词表里
                    # "这次调用本身不成立"那一档），并给出改法。
                    dispatch_policy = self._dispatch_policy_reading(shape, payload)
                    _policy_hits = [dict(v) for v in (dispatch_policy.get("violations") or [])]
                    if _policy_hits:
                        _ids = sorted({str(v.get("conjecture_id") or "")
                                       for v in _policy_hits if v.get("conjecture_id")})
                        _detail = (
                            "这一条派活没有出去：派活文本点名了 D 自己登记的猜想号 "
                            + "、".join(_ids or ["（号读不出来）"])
                            + "。业主 2026-11-08：那条猜想只是**参考意见**，D 不能命令 E / F "
                            "必须把它做出来。改法：只写研究方向（要弄清什么、可以试哪条路），"
                            "不写 `conjecture_id`（`conj:NNNNNN` 或裸 6 位号都不写）。")
                        result = {"ok": False, "outcome": "refused",
                                  "refused": "dispatch_names_a_conjecture_id",
                                  "refusal_reason": "invalid_params",
                                  "error": _detail, "detail": _detail,
                                  "executed": False,
                                  "violations": _policy_hits,
                                  "dispatch_policy": dispatch_policy}
                        run.notes.append(
                            "派活文本点名了自己登记的猜想号（" + "、".join(_ids) + "）⇒ 受控拒")
                    else:
                        result = self._execute(shape, payload)
                        if dispatch_policy:
                            # 没命中也要留读数：`checked=False` 是"判据没跑成"，不是"绿"。
                            result = {**result, "dispatch_policy": dispatch_policy}
                    # 2026-10-26（G1）：`program.stop` / `program.list` 那一族的读数进 run.notes。
                    # 为什么在这里：工具层没有"写 run.notes"的通道（run 只活在循环这一层），
                    # 而"我杀了 N 个自己的程序"必须让人在跑完之后看得到 —— 它是一条会改变机器状态的读数。
                    if shape == "tool" and str(payload.get("name") or "").startswith("program."):
                        _program_note = ((result.get("data") or {}).get("note")
                                         if isinstance(result, dict) else "")
                        if _program_note:
                            run.notes.append(str(_program_note))
                if dispatch_notify:
                    # 派活照旧执行，留痕在它之后写：账本里的每一行都对应一次"真的发出去的派活"
                    # （写在前面会让"被策略拒掉的派活"也留下一行像是办成了）。
                    # 2026-10-28：派生支可能有多条（多目标 ⇒ 一个目标一条），逐条写；
                    # 单条时 `dispatch_handoff` 的形状与改前逐字相同（判据都按 `.get("ok")` 读）。
                    _hands = [self._do_handoff(_n, board_item=False) for _n in dispatch_notify]
                    for _h in _hands:
                        if _h.get("ok"):
                            run.handoffs.append(str(_h.get("id") or ""))
                    result = {**result, "dispatch_handoff": (
                        _hands[0] if len(_hands) == 1 else
                        {"ok": all(bool(_h.get("ok")) for _h in _hands),
                         "count": len(_hands), "items": _hands})}
                if wash_audit is not None:
                    result = {**result, "wash": wash_audit}
            # ---- 子产出的落点（业主裁定：父代理必须处理子代理的产出）
            #
            # 在调用那一刻就把"这次调用产生了哪些子产出"记进 `LoopRun`
            # （而不是等收工时从 steps 反推）：`summon` 的 `task_id` 与它带回来的
            # 结果、`summon_many` 每个 target 一条、`handoff` 一条（对等通道，
            # 不计入 `summons_*`，见 `_call_productions`）。
            #
            # 会话事件里的落点是 `agent_step.productions` 那一格 —— 只在真的有产出时
            # 写（老载荷的键集因此一个字节不变）；两处同源（同一份 `_call_productions`）。
            step_productions = _call_productions(
                shape, payload, result, step=step, own_task_id=str(self.my_task_id or ""))
            if step_productions:
                run.productions.extend(step_productions)
            if secretary_note:
                result = {**result, "秘书": secretary_note}
            # 耳朵一直开着：这一步做完先听一次新消息与板项，把它并进这一步的结果里
            # （并进结果而不是只并进 transcript：台账与会话记录要能看到"他当时听到了什么"）。
            # `step=step`：板项标 seen 时要写"在第几步读的"（业主 A3 的判据靠它配对）。
            heard = self._hear(step=step, run=run)
            board_this_step = any("板" == str(k) for h in heard for k in h) if heard else False
            if board_this_step or (step == 0 and board_ids):
                # 这一步读到了板项 ⇒ 顺带把"哪几项可以退役了"报给父（只报；写盘在 S1k）。
                note = self._retire_ready_note()
                if note:
                    result = {**result, **note}
            if heard:
                result = {**result, "新消息": heard}
                inbound_note = self._inbound_hook(heard)
                if inbound_note:
                    result = {**result, "秘书加工": inbound_note}
            # ---- 活性读数（`draft/37` §136）：同形状 + 同参数 + 同读数 = 这一步没有新事实
            #
            # 为什么要"同读数"这一半：轮询是正当的（同一件事每隔一步问一次，读数在变），
            # 只有"同一件事问了又问、答案一个字都没变"才是原地打转。两个连击都记下来
            # （`same_call` 是读数，`dead` 是判据），因为"同一件事问了 9 遍"这件事
            # 本身也该被看见，而它不一定构成停下来的理由。
            key = _call_key(shape, payload)
            reading = _call_reading(result)
            same_call = same_call + 1 if key == prev_key else 1
            dead = same_call if (key == prev_key and reading == prev_reading) else 1
            prev_key, prev_reading = key, reading
            # 「同一条路 + 同一类读数」的连击（D31）：键里带的是"目标 + 主题 + 结论类"，
            # 参数里改掉的那一处不参与 —— 见 `_stall_key` 的真机理由。
            stall_key = _stall_key(shape, payload, result)
            stalled = stalled + 1 if (stall_key and stall_key == prev_stall) else 1
            prev_stall = stall_key
            # ---- 同一拒因的 streak（Q17）：判据只有一处（`_refusal_beat`），这里只消费结论
            #
            # 位置与 `dead` / `stalled` 并列：都是"这一步产生的新事实"的读数。
            # 判据本体在读工那一支之外、`run()` 结束后那一处；正常步、被闸拒的步、
            # 被 final 拒的步走的是同一个函数 —— 于是"换个闸又是同一个死循环"不必再修一次。
            refusal_verdict = self._refusal_beat(run, result, step=step,
                                                 brief=_call_brief(shape, payload),
                                                 turn=int(item.turn_index))
            run.same_call_max = max(run.same_call_max, same_call)
            run.dead_loop_max = max(run.dead_loop_max, dead)
            run.stalled_max = max(run.stalled_max, stalled if stall_key else 0)
            # 两档分开报（裁定 10丙）：提醒过几次是读数，"因此停了没有"由 `dead_loop_stopped` 说。
            run.dead_loop_nudges = nudged_calls
            run.stalled_nudges = nudged_stalls
            run.counters_reset_at = counters_reset_at
            remarks: list[str] = []
            if refusal_verdict.get("remark"):
                # 同一拒因的提醒（Q17）：与下面两条提醒同一条通道（进这一步的 `框架提醒`），
                # 于是"当时那一份"与"续跑重建那一份"仍然逐字一致。
                remarks.append(str(refusal_verdict["remark"]))
            if same_call == self.dead_loop_nudge:
                # 点名（不改结论、不停循环）：提醒写进这一步的结果里 ——
                # `_step_line` 读的就是它，于是"当时那一份"与"续跑重建那一份"逐字一致。
                nudged_calls += 1
                remarks.append(_dead_loop_line(
                    streak=same_call, same_reading=dead, limit=self.max_dead_loop,
                    what=_call_brief(shape, payload)))
            if stall_key and stalled in (self.stall_nudge, self.stall_alert):
                # 同一条路 + 同一类读数（D31）：参数改了不算换做法。这一条只提醒、不判停。
                nudged_stalls += 1
                remarks.append(_stall_line(streak=stalled, alert=self.stall_alert,
                                           what=_call_brief(shape, payload)))
            if remarks:
                result = {**result, "框架提醒": " ".join(remarks)}
            # ---- 参数类拒绝：把声明的参数表原样回给模型（`draft/37` §140 的协作改进）
            #
            # 为什么在这一层做（而不是每个工具各自写一段更好的拒信）：参数形状是声明面
            # 的事实，只有装配期读得到它；被拒的模型手上没有那份声明，于是只能猜 ——
            # T2 第 5 趟 47 次派活里 35 次被拒，绝大多数是"猜形状猜错"。
            # 这一句把"猜"换成"读"：同一步的结果里既有拒信、也有那张表。
            if shape in ("tool", "summon", "summon_many") and looks_like_a_param_refusal(result):
                hint = self._param_table(shape, payload)
                if hint:
                    result = {**result, "参数表": hint}
            # ---- 拆分口径的逐条记账（`stepdispatch` 接住 → 拆分 → 逐条执行）
            #
            # 改前（D-35 方案 B）：解析层只取 `tool_call_list[0]`，其余丢弃，这里只补一句
            # warn 点名被丢的那几条 —— 真机三趟 76 个多调用步、被丢 107 条全部是只读，
            # 一个字节都没执行。现在每一条都有自己的步号、自己的准入与记账，
            # 这里把这一条的结局记下来（`agent_step_call`），并给最后一条挂上汇总
            # （"第 k 条 <工具名> <结果一句话>" + 一句可执行建议）。
            if per_call_ledger:
                outcome = SD.outcome_of(shape, payload, result)
                outcome["elapsed_ms"] = int((time.monotonic() - item_t0) * 1000)
                outcome["usd"] = round(self._global_spend()[0] - item_spend0, 6)
                dispatch.note(item, outcome)
                self._land_step_call(item, shape, payload, outcome, run)
                batch = dispatch.provenance(item)
                if item.is_last:
                    summary = dispatch.summary()
                    result = {**result, "warn": summary,
                              "multi_call": {**batch, "summary": summary,
                                             "turn": dispatch.reading()}}
                else:
                    result = {**result, "multi_call": batch}
            # ---- S-B ③（施工单 §2 的甲方案）：剪枝在观测层之前做一次。
            #
            # 位置是关键，也是"假开"那条读数的真正修法：工具层那次（禁改区 `tools/base.py`）
            # 用 `threshold_chars=8000` 剪已经渲染过的文本，而观测层把单字段压到
            # `RESULT_CHARS=6000` ⇒ 那个分支永远不触发。这里剪的是原始结果结构
            # （它没有逐字段上限：5 个 3000 字的字段就是 15000）⇒ 跨块一条字符流才有意义，
            # 剪完再交给观测层渲染。触发时机照 DSH：只在压力门确认之后（低于压力绝不动）。
            result = self._prune_result(result, step=step, run=run, messages=messages)
            step_obj = LoopStep(step, shape, payload, _for_record(result), cache=step_cache)
            run.steps.append(step_obj)
            # 12-A=乙：思维链原样带回去。进消息与进事件的是同一份文本
            # （`_recorded_reasoning` 走的截断口径与落档一致）—— 于是"当时那份序列"
            # 与"从事件重建的那份序列"逐条相等（`resume_messages` 的判据靠这一条成立），
            # 而"这段被截过"这件事本身写在文本里（不静默截断）。
            #
            # 拆分口径：思维链属于那个回合（一次模型调用），所以只有第一条带它 ——
            # 抄给同一回合的每条会让"它想了什么"在上下文里重复 N 遍。
            thought = _recorded_reasoning(call.reasoning) if item.call_index == 0 else ""
            event: dict[str, Any] = {
                "kind": "agent_step", "role": self.role,
                # 这一趟的号：与 `agent_run_start` / `agent_run_end` 同一份（见 `_step_task_id`）。
                "task_id": _step_task_id(self), "index": step, "shape": shape,
                "payload": dict(payload), "result": dict(step_obj.result),
                # S-B：这一步作为"节点"的估价（压力门的输入）。它与 `result` 一起落盘，
                # 于是"当时那一段历史值多少 token"事后可复核（不必重算，也不会因为
                # 观测层的口径改了就与当时对不上）。
                "heuristic_tokens": step_node_tokens(step, payload, result),
                # 这一步那次调用的缓存读数（`promptstability.prompt_cache_record`）。
                # 键必须存在（三态）：`hit`/`miss` 为 null = 上游没给读数，
                # 与"这一步没有模型调用"（整格没有）是两件事。
                "prompt_cache": dict(step_cache),
            }
            if thought:
                event["reasoning"] = thought
            if step_productions:
                # 子产出的会话落点（业主裁定：父必须处理子产出）。与 `LoopRun.productions`
                # 是同一份 —— 只在真的有产出时写这一格（其余步的键集一个字节不变）。
                event["productions"] = step_productions
            SS.append(self.session_root, event, sid=self.sid)
            # S-C（裁定 5甲）：这一笔进消息序列 —— assistant（它要求了什么，
            # 结构化一份 `tool_calls`）+ tool（框架给了什么，`tool_call_id` 配对）。
            # 渲染回文本与改前 `_step_line` 逐字相同（`_spoken_half`/`_result_half` 是
            # 那两个"半句"的唯一拼法，`_step_line` 也由它们拼出来）。
            messages.append(assistant_message(step, payload, name=shape,
                                              content=_spoken_half(step, payload),
                                              reasoning=thought))
            messages.append(tool_message(step, _result_half(result), name=shape))
            # ---- 原地打转：同调用 + 同读数连着到上限 ⇒ 这一趟收在这里（不再是"步数用尽"）
            #
            # 为什么停下来是"如实"而不是"失败"：这一步确实做了（台账与会话记录里都有），
            # 只是它没有产生新事实 —— `no_progress_limit` 这个名字说的就是这件事。
            # 为什么不继续问模型：前面已经在第 `dead_loop_nudge` 次点过名，
            # 它连着又重复了 `max_dead_loop - dead_loop_nudge` 次同样的调用 ——
            # 剩下的步数买不到新读数，只会买更多同样的调用。
            #
            # Q17（2026-10-26）：同一拒因那一档的停在这一条之前。两档都写
            # `no_progress_limit`，但"谁停的"由各自的读数说（`refusal_stopped` /
            # `dead_loop_stopped`）—— 拒因这一档更具体（它点名是哪道闸），所以先判它；
            # 反过来会让一次"被闸拒了 5 次"的收工被写成"原地打转"。
            #
            # ENVELOPE-R2（2026-12-02）：拒因那一档**不在这里 break** —— 判停推到回合边界
            # （循环头 `if not pending:` 那一处）。理由逐字写在 `_refusal_beat` 的 docstring：
            # 一个回合里的 N 条调用是同一个决定拆出来的，回合中途停会把"这一回合剩下的
            # 条目"（真机 5 条）结算成 `not_executed`，而提醒那句也写在一个读不到的位置。
            # `run.refusal_stopped` 是那一档的"已判停"标记，边界那一处读它。
            if dead >= self.max_dead_loop:
                run.stop_reason = "no_progress_limit"
                run.dead_loop_stopped = True
                run.final = (f"原地打转收工：{_call_brief(shape, payload)}——"
                             f"同一份参数、同样的读数连着 {dead} 次。"
                             f"没有新事实，所以停在这里（不是失败，是这一趟没有往前走）。"
                             f"要说的话在 final 里说清：卡在哪、下一步该换什么做法。")
                SS.append(self.session_root, {
                    "kind": "agent_note", "role": self.role,
                    "note": (f"原地打转：{_call_brief(shape, payload)} 连续 {dead} 次同参数同读数 "
                             f"⇒ 第 {step} 步之后以 no_progress_limit 收工"),
                }, sid=self.sid)
                break
            # ---- 问了用户、还停在等 ⇒ 这一趟停在这里，一步模型请求都不再发
            #
            # 为什么这个 break 写在"拼完简报"之后：`agent_step` 事件已经落了这一步，
            # 而 `resume_transcript` 是从那些事件重建简报的 —— 落事件与拼简报必须
            # 同时发生，否则续跑那一段会看到比当时多一步或少一步的对话。
            #
            # 为什么停了就等于"不烧钱"：等待期间等的是磁盘上的一条 `user_answer`
            # 事件（`userio.ask_user` 的轮询），一个 token 都不花；而"超时后继续"
            # 那一版会把剩下的步数继续喂给模型 —— 那笔钱买的是替用户做的决定。
            if shape == "ask_user" and result.get("state") in ("pending", "cancelled"):
                qid = str(result.get("asked") or "")
                question = _clip(str(payload.get("question") or ""), 120)
                if result.get("state") == "pending":
                    run.stop_reason = "waiting_for_user"
                    run.waiting_for = qid
                    sid_arg = f" --sid {self.sid}" if self.sid else ""
                    run.final = (f"停在等 {qid} 的回答：{question}；"
                                 f"用 `agentflow --root {self.session_root} inbox{sid_arg}` 看、"
                                 f"`agentflow --root {self.session_root} answer {qid} "
                                 f"\"<回答>\"{sid_arg}` 答、"
                                 f"`agentflow --root {self.session_root} run-agent --resume …"
                                 f"{sid_arg}` 续跑")
                else:
                    run.stop_reason = "ask_cancelled"
                    run.final = (f"第 {step + 1} 步问用户时被取消（{qid}）：这一趟停在这里。"
                                 f"问题还在待答清单里 —— 取消不等于用户答过了")
                break
            # ---- 上报召唤者（`conductor.escalate`，业主 2026-10-19「父子天然双向」）：与上面 `ask_user`
            # 那一支同形、同理由 —— 需求已经写进父的收件箱，这一趟就不该再替父往下做。必须优雅停而不是
            # 抛错：它不是失败（需求送到了、台账有留痕、`--resume` 能接着跑），所以它有自己的退出码 5
            # （与 3/4 同族「成功的中断」）。判据读 `data.state` 而不是工具名（名字会被 `_do_tool` 的
            # `aliased_from` 改写）：`state="escalated"` 只有真走通上行通道才有，受控拒绝（`not_caller`）
            # 那一档 `ok=False`、`data=None` ⇒ 继续跑（顶层 M 调它不该停掉自己）。`shape` 在这一档是
            # `"tool"`（`_decode_shape` 返回 SHAPES 的键），工具真名在 `payload["name"]` —— 写成
            # `shape == "conductor.escalate"` 永远不成立，模型每步重发 ⇒ 跑成 O(n²) 死循环。
            _esc = result.get("data") if isinstance(result.get("data"), dict) else {}
            if (shape == "tool" and str(payload.get("name") or "") == "conductor.escalate"
                    and _esc.get("state") == "escalated"):
                run.stop_reason = "escalated"
                run.final = (f"已上报召唤者 {_esc.get('to') or '（角色未记）'}"
                             f"（{_esc.get('kind') or '?'}）：{_esc.get('need') or ''}；"
                             f"留言 {_esc.get('msg_id') or '（没有编号）'} 已在它下一趟的收件箱里 —— "
                             "这一趟停在交出判断的那一步之后，等它处理完再续。")
                run.notes.append(
                    f"以 escalated 收工：上报给 {_esc.get('to')}（台账号 "
                    f"{_esc.get('to_task_id') or '?'}，msg_id={_esc.get('msg_id') or '?'}）")
                break
        else:
            # 到不了这里（上面的 `for` 走的是无限计数器，裁定 12-K：不设步数硬闸）。
            # 留着这一支只为"万一有人把计数器换成有限 range"时不静默：见下面的判据。
            run.stop_reason = "no_progress_limit"

        # ---- 拆分口径的收尾：本回合拆出来、但没轮到执行的条目
        #
        # 出口（收工 / 判停 / 预算 / 叫停 / 墙钟 / 上行）都可能在回合中途发生。
        # 剩下的条目照样计步（业主要看的步数是拆后的）并标 `not_executed`，
        # 理由如实写（"因预算未执行" / "因本回合已收工未执行"）—— 不许把它们静默丢掉，
        # 更不许把没执行的那一条折成成功。
        if dispatch is not None and pending:
            self._settle_pending_items(dispatch, pending, run, messages)

        # ---- D-64 退场：还挂着的派活句柄最多再等一小段，然后如实留痕
        #
        # 正常收工走不到"还有孩子在跑"这一支（收工门会先拒）；能走到这里的是
        # 别的出口（预算/叫停/协议连击/上行/等用户）。那些孩子不在这条调用栈上，
        # 会在后台跑完 —— 这一趟要给的是"我走的时候它们还没回来"，不是假装没有。
        self._settle_children_at_exit(run=run)
        # ---- D2（2026-12-13）：写权占用随任务结束释放 ----------------------
        #
        # 位置只能在这里：上面每一个 `break`（收工 / 判停 / 预算 / 叫停 / 墙钟 /
        # 上行 / 被闸拒满）都落到这一行之后，而占用登记的键是实例级绝对编码 ——
        # "这一趟结束了"只有这一刻说得准。改前 `manuscriptids` 没有 release，
        # 死实例的编码永久占着稿（真机 b-proof-000043 就是被一个 done 的号占住）。
        self._settle_items_at_exit(run=run)

        run.spend = self.seam.spend.to_dict()
        # ---- SYSRESIDUE ③：自报花销 vs 两本实际账的核对读数（只读数，不改自报值）。
        # 位置就在自报值定下来这一刻：再晚一点收工那一行已经落盘，会话事件那一本
        # 会把这一趟闭合掉；再早一点 `run.spend` 还没有值。
        self._note_spend_reconcile(run)
        # ---- 提示词缓存的收工汇总（2026-10-19）：上游的
        # `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens` 从 2026-10-14 起就在
        # `SeamCall` 上，但从没汇总进任何 run 记录 ⇒ "提示词改完到底省了多少"
        # 在真机上一条读数都没有。这里把它按调用汇总成 `LoopRun.prompt_cache`，
        # 并落一句人话进 `notes`（它跟着 `agent_run_end` 一起落盘 = 收工那一行）。
        #
        # 三态纪律：上游没给读数 ⇒ `unknown_calls` 加一，命中率是 `None`（不是 0）;
        # 可省金额按 `modelcost.usd_for` 的口径算（`promptstability._saved_usd_of`），
        # 算不出来的那些单独计数 —— 不拿"0"顶上。
        run.prompt_cache = PSTAB.summarize_prompt_cache(
            [dict(s.cache) for s in run.steps if s.cache])
        cache_note = PSTAB.cache_sentence(run.prompt_cache)
        if cache_note:
            run.notes.append(cache_note)
        # ---- 子产出的处理读数（业主裁定：父代理必须处理子代理的产出）
        #
        # 为什么在这里算（而不是在步循环里逐条记）：这一格要回答的是"这一趟整体
        # 有没有把子产出用起来"，而"用起来"的判据允许后续任何一步（含收工那一句里的
        # 具体产物指涉）—— 只有全部步都走完才判得准。判据本体在 `summon_consumption`，
        # 这里只把结果落成 `LoopRun` 的读数 + 收工那一行的一句话。
        #
        # 四个数进 `agent_run_end`（收工那一行）与 `to_dict()`：`summons_unconsumed > 0`
        # 时它必须看得见（不 fail，但收工门的相应格读得到 —— 见
        # `closing.summon_consumption_reading`）。
        run.summon_consumption = summon_consumption(run)
        run.summons_total = int(run.summon_consumption["summons_total"])
        run.summons_consumed = int(run.summon_consumption["summons_consumed"])
        run.summons_continued = int(run.summon_consumption["summons_continued"])
        run.summons_waived = int(run.summon_consumption["summons_waived"])
        run.summons_unknown = int(run.summon_consumption["summons_unknown"])
        run.summons_unconsumed = int(run.summon_consumption["summons_unconsumed"])
        run.notes.append(summon_consumption_sentence(run.summon_consumption))
        run.elapsed_sec = time.monotonic() - t0
        # 收口时刻（`runs/*.json` 的 `end_ts`）：与 `elapsed_sec` 同一刻算，两个读数同源 ——
        # 分两处取时间会让"跑了 12.3 秒"与 `end_ts - start_ts` 差出一截，而没人能说清差在哪。
        run.ended_at = S.now_iso()
        # ---- A 的收尾自驱（ACLEAR2，2026-11-21）：这一拍退场时自己清表 + 写未消化理由。
        #
        # 为什么是"退场"这一处（先把取证结论写在这里，免得下一趟再猜）：
        # 真机 `projects/lp-ball-15` 的 A 221 步里 `own.run_once` 被调了 0 次
        # （同文件里 B 是 23 次）—— 模型直接用 `lit.*` 工具把判收做完，于是 ACLEAR 挂在
        # `agent_a/run_once.py` 三个出口上的那一份自驱一次都没被触发，判完没清表的三个
        # 委托（r-000003 / r-000004 / r-000008）就留到了收工门。
        # 而这一处是这一拍一定会经过的唯一一个点：步循环里 `break` 有 19 处、
        # `continue` 有 9 处（收工 / 判停两档 / 预算 / 用户叫停 / 等用户 / 上行 /
        # 模型不可达与坏 JSON 上限 / 被闸拒的补救窗口用尽 …各走各的），没有任何一处
        # 是"每一步都经过"的；而它们全都从 `break` 落到下面这段退场代码
        # （`for ... else` 那一支也一样）。异常那一档连 `agent_run_end` 都没有 ——
        # 它不是这一格能补的，而那一档在盘上本来就看得见。
        #
        # 为什么不接在 `lit.*` 的 handler 收尾：三件工具各自有 fail/ok 多条 return
        # （`_h_lit_stage_reject` 还分单槽 / 批量两个实现），能包住它们的唯一一处是
        # `tools/base.ToolRegistry.call`（FC-27 禁改区）；更重要的是"判完"往往由后一次
        # `lit.*` 才成立，而"提交"常常是模型自己接着调 `lit.admit_all` —— 在 handler 里
        # 抢先提交会把模型下一步挤成 `already_settled` 受控拒。退场时补，不抢模型的手。
        #
        # 复用 `agent_a/clear_stage.py` 的同一份判据（清哪几个委托、写不写理由都只有
        # 一份实现，见 `drive_at_run_exit` 的 docstring），不在这里另写第二份。
        # 包在 `calling_as` 里：自驱要按"这一趟是谁"读写（回读回执按实例隔离，
        # 不挂身份就会拿另一个实例的回执当自己的）。
        # 失败姿态：这一格坏了只落一条 note，不许把"停"带走（与 E 的自动提交同一条纪律）。
        if self.role == "A":
            try:
                from .agent_a import clear_stage as _A_CLEAR_STAGE
                from .conductor import calling_as as _calling_as

                with _calling_as(str(self.my_task_id or ""), self.role,
                                 parent_task_id=str(self.parent_task_id or ""),
                                 parent_role=str(self.parent_role or ""),
                                 session_root=str(self.session_root or ""),
                                 sid=str(self.sid or ""),
                                 instance=str(self.instance or "")):
                    _A_CLEAR_STAGE.drive_at_run_exit(self, run)
            except Exception as exc:  # noqa: BLE001 —— 收尾读数坏了不能把「停」带走
                run.notes.append(
                    f"A 的收尾自驱没跑成（{type(exc).__name__}: {exc}）⇒ 这一拍没有"
                    "自己清表 / 写未消化理由（不是「没有要清的」）")
        # ---- 收工自动提交（业主 2026-11-11 裁定 ②）：E 这一趟退场时扫一遍它名下的
        # 拿签稿，把「已签、尚未提交」的写进 E 自己那一行 `tasks.artifacts`。
        #
        # 位置在 `agent_run_end` 之前：三格要跟着收工那一行一起落盘。F 走它自己的
        # `step._close_reading`（同一套 `mss:` 记号），本格只服务 E，不重复 F 的。
        if self.role == "E" and self.store is not None:
            try:
                from .agent_e import autosubmit as _EAS

                auto = _EAS.auto_submit_at_close(
                    store=self.store,
                    root=(self.workspace_root or getattr(self.store, "root", "") or "."),
                    task_id=str(self.my_task_id or ""),
                    stamp=run.ended_at)
            except Exception as exc:  # noqa: BLE001 —— 收工读数坏了不能把「停」带走
                auto = {"checked": False, "auto_submitted": [],
                        "auto_submitted_count": None, "still_unsubmitted": [],
                        "why": (f"收工自动提交没跑成（{type(exc).__name__}: {exc}）"
                                " ⇒ 这一趟没有提交（不是「没有要提交的」）")}
            run.auto_submitted = [dict(x) for x in (auto.get("auto_submitted") or [])]
            count = auto.get("auto_submitted_count")
            run.auto_submitted_count = (int(count) if count is not None else None)
            run.still_unsubmitted = [dict(x) for x in (auto.get("still_unsubmitted") or [])]
            run.notes.append(str(auto.get("why") or "收工自动提交：没有读数"))
            blocked = [x for x in run.still_unsubmitted
                       if str(x.get("state") or "") in
                       ("body_changed_after_sign", "ambiguous_path", "write_failed",
                        "sign_unbacked", "no_task_row")]
            if blocked:
                run.notes.append(
                    "有拿签稿没提交（逐条）："
                    + "；".join(str(x.get("why") or x.get("state") or "")
                               for x in blocked[:5])
                    + (f" 等 {len(blocked)} 条" if len(blocked) > 5 else ""))
        run.messages = list(messages)
        run.transcript = render_messages(messages)
        # 委托做完 ⇒ 进度计数清零（裁定 12-F 逐字："每做完一个委托清一次"）。
        # 这一次清零在读数上留下 `counters_reset_at`（= 收工那一步），于是"上一笔账
        # 到哪结束"可复核；下一个委托开始时循环头会再清一次（两句合起来才是那个边界）。
        prev_key, prev_reading, prev_stall = "", "", ""
        same_call, stalled = 0, 0
        run.counters_reset_at = max(run.counters_reset_at, len(run.steps))
        # 正常收工就注销进程登记（被杀时它自然留在盘上，`stopctl.live_pids` 会把死 pid 滤掉）。
        try:
            from . import stopctl as _sc

            _sc.unregister_pid(self.session_root, self.role, self.sid,
                               instance=str(getattr(self, "instance", "") or ""),
                               # 登记键含台账号（D1）：同角色同会话的两趟循环
                               # （例如被唤醒的那一趟）各占各的槽，先收工的那一趟
                               # 只删自己那一条，不许把仍在跑的那一趟的登记删掉。
                               task_id=str(getattr(self, "my_task_id", "") or ""))
        except Exception:  # noqa: BLE001 —— 注销失败不影响这一趟的产出
            pass
        # 秘书随这一趟一起收（S1m："与它同生同死"的第二半）：注销存活标记，读数进 notes。
        # 失败不带走产出，但要留痕（"它还没收"与"收过了"必须分得开）。
        if self.secretary is not None:
            try:
                closed = self.secretary.close()
                if not closed.get("closed"):
                    run.notes.append(f"秘书存活标记没注销：{closed.get('reason')}")
            except Exception as exc:  # noqa: BLE001
                run.notes.append(f"秘书收尾失败：{type(exc).__name__}: {exc}")
        # ---- 报告强制（业主 2026-10-08 T17：「A-H每个任务跑完都要往回报告的」）
        #
        # 放在 `agent_run_end` 之前：这样那句读数会跟着这一条事件落盘（D81 给
        # `agent_run_end` 补的 `notes` 那一格），事后读得到"这一趟有没有补通报"。
        settlement_note = self._emit_settlement(run)
        if settlement_note:
            run.notes.append(settlement_note)
        # ---- R9FIX-D9：H 的审校报告裁决回写 documents 审核轴（判词挂读到的那一版）
        review_note = self._stamp_h_review_axis(run)
        if review_note:
            run.notes.append(review_note)
        # ---- 状态报告强制（`draft/38` §7 第三组判据的那一格；模型没调就框架补落）
        # 同样放在 `agent_run_end` 之前：那句读数要跟着这一条事件落盘，事后读得到
        # "这一格是模型落的还是框架补的"。
        status_note = self._ensure_status_report(run)
        if status_note:
            run.notes.append(status_note)
        # ---- S-G（裁定 15）：收工那一刻读一次"我名下还有几条在飞"（读数，不拦）。
        #
        # 为什么只落读数、绝不放行/否决：裁定 1 逐字是"收工由 M 判"，裁定 15 又要求
        # "超时/还有人在飞 ⇒ 记读数继续收工"。所以这一格的产物是一句 note（它跟着
        # `agent_run_end` 一起落盘），不是一个打断。代价（父的交付可能没有孩子的结论）
        # 由这句话本身说出来 —— 那是这一格存在的全部意义。
        flight_note = self._in_flight_reading()
        if flight_note:
            run.notes.append(flight_note)
        # ---- G25（2026-12-02）：停手也跑一次收工门，读数跟着 `agent_run_end` 落盘 ----
        #
        # 位置必须在 `agent_run_end` 之前（它就是给那一行加的格），也必须在孩子结算
        # 之后（门要读的是"走的时候"名册与程序，不是中途的）。触发面见
        # `CLOSING_ON_STOP_REASONS`；`final` 那一支已经跑过门 ⇒ 记 `already_ran`。
        # 只读数：不改 `stop_reason`、不改退出码、不 append notes（见方法 docstring）。
        closing_on_stop = self._closing_on_stop_reading(run)
        # ---- 业主 2026-10-21「全面接入」第二步（写侧）：收工那一行也要带绝对编号。
        #
        # 改前的形态就是下面这行去掉 `task_id` 那个键：`agent_run_start` 带编号
        # （`"task_id": my_task_id`，见本文件 run() 里那条 start 事件）、`agent_message`
        # 带 `from_task_id`，唯独 `agent_run_end` 不带。后果不在这一层，而在读侧：
        # `webui.readers._chat_line` 的 `task_id_source` 于是对"某某交付"那条对话线
        # 恒判 `missing`（真机读数 projects/p3-verify：A 交付 / E 交付两条都是 missing，
        # 而同段会话里 A、E 的 `agent_run_start` 都有编号）—— 页面上的那句话
        # "哪个绝对编号的哪个角色在说话"在交付那一行上答不出来。
        #
        # 取值的口径与 start 那条逐字相同：`self.my_task_id` 就是 `run_role` 为这一趟
        # 开出来的 tasks 行号（子代理那条路是 `row["task_id"]`），不是新编的号。
        # 空串照落（不造一个假编号）：没拿到台账号的那一趟，读侧要看得见"没拿到"。
        # ---- M→用户交付：收件人 + 投递/已读两格（2026-11-30 align-m-delivery）----
        #
        # 改前这一行没有 `to`：网页只能按"发信人是不是 M"把 `final` 分到 conductor 栏
        # （`webui/readers._chat_delivery_who`），于是"M 交给用户"没有一个带收件人的
        # 记录（取证 `temp/probe-up-vs-child/REPORT.md` §2 ②⑧ 与 §7 第 1 条）。
        # 收件人与交付记录由 `userio.delivery_record` **一处**合成，写侧与读侧都调它。
        # 落盘那一格里 `read` 是交付**当时**的读数（还没有"之后的事件"可读）；
        # 读侧（`closing._check_delivery` / `webui`）拿整段会话现算。
        from datetime import datetime as _dt, timezone as _tz
        _end_ts = _dt.now(_tz.utc).astimezone().isoformat(timespec="seconds")
        _delivery_to = (U.DELIVERY_TO if self.role == S.CONDUCTOR_ROLE
                        and str(run.final or "").strip() else "")
        _delivery = U.delivery_record(role=self.role, final=run.final,
                                      ts=_end_ts, to=_delivery_to)
        SS.append(self.session_root, {
            "kind": "agent_run_end", "role": self.role,
            "task_id": str(self.my_task_id or ""),
            # 收工那一行的时刻显式落：交付记录的 `delivered_at` 与它同一格。
            "ts": _end_ts,
            # 与 `agent_run_start` 同一格（K1/SH-24）：收工那条也回答「是哪个实例」。
            "instance": str(self.instance or ""),
            "stop_reason": run.stop_reason, "steps": len(run.steps), "summons": run.summons,
            # ---- 两档判停各报各的（STOP-READING，2026-12-02）
            #
            # 病：`no_progress_limit` 是**两档**共用的 `stop_reason`（原地打转 / 同一拒因），
            # 而"是哪一档停的"这两格此前只在 `LoopRun.to_dict()` 里，顶趟**不写
            # `to_dict()`**（它只写步检查点 `save_run_checkpoint` + 手拼的这一行）。
            # 于是真机 `paper-rewrite-3` 的 `agent_run_end` 44 个键里一个都没有，
            # 盘上只能靠 `final` 那一句中文反推 —— 这正是这次把"拒因档"读成
            # "原地打转"的入口（取证报告 §4.2）。
            #
            # 三态：两格都恒落（不是"有才写"）。`False` = 不是因这一档停的，
            # 与"没有这一格"必须分得开 —— 缺键会让读的人以为"没法判"，而事实是"判过了"。
            "refusal_stopped": bool(run.refusal_stopped),
            "dead_loop_stopped": bool(run.dead_loop_stopped),
            "messages": run.messages_sent,
            "blocked_remaining": dict(run.blocked_remaining),
            # 收工自动提交（E，业主 2026-11-11 裁定 ②）：与 `LoopRun.to_dict()` 同源。
            "auto_submitted": [dict(x) for x in run.auto_submitted],
            "auto_submitted_count": run.auto_submitted_count,
            "still_unsubmitted": [dict(x) for x in run.still_unsubmitted],
            # 停在等谁（空 = 不是那一档）：界面与 `inbox` 要的就地读数，
            # 不必去解析 `final` 那句话里的 qid。
            "waiting_for": run.waiting_for,
            # `final` 是这一岗的交付物本身：只记长度的话，事后没人能核
            # "它到底与验收表对齐了没有"（实测：终点门槛 A 要逐条核交付说明，
            # 而会话记录里只有 `final_chars`）。文本与哈希一起留，长度保留是为了
            # 让"有没有被截断"一眼可见。
            "final": run.final, "final_sha256": _sha(run.final)[:16],
            "final_chars": len(run.final), "spend": dict(run.spend),
            # M→用户交付记录（`userio.delivery_record` 那一段的 docstring 逐格说清了
            # 投递/已读各证明什么）。`to` 单独留一格：读侧按收件人分桶，不必再猜。
            "to": _delivery_to,
            "delivery": _delivery,
            # ---- D-52 / D-53 的收口读数：这一趟投递了多少条 / 唤醒了几次。
            #
            # 与 `agent_mailbox` / `agent_wake` 两条事件同源：事件流可以逐条复算
            # （以 item_id / wake_id 为键），这两个数是它的汇总（收工那一行一眼可读）。
            # 刻意分成两格而不是并成一个总数：板项与留言的消费语义不同
            # （状态机 vs 投递登记），合并之后"投了 9 条"读不出是哪一种。
            "mailbox_items": list(run.mailbox_items),
            "mailbox_msgs": list(run.mailbox_msgs),
            "mailbox_delivered": len(run.mailbox_items) + len(run.mailbox_msgs),
            "monitor_turns": run.monitor_turns,
            "wakes": run.wakes,
            "wake_ids": list(run.wake_ids),
            "wake_events": [dict(e) for e in run.wake_events],
            "clock_pumps": run.clock_pumps,
            "clock_fired": run.clock_fired,
            # ---- 挂机那一支的收口读数（`LoopRun.park`）：这一趟睡了几拍、被叫醒的
            # 那几拍省下了几次模型调用、最后一次读到的是谁在等。与 `agent_park` 事件同源。
            "park": dict(run.park),
            # ---- 交差读数（业主 2026-10-27 第四条）：这一趟自己交差的那一条
            # （`handed_off`）与它作为父代理收到的子代理交差（`silent_children`）。
            # 两格分开：前者是"我走了"，后者是"我记下了谁走了" —— 折成一格会让
            # "我交了差"与"我的孩子交了差"在收工那一行上长得一样。
            "handed_off": dict(run.handed_off),
            "silent_children": list(run.silent_children),
            "silent_children_count": len(run.silent_children),
            "silent_children_asked": list(run.silent_children_asked),
            # 提示词缓存的收工读数（`LoopRun.prompt_cache`）：与 `spend` 并列 ——
            # "花了多少"与"靠前缀缓存省了多少"是同一笔钱的两面，分开落才核得动。
            "prompt_cache": dict(run.prompt_cache),
            "elapsed_sec": round(run.elapsed_sec, 3),
            # 交接留痕的两个读数（`draft/39` §6.6 F3）：设计里写的是"这一趟的
            # `agent_run_end` 里落 `handoff_id`"，而 E5 真机读数时发现这两个字段
            # 没进事件 ⇒ 只能自己扫账本，批⑥ 的状态报告同理。
            "handoffs": list(run.handoffs), "notify_rejections": run.notify_rejections,
            # ---- 收工那一步的留痕（2026-10-08 的三处缺口之一；见 `LoopRun.final_payload`）
            #
            # 这三个键一齐落，是因为它们此前只活在内存里：`final` / `final_sha256` 在
            # 上面那两行，而 `evidence`（模型自报的证据 id）、`notes`（这一趟的框架读数，
            # 含"收工没有可用 notify 表"那句）与收工那一步的原始载荷（含模型填的 `notify`）
            # 在盘上一条都没有。判据：
            # `tests/test_llm_work_reaches_the_ledger.py::test_the_closing_notify_and_conclusion_reach_the_ledger`
            # （盘上找得到 notify 与结论）+ 同文件里"不填就没有 notify 键"的负控。
            "evidence": list(run.evidence), "notes": list(run.notes),
            # `_for_record` 与 `agent_step` 落档同一把尺（单字段 2000 字上限）：
            # 两处存的是同一件事，截断口径不该有两份。
            "final_payload": dict(run.final_payload),
            # ---- 子产出的处理读数（业主裁定：父代理必须处理子代理的产出）
            #
            # 收工那一行必须读得到这四个数（`summons_total` / `summons_consumed` /
            # `summons_waived` / `summons_unconsumed`）—— 它们是这条规矩唯一的执行面：
            # "没处理"不 fail，但必须可见（收工门那一格读的就是它，
            # 见 `closing.summon_consumption_reading`）。
            #
            # 只落这一份（不再把四个数另抄一份到顶层）：`summon_consumption` 是
            # `summon_consumption()` 的完整返回，四个数就在里面 —— 同一件事两份落点
            # 迟早会分叉，而分叉的形态是"事件说处理了、明细说没处理"。
            "summon_consumption": dict(run.summon_consumption),
            # ---- 未了义务（D12）：收工那一刻名下还有几条证明没有 V 的签字。
            #
            # 两个键并排落，是因为它们答的不是同一个问题：
            # `final_gaps` 是那个数（`None` = 没读成 —— 不是 0，三态纪律），
            # `final_gaps_reading` 是它的明细（逐条命题号 + 哪一条读不成 + 理由）。
            # 只报数会让"读不成"与"0 条"在读数上同形，而这两件事下一步该做的事相反。
            "final_gaps": (None if run.final_gaps.get("unsigned") is None
                           else int(run.final_gaps.get("unsigned") or 0)),
            "final_gaps_reading": dict(run.final_gaps),
            # ---- 停手读数（G25，2026-12-02）：非 final 的收工也跑了一次收工门 ------
            #
            # 八格逐格结论 / blocker·warning 条数 / `can_close` / 「够票未落签」那一行。
            # 三态：`state` ∈ {`checked` 查过了, `unknown` 没查成, `already_ran` final
            # 那一支跑过}。**不是** 触发族里的停手理由 ⇒ 这一格不出现（不是空读数）。
            # 它只是读数：这一趟的 `stop_reason` 与退出码都不由它改。
            **({"closing_on_stop": dict(closing_on_stop)} if closing_on_stop else {}),
        }, sid=self.sid)
        # ---- 业主裁定（「M 停整棵树」的删除半）：全工作区开关的删除推迟到这一趟收尾，
        # 且只有树根删（`_stop_to_consume_at_end` 只由树根挂上）。位置必须在这里 ——
        # `agent_run_end`（含 `final`/台账读数）已经落盘，再撤信号；反过来一旦写台账失败，
        # 盘上就只剩"开关没了"，没有任何东西说明"该停"。
        self._consume_stop_at_teardown()
        # 这一趟结束：撤掉等待闸（DSH 的 disposed 那一半：关闭之后不再排下一次）。
        # 同步用法下它没有后台定时器，但 `close()` 仍然要调 —— 否则"已 dispose"
        # 这件事只靠对象被回收来表达，而判据 e 的第二半要在停机之后再看一眼闸。
        if reconnect_gate is not None:
            reconnect_gate.close()
        return run

    def _refusal_beat(self, run: "AgentLoop.LoopRun", result: Any, *,
                      step: int, brief: str, turn: int | None = None) -> dict[str, Any]:
        """Q17 唯一的那一处判据：同一拒因连着 N 次 ⇒ 收工（三个入口共用它）。

        ## 为什么判据必须在这一处（不是"在那一支补一行计数器"）

        被拒的步在改前绕过了活性记账：收工门（`children_running`）与 D-68 那两道闸都在
        "条目执行"之前 `continue`，而 `same_call` / `dead` 的更新点在执行之后（真机：
        215 次一模一样的收工被拒、217 次模型调用、31 秒，`dead_loop_stopped=False`，
        最后靠孩子后端超时收场）。所以修法不是给那一支补一行：正常步、被闸拒的步、
        被 final 拒的步都走进这个函数，阈值（`max_dead_loop`，不新造数）、提醒档
        （`dead_loop_nudge`）、收工语与读数全在这里；三个调用点只消费它的结论。

        ## 两个条件，与 `dead` 同形

        `key` 是"谁在拒"（`_refusal_key`：稳定，不含读数）；`reading` 是"拒的时候局面
        是什么样"（`_call_reading` 那一份规范化 JSON）。只有两个都相同才算"一模一样
        的拒" —— 与 `dead = same_call if (key == prev_key and reading == prev_reading)`
        同族。子数在减、在册数在变、被拒的对象换了 ⇒ 那是进展或换做法，streak 必须从头数
        （否则"等孩子的正当返场"会被判成死循环，那是这一条最贵的误伤）。

        ## 它自己写"停"，调用点只 `break`

        到上限时这一函数直接把 `run.stop_reason` / `run.final` / `run.notes` 写好并返回
        `stop=True`：收工语只有一份，谁也不许在自己那一支里再拼一句（两份迟早分叉）。
        `dead_loop_stopped` 一个字都不动 —— 两档各报各的"是不是因我停的"。

        ## 连击按「模型回合」计，判停推到回合边界（ENVELOPE-R2，2026-12-02）

        `turn` 是这一条调用所属的模型回合（`stepdispatch.StepItem.turn_index`；`None` =
        这一次调用方拿不到回合身份，退回旧口径"一次调用 = 一次连击"）。

        为什么必须按回合计：一个模型回合里的 N 条调用是**同一个决定**拆出来的。
        真机 `paper-rewrite-3` 10:10:34 那一次 `llm_call` 给了 13 条 `patrol_verdict`，
        8 条被同一道闸拒 ⇒ 旧口径数成 8 次连击，第 5 条就判停，而这个回合里排在后面的
        5 条被结算成 `not_executed`；`dead_loop_nudge=3` 那句提醒写进了第 6 条的结果里，
        模型**永远没有机会读到它**。一个回合最多记 1 次，那 8 条就只是"这一回合被拒了"。

        判停为什么推到回合边界：到上限时这里只写读数（`stop_reason` / `final` / `notes`），
        真正的 `break` 由调用点在"这一回合的条目都执行完"之后做（`run()` 里
        `if not pending:` 那一处）。于是提醒一定进得去上下文，模型至少有一个回合的改正
        机会；而"真的一回合接一回合地撞同一道闸"仍然会在第 N 个回合停下 —— 该停的还停。

        返回：`{}`（这一步没被拒）/ `{"key","streak","reading","remark"}`（记上了，继续）/
        `{"key","streak","reading","stop": True}`（到上限，已写好收工读数）。
        """
        key = _refusal_key(result)
        if not key:
            # 不是拒因 ⇒ 这一串断了。三态：清成"没在被拒"，不留下上一次的键
            # （否则读数会把两段不相邻的拒绝说成一段连续的）。
            run.refusal_key, run.refusal_reading, run.refusal_streak = "", "", 0
            run.refusal_turn = -1
            return {}
        reading = _call_reading(result if isinstance(result, Mapping) else {})
        if turn is not None and int(turn) == int(run.refusal_turn) and key == run.refusal_key:
            # 同一个模型回合里的第 k 条同形拒：这一回合已经记过一次，不再累加。
            # `reading` 不同也不重置 —— 那点差异是同一份 `args` 差一格（真机 45/46 是
            # 三个键、47 起是两个键），它不是"换了做法"，是同一次决定的两种写法。
            return {"key": key, "streak": run.refusal_streak, "reading": reading,
                    "same_turn": True}
        if key == run.refusal_key and reading == run.refusal_reading:
            run.refusal_streak += 1
        else:
            run.refusal_key, run.refusal_reading = key, reading
            run.refusal_streak = 1
        if turn is not None:
            run.refusal_turn = int(turn)
        run.refusal_max = max(int(run.refusal_max), int(run.refusal_streak))
        limit = int(self.max_dead_loop)
        if run.refusal_streak >= limit:
            run.refusal_stopped = True
            run.stop_reason = "no_progress_limit"
            # 判停的那一步与那一句"谁在拒"：回合边界那一处 `_land_refusal_stop` 要读它们
            # （那时 `step` / `brief` 已经换成这个回合的最后一条了）。
            run.refusal_stop_step, run.refusal_stop_brief = int(step), str(brief)
            run.final = _refusal_stop_line(streak=run.refusal_streak, limit=limit,
                                           key=key, what=brief)
            run.notes.append(
                f"同一拒因连着 {run.refusal_streak} 次（键 {key}）⇒ 第 {step} 步之后"
                "以 no_progress_limit 收工（判停推到回合边界：这一回合剩下的条目跑完才停）；"
                "判据只有一处（_refusal_beat），上限与「原地打转」那一档同一个数")
            return {"key": key, "streak": run.refusal_streak, "reading": reading,
                    "stop": True}
        if run.refusal_streak == int(self.dead_loop_nudge):
            # 提醒档（与 `_dead_loop_line` 同一套两段式）：只点名、不改结论。
            return {"key": key, "streak": run.refusal_streak, "reading": reading,
                    "remark": _refusal_nudge_line(streak=run.refusal_streak, limit=limit,
                                                  key=key, what=brief)}
        return {"key": key, "streak": run.refusal_streak, "reading": reading}

    def _land_refusal_stop(self, run: "AgentLoop.LoopRun", *, step: int,
                           brief: str) -> None:
        """收工那一条会话事件（Q17）：与"原地打转"那条同形，落"为什么停"。

        为什么由调用点调、而不是在 `_refusal_beat` 里顺手写掉：这一句话必须读在
        "被拒的那一步"之后（步事件与收工读数同一趟顺序，读会话的人才对得上号）。
        """
        SS.append(self.session_root, {
            "kind": "agent_note", "role": self.role,
            "note": (f"同一拒因：{brief} 连着 {int(run.refusal_streak)} 次同一个拒因"
                     f"（{run.refusal_key}）⇒ 第 {step} 步之后以 no_progress_limit 收工"),
            "refusal_key": run.refusal_key,
            "refusal_streak": int(run.refusal_streak),
        }, sid=self.sid)

    # -------------------------------------------------------------- 执行
    def _block_remaining(self, run: "AgentLoop.LoopRun", why: str) -> None:
        """优雅停止：把这一趟没做完的任务与委托由框架翻成 `block`（业主 2026-10-13）。

        为什么是框架翻而不是"让模型汇报"：预算耗尽那一支根本没有模型回合
        （循环在步边界直接 break）—— 想让它汇报就只能等下一次模型调用，而那时钱已经没了。
        所以口径落成：状态由框架翻、理由由框架写（`why` = 停机理由），模型只在下游读它。
        """
        task_id = str((run.prompt_audit or {}).get("task_id") or "")
        if not task_id:
            run.blocked_remaining = {"checked": False, "blocked": [], "blocked_items": [],
                                     "why": why,
                                     "reason": "这一趟还没落台账号 ⇒ 剩余任务翻不了（没查成）"}
            return
        from . import stopctl as SC

        got = SC.block_remaining_tasks(self.store, task_id=task_id, why=why)
        run.blocked_remaining = dict(got)
        if got.get("blocked"):
            run.notes.append(
                f"优雅停止（{why}）：{len(got['blocked'])} 条没做完的任务/委托已由框架翻成 "
                f"`block`（{', '.join(got['blocked'][:6])}）—— 这一步会随结果回给父代理，"
                "由 M 汇总进交付说明")

    def _land_budget_stop_record(self, limit: float) -> str:
        """预算耗尽时落一个一次性停机记录（写 + 立刻消费，见调用点的三条理由）。

        返回空串 = 落成了；非空 = 没落成的那一句（调用方把它收进 `run.notes`）——
        静默失败会让"停机信号发出去了"变成一句假话。

        为什么用 `stopctl` 而不是自己写一个文件：跨进程停机信号这一层已经有它
        （三态结局 `created/upgraded/existing`、append-only 历史 `runs/stop-history.jsonl`、
        `agentflow stop --status` 读它），再写一份必然分叉 —— 而分叉的形态是
        "有一条循环停了、另一条没看见"。
        """
        from . import stopctl as SC

        problems: list[str] = []
        try:
            _payload, outcome = SC.request_stop_detail(
                self.session_root, reason=f"预算耗尽（上限 {limit:.6f}）", by="budget",
                sid=self.sid)
        except Exception as exc:  # noqa: BLE001 —— 见 docstring
            return f"预算停机记录没落成：{type(exc).__name__}: {exc}"
        if outcome != "created":
            # 盘上已经有一把别人的开关（`existing` / `upgraded`）：不许动它
            # （谁写的谁清，`request_stop_detail` 的 docstring 逐字写着这条），
            # 于是这一次不消费 —— 只把这件事记成读数。
            return (f"预算耗尽，但盘上已有一把停机开关（结局 {outcome}）"
                    "⇒ 这一次没有再写、也没有消费它")
        try:
            SC.consume_stop(self.session_root, sid=self.sid, level="budget")
        except Exception as exc:  # noqa: BLE001
            problems.append(f"预算停机记录消费失败：{type(exc).__name__}: {exc}")
        return "；".join(problems)

    def _notify_children_of_stop(self, stop_reason: str) -> str:
        """停止沿边下发（S4-b）：把通知交给 conductor，并回报一句读数（空串 = 没话说）。

        三态照旧：读不成 / 通知不成都不打断收工（这一趟已经要停了），
        但都要留下一句人读得懂的话 —— 静默失败在这里最贵（"通知了"与"没人被通知"
        在事后分不开，而"听不到叫停的子孙会继续烧钱跑实验"）。
        """
        cond = self.conductor
        mine = str(self.my_task_id or "")
        if cond is None or not mine:
            return ""
        look = getattr(cond, "notify_children_of_stop", None)
        if not callable(look):
            return ""
        try:
            got = look(mine, reason=stop_reason, by=self.role)
        except Exception as exc:  # noqa: BLE001 —— 下发失败不许带走收工
            return f"停止通知没下发成：{type(exc).__name__}: {exc}（这一趟照常收工）"
        if not got.get("checked"):
            return f"停止通知没下发成：{got.get('reason')}"
        notified = list(got.get("notified") or [])
        skipped = list(got.get("skipped") or [])
        if not notified and not skipped:
            return str(got.get("note") or "停止通知：没有边要通知")
        return (f"停止通知沿边下发：{len(notified)} 条边"
                + (f"（已通知过 {len(skipped)} 条）" if skipped else "")
                + "；ack 才算传达到")

    def _ack_stop_notice(self, item_id: str, step: int) -> str:
        """这一趟读到的停止通知：替它 ack（返回一句读数，空串 = 不是通知项/没成）。

        只对停止通知动手，判据是 `input_key` 以 `stop-notice@` 开头
        （`Conductor.notify_children_of_stop` 开的那一种）。别的 `notice`/`expects=ack` 项
        —— 子代理的交差通报、`message` 项 —— 不许在这里被 ack：它们是"要人处置的事"，
        框架替它 ack 会让"父还没看"这件事实消失（实测：`test_retire_ready_is_a_reading_not_an_action`
        与 `test_children_and_parent_are_visible` 当场变红，正是这条边界）。

        `ack` 走 `close_item(close="acked")` —— 于是"通知了"与"通知到了"
        在 `stop_edge_readings` 里分得开（`acked_at` 非空才算传到）。

        "这一项已经 `done`"不在这里判（2026-10-26 Q29）：改前那句
        `item_state == "done"` 是"同一终态重复设置"在状态机外面的第四份实现。
        现在只把现态交给迁移图的判词读数（`Conductor.item_move`，`_set_item` 内部的
        同一个判决来源），`same` 就什么都不做 —— 落痕因此只写一次（Q24：`same` 等价于
        `_set_item` 的 `changed=False`，零写入）。
        """
        cond = self.conductor
        if cond is None:
            return ""
        look = getattr(cond, "_task", None)
        if not callable(look):
            return ""
        try:
            row = look(item_id) or {}
        except Exception:  # noqa: BLE001 —— 读不成就不 ack（宁可不 ack，不许乱 ack）
            return ""
        if str(row.get("kind") or "") != "notice" or str(row.get("expects") or "") != "ack":
            return ""
        if not str(row.get("input_key") or "").startswith("stop-notice@"):
            return ""
        # 幂等命中由迁移图的判词说（2026-10-26 Q29 删掉的第四份实现）：`item_move` 对
        # (现态, "done") 的答复就是 `_set_item` 内部会得到的那个答复，`same` 与它的
        # `changed=False` 是同一件事。于是这一拍什么都不用做 —— 不写落痕、不追加事件、
        # 不报错；不在 `same` 上才推 `close_item` 并落 `stop-acked:<子>@<时间>`。
        if cond.item_move(str(row.get("item_state") or ""), "done") == cond.ITEM_MOVE_SAME:
            return ""
        close = getattr(cond, "close_item", None)
        if not callable(close):
            return ""
        try:
            state, why = close(item_id, close="acked",
                               by_task_id=str(self.my_task_id or ""))
        except Exception as exc:  # noqa: BLE001 —— ack 失败留一句话，不打断
            return f"停止通知 {item_id} 的 ack 没记上：{type(exc).__name__}: {exc}"
        if not state:
            return f"停止通知 {item_id} 的 ack 没记上：{why}"
        # ack 的时刻落在父那一行的落痕里（`item_close` 是受控词表，装不下时间戳）
        #
        # RETIREFIX（2026-11-21）：落痕里的子代号是「这条通知的收件人」（通知项的
        # `parent_task_id`），不是"谁 ack 的"（`self.my_task_id`）。两者在名册名复用时
        # 会不同（真机 lp-ball-15：通知项 t-000151 的收件人是 t-000147，而读到并 ack
        # 它的是同名下另一趟 t-000128）—— 写错那一格时 `note_edge_release` 的
        # "停止通知要 ack 才算传达到"永远对不上（它按被通知的那条边找 `stop-acked:<子>`），
        # 于是那一条边永远不许消边、整支永远销不干净。
        note = getattr(cond, "note_stop_ack", None)
        recipient = str(row.get("parent_task_id") or "")
        parent = str(getattr(self, "parent_task_id", "") or "")
        if recipient:
            try:
                recip_row = look(recipient) or {}
            except Exception:  # noqa: BLE001 —— 读不到收件人那一行 ⇒ 退回本行父（老口径）
                recip_row = {}
            parent = str((recip_row or {}).get("parent_task_id") or parent)
        if callable(note) and parent and recipient:
            try:
                note(parent, recipient, at=S.now_iso())
            except Exception as exc:  # noqa: BLE001 —— 落痕失败不改"ack 过了"这个事实
                return (f"停止通知 {item_id} 已 ack（第 {step} 步读到），"
                        f"但 ack 时刻没落痕：{type(exc).__name__}: {exc}")
        return f"停止通知 {item_id} 已 ack（第 {step} 步读到）"

    def _note_blocked_declaration(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """子代理在收工那句话里声明"我在等上级指导" ⇒ 落痕到父那一行（业主 2026-10-09）。

        业主对 `blocked` 的窄定义（第四句 + 第六句，逐字）：「上述层层上报困难也会带来一种停机状态，即所有活跃子代理的
        状态都是 blocked」；而「如果被委托的任务单纯是在职责之外，则应该将自己能力内的做完后上报情况就 over 了；如果是
        需要请示上级指导任务实施细则，才会 block」⇒ 两件事必须分得开：
        - 职责之外：做完自己能力内的、上报情况、正常收工（`final`）—— 这条路上不写 `blocked`（机器判据：那一条上报会让
          `escalation_gaps` 归零，不需要 blocked）；
        - 等上级指导实施细则：才是 `blocked`，载体是
          `{"final": "...", "blocked": {"what": …, "why": …, "needs": "请上级定 X"}}`，其中 `needs` 必填：说不出要请示
          什么，那多半不是 blocked，而是"职责之外"那一档。
        只在给了 `blocked` 的时候处理（没声明 ⇒ 老行为逐字不变）。三态都如实报：没有父 / 没有 conductor / 落痕失败 ⇒
        一句读数，不打断收工。
        """
        decl = payload.get("blocked")
        if not isinstance(decl, Mapping):
            return {}
        what = str(decl.get("what") or "").strip()
        why = str(decl.get("why") or "").strip()
        needs = str(decl.get("needs") or "").strip()
        if not needs:
            # 「说不出要请示什么 ⇒ 不是 blocked」（业主第六句）：只记读数、不落痕。
            return {"declared": True, "recorded": False, "what": what, "why": why,
                    "problem": ("blocked 少了 `needs`（要请示上级什么）：说不出要请示什么，"
                                "多半不是『等指导』而是『职责之外』—— 那一档应当把自己能力内的"
                                "做完、上报情况、正常收工，不写 blocked")}
        if not why:
            return {"declared": True, "recorded": False, "what": what, "needs": needs,
                    "problem": "blocked 少了 `why`（被什么卡住）⇒ 不落痕（不许静默卡住）"}
        cond = self.conductor
        parent = str(getattr(self, "parent_task_id", "") or "")
        mine = str(self.my_task_id or "")
        if cond is None or not parent or not mine:
            return {"declared": True, "recorded": False, "what": what, "why": why,
                    "needs": needs,
                    "problem": ("没有父/conductor ⇒ 这一笔没落到盘上"
                                "（顶层发起的那一趟本来就该向用户请示）")}
        look = getattr(cond, "note_blocked", None)
        if not callable(look):
            return {"declared": True, "recorded": False, "what": what, "why": why,
                    "needs": needs, "problem": "这个主控没有 `note_blocked` ⇒ 没落痕"}
        try:
            mark, problem = look(parent, mine, what=what, why=why)
        except Exception as exc:  # noqa: BLE001 —— 落痕失败不许带走收工
            return {"declared": True, "recorded": False, "what": what, "why": why,
                    "needs": needs, "problem": f"{type(exc).__name__}: {exc}"}
        out: dict[str, Any] = {"declared": True, "recorded": bool(mark), "what": what,
                               "why": why, "needs": needs}
        if problem:
            out["problem"] = problem
        return out

    def _is_tree_root(self) -> bool:
        """这一趟是不是「这棵树」的根（业主裁定：全工作区开关 = M 把整棵树停了）。

        业主的口径：一个停机开关落下后，M 那一趟以及它派出去的所有子孙循环都必须停；"谁是第一个读到的"不许决定别人停不
        停。所以撤开关这件事只能落在树根身上 —— 任何成员撤它，都会让还没读到的那一支静默继续跑（方向正好相反的那个
        §140 bug）。
        判据三档（取第一个成立的）：1. 这一趟没有台账号（`my_task_id` 空）⇒ 它就是树的起点（没落台账的顶趟、没接主控的
        那条路都没有别人可挂在下面）；2. 没有父任务（`parent_task_id` 空）⇒ 树根；3. `parent_task_id == my_task_id` ⇒
        也是没有父：`_resolve_parent` 的第三条分支把"顶层发起"的收件人落回自己（`parent_task_id` 是空时，它逐字
        `return str(self.my_task_id or ""), …`）。
        其余一律是成员。"没有台账号"也算树根而不是判不了：台账号是被召唤那一刻由调用方给的（`LlmBackend.call` 从它那一
        行读出来），没有台账号的循环不可能是别人派出来的 —— 这一档不是"不知道"，而是"确定没有父"。
        """
        mine = str(self.my_task_id or "")
        if not mine:
            return True
        parent = str(getattr(self, "parent_task_id", "") or "")
        return (not parent) or (parent == mine)

    def _stop_applies(self, state: Mapping[str, Any]) -> dict[str, Any]:
        """盘上这把停机开关管不管我（S4，`draft/90` E7 / `draft/84` §2.2）。

        返回 `{"stop","remove","why"}`；全工作区那一档多一格 `consume_at_end`：
        | 开关 | 我 | 结论 |
        |---|---|---|
        | 全工作区（没有 `root_task_id`） | 树根 | 停，读时不撤；`consume_at_end=True` ⇒ 由我收尾时撤 |
        | 全工作区 | 成员（有父） | 停，不撤（`remove=False`、`consume_at_end=False`）—— 别人还要读到它 |
        | 子树（有 `root_task_ids`） | 我就是其中一支的根 | 停，并且由我撤我那一支（`remove=True`；撤哪一支 = 我的台账号） |
        | 子树 | 我在其中一支里、是成员 | 停，但不撤（`remove=False`）—— 同支别的循环还要读到它 |
        | 子树 | 我不在清单里任何一支 | 不停（"停 D 那一支"不许停到 E 那一支） |
        | 子树 | 判不了（台账读不成 / 我没编号） | 不停 + 一句读数（判不了 ≠ 适用） |

        多支并列（2026-12-12）：作用面是清单，判"管不管我"用 `stopctl.stop_hits`
        （它对清单里每一支都判一次）。只拿第一支判会让第二支静默漏掉 —— 真机里
        16:30 那一次停就是被第一支（t-000003）吃掉的。
        为什么"读时不删、收工时树根才删"：改前是"读到的第一个撤掉它"（§140 一次性信号），可并行子孙各有各的步边界 ——
        谁先读到谁撤了开关，其余人下一刻读到"没人叫停"，静默继续跑。第一次修（"只有树根撤"）只挡住一半：树根读到时即删，
        兄弟下一刻同样读不到。真机读数：第 1 趟 `s1 stop_reason='stop_file' … 开关还在=False`，第 2 趟
        `s2 stop_reason='final'`。现在把删除推迟到这一趟收工时：谁读到都 `stop=True`，但谁都不在这一刻删；只有树根带着
        `consume_at_end=True` 走到收尾（`run()` 末尾、`agent_run_end` 落盘之后）才由 `_consume_stop_at_teardown` 调
        `consume_stop(remove=True)`。成员一律 `remove=False`、`consume_at_end=False`，只把这一笔记进
        `runs/stop-history.jsonl`（`removed=False`）。子树那一档语义一个字没动（`stop_scope="subtree"` 仍按
        `inside_subtree` 四档判）；`force` 与 `stop_file` 走同一条判据（`_user_stop_reason` 只在理由码上分岔）。

        FC-27：业主已批准（"修产品缺陷"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
        """
        try:
            from . import stopctl
        except Exception:  # noqa: BLE001 —— 模块都导不进来 ⇒ 判不了
            return {"stop": False, "remove": False,
                    "why": "stopctl 没导进来 ⇒ 判不了"}
        scope = stopctl.stop_scope(state)
        if not scope.get("checked"):
            return {"stop": False, "remove": False,
                    "why": f"作用面判不了（{scope.get('reason')}）⇒ 不停（判不了 ≠ 适用）"}
        if scope["scope"] != "subtree":
            # 全工作区 = 整棵树停：谁都停，但读的时候谁都不删；只有树根收尾时撤
            # （`consume_at_end`，见 docstring 那一节与 `_consume_stop_at_teardown`）。
            return {"stop": True, "remove": False,
                    "consume_at_end": self._is_tree_root(), "why": ""}
        ids = [str(x) for x in (scope.get("root_task_ids") or [])]
        cond = self.conductor
        mine = str(self.my_task_id or "")
        if cond is None or not mine:
            return {"stop": False, "remove": False,
                    "why": ("这一趟没有主控句柄或没有台账号 ⇒ 判不了我在不在"
                            f"{'、'.join(ids)} 那一支里（不停）")}
        look = getattr(cond, "inside_subtree", None)
        if not callable(look):
            return {"stop": False, "remove": False,
                    "why": "这个主控没有 `inside_subtree` ⇒ 判不了（不停）"}
        hits = stopctl.stop_hits(state, task_id=mine,
                                 inside=lambda rid, tid: look(rid, tid))
        if not hits.get("applies"):
            return {"stop": False, "remove": False,
                    "why": str(hits.get("why") or "这一支不在作用面里")}
        # 逐支撤：只有"我就是命中的那一支的根"才由我撤这一支（成员不撤）。
        # 撤的是哪一支 = 我自己（`remove=True` 只在 matched == mine 时为真），
        # 所以调用方拿 `my_task_id` 当 `consume_stop(scope=...)` 就够，不必多一格返回键
        # （`_stop_applies` 的键集被既有判据逐字钉着，多一格会红）。
        matched = str(hits.get("matched") or "")
        return {"stop": True, "remove": bool(matched and matched == mine), "why": ""}

    def _arm_stop_teardown(self, reason: str, *, explicit: str = "",
                           programs: Mapping[str, Any] | None = None) -> None:
        """记下「这一趟收工时该由我撤」的那把全工作区开关（业主裁定：删是整棵树的事）。

        只有树根会走到这里 —— `_stop_applies` 只在「全工作区 + `_is_tree_root()`」时
        给出 `consume_at_end=True`。成员一律不记：它们撤了，同一棵树上还没读到的
        那一支下一刻就是"没人叫停"（静默继续跑）。

        `explicit` 原样带着：这一趟读的是 `--stop-file` 给的路径，收尾要撤的也必须是它
        —— 工作区里可能同时有 `.agentflow-stop` 与一个显式路径，撤错文件等于没撤。

        `programs`（G4，2026-10-26）：停机对程序做了什么（`stopctl.stop_programs` 的读数）。
        收工那一笔审计要带着它 —— 否则"停完之后那几个程序是被杀了还是还在跑"在
        `runs/stop-history.jsonl` 上又只剩一句"停了这一趟"。
        """
        self._stop_to_consume_at_end = {"reason": str(reason or "stop_file"),
                                        "explicit": str(explicit or ""),
                                        "programs": dict(programs or {})}

    def _release_cancel_for_stop(self, state: Mapping[str, Any] | None, *,
                                 why: str, scope: str = "") -> str:
        """停机开关被消费/撤走之后，让取消 token 的同一作用面一起失效。

        真机读数（`temp/fmc/REPORT.md` R1）：开关 14:24:01 已被 `removed=true`
        撤走，而全局 token 永不失效 ⇒ 循环 B 读到 `exists=false` 后写下
        "No stop switch file exists. So I'm free to act." 却被 token 拒了三次。
        "开关没了、闩还在"是同一个作用面被拆成两处的后果；这里把它们接回一处。

        `scope`（多支并列，2026-12-12）：只释放我撤掉的那一支。不给就退到负载里的
        第一支 —— 多支时那可能是别人的一支，所以逐支撤的调用点必须显式给。

        返回一句读数（空串 = 没什么要报的 / 已经失效）。不抛：释放失败只留读数，
        不改"这一趟已经停了"这个事实。
        """
        cond = self.conductor
        fn = getattr(cond, "release_cancel", None)
        if not callable(fn):
            return ""
        target = str(scope or "") or str((state or {}).get("root_task_id") or "")
        try:
            out = fn(target, by=self.role, why=str(why or "停机开关已消费"))
        except Exception as exc:  # noqa: BLE001 —— 释放失败只留读数
            return (f"取消信号没释放成（{type(exc).__name__}: {exc}）⇒ "
                    "开关已撤但 token 可能还挂着")
        if out.get("checked") is False:
            return ""
        return ""

    def _consume_stop_at_teardown(self) -> str:
        """树根收工时撤掉那把全工作区开关；返回一句读数（空串 = 没什么要报的）。

        为什么删除落在这里、不在"读到时"：读的那一刻删 ⇒ 还没走到步边界的兄弟/子孙下一刻读不到文件 ⇒ 静默继续跑。真机
        读数（前代理实测）：第 1 趟 `s1 stop_reason='stop_file' … 开关还在=False`，第 2 趟 `s2 stop_reason='final'`
        —— 继续跑。所以读只记录"该停"与"该由我撤"（`_arm_stop_teardown`），删除统一落到这一趟自己的收尾。
        为什么只有树根：成员删它等于替整棵树做了决定（同树别的循环还没读到），`_stop_applies` 只在 `_is_tree_root()`
        为真时给 `consume_at_end=True`。顺序：先写 final/台账，再删开关 —— 调用点在 `run()` 末尾、`agent_run_end`（含
        `final` 与这一趟的台账读数）落盘之后；反过来一旦写台账失败，盘上就只剩"开关没了"、没有任何东西说明"该停"。
        三态（不许把"没撤成"读成"没叫停"）：撤成功 ⇒ 空串；走到收尾时开关已经不在盘上（别处 `--clear` 或另一个进程撤走）
        ⇒ 一句读数（这一笔不是我撤的）；历史记了但文件还在（被别的进程占着）⇒ 一句读数。三者都不改变"这一趟已停"这个事
        实（`stop_reason` 早已是 `stop_file`/`force_stop`）。
        """
        pending = self._stop_to_consume_at_end
        self._stop_to_consume_at_end = {}
        if not pending:
            return ""
        explicit = str(pending.get("explicit") or "") or None
        try:
            from . import stopctl

            record = stopctl.consume_stop(
                self.session_root, sid=self.sid,
                level=str(pending.get("reason") or "stop_file"),
                explicit=explicit, remove=True,
                programs=dict(pending.get("programs") or {}) or None)
        except Exception as exc:  # noqa: BLE001 —— 撤开关失败不许带走这一趟的产出
            note = (f"收工撤停机开关失败（{type(exc).__name__}: {exc}）"
                    "⇒ 开关可能还在盘上，下一趟会被它再停一次")
        else:
            # 开关已由我撤走 ⇒ 取消闩也必须一起失效（fmc R1：不许"开关没了、闩还在"）。
            self._release_cancel_for_stop(pending, why="树根收工撤掉停机开关（removed=true）")
            if not record:
                note = ("收工撤停机开关：走到收尾时开关已经不在盘上了"
                        "（别处 `--clear` 或另一个进程撤走了）⇒ 这一笔不是我撤的")
            else:
                try:
                    still = stopctl.stop_path(self.session_root, explicit=explicit).is_file()
                except Exception:  # noqa: BLE001 —— 判不了就不猜（不许把没查成报成没撤掉）
                    return ""
                if not still:
                    return ""
                # ---- B4（2026-11-15）：历史不再把"请求删"写成"已删" ----------------
                #
                # 这一句改前写"历史记下了（`removed=True`）但文件还在盘上" —— 它描述的
                # 正是旧实现那笔谎（`removed` 记的是请求值）。现在 `removed=False` 就是
                # 结局本身，读数按 `record` 如实带出 `remove_problem`。
                note = ("收工撤停机开关：请求已记（`remove_requested=True`）、但没删掉"
                        f"（`removed=False`：{record.get('remove_problem') or '原因没记'}）"
                        "⇒ 下一趟会被它再停一次")
        try:
            SS.append(self.session_root, {"kind": "agent_note", "role": self.role,
                                          "note": note}, sid=self.sid)
        except Exception:  # noqa: BLE001 —— 连读数都写不成也不许带走这一趟
            pass
        return note

    def _stop_programs_for_stop(self, reason: str, *, state: Mapping[str, Any]) -> dict[str, Any]:
        """停机对程序的那一半（G4，2026-10-26）：这一棵树名下的程序按两档处置。

        业主原话（逐字）：「停机开关也要能杀程序（优雅停是提醒，强停是强杀）」。
        背景：昨晚机器上跑出 15 个野 python 进程（智能体起的"研究程序"），停机开关只让
        代理收工 —— 那些程序继续跑、把 CPU 打满。改前本方法不存在，`_user_stop_reason`
        判定"该停"之后直接返回理由码，程序那一侧一个字节都没碰过。

        ## 为什么落在这一层

        判定"该停"只有一处（`_stop_applies`），消费开关也只在循环头这一处；
        停机对代理的那一半（收工、翻 block、通知子代理）已经由循环头负责，对程序的那一半
        此前没有人做。两档语义、逐条读数与"查不成就如实说没查成"全在
        `stopctl.stop_programs` 里（唯一实现，这里不重写判据）。

        ## 作用面与开关同宽

        全工作区开关 ⇒ 全部程序（含账上没有归属的那些 —— 那恰恰是"野"的那一批）；
        子树开关 ⇒ 只动 `conductor.subtree_postorder` 给的那一支的台账号里的。
        判不了那一支（台账里没有那一行 / 读不成）⇒ 只动那一支的根自己那一条：
        宁可漏，不许把别人的程序杀掉。

        ## 同一棵树里每个成员读到都会做一次，这是刻意的

        全工作区开关的意思是"整棵树停"，所以谁先读到谁都可以动手（不能靠"树根先到"——
        树根可能正卡在一步里，而野进程每多跑一秒都是真实的 CPU）。重复做是安全的：
        `stop_programs` 对已经收口的每一条都报 `already_exited`，一个进程都不碰。

        ## 不抛

        程序那一半坏掉不许把"这一趟已经停了"这件事带走：异常折成一句读数，由调用方
        放进 `run.notes`（"没查成"要读得出来）。
        """
        try:
            from . import stopctl as _SC
        except Exception as exc:  # noqa: BLE001 —— 模块导不进来也算"没查成"
            return {"checked": False,
                    "notice": (f"停机（{reason}）：程序那一半没走成（stopctl 没导进来："
                               f"{type(exc).__name__}）⇒ 这一格没查成，别把它读成「没人在跑」")}
        task_ids: set[str] | None = None
        try:
            _scope = _SC.stop_scope(state)
            cond = self.conductor
            look = getattr(cond, "inside_subtree", None) if cond is not None else None
            # 多支并列时只动"管我的那一支"：先问一次 `stop_hits`（与步首判据同一把尺），
            # 命中的那一支就是我的作用面；判不了才退到负载里的第一支。
            root_tid = str(_scope.get("root_task_id") or "")
            if _scope.get("scope") == "subtree" and callable(look):
                _inside = lambda rid, tid: look(rid, tid)  # noqa: E731
                hits = _SC.stop_hits(state, task_id=str(self.my_task_id or ""),
                                     inside=_inside)
                if str(hits.get("matched") or ""):
                    root_tid = str(hits["matched"])
            if _scope.get("scope") == "subtree" and root_tid:
                order: dict[str, Any] = {}
                post = getattr(cond, "subtree_postorder", None)
                if callable(post):
                    try:
                        order = dict(post(root_tid) or {})
                    except Exception as exc:  # noqa: BLE001 —— 判不了那一支就退到最窄的那一档
                        order = {"checked": False, "reason": f"{type(exc).__name__}: {exc}"}
                branch = [str(t) for t in (order.get("order") or ()) if str(t)]
                task_ids = set(branch) if order.get("checked") and branch else {root_tid}
            return _SC.stop_programs(self.session_root, force=bool(state.get("force")),
                                     task_ids=task_ids, why=reason)
        except Exception as exc:  # noqa: BLE001 —— 程序那一半坏掉不许带走这一趟的收工
            return {"checked": False,
                    "notice": (f"停机（{reason}）：程序那一半没走成"
                               f"（{type(exc).__name__}: {exc}）⇒ 这一格没查成，"
                               "别把它读成「没人在跑」")}

    def _cancel_stop_reason(self) -> str:
        """取消 token 这一面叫停了吗（作用域感知；空串 = 不停）。

        与 `_user_stop_reason` 里那条"停机开关"是同一件事的两个入口，不许各判各的：
        - 全局取消（`dispose` / `conductor.cancel` / 全局 `stop`）⇒ 谁都停；
        - 子树取消（`stop(root_task_id=X)`）⇒ 只有 X 那一支里的循环停。
        真机根因（`temp/fmc/REPORT.md` R1）：置位是全局、判停却是 subtree（或反过来），
        于是"M 停 D1"把 M 自己也挡了。这里让两边用同一个 `cancelled_for(my_task_id)`。

        为什么必须有这一条：开关文件是一次性信号（14:24:01 已被消费撤走），
        而 token 若只挡 summon、不挡步循环，循环会继续跑 73 步（fwin §1）。
        它排在停机开关那两段之后：开关在盘上时，理由与撤开关的责任仍走那一支。
        """
        tok = self.token
        if tok is None:
            return ""
        mine = str(self.my_task_id or "")
        inside = None
        cond = self.conductor
        if cond is not None and hasattr(cond, "inside_subtree"):
            def _inside(scope: str, tid: str) -> bool:
                try:
                    got = cond.inside_subtree(scope, tid) or {}
                except Exception:  # noqa: BLE001 —— 判不了就不算命中
                    return False
                return bool(got.get("checked") and got.get("inside"))
            inside = _inside
        ask = getattr(tok, "cancelled_for", None)
        hit = False
        if callable(ask):
            try:
                hit = bool(ask(mine, inside=inside))
            except Exception:  # noqa: BLE001 —— 判不了退回全局那一格
                hit = bool(getattr(tok, "cancelled", False))
        else:
            hit = bool(getattr(tok, "cancelled", False))
        if not hit:
            return ""
        reason = None
        reason_for = getattr(tok, "reason_for", None)
        if callable(reason_for):
            try:
                reason = reason_for(mine, inside=inside)
            except Exception:  # noqa: BLE001
                reason = None
        if reason is None:
            reason = getattr(tok, "reason", None)
        code = str(getattr(reason, "code", "") or "")
        state = {}
        cancel_state = getattr(tok, "cancel_state", None)
        if callable(cancel_state):
            try:
                state = cancel_state("")
            except Exception:  # noqa: BLE001
                state = {}
        # 归属读数：`_stop_headline` / `_stop_note` 读 `_stop_payload` 的
        # `by` / `reason` / `detail` 三格；`at` 与 `source` 是这一档新增的读数。
        self._stop_payload = {
            "by": str(getattr(reason, "by", "") or ""),
            "reason": code,
            "detail": str(getattr(reason, "detail", "") or ""),
            "at": str(state.get("set_at") or ""),
            "source": "cancel_token",
        }
        # 理由码映射到既有 `STOP_REASONS`（不新造档：退出码表在 `cli.py` 一处）。
        if code == "budget":
            return "budget"
        return "stop_file"

    def _own_row_stop_reason(self) -> str:
        """我自己那一行还是不是"未终态"（终态行与活着的循环不许并存）。

        真机根因（`temp/fmc/REPORT.md` R5、`temp/fwin/REPORT.md` §6 #1）：`t-000001`
        在 14:21:44 已经被 `dispose` 写成 `cancelled`，而同一趟 M 循环一直跑到
        14:36:37（4 次 final、73 步）。台账说"停了"、循环还在跑 —— 读的人只能二选一
        猜，而 `startup.speak` 那类"M 在不在跑"的判据正是据台账决定"要不要另起一趟"
        （14:24:11 那第二个 M 循环就是这么起来的）。
        这一格把两边对齐：**我的行一旦不是未终态，我在下一个步边界停下**。

        三态（与全仓同一条纪律）：
        - 台账读不成 / 没有 `conductor` / 没有台账号 ⇒ 空串（判不了不停，判据不据此收工）；
        - 我那一行不在台账里 ⇒ 空串 + 一句读数（"查不到"不等于"已经停了"）；
        - 读过、且 `boardrows.row_is_open(row)` 为假 ⇒ 返回 `stop_file`（停意来自外面
          那一笔 `conductor.stop`，与开关文件同一族理由码；归属读数由 `_stop_payload`
          的 `source="own_row"` 说清，不改退出码表）。

        为什么不新造一个 `stop_reason`：退出码表在 `stop_reasons.py` 一处，加一档等于
        改口径（还要同步徽标、CLI 文案与三条判据）；而这一档的语义（外面叫停本趟）
        与 `stop_file` 逐字相同，差的只是"那一笔停落在哪一行上"——那由 `_stop_payload` 说。
        """
        mine = str(self.my_task_id or "")
        cond = self.conductor
        if not mine or cond is None:
            return ""
        look = getattr(cond, "_tasks", None)
        if not callable(look):
            return ""
        try:
            rows = list(look())
        except Exception:  # noqa: BLE001 —— 读不成 ⇒ 不据此收工（判不了不是"停了"）
            return ""
        row = None
        for cand in rows:
            if str(cand.get("task_id") or "") == mine:
                row = cand
                break
        if row is None:
            return ""
        from . import boardrows as _BR  # 惰性：与 conductor 用同一个"还欠着活"的判据

        if _BR.row_is_open(row):
            return ""
        self._stop_payload = {
            "by": "conductor.dispose",
            "reason": "dispose",
            "detail": (f"台账里我这一行已经落终态（status={row.get('status')}，"
                       f"ended_at={row.get('ended_at')}）"),
            "at": str(row.get("ended_at") or ""),
            "source": "own_row",
        }
        return "stop_file"

    def _user_stop_reason(self, run: "AgentLoop.LoopRun") -> str:
        """人叫停了吗（`draft/37` §125）。返回停止原因（空串 = 没叫停，继续跑）。

        两处来源，与 `autonomy._stop_before_round` 用「同一套词」：`stop_file`（`--stop-file` 或这里给的路径指向的文件
        存在于盘上）；`user_stop` 已删除（业主口径 2026-10-17「删掉旁路」：停意由主控理解意思后调 `conductor.stop` 完
        成，不靠单词匹配 —— 字面匹配漏中文「停」「收工」）。
        `escalated` 不在这张表里（业主 2026-10-19「父子天然双向」）：`conductor.escalate` 收工那一趟的 `stop_reason`
        是 `"escalated"`，而它不是用户叫停 —— 停意不是任何人从外面下的，是这一趟自己判定"这件事该交回召唤者"，所以本方
        法只给 `stop_file` / `force_stop` / `interrupted_by_parent`；`cli.EXIT_CODE_BY_STOP` 把它归 5（自行停止），归
        4 的是 `stop_file` / `force_stop` / `budget` / `interrupted_by_parent`。判据：
        `tests/test_escalate_goes_up_and_stops.py` 的 `test_escalated_is_not_read_as_a_user_stop`（两向都钉）。
        为什么要在步循环里查：`autonomy` 那套只在「每轮之间」跑，单趟 `run-agent`（不 `--rounds`）根本不走那条路—— 真
        机实测（2026-10-04）用户叫停后那一趟继续跑了 60 多个任务、烧掉 $0.98 才被强杀（不留痕：没有 `agent_run_end`）；
        `user_stop` 要比时间戳：翻到「上一次」的 STOP 就停会把之后每一趟都判死。
        第三个来源（`draft/37` §128）：「工作区的停机开关」（`.agentflow-stop`，`stopctl`）—— M 的 `conductor.stop` 与
        `agentflow stop` 写下的那一份，也是「唯一」能打断在飞工作的通道（广播做不到：收件箱是 `run()` 开头读一次的）；
        `force=true` ⇒ 走 `force_stop`。§140：开关是「一次性信号」（停一趟 → 记一笔 → 撤走）—— 实测（
        `temp/_stop_probe.py`）：`conductor.stop` 停一趟后开关留在盘上、紧接着的 `--resume` 在第 0 步就被它停掉 ⇒ 判定
        生效就调 `stopctl.consume_stop(...)`（审计进 `runs/stop-history.jsonl`）。全工作区那一档的删除再往后挪一格（业
        主裁定「M 停整棵树」）：树根的删除推迟到这一趟收尾（`_consume_stop_at_teardown`，排在 `agent_run_end` 之后）。
        """
        # ---- 读"我自己的行"这一格的口径（2026-11-28，fmc R5 的循环那一半）----
        #
        # 为什么不放在函数开头就判：停机开关那两段带着"读到就消费/撤走"的责任（§140
        # 一次性信号）—— 开头抢先把循环停掉，盘上那把开关就没人撤，下一趟会在第 0 步
        # 被它停掉（`tests/test_stop_end_to_end.py` 的负控钉着这一条）。
        # 所以顺序是：父叫停 / 停机开关 / 取消 token 先走（它们各自带消费与归属读数），
        # 走到"没人叫停"或"开关不管我"两个出口时再看台账里我那一行是不是终态
        # （`_own_stop_reading`：写它的人不只 dispose，父的 retire_child / 人改盘也算）。
        # ---- S-H（裁定 14）：父叫停某一个孩子当前那一轮的那一份信号。
        #
        # 为什么排在全局开关之前：工作区那把开关说的是"所有人停"，而这一份只针对我 ——
        # 先看我自己的那一份，"谁停了我"这个读数才准确（全局开关的理由码会是 user/stop_file）。
        # 一次性信号：读到即消费（与 §140 那把开关同一条纪律），排队消息一个字节都不动。
        if str(self.my_task_id or ""):
            try:
                from . import stopctl as _SC

                sig = _SC.read_interrupt(self.session_root, self.my_task_id)
                if sig is not None:
                    verdict = _SC.interrupt_applies(sig, self.my_task_id)
                    if verdict.get("checked") and verdict.get("applies"):
                        _SC.consume_interrupt(self.session_root, self.my_task_id, sid=self.sid)
                        # R9FIX-D6：父叫停那一档也把负载留给人话渲染（不是"用户"）。
                        self._stop_payload = dict(sig)
                        return str(sig.get("reason") or _SC.INTERRUPT_REASON)
                    if not verdict.get("checked"):
                        run.notes.append(f"有一份中断信号，但作用面判不了 ⇒ 不停"
                                         f"（判不了 ≠ 适用：{verdict.get('reason')}）")
            except Exception as exc:  # noqa: BLE001 —— 读不成不是"没人叫停"，要留读数
                run.notes.append(f"中断信号没读成（{type(exc).__name__}: {exc}）⇒ 按没叫停继续")
        if self.stop_file and Path(self.stop_file).exists():
            # 显式给的路径也按同一套"停一次就消费"办（CLI 传的就是工作区那把开关）。
            try:
                from . import stopctl

                state = stopctl.read_stop(self.session_root, explicit=self.stop_file)
            except Exception:  # noqa: BLE001 —— 读不到开关不是"用户叫停"，如实不停
                state = None
            if state is not None:
                verdict = self._stop_applies(state)
                if not verdict["stop"]:
                    run.notes.append(f"停机开关在盘上，但{verdict['why']}")
                    return self._own_stop_reading(run)
                reason = "force_stop" if bool(state.get("force")) else "stop_file"
                # R9FIX-D6：把开关负载留在这一趟上 —— `_stop_note` 要用它区分
                # 「用户按的」与「主控自己按保留线停的」。停止理由码不动。
                self._stop_payload = dict(state)
                # G4：停机对程序的那一半（强停杀掉、优雅停提醒 + 宽限并点名）。
                # 读数进 `run.notes`，同一份随这一笔审计落 `runs/stop-history.jsonl`。
                programs = self._stop_programs_for_stop(reason, state=state)
                if str(programs.get("notice") or ""):
                    run.notes.append(str(programs["notice"]))
                if verdict.get("consume_at_end"):
                    # 全工作区 + 我是树根：读的这一刻不删（兄弟/子孙还没读到），
                    # 只记下"这一趟收工时该我撤"——见 `_consume_stop_at_teardown`。
                    self._arm_stop_teardown(reason, explicit=self.stop_file, programs=programs)
                else:
                    try:
                        from . import stopctl

                        stopctl.consume_stop(self.session_root, sid=self.sid, level=reason,
                                             explicit=self.stop_file, remove=verdict["remove"],
                                             programs=programs,
                                             scope=(self.my_task_id or ""
                                                    if verdict.get("remove") else ""))
                        if verdict.get("remove"):
                            _rel = self._release_cancel_for_stop(
                                state, why="那一支的根消费停机开关（removed=true）",
                                scope=(self.my_task_id or ""))
                            if _rel:
                                run.notes.append(_rel)
                    except Exception:  # noqa: BLE001 —— 记账失败不让"停下"这件事失效
                        pass
                return reason
            return ""
        try:
            from . import stopctl

            state = stopctl.read_stop(self.session_root)
        except Exception:  # noqa: BLE001 —— 读不到开关不是"用户叫停"，如实不停
            state = None
        if state is not None:
            verdict = self._stop_applies(state)
            if not verdict["stop"]:
                run.notes.append(f"停机开关在盘上，但{verdict['why']}")
                return self._own_stop_reading(run)
            reason = "force_stop" if bool(state.get("force")) else "stop_file"
            # R9FIX-D6：与上面显式路径那一支同一格（`_stop_note` 的归属读数）。
            self._stop_payload = dict(state)
            programs = self._stop_programs_for_stop(reason, state=state)
            if str(programs.get("notice") or ""):
                run.notes.append(str(programs["notice"]))
            if verdict.get("consume_at_end"):
                # 全工作区 + 我是树根：读时不删，收尾才删（见 `_stop_applies`）。
                self._arm_stop_teardown(reason, programs=programs)
            else:
                try:
                    from . import stopctl

                    stopctl.consume_stop(self.session_root, sid=self.sid, level=reason,
                                         remove=verdict["remove"], programs=programs,
                                         scope=(self.my_task_id or ""
                                                if verdict.get("remove") else ""))
                    if verdict.get("remove"):
                        _rel = self._release_cancel_for_stop(
                            state, why="那一支的根消费停机开关（removed=true）",
                            scope=(self.my_task_id or ""))
                        if _rel:
                            run.notes.append(_rel)
                except Exception:  # noqa: BLE001 —— 记账失败不让"停下"这件事失效
                    pass
            return reason
        # ---- 取消 token 那一面（与上面两段同一把尺，只是作用面由 token 说）
        _token_stop = self._cancel_stop_reason()
        if _token_stop:
            run.notes.append(
                f"取消信号已置位（{self._stop_payload.get('reason') or '?'}，"
                f"by={self._stop_payload.get('by') or '?'}）⇒ 第 {len(run.steps)} 步之后收工；"
                "这一趟不再发起新活，也不再执行收口之外的步骤")
            return _token_stop
        # 走到这里：父没叫停、开关不在盘上（或不管我）、token 也没说停 ——
        # 只剩最后一格：台账里我这一行还在不在（终态行与活着的循环不许并存）。
        own = self._own_stop_reading(run)
        if own:
            return own
        started = str(getattr(run, "started_at", "") or "")
        if not started:
            return ""
        try:
            from . import autonomy as AU

            replies = U.read_replies(self.session_root, role=self.role, sid=self.sid)
        except Exception:  # noqa: BLE001 —— 读不到回答不是"用户叫停"，如实不停
            return ""
        for reply in reversed(list(replies or [])):
            if str(reply.get("ts") or "") < started:
                continue
            break                      # 只看"开始之后最近的那一条"
        return ""

    def _own_stop_reading(self, run: "AgentLoop.LoopRun") -> str:
        """`_own_row_stop_reason` + 那一句读数（三处出口共用：文案只写一处）。"""
        own = self._own_row_stop_reason()
        if own:
            run.notes.append(
                "台账里我这一行已经不是未终态（"
                f"{self._stop_payload.get('detail') or '停意来自外面那一笔 stop'}）"
                "⇒ 这一趟不再往前走：终态行与活着的循环不许并存")
        return own

    def _stop_headline(self, stop_reason: str) -> str:
        """叫停那一句的"谁/为什么"（与 `_stop_note` 同源，R9FIX-D6）。"""
        from . import stopctl

        attr = stopctl.stop_attribution_of(getattr(self, "_stop_payload", None))
        if stop_reason == "force_stop":
            return f"{attr['actor'] or '用户'}强制停止"
        return str(attr.get("label") or "叫停")

    def _stop_note(self, stop_reason: str, step: int) -> str:
        """叫停时写进 `final` 的那句话（要能直接告诉人"停在哪儿、怎么接着跑"）。

        ## 谁按的停不是猜的（R9FIX-D6）
        `stop_reason` 只有 `stop_file` / `force_stop` 两档，它不携带「谁」：真机
        lp-ball-9 的开关是 `by=M` / `reason=budget`（主控自己按 $1.00 保留线停的），
        而这里按码渲染成「用户叫停」，读日志的人会把自停读成外部叫停。归属与理由
        由 :func:`stopctl.stop_attribution_of` 从负载原样翻出来（停止理由码与退出码
        一个字不动），负载由 `_user_stop_reason` 留在 `self._stop_payload` 上。

        开头写清"是哪一趟"：这一句会被子代理的终态回报带到父的板上（真机
        `t-000211` 就是 D 的这句话挂在 M 名下），不写角色时会让人以为 0 步是 M 的。
        """
        from . import stopctl

        attr = stopctl.stop_attribution_of(getattr(self, "_stop_payload", None))
        _src = str((getattr(self, "_stop_payload", None) or {}).get("source") or "")
        if stop_reason == "force_stop":
            what = f"{attr['actor'] or '用户'}强制停止（直接停，不等待收尾）"
        elif _src == "own_row":
            # 台账里我那一行已经落终态（dispose / 父销号 / 人改盘）⇒ 这一趟停在这儿。
            # 与"开关文件"那一档分开说：盘上可能压根没有开关（conductor.stop(root_task_id=X)
            # 的开关只对 X 那一支生效，我这一行是被 dispose 收口的）。
            detail = str((getattr(self, "_stop_payload", None) or {}).get("detail") or "")
            what = ("这一趟在台账里已经被收口（不是我交的 final）："
                    f"{detail}；没有再往前走一步（终态行与活着的循环不许并存）")
        elif _src == "cancel_token":
            # 没有开关文件的那一档：取消信号本身叫停（窗口到点会失效，见读数）。
            what = (f"{attr['label']}（取消信号"
                    + (f"；`by={attr['by']}`、`reason={attr['reason']}`"
                       if attr.get("checked") else "")
                    + "）")
        else:
            where = self.stop_file or ".agentflow-stop"
            what = (f"{attr['label']}（开关文件 {where}"
                    + (f"；`by={attr['by']}`、`reason={attr['reason']}`"
                       if attr.get("checked") else "")
                    + "）")
        sid_arg = f" --sid {self.sid}" if self.sid else ""
        return (f"{self.role} 这一趟：{what}：第 {step} 步之后收工。"
                "已经做过的事都留在台账与盘上；"
                f"要看这一趟做了什么用 `agentflow --root {self.session_root} runs`，"
                f"要接着跑用 `agentflow --root {self.session_root} run-agent --resume "
                f"--task \"<接着做什么>\"{sid_arg}`")

    def _notify_bounce(self, run: LoopRun, step: int, shape: str,
                       payload: Mapping[str, Any], data: Mapping[str, Any],
                       problem: str) -> tuple[str, bool]:
        """记录一次"notify 打回"；返回 `(写进 briefing 的那一行, 是否该就此收工)`。

        打回的记录形态与"形状说对了、值写错了"那一档一致（`invalid` 步 + `shape_recognized`）：
        它在台账上要与"说了个认不出的形状"分得开 —— 前者交回一次就能改对，后者是协议漂移。
        """
        run.notify_rejections += 1
        run.bad_args += 1
        run.bad_args_streak += 1
        help_text = _notify_help(problem, attempt=run.notify_rejections,
                                 what=("收工那一句（final）" if shape == "final"
                                       else f"派活那一句（{shape}）"))
        bad_result = {"problem": help_text, "shape_recognized": shape,
                      "notify_rejections": run.notify_rejections,
                      "raw_reply": _clip(json.dumps(data, ensure_ascii=False, default=str), 600)}
        run.steps.append(LoopStep(step, "invalid", payload, bad_result, problem=help_text))
        SS.append(self.session_root, {
            "kind": "agent_step", "role": self.role, "task_id": _step_task_id(self),
            "index": step,
            "shape": "invalid", "payload": dict(payload), "result": dict(bad_result),
        }, sid=self.sid)
        return _payload_line(step, shape, help_text), run.notify_rejections >= self.max_notify_rejections

    def _dispatch_notify(self, payload: Mapping[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        """主控派活时的留痕载荷：返回 `(问题, 交给 `_do_handoff` 的载荷列表)`。

        两种来源（`draft/39` §6.4 四.1 的裁定；L-05e 之后都不再打回）：1. 模型填了 `notify` ⇒ 用它（`note`
        标成"模型填的 notify"）；2. 没填、或填的形状不能用 ⇒ 框架据派活本身派生（`note` 标成"框架据派活
        派生"），写的是"谁派了谁做什么、参数是什么、为什么"——这些是框架手上已有的事实。

        为什么形状不对也退回派生（L-05e）：旧口径是"填错就打回、那一次派活不发生"，但真机 5269 个
        `agent_step` 里这道闸门一次都没触发（`no_notify` 收场 0 次），而"因为一张表的格式让一次真的要发生的
        派活停下来"正是 #1 的形态。现在：派活照常发生，形状问题落进 `run.notes`，留痕退回派生那一份（"谁是派
        生、谁是执笔"两个标记仍然分得开）。

        2026-10-28：返回值从"一个载荷"改成"一个列表" —— 派生那一支按目标拆条（多目标 ⇒ 每个孩子只收到
        自己那一条）。模型自己写了 `notify` 的那一支：单目标缺省填那个目标；**多目标且没写 `to`**
        不再折成公共频道（`ALL` 已退场），而是退回"按目标派生"（与没填 notify 同一支）——
        框架不替模型选一个广播收件人。
        """
        notify = payload.get("notify")
        targets = self._dispatch_targets(payload)
        if notify is None:
            return "", self._derived_dispatch_notify(payload, targets)
        if not isinstance(notify, Mapping):
            return (notify_shape_problem(notify, address_of=self._address_of),
                    self._derived_dispatch_notify(payload, targets))
        patched = dict(notify)
        if not str(patched.get("to") or "").strip():
            # 单目标：缺省填那个目标（老行为）。多目标：不替模型选收件人 ⇒ 按目标派生。
            if len(targets) != 1:
                return "", self._derived_dispatch_notify(payload, targets)
            patched["to"] = targets[0]
        problem = notify_shape_problem(patched, address_of=self._address_of)
        if problem:
            if _is_all_recipient(str(patched.get("to") or "")):
                # 广播那一档不退回"框架据派活派生"：那会把模型写的"发给所有人"
                # 悄悄改成逐目标留痕，而它该看见的是同一份 `broadcast_retired`
                # 受控拒绝（零落盘）。交给写入口，由 `_broadcast_retired_refusal`
                # 给码 —— 与 final 那条 notify 的拒信同源。
                clean = clean_notify(patched, address_of=self._address_of)
                clean["note"] = "留痕来源：模型填的 notify"
                return "", [clean]
            return problem, self._derived_dispatch_notify(payload, targets)
        from . import manuscripts as MS

        for ref in list(patched.get("refs") or ()):
            why = MS.ref_problem(self.session_root, str(ref))
            if why:
                return (f"notify.refs 里的 {ref!r} 立不住：{why}",
                        self._derived_dispatch_notify(payload, targets))
        clean = clean_notify(patched, address_of=self._address_of)
        clean["note"] = "留痕来源：模型填的 notify"
        return "", [clean]

    def _derived_dispatch_notify(self, payload: Mapping[str, Any],
                                 targets: list[str]) -> list[dict[str, Any]]:
        """没填 `notify` 时，从派活本身派生留痕：一个目标一条（事实是什么就写什么）。

        按目标拆条：每条 `to=<该目标的角色>`、正文只含它自己那一条。单目标照旧一条
        （老行为逐字不变）。模型的这条留痕不是"公共频道通报"——`ALL` 已退场，拆条
        才让"留痕与派活一一对应"（真机 `projects/paper-rewrite-78c` 第 13 步：一条
        `to="ALL"` 把三条派活拼成 6147 字节，三个孩子各读到另外两路的指令）。
        目标自身连角色都解析不出来时，留痕交给主控（`S.CONDUCTOR_ROLE`）——不再
        补一个 `ALL` 缺省。
        """
        items = [t for t in ((payload.get("targets") or ()) if "targets" in payload
                             else [payload]) if isinstance(t, Mapping)]
        why = str(payload.get("why") or "").strip()
        out: list[dict[str, Any]] = []
        for index, item in enumerate(items):
            role = str(item.get("role") or "") or (
                targets[index] if index < len(targets) else "")
            lines = ["## 派了什么活", "",
                     f"- {_dispatch_label(item)}：参数 "
                     f"`{json.dumps(dict(item.get('params') or {}), ensure_ascii=False, default=str)}`"
                     + (f"（instance={item.get('instance')}）" if item.get("instance") else "")]
            if len(items) > 1:
                lines += ["", f"## 这一批一共有 {len(items)} 条", "",
                          "（这是**你这一条**的留痕；同批的其它条各投给各自的目标，"
                          "不在这份里。）"]
            if why:
                lines += ["", "## 为什么派它", why]
            lines += ["", "## 这一行是怎么来的",
                      "模型这一句派活没有填 `notify` 表 ⇒ 框架据派活本身派生（"
                      "谁派了谁做什么、参数、为什么），内容全部取自这一句派活；"
                      "执笔的是本角色自己的秘书（智能体侧只保留『查』，`draft/55` §3.2）。"]
            out.append({"to": role or S.CONDUCTOR_ROLE,
                        "summary": f"派活：{_dispatch_label(item)}",
                        "body": "\n".join(lines) + "\n", "refs": [], "why": why,
                        "note": ("留痕来源：框架据派活派生（模型这一句没填 notify）；"
                                 "执笔=本角色的秘书")})
        if out:
            return out
        # 一个目标都没解析出来时的最后兜底：交给主控留痕（不产生 `ALL`）。
        return [{"to": S.CONDUCTOR_ROLE,
                 "summary": "派活：（没有目标）",
                 "body": "## 派了什么活\n\n（这一句派活一个目标都没解析出来）\n",
                 "refs": [], "why": why,
                 "note": "留痕来源：框架据派活派生（模型这一句没填 notify）"}]

    @staticmethod
    def _dispatch_targets(payload: Mapping[str, Any]) -> list[str]:
        """这一句派活派给了谁（`summon` 一个、`summon_many` 一批）。"""
        if "targets" in payload:
            return [str(t.get("role") or "") for t in payload.get("targets") or []
                    if isinstance(t, Mapping)]
        return [str(payload.get("role") or "")]

    def notify_reading(self, payload: Mapping[str, Any]) -> str:
        """收工那一句的 `notify` 表读得成不成（空串 = 读成了；非空 = 那句话就是读数理由）。

        名字已按主控 2026-10-07 的裁定改掉（`_notify_gate` → `notify_reading`：旧名在说谎 —— 它不打回；本仓
        顶级教训之一是"名字在说一件事、断言在说另一件"）。改名时全树 8 处引用，`tests/test_agent_prompts.py`
        里还有 2 处注释提到旧名，刻意留到那条线收工后再改（已登记在主控记录里）。

        三条判断（顺序就是"先看该不该填，再看填得对不对"）：1. 主控 M 免填（它的 `final` 是给用户的回复，用
        户 2026-10-05 原话："M 向 Agent 派活时一样强制留痕，向用户回复时不搞这种操作"）；2. 没填 / 填错形状
        ⇒ 这一格没有可用读数（形状判据只有一份：`notify_shape_problem`）；3. 填了但 refs 悬空 ⇒ 同一格也没有
        可用读数（`manuscripts.ref_problem` 是写入期同一份判据）。返回空串只有一个含义：读成了、可以照着写手
        稿。
        """
        if self.role == S.CONDUCTOR_ROLE:
            return ""
        notify = payload.get("notify")
        if notify is None:
            return (f"没有 notify 表（`final` 要给一个 notify 对象，字段：{list(NOTIFY_FIELDS)}）"
                    "—— 除主控外每个角色收工都要留一份交接手稿，这是用户点名的强制项")
        problem = notify_shape_problem(notify, address_of=self._address_of)
        if problem:
            return problem
        from . import manuscripts as MS

        for ref in list(notify.get("refs") or []):
            why = MS.ref_problem(self.session_root, str(ref))
            if why:
                return f"notify.refs 里的 {ref!r} 立不住：{why}"
        return ""

    def _param_table(self, shape: str, payload: Mapping[str, Any]) -> str:
        """被参数拒了的那一步：把声明面里的参数表渲染出来（读不到就返回空串，不编）。"""
        from . import capabilities as C

        lines: list[str] = []
        if shape == "tool":
            name = str(payload.get("name") or "")
            spec = None
            try:
                spec = self.registry.get(name) if self.registry is not None else None
            except Exception:  # noqa: BLE001 —— 拿不到工具声明就不给表（不编一张）
                spec = None
            if spec is not None:
                lines.append(f"{name} 的参数表：" + (render_params(spec.params) or "（声明里没有参数）"))
        else:
            targets = ([payload] if shape == "summon"
                       else list(payload.get("targets") or []))
            for t in targets:
                if not isinstance(t, Mapping):
                    continue
                role = str(t.get("role") or "")
                action = str(t.get("action") or "")
                spec = None
                try:
                    spec = next((s for s in C.actions_for(role) if s.action == action), None)
                except Exception:  # noqa: BLE001 —— 同上
                    spec = None
                if spec is not None:
                    lines.append(f"{role}.{action} 的参数表："
                                 + (render_params(spec.params) or "（声明里没有参数）"))
        if not lines:
            return ""
        return ("【参数表】被拒的是参数形状/取值，不是这件事不能做。照下面这张声明表重写一次"
                "（键名与类型都要对；表里没列的键一律不许传）：\n- " + "\n- ".join(lines))

    # ---------------------------------------------------------------- 拆分条目（stepdispatch）
    #
    # 这一组是本文件与 `stepdispatch` 的接缝，只做三件事：解码第 2..N 条原生调用、
    # 落"逐条记录"、把没轮到的条目如实收尾。拆分本身与"多条怎么处理"的判据
    # 全在 `stepdispatch` 里 —— 本文件没有第二支"多条怎么办"。

    def _decode_call_item(self, raw: Mapping[str, Any]) -> tuple[str, Mapping[str, Any],
                                                                str, str, str]:
        """接住层的 `decode` 回调：一条原生调用 ⇒ `(shape, payload, action, problem, detail)`。

        与第 1 条走的是同一套解码（`ToolFace.to_shape` → `_shape_of`），所以
        "第 2 条调用被怎么读"与"第 1 条被怎么读"不可能出现两套判据。
        解码不出来时第 3 个返回值是 `problem`（那一条不执行、如实记成被拒）。
        """
        face = self._face
        if face is None:
            return ("", {}, str(raw.get("name") or ""), "judge_bad_json",
                    "这一趟没有原生工具面 ⇒ 这条调用解码不出来")
        action = str(face.action_name(raw))
        data, problem, detail = face.to_shape(raw)
        if data is None:
            return "", {}, action, problem or "judge_bad_json", str(detail)
        shape, payload, problem = _shape_of(data, roster=self._address_of)
        return str(shape), payload, action, str(problem), ""

    def _own_action_of(self, shape: str, payload: Mapping[str, Any]) -> str:
        """这一步调的是不是"我自己的动作"（`own.<动作>`）：是就返回那个工具名。

        ## 为什么需要这一格（2026-11-02，83 的真机读数）

        `own.<动作>` 是"这一趟自己的动作"包成的工具（`_own_action_tool`）。83 上 B 的
        `t-000219` 在 113 分钟里调了 27 次 `own.run_once`（每次都真的 `processed=1`），
        而逐条账 `agent_step_call` 里「一行都没有」—— 那一处闸只认"一步多条调用"
        （`dispatch.multi`），而这是「一条一条」的。于是读数上只剩"ok=True + 空文本"
        （那些步的 `llm_call.text_len=0`），"它在推进还是原地空转"在逐条账上答不出来。

        ## 两种写法都要认

        模型可以直接喊工具面上的真名 `own.run_once`，也可以喊手册里的短名 `run_once`
        （`_do_tool` 的别名那一格会把它映射到 `own.run_once`）。两种都要落账，所以这里
        一次判完；返回值是「规范名」（`own.<动作>`），读侧据此过滤。
        """
        if str(shape) != "tool":
            return ""
        name = str((payload or {}).get("name") or "")
        if not name:
            return ""
        if name.startswith("own."):
            return name
        known = set(self.registry.names()) if hasattr(self.registry, "names") else set()
        return f"own.{name}" if f"own.{name}" in known else ""

    def _land_step_call(self, item: Any, shape: str, payload: Mapping[str, Any],
                        outcome: Mapping[str, Any], run: "AgentLoop.LoopRun") -> None:
        """落一条 `agent_step_call`：第几条 / 工具名 / ok / 耗时 / usd（逐条可查的落点）。

        键的三态：`not_executed=True` 的那一条 `ok=False` 且带 `reason`（不许折成成功）；
        `usd` 是这一条执行期间的全局花销增量（只读工具是 0.0，召唤一路才可能非零），
        `usd=None` 只在"这一条没执行"时出现（没有花销可算，不是"花了零"）。

        ## 多一格 `own_action`（2026-11-02）

        调的是"我自己的动作"（`own.*`）就带上它的规范名。那一档从今天起也落逐条账
        （见 `_own_action_of` 的理由），而读侧要能把它们与"一步多条拆出来的那几条"
        分开：前者不是拆分，是模型自己做的一件活（83 上 B 的 27 次 `own.run_once`）。
        """
        try:
            stop_reading = str(outcome.get("stop_reading") or "")
            event: dict[str, Any] = {
                # 停机那一条换一个事件名（见 `stepdispatch.STEP_CALL_STOPPED_EVENT`）：
                # 它不是"一次没执行成的调用"，是"停机把这条调用挡在门外"的过程读数。
                # 读数按名字分流，`multi_call_unexecuted` 于是不再把它算成真失败。
                "kind": SD.STEP_CALL_STOPPED_EVENT if stop_reading else SD.STEP_CALL_EVENT,
                "role": self.role,
                "index": int(item.step_index),
                "turn_index": int(item.turn_index),
                "call_index": int(item.call_index),
                "calls": int(item.calls),
                "shape": str(shape),
                "tool": str(outcome.get("action") or SD.action_of(shape, payload)),
                "ok": bool(outcome.get("ok")),
                "outcome": str(outcome.get("line") or ""),
                "not_executed": bool(outcome.get("not_executed")),
                "reason": str(outcome.get("reason") or ""),
                "elapsed_ms": int(outcome.get("elapsed_ms") or 0),
                "usd": outcome.get("usd"),
            }
            own = self._own_action_of(str(shape), payload)
            if own:
                event["own_action"] = own
            if stop_reading:
                event["stop_reading"] = stop_reading
            SS.append(self.session_root, event, sid=self.sid)
        except Exception as exc:  # noqa: BLE001 —— 读数落不成不许带走这一趟
            run.notes.append(f"逐条记录没落成（第 {item.call_index + 1} 条："
                             f"{type(exc).__name__}: {exc}）")

    def _record_undecodable_item(self, item: Any, dispatch: Any, run: "AgentLoop.LoopRun",
                                 step_cache: Mapping[str, Any],
                                 messages: list[dict[str, Any]]) -> None:
        """这一条装不出来（没广告过的函数 / 参数不是 JSON）⇒ 记一条"未执行"，不影响其余。

        为什么不把它算进 `bad_json` 连击：整步的协议是对的（其余条目照常执行），
        坏的只是"这一条调用"。把它算进连击会让"模型多给了一条写错的调用"变成
        "整趟按坏 JSON 收工"，那正是这次要修掉的形态。
        """
        outcome = SD.outcome_of(item.shape, item.payload, {}, executed=False)
        outcome["line"] = ("未执行（解码不出："
                           f"{SD.digest_line(item.detail or item.problem, 60)}）")
        outcome["not_executed"] = True
        outcome["reason"] = "decode"
        outcome["usd"] = None
        if dispatch is not None:
            dispatch.note(item, outcome)
        entry = {"ok": False, "not_executed": True, "reason": "decode",
                 "problem": str(item.problem or "judge_bad_json"),
                 "detail": str(item.detail or ""),
                 "multi_call": (dispatch.provenance(item) if dispatch is not None else {})}
        run.steps.append(LoopStep(int(item.step_index), "invalid", dict(item.payload), entry,
                                  problem=str(item.problem or "judge_bad_json"),
                                  cache=dict(step_cache)))
        SS.append(self.session_root, {
            "kind": "agent_step", "role": self.role,
            "task_id": _step_task_id(self), "index": int(item.step_index),
            "shape": "invalid", "payload": dict(item.payload), "result": dict(entry),
            "prompt_cache": dict(step_cache),
        }, sid=self.sid)
        # 消息序列照 `resume_messages` 对 invalid 步的拼法补上（同一套纠正话术）：
        # 只落事件不落消息，续跑重建出来的那一段就会比当时多两步。
        problem = str(item.problem or "judge_bad_json")
        messages.append(assistant_message(item.step_index, item.payload, name="invalid"))
        messages.append(tool_message(item.step_index,
                                     _invalid_correction(item.step_index, problem,
                                                         str(item.detail or "")),
                                     name="invalid"))
        self._land_step_call(item, item.shape, item.payload, outcome, run)
        run.notes.append(f"第 {item.call_index + 1} 条调用没执行（解码不出）："
                         f"{SD.digest_line(item.detail or item.problem, 120)}")

    def _settle_pending_items(self, dispatch: Any, pending: list[Any], run: "AgentLoop.LoopRun",
                              messages: list[dict[str, Any]]) -> None:
        """把回合里没轮到的条目收尾：照样计步、标"未执行"、理由如实。

        消息序列也要补上同样的两条（assistant + tool）：`resume_messages` 是按
        `agent_step` 事件逐条重建的，这里只落事件不落消息，续跑那一趟就会看到
        比当时多出几步 —— "当时那份"与"重建那份逐条相等"是本仓最强的一条判据。
        """
        try:
            from . import stopctl as _SC

            user_stop = str(run.stop_reason or "") in _SC.USER_STOP_REASONS
        except Exception:  # noqa: BLE001 —— 读不到词表时按"不是停机"保守处理（与改前同）
            user_stop = False
        if str(run.stop_reason or "") == SD.NOT_EXECUTED_BUDGET:
            reason = SD.NOT_EXECUTED_BUDGET
        elif user_stop:
            # ---- 停机档（真机 82 · F-1）：未执行的原因是外面按了停，不是模型没做完。
            # 这一档换一个名字（`cancelled_by_stop`），逐条记录据此落成
            # `STEP_CALL_STOPPED_EVENT`，于是 `errorstats` 不会再把它记成
            # `multi_call_unexecuted`（真失败）。
            reason = SD.NOT_EXECUTED_CANCELLED_BY_STOP
        else:
            reason = SD.NOT_EXECUTED_FINISHED
        for item in list(pending):
            outcome = dispatch.mark_not_executed(item, reason)
            outcome["usd"] = None
            shape = str(item.shape or "invalid")
            entry: dict[str, Any] = {
                "ok": False, "not_executed": True, "reason": str(reason),
                "detail": str(outcome.get("detail") or outcome.get("line") or ""),
                "multi_call": dispatch.provenance(item),
            }
            if item.is_last:
                summary = dispatch.summary()
                entry["warn"] = summary
                entry["multi_call"] = {**dispatch.provenance(item), "summary": summary,
                                       "turn": dispatch.reading()}
            run.steps.append(LoopStep(int(item.step_index), shape, dict(item.payload), entry,
                                      cache={}))
            SS.append(self.session_root, {
                "kind": "agent_step", "role": self.role,
                "task_id": _step_task_id(self), "index": int(item.step_index),
                "shape": shape, "payload": dict(item.payload), "result": dict(entry),
                "prompt_cache": {},
            }, sid=self.sid)
            messages.append(assistant_message(item.step_index, item.payload, name=shape,
                                              content=_spoken_half(item.step_index, item.payload)))
            messages.append(tool_message(item.step_index, _result_half(entry), name=shape))
            self._land_step_call(item, shape, item.payload, outcome, run)

    def _execute(self, shape: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        if shape == "tool":
            return self._do_tool(payload)
        if shape == "summon":
            return self._do_summon(payload)
        if shape == "summon_many":
            return self._do_summon_many(payload)
        if shape == "note":
            return self._do_note(payload)
        if shape == "handoff":
            return self._do_handoff(payload)
        if shape == "ask_user":
            return self._do_ask_user(payload)
        if shape == "retire":
            return self._do_retire(payload)
        if shape == "roster":
            return self._do_roster(payload)
        if shape == "interrupt":
            return self._do_interrupt(payload)
        return self._do_message(payload)

    def _do_interrupt(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """`{"interrupt": {"name": "D1"}}` —— 停某一个子代理当前那一轮（S-H，裁定 14）。

        搬运来源与四条语义见 `Conductor.interrupt_child`；这一层只做三件事：

        1. 指称：只用名册名（与 `retire` 同一条纪律 —— 台账号不是父子之间的指称），
           越界的名字（不在我名下）当面拒绝；
        2. 转发授权：谁有资格停谁由 `Conductor.interrupt_child` 判（精确活着的祖先、
           不许停自己、判不了就拒）—— 这一层不重写第二份授权判据；
        3. 留痕：落一条会话事件（谁停了谁、受理了没有、什么码），因为信号本身是
           "一个目标一份文件"，不落事件的话"父叫停过"在会话记录里看不见。
        """
        name = str(payload.get("name") or "").strip()
        if not name:
            return {"ok": False, "accepted": False, "code": "bad_request",
                    "why": ["要停谁：`name` 是名册名，不能空"]}
        if self.secretary is None or self.conductor is None:
            return {"ok": False, "accepted": False, "code": "no_secretary", "name": name,
                    "why": ["这一趟没有秘书/conductor ⇒ 名册不在手上，停不了"]}
        tid, problem = self.secretary.resolve_down(owner=self.my_task_id, name=name)
        if problem:
            return {"ok": False, "accepted": False, "code": "not_mine", "name": name,
                    "why": [f"{name} 不在我名下的名册里（{problem}）⇒ 越界的不许停"]}
        try:
            got = self.conductor.interrupt_child(parent_task_id=self.my_task_id,
                                                child_task_id=tid, by=self.role)
        except Exception as exc:  # noqa: BLE001 —— 叫停没跑成要如实报（不许当"停过了"）
            got = {"ok": False, "accepted": False, "code": "error", "why":
                   [f"叫停没跑成：{type(exc).__name__}: {exc}"]}
        if not isinstance(got, dict):
            got = {"ok": False, "accepted": False, "code": "bad_reading",
                   "why": ["叫停读数不是对象"]}
        got.setdefault("name", name)
        got["target_task_id"] = str(got.get("target_task_id") or tid)
        try:
            SS.append(self.session_root, {
                "kind": "agent_interrupt", "role": self.role, "name": name,
                "target_task_id": got["target_task_id"],
                "accepted": bool(got.get("accepted")), "code": str(got.get("code") or ""),
                "no_op": bool(got.get("no_op")),
            }, sid=self.sid)
        except Exception as exc:  # noqa: BLE001 —— 事件落不成不许改变受理结果
            got.setdefault("why", [])
            got["why"] = list(got["why"]) + [f"（留痕没落成：{type(exc).__name__}: {exc}）"]
        return got

    def _do_retire(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """`{"retire": {"name": "A1"}}` —— 父说"A1 退役"，判定与执行都在秘书那一侧。

        这一层只做转发与留痕（`draft/92` I-11 的"一处实现"）：三分支的判定在
        `Secretary.retire`，它自己会去读台账、读手稿、写名册/对照表/销号名单。
        没有秘书（裸构造的 `AgentLoop`）⇒ 如实拒绝，不许当"退役成功"。
        """
        name = str(payload.get("name") or "").strip()
        if not name:
            return {"ok": False, "action": "refused", "why": ["要退谁：`name` 是名册名，不能空"]}
        if self.secretary is None:
            return {"ok": False, "action": "refused",
                    "why": ["这一趟没有秘书（裸构造的 AgentLoop）⇒ 名册不在手上，退不了"]}
        try:
            got = self.secretary.retire(owner=self.my_task_id, name=name,
                                        by_task_id=self.my_task_id)
        except Exception as exc:  # noqa: BLE001 —— 退役失败要如实报（不许当"退过了"）
            return {"ok": False, "action": "refused",
                    "why": [f"退役没跑成：{type(exc).__name__}: {exc}"]}
        if not isinstance(got, dict):
            return {"ok": False, "action": "refused", "why": ["退役读数不是对象"]}
        got.setdefault("name", name)
        return got

    def _do_roster(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """`{"roster": {"of": "self"}}` —— 查名册（只读，业主："代理的查自己调用工具看"）。

        `of` 缺省 = 自己名下的名册；给了名册名 ⇒ 先译码（我名下 → 我父名册），再查它的名册
        （退役第②支要的那一步："A1 还在干什么活"）。可见面（`draft/92` I-13）：
        只有这三种目标 —— 我自己的、我名下的子代理的；兄弟的看不见（越界受控拒绝）。
        """
        if self.secretary is None:
            return {"checked": False, "rows": [], "reason": "这一趟没有秘书 ⇒ 名册不在手上"}
        want = str(payload.get("of") or "self").strip()
        # `scope="descendants"`（S-H，裁定 14）：全树（每一行带 `parent`/`depth`）。
        # 缺省仍是"下一层"（老行为逐字不变）；不认的取值当面拒绝 —— 静默折回缺省
        # 会让"我要全树"与"我要下一层"这两个请求得到同一个答案。
        scope = str(payload.get("scope") or "self").strip() or "self"
        if scope not in ("self", "descendants"):
            return {"checked": False, "rows": [], "more": 0, "scope": scope,
                    "reason": f"scope={scope!r} 不认（只有 self / descendants）"}
        if want in ("", "self", "自己"):
            return self.secretary.roster_view(owner=self.my_task_id, scope=scope)
        tid, problem = self.secretary.resolve_down(owner=self.my_task_id, name=want)
        if problem:
            return {"checked": False, "rows": [], "more": 0, "scope": scope,
                    "reason": f"{want} 不在我名下的名册里（{problem}）⇒ 越界的不许查"}
        return self.secretary.roster_view(owner=tid, scope=scope)

    def _in_flight_instances(self) -> dict[tuple[str, str], dict[str, Any]]:
        """这一趟派出去、还没落定的 `(角色, 实例)` ⇒ `{state, task_id, waiting_on}`。

        ## 为什么必须问句柄，不能问台账或名册

        排队项在这两处都没有落点：`task_id` 是 `None`，要等前一波落定才建任务行，
        名册登记也发生在建行之后。真机 `projects/lp-ball-14` 的双开就是从这里漏出去的：
        M 在 01:12:07 重派三个同名实例时，台账上那三个 D 一行都没有（所以任何一个
        "查台账"的判据都会读到"没派过"），唯一记得它们的是这一批的句柄。

        两档分开，不折平：`running`（已派出、有编号）/ `queued`（分波排队，
        `waiting_on` 里列出它前面那一波还在跑的编号 —— 那是"预期何时开"唯一说得准的形态，
        因为耗时不可预测，而"等哪几个落定"是可判定的）。

        空实例标签不收：空串 = 这个角色只有那一个实例，不构成"点名重派"。
        """
        out: dict[tuple[str, str], dict[str, Any]] = {}
        for rec in list(self._child_handles):
            handle = rec.get("handle")
            if handle is None:
                continue
            calls = list(rec.get("calls") or ())
            if str(rec.get("kind")) == "summon_many" and calls:
                settled: dict[int, Any] = {}
                taken = getattr(handle, "settled_by_index", None)
                if callable(taken):
                    settled = dict(taken() or {})
                dispatched: dict[int, str] = {}
                dispatched_fn = getattr(handle, "dispatched", None)
                for row in (list(dispatched_fn() or ()) if callable(dispatched_fn) else []):
                    if not isinstance(row, Mapping):
                        continue
                    try:
                        dispatched[int(row.get("index"))] = str(row.get("task_id") or "")
                    except (TypeError, ValueError):
                        continue
                waiting_on = [tid for k, tid in sorted(dispatched.items())
                              if tid and k not in settled]
                for i, call in enumerate(calls):
                    if i in settled:
                        continue
                    key = (str(getattr(call, "role", "") or ""),
                           str(getattr(call, "instance", "") or ""))
                    if not key[0] or not key[1]:
                        continue
                    out.setdefault(key, {
                        "state": ("running" if dispatched.get(i) else "queued"),
                        "task_id": dispatched.get(i) or "",
                        "waiting_on": list(waiting_on),
                    })
                continue
            role = str(getattr(handle, "role", "") or "")
            instance = str(getattr(handle, "instance", "") or "")
            if not role or not instance:
                continue
            done = getattr(handle, "done", None)
            if callable(done) and done():
                continue
            out.setdefault((role, instance), {
                "state": "running",
                "task_id": str(getattr(handle, "task_id", "") or ""),
                "waiting_on": [],
            })
        return out

    def _instance_name_clash(self, calls: Sequence[Any],
                             named: Sequence[str]) -> list[dict[str, Any]]:
        """这一批里点了"还在飞"的实例名的 target（判据见 `_do_summon_many`）。

        两种形态都算冲突：同一批里同一个 `(角色, 实例)` 出现两次；或者那个名字
        已经被这一趟还没落定的一项占着。
        """
        in_flight = self._in_flight_instances()
        seen: set[tuple[str, str]] = set()
        out: list[dict[str, Any]] = []
        for call, name in zip(calls, named):
            if not name:
                continue
            role = str(getattr(call, "role", "") or "")
            key = (role, name)
            if key in seen:
                out.append({"role": role, "instance": name,
                            "state": "duplicate_in_batch", "task_id": "", "waiting_on": []})
                continue
            seen.add(key)
            got = in_flight.get(key)
            if got:
                out.append({"role": role, "instance": name,
                            "state": str(got.get("state") or ""),
                            "task_id": str(got.get("task_id") or ""),
                            "waiting_on": list(got.get("waiting_on") or ())})
        return out

    def _same_instance_refusal(self, clash: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """把"同名重派"的命中渲染成受控拒（拒信必须点出它现在的状态与何时会开）。"""
        lines: list[str] = []
        for v in clash:
            state = str(v.get("state") or "")
            where = {
                "queued": "还在排队（分波：前一波落定后会自动开跑）",
                "running": "还在跑",
                "duplicate_in_batch": "在这一批里出现了两次（同名实例只能有一个）",
            }.get(state, "还在飞（状态读不出来）")
            tid = str(v.get("task_id") or "")
            waiting = "、".join(str(x) for x in (v.get("waiting_on") or ()) if str(x))
            when = (f"；等 {waiting} 落定后自动开跑" if (state == "queued" and waiting) else "")
            lines.append(f"- {v.get('role') or '?'} 的实例 {v.get('instance') or '?'}：{where}"
                         + (f"（编号 {tid}）" if tid else "") + when)
        detail = (
            "这一批没有出去：有 target 点了一个还在飞（排队或运行中）的实例名。"
            "它不是没落地，是还没轮到 —— 排队的那一个会在前一波落定后自己开跑。\n"
            + "\n".join(lines) + "\n"
            "改法：① 要它把这一件活做完 ⇒ 不要重派，等它回来（结局会在返场时投给你，"
            "排队的那一个不需要第二次派活）；② 要另起一件新活 ⇒ 换一个新的 instance 标签。"
        )
        return {"summoned": [], "count": 0, "ok": False,
                "outcome": "refused",
                "refused": "dispatch_names_an_active_instance",
                "refusal_reason": "invalid_params",
                "error": detail, "detail": detail, "executed": False,
                "violations": [dict(v) for v in clash]}

    def _do_summon_many(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """一次派一批活（并发）：走 `Conductor.run_plan`，按写集分波、同波并发。

        与 `_do_summon` 的区别只有两处，都是有意的：

        - 一次一批：`targets` 是数组，结果按输入顺序回来（长度恒等于输入长度）；
        - 同角色的多个实例要自己给 `instance`：不给时框架按 `summon_many`
          工具那条同一套规则自动补 `<角色>#N`（同角色在一批里出现多次时）——
          "并发几个 B"不该依赖模型记得写那个标签。

        三态纪律照旧：每一项都有自己的 `status`/`outcome`/`refusal_reason`；
        `waves` / `concurrent_peak` 是"到底并发了没有"的读数（不是墙钟）。
        """
        targets = payload.get("targets") or []
        if self.conductor is None:
            return {"summoned": [], "ok": False, "error": "本次运行没有接线主控（summon_many 不可用）"}
        _cancel_err = self._cancel_dispatch_error(self._summon_owner())
        if _cancel_err:
            return {"summoned": [], "ok": False, "error": _cancel_err}
        from . import scheduler as SC

        c = self.conductor
        # 父的绝对编号（2026-10-20）：整批共用这一格；空 ⇒ 受控拒绝（同 `_do_summon`）。
        owner = self._summon_owner()
        if not owner:
            got = self._no_owner_refusal("把这一批活派出去：")
            return {**got, "summoned": [], "count": 0}
        auto: dict[str, list[str]] = {}
        counted: dict[str, int] = {}
        for t in targets:
            if not str(t.get("instance") or ""):
                counted[str(t.get("role"))] = counted.get(str(t.get("role")), 0) + 1
        for role, n in counted.items():
            if n > 1:
                auto[role] = [f"{role}#{k}" for k in range(1, n + 1)]
        used: dict[str, int] = {}
        calls = []
        #: 每个 target 的 `brief` / `task`（与 `calls` 同序）—— 登记时逐项取自己的那两句。
        #: 2026-10-20 业主裁定（「简介没写，则秘书帮忙写」）：`brief` 只原样传下去，
        #: 代写这件事在秘书那一侧做（`roster_add(task=…)` 内部派生 + 留痕
        #: `brief_source="secretary"`）—— 这里刻意不写 `brief or task`（那是"任务原文顶替"，
        #: 业主选的是"秘书写"）。
        briefs: list[str] = []
        tasks: list[str] = []
        blank: list[str] = []
        #: 每个 target 显式点名的实例标签（与 `calls` 同序；空串 = 没点名）。
        #: 只收显式那一格：`<角色>#N` 是这一批里的占位编号、跨批会重用 —— 拿它判
        #: 「同名重派」会把两批互不相干的新活拦下来。
        named: list[str] = []
        for t in targets:
            instance = str(t.get("instance") or "")
            if not instance and str(t.get("role")) in auto:
                used[str(t["role"])] = used.get(str(t["role"]), 0) + 1
                instance = auto[str(t["role"])][used[str(t["role"])] - 1]
            # 2026-10-16（S2「M 只派活」）：每个 target 与 `summon` 同一套语义 ——
            # 不点动作（`action` 空）= 派一件活给它，由它自己选动作；
            # 此时 `task` 必填（否则接活的人不知道自己该干什么）。与 `_do_summon` 同款。
            # 2026-10-16（口径 S2 最终形态）：每个 target 的动作一律当空（父代理不填动作）。
            t_action = ""
            t_params = dict(t.get("params") or {})
            t_task = str(t.get("task") or "")
            # 2026-10-16（口径 S2）：`task` 一律必填（与 `_do_summon` 同款）。
            if not t_task.strip():
                blank.append(str(t.get("role")))
                continue
            if not t_action:
                t_params["task"] = t_task
            named.append(str(t.get("instance") or ""))
            calls.append(SC.TaskCall(role=str(t.get("role")), action=t_action,
                                     params=t_params, by=self.role,
                                     parent_task_id=owner,
                                     input_key=(str(t.get("input_key") or "")
                                                or _summon_key(t_action, t_params)),
                                     instance=instance,
                                     # 名册那两格随这一项走（`scheduler` 逐个调 `summon`
                                     # 时原样转交）—— 登记在 `summon` 的 [5b]，而 brief
                                     # 只活在这个载荷里（`tasks` 行没有这两格）。
                                     roster={"brief": str(t.get("brief") or ""),
                                             "task": t_task,
                                             "name": str(t.get("name") or ""),
                                             "reuse": str(t.get("reuse") or "")}))
            briefs.append(str(t.get("brief") or ""))
            tasks.append(t_task)
        if blank:
            return {"summoned": [], "ok": False, "count": 0,
                    "error": ("这批里有 target 没写清活（role="
                              + "、".join(blank) + "）：`task` 必填")}
        # ---- 同名实例不许二次派活（WAVEFIX，2026-11-21）
        #
        # 现场（`projects/lp-ball-14`）：step 2 一次派 4 个，A 与三个 D 的写集在
        # `search_requests` 相交 ⇒ 三个 D 排队 44 分钟；M 在 01:12:07 把「排队」
        # 读成「没落地」，用同一批 instance 名（2d / 3d / lit-bridge）又派了一遍 ——
        # 排队波在 01:31:26 自动开跑 ⇒ 同名实例双开（重叠 33s / 113s / 271s），
        # 重复花 $0.1350、experiments 10/22 被 voided。
        # 排队项在这之前没有任何结构性拦截：它没有 task 行（task_id=null），
        # 名册登记也要等建行之后 ⇒ 唯一知道「它还在排队」的地方是这一批的句柄。
        clash = self._instance_name_clash(calls, named)
        if clash:
            return self._same_instance_refusal(clash)
        # 父是谁要挂到上下文里（`run_plan` 的队列认领那一步从这里读）—— 不走形参，
        # 见 `conductor.consuming_as` 的理由（一批判据的替身函数不接受新形参）。
        from .conductor import consuming_as

        # 要不要走可抢占那一档：`run_plan` 收不收 `preemptible` 这个开关。
        # 为什么要探一下签名的本事：一批判据用 `run_plan` 的替身（它们只认
        # `(calls, token=None)`），硬传一个多余的关键字会变成 TypeError ——
        # 那种红与"可抢占坏了"长得一样，会把真问题淹掉。替身/旧实现 ⇒ 走它们
        # 自己那一套（返回列表，本来就是"全部跑完"的语义）。
        preemptible = (bool(PREEMPTIBLE_DISPATCH)
                       and not _patched_on_instance(c, "run_plan")
                       and _takes_kwarg(c.run_plan, "preemptible"))
        with consuming_as(owner):
            if preemptible:
                batch = c.run_plan(calls, token=self.token, preemptible=True)
            else:
                batch = c.run_plan(calls, token=self.token)
        # ---- 可抢占（D-64）：只在本步里等 `child_step_wait_sec` 秒
        #
        # 改前这里拿到的是一个已经全部跑完的列表 —— 于是父代理在等孩子期间零回合
        # （真机 sylow3 的 M 卡了 92 分钟）。现在 `run_plan` 给的是句柄：
        # 秒级能回来的那些照旧写进这一步的 `results`（"汇报 = 返回值"那条契约不动），
        # 还没回来的转成"已派出 / 还在跑" + 一条返场挂账，结果下一次返场投过来。
        by_index: dict[int, Any] = {}
        dispatched: dict[int, str] = {}
        preempted = False
        if isinstance(batch, list):            # 替身 / 旧实现：已经是终局
            for i, r in enumerate(batch):
                by_index[i] = r
        else:
            rec = self._register_child_handle(batch, kind="summon_many", calls=calls)
            # 等"全部落定"或"有时钟唤醒到点"，最多 `child_step_wait_sec`。
            # 走 `_wait_for_children` 而不是 `batch.wait_all`：一条 180 秒的等待
            # 不许压住 D-53 的监控回合（唤醒一到就返场）。
            self._wait_for_children(timeout=float(self.child_step_wait_sec))
            settled_all = bool(batch.done()
                               if callable(getattr(batch, "done", None)) else False)
            taken = getattr(batch, "settled_by_index", None)
            if callable(taken):
                by_index.update(taken())
            for row in batch.dispatched() or ():
                dispatched[int(row.get("index"))] = str(row.get("task_id") or "")
            if settled_all:
                self._forget_child_handle(rec)
            else:
                preempted = True
        probe = getattr(c, "_last_probe", None)
        waves = [len(w) for w in P.waves_of(calls,
                                            limit=getattr(c.policy, "max_concurrency", None))]
        items = []
        for i, call in enumerate(calls):
            r = by_index.get(i)
            if r is None:
                # 还没回来：这一项不是「被拒了」，也不是「失败了」。两档要分开：
                #   · 已经有 `task_id` ⇒ 它在跑（`running`）；
                #   · 还没有编号 ⇒ 它还在排队（分波：前一波没落定，这一波不许开跑）。
                # 折成一档会让「3 个在跑」与「1 个在跑、2 个排队」读成同一件事。
                tid = dispatched.get(i) or ""
                if tid:
                    items.append({"role": call.role, "action": call.action,
                                  "instance": call.instance,
                                  "task_id": tid,
                                  "status": "running", "outcome": None,
                                  "refusal_reason": None,
                                  "detail": ("还在跑：本步先不等（可抢占）；它回来之后"
                                             "结局会在下一次返场时投给你"
                                             "（不要重派：同名实例的二次派活会被受控拒）")})
                    continue
                # 排队项：除了"还没派出去"，还要交出"它前面挡着谁、什么时候会开"
                # （WAVEFIX 的 ③）。改前这里只有一句"会在前一波落定后被派出去"，
                # M 读成"没落地"就去重派了 —— 而那时排队项连 task 行都没有，
                # 任何一个只查台账的判据都会同意它"没派过"。
                waiting = [str(t) for k, t in sorted(dispatched.items())
                           if t and k not in by_index]
                expected = (f"等 {'、'.join(waiting)} 落定后自动开跑" if waiting
                            else "前一波落定后自动开跑")
                items.append({"role": call.role, "action": call.action,
                              "instance": call.instance,
                              "task_id": None,
                              "status": "pending", "outcome": None,
                              "refusal_reason": None,
                              "queued": True,
                              "queued_behind": waiting,
                              "expected_start": expected,
                              "detail": ("还在排队（分波：前一波还没落定）⇒ 还没派出去；"
                                         f"{expected}。它不是没落地，不要重派"
                                         "（同名实例的二次派活会被受控拒），"
                                         "结局会在返场时投给你")})
                continue
            items.append({"role": call.role, "action": call.action, "instance": call.instance,
                          "task_id": r.task_id, "status": r.status, "outcome": r.outcome,
                          # 批量那一路的窗口：常量真身在 `policy.SUMMON_MANY_DETAIL_CHARS`
                          # （与单条拒信的 `REFUSAL_HEAD_CHARS` 刻意分开，`R-BE4`）。
                          "refusal_reason": r.refusal_reason,
                          "detail": _clip(r.detail, P.SUMMON_MANY_DETAIL_CHARS)})
        # 一趟数完（原先 `summoned` 与四格计数各扫一遍 `items`）：前六键的顺序即
        # `out` 的前六键；`outcome` 与 `status` 是两根轴，各判各的，谁也不替谁作答。
        out: dict[str, Any] = {
            **_summon_batch_counts(items),
            "waves": waves, "concurrent_peak": int(getattr(probe, "peak", 0) or 0),
            "results": items,
            "ok": True,
        }
        if preempted:
            # 三件事一起说，缺一件都会让读的人把"还在跑"读成别的：
            # ① 哪几项已经派出去了（编号）；② 哪几项还在跑；③ 结果去哪拿。
            out["preempted"] = True
            out["dispatched"] = [i["task_id"] for i in items if i.get("task_id")]
            out["running"] = [i["task_id"] for i in items
                              if i["status"] == "running" and i.get("task_id")]
            queued_items = [i for i in items if i.get("queued")]
            if queued_items:
                # 排队项单独一格（WAVEFIX 的 ③）：`status=pending` + `queued=true`
                # 说的是"还没轮到"，不是"没落地、要重派"。`expected_start` 给的是
                # "等哪几个编号落定"——耗时不可预测，这个条件是可判定的。
                out["queued"] = [{"role": i["role"], "instance": i["instance"],
                                  "queued_behind": list(i.get("queued_behind") or ()),
                                  "expected_start": str(i.get("expected_start") or "")}
                                 for i in queued_items]
            out["how_to_get_the_rest"] = (
                "这一批还没跑完，所以 `results` 里状态为 running 的那几项还没有结局。"
                "它们回来之后，框架会在你下一次被问之前以【子代理返场】投给你"
                "（不必再派一次，也不要因为 status=running 就重试）。"
                "`queued=true` 的那几项是分波排队（还没轮到，不是没落地）：它们会在"
                "`expected_start` 说的那一波落定后自动开跑，同样不要重派 —— "
                "用同名 instance 再派一次会被受控拒（`dispatch_names_an_active_instance`）。"
                "在那之前你仍拿得到回合：可以 watch 全树、guide 给指导、补派新活；"
                "收工（final）会被拒到它们回齐。")
        # ---- 名册登记：读数在这里，写字不在这里（2026-10-21 收口）
        #
        # 唯一的登记点是 `Conductor.summon` 的第 [5b] 步（子行落盘之后、子代理跑起来
        # 之前）。这条路（`run_plan` → `scheduler` → `summon`）改前一个登记点都没有：
        # 生产读数批量步 1006 次、派出 2822 个子代理，名册只登记 413 个；真机
        # `projects/p3-verify` 也是这条路（M 第 9 步的原生工具 `conductor.summon_many`），
        # 名册 0 行。现在每一项目标自己带着 `roster`（`brief` / `task`）交给 `summon`，
        # 这一层只把结果里的读数汇总回返回值：
        #   · `roster_names`：登记上了的那些（顺序与 targets 一致）；
        #   · `roster_problems`：没登记的逐项理由（没秘书 / 秘书拒收 / 没有父编号…）。
        # 老键一字节不动：两格只在有值时才加（"一个都没登记"与"都登记了"分得开）。
        # 一项登记失败不带走整批（`ok` 照旧）—— 这是本文件与秘书两侧共同的口径。
        self._bind_roster_sink()
        names: list[str] = []
        problems: list[str] = []
        for i, call in enumerate(calls):
            r = by_index.get(i)
            if r is None:
                # 还没回来 ⇒ 名册读数也还没回来（登记本身发生在派活的第 [5b] 步，
                # 也就是已经发生了；这里缺的是"登记成了没有"那个读数）。
                continue
            got_name, got_problem = self._roster_reading(
                r, owner=str(self.my_task_id or ""), role=str(call.role),
                task_id=str(getattr(r, "task_id", "") or ""),
                brief=briefs[i] if i < len(briefs) else "",
                task=tasks[i] if i < len(tasks) else "",
                name=str((targets[i] or {}).get("name") or "") if i < len(targets) else "",
                reuse=str((targets[i] or {}).get("reuse") or "") if i < len(targets) else "")
            if got_name:
                names.append(got_name)
            if got_problem:
                problems.append(f"{call.role}：{got_problem}")
        if names:
            out["roster_names"] = names
        if problems:
            out["roster_problems"] = problems
        # 批量里的越权也要有出路（与 `_do_summon` 同一条纪律）：一次汇总成一条
        # 代唤申请，而不是每一项发一条（那会把主控的收件箱灌满，让信号贬值）。
        need = [i for i in items if self._needs_relay(str(i["role"]), str(i["refusal_reason"] or ""))]
        if need:
            want = "、".join(sorted({f"{i['role']}.{i['action']}" for i in need}))
            first = need[0]
            out["relay_requested"] = self._request_relay(
                str(first["role"]), str(first["action"]), {},
                f"{first['refusal_reason']}（批量共 {len(need)} 项）",
                f"这一批里 {len(need)} 项派不出去：{want}；明细见 results")
        return out

    def _do_summon_many_tool(self, args: Mapping[str, Any]) -> dict[str, Any]:
        """工具面 `conductor.summon_many` 的循环内执行体（与形状面共用一个）。

        ## 它存在的理由（2026-11-02）

        可抢占要的是"句柄进本循环的挂账 + 下一次返场把结果投给模型"，而工具体只有
        `conductor`、拿不到 loop。所以工具面那一件在循环里被分派到这里，与
        `_do_summon_many` 「共用一个执行体」（不是第二份实现）：`targets` 的翻译与校验
        也只有一处（`tools.conductor_tools.summon_many_payload`）。

        ## 返回形状：只加不减

        外层是工具结果的形状（`{"tool","ok","data","error","meta"}`，与 `_do_tool`
        对别的工具产出的一致）；`data` 里两套键并存：

        - 工具 `returns=` 声明的那几格（`count` / `max_wave` / `elapsed_sec` / `why` /
          `results` …）—— 老调用方与 `test_tools_branch_key_sets` 读的键一个不少；
        - 形状面那几格（`summoned` / `running_count` / `preempted` / `dispatched` /
          `running` / `how_to_get_the_rest` …）—— 可抢占那一档的读数。

        参数错与"工具层受控拒绝"同形：一个 `ok=False` 的失败结果（不是抛出去打断循环）。
        """
        from .tools.conductor_tools import summon_many_payload

        why = str(args.get("why") or "")
        try:
            payload = summon_many_payload(list(args.get("targets") or []), why)
        except Exception as exc:  # noqa: BLE001 —— 受控拒绝回给模型，不打断循环
            return {"tool": "conductor.summon_many", "ok": False, "data": {},
                    "error": str(exc), "meta": {}}
        t0 = time.monotonic()
        data = self._do_summon_many(payload)
        waves = list(data.get("waves") or [])
        # `setdefault`：形状路径那一份（以及将来可能加的同名读数）优先，这里只补
        # 工具 `returns=` 声明过、而形状路径不产的那三格。
        data.setdefault("max_wave", max(waves) if waves else 0)
        data.setdefault("elapsed_sec", round(time.monotonic() - t0, 3))
        data.setdefault("why", why)
        return {"tool": "conductor.summon_many", "ok": bool(data.get("ok")),
                "data": data, "error": str(data.get("error") or ""), "meta": {}}

    def _top_level_own_action_refusal(self, raw: str) -> dict[str, Any] | None:
        """顶层叫本角色的角色级动作（`own.<动作>` 这一类）⇒ 受控拒 + 正路。

        ## 为什么需要这一格（2026-12-09，真机读数在 `temp/paper-fix/REPORT.md` §4）

        `own.*` 只注入给"被 M 派活的子代理"（`_registry_with_own_action`，R105 的设计：
        那一趟被派的活才包成 `own.<动作>`）。顶层 `run-agent G` 用的是装配注册表
        （`cli._exec_role` 把 `wiring["registry"]` 交给 `run_role`），没有注入点 ⇒ 顶层 G
        照手册喊 `G.revise` 只会拿 `unknown_tool`，而 `unknown_tool` 的并列候选还会把它
        往 `ledger.resolve` 一类无关工具上引。这一格不改工具面，只把那条"名字不存在"
        换成一条带出口的受控拒：走 M 派活，子 G 拿到 `own.revise`。

        ## 为什么不能读 `depth` 判顶层

        `run_role` 给非 M 角色的顶层循环 `depth=2`（`start_depth = 1 if role == M else 2`，
        让"被召唤的深度"从 2 起算）⇒ `depth == 2` 既可能是顶层 G，也可能是 M 派下来的
        子 G。父号与自己的号相等才是"这一趟没有父"（`_resolve_parent` 顶层那一支返回
        `(my_task_id, M)`；子代理返回父的号）。子代理那一侧本来就把动作注入了注册表，
        `own.revise` 在 `known` 里 ⇒ 根本走不到这里；这里再挡一道，是为了让"子代理误写
        `G.revise`"时不会被当成顶层出口。

        父号相等还要再分一层：老台账行 / 直调夹具可能没写 `parent_task_id`，只看父号会
        把"被召唤的那一趟"误判成顶层，连子代理的正路一起拒掉。`summoned_by` 在这一档
        分得开 —— `run_role` 给非 M 顶层传空串，`LlmBackend.call` 传台账行的 `called_by`；
        M 自己的顶层不在本表射程里（`_KNOWN_UNMATCHED_ACTIONS` 没有 `M.*`），不另判。

        ## 三态

        不是顶层 / 名字认不出本角色动作 / 该动作不在 `_KNOWN_UNMATCHED_ACTIONS` 里 ⇒
        `None`（照旧按 `unknown_tool` 拒）。只有三样都成立才返回受控拒。
        """
        if str(self.parent_task_id or "") != str(self.my_task_id or ""):
            return None
        # 被召唤的那一趟（`summoned_by` 非空、角色不是 M）不是顶层：哪怕台账行漏写了
        # `parent_task_id`，也不许把它的 `own.*` 拒掉。
        if str(getattr(self, "summoned_by", "") or "") and str(self.role) != S.CONDUCTOR_ROLE:
            return None
        action = role_action_name_of(raw, self.role)
        if not action:
            return None
        text = C.own_action_exit(self.role, action)
        if not text:
            return None
        canonical = f"{self.role}.{action}"
        return {"tool": canonical, "ok": False, "error": text,
                "kind": C.TOP_LEVEL_ACTION_REFUSAL_KIND,
                "meta": {"kind": C.TOP_LEVEL_ACTION_REFUSAL_KIND,
                         "action": canonical, "requested_as": str(raw or ""),
                         "how_to_fix": text}}

    def _prepare_tool_call(
        self, payload: Mapping[str, Any], known: set[str]
    ) -> tuple[str, dict[str, Any], str, dict[str, Any], dict[str, Any] | None]:
        """执行前的三件：别名解析 → 信封拆封 → 分发器保留名受控拒。

        为什么这三件住在一起：它们读的是同一份"模型写下的调用"（`payload`），
        产出的是同一样东西 —— 交给注册表的 `(name, args)`。改前它们摊在 `_do_tool`
        的开头 60 余行里（`_do_tool` 因此越过 200 行软线）；拆出来只搬不改，逐字节
        等价由 `temp/split3/` 的同一探针两轮读数钉住。

        返回 `(name, args, aliased_from, unwrap_reading, refusal)`：

        - `refusal` 非 `None` ⇒ 调用方原样（再盖拆封读数）返回它，注册表一次都不碰；
        - `unwrap_reading` 只在真拆了信封时非空，调用方用 `_land_unwrapped` 盖上去。

        三态：别名解析不出（`name` 仍是模型写下的原名）与"映到了别的名字"分得开
        （`aliased_from` 只在后者非空）；拆封的射程与拒信的形状由判据本体
        `unwrap_call_envelope` / `dispatch_arg_refusal` 定，这里只负责接线。
        """
        raw = str(payload.get("name"))
        name, aliased_from = raw, ""
        face = getattr(self, "_face", None)
        if raw not in known and face is not None:
            target = face.names.get(raw, "")
            if target.startswith("tool:"):
                real = target.split(":", 1)[1]
                if real in known:
                    name, aliased_from = real, raw
        # ---- 自己的动作按短名叫我（2026-10-19 晚，`projects/mp2` 第 94 行）
        #
        # 真机形态：B 手册里的动作名就是 `register_statement`（`specs/b.py` 的动作表），
        # 而工具面上那一件叫 `own.register_statement`（本仓工具名必须带点）。
        # 于是模型照手册喊短名 ⇒ `unknown_tool`，改走 `table.create` 手写表。
        # 这一格只把短名映到 `own.<短名>`，而那个名字必须已经在这一趟的注册表里
        # （注入按角色/按面发生）⇒ 它不打开任何权限：能映到的工具本来就能调。
        # 认账不静默：`aliased_from` 随结果回给模型，读数上看得见谁在用短名。
        if name not in known and f"own.{raw}" in known:
            name, aliased_from = f"own.{raw}", raw
        # ---- 拿不到 `own.<短名>` 时，映到这一面里「同一动作」的真工具（2026-11-28）----
        #
        # 审计 `temp/audit-ghv/REPORT.md` §4.1 冲突 ②：H 的动作 `review` /
        # `review_report` 声明成 `write_local` ⇒ 它们的 `own.*` 被只读面剥掉，
        # 而真实现一直在面上（`review.review_document` / `review.report`，真机
        # 43 / 64 次）。改前这一格只映 `own.<短名>` ⇒ 短名一律 `unknown_tool`，
        # 真机 30 次失败里 13 次是这两个短名。
        #
        # 判据（正/反真空）在 `tests/test_v_cited_surface_and_grade.py` 的 g / h：
        # 摘掉这张映射，同一条短名调用必须退回 `unknown_tool`。
        if name not in known:
            mapped = short_name_tool_target(raw, known)
            if mapped and mapped != name:
                # 顶层叫本角色动作时，动作名优先于"短名 ⇒ 同后缀工具"：B 的裸 run 与
                # ocr.run 共享最后一段，先走别名会把 B.run 派成一次 OCR，而不是给
                # "走 M 派活"的受控拒。只拦顶层（且这条动作有出口）；子代理那一侧的
                # own.* 已经在注册表里，走不到这一格。
                if name == str(raw):
                    exit_refusal = self._top_level_own_action_refusal(raw)
                    if exit_refusal is not None:
                        return name, dict(payload.get("args") or {}), aliased_from, "", exit_refusal
                name, aliased_from = mapped, raw
        args = dict(payload.get("args") or {})
        # ---- 整个调用信封被多包一层 ⇒ 拆封执行（ENVELOPE，2026-12-02）
        #
        # 判据本体 `unwrap_call_envelope`；为什么是拆封而不是拒信，逐字写在它的 docstring。
        # 位置必须在 `dispatch_arg_refusal` 之前：拆完还带 `name` 的那种（内层写的是**另一件**
        # 工具名）才轮到拒 —— 于是"包错"与"多包一层"在读数上分得开。
        args, unwrap_reading = unwrap_call_envelope(name, raw, args)
        # ---- 顶层叫本角色的角色级动作（`G.revise` / `revise` / `own.revise`）：
        #      受控拒 + 走 M 派活（GAP-GREVISE，2026-12-09）。不改工具面：动作仍然
        #      不广告、不注册；只是不把"名字不认识"当成唯一答复。`name == raw` 才判：
        #      别名已经映到真工具的调用（`review` ⇒ `review.review_document`）不在这里拒。
        if name not in known and name == str(raw):
            exit_refusal = self._top_level_own_action_refusal(raw)
            if exit_refusal is not None:
                return name, args, aliased_from, unwrap_reading, exit_refusal
        # ---- 信封被多包一层 / 用了分发器的保留形参名 ⇒ 受控拒
        #      （R10FIX-D3 + FIXSUMMON；判据本体 `dispatch_arg_refusal`）
        # 传工具自己的声明面进去：`role` 的"正路"要按真正的角色参数名指
        # （`conductor.summon` ⇒ `target_role`、`conductor.role_spec` ⇒ `role_name`）。
        try:
            _tool_props = dict((self.registry.get(name).params or {}).get("properties") or {})
        except Exception:  # noqa: BLE001 —— 拿不到声明面就按"没有角色参数"判（fail-closed）
            _tool_props = {}
        reserved = dispatch_arg_refusal(name, args, params=_tool_props)
        if reserved:
            refusal = {"tool": name, "ok": False, "error": reserved["reason"],
                       "kind": reserved["kind"],
                       "meta": {"kind": reserved["kind"],
                                "how_to_fix": reserved["how_to_fix"]},
                       **({"aliased_from": aliased_from} if aliased_from else {})}
            return name, args, aliased_from, unwrap_reading, refusal
        return name, args, aliased_from, unwrap_reading, None

    def _do_tool(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """执行一步工具调用。

        `draft/37` §52 的真机读数（第四趟）：本岗同时开着原生工具面（`tools` 里有 `fs_list` 这样的函数名 ——
        带点的真名 `fs.list` 不符合 function name 的字符集，广告时被归一化成下划线），而模型仍按文本协议回了
        一行 JSON、把广告名 `fs_list` 写进 `tool` 字段 ⇒ 执行层报 `unknown_tool`，29 步全白花。

        这不是模型的错：它看到的两个名字都是我们给的。所以这一层逐次把广告名映回真名，并在结果里留一句
        `aliased_from` —— 认账，但不静默：谁在用别名、用了几次，读数上看得见。
        """
        known = set(self.registry.names()) if hasattr(self.registry, "names") else set()
        name, args, aliased_from, unwrap_reading, refusal = self._prepare_tool_call(
            payload, known)

        def _land_unwrapped(out: dict[str, Any]) -> dict[str, Any]:
            """给这一笔结果盖拆封读数（只在真拆了时多那一格，读数里已经带 `unwrapped`）。"""
            return {**out, **unwrap_reading} if unwrap_reading else out

        if refusal is not None:
            return _land_unwrapped(refusal)
        # ---- 读写面（S1n-b，业主 T23）：子代理只能读写父切割给它的面。
        #
        # 判据在这一层（不是工具层）：`self.surface` 是这一趟的面（绝对路径），
        # 由 `LlmBackend.call` 从父的名册里读出来传进来；没设 ⇒ 今天的行为一个字节不变。
        # 拦的是 `fs.*` 的路径参数：一切都 `resolve()` 之后判"在不在面内"
        # （与 `fs_tools._resolve` 同一条判据：不比字符串里的 `..`，只比解析结果）。
        refusal = self._surface_refusal(name, args)
        if refusal:
            out = {"tool": name, "ok": False, "error": refusal,
                   "meta": {"surface": str(self.surface)}}
            if aliased_from:
                out["aliased_from"] = aliased_from
            return _land_unwrapped(out)
        # ---- 同一件事的第二条入口（2026-11-02，83 的 113 分钟）
        #
        # `conductor.summon_many` 有两件"外壳"：工具面这一件与形状面的 `_do_summon_many`。
        # 改前工具这一件走 `run_plan()` 的「阻塞档」（`handle.results()` → `wait_all()`，
        # 无 timeout、不看停机开关、句柄不进本循环的挂账）—— 83 上 M 在这一次工具调用里
        # 零回合 6 778 秒（04:51:18 → 06:44:19），顶趟行一直 `running`，直到人工写
        # `.agentflow-stop` 才落 done/no_result。可抢占要的是"本循环的挂账 + 返场投递"，
        # 而工具体只有 conductor、拿不到 loop ⇒ 这一层把两条入口并到同一个执行体上，
        # 于是两条路只剩「抢不抢」一个差别（反真空判据把 `PREEMPTIBLE_DISPATCH`
        # 打桩成 False ⇒ 退回阻塞形态）。
        if name == "conductor.summon_many":
            out = self._do_summon_many_tool(args)
            if aliased_from:
                out["aliased_from"] = aliased_from
            return _land_unwrapped(out)
        tscope: Any = None
        try:
            # S6-b：工具调用也带上"我是谁"（`conductor.guide` / `conductor.escalate` /
            # `trace.children` 的收件人/身份都靠这一格）。用 `calling_as`
            # 而不是给 conductor 塞属性：同一角色的两个并发实例共享对象。
            from .conductor import calling_as

            # ---- S-E（裁定 13甲 / 12-D / 12-G）：逐工具超时只在这一层装钟。
            #
            # 为什么不改 `tools/base.py`（禁改区）：截止是协作式的 ContextVar
            # （`tool_timeout` 模块），处理函数在检查点调 `raise_if_timed_out()`；
            # 循环在调 `registry.call` 前后设/清。没声明限时的工具一个字节都不变。
            from . import tool_timeout as TT

            tscope = TT.tool_deadline(name)
            with tscope:
                # 2026-10-19（业主裁定「父子天然双向」）：除了"我是谁"，还把这一趟的
                # 召唤者与会话身份挂上 —— `conductor.escalate` 要把需求写进父的收件箱，
                # 而父是 `run()` 开头由 `_resolve_parent(...)` 解析出来的那一个
                # （不是工具自己猜的、也不要求在 `edges` 里登记）。
                # 会话身份同样必须现挂：按缺省会话写会把上报丢进一个父不会读的文件。
                with calling_as(str(self.my_task_id or ""), self.role,
                                instance=str(self.instance or ""),
                                parent_task_id=str(self.parent_task_id or ""),
                                parent_role=str(self.parent_role or ""),
                                session_root=str(self.session_root or ""),
                                sid=str(self.sid or "")):
                    res = self.registry.call(name, role=self.role, **args)
        except Exception as exc:  # 工具层抛错也要变成"模型看得见的结果"
            self._note_tool_deadline(tscope)
            out = {"tool": name, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                   **({"aliased_from": aliased_from} if aliased_from else {})}
            return _land_unwrapped(out)
        # 超时的两半分开报（裁定 12-E）：结果逐字节相同（耗时只在侧信道），
        # 而"工具到底停住没有"落一条会话事件（`observed` / `deadline_passed_unobserved`）。
        self._note_tool_deadline(tscope)
        if tscope.observed_timed_out:
            run = tscope.run
            assert run is not None      # observed_timed_out 只在装了钟时为真
            out = TT.timeout_result(name, run.code, run.timeout_ms)
            if aliased_from:
                out["aliased_from"] = aliased_from
            return _land_unwrapped(out)
        out = {"tool": name, "ok": bool(res.ok), "data": res.data,
               "error": res.error or "", "meta": dict(res.meta or {})}
        if aliased_from:
            out["aliased_from"] = aliased_from
        # ---- B 的入库口：档位读数由动作层给，这一层只把它放到模型看得见的那一格 ----
        #
        # 判档已经搬进 B 的收录动作（`agent_b.register_statement._register_statement_impl`
        # 在写台账之前判、拿到 `stmt_id` + `path_group` 之后落）——2026-11-15 业主裁定：
        # 「评价非平凡性需在将手稿录入台账前完成（即 B 秘书处理一条录入任务时，第一个要做的
        # 是评价非平凡度）」。
        #
        # 所以这里不再判、也不再写：只把动作层回执里的 `statement_tier` 抬到顶层
        # （`out["tier"]` 与 `meta.statement_tier`，模型的返回形状逐字不变）。
        # 改前这一格是"工具返回之后才判、判完顺手落盘"：顺序反了，而且判的材料取的是
        # 调用方入参 —— 真机 lp-ball 000040/000041（2285/2896 字证明）就是这么判成
        # "缺证明正文"、一行都没落的。
        if name in known and out.get("ok"):
            data = out.get("data") if isinstance(out.get("data"), Mapping) else {}
            tier = data.get("statement_tier")
            if isinstance(tier, Mapping) and tier:
                out["tier"] = dict(tier)
                out["meta"]["statement_tier"] = dict(tier)
        # ---- 22B（2026-11-16）：这一趟跑过收工门没有 —— 记在循环自己的账上。
        #
        # 只记"门真的跑成了一次"（`ok`）：被会话身份受控拒（`refused=True`）那一次
        # 没有产出收工读数，不能算跑过。这里记的是"问过没有"，不是"过没过"。
        if name == "conductor.closing" and out.get("ok"):
            data = out.get("data") if isinstance(out.get("data"), Mapping) else {}
            self._closing_gate_readings.append({
                "can_close": data.get("can_close"),
                "machine_pass": data.get("machine_pass"),
                "closable": data.get("closable"),
                # 一份权威结论（ROOTGATE-①）：final 那一拍要用它决定 stop_reason ——
                # 八格 6/8 而 `stop_reason=final` ⇒ 退出码 0，正是 lp-ball-11 的根因。
                "verdict": dict((data.get("readings") or {}).get("verdict") or {}),
                "failed": list(data.get("failed") or ()),
                # ---- P2 / G15（2026-12-02）：把「够票未落签」那一档带进 final 摘要 ----
                #
                # 改前 `_closing_gate_readings` 只留五格（can_close / machine_pass /
                # closable / verdict / failed），`statements_unsigned` 里那 8 条
                # 「V 票 3/3、签文件没写盘」在 M 的 final 摘要是零个字节。
                # 这一格是 `_final_gate_reading` 喂给 M 的那一份摘要的原料：
                # `closing_readings_summary(self)` 从这里取（同一份回执，不重跑门）。
                "unsigned": unsigned_split_reading(
                    data.get("readings") if isinstance(
                        data.get("readings"), Mapping) else {}),
            })
        # `draft/97` §15.4 的载体那一半：工具把"哪几条定义待补"报回来 ⇒ 这一步就地
        # 向直接父发一条报文（父通常就是 A，原文在它手里）。不这样做的话，"定义待补"
        # 只是台账上的一个状态，而 §14.13 的正控要求"A 那边真的有人被找"。
        pending_defs = (res.data or {}).get("pending_definitions") if isinstance(res.data, dict) else None
        if pending_defs:
            try:
                ask = self.ask_parent_for_definitions(pending_defs)
            except Exception as exc:  # noqa: BLE001 —— 报文发不出去也要在读数里看得见
                ask = {"checked": False, "reason": f"发报文时异常（{type(exc).__name__}: {exc}）"}
            out["definition_ask"] = ask
            out["meta"]["definition_ask"] = dict(ask)
        # ---- 轮查的「这一轮」读数（PATROL-ROUND，2026-12-02）：抬到结果顶层
        #
        # 为什么由框架抬、而不是只留在 `data` 里：轮查的"漏了谁"要从两个地方被读到 ——
        # ① 同一拒因那条提醒/连击通道（`_refusal_key` 第 6 档读顶层 `patrol_round`）；
        # ② 读会话的人（`agent_step.result.patrol_round` 一眼可读，不必再往下钻一层
        # `data`）。工具那一侧只负责如实报 `verdicts` / `missing`，怎么被消费是框架的事。
        #
        # 三态：`missing_checked` 与 `missing` 一起抬 —— 单码形态下 `missing` 是空表，
        # 而那不等于"一个号都没漏"（那一趟根本没有"一轮"的概念）。只抬 `missing`
        # 会让这两件事在盘上同形，而它们下一步该做的事正好相反。
        if name == "conductor.patrol_verdict":
            got_data = out.get("data") if isinstance(out.get("data"), Mapping) else {}
            verdicts = got_data.get("verdicts")
            if isinstance(verdicts, Mapping) and verdicts:
                out["patrol_round"] = {
                    "verdicts": {str(k): str(v) for k, v in verdicts.items()},
                    "missing": [str(x) for x in (got_data.get("missing") or ())],
                    "missing_checked": bool(got_data.get("missing_checked")),
                }
        return _land_unwrapped(out)

    def _note_tool_deadline(self, scope: Any) -> None:
        """把这一口钟的读数落到侧信道（会话事件）—— 耗时不进结果（裁定 12-E）。

        为什么耗时必须是侧信道：`_call_reading` 把整条结果哈希进"原地打转"的连击键，
        而结果里带上"这次等了多久"会让两次超时产生不同的读数 ⇒ 判停永远不触发
        （模型可以无限循环在一个超时调用上）。裁定 12-E 逐字选的是"超时结果逐字节相同"。

        为什么只在钟响过时落事件：绝大多数步根本没到点，每一步都落一条会把会话记录淹掉；
        `state` 为空串（没声明 / 没到点）⇒ 一个事件都不落。
        `state` 的两档分开报（三态）：`observed` = 工具真的停在检查点上；
        `deadline_passed_unobserved` = 到点了而工具没看信号（那一档不许替换结果，
        也不许说成"已经停住了"）。
        """
        run = getattr(scope, "run", None)
        if run is None or not run.state:
            return
        try:
            SS.append(self.session_root, {
                "kind": "tool_timeout", "role": self.role, "tool": run.name,
                "state": run.state, "code": run.code, "timeout_ms": run.timeout_ms,
                "elapsed_ms": round(run.elapsed_ms, 1), "note": run.note(),
            }, sid=self.sid)
        except Exception as exc:  # noqa: BLE001 —— 侧信道落不成不许改变这一步的结果
            # 落不成也要留痕（本仓最忌"报告没写成"与"不用报告"长得一样）：走 conductor
            # 的日志口子，没有就退到 stdout —— 但绝不动这一步的结果。
            line = f"[tool_timeout] 工具超时读数没落成（{type(exc).__name__}: {exc}）"
            log = getattr(self.conductor, "_log", None)
            if callable(log):
                log(line)
            else:
                print(line)

    def _surface_refusal(self, name: str, args: Mapping[str, Any]) -> str:
        """这一句工具调用越出读写面了吗？返回拒信（空串 = 放行）。

        口径（业主 T23）：`fs.*` 的路径参数按工作区根解析（与 `fs_tools` 同一基准），结果必须落在 `self.surface` 里；
        面内的新文件允许（判的是落在哪儿，不是"文件存在不存在"）；没设面（`self.surface == ""`）⇒ 直接放行（老行为不变）
        。三态：面目录不在盘上 ⇒ 拒绝（不许当"整工作区可写"）。
        哪些参数算"路径"：`draft/90` §2 的 E22 —— 先前这里只看 `args["path"]`，而 `fs.move` 的参数叫 `src`/`dst`（没有
        `path`）⇒ 可以用它把面外的文件搬进面、或把面内的搬出去，这一步不被任何判据拦。现在参数名从
        `secretary.surface_path_args()` 取（默认 `path`，例外逐条登记），与 `Secretary.surface_fit` 共用同一张表，免得
        "预看说越界、硬拦放过去"。
        面是工作区里的一个子目录（过渡语义）：`fs.*` 的根焊死在注册表里（`build_registry(workspace_root=…)` 就定死了），
        所以"从面里看 `x.md`"要等每实例一个注册表（`draft/92` §3.6），那是装配点的改动、另立一批。基准已收口（D8 / E23，
        2026-10-10 校）：`host.py` 装配时把 `backend.registry_factory` 接上，子代理那一趟由 `registry_factory(face)`
        按面造注册表（同一个面复用同一个，见 `child_registry`）⇒ 判据的基准与执行的基准终于是同一个目录；判据
        `tests/test_the_surface_is_also_the_tools_root.py`（正控①装配点可调用、正控② `fs` 根 == 面、负控无面时共用注册
        表逐字不变）。没有面时两者都退回老行为（路径要写全、且必须落在面内）。
        """
        if not str(self.surface or ""):
            return ""
        from .secretary import surface_path_args

        keys = surface_path_args(name)
        if not keys:
            return ""
        raws = [(k, str(args.get(k) or "")) for k in keys]
        raws = [(k, v) for k, v in raws if v]
        if not raws:
            return ""                     # 没有路径参数（例如 `fs.list` 的缺省根）⇒ 不拦
        try:
            face = Path(str(self.surface)).resolve()
        except Exception as exc:  # noqa: BLE001 —— 读不成 ⇒ 拒（不许放行）
            return f"读写面读不成（{type(exc).__name__}: {exc}）⇒ 这一步不许执行"
        if not face.is_dir():
            return (f"读写面不在盘上（{face}）⇒ 这一步不许执行："
                    "没有面的时候不许当'整工作区可写'（业主 T23）")
        base = Path(str(self.workspace_root or ".")).resolve()
        refusals: list[str] = []
        for key, raw in raws:
            try:
                target = (Path(raw) if Path(raw).is_absolute() else (base / raw)).resolve()
            except Exception as exc:  # noqa: BLE001
                refusals.append(f"{key}={raw} 路径解析不了（{type(exc).__name__}: {exc}）"
                                "⇒ 这一步不许执行")
                continue
            try:
                target.relative_to(face)
            except ValueError:
                refusals.append(f"{key}={raw} 越出了你这趟的读写面（{face}）—— "
                                "面外一律不做：要别的目录就请父给你切一块（业主 T23）")
        return "；".join(refusals)

    def _cancel_dispatch_error(self, parent_task_id: str) -> str:
        """取消信号挡不挡这一笔派活（作用面与 `stop(root_task_id=X)` 一致）。

        真机根因（`temp/fmc/REPORT.md` R1）：盘上开关是 subtree，内存 token 是
        全局 ⇒ M 给别的支派活也被「取消信号已置位」拒。这里让判停与置位用
        同一个作用面：全局取消谁都挡；子树取消只挡"新任务会挂在那一支里"的那些。
        """
        tok = self.token
        if tok is None:
            return ""
        want = str(parent_task_id or "")
        inside = None
        cond = self.conductor
        if cond is not None and hasattr(cond, "inside_subtree"):
            def _inside(scope: str, tid: str) -> bool:
                try:
                    got = cond.inside_subtree(scope, tid) or {}
                except Exception:  # noqa: BLE001 —— 判不了就不算命中
                    return False
                return bool(got.get("checked") and got.get("inside"))
            inside = _inside
        ask = getattr(tok, "cancelled_for", None)
        hit = False
        if callable(ask):
            try:
                hit = bool(ask(want, inside=inside))
            except Exception:  # noqa: BLE001 —— 判不了退回全局那一格
                hit = bool(getattr(tok, "cancelled", False))
        else:
            hit = bool(getattr(tok, "cancelled", False))
        if not hit:
            return ""
        reason = None
        reason_for = getattr(tok, "reason_for", None)
        if callable(reason_for):
            try:
                reason = reason_for(want, inside=inside)
            except Exception:  # noqa: BLE001
                reason = None
        if reason is None:
            reason = getattr(tok, "reason", None)
        if reason is not None:
            return (f"取消信号已置位：不再发起新的召唤"
                    f"（{getattr(reason, 'code', '')}：{getattr(reason, 'detail', '')}）")
        return "取消信号已置位：不再发起新的召唤"

    def _summon_owner(self) -> str:
        """这一笔派活的父的绝对编号（空串 = 这一趟没有台账编号 ⇒ 不许派）。

        口径（2026-10-20，真机 `projects/tree-check` 的 t-000019 那一行孤儿）：
        `tasks.parent_task_id` 是父子关系的唯一权威来源（`draft/104` §2.5），
        所以它不许为空（只有顶趟那一行 `parent=None`，它是树根）。
        号一律取自台账/上下文（`self.my_task_id` 是 `run_role` 开行时拿到的绝对编号；
        conductor 那一侧还会回退到当前调用上下文与本进程顶趟）——这里不拼号。
        """
        own = str(getattr(self, "my_task_id", "") or "").strip()
        if own:
            return own
        look = getattr(self.conductor, "_owner_task_id", None)
        if callable(look):
            try:
                return str(look() or "")
            except Exception:  # noqa: BLE001 —— 读不成按"没有号"处理（下面会拒）
                return ""
        return ""

    def _no_owner_refusal(self, what: str) -> dict[str, Any]:
        """没有父的绝对编号 ⇒ 受控拒绝（不许造一行 `parent_task_id=None` 的子行）。

        改前的形态是 `parent_task_id=self.my_task_id or None`：号一空就落 None，
        于是子代理在台账上是孤儿 —— 名册里没有它、任何父的扇出也不数它、
        `roster_view(scope="descendants")` 走不到它（真机 t-000019 就是这一行）。
        """
        return {"ok": False, "refused": "no_owner", "to": "",
                "error": (f"{what}没有父的绝对编号（这一趟还没落台账）⇒ 不派："
                          "子行不许出现 `parent_task_id=None`"
                          "（`draft/104` §2.5：父子关系的唯一权威来源是台账）"),
                "why": ["这一趟的 `my_task_id` 是空串，且 conductor 那侧也读不到顶趟"]}

    def _bind_roster_sink(self) -> None:
        """把本实例的秘书接成 conductor 的名册写入口（幂等；没秘书就不接）。

        为什么要有这一步（2026-10-21 真机）：登记收口在 `Conductor.summon` 的第 [5b] 步
        （子行落盘之后、子代理跑起来之前），而那一步要一个"写的人"。conductor 自己的
        `secretary` 只在 `run_role` 那一条路上被挂上；工具路径（`conductor.summon` /
        `conductor.summon_many` 这两个原生工具）与 `LlmBackend.call` 起的子循环都不经过
        `run_role` ⇒ 只靠 `conductor.secretary` 会让"谁写名册"取决于装配运气（真机
        `projects/p3-verify` 的名册就是这么空的）。所以每个循环把自己的秘书接上去。

        两条口径：
        1. 先到先得（只在 `roster_sink is None` 时接）：同一个 conductor 会被父与
           所有子循环共用，先接上的那个是"这一棵树的主写入口"，后来者不该把它换掉
           （名册写的是 `owner` + 那几格，换人对盘上结果没有影响，但"谁写的"应当稳定）；
        2. 接不上（老装配 / 只读桩 / 属性只读）⇒ 什么都不做、也不抛 —— 那一态由
           `Conductor._register_roster` 记成一条 problem（"名册不在手上"），不在这里抛。
        """
        cond = getattr(self, "conductor", None)
        sec = getattr(self, "secretary", None)
        if cond is None or sec is None:
            return
        if getattr(cond, "roster_sink", None) is not None:
            return
        try:
            cond.roster_sink = sec
        except Exception:  # noqa: BLE001 - 老装配 / 只读桩：接不上就留 problem，不在这一层抛
            pass

    def _roster_reading(self, res: Any, *, owner: str, role: str, task_id: str,
                        brief: str = "", task: str = "", name: str = "",
                        reuse: str = "") -> tuple[str, str]:
        """从一次派活的结果里读回名册那两格：`(名册名, 问题)`。

        两条路，判据是 `res.roster_considered`（那是第三态，不是布尔）：
        * `True` —— 这次派活走过 `Conductor.summon` 的 [5b] 漏斗 ⇒ 只读数、不写字。
          登记已经发生（或已经带理由地没发生），这一层再调一次 `roster_add` 就会让同一个
          子代理在名册上有两条同名项（`next_name` 按角色序号发号，第二条是 X2）——
          这正是这次改动要钉死的"恰好一次"。
        * `False` —— 这个结果不是 `Conductor.summon` 产出的（判据里的替身、老实现）。
          漏斗没走过 ⇒ 这一层按老口径补一次登记，否则"登记有没有发生"在那类替身上永远
          读不出来（`test_roster_registration_holes` 的批量正控就打在替身上）。
        """
        if getattr(res, "roster_considered", False):
            return (str(getattr(res, "roster_name", "") or ""),
                    str(getattr(res, "roster_problem", "") or ""))
        sec = getattr(self, "secretary", None)
        status = str(getattr(res, "status", "") or "")
        if sec is None:
            return "", "这一趟没有秘书 ⇒ 名册不在手上（没有登记）"
        if status not in ("pending", "running", "done"):
            return "", (f"这次派活没跑成（status={status}）⇒ 名册没登记"
                        "（不是『不需要登记』，也不是『登记过了』）")
        if str(getattr(res, "outcome", "") or "") == "refused":
            return "", ""            # 被拒的那一次没跑：不登记（理由在 refusal_reason 上）
        try:
            reg = sec.roster_add(owner=owner, role=role, task_id=task_id, brief=brief,
                                 task=task, want_name=name, reuse=reuse)
        except Exception as exc:  # noqa: BLE001 —— 登记失败不许带走这次派活
            return "", f"名册登记没跑成：{type(exc).__name__}: {exc}"
        problem = str(reg.get("problem") or "")
        return ("" if problem else str(reg.get("name") or "")), problem

    def _dispatch_policy_reading(self, shape: str, payload: Mapping[str, Any]
                                 ) -> dict[str, Any]:
        """D 的派活文本点了它自己登记的 `conjecture_id` 没有（运行期唯一闸）。

        ## 为什么接在"派活那一刻"

        业主 2026-11-08 逐字：「那条猜想只是参考意见，D 不能直接把自己的猜想登记到命题
        台账，也不能命令 E 或 F 必须把它做出来，这只是研究方向参考」。判据本体在
        `dispatchpolicy.dispatch_text_problems`（只读盘：`conjectures` 台账 + 派活文本），
        改前它零调用点 —— `specs/d.py` 与 `agent_skills.py` 里"机器可核"那句在运行期
        没有任何约束。这里把它接到 D 的 `summon` / `summon_many`：命中 ⇒ `run()` 那一支
        受控拒并逐条点名；只写研究方向（不点号）⇒ 不拦。

        2026-12-23（审计 D-4）：`summon_many` 的整条载荷原样递给判据，由
        `dispatchpolicy._dispatch_rows` 这一份读法按 `targets` 展开，并把顶层
        `why` / `notify` 一并算作派活文本。运行期不再自己拆 target —— 自己拆会漏掉
        顶层字段，离线/在线也会变成两套读法。

        ## 三态

        不是 D 的派活 / 没有 store ⇒ `{}`（这条判据不适用，不是"绿"）；
        判据读不成（`conjectures` 读不出来等）⇒ 原样带 `checked=False` + `reason`
        （fail-open 放行：阻塞一条委托比放行更贵，但读数必须看得见）；跑成了 ⇒
        `checked=True`，`violations` 空就是"没有点名"。

        用 `events=` 把这一条载荷直接递给判据（不走会话回读）：派活还没落盘，
        此刻能审的只有手上这一份；同一条判据也仍可离线扫全量会话（收工侧）。
        """
        if shape not in ("summon", "summon_many"):
            return {}
        if str(getattr(self, "role", "") or "") != "D":
            return {}
        root = str(getattr(getattr(self, "store", None), "root", "") or "")
        if not root:
            return {}
        if shape == "summon_many" and not [
                x for x in (payload.get("targets") or []) if isinstance(x, Mapping)]:
            return {}
        events = [{"kind": "agent_step", "role": "D", "shape": shape,
                   "sid": str(getattr(self, "sid", "") or ""), "index": 0,
                   "payload": dict(payload)}]
        try:
            from . import dispatchpolicy as _DP

            return dict(_DP.dispatch_text_problems(root, events=events))
        except Exception as exc:  # noqa: BLE001 —— 判据坏了不许带走这一趟（留读数）
            return {"checked": False, "violations": [], "dispatches": 0,
                    "reason": (f"派活文本判据没跑成（{type(exc).__name__}: {exc}）"
                               "⇒ 这一格没查成（不是「没有违规」）")}

    def _do_summon(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        role = str(payload.get("role"))
        # 2026-10-16（口径 S2 最终形态）：「完全不要有填 action 的位置」——
        # 形状里没有 `action` 这一格，这里也就不读它、不持有它；派活只有 `role` + `task`。
        # 下面调 `conductor.summon` 时那个 `""` 是内部 API 的实参，不是留给模型的位置。
        # 名册那三格要在这一步的载荷被结果覆盖之前取下来（S1k-3 的判据当场抓出来的坑：
        # 下面 `payload = res.payload` 之后 `payload.get("brief")` 读的是结果，
        # 于是每一次名册登记都变成"没给简介"）。
        brief_arg = str(payload.get("brief") or "")
        name_arg = str(payload.get("name") or "")
        reuse_arg = str(payload.get("reuse") or "")
        # ---- 实例标签（业主 2026-11-13 裁定 Q3）：点名要的那个 F 名就是它的实例标签。
        #
        # 为什么必须传下去：`attack_plans.created_by` 由角色的 `actor` 填，而 `actor`
        # 在装配期由 `host._actor_for(role, instance)` 生成 `agent-<role>-<instance>`
        # —— `instance` 空着时全部实例都写同一个 `agent-F`，"一个 F 开了几条计划"
        # 在盘上就分不开（并发上限按 `created_by` 分桶，见 `agent_f/create_plan.py`）。
        # `reuse="F1"` 是"同一个 F 再接一件活"：它同样是那个实例的名字，所以也带上。
        # 没点名（全新、名字由秘书发号）时留空 —— 那一路由 `AgentF._plan_owner`
        # 用台账号现查名册名补全（同一个格式，不编名字）。
        instance_arg = str(name_arg or reuse_arg or "")
        out: dict[str, Any] = {"summoned": role, "action": ""}   # 派活不点动作（S2 最终形态）
        if self.conductor is None:
            out.update(ok=False, error="本次运行没有接线主控（summon 不可用）")
            return out
        _cancel_err = self._cancel_dispatch_error(self._summon_owner())
        if _cancel_err:
            out.update(ok=False, error=_cancel_err)
            return out
        # 这里此前构造 `budget = {"usd": 剩余}` 传给 `conductor.summon` ——
        # 那是一个哑闸（2026-10-15 裁定 B2 的同一族）：
        # `_meter_guard` 读的键是 `max_usd`，`"usd"` 这个键从来没被任何判据读过；
        # 而且就算键对了，它当时的意思是"拿这个数去和全局已花比"，
        # 与"这一单最多花多少"毫无关系。钱的判据只有一处（`_meter_guard` →
        # 全局账 vs 全局预算），循环这一层不再自己造一个假的每单限额。
        params = dict(payload.get("params") or {})
        # 2026-10-16（S2「M 只派活」）：不点动作时，那件活就是参数 —— 把它转给
        # 后端（`LlmBackend` 要用它当这一趟循环的任务文本，见 `_task_text`）。
        # 为什么不塞进 `params` 的语义里而是单独取一格：`params` 是"动作的参数"，
        # 而这里根本没有动作；混在一起会让记录里出现"一个不存在的动作的参数"。
        task_arg = str(payload.get("task") or "")
        # 2026-10-16（口径 S2）：`task` 一律必填（业主："一致改成 task 必填，action 不填"）。
        if not task_arg.strip():
            out.update(ok=False, error="派活必须写清是什么活：`task` 必填"
                                       "（否则接活的人不知道自己该干什么）")
            return out
        params["task"] = task_arg
        # `input_key` 由形状给不出（形状里没有这个字段）⇒ 按同一件事派生一个确定性键，
        # 否则这一行落库时键为空、`verify_tasks` 会报 `task_without_input_key`
        # （真机实测：场景 G 的 t-0252）。模型若显式给了就用它给的。
        key = str(payload.get("input_key") or "") or _summon_key("", params)
        # 父的绝对编号（2026-10-20）：空 ⇒ 受控拒绝，不许落一行孤儿（见 `_summon_owner`）。
        owner = self._summon_owner()
        if not owner:
            out.update(self._no_owner_refusal(f"把「{task_arg[:40]}」派给 {role}："))
            return out
        if not self._review_ownership_gate(out, role=role, params=params,
                                           task_arg=task_arg, owner=owner):
            return out
        # ---- A2（2026-11-28，fixvidem）：派 V 之前先判命题层闸 ----------------
        #
        # 现场（`temp/vcost` §③）：47 次送审被 `statement_scope_fault_unamended` 挡死、
        # 26 趟整趟空跑 —— 每一次都要 V 先起跑、用一次模型调用产出 `verify_proof`
        # 调用，才在工具入口被拒。那道闸的判据是纯确定性的
        # （`v_defect.statement_scope_gate`），派活这一侧就读得到。判不过 ⇒ 直接
        # 返回受控拒（`detail` 是闸的原拒信原文），这一趟 V 一个模型调用都不起。
        #
        # 只对「本来就能派 V」的角色做（`ALLOWED_EDGES` 现读）：M 派 V 是
        # `forbidden_edge`，那条拒绝不许被这道预判抢先改写成命题层拒。
        if str(role) == "V" and "V" in C.ALLOWED_EDGES.get(str(self.role), ()):
            from . import v_defect as _VD   # 惰性：与 `verify_proof` 那一侧同一个判据本体
            try:
                _pre = _VD.dispatch_precheck(
                    str(self.workspace_root or getattr(self.store, "root", "") or ""),
                    role=role, params=params, task=task_arg, store=self.store,
                    #: 发起方 = 这一趟的角色；`task_id` = 父任务的绝对编号。两者只进
                    #: 受控拒台账（R5）：audit 要回答"谁被拒、哪条命题/哪份稿"。
                    caller=str(self.role), task_id=str(owner or ""))
            except Exception as exc:  # noqa: BLE001 —— 预判读不成 ⇒ 不拦（送审时闸照旧）
                _pre = {"checked": False, "blocked": False,
                        "why": f"派活前预判读不成（{type(exc).__name__}: {exc}）"}
            if _pre.get("blocked"):
                _why = str(_pre.get("why") or "")
                _code = str(_pre.get("refused") or "statement_scope_fault_unamended")
                out.update(
                    ok=False,
                    error=(f"{_code}：{_why}（派活前就判过 ⇒ 这一趟不派、"
                           "不起模型调用）"),
                    refusal_reason=_code,
                    detail=_why,
                    statement_scope_gate=dict(_pre.get("gate") or {}),
                    prechecked=True,
                )
                return out
        try:
            if PREEMPTIBLE_DISPATCH and not _patched_on_instance(self.conductor, "summon"):
                # ---- 可抢占（D-64）：派完就拿到句柄，只在本步里等一小段
                handle = self.conductor.summon_preemptible(
                    role, "", params,
                    by=self.role, parent_task_id=owner,
                    token=self.token, input_key=key,
                    # 名册登记的材料（登记发生在 `summon_begin` 的 [5b]：
                    # 子行落盘之后、子代理跑起来之前）。
                    roster={"brief": brief_arg, "task": task_arg,
                            "name": name_arg, "reuse": reuse_arg},
                    instance=instance_arg)
                rec = self._register_child_handle(handle, kind="summon", calls=[])
                # 等"它回来"或"有时钟唤醒到点"，最多 `child_step_wait_sec`。
                # 走 `_wait_for_children` 而不是 `handle.wait`：一条 180 秒的等待
                # 不许压住 D-53 的监控回合（唤醒一到就返场）。
                self._wait_for_children(timeout=float(self.child_step_wait_sec))
                if not handle.done():
                    # 还没回来：把"已派出 / 还在跑"如实交回，并挂一条返场账。
                    # ok 仍是 True —— 派活这件事真的发生了（有一行 running、有编号）；
                    # 它有没有干成由 status/outcome 说，而这两格现在说的是"还在跑"。
                    tid = getattr(handle, "task_id", None)
                    out.update(ok=True, task_id=tid, status="running", outcome=None,
                               refusal_reason=None, preemptible=True,
                               dispatched=[tid] if tid else [],
                               running=[tid] if tid else [],
                               detail=("还在跑：本步先不等（可抢占）。它回来之后结论会在"
                                       "你下一次被问之前以【子代理返场】投给你 —— "
                                       "不要因为 status=running 就重派；收工会被拒到它回齐"))
                    self._carry_roster_reading(out, handle)
                    return out
                # 回来了：结果照旧写进这一步的返回值（"汇报 = 返回值"那条契约），
                # 挂账摘掉（否则返场点会把它再投一次）。
                got = self._take_child_results(rec) or [handle.result()]
                self._forget_child_handle(rec)
                res = got[0]
            else:
                res = self.conductor.summon(role, "", params,
                                            by=self.role, parent_task_id=owner,
                                            token=self.token, input_key=key,
                                            # 名册登记的材料（登记发生在 `Conductor.summon`
                                            # 的 [5b]：子行落盘之后、子代理跑起来之前）。
                                            roster={"brief": brief_arg, "task": task_arg,
                                                    "name": name_arg, "reuse": reuse_arg},
                                            instance=instance_arg)
        except Exception as exc:
            out.update(ok=False, error=f"{type(exc).__name__}: {exc}")
            return out
        payload = res.payload
        path = str(payload.get("llm_run_path") or "") if isinstance(payload, Mapping) else ""
        out.update(
            ok=bool(res.ok), task_id=res.task_id, status=res.status, outcome=res.outcome,
            refusal_reason=res.refusal_reason, detail=_clip(res.detail, P.REFUSAL_HEAD_CHARS),
            children=list(res.children or []),
        )
        if not res.ok and self._needs_relay(role, str(res.refusal_reason or "")):
            # ---- 越权/超深不是"此路不通"，而是"要换一条路"（2026-09-30）
            #
            # 真机实测：被协同唤起的角色一次都没有向主控申请过代唤 ——
            # 因为它拿到的只是一句 `forbidden_edge`，然后就没有然后了
            # （17 个 review 会话里非 M 的 summon 只有 F→E 7 次）。
            # 用户的原话是"如果互相唤起困难，至少要能向主控申请唤起别的智能体做任务"，
            # 所以这里把"被拒绝"自动转成一次结构化的代唤申请：
            # 落一条 `agent_summon_request` 事件 + 给 M 发一条 `subject=请代唤` 的留言。
            # 注意它不是假装成功：`ok` 仍是 False，`relay_requested` 才是这次
            # 实际发生的事；申请有没有被受理由主控在它自己那一步决定。
            out["relay_requested"] = self._request_relay(role, "", payload,
                                                         str(res.refusal_reason or ""),
                                                         str(res.detail or ""))
        if path:
            # 伙伴是 LLM 循环驱动的：它的完整产出在磁盘上，这里只给路径 + 一段结论。
            out["llm_run_path"] = path
            out["final"] = _clip(payload.get("final") or "", 600)
            out["payload"] = _clip({k: v for k, v in payload.items() if k != "llm_run"}, 400)
        else:
            out["payload"] = _clip(payload, 800)
        # ---- 名册：写字在 `Conductor.summon` 的 [5b]，这里只把材料交过去、读数读回来
        #
        # 材料（2026-10-21）：`brief` / `task` / `name` / `reuse` 四格随 `roster=` 进漏斗。
        # 为什么不从 `tasks` 行读：`schema.Task` 里没有 `brief` / `task` 两格（禁改区），
        # 而"父给的那句简介"只活在这个载荷里 —— 改前那版在途实现从行里读 ⇒ 恒空 ⇒
        # 秘书用"没给一句任务简介"拒收每一条（名册照样空）。
        # 口径（2026-10-20 业主裁定逐字：「简介没写，则秘书帮忙写」）：`brief` 只原样传，
        # `task` 一并给秘书（`roster_add(task=…)`）；这里刻意不写 `brief_arg or task_arg`
        # —— 业主选的是"秘书写"，不是"拿任务原文顶替"（代写与留痕都在秘书那一侧）。
        # 读数（`_roster_reading`）：走过漏斗就只读 `res.roster_*`，不再自己调 `roster_add`
        # —— 同一子代理登记两次会让名册里出现两条同名项（X1 与 X2）。
        self._bind_roster_sink()
        got_name, got_problem = self._roster_reading(
            res, owner=str(self.my_task_id or ""), role=role,
            task_id=str(res.task_id or ""), brief=brief_arg, task=task_arg,
            name=name_arg, reuse=reuse_arg)
        if got_name:
            out["roster_name"] = got_name
        if got_problem:
            out["roster_problem"] = got_problem
        # 同上（非可抢占那一支）：`SummonResult.roster_note` 已经由
        # `Conductor._register_roster` 算好（`conductor.py` 的 `补名：…` 那一段），
        # 这里只把它交回父，不另算一份。
        got_note = str(getattr(res, "roster_note", "") or "")
        if got_note:
            out["roster_note"] = got_note
        return out

    def _review_ownership_gate(self, out: dict[str, Any], *, role: str,
                               params: Mapping[str, Any], task_arg: str,
                               owner: str) -> bool:
        """派 V 前的送审归属闸：这份稿是不是本 task 写的（False = 已写进受控拒）。

        FC-27：业主已批准（"每个产出者只送审自己的稿"）；noai_gate 仍报
        required_approvals=2，本次只满足 1/2（业主 1 名）。

        改前这一步只有一句提示词：派 V 之前唯一的预检是命题层闸，而它要求派活文本里
        能读出命题号（六趟送审的 params 只有 proof_manuscript ⇒ applies=False）⇒
        没有一处问"这份稿是不是本 task 写的"。真机读数见
        temp/probe-duplicate-reviewer/REPORT.md §3.3（同一份正文被两条 F 任务各送一趟 V）。

        判据在 `manuscriptown.review_dispatch_reading`（绝对编码 = task_id；名册名只作
        展示）；本方法只负责接线与把读数/受控拒落进这一趟的返回值。与命题层闸同一道
        边闸：目标边本来就不通（如 M 派 V）时不许被归属拒抢先改写。
        """
        if str(role) != "V" or "V" not in C.ALLOWED_EDGES.get(str(self.role), ()):
            return True
        from . import manuscriptown as _MO   # 惰性：与写权那一侧同一个归属模块
        try:
            own = _MO.review_dispatch_reading(
                str(self.workspace_root or getattr(self.store, "root", "") or ""),
                caller=str(self.role), target=str(role), params=params,
                task=task_arg, task_id=str(owner or ""))
        except Exception as exc:  # noqa: BLE001 —— 判据读不成不许把派活带走
            own = {"applies": False, "allowed": True, "checked": False,
                   "why": (f"送审归属判据读不成（{type(exc).__name__}: {exc}）"
                           "⇒ 不据此拦（送审时 V 入口的闸照旧会判）")}
        if not own.get("applies"):
            return True
        #: 读数随这一趟的返回值落进 run / `agent_step` 事件：放行的也要看得见
        #: （上级代派的 `dispatched_by` 就在这一格）。
        out["review_dispatch"] = dict(own)
        if own.get("allowed"):
            return True
        code = str(own.get("refused") or "manuscript_not_mine")
        why = str(own.get("why") or "")
        out.update(ok=False,
                   error=f"{code}：{why}（派活前就判过 ⇒ 这一趟不派、不起模型调用）",
                   refusal_reason=code, detail=why, prechecked=True)
        return False

    def _carry_roster_reading(self, out: dict[str, Any], handle: Any) -> None:
        """把这一次派活的名册读数交回 `out`（三态：`roster_considered` 一起交回）。

        从 `_do_summon` 的早返支整段抽出（只为把那个函数压回 200 行以内）：
        读数坏了不许带走这次派活、有 problem 时不交名字这两条与抽出前逐字相同。
        """
        # ---- 名册读数不许随这一支丢掉（`draft/160` 二-2，丙案第 3 点）
        #
        # 登记发生在 `summon_begin` 的 [5b]（子代理跑起来之前），所以"登记成没成"
        # 在这一刻已经有值（`SummonHandle.roster_reading` 就是它）。改前这里直接
        # return，名册两格只在"孩子落定之后"那一条路上才交回 —— 而真机上绝大多数
        # 派活落在这条早返支（81 趟实测：2419 个 `agent_step` 只有 9 个带任何
        # `roster_*` 键；`t-000106` 被 `name_taken` 拒的那一步一个都没有）。
        # 收工门的 `roster_registration` 数的正是这一格 ⇒ 丢了它，"名册有 N 处
        # 没登记"这个已有读数本身不可信，而那正是 `draft/160` 里 t-000106
        # 永久无名却收工门只报 1 处的原因。
        # 三态照旧：`roster_considered` 一起交回，"走过了、结论是不登记"与
        # "根本没走过"在下游才分得开（`_roster_reading` 的判据就是它）。
        cells = getattr(handle, "roster_reading", None)
        if callable(cells):
            try:
                got_cells = cells()
            except Exception:  # noqa: BLE001 —— 读数坏了不许带走这次派活
                got_cells = {}
            if isinstance(got_cells, Mapping):
                out["roster_considered"] = bool(
                    got_cells.get("roster_considered"))
                # 与 `_roster_reading` 同一口径：有 problem 时不交名字
                # （回执里的 name 是"它点名要的那个"，不是"登记成了的那个"；
                # 两个都写会让 `roster_registration.registered` 把一次被拒
                # 数成一次登记成功 —— 本批的合成会话读数抓到的就是这一档）。
                problem = str(got_cells.get("roster_problem") or "")
                if problem:
                    out["roster_problem"] = problem
                else:
                    name = str(got_cells.get("roster_name") or "")
                    if name:
                        out["roster_name"] = name
                # 兜底自愈「补了谁、补成什么名」也是父要知道的登记读数：它决定父下一次
                # 还能不能按序号点名。漏了它，父会拿一个已经被自愈用掉的名字再点一次
                # （`name_taken`），那个子代理直到收口前都没有名册行（真机取证：父在
                # V8 的回执里读不到自愈用掉的 V9，于是下一次点名 V9 被拒）。
                note = str(got_cells.get("roster_note") or "")
                if note:
                    out["roster_note"] = note

    def _needs_relay(self, role: str, reason: str) -> bool:
        """这次拒绝该不该转成"请主控代唤"。

        两档要转：`forbidden_edge` / `depth_exceeded`（这条路今天不通，而重试不会让它通）；以及
        `invalid_params` 且目标不在我的伙伴表里 —— 我看不到他的动作表，所以我给的参数必然是在猜，而
        `Conductor.summon` 的顺序是"先查参数、再查边"⇒ 我会拿到 `invalid_params`，真相却是"我根本不该直接找
        他"。把这一档也算进来，代唤才不会因为"参数猜错"而永远发不出去（本轮实测：第一次写这条判据时，真实场
        景恰恰落在这档上）。

        反过来，目标在我能唤起的伙伴里时 `invalid_params` 就只是"参数写错了"：该由模型自己改参数，不该占用主
        控的注意力。
        """
        if reason in RELAY_REFUSALS:
            return True
        return reason == "invalid_params" and role not in AP.partners_out(self.role)

    def _request_relay(self, role: str, action: str, params: Mapping[str, Any],
                       reason: str, detail: str) -> dict[str, Any]:
        """把一次被拒的越权召唤转成"请主控代唤"的申请（留言 + 结构化事件）。

        为什么是留言而不是新造一个形状：`message` 这条通道今天已经通到 M
        （`to="M"` 的私聊判据 `self.role in partners_out("M")` 对每个角色都成立），
        且 M 的循环下一步就会 `_hear()` 到它。新造形状要动循环协议、提示词、
        与会话格式三处，而这一条的用户诉求是"至少能申请"，留言 + 可识别 subject
        就够了；"M 必须受理"那一半只能靠提示词与审计（`verify.py` 是禁改区）。

        `subject` 用固定常量是为了让机器可识别（人读也一眼懂）；body 里逐项写清
        "要谁、做什么动作、什么参数、为什么"，让 M 不必回头问。
        """
        asked = {k: v for k, v in (params or {}).items() if not str(k).startswith("_")}
        # ---- 收件人：直接父（业主 2026-10-09：「最常见的定义不明极可能是A查论文要B消化时
        # 遇到生僻定义，这时和父代理A交流即可」）——
        # 父通常就是那个能办这件事的人（B 的父常常就是 A，原文在它手里，就地就能给定义）；
        # 顶层（没有父）才发给主控 M。父那一行读不到 ⇒ 落回 M，并把"为什么落回"记进读数
        # （不静默改主，也不把申请丢掉）。
        to_role, whose = self._relay_recipient()
        # ---- 名册（业主 2026-10-19）：请代唤也是"代理发给代理"。
        # 收件人通常是直接父（名册内），顶层才落回主控 M（`outside_roster`：名册上
        # 没有 M 的上级）。按父的绝对编号寻址：角色名在同名多实例时是歧义的，
        # 而歧义在这里的代价是"这条申请投给了别人的父"。
        _addr, _gate = self._roster_gate(
            to_role,
            to_task_id=(str(self.parent_task_id or "")
                        if str(to_role) == str(self.parent_role or "") else ""))
        if _gate:
            # 一行留言都不发（受控拒绝），但"申请发生过"仍要留痕：它是这一趟的实际行为。
            SS.append(self.session_root, {
                "kind": "agent_summon_request", "role": self.role, "wants_role": role,
                "wants_action": action, "params": asked, "refusal_reason": reason,
                "message_id": "", "relay_to": to_role, "relay_why": whose,
                "refused": _gate["refused"], "problem": _gate["error"],
            }, sid=self.sid)
            return {"to": to_role, "subject": RELAY_SUBJECT, "message_id": "",
                    "problem": _gate["error"], "refused": _gate["refused"],
                    "addressing": _addr,
                    "note": ("受控拒绝：这一条没有写进任何收件箱"
                             "（名册上只有父与子能通话）")}
        if whose:
            body_lines_extra = [f"收件人：{whose}"]
        else:
            body_lines_extra = []
        body_lines = [*body_lines_extra, f"要谁：{role}", f"做什么动作：{action}"]
        if asked:
            body_lines.append("参数：" + json.dumps(asked, ensure_ascii=False, default=str)[:600])
        else:
            body_lines.append("参数：（这次没有参数）")
        body_lines.append(f"为什么：我要做的这件事被策略拒了（{reason}）—— {detail[:300]}")
        if role not in AP.partners_out(self.role):
            body_lines.append("注意：他不在我的可唤起伙伴里，所以我**看不到他的参数表** —— "
                              "参数可能不合法，请用 conductor.role_spec 核一遍再派。")
        body_lines.append(f"申请方：{self.role}（台账号 {self.my_task_id or '未拿到'}）；"
                          "批准与否由你决定，我这一步不会替你做。")
        body = "\n".join(body_lines)
        # `from_task_id`（业主 2026-10-21「全面接入」第二步）：这条留言也是"某个
        # 编号的某一岗在说话"，与别处那三条 `send_message` 同一口径（`_do_message` /
        # `_do_handoff` / 收工 `notify` 都带）。漏了它的后果只在线上一格可见：
        # `readers._chat_line` 给这条线判 `missing`，而说话的人自己有绝对编号。
        msg_id, problem = send_message(self.session_root, sender=self.role, to=to_role,
                                       subject=RELAY_SUBJECT, body=body, sid=self.sid,
                                       from_task_id=str(self.my_task_id or ""))
        rec: dict[str, Any] = {"kind": "agent_summon_request", "role": self.role,
                               "wants_role": role, "wants_action": action, "params": asked,
                               "refusal_reason": reason, "message_id": msg_id,
                               "relay_to": to_role, "relay_why": whose}
        if problem:
            rec["problem"] = problem
        SS.append(self.session_root, rec, sid=self.sid)
        return {"to": to_role, "subject": RELAY_SUBJECT, "message_id": msg_id,
                "problem": problem, "addressing": _addr,
                "note": (f"越权的边不会因为重试而成立 ⇒ 已向 {to_role} 申请代唤（{whose}）；"
                         "不要把这条申请当成'对方已经在做'。")}

    def ask_parent_for_definitions(self, pending: Sequence[Mapping[str, Any]], *,
                                   escalate: bool = False, stuck: str = "") -> dict[str, Any]:
        """定义抽不到时的向上报文（`draft/97` §15.4 的载体那一半）。

        业主逐字：「最常见的定义不明极可能是A查论文要B消化时遇到生僻定义，这时和父代理A交流即可」⇒ 补法优先
        级定死：①问直接父（原文在它手里）→ ②A 上网搜（`pending_search`）→ ③B 自撰（`self_authored`，只对基本
        概念）。这一格做①，以及"父也办不了 ⇒ 才向上爬到 M，并逐级留痕"（`escalate=True` + `stuck` 写明哪一级
        卡住、为什么）；它不替父做判断，所以"爬上去"必须由调用方显式传。

        三态（要能分辨"没问"与"问了"）：`pending` 空 ⇒
        `{"checked": False, "reason": "没有待补定义 ⇒ 没有发报文"}`（一条留言都不落）；报文落了 ⇒
        `{"checked": True, "to": …, "message_id": …, "ask_why": …}`；落不成 ⇒ `checked=True` + `problem`（报
        文那一格没成要说出来，不许当成已发出）。
        """
        items = [dict(p) for p in (pending or []) if isinstance(p, Mapping)]
        if not items:
            return {"checked": False, "reason": "没有待补定义 ⇒ 没有发报文", "to": "",
                    "message_id": "", "ask_why": "", "concepts": []}
        if escalate:
            # 爬上去那一档：收件人是主控 M，而"哪一级卡住"必须写进载荷（逐级留痕）
            to_role, whose = S.CONDUCTOR_ROLE, (f"父那一级也办不了（{stuck or '未写明原因'}）"
                                                "⇒ 按 §15.4 向上爬到主控 M")
        else:
            to_role, whose = self._relay_recipient()
        # ---- 名册（业主 2026-10-19）：定义报文也是"代理发给代理"，与 `message`
        # 同一判据（直接父 = 名册内的父，爬到 M = `outside_roster`）。
        _addr, _gate = self._roster_gate(
            to_role,
            to_task_id=(str(self.parent_task_id or "")
                        if str(to_role) == str(self.parent_role or "") else ""))
        if _gate:
            return {"checked": True, "to": to_role, "subject": DEFINITION_ASK_SUBJECT,
                    "message_id": "", "ask_why": whose, "concepts": [],
                    "escalated": bool(escalate), "refused": _gate["refused"],
                    "problem": _gate["error"], "addressing": _addr}
        names = "、".join(str(p.get("id") or p.get("stmt_id") or "?") for p in items[:8])
        body_lines = [
            f"收件人：{whose}",
            f"要什么：就地给出下面这些概念的定义（定义内容 + 出处；没有出处的就直说没有）",
            f"哪几条：{names}",
        ]
        for p in items[:8]:
            body_lines.append(f"  - {p.get('id') or p.get('stmt_id') or '?'}："
                              f"{p.get('why') or p.get('missing') or '定义待补'}")
        body_lines.append("为什么找我：我这边的定义抽不到，而原文按台账在你手里 —— "
                          "就地给比再上一趟网省（`draft/97` §15.4 的①档）。")
        body_lines.append("顺序（定死的优先级）：① 你（直接父）就地给 → ② 你办不了才 A 上网搜 "
                          "（落 search_requests）→ ③ 基本数学概念允许 B 自撰（记 self_authored）。")
        body_lines.append(f"申请方：{self.role}（台账号 {self.my_task_id or '未拿到'}）")
        msg_id, problem = send_message(self.session_root, sender=self.role, to=to_role,
                                       subject=DEFINITION_ASK_SUBJECT, body="\n".join(body_lines),
                                       sid=self.sid,
                                       # 同上一条申请报文：谁的编号在说话，事件里就要有它。
                                       from_task_id=str(self.my_task_id or ""))
        rec: dict[str, Any] = {"kind": "definition_ask", "role": self.role,
                               "asks": to_role, "ask_why": whose,
                               "concepts": [str(p.get("id") or p.get("stmt_id") or "") for p in items],
                               "escalated": bool(escalate), "stuck_at": str(stuck or ""),
                               "message_id": msg_id}
        if problem:
            rec["problem"] = problem
        try:
            SS.append(self.session_root, rec, sid=self.sid)
        except Exception as exc:  # noqa: BLE001 —— 留痕失败也要在读数里看得见
            rec["ledger_problem"] = f"{type(exc).__name__}: {exc}"
        out: dict[str, Any] = {"checked": True, "to": to_role, "subject": DEFINITION_ASK_SUBJECT,
                               "message_id": msg_id, "ask_why": whose, "concepts": rec["concepts"],
                               "escalated": bool(escalate), "addressing": _addr}
        if problem:
            out["problem"] = problem
        if rec.get("ledger_problem"):
            out["ledger_problem"] = rec["ledger_problem"]
        return out

    def _relay_recipient(self) -> tuple[str, str]:
        """「请代唤」该发给谁：直接父的角色（顶层 / 读不到 ⇒ 落回主控 M）。

        业主 2026-10-09 的口径是"与父代理交流即可"（最常见的场景里父就是 A），
        而这一档此前写死发给 M（越级：中间那一层看不见，M 被当路由器）。
        返回 `(角色, 为什么是它)`；读不成时第二项写明原因（读数，不静默）。
        """
        pid = str(getattr(self, "parent_task_id", "") or "")
        mine = str(getattr(self, "my_task_id", "") or "")
        if not pid:
            return S.CONDUCTOR_ROLE, "顶层（没有父）⇒ 发给主控 M"
        if mine and pid == mine:
            # 顶层跑批那一行就是"我自己"（`open_top_level_run` 建的那一行）——
            # 它不当父（否则申请会发回给自己，等于没发）。
            return S.CONDUCTOR_ROLE, "父那一行就是我自己（顶层跑批的行）⇒ 发给主控 M"
        try:
            rows = list(self.conductor._tasks()) if self.conductor is not None else []
        except Exception as exc:  # noqa: BLE001 —— 读不成要如实说
            return S.CONDUCTOR_ROLE, f"台账读不成（{type(exc).__name__}: {exc}）⇒ 落回 M"
        row = next((r for r in rows if str(r.get("task_id") or "") == pid), None)
        role = str((row or {}).get("role") or "")
        if not role:
            return S.CONDUCTOR_ROLE, f"父那一行（{pid}）读不到 / 没有 role ⇒ 落回 M"
        if role == S.CONDUCTOR_ROLE:
            return S.CONDUCTOR_ROLE, f"父就是主控（{pid}）⇒ 发给 M"
        return role, f"发给直接父 {role}（台账号 {pid}）"

    def _address_of(self, to: str) -> dict[str, Any]:
        """这一条该发给谁（「名册 ⊆ 通话面」）：把 `roster_addresses` 接到本实例的上下文上。

        fail-closed（2026-10-22 按业主口径改的）：名册读坏 / 寻址那一格自己抛异常 ⇒ 与
        「没有秘书 / 没有台账号」同一档 —— 读数标 `roster_unavailable` 并给出 `refused`，
        私聊因此受控拒绝。改前这里是 fail-open（"说话不该被一次读失败挡住"），代价是
        「读不出名册」等于「不校验名册」，而名册规则的收紧方向恰好相反。读数仍然照旧可见：
        `how="roster_unavailable"` 与 `why` 说明为什么没读成 —— 折成"解析成功"才是本仓最忌的
        那种静默错（业主 2026-10-19 第 ⑦ 条要的就是这一格）。
        """
        try:
            return roster_addresses(self.secretary, to=to,
                                    owner=str(self.my_task_id or ""),
                                    my_task_id=str(self.my_task_id or ""),
                                    sender=str(self.role or ""))
        except Exception as exc:  # noqa: BLE001 —— 判据自己坏了也是"没查成"
            return {"to": str(to or ""), "checked": False, "how": "roster_unavailable",
                    "kind": "", "name": "", "task_id": "", "role": "", "brief": "",
                    "candidates": [], "callable": "", "refused": "roster_unavailable",
                    "error": (f"名册寻址没跑成（{type(exc).__name__}: {exc}）"
                              f"⇒ {_ROSTER_UNAVAILABLE_REFUSAL}"),
                    "why": (f"名册寻址没跑成（{type(exc).__name__}: {exc}）"
                            "⇒ 私聊不投递（这不是'名册校验通过'）")}

    def _handoff_address(self, to: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """交接手稿的收件人（`handoff` / 收工 `notify` 共用）：`(addr, gate)`。

        为什么不能照抄 `message` 那一格：手稿通道的收件人面本来就是角色（`work/handoffs.jsonl` 的 `to` 是角色；
        老行里还可能是历史写法 `ALL`，读侧照旧读得出）：`handoff_query(to=…)` / `manuscripts.read` 的过滤都按它），名册上没有"手稿收件人"这个地址面（
        `secretary.handoff_add` 写的时候就把非角色收件人拒掉：`ValueError: 收件人必须是 [A…M, V] 之一`）。
        | `to` 的写法 | 判据 |
        |---|---|
        | 名册名 / 绝对编号（解析成父或子） | 手稿写它的角色，通知投那个实例的板项 |
        | 角色名 | 手稿写那个角色；通知按协作边准入（`message_admission`） |
        | 角色名 = 我自己 | 自记一笔（不是代理之间的通信）⇒ 放行 |
        | 空 / 用户 / 主控 | `outside_roster`（频道外读者，不归名册管） |
        | 解析不到的名册名 / 编号 | 受控拒绝 `handoff_is_role_addressed`（台账没有实例地址面） |

        `ALL`（广播）不在上表：它在 `_do_handoff` 开头就由
        :func:`_broadcast_retired_refusal` 受控拒绝（`broadcast_retired`），走不到这一格。
        为什么角色名那一档用协作边而不是名册：`notify`（每个终态都要有）正是靠它把"手稿编号 + 一句话"交给下一个角色；
        按名册拒掉会把整条交付链掐死，而"按角色名随便发"由协作边那份判据（`_address_of` / `message_admission`）守着。
        这一档也不是"名册校验通过"：读数里 `how="outside_roster"`，且 `delivery="role"`。

        成功的那几支一律经 `delivery_addressing`：名册探针的 `refused` / `error` 不进
        `addressing`（挪进 `roster_probe`）—— 缺陷 1 就是这一支把"B 不在你的名册里 ⇒ 受控拒绝"
        与 `ok=true` 留在同一个字典里。失败那几支不经过它：那两条拒信本来就该带着理由码。
        """
        token = _legacy_all(str(to or "").strip())
        base: dict[str, Any] = {"checked": True, "how": "", "to": token, "kind": "",
                                "name": "", "task_id": "", "role": "", "brief": "",
                                "candidates": [], "callable": "", "refused": "",
                                "error": "", "why": "", "delivery": "role",
                                "manuscript_to": token}
        if (not token or _is_all_recipient(token) or token in ("user", "用户")
                or token == S.CONDUCTOR_ROLE):
            # `_is_all_recipient(token)` 这一半今天是纵深不是活路：`_do_handoff` 在调本方法
            # 之前就把它受控拒绝了（2026-11-20）。留着是因为本方法也服务 `user` / `M` 那两档，
            # 而"收件人面不认识 ALL"这件事必须由同一个谓词回答 —— 拆成两处，两种写法就会漂。
            return {**base, "how": "outside_roster",
                    "why": "角色级/公告栏/频道外的收件人面（手稿台账按它建键）"}, {}
        addr = self._address_of(token)
        how = str(addr.get("how") or "")
        probe_refused = str(addr.get("refused") or "")
        if how in ("parent", "child"):
            role = str(addr.get("role") or "")
            if not role:
                return {**delivery_addressing(base, addr), "how": "roster_unavailable",
                        "why": "名册成员的角色读不出来 ⇒ 手稿那一行没有收件人面"}, {}
            return {**delivery_addressing(base, addr), "delivery": "roster",
                    "manuscript_to": role,
                    "why": f"名册成员（{how}）⇒ 手稿写角色 {role}，通知投实例 {token}"}, {}
        if str(token).upper() in S.ROLES:
            role = str(token).upper()
            if role == str(self.role or "").upper():
                return {**delivery_addressing(base, addr), "how": "outside_roster",
                        "manuscript_to": role,
                        "why": "交接给'我自己'是自记一笔（不是代理之间的通信）"}, {}
            reason = message_admission(self.role, role)
            if reason:
                gate = {"refused": "not_an_edge", "error": f"交接给 {role} 不成立：{reason}",
                        "addressing": {**base, **addr, "how": "not_an_edge",
                                       "manuscript_to": role}}
                return {**base, **addr, "how": "not_an_edge", "manuscript_to": role}, gate
            return {**delivery_addressing(base, addr), "how": "outside_roster",
                    "manuscript_to": role,
                    "why": ("角色级收件人面（手稿台账的口径）+ 协作边成立"
                            + (f"；名册上没有 {role}（{probe_refused}）⇒ 这一条按角色投，"
                               "不靠名册（名册探针的读数见 roster_probe）"
                               if probe_refused else ""))}, {}
        if how == "roster_unavailable":
            # 名册不可用 ⇒ 不回退成"按名字发"（那会写进一个没人读的收件箱），
            # 也不把一次读失败说成"这个名字不存在"：让调用方按三态处理。角色级那一档
            # 在上面已经放行了 —— 手稿通道不靠名册（这是业主 2026-10-22 明确保留的那条）。
            return {**delivery_addressing(base, addr), "how": "roster_unavailable"}, {}
        gate = {"refused": "handoff_is_role_addressed",
                "error": (f"手稿的收件人只认角色（或能解析成角色的名册名 / 绝对编号），"
                          f"收到 {token!r} ⇒ 受控拒绝："
                          "要给**某个实例**说话请用 `message`（`to` 写名册名或绝对编号）；"
                          "要把手稿交给一个角色，`to` 写角色名。"
                          f"广播 `{ALL}` 已退场（受控拒绝 `{BROADCAST_RETIRED}`）。"),
                "addressing": {**base, **addr, "how": "handoff_is_role_addressed"}}
        return {**base, **addr, "how": "handoff_is_role_addressed"}, gate

    def _roster_gate(self, to: str, *, to_task_id: str = ""
                     ) -> tuple[dict[str, Any], dict[str, Any]]:
        """「这一条要发给谁」的唯一判据 —— 给 `message` 之外那几条通道共用。

        业主 2026-10-19：「代理之间的通信必须经名册（父 ＋ 直接子 ＋ 绝对编号）」。`_do_message` 走的是
        `_address_of`（由另一条线负责）；而 `handoff` / 请代唤 / 定义报文 / 步数上报这四条也是代理发给代理，
        它们此前直接调 `send_message`（按角色名写进角色级收件箱）⇒ 绕开了名册。这一格把它们接到同一份判据上
        （`roster_addresses`，不是第二份实现）。

        返回 `(addr, gate)`：`gate` 为空 dict = 放行；非空 = 受控拒绝那三格（`refused` / `error` /
        `addressing`）。三态照旧：`roster_unavailable`（名册读不成）不是「这一条投给谁」的拒绝，也
        「不是」"名册校验通过"。`to_task_id` 给了就按绝对编号寻址（同名多实例时不会歧义）。

        2026-10-22（fail-closed 的边界）：名册不可用时这几条通道照旧放行 —— 请代唤 / 定义报文 /
        步数上报的收件人是运行期解析出来的父（结构上只有那一个），手稿的角色级收件人靠协作边；
        它们不靠名册挑人，掐死它们等于把整条通信一起停掉（业主明说保留）。私聊那一档才受控拒绝
        （`_do_message` 只看 `refused`）。放行时读数经 `delivery_addressing` 收拾过：
        `refused` / `error` 挪进 `roster_probe`，成功的一步里不许留着「被拒」。
        """
        addr = self._address_of(str(to_task_id or to))
        if str(addr.get("refused") or "") == "roster_unavailable":
            return delivery_addressing({}, addr), {}
        if str(addr.get("refused") or "") and str(to_task_id or "") \
                and str(to_task_id) != str(to):
            # 绝对编号没落在名册上 ⇒ 退回按「写法本身」再判一次（三态：这一步不吞问题）。
            # 为什么必须有这一步：收件人是主控 M（顶层那一档）时，调用方手里那个
            # `parent_task_id` 指的其实是"这一趟自己那一行"，拿它去寻址只会得到一个假的
            # `not_in_roster` —— 真机上就是"请代唤"发不出去
            # （判据 `test_agent_loop.py::test_a_forbidden_edge_becomes_a_relay_request_to_the_conductor`）。
            alt = self._address_of(str(to))
            if not str(alt.get("refused") or ""):
                addr = alt
        if not str(addr.get("refused") or ""):
            return addr, {}
        return addr, {"refused": str(addr.get("refused") or ""),
                      "error": str(addr.get("error") or ""),
                      "addressing": addr,
                      "candidates": [str(x) for x in (addr.get("candidates") or [])]}

    def _message_legacy(self, payload: Mapping[str, Any], to: str,
                        reply_to: str) -> dict[str, Any]:
        """按名字发的那条老路（判据的"改前行为"对照物；生产侧没有调用点）。

        `_do_message` 名册不可用是受控拒绝（fail-closed），不再回退到这里；保留函数是
        为了让判据拿它逐字对照旧行为（`test_roster_registration_holes` 量 `to="ALL"`
        那一支）。`ALL` 今天只有历史含义（读侧折算），不是一条活通道。
        """
        if to and not _is_all_recipient(to) and to not in (*S.ROLES, S.CONDUCTOR_ROLE,
                                                           "user", "用户"):
            return self._message_by_name(payload, to)
        return self._message_by_channel(payload, to, reply_to)

    def _do_message(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """`message` 形状的寻址与投递（「只有名册上的编号能通话」）。

        解码层按名册名 / 绝对编号解析过 `to` 时（payload 带 `roster_addressing`，见
        `_decode_shape` 的 `message` 那一支），`to` 已经是那个成员的角色、原写法留在
        `roster_addressing["written"]` 里。这一档「按原写法再问一次名册」（同一份判据、
        同一份上下文 ⇒ 读数就是那条地址的读数），然后投角色收件箱：收件箱是按角色收的，
        把 `B1` 原样当 `to` 写进去会得到一条没有任何进程读得到的留言。读数仍然带
        `how=parent/child`（名册判据通过），所以"按名册名发的角色留言"在盘上看得出来
        是哪一种落点。

        这一档的判据链与"按角色名发"逐字相同（先协作边、再回执）：`to` 已经是收件箱
        认得的角色，闸门就是那道闸。名册只回答"这个写法是哪个角色"，不另开一条投递
        通道 —— 两种落点（角色收件箱 / 实例板项）的区别在读数上看得见：
        `addressing.how` 都是 parent/child（名册判据通过），而这一档的 `channel`
        是角色通道。`via_roster` 只认那一次现读的名册：payload 里的 `written` 只是
        "原写法"的指针，它自称的东西不算数。

        收件人的三种写法各有各的处置，判据仍然只有 `roster_addresses` 那一处，
        这一层只读它的结论：

        1. 名册名或绝对编号 ⇒ 只投那个成员（读数 `addressed_by=roster_name` / `task_id`）；
        2. 角色代号、而该角色在册恰好一个 ⇒ 兼容解析到那一个（读数
           `addressed_by=role_fallback`），不因为"写法旧"就拒掉；
        3. 角色代号、而该角色在册多个 ⇒ 受控拒绝 `ambiguous_in_roster` 并点名那几个
           名册名（拒信里给改写法）；在册 0 个 ⇒ 受控拒绝 `not_in_roster` 并列出
           "你能通话的是"。两档都不许静默挑一个、也不许静默丢弃。
        """
        to = str(payload.get("to"))
        reply_to = str(payload.get("reply_to") or "")
        marker = payload.get("roster_addressing")
        written = str(marker.get("written") or "") if isinstance(marker, Mapping) else ""
        # `ALL` 在寻址之前就拒：先说"收件面不存在"，而不是给一个
        # `not_in_roster` 伪读数（判据见 `_broadcast_retired_refusal`）。
        _retired = _broadcast_retired_refusal(to=written or to, shape="message")
        if _retired:
            return _retired
        # ---- 寻址：先问名册
        #
        # 判据只有一处（`roster_addresses`），"发给谁"的结论进读数 `addressing`
        # （三态：读成了 / 不在名册 / 读不成）。不用"`to` 像不像角色名"的字符串启发式：
        # 那会把名册「绕开」—— 角色名那一条路从不问名册，于是名册名在发消息这条路上
        # 用不上、同名多实例时行为未定义（谁都能读到）、退役的名字仍可被寻址。
        addr = self._address_of(written or to)
        how = str(addr.get("how") or "")
        via_roster = (bool(written) and how in ("parent", "child")
                      and str(addr.get("role") or "") == to)
        if written and not via_roster:
            # 原写法没有解析成 `to` 这个角色（载荷被改过 / 名册在两步之间变了）⇒
            # 按 `to` 重新问一次名册：不拿一个对不上的地址去投递。
            addr = self._address_of(to)
            how = str(addr.get("how") or "")
        # 权限先于路由：`to` 写成「角色名」时，
        # 那句拒信必须先说"没有协作边"，而不是"你要发给谁" —— 否则同一个越权会被
        # 读成一次寻址问题，而准入判据的唯一实现仍只有 `message_admission` 那一份。
        # 名册名 / 绝对编号不被解码层翻成角色之前不吃这一条（`_message_to_member`
        # 那条实例板项的路）；翻成角色之后它走的就是角色通道，与按角色名发同一条闸。
        if to.upper() in S.ROLES:
            not_allowed = message_admission(self.role, to, reply_to)
            if not_allowed:
                return {"message": "未发出", "to": to, "ok": False,
                        "error": not_allowed, "addressing": addr}
        refused = str(addr.get("refused") or "")
        if refused:
            return {"message": "未发出", "to": to, "ok": False, "receipt": "unknown",
                    "refused": refused,
                    "candidates": [str(x) for x in (addr.get("candidates") or [])],
                    "addressing": addr, "error": str(addr.get("error") or ""),
                    "note": (f"{addr.get('error')}（这一条没有落盘：`send_message` 没调、"
                             "板项没开 —— 受控拒绝不是「稍后再试」）")}
        # 名册不可用那一档没有回退（fail-closed）：
        # 它由上面那条 `refused` 拦下（`roster_addresses` / `_address_of` 给的是
        # `refused="roster_unavailable"`）。不用 `_message_legacy` 的回退：
        # 那句"说话不该被一次读失败挡住"在私聊上恰好是"不校验名册"，而名册规则的方向是收紧：
        # 已经有双边通话（父/子）、上行与手稿角色级通道，私聊没有非开不可的场合。
        if how in ("parent", "child") and via_roster:
            # 名册名 / 绝对编号已翻成角色 ⇒ 落角色收件箱（见本方法 docstring）。
            out = self._message_by_channel(payload, to, reply_to)
        elif how in ("parent", "child"):
            # 名册成员 ⇒ 落成"挂在收件人名下的板项"（只有它自己读得到，父不代读）
            out = self._message_to_member(payload, addr)
        else:
            # 用户 / 主控 M：原来的通道逐字不动。`ALL` 走不到这里 —— 它在上面那两道之前
            # 就被 `_broadcast_retired_refusal` 拒了；只剩判据用的老管道（`_message_legacy`）
            # 还能量到那一支。
            out = self._message_by_channel(payload, to, reply_to)
        out["addressing"] = addr
        return out

    def _message_to_member(self, payload: Mapping[str, Any],
                           addr: Mapping[str, Any]) -> dict[str, Any]:
        """投给名册上的一个成员（父或子）—— 落到它名下的一条板项。

        与 `_message_by_name` 的区别只有一处：这里「不再自己译码」 —— 名字 / 绝对编号 /
        角色名的解析已经在 `roster_addresses` 里做过，重复译码会让"判据说发给 A、实际
        投给 B"这种事在两条实现之间漂（本仓反复记过的同一种病）。
        """
        tid = str(addr.get("task_id") or "")
        name = str(addr.get("name") or tid)
        kind = str(addr.get("kind") or "")
        return self._deliver_to_instance(
            payload, name=name, tid=tid, role=str(addr.get("role") or ""),
            direction="上行" if kind == "parent" else "下行",
            how=f"名册成员（{kind}）")

    def _deliver_to_instance(self, payload: Mapping[str, Any], *, name: str, tid: str,
                             role: str, direction: str, how: str) -> dict[str, Any]:
        """往某个「实例」的板上开一条 `message` 项（唯一的投递实现）。"""
        if self.conductor is None:
            return {"message": "未发出", "to": name, "ok": False, "receipt": "unknown",
                    "note": "这一趟没有 conductor ⇒ 开不了收件人名下的板项（不是'已送到'）"}
        try:
            row = self.conductor._task(tid) or {}
        except Exception as exc:  # noqa: BLE001 —— 读不成要如实说，不许当"没有这一行"
            return {"message": "未发出", "to": name, "ok": False, "receipt": "unknown",
                    "note": f"台账里那一行读不成（{type(exc).__name__}: {exc}）⇒ 没投"}
        role = role or str(row.get("role") or "")
        subject = str(payload.get("subject") or "")
        body = str(payload.get("body") or "")
        item_id = self.conductor.open_item(
            kind="message", role=role or S.CONDUCTOR_ROLE, expects="ack", action="message",
            summary=subject or f"来自 {self.role} 的一条留言",
            called_by=self.role, parent_task_id=tid,
            depth=int(row.get("depth") or 1) + 1 if row else 2,
            input_key=f"message@{self.role}:{self.my_task_id or '-'}->{tid}")
        self.conductor.set_item_detail(item_id, (subject + "\n" + body).strip()[:400])
        return {"message": "已投递到收件人的板", "to": name, "to_task_id": tid,
                "item_id": item_id, "direction": direction, "channel": "roster",
                "receipt": "queued", "ok": True, "how": how,
                "note": ("这一条挂在收件人名下（板项），只有它自己会渲染到 —— "
                         "父不许代读（T20）。若它此刻没有在跑，板项会等着它下次进循环。")}

    def _message_by_name(self, payload: Mapping[str, Any], name: str) -> dict[str, Any]:
        """按名册名发一条（译码 → 落到收件人名下的板项）。

        `_do_message` 不走这里（判据在 `roster_addresses`）；它只有两个调用点：
        `_message_legacy`（判据拿来逐字对照旧行为的那条路）与判据文件对这条实现本身的
        直接调用（`tests/test_the_name_face_is_wired.py`）。`to="ALL"` 也不进这里：`ALL`
        是公共频道的历史写法（读侧折算），不是名册上的名字。
        """
        if self.secretary is None or self.conductor is None:
            return {"message": "未发出", "to": name, "ok": False, "receipt": "unknown",
                    "note": "这一趟没有秘书/conductor ⇒ 名册不在手上，译不出这个名字"}
        tid, problem = self.secretary.resolve_down(owner=self.my_task_id, name=name)
        direction = "下行"
        if problem:
            tid, problem = self.secretary.resolve_up(my_task_id=self.my_task_id, name=name)
            direction = "上行"
        if problem:
            return {"message": "未发出", "to": name, "ok": False, "receipt": "unknown",
                    "note": f"名册里没有 {name!r}（下行与上行都查过）⇒ 受控拒绝并点名：{problem}"}
        return self._deliver_to_instance(
            payload, name=name, tid=str(tid), role="", direction=direction,
            how="名册名（回退路）")

    def _message_by_channel(self, payload: Mapping[str, Any], to: str,
                            reply_to: str) -> dict[str, Any]:
        """用户 / 主控 M 那一档（以及判据专用的老管道）：留言落 `send_message`（append-only）。

        `ALL` 在代理的写入口已经走不到（`_do_message` 在寻址之前就受控拒绝）；这一格
        保留两条路：① `_message_legacy` 老管道（判据直接打它，量旧行为逐字不变）；
        ② 用户 / 主控 M 的私聊。下面描述 `is_all=True` 那一支的是**老管道的行为**，
        不是一条活通道。

        公共频道的可见面 = 发信人的直接子代理 ⇒ 发公聊必须带发信人的实例号，没有编号就受
        控拒绝（不许退回"全角色可见"—— 那等于随手一条公聊就是全树广播）。谁能走到这一支：只有
        `ALL` / 用户（以及名册名已翻成角色的 `via_roster` 那一档）；给某个代理的私聊走 `roster_addresses` +
        `_message_to_member`。名册不可用那一档不回退到这里（fail-closed，私聊受控拒绝）。
        这一支刻意不加名册校验：公共频道不是"给某个代理发消息" —— 它有自己的可见面判据（我名下的直接子代理）。
        公告栏：公共频道是公告栏，不是对话 —— 一条公聊
        里若点名了名册上的某个成员（名册名 / 绝对编号）并且带指令语气（`PUBLIC_DIRECTIVE_MARKS`）或显式收件人写法（
        `@F1` / `F1：` / `to=F1` / `给 F1`），它就是"对某个具体代理下指令" ⇒ 受控拒绝 `public_is_not_a_conversation`；
        其余公聊照发，但记录上带 `board_kind="bulletin"`。为什么必须机械可判：公聊进的是角色级收件箱（`to == role` 才
        进），所以"公告栏里点名某人"会被那个角色的所有实例读到。

        这一档的判据只有一处：`is_all = (to == ALL)` —— 台账号闸、公告栏判据、`channel` 读数、
        `board_kind` 与回执面全从它取（五处各自跟一个常量比一遍，等于同一件事五份判据）。
        """
        to = _legacy_all(to)
        is_all = to == ALL
        # 准入判据只有一份（模块级 `message_admission`）：这里与秘书那一侧都调它。
        not_allowed = message_admission(self.role, to, reply_to)
        if not_allowed:
            return {"message": "未发出", "to": to, "ok": False, "error": not_allowed}
        if is_all and not str(self.my_task_id or ""):
            return {"message": "未发出", "to": to, "ok": False, "refused": "no_task_id",
                    "error": ("这一趟没有台账号 ⇒ 不发公共频道：它的可见面是"
                              "『发信人的直接子代理』，没有发信人编号就没人能判断"
                              "该不该看见这一条（业主 T20/T21）"),
                    "receipt": "unknown"}
        # 公告栏判据（见 docstring）：点名 + 指令语气 ⇒ 这不是公告，是对某个代理下指令。
        #
        # 判据本体只有一处（`_public_face_refusal`）：这一支与秘书的发出口都调它 ——
        # 只住在这里时，同一份内容走 `handoff(to=ALL)` 就绕过去了。
        #
        # 一句明确的口径：框架通报（`by_framework=True`，叫停那一路）与用户插话
        # 不受这条判据限制 —— 它们不是"代理在对话"，是框架/人代表全树说话
        # （听不到叫停的子孙会继续烧钱跑实验）。豁免落在 `_public_framework_exempt`
        # 这一格、且是显式的：摘掉它，同文件的
        # `test_framework_notice_and_user_interjection_still_get_through` 当场红。
        board_kind = "bulletin" if is_all else ""
        by_framework = self._public_framework_exempt(payload)
        face_refusal = self._public_face_refusal(payload, to=to)
        if face_refusal:
            return {"message": "未发出", "to": to, "ok": False, "receipt": "unknown",
                    "board_kind": board_kind, **face_refusal}
        msg_id, problem = send_message(self.session_root, sender=self.role, to=to,
                                       subject=str(payload.get("subject") or ""),
                                       body=str(payload.get("body") or ""),
                                       reply_to=reply_to, sid=self.sid,
                                       from_task_id=str(self.my_task_id or ""),
                                       by_framework=by_framework,
                                       extra={"board_kind": board_kind} if board_kind else None)
        if problem:
            return {"message": "未发出", "to": to, "ok": False, "error": problem}
        where = "公共频道" if is_all else f"给 {to} 的私聊"
        # 回执三态："写进盘了"不等于"有人读"。
        #
        # 生产形态下只有 M 有 LLM 循环，A–H 是确定性动作 ⇒ 发给它们的留言没有任何进程
        # 会读；把回执写成 `ok: True` + "收件人下次运行时会看到它"是一句假话。
        #
        # 公聊那一档（S6-a）：读者就是我名下的直接子代理 ⇒ 一个都没有时
        # 如实回 `no_reader`（"展开了"绝不等于"有人读到了"）。
        receipt, reader_note = self._receipt_for(
            to, child_count=(self._my_children_count() if is_all else None))
        return {"message_sent": msg_id, "to": to, "channel": where,
                "board_kind": board_kind,
                "receipt": receipt, "ok": receipt != "no_reader",
                "note": reader_note}

    def _public_addressee(self, payload: Mapping[str, Any]) -> str:
        """公聊里"点名某个名册成员 + 指令语气"⇒ 返回那个成员（否则空串）。

        判据本体在 `_message_by_channel` 那一支（拒/放行）；这里只做机器可判的那一半：

        1. 名册（父 ∪ 子）里有成员的名册名或绝对编号出现在 subject/body 里；
        2. 并且满足下面任一条：
           - 显式收件人写法：`@F1` / `F1:` / `F1：` / `to=F1` / `给 F1`；
           - 指令语气词（`PUBLIC_DIRECTIVE_MARKS`）。

        名册读不成（无秘书 / 读失败）⇒ 返回空串：这一格"没查成"不许当成"查过了没问题"，
        但也不许因此把整条公聊拒掉 —— 它由 `board_kind="bulletin"` 的标注兜底。
        """
        if self.secretary is None or not str(self.my_task_id or ""):
            return ""
        try:
            members, problem = _callable_members(self.secretary, owner=str(self.my_task_id))
        except Exception:  # noqa: BLE001 —— 判不了 ⇒ 不拒（标注那一路兜底）
            return ""
        if problem:
            return ""
        text = f"{payload.get('subject') or ''}\n{payload.get('body') or ''}"
        for m in members:
            for token in (str(m.get("name") or ""), str(m.get("task_id") or "")):
                if not token or token not in text:
                    continue
                if any(f in text for f in (f"@{token}", f"{token}:", f"{token}：",
                                           f"to={token}", f"给{token}", f"给 {token}")):
                    return token
                if any(mark in text for mark in PUBLIC_DIRECTIVE_MARKS):
                    return token
        return ""

    def _public_framework_exempt(self, payload: Mapping[str, Any]) -> bool:
        """公告栏判据的显式豁免位（口径只有一句，写在 `_public_face_refusal` 的判据本体里）。

        取的是框架自己落的那一格（`by_framework`），不是模型能写出来的东西：
        `_decode_shape` 的 `message` 白名单只带 `to` / `subject` / `body` / `reply_to`
        ⇒ 代理把这一格塞进载荷也到不了这里；真机上的框架通报
        （`conductor_tools` 的叫停）走 `send_message(by_framework=True)` 那条直路。
        """
        return bool(payload.get("by_framework"))

    def _public_face_refusal(self, payload: Mapping[str, Any], *,
                             to: str = "") -> dict[str, Any]:
        """公告栏判据的唯一一份实现：`public_is_not_a_conversation` 只在这里产生。

        返回 `{}` = 放行；非空 = 那条受控拒绝（`refused` / `named` / `error` / `note` 四格）。

        判据三条（机械可判，判点本体在 `_public_addressee`，这里不抄第二份）：
        `to` 是公共频道（`ALL`，legacy 写法也算）＋ 正文点名了名册成员 ＋ 指令语气
        ⇒ 这不是公告，是对某个具体代理下指令。

        两处调用点（2026-10-26 之前只有前一处，于是 `handoff(to=ALL)` 不过这道判据 ——
        同一份内容换个通道就绕过去了，真机手稿 000000 就是那么出去的）：
        - `_message_by_channel`：投递前；
        - `_recipient_face` → `Secretary.judge_recipient_face`：秘书发出口，两条通道共用。

        框架通报（`by_framework=True`）不受它限制：叫停那一路必然点名 + 用指令语气，
        豁免落在 `_public_framework_exempt`，摘掉它同文件的负控当场红。
        """
        want = str(to) if str(to) else str(payload.get("to") or "")
        if not _is_all_recipient(want):
            return {}
        if self._public_framework_exempt(payload):
            return {}
        named = self._public_addressee(payload)
        if not named:
            return {}
        return {"refused": "public_is_not_a_conversation", "named": named,
                "error": (f"这是在公告栏里点名 {named} 下指令 ⇒ 受控拒绝："
                          f"{ALL} 是公告栏，不是对话（公告不构成对某个具体代理的指令）。"
                          "要指定收件人请用名册编号发一条私聊"
                          "（`message.to` 写名册名或绝对编号）。"),
                "note": ("这一条没有落盘：公聊进的是角色级收件箱，"
                         "点名会让那个角色的所有实例都读到 —— 那不是对话")}

    def _recipient_face(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """发出口要判"内容与收件面相符"时读的那一份面（`Secretary.judge_recipient_face` 的输入）。

        三格：名册成员（父 ∪ 子，`_callable_members`）、公告里点名了谁（`_public_addressee`）、
        公告那条拒信本体（`_public_face_refusal`）。三条判据本体都在本模块，这一格只把它们
        读成一份 `secretary.py` 用得上的读数 —— 与 `admission=message_admission` 同一种注入，
        秘书那一侧不抄第二份判据。

        三态：名册读不成 ⇒ `checked=False` + `problem`（秘书据此报"这一格判不了"，不是
        "相符"）。任何异常都折成这一档：读数没接上时既不许把一条稿子放过去，也不许凭空拦它。
        """
        face: dict[str, Any] = {"checked": False, "problem": "", "members": [],
                                "named": "", "public_refusal": {}}
        try:
            members, problem = _callable_members(self.secretary,
                                                 owner=str(self.my_task_id or ""))
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"名册是空的"
            face["problem"] = f"名册读不成（{type(exc).__name__}: {exc}）"
            return face
        face["members"] = [dict(m) for m in members]
        if problem:
            face["problem"] = str(problem)
            return face
        try:
            face["named"] = self._public_addressee(payload)
            face["public_refusal"] = self._public_face_refusal(payload)
        except Exception as exc:  # noqa: BLE001 —— 判不了 ⇒ 这一格没查成（不替它判）
            face["problem"] = f"公告判据没跑成（{type(exc).__name__}: {exc}）"
            return face
        face["checked"] = True
        return face

    def _my_children_count(self) -> int | None:
        """我名下直接子实例的个数（`None` = 这一格没读成，不许当 0）。"""
        cond = self.conductor
        mine = str(self.my_task_id or "")
        if cond is None or not mine:
            return None
        look = getattr(cond, "_children_of", None)
        if not callable(look):
            return None
        try:
            return len(list(look(mine)))
        except Exception:  # noqa: BLE001 —— 读不成 ⇒ None（"没读成"不是"没有子代理"）
            return None

    def _receipt_for(self, to: str, *, child_count: int | None = None) -> tuple[str, str]:
        """这条留言的收件人有没有读者。返回 `(receipt, 一句话说明)`。

        三态（不许折平）：
        - `"queued"`：收件人有 LLM 循环 ⇒ 它下次进循环时会读到（今天只有 M 与
          `--drive`/`--subagents` 点过的那些）；公聊那一档的读者是我名下的直接子代理
          （`child_count > 0`，S6-a）；
        - `"no_reader"`：收件人没有循环（或公聊而我名下没有子代理）⇒ 这条留言不会有
          任何进程读它（写进盘了，但那是"存着"，不是"送达"）；
        - `"unknown"`：看不见接线表 / 看不见我名下的子代理 ⇒ 如实说不知道，
          不许按乐观猜成 `queued`（本仓的三态纪律）。
        """
        to = _legacy_all(to)
        if to == ALL:
            if child_count == 0:
                return "no_reader", ("我名下没有直接子代理 ⇒ 这条公共频道留言不会有任何"
                                     "进程读它（业主 T21：公聊的可见面就是我的直接子代理）")
            if child_count is None:
                return "unknown", ("看不见我名下的直接子代理 ⇒ 这条公聊有没有读者判不了："
                                   "『不知道』不许折成『送到了』")
            return "queued", (f"公共频道：我名下的 {child_count} 个直接子代理下次进循环时"
                              "会读到它 —— 要覆盖全树，得逐层向下转发（业主 T21）")
        loops = getattr(getattr(self.conductor, "backend", None), "loops", None)
        if isinstance(loops, Mapping):
            has_reader = any(str(k[0]) == to for k in loops if isinstance(k, tuple) and k)
            if has_reader:
                return "queued", f"{to} 有 LLM 循环 ⇒ 它下次进循环时会读到"
            return "no_reader", (f"{to} 没有 LLM 循环（确定性动作）⇒ 这条留言不会有任何进程读它；"
                                 "要送达就交给它的父，由父在步边界转达（业主 T13）")
        return "unknown", ("看不见接线表（本实例没有 backend 句柄）⇒ 无法判断收件人有没有读者："
                           "『不知道』不许折成『送到了』")

    def _outbound_hook(self, shape: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        """发件钩子（A 线：秘书职责 1 格式内容优化 + 2 委派评估）。

        位置：委托离开本体之前（`_execute` 之前）。它是同步的（本体在等），
        产物却是"建议 + 并列候选"而不是改写后的载荷 —— 秘书不替本体表态，
        也不静默修实质缺陷（`draft/53` §2 的两条红线）。所以这里把读数并进结果，
        真正发出去的仍然是模型自己那一份。

        fail-open（`draft/53` §9.7）：超时/出错 ⇒ 原样放行 + 留痕。
        阻塞一条委托比放行更贵 —— 那正是 #1。所以任何异常都变成结果里的一格，
        绝不中断这一次循环。
        """
        if self.secretary is None or shape not in SECRETARY_OUTBOUND_SHAPES:
            return {}
        # `ALL` 在秘书那一道之前就拒：拒因码只有一条，与正文写了什么无关
        # （判据见 `_broadcast_retired_refusal`）。
        if shape in ("handoff", "message"):
            _retired = _broadcast_retired_refusal(to=str(payload.get("to") or ""),
                                                  shape=shape)
            if _retired:
                return {"_broadcast_retired": _retired}
        out: dict[str, Any] = {}
        # 本实例自己的根：`optimize_outbound` 与 `assess_delegation` 两处兜底都读它，
        # 取一次（_attribute 是纯属性，读在 try 外不会把异常从 fail-open 里挤出去）。
        base = str(self.workspace_root or "")
        try:
            # `admission` 是依赖注入：秘书要判 `message` 的协作边，判据本体在
            # 本模块（`message_admission`）—— 传进去而不是让 `secretary.py` 自己抄一份。
            # `face` 同一种注入（业主 2026-10-26「秘书处理将发出的信息时，要看内容是否与
            # 接受面相符」）：名册与公告那两条判据本体也都在本模块，秘书只拿读数。
            face_note = (self._recipient_face(payload)
                         if shape in ("handoff", "message") else {})
            got = self.secretary.optimize_outbound(shape, dict(payload),
                                                   admission=message_admission,
                                                   face=face_note,
                                                   base=base)
            out["alarms"] = list(got.get("alarms") or [])
            out["fail_open"] = bool(got.get("fail_open"))
            if got.get("problem"):
                out["problem"] = str(got["problem"])
            # ---- 发出口的第二件事：内容与收件面相符吗（秘书判的结论原样带出去）。
            # `_recipient_face` 是钩子与循环之间的承载键（与 `_washed_payload` 同族）：
            # 循环取完就 pop，按它决定这一步执不执行；角色读到的是循环按它摆出来的
            # `refused` / `error` 那两格。
            got_face = got.get("face")
            if isinstance(got_face, Mapping):
                out["_recipient_face"] = dict(got_face)
            # ---- S1g：洗格式的读数 + 真正要发出去的那一份。
            #
            # `_washed_payload` 用一个下划线打头的键承载（本模块内部用）：
            # 它不并进这一步的结果 —— 结果里只看 `wash`（三态 + 动了几格），
            # 全文在台账的 `before`/`after` 两格里（那份才是给人逐格看的）。
            got_wash = got.get("wash")
            wash = got_wash if isinstance(got_wash, Mapping) else {}
            out["wash"] = {"checked": bool(wash.get("checked")),
                           "washed": bool(got.get("washed")),
                           "refused": str(wash.get("refused") or ""),
                           "reason": str(wash.get("reason") or "")}
            out["changes"] = [dict(x) for x in (got.get("changes") or ())]
            out["_washed_payload"] = got.get("after")
            # ---- 两段式（业主 2026-10-21）：这一格是"这次派活该执行哪一份"的受控读数 ——
            # 要么是一条请示（`outcome=wash_proposed` + `proposal_id` + diff），
            # 要么是一次确认/拒绝的结论（`accepted` 真/假），要么是"编号不成立"的受控拒绝。
            # 循环取完就 pop 掉，然后按它决定：执行 washed / 执行 original / 谁都不执行。
            got_proposal = got.get("wash_proposal")
            if isinstance(got_proposal, Mapping):
                out["wash_proposal"] = dict(got_proposal)
            # ---- S1g-2：面适配读数（业主 2026-10-09「"超越职责"的一个主要可能是
            # 无法在被分配的读写面内完成任务，这个秘书也要帮忙看」）。
            # `base` 传本实例自己的根：子代理那一趟它的根是它的面，父视角的基准
            # 必须跟着走（否则"父视角有、面内没有"这一档会算错）。
            surface = got.get("surface")
            surface_ok = isinstance(surface, Mapping)
            out["surface_fit"] = dict(surface or {}) if surface_ok else {}
            # ---- 能力面那一维（业主 2026-10-14：「秘书侧……评估派发出的任务能否由
            # 子代理及子代理的出边共同完成」）。与 `surface_fit`（路径面）各判一维：
            # 这一条说"谁能做"（`in_self` / `via_edges` / `unreachable` / `unknown`），
            # 那条说"在哪做"。两条都是读数，都不替父改主意。
            if surface_ok:
                out["reach_fit"] = dict(surface.get("reach") or {})
                reach_bad = surface.get("reach_bad")
                if reach_bad:
                    out["reach_bad_targets"] = list(reach_bad)
                    out["reach_reason"] = str(surface.get("reach_reason") or "")
            if wash.get("refused"):
                # 硬拒：一次派活连"派给谁/做什么"都不全 ⇒ 不执行、不评估、不协商。
                return out
            if (out.get("_recipient_face") or {}).get("fits") is False:
                # 内容与收件面不符（业主 2026-10-26）⇒ 这一条不出去：不评估、不协商 ——
                # 那两件事判的是"这活该怎么派"，而这份稿子在写盘之前就被退回了本体。
                return out
        except Exception as exc:  # noqa: BLE001 - fail-open：秘书坏了不许打断本体
            out["fail_open"] = True
            out["problem"] = f"{type(exc).__name__}: {exc}"
        if shape == "summon":
            try:
                to = str(payload.get("role") or "")
                action = str(payload.get("action") or "")
                raw_params = payload.get("params")
                key = str(payload.get("input_key") or "") or _summon_key(
                    action, dict(raw_params or {}))
                dups: list[dict[str, Any]] = []
                if self.conductor is not None and hasattr(self.conductor, "duplicate_candidates"):
                    dups = self.conductor.duplicate_candidates(to, action, key)
                out["assessment"] = self.secretary.assess_delegation(
                    to=to, action=action, params=dict(raw_params or {}),
                    input_key=key, duplicates=dups,
                    # S1g-2：复用已有子代理时它的面是已知的（名册那一格）
                    # ⇒ 面适配那一维判得最准；新起一个时槽位还没分（判得了
                    # "越界"与"父视角有、面内没有"两档）。
                    reuse=str(payload.get("reuse") or payload.get("name") or ""),
                    # 派活原文（业主 2026-11-13 R2）：D 的秘书要审"这一条是不是一个
                    # 研究方向"（`dispatch_fit`），而它判的就是这一段话。不传就等于
                    # 让秘书拿空材料去判 —— 那一问会退化成"没查成"，提醒也就没了。
                    task=str(payload.get("task") or ""),
                    base=base)
            except Exception as exc:  # noqa: BLE001 - 同上
                out["assessment_fail_open"] = f"{type(exc).__name__}: {exc}"
            # `R2b-⑲`：协商（职责 2 的"给出重新安排建议并协商"）—— 评估摆了同 key 的既有
            # 终态行、或结论是"建议重排/重复"时，秘书与对方的秘书协商；同一处再犯
            # （第二轮）⇒ `negotiate` 自己给出"上报本体"，这一格就把它摆出来（不静默）。
            try:
                verdict = str((out.get("assessment") or {}).get("decision") or "")
                if dups or "重排" in verdict or "重复" in verdict:
                    point = f"{to}.{action}（input_key={key or '无'}）"
                    seen = getattr(self, "_negotiated_points", None)
                    if seen is None:
                        seen = self._negotiated_points = {}       # type: ignore[attr-defined]
                    rounds = tuple(seen.get(point) or ())
                    rec = self.secretary.negotiate(with_role=to, point=point, rounds=rounds)
                    seen[point] = tuple(list(rounds) + [rec])
                    out["negotiation"] = rec
                    if rec.get("escalate_to_body"):
                        out["escalate_to_body"] = {
                            "why": "协商两轮仍未收敛 ⇒ 这一条上报本体（不许静默）",
                            "record": rec}
            except Exception as exc:  # noqa: BLE001 - 协商坏了不许打断派活
                out["negotiation_fail_open"] = f"{type(exc).__name__}: {exc}"
        return out

    def _inbound_hook(self, heard: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """收件钩子（A 线：秘书职责 4 委托加工 + 3 闭环提醒）。

        位置：委托进入本体之前（`_hear()` 拿到的新消息交给本体之前）。
        产物是"按本角色定位补的一段上下文"（`addendum`），原文一字不动 ——
        不加码不减码（`draft/53` §2），且原文与加工后并列留痕（`draft/55` §5.1）。

        fail-open 与发件钩子同一条纪律。
        """
        if self.secretary is None or not heard:
            return {}
        reworked: list[dict[str, Any]] = []
        for item in heard:
            try:
                reworked.append(dict(self.secretary.rework_inbound(dict(item))))
            except Exception as exc:  # noqa: BLE001 - fail-open
                reworked.append({"item": dict(item), "addendum": "",
                                 "problem": f"{type(exc).__name__}: {exc}", "fail_open": True})
        out: dict[str, Any] = {"reworked": reworked}
        # `R2b-⑲`：手稿通道的"摘要"也要有生产落点 —— 收件这一刻让本体看到最近几份交接
        # （`handoffs_digest` 只读；读不到就如实报"没读成"，不折成"没有交接"）。
        try:
            digest = str(self.secretary.handoffs_digest() or "")
            out["handoffs_digest"] = digest
            if not digest.strip():
                out["handoffs_digest_note"] = "手稿通道读成了、最近没有交接（不是没读成）"
        except Exception as exc:  # noqa: BLE001 - fail-open
            out["handoffs_digest_problem"] = f"{type(exc).__name__}: {exc}（这一格没读成）"
        return out

    def _stamp_h_review_axis(self, run: "AgentLoop.LoopRun") -> str:
        """H 这一趟最后一份审校报告的裁决回写到 `documents` 的审核轴（R9FIX-D9）。

        ## 为什么写在这里，而不是 `review.report` 里

        `review.report` 的契约是「只写一个报告文件，不碰任何数据表」
        （`tests/test_review_report_writes_back_verdict.py`）—— 它一旦写 `documents`，
        `capabilities.assert_capabilities` 的只读例外写集就会对不上（那条登记在禁改区）。
        所以由框架在 H 这一趟收尾时，按 H 自己那份报告的裁决、用 H 的身份写：
        H 的工具面仍然一个写工具都没有。

        ## 判词挂读到的那一版

        只在三种条件同时成立时写：① 这一趟真有 `review.report` 且裁决是
        accepted/rejected；② 报告钉的 `revision_hash` 与 `documents` 现行 claims 的
        现算 hash 逐字相同（G 在报告之后又改过 ⇒ 不写，判词不盖到新版上）；
        ③ 这一行现在的 `review_verdict` 是空串（G 的 revise 已清掉旧版判词）。
        ③ 是"别覆盖这一趟 `verify_fixes` 刚写的那一版"的护栏。

        ## 2026-11-19（R10FIX-D6）：没有 `review.report` 时按 open findings 更新阴性判词

        改前这一格只有一条路：这一趟必须真有一份 `review.report`。而 H 完全可能
        最后一趟只补一条手工 finding（真机 lp-ball-10 的 `t-000189` 就是这样）⇒
        `documents.reviewed_at` 停在"上一条判词"的时刻、比最后一条 open finding 还早，
        收工门于是报「有 open findings 而这一版没有复审记录」。所以 `review.report`
        那一支没写成时落到 `_stamp_open_finding_axis`（只写「有毛病」、幂等、时刻取
        finding 自己的 `created_at`）；阳性判词仍只走报告与签名链（判词挂读到的那一版）。

        返回一句读数（空串 = 这一趟没有可回写的判词）。
        """
        if str(self.role) != "H" or self.store is None:
            return ""
        data: dict[str, Any] = {}
        for step in reversed(list(run.steps)):
            if str(getattr(step, "shape", "") or "") != "tool":
                continue
            payload = step.payload if isinstance(step.payload, Mapping) else {}
            if str(payload.get("name") or "") != "review.report":
                continue
            result = step.result if isinstance(step.result, Mapping) else {}
            if result.get("ok") is False:
                continue
            inner = result.get("data")
            if isinstance(inner, Mapping) and str(inner.get("doc_id") or ""):
                data = dict(inner)
            elif str(result.get("doc_id") or ""):
                data = dict(result)
            break
        if data:
            written = _write_report_axis(
                self, data, run_started=str(getattr(run, "started_at", "") or ""))
            if written:
                return written
        # ---- 这一趟没有可回写的报告判词（或它没写成）：新落的 open finding 本身就是
        # 「这一版仍有缺陷」的判词（R10FIX-D6，判据见 `_stamp_open_finding_axis`）。
        return _stamp_open_finding_axis(self)

    def _ensure_status_report(self, run: LoopRun) -> str:
        """M 收工前保证有一份状态报告落盘（模型没调就框架补落）。返回一句读数（空 = 不用管）。

        为什么必须有这一格（T1 第 18 趟实测）：`draft/38` §7 第三组判据里"M 的状态报告落盘"是一格过程判据，
        而并表之后重跑的 T1 两趟（`t1w`/`t1x`）实测：M 派了活、也收了工，却一次都没调
        `conductor.status_report` —— 工具在它的面上（注册表 83 件含它）、提示词里也写着，只是那句原先只说"用
        户问『现在什么情况』时用"；补一句"收工前也落一份"之后仍然没调（收尾序列被 `conductor.closing` 占满）。
        所以这一格与 `_emit_settlement` 同族：框架保证"有"，模型保证"内容"。

        三态（要能分辨"模型落的"与"框架补的"）：模型这一趟调过（盘上有本趟产生的 `STATUS-*`）⇒ `""`（一个字
        都不动）；没调 ⇒ 框架补落一份 + 一句读数（`written_by=framework` + 两份文件名）；补落失败 ⇒ 一句读数
        写清失败原因（不许当成"报告已落盘"）。
        """
        if self.role != S.CONDUCTOR_ROLE or self.store is None:
            return ""
        # 2026-11-22（MIGRATION-LEFTOVER）：状态报告的缺省落点也只认一处真身
        # （`statusreport.status_report_paths` 的缺省 = `out/report`）。此前这里
        # glob 退役目录 `out/review` ⇒ 模型刚落的新落点报告看不见，框架会再补一份
        # （`tests/test_the_status_report_is_guaranteed.py` 的负控因此红）。
        from . import statusreport as SR

        out_dir = SR.status_report_paths(self.session_root)[0].parent
        started = time.time() - float(getattr(run, "elapsed_sec", 0.0) or 0.0)
        try:
            fresh = [p for p in out_dir.glob("STATUS-*")
                     if p.is_file() and p.stat().st_mtime >= started - 1.0]
        except OSError as exc:  # noqa: BLE001 —— 判不了要如实说
            return f"状态报告这一格没查成（{type(exc).__name__}: {exc}）"
        if fresh:
            return ""
        try:
            _, md, js = SR.write_status_report(self.store, self.session_root)
        except Exception as exc:  # noqa: BLE001 —— 补落失败要留痕，不许静默
            return f"状态报告补落失败（{type(exc).__name__}: {exc}）⇒ 这一格仍然没有落盘读数"
        return (f"状态报告：模型这一趟没调 conductor.status_report ⇒ 框架补落 "
                f"{md.name}/{js.name}（written_by=framework）")

    def _emit_settlement(self, run: LoopRun) -> str:
        """终态回报：每个任务跑完都必须有一条回报（业主 2026-10-08 T17）。返回一句读数。

        两层必须分开（DSH 的教训，`draft/85` §5.4）：通报由框架保证 —— 模型没写 `notify`（`run.handoffs` 为空）时，框
        架开一条 `kind="notice"` 的板项、body 逐字写「（它没有留下结论）」（对齐 DSH 的 `It left no closing message.`）
        ；内容由模型给 —— 模型写了就不补第二条（负控见 `tests/test_report_is_mandatory.py` 的"模型填了 ⇒ 恰好一条"）。
        三种"没做成"都如实返回一句读数，不静默：不是终态 / 没有 conductor 句柄 / 开项抛异常。
        收件人是谁（D89，2026-10-08 深夜修）：板项的 `parent_task_id` 口径是"收件人的编号"，所以子报给父时它必须是父的
        台账号、`role` 写父的角色 —— 改前写的是 `parent_task_id=self.my_task_id`（挂在自己名下），后果是父的
        `open_items_of(父的编号)` 里永远看不到"哪个子向我交差了"；现在用 `run` 里现算的 `parent_task_id` /
        `parent_role`。判据：`tests/test_report_is_mandatory.py` / `tests/test_children_and_parent_are_visible.py`（负
        控：换成自己的编号 ⇒ 红）。
        """
        #: 三档"不停在终态"都在这一行里：正在等用户（`waiting_for_user`）、
        #: 以及还没定论就让出（空串）。改前这里还有 `"max_steps"` 一格 ——
        #: 裁定 12-K 之后循环不再产生它（步数只上报、不收工），留着就是一个
        #: 永远不会为真的分支，所以按"死取值"删掉而不是注释掉。
        if not str(run.stop_reason or "") or run.stop_reason == "waiting_for_user":
            return ""          # 没停在终态（还在等用户 / 还没有定论）⇒ 它不是"跑完了"，不补通报
        if run.handoffs:
            return ""          # 模型自撰过 ⇒ 不补第二条（不许把模型的内容淹掉）
        if self.conductor is None:
            return ("终态回报没落板：这一趟没有 conductor 句柄"
                    "（`run_role` 会自动装配；裸构造的 `AgentLoop` 不会）")
        body = str(run.final or "").strip() or "（它没有留下结论）"
        # 收件人：父的台账号与角色（`run` 里算好的；替身/裸对象没有这两格时落回旧行为）。
        to_id = str(getattr(self, "parent_task_id", "") or self.my_task_id or "")
        to_role = str(getattr(self, "parent_role", "") or S.CONDUCTOR_ROLE)
        # ③：停机的正文先写收件人（`<收件人> 收：<发送者> 这一趟…`）—— 发送者的
        # `_stop_note` 里那个角色名是"谁这一趟"，直接搬进收件人的板项会让收件人
        # 读到"A 这一趟"却看不出这条是挂给自己的。判据：`tests/test_notify_body_names_the_recipient.py`。
        body = settlement_body_for_recipient(
            body, sender_role=str(self.role or ""), to_role=to_role)
        # 板项是收件人的子行 ⇒ 深度 = 收件人的深度 + 1（`verify` 的
        # `task_depth_discontinuous` 判这一条，实测：写成"我的深度"会让顶层那一趟红）。
        #   · 挂在真父名下（子这一趟）⇒ 父的深度 + 1 = 我的深度；
        #   · 顶层那一趟挂在自己名下 ⇒ 我这一行的深度 + 1（与改前逐字相同）。
        hangs_on_self = (not to_id) or to_id == str(self.my_task_id or "")
        item_depth = int(self.depth or 1) + (1 if hangs_on_self else 0)
        try:
            item_id = self.conductor.open_item(
                kind="notice", role=to_role, expects="ack",
                summary=f"{self.role} 已收工（{run.stop_reason}）", called_by=self.role,
                parent_task_id=to_id or None, depth=item_depth,
                input_key=f"notice@{self.role}:{self.my_task_id or '-'}",
            )
        except Exception as exc:  # noqa: BLE001 —— 回报没落成必须留痕，不许静默
            return f"终态回报没落板：{type(exc).__name__}: {exc}"
        # body 落在板上的 `detail` 位（甲形态七格里没有正文字段；正文的正式落点是
        # `handoffs.jsonl`，板项只是"有一条回报"这件事本身）。写进 detail 是为了
        # 读板的人能一眼看见结论或那句"它没有留下结论"。
        self.conductor.set_item_detail(item_id, body)
        # `task_id`（业主 2026-10-21「全面接入」第二步）：这一条是"哪个编号的哪一岗
        # 在报告收工"—— 它与 `agent_run_end` 是同一件事的两条落点（一条进板、一条进
        # 会话记录），编号口径必须同一份（`self.my_task_id`），否则读侧要把两条事件
        # 对起来时只能按 role 猜。
        SS.append(self.session_root, {"kind": "agent_settlement_item", "role": self.role,
                                      "task_id": str(self.my_task_id or ""),
                                      "item_id": item_id, "stop_reason": run.stop_reason,
                                      # 收件人也进读数：事后要能回答"这条通报是挂给谁的"（D89）
                                      "to_task_id": to_id, "to_role": to_role,
                                      "has_conclusion": bool(str(run.final or "").strip()),
                                      "sid": self.sid}, sid=self.sid)
        return f"终态回报已落板：{item_id}（框架通报；模型没填 notify）" + (
            # 父是谁没读成时这里必须接着说一句：否则读的人会以为"挂对了"
            f"；父是谁没读成（{getattr(self, 'parent_problem', '')}）⇒ 挂在这一趟自己名下"
            if (getattr(self, "parent_problem", "") and not str(
                getattr(self, "parent_task_id", ""))) else "")

    def _do_handoff(self, payload: Mapping[str, Any], *,
                    board_item: bool = True) -> dict[str, Any]:
        """写一份交接手稿 + 把"编号 + 一句简要描述"发给收件人（`draft/37` §134）。

        两件事一起做，因为它们是同一件事的两半：手稿是「内容」，留言是「通知」；让模型分两步做就会出现"写了手稿但对方
        不知道"（或反过来）的半截状态，而且用户点过名："就传个编号感觉有点尬，可以再附一句简要描述"。`to=ALL`（广播）2026-11-20
        已随通道面退场受控拒绝（`broadcast_retired`）：收件人必须是具体实例或主控 M 的本号；存储是追加式账本
        `work/handoffs.jsonl` 的一行（`draft/39` §C1：编号与那一行在同一把锁里分配）。

        A 线：执笔权已经移交给本角色的秘书（`draft/53` §2.1 / `draft/55` §3.2）。用户口径（2026-10-06）："由于所有信息
        交互都由秘书过一遍手，所以 handoffs 的增改查能力都该给秘书，智能体只保留『查』的能力。"落法：循环形状
        `handoff` 保留；写这一行的是 `self.secretary.handoff_add(...)`（`sender` 仍是本角色）；没装配秘书 ⇒ 不写并如实
        报错（"形状保留、写路径关闭"的判据就在这一支）。`manuscripts.read` / `manuscripts.list` 工具保留（这就是"智能
        体只保留查"）。

        ## `board_item=False`（D-68，2026-10-26）：派活通知不落收件人的板

        派活那条路（`_dispatch_notify` → 本方法）写的是"父把活交出去了"这份投递凭证：
        活本身已经是那次召唤的 `task`，手的正文在 `handoffs.jsonl` 里读得回全文，收件人
        此刻已经跑完了那一趟。把它落成收件人名下的 `queued` 板项，等于给一个已经离场的
        收件人留一条它这辈子读不到、也没人替得了的待办 —— 而 D-68 的销号门要求"板上有
        没消的就不许销号"（业主逐字：「task_board 没清，不准直接销号」）⇒ 那一支永远
        销不掉、`final` 永远记不下来。所以这一档改落一条 `agent_message` 事件
        （投递照旧有痕），不建 `tasks` 行。
        """
        to = str(payload.get("to") or "")
        # D-63（2026-10-24）：解码层把名册写法（名册名 / 绝对编号）翻成了角色的同时，
        # 把原写法留在 `roster_addressing.written` 里。寻址要问的是原写法 —— 问角色
        # 只会得到"落到角色通道"，而业主的口径是"写名册名就是写给那一个实例"。
        # 没有这一格（照旧按角色名 / M 写）时逐字走改前的路。
        _marker = payload.get("roster_addressing")
        written = str(_marker.get("written") or "") if isinstance(_marker, Mapping) else ""
        # 写任何东西之前先拒 `to=ALL`（半份状态比没写更贵；判据见
        # `_broadcast_retired_refusal`）。
        _retired = _broadcast_retired_refusal(to=written or to, shape="handoff")
        if _retired:
            return _retired
        # `summary` 是这一形状的正名（它就是进留言的那一句话）；`brief` / `title` 是旧名，
        # 仍然接受 —— 旧调用点、旧提示词与模型的历史习惯都不至于因此写不进去。
        one_line = (str(payload.get("summary") or "").strip()
                    or str(payload.get("brief") or "").strip()
                    or str(payload.get("title") or "").strip())
        why = str(payload.get("why") or "").strip()
        # ---- 收件人（业主 2026-10-19）：名册名 / 绝对编号这一档必须落在名册上
        # （判据与理由见 `_handoff_address`：手稿的收件人面是角色，名册给的是实例）。
        # 拒绝发生在写任何东西之前：半份状态（手稿写了、人没收到）比没写更贵。
        _addr, _gate = self._handoff_address(written or to)
        # 手稿那一行的收件人 = 名册解析出的角色（台账的口径）。只算一次（改前门口算
        # 一遍、写完再算一遍，两处一漂就会出现"回执里的收件人不是落库那个收件人"）。
        manuscript_to = str(_addr.get("manuscript_to") or to)
        channel = manuscript_to
        if _gate:
            return {"handoff": "未写成", "ok": False, "to": channel,
                    "refused": _gate["refused"], "candidates": (_gate.get("candidates") or []),
                    "addressing": _addr, "error": _gate["error"],
                    "note": ("这一条受控拒绝：手稿一行没写、留言一条没发"
                             "（受控拒绝不是「稍后再试」）")}
        if self.secretary is None:
            # 三问：哪条规则（交接手稿只能经本角色的秘书落行）、给了什么（这一次是
            # handoff）、下一步真的存在吗 —— **不存在**：装配不是模型能改的事。
            # 所以这里不教它去构造运行器（那是对模型说的实现符号名），只如实说
            # "这一笔没写 + 报给谁"，并要求它别换个写法反复重试。
            return {
                "handoff": "未写成", "ok": False,
                "error": ("这一行没写：交接手稿的执笔权在本角色的秘书那里（智能体只保留"
                          "『查』），而这一趟没有装配秘书 —— 这是框架接线问题，"
                          "不是你写的内容不合格。下一步：把这条拒信连同 task_id 报给 "
                          "M / 人；这一趟别再重发同一条 handoff（接线不变，结论也不变），"
                          "要交的内容先留在自己的 note 或草稿里。"),
            }
        try:
            # `R2b-⑲`：手稿通道的三件在生产面都要有落点 —— `add` 已接（上面那段），
            # `revise` 走"payload 带了 `revises`"这一支（订正某一号，旧行保留）。
            revises = str(payload.get("revises") or "").strip()
            if revises:
                rec = self.secretary.handoff_revise(
                    mid=revises, summary=one_line, body=str(payload.get("body") or ""),
                    task_id=self.my_task_id,          # ← 一实例一秘书：每行都要能对回实例
                    reason=why, note=str(payload.get("note") or ""))
            else:
                # 收件人的绝对编码（2026-10-26，Q2「发 / 收两栏要显示绝对编码」）：
                # 从「解析处」一路带进行里，读侧只做展示，不许自己拼。广播那一档
                # （`to_task_ids`）随 `to=ALL` 退场已删；旧行读侧照旧渲染。
                rec = self.secretary.handoff_add(
                    to=manuscript_to, summary=one_line, body=str(payload.get("body") or ""),
                    refs=list(payload.get("refs") or []), sid=self.sid or "",
                    task_id=self.my_task_id,          # ← 同上（真机 593 行缺这一格）
                    to_task_id=str(_addr.get("task_id") or ""),
                    to_task_ids=None,
                    note=str(payload.get("note") or ""))
        except Exception as exc:  # noqa: BLE001 - 执笔失败必须报错留痕，不许静默放行
            return {"handoff": "未写成", "ok": False,
                    "error": (f"秘书执笔失败（这一格不许静默放行，否则手稿会缺行）："
                              f"{type(exc).__name__}: {exc}")}
        summary = str(rec.get("summary") or "")
        # `R2b-⑲` 的"查"：先问一句"这件事是不是已经交接过"（`handoff_query` 的用途就是
        # 判重复委派）。只摆读数、不阻断 —— 重复与否归本体与秘书判断（机器不替它裁）。
        try:
            same = [r for r in self.secretary.handoff_query(to=manuscript_to,
                                                             sender=self.role)
                    if str(r.get("summary") or "").strip() == summary
                    and str(r.get("id") or "") != str(rec.get("id") or "")]
            dup_note: Any = {"count": len(same),
                             "ids": [str(r.get("id") or "") for r in same[:5]],
                             "note": ("同一个人、同一句话的交接已经有过 ⇒ 可能是一次重复委派"
                                      "（要不要合并/订正由本体或秘书判断）" if same else
                                      "查过了：没有同一句话的既有交接")}
        except Exception as exc:  # noqa: BLE001 - 查坏了不许带走这次交接
            dup_note = {"count": 0, "ids": [],
                        "problem": f"{type(exc).__name__}: {exc}（这一格没查成）"}
        shown = revises or str(rec.get("id") or "")
        notify_subject = f"手稿 {shown}：{summary}"
        notify_body = (f"[手稿 {shown}] {summary}"
                       + ("（订正行，旧行保留）" if revises else "")
                       + (f"\n（为什么找你：{why}）" if why else "")
                       + f"\n全文：`manuscripts.read(id=\"{shown}\")`"
                         f"（盘上 {rec.get('path')}）")
        notify_how = "role"
        if str(_addr.get("delivery") or "") == "roster" and board_item:
            # 名册成员 ⇒ 投到那个实例的板项（实例级）。改前这里对名册名也走
            # `send_message(to="D1")`，而收件箱是按角色收的 ⇒ 那条留言没有任何人读得到。
            deliv = self._message_to_member({"subject": notify_subject, "body": notify_body},
                                            _addr)
            msg_id, problem = str(deliv.get("item_id") or ""), (
                "" if deliv.get("ok") else str(deliv.get("note") or "投递没成"))
            notify_how = "roster"
        elif str(_addr.get("delivery") or "") == "roster":
            # 派活通知这一档（D-68）：不建板项，改落一条 `agent_message` 事件。
            # 理由见本方法的 docstring 末一节；投递照旧有痕，只是不再留一条清不掉的待办。
            msg_id, problem = send_message(
                self.session_root, sender=self.role, to=channel,
                subject=notify_subject, body=notify_body,
                sid=self.sid, from_task_id=str(self.my_task_id or ""))
            notify_how = "event"
        else:
            msg_id, problem = send_message(
                self.session_root, sender=self.role, to=channel,
                subject=notify_subject, body=notify_body,
                sid=self.sid, from_task_id=str(self.my_task_id or ""))
        return {"handoff": shown, "ok": not problem, "id": shown,
                "path": rec.get("path"), "to": channel, "brief": summary,
                "addressing": _addr, "notify_channel": notify_how,
                "revises": revises,
                "existing_same_summary": dup_note,
                "notified": msg_id if not problem else "",
                "error": problem,
                "note": (("收件人下次运行时会在收件箱里看到这条留言（派活通知不落板："
                          "见本方法 docstring 的 D-68 一节，它用 `manuscripts.read` 读全文）")
                         if notify_how == "event" else
                         ("收件人下次运行时（或本步之后）会在收件箱/板上看到编号；"
                          "它用 `manuscripts.read` 读全文"))}

    def _do_ask_user(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """问用户一个问题：默认「停着」等回答，而不是"超时之后继续"。

        | `state` | 结果给模型 | 循环 |
        |---|---|---|
        | `answered` | 原样把那句回答给它（含 `selected` / `custom`） | 继续 |
        | `refused` | 无人值守档：确定性拒绝（fail-closed） | 继续（一次普通工具结果） |
        | `pending` | 还停在等（`user_no_answer` 的含义变了） | 停：`stop_reason="waiting_for_user"` |
        | `cancelled` | 等待被当前轮次的取消信号中止 | 停：`stop_reason="ask_cancelled"` |
        | `""`（问题没落档） | 通道没通 | 继续（没有 qid 就没有人能答） |
        为什么 `refused` 不许停：它是无人值守这个设定本身的结论，不是"有人在等回答"（停了 CI 里没人续跑）。为什么
        `pending` 必须停且不许再发请求：提问的意义是"这个取舍只有人能定"，继续跑等于替人定了。
        """
        if self.role != S.CONDUCTOR_ROLE:
            # 人机通道归主控 —— 这是「运行时」协作纪律，出处是我们自己的设计：
            # `DESIGN-CONDUCTOR.md` §1.1「它是用户唯一面对的东西」（用户只对主控说话，
            # 主控召唤 A–H、再把结果汇总成人看到的东西），而
            # `capabilities.NON_SUMMONABLE = {"M"}` 让它在结构上成立（主控不可被召唤
            # ⇒ 永远是顶层入口）。
            #
            # 判据是「角色是不是主控」，不是「深度多大 / 有没有父任务号」：
            # 旧写法只看"被召唤"（`depth > 1 and my_task_id`），于是人工直接驱动
            # 单个角色（`agentflow run-agent D`，那被标成 depth=2 但没有父任务号）
            # 被当成顶层、可以问人 —— 而那与 §1.1 冲突：那条路是运维/测试路径，
            # 不是用户通道。未决问题出现在结果里，由操作者读。
            return {"asked": "", "ok": False, "problem": U.ASK_NOT_CONDUCTOR,
                    "note": ("人机通道归主控：用户只对主控说话。你不是主控 ⇒ 不许当面问用户，"
                             "把未决问题写进你的最终结果交回召唤者，由主控汇总给人。")}
        timeout = payload.get("timeout_sec")
        outcome = U.ask_user(
            self.session_root, role=self.role,
            question=str(payload.get("question") or ""),
            options=payload.get("options") or (),
            timeout_sec=(self.user_timeout_sec if timeout is None else float(timeout)),
            sid=self.sid, header=str(payload.get("header") or ""),
            multi_select=bool(payload.get("multi_select")),
            policy=self.ask_policy,
            # 取消的判据来自「发起的这一趟运行」自己的取消令牌（`cancellation.py`
            # 的协作式取消：谁发起、谁置位），不引入第二个全局开关。
            cancel_check=(lambda: bool(getattr(self.token, "cancelled", False))
                          if self.token is not None else False))
        if outcome.state == U.STATE_ANSWERED:
            return {"asked": outcome.qid, "answer": outcome.answer, "by": outcome.by,
                    "selected": list(outcome.selected), "custom": outcome.custom,
                    "ok": True}
        if outcome.state == U.STATE_REFUSED:
            return {"asked": "", "ok": False, "problem": outcome.problem,
                    "state": outcome.state,
                    "note": (outcome.note or "无人值守档：问用户被确定性拒绝。")
                            + "按最保守的做法继续，并把「这件事本该问用户但没人可问」"
                              "写进你的结论（不许自己替用户定这个取舍）。"}
        if outcome.state == U.STATE_PENDING:
            return {"asked": outcome.qid, "ok": False, "problem": outcome.problem,
                    "state": outcome.state, "waited_sec": round(outcome.waited_sec, 3),
                    "note": (outcome.note or "还停在等用户回答。")
                            + " 框架会停下这一趟等人答完再续跑；"
                              "绝不许把它当成用户同意，也不许在结论里假装问过了。"}
        if outcome.state == U.STATE_CANCELLED:
            return {"asked": outcome.qid, "ok": False, "problem": outcome.problem,
                    "state": outcome.state, "waited_sec": round(outcome.waited_sec, 3),
                    "note": (outcome.note or "等待被取消。")
                            + " 这一趟停在这里；取消不等于用户答过了。"}
        # 问题没能落档：这不是"停在等回答"（没有 qid 就没有人能答），也不是用户的意见。
        return {"asked": outcome.qid, "ok": False, "problem": outcome.problem,
                "note": (outcome.note or "问题没能落进用户频道。")
                        + " 按最保守的做法继续，并把这件事写进结论。"}

    def _do_note(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        path, problem = write_note(self.session_root, self.role,
                                   str(payload.get("text") or ""), sid=self.sid,
                                   instance=str(getattr(self, "instance", "") or ""),
                                   store=self.store,
                                   task_id=str(getattr(self, "my_task_id", "") or ""))
        if problem:
            return {"note": "没写成", "ok": False, "error": problem}
        return {"note_written": path, "ok": True}


# ------------------------------------------------------------------ 后端

#: 子循环的 `stop_reason` → 任务行的 `(status, outcome)`（唯一口径）。
#:
#: ## 为什么必须有这张表（D-09，2026-10-28 真机）
#:
#: `projects/paper-rewrite-78-backup` 那一趟里有三条子行是这样收的：
#:
#: ```
#: t-000008 G  run.stop_reason=model_unreachable → tasks.outcome=ok
#: t-000012 G  run.stop_reason=stop_file         → tasks.outcome=ok
#: t-000015 G  run.stop_reason=stop_file         → tasks.outcome=ok
#: ```
#:
#: 因为 `LlmBackend.call` 回的结果里既没有 `status` 也没有 `outcome`，而收行那一侧
#: （`conductor._end`）对"status=done 且没声明 outcome"的处置是"按有产出处理 ⇒ ok"。
#: 于是被用户叫停的、被断网打断的子代理，与真正交了差的子代理在台账上一模一样 ——
#: 父代理读 `conductor.board` / `ledger` 时读不出差别。
#:
#: 顶趟那条路是对的（`Conductor.finish_top_level_run`：`stop_reason=="final"` 才算 ok），
#: 这张表就是把它那条判据补到子循环这一侧，并按任务级词表（`TASK_OUTCOMES`）分三档：
#: 被叫停 ⇒ `cancelled`；没连上/没接线 ⇒ `failed`（行上必须带原因）；跑完了没结论 ⇒
#: `no_result`。只有 `final` 算 `ok`（判据 `tests/test_a_child_that_did_not_finish_is_not_recorded_ok.py`
#: 遍历 `STOP_REASONS` 逐档钉住这一条）。
#:
#: 没登记的理由一律 `no_result` —— 缺省不许是 ok：将来有人加一档 stop_reason 又忘了
#: 归类时，台账落"跑完了、没结论"，而不是凭空多一条"成功"。
LOOP_STOP_TO_TASK_OUTCOME: dict[str, tuple[str, str]] = {
    "final": ("done", "ok"),
    # ---- 被叫停（用户 / 父 / 预算）：它没干完，但也不是它干坏了。
    "stop_file": ("done", "cancelled"),
    "force_stop": ("done", "cancelled"),
    "budget": ("done", "cancelled"),
    "interrupted_by_parent": ("done", "cancelled"),
    "ask_cancelled": ("done", "cancelled"),
    # ---- 没干成（连不上 / 没认 key / 吃光输出 / 坏 JSON·坏参数连击 / 没接线）：
    #      这一族要 `failed` + `error`（`schema.Task.validate` 要求失败必须写原因）。
    "model_unreachable": ("failed", "failed"),
    "model_auth_failed": ("failed", "failed"),
    "model_timeout": ("failed", "failed"),
    "model_output_limit": ("failed", "failed"),
    "bad_json_limit": ("failed", "failed"),
    "bad_args_limit": ("failed", "failed"),
    "not_wired": ("failed", "failed"),
    # ---- 跑完了、但没给出结论。
    "no_progress_limit": ("done", "no_result"),
    "escalated": ("done", "no_result"),
    "final_refused": ("done", "no_result"),
    "waiting_for_user": ("done", "no_result"),
    "max_steps": ("done", "no_result"),
    "no_notify": ("done", "no_result"),
    # `crashed`（2026-11-02 起登记进 `STOP_REASONS`）：循环在落到自己的终态之前
    # 抛了异常 —— 台账按三档映射落 `done/no_result`。显式写出来而不是靠缺省：
    # 上表头那句性质是「每一个登记过的 stop_reason 都有一档」，判据按它遍历。
    "crashed": ("done", "no_result"),
    # ---- 这四档只活在 CLI 那一层（续跑/收工检查），子循环走不到；列在这里是为了让
    #      "每一个登记过的 stop_reason 都有一档"成为一条可判定的性质。
    "checkpoint_mismatch": ("done", "no_result"),
    "no_checkpoint": ("done", "no_result"),
    "already_finished": ("done", "no_result"),
    "resume_no_transcript": ("done", "no_result"),
}

#: 没登记过的 `stop_reason` 落这一档：跑完了、没结论（不是 ok）。
LOOP_STOP_DEFAULT_OUTCOME: tuple[str, str] = ("done", "no_result")


def task_outcome_of_loop_stop(stop_reason: str) -> tuple[str, str]:
    """子循环的停止理由 → 任务行的 ``(status, outcome)``（口径见上面那张表）。"""
    return LOOP_STOP_TO_TASK_OUTCOME.get(str(stop_reason or ""), LOOP_STOP_DEFAULT_OUTCOME)


@dataclass
class LlmBackend:
    """把登记过的 (角色, 动作) 交给 LLM 循环，其余交给内层后端（`LocalBackend`）。

    为什么要"按动作登记"而不是"整个角色交给模型"：角色的确定性动作（算图、分配号、
    落一行表）不该被模型取代 —— 那正是本仓库反复守的那条线（模型只做语义判断）。
    于是接线表显式列出哪些动作由模型驱动，其余照旧走 Python 实现。
    """

    inner: Any
    loops: Mapping[tuple[str, str], Mapping[str, Any]]
    session_root: Path
    registry: Any = None
    conductor: Any = None
    seam_factory: Any = None
    max_steps: int = 30
    workspace_root: str = ""
    sid: str | None = None
    store: Any = None
    #: 用户叫停的开关文件（见 `AgentLoop.stop_file` 的同名注释）：由 CLI 在「单趟」
    #: `run-agent` 时接上；多轮的自主跑刻意留空（那一档的停机点在每轮之间）。
    stop_file: str = ""
    #: 按实例的面造注册表（S1n-c，业主 T23）：`surface -> registry`。
    #:
    #: 为什么是工厂而不是"后端自己造"：`LlmBackend` 手上只有一个共用注册表，
    #: 而装配参数（`store` / `conductor` / `providers` / …）只有调用方知道 ⇒
    #: 调用方给一个工厂，这里只负责"这一趟该用哪一个"。
    #: 不给工厂（或那一趟没有面）⇒ 用共用的 `registry`，老行为逐字不变。
    registry_factory: Any = None
    name = "llm"

    def known_roles(self) -> list[str]:
        """能接活儿的角色（模型驱动的那些 + 内层后端登记的那些）。"""
        return sorted({role for role, _action in self.loops} | set(self.inner.known_roles()))

    def resolve(self, role: str) -> Any:
        """本后端不提供实例（它按动作决定走哪条路），把问题交给内层。"""
        return self.inner.resolve(role)

    def _loop_cfg(self, role: str, action: str, instance: str) -> dict[str, Any] | None:
        """这一趟的循环配置：先取 (角色, 动作) 那一格，再叠 (角色, 实例) 的覆盖。

        SH-02（K1，2026-11-19）：改前这张表只按 `(role, action)` 建键，实例轴在这一层
        被丢掉 —— 同一角色两个实例只能共用一组 `max_steps` / 预算。现在每一格可以带
        `by_instance: {<实例标签>: {...}}`，按这一趟的 `instance` 叠上去（实例标签读不到
        ⇒ 不叠，老表逐字不变）。键仍是 `(role, action)`：不给表加第三维，因为
        `loops=` 是构造入参（CLI `--drive` 也照它写），改键型会让所有调用方一起改。
        """
        base = self.loops.get((role, action if str(action) else ""))
        if str(action) and base is None:
            return None
        cfg: dict[str, Any] = dict(base or {})
        if not str(action):
            cfg.setdefault("max_steps", self.max_steps)
        label = str(instance or "").strip()
        overlay = cfg.pop("by_instance", None) if isinstance(cfg, dict) else None
        if label and isinstance(overlay, Mapping):
            got = overlay.get(label)
            if isinstance(got, Mapping):
                cfg.update(dict(got))
        return cfg

    def call(self, role: str, action: str, params: Mapping[str, Any], *, token: Any,
             instance: str = "", task_id: str = "") -> Any:
        """登记过的 `(角色, 动作)` 走 LLM 循环；空动作也走循环；其余交给内层后端。

        ## 空动作为什么走循环（2026-10-16，业主口径 S2「M 只派活」）

        原话逐字：「M 只是个派活的，对所有角色都一样，只根据它们的能力范围派活，
        不指定能力。」⇒ 召唤时不点动作，意思是把这件活交给这个角色，
        由它按自己的手册、工具面与政策选动作。它当然要跑自己的循环才选得了 ——
        交给内层处理器反而是"替它选了那个不存在的动作"。
        给了动作的那条路逐字不变（向后兼容：`pipeline` / `scheduler` / `deliver` 照旧）。

        ## 实例轴（SH-02，2026-11-19）

        配置按 `_loop_cfg(role, action, instance)` 取：`(角色, 动作)` 那一格之后叠
        `by_instance[<实例>]`，于是"同一动作、两个实例各一组步数/预算"表达得出来。
        """
        cfg = self._loop_cfg(role, action, instance)
        if cfg is None:
            return self.inner.call(role, action, params, token=token, instance=instance,
                                   task_id=task_id)
        # ---- 同号并发：一个 task_id 上不许同时有两趟循环（D1，2026-12-10）
        #
        # 判据在 `open_run_of_task` 一处：同号已有一趟没收到 `agent_run_end` ⇒ 这一趟
        # 不许起。受控拒 + 留痕，返回体走 `_end_from_payload` 的 refused 那一档
        # （`status="refused"` ⇒ done/refused，词表里既有的 `invalid_params`）。
        #
        # 为什么闸在这里而不是只在 `resume_dispatched`：`resume_dispatched` 之外还有
        # 别的路会拿同一个号调本后端（人手起的第二趟、旧版本留下的唤醒线程）——
        # 循环的入口只有这一个，"同号并发"这件事只在入口判一次才不会漏。
        # 上一趟已收口的同号续跑（业主 2026-10-29）不在这道闸的命中面上：那时
        # 会话里那一条 start 已经有 end 了。
        clash = open_run_of_task(self.session_root, role=role, task_id=str(task_id or ""),
                                 sid=self.sid)
        if clash.get("open"):
            why = (f"{task_id} 上已经有一趟没收口的循环（start 于 "
                   f"{clash.get('since') or '（没记时刻）'}）⇒ 这一趟（{role}）不起："
                   "同号并发会让台账只有一行、却有两趟在跑（D1 的形态）。"
                   "等那一趟收工，或换一个新的台账号")
            _note_duplicate_run_start(self.session_root, role=role,
                                      task=_task_text(params, role, action),
                                      task_id=str(task_id or ""),
                                      since=str(clash.get("since") or ""), why=why,
                                      sid=self.sid)
            return {"status": "refused", "outcome": "refused",
                    "refusal_reason": "invalid_params", "detail": why,
                    "stop_reason": DUPLICATE_RUN_START, "final": why,
                    "payload": None, "artifacts": [], "tokens": 0, "usd": 0.0,
                    "refused": True, "code": DUPLICATE_RUN_START}
        if not clash.get("checked") and clash.get("reason"):
            # "没查成"要留在叙事面：不许被读成"没有同号循环"。
            try:
                SS.append(Path(self.session_root), {
                    "kind": "agent_note", "role": str(role or ""),
                    "task_id": str(task_id or ""),
                    "note": f"同号并发这一格没查成（{clash.get('reason')}）⇒ 不据此拒",
                }, sid=self.sid)
            except Exception:  # noqa: BLE001 —— 留痕失败不许带走这一趟
                pass
        seam = self._seam(role)
        # 秘书不在这里传：`AgentLoop.__post_init__` 会按业主 T14「每唤起一个智能体就自带一个
        # 秘书」自动派生（这里给了 store/registry/seam/sid，正是派生需要的四样）。
        # 别"顺手"补一个 `secretary=None` —— 那会把这条路上的秘书关掉，
        # 而真机读数正是"批量路写不出自撰交差行"（1562 行全框架派生，模型自撰 0）。
        row = self._running_row(role, task_id)
        # 读写面（S1n-b/c，业主 T23）：从父的名册里读这一行的面
        # （`out/roster/<父代号>.jsonl` 的 `surface` 那一格，两级查见 `Secretary.surface_of`）。
        # 读不到 ⇒ 不切面（老行为逐字不变）。
        child_surface = ""
        try:
            from .secretary import Secretary as _Sec

            parent_tid = str(row.get("parent_task_id") or "")
            own_tid = str(row.get("task_id") or params.get("_task_id") or "")
            if parent_tid and own_tid:
                found = _Sec(role, root=self.session_root,
                             store=self.store).surface_of(owner=parent_tid, task_id=own_tid)
                child_surface = str(found.get("path") or "") if found.get("checked") else ""
        except Exception:  # noqa: BLE001 —— 面读不成不打断这一趟（但也不假装切过）
            child_surface = ""
        # S1n-c：这一趟用哪一个注册表 —— 有面且有工厂 ⇒ 按面造一个
        # （面就是这一趟的 `fs.*` 根，业主 T23 的"面 = 新的根"）；否则共用那个。
        # 2026-10-22 真机缺陷（p3-verify2 收官趟，`work/handoffs.jsonl` 的 000017/000018）：
        # 父给 G 切了一个空的槽（`out/surfaces/t-000025/S01`），于是 G 的 `fs.*` 根就是那个空目录，
        # 连 `out/package/main.tex` 都读不到（两条读法都 `path_denied`），`doc.paper_compile` 只能报
        # `paper_no_source` ⇒ 论文那一格永远 unknown。
        # 口径：空面不算切面。切面是为了"把这一趟要用的那一块切进来"，一个空目录切进去，
        # 等于把这一趟的手脚绑住；它与"面读不到就不切"是同一条纪律的两种情形。
        # 三态照旧：不切要留痕（下面 `child_surface_empty`），不许静默退回项目根冒充"面切过了"。
        child_surface, child_surface_empty = _surface_root_decision(child_surface)
        child_registry = self.registry
        if child_surface and callable(self.registry_factory):
            try:
                child_registry = self.registry_factory(child_surface)
            except Exception:  # noqa: BLE001 —— 造不出来就退回共用（并在结果里留痕）
                child_registry = self.registry
        # ---- 「做我这一趟被派的那个动作」这一件工具（2026-10-14，业主裁定 ③ 的收尾）
        # 真机形态（p9-t1-nolean，`--subagents`）：`B.register_statement` 被交给模型驱动，而它不在工具面上 ⇒ 模型拿到
        # `unknown_tool`，改去 `table.create(table="statements")` 手写行，绕过 `register_statement` 的全部写库前
        # 预检（出处、页码形状、引文证据、取号、查重）。修法：把这一趟被派的那个动作原样包成一件工具（handler 走内层
        # 确定性实现，名字就是动作名），只在这一趟的循环里存在。2026-10-19 晚（`projects/mp2` 的 `mp2-7.jsonl`）：
        # 这一格原先只在点了动作时注入（`if str(action):`），而真机派活是 S2 口径的「只派活、不指定能力」
        # （`tasks.action=""`）⇒ 注入一次都没发生，B 拿到 32 件常规工具、第 94 行撞 `unknown_tool`、第 97 行改走
        # `table.create` 手写 `bits={}` —— 病因在"只派活"成为常态后又回来了一次（中间层只在另一条路上装）。
        # 现在两种派活都装（`_own_actions_to_expose`）：空动作时把本角色「没有同名工具」的动作各包一件
        # （`capabilities.unmapped_actions` 是那件事的现成判据）。
        child_registry = self._registry_with_own_action(
            child_registry, role=role, action=action, token=token, instance=instance,
            task_id=str(row.get("task_id") or params.get("_task_id") or ""))
        loop = AgentLoop(role=role, session_root=self.session_root,
                         registry=child_registry,
                         seam=seam, conductor=self.conductor, max_steps=int(cfg.get("max_steps", self.max_steps)),
                         instance=str(instance or ""),
                         # S1n-c：注册表按面造时，`workspace_root` 也跟着面走 ——
                         # 否则 `_surface_refusal` 会拿工作区当基准，把面内的裸相对路径判成越界
                         # （实测：子代理写 `笔记.md` 被拒，而它本该落在自己的面里）。
                         workspace_root=child_surface or self.workspace_root,
                         sid=self.sid, token=token,
                         store=self.store, stop_file=self.stop_file)
        # ---- 循环本体的身份挂点（② B 组：11 笔无主 `reason` 的修法）
        #
        # 为什么必须有它（真机 2026-11-14 lp-ball，`temp/analysis/11-ledger-causes.md` ②B）：
        # ContextVar 全仓只有两个挂点 —— `conductor.calling_as`（只包 `registry.call`）
        # 与 `LocalBackend.call`（只包确定性 handler）。而模型驱动这条路由本方法
        # 起一趟循环，循环自己发的模型调用（最典型的是秘书在 `_outbound_hook` 里的
        # `tool_name` / `dispatch_fit` 判定）不在任何一个挂点里 ⇒ `ambient_task_id()`
        # 是空串 ⇒ 账本行 `task_id=None`。真机读数把这处分得很干净：同一批
        # `secretary:` 判定里，从工具 / 确定性 handler 发的 28/28 有主，从循环本体发的
        # 11/11 全空。差别不在秘书那一层，在"调用它的是哪一段"。
        #
        # 为什么是这里而不是给秘书补参数：号本来就在循环手上（`my_task_id` 就是这一趟
        # 台账行的号），缺的是把它挂进上下文的那一次 `set`。挂在这一层之后，循环里任何
        # 一处"读 ambient"的写口都自动归位（不止秘书那 11 笔），而工具调用里的
        # `calling_as` 照旧覆盖成更细的身份（它传的同样是这个号，逐字一致）。
        #
        # 与 `_do_tool` 同形（那里也只挂号 / 角色 / 会话身份）：父的两格刻意不在这里挂 ——
        # 父是 `run()` 开头 `_resolve_parent(...)` 现解析出来的结果，本层手上只有台账行，
        # 在这里写一份会与那一处成为"两个来源"（传空串 = 这一层不知道，与从前同义）。
        own_tid = str(row.get("task_id") or params.get("_task_id") or "")
        # 现取（与 `_do_tool` 同一条）：`calling_as` 不在模块级 import —— conductor 在
        # import 图里位于本模块之上，模块级 import 会成环。
        from .conductor import calling_as

        with calling_as(own_tid, role,
                        instance=str(instance or ""),
                        session_root=str(self.session_root or ""), sid=str(self.sid or "")):
            run = loop.run(str(cfg.get("task_from_params") or "") or _task_text(params, role, action),
                           summoned_by=str(row.get("called_by") or params.get("_summoned_by")
                                           or S.CONDUCTOR_ROLE),
                           my_task_id=own_tid,
                           # 父的台账号从我这一行读（D89）：它同时是提示词里
                           # `{{parent_task_id}}` 那一格与终态回报挂项的名字。
                           parent_task_id=str(row.get("parent_task_id") or ""),
                           surface=child_surface,
                           depth=int(row.get("depth") or params.get("_depth") or 1))
        artifact = self._write_run_artifact(role, run, task_id=own_tid)
        SS.append(self.session_root, {"kind": "agent_run_artifact", "role": role,
                                      "path": artifact, "stop_reason": run.stop_reason,
                                      "task_id": run.prompt_audit.get("task_id", "")}, sid=self.sid)
        # D-09（2026-10-28）：把这一趟到底干成没有写进结果的 status / outcome。
        # 改前这两个键根本不在结果里 ⇒ 收行那一侧按"done 且没声明 outcome ⇒ ok"处置，
        # 于是被叫停 / 被断网的子代理在台账上都是 ok（真机三条，见上面那张表）。
        # 口径只在 `task_outcome_of_loop_stop` 一处。
        child_status, child_outcome = task_outcome_of_loop_stop(run.stop_reason)
        out = {"llm_run_path": artifact, "final": run.final, "stop_reason": run.stop_reason,
               "status": child_status, "outcome": child_outcome,
               "steps": len(run.steps), "summons": run.summons, "messages": run.messages_sent,
               # 优雅停止时"手上还剩什么"随结果回给父（父再往上报，M 汇总给用户）
               "blocked_remaining": dict(run.blocked_remaining)}
        if child_status == "failed":
            # 失败必须答得出为什么（`schema.Task.validate`）：`run.final` 里就是那句
            # 停止通告（"连着 3 次没拿到可用的回复……"），它是这一档唯一的原话。
            out["error"] = str(run.final or f"这一趟停在 {run.stop_reason}")
        if not artifact:
            out["llm_run"] = run.to_dict()      # 落盘失败时退回内联，绝不静默丢产出
        return out

    def _own_actions_to_expose(self, role: str, *, action: str) -> list[str]:
        """这一趟该把本角色的哪几个动作包成工具交过去。

        两种派活，同一件事（2026-10-19 晚）：点了动作（`--drive B.register_statement` / `conductor.summon(action=…)`）
        ⇒ 就那一个，老行为逐字不变；只派活、不点动作（S2 业主口径；真机 `tasks.action=""`）⇒ 把本角色「声明了但没有同
        名工具」的那些动作各包一件，判据用 `capabilities._KNOWN_UNMATCHED_ACTIONS`（导入期 `assert_capabilities()` 第
        [7] 条把它与现算的 `unmapped_actions()` 逐条对过，判据在 `tests/test_capabilities_two_layer.py`）—— 不另抄一份
        清单，也不每次召唤现算（`unmapped_actions()` 要装配完整工具面，实测 270ms/次）。
        为什么空动作也要装（真机读数，`projects/mp2/sessions/mp2-7.jsonl`）：这一格此前是 `if str(action):`，于是「只
        派活」那一路上一次都没装过 ⇒ B 的工具面里没有 `register_statement`，它第 94 行撞 `unknown_tool`、第 97 行改走
        `table.create(table="statements")` 手写 `bits={}`。业主 S2 的"不指定能力"说的是派活的人不越俎代庖，不是让被派
        的人够不着自己的动作。
        """
        if str(action):
            return [str(action)]
        try:
            from . import capabilities as C

            # 登记副本优先（导入期对账过）；没有它就退回现算（慢，但不会"没装"）。
            unmatched = getattr(C, "_KNOWN_UNMATCHED_ACTIONS", None)
            if unmatched is None:
                unmatched = {f"{r}.{a}" for r, a in C.unmapped_actions()}
        except Exception:  # noqa: BLE001 —— 读不到就不注入（不许猜）
            return []
        prefix = f"{role}."
        found = [n[len(prefix):] for n in unmatched if str(n).startswith(prefix)]
        return [a for a in sorted(found) if a]

    def _registry_with_own_action(self, base: Any, *, role: str, action: str,
                                  token: Any = None, instance: str = "",
                                  task_id: str = "") -> Any:
        """把「我这一趟能做的动作」包成工具，挂到这一趟循环的注册表上。

        为什么必须有它（业主 2026-10-14 裁定 ③ 的收尾，真机 p9-t1-nolean）：`--subagents` / `--drive 角色.动作` 会把
        `(角色, 动作)` 交给 LLM 循环执行，于是那份确定性实现这一趟不会被调用；而角色的动作不在工具面上（
        `capabilities.unmapped_actions()` 逐条报的就是这一族）⇒ 被派的子代理拿不到自己被派的活，只能改用
        `table.create` / `table.update` 手写表：真机里 B 就是这么写 statements 的，绕过了出处、页码形状、引文证据、取
        号与查重五道预检，`quote_verified=true` 变成它自报的。
        这里把动作按声明面（`capabilities.find_action` 的 `params` / `side_effect`）原样包成一件工具，handler 走内层后
        端（`self.inner.call`）—— 那套带闸门的确定性实现。工具名是 `own.<动作名>`（本仓约定是 `组.动作`，不带点的名字
        `ToolSpec.__post_init__` 当场拒），只活在这一趟循环的注册表里；模型若按手册里的短名（`register_statement`）来
        叫，`_do_tool` 的别名那一格会映射到 `own.register_statement` 并留 `aliased_from`。不注入的两种情况（绝不给一件
        调不通的工具）：内层后端没有这个角色的实现（`role not in self.inner.known_roles()`）⇒ 那本来就该由模型自己用工
        具做；这个动作的声明读不到（`capabilities.find_action` 返回 `None`）。
        """
        if self.inner is None or not hasattr(self.inner, "known_roles"):
            return base
        try:
            if role not in set(self.inner.known_roles()):
                return base
        except Exception:  # noqa: BLE001 —— 读不到就不注入（不许猜）
            return base
        from . import capabilities as C
        from .tools.base import ToolRegistry, ToolSpec

        specs: list[Any] = []
        for one in self._own_actions_to_expose(role, action=action):
            try:
                spec = C.find_action(role, one)  # 声明面只有一处（`capabilities`，内置 specs）
            except Exception:  # noqa: BLE001
                spec = None
            if spec is not None:
                specs.append(spec)
        if not specs:
            return base

        scoped = base.scoped_to(role) if hasattr(base, "scoped_to") else ToolRegistry(name=f"{role}:own")
        registered = 0
        for spec in specs:
            one = str(getattr(spec, "action", "") or "")
            if not one:
                continue
            try:
                scoped.register(self._own_action_tool(
                    spec, one, role=role, token=token, instance=instance, task_id=task_id))
            except Exception:  # noqa: BLE001 —— 注入失败不许带走这一趟（也不假装注过）
                continue
            registered += 1
        return scoped if registered else base

    def _own_action_tool(self, spec: Any, action: str, *, role: str, token: Any = None,
                         instance: str = "", task_id: str = "") -> Any:
        """把一个动作声明包成一件只活在这一次循环里的工具（`own.<动作名>`）。"""
        from .tools.base import ToolSpec

        params_schema = dict(getattr(spec, "params", None) or {})
        if not params_schema:
            params_schema = {"type": "object", "properties": {}}

        def _handler(**given: Any) -> Any:
            """跑这件动作（走内层确定性实现，闸门照旧）。"""
            from . import cancellation as _CAN

            # `token=None` 时补一个真令牌：内层后端会调它的 `raise_if_cancelled`
            # （取消语义是那一条路上的硬约定，不许因为我这一层传了 `None` 就炸）。
            tk = token if token is not None else _CAN.CancelToken()
            try:
                got = self.inner.call(role, action, given, token=tk,
                                      instance=instance, task_id=task_id)
            except Exception as exc:  # noqa: BLE001 —— 受控失败也要如实回给模型
                return {"ok": False, "kind": "own_action_failed",
                        "reason": f"{type(exc).__name__}: {exc}"}
            if isinstance(got, Mapping) and got.get("ok") is False:
                # 动作自己的受控拒绝（`_refuse` 的形态）照原样透出去：
                # `kind` / `reason` 是模型据此改参数的唯一依据，不许被压成"成功"。
                #
                # `error` 那一格必须算进"理由"里（2026-10-19 晚修）：`refusals.refuse`
                # 的返回是 `{"ok": False, "kind": …, "error": "<一句话说清怎么办>"}` ——
                # 没有 `reason` 键。旧写法只读 `reason`/`detail`，于是每一条动作级
                # 拒绝到了模型眼前都变成两个字「被拒」（实测：`missing_own_source` 的
                # 完整拒信被吞掉，模型只能猜）—— 那正是"拒信要能把模型指回正路"这条
                # 要求的反面。`refusal_reason` 也一并带出去（终态映射读它）。
                # 2026-11-28（真机异常：空心拒信）：B 的 `own.land_manuscript` 把理由写在
                # `why` / 受控码写在 `refused` 两格，而这条链只读 reason/error/detail
                # ⇒ 模型 32 次看到 `{"kind":"refused","reason":"被拒","refusal_reason":""}`
                # （sd2 三分钟连试 12 次、sd3 跨 4 个任务 12 次）。两格都接进理由链与白名单。
                return {"ok": False,
                        "kind": str(got.get("kind") or got.get("refused") or "refused"),
                        "reason": str(got.get("reason") or got.get("error")
                                      or got.get("detail") or got.get("why")
                                      or got.get("refused") or "被拒"),
                        "refusal_reason": str(got.get("refusal_reason") or got.get("refused") or ""),
                        **{k: v for k, v in got.items()
                           if k in _OWN_REFUSAL_READING_KEYS}}
            return got

        return ToolSpec(
            # 名字带组名（`own.`）：本仓的工具名约定是 `组.动作`（`ToolSpec.__post_init__`
            # 当场拒不带点的名字）。`own.` 这个组名本身也是一句说明 ——
            # "这是你自己的动作"，与通用表工具 `table.*` 区分得开。
            name=f"own.{action}",
            summary=(f"做我自己的那个动作（{role}.{action}）："
                     f"{str(getattr(spec, 'summary', '') or '').strip()}"),
            params=params_schema,
            handler=_handler,
            side_effect=str(getattr(spec, "side_effect", "none") or "none"),
            roles=(role,),
            returns=("与动作实现同形；受控拒绝时给出 `kind` / `reason`"
                     "（照它改参数，别改用 `table.*` 手写表绕过预检）"),
            tags=("own_action", "drive"),
        )

    def _seam(self, role: str) -> LlmSeam:
        if self.seam_factory is not None:
            seam = self.seam_factory(role)
            # ---- 装配期类型闸（`AGENTFLOW_STRICT_SEAM=1` 时生效；默认关）
            #
            # 这是「构造期直接替换」的第五个落点：工厂本身被换掉时，静态扫描只看得到
            # `monkeypatch.setattr`，看不见它返回了什么。判据本体在 `llmseam`。
            assert_real_seam(seam, where="LlmBackend.seam_factory")
            return seam
        raise RuntimeError("LlmBackend 需要 seam_factory（一个按角色造模型缝的调用方）")

    def _write_run_artifact(self, role: str, run: LoopRun, *, task_id: str = "") -> str:
        """把这次循环的完整记录写成文件，返回路径（失败就返回空串并留 note）。

        ## 为什么这一份文件比 `LoopRun.to_dict()` 多一列 `task_id`

        `runs/*.json` 是审计载体，与 `sessions` 的 `agent_step` 同族
        （`11-ledger-causes.md` ①：真机 `steps[]` 0/551 带号）。补这一列是为了让
        "哪条 task 的哪几步被拒"在两份载体上都能直接按号过滤 —— 而读侧从来只读
        会话事件重建（`resume_messages`），这个文件里的多一列不会被任何消费者
        读成"某一步属于另一趟"。

        为什么不改 `LoopRun.to_dict()`：它的键集本身就是判据
        （`tests/test_summons_and_numbered_addressing.py` 双向核文档与返回值），
        那里加一格是改公开面；而这里加一格是给这一份记录补一个审计列。两件事
        不该混在一次改动里。

        B11（`draft/41-A` 的 B11）：唯一性靠 `O_EXCL`，不靠"先数后写"。旧实现是
        `n = len(list(d.glob(f"{role}-*.json"))) + 1`，然后按这个名字写 —— 没有锁、也不是 `O_EXCL`：同一角色
        同秒的两个并发循环会算出同一个 `n`，后写覆盖先写，于是两个召唤返回同一个 `llm_run_path`（一份产出凭
        空消失，而两个调用方都以为自己的产出在盘上）。`conductor._write_new_row` 为同类问题专门加了
        `_id_lock`；这里用更省事也更彻底的一条：`open(..., "x")`（`O_EXCL`）—— 它同时挡住同进程的两个线程与
        两个进程。

        失败不用"猜一个名字"兜底：撞名就 +1 重试（时间戳不变，序号递增），重试到上限仍撞 ⇒ 如实留 note 并返
        回空串（"没写成"与"写成了"要分得开）。
        """
        try:
            d = self.session_root / RUNS_DIR_NAME
            d.mkdir(parents=True, exist_ok=True)
            # 号照落（空串也落）：读侧要看得见"这一趟没拿到号"，而不是"这一格不存在"。
            record = run.to_dict()
            own = str(task_id or "")
            record["task_id"] = own
            record["steps"] = [{**dict(s), "task_id": own}
                               for s in (record.get("steps") or [])]
            payload = json.dumps(record, ensure_ascii=False, indent=2, default=str) + "\n"
            stamp = time.strftime("%Y%m%d-%H%M%S")
            n = len(list(d.glob(f"{role}-{stamp}-*.json"))) + 1
            while n <= _RUN_ARTIFACT_MAX_SEQ:
                path = d / f"{role}-{stamp}-{n:03d}.json"
                try:
                    with path.open("x", encoding="utf-8", newline="\n") as fh:
                        fh.write(payload)
                    return str(path)
                except FileExistsError:
                    # 另一个写者抢到了这个名字（同秒并发或跨进程）⇒ 换下一个序号。
                    n += 1
            run.notes.append(f"产出落盘失败：同一秒内 {role} 的序号用尽（{stamp}）")
            return ""
        except OSError as exc:
            run.notes.append(f"产出落盘失败：{type(exc).__name__}: {exc}")
            return ""

    def _running_row(self, role: str, task_id: str = "") -> dict[str, Any]:
        """找出"这次召唤那条 running 行"，整行返回。

        两条取材路径，按可靠性排序：1. 给了 `task_id`（`Conductor.summon` 现在会传，见 `conductor.py` 第 [6] 步）⇒ 直
        接按号取那一行（并发多实例下唯一可靠，按角色找会同时找到 N 条）；2. 没给号（旧调用方 / 直接建 `LlmBackend` 的
        单测）⇒ 退回"按角色找恰好一条"。
        为什么找而不是让调用方传：`Conductor.summon` 先写 running 行、再调后端，所以后端天然不知道自己的台账号；三种"
        没拿到"必须分得开（没有台账 / 读台账失败 / 恰好不是一条），所以返回值带 `checked` 与 `reason`。为什么返回整行
        而不是只返回 `task_id`（2026-09-30 修的 bug）：子循环的 `summoned_by` / `depth` 以前读
        `params["_summoned_by"]` / `params["_depth"]`，而全仓没有任何地方生产这两个键 ⇒ 每一次被同伴唤起的角色都以为"
        是主控直接派的、深度 1"（实测读数摘录 `temp/t0260-evidence`：
        `t-0260 E.run_experiment called_by=F parent=t-0259 depth=2`，而 E 自己的 `agent_run_start` 记的是
        `summoned_by=M, depth=1`）。
        """
        store = self.store
        if store is None:
            return {"checked": False, "reason": "本次运行没有 store（读不到台账）"}
        want = str(task_id or "")
        try:
            rows = [dict(r) for r in store.rows("tasks")
                    if (str(r.get("task_id")) == want if want
                        else (str(r.get("role")) == role and str(r.get("status")) == "running"))]
        except Exception as exc:
            return {"checked": False, "reason": f"读 tasks 表失败：{type(exc).__name__}: {exc}"}
        if len(rows) != 1:
            why = (f"台账号 {want} 在 tasks 表里不是恰好一条（{len(rows)} 条）" if want
                   else f"running 行不是恰好一条（{len(rows)} 条）")
            return {"checked": False, "reason": why + "，不猜台账号"}
        row = dict(rows[0])
        row["checked"] = True
        return row


def _task_text(params: Mapping[str, Any], role: str, action: str) -> str:
    """把召唤参数渲染成给孩子看的任务描述（没有参数时如实说明）。

    2026-10-16（S2「M 只派活」）：`action` 为空时，任务就是那件活本身 ——
    取 `params["task"]` / `params["brief"]`（派活方写的那句话）。两者都没有 ⇒
    如实说"没有带活"，不许编一个动作出来。
    """
    given = {k: v for k, v in (params or {}).items() if not str(k).startswith("_")}
    if not str(action):
        work = str(given.get("task") or given.get("brief") or "").strip()
        if work:
            return f"{role}：这一趟派给你的活是 —— {work}"
        return f"{role}：这一趟**没有点动作、也没写清是什么活**（调用方要你按职责自己判断）。"
    if not given:
        return f"{role}.{action}：这次没有带参数（调用方只要求你按职责做这件事）。"
    return (f"{role}.{action}：调用方给了这些参数：\n"
            + "\n".join(f"- {k}：{_clip(v, 400)}" for k, v in given.items()))


# ---------------------------------------------------------------- 单趟的检查点与续跑
#
# ## 为什么需要它（`autonomy` 那一层已经有一份检查点，为什么还要第二份）
#
# `autonomy.checkpoint_path` 记的是"这一程跑到第几轮"（按轮粒度，文件名里没有 sid）。
# 而这一层要解决的是「轮内」的停与续：`ask_user` 让循环停在半路上（`waiting_for_user`），
# 人答完之后要接着「那一步之后」往下跑，而不是把这一轮从头再做一遍 ——
# 一轮可能已经写了数据、发了留言、花了几毛钱，重做一遍的代价与"两件事混成一条"
# 的风险都不小。于是这里按 (角色, 会话号) 记到「步」。
#
# 两份检查点不是同一件事的两处实现：轮的对账在 `autonomy`，步的对账在这儿。
def run_checkpoint_path(session_root: Path | str, role: str, sid: str | None = None) -> Path:
    """这一趟的检查点路径：`<根>/runs/agent-<角色>-<会话号>.json`。

    `runs` 这个目录名从 `autonomy.CHECKPOINT_DIR_NAME` 读（不在这里再写一份字面量）：
    两处各写一份，将来改目录名就会变成"一半的检查点落在旧目录里"——
    而那种漂移没有任何判据看得见（读不到 = 当成"没跑过"）。
    那个 import 写在函数里是因为 `autonomy` 在模块级 import 本模块（循环依赖）。
    """
    from . import autonomy as AU

    sid_text = str(sid or "") or SS.session_id()
    return Path(session_root) / AU.CHECKPOINT_DIR_NAME / f"agent-{role}-{sid_text}.json"


def save_run_checkpoint(session_root: Path | str, role: str, sid: str | None, *,
                        task: str, step: int, stop_reason: str,
                        waiting_for: str = "", spend: Mapping[str, Any] | None = None,
                        prompt_cache: Mapping[str, Any] | None = None,
                        started_at: str = "", end_ts: str = "",
                        step_source: str = "run") -> str:
    """写这一趟的步检查点，返回问题串（空 = 写成了）。写入失败不许静默。

    指纹用 `autonomy.task_fingerprint(role, task)`（同一条口径，不另立一份）：续跑之前必须比对它 —— 拿 A 任务的检查点
    去续 B 任务，会把两件事的进度混成一条，而那条记录看起来完全正常。
    为什么这里也要 `prompt_cache`（2026-10-19 的真机缺口）：这一份文件是顶趟唯一落在 `runs/` 下的"这一趟干了什么"的记
    录（产出文件 `runs/<角色>-<时间戳>-<序号>.json` 只在被召唤那条路上写（`_summon` 收尾，见 `_write_run_artifact`）；
    `run_role` 收工时不写它），于是 `agent_run_end` 的 `prompt_cache` 汇总在盘上只活在一处，而这一格此前只有 `spend`
    —— 同一笔钱的两面只落了前一面。
    三态（与 `LoopStep.to_dict()` 同一套）：算过、上游给了读数 ⇒ 11 格汇总（`hit` / `miss` 是数）；算过、上游一次都没
    给 ⇒ 汇总在，`unknown_calls > 0`、`hit_rate is None`（绝不折成 0%）、`why` 里写明原因；没算过 ⇒ `{}` ——"没有汇总"
    与"算过但上游没给"必须分得开，所以这一格永远在。

    ## 收口时刻（2026-11-02）：`started_at` / `end_ts` / `step_source`

    这一份是顶趟唯一落在 `runs/` 下的记录，而改前它没有"这一趟什么时候收的"这一格
    （83 的 `runs/` 下 71 份 json 里 0 份有 `end_ts`）。现在：

    - `end_ts`：收口时刻。正常那一档由 `run_role` 传 `LoopRun.ended_at`；「崩溃那一档」
      没给就按写入这一刻补上（"收在这一刻"是真的：那一行也是这一刻收的）；
    - `started_at`：只在这一趟真的开跑时才有值（没有就是空串，不编）；
    - `step_source`：`run` = 步数取自 `LoopRun`；`crash` = 循环抛异常、步数没拿到
      （此时 `step` 是按会话记录重建出来的，重建不出就是 0 —— 但「档位」说得清，
      不许把 0 读成"它一步都没走"）。
    """
    from . import autonomy as AU

    path = run_checkpoint_path(session_root, role, sid)
    payload = {"role": role, "sid": str(sid or ""), "task": task,
               "fingerprint": AU.task_fingerprint(role, task),
               "step": int(step), "stop_reason": str(stop_reason),
               "waiting_for": str(waiting_for or ""),
               "spend": dict(spend or {}),
               # 与 `spend` 并列：键永远在（三态见 docstring）。
               "prompt_cache": dict(prompt_cache or {}),
               # 收口那两格（语义见 docstring 最后一段）：`at` 是"这份文件什么时候写的"，
               # `end_ts` 是"这一趟什么时候收的"。
               "started_at": str(started_at or ""),
               "end_ts": str(end_ts or "") or time.strftime("%Y-%m-%dT%H:%M:%S"),
               "step_source": str(step_source or "run"),
               "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n")
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    return ""


def load_run_checkpoint(session_root: Path | str, role: str,
                        sid: str | None = None) -> dict[str, Any] | None:
    """读步检查点；不存在或读不出来都返回 `None`（调用方据此如实报"没查成"）。"""
    path = run_checkpoint_path(session_root, role, sid)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


#: 同号并发的受控拒绝码（`open_run_of_task` 判出来的那一档）。它只进事件与返回体
#: 的 `code` 格；台账行上的 `refusal_reason` 走受控词表里既有的 `invalid_params`
#: （"参数/前置条件不满足：这次调用本身不成立"），不新增词表取值。
DUPLICATE_RUN_START = "duplicate_task_id"


def open_run_of_task(session_root: Path | str, *, role: str, task_id: str,
                     sid: str | None = None) -> dict[str, Any]:
    """同一个 `task_id` 上是不是已经有一趟还没收口的循环（同号并发的唯一判据）。

    ## 为什么要有这一格（D1，2026-12-10 真机 t-000001）

    同一号被两次 `agent_run_start` 用过：15:52 那一趟 16:03 收工，19:37:50 一条过期
    计时器把同一行翻回 `running`、又起一趟 ⇒ 台账一行、两次 start / 两次 `task_end`、
    `started_at` 还是第一趟的、`tokens/usd` 两趟相加。读侧按 `task_id` 配对的三个地方
    （`sessions.runs_in_session` / `stopctl.running_loops` / 台账）都因此读错。

    配平单位是 `(role, task_id)`：`agent_run_start` 开一趟，`agent_run_end` 关最近开着的
    那一趟（`resume_refused` 的 start 不算起点 —— 它一步都没跑）。

    ## 三态

    - `open=True`：已有一趟没收到 end ⇒ 这一趟不许起（同号并发）；
    - `open=False, checked=True`：没有开着的同号循环 ⇒ 放行。上一趟已收口的同号
      续跑（业主 2026-10-29「它的号还在就一直用」）走的就是这一档，不是"同号复用"；
    - `checked=False`：这一趟的会话读不成 ⇒ 不据此拒（"没查成"不是"有一趟在跑"），
      `reason` 写明。

    返回 `{"checked","open","task_id","role","since","reason"}`。
    """
    out: dict[str, Any] = {"checked": False, "open": False, "task_id": str(task_id or ""),
                           "role": str(role or ""), "since": "", "reason": ""}
    tid = str(task_id or "").strip()
    if not tid:
        out["reason"] = "没有台账号 ⇒ 判不了（这趟循环没有身份，不拿空串当配平键）"
        return out
    try:
        events, problems = SS.read_session(Path(session_root), sid=sid)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["reason"] = f"会话读不成（{type(exc).__name__}: {exc}）⇒ 不据此拒"
        return out
    if problems:
        out["reason"] = f"会话读数不完整（{problems[0]}）⇒ 不据此拒"
        return out
    want_role = str(role or "")
    opened = ""
    for e in events:
        if str(e.get("task_id") or "") != tid:
            continue
        if want_role and str(e.get("role") or "") != want_role:
            continue
        kind = str(e.get("kind") or "")
        if kind == "agent_run_start":
            if e.get("resume_refused"):
                continue
            opened = str(e.get("ts") or "")
        elif kind == "agent_run_end":
            opened = ""
    out.update(checked=True, open=bool(opened), since=opened)
    if opened:
        out["reason"] = (f"{tid} 上已经有一趟没收口（start 于 {opened or '（没记时刻）'}："
                         "会话里还没有它的 agent_run_end）⇒ 同号再起就是第二个循环")
    return out


def _note_duplicate_run_start(session_root: Path | str, *, role: str, task: str,
                              task_id: str, since: str, why: str,
                              sid: str | None = None) -> None:
    """留痕：同号并发被拒（`agent_note`，不是 run_start —— 它一步都没跑）。

    为什么不写一条带 `resume_refused` 的 `agent_run_start`：那一种事件在
    `sessions.runs_in_session` 里仍会被当成"一趟"（那一处不滤 `resume_refused`），
    一次"没跑"的尝试会变成页面上一趟零步的交付。受控拒的真相是"这条循环没起来"，
    它属于叙事面（`agent_note`），不属于趟数面。
    """
    try:
        SS.append(Path(session_root), {
            "kind": "agent_note", "role": str(role or ""),
            "task_id": str(task_id or ""),
            "note": f"同号并发被拒（{DUPLICATE_RUN_START}）：{why}",
            "code": DUPLICATE_RUN_START, "open_since": str(since or ""),
            "task": str(task or "")[:200],
        }, sid=sid)
    except Exception:  # noqa: BLE001 —— 留痕失败不许改判定
        pass


def _is_fresh_run_start(event: Mapping[str, Any]) -> bool:
    """这条 `agent_run_start` 是不是"从第 0 步开始的一趟"。

    为什么需要这个谓词：会话记录里同一个 (角色, 任务) 会有「多条」 run_start ——
    每次 `--resume` 都写一条（带着 `resumed_from`），每次「被拒的续跑」
    （指纹不符 / 还在等 / 已收工）也写一条（带着 `resume_refused`）。
    重建 transcript 要找的是"这一趟对话的起点"，也就是最后一条「全新开始」的那条；
    把"被拒的续跑"误当成起点，会让重建读到一段空对话（真机撞到过：问了 → 又跑了一次
    还是没人答 → 人答了 → 续跑却说"没有转录"，而能续的那一段其实还在盘上）。
    """
    if event.get("resume_refused"):
        return False
    return int(event.get("resumed_from") or 0) == 0


def resume_transcript(session_root: Path | str, role: str, sid: str | None,
                      *, task: str) -> tuple[str, int]:
    """从会话记录重建"本趟"的 transcript（S-C 第 ② 步之后：它是 `resume_messages` 的渲染）。

    名字保留是因为它的读者还在（`run_role` 的检查点与拒绝读数都印它，判据也读它）；
    但它现在是一层薄壳：`render_messages(resume_messages(...))`。
    于是"重建两份"这件事在结构上不成立 —— 序列是真身，文本是渲染。
    """
    messages, step = resume_messages(session_root, role, sid, task=task)
    return render_messages(messages), step


def resume_messages(session_root: Path | str, role: str, sid: str | None,
                    *, task: str) -> tuple[list[dict[str, Any]], int]:
    """从会话记录重建"本趟"的消息序列，返回 `(messages, 下一个 step)`（S-C 第 ② 步）。

    判据：与循环里那份逐条相等（含思维链那一格）。重建只认两样东西：本趟的起点（最后一条"全新开始"的 `agent_run_start`，
    它带着任务 / 发起者 / 深度 / 台账号）与它之后逐条落盘的 `agent_step` 事件；每一条消息都走 `agent_loop` 里那几个模
    块级函数（`_opening_transcript` / `_spoken_half` / `_result_half` / `*_line` / `assistant_message` /
    `tool_message`）—— 循环里也是它们，"两处拼法"因此结构上不成立。思维链（12-A=乙）：事件里那一格 `reasoning` 就是当
    时进消息的那一份（`_recorded_reasoning` 与落档同一把尺）⇒ 重建出来的 `reasoning_content` 与当时逐字相同。
    窗口：起点 = 最后一条 `role` 相同、`task` 原文相同、且 `_is_fresh_run_start` 为真的 run_start（续跑写下的
    `resumed_from>0` 与「被拒的续跑」`resume_refused` 都不是起点 —— 后者没有步，若被当成起点，重建就会变成空的那一段）；
    终点 = 该角色下一条"全新开始"的 run_start（任何任务），它挡住"同一任务被从头重跑"与"同角色另一个任务的步混进来"（
    `agent_step` 里没有任务号，窗口是唯一能把两趟分开的东西）；窗口里的续跑段照收（步号全趟单调，续跑从 `resumed_from`
    接着编）。
    三条边界（不假装比实际更强）：1. 开头的收件箱用 `inbox_digest` 按当前盘上的状态重算 ⇒ 原趟开头若带"（新）"标记，重
    建出来的那几行会不同（变的只会是收件箱那一段，而且只会变新）；2. 单字段超过落档上限的那一步存的是截到
    `RECORD_CHARS` 的审计副本 ⇒ 那一行末尾会比当时短（这是重建能力的上限，不是漏了）；3. 找不到本趟的起点 ⇒ 返回
    `("", 0)`，不猜、不退回"把所有步都收进来"，调用方（`run_role`）据此判"没查成"，而不是从第 1 步重跑一遍。
    """
    root = Path(session_root)
    events, _problems = SS.read_session(root, sid=sid)
    role_starts = [i for i, e in enumerate(events)
                   if e.get("kind") == "agent_run_start" and str(e.get("role")) == role]
    # 「全新开始」那个谓词每一条 run_start 只问一次（原先 `fresh_mine` 问一遍、
    # `fresh_any` 又问一遍，同一份事件被两趟各判一次）。
    fresh = [i for i in role_starts if _is_fresh_run_start(events[i])]
    fresh_mine = [i for i in fresh if str(events[i].get("task")) == task]
    if not fresh_mine:
        return [], 0
    begin = fresh_mine[-1]
    end = next((i for i in fresh if i > begin), len(events))
    head = events[begin]
    # 恢复那一趟也要按"我是谁"读公聊（S6-a）：`agent_run_start` 里写着这一趟的
    # 父实例号与发起方，正是可见面要的那两格。
    inbox, _fresh, _problems2 = inbox_digest(root, role, sid=sid,
                                             parent_task_id=str(head.get("parent_task_id") or ""),
                                             parent_role=str(head.get("summoned_by") or ""))
    # 十二格事实的还原口径（2026-10-21 起它们住在开场那条 user 消息里，见 `_opening_transcript`）：
    #
    # - 起点事件里整包落了一份 `opening_facts`（这一趟开始那一刻的快照）⇒ 逐格读回；
    # - `task` / `summoned_by` / `task_id` / `depth` 四个老键在事件上是平铺的（那一版就有），
    #   它们与 `opening_facts` 同值，取平铺那份即可；
    # - `inbox` 仍然现读（`inbox_digest`）：续跑本来就该听到新到的留言 —— 这是这条
    #   重建路上唯一"该变"的一格，写在 `resume_messages` 的 docstring 第 1 条边界里。
    #   于是"重建 == 当时那一份"在没有新留言时逐条成立，有新留言时只差收件箱那一段
    #   （只会变新，不会变假）。
    facts = head.get("opening_facts") or {}
    opening: dict[str, Any] = {k: facts.get(k, "") for k in OPENING_FACT_KEYS}
    opening.update({
        "task": task,
        "inbox": inbox,
        # `user_replies` 与 `inbox` 一样现读（2026-10-21）：用户的回答可能在两趟之间
        # 才到（"迟到的回答"那一档就是这条路的常客），用起点事件里的旧快照会让那句话
        # 在续跑那一趟彻底消失 —— 而它此前在 system 里、每趟现算，所以现读才是
        # 改前的行为。其余八格是"这一趟的事实"（谁派的、深度、台账号、名册、板、工作区），
        # 用事件里的快照重建：它们不该在续跑时被"今天盘上的样子"替换掉，
        # 否则重建出来的那一段与当时那一段不是同一趟（判据 `rebuilt == run.messages`）。
        "user_replies": AP.user_replies_digest(
            U.read_replies(root, role=role, sid=sid)),
        "summoned_by": str(head.get("summoned_by") or ""),
        "task_id": str(head.get("task_id") or ""),
        "depth": int(head.get("depth") or 1),
    })
    out: list[dict[str, Any]] = [user_message(_opening_transcript(**opening))]
    next_step = 0
    for e in events[begin + 1:end]:
        if str(e.get("role") or "") != role:
            continue
        # ---- 信箱投递（D-52）：`shape="turn"` 的那一档要按事件序把那条 user 消息
        # 原样重放回来 —— 它当时就在"第 k 步的提示词之前"，位置由事件顺序决定。
        # `shape="step_tail"` 那一档不重放：那段文字当时在那一步的 tool 结果里
        # （`result["新消息"]`），这里再加一条会让重建多出一条消息。
        if e.get("kind") == MAILBOX_EVENT:
            if str(e.get("shape") or "") == "turn":
                out.append(user_message(str(e.get("text") or "")))
            continue
        if e.get("kind") != "agent_step":
            continue
        step = int(e.get("index") or 0)
        shape = str(e.get("shape") or "")
        payload = e.get("payload") if isinstance(e.get("payload"), Mapping) else {}
        result = e.get("result") if isinstance(e.get("result"), Mapping) else {}
        thought = str(e.get("reasoning") or "")
        if shape == "invalid":
            problem = str(result.get("problem") or "")
            if problem == "judge_bad_args":
                correction = _bad_args_line(step, str(result.get("detail") or ""))
            elif problem == "judge_bad_json":
                correction = _bad_json_line(step, problem, str(result.get("detail") or ""))
            elif _is_no_reply(problem):
                # 续跑要拼出当时那一句（判据：重建的对话与当时逐字相等）。
                correction = _no_reply_line(step, problem, str(result.get("detail") or ""))
            else:
                correction = _invalid_line(step, problem)
            out.append(assistant_message(step, payload, name=shape, reasoning=thought))
            # 这一条不带 `name`：`invalid` 那一支在循环里append 的就是不带名字的
            # （`messages.append(tool_message(step, _bad_json_line(...)))`）。改前这里
            # 带了 `name=shape`，于是"含 invalid 步的一趟"永远重放不回去
            # （`rebuilt == run.messages` 在 name 那一格上红）—— 那是改前就存在的一处
            # 重建不一致，2026-10-24（D-52 的续跑判据）在这里补上。
            # 还剩一处已知不一致（本次没修，已登记）："形状认不出来"的那一档
            # （`messages.append(assistant_message(step, data, name=recognized or "step"))`）
            # 把原始 `data` 塞进了 assistant 消息，而事件里存的是解码后的 `payload`
            # ⇒ 它拼不回来；要修得先改那一条事件的落档内容（那是另一条缺陷）。
            out.append(tool_message(step, correction))
        else:
            out.append(assistant_message(step, payload, name=shape,
                                         content=_spoken_half(step, payload),
                                         reasoning=thought))
            out.append(tool_message(step, _result_half(result), name=shape))
        next_step = max(next_step, step + 1)
    # ---- S-B：把压缩的替换按序重放（施工单 §2 逐字：只在内存里压会让续跑那一趟
    # 看到没压过的版本，而"续跑看到的正是当时那份对话"是本仓最强的一条判据）。
    # `surface_op` 是闭区间、两端都含，且它是位置 span（不是数值区间）
    # ⇒ 按位置做切片替换，绝不写 `range(start, end + 1)`。
    for e in events[begin + 1:end]:
        # 压缩那条替换（`compaction_swap`）与剪枝那条（`compaction_prune`）共用同一套
        # 位置语义（`surface_op` 闭区间 + `replacement_message`）⇒ 重放只写一遍。
        if e.get("kind") not in ("compaction_swap", "compaction_prune") \
                or str(e.get("role")) != role:
            continue
        op = e.get("surface_op") if isinstance(e.get("surface_op"), Mapping) else {}
        repl = e.get("replacement_message")
        if str(op.get("op") or "") != "replace" or not isinstance(repl, Mapping):
            continue
        start = int(op.get("start_seq") or 0)
        end = int(op.get("end_seq") or 0)
        if start < 0 or end < start or end >= len(out):
            continue
        out = out[:start] + [dict(repl)] + out[end + 1:]
    return out, next_step


def _task_fingerprint(role: str, task: str) -> str:
    """`autonomy.task_fingerprint` 的转发（延迟 import：`autonomy` 在模块级 import 本模块）。

    为什么不在这里自己算一遍哈希：指纹的口径只有一处才叫口径。两处各算一次，
    将来任何一边动一个字符（换分隔符、截断长度），续跑就会一边说"指纹一致"、
    另一边说"不符"，而没有任何判据会因此变红。
    """
    from . import autonomy as AU

    return AU.task_fingerprint(role, task)


def _note_resume_refusal(root: Path, role: str, task: str, sid: str | None, why: str,
                         *, attempted_from: int = 0, task_id: str = "") -> None:
    """续跑被拒时也落一条 `agent_run_start`：为什么拒必须留在会话记录里。

    为什么不静默返回：`--resume` 被拒的那一趟在盘上什么都没留下，读会话记录的人只会看到"上一趟到此为止"，而"
    它被人要求续过、被拒了"没有任何痕迹。这一条与 `AgentLoop.run` 里那条同名事件的区别有两个，都是刻意的：它
    带 `resume_refused` 这个码，且没有后续的 `agent_step`（一步都没跑）；它不写 `resumed_from`，而写
    `resume_attempted_from` —— 因为 `resumed_from` 的口径是"这一趟真的从第几步接着跑"（0 = 全新开始），被拒
    的续跑一步都没跑，写 0 会被读成"它从第 0 步续的"。"它想从第几步续"是另一件事，就得有另一个名字。

    `task_id`（业主 2026-10-21「全面接入」第二步）：这条 `agent_run_start` 也是"某一岗
    说的话"，编号口径与 `AgentLoop.run` 里那条 start 一致（`run_role` 开出来的那一行）。
    它此前没有这一格 ⇒ 被拒的续跑在对话线上是一条"（未记录编号）"的起趟。
    """
    payload: dict[str, Any] = {"kind": "agent_run_start", "role": role, "task": task,
                               "task_id": str(task_id or ""),
                               "waiting_for": "", "resume_refused": why,
                               "resume_attempted_from": int(attempted_from)}
    SS.append(root, payload, sid=sid)


def _secretary_for(role: str, *, root: Path | str, store: Any, registry: Any,
                   seam: Any, sid: str | None = None,
                   instance: str = "") -> Any:
    """给这一趟装配本角色自己的秘书（生产路径的唯一落点）。

    主控裁定 A5（2026-10-06）：打开秘书的模型判断。三个条件写在这一个函数里：1. 秘书自己那一档模型（业主 2026-10-14：
    「所有智能体的秘书另外共用一个 api key」）—— 设置文件里有 `secretary` 段（或它回落到的某一档）配了 key 时走
    `LlmSeam.for_secretary`（同一把 key、同一个模型，全角色的秘书共用），没配时退回本体的缝（老行为逐字不变），两条路
    都写进 `Secretary.model_source` 留痕；2. `enable_model=True` —— 关着的时候三条判断在生产里等于不存在，而"把该不该
    派的判断全写死成确定性规则"正是用户点名不要的形态，花销由 `Secretary.should_engage` 绑在问题量上（干净的派活 0 次
    调用）；3. 可归因 —— 每次判断的 `usage_id`（取不到就 `call_index`）由 `Secretary.last_judge_cost` 从缝自己落的
    `llm_call` 事件读回来、进决定台账，秘书那一档的账记在 `by_role="secretary:<本体角色>"` 上（共用一把 key 仍然分得清
    是哪个角色的秘书花的钱）。
    装配失败不抛（fail-open）：`run_role` 那一层兜住异常 ⇒ 不装配秘书（写路径关闭、判断不发生），这一趟照跑。
    """
    from . import secretary as _SEC
    from . import modelgw as _MG

    seam_for_secretary, source = _secretary_seam(role, root=root, seam=seam, sid=sid,
                                                 mg=_MG)
    return _SEC.for_role(role, root=root, store=store, registry=registry,
                         seam=seam_for_secretary, enable_model=True, sid=sid,
                         model_source=source, instance=instance)


def _secretary_seam(role: str, *, root: Path | str, seam: Any, sid: str | None,
                    mg: Any) -> tuple[Any, str]:
    """秘书这一趟用哪个缝（返回 `(缝, 来源)`；来源进 `Secretary.model_source`）。

    只有 `secretary` 段自己配了 key 才另起一个缝。 为什么不用"梯子回落到了有 key
    的那一档"作判据：回落链的末端是 `model` 段，而几乎所有工作区都配了它 ——
    那等于"默认就给每个秘书换一把新缝"，后果有两样，都不是我们想要的：
    ① 测试里那些替身网关会被一把真 key 顶掉（秘书改用真网关发请求）；
    ② 账本归口从本体角色变成 `secretary:<角色>`，历史读数跟着变。
    业主那句话的意思是"另配一把共用的 key 时用它"，所以判据就是那一格配没配。
    """
    if seam is None:
        return None, "none"
    from . import settings as SET

    try:
        spec, where = mg.spec_for(secretary=True)
    except Exception as exc:  # noqa: BLE001 —— 配置读不成 ⇒ 退回本体那一档
        return seam, f"body（秘书档读不成：{type(exc).__name__}: {exc}）"
    if not spec.configured or where != SET.SECRETARY_SECTION:
        return seam, f"body（secretary 档没配 key：{where or '空'}）"
    # 共用的三样照抄本体的缝：账本（唯一一份账）、预算上限、价格表 ——
    # 秘书那一档换的只是"用哪把 key/哪个端点/哪个模型"，不换预算窗口。
    return LlmSeam(role=f"secretary:{role}", session_root=Path(root),
                   gateway=mg.ModelGateway(spec), sid=sid,
                   usd_budget=getattr(seam, "usd_budget", None),
                   price=getattr(seam, "price", None),
                   meter=getattr(seam, "meter", None),
                   budget_of=getattr(seam, "budget_of", None)), f"secretary（{where}）"


#: 同一个 (角色, 会话) 上已经有在跑的循环时，`run_start` 的受控拒理由码（2026-11-28）。
#:
#: 归 2（研究启动失败：连跑都没开始）而不是 4（中途被叫停）：这一趟一步都没走。
#: 登记在 `stop_reasons.STOP_REASONS` 一处（退出码表只有一个落点）。
LOOP_ALREADY_RUNNING_STOP = "loop_already_running"


def loop_conflict_reading(root: Any, *, role: str, sid: str = "") -> dict[str, Any]:
    """这一趟要开循环之前，同一个 (角色, 会话) 上是不是已经有一个在跑的循环。

    真机根因（`temp/fmc/REPORT.md` R5 / 建议 3，`projects/ode-cdc`）：14:24:11 又起了
    一个 M 循环，与 09:11:08 那一趟**同一个 `task_id`、步序逐拍交错**；两条
    `agent_run_start`、一条 `agent_run_end`、两次 `task_end`（14:21:44 与 14:33:10）。
    台账里那一行在 14:21:44 就被 dispose 写成 `cancelled` 了 ⇒ "台账是终态"不能当
    "没有循环在跑"的判据。所以判据是 :func:`stopctl.live_loop_reading` 的那一份
    （会话面配平 + 进程面探活），不是台账。

    三态（本函数的口径）：
    - `refuse=True`：真的有一个在跑的循环 ⇒ 拒信点名它的 `sid` / `pid` / 起始时刻
      （以及 `task_id` 与证据来源）。第二个循环**不许静默开**；
    - `checked=False`（会话读不成、且没有活着的进程登记）：**不据此拒**（"没查成"
      不是"有人"），但 `reason` 写明没查成，调用方必须把它留在读数里；
    - `refuse=False, checked=True`：没有人在跑，放行。

    为什么"没查成"在这里选"不拒"而不是 fail-closed：这一格挡的是"多开一个循环"，
    而会话文件读不成是**常见**的（手写/截断/换版）；fail-closed 会让一个坏会话把整个
    工作区永久锁死。真正有循环在跑时，进程面（`runs/*.pid` + `alive()`）是独立证据，
    读不成会话也照样拒 —— 两路里总有一路说得清。

    返回 `{"checked","refuse","role","sid","task_id","live","reason","why"}`；
    `live` 是 `stopctl.live_loop_reading` 的原样行（`role/sid/task_id/since/instance/pid/evidence`）。
    """
    from . import stopctl

    got = stopctl.live_loop_reading(root, role=str(role or ""), sid=str(sid or ""))
    live = [dict(x) for x in (got.get("live") or ())]
    out: dict[str, Any] = {
        "checked": bool(got.get("checked")), "refuse": False,
        "role": str(role or ""), "sid": str(sid or ""), "task_id": "",
        "live": live, "reason": str(got.get("reason") or ""), "why": "",
    }
    if not live:
        return out
    first = live[0]
    out["task_id"] = str(first.get("task_id") or "")
    who = (f"角色 {first.get('role') or role}、会话 {first.get('sid') or sid or '（空）'}、"
           f"pid {first.get('pid') or '（没有进程登记）'}、"
           f"起始时刻 {first.get('since') or '（会话里没记时刻）'}")
    more = f"（另有 {len(live) - 1} 条）" if len(live) > 1 else ""
    out.update(
        refuse=True,
        why=("还没开工：同一个 (角色, 会话) 上已经有一个在跑的循环 —— "
             f"{who}{more}；它的 task_id={first.get('task_id') or '（没有台账号）'}，"
             f"证据={first.get('evidence') or '会话面'}。"
             "这一趟不另起第二个循环：真机 `projects/ode-cdc` 的形态就是同一 task 上"
             "两个 M 循环步序逐拍交错（2 条 `agent_run_start`、1 条 `agent_run_end`、"
             "两次 `task_end`），于是 14:24 之后那段「M 的决定」不是一个决策者的决定"
             "（同一个 task 上，一个说「做完了」、另一个说「没做完」）。"
             "处置：等它收工；或用 `conductor.stop` / `agentflow stop` 停掉它，"
             "`agentflow --status` 报「没有人在跑」之后再起这一趟。"
             "（台账里那一行就算是 `cancelled` 也不算「没人跑」—— 判据读的是活的循环）"),
    )
    return out


def _selfheal_opening_line(got: Mapping[str, Any]) -> str:
    """把一次 `selfheal.sweep` 的读数压成开场那一行（永远非空）。

    为什么不能只在"清了东西"时才有字：四类都 `nothing` 也是一份读数（"这一趟起跑
    查过、没有存量病态"），空串/缺省句会让读的人分不清"查过且干净"与"根本没查"。
    三档按 sweep 自己的三态给：

    - `checked=False`（有一类没查成）⇒ 用 sweep 的 `reason`（点名是哪一类）；
    - 有写后问题 ⇒ 明说"有写后问题（这一趟照跑）"（另有一条 `agent_note` 带逐条）；
    - 查成了、四类都 `nothing` ⇒ 逐字一行 `本次启动自愈：S1–S4 全 nothing`；
    - 否则用 sweep 的 `summary`（它已经念出清了几条 / 判不了几条）。

    这一行只是读数，不是门：自愈失败不许拦住这一趟（调用方的 except 也照此）。
    """
    classes = [c for c in (got.get("classes") or []) if isinstance(c, Mapping)]
    problems = [str(x) for x in (got.get("problems") or [])]
    if not got.get("checked"):
        reason = str(got.get("reason") or "").strip()
        return reason or "本次启动自愈：有一类没查成（这一趟照跑）"
    if problems:
        return ("本次启动自愈：有写后问题（这一趟照跑）—— "
                + "；".join(problems[:2]))
    if classes:
        quiet = True
        for one in classes:
            counts = (one.get("counts") if isinstance(one.get("counts"), Mapping) else {})
            if any(int(counts.get(key) or 0)
                   for key in ("healed", "unrepairable", "orphaned", "planned")):
                quiet = False
                break
            if str(one.get("state") or "") == "report_only":
                quiet = False
                break
        if quiet:
            return "本次启动自愈：S1–S4 全 nothing"
    summary = str(got.get("summary") or "").strip()
    if summary:
        return summary
    reason = str(got.get("reason") or "").strip()
    return reason or "本次启动自愈：没有读数（这一趟照跑）"


def run_role(role: str, task: str, *, store: Any, registry: Any,
             session_root: Path | str | None = None,
             conductor: Any = None, seam: LlmSeam | None = None, gateway: Any | None = None,
             max_steps: int = 30, usd_budget: float | None = None,
             workspace_root: str = "", sid: str | None = None, token: Any = None,
             from_env: bool = True, user_timeout_sec: float | None = None,
             ask_policy: str | None = None, resume: bool = False,
             stop_file: str = "", secretary: Any = None,
             monitoring_of: str = "", reconnect: Any = None,
             selfheal: bool | None = None) -> LoopRun:
    """跑一个角色的一次循环（真机或替身都走这一条）。

    `session_root` 不给时取 `store.root`：会话记录的落点就该是项目根，两处分开写迟早会出现"审计记录落在别处"
    的静默错位。

    `resume=True`（`agentflow run-agent --resume`，即 `--resume`）先读步检查点，四种结局分开（不许把"没读到"
    折成"重跑一遍"）：读不到 ⇒ `no_checkpoint`；任务指纹不符 ⇒ `checkpoint_mismatch`（拿 A 的进度续 B = 把两
    件事混成一条）；上一趟已收工（`final`）⇒ `already_finished`；停在等用户 / 其它 ⇒ 从 `resume_transcript`
    重建的那一段接着跑。无论哪条路，跑完都写一次步检查点（停在等用户时带 `waiting_for=<qid>`）；被拒的那几条
    路也各写一条 `agent_run_start`（带 `resume_refused` 与 `resume_attempted_from`；`resumed_from` 只在真的
    接着跑时才写）。

    `monitoring_of`（D-53）：这一趟是不是"被唤醒开起来的监控回合"。非空 = 唤醒的理由，
    它让这一趟的第一条增量消息带上这一支的树形读数与出口限定，并把第一步的出口收窄成
    watch / guide / 补派 / 收口（`AgentLoop._monitor_refusal`，框架闸）。空串 = 普通回合，
    改前的行为一个字不变。

    `reconnect`（连接类失败的等待闸，`reconnect.BackoffGate`）：`None` = 按设置梯子
    现造一只；`False` = 显式摘掉（改前行为）；给了对象 = 用它（判据注入小秒数的闸）。

    `selfheal`（2026-12-14 业主裁定「每次起跑时默认挂上自愈」）：只对 M 顶趟生效 ——
    在顶趟认下之后、第一拍之前跑一遍启动自愈清扫（`selfheal.sweep`，`auto=True`；
    各类的写 / 报告边界以该模块 docstring 为准），把读数写进这一趟的开场事实。

    三态：`None` = 调用方没表态 ⇒ 按业主裁定的缺省开；`True` = 显式开（产品入口
    一律显式传它）；`False` = 显式关（`--no-selfheal`，一个字节都不写）。缺省不是
    `False`：那个值会被下一个人当成"产品缺省关"照抄，而业主裁定要的正好相反。

    读数的三档都在开场事实里：跑成了（含四类全 `nothing`）⇒ `本次启动自愈：…`；
    显式关 ⇒ `本次关闭…`；不是 M 顶趟（子代理 / 没有顶趟台账号）⇒ `本次没跑…`。
    四类里有一类没查成或有写后问题，另有一条 `agent_note`（自愈失败不许带走这一趟）。
    """
    root = Path(session_root) if session_root is not None else Path(str(getattr(store, "root", "")))
    if not str(root):
        raise ValueError("run_role 需要 session_root，或一个带 root 的 store")
    if seam is None:
        seam = LlmSeam.for_role(role, session_root=root, gateway=gateway,
                                usd_budget=usd_budget, sid=sid, from_env=from_env)
    #: 装配失败的理由（空 = 装配成了 / 或者调用方自带一只）。 必须在分支之外初始化：
    #: 它只在"自动装配"那一支里被赋值，而下面对应的那一行无条件读它 —— 于是
    #: `run_role(..., secretary=<自带的一只>)` 这条路会抛 `UnboundLocalError`
    #: （2026-10-21 实测：本文件的新判据把秘书传进来时当场炸，而那是公开形参）。
    secretary_problem: str = ""
    if secretary is None:
        # A 线：每个智能体自带一名秘书（同一个类，每角色一份配置）。
        # 生产路径自动装配 —— 不给就自动造，是为了让"手稿写权移交"不需要
        # 每个调用点都记得传一个对象（那种"靠人记得"的设计在本项目里失败过多次）。
        # 失败姿态同秘书本身：造不出来 ⇒ 不装配（写路径关闭），但这不改变别的判据。
        #
        # ---- 2026-10-08（三处缺口之一）：这一支此前是光秃秃的 `except: secretary = None`
        #      —— 无日志、无事件。后果不是"少一个读数"，而是"写路径整体关闭而盘上无痕迹"：
        #     之后每一次 `handoff`（含收工那一句 `notify` 派生的手稿）都返回
        #     `{"ok": False, "error": "…没有装配秘书…"}`，而事后从会话记录里读不出
        #     "到底是哪一步、因为什么没装配"（真机没观测到，但它是结构性的）。
        #     改法与既有风格一致：落一条 `agent_note` 事件（`run` 里进程登记/插话消费
        #     读不成时就是这一种）+ 在 `run.notes` 里留一条（那一格会进
        #     `agent_run_end` 的 `notes`）。三态纪律：`except` 里不猜原因，把
        #     `type(exc).__name__` 与原文照抄。
        try:
            # 这一支是 run_role 的兜底装配（AgentLoop 还没造出来，读不到实例标签）：
            # 按角色级 actor 造，实例级那一档由 `AgentLoop.secretary` 那条路负责。
            secretary = _secretary_for(role, root=root, store=store, registry=registry,
                                       seam=seam, sid=sid)
            if conductor is not None and getattr(conductor, "secretary", None) is None:
                # M 的派活路径也接同一套钩子（`draft/54 §2` 的第 3 个落点）。
                conductor.secretary = secretary
        except Exception as exc:  # noqa: BLE001 - 秘书没装配不等于这一趟不能跑（fail-open）
            secretary = None
            secretary_problem = (f"秘书装配失败（{type(exc).__name__}: {exc}）⇒ 这一趟没有秘书："
                                 "手稿的写路径整体关闭（`handoff` 与收工 `notify` 派生那一份"
                                 "都写不成，返回 `ok is False`），而这一趟照跑。"
                                 "装配入口：`agent_loop._secretary_for` / `Secretary.for_role`")
            SS.append(root, {"kind": "agent_note", "role": role,
                             "note": secretary_problem}, sid=sid)
    loop = AgentLoop(role=role, session_root=root, registry=registry, seam=seam,
                     conductor=conductor, max_steps=max_steps, workspace_root=workspace_root,
                     sid=sid, token=token, store=store, user_timeout_sec=user_timeout_sec,
                     ask_policy=ask_policy, stop_file=str(stop_file or ""),
                     secretary=secretary, reconnect=reconnect)
    # ---- D-53：这一趟是不是"被唤醒开起来的监控回合"（由 `autonomy` 在轮边界上判定）。
    # 它让第一条增量消息带上树形读数与出口限定，并在这一步上收窄出口（框架闸，
    # 见 `_monitor_refusal`）。空串 = 普通回合（改前行为一个字不变）。
    loop.monitor_of = str(monitoring_of or "")
    summoned_by = S.CONDUCTOR_ROLE if role == S.CONDUCTOR_ROLE else ""
    start_depth = 1 if role == S.CONDUCTOR_ROLE else 2
    # ---- 同一个 task 不许两个循环并发（2026-11-28，业主授权的收工通道改动）
    #
    # 真机根因（`temp/fmc/REPORT.md` R5 / 建议 3，`projects/ode-cdc`）：14:24:11 又起了
    # 一个 M 循环（`summoned_by=user`），与 09:11:08 那一趟**同一个 `task_id`、
    # 步序逐拍交错**：A 的 idx=103/104/105… 与 B 的 idx=0/1/9/10… 交替落盘，
    # 2 条 `agent_run_start`、1 条 `agent_run_end`、两次 `task_end`。而台账里那一行
    # 早已被 dispose 写成 `cancelled`（14:21:44）⇒ **台账终态不能当"没人跑"的判据**，
    # 判据必须是"活的循环"（`stopctl.live_loop_reading`：会话面配平 + 进程面探活）。
    #
    # 为什么放在开行之前（而不是开行之后）：`open_top_level_run` 会顺手把同角色遗留的
    # `running` 顶趟标成 `failed`（`_sweep_stale_top_running`，它假设"一个进程一趟"）——
    # 那会把**正在跑的那一趟**标死。所以先判、拒了就不开行（也不产生第二行台账）。
    conflict = loop_conflict_reading(root, role=role, sid=sid)
    if conflict.get("refuse"):
        why_text = str(conflict.get("why") or "")
        _note_resume_refusal(root, role, task, sid, LOOP_ALREADY_RUNNING_STOP,
                             task_id=str(conflict.get("task_id") or ""))
        SS.append(root, {"kind": "agent_note", "role": role, "note": why_text}, sid=sid)
        refused = LoopRun(role=role, task=task,
                          # 字面量与 :data:`LOOP_ALREADY_RUNNING_STOP` 必须一致：退出码表那条
                          # 扫描面（`tests/test_run_agent_exit_code_table.py`）只认字面量生产点，
                          # 常量在那里扫不到。漂了由 `test_fixfinal_*` 那一条当场红。
                          stop_reason="loop_already_running", final=why_text)
        refused.notes.append(why_text)
        return refused
    if not conflict.get("checked") and conflict.get("reason"):
        SS.append(root, {"kind": "agent_note", "role": role,
                         "note": ("同一个 task 有没有第二个循环在跑：这一格没查成"
                                  f"（{conflict.get('reason')}）⇒ 不据此拒，但也不把它"
                                  "读成「没有人在跑」")}, sid=sid)
    # ---- F1（`44 J-32` 的"往前走"半）：给这一趟开一条 tasks 行，并让它成为
    # 这一趟每一次模型调用的 `task_id`。
    #
    # 改前这里是 `my_task_id=""`：`llmseam._charge_ledger` 把空串归一成 `None`，
    # 于是这一趟花的每一笔钱在账上都读不出"属于哪一次召唤"（真机 51%~66% 的账如此）。
    # 只填不建行是负收益（每行都会成 `dangling_usage_task` 的 error）⇒ 两件事同批。
    # 失败姿态：开行失败不打断这一趟（留不下来的是读数，不是这一趟的活）。
    top_tid = ""
    if conductor is not None and hasattr(conductor, "open_top_level_run"):
        # ---- 一个工作区只有一个 M（业主 2026-12-11）----
        #
        # 口径逐字：「一个工作区只有一个 M，不能起一趟就一个 M，就是向那个唯一的 M
        # 发消息罢了。起一趟和插话其实都差不多，都是给 M 派任务。」
        #
        # 所以 M 这一档先问 `claim_top_level_run`：台账里已经有那个 M 就续它
        # （换 `started_at`、上一趟进 `runs[]`，不新开行）；没有才开新行。
        # 别的角色 / 还没有这个方法的主控照旧走 `open_top_level_run`（改前同形）。
        _open = getattr(conductor, "claim_top_level_run", None)
        try:
            top_tid = (_open(role, task) if callable(_open)
                       else conductor.open_top_level_run(role, task))
        except Exception as exc:  # noqa: BLE001 - 开行失败不许打断顶趟（损失的是读数）
            log = getattr(conductor, "_log", None)
            if callable(log):
                log(f"顶趟开行失败（这一趟的账会读不出归属）：{type(exc).__name__}: {exc}")
    # ---- 启动自愈清扫（2026-12-13）：只对 M 顶趟跑，且必须在顶趟认下之后 ----------
    #
    # 为什么在顶趟认下之后：工作区只有一个 M，`claim_top_level_run` 会把那一行翻成
    # running；S1 找"最近的存活祖先"时，M 那一行才真的是活的。子代理这一趟不跑：
    # 它拿到的台账号是子行，扫出来的活项会被转交给它自己。
    #
    # `auto=True`（业主 2026-12-13 裁定）：S1–S3 是所有权 / 义务，自动写；S4 的空载体签
    # 按 `selfheal` 自己那一档（自动钩子的写 / 报告边界在模块 docstring 里）—— 这一层
    # 只负责把读数念进开场，不另判一遍。真要补写走显式入口 `repair --selfheal --apply`
    # （或 B 在义务里按正路重登记）。
    #
    # 2026-12-14 业主裁定「每次起跑时默认挂上自愈」：`None`（调用方没表态）按开算，
    # 只有显式 `False`（`--no-selfheal`）才一个字节都不写。开场那一行三档都给读数
    # （全 nothing / 本次关闭 / 本次没跑），不是空串 —— 见 `_selfheal_opening_line`。
    requested_selfheal = True if selfheal is None else bool(selfheal)
    heal_top = (str(role) == S.CONDUCTOR_ROLE and str(top_tid or "")
                and conductor is not None)
    selfheal_text = ""
    if not heal_top:
        selfheal_text = ("本次没跑（只有 M 顶趟跑启动自愈；子代理不跑）"
                         if str(role) != S.CONDUCTOR_ROLE
                         else "本次没跑（这一趟没有 M 顶趟台账号）")
        loop.selfheal_text = selfheal_text
    elif not requested_selfheal:
        selfheal_text = "本次关闭（这一趟没有开启动自愈）"
        loop.selfheal_text = selfheal_text
    else:
        try:
            from . import selfheal as _SH

            _got = _SH.sweep(root, store=store, conductor=conductor, apply=True,
                             current_task_id=str(top_tid), auto=True)
            selfheal_text = _selfheal_opening_line(_got)
            loop.selfheal_text = selfheal_text
            if not _got.get("checked") or _got.get("problems"):
                details = [str(x) for x in (_got.get("problems") or [])]
                for one in (_got.get("unreadable") or []):
                    if isinstance(one, Mapping):
                        details.append(f"{one.get('class')} 没查成：{one.get('why')}")
                if not details:
                    details = [selfheal_text]
                SS.append(root, {
                    "kind": "agent_note", "role": role,
                    "note": ("启动自愈清扫有一类没查成/有写后问题（这一趟照跑）："
                             + "；".join(details)),
                }, sid=sid)
        except Exception as exc:  # noqa: BLE001 —— 自愈失败不许带走这一趟
            selfheal_text = (f"本次没跑成（{type(exc).__name__}: {exc}）"
                             "——这一趟照跑，但盘上的存量病态这一趟没清")
            loop.selfheal_text = selfheal_text
            SS.append(root, {"kind": "agent_note", "role": role,
                             "note": selfheal_text}, sid=sid)
    # ---- 用户指定单条执行的角色：自己给自己开名册行 + 读写面（业主 B-5）
    #
    # 为什么落在这里：B-5 之后 L 没有入边（没有任何角色能派它），于是"父的秘书
    # 在 `Conductor._register_roster` 里登记"这条路永远走不到 —— 而业主明确要求
    # 单条执行时同样有名册行与读写面。判定不在这里写死角色名：读
    # `leanscope.LEAN_ONLY_ROLES`（"由 Lean 开关决定存在性、只能由用户起"的那一批），
    # 于是将来若多一个同类角色，它自动得到同一份台账。
    # 失败姿态是 fail-open：拿不到名册/面 ⇒ 这一趟照跑，只在 `notes` 里留一句。
    solo_problem: str = ""
    if (secretary is not None and str(top_tid or "")
            and str(role) in _LEANSCOPE.LEAN_ONLY_ROLES):
        try:
            got = secretary.open_solo_entry(task_id=str(top_tid), task=str(task))
        except Exception as exc:  # noqa: BLE001 - 少一份名册不许带走这一趟
            solo_problem = f"单条执行的名册没登记（{type(exc).__name__}: {exc}）"
        else:
            solo_problem = str(got.get("problem") or "")
    if solo_problem:
        # fail-open 不等于静默：事件在盘上（读数跟着这一趟走），run.notes 在收尾补。
        try:
            SS.append(root, {"kind": "agent_note", "role": role,
                             "note": solo_problem}, sid=sid)
        except Exception as exc:  # noqa: BLE001 - 留痕写不成本身不许带走这一趟
            solo_problem = (f"{solo_problem}（事件也没写成："
                            f"{type(exc).__name__}: {exc}）")
    # ---- 顶趟那一行必落终态（2026-11-02，83 的 113 分钟）
    #
    # 改前：收行那一段在 `loop.run()` 返回之后，而且是顺序语句 —— `run()` 一抛异常、
    # 或者一阻塞，那一行就永远 `running`。83 的真机读数：`t-000001` 停在 02:01:31 那一行上，
    # M 从 04:50:45 起 113 分钟没有新步，台账却写"在跑"，只有人工写 `.agentflow-stop` 才收场。
    #
    # 现在：唯一的收行出口是下面这个闭包（幂等），三条路都从它进来 ——
    #   ① 正常出口（`run()` 返回之后）；② 五条"续跑被拒"的提前 return；
    #   ③ `finally` 兜住"抛异常 / 被打断"那一档（落 `crashed`）。
    # 三档的措辞与 `(status, outcome)` 由 `Conductor.finish_top_level_run` 一处映射。
    top_closed: dict[str, bool] = {"done": False}
    top_problems: list[str] = []

    def _this_run_as() -> Any:
        """以这一趟顶层的身份跑一小段（号 + 会话身份都挂在 `calling_as` 上）。

        ## 为什么这一层必须有挂点（2026-11-17，AH3）

        真机 `projects/lp-ball-2` 的 `usage_ledger` 里 3 行 `task_id=""`、`role=M`，
        note 是「调用方没给 task_id，且不在任何 ambient 里」（$0.000458）。它们不是
        本体循环的调用（那些由循环显式传 `task_id=self.my_task_id`，全部有主），而是
        循环体里发出去的秘书判定（`secretary:tool_name`）：`Secretary.judge` 不传
        `task_id`，归口只能靠 `ambient_task_id()` —— 而 `run_role` 这条顶层路此前
        一个 `calling_as` 都没有。号就在手上（`top_tid`），缺的是把它挂进上下文的
        那一次 `set`。

        ## 为什么也包 `_close_top`

        顶趟自己那一行 `task_end` 走 `finish_top_level_run` → `Conductor.finish`，
        而 `finish` 的会话落点读 `current_session()[1]`（AH4）。收行发生在本方法
        返回之后/异常兜底里，调用方的上下文已经不在了 ⇒ 不挂这一下，顶趟那一行
        仍会落进缺省会话（真机 48 条 `task_end` 里就有它）。三条收行出口（正常 /
        续跑被拒 / 崩溃）都走同一个闭包，所以只挂在这一处就够。

        形态与 `_do_tool` / `LlmBackend.call` 的两处既有挂点逐字同源：号、角色、
        会话根、sid 四个都传（父的两格刻意不传 —— 顶层没有父，与既有挂点同义）。
        """
        from .conductor import calling_as

        return calling_as(str(top_tid or ""), role,
                          session_root=str(root or ""), sid=str(sid or ""))

    def _close_top(stop_reason: str, detail: str = "",
                   cut_off: Sequence[str] = ()) -> None:
        """把顶趟那一行收成终态（幂等：只写一次；没有台账号 ⇒ 什么都不做）。"""
        if top_closed["done"] or not top_tid:
            return
        top_closed["done"] = True
        try:
            with _this_run_as():
                conductor.finish_top_level_run(
                    top_tid, stop_reason=str(stop_reason or ""), detail=str(detail or ""),
                    # D22：只传原料（编号列表）；"掐断了 N 个…"那句措辞与计数在
                    # `finish_top_level_run` 一处组装（父行只有那一个组装点）。
                    cut_off_children=list(cut_off or ()))
        except Exception as exc:  # noqa: BLE001 - 收行失败不许带走这一趟的产出
            log = getattr(conductor, "_log", None)
            if callable(log):
                log(f"顶趟收行失败（{top_tid}）：{type(exc).__name__}: {exc}")
            top_problems.append(
                f"顶趟那一行没写成终态（{type(exc).__name__}: {exc}）："
                "台账上它会停在 running（这一趟的产出不受影响）")

    def _refused(got: LoopRun) -> LoopRun:
        """续跑被拒那一档：先收行，再把这一趟的结局返回（不许留在 running）。"""
        _close_top(got.stop_reason, got.final)
        return got

    run: LoopRun | None = None
    ran = False

    def _write_checkpoint() -> None:
        """落这一趟的步检查点（`runs/agent-<角色>-<会话号>.json`，带 `end_ts`）。

        三档（与 `save_run_checkpoint` 的 docstring 同一套）：
        - 跑完的那一趟 ⇒ 步数/花销/缓存汇总都取自 `LoopRun`（`step_source="run"`）；
        - 崩溃的那一趟 ⇒ 步数从会话记录重建（重建不出就是 0），`step_source="crash"`
          —— 步数没拿到不等于"它一步都没走"，档位差别在盘上；
        - 续跑被拒那五档 ⇒ 一步都没跑，不落（覆盖上一份等于把"上一趟做到第几步"抹掉）。
        """
        if run is not None:
            problem = save_run_checkpoint(
                root, role, sid, task=task,
                step=run.resumed_from + len(run.steps),
                stop_reason=run.stop_reason, waiting_for=run.waiting_for,
                spend=run.spend,
                # 与 `spend` 同源、同一刻：`run()` 末尾（收工汇总那一节）已经把它算好了，
                # 这里只是把它一起落盘 —— 此前写文件这条路自己拼了一份九格的 dict，
                # 没拿到 `LoopRun` 的这一面。
                prompt_cache=run.prompt_cache,
                started_at=run.started_at, end_ts=run.ended_at)
            if problem:
                run.notes.append(
                    f"这一趟的步检查点没写成（{problem}）：下一趟 `--resume` 会读到"
                    "更早的一份（或读不到），于是它要么多跑几步、要么如实报'没查成'")
            return
        if not ran:
            return
        step0 = 0
        try:
            _after, step0 = resume_messages(root, role, sid, task=task)
        except Exception:  # noqa: BLE001 - 重建不出就按 0 落，但档位标 crash
            step0 = 0
        problem = save_run_checkpoint(root, role, sid, task=task, step=int(step0),
                                      stop_reason="crashed", step_source="crash")
        if problem:
            top_problems.append(f"崩溃那一趟的步检查点没写成（{problem}）")

    try:
        if resume:
            cp = load_run_checkpoint(root, role, sid)
            if cp is None:
                # 2026-10-18（缺陷 ㉑，真机 `projects/t3a` 抓到）：检查点只在 `loop.run()`
                # 返回之后才写，于是被 kill/崩溃的运行永远没有检查点 ——
                # 而"被 kill"恰恰是 `--resume` 存在的唯一理由。真机读数：t3a 跑了 97 次调用、
                # 40 条实验、$1.05，`--resume` 却回 `no_checkpoint`，一条活都接不上。
                # 但会话记录里有每一步（`agent_step` 事件）⇒ 用 `resume_messages` 重建：
                # 重建得出步数就接着跑（这不是"从第 1 步重跑"）；重建不出就仍然如实拒。
                _rebuilt, _step0 = resume_messages(root, role, sid, task=task)
                if _step0 > 0:
                    cp = {"step": int(_step0), "task": str(task),
                          "fingerprint": _task_fingerprint(role, task),
                          "waiting_for": "", "stop_reason": ""}
                else:
                    _note_resume_refusal(root, role, task, sid, "no_checkpoint",
                                         task_id=top_tid)
                    return _refused(LoopRun(
                        role=role, task=task, stop_reason="no_checkpoint",
                        final=(f"要求续跑，但既读不到检查点"
                               f"（{run_checkpoint_path(root, role, sid)}），"
                               "也重建不出会话记录里的任何一步 ⇒ 没查成。"
                               "不许当成'从第 1 步重跑'：重跑会把已经做过的活再做一遍。")))
            if str(cp.get("fingerprint")) != _task_fingerprint(role, task):
                # 指纹不符时「不给」 `attempted_from`：那份检查点是另一个任务的，
                # 它的 `step` 数不是"这件事做到第几步"。
                _note_resume_refusal(root, role, task, sid, "checkpoint_mismatch",
                                     task_id=top_tid)
                # `draft/37` §140：拒信要把检查点里那条任务原文交回去（照抄就能续）。
                # 实测（2026-10-05，两个工作区各撞一次）：用"原任务"去续一条以"续作任务"
                # 起的检查点 ⇒ 被拒，而拒信里没有那句该照抄的话，于是那一段成了空段
                # （一步都没跑，而驱动器还以为它在跑）。
                was = str(cp.get("task") or "")
                return _refused(LoopRun(
                    role=role, task=task, stop_reason="checkpoint_mismatch",
                    final=("检查点里的任务指纹与这次的任务不一致 ⇒ 不许续跑："
                           "拿一个任务的进度去续另一个任务会把两件事混成一条，"
                           "而那条记录看起来完全正常。要接着跑就照抄检查点里那条"
                           f"任务原文（`{run_checkpoint_path(root, role, sid)}` 的 "
                           f"`task` 字段）：\n{was}")))
            if str(cp.get("stop_reason")) == "final":
                _note_resume_refusal(root, role, task, sid, "already_finished",
                                     attempted_from=int(cp.get("step") or 0), task_id=top_tid)
                return _refused(LoopRun(
                    role=role, task=task, stop_reason="already_finished",
                    final="上一趟已收工（final），续跑没有意义：没有要做的事。"
                          "要做新的事就给一个新的任务原文（那会换一份检查点）。"))
            waiting = str(cp.get("waiting_for") or "")
            if waiting:
                # 上一趟停在等某个问题：还没人答就「再停一次」，不许静默接着跑。
                #
                # 为什么这条必须在跑之前判（而不是靠模型自己"看见提示词里没有问题"）：
                # 续跑那一段的提示词里带着"我上次问了 q0001"，而模型完全可以自行决定
                # "既然没人答，我按最保守的做法继续" —— 那正是用户 2026-10-03 裁掉的
                # 形态（"就停着"）。框架这一层必须把"没答"死死地钉住：
                # 没有回答事件，就没有下一步。
                answered = {str(r.get("qid") or "") for r in U.read_replies(root, sid=sid)}
                if waiting not in answered:
                    _note_resume_refusal(root, role, task, sid, "still_waiting",
                                         attempted_from=int(cp.get("step") or 0),
                                         task_id=top_tid)
                    return _refused(LoopRun(
                        role=role, task=task, stop_reason="waiting_for_user",
                        waiting_for=waiting,
                        final=(f"还在等 {waiting} 的回答：没有人答就不接着跑"
                               "（不许把「没答」当成默许，也不许从没答的地方重跑）。"
                               f"用 `agentflow --root {root} answer {waiting} \"<回答>\"{f' --sid {sid}' if sid else ''}` 答完，再用 "
                               f"`agentflow --root {root} run-agent --resume …"
                               f"{f' --sid {sid}' if sid else ''}` 续跑。")))
            # S-C 第 ② 步：续跑的载体换成了消息序列（`resume_messages`）——
            # 重建出来的那份要么逐条相等、要么这一步没查成（三态：不猜、不从第 1 步重跑）。
            rebuilt, step0 = resume_messages(root, role, sid, task=task)
            if step0 <= 0:
                _note_resume_refusal(root, role, task, sid, "resume_no_transcript",
                                     attempted_from=int(cp.get("step") or 0), task_id=top_tid)
                return _refused(LoopRun(
                    role=role, task=task, stop_reason="resume_no_transcript",
                    final=("要求续跑，但会话记录里重建不出这一趟的任何一步"
                           "（同角色 + 同任务原文的 `agent_step` 一条都没有）"
                           "⇒ 没查成：不许从第 1 步重跑。")))
            ran = True
            with _this_run_as():
                run = loop.run(task, summoned_by=summoned_by, my_task_id=top_tid,
                               depth=start_depth, resumed=(rebuilt, step0),
                               waiting_for=str(cp.get("waiting_for") or ""))
        else:
            ran = True
            with _this_run_as():
                run = loop.run(task, summoned_by=summoned_by, my_task_id=top_tid,
                               depth=start_depth)
        # ---- F1：顶趟也要收行（开了不收 = 台账上永远一条 `running`）
        _close_top(run.stop_reason, run.final, run.cut_off_children)
    finally:
        # ③ 兜底：抛异常 / 被打断时也收行（`crashed` 在三档里落 done/no_result +
        # 「收工没做成：crashed」）。它是兜底、不是唯一出口 —— ① 与 ② 在上面。
        if not top_closed["done"]:
            _close_top("crashed", "循环在落到自己的终态之前抛了异常（这一趟没有收工）")
        _write_checkpoint()

    if top_problems and run is not None:
        run.notes.extend(top_problems)
    if solo_problem and run is not None:
        run.notes.append(solo_problem)
    # `R2b-⑲`：M 的状态读数 —— 秘书台账里的坏行要在这一趟的读数里看得见
    # （不是门：坏行只说明那几行读不出来，不改变任何判定；读不到与"没问题"必须分开）。
    try:
        bad = list(secretary.decision_problems()) if secretary is not None else []
        if bad:
            run.notes.append(f"秘书台账有 {len(bad)} 行读不出来（如实报，不当成'没有问题'）："
                             f"{bad[:3]}")
    except Exception as exc:  # noqa: BLE001 - 读数坏了不许带走这一趟
        run.notes.append(f"秘书台账的坏行这一格没读成：{type(exc).__name__}: {exc}")
    if secretary_problem:
        # "没装配秘书"这一事实要能被后续读到：事件在盘上（上面那一支落的
        # `agent_note`），而这一份跟着返回值走 —— 两条路都要有，缺一条就会有人
        # 只看其中一处而以为"秘书没问题"。
        run.notes.append(secretary_problem)
    return run


def selftest() -> int:
    """自检：形状判定与收件箱（不需要模型、不需要网络）。"""
    problems: list[str] = []

    def check(ok: bool, what: str) -> None:
        """记一条自检结论（不通过就写进 problems，供最后统一打印）。"""
        if not ok:
            problems.append(what)

    shape, payload, problem = _shape_of({"tool": "graph.stats", "args": {}})
    check((shape, problem) == ("tool", ""), f"tool 形状判错：{shape}/{problem}")
    check(payload.get("name") == "graph.stats", "tool 名字没取到")
    shape, _p, problem = _shape_of({"summon": {"role": "E", "action": "run_experiment"}})
    check((shape, problem) == ("summon", ""), f"summon 形状判错：{shape}/{problem}")
    shape, _p, problem = _shape_of({"summon": {"role": "Z", "action": "x"}})
    check(shape == "" and "不在" in problem, "不存在的角色没有被拒")
    shape, _p, problem = _shape_of({"tool": "a", "final": "b"})
    check(shape == "" and "一次只能说一件事" in problem, "两种形状同时出现没有被拒")
    shape, payload, problem = _shape_of({"final": "做完了", "evidence": ["c-0001"]})
    check((shape, problem) == ("final", "") and payload["evidence"] == ["c-0001"],
          "final 形状判错")

    import tempfile

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        msg_id, problem = send_message(root, sender="M", to="D", subject="任务", body="看一下这个")
        check(problem == "" and msg_id == "m0001", f"发消息失败：{msg_id}/{problem}")
        digest, fresh, problems_ = inbox_digest(root, "D", sid=SS.session_id())
        check("看一下这个" in digest and fresh == ["m0001"], f"收件箱没读到：{digest!r}/{fresh}")
        check(not problems_, f"读会话时报了问题：{problems_}")
        mark_delivered(root, "D", fresh, sid=SS.session_id())
        digest2, fresh2, _ = inbox_digest(root, "D", sid=SS.session_id())
        check(fresh2 == [] and "（新）" not in digest2, "投递登记没有生效")
        other, fresh_other, _ = inbox_digest(root, "E", sid=SS.session_id())
        check("（没有收到留言）" == other and fresh_other == [], "别人的留言跑进了 E 的收件箱")

    if problems:
        print("SELF-CHECK FAILED")
        for p in problems:
            print("  -", p)
        return 1
    print(f"SELF-CHECK DONE（{len(SHAPES)} 种形状的形状判定 + 消息投递与隔离）")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(selftest())

def _surface_root_decision(surface: str) -> tuple[str, bool]:
    """这一趟该不该把 `fs.*` 的根切到面上：返回（要用的面；空串 = 不切）与"是否因空而退回"。

    口径（2026-10-22 真机）：空面不算切面。切面是为了"把这一趟要用的那一块切进来"；
    切一个空目录进去等于把这一趟的手脚绑住（真机上 G 因此读不到 `out/package/main.tex`）。
    面读不到（路径不存在 / 不是目录）与面是空的同属"不切"这一档，但两者都留痕，
    不许静默退回项目根冒充"面切过了"。
    """
    text = str(surface or "")
    if not text:
        return "", False
    path = Path(text)
    try:
        if not path.is_dir():
            return "", True
        if not any(path.iterdir()):
            return "", True
    except OSError:
        return "", True
    return text, False
