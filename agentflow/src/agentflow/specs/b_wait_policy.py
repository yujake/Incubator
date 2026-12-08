# -*- coding: utf-8 -*-
"""B 的 policy 里「计时 / 等待」那一段的模块级常量。

为什么单独一个文件：`specs/b.py` 受「`src/` 下 > 800 行的文件数」那条体量软基线管着
（业主口径：不许抬体量软基线）。2026-11-23 的 SPECS-POLICY 给这一段的时钟口径补了
`clock.wait_any` 的两句（零计时器受控拒绝 `no_timers_to_wait`、补目的是
`timer_purpose` 那一格），`specs/b.py` 因此从顶格的 800 行涨到 802 行 —— 基线不许抬、
顶过 800 就拆，所以整段搬到本文件，`specs/b.py` 在原来的位置上用
`*_CLOCK_WAIT_POLICY` 摊回去（渲染出来的提示词一个字没变）。

与 `b_ingest_policy.py` / `b_sign_policy.py` 同一个理由：三个文件都是为把 `b.py`
留在 800 行线内而拆出来的 policy 正文；它承载的是 B 的声明正文，模型按它行动
⇒ 改它等于改口径。

逐字纪律：本文件里那一串字符串与搬出前 `specs/b.py` 的同一段逐字相同（拆前拆后的
`SPEC.brief.policy` 指纹相等，取证见 `agentflow/temp/bsplitspec/`）；谁要改这一段，
改这里是唯一落点 —— `specs/b.py` 只摊回，不重抄。

## 2026-12-08：又加了一条「等评审 / 等签也走时钟」（它在共用段之外）

业主裁定（逐字）：「"等评审"的正路就是挂计时器呀」。现场是没有把"等评审"认成一种"等"：
B 在审阅报告还没落盘的时刻去 `fs.read` 那个还不存在的路径，被拒并记成
`tool_refused_path`（`errorstats` 那一族的拒信原文是「文件不存在：」），而机器本来就有
（`clock.timer_start` / `clock.alarm_start`）。

落点为什么是新加一条而不是改上面那一大段（`CLOCK_WAIT_POLICY[0]`）：那一大段是
`shared_policy.SHARED_ENTRIES` 里的共用段，A/B/C/D/E/F/G/H/L/V 十份声明层逐字各存一份
（`shared_policy.copies()` 现算 10 份 == 同一串），只改一份就是静默漂移（判据
`tests/test_b_four_duties_one_authority.py::test_k_*` 与
`tests/test_m_d_vsign_and_retire_policy_are_deduped.py::test_f_*`）。而「等评审 / 等签」
是 B 自己的义务（送审之后等自己那份稿的审阅报告与签），不是人人共用的计时口径 ——
判据 `tests/test_b_four_duties_one_authority.py::test_k_*` 的另一半明说「角色专属义务
不许塞进共用段」。所以它作为 `CLOCK_WAIT_POLICY` 的第二条落在共用段之外：共用段那一条
一个字节不动（十份副本仍逐字相同），只有 B 的 policy 摊得到这第二条。
判据：`tests/test_b_four_duties_one_authority.py`（共用段逐字）、
`tests/test_shared_policy_blocks_are_rendered_once.py`（共用段只印一次）。
"""
from __future__ import annotations

#: 计时 / 等待那一段的 policy 正文（时钟九件、`wait_any` 的意图账与零表拒绝、
#: 补目的走 `timer_purpose`）。`specs/b.py` 用 `*_CLOCK_WAIT_POLICY` 摊回原位置。
#:
#: 两条，两条的处境不同（别一视同仁地改）：
#: - `[0]` 是共用段（十份声明层逐字各一份，渲染时上收进 `SHARED_POLICY`）；
#:   改它必须十份一起改、且逐字一致（`shared_policy.copies()` 现算）；
#: - `[1]` 是 B 自己的一条（2026-12-08「等评审 / 等签」，理由见模块 docstring），
#:   只在 B 的 policy 里出现一次，不进共用段。
CLOCK_WAIT_POLICY: tuple[str, ...] = (
# 计时口径进每个角色的政策（不只是 M）：计时类任务申请的形式 = 等待时间
# （或等待谁）+ 目的（必填）；忘填目的不报错、只要求追加；到点发回「目的 +
# 等待时间 + 时间到」。工具面的真身是 `tools/clock_tools.py` 那九件
# （`UNIVERSAL_TOOLS`：对十一个角色都发），这一段只写"怎么用它"，不抄工具签名
# （签名在工具说明里，抄一份就是第二个要同步的地方）。
# 判据：`tests/test_clock_governs_all_timed_work.py`（逐个角色数过九件）。
"**要等就用时钟，别空转**：等一段时间用 `clock.timer_start(after_sec=<秒>, reason=<目的>)`；"
"等某个人交差或回话用 `clock.timer_start(wait_for=<名册名 / 绝对编号 / task:编号>, reason=<目的>)` —— "
"这两种**选一种**（都给或都不给会被拒），并写一句目的。**目的漏填不报错**：先受理，读数里带 "
"`purpose_missing=true` 并追问你，补一句走 `clock.timer_purpose(entry_id=<同一个编号>, purpose=<目的>)`"
"（补的是那一条，不是新建一条）。**挂机**：把这一趟交给时钟之后，挂机期间你不产生回合、不轮询、"
"不空转；到点、或它交差那一刻，时钟把「目的 + 现场等了多久 + 时间到 + 对方说的话/交的东西」"
"一并发给你，长这样：「时间到：等 D1 交回命题 3 的证明｜等了 19 分钟 40 秒（起于 14:02:10，到于 14:21:50）」。"
"要反复回来看的（周期性的）用 `clock.periodic_start(every_sec=<秒>, purpose=<目的>)`，停它用 "
"`clock.periodic_stop(periodic_id=…)` —— 「等 20 分钟 + 周期性巡查」的**唯一写法**是 "
"`every_sec=1200` + `purpose=\"周期性巡查\"`（M 的巡视就是这一种），别写成「睡 20 分钟」。"
"读现在几点、这一趟跑了多久、有没有等你的唤醒用 `clock.now`，查还有哪些在计时用 `clock.timer_list`。"
"**无事可做就起「等任意计时器返回」这个意图**：手上没有要接着做的活时，用 "
"`clock.wait_any(purpose=<目的>)` 记一条「谁先回来都行」的等待（它记的是意图，不是计时器本身）；"
"一条计时器都没有还起这个意图时，它会拒（`no_timers_to_wait`，不写意图账）—— "
"要么先起一条表再起这个意图，要么既无计时而手头也没活，就按交差处理"
"（框架向父代理报告、父代理记为静默），别空转着等。"
"**计时只有时钟这一处**：旧的计时工具已经退役，别去找别的等待 / 定时入口。",
    # 2026-12-08（业主：「"等评审"的正路就是挂计时器呀」）：B 自己的一条，落在共用段
    # 之外（理由见模块 docstring）。它不是上面那一大段的副本：上面讲"时钟怎么用"，
    # 这一条讲"评审 / 签还没落盘时，那是在等，不是在查"。
    "**等评审 / 等签也走时钟**（这是「等一段时间」的一种用法，不是另一套机器）：审阅报告 "
    "`verifications/reviews/v-review-<六位号>.md` 还没落盘时，别拿 `fs.read` 对同一个路径"
    "一次一次猜它写没写 —— 那不是在「查」，是在「等」；每次试探都会把这一拍记成"
    "「对着盘上不存在的东西干活」（`tool_refused_path`），而它不会因为你多读一次就早一秒出现。"
    "等签同理：别反复读台账猜签落没落。要它们到了再看就挂钟："
    "`clock.timer_start(after_sec=<估计还要多久>, "
    "reason=\"等这一份的审阅报告落成 v-review 稿，到点再读一次\")`"
    "（按绝对时刻换 `clock.alarm_start(at=<到点时刻>, reason=<同一句目的>)`；目的漏填走 "
    "`clock.timer_purpose(entry_id=<同一个编号>, purpose=<同一句目的>)` 补）。"
    "它落盘那一刻框架会把那条板项投给你（读到即收讫）—— 挂上钟就去干别的，别守着盘。",
)
