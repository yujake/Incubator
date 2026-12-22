"""秘书与提示词的双向对齐（2026-10-07 所有者逐字要求："需要双向对齐"）。
## 这份判据要治的两个方向
调提示词时，秘书常常被当作"接住方"（`draft/63 §2` 的"谁接住"那一栏大量写的就是它）。但"它接住了"这句话有两个方向，任缺一边都会静默出错：
- 方向一（代码 → 提示词）：秘书真的做这件事（代码里有落点、有生产调用点），可是没有任何角色被告知 ⇒ 它的输出没人看、它的提醒没人接 ⇒ 能力等于不存在。- 方向二（提示词 → 代码）：提示词里对角色承诺了"秘书会替你 X"，
而代码里没有这件事 ⇒ 角色按承诺行事，撞墙时没人接。
## 为什么不能靠"读一眼"（`draft/63 §4-5` 的血账）
上一批减负把"你是只读角色：不许写/改任何数据"整句删了：C 被一条判据抓住，H 没有任何东西会红。⇒ "谁接住"必须被机器钉住，不能凭一句话当它接住了。
## 表怎么读
`DUTIES` 里每一项是一条职责：代码真身（`code`）· 生产调用点（`call`，逐处写 文件:行）· 可见性（`visibility`）：
- `prompt` —— 角色应当知道它（且有出口探针命中）；- `conditional` —— 只有一部分角色应当知道它；`roles` 是登记下来的那一批（注意：刻意不写"由某个代码条件推导"：实测 `duty2` 的可见集
{D,E,F,G,M} 不等于"有出边的角色"（A/B/H/V 也有边）⇒ 写一个猜的条件比登记更松。登记 + 等额 = 改了就红，人来裁）；- `internal` —— 框架内部用，角色不需要知道；必须写明 `why`，
且任何提示词的出口探针都不许命中它（否则就成了"提示词在承诺一件角色看不见的事"）。
`pin` 是"某个方法今天没有生产调用点"的登记（有产出方没调用点的东西要留读数，不许沉默）。
## 反真空
判据会报：扫了几个角色 · 抽到几句"对秘书的承诺" · 表里几项职责 ·`duty=N` 在代码里出现了几个 N。任何一个是 0 ⇒ 这一格没查成，不是没问题。
"""

from __future__ import annotations

import dataclasses
import pathlib
import re
import tempfile

import pytest

#: 四项职责 + 交接手稿那一族。`call` 里的行号只作"人读时去找"的线索 ——
#: 判据不按行号断言（锚点纪律 A：行号会漂），它只断言"这个符号在生产面被调用过 ≥1 次"。
DUTIES: dict[str, dict[str, object]] = {
    "duty1_prescreen": {
        "code": "prescreen",
        "where": "secretary.py",
        # 2026-10-19 现盘重测（原写 617/662 早已漂掉；判据只按符号断言，这三处是给人找的线索，
        # 所以要跟着盘走 —— 治表腐烂时一并更新，判据本体一个字没改）。
        "call": ("`secretary_judge.py::JudgeMixin.prescreen` 的三处生产调用点（都在 `secretary_outbound.py`）",),
        "visibility": "prompt",
        # 2026-10-19：探针补两词。职责 1 的真身是整条"格式与内容优化"：
        # `optimize_outbound` = `wash_delegation`（洗格式）+ `prescreen`（预筛）。
        # 原先那两个探针只够认领"名字必须是真的 / 会被拒"这一半，洗格式那一半
        # （`wash` / `changes` / `refused` 三格读数）没有任何条目认领 ⇒ 角色看到
        # `washed=true` 也不知道自己被改了哪几处。
        "probe": ("会被拒", "名字必须是真的", "预筛报警", "洗过的格式"),
        "why": "派活前预筛：被拒时给出并列候选，角色必须知道有这一步，否则它只会瞎猜名字。"
               "⚠️ 本条目同时认领**洗格式**那一半（职责 1 的另一段）—— 角色看到的是两段"
               "合并后的**一个**结果，所以它必须同时认得这两件事的读数",
    },
    "duty2_assess": {
        "code": "assess_delegation",
        "where": "secretary.py",
        "call": ("agent_loop.py::AgentLoop._outbound_hook", "conductor.py:2378"),
        "visibility": "conditional",
        #  2026-10-16 收窄 {D,E,F,G,M} → {D}；2026-10-19 又放回十个，两次都不是
        # "跟着提示词变"，而是两件不同的事被记成了一件事：
        #
        # - 2026-10-16 那次收窄针对的是动作名 `assess` 经伙伴表外泄（那四个角色此前
        #   靠 `partners_lines` 逐条印"可调用动作：… assess（必填 qid）……"看到它）。
        #   收窄本身成立：`assess` 是 D 自己的动作（判证据是否就绪），别人不需要知道。
        # - 但 `assessment` 是秘书的结果键：`agent_loop.py` 的 `_outbound_hook` 对
        #   每一个会派活的角色都无条件调 `assess_delegation`，把结论塞进那一步的结果。
        #   角色不认识这个键，就只能猜"这一格是什么"。
        #
        # ⇒ 探针里那个裸 `assess` 一并删掉：它今天命中的是 `D.assess`（错的东西），
        # 而它把"动作名"与"结果键"混成一条探针，正是上一版看不见缺口的原因。
        # 2026-10-23：`L` 立项后，`roles` 由十格补到十一格 —— 旧名单记录的是
        # L 立项前的角色数。L 是普通角色（出边有 C，它会派活），`_outbound_hook`
        # 同样把 `assessment` 塞进它的那一步 ⇒ 它的提示词里也必须认得这个键。
        "roles": ("A", "B", "C", "D", "E", "F", "G", "H", "L", "M", "V"),
        "probe": ("该不该派", "建议你换", "评估这次派活", "都是秘书给的",
                  "秘书替你算的", "秘书说可以", "不替你拦"),
        "why": "委派评估：'该不该派这一件'（`DECISIONS` 那张词表）+ 同 key 是否重复。"
               "可见性是**十一角色**，理由见上面那两条 ⚠️：收窄针对动作名，"
               "而这条认领的是**结果键**（谁派活谁就收到它）。"
               "⚠️ 探针是**登记**的不是推导的：多一个/少一个都要人来裁",
    },
    "duty3_closure": {
        "code": "remind_closure",
        "where": "secretary.py",
        "call": ("conductor.py::SummonHandle.wait",),
        # 2026-10-19：原写 `prompt`（= 十个角色都该知道）+ 探针 `收件箱`/`待办`。
        # 两个错，各自都是假命中：`收件箱` 命中的是"留言会在收件箱里看到"（留言通道），
        # `待办` 命中的是 A 的 `run_once` 领取待办。而真身只在M 的秘书上跑
        # （`conductor.py::SummonHandle.wait`，收尾扫描），读数落 `stats()["closure_reminders"]`。
        "visibility": "conditional",
        "roles": ("M",),
        "probe": ("closure_reminders", "未闭环提醒", "在收尾扫描时列出来",
                  "没装配秘书"),
        "why": "闭环提醒：M 的秘书在收尾时列出**谁提交了没人接手 / 谁接了手没终态**，"
               "落在 `conductor.stats()['closure_reminders']`。只有 M 读得到它 ⇒ "
               "登记成 conditional + roles=('M',)；有名单不处置与'查过了没问题'"
               "在报告里必须分得开",
    },
    # S1k-2（2026-10-08 深夜）：名册那一族。提示词里承诺了三件事，这里逐条认领
    # （`code` = 真身，`call` = 生产调用点）。
    "roster_add": {
        "code": "roster_add",
        "where": "secretary.py",
        "call": ("agent_loop.py:4958",),
        "visibility": "prompt",
        "probe": ("父可以自己提名", "由秘书分配", "秘书分配", "名字一经分配"),
        "why": "造一个子代理时登记名册（并分配/核对名字）：名字被占或已销号就受控拒绝，"
               "不许静默改名 —— 角色必须知道这条，否则它会以为换个名字重发就能过",
    },
    "roster_retire": {
        "code": "retire",
        "where": "secretary.py",
        # 两处生产调用点，两条不同的入口，落的是同一份名册：
        #   · `agent_loop.py:4470` —— 循环形态 `{"retire": {"name": …}}`（父说一句"退役"，按名册名）；
        #   · `tools/conductor_tools.py` 的 `conductor_retire_child` —— 工具形态
        #     （D-59：父发起、秘书落实，`task_id` 是绝对编号，名册名由秘书换算）。
        "call": ("agent_loop.py:4470", "conductor_tools.py 的 conductor_retire_child"),
        "visibility": "prompt",
        # D-59（2026-10-26）加第三条探针「销号」：父代理现在「主动」销号的入口是一件工具，
        # 提示词里那几句（"主动销号…" / "原样落进名册/销号名单" / "销号 ≠ 停止"）都含这两个字，
        # 必须由同一条职责认领 —— 否则方向二会红（承诺了秘书会做、而表里没有一条认领它）。
        # 刻意用裸「销号」而不是逐句抄一遍：这一条职责覆盖的就是"销号"这件事的整个说法面，
        # 逐句登记会在下一句改措辞时静默漏掉（而漏掉的形态正是"承诺没人接"）。
        "probe": ("让一个子代理退役", "父决定", "销号", "两个入口落到同一处"),
        "why": "退役由父说、秘书做（三分支）：角色必须知道有这件工具，否则它只能干等。"
               "D-59 之后这条职责也有工具入口（`conductor.retire_child`，父发起、秘书落实），"
               "提示词里点它的那几句同样归这条认领。"
               "p204 再加一条探针「两个入口落到同一处」：循环协议那一段把 `{\"retire\": …}` 形与 "
               "`conductor.retire_child` 写成「落到秘书那一侧的同一处」，那一句同样在承诺"
               "秘书会接住销号，不登记就是方向二的缺口",
    },
    # p204（2026-10-27 收口）：指导下发是「沿绝对编号链逐级由秘书转发」。提示词里那几句
    # （十格 policy 的同一句、M 的处置那一条、以及工具说明里"每一跳的秘书只看链头往下转"）
    # 都在承诺"秘书会接着往下转"，所以它必须有一条职责认领。
    # 真身是 `Secretary.relay_out`，生产调用点在 `conductor_guide`。
    "guide_relay": {
        "code": "relay_out",
        "where": "secretary.py",
        "call": ("tools/conductor_tools.py 的 conductor_guide",),
        "visibility": "prompt",
        # 三条探针都取"这一句在讲转发"的判别式：一条认 policy 里那句（十格 + M），
        # 一条认工具说明里那句（"沿秘书链逐级转发"），一条认"每一跳的秘书"。
        # 刻意不写"绝对编号链"整串 —— 那四个字在别的段落也出现。
        "probe": ("逐级由秘书转发", "沿秘书链逐级转发", "每一跳的秘书"),
        "why": "指导下发：`conductor.guide` 的正文沿绝对编号链逐级由秘书转发，只有链尾那一跳"
               "开一条板项交给收件人、中间各跳只转发不读内容 —— 角色必须知道这件事有接住方，"
               "否则它等不到指导时只会以为工具没生效",
    },
    # S1g-2（2026-10-09，业主：「"超越职责"的一个主要可能是无法在被分配的读写面内
    # 完成任务，这个秘书也要帮忙看，不只是看任务是否符合角色设计」）：派活那一刻的
    # 面适配读数。提示词里承诺了两句（"秘书还会替你看一遍这件活在被派人的读写面里
    # 做不做得成"与"这一步的结果里有 `surface_fit`"）⇒ 两条探针各认领一句。
    "surface_fit": {
        "code": "surface_fit",
        "where": "secretary.py",
        "call": ("secretary.py 的 surface_readings", "agent_loop.py 的 _outbound_hook"),
        "visibility": "prompt",
        "probe": ("在被派人的读写面里做不做得成", "surface_fit"),
        "why": "面适配：这一件点名要动的盘上路径，在收件方那趟的面里是不是同一个文件 —— "
               "业主点名的『职责之外』那一档的主要来源（面不够）。角色必须知道这一步存在，"
               "否则 `fits=false` 的读数没人看，它只会以为活已经派出去了",
    },
    # 2026-10-14（业主：「秘书侧……评估派发出的任务能否由子代理及子代理的出边共同完成」）：
    # 派活那一刻的能力面读数。提示词里承诺了一句（"秘书会顺手判一遍……"）+
    # 四档名（`in_self`/`via_edges`/`unreachable`/`unknown`）⇒ 这条探针认领它。
    "reach_fit": {
        "code": "reach_fit",
        "where": "secretary.py",
        "call": ("secretary.py 的 reach_fit", "secretary.py 的 surface_readings",
                 "agent_loop.py 的 _outbound_hook"),
        "visibility": "prompt",
        "probe": ("能力面", "reach_fit", "出边上的伙伴", "子代理及子代理的出边"),
        "why": "能力面闭包：这个动作被派人**连同它出边上的伙伴**做不做得成（走哪几跳）—— "
               "只看被派人自己会把「B 要把引文交给 H 判」读成面内做不成，而它其实一跳够得到；"
               "四档只报不改，`unreachable` 由父决定改派/代唤/记成职责之外",
    },
    "duty4_rework": {
        "code": "rework_inbound",
        "where": "secretary.py",
        "call": ("agent_loop.py::AgentLoop._deliver_mailbox",),
        "visibility": "internal",
        "why": "收件后重解读：重解读结果由**框架直接替换进交给角色的那批 item**"
               "（`agent_loop.py::AgentLoop._deliver_mailbox` 的 `reworked.append(...)`）⇒ 角色无需知情。"
               "⚠️ 这一条是**登记**：实测它在十角色提示词里 0/10 命中（探针见 `probe_internal`）",
    },
    "handoff": {
        "code": "handoff_add",
        "where": "secretary.py",
        "call": ("agent_loop.py:5572",),
        "visibility": "prompt",
        # 探针要覆盖同一种承诺的不同措辞：判据首跑就抓到我只写了"秘书执笔"，
        # 而 M 那边还有"框架会把它交给秘书写成一份交接手稿"、"交给秘书写成手稿并发出去"
        # 两种说法 ⇒ 那两句当时被判成"没人认领的承诺"（假红，但方向是对的：措辞一变就该有人看）。
        "probe": ("秘书执笔", "交给秘书", "写成手稿", "写成交接手稿"),
        "why": "交接手稿由秘书执笔编号；十个角色的提示词都写了这件事（这是唯一一处本来就双向对齐的）",
    },
    # 2026-10-14（业主裁决第 12 条前半：「作为 B 的秘书的任务，判断一个待入库的命题是否
    # 太平凡有没有资格入库」）：入库口那一道审美闸。提示词里承诺了一句
    # （"入库前你的秘书会替你把这一关……判太平凡就把这次入库当场拦下"）⇒ 这条探针认领它。
    #
    # 为什么它必须是可见的那一档（对 B 而言）：拦下来会改变本体那一步的结果
    # （`kind=statement_too_trivial`），而"怎么改才能收进去"只有本体知道
    # （写清后面哪一步会用到它）—— 所以 B 必须知道这台机器存在。
    #
    # 2026-10-19：可见性从 `prompt` 改成 `conditional ("B",)`。原写法等于声明"十个角色都该
    # 知道它"，而代码里只有 B 会撞上这道闸（`judge_statement` 对非 B 直接返回"这一问只属于 B"；
    # `register_statement` 只在 B 的动作表里，其余九角色 0 个）。`prompt` 那一档的判据只要求
    # "有人命中"，所以这个错误永远不会红 —— 登记口径错了要人来裁，这就是那次裁定。
    "statement_aesthetic": {
        "code": "judge_statement",
        "where": "secretary.py",
        "call": ("agent_loop.py 的 _statement_filing_refusal",
                 "agent_loop.py 的 _do_tool（调 registry.call 之后，登记成功再判）"),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("入库前你的秘书", "会在入库前判一次", "这一条落在哪一档",
                  "判档的是你自己", "太平凡", "statement_too_trivial"),
        "why": "入库审美：B 调 `own.register_statement` 登记成功之后，它自己的秘书判一次「这条够不够格」"
               "（三态：合格 / 太平凡 / 判不了；词表 `STATEMENT_VERDICTS`，与派活轴的 `DECISIONS` 分开）；"
               "**只有**『判了且判太平凡』才拦，判不了 / 没查成 / 判断炸了一律 fail-open（+ 留痕）——"
               "让『没查成』决定产出入库正是这一格要避开的那种错",
    },
    # 2026-10-29（业主定稿「V 签不再一次成立就签」）：V 的提示词新增了那条技能
    # `skills/V/产出-只产意见-签分两档.md`（p249 起由「…-签在秘书」更名：那名字只在
    # 在册档成立），技能索引摘要写着「你写「成立」不等于签上了：在册档的门槛由框架从
    # 台账现数、够数由秘书落签，未在册档由你颁发签信封」—— 这是一句对角色的承诺，
    # 所以按本文件的纪律必须有一条职责认领它（否则方向二会红：承诺没人接住）。
    # 2026-11-20：摘要那句从「在册档签由秘书判定并落盘」改成上面这一句（数数归框架
    # `sign_counting`、落签归秘书 `decide_sign_issuance`，与 `specs/v.py` 的 policy 同口径）
    # ⇒ 认领它的探针跟着换（见下面 `probe`），旧句今天在提示词里 0 命中。
    #
    # 可见性为什么是 `conditional ("V",)` 而不是 `prompt`：发签决定只发生在 V 那一侧
    # （`Secretary.decide_sign_issuance` 只对 V 的秘书有意义；别的角色的秘书不判发签）。
    # 登记成 `prompt` 等于声明"十一个角色都该知道它"，那一条恰恰永远不会红 ——
    # 与 `statement_aesthetic` 当年从 `prompt` 收窄成 `conditional ("B",)` 同一条理由。
    "v_sign_issuance": {
        "code": "decide_sign_issuance",
        "where": "secretary.py",
        "call": ("agent_v/core.py 的 AgentV._decide_sign_issuance",
                 "agent_v/core.py 的 verify_proof（每条证明判完发签）"),
        "visibility": "conditional",
        # 2026-11-04（业主裁定 ①，`draft/178`：「V 只颁发；收方秘书落签」）：V 的 brief
        # 里「签只由你颁发……把信封交给收方秘书」那一句会随伙伴表/职责表出现在 B、E、F、M
        # 的提示词里（它们各自要读 V 的职责，才说得清"该把证明交给谁、谁签"）⇒ 这条职责的
        # 可见面必须包含这五个角色，否则那几句就成了"承诺了一个没人接住的接住方"。
        "roles": ("B", "E", "F", "M", "V"),
        # 探针取新口径里"谁发签 / 谁落签"的判别式：
        #   · `签只由你`（duty）：V 只颁发；这一句随职责表命中 B/E/F/M/V；
        #   · `把信封交给收方秘书`（duty + :201）：颁发那一步交信封给收方；
        #   · `收方秘书的落签`（:201）与 `落成凭据的是收方秘书`（:209）：真落签的是收方；
        #   · `签名者=收方秘书`（specs/e.py 的 policy，业主裁定 ③）：E 那一侧认的签名者；
        #   · `够数由秘书落签`：只认领 V 提示词里那条技能索引摘要（2026-11-20 的现行摘要：
        #     「在册档的门槛由框架从台账现数、够数由秘书落签」）—— 它就是 `decide_sign_issuance`
        #     这一条职责（计数归框架之后，秘书那一半只剩落签），所以归这条认领，不另立条目。
        #     旧摘要里的 `签由秘书判定并落盘` 随这次改文案消失（现算 0 命中）⇒ 那条探针退役；
        #     反真空：把摘要改回旧句 ⇒ 方向二必红（这句承诺就没人认领了）。
        # 旧口径那三条（`由你的秘书判定并落盘` / `你的秘书才可能发签` /
        # `把它落成凭据的是你的秘书`）随 ① 一起退役，不再有探针。
        "probe": ("签只由你", "把信封交给收方秘书",
                  "收方秘书的落签", "落成凭据的是收方秘书",
                  "够数由秘书落签", "签名者=收方秘书",
                  # 2026-11-22（CRIT-ALIGN）：skills 正文里的同口径措辞
                  "收方秘书", "秘书才发得出这一签", "由你的秘书落签",
                  "没有秘书 ⇒ 不发签", "这一路不经秘书", "秘书轴"),
        "why": "发签决定权：V 只产审稿意见并颁发签文件（`vsigns.issue` 写 "
               "`out/vsigns/<正文 sha>.json`，信封交给收方秘书）；在册档的计数与门槛"
               "由框架从台账现数（`sign_counting`，2026-11-20 起不再由秘书自己数次数），"
               "够数之后秘书只执行落签（`decide_sign_issuance` 的 issue 那一路），"
               "而手稿签块与第 3 位由收方秘书落（`vsigns.land`）—— V 必须知道签字不归它落，"
               "否则它会把「我写了成立」读成「已经签上了」，而第 3 位其实一次都没翻",
    },
    # 2026-11-06（p245：V 题面四处口径对齐秘书）：`specs/v.py` 的 policy 新增一句
    # 「秘书按题面判「有缺陷要指出」，这一签不签发」—— 它承诺"V 的回复会被秘书按题面
    # 语义判一遍，判成 fault 就不发签"。真身是 `Secretary.judge_v_reply`（生产调用点
    # `agent_v/core.py` 的 `AgentV._judge_v_reply`），与 `decide_sign_issuance`（上面那条）
    # 是两件事：那一条判"发不发"，这一条判"这段回复算不算有缺陷"。
    # 可见性 `conditional ("V",)`：这句话只出现在 V 那一格（别的角色的秘书不判 V 的回复）。
    "v_reply_judge": {
        "code": "judge_v_reply",
        "where": "secretary.py",
        "call": ("agent_v/core.py 的 AgentV._judge_v_reply",),
        "visibility": "conditional",
        "roles": ("V",),
        "probe": ("秘书按题面判", "秘书按题面", "秘书只看 `findings`",
                  "秘书那一侧按",
                  # 2026-12-09（cd5cd86b：措辞建议的定性权交回 V 秘书）：V 那一格新增
                  # 四句 —— 「你的结论与秘书那一问是两根轴」/「判定权在秘书读完你的回复
                  # 之后那一问（`v_reply_defect`）」/「秘书认为那只是写得可以更好…」/
                  # 「你写「成立 + 一条 info」而秘书判有缺陷…」。它们承诺的仍是同一条
                  # 职责（`judge_v_reply` 的 `v_reply_defect` 轴：措辞 / 记号 / 排版
                  # 那类建议算不算缺陷由秘书判），不是新的一件事 ⇒ 逐句登记到这一条，
                  # 不新开 duty（多开一条会让方向一的等额断言红）。
                  "措辞、记号、排版一类的建议算不算缺陷",
                  "判定权在秘书读完你的回复之后",
                  "秘书认为那只是写得可以更好",
                  "秘书认为这一处确实要改",
                  "而秘书判有缺陷"),
        "why": "审阅回复的语义判定：V 的回复（「我没逐行验证」「判不了」等）由它自己的秘书"
               "按题面判 clean / fault；fault ⇒ 这一转不算干净、这一签不签发 —— V 必须知道"
               "这件事有接住方，否则它会把「我写了成立」读成「秘书会照单发签」。"
               "2026-12-09 起这一条还认领「措辞 / 记号 / 排版一类建议的定性权」那四句："
               "那同样是 `v_reply_defect` 这一问，只是把「建议还是缺陷」的判定权写明归秘书",
    },
    # 2026-11-06（p247：第三次收紧「V 的判词只是陈述」）：`specs/v.py` / `cold_start_prompt` /
    # `agent_skills` 三处新增「每一转的轴（clean / fault）由你的秘书读这段回复后语义判定」
    # 与「秘书会按这段回复的语义定出那一步」。这是另一条对秘书的承诺（轴从哪来、步号由谁定），
    # 与上一条（fault ⇒ 不签发）不是同一件事 ⇒ 逐条新登记，不并进旧探针。
    # 真身：`verifications.secretary_axis` / `ledger_axis`（轴）＋ `Secretary.judge_v_reply`
    # 的 `defect_step` 读数；生产调用点 `agent_v/core.py` 的 `AgentV._judge_v_reply`。
    "v_axis_from_the_secretary": {
        "code": "secretary_axis",
        "where": "verifications.py",
        "call": ("secretary.py 的 Secretary.judge_v_reply",
                 "agent_v/core.py 的 AgentV._judge_v_reply"),
        "visibility": "conditional",
        "roles": ("E", "V"),
        "probe": ("每一转的轴（clean / fault）由你的秘书",
                  "秘书会按这段回复的语义定出那一步", "由你的秘书语义判定",
                  # E 的穷举手册：机械会审那一支不经秘书，经秘书的是散文支的逐行审阅
                  # 2026-11-29（FIX27）：E / V 的穷举支原文改为「（`source=exhaustion_report`，
                  # 不经秘书）」—— 旧锚点「经秘书的是在册散文支」已被那一版改写掉。
                  # 意思更硬：不只说"散文支经秘书"，而是显式点名"机械会审这支不经秘书"。
                  "`source=exhaustion_report`，不经秘书"),
        "why": "轴（clean / fault）只由 V 的秘书读回复后语义判定，V 的 verdict 只是陈述；"
               "判 fault 而 V 没给 defect_step 时由秘书定出那一步 —— V 必须知道"
               "「我写哪两个字」不决定轴，否则它会把判词当成判据",
    },
    # 2026-11-17（p288，PA2 批次3）：`specs/f.py` 与 `specs/v.py` 的 policy 各新增一句对秘书的
    # 承诺 —— 判出「有毛病」的那一刻，秘书把这一份落成 V 稿并投给被审者（信息型、不用 ack）。
    # 真身 `vreviews.record_review`（落稿 + 号源）与 `vreviews.deliver_review`（notice 投递），
    # 生产调用点 `agent_v/core.py` 的 `AgentV._publish_v_review`。
    # 可见性 `conditional ("F","V")`：F 是收件人（读到即收讫、别去找 ack），V 是产出侧
    # （它要知道那一转 fault 的终局会落一份稿）。E / B 同族今天还没有各自的教法落点 ⇒
    # 不登记（多登记一个会让方向一的等额断言红：多一个也要人来裁）。
    "v_review_notice": {
        "code": "record_review",
        "where": "vreviews.py",
        "call": ("agent_v/core.py 的 AgentV._publish_v_review（判「有毛病」那一刻）",
                 "vreviews.deliver_review（notice 投给送审者）"),
        "visibility": "conditional",
        "roles": ("F", "V"),
        "probe": ("被打回时你会收到一份 V 稿", "秘书把这一份",
                  "秘书判出「有毛病」"),
        "why": "判出「有毛病」⇒ 落一份 V 稿（审的是哪份稿（族 + 号 + sha）/ 有毛病 / findings 与理由，"
               "含 warning 与程序性 fault）并作为 notice 投给被审者，不要求 ack。F 必须知道打回时"
               "会收到什么（否则会去找 ack、或以为没人管），V 必须知道那一转 fault 的终局会落一份稿"
               "（否则它会把「判完了」读成「没后续」）",
    },
    # 2026-11-04（业主裁定 A 甲）：「B 的改写要有可签的载体：给 B 手稿签块（与 F/E 同形）」。
    # 这条走法在 B 的 policy 里是一句完整承诺（交正文 → 框架落稿 → 派 V → 签到位 → 再入库），
    # 而它有两个真身、各管一半，所以拆成两条登记（探针也各认那一半）：
    #   ① 落稿：`bmanuscript.land_rewrite`，生产调用点 `agent_b/register_statement.py`
    #      的 `_land_b_manuscript`（B 交改写正文时由框架写 `manuscripts/B/b-proof-<号>.md`）；
    #   ② 落签：`vsigns.land`，生产调用点 `secretary.py` 的 `land_unregistered_sign`
    #      （收方 = V 的 parent ⇒ `secretary:B`；V 只颁发）。
    # 可见性 `conditional ("B",)`：这条走法只有 B 会走（它自己的动作 + 它自己的稿）。
    "b_rewrite_carrier": {
        "code": "land_rewrite",
        "where": "bmanuscript.py",
        "call": ("agent_b/register_statement.py 的 _land_b_manuscript"
                 "（B 交改写正文时落稿）",),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("改写之后先拿签",),
        "why": "B 的改写要有可签的载体：B 没有文件写口，框架在它的登记入口把改写后的正文"
               "落成 `manuscripts/B/b-proof-<命题号>.md`（三节与 F/E 同形），B 才有东西送 V 审；"
               "没有这一份稿，改写正文只能被整笔拒（`self_authored_needs_v`）",
    },
    "b_rewrite_sign_landing": {
        "code": "land",
        "where": "vsigns.py",
        "call": ("secretary.py 的 land_unregistered_sign"
                 "（收方 = V 的 parent ⇒ secretary:B，再转 `vsigns.land` 写块）",),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("签块由收方秘书",),
        "why": "签回稿那一半：V 只颁发（`vsigns.issue`），签块由送审方（B）的秘书落"
               "（`land_unregistered_sign` → `vsigns.land`）；B 再带这份稿入库时，"
               "`manuscript_sign_standing` 从稿上读到它、第 3 位才翻真",
    },
    # 2026-11-05（审计② 第 ⑭ 条 · `specs/f.py` 新加的那一句）：F 的 policy 现在逐字写着
    # 「引的号必须在册 … 秘书洗不动，整份手稿退回（`dependency_source_not_registered`）」。
    # 那是一句对角色的承诺（秘书会核依赖面的命题号、核不过就整份打回）⇒ 按本文件纪律
    # 必须有一条职责认领它，否则方向二红（承诺了一个没人接住的接住方）。
    # 真身是 `Secretary.wash_dependency_face`（secretary.py；解析与渲染的唯一实现在
    # `depsection.wash_dependency_section`，`depsection.REFUSED_UNKNOWN_SOURCE` 就是那个
    # `dependency_source_not_registered`）。`agent_f/core.py:1655` 在 `_proof_outlet` 之前调它。
    # 可见性 `conditional ("F",)`：这一遍洗稿只发生在 F 写完、提交给 V 之前；别的角色的
    # 秘书不洗证明稿，「秘书洗不动」那句话也只出现在 F 那一份提示词里。
    "f_dependency_wash": {
        "code": "wash_dependency_face",
        "where": "secretary.py",
        "call": ("agent_f/core.py:1655 的 proof 分支（`_proof_outlet` 之前）",),
        "visibility": "conditional",
        "roles": ("F",),
        "probe": ("秘书洗不动",),
        "why": "依赖面洗稿：F 的稿里 `cites` / `## 依赖` 点名一条不在册的 `stmt:<号>` ⇒ "
               "秘书整份退回（`dependency_source_not_registered`，逐行点名哪一行、哪个号），"
               "这一份不交给 V；F 必须知道有这一遍，否则它会把「交上去了」读成「已经在审了」",
    },
    # 2026-11-07（p253：F 的 policy 正文补命题形态闸 —— p252 只把这道闸写进 F 的手册，
    # 而手册正文不进 system 提示词（索引行只印 slug + 一句话）⇒ 模型那一侧看不到它）。
    # F 的 policy 现在逐字写着「你的秘书先按「条件 → 结论」判一次形状」：那是一句对角色的
    # 承诺（秘书会判、判不过 / 没判成 ⇒ 这一轮受控拒 `proposition_form_refused`）⇒ 按本文件
    # 纪律必须有一条职责认领它，否则方向二红（承诺了一个没人接住的接住方）。
    # 真身 `Secretary.judge_proposition_form`（secretary.py；判据只有一处）；
    # 生产调用点 `agent_f/core.py` 的 `sec.judge_proposition_form(`（登记一条新命题那一笔）。
    # 可见性 `conditional ("F",)`：这道闸只在 F 交一条新命题时发生，别的角色不经过它。
    "f_proposition_form": {
        "code": "judge_proposition_form",
        "where": "secretary.py",
        "call": ("agent_f/core.py 的 `sec.judge_proposition_form(`（登记新命题那一笔）",),
        "visibility": "conditional",
        "roles": ("F",),
        "probe": ("你的秘书先按「条件 → 结论」判一次形状", "你的秘书先看",
                  "你的秘书会先看", "你的秘书先问自己",
                  "登记新命题时，你的秘书先看"),
        "why": "命题形态闸：F 交一条新命题时，它自己的秘书先问「这段描述有没有明确"
               "从什么条件导出什么结论」（只判形状，不判对不对、不判是否平凡）；判不过或"
               "没判成 ⇒ 这一轮受控拒 `proposition_form_refused`、不落成手稿登记条目 —— "
               "F 必须知道这一步有接住方，否则它会把「我交了」读成「已经登记了」",
    },
    # p260/p261（2026-11-08，业主：「语义判定……应该是主动查询」）：B 的 policy 那一句
    # 「收录先查『是不是在册的同一条』」是一句对角色的承诺（秘书会先查一圈；查到就更新
    # 那一条、没查到才新注册）⇒ 按本文件纪律必须有一条职责认领它，否则方向二红。
    # 真身 `Secretary.adjudicate_proposition`（秘书主动查询 + 两档判定；判定只有一处实现）；
    # 生产调用点：`secretary.record_statement`（B 交内容那一笔）与
    # `agent_b/register_statement._resolve_same_statement`（收录前那一圈）。
    # 可见性 `conditional ("B",)`：这一圈只发生在 B 收录时，别的角色不经过它。
    "same_statement_search": {
        "code": "adjudicate_proposition",
        "where": "secretary.py",
        "call": ("secretary_statement.py::StatementMixin.record_statement",
                 "agent_b/register_statement.py 的 `_resolve_same_statement`"),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("收录先查", "是不是在册的同一条", "不按字符串判同一",
                  "记着这一趟已经判过它"),
        "why": "收录前查一圈「是不是在册的同一条」：秘书自己挑数学关键词、按关键词在"
               "命题台账里检索，再把命中候选交给判定（只有两档 same / different；判不了 ⇒ "
               "没判成 ⇒ 受控拒、不新建不合并）。查到就不新注册（证明手稿追加 proof_no、"
               "数值手稿更新数值证据流水）。B 必须知道这一步有接住方，否则它会把"
               "「我交了」读成「这是一条新命题」",
    },
    # 2026-11-14（TR 收口）：两句新承诺落进 B / D 的 policy，按本文件纪律各补一条职责。
    # 两句都来自业主 2026-11-13 的 q1/q5 收口（`specs/b.py` / `specs/d.py` 的 policy 正文），
    # 代码真身早已在 `secretary.py` 里：这里登记的是「它对角色作出的承诺有接住方」。
    "judge_proposition_form": {
        "code": "judge_proposition_form",
        "where": "secretary.py",
        "call": ("secretary_identity_side.py::IdentitySideMixin.judge_proposition_form",
                 "manuscriptopen.py 的 `open_manuscript` 开稿前那一问",
                 "agent_b/register_statement.py 的 `_manuscript_form_refusal`"),
        "visibility": "conditional",
        # B 与 D 的 policy 都写着「命题形态的判据在 B 的秘书」：B 是当事人，
        # D 被明确告知"别越权替它判" —— 两边都该知道这条判据在哪。
        "roles": ("B", "D", "E", "F"),
        "probe": ("命题形态的判据在 B 的秘书", "形态闸", "F 秘书闸"),
        "why": "命题形态闸（条件 → 结论）的唯一判据在秘书：它判「这段描述有没有明确从"
               "什么条件导出什么结论」，判不过 / 没判成 ⇒ 受控拒、不落成手稿登记条目。"
               "B 与 D 的 policy 都点名了它（B 是当事人、D 被明确告知不要越权替它判）"
               "⇒ 两个角色都必须知道这一步有接住方",
    },
    "judge_dispatch_fit": {
        "code": "judge_dispatch_fit",
        "where": "secretary.py",
        "call": ("secretary_outbound.py::OutboundMixin.assess_delegation（派活审阅那一笔）",),
        "visibility": "conditional",
        # 只有 D 的 policy 写着「派活不合适时你的秘书会提醒你」—— 这一问只发生在
        # D 派活给 F 的那一刻（`dispatch_fit` 轴），别的角色不经过它。
        "roles": ("D",),
        "probe": ("派活不合适时你的秘书会", "dispatch_fit"),
        "why": "派活方向轴（`dispatch_fit`）：D 派给 F 的活是不是「一个研究方向」；"
               "不合适只提醒、不拒收，提醒并进这一次派活的审阅结论。D 必须知道这条"
               "提醒有接住方，否则它会把「派活照发」读成「没人看这条派活」",
    },
    # ==================================================================================
    # 2026-11-22（CRIT-ALIGN，p316 起 skills 正文随提示词渲染）：下面这批条目是新的
    # 扫描面，不是新口径 —— skills 正文此前不进提示词，它里面那 46 句「秘书会做 X」
    # 第一次被方向一/二看见。逐条登记的口径与上面一致：`code` 是真身符号、`where` 是它
    # 所在的文件（秘书家族按 `secretary*.py` 读）、`call` 是生产调用点线索、`probe` 是
    # 那一句里能把它认出来的判别式（不写"秘书"这种会命中一切的词）。
    # ==================================================================================
    "surface_slot": {
        "code": "surface_alloc",
        "where": "secretary.py",
        "call": ("secretary_roster_write.py:438 / :611（`roster_add` 同一趟）",),
        "visibility": "prompt",
        "probe": ("由秘书替你预订",),
        "why": "读写面槽位：造一个新子代理时由秘书从池里取一个干净槽位（`surface_alloc`），"
               "拿不到就是受控拒绝（不会「先给名字、后没有面」）。每个角色都可能造下级 ⇒ "
               "十一格都该知道这件事有接住方",
    },
    "abandon_gate": {
        "code": "judge_abandon_difficulty",
        "where": "secretary.py",
        # 生产接线是回调形态：`secretary_statement_meta.py::StatementMetaMixin._abandon_reason_gate` 把
        # `difficulty_judge=self.judge_abandon_difficulty` 交给 `statementabandon` 的放弃闸。
        # `_called_in_production` 因此认两种形态（调用 + 作为回调传出），见那个函数的
        # docstring；这条登记正是驱动那次读数修正的现场。
        "call": ("secretary_statement_meta.py::StatementMetaMixin._abandon_reason_gate（`difficulty_judge=self.judge_abandon_difficulty`）",
                 "statementabandon.py 的放弃闸（通过那个回调调）"),
        "visibility": "conditional",
        # B 是当事人（放弃一条命题的七格由它交、由秘书判）；M 的兜底手册写着
        # 「这五档都先由秘书判」（M 要能拒绝一条没有理由的放弃）。
        "roles": ("B", "M"),
        "probe": ("七格如实带上", "判它齐不齐的是", "这五档都先由秘书判"),
        "why": "放弃命题的语义闸：`difficulty` 是不是真困难、`salvaged` 是不是从这条命题的"
               "原证明里拆出来的可取之处 —— 判不了 / 判不过一律受控拒（`abandon_difficulty_*`）。"
               "B 与 M 都会读到对它的承诺，所以两个角色都必须知道这一步有接住方",
    },
    "label_wash": {
        "code": "wash_statement",
        "where": "secretary.py",
        "call": ("secretary_statement.py::StatementMixin.record_statement（`record_statement` 那一笔的洗格式）",),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("让秘书洗定理名", "会被秘书洗掉并留痕"),
        "why": "洗定理名：B 交上来的标签由秘书洗成规范名并留痕（回执里 `label_washed` 给"
               "「原标签 → 洗过的名字」）—— B 不知道这一遍，就会把「我写的是那个名」读成"
               "「台账上就是那个名」",
    },
    "b_ingest_position": {
        "code": "record_statement",
        "where": "secretary.py",
        "call": ("agent_b/register_statement.py:5752 等（收录那一笔）",),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("需 B 秘书指定录入位置",),
        "why": "自动录入是 B 的秘书的工具：位置（哪条命题）与格（哪几列）由 B 指定，"
               "由秘书那一侧落库；业主 2026-11-09 的原话就写在 B 的手册里",
    },
    "statement_bits": {
        "code": "_complete_statement_bits",
        "where": "secretary.py",
        "call": ("secretary_statement.py:395（`record_statement` 里现算 `bits`）",),
        "visibility": "prompt",
        "probe": ("`bits` 由秘书算",),
        "why": "`statements.bits` 的五元位由写侧现算并补齐（空表会被补齐、算不齐就受控拒）——"
               "M 的验收表读的就是这一格，它必须知道这一格不是调用方自己填的",
    },
    "proof_no_alloc": {
        "code": "land_statement",
        "where": "secretary.py",
        "call": ("agent_b/register_statement.py::_RegisterStatement._update_numeric_evidence（收录那一笔）",),
        "visibility": "prompt",
        "probe": ("由 B 的秘书收录时分配",),
        "why": "依赖表第四列（路径号）由 B 的秘书在收录时分配、产出侧不写；谁读依赖表"
               "（M 的验收、F 的成稿）都得知道这一列不是自己拼的",
    },
    "abandon_salvaged_shape": {
        "code": "judge_abandon_difficulty",
        "where": "secretary.py",
        "call": ("secretary_statement_meta.py::StatementMetaMixin._abandon_reason_gate（与 abandon_gate 同一条闸）",),
        "visibility": "conditional",
        # B / D / F / M 的文本里都写着「`salvaged` 指的是一条空壳 ⇒ 受控拒」——
        # 那一句讲的是"这条引理不算数"的读数，与上面那条（difficulty 判不判得动）分开登记：
        # 合并会让 `seen` 多出 D/F 两个角色（2026-11-22 实测），而可见性是人来裁的。
        "roles": ("B", "D", "F", "M"),
        "probe": ("指的是一条空壳",),
        "why": "`salvaged` 的形状闸：一条空壳（不在册 / 无证明 / 无经手人）不算「从原证明拆出的"
               "可取之处」⇒ `abandon_salvaged_not_reviewable`。B 是交这一格的人，D/F/M 的文本"
               "也写着这一档，所以四格都该知道这条读数",
    },
    "path_group_check": {
        "code": "record_proof_deps",
        "where": "secretary.py",
        "call": ("agent_b/register_statement.py:3407（`reserve` 那一笔）",),
        "visibility": "conditional",
        "roles": ("B",),
        "probe": ("第 n 条路径在册",),
        "why": "优化线点名第 N 份已签正文时，秘书在事务里核「第 n 条路径在册、且这一份稿"
               "对得上它」，核不过 ⇒ `path_not_found` / `path_mismatch`；B 是唯一交这一格的人",
    },
    # 2026-11-29（FIX27）：通用写口对 `statements` / `dependencies` 的直写承诺
    # （`agent_prompts.py` 的 `table.create` / `table.update` 两段工具面，2026-11-28
    # 新增）。那一句对每个角色都可见（工具面十一格都在），而它的接住方是
    # `tools/table_tools.py::_statements_are_registered_by_b`（非 B 的直写受控拒
    # `statements_are_registered_by_b`）＋ B 的写被路由到秘书那条正路
    # （`secretary_statement.record_statement`：洗格式 / 发号 / 查重）。
    # 为什么登记成 `prompt`（十一格都要知道）：任何角色都可能对着 `table.create` 点
    # `statements`，读不到这句就会把手里的 `statements_are_registered_by_b` 当成
    # "又一次失败"去重试 —— 它是一次"该走正路"的指路。
    "statement_write_routed": {
        "code": "_statements_are_registered_by_b",
        "where": "tools/table_tools.py",
        "call": ("tools/table_tools.py:1210 的 `_statements_are_registered_by_b`"
                 "（`table.create` / `table.update` 对 statements / dependencies 的直写判据）",
                 "secretary_statement.py 的 `record_statement`（B 的写路由到的正路）"),
        "visibility": "prompt",
        "probe": ("只有 B 经秘书登记", "只有 B 经秘书"),
        "why": "通用写口对 `statements` / `dependencies` 的直写不是静默失败：非 B 的写在 "
               "`table_tools` 那一层判 `statements_are_registered_by_b` 受控拒；B 的写被"
               "路由到秘书那条正路（洗格式 / 发号 / 查重 / 升档）。工具面十一格都印着这句，"
               "所以它对每个角色都是可见承诺 —— 角色照它行事会走正路，而不是把拒信读成"
               "「再试一次就好」",
    },
}

#: `internal` 那一档的"出口探针"：这些词若出现在任何角色的提示词里，
#: 就说明有人把"框架内部的事"当成对角色的承诺写进了提示词 ⇒ 红。
PROBE_INTERNAL = ("重解读", "重新理解", "rework")

#: 普查 `draft/63 §2-①` 点名的另一个接住方：错名时的并列候选。
#: 它不在秘书里（薄转发到 `tools/base.py`），但同一条"双向对齐"纪律适用：
#: 提示词教了「名字必须是真的 / 会被拒」，那"给候选"这件事就必须真的发生。
OTHER_CATCHERS: dict[str, dict[str, object]] = {
    "candidate_tool_names": {
        "where": "tools/base.py",
        "promise": ("名字必须是真的", "会被拒"),
        "call": ("tools/base.py::candidate_tool_names 的候选计算", "secretary.py:124 的薄转发"),
        "why": "工具/动作名写错时给并列候选（`secretary.py:116` 的 docstring 逐字写着"
               "「错名的并列候选（薄转发到 tools.base.candidate_tool_names，判据只有一份）」）",
    },
    "notify_reading": {
        "where": "agent_loop.py",
        "promise": ("notify", "summary", "body", "refs"),
        "call": ("agent_loop.py:1723 的 notify_problem = self.notify_reading(payload)",),
        "why": "`draft/63 §2-⑤` 的接住方：`notify` 表的形状与必填由这一层判（它才知道角色），"
               "字段表 = `NOTIFY_FIELDS`（`agent_loop.py::NOTIFY_FIELDS` 逐字列了 to/summary/body/refs/why）",
    },
}

#: 登记的"有产出方、今天没有生产调用点"的秘书方法（留读数，不许沉默）。
#: 注意：这一档不是禁令，是登记制：登记了就必须写清"它今天由谁消费"。
#:
#:  2026-10-19 清过；过期的都删了，别拿它当"今天没有调用点"的证明。
#: 上一次清之前这里躺着 13 条，实测 8 条已经活过来了（各自都有真的生产调用点）：
#: `roster_add`(agent_loop.py:4958) · `retire`(agent_loop.py:4470) ·
#: `roster_view`(`secretary_roster_read.py::RosterReadMixin.roster_view`) · `resolve_up`(`secretary_addressing.py::AddressingMixin.resolve_up`) ·
#: `alive_path`(`secretary_session.py::SessionMixin.alive_path`，由 `bind_task`/`close` 写存活标记) ·
#: `secretary_alive`(`secretary_session.py::SessionMixin.secretary_alive`) · `decisions` · `decisions_path`
#: —— 它们当初的登记理由写的是"随 S1k-2 落地"，S1k-2 早就落地了，而这张表只往下查
#: 不往上查（判据只断言"死的都登记了"，不断言"登记的都还是死的"）⇒ 那 8 条腐烂了半年
#: 也没人知道。要清就得人来清，这就是这次清。
#:
#: 2026-11-02（`draft/151` 一-4）：补上反向那一半 —— 登记项必须真的没有生产调用点
#: （`test_the_no_call_point_table_has_no_stale_entries`）。`roster_repair` 就是腐烂的
#: 那一条：它从 2026-10-29 起有两处生产调用点（`conductor._register_roster` 的兜底自愈、
#: `secretary.retire` 的收工兜底），而这里一直写着"生产面今天无调用点"。
NO_CALL_POINT_TODAY = {
    "pending_inbox": "定义了、`inbox_todos` 之外没有生产调用点（2026-10-07 现算 0 处）—— "
                     "与 `draft/69 §5` 的 R5-㔔 同族：**有产出方没接**，登记为读数而不是删掉",
    "knowledge": "只读访问器（角色画像：briefs/账本/权限位）；生产面今天无调用点，"
                 "由测试与未来的「审校 / 状态报告」入口消费",
    "may_read_narrative": "只读判定（该角色能不能读叙事文本）；生产面今天无调用点，"
                          "由测试消费（权限面的读数，不是派发点）",
    "merged_decisions": "只读访问器（整角色视图：老文件 + 全部分片）；生产面今天无调用点 —— "
                        "WebUI 那一面直接 glob 目录，这一格留给「按角色审账」的入口",
    # 2026-11-03（件三：落签只经秘书这一侧）：下面两条在 `agent_v/` 里只能经 `getattr`
    # 反射调用 —— V 只交信封，签写口（块 + 台账位）在秘书这一侧，`agent_v/` 里
    # 0 处签写口。本判据的 `_called_in_production` 是行级正则扫描，认不出反射形态
    # ⇒ 按它的口径这两条"生产面 0 处"；实际消费点写进登记项里，不是"没人用"。
    "actor_label": "只读身份值（这一签该由哪位收方秘书落，`secretary:F` / `secretary:B`）。"
                   "调用点：`agent_v/core.py::AgentV._issue_and_land_unregistered` 经 "
                   "`getattr(sec, 'actor_label')` 反射读取（V 侧不得直接 import 写口，"
                   "`agent_v/**` 0 处签写口）—— 判据的行级扫描认不出反射调用，故登记在此",
    "land_unregistered_sign": "未在册 V 签的落点（手稿块 + 台账位；台账位这一路不翻）。"
                              "调用点：`agent_v/core.py::AgentV._issue_and_land_unregistered` 经 "
                              "`getattr(sec, 'land_unregistered_sign')` 反射调用"
                              "（V 侧不得直接 import 写口，`agent_v/**` 0 处签写口）—— "
                              "判据的行级扫描认不出反射形态，故登记在此",
    # 2026-11-07（p253）登记过 `judge_abandon_difficulty`（"方法被当参数传，行级扫描认不出"）。
    # 2026-11-22（CRIT-ALIGN）退役这一格：`_called_in_production` 现在认第三种形态
    # （`= symbol` / `, symbol` —— 作为回调传出去），于是 `secretary_statement_meta.py::StatementMetaMixin._abandon_reason_gate`
    # 的 `difficulty_judge=self.judge_abandon_difficulty` 被读成调用点。留着它会红
    # （"已经活过来了，却还登记在 NO_CALL_POINT_TODAY 里"），而且会把"接了线"说成"没人用"。
    # 那一问的职责登记见 `DUTIES["abandon_gate"]`。
}


#: `_outbound_hook` 往"这一步的结果"里放的每一格读数，按角色是否应当知道它分三档（这是第三条轴：
#: 前两张表问"职责"，这一张问读数 —— 秘书在角色正在派活那一刻塞进结果的键，角色认不认得）。
#: 两个方向都会静默出错：代码有、提示词没提 ⇒ 角色把 `alarms: []` 读成"没事"，而"没事"与"没算成"是两件
#: 不同的事（`fail_open` 说后者）—— 三态在提示词这一侧被折平而没有判据会红；提示词提了、代码里没有 ⇒
#: 角色照着找那个键，找不到就会编一个。三种处置（等额：`_outbound_reading_keys()` 必须正好等于三者并集）：
#: `READING_TELL`（角色应当知道，提示词里必须真有这个键名）；`READING_GAP`（应当知道而今天一个提示词都
#: 没提 ⇒ 登记为缺口；等额断言的另一半是"`READING_GAP` 里的键在提示词里必须 0 命中"，所以补上提示词之后
#: 必须删掉这一格 —— 登记会自己过期，不会腐烂成豁免）；`READING_INTERNAL`（框架内部用，必须写 `why`， 且提示词里不许出现）。
READING_TELL: tuple[str, ...] = (
    # 2026-10-19：前两个一直有；后五个是这一批补上的 —— `agent_prompts.py`「规则：」块里
    # 新增的那一行（"派活先过秘书：`alarms` 预筛报警、`wash`/`changes` 洗过的格式、
    # `assessment` 该不该派；`refused` 非空即被拒，`fail_open` 为真是没查成。"）
    # 逐字点名了它们。它们从 `READING_GAP` 搬过来，不是被放宽掉的缺口。
    "surface_fit", "reach_fit",
    "alarms", "wash", "changes", "assessment", "fail_open",
)

#: 角色应当知道、今天却没有一个提示词提过的读数（登记为缺口，等主控抬版本时一并补）。
#:
#: 2026-10-19 清过一次：`alarms` / `wash` / `changes` / `assessment` / `fail_open`
#: 五个已经随那一行进了十格提示词 ⇒ 搬进 `READING_TELL`。剩两条，如实留在缺口里
#: （那一行 97 字装不下，装下了也要挤掉别的）：
READING_GAP: dict[str, str] = {
    "negotiation": "秘书⇄秘书协商这一格的结论（第几轮、收敛没有）。"
                   "只在同 key 有重复候选、或结论含'重排 / 重复'时出现",
    "escalate_to_body": "协商两轮仍未收敛 ⇒ 这一条**上报本体**。"
                        "它出现就是'轮到你表态'；角色不认识这个键，就只能干等一个不会来的回音",
}

#: 框架内部用的分格：角色无需知情（提示词里出现就要红 —— 那会成为"承诺一件角色看不见的事"）。
READING_INTERNAL: dict[str, str] = {
    "problem": "`\"；\".join(alarms)` 的同一份内容再拼成一句 —— 认 `alarms` 就够，"
               "它是给日志与回执读的",
    "reach_bad_targets": "`summon_many` 那一支的汇总索引（哪几项 `unreachable`），"
                         "是 `reach_fit` 的分格",
    "reach_reason": "同一格的逐项理由串（`reach_fit` 的分格）",
    "assessment_fail_open": "`fail_open` 那一族的分格：评估那一格炸了。认总的那一格就够",
    "negotiation_fail_open": "同上：协商那一格炸了",
    # 2026-10-21（两段式：洗 → 请示 → 确认 → 才执行）：这一格是钩子与循环之间的承载键
    # （与 `_washed_payload` 同族，只是它不以 `_` 打头 —— 因为它装的是几个有名字的读数）。
    # 循环取完就 pop 掉，不进这一步的结果；角色真正读到的是循环按它摆出来的那几格
    # （`outcome="wash_proposed"` / `proposal_id` / `changes` / `diff` / `next`）——
    # 那是 `agent_loop.run` 的结果面，不在本表扫描的范围内（本表扫的是 `_outbound_hook`）。
    "wash_proposal": "秘书 → 循环的承载键（这一次执行哪一份 / 要不要先请示）。"
                     "循环 pop 掉它，再把它摆成 `outcome` / `proposal_id` / `changes` / "
                     "`diff` / `next` 这几格给角色 —— 角色认的是那几格，不是这个键",
}


def _roles_and_prompts() -> dict[str, str]:
    """渲染十一个角色的提示词（A–H,V,L 十个可召唤 + 主控 M；口径 = `tests/test_agent_surface_snapshot.py::_build/_snapshot`）。"""
    from agentflow.store import Store
    from agentflow.tools import ROLES, build_registry
    from agentflow.agent_prompts import system_prompt
    from agentflow.tools import TOOL_ROLES

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="align-two-way-"))
    ws = tmp / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    full = build_registry(store=st, workspace_root=ws, roles=tuple(ROLES), strict=True).registry
    out: dict[str, str] = {}
    for role in (*TOOL_ROLES, "M"):
        out[role] = system_prompt(role, registry=full)
    return out


def _secretary_source() -> str:
    # 刀3–刀6 之后实现分住在 secretary_*.py：扫描面是家族全体，不是 secretary.py 一份。
    # 这一格只回答"这些符号还在不在"，所以按家族读；写死一份会让搬家后的判据红在
    # "文件名变了"上，而不是"接住方没了"。
    return _family_text()


def _family_text() -> str:
    import agentflow.secretary as SEC

    pkg = pathlib.Path(SEC.__file__).resolve().parent
    parts = []
    for path in sorted(pkg.glob("secretary*.py")):
        parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


def _src_text(rel: str) -> str:
    import agentflow

    if rel.startswith("secretary"):
        # 表里的 where 写的是"秘书那一侧"：搬家之后它是家族全体（见 _family_text）。
        return _family_text()
    return (pathlib.Path(agentflow.__file__).parent / rel).read_text(encoding="utf-8")


def _called_in_production(symbol: str) -> list[str]:
    """`symbol` 在生产面（`src/agentflow` 的 py）被调用的每一处。

    两种调用形态都要认（第一版只认第一种，于是把 `candidate_tool_names` 误报成"死的"）：属性调用 `.symbol(` —— 例如 `self.secretary.prescreen(...)`；
    2. 裸调用 `symbol(` —— 例如 `from .tools.base import candidate_tool_names` 之后的直接调用。

    2026-11-22（CRIT-ALIGN）：第三种形态：作为回调传出去。现场是放弃闸 ——
    `secretary_statement_meta.py::StatementMetaMixin._abandon_reason_gate` 把 `difficulty_judge=self.judge_abandon_difficulty`
    交给 `statementabandon`，由那一侧在放弃那一刻调；只认 `symbol(` 会把"接了线"
    读成"生产面没人用"。形态限定为 `= symbol` / `, symbol` / `(symbol` 且后面紧接
    `,` / `)` / `#` / 行尾（不是任意提到这个名字的地方）。

    刻意排除三类"看着像调用"的行：`def symbol(`（那是定义）、`from/import` 行、以及行首是注释或引号的行（本仓的 docstring 大量引用代码，不排会把"提及"当成"调用"）。
    紧跟在反引号后的名字也排除（`` `symbol(…)` `` 是文档里的引用，不是调用）。已知口径边界（如实写在判据里，免得下一个人把命中数当精确值）：多行字符串内部的行认不出来—— 例如提示词正文里那句"写这一行的是
    `self.secretary.handoff_add(...)`"会被算成一处。所以调用点的条数只作"非空"判据（`assert calls`），不作精确计数；要精确数就得走 `ast`（本判据刻意不引 `ast`：
    它要的是"生产面到底有没有人调它"这一档，而这一档用行级扫描已经够，且不依赖被扫文件的语法能否解析）。
    """
    import re as _re

    root = pathlib.Path(__import__("agentflow").__file__).parent
    attr = _re.compile(r"\." + _re.escape(symbol) + r"\s*\(")
    bare = _re.compile(r"(?<![\w.`])" + _re.escape(symbol) + r"\s*\(")
    passed = _re.compile(r"[=,(]\s*(?:self\.)?" + _re.escape(symbol)
                         + r"\s*(?:[,)#]|$)")
    hits: list[str] = []
    for p in sorted(root.rglob("*.py")):
        for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            s = ln.lstrip()
            if s.startswith(("#", '"', "'", "def ", "from ", "import ")):
                continue
            if attr.search(ln) or bare.search(ln) or passed.search(ln):
                hits.append(f"{p.relative_to(root)}:{i}")
    return hits


def _secretary_claims(text: str) -> list[str]:
    """提示词里"对秘书的承诺"：把提到「秘书」的句子抽出来（句级，去重）。"""
    parts = [s.strip() for s in re.split(r"[。\n]", text) if "秘书" in s]
    return [p for p in parts if p]


# --------------------------------------------------------------------------------------
# 方向一：代码 → 提示词
# --------------------------------------------------------------------------------------

def test_every_secretary_duty_is_either_visible_to_roles_or_registered_internal() -> None:
    prompts = _roles_and_prompts()
    reading: dict[str, object] = {"roles": len(prompts), "duties": len(DUTIES)}
    problems: list[str] = []

    for key, spec in DUTIES.items():
        probe = tuple(spec.get("probe", ()))  # type: ignore[arg-type]
        vis = spec["visibility"]
        seen = tuple(r for r, t in prompts.items() if any(k in t for k in probe)) if probe else ()
        reading[f"{key}.seen_in"] = len(seen)

        if vis == "prompt":
            if not seen:
                problems.append(
                    f"{key}：{spec['why']} —— 但十角色提示词里**一个**出口探针都没命中 "
                    f"{probe} ⇒ 这是'代码 → 提示词'那一向的缺口（角色不知道它存在）")
        elif vis == "conditional":
            want = tuple(spec.get("roles", ()))  # type: ignore[arg-type]
            if tuple(sorted(seen)) != tuple(sorted(want)):
                problems.append(
                    f"{key}：登记该知道它的角色是 {sorted(want)}，而提示词里实际命中 {sorted(seen)} "
                    f"⇒ 两边**不等额**（多一个/少一个都要人来裁，不许自动跟着变）")
        elif vis == "internal":
            if not spec.get("why"):
                problems.append(f"{key}：登记为 internal 但没写 why")
            hit = tuple(r for r, t in prompts.items() if any(k in t for k in PROBE_INTERNAL))
            if hit:
                problems.append(
                    f"{key}：登记为'框架内部、角色无需知情'，可是 {list(hit)} 的提示词里出现了"
                    f"{PROBE_INTERNAL} 这类出口词 ⇒ 提示词在承诺一件角色看不见的事")

    # 2026-10-23：L 立项后是十一个角色（A–H,V,L 十个可召唤 + 主控 M）。
    # 旧断言写 10，记录的是 L 立项前的角色数 —— 这里不是放宽，是把渲染面跟上真身。
    assert reading["roles"] == 11, f"只渲染到 {reading['roles']} 个角色 ⇒ 这一格没查成"
    assert reading["duties"] >= 5, reading
    assert not problems, ("秘书职责与提示词**没有双向对齐**：\n  - " + "\n  - ".join(problems))


# --------------------------------------------------------------------------------------
# 方向二：提示词 → 代码
# --------------------------------------------------------------------------------------

def test_every_promise_about_the_secretary_has_a_code_catcher() -> None:
    prompts = _roles_and_prompts()
    claimed_by: dict[str, set[str]] = {}
    for role, text in prompts.items():
        for claim in _secretary_claims(text):
            claimed_by.setdefault(claim, set()).add(role)

    # 反真空：抽不到任何承诺 ⇒ 扫描面坏了，不是"没问题"。
    assert claimed_by, "十角色提示词里一句'秘书'相关的话都没抽到 ⇒ 抽取面坏了（不是没问题）"

    # 每条承诺必须能映射到表里一个"对角色可见"的条目。
    prompt_visible_probes = {
        k: tuple(v.get("probe", ()))  # type: ignore[arg-type]
        for k, v in DUTIES.items() if v["visibility"] in ("prompt", "conditional")
    }
    unmapped = [c for c in claimed_by
                if not any(k in c for k in PROBE_INTERNAL)
                and not any(any(p in c for p in probes) for probes in prompt_visible_probes.values())]
    assert not unmapped, (
        "这些句子在对角色承诺'秘书会做某事'，但表里没有任何一条职责认领它"
        "（= 承诺了一个没人接住的接住方）：\n  - " + "\n  - ".join(f"[{'/'.join(sorted(claimed_by[c]))}] {c[:120]}" for c in unmapped))

    # 被承诺的那些条目：代码真身必须在，且在生产面被真的调用过。
    for key, spec in DUTIES.items():
        if spec["visibility"] == "internal":
            continue
        probes = tuple(spec.get("probe", ()))  # type: ignore[arg-type]
        claimed = [c for c in claimed_by if any(p in c for p in probes)]
        if not claimed:
            continue
        assert spec["code"] in _src_text(str(spec["where"])), (
            f"{key}：提示词承诺了它（{len(claimed)} 句），而 `{spec['where']}` 里找不到符号 "
            f"`{spec['code']}` ⇒ 承诺了一个不存在的接住方")
        calls = _called_in_production(str(spec["code"]))
        assert calls, (
            f"{key}：提示词承诺了 `{spec['code']}`，但它在生产面**一次都没被调用** ⇒ "
            f"这个接住方今天是死的（登记线索：{spec['call']}）")


# --------------------------------------------------------------------------------------
# 等额：代码里出现的职责编号必须都在表里
# --------------------------------------------------------------------------------------

def test_every_duty_number_in_the_code_is_registered_here() -> None:
    src = _secretary_source()
    nums = sorted({int(m.group(1)) for m in re.finditer(r"duty=(\d)", src)})
    assert nums, "`secretary.py` 里一个 `duty=N` 都没扫到 ⇒ 扫描面坏了（不是没问题）"
    registered = {int(k[4]) for k in DUTIES if k.startswith("duty")}
    assert set(nums) == registered, (
        f"代码里出现的职责编号 {nums} 与表里登记的 {sorted(registered)} 不等额 —— "
        "新加一项职责必须在这张表里登记（它要不要让角色知道，是人来裁的）")


def test_secretary_methods_without_a_call_point_are_registered() -> None:
    """有产出方、今天没有生产调用点的秘书方法 ⇒ 必须登记（留读数，不许沉默）。"""
    import agentflow.secretary as SEC

    public = [n for n in dir(SEC.Secretary) if not n.startswith("_")]
    dead = sorted(n for n in public if callable(getattr(SEC.Secretary, n, None))
                  and not _called_in_production(n))
    unregistered = [n for n in dead if n not in NO_CALL_POINT_TODAY]
    assert not unregistered, (
        "这些秘书方法今天在生产面**没有调用点**，却没有登记（登记表 = `NO_CALL_POINT_TODAY`）："
        f"{unregistered}\n  （登记过的：{sorted(NO_CALL_POINT_TODAY)}）")


def test_the_no_call_point_table_has_no_stale_entries() -> None:
    """反向那一半：登记为"无调用点"的方法必须真的没有生产调用点（登记会自己过期）。"""
    stale = {n: _called_in_production(n) for n in NO_CALL_POINT_TODAY
             if _called_in_production(n)}
    assert not stale, (
        "这些方法已经活过来了，却还登记在 `NO_CALL_POINT_TODAY` 里（过期登记会让下一个"
        "人以为它们没人调）：\n  - " + "\n  - ".join(
            f"{n}: {calls[:3]}" for n, calls in sorted(stale.items())))


# --------------------------------------------------------------------------------------
# 同一条纪律：普查点名的其它接住方（不在秘书里的那些）也要双向
# --------------------------------------------------------------------------------------

def test_other_named_catchers_are_two_way_aligned() -> None:
    """`draft/63 §2` 的"谁接住"那一栏还点名了秘书之外的组件；同一条纪律适用。

    这里只登记真正会被提示词承诺的那些（今天一条：错名的并列候选）。
    不在秘书里不影响判定 —— 判据问的是同一件事：承诺了就得真做。
    """
    prompts = _roles_and_prompts()
    reading: dict[str, object] = {}
    problems: list[str] = []
    for sym, spec in OTHER_CATCHERS.items():
        promise = tuple(spec["promise"])  # type: ignore[arg-type]
        seen = sorted(r for r, t in prompts.items() if any(p in t for p in promise))
        reading[sym] = len(seen)
        if not seen:
            problems.append(f"{sym}：十角色提示词里没有任何人被告知 {promise} ⇒ 接住方没人知道它存在")
        if sym not in _src_text(str(spec["where"])):
            problems.append(f"{sym}：`{spec['where']}` 里找不到这个符号 ⇒ 提示词承诺了一个不存在的东西")
        calls = _called_in_production(sym)
        if not calls:
            problems.append(
                f"{sym}：提示词承诺了它（{len(seen)} 个角色），而它在生产面**一次都没被调用** ⇒ "
                f"这个接住方今天是死的（登记线索：{spec['call']}）")
    assert reading, "表是空的 ⇒ 这一格没查成"
    assert not problems, ("其它接住方与提示词**没有双向对齐**：\n  - " + "\n  - ".join(problems))


# --------------------------------------------------------------------------------------
# 负控：两个方向各自都要"能红"
# --------------------------------------------------------------------------------------

def test_the_alignment_check_can_actually_go_red_both_ways() -> None:
    """负控（不依赖真文件的内容，只用判据自己的形状）：

    - 方向二：编一句"秘书会替你把结论写成章节" ⇒ 表里没有任何条目认领它 ⇒ 必须能被认出来；
    - 方向一：把 `duty4_rework` 的可见性从 internal 改成 prompt ⇒ 它的探针在十角色里 0 命中
      ⇒ 必须被判红。
    """
    fake_claim = "框架会让秘书替你把结论写成章节。"
    prompt_visible_probes = {
        k: tuple(v.get("probe", ()))  # type: ignore[arg-type]
        for k, v in DUTIES.items() if v["visibility"] in ("prompt", "conditional")
    }
    claimed = not any(any(p in fake_claim for p in probes) for probes in prompt_visible_probes.values())
    assert claimed, "负控失败：编的这句承诺被表里某条职责认领了 ⇒ 这条负控是空转"

    prompts = _roles_and_prompts()
    seen4 = tuple(r for r, t in prompts.items() if any(k in t for k in ("重解读", "重新理解")))
    assert not seen4, (
        f"`duty4_rework` 登记为 internal（角色无需知情），可是 {list(seen4)} 的提示词里出现了它的出口词 ⇒ "
        "把它改成 prompt 就会红（这条负控证明了那一半有牙）")


# --------------------------------------------------------------------------------------
# 第三条轴：「秘书」这两个字出现在谁的提示词里，就得有一条该角色知道的职责认领它
# --------------------------------------------------------------------------------------
#
# 前两条轴问的是"每条职责有没有人对得上话"。这一条反过来问：每一句话有没有出处。
# 为什么要单独一条：一条职责可以登记成 `prompt`（= 十个角色都该知道），而实际只有
# 一个角色知道 —— 前两条轴的 `assert seen` 只要求"有人命中"，于是那一格照样绿。
# 反过来，一句谁也没登记的"秘书会替你 X"混进某一份提示词，前两条轴也照样绿
# （它不被任何 duty 的 probe 认领 ⇒ 进不了 `claimed_by`）。这一条就是补这两个洞。

def _sentences(text: str) -> list[str]:
    """句级切分（与 `_secretary_claims` 同一口径：句号与换行）。"""
    return [s.strip() for s in re.split(r"[。\n]", text) if s.strip()]


def _admits(spec: dict, role: str) -> bool:
    """这条职责的可见性允许 `role` 知道它吗（`internal` 永远不允许）。"""
    vis = spec["visibility"]
    if vis == "prompt":
        return True
    if vis == "conditional":
        return role in tuple(spec.get("roles", ()))  # type: ignore[arg-type]
    return False


def _claimants(sentence: str, role: str) -> list[str]:
    """这一句"对秘书的承诺"能被表里哪几条职责认领（且那些职责允许 `role` 知道）。"""
    return [k for k, spec in DUTIES.items()
            if _admits(spec, role)
            and any(p in sentence for p in tuple(spec.get("probe", ())))]  # type: ignore[arg-type]


def _unclaimed_secretary_mentions(prompts: dict[str, str]) -> dict[str, list[str]]:
    """每一份提示词里"提到秘书、却没有一条该角色可知道的职责认领"的句子。"""
    bad: dict[str, list[str]] = {}
    for role, text in prompts.items():
        for s in _sentences(text):
            if "秘书" not in s:
                continue
            if not _claimants(s, role):
                bad.setdefault(role, []).append(s[:160])
    return bad


def test_every_secretary_mention_is_claimed_by_a_duty_that_role_may_know() -> None:
    """每个角色的提示词里，凡出现「秘书」字样，必须命中一条 `visibility` 含该角色的职责。

    这一条守的是"每一句话都有出处"：不是"表里某条职责有人命中"（那是方向一），
    而是"这一句在那个角色那儿是登记过的"。两个反例都是真红过的形态：

    - 一句谁也没登记的承诺（"秘书会替你 X"）塞进某一份提示词 ⇒ 角色按它行事会撞墙；
    - 一句登记为 `conditional`（只该 D 知道）的承诺出现在 H 的提示词里
      ⇒ 那正是 2026-10-16「M 只派活」那次收窄要挡的泄漏（见 `duty2_assess` 的 `why`）。
    """
    prompts = _roles_and_prompts()
    unclaimed = _unclaimed_secretary_mentions(prompts)

    # 反真空：一句"秘书"都抽不到 ⇒ 抽取面坏了，不是"没问题"。
    mentions = {r: [s for s in _sentences(t) if "秘书" in s] for r, t in prompts.items()}
    total = sum(len(v) for v in mentions.values())
    assert total > 0, "十一个角色提示词里一句'秘书'都没抽到 ⇒ 抽取面坏了（不是没问题）"
    # 2026-10-23：L 立项后是十一个角色（A–H,V,L 十个可召唤 + 主控 M）；
    # 旧断言写 10，记录的是 L 立项前的角色数 —— 不是放宽，是跟上真身。
    assert len(prompts) == 11, f"只渲染到 {len(prompts)} 个角色 ⇒ 这一格没查成"

    assert not unclaimed, (
        "这些句子在提示词里对角色承诺'秘书会做某事'，而 `DUTIES` 里没有任何一条"
        "**该角色可知道**的职责认领它（= 承诺了一个没人接住的接住方，"
        "或把一个只该部分角色知道的职责泄漏了出去）：\n  - "
        + "\n  - ".join(f"[{r}] {s}" for r, rows in unclaimed.items() for s in rows))


def test_the_secretary_mention_rule_can_actually_go_red() -> None:
    """负控：上面那条判据的两个牙都要能咬（用同一套 helper，不复制判据）。"""
    prompts = _roles_and_prompts()

    # 基线：真提示词本来就该是绿的（否则负控在替一条已经红的判据作证）。
    assert not _unclaimed_secretary_mentions(prompts), "基线就不绿 ⇒ 下面的负控没有意义"

    # 牙 ①（方向二）：一句 DUTIES 之外的秘书承诺。
    fake = "框架会让秘书替你把结论写成章节。"
    assert not _claimants(fake, "A"), "负控空转：编的这句承诺被表里某条职责认领了"
    poisoned = dict(prompts)
    poisoned["A"] = prompts["A"] + "\n- " + fake + "\n"
    assert _unclaimed_secretary_mentions(poisoned).get("A"), (
        "负控失败：塞进 A 的提示词之后仍然查不出来 ⇒ 这条判据对'没登记的承诺'没有牙")

    # 牙 ②（可见性）：一句只该 M 知道的职责（`conditional`，`roles=('M',)`），塞给 H。
    #
    # 2026-10-19：这一格原先拿 `duty2_assess` 当例子（那时它 roles=('D',)）。同一天那次
    # 登记把它放回十个角色了 ⇒ 那个例子不再"只该一部分角色知道"。改用 `duty3_closure`
    # （闭环提醒只有 M 的秘书会跑，`conditional + roles=('M',)`）——
    # 负控的举例也要跟着登记走，否则它会变成一句永远成立的自我安慰。
    leak = "你的秘书会在收尾时给你一格 `closure_reminders`（谁没接手、谁没终态）。"
    assert _claimants(leak, "M"), "负控空转：这句本该被 `duty3_closure` 认领"
    assert not _claimants(leak, "H"), "负控空转：这句对 H 也被认领了 ⇒ 可见性那一半没在起作用"
    poisoned2 = dict(prompts)
    poisoned2["H"] = prompts["H"] + "\n- " + leak + "\n"
    assert _unclaimed_secretary_mentions(poisoned2).get("H"), (
        "负控失败：把一条 `conditional` 职责泄漏给 H 之后仍然查不出来 ⇒ 可见性那一半没牙")


# --------------------------------------------------------------------------------------
# 第四条轴：`_outbound_hook` 交回来的那些读数键，角色认不认得
# --------------------------------------------------------------------------------------
#
# 前三轴查的是"职责"与"承诺"。这一轴查"键"：秘书把哪些读数塞进了这一步的结果。
# 键名是角色唯一能抓住的东西 —— 它没有别的途径知道"这一步多了一格叫 assessment"。

def _function_body(src: str, name: str) -> str:
    """从 `src` 里取出方法 `name` 的正文（到下一个同缩进的 `def` 为止）。

    刻意不引 `ast`：本判据要的是"这个键有没有人放进去"这一档，
    行级/正则扫描已经够，而且不依赖被扫文件此刻能否解析（与 `_called_in_production` 同一取舍）。
    """
    head = re.search(r"^    def " + re.escape(name) + r"\(", src, re.M)
    assert head, f"`agent_loop.py` 里找不到方法 {name} ⇒ 这一格没查成（不是没问题）"
    nxt = re.search(r"^    def ", src[head.end():], re.M)
    end = head.end() + nxt.start() if nxt else len(src)
    return src[head.start():end]


def _outbound_reading_keys() -> list[str]:
    """`_outbound_hook` 往结果里放的每一格（去掉 `_` 打头的模块内部承载键）。"""
    body = _function_body(_src_text("agent_loop.py"), "_outbound_hook")
    keys = {m.group(1) for m in re.finditer(r'out\["([A-Za-z_][A-Za-z0-9_]*)"\]\s*=', body)}
    return sorted(k for k in keys if not k.startswith("_"))


def _key_named(text: str, key: str) -> bool:
    """这个键名在 `text` 里出现过吗（按标识符边界判，别把 `roster_problem` 当成 `problem`）。"""
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(key) + r"(?![A-Za-z0-9_])", text) is not None


def _secretary_sentence_names(text: str, key: str) -> bool:
    """有没有一句谈到秘书的话点了这个键名。

    为什么必须限定在"谈到秘书的那一句"：本文件问的是"角色有没有被告知秘书做这件事"。
    裸键名会撞车 —— 现算读数：`problem` 在十份提示词里都出现过一次，出现在
    「你不是主控 ⇒ 这一句会被受控拒绝（`problem` 是 `not_conductor`）」那一句里，
    讲的是 `ask_user` 的拒绝理由码，与秘书没有关系。按裸键名判，这一格会红得毫无意义
    （而"让假阳性把判据变成噪音"是本仓反复踩过的坑）。
    """
    return any("秘书" in s and _key_named(s, key) for s in _sentences(text))


def _reading_registry_problems(prompts: dict[str, str], keys: list[str]) -> list[str]:
    """登记表与实测的三方对账（TELL 必须有 · GAP/INTERNAL 必须没有 · 三者等额）。"""
    problems: list[str] = []
    tell = set(READING_TELL)
    gap = set(READING_GAP)
    internal = set(READING_INTERNAL)

    for a, b, an, bn in ((tell, gap, "READING_TELL", "READING_GAP"),
                         (tell, internal, "READING_TELL", "READING_INTERNAL"),
                         (gap, internal, "READING_GAP", "READING_INTERNAL")):
        if a & b:
            problems.append(f"{an} 与 {bn} 重叠：{sorted(a & b)} —— 一格只能有一种处置")

    scanned = set(keys)
    registered = tell | gap | internal
    if scanned - registered:
        problems.append(
            f"`_outbound_hook` 交回了这些键，而登记表里一个处置都没给：{sorted(scanned - registered)} "
            "—— 角色认不认得它、要不要知道它，必须有人裁（这是登记制，不许沉默）")
    if registered - scanned:
        problems.append(
            f"登记表里有这些键，而 `_outbound_hook` 今天根本不交回它：{sorted(registered - scanned)} "
            "—— 提示词若照着它写，就是在承诺一件不会发生的事（或这一格已经改名，登记该跟着走）")

    for key in sorted(tell):
        hit = sorted(r for r, t in prompts.items() if _secretary_sentence_names(t, key))
        if not hit:
            problems.append(
                f"{key}：登记为'角色应当知道'，可是十角色提示词里没有一句话在谈秘书的同时 "
                "点了这个键名 ⇒ 这是'代码 → 提示词'那一向的缺口")
    for key in sorted(gap):
        if not str(READING_GAP[key]).strip():
            problems.append(f"{key}：登记在 READING_GAP 里却没写清'不知道它会怎样'")
        hit = sorted(r for r, t in prompts.items() if _secretary_sentence_names(t, key))
        if hit:
            problems.append(
                f"{key}：已经有谈秘书的话在 {hit} 的提示词里点了它 ⇒ 把它从 `READING_GAP` 里删掉"
                "（登记制的等额另一半：补了提示词就必须撤掉缺口登记，否则这张表会腐烂成豁免）")
    for key in sorted(internal):
        if not str(READING_INTERNAL[key]).strip():
            problems.append(f"{key}：登记为 internal 却没写 why")
        hit = sorted(r for r, t in prompts.items() if _secretary_sentence_names(t, key))
        if hit:
            problems.append(
                f"{key}：登记为'框架内部、角色无需知情'，可是 {hit} 的提示词里有谈秘书的话点了它 "
                "⇒ 提示词在承诺一件角色看不见的事")
    return problems


def test_every_outbound_reading_is_either_told_to_roles_or_registered() -> None:
    """`_outbound_hook` 交回来的每一格读数：要么提示词里说了，要么有人签字说不用知道。

    为什么这一格必须存在：秘书在一个角色正在派活那一刻交给它的东西，全部是键名。
    键名不进提示词，角色就只有一个来源能认识它们 —— 猜。而这一族里有一格叫
    `fail_open`，它和 `alarms: []` 在纸面上长得几乎一样而含义正好相反
    （"查过了没问题" vs "没查成"）。本仓最贵的那一类错，就长在这个缝里。
    """
    prompts = _roles_and_prompts()
    keys = _outbound_reading_keys()

    # 反真空：扫不到键 ⇒ 扫描面坏了（不是"没有问题"）。
    assert len(keys) >= 10, f"只从 `_outbound_hook` 扫到 {len(keys)} 个键 ⇒ 扫描面坏了：{keys}"
    # 2026-10-23：L 立项后是十一个角色（A–H,V,L 十个可召唤 + 主控 M）；
    # 旧断言写 10，记录的是 L 立项前的角色数 —— 不是放宽，是跟上真身。
    assert len(prompts) == 11, f"只渲染到 {len(prompts)} 个角色 ⇒ 这一格没查成"

    problems = _reading_registry_problems(prompts, keys)
    assert not problems, ("`_outbound_hook` 的读数与提示词没有对齐：\n  - " + "\n  - ".join(problems))


def test_the_reading_registry_can_actually_go_red() -> None:
    """负控：这张登记表的两个牙（多登记一个键 / 缺登记一个键）都要能咬。"""
    prompts = _roles_and_prompts()
    keys = _outbound_reading_keys()
    assert not _reading_registry_problems(prompts, keys), "基线就不绿 ⇒ 下面的负控没有意义"

    # 牙 ①：代码里多出一格没人处置的读数。
    assert _reading_registry_problems(prompts, sorted(set(keys) | {"brand_new_reading"})), (
        "负控失败：`_outbound_hook` 多交回一格、登记表没写，也查不出来")

    # 牙 ②：登了一个代码里根本不交回的键（提示词若照着写就是空承诺）。
    assert _reading_registry_problems(prompts, sorted(set(keys) - {"assessment"})), (
        "负控失败：登记了 `assessment` 而代码里没有它，也查不出来")

    # 牙 ③：一个登记在 `READING_GAP` 的键偷偷进了谈秘书的那一句（缺口登记会腐烂成豁免）。
    #
    # 2026-10-19：原先拿 `alarms` 当例子，同一天它已随提示词搬进 `READING_TELL` ⇒ 这里改用
    # 仍在缺口里的 `negotiation`。负控的举例必须跟着登记表走。
    assert "negotiation" in READING_GAP, "负控空转：`negotiation` 已经不在缺口表里了，换个例子"
    leaked = dict(prompts)
    leaked["A"] = prompts["A"] + "\n- 你的秘书会在协商不收敛时给你一格 `negotiation`。\n"
    assert _reading_registry_problems(leaked, keys), (
        "负控失败：`READING_GAP` 里的键进了提示词，却没人要求撤掉缺口登记")
